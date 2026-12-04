from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PRODUCT_PATH = (
    ROOT
    / "packages"
    / "chem_compute_gaussian"
    / "src"
    / ("chem_compute_gaussian")
    / "postprocess.py"
)
MCP_PATH = ROOT / "tools" / "mcp" / "servers" / "gaussian_input_tools.py"


def _call_name(node: ast.expr) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        prefix = _call_name(node.value)
        return f"{prefix}.{node.attr}" if prefix else node.attr
    return ""


def _function(tree: ast.Module, name: str) -> ast.FunctionDef:
    return next(
        node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == name
    )


def test_gaussian_postprocess_product_has_one_shared_runner_dispatch_owner() -> None:
    tree = ast.parse(PRODUCT_PATH.read_text(encoding="utf-8"), filename=str(PRODUCT_PATH))
    calls = [_call_name(node.func) for node in ast.walk(tree) if isinstance(node, ast.Call)]
    imports = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    }
    imports.update(node.module or "" for node in ast.walk(tree) if isinstance(node, ast.ImportFrom))

    assert calls.count("RunnerSubmitRequest") == 1
    assert calls.count("runner.submit") == 1
    assert "subprocess" not in imports
    assert not any(name.startswith("chem_compute_ops") for name in imports)
    assert "run_process" not in calls
    assert "run_remote_process" not in calls


def test_gaussian_postprocess_mcp_handler_is_a_no_execution_projection() -> None:
    tree = ast.parse(MCP_PATH.read_text(encoding="utf-8"), filename=str(MCP_PATH))
    handler = _function(tree, "gaussian_build_postprocess_node")
    calls = {_call_name(node.func) for node in ast.walk(handler) if isinstance(node, ast.Call)}

    assert "gaussian_product.build_gaussian_postprocess_node" in calls
    assert "run_process" not in calls
    assert "run_remote_process" not in calls
    assert not any(name.endswith(".submit") for name in calls)
