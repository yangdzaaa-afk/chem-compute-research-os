from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from _mcp_test_helpers import (
    ROOT,
    call_mcp_tool,
    initialize_mcp,
    mcp_request,
    start_mcp_server,
    write_minimal_vasp_input_set,
)


@pytest.mark.skipif(os.name != "nt", reason="WSL runtime is Windows-only")
def test_wsl_runtime_mcp_lists_audited_commands_without_running_them() -> None:
    process = start_mcp_server("wsl-runtime")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": "wsl_list_commands", "arguments": {"filter": "vaspkit"}},
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])

        assert payload["status"] == "ok"
        assert any(command["tool_id"] == "vaspkit" for command in payload["commands"])
        assert "not product capability promotion" in payload["boundary"]
    finally:
        process.kill()


@pytest.mark.skipif(
    not os.environ.get("CHEM_COMPUTE_PYPROCAR_PYTHON") and os.name != "nt",
    reason="dedicated pyprocar environment not configured",
)
def test_electronic_post_mcp_imports_pyprocar_from_dedicated_env() -> None:
    process = start_mcp_server("electronic-post")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "electronic_post_python_probe",
                    "arguments": {"timeout_seconds": 120},
                },
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])
        assert payload["status"] == "completed"
        assert payload["libraries"]["pyprocar"]["available"] is True
        assert payload["libraries"]["pyvista"]["available"] is True
        assert payload["libraries"]["vtk"]["available"] is True
    finally:
        process.kill()


def test_electronic_post_required_tools_parse_fixture_outputs(tmp_path: Path) -> None:
    (tmp_path / "ACF.dat").write_text(
        "# Bader Analysis\n    1 H 0 0 0 0.55 0 0 0\n    2 O 0 0 0 7.45 0 0 0\n",
        encoding="utf-8",
    )
    (tmp_path / "critic2.out").write_text(
        "Critical point found\nBCP 1 rho 0.123\n", encoding="utf-8"
    )
    (tmp_path / "lobsterout").write_text(
        "finished successfully\nTotal spilling: 1.5 %\n", encoding="utf-8"
    )
    (tmp_path / "phonopy.yaml").write_text("frequency: -0.2\nfrequency: 1.3\n", encoding="utf-8")
    (tmp_path / "band.dat").write_text("0 1\n1 2\n", encoding="utf-8")
    (tmp_path / "dos.dat").write_text("-1 0.1\n0 0.2\n", encoding="utf-8")
    (tmp_path / "PROCAR").write_text(
        "# of k-points: 1 # of bands: 2 # of ions: 1\n", encoding="utf-8"
    )
    (tmp_path / "wannier90.win").write_text(
        "num_wann = 4\nbegin projections\nH:s\nend projections\n", encoding="utf-8"
    )
    (tmp_path / "wannier90.wout").write_text("Total spread 10.5\n", encoding="utf-8")

    process = start_mcp_server("electronic-post")
    try:
        initialize_mcp(process)
        bader = call_mcp_tool(
            process, "bader_run_and_parse", {"workdir": str(tmp_path), "parse_only": True}, 1
        )
        critic2 = call_mcp_tool(
            process, "critic2_run_and_parse", {"workdir": str(tmp_path), "parse_only": True}, 2
        )
        lobster = call_mcp_tool(
            process, "lobster_run_and_parse", {"workdir": str(tmp_path), "parse_only": True}, 3
        )
        phonopy = call_mcp_tool(
            process, "phonopy_run_and_parse", {"workdir": str(tmp_path), "parse_only": True}, 4
        )
        sumo = call_mcp_tool(
            process, "sumo_band_dos_render", {"workdir": str(tmp_path), "parse_only": True}, 5
        )
        pyprocar = call_mcp_tool(
            process, "pyprocar_band_dos_render", {"workdir": str(tmp_path), "parse_only": True}, 6
        )
        wannier = call_mcp_tool(
            process, "wannier90_postprocess_check", {"workdir": str(tmp_path)}, 7
        )
        assert bader["status"] == "ok"
        assert bader["summary"]["atom_count"] == 2
        assert critic2["summary"]["critical_point_count"] == 1
        assert lobster["summary"]["finished"] is True
        assert phonopy["summary"]["imaginary_mode_count"] == 1
        assert sumo["status"] == "ok"
        assert pyprocar["status"] == "ok"
        assert wannier["status"] == "ok"
        assert wannier["summary"]["num_wann"] == 4
    finally:
        process.kill()


def test_vaspkit_vtst_mcp_returns_profile_without_running_tools() -> None:
    process = start_mcp_server("vaspkit-vtst")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": "vaspkit_vtst_profile", "arguments": {}},
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])

        assert payload["status"] == "ok"
        assert payload["remote"]["vaspkit_seen"] is None
        assert payload["remote"]["vaspkit_availability"] == "not_requested"
        assert payload["remote"]["vaspkit_availability_source"] == "static_audit_or_unverified"
        assert "vtstscripts/1029" in payload["remote"]["module_hints"]
        assert "not VASP completion" in payload["boundary"]
    finally:
        process.kill()


@pytest.mark.skipif(os.name == "nt", reason="Remote probe requires Bash")
def test_vaspkit_vtst_profile_remote_probe_reports_executable(
    monkeypatch: Any, tmp_path: Path
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from chem_mcp_server import vaspkit_vtst_profile

    executable = tmp_path / "vaspkit"
    executable.write_text(
        "#!/bin/sh\nprintf '%s\\n' '+---+' '| VASPKIT Version 1.3.0 (01 Aug. 2021) |'\n",
        encoding="utf-8",
    )
    executable.chmod(0o700)
    calls = {}

    def fake_run_remote_process(**kwargs: Any) -> dict[str, object]:
        calls.update(kwargs)
        remote_script = shlex.split(kwargs["remote_command"])[-1]
        completed = subprocess.run(
            ["bash", "-c", remote_script],
            env={**os.environ, "PATH": os.pathsep.join([str(tmp_path), os.environ["PATH"]])},
            capture_output=True,
            text=True,
            check=True,
        )
        return {"status": "completed", "stdout": completed.stdout}

    monkeypatch.setattr("chem_mcp_server.run_remote_process", fake_run_remote_process)

    payload = vaspkit_vtst_profile({"probe_remote": True, "target": "yzw-cluster"})

    assert payload["remote"]["vaspkit_seen"] is True
    assert payload["remote"]["vaspkit_availability"] == "available"
    assert payload["remote"]["vaspkit_availability_source"] == "remote_probe"
    assert payload["remote"]["vaspkit_probe"]["path"] == str(executable)
    assert payload["remote"]["vaspkit_probe"]["version"] == "1.3.0"
    assert "module load" not in calls["remote_command"]
    assert payload["remote"]["target"] == calls["target"]


@pytest.mark.skipif(os.name == "nt", reason="Remote command requires Bash")
def test_vaspkit_remote_expected_outputs_are_observed_in_execution_directory(
    monkeypatch: Any, tmp_path: Path
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server as server

    client = tmp_path / "client"
    remote = tmp_path / "remote case"
    client.mkdir()
    remote.mkdir()
    (client / "missing.dat").write_text("unrelated local file", encoding="utf-8")

    def fake_ssh(**kwargs: Any) -> dict[str, object]:
        return server.run_process(
            command=shlex.split(kwargs["remote_command"]),
            workdir=str(client),
            timeout_seconds=5,
            expected_outputs=kwargs["expected_outputs"],
            tool_id="vaspkit",
            env_id="remote:test",
            side_effect_level="P2_local_science_tool",
            stdin_text=kwargs["stdin_text"],
        )

    monkeypatch.setattr(server, "run_remote_process", fake_ssh)
    result = server.vaspkit_run_command(
        {
            "backend": "remote",
            "workdir": str(remote),
            "executable": "bash",
            "args": ["-c", "cat > 'result file.dat'; echo diagnostic >&2; exit 24"],
            "stdin_lines": ["111"],
            "expected_outputs": ["result file.dat", "missing.dat"],
        }
    )

    assert result["exit_code"] == 24
    assert result["stderr"] == "diagnostic\n"
    assert result["artifacts"] == [
        {"path": str(remote / "result file.dat"), "exists": True, "size": 4},
        {"path": str(remote / "missing.dat"), "exists": False, "size": None},
    ]


def test_local_vaspkit_blocks_large_analysis_before_starting(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server as server
    import chem_mcp_shared as shared

    def unexpected_process(**_kwargs: Any) -> None:
        pytest.fail("The native process must not read oversized or unsupported inputs")

    monkeypatch.setattr(shared, "run_process", unexpected_process)
    options = {"backend": "local-wrapper", "workdir": str(tmp_path.resolve())}
    wavefunctions = server.vaspkit_run_task({**options, "task_lines": ["511"]})
    assert wavefunctions["blockers"] == ["vaspkit_task_not_enabled_locally"]
    assert wavefunctions["recommended_backend"] == "remote"

    (tmp_path / "INCAR").write_text("ISPIN = 1\n", encoding="utf-8")
    with (tmp_path / "DOSCAR").open("wb") as handle:
        handle.truncate(shared.LOCAL_VASPKIT_ANALYSIS_MAX_BYTES + 1)
    oversized = server.vaspkit_run_command({**options, "args": ["-task", "111"]})
    assert oversized["blockers"] == ["output_bytes_budget_exceeded"]
    assert oversized["recommended_backend"] == "remote"
    assert oversized["exit_code"] is None


def test_vaspkit_vtst_required_postprocess_tools_parse_fixtures(tmp_path: Path) -> None:
    write_minimal_vasp_input_set(tmp_path)
    (tmp_path / "DOSCAR").write_text(
        "\n".join(["h"] * 5 + ["10 -10 3 5.5 1", "-1 0.1", "0 0.2", "1 0.3"]), encoding="utf-8"
    )
    (tmp_path / "EIGENVAL").write_text(
        "\n".join(["h"] * 5 + ["2 1 2", "0 0 0 1", "1 4.0 1.0", "2 6.0 0.0"]), encoding="utf-8"
    )
    for image, energy, force in [("00", 0.0, 0.01), ("01", 0.4, 0.03), ("02", 0.1, 0.02)]:
        image_dir = tmp_path / image
        image_dir.mkdir()
        (image_dir / "POSCAR").write_text(
            (tmp_path / "POSCAR").read_text(encoding="utf-8"), encoding="utf-8"
        )
        (image_dir / "OSZICAR").write_text(
            f" 1 F= {energy:.6E} E0= {energy:.6E} d E =-.1E-04\n", encoding="utf-8"
        )
        (image_dir / "OUTCAR").write_text(f" 0 0 0 0 0 {force}\n", encoding="utf-8")
    (tmp_path / "neb.dat").write_text("0 0.0\n1 0.4\n2 0.1\n", encoding="utf-8")
    process = start_mcp_server("vaspkit-vtst")
    try:
        initialize_mcp(process)
        kpoints = call_mcp_tool(
            process,
            "vaspkit_generate_kpoints",
            {"workdir": str(tmp_path), "mode": "slab-2d", "mesh": [3, 3, 5], "write": True},
            1,
        )
        assert kpoints["status"] == "ok"
        assert "3 3 1" in (tmp_path / "KPOINTS").read_text(encoding="utf-8")

        dos = call_mcp_tool(process, "vaspkit_dos_postprocess", {"workdir": str(tmp_path)}, 2)
        band = call_mcp_tool(process, "vaspkit_band_postprocess", {"workdir": str(tmp_path)}, 3)
        neb = call_mcp_tool(process, "vaspkit_neb_postprocess", {"workdir": str(tmp_path)}, 4)
        neb_check = call_mcp_tool(process, "vtst_neb_check", {"workdir": str(tmp_path)}, 5)
        neb_summary = call_mcp_tool(process, "vtst_neb_summarize", {"workdir": str(tmp_path)}, 6)
        assert dos["status"] == "ok"
        assert band["status"] == "ok"
        assert neb["barrier"] == 0.4
        assert neb_check["status"] == "ok"
        assert neb_summary["barrier"] == 0.4
    finally:
        process.kill()
