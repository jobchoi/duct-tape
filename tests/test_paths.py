"""Screens live under /ducttape; installed agents and old shortcuts keep working."""
from io import BytesIO
from pathlib import Path
import re
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient
from server.Server.server import create_app

PAGES = ['/client', '/admin', '/client/apps', '/admin/apps', '/admin/tools', '/admin/tools/qr', '/admin/licenses']


@pytest.fixture
def c(tmp_path):
    app = create_app(tmp_path/'state.db', 'w'*40, 'r'*40, schools={}, admin_token='admin-'+'a'*40, media_root=tmp_path/'media')
    with TestClient(app, base_url='https://pi.example', follow_redirects=False) as client:
        yield client


@pytest.mark.parametrize('path', PAGES)
def test_page_moved_and_old_address_redirects(c, path):
    page = c.get('/ducttape'+path)
    assert page.status_code == 200 and 'text/html' in page.headers['content-type']
    old = c.get(path+'?device_id=a%20b')
    assert old.status_code == 307
    # No fragment in Location: browsers then keep #key=... from the shortcut.
    assert old.headers['location'] == '/ducttape'+path+'?device_id=a%20b'
    assert c.get(path).headers['location'] == '/ducttape'+path


def test_entry_addresses(c):
    for path in ('/', '/ducttape'):
        assert c.get(path).headers['location'] == '/ducttape/client'


def test_every_page_reference_stays_under_new_address_and_exists(c):
    for path in PAGES:
        html = c.get('/ducttape'+path).text
        for link in re.findall(r'(?:href|src)="(/[^"#]*)"', html):
            assert link.startswith('/ducttape/') or link == '/download/agent.zip', link
            assert c.get(link).status_code == 200, link


@pytest.mark.parametrize('name', ['portal.js', 'dashboard.js', 'dashboard.css', 'licenses.js', 'tools.js', 'applications.js', 'applications.css'])
def test_assets_on_both_addresses(c, name):
    old, new = c.get('/'+name), c.get('/ducttape/'+name)
    assert old.status_code == new.status_code == 200
    assert old.content == new.content and old.headers['content-type'] == new.headers['content-type']


def test_agent_contract_is_unchanged(c):
    assert c.get('/api/config').json()['agent_download'] == '/download/agent.zip'
    assert c.get('/ducttape/api/config').status_code == 404
    assert c.post('/api/agent/claim', json={}).status_code == 401
    with ZipFile(BytesIO(c.get('/download/agent.zip').content)) as archive:
        # InstallAgent.ps1 rejects a server address that has a path.
        assert archive.read('duct-tape-agent/Config/ServerUrl.txt').decode() == 'https://pi.example'
        script = archive.read('duct-tape-agent/Scripts/InstallAgent.ps1').decode('utf-8-sig')
        assert "TrimEnd('/')+'/ducttape/client#'+$fragment" in script
