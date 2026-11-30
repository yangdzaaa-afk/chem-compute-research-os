from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest
from _mcp_router_cases import gaussian_probe_stdout
from _mcp_router_cases import router_project_identity as router_project_identity
from _mcp_router_helpers import load_chem_mcp_server, load_mcp_module


def test_remote_gaussian_module_probe_classifies_module_utility_and_transport_failures(
    monkeypatch,
) -> None:
    mcp_server = load_chem_mcp_server()
    utilities = ["g16", "formchk", "cubegen", "chkchk", "newzmat"]
    missing_module = {
        "status": "failed",
        "exit_code": 20,
        "stdout": "__CHEM_GAUSSIAN_PROBE__|module_command_missing\n",
        "stderr": "",
    }
    module_load_failed = {
        "status": "failed",
        "exit_code": 21,
        "stdout": "__CHEM_GAUSSIAN_PROBE__|module_load_failed\n",
        "stderr": "",
    }
    utility_missing = {
        "status": "failed",
        "exit_code": 22,
        "stdout": gaussian_probe_stdout(utilities, missing={"formchk"}),
        "stderr": "",
    }
    empty_gauss_exedir = {
        "status": "completed",
        "exit_code": 0,
        "stdout": gaussian_probe_stdout(utilities, gauss_exedir=""),
        "stderr": "",
    }
    empty_output = {"status": "completed", "exit_code": 0, "stdout": "", "stderr": ""}
    malformed_output = {
        "status": "completed",
        "exit_code": 0,
        "stdout": "__CHEM_GAUSSIAN_PROBE__|module_loaded|/opt/gaussian/g16\n",
        "stderr": "",
    }
    ssh_failure = {"status": "failed", "exit_code": 255, "stdout": "", "stderr": "ssh: failed"}
    unexpected_nonzero = {
        "status": "failed",
        "exit_code": 7,
        "stdout": gaussian_probe_stdout(utilities),
        "stderr": "remote command failed",
    }
    cases = [
        (missing_module, "module_load_failed", "module_load_failed"),
        (module_load_failed, "module_load_failed", "module_load_failed"),
        (utility_missing, "executable_missing", "executable_missing"),
        (empty_gauss_exedir, "module_environment_incomplete", "gauss_exedir_missing"),
        (empty_output, "invalid_output", "gaussian_probe_output_invalid"),
        (malformed_output, "invalid_output", "gaussian_probe_output_invalid"),
        (ssh_failure, "transport_failed", "gaussian_probe_transport_failed"),
        (unexpected_nonzero, "transport_failed", "gaussian_probe_transport_failed"),
    ]

    for execution, expected_probe_status, expected_blocker in cases:
        monkeypatch.setattr(
            load_mcp_module("mcp_gaussian_observation"),
            "run_remote_process",
            lambda execution=execution, **kwargs: execution,
        )
        payload = mcp_server.remote_gaussian_module_probe({})

        assert payload["status"] == "BLOCK"
        assert payload["probe_status"] == expected_probe_status
        assert expected_blocker in payload["blockers"]
        assert payload["scientific_gate_status"] == "unknown"
        assert payload["publication_ready"] is False
        assert payload["can_promote_to_success"] is False
        assert payload["can_promote_to_claim_evidence"] is False
        assert payload["claim_release_performed"] is False


def test_remote_gaussian_module_probe_success_preserves_defaults_alias_and_claim_boundary(
    monkeypatch,
) -> None:
    mcp_server = load_chem_mcp_server()
    utilities = ["g16", "formchk", "cubegen", "chkchk", "newzmat"]
    execution = {
        "status": "completed",
        "exit_code": 0,
        "stdout": gaussian_probe_stdout(utilities),
        "stderr": "",
    }
    calls = []

    def fake_run_remote_process(**kwargs):
        calls.append(kwargs)
        return execution

    monkeypatch.setattr(load_mcp_module("mcp_gaussian_observation"), "run_remote_process", fake_run_remote_process)
    response = mcp_server.chem_compute_call_tool(
        {
            "server": "remote-cluster",
            "tool": "mcp__chem_remote_cluster.remote_gaussian_module_probe",
            "arguments": {},
        }
    )

    assert response["status"] == "ok"
    assert response["canonical_tool"] == "remote_gaussian_module_probe"
    assert response["compatibility_alias_used"] is True
    result = response["result"]
    assert result["status"] == "ok"
    assert result["probe_status"] == "probe_ok"
    assert result["module_load_status"] == "loaded"
    assert result["gauss_exedir"] == "/opt/gaussian/g16"
    assert result["utilities"] == utilities
    assert result["missing_utilities"] == []
    assert result["scientific_gate_status"] == "unknown"
    assert result["publication_ready"] is False
    assert result["can_promote_to_success"] is False
    assert result["can_promote_to_claim_evidence"] is False
    assert result["claim_release_performed"] is False
    assert calls[0]["timeout_seconds"] == 120
    assert "Gaussian/16.A03" in calls[0]["remote_command"]
    assert "module load" in calls[0]["remote_command"]
    assert "|| true" not in calls[0]["remote_command"]


@pytest.mark.skipif(shutil.which("bash") is None, reason="Bash is required for shell probe fixtures")
def test_gaussian_module_probe_command_exit_markers_match_shell_outcomes(tmp_path: Path) -> None:
    bash = shutil.which("bash")
    assert bash is not None
    environment = {**os.environ, "PATH": str(tmp_path)}

    def run_probe(*, utilities, module_function=""):
        command = load_mcp_module("chem_mcp_shared").gaussian_module_probe_command(
            module="Gaussian/16.A03", utilities=utilities
        )
        return subprocess.run(
            [bash, "--noprofile", "--norc", "-c", f"{module_function}{command}"],
            capture_output=True,
            check=False,
            env=environment,
            text=True,
            timeout=5,
        )

    module_missing = run_probe(utilities=["printf"])
    assert module_missing.returncode == 20
    assert "|module_command_missing" in module_missing.stdout

    load_failed = run_probe(utilities=["printf"], module_function="module() { return 1; }\n")
    assert load_failed.returncode == 21
    assert "|module_load_failed" in load_failed.stdout

    utility_missing = run_probe(
        utilities=["chem_gaussian_missing_utility_for_test"],
        module_function="module() { export GAUSS_EXEDIR=/opt/gaussian/g16; }\n",
    )
    assert utility_missing.returncode == 22
    assert "|utility_missing|chem_gaussian_missing_utility_for_test" in utility_missing.stdout

    success = run_probe(
        utilities=["printf"], module_function="module() { export GAUSS_EXEDIR=/opt/gaussian/g16; }\n"
    )
    assert success.returncode == 0
    parsed = load_mcp_module("chem_mcp_shared").parse_gaussian_module_probe(
        {"status": "completed", "exit_code": success.returncode, "stdout": success.stdout},
        utilities=["printf"],
    )
    assert parsed["probe_status"] == "probe_ok"
    assert parsed["available_utilities"]["printf"] == "printf"
    assert parsed["gauss_exedir_status"] == "present"


def test_gaussian_remote_version_smoke_compatibility_handler_fails_closed_on_missing_module(
    monkeypatch,
) -> None:
    load_chem_mcp_server()
    from servers import gaussian

    calls = []

    def fake_run_remote_process(**kwargs):
        calls.append(kwargs)
        return {
            "status": "failed",
            "exit_code": 20,
            "stdout": "__CHEM_GAUSSIAN_PROBE__|module_command_missing\n",
            "stderr": "",
        }

    monkeypatch.setattr("servers.gaussian_smoke_tools.run_remote_process", fake_run_remote_process)
    payload = gaussian.gaussian_remote_version_smoke({})

    assert payload["status"] == "BLOCK"
    assert payload["probe_status"] == "module_load_failed"
    assert payload["blockers"] == ["module_load_failed"]
    assert payload["module"] == "Gaussian/16.A03"
    assert payload["executable"] == "g16"
    assert payload["scientific_gate_status"] == "not_evaluated"
    assert payload["publication_ready"] is False
    assert payload["can_promote_to_claim_evidence"] is False
    assert payload["claim_release_performed"] is False
    assert payload["exit_code"] == 20
    assert "module_command_missing" in payload["stdout"]
    assert calls[0]["timeout_seconds"] == 60
    assert "Gaussian/16.A03" in calls[0]["remote_command"]
    assert "g16" in calls[0]["remote_command"]
    assert "|| true" not in calls[0]["remote_command"]
