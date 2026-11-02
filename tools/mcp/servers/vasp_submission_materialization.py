"""Persistently materialize confirmed original submission archives without overwrite."""

from __future__ import annotations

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
    ArtifactMaterializationReceipt,
    ArtifactMaterializationRequest,
    artifact_materialization_command,
    read_materialized_artifact,
)
from chem_compute_ops.durable_artifact_archive import DurableArtifactArchiver
from chem_compute_ops.durable_artifact_materialization import (
    DurableArtifactMaterializationError,
    DurableArtifactMaterializer,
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


class SubmissionMaterializationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    submission: VaspSubmissionLocatorRequest
    operation: Literal["materialize", "inspect"] = "materialize"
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
            if any(value is None for value in write_fields) or self.materialization_id is not None:
                raise ValueError("materialization requires an existing directory and local scope")
            if not self.operator.strip() or not self.purpose.strip():
                raise ValueError("materialization operator and purpose must be nonblank")
        elif self.materialization_id is None or any(value is not None for value in write_fields):
            raise ValueError("inspection requires only the original durable materialization ID")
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
                "The original signed source/runtime must remain valid. No directory creation, "
                "submission, new collection, scientific claim or capability promotion."
            ),
            input_schema=SubmissionMaterializationRequest.model_json_schema(),
            handler=vasp_submission_materialization,
            annotations={
                "readOnlyHint": False,
                "destructiveHint": False,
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
    }


def vasp_submission_materialization(arguments):
    mode = active_execution_mode() or configured_execution_mode()
    state = {
        "artifact_read_attempted": False,
        "object_write_attempted": False,
        "database_write_attempted": False,
        "internal_ticket_issue_attempted": False,
        "materialization_call_attempted": False,
    }
    latest = materializer = materialization_id = None
    base = {
        "schema_version": "chem.compute.vasp-submission-materialization.v1",
        "engine": "vasp",
        "execution_mode": mode.value,
        "submission_performed": False,
        "collection_write_attempted": False,
        "local_file_verified": False,
        "local_files_materialized": False,
        "artifact_promotion_performed": False,
        "can_promote_to_success": False,
        "can_release_claim": False,
        "qualification_ceiling": "engineering_validation_only",
    }

    def result(**values):
        return {
            **base,
            **state,
            "side_effects_executed": None if any(state.values()) else False,
            **values,
        }

    try:
        if mode not in {ExecutionMode.ASSIST, ExecutionMode.REPRODUCIBLE}:
            raise ValueError("original materialization requires daily execution mode")
        request = SubmissionMaterializationRequest.model_validate(arguments)
        if not request.execute or request.dry_run:
            return result(status="planned")
        source = build_vasp_submission_output_source(request.submission)
        if source.source_sha256 != request.expected_source_sha256:
            raise ValueError("original materialization source digest mismatch")
        if any(
            value is None
            for value in (source.project_root, source.state_database, source.evidence_root)
        ):
            raise ValueError("original materialization trusted project/database/evidence missing")
        evidence = source.evidence_root
        if source.state_database != (
            source.project_root / ".chem-compute" / "vasp-submission" / "state.sqlite3"
        ):
            raise ValueError("original materialization database is not the fixed source database")
        collection = _collection(source, request)
        saved = source.runner.read_artifact_collection(collection)
        if (
            saved is None
            or digest(saved.model_dump(mode="json")) != request.expected_collection_sha256
        ):
            raise ValueError("original materialization requires the pinned saved collection")
        artifact = saved.artifact_bundle.artifacts[request.artifact_names.index(request.filename)]
        if artifact.byte_size > request.max_bytes:
            raise ValueError("original materialization file exceeds caller byte budget")

        journal = SqliteDurableStateStore(database_path=source.state_database, read_only=True)
        archiver = DurableArtifactArchiver(store=journal, state_namespace="vasp_submission")
        archive_record = archiver.read(request.archive_id)
        if archive_record is None:
            raise ValueError("original materialization archive missing")
        checkpoint = _checkpoint(archive_record)
        if (
            checkpoint is None
            or not checkpoint.complete
            or checkpoint.pending_write is not None
            or archive_record.payload["active"]
            or archive_record.payload["source_sha256"] != source.source_sha256
            or archive_record.payload["collection_sha256"] != request.expected_collection_sha256
            or digest(checkpoint.model_dump(mode="json"))
            != request.expected_archive_checkpoint_sha256
            or checkpoint.request.filename != request.filename
            or checkpoint.request.collection_request.collection_package
            != collection.collection_package
            or checkpoint.request.collection_request.run_handle != collection.run_handle
        ):
            raise ValueError("original materialization archive source or checkpoint mismatch")
        _, store_root = archive_destination(checkpoint.request.destination, evidence)

        def source_guard():
            current_source = build_vasp_submission_output_source(request.submission)
            if (
                current_source.source_sha256 != source.source_sha256
                or current_source.project_root != source.project_root
                or current_source.state_database != source.state_database
                or current_source.evidence_root != evidence
                or current_source.runner.read_artifact_collection(collection) != saved
                or archiver.read(request.archive_id) != archive_record
            ):
                raise ValueError("original materialization source, collection or archive changed")

        runner = _OriginalRunner(source.runner, source_guard, state)
        store = _ScopedStore(checkpoint.request.destination.profile, evidence, source_guard, state)
        materializer = DurableArtifactMaterializer(store=journal, state_namespace="vasp_submission")
        if request.operation == "materialize":
            directory = _directory(request.destination_directory, evidence, store_root)
            materialize_request = ArtifactMaterializationRequest(
                checkpoint=checkpoint,
                collection_request=collection,
                destination_directory=str(directory),
                max_bytes=request.max_bytes,
                operator=request.operator,
                purpose=request.purpose,
            )
            materialization_id = materializer.materialization_id_for(materialize_request)
        else:
            materialization_id = request.materialization_id
        latest = materializer.read(materialization_id)
        if latest is not None:
            retained = ArtifactMaterializationRequest.model_validate(latest.payload["request"])
            if (
                latest.payload["source_sha256"] != source.source_sha256
                or latest.payload["collection_sha256"] != request.expected_collection_sha256
                or retained.checkpoint != checkpoint
                or retained.collection_request != collection
            ):
                raise ValueError("original materialization latest source binding mismatch")
            _directory(retained.destination_directory, evidence, store_root)
            receipt = _receipt(latest)
            complete = receipt is not None and not latest.payload["active"]
            if request.operation == "inspect" or complete:
                if complete:
                    read_materialized_artifact(
                        receipt,
                        runner=runner,
                        artifact_store=store,
                        collection_request=collection,
                    )
                source_guard()
                if materializer.read(materialization_id) != latest:
                    raise ValueError(
                        "original materialization latest state changed during inspection"
                    )
                return result(
                    status="inspected" if request.operation == "inspect" else "materialized",
                    source_sha256=source.source_sha256,
                    collection_sha256=request.expected_collection_sha256,
                    archive_id=request.archive_id,
                    local_file_verified=complete,
                    side_effects_executed=False,
                    **_summary(latest),
                )
            if latest.payload["active"] or latest.payload["publication_pending"]:
                raise ValueError(
                    "original materialization unknown state requires explicit reconciliation"
                )
        elif request.operation == "inspect":
            raise ValueError("original durable materialization missing")

        # Existing filenames are never adopted, including matching bytes or links.
        if os.path.lexists(directory / request.filename):
            raise ValueError("original materialization target filename already exists")
        context = {"project_root": str(source.project_root)}
        if not os.environ.get("CHEM_COMPUTE_EVIDENCE_ROOT"):
            raise ValueError("materialization explicit environment evidence root required")
        with auth.project_authorization_scope(str(source.project_root), read_only=True):
            checked = auth.configured_authorization_context(context, create_directories=False)
        if Path(checked["evidence_root"]) != evidence:
            raise ValueError("materialization current evidence root differs from original scope")
        command = artifact_materialization_command(directory, artifact, filename=request.filename)
        source_guard()
        with auth.project_authorization_scope(str(source.project_root)):
            state["internal_ticket_issue_attempted"] = True
            issued = auth.issue_project_operation_ticket(
                {**context, "project_lease_path": request.materialization_project_lease_path},
                action="artifact.materialize",
                engine="vasp",
                operation="materialize",
                target="local",
                remote_paths=[],
                expected_artifacts=[request.filename],
                command_candidates=[command],
            )
        if issued.get("status") != "authorized" or not issued.get("ticket_path"):
            raise ValueError("current local materialization project authority denied")

        def current():
            with auth.project_authorization_scope(str(source.project_root), read_only=True):
                return current_local_artifact_authority(
                    context,
                    issued["ticket_path"],
                    action="artifact.materialize",
                    operation="materialize",
                    profile_id=ARTIFACT_MATERIALIZATION_PROFILE,
                    files=[request.filename],
                    command=command,
                )

        ticket, budget = current()
        if artifact.byte_size > budget:
            raise ValueError("original materialization exceeds current storage budget")

        def guard():
            source_guard()
            _directory(str(directory), evidence, store_root)
            if current()[0] != ticket:
                raise ValueError("original materialization current local authority changed")

        materialize_request = materialize_request.model_copy(
            update={"authorization_ticket": ticket}
        )
        guard()
        materializer = DurableArtifactMaterializer(
            store=_ObservedJournal(
                SqliteDurableStateStore(database_path=source.state_database, initialize=False),
                state,
            ),
            state_namespace="vasp_submission",
        )
        state["materialization_call_attempted"] = True
        outcome = materializer.execute(
            materialize_request,
            runner=runner,
            artifact_store=store,
            source_sha256=source.source_sha256,
            expected_collection_sha256=request.expected_collection_sha256,
            guard=guard,
        )
        latest = outcome.record
        guard()
        if materializer.read(materialization_id) != latest:
            raise ValueError("original materialization latest state changed before return")
        return result(
            status="materialized",
            source_sha256=source.source_sha256,
            collection_sha256=request.expected_collection_sha256,
            archive_id=request.archive_id,
            materialization_ticket_path=issued["ticket_path"],
            local_file_verified=True,
            local_files_materialized=True,
            side_effects_executed=True,
            **_summary(latest),
        )
    except Exception as error:
        if isinstance(error, DurableArtifactMaterializationError):
            latest = error.latest_record
        failure = {}
        if materializer is not None and materialization_id is not None:
            try:
                latest = materializer.read(materialization_id)
            except Exception:
                latest = None
                failure["latest_state_read_failed"] = True
        if latest is not None:
            failure.update(_summary(latest))
        return result(
            status="BLOCK",
            blockers=["original_submission_materialization_unavailable"],
            reason="original output materialization refused or failed",
            exception_type=type(error).__name__,
            **failure,
        )
