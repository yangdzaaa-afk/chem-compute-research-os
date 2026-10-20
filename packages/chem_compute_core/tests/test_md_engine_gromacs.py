from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

from chem_compute_core.execution_mode import execution_mode_scope


def load_md_engine() -> ModuleType:
    tools_root = Path(__file__).resolve().parents[3] / "tools" / "mcp"
    if str(tools_root) not in sys.path:
        sys.path.insert(0, str(tools_root))
    module_name = "test_md_engine_gromacs_source"
    cached = sys.modules.get(module_name)
    if cached is not None:
        return cached
    spec = importlib.util.spec_from_file_location(
        module_name, tools_root / "servers" / "md_engine.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


def gromacs_request(**overrides: Any) -> dict[str, Any]:
    request: dict[str, Any] = {
        "operation": "preview",
        "target": "yzw-cluster",
        "remote_workdir": "/home/gengzi/yzw/md/task-1",
        "tpr_path": "md.tpr",
        "deffnm": "nvt",
        "resources": {"nodes": 1, "cpus_per_task": 4, "walltime": "00:10:00"},
    }
    request.update(overrides)
    return request


def test_gromacs_preview_plans_cluster_execution_without_local_runtime() -> None:
    module = load_md_engine()

    payload = module.md_engine_gromacs_run(gromacs_request())

    assert payload["status"] == "planned"
    assert payload["plan"]["execution_location"] == "remote_cluster"
    assert payload["plan"]["local_engine_installation_required"] is False
    assert payload["scientific_warnings"]
    assert payload["can_promote_to_success"] is False


def test_gromacs_preview_blocks_unknown_target_path_and_resource() -> None:
    module = load_md_engine()

    payload = module.md_engine_gromacs_run(
        gromacs_request(
            target="unregistered-cluster",
            remote_workdir="/home/gengzi/yzw/../outside",
            resources={"nodes": 9, "cpus_per_task": 999, "walltime": "99:99:99"},
        )
    )

    assert payload["status"] == "BLOCK"
    assert {
        "remote_target_unknown",
        "remote_path_traversal_forbidden",
        "gromacs_resource_nodes_exceeded",
        "gromacs_resource_cpus_exceeded",
        "gromacs_walltime_invalid",
    }.issubset(set(payload["blockers"]))


def test_gromacs_preview_blocks_control_characters_in_remote_workdir() -> None:
    module = load_md_engine()

    payload = module.md_engine_gromacs_run(
        gromacs_request(remote_workdir="/home/gengzi/yzw/md/task-1\nunsafe")
    )

    assert payload["status"] == "BLOCK"
    assert "gromacs_remote_workdir_invalid" in payload["blockers"]


def test_gromacs_submit_requires_lightweight_ticket_before_transport(monkeypatch: Any) -> None:
    module = load_md_engine()
    called = False

    def fake_remote_process(**_kwargs: Any) -> dict[str, Any]:
        nonlocal called
        called = True
        return {"status": "completed", "stdout": "JOB_ID=12345\n", "stderr": "", "exit_code": 0}

    monkeypatch.setattr(
        module,
        "validate_authorization_ticket_scope",
        lambda **_kwargs: {"status": "missing", "blockers": ["authorization_ticket_path_required"]},
    )
    monkeypatch.setattr(module, "run_remote_process", fake_remote_process)

    payload = module.md_engine_gromacs_run(gromacs_request(operation="submit", execute=True))

    assert payload["status"] == "BLOCK"
    assert "authorization_ticket_path_required" in payload["blockers"]
    assert called is False


def test_gromacs_controlled_submit_still_requires_ticket_before_transport(
    monkeypatch: Any,
) -> None:
    module = load_md_engine()
    called = False

    def fake_remote_process(**_kwargs: Any) -> dict[str, Any]:
        nonlocal called
        called = True
        return {"status": "completed", "stdout": "JOB_ID=12345\n", "stderr": "", "exit_code": 0}

    monkeypatch.setattr(module, "run_remote_process", fake_remote_process)

    with execution_mode_scope("controlled"):
        payload = module.md_engine_gromacs_run(gromacs_request(operation="submit", execute=True))

    assert payload["status"] == "BLOCK"
    assert "authorization_ticket_path_required" in payload["blockers"]
    assert called is False


def test_gromacs_submit_uses_engine_command_and_cluster_module(monkeypatch: Any) -> None:
    module = load_md_engine()
    calls: list[dict[str, Any]] = []

    def fake_remote_process(**kwargs: Any) -> dict[str, Any]:
        calls.append(kwargs)
        return {"status": "completed", "stdout": "JOB_ID=12345\n", "stderr": "", "exit_code": 0}

    monkeypatch.setattr(
        module,
        "validate_authorization_ticket_scope",
        lambda **_kwargs: {"status": "authorized", "authorization_id": "ticket-1"},
    )
    monkeypatch.setattr(module, "run_remote_process", fake_remote_process)
    records = []

    def record(values):
        records.append(values)
        return {"status": "ok"}

    monkeypatch.setattr(module, "authorization_record_execution", record)

    payload = module.md_engine_gromacs_run(
        gromacs_request(
            operation="submit",
            execute=True,
            authorization_ticket_path="C:/evidence/ticket.yaml",
        )
    )

    assert payload["status"] == "submitted"
    assert payload["job_id"] == "12345"
    assert [row["status"] for row in records] == ["started", "submitted"]
    assert calls
    command = calls[0]["remote_command"]
    assert "module load" in command and "GROMACS/2022" in command
    assert "gmx_mpi" in command and "mdrun" in command
    assert "sbatch --parsable" in command
    assert "resolved_root=$(readlink -f -- '/home/gengzi/yzw')" in command
    assert "#SBATCH --chdir=" not in command
    assert calls[0]["side_effect_level"] == "P5_remote_scheduler_write"


def test_gromacs_assist_submit_requires_project_derived_ticket(
    monkeypatch: Any,
) -> None:
    module = load_md_engine()
    calls: list[dict[str, Any]] = []

    monkeypatch.setattr(
        module,
        "validate_authorization_ticket_scope",
        lambda **_kwargs: {
            "status": "missing",
            "blockers": ["authorization_ticket_path_required"],
        },
    )

    def fake_remote_process(**kwargs: Any) -> dict[str, Any]:
        calls.append(kwargs)
        return {"status": "completed", "stdout": "JOB_ID=12345\n", "stderr": "", "exit_code": 0}

    monkeypatch.setattr(module, "run_remote_process", fake_remote_process)

    with execution_mode_scope("assist"):
        payload = module.md_engine_gromacs_run(
            gromacs_request(
                operation="submit",
                execute=True,
                resources={"nodes": 1, "cpus_per_task": 4, "walltime": "00:10:00"},
            )
        )

    assert payload["status"] == "BLOCK", payload
    assert "authorization_ticket_path_required" in payload["blockers"]
    assert not calls


def test_gromacs_assist_submit_blocks_over_cap_before_transport(monkeypatch: Any) -> None:
    module = load_md_engine()
    called = False

    def fake_remote_process(**_kwargs: Any) -> dict[str, Any]:
        nonlocal called
        called = True
        return {"status": "completed", "stdout": "JOB_ID=12345\n", "stderr": "", "exit_code": 0}

    monkeypatch.setattr(module, "run_remote_process", fake_remote_process)

    with execution_mode_scope("assist"):
        payload = module.md_engine_gromacs_run(
            gromacs_request(
                operation="submit",
                execute=True,
                resources={"nodes": 1, "cpus_per_task": 4, "walltime": "01:00:00"},
            )
        )

    assert payload["status"] == "BLOCK"
    assert "gromacs_assist_submit_requires_controlled" in payload["blockers"]
    assert called is False


def test_gromacs_collect_projects_missing_artifact_as_operational_blocker(monkeypatch: Any) -> None:
    module = load_md_engine()

    monkeypatch.setattr(
        module,
        "validate_authorization_ticket_scope",
        lambda **_kwargs: {"status": "authorized", "authorization_id": "ticket-1"},
    )
    monkeypatch.setattr(
        module,
        "run_remote_process",
        lambda **_kwargs: {
            "status": "completed",
            "stdout": f"{'a' * 64}  nvt.log\nMISSING nvt.xtc\n",
            "stderr": "",
            "exit_code": 0,
        },
    )

    payload = module.md_engine_gromacs_run(
        gromacs_request(
            operation="collect",
            execute=True,
            authorization_ticket_path="C:/evidence/ticket.yaml",
            artifact_names=["nvt.log", "nvt.xtc"],
        )
    )

    assert payload["status"] == "BLOCK"
    assert payload["artifact_manifest"]["missing"] == ["nvt.xtc"]
    assert payload["artifact_manifest"]["present"] == [
        {
            "name": "nvt.log",
            "remote_path": "/home/gengzi/yzw/md/task-1/nvt.log",
            "remote_sha256": "a" * 64,
        }
    ]
    assert "gromacs_expected_artifact_missing" in payload["blockers"]


def test_gromacs_assist_collect_does_not_require_ticket(monkeypatch: Any) -> None:
    module = load_md_engine()

    monkeypatch.setattr(
        module,
        "validate_authorization_ticket_scope",
        lambda **_kwargs: {
            "status": "missing",
            "blockers": ["authorization_ticket_path_required"],
        },
    )
    monkeypatch.setattr(
        module,
        "run_remote_process",
        lambda **_kwargs: {
            "status": "completed",
            "stdout": f"{'a' * 64} nvt.log\n",
            "stderr": "",
            "exit_code": 0,
        },
    )

    with execution_mode_scope("assist"):
        payload = module.md_engine_gromacs_run(
            gromacs_request(operation="collect", execute=True, artifact_names=["nvt.log"])
        )

    assert payload["status"] == "ok", payload.get("blockers")
    assert payload["authorization"]["status"] == "not_required"
    assert payload["collection_performed"] is True


def test_gromacs_collect_ignores_malformed_or_unsafe_manifest_lines() -> None:
    module = load_md_engine()

    payload = module._parse_gromacs_artifact_manifest(
        "".join(
            [
                f"{'a' * 64} nvt.xtc\n",
                f"{'b' * 64} ../escape.xtc\n",
                "not-a-hash nvt.log\n",
            ]
        ),
        remote_workdir="/home/gengzi/yzw/md/task-1",
    )

    assert payload == [
        {
            "name": "nvt.xtc",
            "remote_path": "/home/gengzi/yzw/md/task-1/nvt.xtc",
            "remote_sha256": "a" * 64,
        }
    ]


def test_gromacs_analyze_requires_authorization_before_remote_call(monkeypatch: Any) -> None:
    module = load_md_engine()
    called = False

    def fake_remote_process(**_kwargs: Any) -> dict[str, Any]:
        nonlocal called
        called = True
        return {"status": "completed", "stdout": "", "stderr": "", "exit_code": 0}

    monkeypatch.setattr(
        module,
        "validate_authorization_ticket_scope",
        lambda **_kwargs: {"status": "missing", "blockers": ["authorization_ticket_path_required"]},
    )
    monkeypatch.setattr(module, "run_remote_process", fake_remote_process)

    payload = module.md_engine_gromacs_run(
        gromacs_request(
            operation="analyze",
            analysis_kind="energy",
            analysis_source_path="nvt.edr",
            analysis_output_name="potential.xvg",
            analysis_selection="Potential",
            execute=True,
        )
    )

    assert payload["status"] == "BLOCK"
    assert "authorization_ticket_path_required" in payload["blockers"]
    assert called is False


def test_gromacs_analyze_builds_cluster_energy_command_and_manifest(monkeypatch: Any) -> None:
    module = load_md_engine()
    calls: list[dict[str, Any]] = []

    def fake_remote_process(**kwargs: Any) -> dict[str, Any]:
        calls.append(kwargs)
        return {
            "status": "completed",
            "stdout": f"{'a' * 64} potential.xvg\n",
            "stderr": "",
            "exit_code": 0,
        }

    monkeypatch.setattr(
        module,
        "validate_authorization_ticket_scope",
        lambda **_kwargs: {"status": "authorized", "authorization_id": "ticket-1"},
    )
    monkeypatch.setattr(module, "run_remote_process", fake_remote_process)

    payload = module.md_engine_gromacs_run(
        gromacs_request(
            operation="analyze",
            analysis_kind="energy",
            analysis_source_path="nvt.edr",
            analysis_output_name="potential.xvg",
            analysis_selection="Potential",
            authorization_ticket_path="C:/evidence/ticket.yaml",
            execute=True,
        )
    )

    assert payload["status"] == "ok"
    assert payload["analysis_performed"] is True
    assert payload["artifact_manifest"]["present"][0]["remote_sha256"] == "a" * 64
    command = calls[0]["remote_command"]
    assert "module load GROMACS/2022" in command
    assert "energy" in command and "gmx_mpi" in command
    assert "nvt.edr" in command
    assert "potential.xvg" in command
    assert "test ! -e" in command
    assert "Potential" in command
    assert calls[0]["side_effect_level"] == "P4_remote_file_write"


def test_gromacs_assist_analyze_does_not_require_ticket(monkeypatch: Any) -> None:
    module = load_md_engine()

    monkeypatch.setattr(
        module,
        "validate_authorization_ticket_scope",
        lambda **_kwargs: {
            "status": "missing",
            "blockers": ["authorization_ticket_path_required"],
        },
    )
    monkeypatch.setattr(
        module,
        "run_remote_process",
        lambda **_kwargs: {
            "status": "completed",
            "stdout": f"{'a' * 64} potential.xvg\n",
            "stderr": "",
            "exit_code": 0,
        },
    )

    with execution_mode_scope("assist"):
        payload = module.md_engine_gromacs_run(
            gromacs_request(
                operation="analyze",
                analysis_kind="energy",
                analysis_source_path="nvt.edr",
                analysis_output_name="potential.xvg",
                analysis_selection="Potential",
                execute=True,
            )
        )

    assert payload["status"] == "ok", payload.get("blockers")
    assert payload["authorization"]["status"] == "not_required"
    assert payload["analysis_performed"] is True


def test_gromacs_analyze_blocks_output_overlap_and_unsafe_selection() -> None:
    module = load_md_engine()

    payload = module.md_engine_gromacs_run(
        gromacs_request(
            operation="analyze",
            analysis_kind="energy",
            analysis_source_path="nvt.edr",
            analysis_output_name="nvt.edr",
            analysis_selection="Potential\nrm -rf",
        )
    )

    assert payload["status"] == "BLOCK"
    assert "gromacs_analysis_output_overlaps_source" in payload["blockers"]
    assert "gromacs_analysis_selection_invalid" in payload["blockers"]
