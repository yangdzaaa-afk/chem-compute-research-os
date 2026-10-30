"""Daily local archival of original completed-state bytes and read-only recovery."""

from __future__ import annotations

import json
import math
import os
from contextlib import suppress

from chem_compute_core.authorization import AuthorizationTicketModel
from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    configured_execution_mode,
)
from chem_compute_ops.ssh_slurm_artifact_archive import (
    SshSlurmArtifactArchiveCheckpoint,
    SshSlurmArtifactArchiveDestination,
    SshSlurmArtifactArchiveError,
    SshSlurmArtifactArchiveRequest,
    _request_binding,
    archive_ssh_slurm_artifact,
    read_ssh_slurm_artifact_archive,
)
from chem_compute_ops.ssh_slurm_runner import SshSlurmArtifactReadError
from chem_mcp_shared import ToolSpec
from jsonschema import Draft202012Validator

from servers import authorization as auth
from servers.ml_state_artifact_read import _issue_byte_ticket, _load_source
from servers.ml_state_artifact_read import _schema as read_schema
from servers.ml_state_lifecycle import ProjectLeaseFixedStateLifecycleAuthorizationResolver
from servers.ml_state_reconciliation import FixedStateRuntime
from servers.ml_training_publication import (
    MAX_RECORD_BYTES,
    _evidence,
    _json,
    _path,
    _read,
    _Records,
    _ScopedStore,
)

MAX_ARCHIVE_BYTES = 128 * 1024**2
CHECKPOINT_VERSION = "chem.compute.ml.state-artifact-archive-checkpoint.v1"


def _schema(*, inspect=False):
    schema = read_schema()
    schema["properties"]["max_bytes"]["maximum"] = MAX_ARCHIVE_BYTES
    text = {"type": "string", "minLength": 1}
    digest = {"type": "string", "pattern": "^[0-9a-f]{64}$"}
    pinned = {
        "type": "object",
        "properties": {"path": text, "sha256": digest},
        "required": ["path", "sha256"],
        "additionalProperties": False,
    }
    if inspect:
        schema["required"].remove("project_lease_path")
        schema["properties"].update(checkpoint_path=text, checkpoint_sha256=digest)
        schema["required"].extend(["checkpoint_path", "checkpoint_sha256"])
    else:
        destination = SshSlurmArtifactArchiveDestination.model_json_schema()
        schema["$defs"].update(destination.pop("$defs"))
        for name in ("authorization_ticket", "authorization_command"):
            destination["properties"].pop(name)
        schema["properties"].update(
            destination=destination,
            archive_project_lease_path=text,
            operation_dir=text,
            max_total_archive_bytes={
                "type": "integer",
                "minimum": 0,
                "maximum": 2 * MAX_ARCHIVE_BYTES,
            },
            resume_from=pinned,
        )
        schema["required"].extend(
            [
                "destination",
                "archive_project_lease_path",
                "operation_dir",
                "max_total_archive_bytes",
            ]
        )
    return schema


def tools():
    return [
        ToolSpec(
            name="ml_train_archive_vasp_state_artifact",
            description=(
                "Archive one original completed fixed VASP file and its provenance through the existing local ArtifactStore. "
                "Supply original state inspection/runtime and collection digests, filename/max_bytes (0..128 MiB), current "
                "project_lease_path for the byte read, destination without authorization_ticket/authorization_command, an "
                "independent current archive_project_lease_path covering local/archive/vasp and the store profile, a fresh "
                "external operation_dir, and max_total_archive_bytes for raw+descriptor payload. Existing issuer automatically "
                "derives exact internal tickets. Requires explicit environment evidence root matching the runtime scope. "
                "Save immutable intents/responses/checkpoints before writes; resume_from pins a prior checkpoint and new "
                "attempt directory. Confirmed raw prefixes resume without transport using current archive authority; pending "
                "writes never retry or adopt unknown objects. Full completed replay uses reads only. No queue updates, "
                "submit/poll, local materialization, training or scientific approval. Daily assist/reproducible only; "
                "payload caps exclude record/manifest overhead and are not hard memory isolation."
            ),
            input_schema=_schema(),
            handler=ml_train_archive_vasp_state_artifact,
            annotations={
                "readOnlyHint": False,
                "destructiveHint": False,
                "idempotentHint": False,
                "openWorldHint": True,
            },
        ),
        ToolSpec(
            name="ml_train_inspect_vasp_state_archive",
            description=(
                "Read a hash-pinned original-state archive checkpoint and verify its confirmed prefix against original "
                "completed sources, collection, historical admissions and scoped local ArtifactStore. Supply original "
                "state inspection/runtime fields, collection digest, filename/max_bytes and checkpoint_path/sha256. "
                "No current write lease or remote byte-read permission is required. No transport, ticket issuance, "
                "object/record writes, repair, queue changes, training or materialization. Return original/archived "
                "identity and complete/pending status, not raw content or scientific qualification. Daily modes only."
            ),
            input_schema=_schema(inspect=True),
            handler=ml_train_inspect_vasp_state_archive,
            annotations={
                "readOnlyHint": True,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": False,
            },
        ),
    ]


def _source_key(payload):
    return sha(
        {
            k: payload[k]
            for k in (
                "project_root",
                "admission_request_sha256",
                "expected_runtime_sha256",
                "expected_collection_sha256",
                "task_id",
                "filename",
            )
        }
    )


def _destination(value, evidence):
    destination = SshSlurmArtifactArchiveDestination.model_validate_json(json.dumps(value))
    profile, policy = destination.profile, destination.namespace_policy
    if (
        profile.backend.value != "local_file"
        or profile.target_environment != "local"
        or policy.overwrite_allowed
        or not policy.content_addressed_required
    ):
        raise ValueError("original-state archive requires an immutable local store")
    if not math.isfinite(profile.max_storage_mb):
        raise ValueError("archive store budget must be finite")
    base = _path([evidence], profile.base_uri.removeprefix("file://"))
    if base == evidence:
        raise ValueError("archive store must be a dedicated evidence child")
    return destination, base


def _archive_command(payload, destination):
    return json.dumps(
        {
            "operation": "archive_original_state_artifact.v1",
            "source_sha256": _source_key(payload),
            "destination": destination.model_dump(
                mode="json",
                exclude={"authorization_ticket", "authorization_command", "operator", "purpose"},
            ),
        },
        sort_keys=True,
        ensure_ascii=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def _archive_authority(context, ticket_path, *, destination, filename, command):
    return _local_authority(
        context,
        ticket_path,
        action="object_store.write",
        operation="archive",
        profile_id=destination.profile.profile_id,
        files=[filename, filename + ".archive.json"],
        command=command,
    )


def _local_authority(context, ticket_path, *, action, operation, profile_id, files, command):
    """Project current-parent projection shared by local archive and materialization."""
    ticket, lease, lease_path, observed = auth.read_current_project_operation_ticket(
        context, ticket_path
    )
    scope = auth.validate_project_operation_projection(
        ticket,
        lease,
        project_root=context["project_root"],
        action=action,
        operation=operation,
        engine="vasp",
    )
    checked = auth.validate_project_lease_scope(
        {**context, "lease_path": str(lease_path)},
        target="local",
        engine="vasp",
        operation=operation,
    )
    allowed = lease.get("expected_artifacts")
    expected_id = auth.project_operation_ticket_id(
        lease_id=lease["authorization_id"],
        lease_sha256=ticket["project_lease_sha256"],
        action=action,
        operation=operation,
        target="local",
        remote_paths=[],
        expected_artifacts=files,
        command_candidates=[command],
    )
    if (
        checked.get("status") != "authorized"
        or profile_id not in scope["runner_profile_refs"]
        or type(allowed) is not list
        or any(type(x) is not str for x in allowed)
        or ("*" not in allowed and not set(files).issubset(allowed))
        or ticket.get("authorization_id") != expected_id
        or ticket.get("target") != "local"
        or ticket.get("remote_paths") != []
        or ticket.get("expected_artifacts") != files
        or ticket.get("allowed_commands")
        != auth.project_operation_allowed_commands(
            action=action, operation=operation, command_candidates=[command]
        )
    ):
        raise ValueError("current exact local operation authority denied")
    budget = math.floor(scope["resource_limits"]["max_storage_gb"] * 1024**3)
    projected = AuthorizationTicketModel(
        authorization_ticket_id=expected_id,
        approval_decision_ref="project_lease:"
        + lease["authorization_id"]
        + ":"
        + ticket["project_lease_sha256"],
        side_effect_level="P3",
        allowed_actions=[action],
        runner_profile_refs=[profile_id],
        allowed_commands=[command],
        resource_limits={"storage_bytes": budget},
        target_environment="local",
        stop_conditions=[lease["stop_condition"]],
        expires_at=ticket["expires_at"],
    )
    if auth.read_current_project_operation_ticket(context, ticket_path)[3] != observed:
        raise ValueError("current archive authority changed during resolution")
    return projected, budget


class _OriginalRunner:
    """Source/authority guards around the original runner; never a new executor."""

    def __init__(self, source, state, current_read=None):
        self.delegate, self.revalidate = source[6], source[9]
        self.state, self.current_read = state, current_read
        self.target = self.delegate.target
        self.last_read_receipt = None

    def read_artifact_collection(self, request):
        self.revalidate()
        result = self.delegate.read_artifact_collection(request)
        self.revalidate()
        return result

    def read_artifact_bytes(self, request, **kwargs):
        if self.current_read is None:
            raise ValueError("archive recovery cannot use byte transport")
        self.revalidate()
        expected = self.current_read()
        if sha(expected.model_dump(mode="json")) != sha(
            request.authorization.model_dump(mode="json")
        ):
            raise ValueError("archive current byte-read authority mismatch")
        self.state["artifact_read_attempted"] = True
        try:
            result = self.delegate.read_artifact_bytes(request, **kwargs)
        except SshSlurmArtifactReadError as error:
            self.last_read_receipt = self.delegate.get_authorization_receipt(
                error.authorization_receipt_ref
            )
            raise
        self.last_read_receipt = self.delegate.get_authorization_receipt(
            result.authorization_receipt_ref
        )
        self.revalidate()
        if sha(self.current_read().model_dump(mode="json")) != sha(
            expected.model_dump(mode="json")
        ):
            raise ValueError("archive byte-read authority changed during transport")
        return result

    def get_authorization_receipt(self, ref):
        return self.delegate.get_authorization_receipt(ref)

    def _authorization_gate(self, **kwargs):
        return self.delegate._authorization_gate(**kwargs)


class _CurrentLocalStore:
    """Guard the existing local adapter immediately after the durable intent."""

    def __init__(self, delegate, revalidate, current, maximum, used, state, records):
        self.delegate, self.revalidate, self.current = delegate, revalidate, current
        self.maximum, self.used, self.state = maximum, used, state
        self.records, self.sequence = records, 0

    def __getattr__(self, name):
        return getattr(self.delegate, name)

    def write(self, request):
        self.revalidate()
        ticket, budget = self.current()
        if sha(ticket.model_dump(mode="json")) != sha(
            request.authorization_ticket.model_dump(mode="json")
        ) or self.used + len(request.content) > min(budget, self.maximum):
            raise ValueError("archive current authority or total payload budget denied")
        self.used += len(request.content)
        self.sequence += 1
        self.state["object_write_attempted"] = True
        result = self.delegate.write(request)
        try:
            self.revalidate()
            if sha(self.current()[0].model_dump(mode="json")) != sha(
                ticket.model_dump(mode="json")
            ):
                raise ValueError("archive authority changed during object write")
        except Exception:
            # Preserve the observed reply before reporting uncertain progress.
            # This record does not promote a pending write to a confirmed one.
            with suppress(OSError, ValueError):
                self.records.save(
                    f"observed-write-response-{self.sequence}.json", result.model_dump(mode="json")
                )
            raise
        return result


def _scoped_store(profile, evidence, **kwargs):
    store = _ScopedStore(profile, [evidence], **kwargs)
    store.contract_version = store.delegate.contract_version
    return store


def _load(payload, mode, state):
    runtime = FixedStateRuntime.model_validate_json(json.dumps(payload["runtime"]))
    if (
        sha(payload["runtime"]) != payload["expected_runtime_sha256"]
        or sha(runtime.model_dump(mode="json")) != payload["expected_runtime_sha256"]
    ):
        raise ValueError("pinned archive runtime configuration mismatch")
    source = _load_source(payload, runtime, mode, state)
    with auth.project_authorization_scope(payload["project_root"], read_only=True):
        evidence = auth.configured_authorization_context(
            runtime.authorization_context, create_directories=False
        )["evidence_root"]
    return runtime, source, evidence


def _checkpoint(payload, evidence, pinned):
    path = _path([evidence], pinned["path"])
    value = _json(_read(path, MAX_RECORD_BYTES, pinned["sha256"]))
    if (
        set(value) != {"schema_version", "source_sha256", "checkpoint"}
        or value["schema_version"] != CHECKPOINT_VERSION
        or value["source_sha256"] != _source_key(payload)
    ):
        raise ValueError("archive checkpoint source binding mismatch")
    checkpoint = SshSlurmArtifactArchiveCheckpoint.model_validate_json(
        json.dumps(value["checkpoint"])
    )
    if checkpoint.request.filename != payload["filename"]:
        raise ValueError("archive checkpoint filename mismatch")
    _destination(checkpoint.request.destination.model_dump(mode="json"), evidence)
    if checkpoint.descriptor_destination is not None:
        _destination(checkpoint.descriptor_destination.model_dump(mode="json"), evidence)
    return checkpoint


def _summary(readback):
    return {
        "complete": readback.complete,
        "pending_write": readback.checkpoint.pending_write,
        "original_artifact": readback.original_artifact.model_dump(mode="json"),
        "archived_artifact": readback.archived_artifact.model_dump(mode="json"),
        "collection_result_sha256": sha(
            readback.checkpoint.source.collection_result.model_dump(mode="json")
        ),
    }


def _operation(arguments, *, inspect=False):
    mode = active_execution_mode() or configured_execution_mode()
    state = {
        "runtime_store_open_attempted": False,
        "internal_ticket_issue_attempted": False,
        "artifact_read_attempted": False,
        "object_write_attempted": False,
        "operation_directory_claimed": False,
    }
    records = runner = checkpoint = latest = None

    def result(**values):
        return {
            "schema_version": "chem.compute.ml.state-artifact-archive-operation.v1",
            "status": "BLOCK",
            "execution_mode": mode.value,
            **state,
            "side_effects_executed": None if any(state.values()) else False,
            "queue_mutation_performed": False,
            "runner_submission_permitted": False,
            "local_files_materialized": False,
            "training_executed": False,
            "qualification_ceiling": "engineering_validation_only",
            "records": records.saved if records else [],
            "record_attempts": records.attempts if records else [],
            "checkpoint": latest,
            **values,
        }

    if mode not in {ExecutionMode.ASSIST, ExecutionMode.REPRODUCIBLE}:
        return result(blockers=["state_artifact_archive_daily_mode_required"])
    try:
        payload = json.loads(json.dumps(arguments, allow_nan=False))
        if (
            not Draft202012Validator(_schema(inspect=inspect)).is_valid(payload)
            or type(payload["max_bytes"]) is not int
            or (not inspect and type(payload["max_total_archive_bytes"]) is not int)
        ):
            raise ValueError("state artifact archive schema invalid")
        runtime, source, evidence = _load(payload, mode, state)
        runner = _OriginalRunner(source, state)
        checkpoint = None
        if inspect or payload.get("resume_from"):
            pinned = (
                {"path": payload["checkpoint_path"], "sha256": payload["checkpoint_sha256"]}
                if inspect
                else payload["resume_from"]
            )
            checkpoint = _checkpoint(payload, evidence, pinned)
            latest = pinned
            if not inspect:
                requested_destination, _ = _destination(payload["destination"], evidence)
                requested_destination = requested_destination.model_copy(
                    update={
                        "authorization_command": _archive_command(payload, requested_destination)
                    },
                    deep=True,
                )
                requested = SshSlurmArtifactArchiveRequest(
                    collection_request=source[7],
                    filename=payload["filename"],
                    max_bytes=payload["max_bytes"],
                    destination=requested_destination,
                )
                if _request_binding(requested) != _request_binding(checkpoint.request):
                    raise ValueError("archive resume destination or source binding mismatch")
            if (
                checkpoint.source.collection_result.artifact_bundle.artifacts[
                    checkpoint.source.collection_request.collection_package.expected_required_files.index(
                        payload["filename"]
                    )
                ].byte_size
                > payload["max_bytes"]
            ):
                raise ValueError("archive checkpoint exceeds current read budget")
            store = _scoped_store(checkpoint.request.destination.profile, evidence)
            recovered = read_ssh_slurm_artifact_archive(
                checkpoint, runner=runner, artifact_store=store, collection_request=source[7]
            )
            if inspect or checkpoint.complete:
                source[9]()
                return result(
                    status="ok",
                    blockers=[],
                    side_effects_executed=False,
                    checkpoint=pinned,
                    **_summary(recovered),
                )
            if checkpoint.pending_write is not None:
                raise ValueError("archive has an unknown write; explicit reconciliation required")

        # New writes need the environment's explicit evidence base and the same
        # project-scoped resolution used by the original accepted runtime.
        configured = _evidence(os.environ.get("CHEM_COMPUTE_EVIDENCE_ROOT"))
        with auth.project_authorization_scope(payload["project_root"], read_only=True):
            current_root = auth.configured_authorization_context(
                {**runtime.authorization_context, "evidence_root": str(configured)},
                create_directories=False,
            )["evidence_root"]
        if current_root != evidence:
            raise ValueError("archive environment evidence root differs from accepted runtime")
        destination, store_root = _destination(payload["destination"], evidence)
        operation = _path([evidence], payload["operation_dir"])
        if (
            operation == evidence
            or operation.exists()
            or not operation.parent.is_dir()
            or operation.is_relative_to(store_root)
            or store_root.is_relative_to(operation)
        ):
            raise ValueError("archive requires a fresh separate operation directory")
        command = _archive_command(payload, destination)
        context = {
            **runtime.authorization_context,
            "project_lease_path": payload["archive_project_lease_path"],
        }
        source[9]()
        with auth.project_authorization_scope(payload["project_root"]):
            state["internal_ticket_issue_attempted"] = True
            issued = auth.issue_project_operation_ticket(
                context,
                action="object_store.write",
                engine="vasp",
                operation="archive",
                target="local",
                remote_paths=[],
                expected_artifacts=[payload["filename"], payload["filename"] + ".archive.json"],
                command_candidates=[command],
            )
        if issued.get("status") != "authorized" or not issued.get("ticket_path"):
            raise ValueError("current local archive project authority denied")

        def current():
            return _archive_authority(
                runtime.authorization_context,
                issued["ticket_path"],
                destination=destination,
                filename=payload["filename"],
                command=command,
            )

        ticket, budget = current()
        if source[8].byte_size > min(budget, payload["max_total_archive_bytes"]):
            raise ValueError("original bytes exceed archive payload budget")
        collection = source[7]
        if checkpoint is None:
            _, byte_path = _issue_byte_ticket(payload, runtime, source, state)
            resolver = ProjectLeaseFixedStateLifecycleAuthorizationResolver(
                task_specs=(source[2],),
                configurations={source[2].task_id: source[3]},
                accepted_context_reader=source[5],
                authorization_context=runtime.authorization_context,
                ticket_paths={"run.collect": byte_path},
            )

            def current_read():
                return resolver.for_artifact_bytes(
                    source[4], filename=payload["filename"], artifact=source[8]
                )

            collection = collection.model_copy(update={"authorization": current_read()}, deep=True)
            runner = _OriginalRunner(source, state, current_read)
        destination = destination.model_copy(
            update={"authorization_ticket": ticket, "authorization_command": command}, deep=True
        )
        request = SshSlurmArtifactArchiveRequest(
            collection_request=collection,
            filename=payload["filename"],
            max_bytes=payload["max_bytes"],
            destination=destination,
        )
        records = _Records(operation, [evidence], _source_key(payload))
        store = _scoped_store(
            destination.profile, evidence, records=records, completed=1 if checkpoint else 0
        )
        store.delegate = _CurrentLocalStore(
            store.delegate,
            source[9],
            current,
            payload["max_total_archive_bytes"],
            source[8].byte_size if checkpoint else 0,
            state,
            records,
        )
        source[9]()
        current()
        operation.mkdir(exist_ok=False)
        state["operation_directory_claimed"] = True
        records.save(
            "started.json",
            {
                "schema_version": "chem.compute.ml.state-artifact-archive-attempt.v1",
                "source_sha256": _source_key(payload),
                "request": payload,
            },
        )
        sequence = 0

        def save(value):
            nonlocal latest, sequence
            sequence += 1
            latest = records.save(
                f"archive-checkpoint-{sequence}.json",
                {
                    "schema_version": CHECKPOINT_VERSION,
                    "source_sha256": _source_key(payload),
                    "checkpoint": value.model_dump(mode="json"),
                },
            )

        completed = archive_ssh_slurm_artifact(
            request, runner=runner, artifact_store=store, on_checkpoint=save, resume_from=checkpoint
        )
        readback = read_ssh_slurm_artifact_archive(
            completed, runner=runner, artifact_store=store, collection_request=collection
        )
        source[9]()
        current()
        return result(
            status="ok",
            blockers=[],
            side_effects_executed=True,
            checkpoint=latest,
            archive_ticket_path=issued["ticket_path"],
            total_archive_payload_bytes=store.delegate.used,
            **_summary(readback),
        )
    except Exception as error:
        progress = {"exception_type": type(error).__name__}
        if runner is not None and runner.last_read_receipt is not None:
            progress["read_authorization_receipt"] = runner.last_read_receipt.model_dump(
                mode="json"
            )
        if checkpoint is not None:
            progress.update(
                pending_write=checkpoint.pending_write,
                confirmed_raw=checkpoint.raw_write_receipt is not None,
            )
        if isinstance(error, SshSlurmArtifactArchiveError):
            progress.update(
                stage=error.stage,
                pending_write=error.checkpoint.pending_write,
                confirmed_raw=error.checkpoint.raw_write_receipt is not None,
            )
            if error.admission_receipt is not None:
                progress["write_admission_receipt"] = error.admission_receipt.model_dump(
                    mode="json"
                )
            if error.last_write_receipt is not None:
                progress["observed_write_receipt"] = error.last_write_receipt.model_dump(
                    mode="json"
                )
        if records is not None and state["operation_directory_claimed"]:
            with suppress(OSError, ValueError):
                records.save(
                    "failure.json",
                    {
                        "schema_version": "chem.compute.ml.state-artifact-archive-failure.v1",
                        **progress,
                        "record_attempts": list(records.attempts),
                    },
                )
        # Exceptions from the transport or local writer can contain unverified
        # payloads. Expose types/progress and pinned records, never raw messages.
        return result(blockers=["state_artifact_archive_failed"], **progress)


def ml_train_archive_vasp_state_artifact(arguments):
    return _operation(arguments)


def ml_train_inspect_vasp_state_archive(arguments):
    return _operation(arguments, inspect=True)
