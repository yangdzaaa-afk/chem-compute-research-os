from __future__ import annotations

from importlib.machinery import SourceFileLoader
from pathlib import Path
from types import ModuleType
from typing import Any, cast

ROOT = Path(__file__).resolve().parents[3]


def load_runner() -> Any:
    script_path = ROOT / "tools" / "run_focused_tests.py"
    assert script_path.exists(), "focused test runner script should exist"
    loader = SourceFileLoader("run_focused_tests_for_tests", str(script_path))
    module = ModuleType(loader.name)
    module.__file__ = str(script_path)
    loader.exec_module(module)
    return cast(Any, module)


def test_package_src_paths_include_workspace_packages() -> None:
    runner = load_runner()

    src_paths = runner.collect_package_src_paths(ROOT)

    assert ROOT / "packages" / "chem_compute_core" / "src" in src_paths
    assert ROOT / "packages" / "chem_compute_vasp" / "src" in src_paths
    assert src_paths == sorted(set(src_paths))


def test_pythonpath_prepends_pytest_target_and_package_src_paths() -> None:
    runner = load_runner()
    pytest_target = ROOT / "work" / "pytest-target"
    existing_path = str(ROOT / "custom-src")

    env = runner.build_test_environment(
        repo_root=ROOT,
        pytest_target=pytest_target,
        base_env={"PYTHONPATH": existing_path},
    )

    pythonpath_entries = env["PYTHONPATH"].split(runner.path_separator())
    assert pythonpath_entries[0] == str(pytest_target)
    assert str(ROOT / "packages" / "chem_compute_core" / "src") in pythonpath_entries
    assert pythonpath_entries[-1] == existing_path


def test_pytest_command_uses_selected_python_and_selectors() -> None:
    runner = load_runner()
    python_executable = ROOT / "fake-python.exe"

    command = runner.compose_pytest_command(
        python_executable=python_executable,
        selectors=["packages/chem_compute_vasp/tests", "-q"],
    )

    assert command == [
        str(python_executable),
        "-m",
        "pytest",
        "packages/chem_compute_vasp/tests",
        "-q",
    ]


def test_dry_run_reports_plan_without_executing(monkeypatch: Any, capsys: Any) -> None:
    runner = load_runner()
    calls: list[list[str]] = []

    monkeypatch.setattr(runner, "run_command", lambda command, env: calls.append(command) or 99)

    exit_code = runner.main(
        ["--dry-run", "packages/chem_compute_vasp/tests/test_input_preview_compile.py", "-q"]
    )

    output = capsys.readouterr().out
    assert exit_code == 0
    assert calls == []
    assert "dry_run: true" in output
    assert "packages/chem_compute_vasp/tests/test_input_preview_compile.py" in output
    assert "work" in output and "pytest-target" in output
