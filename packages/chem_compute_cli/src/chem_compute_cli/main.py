from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Annotated

import typer

from chem_compute_campaign import build_campaign_dry_run_cli_payload

_DEFAULT_WORKDIR = Path(".")

app = typer.Typer(help="chem-compute Research OS CLI")
dev_app = typer.Typer(help="Developer commands")
plugin_app = typer.Typer(help="Plugin commands")
campaign_app = typer.Typer(help="Campaign commands")
app.add_typer(dev_app, name="dev")
app.add_typer(plugin_app, name="plugin")
app.add_typer(campaign_app, name="campaign")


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
    workdir: Annotated[Path, typer.Option()] = _DEFAULT_WORKDIR,
) -> None:
    """Emit a campaign dry-run receipt without external compute."""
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


if __name__ == "__main__":
    app()
