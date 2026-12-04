"""CLI for the same project service actions exposed by the MCP domain."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Annotated, Any

import typer
from chem_compute_ops.service_backends import service_action

from chem_compute_cli.workbench_profile import resolve_runtime_environment

app = typer.Typer(
    help="Optional project storage, retrieval, cache and source-preserving migration."
)

ACTIONS = {
    "status": "Show project choices; --probe checks listeners and authenticated connections.",
    "connect": "Set a machine connection: service, connection, optional profile. Credentials stay in a private file.",
    "configure": "Select project backends: settings and optional expected_revision. No migration is implied.",
    "file-put": "Copy source into the selected project artifact backend; retain the source.",
    "file-get": "Read artifact_id into a new project destination; verify SHA-256.",
    "file-list": "List this project's registered file copies.",
    "file-inspect": "Inspect artifact_id and its verified copy locations.",
    "search-import": "Import source (format documents/sqlite/jsonl), optional embedding identity and activate.",
    "search-query": "Query the selected index: query, mode lexical/semantic, optional vector and top_k.",
    "migration-plan": "Preview source, kind files/search, settings and optional source format. No target writes.",
    "migration-apply": "Copy or rebuild migration_id without switching project settings; safe to resume.",
    "migration-verify": "Read back and hash-check migration_id target copies or vector records.",
    "migration-activate": "Verify migration_id and switch project settings if its configuration is unchanged.",
    "migration-rollback": "Restore migration_id previous settings; preserve all source and target data.",
    "migration-status": "Show migration_id progress and retained source inventory.",
}


def _command(action: Any) -> Any:
    def command(
        project: Annotated[Path, typer.Option("--project", help="Existing project root.")] = Path(
            "."
        ),
        request: Annotated[
            str, typer.Option(help="JSON object with the action's arguments.")
        ] = "{}",
        config: Annotated[Path | None, typer.Option(help="Machine services.json override.")] = None,
        probe: Annotated[
            bool, typer.Option(help="For status: check authentication, without writes.")
        ] = False,
    ) -> Any:
        # Reuse the existing host profile loader so CLI and Codex select the same
        # external project records. Explicit shell environment still wins.
        inherited = resolve_runtime_environment({})
        os.environ.update(
            {
                key: value
                for key, value in inherited.items()
                if key in {"CHEM_COMPUTE_EVIDENCE_ROOT", "CHEM_COMPUTE_SERVICES_CONFIG"}
            }
        )
        try:
            arguments = json.loads(request)
            if not isinstance(arguments, dict):
                raise ValueError("request_requires_json_object")
        except (ValueError, TypeError):
            typer.echo(json.dumps({"status": "error", "error": "invalid_request_json"}))
            raise typer.Exit(2) from None
        arguments.update(project_root=str(project), probe=probe)
        if config is not None:
            arguments["config_path"] = str(config)
        result = service_action(action, arguments)
        typer.echo(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2))
        if result.get("status") != "ok":
            raise typer.Exit(1)

    return command


for _action, _help in ACTIONS.items():
    app.command(name=_action, help=_help)(_command(_action))
