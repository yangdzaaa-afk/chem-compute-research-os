"""Explicit accepted-state continuation through existing durable components.

Only the application's current transport profile chooses a local executable.
Request data supplies pinned source/configuration and existing evidence stores,
never a runner implementation, executable, replacement handle or new authority.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing, suppress
from pathlib import Path, PurePosixPath

from chem_compute_campaign._runner_adapter_state import RunnerAdapterJournal
from chem_compute_campaign.ssh_slurm_runner_adapter import SshSlurmEngineRunnerAdapter
from chem_compute_core._runner_dispatch_state import RunnerDispatchJournal
from chem_compute_core.contracts import DomainRef, RunnerArtifactCollectionRequest
from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    configured_execution_mode,
)
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore
from chem_compute_ops.ssh_slurm_runner import SshSlurmRunner, SshSlurmTransportProfile
from chem_mcp_shared import ToolSpec
from jsonschema import Draft202012Validator
from pydantic import BaseModel, ConfigDict, Field

from chem_compute_campaign import CampaignDagNodeSpec, CampaignQueueOrchestrator
from chem_compute_core import InMemoryRunnerDispatcher, QueueTaskRecord, SqliteQueueConsumer
from servers import authorization as auth
from servers.ml_queue_admission import _queue_path
from servers.ml_state_dispatch import (
    PublishedVaspStateRunConfiguration,
    _restore_fixed_vasp_state_sources,
)
from servers.ml_state_inspection import _schema as inspection_schema
from servers.ml_state_inspection import ml_train_inspect_vasp_states
from servers.ml_state_lifecycle import ProjectLeaseFixedStateLifecycleAuthorizationResolver


class FixedStateRuntime(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    runner_database_path: str = Field(min_length=1)
    adapter_database_path: str = Field(min_length=1)
    dispatcher_database_path: str = Field(min_length=1)
    runner_state_namespace: str = Field(min_length=1)
    adapter_state_namespace: str = Field(min_length=1)
    dispatcher_state_namespace: str = Field(min_length=1)
    max_concurrent: int = Field(ge=1, le=10_000, strict=True)
    configuration: PublishedVaspStateRunConfiguration
    authorization_context: dict[str, str]


class FixedStateReconciliationRuntime(FixedStateRuntime):
    ticket_paths: dict[str, str]


def _schema():
    schema = inspection_schema()
    runtime = FixedStateReconciliationRuntime.model_json_schema()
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
            name="ml_train_reconcile_vasp_state",
            description=(
                "Continue one already accepted fixed VASP state: revalidate the pinned state "
                "admission and all original sources, restore existing runner/adapter/dispatcher "
                "SQLite namespaces, observe using independent current project authority, and "
                "collect the original seven-file hash/byte manifest on completion through the "
                "existing campaign queue evidence gate. Supply task_id, the inspection request "
                "fields and explicit runtime plus expected_runtime_sha256. Existing state databases "
                "must be inside the explicit project's external evidence root. The application's "
                "current transport profile determines SSH executable and target; request data "
                "cannot choose a program. Does not submit, retry, recover unknown claims, cancel, "
                "read logs, stage or download files, train, approve science or renew old authority. "
                "Return the complete first persisted terminal collection receipt and its hash "
                "when available; terminal replay reads it without remote operations. Older "
                "completed tasks with no saved receipt report that absence without fabrication. "
                "Failed continuation may leave "
                "observations or queue progress; no transaction spans sources, stores and remote "
                "operations. Daily assist/reproducible modes only."
            ),
            input_schema=_schema(),
            handler=ml_train_reconcile_vasp_state,
            annotations={
                "readOnlyHint": False,
                "destructiveHint": False,
                "idempotentHint": False,
                "openWorldHint": True,
            },
        )
    ]


def _transport_profile(*, include_manifest=True):
    from mcp_remote_profile import remote_cluster_profile

    current = remote_cluster_profile()
    if current.get("status") != "ok":
        raise ValueError("current application transport profile unavailable")
    profile = SshSlurmTransportProfile.model_validate(current["runner_transport_profile"])
    if not include_manifest:
        return profile
    # This route also needs the fixed manifest program. Its full literal argv
    # remains checked by independent current run.collect authority in the runner.
    return profile.model_copy(
        update={"allowed_commands": tuple(dict.fromkeys((*profile.allowed_commands, "python3")))}
    )


def _runner(profile, store, namespace):
    return SshSlurmRunner(transport_profile=profile, state_store=store, state_namespace=namespace)


def _state_path(root: Path, value: str, *, allow_create=False):
    path = Path(value)
    if (
        not path.is_absolute()
        or ".." in path.parts
        or not path.is_relative_to(root)
        or path.suffix not in {".sqlite", ".sqlite3", ".db"}
        or not (path.is_file() or (allow_create and not path.exists() and path.parent.is_dir()))
    ):
        raise ValueError("existing state database outside explicit evidence scope")
    for suffix in ("", "-journal", "-wal", "-shm"):
        auth.assert_no_reparse_path(root, Path(str(path) + suffix))
    return path


def _no_dispatch(*_args, **_kwargs):
    raise ValueError("accepted-state reconciliation cannot dispatch or recover unknown claims")


def _require_current_store(path):
    """Reject unrelated/old SQLite files before the original store initializer."""
    try:
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as connection:
            columns = "scope,entity_id,schema_ref,revision,payload_json,payload_sha256,recorded_at"
            connection.execute("select " + columns + " from durable_state_records limit 0")
            connection.execute("select " + columns + " from durable_state_record_history limit 0")
            missing = connection.execute(
                "select 1 from durable_state_records r left join durable_state_record_history h "
                "on r.scope=h.scope and r.entity_id=h.entity_id and r.revision=h.revision "
                "where h.revision is null limit 1"
            ).fetchone()
            if missing:
                raise ValueError("current durable history required; no implicit repair")
    except sqlite3.Error as exc:
        raise ValueError("existing current durable store schema required") from exc


def ml_train_reconcile_vasp_state(arguments):
    mode = active_execution_mode() or configured_execution_mode()
    opened, attempted = False, False
    queue, before, after = None, None, None

    def result(**values):
        return {
            "schema_version": "chem.compute.ml.state-reconciliation.v1",
            "status": "BLOCK",
            "execution_mode": mode.value,
            "side_effect_level": "P3_remote_read_and_local_queue_update",
            "side_effects_executed": None if opened else False,
            "runtime_store_open_attempted": opened,
            "lifecycle_operation_attempted": attempted,
            "queue_mutation_performed": (after != before)
            if after is not None
            else None
            if opened
            else False,
            "runner_submission_permitted": False,
            "training_executed": False,
            "files_downloaded": False,
            "scientific_qualification_verified": False,
            "qualification_ceiling": "engineering_validation",
            **values,
        }

    if mode not in {ExecutionMode.ASSIST, ExecutionMode.REPRODUCIBLE}:
        return result(blockers=["ml_state_reconciliation_daily_mode_required"])
    try:
        payload = json.loads(json.dumps(arguments, allow_nan=False))
        if not Draft202012Validator(_schema()).is_valid(payload):
            raise ValueError("state reconciliation request schema invalid")
        runtime = FixedStateReconciliationRuntime.model_validate_json(
            json.dumps(payload["runtime"])
        )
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
            or "evidence_root" not in runtime.authorization_context
            or set(runtime.authorization_context) - set(auth.authorization_context_schema())
            or set(runtime.ticket_paths) - {"run.observe", "run.collect"}
            or "run.observe" not in runtime.ticket_paths
        ):
            raise ValueError("explicit current project, mode or lifecycle context mismatch")
        profile = _transport_profile()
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
                _state_path(evidence, getattr(runtime, n + "_database_path"))
                for n in ("runner", "adapter", "dispatcher")
            ]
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
        if (
            spec.engine_family != "vasp"
            or spec.runner_profile_ref != profile.profile_id
            or selected.run_id is None
            or selected.dispatch_claim_id is not None
        ):
            raise ValueError("selected state has no confirmed accepted queue run")

        # Opening existing local stores may initialize their original schema.
        # Report attempted local work even if a subsequent permission check fails.
        def check_paths():
            for name, path in zip(("runner", "adapter", "dispatcher"), paths, strict=True):
                if _state_path(evidence, getattr(runtime, name + "_database_path")) != path:
                    raise ValueError("state database scope changed during resolution")

        check_paths()
        for path in paths:
            _require_current_store(path)
        opened = True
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

        def read(handle):
            check_paths()
            entry = journal.read()[1].entries.get(handle.task_id)
            if entry is None:
                raise ValueError("accepted adapter source missing")
            return entry

        resolver = ProjectLeaseFixedStateLifecycleAuthorizationResolver(
            task_specs=(spec,),
            configurations={spec.task_id: config},
            accepted_context_reader=read,
            authorization_context=runtime.authorization_context,
            ticket_paths=runtime.ticket_paths,
        )
        entry = journal.read()[1].entries.get(spec.task_id)
        if entry is None or entry.result is None or entry.result.run_handle is None:
            raise ValueError("accepted adapter source missing")
        handle = entry.result.run_handle
        if handle.run_id != selected.run_id:
            raise ValueError("queue and accepted run identity mismatch")
        resolver._read_source(handle)
        route = RunnerDispatchJournal(
            store=dispatch_store,
            namespace=runtime.dispatcher_state_namespace,
            target_environment="cluster:" + profile.ssh_target,
        ).route(handle.run_id)
        if sha(route.request.model_dump(mode="json", exclude={"requested_at"})) != sha(
            entry.dispatch_request.model_dump(mode="json", exclude={"requested_at"})
        ):
            raise ValueError("accepted dispatcher and adapter sources differ")

        def current_authority(active_handle, action):
            revalidate()
            return resolver(active_handle, action)

        bottom = _runner(profile, runner_store, runtime.runner_state_namespace)
        bottom._require_record(handle)
        adapter = SshSlurmEngineRunnerAdapter(
            ssh_slurm_runner=bottom,
            engine_family="vasp",
            supported_profiles=(profile.profile_id,),
            max_concurrent=runtime.max_concurrent,
            state_store=adapter_store,
            state_namespace=runtime.adapter_state_namespace,
            lifecycle_authorization_resolver=current_authority,
        )
        dispatcher = InMemoryRunnerDispatcher(
            skip_authorization=False,
            authorization_ticket_resolver=_no_dispatch,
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
            authorization_ticket_resolver=_no_dispatch,
            target_environment="cluster:" + profile.ssh_target,
        )
        reports = ()
        if not selected.is_terminal:
            node = CampaignDagNodeSpec(
                node_id=spec.node_id,
                engine_family="vasp",
                owner_package="chem_compute_vasp",
                node_type="compute_task",
                task_ref_id=spec.task_id,
                task_ref_type="task",
            )
            attempted = True
            reports = tuple(
                r
                for r in CampaignQueueOrchestrator(
                    queue_consumer=queue, runner_dispatcher=dispatcher
                ).reconcile_active_tasks(
                    campaign_id=spec.campaign_id,
                    graph_id=spec.graph_id,
                    nodes=(node,),
                    limit=10_000,
                )
                if r.task_id == spec.task_id
            )
            if len(reports) != 1:
                raise ValueError("selected accepted state was not reconciled")
        revalidate()
        after = queue.get_task(spec.task_id).model_dump(mode="json")
        collected = None
        if after["state"] == "completed":
            saved = bottom.read_artifact_collection(
                RunnerArtifactCollectionRequest(
                    request_id=f"collect_req.{handle.run_id}",
                    run_handle=handle,
                    authorization=entry.request.authorization,
                    collection_package=entry.collection_package.model_copy(
                        update={
                            "execution_attempt_ref": DomainRef(ref_id=handle.run_id, ref_type="run")
                        },
                        deep=True,
                    ),
                )
            )
            if saved is not None:
                if not {a.artifact_id for a in saved.artifact_bundle.artifacts}.issubset(
                    after["produced_evidence_refs"]
                ):
                    raise ValueError(
                        "saved collection receipt differs from completed task evidence"
                    )
                collected = saved.model_dump(mode="json")
        return result(
            status="BLOCK" if any(r.blockers for r in reports) else "ok",
            blockers=[b for r in reports for b in r.blockers],
            task_record=after,
            collection_receipt_available=collected is not None,
            collection_result=collected,
            collection_result_sha256=sha(collected) if collected is not None else None,
            reconciliation_reports=[r.model_dump(mode="json") for r in reports],
            expected_runtime_sha256=payload["expected_runtime_sha256"],
            replay_request=payload,
            limitations=[
                "Hash/byte manifest only; no download or scientific approval.",
                "Source, authority, stores and remote reads are not one transaction.",
                "Unknown claims and missing routes require separate recovery; never resubmitted.",
            ],
        )
    except (OSError, KeyError, ValueError, TypeError, OverflowError, RuntimeError) as exc:
        if queue is not None and before is not None:
            with suppress(OSError, ValueError):
                after = queue.get_task(before["spec"]["task_id"]).model_dump(mode="json")
        return result(
            blockers=["ml_state_reconciliation_failed"],
            exception_type=type(exc).__name__,
            message=str(exc)[:500],
            task_record=after,
        )
