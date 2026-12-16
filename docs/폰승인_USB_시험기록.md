# 폰 승인·USB 일괄 승인 시험기록 (2026-12-16)

대상: `feature/v1-phone-approval` 304989a (명세: docs/폰승인_USB_명세.md)

## 시험 서버 (운영·v2와 분리)

- 관리 화면: https://raspberry-m5.tail1a38c1.ts.net:9444/admin (tailnet 전용)
- 폰 승인: https://raspberry-m5.tail1a38c1.ts.net:9444/admin/approve
- 위치: 파이 `~/web-server/duct-tape-phone` (compose 프로젝트 `duct-tape-phone`, 127.0.0.1:8002 → Tailscale Serve 9444)
- 이미지: `duct-phone-approval:test-20261216` = 운영 이미지 `duct-tested-fixes:duct-tape-20261125` 위에 바뀐 서버 파일 9개만 덮어씀.
  운영 이미지의 해당 파일 해시가 스냅샷 커밋 0728e6c와 같음을 먼저 확인함.
- DB·토큰 새로 만듦(`.env`, 600 권한). 설치 매체는 운영 매체를 읽기 전용으로 연결. `DUCT_PUBLIC_URL`=9444 주소.
- 운영(8000)과 v2(8001/9443)는 건드리지 않음. v2는 같은 시각 다른 작업(기기 이력)이 다시 올렸으므로 9443을 쓰지 않음.
  배포 전 상태는 `~/web-server/duct-tape-phone/state-before/state.txt`.

## 자동 확인 결과

실서버 API 52항목(`tests/manual/phone_approval_smoke.py`, 컨테이너 안에서 실행, 가짜 PC는 끝나고 지움):

| 항목 | 결과 |
|---|---|
| 관리자 키 없이 batch/usb/usb.zip/agents → 401, 틀린 키 → 401 | 통과 |
| `Tailscale-User-Login` 헤더 위조(허용 목록 비어 있음) → 401 | 통과 |
| `/admin/approve`, approve.js/css, `/admin`, `/` 200 | 통과 |
| 공개 agent.zip: UsbCode·시작 bat·사용법 없음, 등록 스크립트 원본, ServerUrl=DUCT_PUBLIC_URL | 통과 |
| usb.zip: no-store, 파일명, `DuctTape_시작.bat` CRLF, 사용법.txt, Config/UsbCode.txt, 공개 묶음 전부 포함 | 통과 |
| USB용 AgentRegistration.ps1 UTF-8 BOM+CRLF, usb_code 전송 | 통과 |
| DB에는 코드 해시만, agents 표 열 변화 없음 | 통과 |
| 일괄 승인 꺼짐 + 올바른 코드 → 대기 | 통과 |
| 30분 켜기(남은 시간 ~1800초), 45분 → 422 | 통과 |
| 켜짐 + 올바른 코드 → 승인 / 틀린 코드·코드 없음·빈 코드 → 대기 | 통과 |
| 최대 2대 설정 시 3번째 → 대기, 사용 2/2 표시 | 통과 |
| 이미 대기 중 PC 재요청 → 409, 계속 대기 | 통과 |
| 즉시 끄기 후 → 대기 / 만료(DB에서 만료 시각을 과거로) → 대기 | 통과 |
| 코드 무효화 후 옛 코드 → 대기, 새 usb.zip 코드 → 승인 | 통과 |
| 수동 승인 기록 method=manual | 통과 |
| 일괄 승인 기록 행 수 | 통과* |
| 기존 PC reconnect·status 200 | 통과 |

\* 스크립트 기대값 3이었으나 5: 첫 실행이 중간에 멈추며 남긴 2건이 더해진 것(시험 스크립트 문제, 기능 문제 아님).

폰 화면(Edge 360×780, 로그인 후 대기 PC 2대·30분 켜기): 가로 스크롤 없음(scrollWidth 360 = clientWidth 360),
"30분 남음 · 0 / 50대", 즉시 끄기 후 버튼 숨김 확인. 로그인 전에는 로그인 링크 표시.

pytest (Windows, Python 3.12, requirements + cryptography): **89 통과, 5 실패, 1 건너뜀**.
5건은 스냅샷 0728e6c에서도 똑같이 실패하는 Windows 환경 문제(cp949 디코딩, 심볼릭 링크 권한, bash/PowerShell 연동).
스냅샷에서 실패하던 test_portal 12건은 이 브랜치에서 모두 통과. test_phone_approval 포함 신규 회귀 없음.
참고: 스냅샷 코드가 `cryptography`를 쓰지만 Server/requirements.txt에 없음(운영 이미지에는 설치돼 있음).

## 남은 실PC 시험

1. 9444 관리 화면에서 관리자 키로 로그인 → "USB용 다운로드"로 zip 받아 USB에 압축 해제.
2. 폰으로 `/admin/approve` 열어 30분 켜기 → 시험 PC에서 `DuctTape_시작.bat` 실행 → 대기 없이 승인되는지, 남은 대수 1 줄어드는지.
3. 시험 PC `C:\ProgramData\DuctTapeAgent\Config`에 UsbCode.txt가 없는지 확인.
4. 공개 agent.zip으로 다른 PC 등록 → 폰 화면에 대기로 뜨고 "승인" 버튼으로 승인되는지.
5. "이전 USB 코드 무효화" 후 같은 USB로 새 PC 등록 → 대기로 남는지.

## 되돌리기

시험 서버만 치우면 된다(운영·v2 변경 없음).

```
tailscale serve --https=9444 off
cd ~/web-server/duct-tape-phone && docker compose down
docker image rm duct-phone-approval:test-20261216   # 필요 시
```

시험 DB를 남기려면 `~/web-server/duct-tape-phone/data`를 지우지 말 것.
