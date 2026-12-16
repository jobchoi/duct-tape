# DuctTape 관리자 API

## 날짜별 작업 기기

기존 관리자 세션 또는 관리자 인증이 필요합니다. 개발 모드도 기존 관리자 요청 헤더 규칙을 따릅니다.

- `GET /api/admin/history?date=2026-12-16` 또는 `?from=2026-12-01&to=2026-12-16`은 양 끝 날짜를 포함합니다. 서버 수신 시각 기준으로 서울 자정부터 마지막 날짜 다음 날 자정 직전까지 조회합니다. 잘못된 날짜나 범위는 422입니다.
- 응답의 `devices` 배열에는 시리얼별 `serial, serial_unknown, hostname, model, device_ids, first_seen, last_seen, last_stage, last_status, last_error_code, report_count`가 들어갑니다. 기기명·모델·상태는 기간 내 마지막 수신 보고 기준입니다. 빈 값과 제조사 기본값은 기기 ID별로 집계하고 `serial_unknown=true`, `serial="시리얼 불명"`으로 표시합니다.
- `GET /api/admin/history/serial?serial=ABC`는 유효한 시리얼 전체를 URL 인코딩해 조회합니다. `reports` 배열에 모든 기간의 보고를 수신 순으로 반환합니다. 각 행은 `device_id, report_id, serial, serial_unknown, hostname, model, mac, stage, status, error_code, observed_at, received_at`을 포함합니다. 불명 시리얼은 422입니다.
- `GET /api/admin/history/csv`는 날짜별 API와 동일한 날짜 인자를 받습니다. UTF-8 BOM CSV이며 여러 기기 ID는 `|`로 구분합니다.

API 시각은 UTC입니다. `POST /api/report`에서 보고 ID를 생략하면 서버가 UUID를 생성합니다. 재전송 시 동일한 ID를 보내야 중복 이력이 생기지 않습니다. 누락된 선택 정보는 null입니다. 이력은 업데이트 후 수신분부터 쌓이며 기존 최신 행을 소급 복제하지 않습니다.
