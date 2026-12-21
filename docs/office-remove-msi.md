# 옵션: 예전(MSI) Office 함께 제거 (`office.remove_msi`)

상태: feature/office-remove-msi, 시험 PC 확인 전(운영 미반영) · 2026-12-21

## 왜
3단계(기존 Office 제거)는 ODT `remove.xml`(Remove All)로 **Click-to-Run** Office만 지운다.
2010~2019 MSI 방식 Office가 있으면 안전을 위해 `OFFICE_MSI_REMOVAL_REQUIRED`로 멈추고, 사람이 PC 앞에서 지워야 했다.
2026-12-21 교사 PC 2대가 이 이유로 멈췄다.

## 무엇이 바뀌나
- `Config/Options.json`의 `office.remove_msi`(기본 `false`)
  - `false`: 지금과 같음. MSI Office가 있으면 3단계에서 멈춤.
  - `true`: 3단계는 MSI Office를 기록만 하고 통과(Click-to-Run이 있으면 기존대로 제거). 4단계 설치 때 임시 설치 구성에 ODT 공식 요소 `<RemoveMSI />`를 넣어 **설치하면서 MSI Office를 제거**.
- 원본 `Office/install.xml`은 바꾸지 않는다(키 주입과 같은 임시 XML에만 추가).
- 값은 리터럴 `true`일 때만 켜진다. 파일이 없으면 끔, 깨진 JSON이면 `OPTIONS_INVALID`로 멈춤.
- 에이전트 ZIP에 `Config/Options.json` 포함. **이미 깔린 에이전트는 새 실행 도구로 한 번 갱신해야 적용**(모듈이 PC에 있음).

## 지우는 것 / 안 지우는 것
- 지움: MSI로 설치된 Office·Visio·Project 제품(ODT RemoveMSI 범위).
- 안 지움: 문서, 바탕화면, 사용자 폴더, 메일 데이터 파일.
- 확인 필요: Access 데이터베이스 엔진, 언어 팩 등 부품이 같이 지워지는지. 업무 프로그램이 쓰면 `IgnoreProduct`로 제외 검토.

## 시험 순서 (운영 반영 전)
1. 시험 PC 1대(MSI Office 있는 PC)에 이 브랜치 실행 도구 설치, `remove_msi: true`
2. 셋업 → 3단계 로그에 "예전(MSI) Office 발견…" → 4단계 완료 → 재부팅
3. 확인: 설정 > 앱에 예전 Office 없음, Office 2024 정상 실행·인증, 사용자 문서 그대로
4. `false`로 두고 같은 PC 종류에서 기존처럼 3단계 멈춤 확인

## 운영 반영 / 되돌리기
- 반영: 운영 이미지 오버레이에 `Modules/03,04`, `Scripts/OfficeConfiguration.ps1`, `Server/models/agent_package.py`, `Config/Options.json` 추가 후 재빌드. 반영 전 이미지 태그·compose 백업.
- 되돌리기: `remove_msi`를 `false`로(즉시 기존 동작) 또는 이전 이미지로 교체.

## 참고
- ODT 구성 옵션 RemoveMSI: https://learn.microsoft.com/microsoft-365-apps/deploy/office-deployment-tool-configuration-options#removemsi-element
- 그래도 안 지워지는 PC는 Microsoft 명령줄 제거 도구(Get Help/SaRAcmd OfficeScrubScenario)를 별도 모듈로 검토(docs: 엑셀 진단 계획 참조).
