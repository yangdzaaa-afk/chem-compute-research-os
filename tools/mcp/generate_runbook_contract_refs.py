"""Generate current VASP/Gaussian MCP tool and schema references for runbooks."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[2]
for _src in sorted((_REPO_ROOT / "packages").glob("*/src"), reverse=True):
    sys.path.insert(0, str(_src))
sys.path.insert(0, str(_REPO_ROOT / "tools" / "mcp"))

from chem_mcp_server import build_tools  # noqa: E402


def _required(schema: dict[str, Any]) -> list[str]:
    value = schema.get("required", [])
    return [str(item) for item in value] if isinstance(value, list) else []


def _server_section(server: str) -> list[str]:
    tools = build_tools(server)
    rows = [
        f"## `{server}`",
        "",
        "Call through `chem_compute_call_tool` with this server name. Direct server invocation is diagnostic only.",
        "",
        "| Tool | Required input fields | Read-only hint |",
        "|---|---|---|",
    ]
    for name, spec in sorted(tools.items()):
        required = ", ".join(f"`{item}`" for item in _required(spec.input_schema)) or "none"
        read_only = str((spec.annotations or {}).get("readOnlyHint", "unspecified")).lower()
        rows.append(f"| `{name}` | {required} | `{read_only}` |")
    rows.extend(["", f"Tool count: `{len(tools)}`", ""])
    return rows


def generate(output: Path) -> None:
    lines = [
        "# Generated Chem Compute MCP Runbook Contract References",
        "",
        "Generated from current repository `tools/mcp/chem_mcp_server.py`.",
        "Do not hand-edit this file; rerun `generate_runbook_contract_refs.py` after MCP catalog changes.",
        "",
        "The references are discovery/schema evidence only. They do not authorize execution, prove durable authority, or establish scientific success.",
        "",
    ]
    for server in ("vasp", "gaussian"):
        lines.extend(_server_section(server))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(lines), encoding="utf-8", newline="\n")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("docs/mcp/VASP_GAUSSIAN_TOOL_CONTRACTS.md"),
    )
    args = parser.parse_args()
    generate(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
