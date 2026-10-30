"""Explicit first submission of one original fixed state using existing ports.

Runtime configuration is an explicit trusted application declaration, including
the staged manifest. This tool neither stages files nor verifies remote staging.
Source, permission, SQLite and scheduler operations are not one transaction.
"""

from __future__ import annotations

import json
from contextlib import suppress
from pathlib import PurePosixPath

from chem_compute_campaign.ssh_slurm_runner_adapter import SshSlurmEngineRunnerAdapter
from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    configured_execution_mode,
)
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
from servers.ml_state_authorization import ProjectLeaseFixedStateAuthorizationResolver
from servers.ml_state_dispatch import (
    PublishedVaspStateMaterializer,
    _restore_fixed_vasp_state_sources,
)
from servers.ml_state_inspection import _schema as inspection_schema
from servers.ml_state_inspection import ml_train_inspect_vasp_states
from servers.ml_state_reconciliation import (
    FixedStateRuntime,
    _require_current_store,
    _runner,
    _state_path,
)
from servers.ml_state_reconciliation import _transport_profile as _application_profile


class FixedStateSubmissionRuntime(FixedStateRuntime):
    ticket_path: str = Field(min_length=1)


def _transport_profile():
    # Freeze the same trusted profile that accepted-state continuation restores.
    # The added fixed program still needs independent current collect authority.
    return _application_profile()


def _schema():
    schema = inspection_schema()
    runtime = FixedStateSubmissionRuntime.model_json_schema()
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
            name="ml_train_submit_vasp_state",
            description=(
                "First-submit exactly one original READY fixed VASP state through the existing "
                "campaign dispatcher, materializer and durable SSH/SLURM runner. Supply task_id, "
                "the pinned inspection/admission fields and explicit runtime plus its SHA-256. "
                "Recheck original group sources, published inputs/script and current project "
                "submit ticket before opening external evidence SQLite stores; new stores need "
                "existing parents, existing stores need current durable schema/history. Original "
                "materialization then checks the full staged declaration and budgets. The current "
                "application profile chooses SSH executable and target, never request JSON. "
                "Runtime/staged manifest must come from trusted application configuration; this "
                "tool does not establish actual remote staging. Existing run returns the "
                "ml_train_reconcile_vasp_state hint without opening runtime stores or submitting. "
                "Existing claims, non-READY tasks and retries are blocked; unknown submission "
                "retains its claim for separate recovery. No retry/recovery, observe/collect, "
                "staging/download, cancellation/logs, training or scientific approval. Failed "
                "calls may have local or remote effects; sources, authority, stores and scheduler "
                "are not one transaction. Daily assist/reproducible modes only."
            ),
            input_schema=_schema(),
            handler=ml_train_submit_vasp_state,
            annotations={
                "readOnlyHint": False,
                "destructiveHint": False,
                "idempotentHint": False,
                "openWorldHint": True,
            },
        )
    ]


def _no_lifecycle(*_args, **_kwargs):
    raise ValueError("first submission does not grant lifecycle authority")


def ml_train_submit_vasp_state(arguments):
    mode = active_execution_mode() or configured_execution_mode()
    opened, attempted = False, False
    queue, before, after = None, None, None

    def result(**values):
        return {
            "schema_version": "chem.compute.ml.state-submission.v1",
            "status": "BLOCK",
            "execution_mode": mode.value,
            "side_effect_level": "P3_remote_submit_and_local_queue_update",
            "side_effects_executed": None if opened else False,
            "runtime_store_open_attempted": opened,
            "dispatch_attempted": attempted,
            "queue_mutation_performed": (after != before)
            if after is not None
            else None
            if opened
            else False,
            "training_executed": False,
            "files_downloaded": False,
            "remote_staging_verified": False,
            "scientific_qualification_verified": False,
            "qualification_ceiling": "engineering_validation",
            **values,
        }

    if mode not in {ExecutionMode.ASSIST, ExecutionMode.REPRODUCIBLE}:
        return result(blockers=["ml_state_submission_daily_mode_required"])
    try:
        payload = json.loads(json.dumps(arguments, allow_nan=False))
        if not Draft202012Validator(_schema()).is_valid(payload):
            raise ValueError("state submission request schema invalid")
        runtime = FixedStateSubmissionRuntime.model_validate_json(json.dumps(payload["runtime"]))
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
            raise ValueError("explicit current project or mode mismatch")
        inspection = {k: payload[k] for k in inspection_schema()["properties"]}

        def revalidate():
            observed = ml_train_inspect_vasp_states(inspection)
            if observed["status"] != "ok":
                raise ValueError(
                    "current fixed-state sources or queue inspection failed: "
                    + str(observed.get("blockers"))
                )
            _restore_fixed_vasp_state_sources(config, payload["task_id"], mode)
            return observed

        observed = revalidate()
        records = {
            o["record"]["spec"]["task_id"]: QueueTaskRecord.model_validate(o["record"])
            for o in observed["task_observations"]
        }
        selected = records[payload["task_id"]]
        spec = selected.spec
        before = selected.model_dump(mode="json")
        if selected.run_id is not None:
            return result(
                blockers=["fixed_state_already_has_run"],
                task_record=before,
                next_tool="ml_train_reconcile_vasp_state",
            )
        if (
            spec.engine_family != "vasp"
            or selected.state != QueueTaskState.READY
            or selected.dispatch_claim_id is not None
            or selected.retry_count != 0
        ):
            return result(
                blockers=["fixed_state_first_submission_requires_unclaimed_original_ready_task"],
                task_record=before,
                next_action="inspect_existing_claim_or_task_before_separate_recovery",
            )
        profile = _transport_profile()
        binding = config.remote_execution_binding
        if (
            profile.profile_id != binding.runner_profile_ref
            or profile.profile_id != spec.runner_profile_ref
            or profile.ssh_target != binding.transport_target
            or not PurePosixPath(binding.remote_workdir).is_relative_to(profile.remote_root)
        ):
            raise ValueError("current application profile differs from original configuration")
        resolver = ProjectLeaseFixedStateAuthorizationResolver(
            task_specs=(spec,),
            configurations={spec.task_id: config},
            authorization_context=runtime.authorization_context,
            ticket_path=runtime.ticket_path,
        )

        def current_authority(ref):
            current = revalidate()
            record = next(
                QueueTaskRecord.model_validate(o["record"])
                for o in current["task_observations"]
                if o["record"]["spec"]["task_id"] == spec.task_id
            )
            if (
                record.state != QueueTaskState.READY
                or record.run_id is not None
                or record.retry_count != 0
            ):
                raise ValueError("first-submission eligibility changed during resolution")
            check_paths()
            return resolver(ref)

        # Current authority and original bytes must pass before creating stores.
        resolver(spec.authorization_ref)
        with auth.project_authorization_scope(str(project), read_only=True):
            evidence = auth.configured_authorization_context(
                runtime.authorization_context, create_directories=False
            )["evidence_root"]

        def check_paths():
            return [
                _state_path(evidence, getattr(runtime, n + "_database_path"), allow_create=True)
                for n in ("runner", "adapter", "dispatcher")
            ]

        paths = check_paths()
        for path in paths:
            if path.exists():
                _require_current_store(path)
        revalidate()
        current_authority(spec.authorization_ref)
        for path in check_paths():
            if path.exists():
                _require_current_store(path)
        opened = True
        runner_store, adapter_store, dispatch_store = [
            SqliteDurableStateStore(database_path=p) for p in check_paths()
        ]
        adapter = SshSlurmEngineRunnerAdapter(
            ssh_slurm_runner=_runner(profile, runner_store, runtime.runner_state_namespace),
            engine_family="vasp",
            supported_profiles=(profile.profile_id,),
            max_concurrent=runtime.max_concurrent,
            state_store=adapter_store,
            state_namespace=runtime.adapter_state_namespace,
            lifecycle_authorization_resolver=_no_lifecycle,
            dispatch_materializer=PublishedVaspStateMaterializer(
                configurations={spec.task_id: config}, authorization_resolver=current_authority
            ),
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
        attempted = True
        reports = CampaignQueueOrchestrator(
            queue_consumer=queue, runner_dispatcher=dispatcher
        ).dispatch_ready_tasks(
            campaign_id=spec.campaign_id, engine_family="vasp", task_id=spec.task_id, limit=1
        )
        after = queue.get_task(spec.task_id).model_dump(mode="json")
        revalidate()
        accepted = len(reports) == 1 and isinstance(reports[0], RunnerDispatchReceipt)
        return result(
            status="ok" if accepted else "BLOCK",
            blockers=[] if accepted else ["fixed_state_submission_not_confirmed"],
            task_record=after,
            dispatch_reports=[r.model_dump(mode="json") for r in reports],
            expected_runtime_sha256=payload["expected_runtime_sha256"],
            replay_request=payload,
            next_tool="ml_train_reconcile_vasp_state" if accepted else None,
            limitations=[
                "Trusted staged declaration only; actual remote staging is not verified here.",
                "Source, authority, stores and remote submission are not one transaction.",
                "Unknown submissions retain claims and need separate recovery; never resubmitted.",
            ],
        )
    except (OSError, KeyError, ValueError, TypeError, OverflowError, RuntimeError) as exc:
        if queue is not None and before is not None:
            with suppress(OSError, ValueError):
                after = queue.get_task(before["spec"]["task_id"]).model_dump(mode="json")
        return result(
            blockers=["ml_state_submission_failed"],
            exception_type=type(exc).__name__,
            message=str(exc)[:500],
            task_record=after,
        )
