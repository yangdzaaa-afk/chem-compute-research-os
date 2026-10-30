"""Repair one saved accepted claim locally; never discover or submit a job.

Independent current observe authority permits this exact local continuation of
accepted history. Its projection grants no remote action or command. Original
resource hints describe the saved task only, not a renewed compute allocation.
"""

from __future__ import annotations

import json
from contextlib import suppress
from pathlib import PurePosixPath

from chem_compute_campaign._runner_adapter_state import RunnerAdapterJournal
from chem_compute_campaign.ssh_slurm_runner_adapter import SshSlurmEngineRunnerAdapter
from chem_compute_core._runner_dispatch_state import RunnerDispatchJournal
from chem_compute_core.authorization import AuthorizationTicketModel
from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    configured_execution_mode,
)
from chem_compute_core.queue_operation_authority import QueueTaskAuthorizationBinding
from chem_compute_core.runner_dispatcher import RunnerDispatchReceipt
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore
from chem_mcp_shared import ToolSpec
from jsonschema import Draft202012Validator
from pydantic import Field

from chem_compute_campaign import CampaignQueueOrchestrator
from chem_compute_core import (
    InMemoryRunnerDispatcher,
    QueueTaskRecord,
    QueueTaskState,
    SqliteQueueConsumer,
)
from servers import authorization as auth
from servers.ml_queue_admission import _queue_path
from servers.ml_state_dispatch import _restore_fixed_vasp_state_sources
from servers.ml_state_inspection import _schema as inspection_schema
from servers.ml_state_inspection import ml_train_inspect_vasp_states
from servers.ml_state_lifecycle import ProjectLeaseFixedStateLifecycleAuthorizationResolver
from servers.ml_state_reconciliation import (
    FixedStateRuntime,
    _require_current_store,
    _runner,
    _state_path,
    _transport_profile,
)


class FixedStateRecoveryRuntime(FixedStateRuntime):
    observe_ticket_path: str = Field(min_length=1)


def _schema():
    schema = inspection_schema()
    runtime = FixedStateRecoveryRuntime.model_json_schema()
    schema["$defs"].update(runtime.pop("$defs"))
    schema["properties"].update(
        runtime=runtime,
        expected_runtime_sha256={"type": "string", "pattern": "^[0-9a-f]{64}$"},
        task_id={"type": "string", "minLength": 1},
    )
    schema["required"].extend(["runtime", "expected_runtime_sha256", "task_id"])
    return schema


def tools():
    return [
        ToolSpec(
            name="ml_train_recover_vasp_state",
            description=(
                "Locally reconnect one unresolved original fixed VASP dispatch claim to an already "
                "saved acceptance. Supply pinned inspection/admission fields, task_id, explicit "
                "runtime with observe_ticket_path and expected_runtime_sha256. Restore existing "
                "external runner/adapter/dispatcher databases and original namespaces/capacity; "
                "verify complete accepted lower/adapter context, original dispatcher intent, claim "
                "and unchanged sources. Independent current project run.observe authority permits "
                "only this local route/queue repair; old submit permission need not be renewed. "
                "No run.submit, remote command or new resource allocation is granted. Reuse original "
                "campaign recovery; never release or retry unknown claims, invent acceptance, "
                "initialize missing stores or query a remote job. Already bound replay only validates "
                "saved context and current permission. Returns the existing reconcile tool hint for "
                "separate authorized observation/collection. No remote operation, staging/download, "
                "training or scientific approval. Sources, authority and local stores are not one "
                "transaction; failed calls may leave repaired routes or queue progress. Daily modes only."
            ),
            input_schema=_schema(),
            handler=ml_train_recover_vasp_state,
            annotations={
                "readOnlyHint": False,
                "destructiveHint": False,
                "idempotentHint": False,
                "openWorldHint": False,
            },
        )
    ]


def _local_recovery_binding(spec, handle, resolver):
    """An application-only projection for exact saved-history repair, not submit."""
    current = resolver(handle.model_copy(deep=True), "run.observe")
    return QueueTaskAuthorizationBinding(
        task_specs=(spec,),
        ticket=AuthorizationTicketModel(
            authorization_ticket_id=current.authorization_id,
            approval_decision_ref=current.approval_decision_ref,
            side_effect_level="P2",
            allowed_actions=["queue.dispatch", "runner.dispatch"],
            runner_profile_refs=[handle.runner_profile_id],
            allowed_commands=[],
            # This existing core gate matches immutable original task hints.
            # No engine operation or command is granted by this local projection.
            resource_limits=dict(spec.resource_hints),
            target_environment=current.target_environment,
            stop_conditions=current.stop_conditions,
            expires_at=current.expires_at,
        ),
    )


def _no_remote(*_args, **_kwargs):
    raise ValueError("local accepted-claim recovery cannot perform runner lifecycle operations")


def ml_train_recover_vasp_state(arguments):
    mode = active_execution_mode() or configured_execution_mode()
    opened, attempted = False, False
    queue, before, after = None, None, None
    dispatch_journal, route_before, route_after = None, None, None

    def result(**values):
        return {
            "schema_version": "chem.compute.ml.state-recovery.v1",
            "status": "BLOCK",
            "execution_mode": mode.value,
            "side_effect_level": "P2_local_record_repair",
            "side_effects_executed": None if opened else False,
            "runtime_store_open_attempted": opened,
            "recovery_attempted": attempted,
            "queue_mutation_performed": after != before
            if after is not None
            else None
            if opened
            else False,
            "dispatch_route_mutation_performed": route_after != route_before
            if route_after is not None
            else None
            if opened
            else False,
            "runner_submission_permitted": False,
            "remote_operation_executed": False,
            "training_executed": False,
            "files_downloaded": False,
            "scientific_qualification_verified": False,
            "qualification_ceiling": "engineering_validation",
            **values,
        }

    if mode not in {ExecutionMode.ASSIST, ExecutionMode.REPRODUCIBLE}:
        return result(blockers=["ml_state_recovery_daily_mode_required"])
    try:
        payload = json.loads(json.dumps(arguments, allow_nan=False))
        if not Draft202012Validator(_schema()).is_valid(payload):
            raise ValueError("state recovery request schema invalid")
        runtime = FixedStateRecoveryRuntime.model_validate_json(json.dumps(payload["runtime"]))
        if (
            sha(payload["runtime"]) != payload["expected_runtime_sha256"]
            or sha(runtime.model_dump(mode="json")) != payload["expected_runtime_sha256"]
        ):
            raise ValueError("pinned runtime configuration hash mismatch")
        project = auth.resolve_project_root(payload["project_root"])
        config = runtime.configuration
        if (
            config.execution_mode != mode.value
            or auth.resolve_project_root(config.project_root) != project
            or runtime.authorization_context.get("project_root") != str(project)
        ):
            raise ValueError("explicit current project or daily mode mismatch")
        inspection = {k: payload[k] for k in inspection_schema()["properties"]}

        def revalidate():
            observed = ml_train_inspect_vasp_states(inspection)
            if observed["status"] != "ok":
                raise ValueError(
                    "original fixed-state inspection failed: " + str(observed.get("blockers"))
                )
            _restore_fixed_vasp_state_sources(config, payload["task_id"], mode)
            return observed

        observed = revalidate()
        selected = next(
            QueueTaskRecord.model_validate(o["record"])
            for o in observed["task_observations"]
            if o["record"]["spec"]["task_id"] == payload["task_id"]
        )
        spec = selected.spec
        before = selected.model_dump(mode="json")
        if not (selected.run_id and selected.dispatch_claim_id is None) and not (
            selected.state == QueueTaskState.READY
            and selected.run_id is None
            and selected.dispatch_claim_id
        ):
            raise ValueError("original unresolved claim or already accepted queue run required")
        profile = _transport_profile()
        binding = config.remote_execution_binding
        if (
            spec.engine_family != "vasp"
            or profile.profile_id != spec.runner_profile_ref
            or profile.profile_id != binding.runner_profile_ref
            or profile.ssh_target != binding.transport_target
            or not PurePosixPath(binding.remote_workdir).is_relative_to(profile.remote_root)
        ):
            raise ValueError("current application profile differs from accepted configuration")
        with auth.project_authorization_scope(str(project), read_only=True):
            evidence = auth.configured_authorization_context(
                runtime.authorization_context, create_directories=False
            )["evidence_root"]
            auth.read_current_project_operation_ticket(
                runtime.authorization_context, runtime.observe_ticket_path
            )

        def check_paths():
            return [
                _state_path(evidence, getattr(runtime, n + "_database_path"))
                for n in ("runner", "adapter", "dispatcher")
            ]

        paths = check_paths()
        for path in paths:
            _require_current_store(path)
        revalidate()
        check_paths()
        opened = True
        runner_store, adapter_store, dispatch_store = [
            SqliteDurableStateStore(database_path=p) for p in paths
        ]
        bottom = _runner(profile, runner_store, runtime.runner_state_namespace)
        journal = RunnerAdapterJournal(
            state_store=adapter_store,
            state_namespace=runtime.adapter_state_namespace,
            engine_family="vasp",
            supported_profiles=(profile.profile_id,),
            max_concurrent=runtime.max_concurrent,
        )

        def read(handle):
            check_paths()
            check_intent()
            entry = journal.read()[1].entries.get(spec.task_id)
            if entry is None or entry.result is None or entry.result.run_handle is None:
                raise ValueError(
                    "saved adapter acceptance unavailable; claim must remain unresolved"
                )
            stored = bottom._read_submission(handle.run_id)
            if (
                stored is None
                or stored[1].result is None
                or sha(stored[1].request.model_dump(mode="json"))
                != sha(entry.request.model_dump(mode="json"))
                or sha(stored[1].result.model_dump(mode="json"))
                != sha(entry.result.model_dump(mode="json"))
            ):
                raise ValueError("lower and adapter accepted contexts differ")
            return entry

        entry = journal.read()[1].entries.get(spec.task_id)
        if entry is None or entry.result is None or entry.result.run_handle is None:
            raise ValueError("saved adapter acceptance unavailable; claim must remain unresolved")
        handle = entry.result.run_handle
        if entry.dispatch_request is None:
            raise ValueError("complete original accepted dispatch required")
        dispatch_journal = RunnerDispatchJournal(
            store=dispatch_store,
            namespace=runtime.dispatcher_state_namespace,
            target_environment="cluster:" + profile.ssh_target,
        )
        route_before = dispatch_journal.read()[1].model_dump(mode="json")

        def check_intent():
            saved = dispatch_journal.existing(entry.dispatch_request)
            if saved is None:
                raise ValueError("original dispatcher intent required; no new intent is created")
            # Python equality conflates bool and numeric values in nested JSON.
            # Preserve the original timestamp exception but require exact types.
            if sha(saved.request.model_dump(mode="json", exclude={"requested_at"})) != sha(
                entry.dispatch_request.model_dump(mode="json", exclude={"requested_at"})
            ):
                raise ValueError("original dispatcher intent JSON identity mismatch")
            if saved.outcome is not None and (
                not isinstance(saved.outcome, RunnerDispatchReceipt)
                or saved.outcome.run_id != handle.run_id
            ):
                raise ValueError("dispatcher acceptance differs from saved lower/adapter run")
            return saved

        resolver = ProjectLeaseFixedStateLifecycleAuthorizationResolver(
            task_specs=(spec,),
            configurations={spec.task_id: config},
            accepted_context_reader=read,
            authorization_context=runtime.authorization_context,
            ticket_paths={"run.observe": runtime.observe_ticket_path},
        )

        def current_authority(ref):
            if sha(ref.model_dump(mode="json")) != sha(
                spec.authorization_ref.model_dump(mode="json")
            ):
                raise ValueError("original queue authorization source required")
            revalidate()
            return _local_recovery_binding(spec, handle, resolver)

        current_authority(spec.authorization_ref)
        intent = check_intent()
        adapter = SshSlurmEngineRunnerAdapter(
            ssh_slurm_runner=bottom,
            engine_family="vasp",
            supported_profiles=(profile.profile_id,),
            max_concurrent=runtime.max_concurrent,
            state_store=adapter_store,
            state_namespace=runtime.adapter_state_namespace,
            lifecycle_authorization_resolver=_no_remote,
        )
        dispatcher = InMemoryRunnerDispatcher(
            skip_authorization=False,
            authorization_ticket_resolver=current_authority,
            target_environment="cluster:" + profile.ssh_target,
            state_store=dispatch_store,
            state_namespace=runtime.dispatcher_state_namespace,
        )
        dispatcher.register_runner("vasp", adapter)
        database = _queue_path(
            project,
            observed["replay_request"]["admission_request"]["plan_request"]["preparation_request"][
                "queue_database_path"
            ],
        )
        queue = SqliteQueueConsumer(
            database_path=database,
            skip_authorization=False,
            authorization_ticket_resolver=current_authority,
            target_environment="cluster:" + profile.ssh_target,
        )
        if selected.run_id is None:
            attempted = True
            adopted = CampaignQueueOrchestrator(
                queue_consumer=queue, runner_dispatcher=dispatcher
            )._recover_dispatch_claim(selected)
            if adopted is None:
                raise ValueError("saved acceptance not recovered; original claim retained")
        else:
            if selected.run_id != handle.run_id or intent.outcome is None:
                raise ValueError("accepted queue run or dispatcher route mismatch")
        after = queue.get_task(spec.task_id).model_dump(mode="json")
        current_authority(spec.authorization_ref)
        route_after = dispatch_journal.read()[1].model_dump(mode="json")
        return result(
            status="ok",
            blockers=[],
            task_record=after,
            next_tool="ml_train_reconcile_vasp_state",
            replay_request=payload,
            expected_runtime_sha256=payload["expected_runtime_sha256"],
            limitations=[
                "Historical acceptance only; no fresh runner observation.",
                "Source, current authority and local stores are not one transaction.",
            ],
        )
    except (
        OSError,
        KeyError,
        ValueError,
        TypeError,
        OverflowError,
        RuntimeError,
        StopIteration,
    ) as exc:
        if queue is not None and before is not None:
            with suppress(OSError, ValueError):
                after = queue.get_task(before["spec"]["task_id"]).model_dump(mode="json")
        if dispatch_journal is not None:
            with suppress(OSError, ValueError):
                route_after = dispatch_journal.read()[1].model_dump(mode="json")
        return result(
            blockers=["ml_state_recovery_failed"],
            exception_type=type(exc).__name__,
            message=str(exc)[:500],
            task_record=after,
        )
