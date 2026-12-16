import csv
import io
import secrets
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from Server.controllers import monitoring
from Server.server import create_app

BASE = '/api/admin/history'


@pytest.fixture
def setup(tmp_path):
    path = tmp_path / 'history.db'
    writer, reader, admin = (secrets.token_hex(24) for _ in range(3))
    def headers(key):
        return {'Authorization': f'Bearer {key}'}
    def start():
        return TestClient(create_app(path, writer, reader, admin_token=admin))
    return path, start, headers(writer), headers(reader), headers(admin)


def report(**changes):
    return dict(grade=1, device_id=str(uuid4()), report_id=str(uuid4()), hostname='교실,PC',
                serial='ABC', office='설치 필요', hancom='확인 전', stage='04', status='running',
                observed_at='2026-01-01T00:00:00Z') | changes


def test_history(setup, monkeypatch):
    path, start, writer, reader, admin = setup
    class Clock(datetime):
        @classmethod
        def now(cls, tz):
            return datetime(2026, 1, 1, hour, minute, tzinfo=timezone.utc)
    monkeypatch.setattr(monitoring, 'datetime', Clock)
    with start() as client:
        for suffix in ('?date=2026-01-02', '/serial?serial=ABC', '/csv?date=2026-01-02'):
            for headers in ({}, reader, writer):
                assert client.get(BASE + suffix, headers=headers).status_code == 401
        hour, minute = 14, 59
        first = report()
        assert client.post('/api/report', headers=writer, json=first).is_success
        hour, minute = 15, 0
        second = report(device_id=first['device_id'])
        last = report(hostname='서울,PC', status='failed', error_code='ERR')
        for item in (second, second, last):
            assert client.post('/api/report', headers=writer, json=item).is_success
        def get(query):
            return client.get(BASE + query, headers=admin)
        assert get('?date=2026-01-01').json()['devices'][0]['report_count'] == 1
        row, = get('?date=2026-01-02').json()['devices']
        assert row['device_ids'] == [second['device_id'], last['device_id']]
        assert (row['report_count'], row['hostname'], row['last_error_code']) == (2, '서울,PC', 'ERR')
        assert get('?from=2026-01-01&to=2026-01-02').json()['devices'][0]['report_count'] == 3
        assert get('?date=2026-02-30').status_code == 422
        rows = get('/serial?serial=abc').json()['reports']
        assert [r['report_id'] for r in rows] == [r['report_id'] for r in (first, second, last)]
        assert rows[0]['model'] is rows[0]['mac'] is rows[0]['error_code'] is None
        data = get('/csv?date=2026-01-02').content
        assert data.startswith(b'\xef\xbb\xbf')
        record, = csv.DictReader(io.StringIO(data.decode('utf-8-sig')))
        assert record['hostname'] == '서울,PC' and record['report_count'] == '2'


def test_migration_and_failure_isolation(setup):
    path, start, writer, reader, admin = setup
    item = report()
    with start() as client:
        with closing(sqlite3.connect(path)) as db:
            db.execute('DROP TABLE device_report_history')
        assert client.post('/api/report', headers=writer, json=item).json()['updated']
    with start() as client:
        assert client.get('/api/devices', headers=reader).json()['devices'][0]['device_id'] == item['device_id']
        values = ['', ' ', 'To be filled by O.E.M.', 'DEFAULT STRING', 'System Serial Number',
                  '0', 'None', 'N/A', '123456789', 'Not Specified', 'Not Applicable', '0']
        for value in values:
            item = report(serial=value)
            assert client.post('/api/report', headers=writer, json=item).is_success
        rows = client.get(BASE + '?from=2000-01-01&to=2100-01-01', headers=admin).json()['devices']
        assert len(rows) == len(values)
        assert all(r['serial_unknown'] and r['serial'] == '시리얼 불명' for r in rows)
