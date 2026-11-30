"""Reusable remote mutation fixtures, separate from collected regressions."""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any

from _mcp_test_helpers import ROOT


def import_mcp_server() -> Any:
    mcp_path = str(ROOT / "tools" / "mcp")
    if mcp_path not in sys.path:
        sys.path.insert(0, mcp_path)
    import chem_mcp_server

    return chem_mcp_server


def mutation_tool_specs(server: Any) -> dict[str, Any]:
    specs = [*server.remote_cluster_tools(), *server.remote_transfer_tools()]
    return {spec.name: spec for spec in specs}


def write_ticket(
    path: Path,
    *,
    command: str | list[str],
    scope: str,
    target: str = "yzw-cluster",
    expected_artifacts: list[str] | None = None,
    expires_at: str = "2099-01-01T00:00:00Z",
    resource_budget: str = "max_nodes=1 max_ntasks=8 max_walltime=00:10:00",
) -> Path:
    commands = [command] if isinstance(command, str) else command
    ticket_root = path.parent.resolve()
    policy_digest = hashlib.sha256(os.path.normcase(str(ticket_root)).encode("utf-8")).hexdigest()[
        :16
    ]
    path.write_text(
        "\n".join(
            [
                "authorization_id: auth.remote-mutation-test",
                "purpose: fixture-only remote mutation admission test",
                "operator: assistant",
                f"target: {target}",
                f"resource_budget: {resource_budget}",
                "walltime_budget: max_walltime=00:10:00",
                "allowed_commands:",
                *[f"- {json.dumps(item)}" for item in commands],
                "expected_artifacts:",
                *[f"- {json.dumps(artifact)}" for artifact in expected_artifacts or []],
                f"stop_condition: stop if path outside {scope}",
                "created_at: '2026-07-19T00:00:00Z'",
                f"expires_at: '{expires_at}'",
                f"ticket_root: {ticket_root}",
                f"ticket_root_policy_id: authorization-ticket-root.v1:{policy_digest}",
                "",
            ]
        ),
        encoding="utf-8",
    )
    return path
