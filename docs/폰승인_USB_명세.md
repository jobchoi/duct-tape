# 폰 승인 · 일괄 승인 · USB 실행 명세 (2026-12-14)

운영판(v1) 기준 브랜치 `feature/v1-phone-approval` (시작점: 태그 `v1-before-path-split`).
구현은 새 PC 의 Codex, 파이 적용·확인은 파이에서 한다. **운영 적용은 사용자 승인 후.**

## 0. 완료: Tailscale 기기는 키 생략
`Server/models/admin_sessions.py`. `DUCT_ADMIN_TAILNET_USERS`(쉼표 구분 계정)와 Tailscale 이 붙인 `Tailscale-User-Login` 이 같으면 관리자. 환경값이 없으면 기존과 같다. 공개(Funnel) 접속은 계속 키가 필요하다. 시험 완료, 운영 미적용.

## 1. 폰 승인 화면 `/admin/approve`
- 승인 대기 PC 이름 + 요청 시각 + 큰 "승인" 버튼. 5초마다 갱신, 폭 360px 에서 가로 스크롤 없음. 관리 화면에서 링크.
- 기존 API 사용: `GET /api/admin/agents`, `POST /api/admin/agents/{id}/approve`. `agents` 표에 요청 시각이 없으니 추가한다.
- 요청 헤더 `X-Duct-Tape-Request: 1` 필수(없으면 키 생략이 안 됨). 인라인 스크립트·스타일은 CSP 로 막힌다.
- 로그인이 안 된 상태면 키 로그인 링크를 보여 준다.

## 2. 일괄 승인 시간
- 같은 화면에서 30분/1시간/2시간 켜기, 남은 시간 표시, 즉시 끄기. DB 에 저장해 서버를 재시작해도 만료 시각을 지킨다.
- 만료는 서버 시각으로 `POST /api/agent/join` 안에서 판단한다(등록과 같은 트랜잭션). 이미 대기 중인 PC 는 자동 승인하지 않는다.
- **내 USB 에서 온 요청만 자동 승인한다.** 승인된 기기는 제품 키를 받을 수 있고 서버는 공개돼 있어, 시간만으로 열면 모르는 기기도 통과한다. 올바른 USB 코드가 없는 요청은 승인 대기로 남긴다.
- 한 번 켤 때 최대 대수(기본 50)도 둔다.
- 기록: 켠 시각·끈 시각·만료, 승인한 PC·시각·방식(수동/일괄).

## 3. USB 묶음
- 지금 `/download/agent.zip` 에도 서버 주소(`Config/ServerUrl.txt`)가 들어 있다. USB 에 풀어 `InstallAgent.bat` 을 실행하면 승인 요청까지 가는 구조다(코드로만 확인, 실제 PC 미확인).
- 관리 화면에 "USB용 다운로드" 추가(관리자 전용, `duct-tape-usb.zip`): 맨 위에 `DuctTape_시작.bat`(CRLF, `duct-tape-agent\InstallAgent.bat` 호출), `사용법.txt`, 그 아래 기존 묶음 + `Config/UsbCode.txt`.
- USB 코드는 무작위 값. 서버에는 해시만 저장하고 "이전 USB 코드 무효화" 버튼을 둔다. 공개 agent.zip 에는 넣지 않는다.
- `AgentRegistration.ps1`: 코드 파일이 있으면 join 본문에 `usb_code` 추가. `JoinRequest` 는 추가 필드를 거부하므로 선택 필드로 정의한다. 코드가 PC(ProgramData)에 복사되지 않는지 확인한다.
- 서버 주소: 다른 포트로 받아도 학교에서 열리는 공개 주소가 들어가게 `DUCT_PUBLIC_URL` 을 우선하고, 없으면 지금 방식(`request.base_url`).
- PS1 은 UTF-8 BOM + CRLF, Windows PowerShell 5.1 호환.
- 범위 밖(나중): Office·한컴 설치 파일(약 1.1GB)을 USB 에 함께 넣기. 지금은 키 파일이 없으면 USB 에 있어도 서버에서 다시 받으므로 `PrepareAgentMedia.ps1` 도 고쳐야 한다.

## 4. 확인 항목
- 일괄 승인: 켜짐+올바른 코드 → 승인. 꺼짐 / 만료 / 틀린 코드 / 코드 없음 / 무효화된 코드 / 대수 초과 → 대기. 관리자 API 는 키 없이 401.
- 기존 `agent.zip` 과 이미 설치된 PC 의 join·reconnect 가 그대로 동작한다. 공개 ZIP 에 코드가 없다.
- 기존 pytest 중 `test_portal` 9건 실패는 변경 전에도 같았다.
- 실제 Windows PC 에서 USB 더블클릭 → 폰 승인 → 바탕화면 바로가기에서 셋업 시작.

## 5. 합칠 때
- 주소 분리 브랜치 `feature/v1-client-admin-paths` 와 같은 파일(`agent_jobs.py`, `admin.html`)을 고친다. 주소 분리가 먼저 운영에 가면 `/ducttape/admin/approve` 에서도 열리게 한다.
- DB 변경은 추가만 한다(이전 이미지로 되돌려도 동작). `agents` 의 `INSERT ... VALUES` 는 열 개수에 의존하므로, 열을 더하지 말고 별도 표에 저장한다.
- 파이에는 push 권한이 없다. 구현 브랜치를 GitHub 에 올리면 파이에서 받아 시험 컨테이너 확인 → 승인 → 운영 적용.
