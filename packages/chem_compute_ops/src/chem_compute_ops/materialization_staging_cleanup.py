"""Explicit authorized removal of an original materialization's retained staging alias."""

from __future__ import annotations

import json
import math
import os
from collections.abc import Callable
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from typing import Any, Literal, Self

from chem_compute_core.authorization import (
    AuthorizationDecisionEvaluationModel,
    AuthorizationEvidenceReceiptModel,
    AuthorizationTicketModel,
    evaluate_authorization_ticket_for_side_effect,
)
from chem_compute_core.contracts import GateStatus, RunnerArtifactCollectionRequest
from chem_compute_core.durable_state import durable_state_payload_sha256
from chem_compute_core.file_output import PinnedAliasRemovalError, PinnedOutputDirectory
from chem_compute_core.object_store import ArtifactStore
from pydantic import BaseModel, Field, model_validator

from chem_compute_ops.artifact_local_materialization import (
    ArtifactMaterializationPreparation,
    ArtifactMaterializationReconciliation,
    IdentityInt,
    _digest,
    _Model,
    _prepared_archive,
    _snapshot,
    read_materialization_reconciliation,
    reconcile_materialized_artifact,
)
from chem_compute_ops.ssh_slurm_runner import SshSlurmRunner

STAGING_CLEANUP_ACTION = "artifact.materialization.staging_cleanup"
STAGING_CLEANUP_PROFILE = "ops.artifact_materialization.staging_cleanup.v1"


class ArtifactMaterializationStagingCleanupPlan(_Model):
    contract_version: Literal["chem_compute_ops.materialization_staging_cleanup_plan.v1"] = (
        "chem_compute_ops.materialization_staging_cleanup_plan.v1"
    )
    plan_id: str
    preparation: ArtifactMaterializationPreparation
    file_identity: tuple[
        IdentityInt, IdentityInt, IdentityInt, IdentityInt, IdentityInt, IdentityInt, IdentityInt
    ]
    max_bytes: int = Field(strict=True, ge=0)

    @model_validator(mode="after")
    def validate_identity(self) -> Self:
        if (
            self.plan_id
            != "artifact.materialization.staging-cleanup.plan." + _unsigned(self, "plan_id")
            or any(type(v) is not int or v < 0 for v in self.file_identity)
            or self.file_identity[:5] != self.preparation.staged_file_identity[:5]
            or self.file_identity[6] != 2
            or self.preparation.original_artifact.byte_size > self.max_bytes
            or self.max_bytes > self.preparation.request.max_bytes
        ):
            raise ValueError("staging cleanup plan identity or budget mismatch")
        return self


class ArtifactMaterializationStagingCleanupRequest(_Model):
    plan: ArtifactMaterializationStagingCleanupPlan
    authorization_ticket: AuthorizationTicketModel | None = None
    operator: str = Field(min_length=1)
    purpose: str = Field(min_length=1)


class ArtifactMaterializationStagingCleanupReceipt(_Model):
    contract_version: Literal["chem_compute_ops.materialization_staging_cleanup_receipt.v1"] = (
        "chem_compute_ops.materialization_staging_cleanup_receipt.v1"
    )
    receipt_id: str
    request: ArtifactMaterializationStagingCleanupRequest
    authorization_receipt: AuthorizationEvidenceReceiptModel
    reconciliation: ArtifactMaterializationReconciliation

    @model_validator(mode="after")
    def validate_identity(self) -> Self:
        if (
            self.receipt_id
            != "artifact.materialization.staging-cleanup." + _unsigned(self, "receipt_id")
            or self.request.plan.preparation != self.reconciliation.preparation
            or self.request.plan.file_identity[:5] != self.reconciliation.receipt.file_identity[:5]
        ):
            raise ValueError("staging cleanup receipt identity mismatch")
        return self


class ArtifactMaterializationStagingCleanupError(RuntimeError):
    def __init__(
        self,
        stage: str,
        *,
        admission: AuthorizationEvidenceReceiptModel,
        attempted: bool = False,
        returned: bool = False,
        retained_identity: tuple[int, ...] | None = None,
        reconciliation: ArtifactMaterializationReconciliation | None = None,
    ) -> None:
        super().__init__(f"staging cleanup stopped at {stage}; inspect without blind retries")
        self.stage = stage
        self.authorization_receipt = _snapshot(admission)
        self.unlink_attempted = attempted
        self.unlink_returned = returned
        self.unlink_may_have_occurred = None if attempted and not returned else returned
        self.retained_identity = retained_identity
        self.reconciliation = _snapshot(reconciliation) if reconciliation is not None else None


def _unsigned(model: BaseModel, name: str) -> str:
    return durable_state_payload_sha256(model.model_dump(mode="json", exclude={name}))


def materialization_staging_cleanup_command(plan: ArtifactMaterializationStagingCleanupPlan) -> str:
    """Exact authorization data, never a shell command."""
    plan = _snapshot(plan)
    preparation = plan.preparation
    return json.dumps(
        {
            "action": STAGING_CLEANUP_ACTION,
            "profile": STAGING_CLEANUP_PROFILE,
            "plan_id": plan.plan_id,
            "preparation_id": preparation.preparation_id,
            "directory": preparation.request.destination_directory,
            "directory_identity": preparation.directory_identity,
            "staging_filename": preparation.staging_filename,
            "retained_filename": preparation.request.checkpoint.request.filename,
            "original_artifact": preparation.original_artifact.model_dump(mode="json"),
            "file_identity": plan.file_identity,
            "max_bytes": plan.max_bytes,
        },
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    )


def _pair(
    directory: PinnedOutputDirectory,
    preparation: ArtifactMaterializationPreparation,
    max_bytes: int,
) -> tuple[int, ...]:
    if directory.identity != preparation.directory_identity:
        raise ValueError("staging cleanup original directory identity changed")
    content, identity = directory.read_linked_pair(
        preparation.staging_filename,
        preparation.request.checkpoint.request.filename,
        max_bytes=max_bytes,
    )
    if (
        identity[:5] != preparation.staged_file_identity[:5]
        or len(content) != preparation.original_artifact.byte_size
        or sha256(content).hexdigest() != preparation.original_artifact.sha256
    ):
        raise ValueError("staging cleanup pair differs from the original staged artifact")
    return identity


def plan_materialization_staging_cleanup(
    preparation: ArtifactMaterializationPreparation,
    *,
    runner: SshSlurmRunner,
    artifact_store: ArtifactStore,
    collection_request: RunnerArtifactCollectionRequest,
    max_bytes: int,
) -> ArtifactMaterializationStagingCleanupPlan:
    """Read only: freeze the exact original two-link observation; never issue authority."""
    if not isinstance(preparation, ArtifactMaterializationPreparation):
        raise TypeError("explicit materialization preparation is required")
    preparation = _snapshot(preparation)
    collection_request = _snapshot(collection_request)
    if (
        type(max_bytes) is not int
        or not preparation.original_artifact.byte_size <= max_bytes <= preparation.request.max_bytes
    ):
        raise ValueError("staging cleanup requires an explicit bounded integer read budget")
    _prepared_archive(preparation, runner, artifact_store, collection_request)
    with PinnedOutputDirectory(Path(preparation.request.destination_directory)) as directory:
        identity = _pair(directory, preparation, max_bytes)
    payload: dict[str, Any] = dict(
        preparation=preparation, file_identity=identity, max_bytes=max_bytes
    )
    version = "chem_compute_ops.materialization_staging_cleanup_plan.v1"
    normalized = {
        "contract_version": version,
        **payload,
        "preparation": preparation.model_dump(mode="json"),
    }
    digest = durable_state_payload_sha256(json.loads(json.dumps(normalized)))
    return ArtifactMaterializationStagingCleanupPlan(
        plan_id="artifact.materialization.staging-cleanup.plan." + digest, **payload
    )


def _admission(
    request: ArtifactMaterializationStagingCleanupRequest, *, now: datetime | None = None
) -> AuthorizationDecisionEvaluationModel:
    ticket = request.authorization_ticket
    budget: Any = ticket.resource_limits.get("storage_bytes") if ticket is not None else None
    try:
        valid_budget = type(budget) in (int, float) and math.isfinite(budget) and budget >= 0
    except OverflowError:
        valid_budget = False
    if not valid_budget:
        # Reject non-finite/coercible values before the shared numeric comparison.
        ticket = None
    plan = request.plan
    return evaluate_authorization_ticket_for_side_effect(
        ticket,
        action=STAGING_CLEANUP_ACTION,
        target_environment="local",
        operator=request.operator,
        purpose=request.purpose,
        authoritative_refs=[plan.plan_id, plan.preparation.preparation_id],
        runner_profile_ref=STAGING_CLEANUP_PROFILE,
        command=materialization_staging_cleanup_command(plan),
        requested_resources={"storage_bytes": plan.preparation.original_artifact.byte_size},
        now=now,
    )


def cleanup_materialization_staging_alias(
    request: ArtifactMaterializationStagingCleanupRequest,
    *,
    runner: SshSlurmRunner,
    artifact_store: ArtifactStore,
    collection_request: RunnerArtifactCollectionRequest,
    revalidate: Callable[[], None] | None = None,
) -> ArtifactMaterializationStagingCleanupReceipt:
    """Remove only the selected original staging alias with current independent authority.

    Caller retains the plan and write intent before calling. Unknown unlink
    replies are not retried or adopted. Explicit original reconciliation can
    inspect a final file after interruption. Directory-owner races are outside
    this bounded trusted-directory contract; stat/unlink is not compare-delete.
    """
    request = _snapshot(request)
    collection_request = _snapshot(collection_request)
    admission = _admission(request)
    if admission.gate.status != GateStatus.PASS:
        raise ArtifactMaterializationStagingCleanupError("admission", admission=admission.receipt)
    attempted = returned = False
    observed = None
    plan = request.plan
    preparation = plan.preparation

    def guard() -> None:
        if revalidate is not None and revalidate() is not None:
            raise ValueError("staging cleanup revalidation must return None")
        if _admission(request).gate.status != GateStatus.PASS:
            raise ValueError("staging cleanup current authority expired")
        _prepared_archive(preparation, runner, artifact_store, collection_request)

    try:
        guard()
        with PinnedOutputDirectory(Path(preparation.request.destination_directory)) as directory:
            if _pair(directory, preparation, plan.max_bytes) != plan.file_identity:
                raise ValueError("staging cleanup changed from selected first observation")
            guard()
            directory.verify()
            attempted = True
            directory.remove_linked_alias(
                preparation.staging_filename,
                preparation.request.checkpoint.request.filename,
                expected_identity=plan.file_identity,
                max_bytes=plan.max_bytes,
            )
            returned = True
            observed = reconcile_materialized_artifact(
                preparation,
                runner=runner,
                artifact_store=artifact_store,
                collection_request=collection_request,
            )
            directory.verify()
            guard()
    except PinnedAliasRemovalError as error:
        attempted = error.unlink_attempted
        returned = error.unlink_returned
        raise ArtifactMaterializationStagingCleanupError(
            "unlink_or_verification",
            admission=admission.receipt,
            attempted=attempted,
            returned=returned,
            retained_identity=error.retained_identity,
            reconciliation=observed,
        ) from error
    except Exception as error:
        raise ArtifactMaterializationStagingCleanupError(
            "unlink_or_verification",
            admission=admission.receipt,
            attempted=attempted,
            returned=returned,
            retained_identity=None,
            reconciliation=observed,
        ) from error
    payload: dict[str, Any] = dict(
        request=request, authorization_receipt=admission.receipt, reconciliation=observed
    )
    normalized = {
        "contract_version": "chem_compute_ops.materialization_staging_cleanup_receipt.v1",
        **{key: value.model_dump(mode="json") for key, value in payload.items()},
    }
    return ArtifactMaterializationStagingCleanupReceipt(
        receipt_id="artifact.materialization.staging-cleanup."
        + durable_state_payload_sha256(normalized),
        **payload,
    )


def read_materialization_staging_cleanup(
    receipt: ArtifactMaterializationStagingCleanupReceipt,
    *,
    runner: SshSlurmRunner,
    artifact_store: ArtifactStore,
    collection_request: RunnerArtifactCollectionRequest,
) -> ArtifactMaterializationStagingCleanupReceipt:
    """Historical read only; no current authority, unlink, ticket or automatic repeat."""
    receipt = _snapshot(receipt)
    admission = _admission(receipt.request, now=receipt.authorization_receipt.created_at)
    if admission.gate.status != GateStatus.PASS or _digest(admission.receipt) != _digest(
        receipt.authorization_receipt
    ):
        raise ValueError("staging cleanup historical admission mismatch")
    read_materialization_reconciliation(
        receipt.reconciliation,
        runner=runner,
        artifact_store=artifact_store,
        collection_request=collection_request,
    )
    preparation = receipt.request.plan.preparation
    with PinnedOutputDirectory(Path(preparation.request.destination_directory)) as directory:
        if directory.identity != preparation.directory_identity:
            raise ValueError("staging cleanup original directory changed")
        try:
            os.stat(preparation.staging_filename, dir_fd=directory.fd, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            raise ValueError("staging cleanup alias reappeared")
        directory.verify()
    return receipt
