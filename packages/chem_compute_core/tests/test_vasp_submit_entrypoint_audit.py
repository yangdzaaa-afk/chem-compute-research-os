from __future__ import annotations

import ast
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
VASP_PACKAGE_ROOT = PROJECT_ROOT / "packages" / "chem_compute_vasp" / "src" / "chem_compute_vasp"
VASP_MCP_SERVER = PROJECT_ROOT / "tools" / "mcp" / "servers" / "vasp.py"
VASP_MCP_SERVICES = PROJECT_ROOT / "tools" / "mcp" / "servers" / "vasp_services.py"


def _call_name(node: ast.expr) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        owner = _call_name(node.value)
        return f"{owner}.{node.attr}" if owner else node.attr
    return ""


def _parse(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def test_vasp_runner_submission_is_owned_only_by_submission_service() -> None:
    runner_request_constructors: list[tuple[str, str]] = []
    runner_submit_calls: list[tuple[str, str]] = []

    for path in sorted(VASP_PACKAGE_ROOT.glob("*.py")):
        if path.name.startswith("._"):  # macOS AppleDouble sidecar on exFAT
            continue
        for node in ast.walk(_parse(path)):
            if not isinstance(node, ast.Call):
                continue
            call_name = _call_name(node.func)
            if call_name.endswith("RunnerSubmitRequest"):
                runner_request_constructors.append((path.name, call_name))
            if call_name.endswith(".submit"):
                runner_submit_calls.append((path.name, call_name))

    assert runner_request_constructors == [("submission_service.py", "RunnerSubmitRequest")]
    assert runner_submit_calls == [("submission_service.py", "self._runner.submit")]


def test_vasp_mcp_submit_entrypoint_is_a_thin_service_adapter() -> None:
    host = _parse(VASP_MCP_SERVER)
    assert any(
        isinstance(node, ast.ImportFrom)
        and node.module == "servers.vasp_services"
        and any(alias.name == "submit_canonical_vasp_task" for alias in node.names)
        for node in host.body
    )
    tree = _parse(VASP_MCP_SERVICES)
    functions = {
        node.name: node
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }

    assert "execute_remote_vasp_submission" not in functions
    submit = functions["submit_canonical_vasp_task"]
    call_names = {_call_name(node.func) for node in ast.walk(submit) if isinstance(node, ast.Call)}

    assert "VaspSubmissionLocatorRequest" in call_names
    assert "service.submit" in call_names
    assert call_names.isdisjoint(
        {
            "execute_remote_vasp_submission",
            "remote_scheduler",
            "run_remote_process",
            "runner.submit",
            "_runner.submit",
            "self._runner.submit",
        }
    )


def test_vasp_mcp_has_no_legacy_workdir_submit_authorization_contract() -> None:
    source = VASP_MCP_SERVER.read_text(encoding="utf-8")
    functions = {
        node.name
        for node in _parse(VASP_MCP_SERVER).body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }

    assert "validate_vasp_submit_authorization" not in functions
    assert "submit_canonical_vasp_task workdir=" not in source
    assert "remote_submit_canonical_vasp_task workdir=" not in source
