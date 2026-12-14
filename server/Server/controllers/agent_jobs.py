"""HTTP controllers: roles are separate from the read-only monitoring token."""
import secrets
from uuid import UUID
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, Request, Response, Query
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.security import HTTPBearer
from starlette.background import BackgroundTask
from server.Server.controllers.paths import BASE, keep_old_address
from server.Server.models.agent_jobs import Enrollment, JobRequest, AdminJobRequest, JobUpdate, AdminLogin, JoinRequest, AgentHeartbeat
from server.Server.models.admin_sessions import HEADER
from server.Server.models.job_progress import ProgressBatch
from server.Server.models.agent_package import build as build_agent_package, package_version
from datetime import datetime, timezone



def router(store, admin_token, sessions, policy, root, media, applications=None, features=None):
    routes = APIRouter()
    bearer = HTTPBearer(auto_error=False)

    client_root = root.parent / 'client'

    def token(credentials):
        if credentials is None:
            raise HTTPException(401, 'Unauthorized')
        return credentials.credentials

    def admin(request: Request, credentials=Depends(bearer)):
        if policy.development:
            if request.headers.get(HEADER) != '1':
                raise HTTPException(403, 'Same-origin request required')
            return
        if not admin_token:
            raise HTTPException(503, 'Set DUCT_ADMIN_TOKEN to enable job administration')
        if sessions.authenticated(request):
            return
        if not secrets.compare_digest(token(credentials).encode(), admin_token.encode()):
            raise HTTPException(401, 'Unauthorized')

    def device(role, credentials, request):
        if policy.development and request.headers.get('X-Duct-Device-ID'):
            return policy.device(request, store)
        try:
            return store.authenticate(token(credentials), role)
        except PermissionError:
            raise HTTPException(401, 'Unauthorized') from None

    def client(request: Request, credentials=Depends(bearer)):
        return device('client', credentials, request)

    def agent(request: Request, credentials=Depends(bearer)):
        return device('agent', credentials, request)

    def key_reasons():
        return media.licenses.key_reasons(media.applications)

    def enqueue(device_id, body):
        try:
            job = store.enqueue(device_id, body.action, str(body.request_id), media.manifest()['ready'])
            return job | {'key_reasons': key_reasons() if body.action == 'deploy' else []}
        except ValueError as exc:
            raise HTTPException(409, str(exc) if '키 ' in str(exc) else '설치 매체를 준비하세요: ' + str(exc)) from None
        except PermissionError:
            raise HTTPException(403, 'Administrator approval required') from None
        except LookupError:
            raise HTTPException(404, 'Unknown device') from None
        except FileExistsError:
            raise HTTPException(409, 'A job is already pending or request conflicts') from None

    def visible_jobs(device_id=None):
        jobs = store.jobs(device_id)
        reasons = key_reasons()
        if reasons:
            readiness = {agent['device_id']: agent['setup_ready'] for agent in store.agents()}
            for job in jobs:
                if job['state'] == 'queued' and job['action'] == 'deploy' and not readiness.get(job['device_id'], False):
                    job.update(state='blocked_key_missing', key_reasons=reasons)
        return jobs

    @routes.post('/api/admin/session')
    def login(body: AdminLogin, request: Request, response: Response):
        if request.headers.get(HEADER) != '1':
            raise HTTPException(403, 'Same-origin request required')
        if not admin_token:
            raise HTTPException(503, 'Administrator access is not configured')
        if not secrets.compare_digest(body.token.encode(), admin_token.encode()):
            raise HTTPException(401, 'Unauthorized')
        sessions.revoke(request)
        response.set_cookie(sessions.cookie, sessions.issue(), max_age=sessions.lifetime,
                            httponly=True, secure=request.url.scheme == 'https',
                            samesite='strict', path='/')
        return {'authenticated': True, 'expires_in': sessions.lifetime}

    @routes.get('/api/admin/session', dependencies=[Depends(admin)])
    def session():
        return {'authenticated': True}

    @routes.delete('/api/admin/session')
    def logout(request: Request, response: Response):
        if request.headers.get(HEADER) != '1':
            raise HTTPException(403, 'Same-origin request required')
        sessions.revoke(request)
        response.delete_cookie(sessions.cookie, path='/')
        return {'authenticated': False}

    @routes.post('/api/admin/enrollments', dependencies=[Depends(admin)])
    def enrollment():
        return {'code': store.enrollment(), 'expires_in': 600}

    @routes.post('/api/agent/register')
    def register(body: Enrollment):
        try:
            return store.register(body.code, str(body.device_id), body.hostname)
        except PermissionError:
            raise HTTPException(401, 'Invalid or expired enrollment') from None
        except FileExistsError:
            raise HTTPException(409, 'Device already registered') from None

    @routes.get('/api/config')
    def configuration():
        return {'auth_mode': policy.mode, 'agent_download': '/download/agent.zip', 'media': media.manifest(), 'key_reasons': key_reasons(), 'package_version': package_version(client_root), 'package_generated_at': datetime.now(timezone.utc).isoformat()}

    @routes.get('/download/agent.zip')
    def download(request: Request):
        package = build_agent_package(client_root, str(request.base_url).rstrip('/'))
        return Response(package, media_type='application/zip',
                        headers={'Content-Disposition': 'attachment; filename="duct-tape-agent.zip"'})

    @routes.get('/api/agent/media')
    def download_media(device_id=Depends(agent)):
        if not store.info(device_id)['approved']:
            raise HTTPException(403, 'Administrator approval required')
        try:
            path = media.build()
        except FileNotFoundError:
            raise HTTPException(409, 'Server deployment media is incomplete') from None
        except ValueError:
            raise HTTPException(409, 'Invalid deployment source') from None
        return FileResponse(path, media_type='application/zip', filename='deployment-media.zip',
                            background=BackgroundTask(path.unlink, missing_ok=True))

    @routes.post('/api/agent/join')
    def join(body: JoinRequest):
        try:
            result = store.join(str(body.device_id), body.hostname)
        except FileExistsError:
            if not policy.development:
                raise HTTPException(409, 'Device already connected') from None
            result = {'device_id': str(body.device_id)}
        if policy.development:
            store.approve(str(body.device_id))
            return {'device_id': str(body.device_id), 'approved': True, 'auth_mode': policy.mode}
        return result | {'auth_mode': policy.mode}

    @routes.post('/api/admin/agents/{device_id}/approve', dependencies=[Depends(admin)])
    def approve(device_id: UUID):
        try:
            store.approve(str(device_id))
        except LookupError:
            raise HTTPException(404, 'Unknown device') from None
        return {'accepted': True}

    @routes.get('/api/admin/agents', dependencies=[Depends(admin)])
    def agents():
        current = package_version(client_root)
        return {'agents': [a | {'update_required': a['package_version'] != current} for a in store.agents()]}

    @routes.get('/api/admin/deploy-readiness', dependencies=[Depends(admin)])
    def deploy_readiness(minutes: int = Query(default=2, ge=1, le=1440)):
        return store.readiness(minutes)

    @routes.get('/api/admin/jobs', dependencies=[Depends(admin)])
    def jobs():
        return {'jobs': visible_jobs()}

    @routes.post('/api/admin/jobs', dependencies=[Depends(admin)])
    def request(body: AdminJobRequest):
        return enqueue(str(body.device_id), body)

    @routes.get('/api/client/jobs')
    def client_jobs(device_id=Depends(client)):
        return store.info(device_id) | {'jobs': visible_jobs(device_id)}

    @routes.post('/api/client/jobs')
    def client_request(body: JobRequest, device_id=Depends(client)):
        return enqueue(device_id, body)

    @routes.get('/api/agent/status')
    def agent_status(device_id=Depends(agent)):
        return store.info(device_id) | {'jobs': visible_jobs(device_id)}

    @routes.post('/api/agent/reconnect')
    def reconnect(device_id=Depends(agent)):
        try:
            client_token = store.reconnect(device_id)
        except FileExistsError:
            raise HTTPException(409, 'Inspect active work before repairing this agent') from None
        return store.info(device_id) | {'client_token': client_token, 'auth_mode': policy.mode}

    @routes.post('/api/agent/claim')
    def claim(body: AgentHeartbeat = AgentHeartbeat(), device_id=Depends(agent)):
        media.licenses.ensure()
        return {'job': store.claim(device_id, body.setup_ready, body.protocol_version, body.package_version, body.active_job, lambda db: media.licenses.key_reasons(media.applications, db))}

    @routes.post('/api/agent/jobs/{job_id}/progress')
    def report_progress(job_id: UUID, body: ProgressBatch, device_id=Depends(agent)):
        try:
            store.append_progress(device_id,str(job_id),[e.model_dump(exclude_none=True) for e in body.events])
        except LookupError:
            raise HTTPException(404,'Unknown job') from None
        except FileExistsError:
            raise HTTPException(409,'Progress sequence or job state conflict') from None
        return {'accepted':True}

    @routes.get('/api/admin/jobs/{job_id}/progress',dependencies=[Depends(admin)])
    def admin_progress(job_id: UUID, after: int = Query(default=-1,ge=-1)):
        try:return store.progress(str(job_id),after=after)
        except LookupError:raise HTTPException(404,'Unknown job') from None

    @routes.get('/api/client/jobs/{job_id}/progress')
    def client_progress(job_id: UUID,after: int = Query(default=-1,ge=-1),device_id=Depends(client)):
        try:return store.progress(str(job_id),device_id,after)
        except LookupError:raise HTTPException(404,'Unknown job') from None

    @routes.post('/api/agent/jobs/{job_id}')
    def update(job_id: UUID, body: JobUpdate, device_id=Depends(agent)):
        try:
            store.update(device_id, str(job_id), body.state, body.exit_code)
        except LookupError:
            raise HTTPException(404, 'Unknown job') from None
        except FileExistsError:
            raise HTTPException(409, 'Invalid job transition') from None
        return {'accepted': True}

    @routes.post('/api/admin/jobs/{job_id}/resolve', dependencies=[Depends(admin)])
    def resolve(job_id: UUID):
        try:
            store.resolve(str(job_id))
        except FileExistsError:
            raise HTTPException(409, 'Only interrupted jobs can be resolved') from None
        return {'accepted': True}

    @routes.post('/api/admin/agents/{device_id}/revoke', dependencies=[Depends(admin)])
    def revoke(device_id: UUID):
        try:
            store.revoke(str(device_id))
        except FileExistsError:
            raise HTTPException(409, 'Inspect and resolve active jobs before revoking') from None
        return {'accepted': True}

    views = Path(__file__).resolve().parents[1] / 'views'
    @routes.get('/')
    @routes.get(BASE)
    def home():
        return RedirectResponse(BASE + '/client', status_code=307)

    keep_old_address(routes, '/client')
    keep_old_address(routes, '/admin')

    @routes.get(BASE + '/client')
    def client_page():
        return FileResponse(views / 'client.html')

    @routes.get(BASE + '/admin')
    def admin_page():
        return FileResponse(views / 'admin.html')

    @routes.get('/portal.js')
    @routes.get(BASE + '/portal.js')
    def javascript():
        return FileResponse(views / 'portal.js', media_type='text/javascript')

    if applications is not None:
        from server.Server.controllers.applications import router as application_router
        routes.include_router(application_router(store, applications, admin, client, agent, root, features))
    if features is not None:
        from server.Server.controllers.tools import router as tools_router
        routes.include_router(tools_router(features, admin, root))
    from server.Server.models.license_history import LicenseHistory
    from server.Server.controllers.licenses import router as license_router
    media.licenses = LicenseHistory(store, media.root)
    routes.include_router(license_router(media.licenses, admin, agent, store, root))
    return routes
