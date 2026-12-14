"""Persistent device credentials and finite, non-replayed deployment jobs."""
from contextlib import closing
import json
from datetime import datetime
import hashlib
import secrets
import sqlite3
from Server.database import connect as connect_database
import time
from uuid import uuid4, UUID
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator
from Server.models.job_progress import label


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


class JobStore:
    def __init__(self, database):
        self.database = database

    def connect(self):
        db = connect_database(self.database, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    def initialize(self):
        with closing(self.connect()) as db, db:
            db.executescript('''
            CREATE TABLE IF NOT EXISTS agent_enrollment (
                code_hash TEXT PRIMARY KEY, expires REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS agents (
                device_id TEXT PRIMARY KEY, hostname TEXT NOT NULL,
                agent_hash TEXT NOT NULL UNIQUE, client_hash TEXT NOT NULL UNIQUE,
                last_seen REAL NOT NULL DEFAULT 0);
            CREATE TABLE IF NOT EXISTS usb_codes (
                code_hash TEXT PRIMARY KEY, owner TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS approval_windows (
                id INTEGER PRIMARY KEY, owner TEXT NOT NULL, started REAL NOT NULL,
                expires REAL NOT NULL, stopped REAL, capacity INTEGER NOT NULL,
                used INTEGER NOT NULL DEFAULT 0);
            CREATE UNIQUE INDEX IF NOT EXISTS current_window
                ON approval_windows(owner) WHERE stopped IS NULL;
            CREATE TABLE IF NOT EXISTS approval_requests (
                id INTEGER PRIMARY KEY, device_id TEXT NOT NULL, hostname TEXT NOT NULL,
                requested_at REAL, approved_at REAL, method TEXT, window_id INTEGER);
            CREATE INDEX IF NOT EXISTS request_device ON approval_requests(device_id, id);
            CREATE TABLE IF NOT EXISTS agent_jobs (
                id TEXT PRIMARY KEY, device_id TEXT NOT NULL, action TEXT NOT NULL,
                state TEXT NOT NULL, created REAL NOT NULL, updated REAL NOT NULL,
                exit_code INTEGER, request_id TEXT NOT NULL,
                UNIQUE(device_id, request_id));
            CREATE TABLE IF NOT EXISTS job_progress (
                job_id TEXT NOT NULL, sequence INTEGER NOT NULL, payload TEXT NOT NULL,
                received REAL NOT NULL, PRIMARY KEY(job_id,sequence));
            ''')
            columns = {row[1] for row in db.execute('PRAGMA table_info(agents)')}
            if 'approved' not in columns:
                db.execute('ALTER TABLE agents ADD COLUMN approved INTEGER NOT NULL DEFAULT 1')
            if 'setup_ready' not in columns:
                db.execute('ALTER TABLE agents ADD COLUMN setup_ready INTEGER NOT NULL DEFAULT 1')

    def enrollment(self):
        code = secrets.token_urlsafe(32)
        with closing(self.connect()) as db, db:
            db.execute('DELETE FROM agent_enrollment WHERE expires < ?', (time.time(),))
            db.execute('INSERT INTO agent_enrollment VALUES (?,?)', (digest(code), time.time()+600))
        return code

    def register(self, code, device_id, hostname):
        agent, client = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        with closing(self.connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT expires FROM agent_enrollment WHERE code_hash=?', (digest(code),)).fetchone()
            if not row or row['expires'] < time.time():
                raise PermissionError
            if db.execute('SELECT 1 FROM agents WHERE device_id=?', (device_id,)).fetchone():
                raise FileExistsError
            db.execute('DELETE FROM agent_enrollment WHERE code_hash=?', (digest(code),))
            db.execute('INSERT INTO agents VALUES (?,?,?,?,?,1,1)',
                       (device_id, hostname, digest(agent), digest(client), time.time()))
        return dict(agent_token=agent, client_token=client, device_id=device_id)

    def authenticate(self, token, role):
        column = 'agent_hash' if role == 'agent' else 'client_hash'
        with closing(self.connect()) as db:
            row = db.execute(f'SELECT device_id FROM agents WHERE {column}=?', (digest(token),)).fetchone()
        if not row:
            raise PermissionError
        return row['device_id']

    def issue_usb(self, owner):
        code = secrets.token_urlsafe(32)
        with closing(self.connect()) as db, db:
            db.execute('INSERT INTO usb_codes VALUES (?,?)', (digest(code), owner))
        return code

    def invalidate_usb(self, owner):
        with closing(self.connect()) as db, db:
            db.execute('DELETE FROM usb_codes WHERE owner=?', (owner,))

    def set_window(self, owner, minutes, capacity=50):
        with closing(self.connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            now = time.time()
            db.execute('''UPDATE approval_windows SET stopped=min(?,expires)
                          WHERE owner=? AND stopped IS NULL''', (now, owner))
            if minutes:
                db.execute('''INSERT INTO approval_windows(owner,started,expires,capacity)
                              VALUES (?,?,?,?)''', (owner, now, now + minutes*60, capacity))

    def window(self, owner):
        with closing(self.connect()) as db:
            now = time.time()
            row = db.execute('''SELECT expires,used,capacity FROM approval_windows
                                WHERE owner=? AND stopped IS NULL AND expires>?''',
                             (owner, now)).fetchone()
            return dict(row, remaining=row['expires']-now) if row else None

    def join(self, device_id, hostname, usb_code=None):
        agent, client = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        with closing(self.connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute('SELECT 1 FROM agents WHERE device_id=?', (device_id,)).fetchone():
                raise FileExistsError
            now = time.time()
            window = None
            if usb_code:
                window = db.execute('''SELECT id FROM approval_windows JOIN usb_codes USING(owner)
                    WHERE code_hash=? AND stopped IS NULL AND expires>? AND used<capacity''',
                    (digest(usb_code), now)).fetchone()
            if window:
                db.execute('UPDATE approval_windows SET used=used+1 WHERE id=?', (window['id'],))
            db.execute('INSERT INTO agents VALUES (?,?,?,?,?,?,0)',
                       (device_id, hostname, digest(agent), digest(client), now, bool(window)))
            db.execute('''INSERT INTO approval_requests
                (device_id,hostname,requested_at,approved_at,method,window_id) VALUES (?,?,?,?,?,?)''',
                (device_id, hostname, now, now if window else None,
                 'batch' if window else None, window['id'] if window else None))
        return dict(agent_token=agent, client_token=client, device_id=device_id, approved=bool(window))

    def info(self, device_id):
        with closing(self.connect()) as db:
            row = db.execute('SELECT device_id, hostname, approved, last_seen, setup_ready FROM agents WHERE device_id=?', (device_id,)).fetchone()
        if not row:
            raise LookupError
        return dict(row)

    def approve(self, device_id):
        with closing(self.connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT hostname,approved FROM agents WHERE device_id=?', (device_id,)).fetchone()
            if not row:
                raise LookupError
            if row['approved']:
                return
            db.execute('UPDATE agents SET approved=1 WHERE device_id=?', (device_id,))
            now = time.time()
            changed = db.execute("""UPDATE approval_requests SET approved_at=?, method='manual'
                          WHERE id=(SELECT max(id) FROM approval_requests WHERE device_id=?)""",
                       (now, device_id))
            if not changed.rowcount:  # Pending before request timestamps were introduced.
                db.execute("""INSERT INTO approval_requests(device_id,hostname,approved_at,method)
                              VALUES (?,?,?,'manual')""", (device_id, row['hostname'], now))

    def report_identity(self, token):
        identity = self.authenticate(token, 'agent')
        if not self.info(identity)['approved']:
            raise PermissionError
        return identity

    @staticmethod
    def expire(db):
        # Never retry a possibly started installer after a lost agent connection.
        db.execute("UPDATE agent_jobs SET state='interrupted', updated=? WHERE state='running' AND updated < ?",
                   (time.time(), time.time()-120))

    def agents(self):
        with closing(self.connect()) as db:
            return [dict(row) for row in db.execute('''SELECT device_id, hostname, last_seen, approved, setup_ready,
                (SELECT requested_at FROM approval_requests WHERE device_id=agents.device_id
                 ORDER BY id DESC LIMIT 1) AS requested_at FROM agents ORDER BY hostname''')]

    def jobs(self, device_id=None):
        with closing(self.connect()) as db, db:
            self.expire(db)
            where, args = (' WHERE device_id=?', (device_id,)) if device_id else ('', ())
            return [dict(row) for row in db.execute('SELECT * FROM agent_jobs'+where+' ORDER BY created DESC LIMIT 100', args)]

    def enqueue(self, device_id, action, request_id, server_media_ready=False):
        with closing(self.connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            self.expire(db)
            identity = db.execute('SELECT approved, setup_ready FROM agents WHERE device_id=?', (device_id,)).fetchone()
            if not identity:
                raise LookupError
            if not identity['approved']:
                raise PermissionError
            if action == 'deploy' and not (identity['setup_ready'] or server_media_ready):
                raise ValueError('Setup media missing')
            old = db.execute('SELECT * FROM agent_jobs WHERE device_id=? AND request_id=?', (device_id, request_id)).fetchone()
            if old:
                if old['action'] != action:
                    raise FileExistsError
                return dict(old)
            if db.execute("SELECT 1 FROM agent_jobs WHERE device_id=? AND state IN ('queued','running','interrupted')", (device_id,)).fetchone():
                raise FileExistsError
            now, job_id = time.time(), str(uuid4())
            db.execute('INSERT INTO agent_jobs VALUES (?,?,?,?,?,?,?,?)',
                       (job_id, device_id, action, 'queued', now, now, None, request_id))
            db.execute('INSERT INTO job_progress VALUES (?,?,?,?)', (job_id,0,json.dumps({'phase':'queued','status':'completed'}),now))
            return dict(db.execute('SELECT * FROM agent_jobs WHERE id=?', (job_id,)).fetchone())

    def claim(self, device_id, setup_ready=None):
        with closing(self.connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            self.expire(db)
            if setup_ready is not None:
                db.execute('UPDATE agents SET setup_ready=? WHERE device_id=?', (int(setup_ready), device_id))
            db.execute('UPDATE agents SET last_seen=? WHERE device_id=?', (time.time(), device_id))
            if not db.execute('SELECT 1 FROM agents WHERE device_id=? AND approved=1', (device_id,)).fetchone():
                return None
            row = db.execute("SELECT * FROM agent_jobs WHERE device_id=? AND state='queued' ORDER BY created LIMIT 1", (device_id,)).fetchone()
            if not row:
                return None
            db.execute("UPDATE agent_jobs SET state='running', updated=? WHERE id=?", (time.time(), row['id']))
            return dict(row) | {'state': 'running'}

    def update(self, device_id, job_id, state, exit_code):
        with closing(self.connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT * FROM agent_jobs WHERE id=? AND device_id=?', (job_id, device_id)).fetchone()
            if not row:
                raise LookupError
            if row['state'] == state and state != 'running':
                if row['exit_code'] != exit_code:
                    raise FileExistsError
                return
            if row['state'] not in ('running', 'interrupted'):
                raise FileExistsError
            db.execute('UPDATE agent_jobs SET state=?, updated=?, exit_code=? WHERE id=?', (state, time.time(), exit_code, job_id))
            db.execute('UPDATE agents SET last_seen=? WHERE device_id=?', (time.time(), device_id))
            if state in ('succeeded','failed'):
                event={'phase':'complete' if state=='succeeded' else 'error','status':'completed' if state=='succeeded' else 'failed'}
                db.execute('INSERT OR IGNORE INTO job_progress VALUES (?,?,?,?)', (job_id,2147483647,json.dumps(event),time.time()))

    def progress(self, job_id, device_id=None, after=-1):
        with closing(self.connect()) as db:
            row=db.execute('SELECT * FROM agent_jobs WHERE id=?', (job_id,)).fetchone()
            if not row or (device_id is not None and row['device_id']!=device_id):
                raise LookupError
            legacy_row=db.execute('SELECT payload,received_at FROM devices WHERE device_id=? ORDER BY received_at DESC LIMIT 1',(row['device_id'],)).fetchone()
            rows=db.execute('SELECT sequence,payload,received FROM job_progress WHERE job_id=? AND sequence>? ORDER BY sequence LIMIT 501', (job_id,after)).fetchall()
        legacy=None
        if legacy_row:
            received=datetime.fromisoformat(legacy_row['received_at'].replace('Z','+00:00')).timestamp()
            payload=json.loads(legacy_row['payload']);stage=payload.get('stage')
            if received>=row['created'] and stage in ('Preflight','01','02','03','04','05','06'):
                from Server.models.job_progress import MODULES
                known={name.split('_',1)[0]:text for name,text in MODULES.items()}
                legacy={'label':known.get(stage,'사전 검사'), 'status':payload.get('status'), 'received':received}
        more=len(rows)>500;rows=rows[:500]
        return {'legacy':legacy, 'job':dict(row), 'has_more':more, 'events':[dict(json.loads(r['payload']),sequence=r['sequence'],received=r['received'],label=label(json.loads(r['payload']))) for r in rows]}

    def append_progress(self, device_id, job_id, events):
        with closing(self.connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            job=db.execute('SELECT state FROM agent_jobs WHERE id=? AND device_id=?', (job_id,device_id)).fetchone()
            if not job:raise LookupError
            for event in events:
                sequence=event['sequence'];payload=json.dumps(event,sort_keys=True)
                old=db.execute('SELECT payload FROM job_progress WHERE job_id=? AND sequence=?', (job_id,sequence)).fetchone()
                if old:
                    if old['payload']!=payload:raise FileExistsError
                    continue
                if job['state'] not in ('running','interrupted'):raise FileExistsError
                db.execute('INSERT INTO job_progress VALUES (?,?,?,?)', (job_id,sequence,payload,time.time()))
            db.execute('UPDATE agents SET last_seen=? WHERE device_id=?', (time.time(),device_id))
            db.execute("UPDATE agent_jobs SET updated=? WHERE id=? AND state='running'", (time.time(),job_id))

    def reconnect(self, device_id):
        client = secrets.token_urlsafe(32)
        with closing(self.connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute("SELECT 1 FROM agent_jobs WHERE device_id=? AND state IN ('queued','running','interrupted')", (device_id,)).fetchone():
                raise FileExistsError
            if not db.execute('UPDATE agents SET client_hash=?, last_seen=? WHERE device_id=?',
                              (digest(client), time.time(), device_id)).rowcount:
                raise LookupError
        return client

    def resolve(self, job_id):
        with closing(self.connect()) as db, db:
            changed = db.execute("UPDATE agent_jobs SET state='failed', exit_code=1, updated=? WHERE id=? AND state='interrupted'", (time.time(), job_id)).rowcount
            if not changed:
                raise FileExistsError

    def revoke(self, device_id):
        with closing(self.connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute("SELECT 1 FROM agent_jobs WHERE device_id=? AND state IN ('running','interrupted')", (device_id,)).fetchone():
                raise FileExistsError
            db.execute("UPDATE agent_jobs SET state='cancelled', updated=? WHERE device_id=? AND state='queued'", (time.time(), device_id))
            db.execute('DELETE FROM agents WHERE device_id=?', (device_id,))


class StrictModel(BaseModel):
    model_config = ConfigDict(extra='forbid')


class Enrollment(StrictModel):
    code: str = Field(min_length=32, max_length=128)
    device_id: UUID
    hostname: str = Field(min_length=1, max_length=160)


class JobRequest(StrictModel):
    action: Literal['report-test', 'deploy']
    request_id: UUID


class AdminJobRequest(JobRequest):
    device_id: UUID


class JobUpdate(StrictModel):
    state: Literal['running', 'succeeded', 'failed', 'interrupted']
    exit_code: int | None = Field(default=None, ge=0, le=4294967295, strict=True)

    @model_validator(mode='after')
    def valid_result(self):
        if ((self.state in ('running', 'interrupted') and self.exit_code is not None)
                or (self.state == 'succeeded' and self.exit_code != 0)
                or (self.state == 'failed' and (self.exit_code is None or self.exit_code == 0))):
            raise ValueError('Invalid result')
        return self


class AdminLogin(StrictModel):
    token: str = Field(min_length=32, max_length=512)


class ApprovalWindow(StrictModel):
    minutes: Literal[30, 60, 120]
    capacity: int = Field(default=50, ge=1, le=2147483647, strict=True)


class JoinRequest(StrictModel):
    usb_code: str | None = None
    device_id: UUID
    hostname: str = Field(min_length=1, max_length=160)


class AgentHeartbeat(StrictModel):
    setup_ready: bool | None = Field(default=None, strict=True)
