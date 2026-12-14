# Windows 클라이언트와 FastAPI의 HTTP 계약

[서버 진입점](../server/Server/server.py), [컨트롤러](../server/Server/controllers/), [요청 모델](../server/Server/models/) 기준이다. 별도 표시가 없으면 본문과 응답은 JSON이고 성공은 200이다. 표의 —는 본문 없음, ?는 선택 필드다. device_id, request_id, job_id, report_id는 UUID다.

## 인증

- 기본 secure 모드에서 에이전트와 클라이언트는 각각 agent_token과 client_token을 Authorization 헤더의 Bearer 방식으로 보낸다. 두 역할은 해당 PC에만 접근한다.
- 관리자는 관리자 Bearer 또는 로그인 시 발급된 duct_admin_session 쿠키와 X-Duct-Tape-Request 헤더(값 1)를 사용한다. 쿠키는 HttpOnly, SameSite Strict이며 HTTPS에서 Secure가 설정된다. 조회 권한은 조회용 Bearer 또는 같은 관리자 세션으로 확인한다.
- development에서는 등록된 UUID를 X-Duct-Device-ID에 넣고 X-Duct-Tape-Request를 1로 설정하면 기기 인증을 대신한다. 관리·조회 요청은 후자만으로 가능하다. 로그인과 파일 업로드는 별도 인증을 유지한다.
- 보고는 공용 보고용 Bearer, 학교별 보고용 Bearer 또는 승인된 에이전트 Bearer를 받는다. 학교별 인증일 때만 일치하는 school_code를 넣는다. 기기 인증 시 본문의 device_id가 일치해야 한다.

## 연결 및 배포 파일

| 메서드와 경로 | 인증 | 요청 | 응답 |
|---|---|---|---|
| GET /api/config | 공개 | — | auth_mode, agent_download, media {ready, missing} |
| GET /download/agent.zip | 공개 | — | 실행 도구 ZIP |
| POST /api/agent/join | 공개 | device_id, hostname | device_id, approved, auth_mode, agent_token, client_token. development에서는 자동 승인하고 토큰 필드를 생략 |
| POST /api/admin/enrollments | 관리자 | — | code, expires_in(600초) |
| POST /api/agent/register | 등록 코드 | code, device_id, hostname | device_id, agent_token, client_token |
| POST /api/admin/agents/{device_id}/approve | 관리자 | — | accepted |
| POST /api/admin/agents/{device_id}/revoke | 관리자 | — | accepted |
| GET /api/admin/agents | 관리자 | — | agents 배열 |
| POST /api/agent/reconnect | 에이전트 | — | 기기 필드와 client_token, auth_mode |
| GET /api/agent/media | 승인된 에이전트 | — | deployment-media.zip |
| POST /api/upload | 관리자 Bearer 전용 | multipart/form-data의 file, 최대 100 MiB | id, size(바이트) |

기기 필드는 device_id, hostname, approved, last_seen, setup_ready다. hostname은 1~160자다.

## 작업

| 메서드와 경로 | 인증 | 요청 | 응답 |
|---|---|---|---|
| GET /api/client/jobs | 클라이언트 | — | 기기 필드와 jobs 배열 |
| GET /api/agent/status | 에이전트 | — | 기기 필드와 jobs 배열 |
| GET /api/admin/jobs | 관리자 | — | jobs 배열 |
| POST /api/client/jobs | 클라이언트 | action, request_id | 작업 객체 |
| POST /api/admin/jobs | 관리자 | device_id, action, request_id | 작업 객체 |
| POST /api/agent/claim | 에이전트 | 본문 생략 가능, setup_ready? (불리언) | job(작업 객체 또는 null) |
| POST /api/agent/jobs/{job_id} | 에이전트 | state, exit_code? | accepted |
| POST /api/admin/jobs/{job_id}/resolve | 관리자 | — | accepted |
| POST /api/agent/jobs/{job_id}/progress | 에이전트 | events 배열(1~32개) | accepted |
| GET /api/client/jobs/{job_id}/progress | 클라이언트 | 쿼리 after? | 진행 상황 |
| GET /api/admin/jobs/{job_id}/progress | 관리자 | 쿼리 after? | 진행 상황 |

- 작업 객체는 id, device_id, action, request_id, state, created, updated, exit_code를 담는다. action은 report-test 또는 deploy다. 같은 PC에서 같은 작업을 재시도할 때 request_id를 유지한다. 목록은 최신 100개까지 반환한다.
- queued 작업을 가져오면 running이 된다. 갱신 시 running과 interrupted는 종료 코드 없이, succeeded는 0, failed는 양의 32비트 부호 없는 종료 코드와 함께 보낸다. 관리자는 interrupted를 실패로 정리할 수 있다. 등록 취소 시 대기 작업은 cancelled가 된다.
- 이벤트에는 sequence(1~1000000), phase(starting, media_ready, download, extract, prepare, report, module, complete, error), status(started, progress, completed, failed)가 필요하다. module 단계에만 등록된 모듈 파일명 module이 필수다. current? 또는 total?이 있으면 unit(bytes, items, steps)이 필요하다. current는 0 이상, total은 1 이상이고 current가 total을 넘을 수 없다.
- 진행 상황은 job, events, has_more, legacy를 반환한다. after는 기본 -1이며 이보다 큰 sequence를 최대 500개 반환한다. 각 이벤트에 received와 label이 추가된다. legacy는 기존 보고에서 얻은 label, status, received 또는 null이다.

## 보고 및 세션

| 메서드와 경로 | 인증 | 요청 | 응답 |
|---|---|---|---|
| POST /api/report | 보고 | 아래 보고 객체 | accepted, updated |
| GET /api/devices | 조회 | — | devices 배열. 최신 보고에 received_at, 학교 보고에는 school_type과 schema_version도 포함 |
| GET /api/outbox | 조회 | — | groups 배열(state, last_error, count), worker_error |
| POST /api/admin/session | X-Duct-Tape-Request 값 1 | token | authenticated, expires_in, Set-Cookie |
| GET /api/admin/session | 관리자 | — | authenticated |
| DELETE /api/admin/session | X-Duct-Tape-Request 값 1 | — | authenticated(false), 쿠키 삭제 |

보고에는 device_id, report_id, hostname, grade(1~6, 학교별 인증 시 초등 외 1~3), office와 hancom(확인 전, 설치 필요, 설치 중, 정상, 오류), stage(Preflight 또는 01~06 문자열), status(running, completed, failed), observed_at(시간대 포함, 서버보다 최대 5분 앞선 시각)이 필요하다. 선택 필드는 school_code, serial, model, mac, error_code, installer_exit_code, reboot_required다. 중복 또는 과거 보고는 수락해도 최신 상태를 갱신하지 않을 수 있다.

## 화면과 오류

공개 GET /는 /client로 307 이동한다. /client와 /admin은 HTML, /portal.js와 /dashboard.js는 JavaScript, /dashboard.css는 CSS다. /files/{path}는 downloads 아래 정적 파일을 제공한다.

API 오류는 일반적으로 detail을 반환한다. 401은 인증 실패, 403은 권한·범위 불일치, 404는 대상 없음, 409는 작업 충돌·매체 미준비·중복 연결, 413은 업로드 한도 초과, 422는 입력 검증 실패, 503은 관리자 설정 누락 또는 저장소 오류를 나타낸다.
