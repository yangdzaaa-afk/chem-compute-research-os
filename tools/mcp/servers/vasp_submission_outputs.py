"""Original service submission to bounded output bytes and actual parsing."""

from __future__ import annotations

import base64
import os
from hashlib import sha256
from importlib import import_module
from pathlib import Path
from typing import Literal

from chem_compute_core.contracts import (
    ArtifactRole,
    CollectionPackage,
    DomainRef,
    RunnerArtifactCollectionRequest,
    RunnerPollRequest,
    RunnerQueueState,
)
from chem_compute_core.durable_state import durable_state_payload_sha256 as digest
from chem_compute_core.execution_lifecycle import CollectedArtifactIdentity
from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    configured_execution_mode,
)
from chem_compute_ops.ssh_slurm_runner import SshSlurmArtifactReadError
from chem_compute_vasp.parse import (
    VaspRealOutputDirectoryRequest,
    parse_vasp_real_output_directory,
)
from chem_compute_vasp.submission_service import VaspSubmissionLocatorRequest
from chem_mcp_shared import ToolSpec
from pydantic import BaseModel, ConfigDict, Field, model_validator
from vasp_submission_factory import (
    build_vasp_materialized_output_source,
    build_vasp_submission_output_source,
)

from chem_compute_vasp import parse_ase_vasp_semantic

_FILES = ("OUTCAR", "vasprun.xml", "CONTCAR", "OSZICAR", "POSCAR", "INCAR", "KPOINTS")
_MAX_BYTES = 8 * 1024 * 1024
_PARSER_FILES = ("OUTCAR", "vasprun.xml", "CONTCAR", "POSCAR")


def _safe_failure_payload(model):
    return _safe_failure_payload_dict(model.model_dump(mode="json"))


def _safe_failure_payload_dict(payload):
    return {
        key: "Original output operation refused or failed."
        if key == "message"
        else _safe_failure_payload_dict(value)
        if isinstance(value, dict)
        else value
        for key, value in payload.items()
    }


class MaterializationRecordPin(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    materialization_id: str = Field(pattern=r"^artifact-materialization\.[0-9a-f]{64}$")
    expected_record_sha256: str = Field(pattern="^[0-9a-f]{64}$")


class SubmissionOutputsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    submission: VaspSubmissionLocatorRequest
    operation: Literal["collect", "read_bytes", "parse"] = "collect"
    artifact_names: list[Literal[*_FILES]] = Field(min_length=1, max_length=len(_FILES))
    max_transfer_bytes: int = Field(strict=True, ge=0, le=128 * 1024 * 1024)
    execute: bool = Field(default=False, strict=True)
    dry_run: bool = Field(default=False, strict=True)
    filename: Literal[*_FILES] | None = None
    max_bytes: int | None = Field(default=None, strict=True, ge=0, le=_MAX_BYTES)
    expected_collection_sha256: str | None = Field(default=None, pattern="^[0-9a-f]{64}$")
    expected_source_sha256: str | None = Field(default=None, pattern="^[0-9a-f]{64}$")
    max_total_parser_bytes: int | None = Field(default=None, strict=True, ge=0, le=4 * _MAX_BYTES)
    expected_parse_sha256: str | None = Field(default=None, pattern="^[0-9a-f]{64}$")
    parse_source: Literal["remote", "materialized"] = "remote"
    materializations: dict[Literal[*_PARSER_FILES], MaterializationRecordPin] | None = Field(
        default=None, min_length=4, max_length=4
    )

    @model_validator(mode="after")
    def validate_plan(self):
        if len(set(self.artifact_names)) != len(self.artifact_names):
            raise ValueError("original output plan requires unique filenames")
        if self.parse_source == "materialized":
            if (
                self.operation != "parse"
                or self.materializations is None
                or set(self.materializations) != set(_PARSER_FILES)
                or len({pin.materialization_id for pin in self.materializations.values()}) != 4
            ):
                raise ValueError("local parsing requires four distinct pinned materializations")
        elif self.materializations is not None:
            raise ValueError("materialization pins require the explicit materialized parser source")
        if self.operation == "parse":
            if (
                self.filename is not None
                or self.max_bytes is None
                or self.max_total_parser_bytes is None
                or self.expected_collection_sha256 is None
                or self.expected_source_sha256 is None
            ):
                raise ValueError("parse requires original source, collection and byte budgets")
        elif any(
            value is not None
            for value in (
                self.expected_source_sha256,
                self.max_total_parser_bytes,
                self.expected_parse_sha256,
            )
        ):
            raise ValueError("parse fields require parse operation")
        if self.operation == "read_bytes":
            if (
                self.filename not in self.artifact_names
                or self.max_bytes is None
                or self.expected_collection_sha256 is None
            ):
                raise ValueError("byte read requires original file, budget and collection digest")
        elif self.operation == "collect" and any(
            value is not None
            for value in (self.filename, self.max_bytes, self.expected_collection_sha256)
        ):
            raise ValueError("byte read fields are not accepted for collection")
        return self


def tools():
    return [
        ToolSpec(
            name="vasp_submission_outputs",
            description=(
                "Recover an original signed VASP service submission and its durable native "
                "runner. Preview by default; execute=true enables current-authorized completed "
                "collection or a bounded byte read. Never submit, adopt caller run identities, "
                "or accept transport/database locations. Collection saves the first native "
                "manifest, not local files. Byte reads require the exact same file/total-budget "
                "plan and expected_collection_sha256, plus a separate current command scope; "
                "return base64 and original SSH artifact identity. Parse requires pinned source "
                "and saved collection, four root files and explicit per-file/total budgets; "
                "uses the actual directory parser and original receipts in a temporary snapshot. "
                "Select parse_source=materialized with four exact materialization IDs and latest "
                "record hashes to read completed original local files without transport, issuing "
                "write tickets or persistent writes. Local parsing rechecks latest archives, "
                "materializations, common directory and unchanged file identities before/after "
                "parsing; it retains an external private temporary snapshot only during parsing. "
                "Remote operations require current runtime and profile validity. Local parsing "
                "requires retained signed configuration and identity, validating their original "
                "profile at the signed submission-evidence time without execution dependencies. "
                "No durable archive, "
                "materialization, scientific qualification or promotion."
            ),
            input_schema=SubmissionOutputsRequest.model_json_schema(),
            handler=vasp_submission_outputs,
            annotations={
                "readOnlyHint": False,
                "destructiveHint": False,
                "idempotentHint": False,
                "openWorldHint": True,
            },
        )
    ]


def _collection(source, request):
    native = source.submission.runner_result
    assert native is not None and native.run_handle is not None
    handle = native.run_handle
    binding = handle.remote_execution_binding
    if binding is None:
        raise ValueError("original submission remote binding missing")
    identity = digest(
        {
            "version": "chem.compute.vasp-submission-output-plan.v1",
            "run_handle": handle.model_dump(mode="json"),
            "artifact_names": request.artifact_names,
            "max_transfer_bytes": request.max_transfer_bytes,
        }
    )
    return RunnerArtifactCollectionRequest(
        request_id="vasp.outputs." + identity,
        run_handle=handle,
        authorization=source.authorization,
        collection_package=CollectionPackage(
            collection_package_id="vasp.outputs.plan." + identity,
            execution_attempt_ref=DomainRef(ref_id=handle.run_id, ref_type="run"),
            source_locations=[f"ssh://{binding.transport_target}{binding.remote_workdir}"],
            artifact_role_plan={
                name: ArtifactRole.RENDERED_INPUT
                if name in {"POSCAR", "INCAR", "KPOINTS"}
                else ArtifactRole.RAW_OUTPUT
                for name in request.artifact_names
            },
            sensitive_scan_required=True,
            max_transfer_bytes=request.max_transfer_bytes,
            expected_required_files=request.artifact_names,
            missing_file_policy="block collection",
        ),
    )


def _revalidate(source, request, collection, saved):
    current = (
        build_vasp_materialized_output_source(request.submission)
        if request.parse_source == "materialized"
        else build_vasp_submission_output_source(request.submission)
    )
    if current.source_sha256 != source.source_sha256:
        raise ValueError("original submission source changed during output operation")
    if current.runner.read_artifact_collection(collection) != saved:
        raise ValueError("original collection changed during output operation")


def _parser_artifacts(source, request, collection, saved):
    if source.source_sha256 != request.expected_source_sha256:
        raise ValueError("original submission source digest mismatch")
    artifacts = dict(zip(request.artifact_names, saved.artifact_bundle.artifacts, strict=True))
    if not set(_PARSER_FILES).issubset(artifacts):
        raise ValueError("original collection lacks four root files for directory parsing")
    selected = {name: artifacts[name] for name in _PARSER_FILES}
    for name, artifact in selected.items():
        roles = (
            {ArtifactRole.INPUT, ArtifactRole.RENDERED_INPUT}
            if name == "POSCAR"
            else {ArtifactRole.RAW_OUTPUT}
        )
        if (
            artifact.role not in roles
            or artifact.producing_run_id != collection.run_handle.run_id
            or artifact.uri.rsplit("/", 1)[-1] != name
            or artifact.byte_size > request.max_bytes
        ):
            raise ValueError("original parser artifact identity or per-file budget mismatch")
    if sum(a.byte_size for a in selected.values()) > request.max_total_parser_bytes:
        raise ValueError("original parser artifacts exceed total byte budget")
    gate = source.submission.gate.request
    for manifest in (gate.expected_local_manifest, gate.expected_staged_manifest):
        bound = [item.sha256 for item in manifest.files if item.label == "POSCAR"]
        if bound != [selected["POSCAR"].sha256] or manifest.structure_sha256 != bound[0]:
            raise ValueError("original POSCAR is not bound to submitted input structure")
    try:
        import_module("ase.io")
    except ImportError as exc:
        raise ValueError("original POSCAR semantic parser backend unavailable") from exc
    return selected


def _parse_original_outputs(
    source, request, collection, saved, artifacts, authorizations, observation
):
    contents = {}
    for name, artifact in artifacts.items():
        _revalidate(source, request, collection, saved)
        previous = source.runner.authorization_receipt_refs()
        try:
            read = source.runner.read_artifact_bytes(
                collection, filename=name, max_bytes=request.max_bytes
            )
        finally:
            # Malformed bytes and late collection drift can fail after a command
            # was authorized, without raising the specialized transport error.
            for ref in source.runner.authorization_receipt_refs():
                if ref not in previous:
                    authorizations.append(
                        source.runner.get_authorization_receipt(ref).model_dump(mode="json")
                    )
        if (
            read.artifact != artifact
            or read.collection_result_sha256 != request.expected_collection_sha256
            or type(read.content) is not bytes
            or len(read.content) != artifact.byte_size
            or sha256(read.content).hexdigest() != artifact.sha256
        ):
            raise ValueError("original parser byte response identity mismatch")
        contents[name] = read.content
        _revalidate(source, request, collection, saved)
    return _parse_verified_contents(
        source,
        request,
        collection,
        artifacts,
        contents,
        authorizations,
        observation,
        revalidate=lambda: _revalidate(source, request, collection, saved),
    )


def _parse_verified_contents(
    source,
    request,
    collection,
    artifacts,
    contents,
    authorizations,
    observation,
    *,
    revalidate,
    metadata=None,
    temporary_root=None,
    parse_source_uri=None,
):
    from output_identity import verified_output_bytes_snapshot

    revalidate()
    identity = {n: {"sha256": a.sha256, "bytes": a.byte_size} for n, a in artifacts.items()}
    snapshot_directory = None
    try:
        with verified_output_bytes_snapshot(
            contents,
            identity=identity,
            max_bytes=request.max_bytes,
            max_total_bytes=request.max_total_parser_bytes,
            temporary_root=temporary_root
            if temporary_root is not None
            else Path(os.environ["CHEM_COMPUTE_EVIDENCE_ROOT"]),
        ) as snapshot:
            snapshot_directory = snapshot.directory
            try:
                structure = parse_ase_vasp_semantic(
                    snapshot.directory / "POSCAR", expected_sha256=artifacts["POSCAR"].sha256
                )
                package = parse_vasp_real_output_directory(
                    VaspRealOutputDirectoryRequest(
                        task_id=collection.run_handle.task_id,
                        run_label=collection.run_handle.run_id,
                        output_directory=str(snapshot.directory.resolve()),
                        expected_contcar_sha256=artifacts["CONTCAR"].sha256,
                        expected_poscar_sha256=artifacts["POSCAR"].sha256,
                        expected_atom_count=structure.atom_count,
                        execution_evidence_ref="runner.acceptance."
                        + digest(source.submission.runner_result.model_dump(mode="json")),
                    ),
                    # Daily native submissions may have no canonical research
                    # context or chain. Preserve that absence; the parser binds
                    # their task/run through the original four receipts.
                    run_handle=collection.run_handle
                    if (
                        collection.run_handle.canonical_execution_context is not None
                        or collection.run_handle.canonical_execution_chain is not None
                    )
                    else None,
                    collected_artifacts=artifacts,
                )
            except (
                ImportError,
                ArithmeticError,
                IndexError,
                KeyError,
                TypeError,
                ValueError,
                RuntimeError,
                OSError,
            ) as exc:
                raise ValueError(
                    "original output directory parsing refused or unavailable"
                ) from exc
    finally:
        if snapshot_directory is not None:
            observation["temporary_snapshot_removed"] = not snapshot_directory.exists()
    revalidate()
    if package.parser_receipt is None:
        raise ValueError("original output parser receipt missing")
    # The snapshot has been removed. Do not expose its path as reusable storage.
    payload = package.model_dump(mode="json", exclude={"output_directory"})
    stable_package = {
        **payload,
        "provenance_event": {
            key: value for key, value in payload["provenance_event"].items() if key != "occurred_at"
        },
    }
    parse_sha = digest(
        {
            "version": "chem.compute.vasp-submission-parse.v1",
            "source_sha256": source.source_sha256,
            "collection_sha256": request.expected_collection_sha256,
            "parser_package": stable_package,
            **(
                {"materialized_source_sha256": metadata["materialized_source_sha256"]}
                if metadata is not None
                else {}
            ),
        }
    )
    if request.expected_parse_sha256 is not None and request.expected_parse_sha256 != parse_sha:
        raise ValueError("original output parse differs from pinned result")
    limitations = (
        list(metadata["observation_limitations"])
        if metadata is not None
        else [
            "Four files were read sequentially, not as an atomic remote directory snapshot.",
            "Engineering parsing does not establish scientific qualification or release a claim.",
        ]
    )
    if metadata is not None:
        limitations.append(
            "Engineering parsing does not establish scientific qualification or release a claim."
        )
    result = {
        "parser_package": payload,
        "parser_receipt": package.parser_receipt.model_dump(mode="json"),
        "parser_receipt_ref": package.parser_receipt.ref().model_dump(mode="json"),
        "parse_sha256": parse_sha,
        "replay_request": {**request.model_dump(mode="json"), "expected_parse_sha256": parse_sha},
        "temporary_snapshot_removed": observation["temporary_snapshot_removed"],
        "parser_output_source_uri": parse_source_uri
        if parse_source_uri is not None
        else collection.collection_package.source_locations[0],
        "parsed_source_files": list(_PARSER_FILES),
        "authorization_receipts": authorizations,
        "parser_input_source": request.parse_source,
        "observation_limitations": limitations,
    }
    if metadata:
        result.update(
            {key: value for key, value in metadata.items() if key != "observation_limitations"}
        )
    return result


def vasp_submission_outputs(arguments):
    base = {
        "schema_version": "chem.compute.vasp-submission-outputs.v1",
        "engine": "vasp",
        "collection_origin": "original_signed_submission",
        "source_issuance_authenticated": False,
        "submission_performed": False,
        "artifact_promotion_performed": False,
        "can_promote_to_success": False,
        "can_release_claim": False,
        "local_files_materialized": False,
    }
    source = None
    transport_attempted = False
    collection_write_attempted = False
    collection_write_confirmed = False
    authorizations = []
    observation = {}
    local_source = None
    try:
        request = SubmissionOutputsRequest.model_validate(arguments)
        if request.parse_source == "materialized" and (
            active_execution_mode() or configured_execution_mode()
        ) not in {ExecutionMode.ASSIST, ExecutionMode.REPRODUCIBLE}:
            raise ValueError("local original submission parsing requires daily execution mode")
        if not request.execute or request.dry_run:
            return {**base, "status": "planned", "remote_read_attempted": False}
        source = (
            build_vasp_materialized_output_source(request.submission)
            if request.parse_source == "materialized"
            else build_vasp_submission_output_source(
                request.submission, writable=request.operation == "collect"
            )
        )
        collection = _collection(source, request)
        runner = source.runner
        saved = runner.read_artifact_collection(collection)
        if request.operation == "collect":
            if saved is None:
                transport_attempted = True
                observed = runner.poll(
                    RunnerPollRequest(
                        run_handle=collection.run_handle, authorization=collection.authorization
                    )
                )
                if observed.state is not RunnerQueueState.COMPLETED:
                    return {
                        **base,
                        "status": "BLOCK",
                        "blockers": ["original_run_not_completed"],
                        "queue_status": _safe_failure_payload(observed),
                        "remote_read_attempted": True,
                    }
            # Even saved manifests pass current collection authority before replay.
            transport_attempted = transport_attempted or saved is None
            collection_write_attempted = saved is None
            result = runner.collect_artifacts(collection)
            if result.failure is not None:
                return {
                    **base,
                    "status": "BLOCK",
                    "blockers": ["original_collection_refused"],
                    "collection": _safe_failure_payload(result),
                    "remote_read_attempted": transport_attempted,
                    "collection_write_attempted": collection_write_attempted,
                    "collection_write_confirmed": False,
                }
            saved = runner.read_artifact_collection(collection)
            if saved != result:
                raise ValueError("original terminal collection was not persisted")
            collection_write_confirmed = collection_write_attempted
            output = {}
        else:
            if (
                saved is None
                or digest(saved.model_dump(mode="json")) != request.expected_collection_sha256
            ):
                raise ValueError("original saved collection digest mismatch or history missing")
            if request.operation == "parse":
                artifacts = _parser_artifacts(source, request, collection, saved)
                if request.parse_source == "materialized":
                    # Archive/materialization adapters already import the collection
                    # contract above. Defer this optional source import to avoid a cycle.
                    from servers.vasp_submission_materialized_source import (
                        load_materialized_parser_source,
                    )

                    local_source = load_materialized_parser_source(
                        source, request, collection, saved, artifacts
                    )
                    output = _parse_verified_contents(
                        source,
                        request,
                        collection,
                        artifacts,
                        local_source.contents,
                        authorizations,
                        observation,
                        revalidate=local_source.revalidate,
                        metadata=local_source.metadata,
                        temporary_root=source.evidence_root,
                        parse_source_uri="materialized://"
                        + local_source.metadata["materialized_source_sha256"],
                    )
                else:
                    transport_attempted = True
                    output = _parse_original_outputs(
                        source, request, collection, saved, artifacts, authorizations, observation
                    )
            else:
                transport_attempted = True
                read = runner.read_artifact_bytes(
                    collection, filename=request.filename, max_bytes=request.max_bytes
                )
                output = {
                    "artifact": read.artifact.model_dump(mode="json"),
                    "content_base64": base64.b64encode(read.content).decode("ascii"),
                    "authorization_receipt": runner.get_authorization_receipt(
                        read.authorization_receipt_ref
                    ).model_dump(mode="json"),
                }
        if local_source is not None:
            local_source.revalidate()
        else:
            _revalidate(source, request, collection, saved)
        artifacts = saved.artifact_bundle.artifacts
        response = {
            **base,
            "source_issuance_authenticated": True,
            "status": "collected"
            if request.operation == "collect"
            else "parsed"
            if request.operation == "parse"
            else "ok",
            "operation": request.operation,
            "run_id": collection.run_handle.run_id,
            "scheduler_job_id": source.submission.scheduler_job_id,
            "source_sha256": source.source_sha256,
            "collection": saved.model_dump(mode="json"),
            "collection_sha256": digest(saved.model_dump(mode="json")),
            "artifact_refs": [
                DomainRef(ref_id=item.artifact_id, ref_type="artifact").model_dump(mode="json")
                for item in artifacts
            ],
            "collected_artifacts": [
                CollectedArtifactIdentity.from_artifact(
                    item, run_ref=DomainRef(ref_id=collection.run_handle.run_id, ref_type="run")
                ).model_dump(mode="json")
                for item in artifacts
            ],
            "remote_read_attempted": transport_attempted,
            "collection_write_attempted": collection_write_attempted,
            "collection_write_confirmed": collection_write_confirmed,
            "remote_artifact_transfer_executed": request.operation == "read_bytes"
            or (request.operation == "parse" and request.parse_source == "remote"),
            **output,
        }
        if request.operation == "parse" and request.parse_source == "materialized":
            from servers.vasp_submission_parser_checkpoint import issue_vasp_parser_checkpoint

            response["parser_checkpoint"] = issue_vasp_parser_checkpoint(response).model_dump(
                mode="json"
            )
        return response
    except (ValueError, RuntimeError, OSError) as exc:
        failure = {
            **base,
            "status": "BLOCK",
            "blockers": ["original_submission_outputs_unavailable"],
            "reason": "original artifact byte read refused or failed"
            if isinstance(exc, SshSlurmArtifactReadError)
            else "original local output parsing refused or unavailable"
            if isinstance(arguments, dict) and arguments.get("parse_source") == "materialized"
            else str(exc),
            "remote_read_attempted": transport_attempted,
            "collection_write_attempted": collection_write_attempted,
            "collection_write_confirmed": collection_write_confirmed,
            "authorization_receipts": authorizations,
            **observation,
        }
        if source is not None and isinstance(exc, SshSlurmArtifactReadError):
            failure["authorization_receipt"] = source.runner.get_authorization_receipt(
                exc.authorization_receipt_ref
            ).model_dump(mode="json")
        return failure
