from __future__ import annotations

import hashlib
import json
import os
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from _mcp_router_helpers import load_mcp_module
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

    monkeypatch.setattr("mcp_vaspkit_profile.run_remote_process", fake_run_remote_process)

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

    monkeypatch.setattr(load_mcp_module("mcp_vaspkit_backend"), "run_remote_process", fake_ssh)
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
        {
            "path": str(remote / "result file.dat"), "exists": True, "size": 4,
            "sha256": hashlib.sha256(b"111\n").hexdigest(),
        },
        {"path": str(remote / "missing.dat"), "exists": False, "size": None},
    ]


def test_local_vaspkit_blocks_large_analysis_before_starting(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_compute_vasp.vaspkit_runtime as shared
    import chem_mcp_server as server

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


@pytest.mark.parametrize("parent_menu, expected_output", [("04", None), ("4", "POSCAR_FIX")])
def test_local_vaspkit_402_menu_uses_poscar_fix_readback(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, parent_menu: str, expected_output: str | None
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_compute_vasp.vaspkit_runtime as shared
    import chem_mcp_server as server

    workdir = tmp_path / "structure"
    workdir.mkdir()
    poscar = (
        "402 fixture\n1.0\n10 0 0\n0 10 0\n0 0 10\nSi\n2\nSelective dynamics\nDirect\n"
        "0 0 0 T T T\n0.5 0.5 0.5 F T T\n"
    )
    (workdir / "POSCAR").write_text(poscar, encoding="utf-8")
    binary = tmp_path / "fake-bin" / "vaspkit"
    binary.parent.mkdir()
    binary.write_text(
        "#!/usr/bin/env python3\n"
        "import sys\n"
        "from pathlib import Path\n"
        "answers = []\n"
        "for _ in range(6):\n"
        "    print('------------>>', flush=True)\n"
        "    answer = sys.stdin.readline()\n"
        "    if not answer:\n"
        "        raise SystemExit(2)\n"
        "    answers.append(answer.strip())\n"
        f"if answers != [{parent_menu!r}, '402', '1', '1', '1', 'all']:\n"
        "    raise SystemExit(3)\n"
        "Path('POSCAR_FIX.vasp').write_text(\n"
        "    '402 fixture\\n1.0\\n10 0 0\\n0 10 0\\n0 0 10\\nSi\\n2\\n'\n"
        "    'Selective dynamics\\nDirect\\n0 0 0 F F F\\n0.5 0.5 0.5 F T T\\n',\n"
        "    encoding='utf-8',\n"
        ")\n"
        "print('VASPKIT Standard Edition 1.5.0', flush=True)\n",
        encoding="utf-8",
    )
    binary.chmod(0o755)
    monkeypatch.setattr(shared, "local_command_path", lambda _tool_id: str(binary))
    options = {
        "backend": "local-wrapper",
        "workdir": str(workdir),
        "task_lines": [parent_menu, "402", "1", "1", "1", "all"],
        **({"expected_outputs": [expected_output]} if expected_output else {}),
    }
    result = server.vaspkit_run_task(options)

    assert result["status"] == "completed", result
    assert result["vaspkit_output_verification"]["status"] == "observed"
    assert result["vaspkit_output_verification"]["output"] == "POSCAR_FIX.vasp"
    assert result["vaspkit_output_verification"]["fixed_atom_count"] == 2
    assert result["artifacts"][0]["path"] == str(workdir / "POSCAR_FIX.vasp")
    assert result["interactive_transport"] == "local_pty"
    assert result["workdir"] == str(workdir)
    assert (workdir / "POSCAR").read_text(encoding="utf-8") == poscar
    retry = server.vaspkit_run_task(options)
    assert retry["blockers"] == ["vaspkit_constraint_output_exists"]
    if expected_output is None:
        (workdir / "POSCAR_FIX.vasp").unlink()
        native = binary.read_text(encoding="utf-8").replace("0.5 0.5 0.5 F T T", "0.5 0.5 0.5 T T T")
        binary.write_text(native, encoding="utf-8")
        result = server.vaspkit_run_task(options)
        assert result["blockers"] == ["vaspkit_existing_constraint_cleared"]


@pytest.mark.parametrize("entry", ["vaspkit_run_task", "vaspkit_run_command"])
def test_local_vaspkit_402_requires_poscar_workdir(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, entry: str
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server as server

    def unexpected_execution(**_kwargs: Any) -> None:
        pytest.fail("VASPKIT 402 must not run without its POSCAR directory")

    monkeypatch.setattr(load_mcp_module("mcp_vaspkit_tools"), "run_backend_command_with_input", unexpected_execution)
    if entry == "vaspkit_run_task":
        arguments = {"backend": "local-wrapper", "task_lines": ["4", "402", "1"]}
    else:
        arguments = {
            "backend": "local-wrapper",
            "stdin_lines": ["4", "402", "1"],
        }

    result = getattr(server, entry)(arguments)

    assert result["status"] == "blocked"
    assert result["blockers"] == ["vaspkit_402_workdir_required"]


@pytest.mark.parametrize(
    ("selection", "source", "output"),
    [
        (["04", "402", "1"], "POSCAR", "POSCAR_FIX.vasp"),
        (["04", "402", "2"], "CONTCAR", "CONTCAR_FIX.vasp"),
        (["04", "402", "3", "slab.vasp"], "slab.vasp", "slab.vasp_FIX.vasp"),
    ],
)
def test_local_vaspkit_402_resolves_native_structure_output_names(
    selection: list[str], source: str, output: str
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from chem_compute_vasp.vaspkit_runtime import local_vaspkit_402_filenames

    assert local_vaspkit_402_filenames("\n".join(selection)) == (source, output)


@pytest.mark.skipif(os.name == "nt", reason="Remote command requires Bash")
def test_projected_dos_uses_version_specific_local_and_remote_inputs(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server as server

    def write_fake_vaspkit(binary: Path, version: str, output_name: str) -> None:
        binary.parent.mkdir(parents=True, exist_ok=True)
        binary.write_text(
            "#!/usr/bin/env python3\n"
            "import sys\n"
            "from pathlib import Path\n"
            "if sys.argv[1:] != ['-task', '116']:\n"
            "    raise SystemExit(2)\n"
            f"print({'VASPKIT Standard Edition ' + version!r})\n"
            f"Path({output_name!r}).write_text('0.0 0.1\\n1.0 0.2\\n', encoding='utf-8')\n",
            encoding="utf-8",
        )
        binary.chmod(0o755)

    local_workdir = tmp_path / "local-results"
    local_workdir.mkdir()
    for name, contents in {
        "DOSCAR": "local DOS data\n",
        "INCAR": "ISPIN = 1\n",
        "POSCAR": "local structure\n",
    }.items():
        (local_workdir / name).write_text(contents, encoding="utf-8")
    local_binary = tmp_path / "local-bin" / "vaspkit"
    write_fake_vaspkit(local_binary, "1.5.0", "PDOS_ELEMENTS.dat")

    local_arguments = {
        "backend": "local-wrapper",
        "workdir": str(local_workdir),
        "executable": str(local_binary),
        "args": ["-task", "116"],
        "timeout_seconds": 10,
    }
    missing_procar = server.vaspkit_run_command(local_arguments)
    assert missing_procar["status"] == "blocked"
    assert missing_procar["blockers"] == ["vaspkit_analysis_inputs_missing"]
    assert missing_procar["missing_inputs"] == ["PROCAR"]

    (local_workdir / "PROCAR").write_text("local projection data\n", encoding="utf-8")
    local_result = server.vaspkit_run_command(local_arguments)
    local_table = local_workdir / "PDOS_ELEMENTS.dat"
    assert local_result["status"] == "completed", local_result
    assert local_result["version"] == "1.5.0"
    assert local_result["required_inputs"] == ["DOSCAR", "INCAR", "POSCAR", "PROCAR"]
    assert local_result["artifacts"][0]["name"] == local_table.name
    assert local_result["artifacts"][0]["sha256"] == hashlib.sha256(
        local_table.read_bytes()
    ).hexdigest()

    remote_root = tmp_path / "remote-root"
    remote_workdir = remote_root / "task-116"
    remote_workdir.mkdir(parents=True)
    raw_doscar = "remote DOSCAR payload must remain on the cluster\n"
    for name, contents in {
        "DOSCAR": raw_doscar,
        "INCAR": "ISPIN = 1\n",
        "POSCAR": "remote structure\n",
    }.items():
        (remote_workdir / name).write_text(contents, encoding="utf-8")
    remote_binary = tmp_path / "remote-bin" / "vaspkit"
    write_fake_vaspkit(remote_binary, "1.3.0", "LDOS_ELEMENTS.dat")
    monkeypatch.setattr(
        load_mcp_module("mcp_vaspkit_tools"), "remote_project_root_for_target",
        lambda _target, *, fallback_root=None: (str(remote_root), None),
    )
    monkeypatch.setattr(load_mcp_module("mcp_vaspkit_tools"), "remote_read_path_blocker", lambda *_args, **_kwargs: None)

    transport_calls: list[dict[str, Any]] = []

    def fake_remote_process(**kwargs: Any) -> dict[str, Any]:
        transport_calls.append(kwargs)
        command = shlex.split(kwargs["remote_command"])
        assert command[:2] == ["bash", "-lc"]
        environment = {
            **os.environ,
            "PATH": str(remote_binary.parent) + os.pathsep + os.environ.get("PATH", ""),
        }
        completed = subprocess.run(
            ["bash", "-c", command[2]],
            cwd=remote_workdir,
            env=environment,
            capture_output=True,
            text=True,
            timeout=kwargs["timeout_seconds"],
        )
        return {
            "status": "completed" if completed.returncode == 0 else "failed",
            "exit_code": completed.returncode,
            "stdout": completed.stdout,
            "stderr": completed.stderr,
            "target": kwargs["target"],
            "execution_location": "remote_target",
        }

    monkeypatch.setattr(load_mcp_module("mcp_vaspkit_tools"), "run_remote_process", fake_remote_process)
    remote_result = server.vaspkit_run_task(
        {
            "backend": "remote",
            "task_lines": ["116"],
            "verify_analysis": True,
            "target": "yzw-cluster",
            "remote_root": str(remote_root),
            "workdir": str(remote_workdir),
            "timeout_seconds": 10,
        }
    )

    assert remote_result["status"] == "completed", remote_result
    assert remote_result["execution_location"] == "remote_target"
    assert remote_result["version"] == "1.3.0"
    assert remote_result["required_inputs"] == ["DOSCAR", "INCAR", "POSCAR"]
    assert remote_result["files_written"] is True
    remote_artifact = remote_result["artifacts"][0]
    assert remote_artifact["name"] == "LDOS_ELEMENTS.dat"
    assert remote_artifact["summary"]
    assert raw_doscar not in json.dumps(remote_result)
    assert raw_doscar not in transport_calls[0]["remote_command"]


def test_local_vaspkit_task_104_verifies_potcar_order_and_redacts_content(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_compute_vasp.vaspkit_runtime as shared
    import chem_mcp_server as server

    workdir = tmp_path / "potcar-input"
    workdir.mkdir()
    (workdir / "POSCAR").write_text(
        "Cu-N-O input\n1.0\n10 0 0\n0 10 0\n0 0 10\nCu N O\n1 1 1\n"
        "Cartesian\n0 0 0\n1 1 1\n2 2 2\n",
        encoding="utf-8",
    )
    datasets = [
        "TITEL = PAW_PBE Cu 01Jan2000\nVRHFIN =Cu: d10s1\nEnd of Dataset\n",
        "TITEL = PAW_PBE N 01Jan2000\nVRHFIN =N: s2p3\nEnd of Dataset\n",
        "TITEL = PAW_PBE O 01Jan2000\nVRHFIN =O: s2p4\nEnd of Dataset\n",
    ]
    expected_potcar = "".join(datasets)
    binary = tmp_path / "fake-bin" / "vaspkit"
    binary.parent.mkdir()
    binary.write_text(
        "#!/usr/bin/env python3\n"
        "from pathlib import Path\n"
        f"Path('POTCAR').write_text({expected_potcar!r}, encoding='utf-8')\n"
        "print('VASPKIT Standard Edition 1.5.0')\n",
        encoding="utf-8",
    )
    binary.chmod(0o755)
    monkeypatch.setattr(shared, "local_command_path", lambda _tool_id: str(binary))

    result = server.vaspkit_run_task(
        {
            "backend": "local-wrapper",
            "workdir": str(workdir),
            "task_lines": ["104"],
            "timeout_seconds": 10,
        }
    )

    potcar_path = workdir / "POTCAR"
    potcar_bytes = potcar_path.read_bytes()
    assert result["status"] == "completed", result
    assert result["potcar_readback"]["status"] == "verified"
    assert result["potcar_readback"]["symbols"] == ["Cu", "N", "O"]
    assert result["potcar_readback"]["potential_family"] == "PAW_PBE"
    assert result["potcar_readback"]["sha256"] == (
        "sha256:" + hashlib.sha256(potcar_bytes).hexdigest()
    )
    assert result["potcar_readback"]["content_redacted"] is True
    assert expected_potcar not in json.dumps(result)

    (workdir / "POTCAR").write_text(
        datasets[0] + datasets[2] + datasets[1], encoding="utf-8"
    )
    mismatch = server.verify_local_vaspkit_potcar({"status": "completed"}, {"workdir": str(workdir)})
    assert mismatch["status"] == "failed"
    assert mismatch["blockers"] == ["vaspkit_potcar_element_order_or_metadata_mismatch"]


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
