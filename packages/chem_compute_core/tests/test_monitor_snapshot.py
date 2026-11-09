from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from chem_compute_core.monitor_snapshot import (
    MONITOR_LOG_MAX_CHARS,
    MONITOR_PROGRESS_MAX_ITEMS,
    MONITOR_SNAPSHOT_CONTRACT_VERSION,
    MonitorClockDomain,
    MonitorFatalMarker,
    MonitorImageObservation,
    MonitorJobObservations,
    MonitorLogObservation,
    MonitorNodeObservation,
    MonitorSnapshotReceipt,
    MonitorSnapshotStatus,
    MonitorSourceKind,
    MonitorSourceObservation,
    MonitorSourceStatus,
    MonitorWarningClass,
)
from chem_compute_core.transport_observation import (
    TransportExecutionLocation,
    TransportKind,
    TransportMissingPolicy,
    TransportObservationError,
    TransportObservationReceipt,
    TransportOperation,
    TransportPathDomain,
    TransportPathObservation,
    TransportPathStatus,
    TransportReceiptStatus,
)
from pydantic import ValidationError

OBSERVED_AT = datetime(2026, 7, 20, 14, 0, tzinfo=UTC)


def fixture_transport_receipt() -> TransportObservationReceipt:
    return TransportObservationReceipt(
        operation=TransportOperation.SNAPSHOT,
        execution_location=TransportExecutionLocation.FIXTURE,
        transport=TransportKind.FIXTURE,
        target="yzw-cluster",
        client_workdir=None,
        observed_at=OBSERVED_AT,
        status=TransportReceiptStatus.COMPLETED,
        limitations=("fixture_only",),
    )


def observed_source(
    source_id: str,
    kind: MonitorSourceKind,
) -> MonitorSourceObservation:
    return MonitorSourceObservation(
        source_id=source_id,
        kind=kind,
        required=True,
        status=MonitorSourceStatus.OBSERVED,
        raw_started_at="2026-07-20T06:00:00Z",
        raw_completed_at="2026-07-20T06:00:01Z",
        clock_domain=MonitorClockDomain.REMOTE_HOST,
        comparable_to_observed_at=False,
    )


def test_monitor_snapshot_serializes_one_timestamp_and_never_promotes() -> None:
    receipt = MonitorSnapshotReceipt(
        snapshot_id="monitor-snapshot:fixture-001",
        observed_at=OBSERVED_AT,
        target="yzw-cluster",
        status=MonitorSnapshotStatus.COMPLETED,
        transport_receipt=fixture_transport_receipt(),
        sources=(
            observed_source("queue", MonitorSourceKind.QUEUE),
            observed_source("nodes", MonitorSourceKind.NODES),
        ),
        queue={"jobs": [{"job_id": "41544", "state": "RUNNING"}]},
        nodes=(
            MonitorNodeObservation(
                physical_node_id="cn5",
                state="idle",
                partitions=("52cores",),
                allocated_cpus=0,
                idle_cpus=52,
                other_cpus=0,
                total_cpus=52,
                is_full_node_idle=True,
                eligibility_reason="idle_all_cpus_free",
                raw_cpu_state="0/52/0/52",
            ),
        ),
    )

    payload = receipt.model_dump(mode="json")

    assert payload["contract_version"] == MONITOR_SNAPSHOT_CONTRACT_VERSION
    assert payload["observed_at"] == "2026-07-20T14:00:00Z"
    assert payload["transport_receipt"]["observed_at"] == payload["observed_at"]
    assert payload["can_promote_to_success"] is False
    assert payload["terminal_state"] == "not_established"
    assert payload["freshness_status"] == "not_assessed"
    assert payload["can_unlock_dependencies"] is False
    assert payload["limitations"] == ["scheduler_sources_not_transactionally_atomic"]


def test_monitor_snapshot_cannot_claim_terminality_or_unlock_dependencies() -> None:
    with pytest.raises(ValidationError):
        MonitorSnapshotReceipt(
            snapshot_id="monitor-snapshot:terminal-forbidden",
            observed_at=OBSERVED_AT,
            target="yzw-cluster",
            status=MonitorSnapshotStatus.COMPLETED,
            transport_receipt=fixture_transport_receipt(),
            terminal_state="completed",
        )

    with pytest.raises(ValidationError):
        MonitorSnapshotReceipt(
            snapshot_id="monitor-snapshot:dependency-unlock-forbidden",
            observed_at=OBSERVED_AT,
            target="yzw-cluster",
            status=MonitorSnapshotStatus.COMPLETED,
            transport_receipt=fixture_transport_receipt(),
            can_unlock_dependencies=True,
        )


def test_monitor_snapshot_requires_aware_timestamp_bound_to_transport() -> None:
    with pytest.raises(ValidationError):
        MonitorSnapshotReceipt(
            snapshot_id="monitor-snapshot:bad-time",
            observed_at=OBSERVED_AT + timedelta(seconds=1),
            target="yzw-cluster",
            status=MonitorSnapshotStatus.COMPLETED,
            transport_receipt=fixture_transport_receipt(),
            sources=(observed_source("queue", MonitorSourceKind.QUEUE),),
        )


def test_non_client_source_clock_cannot_claim_timestamp_comparability() -> None:
    with pytest.raises(ValidationError):
        MonitorSourceObservation(
            source_id="queue",
            kind=MonitorSourceKind.QUEUE,
            required=True,
            status=MonitorSourceStatus.OBSERVED,
            raw_started_at="2026-07-20T06:00:00Z",
            raw_completed_at="2026-07-20T06:00:01Z",
            clock_domain=MonitorClockDomain.SCHEDULER,
            comparable_to_observed_at=True,
        )


def test_snapshot_status_schema_excludes_not_applicable_and_cannot_hide_failures() -> None:
    assert {status.value for status in MonitorSnapshotStatus} == {
        "completed",
        "partial",
        "failed",
        "blocked",
    }

    failed_transport = fixture_transport_receipt().model_copy(
        update={"status": TransportReceiptStatus.FAILED}
    )
    with pytest.raises(ValidationError):
        MonitorSnapshotReceipt(
            snapshot_id="monitor-snapshot:hidden-transport-failure",
            observed_at=OBSERVED_AT,
            target="yzw-cluster",
            status=MonitorSnapshotStatus.COMPLETED,
            transport_receipt=failed_transport,
            sources=(observed_source("queue", MonitorSourceKind.QUEUE),),
        )

    with pytest.raises(ValidationError):
        MonitorSnapshotReceipt(
            snapshot_id="monitor-snapshot:hidden-required-source",
            observed_at=OBSERVED_AT,
            target="yzw-cluster",
            status=MonitorSnapshotStatus.COMPLETED,
            transport_receipt=fixture_transport_receipt(),
            sources=(
                MonitorSourceObservation(
                    source_id="accounting",
                    kind=MonitorSourceKind.ACCOUNTING,
                    required=True,
                    status=MonitorSourceStatus.MISSING,
                    clock_domain=MonitorClockDomain.REMOTE_HOST,
                    comparable_to_observed_at=False,
                ),
            ),
        )


def test_failed_monitor_source_requires_sanitized_error() -> None:
    with pytest.raises(ValidationError):
        MonitorSourceObservation(
            source_id="job:41544:scontrol",
            kind=MonitorSourceKind.JOB_DETAIL,
            required=True,
            status=MonitorSourceStatus.FAILED,
            clock_domain=MonitorClockDomain.REMOTE_HOST,
            comparable_to_observed_at=False,
        )


def test_job_observations_require_complete_lookup_or_error_for_each_request() -> None:
    error = TransportObservationError(
        failure_class="scheduler_job_not_found",
        message="scheduler did not return the requested job",
        retryable=False,
    )
    observations = MonitorJobObservations(
        requested_job_ids=("41544", "41545"),
        lookup_by_job={"41544": {"JobId": "41544"}, "41545": None},
        errors_by_job={"41545": error},
        accounting_by_job={"41544": {"State": "RUNNING"}, "41545": None},
    )

    assert observations.lookup_by_job["41544"] == {"JobId": "41544"}
    assert observations.errors_by_job["41545"].failure_class == "scheduler_job_not_found"

    with pytest.raises(ValidationError):
        MonitorJobObservations(
            requested_job_ids=("41544", "41545"),
            lookup_by_job={"41544": {"JobId": "41544"}},
            errors_by_job={},
        )


def test_named_node_cpu_fields_must_match_slurm_total() -> None:
    with pytest.raises(ValidationError):
        MonitorNodeObservation(
            physical_node_id="cn5",
            state="idle",
            partitions=("52cores",),
            allocated_cpus=0,
            idle_cpus=51,
            other_cpus=0,
            total_cpus=52,
            is_full_node_idle=True,
            eligibility_reason="idle_all_cpus_free",
            raw_cpu_state="0/51/0/52",
        )


def test_snapshot_payloads_are_deeply_immutable_and_bounded() -> None:
    receipt = MonitorSnapshotReceipt(
        snapshot_id="monitor-snapshot:immutable",
        observed_at=OBSERVED_AT,
        target="yzw-cluster",
        status=MonitorSnapshotStatus.COMPLETED,
        transport_receipt=fixture_transport_receipt(),
        sources=(observed_source("queue", MonitorSourceKind.QUEUE),),
        queue={"jobs": [{"job_id": "41544", "state": "RUNNING"}]},
        progress=({"workdir": "/remote/run", "files": {"OUTCAR": {"exists": True}}},),
    )

    with pytest.raises(TypeError):
        receipt.queue["jobs"] = ()
    with pytest.raises(TypeError):
        receipt.queue["jobs"][0]["state"] = "COMPLETED"
    with pytest.raises(TypeError):
        receipt.progress[0]["files"]["OUTCAR"]["exists"] = False

    path = TransportPathObservation(
        logical_name="OUTCAR",
        path_domain=TransportPathDomain.REMOTE_POSIX,
        requested_path="/home/gengzi/yzw/neb/01/OUTCAR",
        resolved_path="/home/gengzi/yzw/neb/01/OUTCAR",
        missing_policy=TransportMissingPolicy.REPORT,
        status=TransportPathStatus.OBSERVED,
        exists=True,
    )
    with pytest.raises(ValidationError):
        MonitorLogObservation(
            logical_name="OUTCAR",
            source_ref="log:OUTCAR",
            path_observation=path,
            tail="x" * (MONITOR_LOG_MAX_CHARS + 1),
        )

    with pytest.raises(ValidationError):
        MonitorSnapshotReceipt(
            snapshot_id="monitor-snapshot:too-many-progress-items",
            observed_at=OBSERVED_AT,
            target="yzw-cluster",
            status=MonitorSnapshotStatus.COMPLETED,
            transport_receipt=fixture_transport_receipt(),
            progress=tuple({"index": index} for index in range(MONITOR_PROGRESS_MAX_ITEMS + 1)),
        )


def test_warning_and_fatal_classes_are_counted_with_bounded_samples() -> None:
    warning = MonitorWarningClass(
        warning_class="OMP_STACKSIZE_OVERRIDDEN",
        count=52,
        samples=("OMP: Warning #181",),
        source_refs=("log:vasp.err",),
    )
    fatal = MonitorFatalMarker(
        marker="zbrent_fatal_error",
        count=1,
        samples=("ZBRENT: fatal error",),
        source_refs=("log:OUTCAR",),
    )

    assert warning.fatal is False
    assert fatal.fatal is True

    with pytest.raises(ValidationError):
        MonitorWarningClass(
            warning_class="TOO_MANY_SAMPLES",
            count=4,
            samples=("1", "2", "3", "4"),
            source_refs=("log:vasp.err",),
        )


def test_monitor_only_image_contract_rejects_scientific_parser_fields() -> None:
    path = TransportPathObservation(
        logical_name="image_workdir",
        path_domain=TransportPathDomain.REMOTE_POSIX,
        requested_path="/home/gengzi/yzw/neb/01",
        resolved_path="/home/gengzi/yzw/neb/01",
        missing_policy=TransportMissingPolicy.REPORT,
        status=TransportPathStatus.OBSERVED,
        exists=True,
    )
    log = MonitorLogObservation(
        logical_name="OSZICAR",
        source_ref="progress:/home/gengzi/yzw/neb/01:OSZICAR",
        path_observation=TransportPathObservation(
            logical_name="OSZICAR",
            path_domain=TransportPathDomain.REMOTE_POSIX,
            requested_path="/home/gengzi/yzw/neb/01/OSZICAR",
            resolved_path="/home/gengzi/yzw/neb/01/OSZICAR",
            missing_policy=TransportMissingPolicy.REPORT,
            status=TransportPathStatus.OBSERVED,
            exists=True,
        ),
        tail=" 1 F= -1.0",
        truncated=False,
    )
    image = MonitorImageObservation(
        image_id="01",
        role="internal",
        workdir_observation=path,
        logs=(log,),
    )

    assert image.image_id == "01"
    with pytest.raises(ValidationError):
        MonitorImageObservation.model_validate(
            {
                **image.model_dump(mode="python"),
                "final_energy": -1.0,
                "max_force": 0.1,
            }
        )
