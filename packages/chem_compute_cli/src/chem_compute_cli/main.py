from __future__ import annotations

import json
import os
import subprocess
import sys
from collections.abc import Mapping
from hashlib import sha256
from pathlib import Path
from typing import Annotated, NoReturn, cast

import typer
from chem_compute_core.artifact_provenance import (
    EvidencePackageAssemblyRequest,
    assemble_evidence_package,
    query_evidence_lineage,
)
from chem_compute_core.authorization import (
    AuthorizationTicketModel,
    build_compute_authorization_from_ticket,
    validate_authorization_ticket_for_side_effect,
)
from chem_compute_core.contracts import (
    ArtifactRole,
    CalculationEngine,
    CollectionPackage,
    ComputeAuthorization,
    DomainRef,
    ExecutionPackage,
    GateStatus,
    MaterializedInputBundle,
    ProbeResult,
    RunHandle,
    RunnerArtifactCollectionRequest,
    RunnerCancelRequest,
    RunnerLogStreamKind,
    RunnerLogStreamRequest,
    RunnerPollRequest,
    RunnerSubmitRequest,
    RuntimeContext,
)
from chem_compute_core.repair_contracts import (
    ReentryDecisionRequest,
    RepairAdmissionRequest,
    RepairAttemptRecordRequest,
)
from chem_compute_core.stage_response import build_stage_response
from pydantic import ValidationError

from chem_compute_campaign import (
    MissionSeedRequest,
    ResearchDecisionPackageModel,
    build_builtin_plugin_registry,
    build_campaign_dry_run_cli_payload,
    build_campaign_dry_run_cli_payload_from_spec,
    build_campaign_plan_cli_payload,
    build_campaign_spec_validation_cli_payload,
    build_claim_review_cli_payload,
    build_mission_seed,
    compile_research_decision_task_graph,
)
from chem_compute_cli.services import app as services_app
from chem_compute_cli.workbench import app as workbench_app
from chem_compute_ops import (
    LocalFakeRunner,
    admit_repair_branch,
    build_projection_surface_from_dry_run_payload,
    record_reentry_decision,
    record_repair_attempt,
)

_DEFAULT_WORKDIR = Path(".")
_LOCAL_FAKE_RUNNER = LocalFakeRunner()

_PLUGIN_INVENTORY_LIMITATIONS = [
    "Built-in registry discovery does not prove an external executable is installed.",
    "Runner availability, authorization, scientific qualification, and claim release require separate gates.",
]
_BUILTIN_PLUGIN_ORDER = ("vasp.default", "gaussian.default", "md.default", "ml.default")

app = typer.Typer(help="chem-compute Research OS CLI")
dev_app = typer.Typer(help="Developer commands")
plugin_app = typer.Typer(help="Plugin commands")
mission_app = typer.Typer(help="Mission commands")
decision_app = typer.Typer(help="Decision commands")
run_app = typer.Typer(
    help="Development-only local.fake runner demonstration; use project for installed real workflows."
)
artifact_app = typer.Typer(help="Artifact commands")
provenance_app = typer.Typer(help="Provenance commands")
claim_app = typer.Typer(help="Claim commands")
campaign_app = typer.Typer(help="Campaign commands")
ops_app = typer.Typer(help="Ops commands")
validate_app = typer.Typer(help="Validation commands")
worker_app = typer.Typer(
    help="Explicit in-process engine workloads; declared resource limits are not enforced."
)
app.add_typer(dev_app, name="dev")
app.add_typer(plugin_app, name="plugin")
app.add_typer(mission_app, name="mission")
app.add_typer(decision_app, name="decision")
app.add_typer(run_app, name="run")
app.add_typer(artifact_app, name="artifact")
app.add_typer(provenance_app, name="provenance")
app.add_typer(claim_app, name="claim")
app.add_typer(campaign_app, name="campaign")
app.add_typer(ops_app, name="ops")
app.add_typer(validate_app, name="validate")
app.add_typer(worker_app, name="worker")

app.add_typer(workbench_app, name="workbench")
app.add_typer(services_app, name="services")


def _read_worker_payload(path: Path, limit: int) -> bytes:
    if not path.is_file() or path.stat().st_size > limit:
        raise ValueError("worker_request_or_authorization_size_limit")
    with path.open("rb") as handle:
        content = handle.read(limit + 1)
    if len(content) > limit:
        raise ValueError("worker_request_or_authorization_size_limit")
    return content


def _worker_attempt_observation(request: object | None) -> dict[str, object]:
    from chem_compute_core.engine_worker import WorkerExecutionRequest

    result: dict[str, object] = {
        "attempt_state": "unknown",
        "workload_started": False,
        "task_exit_status": "unknown",
        "output_capacity_check": "not_reached",
        "artifact_bundle_written": False,
        "cleanup_status": "unknown",
    }
    if not isinstance(request, WorkerExecutionRequest):
        return result
    configured = os.environ.get("CHEM_COMPUTE_EVIDENCE_ROOT")
    if not configured:
        return result
    try:
        configured_root = Path(configured)
        if (
            not configured_root.is_absolute()
            or ".." in configured_root.parts
            or any(path.is_symlink() for path in (configured_root, *configured_root.parents))
        ):
            return result
        root = configured_root.resolve(strict=True)
        if not root.is_dir():
            return result
        run_root = root / "worker-runs"
        if run_root.is_symlink():
            return result
        run_dir = run_root / sha256(request.run_id.encode()).hexdigest()
        if run_dir.is_symlink():
            return result
        if not run_dir.exists():
            result["attempt_state"] = "not_started"
            result["cleanup_status"] = "not_applicable_no_attempt"
            return result
        if not run_dir.is_dir():
            return result
    except OSError:
        return result

    start_path = run_dir / "started.json"
    execution_path = run_dir / "execution_started.json"
    failure_path = run_dir / "failed.json"
    bundle_path = run_dir / "artifact_bundle.json"
    has_start = start_path.is_file() and not start_path.is_symlink()
    has_execution = execution_path.is_file() and not execution_path.is_symlink()
    has_failure = failure_path.is_file() and not failure_path.is_symlink()
    has_bundle = bundle_path.is_file() and not bundle_path.is_symlink()
    if any((has_start, has_execution, has_failure, has_bundle)):
        result["cleanup_status"] = "retained_for_reconciliation"
    if has_bundle:
        result["attempt_state"] = "existing_artifact_bundle_requires_reconciliation"
        result["artifact_bundle_written"] = True
        status_document = bundle_path
    elif has_failure:
        result["attempt_state"] = "failed_recorded"
        result["workload_started"] = has_execution
        status_document = failure_path
    elif has_execution:
        result["attempt_state"] = "execution_started_outcome_unknown"
        result["workload_started"] = True
        status_document = execution_path
    elif has_start:
        result["attempt_state"] = "attempt_claimed_before_workload"
        status_document = start_path
    else:
        return result

    try:
        if status_document.is_symlink():
            return result
        payload = json.loads(status_document.read_bytes())
        status = payload.get("worker_execution_status", payload)
        if isinstance(status, dict):
            for key in (
                "workload_started",
                "task_exit_status",
                "output_capacity_check",
                "artifact_bundle_written",
                "cleanup_status",
            ):
                if key in status:
                    result[key] = status[key]
    except (OSError, json.JSONDecodeError, AttributeError):
        pass
    return result


@worker_app.command("inspect")
def worker_inspect(request_file: Annotated[Path, typer.Option("--request-file")]) -> None:
    """Show the exact logical authorization scope without loading sources or models."""
    from chem_compute_core.engine_worker import (
        WorkerExecutionRequest,
        worker_command_descriptor,
        worker_request_sha256,
        worker_requested_resources,
    )

    try:
        request = WorkerExecutionRequest.model_validate_json(
            _read_worker_payload(request_file, 2_000_000)
        )
    except (ValueError, OSError):
        typer.echo(json.dumps({"status": "invalid_worker_request"}))
        raise typer.Exit(1) from None
    typer.echo(
        json.dumps(
            {
                "request_sha256": worker_request_sha256(request),
                "command_descriptor": worker_command_descriptor(request),
                "action": "run.execute",
                "target_environment": "local",
                "runner_profile_id": request.runner_profile_id,
                "artifact_read_root": str(request.artifact_read_root)
                if request.artifact_read_root is not None
                else None,
                "requested_resources": worker_requested_resources(request),
                "execution_preflight_performed": False,
                "model_executed": False,
                "resource_isolation_required": True,
                "resource_limits_source": "caller_declaration",
                "resource_isolation_status": "unverified",
                "resource_limits_enforced": False,
                "enforcement_receipt_present": False,
                "cpu_limit_enforced": False,
                "memory_limit_enforced": False,
                "walltime_limit_enforced": False,
                "storage_limit_enforced": False,
                "timeout_enforced": False,
                "oom_enforced": False,
                "subprocess_exit_code_observed": False,
                "output_capacity_enforcement": "post_generation_application_check",
                "output_capacity_scope": "generated_artifact_bytes_only",
                "model_recovery_status": "not_assessed",
                "independent_evaluation_status": "not_verified",
                "scientifically_qualified": False,
                "production_eligible": False,
                "production_claim_eligible": False,
            }
        )
    )


@worker_app.command("execute")
def worker_execute(
    request_file: Annotated[Path, typer.Option("--request-file")],
    authorization_file: Annotated[Path, typer.Option("--authorization-file")],
) -> None:
    """Execute one explicitly authorized workload; never retry an existing attempt."""
    from chem_compute_core.engine_worker import (
        EngineWorkerServices,
        WorkerExecutionRequest,
        execute_engine_workload,
        worker_requested_resources,
    )
    from chem_compute_ops.worker_artifact_reader import LocalWorkerArtifactReader

    request = None
    try:
        request = WorkerExecutionRequest.model_validate_json(
            _read_worker_payload(request_file, 2_000_000)
        )
        ticket = AuthorizationTicketModel.model_validate_json(
            _read_worker_payload(authorization_file, 1_000_000)
        )
        bundle = execute_engine_workload(
            request,
            ticket=ticket,
            registry=build_builtin_plugin_registry(),
            services=EngineWorkerServices(
                artifact_store_factory=lambda profile: LocalWorkerArtifactReader(
                    profile,
                    project_root=request.project_root,
                    artifact_read_root=request.artifact_read_root,
                )
            ),
        )
    except Exception as exc:
        # Source paths and backend diagnostics belong in preserved local
        # records; stdout remains a stable machine-readable failure signal.
        reason = str(exc).split(":", 1)[0]
        blocker = (
            reason
            if reason.startswith(("worker_", "ml_worker_"))
            and all(c.islower() or c == "_" for c in reason)
            else "worker_execution_incomplete"
        )
        typer.echo(
            json.dumps(
                {
                    "status": "incomplete",
                    "automatic_retry": False,
                    "error_type": type(exc).__name__,
                    "blocker": blocker,
                    "resource_limits_source": "caller_declaration",
                    "resource_isolation_status": "unverified",
                    "resource_limits_enforced": False,
                    "enforcement_receipt_present": False,
                    "requested_resources": (
                        worker_requested_resources(request)
                        if isinstance(request, WorkerExecutionRequest)
                        else None
                    ),
                    "cpu_limit_enforced": False,
                    "memory_limit_enforced": False,
                    "walltime_limit_enforced": False,
                    "storage_limit_enforced": False,
                    "timeout_enforced": False,
                    "oom_enforced": False,
                    "subprocess_exit_code_observed": False,
                    "output_capacity_enforcement": "post_generation_application_check",
                    "output_capacity_scope": "generated_artifact_bytes_only",
                    "production_eligible": False,
                    "production_claim_eligible": False,
                    "scientifically_qualified": False,
                    "independent_evaluation_status": "not_verified",
                    "model_recovery_status": "not_assessed",
                    **_worker_attempt_observation(request),
                }
            )
        )
        raise typer.Exit(1) from None
    typer.echo(bundle.model_dump_json())


@app.command()
def version() -> None:
    """Print CLI version."""
    typer.echo("chem-compute 0.1.0")


@dev_app.command("verify")
def dev_verify() -> None:
    """Run repository contract verification."""
    root = Path(__file__).resolve().parents[4]
    script = root / "tools" / "verify_repo_contracts.py"
    result = subprocess.run([sys.executable, str(script)], cwd=root, check=False)
    raise typer.Exit(result.returncode)


def _plugin_inventory_item(engine: CalculationEngine) -> dict[str, object]:
    plugin_id = engine.engine_id
    family = engine.engine_family.value
    probe: ProbeResult = engine.probe(
        RuntimeContext(workspace=Path.cwd(), environment="development")
    )
    return {
        "plugin_id": plugin_id,
        "engine_family": family,
        "registered": True,
        "probe_scope": "local_contract_only",
        "probe_ok": probe.ok,
        "capabilities": list(probe.capabilities),
        "execution_available": False,
        "scientifically_qualified": False,
        "qualification_ceiling": "engineering_validation",
        "limitations": list(_PLUGIN_INVENTORY_LIMITATIONS),
    }


def _plugin_inventory_payload() -> dict[str, object]:
    registry = build_builtin_plugin_registry()
    registered_ids = set(registry.list_ids())
    items = [
        _plugin_inventory_item(registry.get(plugin_id))
        for plugin_id in _BUILTIN_PLUGIN_ORDER
        if plugin_id in registered_ids
    ]
    return {
        "schema_version": "chem_compute.cli.plugin_inventory.v1",
        "action": "plugin.list",
        "source": "built_in_plugin_registry",
        "discovery_scope": "built_in_plugins_only",
        "qualification_ceiling": "engineering_validation",
        "execution_available": False,
        "scientifically_qualified": False,
        "limitations": list(_PLUGIN_INVENTORY_LIMITATIONS),
        "plugins": items,
    }


@plugin_app.command("list")
def plugin_list(
    json_output: Annotated[
        bool, typer.Option("--json", help="Emit machine-readable inventory.")
    ] = False,
) -> None:
    """List plugins registered by the built-in local registry."""
    payload = _plugin_inventory_payload()
    if json_output:
        typer.echo(json.dumps(payload, indent=2, sort_keys=True))
        return
    for item in cast(list[object], payload["plugins"]):
        typer.echo(cast(dict[str, object], item)["plugin_id"])


@plugin_app.command("inspect")
def plugin_inspect(
    plugin_id: Annotated[
        str | None,
        typer.Option("--plugin-id", help="Inspect one registered plugin; omit for all plugins."),
    ] = None,
    json_output: Annotated[
        bool, typer.Option("--json", help="Emit machine-readable details.")
    ] = False,
) -> None:
    """Inspect built-in plugin contract metadata without runner or remote access."""
    payload = _plugin_inventory_payload()
    if plugin_id is None:
        payload["action"] = "plugin.inspect"
        typer.echo(
            json.dumps(payload, indent=2, sort_keys=True)
            if json_output
            else "\n".join(
                cast(str, cast(dict[str, object], item)["plugin_id"])
                for item in cast(list[object], payload["plugins"])
            )
        )
        return
    plugin = next(
        (
            cast(dict[str, object], item)
            for item in cast(list[object], payload["plugins"])
            if cast(dict[str, object], item)["plugin_id"] == plugin_id
        ),
        None,
    )
    if plugin is None:
        raise typer.BadParameter(f"unknown plugin: {plugin_id}", param_hint="--plugin-id")
    result = {
        "schema_version": "chem_compute.cli.plugin_inspect.v1",
        "action": "plugin.inspect",
        "source": payload["source"],
        "discovery_scope": payload["discovery_scope"],
        "plugin": plugin,
    }
    if json_output:
        typer.echo(json.dumps(result, indent=2, sort_keys=True))
        return
    for key, value in plugin.items():
        typer.echo(f"{key}: {value}")


@mission_app.command("create")
def mission_create(
    mission_id: Annotated[str, typer.Option("--mission-id")],
    campaign_id: Annotated[str, typer.Option("--campaign-id")],
    task_graph_id: Annotated[str, typer.Option("--task-graph-id")],
    goal: Annotated[str, typer.Option("--goal")],
    node_refs: Annotated[str, typer.Option("--node-refs")] = "task-node.cli.seed",
    normalized_goal_summary: Annotated[
        str | None,
        typer.Option("--normalized-goal-summary"),
    ] = None,
) -> None:
    """Create a local Mission seed without execution side effects."""
    try:
        receipt = build_mission_seed(
            MissionSeedRequest(
                mission_id=mission_id,
                campaign_id=campaign_id,
                task_graph_id=task_graph_id,
                user_goal_text=goal,
                normalized_goal_summary=normalized_goal_summary,
                node_refs=_split_csv_option(node_refs, "--node-refs"),
            )
        )
    except ValidationError as exc:
        raise typer.BadParameter(str(exc)) from exc
    payload = {
        "schema_version": "chem_compute.cli.mission_create.v1",
        "action": "mission.create",
        "status": "accepted_local_seed",
        "side_effect_level": receipt.side_effect_level,
        "qualification_ceiling": receipt.qualification_ceiling,
        "authoritative_refs": {
            "mission": receipt.mission_ref,
            "campaign": receipt.campaign_ref,
            "planned_task_graph": receipt.planned_task_graph_ref,
        },
        "mission": receipt.mission.model_dump(mode="json"),
        "campaign": receipt.campaign.model_dump(mode="json"),
        "task_graph": receipt.task_graph.model_dump(mode="json"),
        "limitations": list(receipt.limitations),
        "forbidden_side_effects": [
            "runner_dispatch",
            "remote_submit",
            "state_store_write",
            "claim_release",
            "scientific_success",
        ],
    }
    typer.echo(json.dumps(payload, indent=2, sort_keys=True))


@decision_app.command("review")
def decision_review(
    package_text: Annotated[str | None, typer.Option("--package")] = None,
    package_file: Annotated[Path | None, typer.Option("--package-file")] = None,
    task_graph_id: Annotated[str | None, typer.Option("--task-graph-id")] = None,
    campaign_id: Annotated[str | None, typer.Option("--campaign-id")] = None,
) -> None:
    """Review a research decision package and preview TaskGraph compilation."""
    if (package_text is None) == (package_file is None):
        raise typer.BadParameter("provide exactly one of --package or --package-file")
    if package_file is not None:
        package_payload = _load_json_object_option(package_file, "--package-file")
    else:
        package_payload = _load_json_object_text_option(package_text or "", "--package")
    try:
        package = ResearchDecisionPackageModel.model_validate(dict(package_payload))
    except (TypeError, ValueError, ValidationError) as exc:
        raise typer.BadParameter(f"research decision package is invalid: {exc}") from exc

    blockers: list[str] = []
    task_graph_payload: dict[str, object] | None = None
    authoritative_refs: dict[str, str] = {
        "research_decision_package": package.research_decision_package_id,
    }
    if package.decision_approved_for_taskgraph:
        try:
            # Build CampaignSpecModel for task graph compilation
            from chem_compute_campaign import CampaignSpecModel

            campaign_spec = CampaignSpecModel(
                campaign_id=campaign_id or f"campaign.{package.research_decision_package_id}",
                research_decision_package_ref=package.research_decision_package_id,
                selected_workflow_ref=package.selected_workflow_ref,
                selected_workflow_type=package.selected_workflow_type,
                task_graph_ref=task_graph_id
                or f"task-graph.{package.research_decision_package_id}",
                domain_nodes=[
                    {"node_id": "preview_node", "type": "placeholder"}
                ],  # Placeholder for CLI preview
                qualification_ceiling=package.qualification_ceiling,
                execution_approved=False,
                final_input_compilation_approved=False,
                no_claim_boundary=True,
            )
            task_graph = compile_research_decision_task_graph(
                package,
                campaign_spec=campaign_spec,
            )
        except ValueError as exc:
            raise typer.BadParameter(f"TaskGraph preview failed: {exc}") from exc
        task_graph_payload = task_graph.model_dump(mode="json")
        authoritative_refs["task_graph"] = task_graph.task_graph_id
        review_status = "taskgraph_preview_ready"
    else:
        blockers.append("decision_not_approved_for_taskgraph")
        review_status = "blocked"

    payload = {
        "schema_version": "chem_compute.cli.decision_review.v1",
        "action": "decision.review",
        "review_status": review_status,
        "side_effect_level": "P0",
        "qualification_ceiling": package.qualification_ceiling,
        "authoritative_refs": authoritative_refs,
        "research_decision_package": package.model_dump(mode="json"),
        "task_graph_preview": task_graph_payload,
        "blockers": blockers,
        "forbidden_side_effects": [
            "runner_dispatch",
            "remote_submit",
            "final_input_compilation",
            "claim_release",
            "scientific_success",
        ],
    }
    typer.echo(json.dumps(payload, indent=2, sort_keys=True))


@app.command("project")
def project_action(
    action: Annotated[
        str,
        typer.Argument(
            help="prepare, submit, status, collect, analyze, tasks, cancel, reconcile, recover, "
            "batch, workflow, advance, vasp_assess, adopt, route or free_energy"
        ),
    ],
    request: Annotated[
        Path, typer.Option("--request", help="JSON project arguments; writes require execute=true")
    ],
    manager_root: Annotated[Path | None, typer.Option("--manager-root")] = None,
) -> None:
    """Use the installed project MCP runtime; all existing project/authorization checks apply."""
    from chem_compute_cli.project_client import call_project_action

    arguments = json.loads(request.read_text(encoding="utf-8"))
    if not isinstance(arguments, dict):
        raise typer.BadParameter("request must contain a JSON object")
    result = call_project_action(action, arguments, manager_root=manager_root)
    typer.echo(json.dumps(result, indent=2, ensure_ascii=False))


@run_app.command("submit")
def run_submit(
    task_id: Annotated[str, typer.Option("--task-id")],
    workdir: Annotated[Path, typer.Option("--workdir")] = _DEFAULT_WORKDIR,
    runner_profile: Annotated[str, typer.Option("--runner-profile")] = "local.fake",
    authorization_id: Annotated[str | None, typer.Option("--authorization-id")] = None,
    authorization_file: Annotated[Path | None, typer.Option("--authorization-file")] = None,
    command: Annotated[str, typer.Option("--command")] = "fake-run",
) -> None:
    """Submit a local fake-runner request only when authorization is present."""
    authorization = _authorization_from_cli(
        schema_version="chem_compute.cli.run_submit.v1",
        authorization_id=authorization_id,
        authorization_file=authorization_file,
        runner_profile=runner_profile,
        action="run.submit",
        command=command,
        side_effect_field="runner_submit_performed",
    )
    if authorization is None:
        _emit_authorization_required(
            schema_version="chem_compute.cli.run_submit.v1",
            action="run.submit",
            runner_profile=runner_profile,
            side_effect_field="runner_submit_performed",
        )
    _ensure_local_fake_runner_profile(
        schema_version="chem_compute.cli.run_submit.v1",
        action="run.submit",
        runner_profile=runner_profile,
        side_effect_field="runner_submit_performed",
    )
    submit_result = _LOCAL_FAKE_RUNNER.submit(
        RunnerSubmitRequest(
            request_id=f"cli.submit.{task_id}",
            execution_package=_execution_package(
                task_id=task_id,
                runner_profile=runner_profile,
                authorization=authorization,
                command=command,
            ),
            input_bundle=MaterializedInputBundle(
                task_id=task_id,
                workdir=workdir.resolve(),
                command_preview=[command],
            ),
            authorization=authorization,
            runner_profile_id=runner_profile,
        )
    )
    payload = {
        "schema_version": "chem_compute.cli.run_submit.v1",
        "action": "run.submit",
        "status": "submitted" if submit_result.run_handle is not None else "blocked",
        "runner_submit_performed": submit_result.run_handle is not None,
        "queue_status": submit_result.queue_status.model_dump(mode="json"),
        "run_handle": (
            submit_result.run_handle.model_dump(mode="json")
            if submit_result.run_handle is not None
            else None
        ),
        "failure": _failure_payload(submit_result.failure),
        "scientific_success_claimed": False,
        "remote_mutation_performed": False,
        **_local_fake_response_fields(),
        "stage_response": _local_fake_stage_response(
            run_id=(submit_result.run_handle.run_id if submit_result.run_handle else None),
            blockers=(
                [submit_result.failure.kind.value] if submit_result.failure is not None else []
            ),
        ),
    }
    typer.echo(json.dumps(payload, indent=2, sort_keys=True))
    if submit_result.failure is not None:
        raise typer.Exit(3)


@run_app.command("observe")
def run_observe(
    run_id: Annotated[str, typer.Option("--run-id")],
    task_id: Annotated[str, typer.Option("--task-id")],
    runner_profile: Annotated[str, typer.Option("--runner-profile")] = "local.fake",
    authorization_id: Annotated[str | None, typer.Option("--authorization-id")] = None,
    authorization_file: Annotated[Path | None, typer.Option("--authorization-file")] = None,
) -> None:
    """Poll a local fake-runner handle."""
    authorization = _require_cli_authorization(
        schema_version="chem_compute.cli.run_observe.v1",
        action="run.observe",
        authorization_id=authorization_id,
        authorization_file=authorization_file,
        runner_profile=runner_profile,
        command="fake-run",
    )
    _ensure_local_fake_runner_profile(
        schema_version="chem_compute.cli.run_observe.v1",
        action="run.observe",
        runner_profile=runner_profile,
        side_effect_field="runner_action_performed",
    )
    status = _LOCAL_FAKE_RUNNER.poll(
        RunnerPollRequest(
            run_handle=_run_handle(run_id, task_id, runner_profile),
            authorization=authorization,
        )
    )
    payload = {
        "schema_version": "chem_compute.cli.run_observe.v1",
        "action": "run.observe",
        "status": "observed",
        "queue_status": status.model_dump(mode="json"),
        "scientific_success_claimed": False,
        **_local_fake_response_fields(),
        "stage_response": _local_fake_stage_response(run_id=run_id),
    }
    typer.echo(json.dumps(payload, indent=2, sort_keys=True))


@run_app.command("logs")
def run_logs(
    run_id: Annotated[str, typer.Option("--run-id")],
    task_id: Annotated[str, typer.Option("--task-id")],
    runner_profile: Annotated[str, typer.Option("--runner-profile")] = "local.fake",
    authorization_id: Annotated[str | None, typer.Option("--authorization-id")] = None,
    authorization_file: Annotated[Path | None, typer.Option("--authorization-file")] = None,
    cursor: Annotated[str | None, typer.Option("--cursor")] = None,
) -> None:
    """Read local fake-runner logs."""
    authorization = _require_cli_authorization(
        schema_version="chem_compute.cli.run_logs.v1",
        action="run.logs",
        authorization_id=authorization_id,
        authorization_file=authorization_file,
        runner_profile=runner_profile,
        command="fake-run",
    )
    _ensure_local_fake_runner_profile(
        schema_version="chem_compute.cli.run_logs.v1",
        action="run.logs",
        runner_profile=runner_profile,
        side_effect_field="runner_action_performed",
    )
    chunks = _LOCAL_FAKE_RUNNER.stream_logs(
        RunnerLogStreamRequest(
            run_handle=_run_handle(run_id, task_id, runner_profile),
            authorization=authorization,
            stream=RunnerLogStreamKind.STDOUT,
            cursor=cursor,
        )
    )
    payload = {
        "schema_version": "chem_compute.cli.run_logs.v1",
        "action": "run.logs",
        "status": "logs_read",
        "chunks": [chunk.model_dump(mode="json") for chunk in chunks],
        "remote_read_performed": False,
        "scientific_success_claimed": False,
        **_local_fake_response_fields(),
        "stage_response": _local_fake_stage_response(run_id=run_id),
    }
    typer.echo(json.dumps(payload, indent=2, sort_keys=True))


@run_app.command("collect")
def run_collect(
    run_id: Annotated[str, typer.Option("--run-id")],
    task_id: Annotated[str, typer.Option("--task-id")],
    runner_profile: Annotated[str, typer.Option("--runner-profile")] = "local.fake",
    authorization_id: Annotated[str | None, typer.Option("--authorization-id")] = None,
    authorization_file: Annotated[Path | None, typer.Option("--authorization-file")] = None,
) -> None:
    """Collect local fake-runner memory artifacts."""
    authorization = _require_cli_authorization(
        schema_version="chem_compute.cli.run_collect.v1",
        action="run.collect",
        authorization_id=authorization_id,
        authorization_file=authorization_file,
        runner_profile=runner_profile,
        command="fake-run",
    )
    _ensure_local_fake_runner_profile(
        schema_version="chem_compute.cli.run_collect.v1",
        action="run.collect",
        runner_profile=runner_profile,
        side_effect_field="runner_action_performed",
    )
    handle = _run_handle(run_id, task_id, runner_profile)
    collection = _LOCAL_FAKE_RUNNER.collect_artifacts(
        RunnerArtifactCollectionRequest(
            request_id=f"cli.collect.{run_id}",
            run_handle=handle,
            authorization=authorization,
            collection_package=CollectionPackage(
                collection_package_id=f"collection.{run_id}",
                execution_attempt_ref=DomainRef(ref_id=run_id, ref_type="run"),
                source_locations=[f"memory://{run_id}/stdout"],
                artifact_role_plan={"stdout": ArtifactRole.LOG},
                sensitive_scan_required=True,
                max_transfer_bytes=4096,
                expected_required_files=["stdout"],
                missing_file_policy="block collection",
            ),
        )
    )
    payload = {
        "schema_version": "chem_compute.cli.run_collect.v1",
        "action": "run.collect",
        "status": "collected" if collection.failure is None else "blocked",
        "artifact_bundle": collection.artifact_bundle.model_dump(mode="json"),
        "queue_status": collection.queue_status.model_dump(mode="json"),
        "failure": _failure_payload(collection.failure),
        "artifact_store_write_performed": False,
        "scientific_success_claimed": False,
        **_local_fake_response_fields(
            simulated_output_collected=collection.failure is None,
        ),
        "stage_response": _local_fake_stage_response(
            run_id=run_id,
            simulated_output_collected=collection.failure is None,
            blockers=(
                [collection.failure.kind.value] if collection.failure is not None else []
            ),
        ),
    }
    typer.echo(json.dumps(payload, indent=2, sort_keys=True))
    if collection.failure is not None:
        raise typer.Exit(3)


@run_app.command("cancel")
def run_cancel(
    run_id: Annotated[str, typer.Option("--run-id")],
    task_id: Annotated[str, typer.Option("--task-id")],
    reason: Annotated[str, typer.Option("--reason")],
    runner_profile: Annotated[str, typer.Option("--runner-profile")] = "local.fake",
    authorization_id: Annotated[str | None, typer.Option("--authorization-id")] = None,
    authorization_file: Annotated[Path | None, typer.Option("--authorization-file")] = None,
) -> None:
    """Cancel a local fake-runner handle."""
    authorization = _require_cli_authorization(
        schema_version="chem_compute.cli.run_cancel.v1",
        action="run.cancel",
        authorization_id=authorization_id,
        authorization_file=authorization_file,
        runner_profile=runner_profile,
        command="fake-run",
    )
    _ensure_local_fake_runner_profile(
        schema_version="chem_compute.cli.run_cancel.v1",
        action="run.cancel",
        runner_profile=runner_profile,
        side_effect_field="runner_action_performed",
    )
    cancellation = _LOCAL_FAKE_RUNNER.cancel(
        RunnerCancelRequest(
            request_id=f"cli.cancel.{run_id}",
            run_handle=_run_handle(run_id, task_id, runner_profile),
            authorization=authorization,
            reason=reason,
        )
    )
    payload = {
        "schema_version": "chem_compute.cli.run_cancel.v1",
        "action": "run.cancel",
        "status": "cancelled" if cancellation.cancellation_accepted else "blocked",
        "cancellation_accepted": cancellation.cancellation_accepted,
        "queue_status": cancellation.queue_status.model_dump(mode="json"),
        "failure": _failure_payload(cancellation.failure),
        "remote_mutation_performed": False,
        "scientific_success_claimed": False,
    }
    typer.echo(json.dumps(payload, indent=2, sort_keys=True))
    if cancellation.failure is not None:
        raise typer.Exit(3)


@artifact_app.command("inspect")
def artifact_inspect(
    assembly: Annotated[str | None, typer.Option("--assembly")] = None,
    assembly_file: Annotated[Path | None, typer.Option("--assembly-file")] = None,
) -> None:
    """Inspect an evidence package assembly without writing stores."""
    request = _load_model_json_option(
        text=assembly,
        path=assembly_file,
        text_option="--assembly",
        file_option="--assembly-file",
        model=EvidencePackageAssemblyRequest,
    )
    assembled = assemble_evidence_package(request)
    lineage = query_evidence_lineage(assembled)
    package = assembled.evidence_package
    payload = {
        "schema_version": "chem_compute.cli.artifact_inspect.v1",
        "action": "artifact.inspect",
        "status": "inspected",
        "evidence_package": package.model_dump(mode="json"),
        "evidence_refs": [package.ref().model_dump(mode="json")],
        "artifact_refs": [ref.model_dump(mode="json") for ref in package.artifact_refs],
        "claim_eligibility_ceiling": package.claim_eligibility_ceiling.value,
        "lineage_warnings": list(lineage.warnings),
        "read_only": True,
        "side_effects_performed": False,
        "scientific_success_claimed": False,
    }
    typer.echo(json.dumps(payload, indent=2, sort_keys=True))


@provenance_app.command("trace")
def provenance_trace(
    assembly: Annotated[str | None, typer.Option("--assembly")] = None,
    assembly_file: Annotated[Path | None, typer.Option("--assembly-file")] = None,
) -> None:
    """Trace evidence package lineage without writing provenance state."""
    request = _load_model_json_option(
        text=assembly,
        path=assembly_file,
        text_option="--assembly",
        file_option="--assembly-file",
        model=EvidencePackageAssemblyRequest,
    )
    assembled = assemble_evidence_package(request)
    lineage = query_evidence_lineage(assembled)
    package = assembled.evidence_package
    payload = {
        "schema_version": "chem_compute.cli.provenance_trace.v1",
        "action": "provenance.trace",
        "status": "traced",
        "evidence_refs": [package.ref().model_dump(mode="json")],
        "artifact_refs": [ref.model_dump(mode="json") for ref in package.artifact_refs],
        "lineage": lineage.model_dump(mode="json"),
        "read_only": lineage.read_only,
        "side_effects_performed": False,
        "scientific_success_claimed": False,
    }
    typer.echo(json.dumps(payload, indent=2, sort_keys=True))


@claim_app.command("review")
def claim_review(
    binding: Annotated[str | None, typer.Option("--binding")] = None,
    binding_file: Annotated[Path | None, typer.Option("--binding-file")] = None,
) -> None:
    """Review claim evidence binding without releasing claims."""
    if (binding is None) == (binding_file is None):
        raise typer.BadParameter("provide exactly one of --binding or --binding-file")
    raw_binding = (
        _load_json_object_option(binding_file, "--binding-file")
        if binding_file is not None
        else _load_json_object_text_option(binding or "", "--binding")
    )
    try:
        payload = build_claim_review_cli_payload(raw_binding)
    except ValueError as exc:
        raise typer.BadParameter(f"--binding payload is invalid: {exc}") from exc
    typer.echo(json.dumps(payload, indent=2, sort_keys=True))


@ops_app.command("repair-admit")
def ops_repair_admit(
    request: Annotated[str | None, typer.Option("--request")] = None,
    request_file: Annotated[Path | None, typer.Option("--request-file")] = None,
) -> None:
    """Create a local repair admission receipt without executing repair work."""
    admission_request = _load_model_json_option(
        text=request,
        path=request_file,
        text_option="--request",
        file_option="--request-file",
        model=RepairAdmissionRequest,
    )
    admission = admit_repair_branch(admission_request)
    payload = {
        "schema_version": "chem_compute.cli.repair_admit.v1",
        "action": "ops.repair-admit",
        "status": "repair_admitted",
        "repair_admission": admission.model_dump(mode="json"),
        "repair_attempt_ref": None,
        "side_effects_performed": False,
        "scientific_success_claimed": False,
    }
    typer.echo(json.dumps(payload, indent=2, sort_keys=True))


@ops_app.command("repair-verify")
def ops_repair_verify(
    request: Annotated[str | None, typer.Option("--request")] = None,
    request_file: Annotated[Path | None, typer.Option("--request-file")] = None,
) -> None:
    """Record a repair verification receipt without running validation commands."""
    attempt_request = _load_model_json_option(
        text=request,
        path=request_file,
        text_option="--request",
        file_option="--request-file",
        model=RepairAttemptRecordRequest,
    )
    attempt = record_repair_attempt(attempt_request)
    payload = {
        "schema_version": "chem_compute.cli.repair_verify.v1",
        "action": "ops.repair-verify",
        "status": "repair_verification_recorded",
        "repair_attempt": attempt.model_dump(mode="json"),
        "repair_attempt_ref": attempt.repair_attempt_id,
        "validation_evidence_ref": attempt.validation_result_ref,
        "validation_command_executed": False,
        "side_effects_performed": False,
        "scientific_success_claimed": False,
    }
    typer.echo(json.dumps(payload, indent=2, sort_keys=True))


@ops_app.command("repair-reenter")
def ops_repair_reenter(
    request: Annotated[str | None, typer.Option("--request")] = None,
    request_file: Annotated[Path | None, typer.Option("--request-file")] = None,
) -> None:
    """Record a repair reentry decision without mutating mainline state."""
    reentry_request = _load_model_json_option(
        text=request,
        path=request_file,
        text_option="--request",
        file_option="--request-file",
        model=ReentryDecisionRequest,
    )
    decision = record_reentry_decision(reentry_request)
    payload = {
        "schema_version": "chem_compute.cli.repair_reenter.v1",
        "action": "ops.repair-reenter",
        "status": "reentry_reviewed",
        "reentry_decision": decision.model_dump(mode="json"),
        "repair_attempt_ref": decision.repair_attempt_ref,
        "reentry_status": decision.decision.value,
        "mainline_reentry_performed": False,
        "side_effects_performed": False,
        "scientific_success_claimed": False,
    }
    typer.echo(json.dumps(payload, indent=2, sort_keys=True))


@campaign_app.command("dry-run")
def campaign_dry_run(
    campaign_id: str = typer.Option("campaign.cli.demo"),
    hypothesis_id: str = typer.Option("hypothesis.cli.demo"),
    hypothesis_text: str = typer.Option("CLI dry-run hypothesis."),
    claim_text: str = typer.Option("CLI dry-run wiring is inspectable."),
    literature_query: str = typer.Option("computational chemistry dry run"),
    task_id: str = typer.Option("task.cli.vasp.demo"),
    spec: Annotated[str | None, typer.Option()] = None,
    spec_file: Annotated[Path | None, typer.Option()] = None,
    workdir: Annotated[Path, typer.Option()] = _DEFAULT_WORKDIR,
) -> None:
    """Emit a campaign dry-run receipt without external compute."""
    if spec is not None and spec_file is not None:
        raise typer.BadParameter("provide exactly one of --spec or --spec-file")
    if spec is not None:
        payload = build_campaign_dry_run_cli_payload_from_spec(
            _load_json_object_text_option(spec, "--spec"),
            workdir=workdir.resolve(),
        )
    elif spec_file is not None:
        payload = build_campaign_dry_run_cli_payload_from_spec(
            _load_json_object_option(spec_file, "--spec-file"),
            workdir=workdir.resolve(),
        )
    else:
        payload = build_campaign_dry_run_cli_payload(
            campaign_id=campaign_id,
            hypothesis_id=hypothesis_id,
            hypothesis_text=hypothesis_text,
            claim_text=claim_text,
            literature_query=literature_query,
            task_id=task_id,
            workdir=workdir.resolve(),
        )
    typer.echo(json.dumps(payload, indent=2, sort_keys=True))


@campaign_app.command("plan")
def campaign_plan(
    spec: Annotated[str | None, typer.Option()] = None,
    spec_file: Annotated[Path | None, typer.Option()] = None,
) -> None:
    """Emit a campaign plan from a JSON spec without side effects."""
    if (spec is None) == (spec_file is None):
        raise typer.BadParameter("provide exactly one of --spec or --spec-file")
    spec_source = "--spec"
    spec_text = spec
    if spec_file is not None:
        payload = build_campaign_plan_cli_payload(
            _load_json_object_option(spec_file, "--spec-file")
        )
        typer.echo(json.dumps(payload, indent=2, sort_keys=True))
        return

    try:
        raw_spec = json.loads(spec_text or "")
    except json.JSONDecodeError as exc:
        raise typer.BadParameter(f"{spec_source} must be a JSON object: {exc.msg}") from exc
    if not isinstance(raw_spec, Mapping):
        raise typer.BadParameter(f"{spec_source} must contain a JSON object")

    payload = build_campaign_plan_cli_payload(cast(Mapping[str, object], raw_spec))
    typer.echo(json.dumps(payload, indent=2, sort_keys=True))


@ops_app.command("projection")
def ops_projection(
    receipt: Annotated[str | None, typer.Option()] = None,
    receipt_file: Annotated[Path | None, typer.Option()] = None,
) -> None:
    """Emit read-only projection and report DTOs from a dry-run receipt."""
    if (receipt is None) == (receipt_file is None):
        raise typer.BadParameter("provide exactly one of --receipt or --receipt-file")
    try:
        if receipt_file is not None:
            payload = build_projection_surface_from_dry_run_payload(
                _load_json_object_option(receipt_file, "--receipt-file")
            )
        else:
            payload = build_projection_surface_from_dry_run_payload(
                _load_json_object_text_option(receipt or "", "--receipt")
            )
    except ValueError as exc:
        raise typer.BadParameter(str(exc)) from exc
    typer.echo(json.dumps(payload, indent=2, sort_keys=True))


@ops_app.command("report")
def ops_report(
    projection: Annotated[Path, typer.Option(help="Existing workbench projection.json")],
    static_root: Annotated[Path, typer.Option(help="Research workbench static assets")],
    output: Annotated[Path, typer.Option(help="New standalone HTML file; never overwritten")],
) -> None:
    """Save a fixed offline review report without running a calculation."""
    from chem_compute_ops.workbench_report import export_workbench_report
    from chem_compute_ops.workbench_runtime import ProjectionReadError

    try:
        result = export_workbench_report(projection, static_root=static_root, output_path=output)
    except (OSError, ValueError, ProjectionReadError) as exc:
        raise typer.BadParameter(str(exc)) from exc
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))


@validate_app.command("campaign-spec")
def validate_campaign_spec(
    spec: Annotated[str | None, typer.Option()] = None,
    spec_file: Annotated[Path | None, typer.Option()] = None,
) -> None:
    """Validate a campaign spec without side effects."""
    if (spec is None) == (spec_file is None):
        raise typer.BadParameter("provide exactly one of --spec or --spec-file")
    if spec_file is not None:
        payload = build_campaign_spec_validation_cli_payload(
            _load_json_object_option(spec_file, "--spec-file")
        )
        typer.echo(json.dumps(payload, indent=2, sort_keys=True))
        return

    payload = build_campaign_spec_validation_cli_payload(
        _load_json_object_text_option(spec or "", "--spec")
    )
    typer.echo(json.dumps(payload, indent=2, sort_keys=True))


def _load_json_object_text_option(text: str, option_name: str) -> Mapping[str, object]:
    try:
        raw_spec = json.loads(text)
    except json.JSONDecodeError as exc:
        raise typer.BadParameter(f"{option_name} must be a JSON object: {exc.msg}") from exc
    if not isinstance(raw_spec, Mapping):
        raise typer.BadParameter(f"{option_name} must contain a JSON object")
    return cast(Mapping[str, object], raw_spec)


def _load_json_object_option(path: Path, option_name: str) -> Mapping[str, object]:
    try:
        spec_text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise typer.BadParameter(f"{option_name} could not be read: {exc}") from exc
    try:
        raw_spec = json.loads(spec_text)
    except json.JSONDecodeError as exc:
        raise typer.BadParameter(f"{option_name} must be a JSON object: {exc.msg}") from exc
    if not isinstance(raw_spec, Mapping):
        raise typer.BadParameter(f"{option_name} must contain a JSON object")
    return cast(Mapping[str, object], raw_spec)


def _load_model_json_option[T](
    *,
    text: str | None,
    path: Path | None,
    text_option: str,
    file_option: str,
    model: type[T],
) -> T:
    if (text is None) == (path is None):
        raise typer.BadParameter(f"provide exactly one of {text_option} or {file_option}")
    payload = (
        _load_json_object_option(path, file_option)
        if path is not None
        else _load_json_object_text_option(text or "", text_option)
    )
    try:
        return model(**dict(payload))
    except ValidationError as exc:
        raise typer.BadParameter(f"{text_option} payload is invalid: {exc}") from exc


def _split_csv_option(value: str, option_name: str) -> list[str]:
    values = [part.strip() for part in value.split(",") if part.strip()]
    if not values:
        raise typer.BadParameter(f"{option_name} must contain at least one value")
    return values


def _authorization_from_cli(
    *,
    schema_version: str,
    authorization_id: str | None,
    authorization_file: Path | None,
    runner_profile: str,
    action: str,
    command: str | None,
    side_effect_field: str,
) -> ComputeAuthorization | None:
    if authorization_id is not None and authorization_file is not None:
        raise typer.BadParameter("provide only one of --authorization-id or --authorization-file")
    if authorization_id is not None:
        _emit_authorization_required(
            schema_version=schema_version,
            action=action,
            runner_profile=runner_profile,
            side_effect_field=side_effect_field,
            failure_kind="authorization_ticket_required",
            failure_message="provide --authorization-file containing AuthorizationTicketModel",
        )
    if authorization_file is not None:
        payload = _load_json_object_option(authorization_file, "--authorization-file")
        try:
            ticket = AuthorizationTicketModel.model_validate(dict(payload))
        except ValidationError as exc:
            raise typer.BadParameter(
                f"authorization file must contain AuthorizationTicketModel: {exc}"
            ) from exc
        purpose = f"Authorize local fake runner {action} only."
        gate = validate_authorization_ticket_for_side_effect(
            ticket,
            action=action,
            target_environment="local",
            operator="chem-compute-cli",
            purpose=purpose,
            runner_profile_ref=runner_profile,
            command=command,
            requested_resources={
                "max_walltime_minutes": 0,
                "max_nodes": 0,
                "max_cpus": 0,
                "max_gpus": 0,
                "max_storage_gb": 0.0,
            },
        )
        if gate.status != GateStatus.PASS:
            _emit_authorization_refused(
                schema_version=schema_version,
                action=action,
                runner_profile=runner_profile,
                side_effect_field=side_effect_field,
                blockers=list(gate.blockers),
            )
        return build_compute_authorization_from_ticket(
            ticket,
            operator="chem-compute-cli",
            purpose=purpose,
        )
    if authorization_id is None:
        return None
    return None


def _require_cli_authorization(
    *,
    schema_version: str,
    action: str,
    authorization_id: str | None,
    authorization_file: Path | None,
    runner_profile: str,
    command: str | None,
) -> ComputeAuthorization:
    authorization = _authorization_from_cli(
        schema_version=schema_version,
        authorization_id=authorization_id,
        authorization_file=authorization_file,
        runner_profile=runner_profile,
        action=action,
        command=command,
        side_effect_field="runner_action_performed",
    )
    if authorization is None:
        _emit_authorization_required(
            schema_version=schema_version,
            action=action,
            runner_profile=runner_profile,
            side_effect_field="runner_action_performed",
        )
    return authorization


def _ensure_local_fake_runner_profile(
    *,
    schema_version: str,
    action: str,
    runner_profile: str,
    side_effect_field: str,
) -> None:
    if runner_profile == "local.fake":
        return
    _emit_runner_profile_blocked(
        schema_version=schema_version,
        action=action,
        runner_profile=runner_profile,
        side_effect_field=side_effect_field,
    )


def _local_fake_response_fields(
    *, simulated_output_collected: bool = False
) -> dict[str, object]:
    """Return explicit top-level labels for the development-only fake runner.

    The legacy action status (``submitted``, ``logs_read`` or ``collected``)
    remains intact for existing clients.  These fields make it impossible to
    mistake that status, or a ``memory://`` artifact, for a scheduler/process
    or real output result.
    """

    return {
        "source_mode": "local.fake",
        "backend": "local.fake",
        "simulation_only": True,
        "simulation_status": "simulation_only",
        "scheduler_accepted": False,
        "scheduler_query_performed": False,
        "process_started": False,
        "real_process_started": False,
        "output_collected": False,
        "real_output_collected": False,
        "simulated_output_collected": simulated_output_collected,
        "artifact_source_mode": "memory_only",
        "artifact_evidence_eligible": False,
        "output_parsed": False,
        "scientific_qualification_passed": False,
        "evidence_recorded": False,
        "claim_release_allowed": False,
        "qualification_ceiling": "fixture_only",
        "evidence_eligible": False,
        "claim_eligible": False,
    }


def _local_fake_stage_response(
    *,
    run_id: str | None = None,
    simulated_output_collected: bool = False,
    blockers: list[str] | None = None,
) -> dict[str, object]:
    """Build the shared stage envelope while retaining fake output separately."""

    return build_stage_response(
        source_mode="local.fake",
        backend="local.fake",
        execution_requested=True,
        run_id=run_id,
        attempt_id=run_id,
        # ``output_collected`` intentionally stays false: memory:// is a
        # simulation artifact and cannot be evidence or scientific output.
        output_collected=False,
        blockers=blockers or [],
    ) | {"simulated_output_collected": simulated_output_collected}


def _emit_authorization_required(
    *,
    schema_version: str,
    action: str,
    runner_profile: str,
    side_effect_field: str,
    failure_kind: str = "authorization_required",
    failure_message: str = "provide --authorization-file containing AuthorizationTicketModel",
) -> NoReturn:
    payload = {
        "schema_version": schema_version,
        "action": action,
        "status": "blocked",
        "authorization_required": True,
        "runner_profile": runner_profile,
        side_effect_field: False,
        "failure": {
            "kind": failure_kind,
            "message": failure_message,
            "retryable": False,
        },
        "next_actions": [
            "create_authorization_ticket_with_chem_compute_auth_create_compute",
            "provide_authorization_file_and_retry",
        ],
        "scientific_success_claimed": False,
        "remote_mutation_performed": False,
        **(_local_fake_response_fields() if runner_profile == "local.fake" else {}),
    }
    typer.echo(json.dumps(payload, indent=2, sort_keys=True))
    raise typer.Exit(3)


def _emit_authorization_refused(
    *,
    schema_version: str,
    action: str,
    runner_profile: str,
    side_effect_field: str,
    blockers: list[str],
) -> NoReturn:
    payload = {
        "schema_version": schema_version,
        "action": action,
        "status": "blocked",
        "authorization_required": True,
        "runner_profile": runner_profile,
        side_effect_field: False,
        "failure": {
            "kind": "authorization_ticket_refused",
            "message": "authorization ticket validation failed",
            "blockers": blockers,
            "retryable": False,
        },
        "next_actions": [
            "review_authorization_ticket_blockers",
            "create_new_authorization_ticket_addressing_blockers",
            "manual_operator_review_if_policy_conflict",
        ],
        "scientific_success_claimed": False,
        "remote_mutation_performed": False,
        **(_local_fake_response_fields() if runner_profile == "local.fake" else {}),
    }
    typer.echo(json.dumps(payload, indent=2, sort_keys=True))
    raise typer.Exit(3)


def _emit_runner_profile_blocked(
    *,
    schema_version: str,
    action: str,
    runner_profile: str,
    side_effect_field: str,
) -> NoReturn:
    payload = {
        "schema_version": schema_version,
        "action": action,
        "status": "blocked",
        "authorization_required": True,
        "runner_profile": runner_profile,
        side_effect_field: False,
        "failure": {
            "kind": "runner_profile_not_available",
            "message": "this CLI slice only exposes local.fake runner behavior",
            "retryable": False,
        },
        "next_actions": [
            "use_local_fake_runner_profile_for_dry_run",
            "use_production_api_for_remote_runner_profiles",
            "manual_ssh_submission_if_cli_unavailable",
        ],
        "scientific_success_claimed": False,
        "remote_mutation_performed": False,
    }
    typer.echo(json.dumps(payload, indent=2, sort_keys=True))
    raise typer.Exit(4)


def _execution_package(
    *,
    task_id: str,
    runner_profile: str,
    authorization: ComputeAuthorization,
    command: str,
) -> ExecutionPackage:
    return ExecutionPackage(
        execution_package_id=f"execution-package.{task_id}",
        mission_ref=DomainRef(ref_id=f"mission.{task_id}", ref_type="mission"),
        task_graph_ref=DomainRef(ref_id=f"task-graph.{task_id}", ref_type="task_graph"),
        node_ref=DomainRef(ref_id=task_id, ref_type="task_node"),
        capability_ref=DomainRef(ref_id="capability.runner-port", ref_type="capability"),
        engine_or_provider_ref=DomainRef(ref_id="engine.vasp.default", ref_type="engine"),
        authorization_ticket_ref=authorization.ref(),
        materialized_input_refs=[
            DomainRef(ref_id=f"artifact.input.{task_id}", ref_type="artifact")
        ],
        runner_profile_ref=runner_profile,
        command_or_submission_descriptor=command,
        expected_artifact_roles=[ArtifactRole.LOG],
        collect_policy="collect declared fake-runner log artifacts only",
        failure_policy="classify runner failures without scientific qualification",
    )


def _run_handle(run_id: str, task_id: str, runner_profile: str) -> RunHandle:
    return RunHandle(
        run_id=run_id,
        task_id=task_id,
        runner_profile_id=runner_profile,
        external_id=f"fake-{task_id}",
    )


def _failure_payload(failure: object | None) -> dict[str, object] | None:
    if failure is None:
        return None
    if hasattr(failure, "model_dump"):
        return cast(dict[str, object], failure.model_dump(mode="json"))
    return {"kind": "unknown", "message": str(failure), "retryable": False}


if __name__ == "__main__":
    app()
