"""Persistently materialize confirmed original submission archives without overwrite."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Literal

from chem_compute_core.durable_state import durable_state_payload_sha256 as digest
from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    configured_execution_mode,
)
from chem_compute_ops.artifact_local_materialization import (
    ARTIFACT_MATERIALIZATION_PROFILE,
    ArtifactMaterializationPreparation,
    ArtifactMaterializationReceipt,
    ArtifactMaterializationRequest,
    artifact_materialization_command,
    read_materialization_reconciliation,
    read_materialized_artifact,
    reconcile_materialized_artifact,
)
from chem_compute_ops.durable_artifact_archive import DurableArtifactArchiver
from chem_compute_ops.durable_artifact_materialization import (
    DurableArtifactMaterializationError,
    DurableArtifactMaterializer,
)
from chem_compute_ops.durable_materialization_staging_cleanup import (
    DurableMaterializationStagingCleaner,
    DurableMaterializationStagingCleanupError,
)
from chem_compute_ops.materialization_staging_cleanup import (
    STAGING_CLEANUP_ACTION,
    STAGING_CLEANUP_PROFILE,
    ArtifactMaterializationStagingCleanupRequest,
    materialization_staging_cleanup_command,
    plan_materialization_staging_cleanup,
)
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore
from chem_compute_vasp.submission_service import VaspSubmissionLocatorRequest
from chem_mcp_shared import ToolSpec
from pydantic import BaseModel, ConfigDict, Field, model_validator
from vasp_submission_factory import build_vasp_submission_output_source

from servers import authorization as auth
from servers.local_artifact_authority import (
    archive_destination,
    current_local_artifact_authority,
)
from servers.vasp_submission_archive import (
    _checkpoint,
    _ObservedJournal,
    _OriginalRunner,
    _ScopedStore,
)
from servers.vasp_submission_outputs import _FILES, _collection

_MAX_BYTES = 8 * 1024**2
_MAX_RECORD_BYTES = 128_000_000
_RECORD_ACTION = "artifact.materialization.record"


class SubmissionMaterializationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    submission: VaspSubmissionLocatorRequest
    operation: Literal[
        "materialize", "inspect", "reconcile", "cleanup_staging", "inspect_cleanup"
    ] = "materialize"
    artifact_names: list[Literal[*_FILES]] = Field(min_length=1, max_length=len(_FILES))
    max_transfer_bytes: int = Field(strict=True, ge=0, le=128 * 1024**2)
    expected_source_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    expected_collection_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    archive_id: str = Field(pattern=r"^artifact-archive\.[0-9a-f]{64}$")
    expected_archive_checkpoint_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    filename: Literal[*_FILES]
    max_bytes: int = Field(strict=True, ge=0, le=_MAX_BYTES)
    execute: bool = Field(default=False, strict=True)
    dry_run: bool = Field(default=False, strict=True)
    destination_directory: str | None = Field(default=None, min_length=1)
    materialization_project_lease_path: str | None = Field(default=None, min_length=1)
    operator: str | None = Field(default=None, min_length=1)
    purpose: str | None = Field(default=None, min_length=1)
    materialization_id: str | None = Field(
        default=None, pattern=r"^artifact-materialization\.[0-9a-f]{64}$"
    )
    expected_record_sha256: str | None = Field(default=None, pattern="^[0-9a-f]{64}$")
    expected_cleanup_record_sha256: str | None = Field(default=None, pattern="^[0-9a-f]{64}$")
    max_total_record_bytes: int | None = Field(
        default=None, strict=True, ge=0, le=_MAX_RECORD_BYTES
    )

    @model_validator(mode="after")
    def validate_plan(self):
        if len(set(self.artifact_names)) != len(self.artifact_names):
            raise ValueError("original materialization plan requires unique filenames")
        if self.filename not in self.artifact_names:
            raise ValueError("original materialization filename missing from collection plan")
        write_fields = (
            self.destination_directory,
            self.materialization_project_lease_path,
            self.operator,
            self.purpose,
        )
        if self.operation == "materialize":
            if any(value is None for value in write_fields) or any(
                value is not None
                for value in (
                    self.materialization_id,
                    self.expected_record_sha256,
                    self.expected_cleanup_record_sha256,
                    self.max_total_record_bytes,
                )
            ):
                raise ValueError("materialization requires an existing directory and local scope")
        elif self.operation in {"reconcile", "cleanup_staging"}:
            if self.destination_directory is not None or any(
                value is None
                for value in (
                    self.materialization_id,
                    self.expected_record_sha256,
                    self.max_total_record_bytes,
                    self.materialization_project_lease_path,
                    self.operator,
                    self.purpose,
                )
            ):
                raise ValueError(
                    "recovery requires the latest record pin and current local operation scope"
                )
            if self.operation == "reconcile" and self.expected_cleanup_record_sha256 is not None:
                raise ValueError("confirmation does not accept cleanup record pins")
        elif self.operation == "inspect_cleanup":
            if any(value is not None for value in write_fields) or any(
                value is None
                for value in (
                    self.materialization_id,
                    self.expected_record_sha256,
                    self.max_total_record_bytes,
                )
            ):
                raise ValueError(
                    "cleanup inspection requires current original record pins and budgets"
                )
        elif self.materialization_id is None or any(
            value is not None
            for value in (
                *write_fields,
                self.expected_record_sha256,
                self.expected_cleanup_record_sha256,
                self.max_total_record_bytes,
            )
        ):
            raise ValueError("inspection requires only the original durable materialization ID")
        if self.operation not in {"inspect", "inspect_cleanup"} and (
            not self.operator.strip() or not self.purpose.strip()
        ):
            raise ValueError("materialization operator and purpose must be nonblank")
        return self


def tools():
    return [
        ToolSpec(
            name="vasp_submission_materialization",
            description=(
                "Materialize one confirmed archived original VASP submission filename into an "
                "explicit existing external evidence directory, or inspect latest durable state. "
                "Daily assist/reproducible only; preview by default. Requires the original saved "
                "collection plan, source/collection/archive checkpoint pins and byte budgets. "
                "New publication requires independent current local/materialize project scope. "
                "Uses the original fixed submission database for exclusive ownership, durable "
                "pre-publication preparation and final receipt. Existing files are never adopted "
                "or overwritten. Unknown publication/ownership requires explicit reconciliation; "
                "ordinary calls never take over or republish. Completed replay and inspection "
                "are read-only without issuing tickets, byte transport or writable database open. "
                "Multiple files may share a directory; publication is atomic per file only. "
                "Explicit operation=reconcile requires materialization_id, expected_record_sha256, "
                "max_total_record_bytes and independent current artifact.materialization.record scope. "
                "Derive the directory/preparation only from latest history; confirm only an already "
                "published original single-link file. No publication, cleanup or unknown-state retry. "
                "Explicit cleanup_staging uses independent current staging-cleanup action/profile, "
                "persists an intent in the original database and removes only the exact retained "
                "staging alias. It never confirms the main record. inspect_cleanup is read-only; "
                "completed cleanup replay requires the exact expected_cleanup_record_sha256. "
                "An unresolved cleanup intent never retries deletion. Both cleanup operations "
                "require the current main record pin and file/record budgets. "
                "The original signed source/runtime must remain valid. No directory creation, "
                "submission, new collection, scientific claim or capability promotion."
            ),
            input_schema=SubmissionMaterializationRequest.model_json_schema(),
            handler=vasp_submission_materialization,
            annotations={
                "readOnlyHint": False,
                "destructiveHint": True,
                "idempotentHint": False,
                "openWorldHint": True,
            },
        )
    ]


def _directory(value, evidence, store_root):
    path = Path(value)
    if (
        not path.is_absolute()
        or str(path) != value
        or ".." in path.parts
        or any(ord(c) < 32 or ord(c) == 127 for c in value)
        or not path.is_relative_to(evidence)
        or path == evidence
    ):
        raise ValueError("materialization requires a normalized dedicated evidence directory")
    auth.assert_no_reparse_path(Path(path.anchor), path)
    auth.assert_outside_runtime_roots(path)
    if path.resolve() != path or not path.is_dir():
        raise ValueError("materialization requires an existing physical directory")
    if path.is_relative_to(store_root) or store_root.is_relative_to(path):
        raise ValueError("materialization directory must be separate from archive storage")
    return path


def _receipt(record):
    value = record.payload["receipt"]
    return ArtifactMaterializationReceipt.model_validate(value) if value is not None else None


def _summary(record):
    receipt = _receipt(record)
    return {
        "materialization_id": record.key.entity_id,
        "materialization_revision": record.revision,
        "materialization_active": record.payload["active"],
        "publication_pending": record.payload["publication_pending"],
        "materialization_complete": receipt is not None and not record.payload["active"],
        "materialization_preparation": record.payload["preparation"],
        "materialization_receipt": receipt.model_dump(mode="json") if receipt else None,
        "record": record.model_dump(mode="json"),
        "record_sha256": digest(record.model_dump(mode="json")),
    }


def _canonical(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode("ascii")


def _cleanup_summary(record):
    return {
        "cleanup_id": record.key.entity_id,
        "cleanup_revision": record.revision,
        "cleanup_complete": record.payload["receipt"] is not None,
        "cleanup_record": record.model_dump(mode="json"),
        "cleanup_record_sha256": digest(record.model_dump(mode="json")),
    }


def _staging_cleanup(
    request,
    *,
    source,
    collection,
    latest,
    runner,
    store,
    source_guard,
    state,
    evidence,
    store_root,
    materializer,
    result,
):
    cleaner = DurableMaterializationStagingCleaner(
        store=SqliteDurableStateStore(database_path=source.state_database, read_only=True),
        state_namespace="vasp_submission",
    )
    cleanup_record = None
    facts = {"unlink_attempted": False, "unlink_returned": False, "unlink_may_have_occurred": False}
    main_record = latest
    try:
        # Main reads and independent cleanup writes share one trusted original database.
        if len(_canonical(latest.payload)) > request.max_total_record_bytes:
            raise ValueError("cleanup original record exceeds caller record budget")
        cleanup_record = cleaner.read(latest.key.entity_id)
        if request.expected_cleanup_record_sha256 is not None and (
            cleanup_record is None
            or digest(cleanup_record.model_dump(mode="json"))
            != request.expected_cleanup_record_sha256
        ):
            raise ValueError("cleanup requires the exact latest cleanup record pin")
        if cleanup_record is not None:
            if len(_canonical(cleanup_record.payload)) > request.max_total_record_bytes:
                raise ValueError("cleanup history exceeds caller record budget")
            complete = cleanup_record.payload["receipt"] is not None
            if complete:
                if (
                    request.operation == "cleanup_staging"
                    and request.expected_cleanup_record_sha256 is None
                ):
                    raise ValueError("completed cleanup replay requires its exact record pin")
                outcome = cleaner.verify_completed(
                    latest.key.entity_id,
                    expected_record_sha256=request.expected_record_sha256,
                    expected_cleanup_record_sha256=digest(cleanup_record.model_dump(mode="json")),
                    max_bytes=request.max_bytes,
                    max_record_bytes=request.max_total_record_bytes,
                    runner=runner,
                    artifact_store=store,
                )
                source_guard()
                if (
                    materializer.read(latest.key.entity_id) != outcome.materialization_record
                    or cleaner.read(latest.key.entity_id) != outcome.record
                ):
                    raise ValueError("cleanup replay history changed before return")
                return result(
                    status="inspected_cleanup"
                    if request.operation == "inspect_cleanup"
                    else "staging_cleaned",
                    staging_cleanup_verified=True,
                    local_file_verified=True,
                    side_effects_executed=False,
                    **facts,
                    **_summary(outcome.materialization_record),
                    **_cleanup_summary(outcome.record),
                )
            facts = dict.fromkeys(facts, None)
            source_guard()
            if (
                materializer.read(latest.key.entity_id) != latest
                or cleaner.read(latest.key.entity_id) != cleanup_record
            ):
                raise ValueError("unresolved cleanup history changed during inspection")
            return result(
                status="inspected_cleanup" if request.operation == "inspect_cleanup" else "BLOCK",
                blockers=[]
                if request.operation == "inspect_cleanup"
                else ["original_staging_cleanup_requires_explicit_inspection"],
                side_effects_executed=False,
                **facts,
                **_summary(latest),
                **_cleanup_summary(cleanup_record),
            )
        if request.operation == "inspect_cleanup":
            raise ValueError("original staging cleanup history is missing")
        if (
            latest.payload["receipt"] is not None
            or not latest.payload["active"]
            or not latest.payload["publication_pending"]
            or latest.payload["preparation"] is None
        ):
            raise ValueError("staging cleanup requires the retained original pending preparation")
        preparation = ArtifactMaterializationPreparation.model_validate_json(
            json.dumps(latest.payload["preparation"]), strict=True
        )
        directory = _directory(preparation.request.destination_directory, evidence, store_root)
        plan = plan_materialization_staging_cleanup(
            preparation,
            runner=runner,
            artifact_store=store,
            collection_request=collection,
            max_bytes=min(request.max_bytes, preparation.request.max_bytes),
        )
        cleanup_request = ArtifactMaterializationStagingCleanupRequest(
            plan=plan, operator=request.operator, purpose=request.purpose
        )

        def payload_bytes(value):
            return len(
                _canonical(
                    {
                        "materialization_record": latest.model_dump(mode="json"),
                        "request": value.model_dump(mode="json"),
                        "receipt": None,
                    }
                )
            )

        if payload_bytes(cleanup_request) > request.max_total_record_bytes:
            raise ValueError("staging cleanup intent exceeds caller record budget")
        if not os.environ.get("CHEM_COMPUTE_EVIDENCE_ROOT"):
            raise ValueError("cleanup explicit environment evidence root required")
        context = {"project_root": str(source.project_root)}

        def check_source():
            source_guard()
            _directory(str(directory), evidence, store_root)
            with auth.project_authorization_scope(str(source.project_root), read_only=True):
                configured = auth.configured_authorization_context(
                    context, create_directories=False
                )
            if Path(configured["evidence_root"]) != evidence:
                raise ValueError("cleanup current evidence root differs from original scope")
            if materializer.read(latest.key.entity_id) != latest:
                raise ValueError("cleanup original materialization record changed")

        command = materialization_staging_cleanup_command(plan)
        check_source()
        with auth.project_authorization_scope(str(source.project_root)):
            state["internal_ticket_issue_attempted"] = True
            issued = auth.issue_project_operation_ticket(
                {**context, "project_lease_path": request.materialization_project_lease_path},
                action=STAGING_CLEANUP_ACTION,
                engine="vasp",
                operation="materialize",
                target="local",
                remote_paths=[],
                expected_artifacts=[request.filename],
                command_candidates=[command],
            )
        if issued.get("status") != "authorized" or not issued.get("ticket_path"):
            raise ValueError("current original staging cleanup authority denied")

        def current():
            with auth.project_authorization_scope(str(source.project_root), read_only=True):
                return current_local_artifact_authority(
                    context,
                    issued["ticket_path"],
                    action=STAGING_CLEANUP_ACTION,
                    operation="materialize",
                    profile_id=STAGING_CLEANUP_PROFILE,
                    files=[request.filename],
                    command=command,
                )

        ticket, budget = current()
        cleanup_request = cleanup_request.model_copy(update={"authorization_ticket": ticket})
        record_budget = min(budget, request.max_total_record_bytes)
        if (
            plan.preparation.original_artifact.byte_size > budget
            or payload_bytes(cleanup_request) > record_budget
        ):
            raise ValueError("staging cleanup exceeds current file or record storage budget")

        def guard():
            check_source()
            if current()[0] != ticket:
                raise ValueError("staging cleanup current authority changed")

        guard()
        cleaner = DurableMaterializationStagingCleaner(
            store=_ObservedJournal(
                SqliteDurableStateStore(database_path=source.state_database, initialize=False),
                state,
            ),
            state_namespace="vasp_submission",
        )
        state["staging_cleanup_call_attempted"] = True
        outcome = cleaner.execute(
            latest.key.entity_id,
            expected_record_sha256=request.expected_record_sha256,
            request=cleanup_request,
            max_record_bytes=record_budget,
            runner=runner,
            artifact_store=store,
            guard=guard,
        )
        cleanup_record = outcome.record
        main_record = outcome.materialization_record
        facts = {key: True for key in facts}
        guard()
        if (
            cleaner.read(latest.key.entity_id) != outcome.record
            or materializer.read(latest.key.entity_id) != latest
        ):
            raise ValueError("staging cleanup latest state changed before return")
        return result(
            status="staging_cleaned",
            cleanup_ticket_path=issued["ticket_path"],
            staging_cleanup_verified=True,
            local_file_verified=True,
            side_effects_executed=True,
            **facts,
            **_summary(main_record),
            **_cleanup_summary(cleanup_record),
        )
    except Exception as error:
        failure = {}
        if isinstance(error, DurableMaterializationStagingCleanupError):
            cleanup_record = error.latest_record
            main_record = error.materialization_record
            facts = {key: getattr(error, key) for key in facts}
            if error.observed_receipt is not None:
                failure["observed_cleanup_receipt"] = error.observed_receipt.model_dump(mode="json")
        try:
            main_record = materializer.read(latest.key.entity_id)
        except Exception:
            main_record = None
            failure["latest_state_read_failed"] = True
        try:
            cleanup_record = cleaner.read_latest_record(latest.key.entity_id)
        except Exception:
            cleanup_record = None
            failure["cleanup_state_read_failed"] = True
        if main_record is not None:
            failure.update(_summary(main_record))
        if cleanup_record is not None:
            failure.update(_cleanup_summary(cleanup_record))
        return result(
            status="BLOCK",
            blockers=["original_submission_staging_cleanup_unavailable"],
            reason="original staging cleanup refused or stopped; inspect original state",
            exception_type=type(error).__name__,
            **facts,
            **failure,
        )


def _confirm_publication(
    request,
    *,
    source,
    collection,
    latest,
    runner,
    store,
    source_guard,
    state,
    evidence,
    store_root,
    result,
):
    preparation = ArtifactMaterializationPreparation.model_validate_json(
        json.dumps(latest.payload["preparation"]), strict=True
    )
    directory = _directory(preparation.request.destination_directory, evidence, store_root)
    reconciled = reconcile_materialized_artifact(
        preparation, runner=runner, artifact_store=store, collection_request=collection
    )
    reconciliation_sha256 = digest(reconciled.model_dump(mode="json"))
    candidate = {
        **latest.payload,
        "receipt": reconciled.receipt.model_dump(mode="json"),
        "active": False,
        "publication_pending": False,
    }
    record_bytes = len(_canonical(candidate))
    if record_bytes > request.max_total_record_bytes:
        raise ValueError("original confirmation record exceeds caller storage budget")
    if not os.environ.get("CHEM_COMPUTE_EVIDENCE_ROOT"):
        raise ValueError("confirmation explicit environment evidence root required")
    context = {"project_root": str(source.project_root)}

    def check_observation():
        source_guard()
        _directory(str(directory), evidence, store_root)
        with auth.project_authorization_scope(str(source.project_root), read_only=True):
            current_context = auth.configured_authorization_context(
                context, create_directories=False
            )
        if Path(current_context["evidence_root"]) != evidence:
            raise ValueError("confirmation current evidence root differs from original scope")
        read_materialization_reconciliation(
            reconciled, runner=runner, artifact_store=store, collection_request=collection
        )

    command = _canonical(
        {
            "operation": "confirm_original_submission_materialization.v1",
            "action": _RECORD_ACTION,
            "state_database": str(source.state_database),
            "state_scope": latest.key.scope,
            "materialization_id": latest.key.entity_id,
            "revision": latest.revision,
            "expected_record_sha256": request.expected_record_sha256,
            "source_sha256": source.source_sha256,
            "collection_sha256": request.expected_collection_sha256,
            "preparation_id": preparation.preparation_id,
            "directory_identity": preparation.directory_identity,
            "destination_directory": str(directory),
            "filename": request.filename,
            "original_artifact": preparation.original_artifact.model_dump(mode="json"),
            "reconciliation_sha256": reconciliation_sha256,
            "receipt_sha256": digest(reconciled.receipt.model_dump(mode="json")),
            "candidate_payload_sha256": digest(candidate),
            "candidate_payload_byte_size": record_bytes,
            "max_bytes": request.max_bytes,
            "max_total_record_bytes": request.max_total_record_bytes,
            "operator": request.operator,
            "purpose": request.purpose,
        }
    ).decode("ascii")
    check_observation()
    readonly = DurableArtifactMaterializer(
        store=SqliteDurableStateStore(database_path=source.state_database, read_only=True),
        state_namespace="vasp_submission",
    )
    if readonly.read(latest.key.entity_id) != latest:
        raise ValueError("original confirmation latest record changed before authorization")
    with auth.project_authorization_scope(str(source.project_root)):
        state["internal_ticket_issue_attempted"] = True
        issued = auth.issue_project_operation_ticket(
            {**context, "project_lease_path": request.materialization_project_lease_path},
            action=_RECORD_ACTION,
            engine="vasp",
            operation="materialize",
            target="local",
            remote_paths=[],
            expected_artifacts=[request.filename],
            command_candidates=[command],
        )
    if issued.get("status") != "authorized" or not issued.get("ticket_path"):
        raise ValueError("current original materialization record authority denied")

    def current():
        with auth.project_authorization_scope(str(source.project_root), read_only=True):
            return current_local_artifact_authority(
                context,
                issued["ticket_path"],
                action=_RECORD_ACTION,
                operation="materialize",
                profile_id=ARTIFACT_MATERIALIZATION_PROFILE,
                files=[request.filename],
                command=command,
            )

    ticket, budget = current()
    if record_bytes > min(budget, request.max_total_record_bytes):
        raise ValueError("original confirmation exceeds current record storage budget")

    def guard():
        check_observation()
        if current()[0] != ticket:
            raise ValueError("original confirmation current record authority changed")

    guard()
    materializer = DurableArtifactMaterializer(
        store=_ObservedJournal(
            SqliteDurableStateStore(database_path=source.state_database, initialize=False), state
        ),
        state_namespace="vasp_submission",
    )
    state["publication_confirmation_attempted"] = True
    outcome = materializer.confirm_publication(
        latest.key.entity_id,
        expected_record_sha256=request.expected_record_sha256,
        source_sha256=source.source_sha256,
        expected_collection_sha256=request.expected_collection_sha256,
        max_bytes=request.max_bytes,
        max_record_bytes=request.max_total_record_bytes,
        expected_reconciliation_sha256=reconciliation_sha256,
        runner=runner,
        artifact_store=store,
        guard=guard,
    )
    guard()
    if materializer.read(latest.key.entity_id) != outcome.record:
        raise ValueError("original confirmation latest state changed before return")
    return result(
        status="reconciled",
        source_sha256=source.source_sha256,
        collection_sha256=request.expected_collection_sha256,
        archive_id=request.archive_id,
        confirmation_ticket_path=issued["ticket_path"],
        local_file_verified=True,
        reconciliation_confirmed=True,
        side_effects_executed=True,
        **_summary(outcome.record),
    )


class _SubmissionMaterialization:
    """Own one original archive request and its durable publication observation."""

    def __init__(self):
        self.mode = active_execution_mode() or configured_execution_mode()
        self.state = {
            "artifact_read_attempted": False,
            "object_write_attempted": False,
            "database_write_attempted": False,
            "internal_ticket_issue_attempted": False,
            "materialization_call_attempted": False,
            "publication_confirmation_attempted": False,
            "staging_cleanup_call_attempted": False,
        }
        self.latest = self.materializer = self.materialization_id = None
        self.base = {
            "schema_version": "chem.compute.vasp-submission-materialization.v1",
            "engine": "vasp",
            "execution_mode": self.mode.value,
            "submission_performed": False,
            "collection_write_attempted": False,
            "local_file_verified": False,
            "local_files_materialized": False,
            "reconciliation_confirmed": False,
            "staging_cleanup_verified": False,
            "cleanup_complete": False,
            "unlink_attempted": False,
            "unlink_returned": False,
            "unlink_may_have_occurred": False,
            "artifact_promotion_performed": False,
            "can_promote_to_success": False,
            "can_release_claim": False,
            "qualification_ceiling": "engineering_validation_only",
        }

    def result(self, **values):
        return {
            **self.base,
            **self.state,
            "side_effects_executed": None if any(self.state.values()) else False,
            **values,
        }

    def run(self, arguments):
        try:
            if self.mode not in {ExecutionMode.ASSIST, ExecutionMode.REPRODUCIBLE}:
                raise ValueError("original materialization requires daily execution mode")
            self.request = SubmissionMaterializationRequest.model_validate(arguments)
            if not self.request.execute or self.request.dry_run:
                return self.result(status="planned")
            self.load_source()
            self.runner = _OriginalRunner(self.source.runner, self.source_guard, self.state)
            self.store = _ScopedStore(self.checkpoint.request.destination.profile, self.evidence, self.source_guard, self.state)
            self.materializer = DurableArtifactMaterializer(store=self.journal, state_namespace="vasp_submission")
            if self.request.operation == "materialize":
                self.directory = _directory(self.request.destination_directory, self.evidence, self.store_root)
                self.materialize_request = ArtifactMaterializationRequest(
                    checkpoint=self.checkpoint,
                    collection_request=self.collection,
                    destination_directory=str(self.directory),
                    max_bytes=self.request.max_bytes,
                    operator=self.request.operator,
                    purpose=self.request.purpose,
                )
                self.materialization_id = self.materializer.materialization_id_for(self.materialize_request)
            else:
                self.materialization_id = self.request.materialization_id
            self.latest = self.materializer.read(self.materialization_id)
            if self.latest is not None:
                inspection = self.inspect_latest()
                if inspection is not None:
                    return inspection
            elif self.request.operation in {"inspect", "reconcile", "cleanup_staging", "inspect_cleanup"}:
                raise ValueError("original durable materialization missing")
            return self.publish()
        except Exception as error:
            return self.failure(error)

    def load_source(self):
        self.source = build_vasp_submission_output_source(self.request.submission)
        if self.source.source_sha256 != self.request.expected_source_sha256:
            raise ValueError("original materialization source digest mismatch")
        if any(
            value is None
            for value in (self.source.project_root, self.source.state_database, self.source.evidence_root)
        ):
            raise ValueError("original materialization trusted project/database/evidence missing")
        self.evidence = self.source.evidence_root
        if self.source.state_database != (
            self.source.project_root / ".chem-compute" / "vasp-submission" / "state.sqlite3"
        ):
            raise ValueError("original materialization database is not the fixed source database")
        self.collection = _collection(self.source, self.request)
        self.saved = self.source.runner.read_artifact_collection(self.collection)
        if (
            self.saved is None
            or digest(self.saved.model_dump(mode="json")) != self.request.expected_collection_sha256
        ):
            raise ValueError("original materialization requires the pinned saved collection")
        self.artifact = self.saved.artifact_bundle.artifacts[self.request.artifact_names.index(self.request.filename)]
        if self.artifact.byte_size > self.request.max_bytes:
            raise ValueError("original materialization file exceeds caller byte budget")

        self.journal = SqliteDurableStateStore(database_path=self.source.state_database, read_only=True)
        self.archiver = DurableArtifactArchiver(store=self.journal, state_namespace="vasp_submission")
        self.archive_record = self.archiver.read(self.request.archive_id)
        if self.archive_record is None:
            raise ValueError("original materialization archive missing")
        self.checkpoint = _checkpoint(self.archive_record)
        if (
            self.checkpoint is None
            or not self.checkpoint.complete
            or self.checkpoint.pending_write is not None
            or self.archive_record.payload["active"]
            or self.archive_record.payload["source_sha256"] != self.source.source_sha256
            or self.archive_record.payload["collection_sha256"] != self.request.expected_collection_sha256
            or digest(self.checkpoint.model_dump(mode="json"))
            != self.request.expected_archive_checkpoint_sha256
            or self.checkpoint.request.filename != self.request.filename
            or self.checkpoint.request.collection_request.collection_package
            != self.collection.collection_package
            or self.checkpoint.request.collection_request.run_handle != self.collection.run_handle
        ):
            raise ValueError("original materialization archive source or checkpoint mismatch")
        _, self.store_root = archive_destination(self.checkpoint.request.destination, self.evidence)

    def source_guard(self):
        current_source = build_vasp_submission_output_source(self.request.submission)
        if (
            current_source.source_sha256 != self.source.source_sha256
            or current_source.project_root != self.source.project_root
            or current_source.state_database != self.source.state_database
            or current_source.evidence_root != self.evidence
            or current_source.runner.read_artifact_collection(self.collection) != self.saved
            or self.archiver.read(self.request.archive_id) != self.archive_record
        ):
            raise ValueError("original materialization source, collection or archive changed")

    def inspect_latest(self):
        retained = ArtifactMaterializationRequest.model_validate(self.latest.payload["request"])
        if (
            self.latest.payload["source_sha256"] != self.source.source_sha256
            or self.latest.payload["collection_sha256"] != self.request.expected_collection_sha256
            or retained.checkpoint != self.checkpoint
            or retained.collection_request != self.collection
            or retained.checkpoint.request.filename != self.request.filename
        ):
            raise ValueError("original materialization latest source binding mismatch")
        _directory(retained.destination_directory, self.evidence, self.store_root)
        if (
            self.request.operation in {"reconcile", "cleanup_staging", "inspect_cleanup"}
            and digest(self.latest.model_dump(mode="json")) != self.request.expected_record_sha256
        ):
            raise ValueError("original confirmation requires the exact latest record pin")
        if self.request.operation in {"cleanup_staging", "inspect_cleanup"}:
            return _staging_cleanup(
                self.request,
                source=self.source,
                collection=self.collection,
                latest=self.latest,
                runner=self.runner,
                store=self.store,
                source_guard=self.source_guard,
                state=self.state,
                evidence=self.evidence,
                store_root=self.store_root,
                materializer=self.materializer,
                result=self.result,
            )
        receipt = _receipt(self.latest)
        complete = receipt is not None and not self.latest.payload["active"]
        if (
            self.request.operation == "reconcile"
            and complete
            and len(_canonical(self.latest.payload)) > self.request.max_total_record_bytes
        ):
            raise ValueError("completed confirmation exceeds caller record budget")
        if self.request.operation == "inspect" or complete:
            if complete:
                read_materialized_artifact(
                    receipt,
                    runner=self.runner,
                    artifact_store=self.store,
                    collection_request=self.collection,
                )
            self.source_guard()
            if self.materializer.read(self.materialization_id) != self.latest:
                raise ValueError(
                    "original materialization latest state changed during inspection"
                )
            return self.result(
                status="inspected"
                if self.request.operation == "inspect"
                else "reconciled"
                if self.request.operation == "reconcile"
                else "materialized",
                source_sha256=self.source.source_sha256,
                collection_sha256=self.request.expected_collection_sha256,
                archive_id=self.request.archive_id,
                local_file_verified=complete,
                side_effects_executed=False,
                reconciliation_confirmed=complete and self.request.operation == "reconcile",
                **_summary(self.latest),
            )
        if self.request.operation == "reconcile":
            if not self.latest.payload["preparation"] or not self.latest.payload["publication_pending"]:
                raise ValueError(
                    "original confirmation requires the retained pending preparation"
                )
            return _confirm_publication(
                self.request,
                source=self.source,
                collection=self.collection,
                latest=self.latest,
                runner=self.runner,
                store=self.store,
                source_guard=self.source_guard,
                state=self.state,
                evidence=self.evidence,
                store_root=self.store_root,
                result=self.result,
            )
        if self.latest.payload["active"] or self.latest.payload["publication_pending"]:
            raise ValueError(
                "original materialization unknown state requires explicit reconciliation"
            )

    def publish(self):
        # Existing filenames are never adopted, including matching bytes or links.
        if os.path.lexists(self.directory / self.request.filename):
            raise ValueError("original materialization target filename already exists")
        context = {"project_root": str(self.source.project_root)}
        if not os.environ.get("CHEM_COMPUTE_EVIDENCE_ROOT"):
            raise ValueError("materialization explicit environment evidence root required")
        with auth.project_authorization_scope(str(self.source.project_root), read_only=True):
            checked = auth.configured_authorization_context(context, create_directories=False)
        if Path(checked["evidence_root"]) != self.evidence:
            raise ValueError("materialization current evidence root differs from original scope")
        command = artifact_materialization_command(self.directory, self.artifact, filename=self.request.filename)
        self.source_guard()
        with auth.project_authorization_scope(str(self.source.project_root)):
            self.state["internal_ticket_issue_attempted"] = True
            issued = auth.issue_project_operation_ticket(
                {**context, "project_lease_path": self.request.materialization_project_lease_path},
                action="artifact.materialize",
                engine="vasp",
                operation="materialize",
                target="local",
                remote_paths=[],
                expected_artifacts=[self.request.filename],
                command_candidates=[command],
            )
        if issued.get("status") != "authorized" or not issued.get("ticket_path"):
            raise ValueError("current local materialization project authority denied")

        def current():
            with auth.project_authorization_scope(str(self.source.project_root), read_only=True):
                return current_local_artifact_authority(
                    context,
                    issued["ticket_path"],
                    action="artifact.materialize",
                    operation="materialize",
                    profile_id=ARTIFACT_MATERIALIZATION_PROFILE,
                    files=[self.request.filename],
                    command=command,
                )

        ticket, budget = current()
        if self.artifact.byte_size > budget:
            raise ValueError("original materialization exceeds current storage budget")

        def guard():
            self.source_guard()
            _directory(str(self.directory), self.evidence, self.store_root)
            if current()[0] != ticket:
                raise ValueError("original materialization current local authority changed")

        self.materialize_request = self.materialize_request.model_copy(
            update={"authorization_ticket": ticket}
        )
        guard()
        self.materializer = DurableArtifactMaterializer(
            store=_ObservedJournal(
                SqliteDurableStateStore(database_path=self.source.state_database, initialize=False),
                self.state,
            ),
            state_namespace="vasp_submission",
        )
        self.state["materialization_call_attempted"] = True
        outcome = self.materializer.execute(
            self.materialize_request,
            runner=self.runner,
            artifact_store=self.store,
            source_sha256=self.source.source_sha256,
            expected_collection_sha256=self.request.expected_collection_sha256,
            guard=guard,
        )
        self.latest = outcome.record
        guard()
        if self.materializer.read(self.materialization_id) != self.latest:
            raise ValueError("original materialization latest state changed before return")
        return self.result(
            status="materialized",
            source_sha256=self.source.source_sha256,
            collection_sha256=self.request.expected_collection_sha256,
            archive_id=self.request.archive_id,
            materialization_ticket_path=issued["ticket_path"],
            local_file_verified=True,
            local_files_materialized=True,
            side_effects_executed=True,
            **_summary(self.latest),
        )

    def failure(self, error):
        if isinstance(error, DurableArtifactMaterializationError):
            self.latest = error.latest_record
        failure = {}
        if self.materializer is not None and self.materialization_id is not None:
            try:
                self.latest = self.materializer.read(self.materialization_id)
            except Exception:
                self.latest = None
                failure["latest_state_read_failed"] = True
        if self.latest is not None:
            failure.update(_summary(self.latest))
        return self.result(
            status="BLOCK",
            blockers=["original_submission_materialization_unavailable"],
            reason="original output materialization refused or failed",
            exception_type=type(error).__name__,
            **failure,
        )


def vasp_submission_materialization(arguments):
    return _SubmissionMaterialization().run(arguments)
