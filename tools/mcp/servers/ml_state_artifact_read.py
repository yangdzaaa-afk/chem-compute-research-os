"""Read one original completed-state file with current project authority.

This source tool composes the original project issuer and runner. It does not
accept executable configuration, new manifests or replacement artifact receipts.
"""

from __future__ import annotations

import base64
import json
from hashlib import sha256
from pathlib import PurePosixPath

from chem_compute_campaign._runner_adapter_state import RunnerAdapterJournal
from chem_compute_core._runner_dispatch_state import RunnerDispatchJournal
from chem_compute_core.contracts import DomainRef, RunnerArtifactCollectionRequest
from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    configured_execution_mode,
)
from chem_compute_ops.remote_artifact_bytes import artifact_bytes_command
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore
from chem_compute_ops.ssh_slurm_runner import SshSlurmArtifactReadError
from chem_mcp_shared import ToolSpec
from jsonschema import Draft202012Validator

from chem_compute_core import QueueTaskRecord
from servers import authorization as auth
from servers import ml_state_reconciliation as runtime_tools
from servers.ml_state_dispatch import _COLLECT_FILES, _restore_fixed_vasp_state_sources
from servers.ml_state_inspection import _schema as inspection_schema
from servers.ml_state_inspection import ml_train_inspect_vasp_states
from servers.ml_state_lifecycle import (
    ProjectLeaseFixedStateLifecycleAuthorizationResolver,
    _accepted_source,
)

MAX_RESPONSE_BYTES = 8 * 1024 * 1024


def _schema():
    schema = inspection_schema()
    runtime = runtime_tools.FixedStateRuntime.model_json_schema()
    schema["$defs"].update(runtime.pop("$defs"))
    schema["properties"].update(
        runtime=runtime,
        expected_runtime_sha256={"type": "string", "pattern": "^[0-9a-f]{64}$"},
        expected_collection_sha256={"type": "string", "pattern": "^[0-9a-f]{64}$"},
        task_id={"type": "string", "minLength": 1},
        filename={"type": "string", "enum": list(_COLLECT_FILES)},
        max_bytes={"type": "integer", "minimum": 0, "maximum": MAX_RESPONSE_BYTES},
        project_lease_path={"type": "string", "minLength": 1},
    )
    schema["required"].extend(
        [
            "runtime",
            "expected_runtime_sha256",
            "expected_collection_sha256",
            "task_id",
            "filename",
            "max_bytes",
            "project_lease_path",
        ]
    )
    return schema


def tools():
    return [
        ToolSpec(
            name="ml_train_read_vasp_state_artifact",
            description=(
                "Read one original file from an already completed fixed VASP queue state. "
                "Supply the pinned state inspection fields, runtime (without ticket_paths), "
                "expected_runtime_sha256, expected_collection_sha256 from reconciliation, "
                "task_id, original filename, explicit max_bytes (0..8 MiB) and current "
                "project_lease_path. Revalidate original ranking/inputs, completed queue, "
                "accepted adapter/dispatcher/run and first saved collection. Reuse current "
                "project collect scope to issue/reuse an exact single-file internal ticket "
                "automatically, then use the original bounded byte reader. Manifest authority "
                "does not grant bytes. Return base64, original artifact/collection identity "
                "and actual authorization receipt. No queue update, new manifest, submit, "
                "poll, training, local materialization or archival. The application transport "
                "profile chooses executables; request data cannot. May write a current internal "
                "ticket to the existing external evidence root; failed reads may already have "
                "used transport and never retry automatically. Daily assist/reproducible only. "
                "Logical payload budget is not hard memory isolation or scientific qualification."
            ),
            input_schema=_schema(),
            handler=ml_train_read_vasp_state_artifact,
            annotations={
                "readOnlyHint": False,
                "destructiveHint": False,
                "idempotentHint": False,
                "openWorldHint": True,
            },
        )
    ]


def _load_source(payload, runtime, mode, state):
    project = auth.resolve_project_root(payload["project_root"])
    config = runtime.configuration
    if (
        config.execution_mode != mode.value
        or auth.resolve_project_root(config.project_root) != project
        or runtime.authorization_context.get("project_root") != str(project)
        or "evidence_root" not in runtime.authorization_context
        or set(runtime.authorization_context) - set(auth.authorization_context_schema())
    ):
        raise ValueError("explicit current project, mode or runtime context mismatch")
    profile = runtime_tools._transport_profile()
    binding = config.remote_execution_binding
    if (
        profile.profile_id != binding.runner_profile_ref
        or profile.ssh_target != binding.transport_target
        or not PurePosixPath(binding.remote_workdir).is_relative_to(profile.remote_root)
    ):
        raise ValueError("current application profile differs from accepted configuration")
    with auth.project_authorization_scope(str(project), read_only=True):
        evidence = auth.configured_authorization_context(
            runtime.authorization_context, create_directories=False
        )["evidence_root"]
        paths = [
            runtime_tools._state_path(evidence, getattr(runtime, n + "_database_path"))
            for n in ("runner", "adapter", "dispatcher")
        ]

    def check_paths():
        for name, path in zip(("runner", "adapter", "dispatcher"), paths, strict=True):
            if (
                runtime_tools._state_path(evidence, getattr(runtime, name + "_database_path"))
                != path
            ):
                raise ValueError("runtime database scope changed")

    inspection = {k: payload[k] for k in inspection_schema()["properties"]}

    def observe():
        check_paths()
        result = ml_train_inspect_vasp_states(inspection)
        if result["status"] != "ok":
            raise ValueError(
                "original state sources or queue inspection failed: " + str(result.get("blockers"))
            )
        _restore_fixed_vasp_state_sources(config, payload["task_id"], mode)
        record = next(
            (
                QueueTaskRecord.model_validate(o["record"])
                for o in result["task_observations"]
                if o["record"]["spec"]["task_id"] == payload["task_id"]
            ),
            None,
        )
        if (
            record is None
            or record.state.value != "completed"
            or record.run_id is None
            or record.dispatch_claim_id is not None
            or record.spec.engine_family != "vasp"
            or record.spec.runner_profile_ref != profile.profile_id
        ):
            raise ValueError("byte read requires an original completed fixed VASP state")
        return record

    selected = observe()
    before = sha(selected.model_dump(mode="json"))
    for path in paths:
        runtime_tools._require_current_store(path)
    # Original store constructors may initialize schema. Only current complete
    # stores are admitted above; report the attempted local work even on failure.
    state["runtime_store_open_attempted"] = True
    runner_store, adapter_store, dispatch_store = [
        SqliteDurableStateStore(database_path=p) for p in paths
    ]
    journal = RunnerAdapterJournal(
        state_store=adapter_store,
        state_namespace=runtime.adapter_state_namespace,
        engine_family="vasp",
        supported_profiles=(profile.profile_id,),
        max_concurrent=runtime.max_concurrent,
    )
    spec = selected.spec

    def read(handle):
        check_paths()
        entry = journal.read()[1].entries.get(handle.task_id)
        if entry is None:
            raise ValueError("original accepted adapter source missing")
        return entry

    entry = journal.read()[1].entries.get(spec.task_id)
    if entry is None or entry.result is None or entry.result.run_handle is None:
        raise ValueError("original accepted adapter source missing")
    handle = entry.result.run_handle
    if handle.run_id != selected.run_id:
        raise ValueError("completed queue run differs from original accepted handle")
    entry = _accepted_source(
        handle, spec=spec, config=config, reader=read, project_root=str(project)
    )
    route = RunnerDispatchJournal(
        store=dispatch_store,
        namespace=runtime.dispatcher_state_namespace,
        target_environment="cluster:" + profile.ssh_target,
    ).route(handle.run_id)
    if sha(route.request.model_dump(mode="json", exclude={"requested_at"})) != sha(
        entry.dispatch_request.model_dump(mode="json", exclude={"requested_at"})
    ):
        raise ValueError("original dispatcher and adapter sources differ")
    bottom = runtime_tools._runner(profile, runner_store, runtime.runner_state_namespace)
    bottom._require_record(handle)
    collection_request = RunnerArtifactCollectionRequest(
        request_id=f"collect_req.{handle.run_id}",
        run_handle=handle,
        authorization=entry.request.authorization,
        collection_package=entry.collection_package.model_copy(
            update={"execution_attempt_ref": DomainRef(ref_id=handle.run_id, ref_type="run")},
            deep=True,
        ),
    )
    collection = bottom.read_artifact_collection(collection_request)
    if (
        collection is None
        or sha(collection.model_dump(mode="json")) != payload["expected_collection_sha256"]
        or not {a.artifact_id for a in collection.artifact_bundle.artifacts}.issubset(
            selected.produced_evidence_refs
        )
    ):
        raise ValueError(
            "pinned original collection is missing or differs from completed task evidence"
        )
    filename = payload["filename"]
    names = collection_request.collection_package.expected_required_files
    artifact = collection.artifact_bundle.artifacts[names.index(filename)].model_copy(deep=True)
    if artifact.byte_size > payload["max_bytes"]:
        raise ValueError("original artifact exceeds caller response byte budget")
    entry_hash = sha(entry.model_dump(mode="json"))
    route_hash = sha(route.model_dump(mode="json"))

    def revalidate():
        if sha(observe().model_dump(mode="json")) != before:
            raise ValueError("original completed queue record changed")
        current = _accepted_source(
            handle, spec=spec, config=config, reader=read, project_root=str(project)
        )
        current_route = RunnerDispatchJournal(
            store=dispatch_store,
            namespace=runtime.dispatcher_state_namespace,
            target_environment="cluster:" + profile.ssh_target,
        ).route(handle.run_id)
        if (
            sha(current.model_dump(mode="json")) != entry_hash
            or sha(current_route.model_dump(mode="json")) != route_hash
        ):
            raise ValueError("original accepted runtime changed")
        saved = bottom.read_artifact_collection(collection_request)
        if (
            saved is None
            or sha(saved.model_dump(mode="json")) != payload["expected_collection_sha256"]
        ):
            raise ValueError("original collection changed")
        bottom._require_record(handle)

    return (
        project,
        binding,
        spec,
        config,
        handle,
        read,
        bottom,
        collection_request,
        artifact,
        revalidate,
    )


def _issue_byte_ticket(payload, runtime, source, state):
    project, binding, _spec, _config, _handle, _read, _bottom, _collection, artifact, revalidate = (
        source
    )
    command = " ".join(
        artifact_bytes_command(
            payload["filename"], expected_sha256=artifact.sha256, byte_size=artifact.byte_size
        )
    )
    context = {
        **runtime.authorization_context,
        "project_lease_path": payload["project_lease_path"],
    }
    revalidate()
    with auth.project_authorization_scope(str(project)):
        state["internal_ticket_issue_attempted"] = True
        issued = auth.issue_project_operation_ticket(
            context,
            action="run.collect",
            engine="vasp",
            operation="collect",
            target=binding.transport_target,
            remote_paths=[binding.remote_workdir],
            expected_artifacts=[payload["filename"]],
            command_candidates=[command],
        )
    if issued.get("status") != "authorized" or not issued.get("ticket_path"):
        raise ValueError("current project collect authority denied: " + str(issued.get("blockers")))
    return command, issued["ticket_path"]


def ml_train_read_vasp_state_artifact(arguments):
    mode = active_execution_mode() or configured_execution_mode()
    state = {
        "runtime_store_open_attempted": False,
        "internal_ticket_issue_attempted": False,
        "artifact_read_attempted": False,
    }
    receipt, ticket_path = None, None

    def result(**values):
        return {
            "schema_version": "chem.compute.ml.state-artifact-bytes.v1",
            "status": "BLOCK",
            "execution_mode": mode.value,
            **state,
            "side_effects_executed": None if any(state.values()) else False,
            "queue_mutation_performed": False,
            "runner_submission_permitted": False,
            "local_files_materialized": False,
            "artifacts_archived": False,
            "training_executed": False,
            "scientific_qualification_verified": False,
            "qualification_ceiling": "engineering_validation",
            "authorization_ticket_path": ticket_path,
            "authorization_receipt": receipt.model_dump(mode="json")
            if receipt is not None
            else None,
            **values,
        }

    if mode not in {ExecutionMode.ASSIST, ExecutionMode.REPRODUCIBLE}:
        return result(blockers=["state_artifact_byte_read_daily_mode_required"])
    try:
        payload = json.loads(json.dumps(arguments, allow_nan=False))
        if not Draft202012Validator(_schema()).is_valid(payload):
            raise ValueError("state artifact byte-read schema invalid")
        runtime = runtime_tools.FixedStateRuntime.model_validate_json(
            json.dumps(payload["runtime"])
        )
        if (
            sha(payload["runtime"]) != payload["expected_runtime_sha256"]
            or sha(runtime.model_dump(mode="json")) != payload["expected_runtime_sha256"]
        ):
            raise ValueError("pinned runtime configuration hash mismatch")
        source = _load_source(payload, runtime, mode, state)
        _project, _binding, spec, config, handle, read, bottom, collection, artifact, revalidate = (
            source
        )
        command, ticket_path = _issue_byte_ticket(payload, runtime, source, state)
        resolver = ProjectLeaseFixedStateLifecycleAuthorizationResolver(
            task_specs=(spec,),
            configurations={spec.task_id: config},
            accepted_context_reader=read,
            authorization_context=runtime.authorization_context,
            ticket_paths={"run.collect": ticket_path},
        )
        current = resolver.for_artifact_bytes(
            handle, filename=payload["filename"], artifact=artifact
        )
        revalidate()
        current_request = collection.model_copy(update={"authorization": current}, deep=True)
        state["artifact_read_attempted"] = True
        try:
            output = bottom.read_artifact_bytes(
                current_request, filename=payload["filename"], max_bytes=payload["max_bytes"]
            )
        except SshSlurmArtifactReadError as error:
            receipt = bottom.get_authorization_receipt(error.authorization_receipt_ref)
            raise
        receipt = bottom.get_authorization_receipt(output.authorization_receipt_ref)
        if (
            type(output.content) is not bytes
            or len(output.content) != artifact.byte_size
            or sha256(output.content).hexdigest() != artifact.sha256
            or sha(output.artifact.model_dump(mode="json")) != sha(artifact.model_dump(mode="json"))
            or output.collection_result_sha256 != payload["expected_collection_sha256"]
            or receipt.gate_status.value != "pass"
            or receipt.action != "run.collect"
            or receipt.command != command
            or receipt.runner_profile_ref != handle.runner_profile_id
            or receipt.authorization_ticket_ref != current.authorization_ticket_ref
        ):
            raise ValueError("original byte-read output or actual authority receipt mismatch")
        revalidate()
        again = resolver.for_artifact_bytes(handle, filename=payload["filename"], artifact=artifact)
        if sha(again.model_dump(mode="json")) != sha(current.model_dump(mode="json")):
            raise ValueError("current project byte-read authority changed during transport")
        return result(
            status="ok",
            blockers=[],
            side_effects_executed=True,
            content_base64=base64.b64encode(output.content).decode("ascii"),
            original_artifact=output.artifact.model_dump(mode="json"),
            collection_result_sha256=output.collection_result_sha256,
            replay_request=payload,
            limitations=[
                "Memory bytes only; independent archive/materialization authority is required.",
                "Sources and authorization are not one transaction; repeat reads need current authority.",
                "Logical response limit does not enforce a hard memory cap or scientific qualification.",
            ],
        )
    except SshSlurmArtifactReadError:
        # The runner's exception can include unverified remote stdout/stderr.
        # Keep the actual decision receipt without releasing that payload.
        return result(blockers=["state_artifact_byte_transport_refused_or_failed"])
    except (OSError, KeyError, ValueError, TypeError, OverflowError, RuntimeError) as error:
        return result(
            blockers=["state_artifact_byte_read_failed:" + type(error).__name__ + ":" + str(error)]
        )
