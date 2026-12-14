# 클라이언트·서버 분리 검증

2026-12-14 Windows에서 `refactor/client-server-split` 브랜치의 이동 전후 결과를 비교했다. 91개 테스트의 ID와 판정이 모두 일치했다. 새 실패와 해결된 실패는 각각 0개다.

| 실행 | 통과 | 실패 | 건너뜀 | 오류 | 경고 | 소요 시간 | 종료 코드 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 이동 전 | 71 | 19 | 1 | 0 | 1 | 78.23초 | 1 |
| 이동 후 | 71 | 19 | 1 | 0 | 1 | 80.50초 | 1 |

## 실행 조건

최초 `pytest.exe` 실행은 Server 모듈을 찾지 못해 수집 오류 11건으로 중단됐다. 가상환경의 Python으로 실행하자 기본 임시 폴더 권한 문제로 64개 오류가 발생했다. 비교에는 파일 이동 전에 임시 경로를 조정하고 캐시를 끈 실행과, 이동 후 동일한 조건으로 실행한 결과를 사용했다.

```powershell
New-Item -ItemType Directory -Force .codex-out | Out-Null
$env:TEMP = $env:TMP = (Resolve-Path .codex-out).Path
.\.venv\Scripts\python.exe -m pytest -v -p no:cacheprovider --tb=no --disable-warnings --show-capture=no
```

## 추가 확인

- 이동 후 포털과 애플리케이션 목록 테스트에서 기본 CP949 디코딩 오류를 확인했다. 같은 두 파일을 Python의 `-X utf8` 옵션으로 다시 실행하면 18개 모두 통과했다. 이 별도 실행은 위 집계에 포함하지 않았다.
- `node tests/test_dashboard.cjs`와 `node tests/test_gas_receiver.cjs`가 통과했다. 메모리에서 생성한 에이전트 ZIP에 허용 목록 24개가 모두 기존 경로로 포함됐다.
- Bash와 Docker가 PATH에 없어 실제 컨테이너 빌드 및 기동은 검증하지 못했다. Windows 설치 프로그램은 실행하지 않았다.
- 원본 Git 인덱스가 읽기 전용이라 인덱스 사본에서 git mv를 실행했다. 기본 git status에는 기존 경로 삭제와 새 경로가 스테이징되지 않은 상태로 보인다. 이동 대상과 새 경로의 Git 추적 후보 목록이 일치하는지 확인했다.

## 테스트별 결과

| 테스트 ID | 이동 전 | 이동 후 |
|---|---|---|
| `tests/test_admin_browser.py::test_admin_browser_acceptance` | SKIPPED | SKIPPED |
| `tests/test_admin_sessions.py::test_single_login_reads_devices_and_issues_code` | PASSED | PASSED |
| `tests/test_admin_sessions.py::test_logout_invalidates_server_session_and_copied_cookie` | PASSED | PASSED |
| `tests/test_admin_sessions.py::test_session_expiry_and_header_required` | PASSED | PASSED |
| `tests/test_admin_sessions.py::test_admin_page_has_one_login_and_actionable_enrollment` | PASSED | PASSED |
| `tests/test_agent_jobs.py::test_pages_and_privilege_separation` | PASSED | PASSED |
| `tests/test_agent_jobs.py::test_enrollment_single_use_expiry_and_duplicate` | PASSED | PASSED |
| `tests/test_agent_jobs.py::test_job_lifecycle_and_device_isolation` | PASSED | PASSED |
| `tests/test_agent_jobs.py::test_interrupted_never_replayed_and_admin_recovery` | PASSED | PASSED |
| `tests/test_agent_jobs.py::test_concurrent_claim_and_persistence` | PASSED | PASSED |
| `tests/test_agent_jobs.py::test_artifact_upload_cannot_overwrite_agent_scripts` | PASSED | PASSED |
| `tests/test_agent_jobs.py::test_agent_restart_marks_claim_interrupted` | PASSED | PASSED |
| `tests/test_agent_jobs.py::test_revoking_cancels_queued_work_and_allows_new_enrollment` | PASSED | PASSED |
| `tests/test_agent_jobs.py::test_agent_reconnect_rotates_browser_key_and_blocks_active_work` | PASSED | PASSED |
| `tests/test_application_catalog.py::test_reference_layout_is_resolved_and_archive_remains_portable` | PASSED | PASSED |
| `tests/test_application_catalog.py::test_complete_candidate_wins_over_partial_directory` | PASSED | PASSED |
| `tests/test_application_catalog.py::test_another_application_does_not_require_office_hancom_branches` | PASSED | PASSED |
| `tests/test_application_catalog.py::test_invalid_catalogue_path_rejected` | PASSED | PASSED |
| `tests/test_application_catalog.py::test_agent_package_includes_registered_extra_module_only` | FAILED | FAILED |
| `tests/test_database.py::test_concurrent_short_connections_and_failure_release` | PASSED | PASSED |
| `tests/test_deployment_media.py::test_configured_ignored_files_are_transferred_privately` | PASSED | PASSED |
| `tests/test_deployment_media.py::test_missing_source_and_symlinks_are_rejected` | FAILED | FAILED |
| `tests/test_gas_relay.py::test_school_auth_grades_legacy_and_scoped_devices` | PASSED | PASSED |
| `tests/test_gas_relay.py::test_failure_isolation_and_duplicate_identity` | PASSED | PASSED |
| `tests/test_gas_relay.py::test_phase3_migration_backup_and_restart` | PASSED | PASSED |
| `tests/test_gas_relay.py::test_outbox_transaction_rollback` | PASSED | PASSED |
| `tests/test_gas_relay.py::test_retry_recovery_and_explicit_replay` | PASSED | PASSED |
| `tests/test_gas_relay.py::test_startup_recovers_pending` | PASSED | PASSED |
| `tests/test_gas_relay.py::test_permanent_error_no_retry_and_queue_worker_exception` | PASSED | PASSED |
| `tests/test_gas_relay.py::test_50_school_events_concurrent` | PASSED | PASSED |
| `tests/test_gas_relay.py::test_two_cross_instance_leases_no_duplicate_send` | PASSED | PASSED |
| `tests/test_gas_relay.py::test_transport_signature_redirect_and_unicode` | PASSED | PASSED |
| `tests/test_gas_relay.py::test_transport_rejects_bad_responses[response0-http_unavailable-True]` | PASSED | PASSED |
| `tests/test_gas_relay.py::test_transport_rejects_bad_responses[response1-http_unavailable-True]` | PASSED | PASSED |
| `tests/test_gas_relay.py::test_transport_rejects_bad_responses[response2-response_invalid-False]` | PASSED | PASSED |
| `tests/test_gas_relay.py::test_transport_rejects_bad_responses[response3-response_invalid-False]` | PASSED | PASSED |
| `tests/test_gas_relay.py::test_transport_rejects_bad_responses[response4-auth_failed-False]` | PASSED | PASSED |
| `tests/test_gas_relay.py::test_transport_rejects_bad_responses[response5-lock_busy-True]` | PASSED | PASSED |
| `tests/test_gas_relay.py::test_transport_rejects_bad_responses[response6-redirect_invalid-False]` | PASSED | PASSED |
| `tests/test_gas_relay.py::test_transport_rejects_bad_responses[response7-http_rejected-False]` | PASSED | PASSED |
| `tests/test_gas_relay.py::test_network_timeout_and_bad_config` | PASSED | PASSED |
| `tests/test_gas_relay.py::test_sent_retention_never_discards_failed` | PASSED | PASSED |
| `tests/test_gas_relay.py::test_expired_owner_cannot_renew_without_claim` | PASSED | PASSED |
| `tests/test_gas_relay.py::test_required_grade_boundaries[elementary-6]` | PASSED | PASSED |
| `tests/test_gas_relay.py::test_required_grade_boundaries[middle-3]` | PASSED | PASSED |
| `tests/test_gas_relay.py::test_required_grade_boundaries[high-3]` | PASSED | PASSED |
| `tests/test_gas_relay.py::test_oversized_response_stops_stream` | PASSED | PASSED |
| `tests/test_gas_relay.py::test_compressed_success_response` | PASSED | PASSED |
| `tests/test_job_progress.py::test_progress_scope_counters_dedup_and_cursor` | PASSED | PASSED |
| `tests/test_job_progress.py::test_terminal_state_and_secret_free_validation` | PASSED | PASSED |
| `tests/test_job_progress.py::test_live_agent_heartbeat_resumes_status_without_reclaiming_install` | PASSED | PASSED |
| `tests/test_job_progress.py::test_older_agent_shows_latest_stage_without_fabricated_event` | PASSED | PASSED |
| `tests/test_local_workflow.py::test_local_connection_duplicate_readiness_and_complete_job` | PASSED | PASSED |
| `tests/test_local_workflow.py::test_download_contains_runnable_files_without_secrets` | PASSED | PASSED |
| `tests/test_local_workflow.py::test_download_and_initial_install_are_visible` | PASSED | PASSED |
| `tests/test_manage_docker.py::test_docker_dispatch_is_scoped_and_preserves_exit_codes` | FAILED | FAILED |
| `tests/test_portal.py::test_real_pc_selection_persists_and_dummy_reports_are_excluded` | FAILED | FAILED |
| `tests/test_portal.py::test_pending_pc_is_approved_in_place` | FAILED | FAILED |
| `tests/test_portal.py::test_offline_busy_and_empty_pcs_cannot_start` | FAILED | FAILED |
| `tests/test_portal.py::test_client_shortcut_has_only_deploy_and_prevents_double_click` | FAILED | FAILED |
| `tests/test_portal.py::test_client_pending_missing_key_auth_failure_and_confirmation` | FAILED | FAILED |
| `tests/test_portal.py::test_admin_login_and_logout_restore_cookie_session` | FAILED | FAILED |
| `tests/test_portal.py::test_local_admin_connects_without_login_and_media_gate_is_visible` | FAILED | FAILED |
| `tests/test_portal.py::test_local_client_uses_identifier_without_bearer_token` | FAILED | FAILED |
| `tests/test_portal.py::test_server_media_enables_setup_without_local_files` | FAILED | FAILED |
| `tests/test_portal.py::test_admin_readiness_shows_exact_missing_files` | FAILED | FAILED |
| `tests/test_portal.py::test_console_distinguishes_legacy_reports_and_current_selection` | FAILED | FAILED |
| `tests/test_portal.py::test_actual_progress_counters_and_module_elapsed_are_rendered` | FAILED | FAILED |
| `tests/test_portal.py::test_serial_uses_matching_device_report_and_safe_text` | FAILED | FAILED |
| `tests/test_progress_download.py::test_powershell_measures_real_http_bytes_and_does_not_follow_redirect` | FAILED | FAILED |
| `tests/test_report_integration.py::test_powershell_to_fastapi[secure]` | FAILED | FAILED |
| `tests/test_report_integration.py::test_powershell_to_fastapi[development]` | FAILED | FAILED |
| `tests/test_server.py::test_auth_and_no_public_assets` | PASSED | PASSED |
| `tests/test_server.py::test_upsert_retry_and_out_of_order` | PASSED | PASSED |
| `tests/test_server.py::test_validation_does_not_echo_input[changes0]` | PASSED | PASSED |
| `tests/test_server.py::test_validation_does_not_echo_input[changes1]` | PASSED | PASSED |
| `tests/test_server.py::test_validation_does_not_echo_input[changes2]` | PASSED | PASSED |
| `tests/test_server.py::test_validation_does_not_echo_input[changes3]` | PASSED | PASSED |
| `tests/test_server.py::test_validation_does_not_echo_input[changes4]` | PASSED | PASSED |
| `tests/test_server.py::test_validation_does_not_echo_input[changes5]` | PASSED | PASSED |
| `tests/test_server.py::test_validation_does_not_echo_input[changes6]` | PASSED | PASSED |
| `tests/test_server.py::test_validation_does_not_echo_input[changes7]` | PASSED | PASSED |
| `tests/test_server.py::test_validation_does_not_echo_input[changes8]` | PASSED | PASSED |
| `tests/test_server.py::test_50_devices_concurrent` | PASSED | PASSED |
| `tests/test_server.py::test_persists_across_restart` | PASSED | PASSED |
| `tests/test_server.py::test_storage_error_sanitized` | PASSED | PASSED |
| `tests/test_server.py::test_requires_distinct_tokens` | PASSED | PASSED |
| `tests/test_simple_setup.py::test_automatic_join_requires_approval_before_setup` | PASSED | PASSED |
| `tests/test_simple_setup.py::test_approved_agent_reports_only_its_own_device` | PASSED | PASSED |
| `tests/test_simple_setup.py::test_legacy_agents_keep_approval_during_migration` | PASSED | PASSED |
| `tests/test_simple_setup.py::test_pages_have_separate_basic_flows_and_no_code_login` | PASSED | PASSED |
