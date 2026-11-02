"""Original service submission to native output collection and bounded bytes."""

from __future__ import annotations

import base64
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
from chem_compute_ops.ssh_slurm_runner import SshSlurmArtifactReadError
from chem_compute_vasp.submission_service import VaspSubmissionLocatorRequest
from chem_mcp_shared import ToolSpec
from pydantic import BaseModel, ConfigDict, Field, model_validator
from vasp_submission_factory import build_vasp_submission_output_source

_FILES = ("OUTCAR", "vasprun.xml", "CONTCAR", "OSZICAR", "POSCAR", "INCAR", "KPOINTS")
_MAX_BYTES = 8 * 1024 * 1024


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


class SubmissionOutputsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    submission: VaspSubmissionLocatorRequest
    operation: Literal["collect", "read_bytes"] = "collect"
    artifact_names: list[Literal[*_FILES]] = Field(min_length=1, max_length=len(_FILES))
    max_transfer_bytes: int = Field(strict=True, ge=0, le=128 * 1024 * 1024)
    execute: bool = Field(default=False, strict=True)
    dry_run: bool = Field(default=False, strict=True)
    filename: Literal[*_FILES] | None = None
    max_bytes: int | None = Field(default=None, strict=True, ge=0, le=_MAX_BYTES)
    expected_collection_sha256: str | None = Field(default=None, pattern="^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def validate_plan(self):
        if len(set(self.artifact_names)) != len(self.artifact_names):
            raise ValueError("original output plan requires unique filenames")
        if self.operation == "read_bytes":
            if (
                self.filename not in self.artifact_names
                or self.max_bytes is None
                or self.expected_collection_sha256 is None
            ):
                raise ValueError("byte read requires original file, budget and collection digest")
        elif any(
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
                "return base64 and original SSH artifact identity. Current signed runtime and "
                "profile must still be valid. No archive, materialization, science or promotion."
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


def vasp_submission_outputs(arguments):
    base = {
        "schema_version": "chem.compute.vasp-submission-outputs.v1",
        "engine": "vasp",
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
    try:
        request = SubmissionOutputsRequest.model_validate(arguments)
        if not request.execute or request.dry_run:
            return {**base, "status": "planned", "remote_read_attempted": False}
        source = build_vasp_submission_output_source(
            request.submission, writable=request.operation == "collect"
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
        current = build_vasp_submission_output_source(request.submission)
        if current.source_sha256 != source.source_sha256:
            raise ValueError("original submission source changed during output operation")
        if current.runner.read_artifact_collection(collection) != saved:
            raise ValueError("original collection changed during output operation")
        artifacts = saved.artifact_bundle.artifacts
        return {
            **base,
            "status": "collected" if request.operation == "collect" else "ok",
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
            "remote_artifact_transfer_executed": request.operation == "read_bytes",
            **output,
        }
    except (ValueError, RuntimeError, OSError) as exc:
        failure = {
            **base,
            "status": "BLOCK",
            "blockers": ["original_submission_outputs_unavailable"],
            "reason": "original artifact byte read refused or failed"
            if isinstance(exc, SshSlurmArtifactReadError)
            else str(exc),
            "remote_read_attempted": transport_attempted,
            "collection_write_attempted": collection_write_attempted,
            "collection_write_confirmed": collection_write_confirmed,
        }
        if source is not None and isinstance(exc, SshSlurmArtifactReadError):
            failure["authorization_receipt"] = source.runner.get_authorization_receipt(
                exc.authorization_receipt_ref
            ).model_dump(mode="json")
        return failure
