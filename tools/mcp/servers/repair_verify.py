from __future__ import annotations

from chem_mcp_shared import (
    PROJECT_ROOT,
    JsonDict,
    ToolSpec,
    object_schema,
    optional_string,
    run_process,
)

MCP_TEST_TARGETS = [
    "packages/chem_compute_core/tests/test_project_mcp_catalog.py",
    "packages/chem_compute_core/tests/test_project_mcp_gaussian.py",
    "packages/chem_compute_core/tests/test_project_mcp_installer.py",
    "packages/chem_compute_core/tests/test_project_mcp_misc.py",
    "packages/chem_compute_core/tests/test_project_mcp_mlip.py",
    "packages/chem_compute_core/tests/test_project_mcp_postprocess.py",
    "packages/chem_compute_core/tests/test_project_mcp_remote.py",
    "packages/chem_compute_core/tests/test_project_mcp_router.py",
    "packages/chem_compute_core/tests/test_project_mcp_structure.py",
    "packages/chem_compute_core/tests/test_project_mcp_vasp_campaign.py",
    "packages/chem_compute_core/tests/test_project_mcp_vasp_family.py",
    "packages/chem_compute_core/tests/test_project_mcp_vasp_inputs.py",
]
MCP_TEST_COMMAND_TARGETS = " ".join(MCP_TEST_TARGETS)


def tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            name="repair_verify_profile",
            description="Return available repository verification commands.",
            input_schema=object_schema({}),
            handler=repair_verify_profile,
        ),
        ToolSpec(
            name="run_ruff",
            description="Run ruff against selected paths.",
            input_schema=object_schema(
                {
                    "paths": {"type": "array", "items": {"type": "string"}},
                    "workdir": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 3600},
                },
                required=["workdir"],
            ),
            handler=run_ruff,
        ),
        ToolSpec(
            name="run_pytest",
            description="Run pytest for a selected file or test node.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "workdir": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 3600},
                    "quiet": {"type": "boolean"},
                },
                required=["workdir"],
            ),
            handler=run_pytest,
        ),
        ToolSpec(
            name="run_compileall",
            description="Run Python compileall for selected paths.",
            input_schema=object_schema(
                {
                    "paths": {"type": "array", "items": {"type": "string"}},
                    "workdir": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 3600},
                },
                required=["workdir"],
            ),
            handler=run_compileall,
        ),
        ToolSpec(
            name="run_repo_contracts",
            description="Run tools/verify_repo_contracts.py.",
            input_schema=object_schema(
                {
                    "workdir": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 3600},
                },
                required=["workdir"],
            ),
            handler=run_repo_contracts,
        ),
        ToolSpec(
            name="classify_failure",
            description="Classify verification output into a repair failure family.",
            input_schema=object_schema({"output": {"type": "string"}}, required=["output"]),
            handler=classify_failure_tool,
        ),
        ToolSpec(
            name="repair_verify_bundle",
            description="Run a small verification bundle for MCP development.",
            input_schema=object_schema(
                {
                    "include_pytest": {"type": "boolean"},
                    "workdir": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 3600},
                }
            ),
            handler=repair_verify_bundle,
        ),
    ]


def repair_verify_profile(_arguments: JsonDict) -> JsonDict:
    return {
        "status": "ok",
        "repo_root": str(PROJECT_ROOT),
        "commands": {
            "ruff": "uv run ruff check",
            "pytest": "uv run pytest",
            "compileall": "uv run python -m compileall",
            "repo_contracts": "uv run python tools/verify_repo_contracts.py",
        },
        "default_bundle": [
            f"uv run ruff check tools/mcp {MCP_TEST_COMMAND_TARGETS}",
            "uv run python -m compileall tools/mcp",
            "uv run python tools/verify_repo_contracts.py",
        ],
    }


def run_ruff(arguments: JsonDict) -> JsonDict:
    paths = [str(path) for path in arguments.get("paths") or ["tools/mcp"]]
    return enrich(run_command(["uv", "run", "ruff", "check", *paths], arguments, "ruff"), "ruff")


def run_pytest(arguments: JsonDict) -> JsonDict:
    target = optional_string(arguments.get("target"))
    targets = [target] if target else MCP_TEST_TARGETS
    command = ["uv", "run", "pytest", *targets]
    if arguments.get("quiet", True):
        command.append("-q")
    return enrich(run_command(command, arguments, "pytest"), "pytest")


def run_compileall(arguments: JsonDict) -> JsonDict:
    paths = [str(path) for path in arguments.get("paths") or ["tools/mcp"]]
    return enrich(
        run_command(["uv", "run", "python", "-m", "compileall", *paths], arguments, "compileall"),
        "compileall",
    )


def run_repo_contracts(arguments: JsonDict) -> JsonDict:
    return enrich(
        run_command(
            ["uv", "run", "python", "tools/verify_repo_contracts.py"], arguments, "repo-contracts"
        ),
        "contract",
    )


def classify_failure_tool(arguments: JsonDict) -> JsonDict:
    output = str(arguments["output"])
    return {
        "status": "ok",
        "failure_class": classify_failure_text(output),
        "matched_output_preview": output[:500],
    }


def repair_verify_bundle(arguments: JsonDict) -> JsonDict:
    timeout = int(arguments.get("timeout_seconds") or 300)
    workdir = optional_string(arguments.get("workdir")) or str(PROJECT_ROOT)
    results = [
        run_ruff(
            {
                "paths": ["tools/mcp", *MCP_TEST_TARGETS],
                "workdir": workdir,
                "timeout_seconds": timeout,
            }
        ),
        run_compileall({"paths": ["tools/mcp"], "workdir": workdir, "timeout_seconds": timeout}),
        run_repo_contracts({"workdir": workdir, "timeout_seconds": timeout}),
    ]
    if arguments.get("include_pytest", True):
        results.append(
            run_pytest(
                {
                    "quiet": True,
                    "workdir": workdir,
                    "timeout_seconds": timeout,
                }
            )
        )
    return {
        "status": "completed"
        if all(result["status"] == "completed" for result in results)
        else "failed",
        "results": results,
    }


def run_command(command: list[str], arguments: JsonDict, tool_id: str) -> JsonDict:
    workdir = optional_string(arguments.get("workdir"))
    if not workdir:
        raise ValueError(
            "workdir is required; refusing to execute with an implicit project-root cwd"
        )
    return run_process(
        command=command,
        workdir=workdir,
        timeout_seconds=int(arguments.get("timeout_seconds") or 300),
        tool_id=tool_id,
        env_id="repo",
        side_effect_level="P1_local_verification",
        qualification_boundary="verification command result only",
    )


def enrich(result: JsonDict, default_class: str) -> JsonDict:
    if result["status"] == "completed":
        result["failure_class"] = None
    else:
        detected = classify_failure_text(
            str(result.get("stdout", "")) + "\n" + str(result.get("stderr", ""))
        )
        result["failure_class"] = detected if detected != "unknown" else default_class
    return result


def classify_failure_text(output: str) -> str:
    text = output.lower()
    if "ruff" in text or "would reformat" in text or "unused import" in text:
        return "ruff"
    if "pytest" in text or "failed " in text or "assertionerror" in text:
        return "pytest"
    if "modulenotfounderror" in text or "importerror" in text:
        return "import"
    if "jsonschema" in text or "schema" in text or "validationerror" in text:
        return "schema"
    if "filenotfounderror" in text or "no such file" in text or "path" in text:
        return "path"
    if "repository contracts" in text or "contract" in text:
        return "contract"
    if "fixture" in text or "golden" in text:
        return "fixture"
    if "ssh" in text or "slurm" in text or "squeue" in text or "remote" in text:
        return "remote"
    return "unknown"
