from __future__ import annotations

import importlib.util
import json
import shlex
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[3]


def _load_interface():
    path = ROOT / "tools" / "codex_install.py"
    spec = importlib.util.spec_from_file_location("chem_compute_codex_install_test", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_check_report_is_codex_machine_readable_and_scope_limited() -> None:
    interface = _load_interface()

    report = interface.build_check_report(ROOT)

    assert report["schema_version"] == "chem.compute.codex_install_check.v1"
    assert "current Chem Compute source packages" in report["managed_scope"]
    assert (
        "VASP, Gaussian, Slurm, MPI, GROMACS, and other cluster software" in report["not_managed"]
    )
    assert report["next_actions"]
    assert report["optional_services"]["authentication"] == "not_checked"
    assert report["optional_services"]["feature_validation"] == "not_checked"
    assert all(
        action["automatic"] is False
        for action in report["next_actions"]
        if action["kind"] == "install_python_dependencies"
    )


def test_install_project_uses_existing_portable_installer_without_codex_registration(
    monkeypatch,
    tmp_path: Path,
) -> None:
    interface = _load_interface()
    calls = []
    monkeypatch.setattr(interface.platform, "system", lambda: "Linux")

    def fake_install(path):
        calls.append(path)
        path.mkdir()
        (path / "launch.py").write_text("# isolated dispatcher fixture, not an installation\n")
        return path

    monkeypatch.setattr(
        interface, "_load_installer", lambda source: SimpleNamespace(install=fake_install)
    )
    monkeypatch.setattr(interface, "_python_status", lambda: {"supported": True})

    result = interface.install_project(tmp_path / "program with spaces", ROOT)

    assert result["status"] in {"installed", "installed_needs_dependencies"}
    assert result["codex_config_changed"] is False
    install_root = Path(result["install_root"])
    assert (install_root / "launch.py").is_file()
    assert calls == [install_root]
    assert shlex.split(result["launch_command"]) == result["launch_argv"]
    assert result["launch_argv"] == [
        sys.executable,
        "-I",
        str(install_root / "launch.py"),
        "--server",
        "compute",
    ]
    assert any(action["kind"] == "verify_install" for action in result["next_actions"])
    assert not any(action["kind"] == "install_project" for action in result["next_actions"])
    assert result["workbench_argv"] == [
        sys.executable,
        "-I",
        str(install_root / "launch.py"),
        "--workbench",
    ]
    assert result["workbench_projection_required"] is True
    assert not (tmp_path / "config.toml").exists()


def test_check_preserves_virtualenv_interpreter_path(monkeypatch, tmp_path):
    interface = _load_interface()
    executable = tmp_path / "venv" / "bin" / "python"
    executable.parent.mkdir(parents=True)
    executable.symlink_to(sys.executable)
    monkeypatch.setattr(interface.sys, "executable", str(executable))
    assert interface._python_status()["executable"] == str(executable)


@pytest.mark.parametrize(
    ("version", "supported"),
    [((3, 11, 99), False), ((3, 12, 0), True), ((3, 13, 0), True), ((3, 14, 0), True)],
)
def test_installer_python_support_starts_at_312(monkeypatch, version, supported):
    interface = _load_interface()
    monkeypatch.setattr(interface.sys, "version_info", version)

    assert interface._python_status()["supported"] is supported
    assert interface._python_status()["required"] == ">=3.12"


def test_invalid_source_does_not_report_ready_or_call_installer(monkeypatch, tmp_path):
    interface = _load_interface()
    assert interface.build_check_report(tmp_path)["status"] == "invalid_source"
    monkeypatch.setattr(
        interface, "_load_installer", lambda *_: pytest.fail("invalid source must not install")
    )
    result = interface.install_project(tmp_path / "output", tmp_path)
    assert result["status"] == "blocked_source"
    assert not (tmp_path / "output").exists()


def test_verify_does_not_treat_unclassified_launcher_output_as_verified(tmp_path):
    interface = _load_interface()
    launch = tmp_path / "launch.py"
    launch.write_text("import json, sys\nprint(json.dumps({'python':sys.executable}))\n")
    result = interface.verify_install(tmp_path)
    assert result["status"] == "needs_attention"
    assert result["integrity_verified"] is False
    assert result["runtime_handshake_verified"] is False
    assert result["runtime_handshake_status"] == "not_checked"
    assert result["launcher"]["python"] == sys.executable


def test_verify_separates_manifest_installed_and_runtime_handshake_status(tmp_path):
    interface = _load_interface()
    launch = tmp_path / "launch.py"
    launch.write_text(
        "import json\n"
        "print(json.dumps({"
        "'status':'ok','source_integrity_verified':False,"
        "'source_integrity_status':'not_checked','manifest_integrity_verified':True,"
        "'installed_integrity_verified':True,'runtime_imports_verified':True,"
        "'runtime_handshake_verified':False,'runtime_handshake_status':'not_checked',"
        "'verified_files':12}))\n",
        encoding="utf-8",
    )
    result = interface.verify_install(tmp_path)
    assert result["status"] == "verified"
    assert result["integrity_verified"] is True
    assert result["source_integrity_verified"] is False
    assert result["source_integrity_status"] == "not_checked"
    assert result["manifest_integrity_verified"] is True
    assert result["installed_integrity_verified"] is True
    assert result["runtime_imports_verified"] is True
    assert result["runtime_handshake_verified"] is False
    assert result["runtime_handshake_status"] == "not_checked"


def test_verify_preserves_integrity_pass_when_import_dependency_is_missing(tmp_path):
    interface = _load_interface()
    launch = tmp_path / "launch.py"
    launch.write_text(
        "import json, sys\n"
        "print(json.dumps({"
        "'status':'failed','error_code':'runtime_dependency_missing',"
        "'manifest_integrity_verified':True,'installed_integrity_verified':True,"
        "'runtime_imports_verified':False,'verified_files':12}))\n"
        "sys.exit(2)\n",
        encoding="utf-8",
    )
    result = interface.verify_install(tmp_path)
    assert result["status"] == "needs_attention"
    assert result["integrity_verified"] is True
    assert result["manifest_integrity_verified"] is True
    assert result["installed_integrity_verified"] is True
    assert result["runtime_imports_verified"] is False
    assert result["runtime_handshake_verified"] is False


@pytest.mark.parametrize(
    "failure", [OSError("cannot start"), subprocess.TimeoutExpired("launcher", 120)]
)
def test_verify_returns_structured_process_errors(monkeypatch, tmp_path, failure):
    interface = _load_interface()
    (tmp_path / "launch.py").write_text("# fixture\n")

    def fail(*args, **kwargs):
        assert kwargs["timeout"] == 120
        raise failure

    monkeypatch.setattr(interface.subprocess, "run", fail)
    result = interface.verify_install(tmp_path)
    assert result["status"] == "needs_attention"
    assert result["error"]["type"] == type(failure).__name__
    assert result["codex_config_changed"] is False


def test_dependency_hints_are_quoted_and_do_not_execute(monkeypatch):
    interface = _load_interface()
    monkeypatch.setattr(interface.platform, "system", lambda: "Linux")
    monkeypatch.setattr(
        interface,
        "_distribution_status",
        lambda name: {"name": name, "status": "missing", "version": None},
    )
    monkeypatch.setattr(
        interface.subprocess,
        "run",
        lambda *_args, **_kwargs: pytest.fail("check must not execute installers"),
    )
    result = interface.build_check_report(ROOT)
    action = next(a for a in result["next_actions"] if a["kind"] == "install_python_dependencies")
    assert action["automatic"] is False
    assert shlex.split(action["command"]) == action["argv"]
    assert action["argv"][0] == sys.executable


def test_check_subprocess_is_machine_readable_without_installing():
    result = subprocess.run(
        [sys.executable, str(ROOT / "tools/codex_install.py"), "check", "--json"],
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    assert result.returncode in (0, 2)
    payload = json.loads(result.stdout)
    assert payload["python"]["executable"] == sys.executable
    assert payload["status"] in {"ready", "needs_attention"}


def test_windows_hint_uses_powershell_literal_arguments(monkeypatch):
    interface = _load_interface()
    monkeypatch.setattr(interface.platform, "system", lambda: "Windows")
    assert interface._command(["C:\\Program Files\\python.exe", "O'Brien $x.py"]) == (
        "& 'C:\\Program Files\\python.exe' 'O''Brien $x.py'"
    )


def test_unsupported_python_stops_before_install(monkeypatch, tmp_path):
    interface = _load_interface()
    monkeypatch.setattr(interface, "_python_status", lambda: {"supported": False})
    monkeypatch.setattr(
        interface, "_load_installer", lambda *_: pytest.fail("must stop before install")
    )
    assert interface.install_project(tmp_path / "output", ROOT)["status"] == "blocked_python"
    assert not (tmp_path / "output").exists()


def test_failed_launcher_preserves_diagnostics(tmp_path):
    interface = _load_interface()
    (tmp_path / "launch.py").write_text(
        "import sys\nprint('invalid manifest',file=sys.stderr)\nsys.exit(3)\n"
    )
    result = interface.verify_install(tmp_path)
    assert result["status"] == "needs_attention"
    assert result["returncode"] == 3
    assert result["stderr"] == "invalid manifest"


def test_missing_launcher_does_not_spawn_process(monkeypatch, tmp_path):
    interface = _load_interface()
    monkeypatch.setattr(
        interface.subprocess,
        "run",
        lambda *_args, **_kwargs: pytest.fail("missing launcher must not spawn"),
    )
    assert interface.verify_install(tmp_path)["status"] == "missing_install"
