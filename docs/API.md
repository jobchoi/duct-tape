# Windows 클라이언트와 서버의 HTTP 계약

기준 코드는 [FastAPI 진입점](../server/Server/server.py), [컨트롤러](../server/Server/controllers/), [모델](../server/Server/models/)이다. 모든 경로는 서버 origin 기준이다. 일반 요청과 응답은 JSON이고 표에서 `—`는 본문이 없음을 뜻한다. `?`는 선택 필드다. 식별자 device_id, request_id, job_id, revision은 UUID다.

## 브라우저와 기존 바로가기

- GET `/`, `/ducttape` → 307 `/ducttape/client`. `/ducttape/`는 FastAPI의 끝 슬래시 정규화를 거친다.
- GET `/ducttape/client`, `/ducttape/admin`, `/ducttape/client/apps`, `/ducttape/admin/apps`, `/ducttape/admin/licenses`, `/ducttape/admin/tools`, `/ducttape/admin/tools/qr`는 HTML을 반환한다.
- 위 일곱 주소에서 `/ducttape`를 뺀 이전 주소는 쿼리를 보존해 307로 이동한다. Location에 fragment를 넣지 않아 브라우저가 기존 바로가기 fragment를 유지한다.
- GET `portal.js`, `dashboard.js`, `dashboard.css`, `applications.js`, `applications.css`, `licenses.js`, `tools.js`는 루트와 `/ducttape/` 아래에서 모두 제공한다. API, ZIP, 공개 파일 경로는 루트에 유지한다.

## 인증

운영 모드(secure)는 역할별 `Authorization: Bearer` 인증을 사용한다. 관리자(A)는 관리자 토큰 또는 로그인 쿠키와 `X-Duct-Tape-Request: 1` 헤더를 사용한다. 아래에서 H는 이 헤더다. 클라이언트(C)와 에이전트(E)는 등록 시 받은 각 역할의 토큰을 쓴다. 읽기(R)는 읽기 토큰 또는 관리자 세션과 H, 보고(W)는 보고 토큰·학교별 보고 토큰·보고 가능한 기기 자격 중 하나를 쓴다. 공개 화면 접근만으로 보호된 데이터를 읽을 수 없다.

개발 모드에서는 관리자 및 읽기 요청에 H, 기기 요청에 `X-Duct-Device-ID`를 사용할 수 있다. 업로드는 별도로 관리자 Bearer를 검사한다. 인증 실패 401, 권한·범위 위반 403, 대상 없음 404, 상태 충돌 409, 입력 검증 422, 저장소 장애 503 등은 `detail`을 반환한다. 자격 증명, 등록 정보, 제품 키는 기록하지 않는다.

| 메서드와 경로 | 인증 및 입력 | 응답 |
|---|---|---|
| POST /api/admin/session | H, token | authenticated, expires_in, Set-Cookie |
| GET /api/admin/session | A | authenticated |
| DELETE /api/admin/session | H | authenticated=false, 쿠키 삭제 |
| GET /api/config | 공개 | auth_mode, agent_download, media(ready, missing, keys_ready, key_reasons), key_reasons, package_version, package_generated_at |
| GET /download/agent.zip | 공개 | 실행 도구 ZIP, 서버 주소와 패키지 버전 포함 |
| GET /files/{path} | 공개 | 저장소 downloads/의 정적 파일 |
| POST /api/upload | 관리자 Bearer, multipart file | id, size |
| POST /api/admin/enrollments | A, — | code, expires_in(600초) |
| POST /api/agent/register | code, device_id, hostname | device_id, agent_token, client_token |
| POST /api/agent/join | device_id, hostname | device_id, approved, auth_mode, secure에서 agent_token, client_token. 개발 모드는 자동 승인 |
| POST /api/admin/agents/{device_id}/approve 또는 /revoke | A, — | accepted |
| GET /api/admin/agents | A | agents 배열. 기기 정보와 package_version, update_required |
| POST /api/agent/reconnect | E, — | 기기 정보, client_token, auth_mode |
| GET /api/agent/media | 승인된 E | 배포 매체 ZIP. 불완전한 매체는 409 |

## 작업 및 진행률

기기 정보는 device_id, hostname, approved, last_seen, setup_ready다. 작업은 id, device_id, action, state, created, updated, exit_code, request_id를 담는다. 같은 기기의 request_id로 중복 요청을 구별한다. 설치 키가 부족한 대기 작업은 blocked_key_missing과 key_reasons로 표시될 수 있다.

| 메서드와 경로 | 인증 및 입력 | 응답 |
|---|---|---|
| GET /api/admin/deploy-readiness | A, 쿼리 minutes(1~1440, 기본 2) | ready, reasons, minutes, queued, running, interrupted, active_agents, active_job_agents, unknown_active_job_agents |
| GET /api/admin/jobs | A | jobs |
| GET /api/client/jobs 또는 /api/agent/status | 각각 C, E | 기기 정보, jobs |
| POST /api/client/jobs 또는 /api/admin/jobs | C 또는 A, action(report-test 또는 deploy), request_id. 관리자는 device_id 추가 | 작업, key_reasons |
| POST /api/agent/claim | E, setup_ready?, protocol_version?(1 또는 2), package_version?, active_job? | job(작업 또는 null) |
| POST /api/agent/jobs/{job_id} | E, state(running, succeeded, failed, interrupted), exit_code? | accepted |
| POST /api/admin/jobs/{job_id}/resolve | A, — | accepted |
| POST /api/agent/jobs/{job_id}/progress | E, events 배열 1~32개 | accepted |
| GET /api/admin/jobs/{job_id}/progress 또는 /api/client/jobs/{job_id}/progress | A 또는 C, 쿼리 after(기본 -1) | legacy, job, has_more, events(각 항목에 received, label 추가) |

진행 이벤트는 sequence, phase, status와 선택 필드 module, application_id, current, total, unit(bytes, items, steps)을 사용한다. phase는 starting, media_ready, download, extract, prepare, report, module, application, complete, error 중 하나다. status는 started, progress, completed, failed 중 하나다.

## 제품 키 관리

app은 office 또는 hancom이다. 관리자 목록은 revisions(id, app, label, note, masked, status, created, active), audit, usage, retention, minimum_verified_retained를 포함한다. 관리자 조회에는 평문이 없다.

| 메서드와 경로 | 인증 및 입력 | 응답 |
|---|---|---|
| GET /api/admin/licenses | A | 관리자 목록 |
| POST /api/admin/licenses/{app} | A와 H, key, label, note? | id |
| POST /api/admin/licenses/{app}/{revision} | A와 H, action(apply, restore, verify, fail), confirmed=true | 갱신된 관리자 목록 |
| GET /api/agent/licenses | 승인된 E | keys 배열(app, key). 사용 이력 기록 |

배포가 대기·실행·중단 상태이거나 이력 상태가 변경 조건에 맞지 않으면 409다. 정상 키 복구가 필요한 에이전트 동기화도 409다. [운영 안내](PRODUCT_KEY_MANAGEMENT.md)를 참고한다.

## 애플리케이션과 관리 도구

| 메서드와 경로 | 인증 및 입력 | 응답 |
|---|---|---|
| GET /api/admin/applications 또는 /api/client/applications | A 또는 C | applications, features. 관리자에게 enrollment_config 추가 |
| POST /api/admin/applications | A, multipart manifest(JSON 문자열), package(ZIP) | 앱 정의와 sha256, size, published |
| POST /api/admin/applications/import-argos | A, — | 가져온 앱 정의와 sha256, size, published |
| PUT /api/admin/applications/{app_id}/{version} | A, published, reviewed? | published |
| GET /api/admin/mdm/registration 또는 /api/client/mdm/registration | A 또는 C | configured, 설정 시 server_url, email, username, password. no-store |
| GET /api/admin/mdm/{version}/package 또는 /api/client/mdm/{version}/package | A 또는 C | ArgosMDM ZIP |
| POST /api/client/application-jobs 또는 /api/admin/agents/{device_id}/application-jobs | C 또는 A, request_id, applications 배열(id, version) 1~16개 | install-apps 작업 |
| GET /api/agent/jobs/{job_id}/application-plan | E | schema_version=2, applications |
| GET /api/agent/jobs/{job_id}/applications/{app_id}/package | E | 해당 앱 ZIP |
| POST /api/agent/jobs/{job_id}/applications/{app_id}/result | E, status(installed, already_installed, failed), exit_code, verified, reboot_required, enrollment(required, not_required), error_code? | accepted |
| GET /api/admin/application-results 또는 /api/client/application-results | A 또는 C | jobs, results |
| GET /api/admin/features | A | features |
| PUT /api/admin/features/{key} | A, enabled | features |
| POST /api/admin/tools/qr | A, value | matrix(불리언 2차원 배열) |

앱 정의는 schema_version(2), id, name, version, installer, product_code, enrollment?를 사용한다. 클라이언트 목록은 게시 여부와 기능 설정에 따라 제한된다.

## 상태 보고

- POST `/api/report` (W)는 grade, device_id, report_id, hostname, office, hancom, stage, status, observed_at(시간대 포함)을 받는다. 선택 필드는 school_code, serial, model, mac, error_code, installer_exit_code, reboot_required, package_version이다. 학교와 기기 범위가 인증 정보와 일치해야 한다. 결과는 accepted, updated다.
- office와 hancom은 확인 전, 설치 필요, 설치 중, 정상, 오류 중 하나다. stage는 Preflight 또는 01~06, status는 running, completed, failed 중 하나다.
- GET `/api/devices` (R)는 devices 배열에 각 보고와 received_at을 담는다. GET `/api/outbox` (R)는 groups(state, last_error, count)와 worker_error를 반환한다.
