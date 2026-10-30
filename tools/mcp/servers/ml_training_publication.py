"""Daily tools delegate archive publication and persist explicit recovery records."""

from __future__ import annotations

import json
import os
from contextlib import suppress
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlsplit

from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    configured_execution_mode,
)
from chem_compute_core.file_output import PinnedOutputDirectory, publish_new_bytes
from chem_compute_core.local_engine_files import local_reference_path
from chem_compute_ml.prediction_evaluation import _unique_json_object
from chem_compute_ml.random_forest_publication import (
    MlRandomForestPublicationError,
    MlRandomForestPublicationReceipt,
    MlRandomForestPublicationRequest,
    publish_ml_random_forest_validation,
    validate_ml_random_forest_publication_receipt,
)
from chem_compute_ops.local_artifact_store import LocalArtifactStoreAdapter
from chem_mcp_shared import ToolSpec
from jsonschema import Draft202012Validator

from chem_compute_core import ObjectStoreWriteReceipt, evaluate_object_store_write_admission
from servers.authorization import (
    AuthorizationTicketRootPolicyError,
    assert_no_reparse_path,
    assert_outside_runtime_roots,
    resolve_project_root,
)
from servers.ml_data import _check_dataset_paths, _dataset_schema

MAX_RECORD_BYTES = 128_000_000


def _schema(*, validate=False):
    text = {"type": "string", "minLength": 1}
    digest = {"type": "string", "pattern": "^[0-9a-f]{64}$"}
    if validate:
        return {
            "type": "object",
            "properties": {
                "project_root": text,
                "receipt_path": text,
                "receipt_sha256": digest,
                "evidence_root": text,
            },
            "required": ["project_root", "receipt_path", "receipt_sha256"],
            "additionalProperties": False,
        }
    schema = _dataset_schema("request", MlRandomForestPublicationRequest)
    write = schema["$defs"]["ObjectStoreWriteRequest"]
    write["properties"].pop("content")
    write["required"].remove("content")
    schema["properties"].update(
        {
            "archive_path": text,
            "archive_sha256": digest,
            "operation_dir": text,
            "resume_from": {
                "type": "object",
                "properties": {"path": text, "sha256": digest},
                "required": ["path", "sha256"],
                "additionalProperties": False,
            },
        }
    )
    schema["required"].extend(["archive_path", "archive_sha256", "operation_dir"])
    return schema


def tools():
    return [
        ToolSpec(
            name="ml_train_publish_training_archive",
            description=(
                "Publish an existing hash-pinned canonical training archive through the original "
                "authorized local ArtifactStore, then original validation evaluation and model handoff. "
                "request is MlRandomForestPublicationRequest with archive_write_request.content omitted; "
                "archive_path supplies those exact bytes. Requires explicit CHEM_COMPUTE_EVIDENCE_ROOT, "
                "store and fresh operation_dir inside that external root. Original CSV sources stay "
                "project-confined. Save immutable intents/responses and confirmed checkpoints; resume_from "
                "pins one prior checkpoint and requires a NEW operation_dir. Unknown committed writes "
                "are not adopted or retried. Return receipt_path/hash and summary; no model loading, "
                "training/inference, queue, remote or scientific qualification. Daily modes only."
            ),
            input_schema=_schema(),
            handler=ml_train_publish_training_archive,
            annotations={
                "readOnlyHint": False,
                "destructiveHint": False,
                "idempotentHint": False,
                "openWorldHint": False,
            },
        ),
        ToolSpec(
            name="ml_train_validate_training_publication",
            description=(
                "Read a hash-pinned publication receipt, scope original sources/store/artifacts, then "
                "rebuild original validation and handoff without writes or model libraries. Local "
                "receipt/store may be in project or explicitly configured external evidence_root. "
                "No current write ticket or research-decision admission is required; original sources "
                "must remain available. Does not attest actual training or scientific qualification."
            ),
            input_schema=_schema(validate=True),
            handler=ml_train_validate_training_publication,
            annotations={
                "readOnlyHint": True,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": False,
            },
        ),
    ]


def _canonical(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode("ascii")


def _path(roots, value):
    path = Path(value)
    if (
        not path.is_absolute()
        or ".." in path.parts
        or any(ord(c) < 32 or ord(c) == 127 for c in str(path))
    ):
        raise ValueError("ml_publication_path_invalid")
    root = next((root for root in roots if path.is_relative_to(root)), None)
    if root is None:
        raise ValueError("ml_publication_path_out_of_scope")
    assert_no_reparse_path(Path(path.anchor), path)
    assert_outside_runtime_roots(path)
    if not path.resolve().is_relative_to(root):
        raise ValueError("ml_publication_path_out_of_scope")
    return path


def _project(value):
    path = _path([Path(Path(value).anchor)], value)
    return resolve_project_root(str(path))


def _evidence(value):
    if not value:
        raise ValueError("ml_publication_evidence_root_required")
    # Reuse the project policy's actual source/install/environment exclusions,
    # not only the optionally environment-overridden MCP PROJECT_ROOT.
    return _project(value)


def _read(path, maximum, expected):
    if type(maximum) is not int or not 0 < maximum <= MAX_RECORD_BYTES:
        raise ValueError("ml_publication_read_budget_invalid")
    if not path.is_file() or path.stat().st_size > maximum:
        raise ValueError("ml_publication_file_budget_or_type_invalid")
    with path.open("rb") as stream:
        raw = stream.read(maximum + 1)
    if len(raw) > maximum or sha256(raw).hexdigest() != expected:
        raise ValueError("ml_publication_file_hash_or_budget_mismatch")
    return raw


def _json(raw):
    def invalid_constant(value):
        raise ValueError(f"ml_publication_nonfinite_json:{value}")

    return json.loads(raw, object_pairs_hook=_unique_json_object, parse_constant=invalid_constant)


def _scope_sources(project, roots, value):
    if isinstance(value, dict):
        for key, item in value.items():
            if key == "source_path":
                _path([project], item)
                _check_dataset_paths(project, {item})
            elif key == "uri":
                if not isinstance(item, str) or any(ord(c) < 32 or ord(c) == 127 for c in item):
                    raise ValueError("ml_publication_artifact_uri_invalid")
                parsed = urlsplit(item)
                if (
                    parsed.query
                    or parsed.fragment
                    or (item.startswith("file:") and any(c in item for c in "?#"))
                ):
                    raise ValueError("ml_publication_artifact_uri_invalid")
                _path(roots, str(local_reference_path(item)))
            _scope_sources(project, roots, item)
    elif isinstance(value, list):
        for item in value:
            _scope_sources(project, roots, item)


def _archive_context(project, roots, raw, mode):
    document = _json(raw)
    _scope_sources(project, roots, document)
    preparation = document["spec"]["training_request"]["manifest"]["request"][
        "training_preparation"
    ]
    if preparation["input_preview"]["execution_mode"] != mode.value:
        raise ValueError("ml_publication_preparation_mode_mismatch")


class _Records:
    def __init__(
        self, path, roots, request_sha, *, pinned_directory: PinnedOutputDirectory | None = None
    ):
        self.path, self.roots, self.request_sha = path, roots, request_sha
        self.pinned_directory = pinned_directory
        if pinned_directory is not None:
            if pinned_directory.path != path:
                raise ValueError("ml_publication_pinned_record_directory_mismatch")
            pinned_directory.verify()
        self.saved = []
        self.attempts = []

    def save(self, name, value):
        path = _path(self.roots, str(self.path / name))
        raw = _canonical(value)
        if len(raw) > MAX_RECORD_BYTES:
            raise ValueError("ml_publication_record_budget_exceeded")
        record = {"path": str(path), "sha256": sha256(raw).hexdigest()}
        attempt = {**record, "publication_confirmed": False}
        self.attempts.append(attempt)
        if self.pinned_directory is None:
            publish_new_bytes(path, raw)
        else:
            self.pinned_directory.verify()
            publish_new_bytes(Path(name), raw, parent_fd=self.pinned_directory.fd)
            self.pinned_directory.verify()
        attempt["publication_confirmed"] = True
        self.saved.append(record)
        return record

    def checkpoint(self, receipts):
        self.save(
            f"checkpoint-{len(receipts)}.json",
            {
                "schema_version": "chem.compute.ml.publication-checkpoint.v1",
                "request_sha256": self.request_sha,
                "completed_writes": [r.model_dump(mode="json") for r in receipts],
            },
        )


class _ScopedStore:
    """A scoped delegate, without storage/authorization/manifest implementation."""

    def __init__(self, profile, roots, *, records=None, completed=0):
        self.delegate = LocalArtifactStoreAdapter(profile)
        self.profile_id = profile.profile_id
        self.roots, self.records, self.index = roots, records, completed
        self.write_attempted = False
        _path(roots, profile.base_uri.removeprefix("file://"))

    def _scope(self, request, digest):
        if request.profile != self.delegate.profile:
            raise ValueError("ml_publication_store_profile_mismatch")
        self.delegate._object_paths(
            namespace_id=request.namespace_policy.namespace_id,
            object_key=request.object_key,
            content_sha256=digest,
            allowed_prefixes=request.namespace_policy.allowed_prefixes,
            denied_prefixes=request.namespace_policy.denied_prefixes,
            path_validator=lambda path: _path(self.roots, str(path)),
        )

    def read(self, request):
        self._scope(request, request.expected_sha256)
        return self.delegate.read(request)

    def write(self, request):
        if self.records is None:
            raise ValueError("ml_publication_read_only")
        self._scope(request, sha256(request.content).hexdigest())
        index = self.index + 1
        metadata = request.model_dump(exclude={"content", "authorization_ticket"}, mode="json")
        self.records.save(
            f"write-intent-{index}.json",
            {
                "request_sha256": self.records.request_sha,
                "write": metadata,
                "content_sha256": sha256(request.content).hexdigest(),
                "byte_size": len(request.content),
            },
        )
        self.write_attempted = True
        receipt = self.delegate.write(request)
        self.records.save(f"write-response-{index}.json", receipt.model_dump(mode="json"))
        self.index = index
        return receipt


def _result(mode, **values):
    return {
        "schema_version": "chem.compute.ml.training-publication-operation.v1",
        "execution_mode": mode.value,
        "status": "BLOCK",
        "side_effects_executed": False,
        "side_effects_may_have_occurred": False,
        "write_attempted": False,
        "training_executed": False,
        "model_execution_verified": False,
        "runner_dispatch_permitted": False,
        "qualification_ceiling": "engineering_validation_only",
        **values,
    }


def ml_train_publish_training_archive(arguments):
    mode = active_execution_mode() or configured_execution_mode()
    if mode not in {ExecutionMode.ASSIST, ExecutionMode.REPRODUCIBLE}:
        return _result(mode, blockers=["ml_publication_daily_mode_required"])
    records = store = None
    claimed = False
    try:
        payload = json.loads(json.dumps(arguments, allow_nan=False))
        if not Draft202012Validator(_schema()).is_valid(payload):
            raise ValueError("ml_publication_request_schema_invalid")
        project = _project(payload["project_root"])
        evidence = _evidence(os.environ.get("CHEM_COMPUTE_EVIDENCE_ROOT"))
        roots = [project, evidence]
        operation = _path([evidence], payload["operation_dir"])
        if operation == evidence or operation.exists():
            raise ValueError("ml_publication_fresh_attempt_directory_required")
        if not operation.parent.is_dir():
            raise ValueError("ml_publication_attempt_parent_required")
        base = payload["request"]["archive_write_request"]["profile"]["base_uri"].removeprefix(
            "file://"
        )
        store_root = _path([evidence], base)
        if operation.is_relative_to(store_root) or store_root.is_relative_to(operation):
            raise ValueError("ml_publication_attempt_and_store_must_be_separate")
        archive_path = _path(roots, payload["archive_path"])
        raw = _read(
            archive_path, payload["request"]["max_archive_bytes"], payload["archive_sha256"]
        )
        _archive_context(project, roots, raw, mode)
        request_payload = {
            **payload["request"],
            "archive_write_request": {
                **payload["request"]["archive_write_request"],
                "content": raw,
            },
        }
        request = MlRandomForestPublicationRequest.model_validate(request_payload)
        commitment = {
            "project_root": str(project),
            "archive_path": str(archive_path),
            "archive_sha256": payload["archive_sha256"],
            "request": payload["request"],
        }
        request_sha = sha(commitment)
        completed = ()
        if resume := payload.get("resume_from"):
            checkpoint = _json(
                _read(_path(roots, resume["path"]), MAX_RECORD_BYTES, resume["sha256"])
            )
            if (
                set(checkpoint) != {"schema_version", "request_sha256", "completed_writes"}
                or checkpoint["schema_version"] != "chem.compute.ml.publication-checkpoint.v1"
                or checkpoint["request_sha256"] != request_sha
            ):
                raise ValueError("ml_publication_checkpoint_binding_mismatch")
            if (
                not isinstance(checkpoint["completed_writes"], list)
                or not 1 <= len(checkpoint["completed_writes"]) <= 3
            ):
                raise ValueError("ml_publication_checkpoint_prefix_invalid")
            _scope_sources(project, roots, checkpoint)
            completed = tuple(
                ObjectStoreWriteReceipt.model_validate(item)
                for item in checkpoint["completed_writes"]
            )
        if len(completed) < 3:
            admission = evaluate_object_store_write_admission(
                request.archive_write_request, adapter_profile=request.archive_write_request.profile
            )
            if not admission.allowed:
                raise ValueError(f"ml_publication_write_denied:{admission.blockers}")
        store = _ScopedStore(
            request.archive_write_request.profile, [evidence], completed=len(completed)
        )
        records = _Records(operation, [evidence], request_sha)
        operation.mkdir(exist_ok=False)
        claimed = True
        records.save(
            "started.json",
            {
                "schema_version": "chem.compute.ml.publication-attempt.v1",
                "request_sha256": request_sha,
                "commitment": commitment,
                "resume_from": payload.get("resume_from"),
            },
        )
        store.records = records
        receipt = publish_ml_random_forest_validation(
            request,
            artifact_store=store,
            completed_writes=completed,
            on_checkpoint=records.checkpoint,
        )
        saved = records.save("publication.json", receipt.model_dump(mode="json"))
        return _result(
            mode,
            status="ok",
            blockers=[],
            side_effects_executed=True,
            side_effects_may_have_occurred=True,
            write_attempted=store.write_attempted,
            publication={
                "receipt_path": saved["path"],
                "receipt_sha256": saved["sha256"],
                "content_receipt_sha256": receipt.receipt_sha256,
            },
            request_sha256=request_sha,
            records=records.saved,
            **_summary(receipt),
        )
    except (
        AuthorizationTicketRootPolicyError,
        MlRandomForestPublicationError,
        OSError,
        KeyError,
        ValueError,
        TypeError,
        OverflowError,
    ) as exc:
        progress = {}
        if isinstance(exc, MlRandomForestPublicationError):
            progress = {
                "stage": exc.stage,
                "completed_writes": [r.model_dump(mode="json") for r in exc.completed_writes],
                "last_write_receipt": exc.last_write_receipt.model_dump(mode="json")
                if exc.last_write_receipt is not None
                else None,
            }
            progress["attempted_write"] = (
                exc.attempted_write.model_dump(exclude={"content"}, mode="json")
                if exc.attempted_write is not None
                else None
            )
        if claimed and records is not None:
            # Cleanup can fail after a complete record became visible. Preserve
            # its exact expected name/hash without claiming publication succeeded.
            with suppress(OSError, ValueError):
                records.save(
                    "failure.json",
                    {
                        "exception_type": type(exc).__name__,
                        "request_sha256": records.request_sha,
                        "record_attempts": list(records.attempts),
                        **progress,
                    },
                )
        return _result(
            mode,
            blockers=["ml_training_publication_failed"],
            message=str(exc)[:500],
            exception_type=type(exc).__name__,
            side_effects_executed=claimed,
            side_effects_may_have_occurred=claimed,
            write_attempted=bool(store and store.write_attempted),
            records=records.saved if records else [],
            record_attempts=records.attempts if records else [],
            **progress,
        )


def _summary(receipt):
    evaluation = receipt.handoff.request.validation_receipt.evaluation
    return {
        "metric_results": evaluation.metric_results,
        "model_artifact_ref": receipt.handoff.model_binding.actual_model_artifact_ref,
        "dataset_ref": evaluation.request.dataset_snapshot.dataset_id,
    }


def ml_train_validate_training_publication(arguments):
    mode = active_execution_mode() or configured_execution_mode()
    if mode not in {ExecutionMode.ASSIST, ExecutionMode.REPRODUCIBLE}:
        return _result(mode, blockers=["ml_publication_daily_mode_required"])
    try:
        payload = json.loads(json.dumps(arguments, allow_nan=False))
        if not Draft202012Validator(_schema(validate=True)).is_valid(payload):
            raise ValueError("ml_publication_validation_schema_invalid")
        project = _project(payload["project_root"])
        configured = payload.get("evidence_root") or os.environ.get("CHEM_COMPUTE_EVIDENCE_ROOT")
        roots = [project, *([_evidence(configured)] if configured else [])]
        path = _path(roots, payload["receipt_path"])
        raw = _json(_read(path, MAX_RECORD_BYTES, payload["receipt_sha256"]))
        _scope_sources(project, roots, raw)
        archive = raw["request"]["archive_write_request"]["content"].encode("ascii")
        _archive_context(project, roots, archive, mode)
        profile = raw["request"]["archive_write_request"]["profile"]
        _path(roots, profile["base_uri"].removeprefix("file://"))
        receipt = MlRandomForestPublicationReceipt.model_validate_json(_canonical(raw))
        receipt = validate_ml_random_forest_publication_receipt(
            receipt,
            artifact_store=_ScopedStore(receipt.request.archive_write_request.profile, roots),
        )
        return _result(
            mode,
            status="ok",
            blockers=[],
            receipt_sha256=receipt.receipt_sha256,
            publication_revalidated=True,
            **_summary(receipt),
        )
    except (
        AuthorizationTicketRootPolicyError,
        MlRandomForestPublicationError,
        OSError,
        KeyError,
        ValueError,
        TypeError,
        OverflowError,
    ) as exc:
        return _result(
            mode,
            blockers=["ml_training_publication_validation_failed"],
            message=str(exc)[:500],
            exception_type=type(exc).__name__,
        )
