from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from uuid import uuid4
from zipfile import ZipFile

from Server.models.agent_package import build

ROOT = Path(__file__).resolve().parents[1]
CODE = 'duct-tape-agent/Config/UsbCode.txt'
URL = 'https://test.invalid'


class PackageTests(TestCase):
    def test_usb_only(self):
        public = ZipFile(BytesIO(build(ROOT, URL)))
        usb = ZipFile(BytesIO(build(ROOT, URL, 'fake-usb')))
        self.assertEqual(set(usb.namelist()) - set(public.namelist()),
                         {CODE, 'DuctTape_시작.bat', '사용법.txt'})
        self.assertEqual(usb.read(CODE), b'fake-usb')
        self.assertIn(b'duct-tape-agent\\InstallAgent.bat"\r\n', usb.read('DuctTape_시작.bat'))
        script = usb.read('duct-tape-agent/Scripts/AgentRegistration.ps1')
        self.assertTrue(script.startswith(b'\xef\xbb\xbf'))
        self.assertNotIn(b'\n', script.replace(b'\r\n', b''))
        self.assertIn(b"['usb_code']", script)
        self.assertNotIn(b'fake-usb', script)
        installer = usb.read('duct-tape-agent/Scripts/InstallAgent.ps1')
        self.assertIn(b"@('Main.bat','Scripts','Modules'))", installer)
        self.assertNotIn(b'UsbCode', installer)


class ApprovalTests(TestCase):
    def setUp(self):
        from Server.models.agent_jobs import JobStore
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)/'db'
        self.store = JobStore(self.path)
        self.store.initialize()
        self.code = self.store.issue_usb('first')

    def join(self, code):
        return self.store.join(str(uuid4()), 'fake-pc', code)['approved']

    def test_lifecycle(self):
        store = self.store
        self.assertFalse(self.join(self.code))
        store.set_window('first', 30)
        self.assertFalse(self.join(None))
        self.assertFalse(self.join('wrong'))
        self.assertFalse(self.join(store.issue_usb('second')))
        self.assertTrue(self.join(self.code))
        self.assertEqual(sum(pc['approved'] for pc in store.agents()), 1)
        self.assertTrue(all(pc['requested_at'] for pc in store.agents()))
        store.set_window('first', 0)
        self.assertFalse(self.join(self.code))
        store.set_window('first', 60)
        store.invalidate_usb('first')
        self.assertFalse(self.join(self.code))
        self.assertTrue(self.join(store.issue_usb('first')))
        pending = next(pc for pc in store.agents() if not pc['approved'])
        store.approve(pending['device_id'])
        with closing(store.connect()) as db:
            self.assertEqual({r[0] for r in db.execute(
                'SELECT method FROM approval_requests WHERE approved_at IS NOT NULL')}, {'manual','batch'})
            self.assertIsNotNone(db.execute('SELECT stopped FROM approval_windows WHERE id=1').fetchone()[0])
        self.assertNotIn(self.code.encode(), self.path.read_bytes())

    def test_restart_expiry_and_concurrent_limit(self):
        self.store.set_window('first', 120, 2)
        self.store = type(self.store)(self.path)
        self.store.initialize()
        self.assertGreater(self.store.window('first')['remaining'], 7100)
        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(sum(pool.map(self.join, [self.code]*8)), 2)
        self.store.set_window('first', 30)
        self.assertEqual(self.store.window('first')['capacity'], 50)
        with closing(self.store.connect()) as db, db:
            db.execute('UPDATE approval_windows SET expires=0')
        self.assertFalse(self.join(self.code))
        self.assertIsNone(self.store.window('first'))


def test_phone_api(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from Server.server import create_app
    monkeypatch.setenv('DUCT_PUBLIC_URL', URL+'/')
    monkeypatch.setenv('DUCT_ADMIN_TAILNET_USERS', 'first,second')
    headers = {'X-Duct-Tape-Request':'1', 'Tailscale-User-Login':'first'}
    other = dict(headers, **{'Tailscale-User-Login':'second'})
    app = create_app(tmp_path/'db', 'w'*40, 'r'*40, schools={}, admin_token='a'*40, media_root=tmp_path)
    with TestClient(app) as c:
        batch = '/api/admin/batch'
        usb = '/download/usb.zip'
        for method, path in [('GET',usb), ('GET',batch), ('POST',batch), ('DELETE',batch),
                             ('DELETE','/api/admin/usb')]:
            assert c.request(method, path, json={'minutes':30}).status_code == 401
        assert c.get(usb, headers={'Tailscale-User-Login':'first'}).status_code == 401
        assert '/approve.js' in c.get('/admin/approve').text
        assert '/admin/approve' in c.get('/admin').text
        assert c.post(batch, headers=headers, json={'minutes':31}).status_code == 422
        assert c.post(batch, headers=headers, json={'minutes':30}).status_code == 200
        assert c.get(batch, headers=other).json()['window'] is None
        for user, expected in [(other, False), (headers, True)]:
            response = c.get(usb, headers=user)
            assert 'duct-tape-usb.zip' in response.headers['content-disposition']
            archive = ZipFile(BytesIO(response.content))
            assert archive.read('duct-tape-agent/Config/ServerUrl.txt').decode() == URL
            body = dict(device_id=str(uuid4()), hostname='fake', usb_code=archive.read(CODE).decode())
            assert c.post('/api/agent/join', json=body).json()['approved'] is expected
        assert c.delete(batch, headers=headers).json()['window'] is None
