"""Versioned transport and path-observation contracts."""

from __future__ import annotations

import re
from datetime import datetime
from enum import StrEnum
from pathlib import PurePosixPath
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

TRANSPORT_OBSERVATION_CONTRACT_VERSION = "chem_compute_core.transport_observation.v1"
_SHA256_PATTERN = re.compile(r"[0-9a-f]{64}")


class TransportOperation(StrEnum):
    PROCESS = "process"
    FILE_PROBE = "file_probe"
    TAIL_READ = "tail_read"
    SNAPSHOT = "snapshot"
    PARSER_INPUT = "parser_input"


class TransportExecutionLocation(StrEnum):
    LOCAL_PROCESS = "local_process"
    REMOTE_TARGET = "remote_target"
    LOCAL_SNAPSHOT = "local_snapshot"
    FIXTURE = "fixture"


class TransportKind(StrEnum):
    LOCAL_SUBPROCESS = "local_subprocess"
    LOCAL_FILESYSTEM = "local_filesystem"
    SSH_COMMAND = "ssh_command"
    SNAPSHOT_REPLAY = "snapshot_replay"
    FIXTURE = "fixture"


class TransportPathDomain(StrEnum):
    LOCAL_FILESYSTEM = "local_filesystem"
    REMOTE_POSIX = "remote_posix"
    NOT_APPLICABLE = "not_applicable"


class TransportMissingPolicy(StrEnum):
    REQUIRED = "required"
    REPORT = "report"
    NOT_APPLICABLE = "not_applicable"


class TransportPathStatus(StrEnum):
    OBSERVED = "observed"
    MISSING = "missing"
    FAILED = "failed"
    NOT_APPLICABLE = "not_applicable"


class TransportReceiptStatus(StrEnum):
    COMPLETED = "completed"
    PARTIAL = "partial"
    FAILED = "failed"
    BLOCKED = "blocked"
    NOT_APPLICABLE = "not_applicable"


class TransportObservationError(BaseModel):
    model_config = ConfigDict(frozen=True)

    failure_class: str = Field(min_length=1)
    message: str = Field(min_length=1)
    retryable: bool = False


class TransportPathObservation(BaseModel):
    model_config = ConfigDict(frozen=True)

    logical_name: str = Field(min_length=1)
    path_domain: TransportPathDomain
    requested_path: str | None
    resolved_path: str | None
    local_materialization_path: str | None = None
    missing_policy: TransportMissingPolicy
    status: TransportPathStatus
    exists: bool | None
    byte_size: int | None = Field(default=None, ge=0)
    content_sha256: str | None = None
    error: TransportObservationError | None = None

    @model_validator(mode="after")
    def validate_path_state(self) -> TransportPathObservation:
        if self.path_domain == TransportPathDomain.REMOTE_POSIX:
            for value in (self.requested_path, self.resolved_path):
                if value is None:
                    continue
                if "\\" in value or not PurePosixPath(value).is_absolute():
                    raise ValueError("remote_posix observations require absolute POSIX paths")

        not_applicable = self.status == TransportPathStatus.NOT_APPLICABLE
        if not_applicable:
            if (
                self.path_domain != TransportPathDomain.NOT_APPLICABLE
                or self.missing_policy != TransportMissingPolicy.NOT_APPLICABLE
                or self.requested_path is not None
                or self.resolved_path is not None
                or self.local_materialization_path is not None
                or self.exists is not None
                or self.byte_size is not None
                or self.content_sha256 is not None
                or self.error is not None
            ):
                raise ValueError("not_applicable observations cannot claim a path or result")
            return self

        if self.path_domain == TransportPathDomain.NOT_APPLICABLE:
            raise ValueError("not_applicable path domain requires not_applicable status")
        if self.missing_policy == TransportMissingPolicy.NOT_APPLICABLE:
            raise ValueError("not_applicable missing policy requires not_applicable status")
        if self.requested_path is None:
            raise ValueError("path observations require requested_path")

        if self.status == TransportPathStatus.OBSERVED:
            if self.exists is not True or self.resolved_path is None or self.error is not None:
                raise ValueError("observed paths require exists=true and resolved_path")
        elif self.status == TransportPathStatus.MISSING:
            if self.exists is not False or self.resolved_path is not None or self.error is not None:
                raise ValueError(
                    "missing paths require exists=false without resolved_path or error"
                )
        elif self.status == TransportPathStatus.FAILED and self.error is None:
            raise ValueError("failed path observations require a sanitized error")

        if self.content_sha256 is not None and (
            self.exists is not True or _SHA256_PATTERN.fullmatch(self.content_sha256) is None
        ):
            raise ValueError("content_sha256 requires an observed path and lowercase SHA-256")
        if self.byte_size is not None and self.exists is not True:
            raise ValueError("byte_size requires an observed path")
        return self


class TransportObservationReceipt(BaseModel):
    model_config = ConfigDict(frozen=True)

    contract_version: str = Field(
        default=TRANSPORT_OBSERVATION_CONTRACT_VERSION,
        pattern=r"^chem_compute_core\.transport_observation\.v1$",
    )
    operation: TransportOperation
    execution_location: TransportExecutionLocation
    transport: TransportKind
    target: str | None
    client_workdir: str | None
    observed_at: datetime
    status: TransportReceiptStatus
    observations: tuple[TransportPathObservation, ...] = ()
    stdout_truncated: bool = False
    stderr_truncated: bool = False
    limitations: tuple[str, ...] = ()
    can_promote_to_success: Literal[False] = False

    @model_validator(mode="after")
    def validate_transport_boundary(self) -> TransportObservationReceipt:
        if self.observed_at.tzinfo is None or self.observed_at.utcoffset() is None:
            raise ValueError("transport observations require a timezone-aware observed_at")
        if (
            self.execution_location == TransportExecutionLocation.REMOTE_TARGET
            or self.transport == TransportKind.SSH_COMMAND
        ) and not self.target:
            raise ValueError("remote transport observations require target")
        if self.transport == TransportKind.SSH_COMMAND and (
            self.execution_location != TransportExecutionLocation.REMOTE_TARGET
        ):
            raise ValueError("ssh_command transport requires remote_target execution")
        if self.execution_location == TransportExecutionLocation.FIXTURE and (
            self.transport != TransportKind.FIXTURE
        ):
            raise ValueError("fixture execution requires fixture transport")
        if self.execution_location == TransportExecutionLocation.LOCAL_SNAPSHOT and (
            self.transport != TransportKind.SNAPSHOT_REPLAY
        ):
            raise ValueError("local_snapshot execution requires snapshot_replay transport")
        if (
            self.execution_location != TransportExecutionLocation.FIXTURE
            and not self.client_workdir
        ):
            raise ValueError("non-fixture transport observations require client_workdir")
        return self
