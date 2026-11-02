"""Durable archival of one original service output through existing stores."""

from __future__ import annotations

import json
import os
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from typing import Literal

from chem_compute_core.durable_state import durable_state_payload_sha256 as digest
from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    configured_execution_mode,
)
from chem_compute_core.object_store import ObjectStoreNamespacePolicy, ObjectStoreProfile
from chem_compute_ops.durable_artifact_archive import (
    DurableArtifactArchiveError,
    DurableArtifactArchiver,
)
from chem_compute_ops.local_artifact_store import LocalArtifactStoreAdapter
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore
from chem_compute_ops.ssh_slurm_artifact_archive import (
    SshSlurmArtifactArchiveCheckpoint,
    SshSlurmArtifactArchiveDestination,
    SshSlurmArtifactArchiveRequest,
    _request_binding,
    read_ssh_slurm_artifact_archive,
)
from chem_compute_vasp.submission_service import VaspSubmissionLocatorRequest
from chem_mcp_shared import ToolSpec
from pydantic import BaseModel, ConfigDict, Field, model_validator
from vasp_submission_factory import build_vasp_submission_output_source

from servers import authorization as auth
from servers.local_artifact_authority import (
    archive_destination,
    current_local_artifact_authority,
)
from servers.vasp_submission_outputs import _FILES, _collection

_MAX_BYTES = 8 * 1024**2


class _Destination(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    profile: ObjectStoreProfile
    namespace_policy: ObjectStoreNamespacePolicy
    object_key: str = Field(min_length=1)
    operator: str = Field(min_length=1)
    purpose: str = Field(min_length=1)
    idempotency_key: str = Field(min_length=1)
    retain_until: datetime | None = None


class SubmissionArchiveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    # Keep the original locator contract; never accept database/transport paths.
    submission: VaspSubmissionLocatorRequest
    operation: Literal["archive", "inspect"] = "archive"
    artifact_names: list[Literal[*_FILES]] = Field(min_length=1, max_length=len(_FILES))
    max_transfer_bytes: int = Field(strict=True, ge=0, le=128 * 1024**2)
    expected_source_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    expected_collection_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    filename: Literal[*_FILES]
    max_bytes: int = Field(strict=True, ge=0, le=_MAX_BYTES)
    execute: bool = Field(default=False, strict=True)
    dry_run: bool = Field(default=False, strict=True)
    destination: _Destination | None = None
    archive_project_lease_path: str | None = Field(default=None, min_length=1)
    max_total_archive_bytes: int | None = Field(default=None, strict=True, ge=0, le=2 * _MAX_BYTES)
    archive_id: str | None = Field(default=None, pattern=r"^artifact-archive\.[0-9a-f]{64}$")

    @model_validator(mode="after")
    def validate_plan(self):
        if len(set(self.artifact_names)) != len(self.artifact_names):
            raise ValueError("original archive plan requires unique filenames")
        if self.filename not in self.artifact_names:
            raise ValueError("original archive filename missing from collection plan")
        if self.operation == "archive":
            if (
                any(
                    item is None
                    for item in (
                        self.destination,
                        self.archive_project_lease_path,
                        self.max_total_archive_bytes,
                    )
                )
                or self.archive_id is not None
            ):
                raise ValueError("archive requires a destination, current local scope and budget")
        elif self.archive_id is None or any(
            item is not None
            for item in (
                self.destination,
                self.archive_project_lease_path,
                self.max_total_archive_bytes,
            )
        ):
            raise ValueError("inspection requires only the original durable archive identity")
        return self


def tools():
    return [
        ToolSpec(
            name="vasp_submission_archive",
            description=(
                "Archive one original signed VASP submission output and provenance into an "
                "immutable local ArtifactStore, or inspect its latest durable progress. Daily "
                "assist/reproducible only, preview by default. Requires the original saved "
                "collection plan, pinned source/collection and byte budgets. New writes use "
                "independent current local/archive project authority and the explicit external "
                "evidence root. Progress and exclusive ownership live in the original fixed "
                "submission database; caller checkpoints cannot replace latest state. Unknown "
                "writes or ownership stop without retry/adoption. Confirmed prefixes resume "
                "without transport; completed replay and explicit inspection only read history "
                "and verified objects. Current signed source/runtime must still be valid. No "
                "submission, new collection, materialization, scientific claim or promotion."
            ),
            input_schema=SubmissionArchiveRequest.model_json_schema(),
            handler=vasp_submission_archive,
            annotations={
                "readOnlyHint": False,
                "destructiveHint": False,
                "idempotentHint": False,
                "openWorldHint": True,
            },
        )
    ]


def _command(source, request, destination):
    return json.dumps(
        {
            "operation": "archive_original_submission_artifact.v1",
            "source_sha256": source.source_sha256,
            "collection_sha256": request.expected_collection_sha256,
            "filename": request.filename,
            "destination": destination.model_dump(
                mode="json",
                exclude={"authorization_ticket", "authorization_command", "operator", "purpose"},
            ),
        },
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    )


class _OriginalRunner:
    def __init__(self, delegate, guard, state, *, allow_bytes=False):
        self.delegate, self.guard, self.state = delegate, guard, state
        self.allow_bytes = allow_bytes
        self.target = delegate.target

    def _authorization_gate(self, **kwargs):
        return self.delegate._authorization_gate(**kwargs)

    def get_authorization_receipt(self, ref):
        return self.delegate.get_authorization_receipt(ref)

    def read_artifact_collection(self, request):
        # The native reader checks original durable history. Full signed-source
        # checks belong at byte transfer, mutation and final response boundaries.
        return self.delegate.read_artifact_collection(request)

    def read_artifact_bytes(self, request, **kwargs):
        if not self.allow_bytes:
            raise ValueError("original archive recovery cannot use byte transport")
        self.guard()
        self.state["artifact_read_attempted"] = True
        result = self.delegate.read_artifact_bytes(request, **kwargs)
        self.guard()
        return result


class _ScopedStore:
    """Scope/observe the existing adapter, without implementing object storage."""

    def __init__(self, profile, evidence, source_guard, state, *, current=None, maximum=0, used=0):
        self.delegate = LocalArtifactStoreAdapter(profile)
        self.contract_version = self.delegate.contract_version
        self.profile_id = profile.profile_id
        self.evidence, self.source_guard, self.state = evidence, source_guard, state
        self.current, self.maximum, self.used = current, maximum, used

    def _scope(self, request, content_sha256):
        if request.profile != self.delegate.profile:
            raise ValueError("original archive store profile mismatch")

        def validate(path):
            if not path.is_relative_to(self.evidence):
                raise ValueError("original archive object outside evidence root")
            auth.assert_no_reparse_path(Path(path.anchor), path)
            auth.assert_outside_runtime_roots(path)

        self.delegate._object_paths(
            namespace_id=request.namespace_policy.namespace_id,
            object_key=request.object_key,
            content_sha256=content_sha256,
            allowed_prefixes=request.namespace_policy.allowed_prefixes,
            denied_prefixes=request.namespace_policy.denied_prefixes,
            path_validator=validate,
        )

    def read(self, request):
        self._scope(request, request.expected_sha256)
        result = self.delegate.read(request)
        self._scope(request, request.expected_sha256)
        return result

    def write(self, request):
        self.source_guard()
        if self.current is None:
            raise ValueError("original archive inspection cannot write")
        ticket, budget = self.current()
        if request.authorization_ticket != ticket or self.used + len(request.content) > min(
            budget, self.maximum
        ):
            raise ValueError("original archive current authority or total payload budget denied")
        self._scope(request, sha256(request.content).hexdigest())
        self.used += len(request.content)
        self.state["object_write_attempted"] = True
        result = self.delegate.write(request)
        self.source_guard()
        if self.current()[0] != ticket:
            raise ValueError("original archive authority changed during object write")
        self._scope(request, sha256(request.content).hexdigest())
        return result


class _ObservedJournal:
    def __init__(self, delegate, state):
        self.delegate, self.state = delegate, state

    def read(self, key):
        return self.delegate.read(key)

    def compare_and_set(self, request):
        self.state["database_write_attempted"] = True
        return self.delegate.compare_and_set(request)


def _checkpoint(record):
    value = record.payload.get("checkpoint")
    return SshSlurmArtifactArchiveCheckpoint.model_validate(value) if value is not None else None


def _summary(record, readback=None):
    checkpoint = _checkpoint(record)
    return {
        "archive_id": record.key.entity_id,
        "record": record.model_dump(mode="json"),
        "checkpoint_sha256": digest(checkpoint.model_dump(mode="json")) if checkpoint else None,
        "complete": checkpoint.complete if checkpoint else False,
        "pending_write": checkpoint.pending_write if checkpoint else None,
        "active": record.payload["active"],
        **(
            {
                "original_artifact": readback.original_artifact.model_dump(mode="json"),
                "archived_artifact": readback.archived_artifact.model_dump(mode="json"),
            }
            if readback is not None
            else {}
        ),
    }


def vasp_submission_archive(arguments):
    mode = active_execution_mode() or configured_execution_mode()
    state = {
        "artifact_read_attempted": False,
        "object_write_attempted": False,
        "database_write_attempted": False,
        "internal_ticket_issue_attempted": False,
    }
    latest = None
    archiver = None
    archive_id = None
    base = {
        "schema_version": "chem.compute.vasp-submission-archive.v1",
        "engine": "vasp",
        "execution_mode": mode.value,
        "submission_performed": False,
        "collection_write_attempted": False,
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
            raise ValueError("original submission archive requires daily execution mode")
        request = SubmissionArchiveRequest.model_validate(arguments)
        if not request.execute or request.dry_run:
            return result(status="planned")
        source = build_vasp_submission_output_source(request.submission)
        if source.source_sha256 != request.expected_source_sha256:
            raise ValueError("original submission source digest mismatch")
        if any(
            value is None
            for value in (source.project_root, source.state_database, source.evidence_root)
        ):
            raise ValueError("original submission archive trusted scope missing")
        evidence = source.evidence_root
        collection = _collection(source, request)
        saved = source.runner.read_artifact_collection(collection)
        if (
            saved is None
            or digest(saved.model_dump(mode="json")) != request.expected_collection_sha256
        ):
            raise ValueError("original saved collection digest mismatch or missing history")
        artifact = saved.artifact_bundle.artifacts[request.artifact_names.index(request.filename)]
        if artifact.byte_size > request.max_bytes:
            raise ValueError("original archive file exceeds caller byte budget")
        if request.operation == "archive" and artifact.byte_size > request.max_total_archive_bytes:
            raise ValueError("original archive raw payload exceeds caller total budget")

        def source_guard():
            current_source = build_vasp_submission_output_source(request.submission)
            if (
                current_source.source_sha256 != source.source_sha256
                or current_source.project_root != source.project_root
                or current_source.state_database != source.state_database
                or current_source.evidence_root != evidence
                or current_source.runner.read_artifact_collection(collection) != saved
            ):
                raise ValueError("original archive source or collection changed")

        runner = _OriginalRunner(source.runner, source_guard, state)
        archiver = DurableArtifactArchiver(
            store=SqliteDurableStateStore(database_path=source.state_database, read_only=True),
            state_namespace="vasp_submission",
        )
        if request.operation == "archive":
            destination, _ = archive_destination(
                SshSlurmArtifactArchiveDestination.model_validate(
                    request.destination.model_dump(mode="json")
                ),
                evidence,
            )
            command = _command(source, request, destination)
            destination = destination.model_copy(update={"authorization_command": command})
            archive_request = SshSlurmArtifactArchiveRequest(
                collection_request=collection,
                filename=request.filename,
                max_bytes=request.max_bytes,
                destination=destination,
            )
            archive_id = archiver.archive_id_for(archive_request)
        else:
            archive_id = request.archive_id
        latest = archiver.read(archive_id)
        checkpoint = _checkpoint(latest) if latest else None
        if latest is not None:
            if (
                latest.payload["source_sha256"] != source.source_sha256
                or latest.payload["collection_sha256"] != request.expected_collection_sha256
            ):
                raise ValueError("original archive journal source binding mismatch")
            if checkpoint is not None:
                if (
                    checkpoint.request.filename != request.filename
                    or checkpoint.request.collection_request.collection_package
                    != collection.collection_package
                    or checkpoint.request.collection_request.run_handle != collection.run_handle
                ):
                    raise ValueError("original archive checkpoint collection/file mismatch")
                archive_destination(checkpoint.request.destination, evidence)
                if request.operation == "archive" and _request_binding(
                    archive_request
                ) != _request_binding(checkpoint.request):
                    raise ValueError("original archive destination binding mismatch")
            if request.operation == "inspect" or (
                checkpoint is not None and checkpoint.complete and not latest.payload["active"]
            ):
                if checkpoint is None:
                    raise ValueError("original archive has no confirmed checkpoint")
                store = _ScopedStore(
                    checkpoint.request.destination.profile, evidence, source_guard, state
                )
                readback = read_ssh_slurm_artifact_archive(
                    checkpoint,
                    runner=runner,
                    artifact_store=store,
                    collection_request=collection,
                )
                source_guard()
                if archiver.read(archive_id) != latest:
                    raise ValueError("original archive latest state changed during inspection")
                return result(
                    status="inspected" if request.operation == "inspect" else "archived",
                    source_sha256=source.source_sha256,
                    collection_sha256=request.expected_collection_sha256,
                    side_effects_executed=False,
                    **_summary(latest, readback),
                )
            if latest.payload["active"] or (checkpoint is not None and checkpoint.pending_write):
                raise ValueError(
                    "original archive has unknown ownership or write; explicit reconciliation required"
                )
        elif request.operation == "inspect":
            raise ValueError("original durable archive missing")

        context = {"project_root": str(source.project_root)}
        # Explicit environment admission remains necessary for every new write.
        configured = os.environ.get("CHEM_COMPUTE_EVIDENCE_ROOT")
        if not configured:
            raise ValueError("archive explicit environment evidence root required")
        with auth.project_authorization_scope(str(source.project_root), read_only=True):
            checked = auth.configured_authorization_context(context, create_directories=False)
        if Path(checked["evidence_root"]) != evidence:
            raise ValueError("archive current evidence root differs from original scope")
        source_guard()
        with auth.project_authorization_scope(str(source.project_root)):
            state["internal_ticket_issue_attempted"] = True
            issued = auth.issue_project_operation_ticket(
                {**context, "project_lease_path": request.archive_project_lease_path},
                action="object_store.write",
                engine="vasp",
                operation="archive",
                target="local",
                remote_paths=[],
                expected_artifacts=[request.filename, request.filename + ".archive.json"],
                command_candidates=[command],
            )
        if issued.get("status") != "authorized" or not issued.get("ticket_path"):
            raise ValueError("current local archive project authority denied")

        def current():
            with auth.project_authorization_scope(str(source.project_root), read_only=True):
                return current_local_artifact_authority(
                    context,
                    issued["ticket_path"],
                    action="object_store.write",
                    operation="archive",
                    profile_id=destination.profile.profile_id,
                    files=[request.filename, request.filename + ".archive.json"],
                    command=command,
                )

        ticket, budget = current()
        if artifact.byte_size > min(budget, request.max_total_archive_bytes):
            raise ValueError("original archive raw payload exceeds current total budget")

        def guard():
            source_guard()
            if current()[0] != ticket:
                raise ValueError("original archive current local authority changed")

        archive_request = archive_request.model_copy(
            update={"destination": destination.model_copy(update={"authorization_ticket": ticket})}
        )
        store = _ScopedStore(
            destination.profile,
            evidence,
            source_guard,
            state,
            current=current,
            maximum=request.max_total_archive_bytes,
            used=artifact.byte_size if checkpoint and checkpoint.raw_write_receipt else 0,
        )
        runner = _OriginalRunner(source.runner, source_guard, state, allow_bytes=checkpoint is None)
        guard()
        archiver = DurableArtifactArchiver(
            store=_ObservedJournal(
                SqliteDurableStateStore(database_path=source.state_database, initialize=False),
                state,
            ),
            state_namespace="vasp_submission",
        )
        outcome = archiver.execute(
            archive_request,
            runner=runner,
            artifact_store=store,
            source_sha256=source.source_sha256,
            expected_collection_sha256=request.expected_collection_sha256,
            guard=guard,
        )
        latest = outcome.record
        guard()
        if archiver.read(archive_id) != latest:
            raise ValueError("original archive latest state changed before return")
        return result(
            status="archived",
            source_sha256=source.source_sha256,
            collection_sha256=request.expected_collection_sha256,
            total_archive_payload_bytes=store.used,
            archive_ticket_path=issued["ticket_path"],
            side_effects_executed=True,
            **_summary(latest, outcome.readback),
        )
    except Exception as error:
        if isinstance(error, DurableArtifactArchiveError):
            latest = error.latest_record
        # Return facts from the durable latest state, never an in-memory checkpoint.
        failure = {}
        if archiver is not None and archive_id is not None:
            try:
                latest = archiver.read(archive_id)
            except Exception:
                latest = None
                failure["latest_state_read_failed"] = True
        if latest is not None:
            failure.update(_summary(latest))
        return result(
            status="BLOCK",
            blockers=["original_submission_archive_unavailable"],
            reason="original output archive refused or failed",
            exception_type=type(error).__name__,
            **failure,
        )
