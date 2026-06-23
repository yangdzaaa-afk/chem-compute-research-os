from __future__ import annotations

from pathlib import Path

from chem_mcp_shared import JsonDict, ToolSpec, object_schema

CODEX_HOME = Path.home() / ".codex"
CODEX_CONFIG = CODEX_HOME / "config.toml"
CODEX_MCP_ROOT = CODEX_HOME / "mcp"
SKILL_ROOTS = [
    Path.home() / ".codex-switcher" / "skills",
    Path.home() / ".agents" / "skills",
    Path.home() / ".cc-switch" / "skills",
]


def tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            name="codex_ops_profile",
            description="Return Codex home, config, MCP root, and skill roots.",
            input_schema=object_schema({}),
            handler=codex_ops_profile,
        ),
        ToolSpec(
            name="codex_ops_list_mcp_config",
            description="List Codex MCP server blocks from config.toml.",
            input_schema=object_schema({}),
            handler=codex_ops_list_mcp_config,
        ),
        ToolSpec(
            name="codex_ops_list_skills",
            description="List installed Codex skills from audited local skill roots.",
            input_schema=object_schema(
                {
                    "filter": {"type": "string"},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 500},
                }
            ),
            handler=codex_ops_list_skills,
        ),
        ToolSpec(
            name="codex_ops_check_wrapper",
            description="Check whether a Codex MCP wrapper exists in the local MCP root.",
            input_schema=object_schema({"script": {"type": "string"}}, required=["script"]),
            handler=codex_ops_check_wrapper,
        ),
        ToolSpec(
            name="codex_ops_read_config_snippet",
            description="Read a bounded snippet of Codex config.toml around a marker.",
            input_schema=object_schema(
                {
                    "marker": {"type": "string"},
                    "context_lines": {"type": "integer", "minimum": 0, "maximum": 20},
                },
                required=["marker"],
            ),
            handler=codex_ops_read_config_snippet,
        ),
    ]


def codex_ops_profile(_arguments: JsonDict) -> JsonDict:
    return {
        "status": "ok",
        "codex_home": str(CODEX_HOME),
        "config": {"path": str(CODEX_CONFIG), "exists": CODEX_CONFIG.exists()},
        "mcp_root": {"path": str(CODEX_MCP_ROOT), "exists": CODEX_MCP_ROOT.exists()},
        "skill_roots": [{"path": str(path), "exists": path.exists()} for path in SKILL_ROOTS],
    }


def codex_ops_list_mcp_config(_arguments: JsonDict) -> JsonDict:
    text = (
        CODEX_CONFIG.read_text(encoding="utf-8", errors="replace") if CODEX_CONFIG.exists() else ""
    )
    servers = []
    for line in text.splitlines():
        stripped = line.strip()
        if (
            stripped.startswith("[mcp_servers.")
            and stripped.endswith("]")
            and not stripped.endswith(".env]")
        ):
            servers.append(stripped.removeprefix("[mcp_servers.").removesuffix("]"))
    return {
        "status": "ok",
        "config_path": str(CODEX_CONFIG),
        "server_count": len(servers),
        "servers": servers,
    }


def codex_ops_list_skills(arguments: JsonDict) -> JsonDict:
    filter_text = str(arguments.get("filter") or "").lower()
    limit = int(arguments.get("limit") or 100)
    skills = []
    for root in SKILL_ROOTS:
        if not root.exists():
            continue
        for skill_file in root.rglob("SKILL.md"):
            name = skill_file.parent.name
            if (
                filter_text
                and filter_text not in name.lower()
                and filter_text not in str(skill_file).lower()
            ):
                continue
            skills.append({"name": name, "path": str(skill_file)})
            if len(skills) >= limit:
                return {"status": "ok", "skills": skills, "truncated": True}
    return {"status": "ok", "skills": skills, "truncated": False}


def codex_ops_check_wrapper(arguments: JsonDict) -> JsonDict:
    script = str(arguments["script"])
    path = CODEX_MCP_ROOT / script
    return {
        "status": "ok" if path.exists() else "missing",
        "script": script,
        "path": str(path),
        "exists": path.exists(),
        "size": path.stat().st_size if path.exists() else None,
    }


def codex_ops_read_config_snippet(arguments: JsonDict) -> JsonDict:
    marker = str(arguments["marker"])
    context = int(arguments.get("context_lines") or 3)
    lines = CODEX_CONFIG.read_text(encoding="utf-8", errors="replace").splitlines()
    matches = [index for index, line in enumerate(lines) if marker in line]
    snippets = []
    for index in matches[:5]:
        start = max(0, index - context)
        end = min(len(lines), index + context + 1)
        snippets.append({"line": index + 1, "text": "\n".join(lines[start:end])})
    return {"status": "ok", "marker": marker, "match_count": len(matches), "snippets": snippets}
