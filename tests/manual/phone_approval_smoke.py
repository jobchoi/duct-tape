"""Smoke checks for phone approval / USB batch approval. Run inside the server container:
   python -I phone_approval_smoke.py - /data/monitoring.sqlite3   (TEST_BASE=http://127.0.0.1:8000)
Creates synthetic TEST-* agents and removes them at the end. Test servers only."""
import io, os, json, sqlite3, sys, time, uuid, urllib.request, urllib.error, zipfile

BASE = os.environ.get('TEST_BASE', 'http://127.0.0.1:8002')
ENV = os.environ if sys.argv[1] == '-' else dict(l.strip().split('=', 1) for l in open(sys.argv[1]) if '=' in l)
DB = sys.argv[2]
KEY = ENV['DUCT_ADMIN_TOKEN']
results = []


def call(method, path, body=None, auth=None, headers=None):
    h = {'Content-Type': 'application/json'} | (headers or {})
    if auth:
        h['Authorization'] = 'Bearer ' + auth
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, r.read(), r.headers
    except urllib.error.HTTPError as e:
        return e.code, e.read(), e.headers


def check(name, ok, detail=''):
    results.append((name, bool(ok), detail))


def js(raw):
    return json.loads(raw)


def join(code=None, device=None):
    body = {'device_id': device or str(uuid.uuid4()), 'hostname': 'TEST-' + uuid.uuid4().hex[:6]}
    if code is not None:
        body['usb_code'] = code
    s, raw, _ = call('POST', '/api/agent/join', body)
    return s, (js(raw) if s == 200 else raw), body['device_id']


def usb_zip():
    s, raw, h = call('GET', '/download/usb.zip', auth=KEY)
    z = zipfile.ZipFile(io.BytesIO(raw))
    return s, z, h


# 1. auth
for m, p in [('GET', '/api/admin/batch'), ('POST', '/api/admin/batch'), ('DELETE', '/api/admin/batch'),
             ('DELETE', '/api/admin/usb'), ('GET', '/download/usb.zip'), ('GET', '/api/admin/agents')]:
    s, _, _ = call(m, p, {'minutes': 30} if m == 'POST' else None)
    check(f'no key {m} {p} -> 401', s == 401, s)
s, _, _ = call('GET', '/api/admin/batch', headers={'Tailscale-User-Login': 'x@example.com', 'X-Duct-Tape-Request': '1'})
check('spoofed Tailscale-User-Login without key -> 401', s == 401, s)
s, _, _ = call('GET', '/api/admin/batch', auth='x' * 64)
check('wrong key -> 401', s == 401, s)

# 2. pages
s, raw, _ = call('GET', '/admin/approve')
check('/admin/approve 200 + viewport meta', s == 200 and b'viewport' in raw, s)
for p in ('/approve.js', '/approve.css', '/admin', '/'):
    s, _, _ = call('GET', p)
    check(f'{p} 200', s == 200, s)

# 3. public zip
s, raw, _ = call('GET', '/download/agent.zip')
pub = zipfile.ZipFile(io.BytesIO(raw))
names = pub.namelist()
check('public agent.zip 200', s == 200)
check('public zip has no UsbCode/start bat/usage', not any(n.endswith(('UsbCode.txt', '_시작.bat', '사용법.txt')) for n in names))
reg = pub.read('duct-tape-agent/Scripts/AgentRegistration.ps1')
check('public AgentRegistration has no usb_code', b'usb_code' not in reg)
check('public ServerUrl = DUCT_PUBLIC_URL', pub.read('duct-tape-agent/Config/ServerUrl.txt').decode() == os.environ.get('DUCT_PUBLIC_URL', ''))

# 4. usb zip
s, z, h = usb_zip()
n = z.namelist()
check('usb.zip 200 + no-store', s == 200 and 'no-store' in h.get('Cache-Control', ''), h.get('Cache-Control'))
check('usb.zip filename', 'duct-tape-usb.zip' in h.get('Content-Disposition', ''))
bat = z.read('DuctTape_시작.bat')
check('DuctTape_시작.bat CRLF only', b'\r\n' in bat and b'\n' not in bat.replace(b'\r\n', b''))
check('사용법.txt present', '사용법.txt' in n)
code1 = z.read('duct-tape-agent/Config/UsbCode.txt').decode()
check('UsbCode.txt present (len>=40)', len(code1) >= 40)
ureg = z.read('duct-tape-agent/Scripts/AgentRegistration.ps1')
check('USB AgentRegistration UTF-8 BOM + CRLF', ureg.startswith(b'\xef\xbb\xbf') and b'\n' not in ureg.replace(b'\r\n', b'') and b'usb_code' in ureg)
check('USB zip keeps public file set', set(names) <= set(n))
db = sqlite3.connect(DB)
check('DB stores hash only', not db.execute('SELECT 1 FROM usb_codes WHERE code_hash=?', (code1,)).fetchone()
      and db.execute('SELECT count(*) FROM usb_codes').fetchone()[0] >= 1)
check('agents table has no new column', [r[1] for r in db.execute('PRAGMA table_info(agents)')] ==
      ['device_id', 'hostname', 'agent_hash', 'client_hash', 'last_seen', 'approved', 'setup_ready'],
      [r[1] for r in db.execute('PRAGMA table_info(agents)')])

# 5. window off
call('DELETE', '/api/admin/batch', auth=KEY)
s, r, _ = join(code1)
check('window OFF + correct code -> pending', s == 200 and r['approved'] is False, r)

# 6. window on, capacity 2
s, raw, _ = call('POST', '/api/admin/batch', {'minutes': 45}, auth=KEY)
check('minutes=45 rejected (422)', s == 422, s)
s, raw, _ = call('POST', '/api/admin/batch', {'minutes': 30, 'capacity': 2}, auth=KEY)
w = js(raw)['window']
check('enable 30min -> remaining ~1800s', s == 200 and 1790 < w['remaining'] <= 1800, w)
s, r, dev_ok = join(code1)
check('window ON + correct code -> approved', s == 200 and r['approved'] is True, r)
s, r, _ = join('wrong-' + code1[6:])
check('wrong code -> pending', s == 200 and r['approved'] is False, r)
s, r, dev_nocode = join()
check('no code -> pending', s == 200 and r['approved'] is False, r)
s, r, _ = join('')
check('empty code -> pending', s == 200 and r['approved'] is False, r)
s, r, _ = join(code1)
check('2nd correct -> approved', r['approved'] is True, r)
s, r, _ = join(code1)
check('capacity exceeded (3rd) -> pending', r['approved'] is False, r)
s, raw, _ = call('GET', '/api/admin/batch', auth=KEY)
check('batch status used=2/2', js(raw)['window']['used'] == 2, js(raw))

# 7. already pending PC re-join during window -> not auto-approved
s, r, _ = join(code1, device=dev_nocode)
check('already-pending PC re-join -> 409, not approved', s == 409, s)
_a = js(call('GET', '/api/admin/agents', auth=KEY)[1]); _a = _a.get('agents', _a) if isinstance(_a, dict) else _a
info = {a['device_id']: a for a in _a}
check('already-pending PC still pending', not info[dev_nocode]['approved'])
check('agents list has requested_at', info[dev_nocode].get('requested_at'))

# 8. stop
call('POST', '/api/admin/batch', {'minutes': 60}, auth=KEY)
s, raw, _ = call('DELETE', '/api/admin/batch', auth=KEY)
check('DELETE batch -> window None', s == 200 and js(raw)['window'] is None)
s, r, _ = join(code1)
check('after stop + correct code -> pending', r['approved'] is False, r)

# 9. expiry (force expires into the past in the test DB)
call('POST', '/api/admin/batch', {'minutes': 30}, auth=KEY)
db.execute('UPDATE approval_windows SET expires=? WHERE stopped IS NULL', (time.time() - 1,)); db.commit()
s, raw, _ = call('GET', '/api/admin/batch', auth=KEY)
check('expired window reported as None', js(raw)['window'] is None)
s, r, _ = join(code1)
check('expired window + correct code -> pending', r['approved'] is False, r)

# 10. invalidate
call('POST', '/api/admin/batch', {'minutes': 120}, auth=KEY)
s, _, _ = call('DELETE', '/api/admin/usb', auth=KEY)
check('DELETE /api/admin/usb 200', s == 200)
s, r, _ = join(code1)
check('invalidated code -> pending', r['approved'] is False, r)
_, z2, _ = usb_zip()
code2 = z2.read('duct-tape-agent/Config/UsbCode.txt').decode()
check('new usb.zip issues a different code', code2 != code1)
s, r, _ = join(code2)
check('new code + window ON -> approved', r['approved'] is True, r)
call('DELETE', '/api/admin/batch', auth=KEY)

# 11. manual approve, reconnect, history
s, _, _ = call('POST', f'/api/admin/agents/{dev_nocode}/approve', auth=KEY)
check('manual approve 200', s == 200, s)
m = db.execute("SELECT method FROM approval_requests WHERE device_id=? ORDER BY id DESC", (dev_nocode,)).fetchone()
check('approval history method=manual', m and m[0] == 'manual', m)
b = db.execute("SELECT count(*) FROM approval_requests WHERE method='batch'").fetchone()[0]
check('approval history batch rows = 3', b == 3, b)
s, r, _ = join()
s2, raw, _ = call('POST', '/api/agent/reconnect', auth=r['agent_token'])
check('existing agent reconnect 200', s2 == 200, s2)
s3, raw, _ = call('GET', '/api/agent/status', auth=r['agent_token'])
check('agent status 200', s3 == 200, s3)

# cleanup synthetic devices
db.execute("DELETE FROM agents WHERE hostname LIKE 'TEST-%'"); db.execute("DELETE FROM approval_requests WHERE hostname LIKE 'TEST-%'"); db.commit()

ok = sum(r[1] for r in results)
for name, passed, detail in results:
    print(('PASS' if passed else 'FAIL') + ' | ' + name + ('' if passed else f' | {detail}'))
print(f'{ok}/{len(results)} passed')
