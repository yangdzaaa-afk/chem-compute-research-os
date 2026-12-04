"""Versioned coherent monitor-snapshot observation contracts."""

from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import datetime
from enum import StrEnum
from typing import Any, Literal, cast

from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_core.transport_observation import (
    TransportObservationError,
    TransportObservationReceipt,
    TransportPathObservation,
    TransportReceiptStatus,
)

MONITOR_SNAPSHOT_CONTRACT_VERSION = "chem_compute_core.monitor_snapshot.v1"
MONITOR_LOG_MAX_CHARS = 256 * 1024
MONITOR_PROGRESS_MAX_ITEMS = 256
MONITOR_PROGRESS_MAX_ITEM_BYTES = 256 * 1024
_NON_TRANSACTIONAL_LIMITATION = "scheduler_sources_not_transactionally_atomic"


class _FrozenDict(dict[str, Any]):
    def _immutable(self, *_args: Any, **_kwargs: Any) -> None:
        raise TypeError("monitor observation mappings are immutable")

    __setitem__ = _immutable
    __delitem__ = _immutable
    clear = _immutable
    pop = _immutable
    setdefault = _immutable
    update = _immutable

    def popitem(self) -> tuple[str, Any]:
        raise TypeError("monitor observation mappings are immutable")

    __ior__ = _immutable  # type: ignore[assignment]


def _freeze_json(value: Any) -> Any:
    if isinstance(value, Mapping):
        return _FrozenDict({str(key): _freeze_json(item) for key, item in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze_json(item) for item in value)
    return value


def _freeze_mapping(value: Mapping[str, Any]) -> Mapping[str, Any]:
    return cast(Mapping[str, Any], _freeze_json(value))


def _json_size_bytes(value: Any) -> int:
    try:
        return len(
            json.dumps(
                value,
                ensure_ascii=False,
                separators=(",", ":"),
                sort_keys=True,
            ).encode("utf-8")
        )
    except (TypeError, ValueError) as exc:
        raise ValueError("monitor payload observations must be JSON serializable") from exc


class MonitorClockDomain(StrEnum):
    CLIENT = "client"
    REMOTE_HOST = "remote_host"
    SCHEDULER = "scheduler"


class MonitorSourceKind(StrEnum):
    QUEUE = "queue"
    NODES = "nodes"
    PARTITIONS = "partitions"
    JOB_DETAIL = "job_detail"
    ACCOUNTING = "accounting"
    VASP_PROGRESS = "vasp_progress"
    LOG = "log"
    IMAGE_DISCOVERY = "image_discovery"
    TRANSPORT_PROTOCOL = "transport_protocol"


class MonitorSourceStatus(StrEnum):
    OBSERVED = "observed"
    MISSING = "missing"
    FAILED = "failed"
    NOT_APPLICABLE = "not_applicable"


class MonitorSnapshotStatus(StrEnum):
    COMPLETED = "completed"
    PARTIAL = "partial"
    FAILED = "failed"
    BLOCKED = "blocked"


class MonitorSourceObservation(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    source_id: str = Field(min_length=1)
    kind: MonitorSourceKind
    required: bool
    status: MonitorSourceStatus
    raw_started_at: str | None = None
    raw_completed_at: str | None = None
    clock_domain: MonitorClockDomain
    comparable_to_observed_at: bool = False
    error: TransportObservationError | None = None
    limitations: tuple[str, ...] = ()

    @model_validator(mode="after")
    def validate_source_observation(self) -> MonitorSourceObservation:
        if self.clock_domain != MonitorClockDomain.CLIENT and self.comparable_to_observed_at:
            raise ValueError("non-client monitor clocks cannot be compared with observed_at")
        if self.status == MonitorSourceStatus.FAILED:
            if self.error is None:
                raise ValueError("failed monitor sources require a sanitized error")
        elif self.error is not None:
            raise ValueError("only failed monitor sources may carry an error")
        return self


class MonitorJobObservations(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    requested_job_ids: tuple[str, ...]
    lookup_by_job: Mapping[str, Mapping[str, Any] | None] = Field(default_factory=dict)
    errors_by_job: Mapping[str, TransportObservationError] = Field(default_factory=dict)
    accounting_by_job: Mapping[str, Mapping[str, Any] | None] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_job_coverage(self) -> MonitorJobObservations:
        requested = self.requested_job_ids
        if any(not job_id for job_id in requested):
            raise ValueError("requested job IDs must not be blank")
        if len(requested) != len(set(requested)):
            raise ValueError("requested job IDs must be unique")

        requested_set = set(requested)
        if set(self.lookup_by_job) != requested_set:
            raise ValueError("lookup_by_job must contain every requested job ID")
        if not set(self.errors_by_job).issubset(requested_set):
            raise ValueError("errors_by_job cannot contain unrequested job IDs")
        if not set(self.accounting_by_job).issubset(requested_set):
            raise ValueError("accounting_by_job cannot contain unrequested job IDs")

        for job_id in requested:
            has_lookup = self.lookup_by_job[job_id] is not None
            has_error = job_id in self.errors_by_job
            if has_lookup == has_error:
                raise ValueError(
                    "each requested job requires exactly one lookup or sanitized error"
                )
        object.__setattr__(self, "lookup_by_job", _freeze_mapping(self.lookup_by_job))
        object.__setattr__(self, "errors_by_job", _freeze_mapping(self.errors_by_job))
        object.__setattr__(
            self,
            "accounting_by_job",
            _freeze_mapping(self.accounting_by_job),
        )
        return self


class MonitorNodeObservation(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    physical_node_id: str = Field(min_length=1)
    state: str = Field(min_length=1)
    partitions: tuple[str, ...] = ()
    allocated_cpus: int = Field(ge=0)
    idle_cpus: int = Field(ge=0)
    other_cpus: int = Field(ge=0)
    total_cpus: int = Field(gt=0)
    is_full_node_idle: bool
    eligibility_reason: str = Field(min_length=1)
    raw_cpu_state: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_cpu_state(self) -> MonitorNodeObservation:
        if self.allocated_cpus + self.idle_cpus + self.other_cpus != self.total_cpus:
            raise ValueError("named Slurm CPU fields must sum to total_cpus")
        expected_full_idle = (
            self.state == "idle"
            and self.allocated_cpus == 0
            and self.idle_cpus == self.total_cpus
            and self.other_cpus == 0
        )
        if self.is_full_node_idle != expected_full_idle:
            raise ValueError("is_full_node_idle must match exact Slurm idle CPU state")
        return self


class MonitorLogObservation(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    logical_name: str = Field(min_length=1)
    source_ref: str = Field(min_length=1)
    path_observation: TransportPathObservation
    tail: str = Field(default="", max_length=MONITOR_LOG_MAX_CHARS)
    truncated: bool = False


class MonitorImageObservation(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    image_id: str = Field(min_length=1)
    role: str = Field(min_length=1)
    workdir_observation: TransportPathObservation
    logs: tuple[MonitorLogObservation, ...] = ()


class MonitorWarningClass(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    warning_class: str = Field(min_length=1)
    count: int = Field(gt=0)
    samples: tuple[str, ...] = Field(default=(), max_length=3)
    source_refs: tuple[str, ...] = ()
    fatal: Literal[False] = False

    @model_validator(mode="after")
    def validate_warning_count(self) -> MonitorWarningClass:
        if self.count < len(self.samples):
            raise ValueError("warning count cannot be smaller than its sample count")
        return self


class MonitorFatalMarker(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    marker: str = Field(min_length=1)
    count: int = Field(gt=0)
    samples: tuple[str, ...] = Field(default=(), max_length=3)
    source_refs: tuple[str, ...] = ()
    fatal: Literal[True] = True

    @model_validator(mode="after")
    def validate_fatal_count(self) -> MonitorFatalMarker:
        if self.count < len(self.samples):
            raise ValueError("fatal-marker count cannot be smaller than its sample count")
        return self


class MonitorSnapshotReceipt(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: str = Field(
        default=MONITOR_SNAPSHOT_CONTRACT_VERSION,
        pattern=r"^chem_compute_core\.monitor_snapshot\.v1$",
    )
    snapshot_id: str = Field(min_length=1)
    observed_at: datetime
    target: str = Field(min_length=1)
    status: MonitorSnapshotStatus
    transport_receipt: TransportObservationReceipt
    sources: tuple[MonitorSourceObservation, ...] = ()
    queue: Mapping[str, Any] = Field(default_factory=dict)
    partition_topology: Mapping[str, Any] = Field(default_factory=dict)
    nodes: tuple[MonitorNodeObservation, ...] = ()
    jobs: MonitorJobObservations | None = None
    progress: tuple[Mapping[str, Any], ...] = Field(
        default=(),
        max_length=MONITOR_PROGRESS_MAX_ITEMS,
    )
    logs: tuple[MonitorLogObservation, ...] = ()
    images: tuple[MonitorImageObservation, ...] = ()
    warning_classes: tuple[MonitorWarningClass, ...] = ()
    fatal_markers: tuple[MonitorFatalMarker, ...] = ()
    tasks: tuple[Mapping[str, Any], ...] = ()
    deadline_exceeded: bool = False
    timeout_seconds: int | None = Field(default=None, ge=1, le=300)
    limitations: tuple[str, ...] = (_NON_TRANSACTIONAL_LIMITATION,)
    terminal_state: Literal["not_established"] = "not_established"
    freshness_status: Literal["not_assessed"] = "not_assessed"
    can_unlock_dependencies: Literal[False] = False
    can_promote_to_success: Literal[False] = False

    @model_validator(mode="after")
    def validate_snapshot_boundary(self) -> MonitorSnapshotReceipt:
        if self.observed_at.tzinfo is None or self.observed_at.utcoffset() is None:
            raise ValueError("monitor snapshots require timezone-aware observed_at")
        if self.observed_at != self.transport_receipt.observed_at:
            raise ValueError("snapshot and transport observed_at values must match")
        if (
            self.transport_receipt.target is not None
            and self.target != self.transport_receipt.target
        ):
            raise ValueError("snapshot target must match the transport receipt target")
        transport_status = self.transport_receipt.status
        if transport_status == TransportReceiptStatus.NOT_APPLICABLE:
            raise ValueError("monitor snapshots require an applicable transport receipt")
        if (
            transport_status == TransportReceiptStatus.BLOCKED
            and self.status != MonitorSnapshotStatus.BLOCKED
        ):
            raise ValueError("blocked transport must produce a blocked snapshot")
        if (
            transport_status == TransportReceiptStatus.FAILED
            and self.status != MonitorSnapshotStatus.FAILED
        ):
            raise ValueError("failed transport must produce a failed snapshot")
        if (
            transport_status == TransportReceiptStatus.PARTIAL
            and self.status == MonitorSnapshotStatus.COMPLETED
        ):
            raise ValueError("partial transport cannot produce a completed snapshot")
        source_ids = [source.source_id for source in self.sources]
        if len(source_ids) != len(set(source_ids)):
            raise ValueError("monitor source IDs must be unique")
        if self.status == MonitorSnapshotStatus.COMPLETED and (
            transport_status != TransportReceiptStatus.COMPLETED
            or any(
                source.status == MonitorSourceStatus.FAILED
                or (source.required and source.status != MonitorSourceStatus.OBSERVED)
                for source in self.sources
            )
        ):
            raise ValueError("completed snapshots cannot hide transport or source failures")
        if _NON_TRANSACTIONAL_LIMITATION not in self.limitations:
            raise ValueError("monitor snapshots must disclose scheduler non-atomicity")
        for item in self.progress:
            if _json_size_bytes(item) > MONITOR_PROGRESS_MAX_ITEM_BYTES:
                raise ValueError("monitor progress observation exceeds its byte limit")
        object.__setattr__(self, "queue", _freeze_mapping(self.queue))
        object.__setattr__(
            self,
            "partition_topology",
            _freeze_mapping(self.partition_topology),
        )
        object.__setattr__(
            self,
            "progress",
            tuple(_freeze_mapping(item) for item in self.progress),
        )
        return self
