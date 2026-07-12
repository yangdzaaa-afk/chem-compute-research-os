from __future__ import annotations

import json
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Annotated, cast

import typer
from pydantic import ValidationError

from chem_compute_campaign import (
    MissionSeedRequest,
    ResearchDecisionPackageModel,
    build_campaign_dry_run_cli_payload,
    build_campaign_dry_run_cli_payload_from_spec,
    build_campaign_plan_cli_payload,
    build_campaign_spec_validation_cli_payload,
    build_mission_seed,
    compile_research_decision_task_graph,
)
from chem_compute_ops import build_projection_surface_from_dry_run_payload

_DEFAULT_WORKDIR = Path(".")

app = typer.Typer(help="chem-compute Research OS CLI")
dev_app = typer.Typer(help="Developer commands")
plugin_app = typer.Typer(help="Plugin commands")
mission_app = typer.Typer(help="Mission commands")
decision_app = typer.Typer(help="Decision commands")
campaign_app = typer.Typer(help="Campaign commands")
ops_app = typer.Typer(help="Ops commands")
validate_app = typer.Typer(help="Validation commands")
app.add_typer(dev_app, name="dev")
app.add_typer(plugin_app, name="plugin")
app.add_typer(mission_app, name="mission")
app.add_typer(decision_app, name="decision")
app.add_typer(campaign_app, name="campaign")
app.add_typer(ops_app, name="ops")
app.add_typer(validate_app, name="validate")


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


@plugin_app.command("list")
def plugin_list() -> None:
    """List discovered plugins. Full discovery is implemented later."""
    for plugin_id in ["vasp.default", "gaussian.default", "md.default", "ml.default"]:
        typer.echo(plugin_id)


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
        package = ResearchDecisionPackageModel(**dict(package_payload))
    except (TypeError, ValueError, ValidationError) as exc:
        raise typer.BadParameter(
            f"research decision package is invalid: {exc}"
        ) from exc

    blockers: list[str] = []
    task_graph_payload: dict[str, object] | None = None
    authoritative_refs: dict[str, str] = {
        "research_decision_package": package.research_decision_package_id,
    }
    if package.decision_approved_for_taskgraph:
        try:
            task_graph = compile_research_decision_task_graph(
                package,
                task_graph_id=task_graph_id,
                campaign_ref=campaign_id,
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


def _split_csv_option(value: str, option_name: str) -> list[str]:
    values = [part.strip() for part in value.split(",") if part.strip()]
    if not values:
        raise typer.BadParameter(f"{option_name} must contain at least one value")
    return values


if __name__ == "__main__":
    app()
