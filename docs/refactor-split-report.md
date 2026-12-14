# client/server 분리 검증 보고서

작업 브랜치는 `refactor/client-server-split-develop`이다. 커밋과 스테이징은 하지 않았다. Windows에서 `.git/index.lock` 생성이 거부되고 권한 요청도 실패해 파일 시스템에서 이동했다. `Server`를 `split-server-temp`로 바꾼 뒤 `server/Server`로 옮겼다. 삭제로 표시된 기존 추적 파일 91개 모두 새 위치에서 Git이 인식하는지 대조했다. 새 경로는 미추적 상태다. Windows 파일 이동으로 실행 비트가 보장되지 않아 셸 명령은 `bash server/manage.sh`로 표기했다.

## 배치 결정

- `client/`에 Windows 배치 파일, Modules, Scripts, Office, Tools, office_remove 폴더를 모았다. 이 브랜치에 Main.bat은 없었다. Config와 config는 `client/Config/`로 통합했다. 관리 스크립트는 이곳의 app.conf와 루트 .env, .venv를 참조한다. 배치와 PowerShell의 실행 기준 디렉터리 및 내부 상대 경로는 그대로다.
- `server/`에 FastAPI, Dockerfile, deploy, manage.sh, scripts, GoogleAppsScript를 모았다. Compose의 기존 배포 디렉터리 기준 저장소 루트와 볼륨을 유지하고 세 예제에 `dockerfile: server/Dockerfile`을 지정했다. 직접 빌드할 때는 루트에서 `docker build -f server/Dockerfile .`을 사용한다.
- 에이전트 FILES와 카탈로그의 모듈 경로는 `client/` 기준이다. ZIP 내부와 버전 해시에 쓰는 상대 이름은 유지했다. 기본 매체는 `client/`이며 DUCT_MEDIA_ROOT가 우선한다. 기본 DB는 `server/Server/data/monitoring.sqlite3`다. 운영 DB 경로를 지정한 경우 기존 DB와 같은 디렉터리의 license-vault를 함께 보존해야 한다. 라이선스 상태 전이와 인증 로직은 변경하지 않았다.
- blog.ps1, blog.sh, tools/blogger, editorial은 블로그 발행용으로 루트에 남겼다. refernces는 참고 자료로 유지했다. downloads는 /files에 연결된 기존 공개 디렉터리다. uploads도 루트 기준을 유지했다. docs, tests, README.md, PROJECT_PLAN.md 위치는 그대로다. [HTTP 계약](API.md)에 화면과 API 경로를 정리했다.

## pytest 비교

Windows에서 TEMP와 TMP를 `.codex-out`으로 두었다. 기본 실행은 수집 단계에서 중단돼 실제 실행 건수가 0이다. 통과·실패 목록을 얻기 위해 양쪽 모두 `--continue-on-collection-errors`로 추가 실행했다. 오류는 수집하지 못한 모듈 수이며 실패한 테스트 수와 별개다.

|실행|통과|실패|건너뜀|수집 오류|
|---|---:|---:|---:|---:|
|이동 전 `.venv\Scripts\python.exe -m pytest` (상세 출력 옵션 사용)|0|0|0|16|
|이동 후 같은 명령|0|0|0|15|
|이동 전 수집 오류 무시 후 계속|7|20|3|16|
|이동 후 수집 오류 무시 후 계속|24|17|3|15|

기존 통과 7건은 모두 유지됐다. UTF-8로 포털 JS와 카탈로그 테스트 자료를 읽도록 명시해 15건이 실패에서 통과로 바뀌었다. Windows에서 Tools와 tools를 분리한 뒤 blogger 모듈이 수집돼 2건이 통과하고 12건이 실패했다. 블로그 의존성 bleach 누락 등을 확인했다. 나머지 공통 실패 5건은 Bash 관리 명령 2건과 PowerShell 연동 3건이다. Docker 실행 환경은 없었다. Git Bash로 두 관리 스크립트의 구문과 docker help를 확인했고 PowerShell 테스트 파일은 파싱 오류가 없었다.

양쪽 공통 수집 오류는 qrcode가 가상환경에 없어서 발생했다. 네트워크 제한과 권한 요청 실패로 설치하지 못했다. 이동 전에는 tools도 불러오지 못했다. 테스트 결과 기록에는 이름과 상태만 사용했다.

## 이동 후 보조 검사

별도 Python 프로세스에서 qrcode와 qrcode.exceptions의 import만 임시 모듈로 대체했다. QR 생성은 검증하지 않았다. UTF-8 모드에서 test_admin_tools, test_blogger, test_manage_docker, test_report_integration, test_progress_download 모듈을 제외해 129건 통과, 5건 실패, 4건 건너뜀을 확인했다. 이 결과는 위 비교표에 합산하지 않았다.

`test_paths.py` 17건이 모두 통과했다. 새 화면 주소, 기존 주소의 307과 쿼리 유지, 정적 파일, 에이전트 ZIP을 확인했다. `test_license_history.py`는 5건 중 4건 통과했다. API 권한·마스킹·동기화, 매체와 원본 분리, 활성 작업 중 변경 제한, 사용 이력 연결을 검증했다. 보조 검사 실패는 아래와 같다.

|테스트|관찰 결과|
|---|---|
|test_claim_keys.py · test_valid_files_and_failed_active_key|배포 대기 중 키 변경을 시도해 FileExistsError 발생|
|test_deployment_media.py · test_missing_source_and_symlinks_are_rejected|심볼릭 링크 생성 중 OSError 발생|
|test_license_history.py · test_encrypted_history_three_good_restore_and_restart|Windows에서 파일 모드가 0600과 일치하지 않음|
|test_managed_applications.py · test_credentials_remain_private_and_not_in_public_zip|Windows에서 chmod 이후 설정 비활성화 기대와 불일치|
|test_managed_applications.py · test_mdm_download_only_and_explicit_registration_reveal|같은 Windows 권한 검사 차이|

이 다섯 건은 이동 전 수집이 불가능해 전후 회귀 여부를 판정할 수 없다. 실제 Docker 빌드, 브라우저 인수 검사와 Windows 제품 설치는 검증하지 않았다.

## 실행 목록

`tests/` 기준이다. 모듈 단위 수집 오류는 별도 행으로 표시한다. 대시는 해당 단계에서 개별 결과가 없다는 뜻이다.

|테스트 또는 모듈|이동 전|이동 후|
|---|---|---|
|`test_admin_browser.py::test_admin_browser_acceptance`|건너뜀|건너뜀|
|`test_admin_sessions.py`|수집 오류|수집 오류|
|`test_admin_tools.py`|수집 오류|수집 오류|
|`test_admin_tools_browser.py::test_serial_qr_download_and_feature_switches`|건너뜀|건너뜀|
|`test_agent_jobs.py`|수집 오류|수집 오류|
|`test_application_catalog.py::test_agent_package_includes_registered_extra_module_only`|실패|통과|
|`test_application_catalog.py::test_agent_package_top_level_files`|통과|통과|
|`test_application_catalog.py::test_another_application_does_not_require_office_hancom_branches`|통과|통과|
|`test_application_catalog.py::test_complete_candidate_wins_over_partial_directory`|통과|통과|
|`test_application_catalog.py::test_invalid_catalogue_path_rejected`|통과|통과|
|`test_application_catalog.py::test_reference_layout_is_resolved_and_archive_remains_portable`|통과|통과|
|`test_applications_browser.py`|수집 오류|수집 오류|
|`test_blogger.py`|수집 오류|—|
|`test_blogger.py::BloggerTests::test_changed_source_is_not_automatically_reuploaded`|—|실패|
|`test_blogger.py::BloggerTests::test_check_access_rejects_wrong_account`|—|통과|
|`test_blogger.py::BloggerTests::test_cli_preview_needs_no_credentials_and_upload_needs_review`|—|실패|
|`test_blogger.py::BloggerTests::test_definite_rejection_can_be_retried_after_fix`|—|실패|
|`test_blogger.py::BloggerTests::test_desktop_auth_uses_pkce_loopback_and_private_token`|—|실패|
|`test_blogger.py::BloggerTests::test_http_error_does_not_echo_response_or_exception_secrets`|—|통과|
|`test_blogger.py::BloggerTests::test_markdown_preview_is_sanitized_and_unicode_preserved`|—|실패|
|`test_blogger.py::BloggerTests::test_private_files_permissions_and_invalid_json`|—|실패|
|`test_blogger.py::BloggerTests::test_reconcile_pages_and_rejects_missing_or_live_post`|—|실패|
|`test_blogger.py::BloggerTests::test_reconcile_without_technical_labels_uses_exact_content`|—|실패|
|`test_blogger.py::BloggerTests::test_source_must_be_in_blog_drafts_and_have_title`|—|실패|
|`test_blogger.py::BloggerTests::test_unknown_outcome_blocks_repeat_and_can_reconcile`|—|실패|
|`test_blogger.py::BloggerTests::test_upload_is_draft_only_and_deduplicated`|—|실패|
|`test_blogger.py::BloggerTests::test_wrong_blog_or_non_draft_response_not_success`|—|실패|
|`test_claim_keys.py`|수집 오류|수집 오류|
|`test_database.py::test_concurrent_short_connections_and_failure_release`|통과|통과|
|`test_deploy_followups.py`|수집 오류|수집 오류|
|`test_deployment_media.py`|수집 오류|수집 오류|
|`test_dockerfile_sources.py::test_dockerfile_copy_sources_exist`|통과|통과|
|`test_gas_relay.py`|수집 오류|수집 오류|
|`test_job_progress.py`|수집 오류|수집 오류|
|`test_license_history.py`|수집 오류|수집 오류|
|`test_licenses_browser.py::test_license_ui`|건너뜀|건너뜀|
|`test_local_workflow.py`|수집 오류|수집 오류|
|`test_manage_docker.py::test_docker_dispatch_is_scoped_and_preserves_exit_codes`|실패|실패|
|`test_manage_docker.py::test_v2_profile_never_targets_v1_service`|실패|실패|
|`test_managed_applications.py`|수집 오류|수집 오류|
|`test_paths.py`|수집 오류|수집 오류|
|`test_portal.py::test_actual_progress_counters_and_module_elapsed_are_rendered`|실패|통과|
|`test_portal.py::test_admin_login_and_logout_restore_cookie_session`|실패|통과|
|`test_portal.py::test_admin_readiness_shows_exact_missing_files`|실패|통과|
|`test_portal.py::test_client_pending_missing_key_auth_failure_and_confirmation`|실패|통과|
|`test_portal.py::test_client_shortcut_has_only_deploy_and_prevents_double_click`|실패|통과|
|`test_portal.py::test_console_distinguishes_legacy_reports_and_current_selection`|실패|통과|
|`test_portal.py::test_local_admin_connects_without_login_and_media_gate_is_visible`|실패|통과|
|`test_portal.py::test_local_client_uses_identifier_without_bearer_token`|실패|통과|
|`test_portal.py::test_offline_busy_and_empty_pcs_cannot_start`|실패|통과|
|`test_portal.py::test_package_versions_are_short_with_full_value_in_title`|실패|통과|
|`test_portal.py::test_pending_pc_is_approved_in_place`|실패|통과|
|`test_portal.py::test_real_pc_selection_persists_and_dummy_reports_are_excluded`|실패|통과|
|`test_portal.py::test_serial_uses_matching_device_report_and_safe_text`|실패|통과|
|`test_portal.py::test_server_media_enables_setup_without_local_files`|실패|통과|
|`test_progress_download.py::test_powershell_measures_real_http_bytes_and_does_not_follow_redirect`|실패|실패|
|`test_report_integration.py::test_powershell_to_fastapi[development]`|실패|실패|
|`test_report_integration.py::test_powershell_to_fastapi[secure]`|실패|실패|
|`test_server.py`|수집 오류|수집 오류|
|`test_simple_setup.py`|수집 오류|수집 오류|

## 재검증 (qrcode 등 서버 의존성 설치 후)

`server/Server/requirements*.txt` 를 설치하고 `PYTHONUTF8=1` 로, 블로그 테스트(`tests/test_blogger.py`, 블로그 의존성 미설치)를 빼고 같은 조건으로 다시 돌렸다. 이동 전은 `feature/client-admin-paths` 를 별도 작업 폴더로 꺼내 실행했다.

| 실행 | 통과 | 실패 | 건너뜀 |
|---|---:|---:|---:|
| 이동 전 | 134 | 8 | 4 |
| 이동 후 | 135 | 7 | 4 |

새로 실패한 테스트는 없다. `test_deploy_followups.py::test_local_deploy_check_gate` 는 이동 전 작업 폴더(분리된 git worktree)에서만 실패했다.
