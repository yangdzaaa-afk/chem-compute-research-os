from __future__ import annotations

from datetime import UTC, datetime

import pytest
from chem_compute_core.transport_observation import (
    TRANSPORT_OBSERVATION_CONTRACT_VERSION,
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


def test_remote_transport_observation_preserves_posix_source_and_local_materialization() -> None:
    observation = TransportPathObservation(
        logical_name="OUTCAR",
        path_domain=TransportPathDomain.REMOTE_POSIX,
        requested_path="/home/gengzi/yzw/vasp/projects/run/OUTCAR",
        resolved_path="/home/gengzi/yzw/vasp/projects/run/OUTCAR",
        local_materialization_path=r"D:\snapshots\run\OUTCAR",
        missing_policy=TransportMissingPolicy.REQUIRED,
        status=TransportPathStatus.OBSERVED,
        exists=True,
        byte_size=128,
    )
    receipt = TransportObservationReceipt(
        operation=TransportOperation.SNAPSHOT,
        execution_location=TransportExecutionLocation.REMOTE_TARGET,
        transport=TransportKind.SSH_COMMAND,
        target="yzw-cluster",
        client_workdir=r"D:\SYSTEM\Desktop\chem_compute_codex_workspace",
        observed_at=datetime(2026, 7, 20, 12, 0, tzinfo=UTC),
        status=TransportReceiptStatus.COMPLETED,
        observations=(observation,),
    )

    payload = receipt.model_dump(mode="json")

    assert payload["contract_version"] == TRANSPORT_OBSERVATION_CONTRACT_VERSION
    assert payload["execution_location"] == "remote_target"
    assert payload["transport"] == "ssh_command"
    assert payload["target"] == "yzw-cluster"
    assert payload["can_promote_to_success"] is False
    assert payload["observations"][0]["requested_path"].startswith("/home/")
    assert payload["observations"][0]["resolved_path"].startswith("/home/")
    assert payload["observations"][0]["local_materialization_path"].startswith("D:\\")


def test_report_missing_and_not_applicable_are_distinct_non_failure_observations() -> None:
    missing = TransportPathObservation(
        logical_name="neb.dat",
        path_domain=TransportPathDomain.REMOTE_POSIX,
        requested_path="/home/gengzi/yzw/vasp/projects/run/neb.dat",
        resolved_path=None,
        missing_policy=TransportMissingPolicy.REPORT,
        status=TransportPathStatus.MISSING,
        exists=False,
    )
    not_applicable = TransportPathObservation(
        logical_name="root-OUTCAR",
        path_domain=TransportPathDomain.NOT_APPLICABLE,
        requested_path=None,
        resolved_path=None,
        missing_policy=TransportMissingPolicy.NOT_APPLICABLE,
        status=TransportPathStatus.NOT_APPLICABLE,
        exists=None,
    )

    assert missing.status is TransportPathStatus.MISSING
    assert missing.error is None
    assert not_applicable.status is TransportPathStatus.NOT_APPLICABLE
    assert not_applicable.path_domain is TransportPathDomain.NOT_APPLICABLE


@pytest.mark.parametrize(
    "kwargs",
    [
        {
            "path_domain": TransportPathDomain.REMOTE_POSIX,
            "requested_path": r"D:\home\gengzi\OUTCAR",
            "resolved_path": None,
            "missing_policy": TransportMissingPolicy.REPORT,
            "status": TransportPathStatus.MISSING,
            "exists": False,
        },
        {
            "path_domain": TransportPathDomain.LOCAL_FILESYSTEM,
            "requested_path": "/tmp/OUTCAR",
            "resolved_path": "/tmp/OUTCAR",
            "missing_policy": TransportMissingPolicy.REQUIRED,
            "status": TransportPathStatus.OBSERVED,
            "exists": False,
        },
        {
            "path_domain": TransportPathDomain.LOCAL_FILESYSTEM,
            "requested_path": "/tmp/OUTCAR",
            "resolved_path": None,
            "missing_policy": TransportMissingPolicy.REPORT,
            "status": TransportPathStatus.MISSING,
            "exists": True,
        },
        {
            "path_domain": TransportPathDomain.LOCAL_FILESYSTEM,
            "requested_path": "/tmp/OUTCAR",
            "resolved_path": None,
            "missing_policy": TransportMissingPolicy.REQUIRED,
            "status": TransportPathStatus.FAILED,
            "exists": None,
        },
        {
            "path_domain": TransportPathDomain.NOT_APPLICABLE,
            "requested_path": "/tmp/OUTCAR",
            "resolved_path": None,
            "missing_policy": TransportMissingPolicy.NOT_APPLICABLE,
            "status": TransportPathStatus.NOT_APPLICABLE,
            "exists": None,
        },
    ],
)
def test_transport_path_observation_rejects_inconsistent_states(kwargs: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        TransportPathObservation(logical_name="OUTCAR", **kwargs)


def test_failed_path_observation_requires_sanitized_error() -> None:
    failure = TransportPathObservation(
        logical_name="OUTCAR",
        path_domain=TransportPathDomain.REMOTE_POSIX,
        requested_path="/home/gengzi/yzw/vasp/projects/run/OUTCAR",
        resolved_path=None,
        missing_policy=TransportMissingPolicy.REQUIRED,
        status=TransportPathStatus.FAILED,
        exists=None,
        error=TransportObservationError(
            failure_class="ssh_timeout",
            message="remote observation timed out",
            retryable=True,
        ),
    )

    assert failure.error is not None
    assert failure.error.failure_class == "ssh_timeout"


def test_transport_receipt_requires_timezone_and_remote_target() -> None:
    with pytest.raises(ValidationError):
        TransportObservationReceipt(
            operation=TransportOperation.FILE_PROBE,
            execution_location=TransportExecutionLocation.REMOTE_TARGET,
            transport=TransportKind.SSH_COMMAND,
            target=None,
            client_workdir="C:\\workspace",
            observed_at=datetime(2026, 7, 20, 12, 0),
            status=TransportReceiptStatus.FAILED,
        )
