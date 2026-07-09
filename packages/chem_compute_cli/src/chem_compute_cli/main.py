from __future__ import annotations

import json
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Annotated, cast

import typer

from chem_compute_campaign import (
    build_campaign_dry_run_cli_payload,
    build_campaign_dry_run_cli_payload_from_spec,
    build_campaign_plan_cli_payload,
    build_campaign_spec_validation_cli_payload,
)
from chem_compute_ops import build_projection_surface_from_dry_run_payload

_DEFAULT_WORKDIR = Path(".")

app = typer.Typer(help="chem-compute Research OS CLI")
dev_app = typer.Typer(help="Developer commands")
plugin_app = typer.Typer(help="Plugin commands")
campaign_app = typer.Typer(help="Campaign commands")
ops_app = typer.Typer(help="Ops commands")
validate_app = typer.Typer(help="Validation commands")
app.add_typer(dev_app, name="dev")
app.add_typer(plugin_app, name="plugin")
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


if __name__ == "__main__":
    app()
