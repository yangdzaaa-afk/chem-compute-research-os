"""Stable monitor worker launch path and explicit compatibility exports."""
from __future__ import annotations

import sys
from pathlib import Path

if __name__ == "__main__":
    _worker_root = Path(__file__).resolve().parents[2]
    for _package_source in sorted((_worker_root / "packages").glob("*/src")):
        sys.path.insert(0, str(_package_source))
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from project_monitor_catalog import (
    background_monitor_tools as background_monitor_tools,
)
from project_monitor_catalog import (
    submission_monitor_options_schema as submission_monitor_options_schema,
)
from project_monitor_config import (
    _codex_cli_path as _codex_cli_path,
)
from project_monitor_config import (
    _codex_thread_id as _codex_thread_id,
)
from project_monitor_config import (
    _monitor_directory as _monitor_directory,
)
from project_monitor_config import (
    _scientific_profile_schema as _scientific_profile_schema,
)
from project_monitor_config import (
    _validated_start as _validated_start,
)
from project_monitor_control import (
    _guarded as _guarded,
)
from project_monitor_control import (
    _update_monitor as _update_monitor,
)
from project_monitor_control import (
    background_monitor_control as background_monitor_control,
)
from project_monitor_delivery import (
    _codex_wakeup_message as _codex_wakeup_message,
)
from project_monitor_delivery import (
    _delivery_attempts_by_event as _delivery_attempts_by_event,
)
from project_monitor_delivery import (
    _dispatch_pending_wakeups as _dispatch_pending_wakeups,
)
from project_monitor_delivery import (
    _finish_delivery_if_settled as _finish_delivery_if_settled,
)
from project_monitor_delivery import (
    _refresh_notification_delivery as _refresh_notification_delivery,
)
from project_monitor_events import (
    _candidate_events as _candidate_events,
)
from project_monitor_events import (
    _progress_marker as _progress_marker,
)
from project_monitor_events import (
    _snapshot_summary as _snapshot_summary,
)
from project_monitor_events import (
    _vasp_progress_row as _vasp_progress_row,
)
from project_monitor_events import (
    _vasp_scientific_progress as _vasp_scientific_progress,
)
from project_monitor_observation import (
    _apply_convergence_evidence as _apply_convergence_evidence,
)
from project_monitor_observation import (
    _apply_scientific_profile as _apply_scientific_profile,
)
from project_monitor_observation import (
    _snapshot_provider as _snapshot_provider,
)
from project_monitor_observation import (
    _structure_evidence as _structure_evidence,
)
from project_monitor_process import (
    _block_changed_worker as _block_changed_worker,
)
from project_monitor_process import (
    _refresh_worker_state as _refresh_worker_state,
)
from project_monitor_process import (
    _source_fingerprint as _source_fingerprint,
)
from project_monitor_process import (
    _spawn_worker as _spawn_worker,
)
from project_monitor_process import (
    _windows_pid_is_alive as _windows_pid_is_alive,
)
from project_monitor_process import (
    _worker_is_alive as _worker_is_alive,
)
from project_monitor_registration import (
    _start as _start,
)
from project_monitor_registration import (
    recover_background_monitors as recover_background_monitors,
)
from project_monitor_registration import (
    register_submission_monitor as register_submission_monitor,
)
from project_monitor_store import (
    _append_event as _append_event,
)
from project_monitor_store import (
    _append_registry_event as _append_registry_event,
)
from project_monitor_store import (
    _append_wakeup_receipt as _append_wakeup_receipt,
)
from project_monitor_store import (
    _atomic_json as _atomic_json,
)
from project_monitor_store import (
    _file_lock as _file_lock,
)
from project_monitor_store import (
    _load_events as _load_events,
)
from project_monitor_store import (
    _load_wakeup_receipts as _load_wakeup_receipts,
)
from project_monitor_store import (
    _read_state as _read_state,
)
from project_monitor_store import (
    _reload_monitor_settings as _reload_monitor_settings,
)
from project_monitor_store import (
    _save_worker_state as _save_worker_state,
)
from project_monitor_store import (
    _stored_json as _stored_json,
)
from project_monitor_store import (
    _suppressed_event_count as _suppressed_event_count,
)
from project_monitor_store import (
    _write_heartbeat as _write_heartbeat,
)
from project_monitor_values import (
    _SDK_MONITOR_THREAD as _SDK_MONITOR_THREAD,
)
from project_monitor_values import (
    DEFAULT_SLURM_WAKEUP_EVENT_TYPES as DEFAULT_SLURM_WAKEUP_EVENT_TYPES,
)
from project_monitor_values import (
    DEFAULT_WAKEUP_EVENT_TYPES as DEFAULT_WAKEUP_EVENT_TYPES,
)
from project_monitor_values import (
    DELIVERY_RETRY_INTERVAL_SECONDS as DELIVERY_RETRY_INTERVAL_SECONDS,
)
from project_monitor_values import (
    FAILED_TERMINAL_STATES as FAILED_TERMINAL_STATES,
)
from project_monitor_values import (
    MAX_JOB_IDS as MAX_JOB_IDS,
)
from project_monitor_values import (
    MAX_POLL_SECONDS as MAX_POLL_SECONDS,
)
from project_monitor_values import (
    MAX_RUNTIME_SECONDS as MAX_RUNTIME_SECONDS,
)
from project_monitor_values import (
    MAX_TASK_REF_CHARS as MAX_TASK_REF_CHARS,
)
from project_monitor_values import (
    MAX_TASK_REFS as MAX_TASK_REFS,
)
from project_monitor_values import (
    MAX_WAKEUP_ATTEMPTS as MAX_WAKEUP_ATTEMPTS,
)
from project_monitor_values import (
    MAX_WORKDIRS as MAX_WORKDIRS,
)
from project_monitor_values import (
    MONITOR_RESUME_VERSION as MONITOR_RESUME_VERSION,
)
from project_monitor_values import (
    MONITOR_SCHEMA as MONITOR_SCHEMA,
)
from project_monitor_values import (
    RECOVERY_ACTIVE_STATES as RECOVERY_ACTIVE_STATES,
)
from project_monitor_values import (
    TERMINAL_DELIVERY_GRACE_SECONDS as TERMINAL_DELIVERY_GRACE_SECONDS,
)
from project_monitor_values import (
    TERMINAL_STATES as TERMINAL_STATES,
)
from project_monitor_values import (
    WAKEUP_ATTEMPT_LEASE_SECONDS as WAKEUP_ATTEMPT_LEASE_SECONDS,
)
from project_monitor_values import (
    WAKEUP_EVENT_TYPE_NAMES as WAKEUP_EVENT_TYPE_NAMES,
)
from project_monitor_values import (
    WAKEUP_TIMEOUT_SECONDS as WAKEUP_TIMEOUT_SECONDS,
)
from project_monitor_values import (
    _json_bytes as _json_bytes,
)
from project_monitor_values import (
    _parse_utc_timestamp as _parse_utc_timestamp,
)
from project_monitor_values import (
    _recovering_status as _recovering_status,
)
from project_monitor_values import (
    _state_name as _state_name,
)
from project_monitor_values import (
    _utc_now as _utc_now,
)
from project_monitor_values import (
    current_sdk_monitor_thread as current_sdk_monitor_thread,
)
from project_monitor_values import (
    sdk_monitor_thread_binding as sdk_monitor_thread_binding,
)
from project_monitor_worker import (
    _sdk_resume_thread as _sdk_resume_thread,
)
from project_monitor_worker import (
    monitor_tick as monitor_tick,
)
from project_monitor_worker import (
    run_worker as run_worker,
)

if __name__ == "__main__":
    run_worker(Path(sys.argv[1]).resolve())
