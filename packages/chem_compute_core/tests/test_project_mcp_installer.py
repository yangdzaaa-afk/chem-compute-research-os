from __future__ import annotations

import json
import os
import shutil
import subprocess
from hashlib import sha256
from pathlib import Path

import pytest
from _mcp_test_helpers import ROOT

# These cover the Windows-only PowerShell installer; macOS/Linux use tools/codex_install.py.
pytestmark = pytest.mark.skipif(
    shutil.which("powershell.exe") is None,
    reason="Windows PowerShell installer requires powershell.exe",
)


def test_local_codex_mcp_installer_router_profile_preserves_all_wrappers(
    tmp_path: Path,
) -> None:
    codex_mcp_root = tmp_path / "codex-mcp"
    config_path = tmp_path / "config.toml"
    protocol_python = _write_protocol_python(tmp_path)
    config_path.write_text(
        "\n".join(
            [
                "[mcp_servers.firecrawl]",
                'type = "stdio"',
                "command = 'node'",
                "",
                "[mcp_servers.chem-gaussian]",
                'type = "stdio"',
                "command = 'old-gaussian'",
                "",
                "[mcp_servers.chem-gaussian.env]",
                "CHEM_COMPUTE_REPO_ROOT = 'old-root'",
                "",
            ]
        ),
        encoding="utf-8",
    )
    result = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(ROOT / "tools" / "mcp" / "install_local_codex_mcp.ps1"),
            "-CodexMcpRoot",
            str(codex_mcp_root),
            "-RepoRoot",
            str(ROOT),
            "-ConfigPath",
            str(config_path),
            "-ProtocolPython",
            str(protocol_python),
            "-ConfigProfile",
            "router",
            "-UpdateConfig",
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    config_text = config_path.read_text(encoding="utf-8")

    assert payload["server_count"] == 29
    assert payload["installed_wrapper_count"] == 30
    assert payload["configured_server_count"] == 1
    assert payload["config_profile"] == "router"
    assert payload["protocol_python"] == str(protocol_python)
    assert (codex_mcp_root / "chem-compute-mcp.ps1").exists()
    assert (codex_mcp_root / "chem-gaussian-mcp.ps1").exists()
    assert (codex_mcp_root / "chem-vasp-mcp.ps1").exists()
    assert (codex_mcp_root / "chem-remote-cluster-mcp.ps1").exists()
    assert "[mcp_servers.firecrawl]" in config_text
    assert "[mcp_servers.chem-compute]" in config_text
    assert "chem_mcp_server.py" in config_text
    assert "startup_timeout_sec = 120" in config_text
    assert "tool_timeout_sec = 300" in config_text
    assert "CHEM_COMPUTE_EVIDENCE_ROOT" not in config_text
    assert "CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT" not in config_text
    assert "enabled = false" not in config_text
    assert "[mcp_servers.chem-gaussian]" not in config_text
    assert "[mcp_servers.chem-vasp]" not in config_text
    assert "[mcp_servers.chem-remote-cluster]" not in config_text


def test_local_codex_mcp_installer_defaults_to_router_profile(
    tmp_path: Path,
) -> None:
    codex_mcp_root = tmp_path / "codex-mcp"
    config_path = tmp_path / "config.toml"
    protocol_python = _write_protocol_python(tmp_path)
    config_path.write_text(
        "\n".join(
            [
                "[mcp_servers.firecrawl]",
                'type = "stdio"',
                "command = 'node'",
                "",
                "[mcp_servers.chem-compute]",
                'type = "stdio"',
                "command = 'old-router'",
                "",
                "[mcp_servers.chem-compute.env]",
                "CHEM_COMPUTE_REPO_ROOT = 'old-root'",
                "CHEM_COMPUTE_EVIDENCE_ROOT = 'D:\\SYSTEM\\Desktop\\tmp\\zrt\\gaussian_automation_workfiles'",
                "CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT = 'D:\\SYSTEM\\Desktop\\tmp\\zrt\\gaussian_automation_workfiles\\authorization_tickets'",
                "",
            ]
        ),
        encoding="utf-8",
    )
    result = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(ROOT / "tools" / "mcp" / "install_local_codex_mcp.ps1"),
            "-CodexMcpRoot",
            str(codex_mcp_root),
            "-RepoRoot",
            str(ROOT),
            "-ConfigPath",
            str(config_path),
            "-ProtocolPython",
            str(protocol_python),
            "-UpdateConfig",
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=True,
    )
    payload = json.loads(result.stdout)
    config_text = config_path.read_text(encoding="utf-8")

    assert payload["server_count"] == 29
    assert payload["installed_wrapper_count"] == 30
    assert payload["configured_server_count"] == 1
    assert payload["config_profile"] == "router"
    assert payload["protocol_python"] == str(protocol_python)
    assert (codex_mcp_root / "chem-compute-mcp.ps1").exists()
    assert (codex_mcp_root / "chem-gaussian-mcp.ps1").exists()
    assert (codex_mcp_root / "chem-vasp-mcp.ps1").exists()
    assert (codex_mcp_root / "chem-remote-cluster-mcp.ps1").exists()
    assert "[mcp_servers.firecrawl]" in config_text
    assert "[mcp_servers.chem-compute]" in config_text
    assert "[mcp_servers.chem-compute.env]" in config_text
    assert "[mcp_servers.chem-gaussian]" not in config_text
    assert "[mcp_servers.chem-vasp]" not in config_text
    assert "[mcp_servers.chem-remote-cluster]" not in config_text
    assert "chem_mcp_server.py" in config_text
    assert "startup_timeout_sec = 120" in config_text
    assert "tool_timeout_sec = 300" in config_text
    assert "enabled = false" not in config_text


def test_local_codex_mcp_installer_rejects_project_scoped_roots(
    tmp_path: Path,
) -> None:
    codex_mcp_root = tmp_path / "codex-mcp"
    config_path = tmp_path / "config.toml"
    evidence_root = tmp_path / "project-a" / "evidence"
    ticket_root = tmp_path / "project-b" / "authorizations"
    evidence_root.mkdir(parents=True)
    ticket_root.mkdir(parents=True)
    config_path.write_text("", encoding="utf-8")
    protocol_python = _write_protocol_python(tmp_path)

    result = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(ROOT / "tools" / "mcp" / "install_local_codex_mcp.ps1"),
            "-CodexMcpRoot",
            str(codex_mcp_root),
            "-RepoRoot",
            str(ROOT),
            "-ConfigPath",
            str(config_path),
            "-ProtocolPython",
            str(protocol_python),
            "-EvidenceRoot",
            str(evidence_root),
            "-AuthorizationTicketRoot",
            str(ticket_root),
            "-UpdateConfig",
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )

    assert result.returncode != 0
    assert "project-scoped" in result.stderr
    assert not (codex_mcp_root / "chem-compute-project-mcp").exists()
    assert config_path.read_text(encoding="utf-8") == ""


def test_local_codex_mcp_installer_embeds_protocol_python_in_wrappers(
    tmp_path: Path,
) -> None:
    codex_mcp_root = tmp_path / "codex-mcp"
    config_path = tmp_path / "config.toml"
    config_path.write_text("", encoding="utf-8")
    protocol_python = _write_protocol_python(tmp_path)

    result = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(ROOT / "tools" / "mcp" / "install_local_codex_mcp.ps1"),
            "-CodexMcpRoot",
            str(codex_mcp_root),
            "-RepoRoot",
            str(ROOT),
            "-ConfigPath",
            str(config_path),
            "-ProtocolPython",
            str(protocol_python),
            "-UpdateConfig",
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=True,
    )
    payload = json.loads(result.stdout)
    wrapper_text = (codex_mcp_root / "chem-mlip-mcp.ps1").read_text(encoding="utf-8-sig")

    assert payload["protocol_python"] == str(protocol_python)
    assert payload["wrapper_protocol_python"] == str(protocol_python)
    assert f"$ConfiguredProtocolPython = '{protocol_python}'" in wrapper_text
    assert "$env:CHEM_COMPUTE_PROTOCOL_PYTHON" in wrapper_text
    assert r"B:\Chem_Compute" not in wrapper_text
    assert "CHEM_COMPUTE_REPO_ROOT" not in wrapper_text
    assert "CHEM_COMPUTE_PACKAGE_DEPLOYMENT_ROOT" not in wrapper_text
    assert "$InstalledPackageRoots" in wrapper_text
    assert "$env:PYTHONPATH =" in wrapper_text


def test_local_codex_mcp_installer_discovers_python_from_path(
    tmp_path: Path,
) -> None:
    codex_mcp_root = tmp_path / "codex-mcp"
    config_path = tmp_path / "config.toml"
    config_path.write_text("", encoding="utf-8")
    environment = os.environ.copy()
    environment.pop("CHEM_COMPUTE_PROTOCOL_PYTHON", None)

    result = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(ROOT / "tools" / "mcp" / "install_local_codex_mcp.ps1"),
            "-CodexMcpRoot",
            str(codex_mcp_root),
            "-RepoRoot",
            str(ROOT),
            "-ConfigPath",
            str(config_path),
        ],
        cwd=ROOT,
        env=environment,
        text=True,
        capture_output=True,
        check=True,
    )

    payload = json.loads(result.stdout)
    discovered_python = payload["wrapper_protocol_python"]
    assert discovered_python
    assert Path(discovered_python).is_file()
    assert Path(discovered_python).suffix.lower() == ".exe"
    wrapper_text = (codex_mcp_root / "chem-compute-mcp.ps1").read_text(encoding="utf-8-sig")
    assert f"$ConfiguredProtocolPython = '{discovered_python}'" in wrapper_text
    assert str(ROOT) not in discovered_python


def test_local_codex_mcp_installer_full_profile_requires_explicit_selection(
    tmp_path: Path,
) -> None:
    codex_mcp_root = tmp_path / "codex-mcp"
    config_path = tmp_path / "config.toml"
    protocol_python = _write_protocol_python(tmp_path)
    config_path.write_text(
        "\n".join(
            [
                "[mcp_servers.firecrawl]",
                'type = "stdio"',
                "command = 'node'",
                "",
                "[mcp_servers.chem-compute]",
                'type = "stdio"',
                "command = 'old-router'",
                "",
                "[mcp_servers.chem-compute.env]",
                "CHEM_COMPUTE_REPO_ROOT = 'old-root'",
                "",
            ]
        ),
        encoding="utf-8",
    )
    result = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(ROOT / "tools" / "mcp" / "install_local_codex_mcp.ps1"),
            "-CodexMcpRoot",
            str(codex_mcp_root),
            "-RepoRoot",
            str(ROOT),
            "-ConfigPath",
            str(config_path),
            "-ProtocolPython",
            str(protocol_python),
            "-ConfigProfile",
            "full",
            "-UpdateConfig",
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=True,
    )
    payload = json.loads(result.stdout)
    config_text = config_path.read_text(encoding="utf-8")

    assert payload["configured_server_count"] == 29
    assert payload["config_profile"] == "full"
    assert "[mcp_servers.firecrawl]" in config_text
    assert "[mcp_servers.chem-compute]" not in config_text
    assert "[mcp_servers.chem-compute.env]" not in config_text
    assert "[mcp_servers.chem-gaussian]" in config_text
    assert "[mcp_servers.chem-vasp]" in config_text
    assert "[mcp_servers.chem-remote-cluster]" in config_text


def test_local_codex_mcp_installer_builds_self_contained_runtime_snapshot(
    tmp_path: Path,
) -> None:
    codex_mcp_root = tmp_path / "codex-mcp"
    config_path = tmp_path / "config.toml"
    config_path.write_text("", encoding="utf-8")
    protocol_python = _write_protocol_python(tmp_path)

    result = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(ROOT / "tools" / "mcp" / "install_local_codex_mcp.ps1"),
            "-CodexMcpRoot",
            str(codex_mcp_root),
            "-RepoRoot",
            str(ROOT),
            "-ConfigPath",
            str(config_path),
            "-ProtocolPython",
            str(protocol_python),
            "-UpdateConfig",
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    runtime_root = codex_mcp_root / "chem-compute-project-mcp"
    wrapper_text = (codex_mcp_root / "chem-compute-mcp.ps1").read_text(encoding="utf-8-sig")
    config_text = config_path.read_text(encoding="utf-8-sig")
    pythonpath_line = next(
        line for line in config_text.splitlines() if line.startswith("PYTHONPATH = ")
    )
    pythonpath_entries = (
        pythonpath_line.split("=", maxsplit=1)[1].strip().strip("'").split(os.pathsep)
    )

    assert payload["runtime_root"] == str(runtime_root)
    assert (runtime_root / "tools" / "mcp" / "chem_mcp_server.py").is_file()
    assert (runtime_root / "tools" / "mcp" / "structure_review_factory.py").is_file()
    assert (runtime_root / "tools" / "mcp" / "servers" / "structure.py").is_file()
    assert (runtime_root / "tools" / "design_kb.py").is_file()
    assert (
        runtime_root
        / "packages"
        / "chem_compute_core"
        / "src"
        / "chem_compute_core"
        / "__init__.py"
    ).is_file()
    assert (runtime_root / "install-manifest.json").is_file()
    assert "CHEM_COMPUTE_REPO_ROOT" not in wrapper_text
    assert "CHEM_COMPUTE_PACKAGE_DEPLOYMENT_ROOT" not in wrapper_text
    assert str(ROOT) not in wrapper_text
    assert "CHEM_COMPUTE_REPO_ROOT" not in config_text
    assert "CHEM_COMPUTE_PACKAGE_DEPLOYMENT_ROOT" not in config_text
    assert str(ROOT) not in config_text
    assert pythonpath_entries
    assert all(Path(entry).is_relative_to(runtime_root) for entry in pythonpath_entries)

    installed_router = (runtime_root / "tools" / "mcp" / "chem_mcp_server.py").read_text(
        encoding="utf-8"
    )
    installed_shared = (runtime_root / "tools" / "mcp" / "chem_mcp_shared.py").read_text(
        encoding="utf-8"
    )
    for installed_source in (installed_router, installed_shared):
        assert r"B:\Chem_Compute" not in installed_source
        assert r"D:\SYSTEM\Desktop" not in installed_source
        assert "CHEM_COMPUTE_HOME" in installed_source
        assert "CHEM_COMPUTE_DESIGN_ROOT" in installed_source


def test_local_codex_mcp_installer_preserves_bound_config_without_update(
    tmp_path: Path,
) -> None:
    codex_mcp_root = tmp_path / "codex-mcp"
    config_path = tmp_path / "config.toml"
    original = b"[projects.'d:\\system\\desktop\\user-project']\ntrust_level = \"trusted\"\n"
    config_path.write_bytes(original)
    protocol_python = _write_protocol_python(tmp_path)
    config_sha256 = sha256(original).hexdigest()

    result = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(ROOT / "tools" / "mcp" / "install_local_codex_mcp.ps1"),
            "-CodexMcpRoot",
            str(codex_mcp_root),
            "-RepoRoot",
            str(ROOT),
            "-ConfigPath",
            str(config_path),
            "-ProtocolPython",
            str(protocol_python),
            "-ExpectedConfigSha256",
            config_sha256,
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert config_path.read_bytes() == original
    assert payload["config_updated"] is False
    assert payload["configured_server_count"] == 0
    assert payload["config_preinstall_sha256"] == config_sha256
    assert payload["config_postinstall_sha256"] == config_sha256
    assert (
        codex_mcp_root / "chem-compute-project-mcp" / "tools" / "mcp" / "chem_mcp_server.py"
    ).is_file()


def test_local_codex_mcp_installer_preserves_utf8_toml_bytes_under_windows_powershell(
    tmp_path: Path,
) -> None:
    codex_mcp_root = tmp_path / "codex-mcp"
    config_path = tmp_path / "config.toml"
    protocol_python = _write_protocol_python(tmp_path)
    original = (
        "[projects.'d:\\system\\desktop\\zzh-article\\氨基酸-Cu&Ag\\论文修改\\第三版']\n"
        'trust_level = "trusted"\n'
    ).encode()
    config_path.write_bytes(original)

    result = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(ROOT / "tools" / "mcp" / "install_local_codex_mcp.ps1"),
            "-CodexMcpRoot",
            str(codex_mcp_root),
            "-RepoRoot",
            str(ROOT),
            "-ConfigPath",
            str(config_path),
            "-ProtocolPython",
            str(protocol_python),
            "-UpdateConfig",
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr

    installed = config_path.read_bytes()
    assert installed.startswith(original)
    assert "氨基酸-Cu&Ag\\论文修改\\第三版" in installed.decode("utf-8")


def test_local_codex_mcp_installer_migrates_legacy_bridge_without_deleting_identity(
    tmp_path: Path,
) -> None:
    codex_mcp_root = tmp_path / "codex-mcp"
    runtime_root = codex_mcp_root / "chem-compute-project-mcp"
    identity_marker = runtime_root / "identity" / "identity.json"
    config_marker = runtime_root / "config" / "runtime.json"
    examples_marker = runtime_root / "examples" / "compute_authorizations" / "existing.yaml"
    identity_marker.parent.mkdir(parents=True)
    config_marker.parent.mkdir(parents=True)
    examples_marker.parent.mkdir(parents=True)
    identity_marker.write_text("identity-marker\n", encoding="utf-8")
    config_marker.write_text("config-marker\n", encoding="utf-8")
    examples_marker.write_text("example-marker\n", encoding="utf-8")
    for legacy_file in (
        "chem_mcp_server.py",
        "chem_mcp_shared.py",
        "design_kb.py",
        "repo-root.txt",
    ):
        (runtime_root / legacy_file).write_text("legacy bridge\n", encoding="utf-8")
    for legacy_directory in ("servers", "tmp_collect_smoke", "__pycache__"):
        path = runtime_root / legacy_directory
        path.mkdir()
        (path / "legacy.txt").write_text("legacy bridge\n", encoding="utf-8")
    config_path = tmp_path / "config.toml"
    config_path.write_text("", encoding="utf-8")
    protocol_python = _write_protocol_python(tmp_path)

    result = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(ROOT / "tools" / "mcp" / "install_local_codex_mcp.ps1"),
            "-CodexMcpRoot",
            str(codex_mcp_root),
            "-RepoRoot",
            str(ROOT),
            "-ConfigPath",
            str(config_path),
            "-ProtocolPython",
            str(protocol_python),
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert identity_marker.read_text(encoding="utf-8") == "identity-marker\n"
    assert config_marker.read_text(encoding="utf-8") == "config-marker\n"
    assert examples_marker.read_text(encoding="utf-8") == "example-marker\n"
    for legacy_path in (
        "chem_mcp_server.py",
        "chem_mcp_shared.py",
        "design_kb.py",
        "repo-root.txt",
        "servers",
        "tmp_collect_smoke",
        "__pycache__",
    ):
        assert not (runtime_root / legacy_path).exists()
    manifest = json.loads((runtime_root / "install-manifest.json").read_text(encoding="utf-8"))
    manifest_paths = {item["relative_path"] for item in manifest["files"]}
    assert not any(path.startswith("identity/") for path in manifest_paths)
    assert not any(path.startswith("config/") for path in manifest_paths)
    assert not any(path.startswith("examples/") for path in manifest_paths)
    assert not any(path.startswith("installation-records/") for path in manifest_paths)


def test_local_codex_mcp_installer_rejects_config_hash_drift_before_runtime_writes(
    tmp_path: Path,
) -> None:
    codex_mcp_root = tmp_path / "codex-mcp"
    config_path = tmp_path / "config.toml"
    original = b"[mcp_servers.user-owned]\ncommand = 'unchanged'\n"
    config_path.write_bytes(original)
    protocol_python = _write_protocol_python(tmp_path)

    result = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(ROOT / "tools" / "mcp" / "install_local_codex_mcp.ps1"),
            "-CodexMcpRoot",
            str(codex_mcp_root),
            "-RepoRoot",
            str(ROOT),
            "-ConfigPath",
            str(config_path),
            "-ProtocolPython",
            str(protocol_python),
            "-ExpectedConfigSha256",
            sha256(b"different config").hexdigest(),
            "-UpdateConfig",
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )

    assert result.returncode != 0
    assert "config hash changed before install" in result.stderr
    assert config_path.read_bytes() == original
    assert not (codex_mcp_root / "chem-compute-project-mcp").exists()


def test_local_codex_mcp_installer_accepts_missing_config_bound_to_empty_hash(
    tmp_path: Path,
) -> None:
    codex_mcp_root = tmp_path / "codex-mcp"
    config_path = tmp_path / "codex-home" / "config.toml"
    protocol_python = _write_protocol_python(tmp_path)
    empty_sha256 = sha256(b"").hexdigest()

    result = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(ROOT / "tools" / "mcp" / "install_local_codex_mcp.ps1"),
            "-CodexMcpRoot",
            str(codex_mcp_root),
            "-RepoRoot",
            str(ROOT),
            "-ConfigPath",
            str(config_path),
            "-ProtocolPython",
            str(protocol_python),
            "-ExpectedConfigSha256",
            empty_sha256,
            "-UpdateConfig",
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["config_preinstall_sha256"] == empty_sha256
    assert config_path.is_file()
    assert "[mcp_servers.chem-compute]" in config_path.read_text(encoding="utf-8")


def test_local_codex_mcp_restart_uses_independent_server_path(tmp_path: Path) -> None:
    runtime_root = tmp_path / "codex-mcp" / "chem-compute-project-mcp"
    server_path = runtime_root / "tools" / "mcp" / "chem_mcp_server.py"
    server_path.parent.mkdir(parents=True)
    server_path.write_text("# independent MCP server\n", encoding="utf-8")

    result = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(ROOT / "tools" / "mcp" / "restart_local_codex_mcp.ps1"),
            "-RuntimeRoot",
            str(runtime_root),
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "restarted_boundary_cleared"
    assert Path(payload["server_path"]) == server_path
    assert payload["stopped_process_count"] == 0


def _write_protocol_python(tmp_path: Path) -> Path:
    protocol_python = tmp_path / "tool-library" / "python.exe"
    protocol_python.parent.mkdir(parents=True, exist_ok=True)
    protocol_python.write_bytes(b"fixture")
    return protocol_python
