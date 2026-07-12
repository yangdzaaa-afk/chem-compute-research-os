from __future__ import annotations

from importlib.machinery import SourceFileLoader
from pathlib import Path
from types import ModuleType
from typing import Any, cast

ROOT = Path(__file__).resolve().parents[3]


def load_acceptance_selectors() -> Any:
    script_path = ROOT / "tools" / "acceptance_selectors.py"
    assert script_path.exists(), "acceptance selector tool should exist"
    loader = SourceFileLoader("acceptance_selectors_for_tests", str(script_path))
    module = ModuleType(loader.name)
    module.__file__ = str(script_path)
    loader.exec_module(module)
    return cast(Any, module)


def test_acceptance_selector_registry_covers_required_areas_without_full_suite_default() -> None:
    tool = load_acceptance_selectors()

    selectors = tool.select_acceptance_selectors(area="all")

    areas = {selector.area for selector in selectors}
    assert {
        "core",
        "runner",
        "vasp",
        "gaussian",
        "md",
        "ml",
        "campaign",
        "cli",
        "report",
    }.issubset(areas)
    assert all(selector.pytest_args for selector in selectors)
    assert all(selector.pytest_args[0] != "packages" for selector in selectors)
    assert all("test_" in selector.pytest_args[0] for selector in selectors)


def test_acceptance_selector_commands_use_focused_runner() -> None:
    tool = load_acceptance_selectors()
    selector = tool.select_acceptance_selectors(area="report")[0]

    command = tool.compose_selector_command(selector)

    assert command[:3] == [
        str(tool.DEFAULT_MANAGED_PYTHON),
        str(tool.RUN_FOCUSED_TESTS),
        selector.pytest_args[0],
    ]
    assert command[-1] == "-q"
    assert "pytest" not in command


def test_list_json_does_not_execute_selectors(monkeypatch: Any, capsys: Any) -> None:
    tool = load_acceptance_selectors()
    calls: list[list[str]] = []
    monkeypatch.setattr(tool, "run_command", lambda command: calls.append(command) or 99)

    exit_code = tool.main(["list", "--area", "report", "--format", "json"])

    output = capsys.readouterr().out
    assert exit_code == 0
    assert calls == []
    assert '"area": "report"' in output
    assert "test_ops_projection_cli.py" in output


def test_run_executes_only_selected_focused_commands(monkeypatch: Any) -> None:
    tool = load_acceptance_selectors()
    calls: list[list[str]] = []
    monkeypatch.setattr(tool, "run_command", lambda command: calls.append(command) or 0)

    exit_code = tool.main(["run", "--area", "report"])

    assert exit_code == 0
    assert calls
    assert all(str(tool.RUN_FOCUSED_TESTS) in command for command in calls)
    assert all("packages" not in command for command in calls)
    assert all(any("test_" in part for part in command) for command in calls)
