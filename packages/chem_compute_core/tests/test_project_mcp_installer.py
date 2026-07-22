from __future__ import annotations

import json
import subprocess
from pathlib import Path

from _mcp_test_helpers import ROOT


def test_local_codex_mcp_installer_router_profile_preserves_all_wrappers(
    tmp_path: Path,
) -> None:
    codex_mcp_root = tmp_path / "codex-mcp"
    config_path = tmp_path / "config.toml"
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
            "-ConfigProfile",
            "router",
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
    assert payload["protocol_python"] == r"B:\Chem_Compute\.venv-main\Scripts\python.exe"
    assert (codex_mcp_root / "chem-compute-mcp.ps1").exists()
    assert (codex_mcp_root / "chem-gaussian-mcp.ps1").exists()
    assert (codex_mcp_root / "chem-vasp-mcp.ps1").exists()
    assert (codex_mcp_root / "chem-remote-cluster-mcp.ps1").exists()
    assert "[mcp_servers.firecrawl]" in config_text
    assert "[mcp_servers.chem-compute]" in config_text
    assert "chem_mcp_server.py" in config_text
    assert "startup_timeout_sec = 120" in config_text
    assert "[mcp_servers.chem-gaussian]" not in config_text
    assert "[mcp_servers.chem-vasp]" not in config_text
    assert "[mcp_servers.chem-remote-cluster]" not in config_text


def test_local_codex_mcp_installer_defaults_to_router_profile(
    tmp_path: Path,
) -> None:
    codex_mcp_root = tmp_path / "codex-mcp"
    config_path = tmp_path / "config.toml"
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
    assert payload["protocol_python"] == r"B:\Chem_Compute\.venv-main\Scripts\python.exe"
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


def test_local_codex_mcp_installer_embeds_protocol_python_in_wrappers(
    tmp_path: Path,
) -> None:
    codex_mcp_root = tmp_path / "codex-mcp"
    config_path = tmp_path / "config.toml"
    config_path.write_text("", encoding="utf-8")
    protocol_python = tmp_path / "B" / "Chem_Compute" / ".venv-main" / "Scripts" / "python.exe"
    protocol_python.parent.mkdir(parents=True)
    protocol_python.write_text("", encoding="utf-8")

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
    assert r"B:\Chem_Compute\.venv-main\Scripts\python.exe" in wrapper_text
    assert "$PackageRoots = @()" in wrapper_text
    assert "$env:PYTHONPATH =" in wrapper_text


def test_local_codex_mcp_installer_full_profile_requires_explicit_selection(
    tmp_path: Path,
) -> None:
    codex_mcp_root = tmp_path / "codex-mcp"
    config_path = tmp_path / "config.toml"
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
