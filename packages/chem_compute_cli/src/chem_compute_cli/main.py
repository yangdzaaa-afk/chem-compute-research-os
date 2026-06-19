from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import typer

app = typer.Typer(help="chem-compute Research OS CLI")
dev_app = typer.Typer(help="Developer commands")
plugin_app = typer.Typer(help="Plugin commands")
app.add_typer(dev_app, name="dev")
app.add_typer(plugin_app, name="plugin")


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


if __name__ == "__main__":
    app()
