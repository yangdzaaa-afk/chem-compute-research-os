from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class RunnerGapStatus(StrEnum):
    IMPLEMENTED = "implemented"
    PARTIAL = "partial"
    MISSING = "missing"


@dataclass(frozen=True)
class RunnerGapAuditFinding:
    capability_id: str
    owner_package: str
    status: RunnerGapStatus
    current_models: tuple[str, ...]
    implemented_capabilities: tuple[str, ...]
    missing_capabilities: tuple[str, ...] = ()
    side_effect_level: str = "P0"
    requires_authorization: bool = False
    next_task: str = ""
    source_anchors: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()


EXECUTION_LAYER_ANCHOR = "03_执行与数据/01_执行层.md:14"
BACKGROUND_FLOW_ANCHOR = "01_总系统/02_长期运行后台系统总流程.md:21"
AUTHORIZATION_ANCHOR = "03_执行与数据/03_审批_门禁_权限_人工接管.md:14"


RUNNER_GAP_AUDIT: tuple[RunnerGapAuditFinding, ...] = (
    RunnerGapAuditFinding(
        capability_id="runner_port_contract",
        owner_package="chem_compute_core",
        status=RunnerGapStatus.IMPLEMENTED,
        current_models=(
            "contracts.RunnerPort",
            "contracts.RunnerSubmitRequest",
            "contracts.RunnerSubmitResult",
            "contracts.RunnerQueueStatus",
            "contracts.RunnerLogStreamRequest",
            "contracts.RunnerArtifactCollectionRequest",
            "contracts.RunnerCancelRequest",
            "contracts.RunnerFailure",
        ),
        implemented_capabilities=(
            "submit request/result",
            "queue poll status",
            "log stream",
            "collect",
            "cancel",
            "timeout classification",
            "failure classification",
        ),
        side_effect_level="P1-P5",
        requires_authorization=True,
        next_task="PROM-T0022",
        source_anchors=(EXECUTION_LAYER_ANCHOR, AUTHORIZATION_ANCHOR),
        notes=(
            "The core RunnerPort owns the full submit/poll/log/collect/cancel "
            "contract without performing any execution itself.",
            "The profile-bound remote adapter exists; integration references and "
            "authorized lifecycle evidence remain separate follow-up work.",
        ),
    ),
    RunnerGapAuditFinding(
        capability_id="local_noop_runner",
        owner_package="chem_compute_core",
        status=RunnerGapStatus.PARTIAL,
        current_models=(
            "noop_runner.NoOpRunner",
            "noop_runner.NoOpRunnerAdmissionPreview",
            "noop_runner.NoOpRunReceipt",
        ),
        implemented_capabilities=(
            "authorization validation",
            "resource budget validation",
            "in-memory submit handle",
            "local observe receipt",
        ),
        missing_capabilities=(
            "queue status transitions",
            "log artifact capture",
            "artifact store collection",
            "cancel",
            "timeout",
            "durable attempt lifecycle",
        ),
        side_effect_level="P2",
        requires_authorization=True,
        next_task="none",
        source_anchors=(EXECUTION_LAYER_ANCHOR, AUTHORIZATION_ANCHOR),
        notes=(
            "external_compute=false",
            "The no-op runner records local in-memory receipts and cannot stand "
            "in for a queue-backed local runner.",
        ),
    ),
    RunnerGapAuditFinding(
        capability_id="execution_attempt_lifecycle",
        owner_package="chem_compute_core",
        status=RunnerGapStatus.PARTIAL,
        current_models=(
            "contracts.ExecutionPackage",
            "contracts.RunHandle",
            "contracts.RunObservation",
            "contracts.ArtifactBundle",
        ),
        implemented_capabilities=(
            "submission descriptor input",
            "ephemeral run handle",
            "single observation",
            "artifact bundle shape",
        ),
        missing_capabilities=(
            "authoritative ExecutionAttempt lifecycle record",
            "started and finished timestamps",
            "raw artifact references",
            "persistent status updates",
        ),
        side_effect_level="P2",
        requires_authorization=True,
        next_task="PROM-T0022",
        source_anchors=(EXECUTION_LAYER_ANCHOR, BACKGROUND_FLOW_ANCHOR),
        notes=(
            "Existing DTOs are insufficient for durable attempt history or replay-safe "
            "side-effect recovery.",
        ),
    ),
    RunnerGapAuditFinding(
        capability_id="remote_execution_adapter",
        owner_package="chem_compute_ops",
        status=RunnerGapStatus.PARTIAL,
        current_models=(
            "chem_compute_ops.SshSlurmTransportProfile",
            "chem_compute_ops.OpenSshRemoteCommandExecutor",
            "chem_compute_ops.SshSlurmRunner",
        ),
        implemented_capabilities=(
            "profile-bound OpenSSH argument-list transport",
            "remote-root and command allowlist enforcement",
            "authorization-gated submit, poll, logs, collect, and cancel",
            "timeout and scheduler failure classification",
            "current-source MCP profile projection",
        ),
        missing_capabilities=(
            "integration receipt, event, artifact, and evidence refs",
            "authorized real runner lifecycle validation",
            "dependable-upstream promotion review",
        ),
        side_effect_level="P3-P4",
        requires_authorization=True,
        next_task="PROM-T0022",
        source_anchors=(
            EXECUTION_LAYER_ANCHOR,
            BACKGROUND_FLOW_ANCHOR,
            AUTHORIZATION_ANCHOR,
        ),
        notes=(
            "Developer MCP remote tools remain separate operator surfaces and cannot "
            "supply product RunnerPort evidence.",
            "PROM-T0023 owns the first authorized real lifecycle through this adapter.",
        ),
    ),
    RunnerGapAuditFinding(
        capability_id="recovery_and_cancellation",
        owner_package="chem_compute_ops",
        status=RunnerGapStatus.PARTIAL,
        current_models=(
            "chem_compute_ops.event_replay.reduce_lifecycle_event_stream",
            "chem_compute_ops.repair_ops.plan_recovery_admission_events",
        ),
        implemented_capabilities=(
            "cancelled/retried/reentered lifecycle markers",
            "recovery admission planning",
        ),
        missing_capabilities=(
            "runner cancel port",
            "remote cancellation adapter",
            "timeout observation",
            "authorized recovery dispatch",
        ),
        side_effect_level="P2-P4",
        requires_authorization=True,
        next_task="PROM-T0022",
        source_anchors=(BACKGROUND_FLOW_ANCHOR, AUTHORIZATION_ANCHOR),
        notes=(
            "Lifecycle reduction reports existing event history; it does not perform "
            "cancellation or recovery execution.",
        ),
    ),
)


def audit_runner_gaps() -> tuple[RunnerGapAuditFinding, ...]:
    return RUNNER_GAP_AUDIT
