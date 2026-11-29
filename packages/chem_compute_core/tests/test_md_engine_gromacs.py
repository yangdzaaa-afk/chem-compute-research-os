from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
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
    return sys.modules[module_name]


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


@pytest.mark.parametrize(
    ("row", "expected", "terminal"),
    [
        ("123|PENDING|0:0|00:00:00|None\n", "pending", False),
        ("123|RUNNING|0:0|00:00:02|cn1\n", "running", False),
        ("123|COMPLETING|0:0|00:00:02|cn1\n", "running", False),
        ("123|COMPLETED|0:0|00:00:06|cn1\n", "completed", True),
        ("123|COMPLETED|1:0|00:00:06|cn1\n", "failed", True),
        ("123|TIMEOUT|0:15|00:01:00|cn1\n", "failed", True),
        ("123|CANCELLED by 1|0:15|00:00:06|cn1\n", "cancelled", True),
    ],
)
def test_gromacs_status_distinguishes_transport_from_job_state(
    monkeypatch, row, expected, terminal
):
    module = load_md_engine()
    monkeypatch.setattr(
        module,
        "run_remote_process",
        lambda **_: {
            "status": "completed",
            "stdout": row + "123.batch|COMPLETED|0:0|00:00:06|cn1\n",
            "stderr": "",
            "exit_code": 0,
        },
    )
    result = module.md_engine_gromacs_run(gromacs_request(operation="status", job_id="123"))
    assert result["status"] == "ok"
    assert result["scheduler"]["status"] == expected
    assert result["scheduler_terminal_confirmed"] is terminal


@pytest.mark.parametrize(
    "stdout",
    [
        "124|COMPLETED|0:0|00:00:06|cn1\n",
        "123|UNKNOWN|0:0||\n",
    ],
)
def test_gromacs_status_never_infers_completion_without_exact_job_evidence(monkeypatch, stdout):
    module = load_md_engine()
    monkeypatch.setattr(
        module,
        "run_remote_process",
        lambda **_: {
            "status": "completed",
            "stdout": stdout,
            "stderr": "",
            "exit_code": 0,
        },
    )
    result = module.md_engine_gromacs_run(gromacs_request(operation="status", job_id="123"))
    assert result["status"] == "BLOCK"
    assert result["scheduler_terminal_confirmed"] is False


@pytest.mark.parametrize("stdout", ["", "123.batch|COMPLETED|0:0|00:00:06|cn1\n"])
def test_gromacs_empty_parent_accounting_waits_without_early_collection(monkeypatch, stdout):
    module = load_md_engine()
    monkeypatch.setattr(
        module,
        "run_remote_process",
        lambda **_: {
            "status": "completed",
            "stdout": stdout,
            "stderr": "",
            "exit_code": 0,
        },
    )
    result = module.md_engine_gromacs_run(gromacs_request(operation="status", job_id="123"))
    assert result["status"] == "ok"
    assert result["scheduler"]["status"] == "waiting"
    assert result["scheduler"]["observation_pending"] is True
    assert result["status_evidence_complete"] is False
    assert result["scheduler_terminal_confirmed"] is False


def test_gromacs_failure_diagnosis_preserves_terminal_when_logs_unavailable(monkeypatch):
    module = load_md_engine()
    calls = []

    def remote(**kwargs):
        calls.append(kwargs["tool_id"])
        if kwargs["tool_id"] == "md-gromacs-failure-logs":
            raise OSError("connection dropped")
        return {
            "status": "completed",
            "exit_code": 0,
            "stdout": "123|OUT_OF_MEMORY|0:9|00:00:02|cn1\n",
        }

    monkeypatch.setattr(module, "run_remote_process", remote)
    result = module.md_engine_gromacs_run(gromacs_request(operation="status", job_id="123"))
    assert calls == ["md-gromacs-status", "md-gromacs-failure-logs"]
    assert result["scheduler_terminal_confirmed"] is True
    assert result["scheduler"]["status"] == "failed" and result["status"] == "ok"
    diagnosis = result["failure_diagnosis"]
    assert all(row["status"] == "unavailable" for row in diagnosis["logs"])
    assert diagnosis["observations"][0]["code"] == "scheduler_out_of_memory"
    assert diagnosis["retry_performed"] is False


def test_gromacs_success_does_not_read_failure_logs(monkeypatch):
    module = load_md_engine()
    calls = []

    def remote(**kwargs):
        calls.append(kwargs["tool_id"])
        return {"status": "completed", "exit_code": 0, "stdout": "123|COMPLETED|0:0|00:00:02|cn1\n"}

    monkeypatch.setattr(module, "run_remote_process", remote)
    result = module.md_engine_gromacs_run(gromacs_request(operation="status", job_id="123"))
    assert calls == ["md-gromacs-status"]
    assert "failure_diagnosis" not in result


def test_gromacs_controlled_submit_requires_lightweight_ticket_before_transport(
    monkeypatch: Any,
) -> None:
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

    with execution_mode_scope("controlled"):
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


def test_gromacs_controlled_submit_uses_engine_command_and_cluster_module(
    monkeypatch: Any,
) -> None:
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

    with execution_mode_scope("controlled"):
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


def test_gromacs_prepared_identity_is_checked_before_submit_lock_and_sbatch(tmp_path):
    import subprocess

    module = load_md_engine()
    task = tmp_path / "task"
    task.mkdir()
    (task / "md.tpr").write_bytes(b"changed after preparation")
    plan, blockers = module._gromacs_run_plan(gromacs_request(
        operation="submit", remote_workdir=str(task), remote_root=str(tmp_path),
        tpr_path="md.tpr", expected_input_identity={"md.tpr": {"sha256": "a" * 64}},
    ), run_id="bound-tpr")
    assert not blockers
    command = module._gromacs_submit_command(plan)
    assert command.index("PREPARED_INPUT_CHANGED") < command.index("mkdir -- .chem-compute-gromacs-submit.lock")
    completed = subprocess.run(["bash", "-c", command], capture_output=True, text=True)
    assert completed.returncode == 67
    assert "PREPARED_INPUT_CHANGED" in completed.stderr
    assert not (task / ".chem-compute-gromacs-submit.lock").exists()


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
def test_gromacs_assist_submit_uses_bounded_daily_record_without_ticket(
    monkeypatch: Any,
    mode: str,
) -> None:
    module = load_md_engine()
    calls: list[dict[str, Any]] = []

    def fake_remote_process(**kwargs: Any) -> dict[str, Any]:
        calls.append(kwargs)
        return {"status": "completed", "stdout": "JOB_ID=12345\n", "stderr": "", "exit_code": 0}

    monkeypatch.setattr(module, "run_remote_process", fake_remote_process)
    monkeypatch.setattr(
        module, "md_system_preflight", lambda *_: pytest.fail("submit requested a separate preflight")
    )
    records: list[dict[str, Any]] = []

    def record_daily(values=None, **kwargs):
        records.append({**(values or {}), **kwargs})
        return {"status": "ok", "record_path": "/tmp/daily-record.json"}

    monkeypatch.setattr(module, "record_daily_execution", record_daily)

    monkeypatch.setenv("CHEM_COMPUTE_EXECUTION_MODE", mode)
    with execution_mode_scope(mode):
        payload = module.md_engine_gromacs_run(
            gromacs_request(
                operation="submit",
                execute=True,
                resources={"nodes": 1, "cpus_per_task": 4, "walltime": "00:10:00"},
            )
        )

    assert payload["status"] == "submitted", payload
    assert payload["authorization"]["status"] == "not_required"
    assert payload["job_id"] == "12345"
    assert [item["status"] for item in records] == ["started", "submitted"]
    assert {item["execution_mode"] for item in records} == {mode}
    assert len(calls) == 1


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
    assert "gromacs_assist_walltime_exceeded" in payload["blockers"]
    assert called is False


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
@pytest.mark.parametrize(
    ("overrides", "blocker"),
    [
        ({"resources": {"nodes": 2}}, "gromacs_assist_nodes_exceeded"),
        ({"resources": {"cpus_per_task": 17}}, "gromacs_assist_cpus_exceeded"),
        ({"resources": {"walltime": "00:30:01"}}, "gromacs_assist_walltime_exceeded"),
        ({"resources": {"nodes": 0}}, "gromacs_resource_nodes_invalid"),
        ({"resources": {"nodes": True}}, "gromacs_resource_nodes_invalid"),
        ({"resources": {"cpus_per_task": -1}}, "gromacs_resource_cpus_invalid"),
        ({"resources": {"cpus_per_task": 0}}, "gromacs_resource_cpus_invalid"),
        ({"resources": {"cpus_per_task": 1.5}}, "gromacs_resource_cpus_invalid"),
        ({"resources": {"cpus_per_task": False}}, "gromacs_resource_cpus_invalid"),
        (
            {"resources": {"cpus_per_task": 2, "cpus": 32}},
            "gromacs_resource_cpus_conflicting",
        ),
        (
            {"resources": {"array": "0-3"}},
            "gromacs_assist_batch_or_array_control_forbidden",
        ),
        ({"resources": ["invalid"]}, "gromacs_resources_invalid"),
        ({"tpr_path": "md.gro"}, "gromacs_assist_tpr_input_required"),
        ({"tpr_path": ["a.tpr", "b.tpr"]}, "gromacs_assist_tpr_input_required"),
    ],
)
def test_gromacs_configured_daily_mode_blocks_unsafe_submit_before_side_effects(
    monkeypatch, mode, overrides, blocker
) -> None:
    module = load_md_engine()
    monkeypatch.setenv("CHEM_COMPUTE_EXECUTION_MODE", mode)
    monkeypatch.setattr(
        module, "run_remote_process", lambda **_: pytest.fail("unsafe request reached SSH")
    )
    monkeypatch.setattr(
        module, "record_daily_execution", lambda *_, **__: pytest.fail("unsafe request recorded")
    )

    result = module.md_engine_gromacs_run(
        gromacs_request(operation="submit", execute=True, **overrides)
    )

    assert result["status"] == "BLOCK"
    assert blocker in result["blockers"]
    assert result["submission_performed"] is False


@pytest.mark.parametrize("configured", ["assist", "reproducible"])
def test_gromacs_explicit_controlled_request_keeps_ticket_gate(monkeypatch, configured) -> None:
    module = load_md_engine()
    monkeypatch.setenv("CHEM_COMPUTE_EXECUTION_MODE", configured)
    monkeypatch.setattr(
        module, "run_remote_process", lambda **_: pytest.fail("controlled request reached SSH")
    )
    monkeypatch.setattr(
        module, "record_daily_execution", lambda *_, **__: pytest.fail("controlled used daily path")
    )

    result = module.md_engine_gromacs_run(
        gromacs_request(operation="submit", execute=True, execution_mode="controlled")
    )

    assert result["status"] == "BLOCK"
    assert "authorization_ticket_path_required" in result["blockers"]


def test_gromacs_scoped_controlled_cannot_be_downgraded_by_request(monkeypatch) -> None:
    module = load_md_engine()
    monkeypatch.setattr(
        module, "run_remote_process", lambda **_: pytest.fail("controlled scope reached SSH")
    )
    with execution_mode_scope("controlled"):
        result = module.md_engine_gromacs_run(
            gromacs_request(operation="submit", execute=True, execution_mode="assist")
        )
    assert result["status"] == "BLOCK"
    assert "authorization_ticket_path_required" in result["blockers"]


def test_gromacs_daily_start_record_failure_prevents_remote_submit(monkeypatch) -> None:
    module = load_md_engine()
    monkeypatch.setenv("CHEM_COMPUTE_EXECUTION_MODE", "assist")
    monkeypatch.setattr(module, "record_daily_execution", lambda *_, **__: {"status": "failed"})
    monkeypatch.setattr(
        module, "run_remote_process", lambda **_: pytest.fail("unrecorded submit reached SSH")
    )
    result = module.md_engine_gromacs_run(gromacs_request(operation="submit", execute=True))
    assert result["status"] == "BLOCK"
    assert "execution_record_not_saved" in result["blockers"]


def test_gromacs_daily_final_record_failure_preserves_submitted_job(monkeypatch) -> None:
    module = load_md_engine()
    monkeypatch.setenv("CHEM_COMPUTE_EXECUTION_MODE", "assist")
    calls = []

    def record(*_, **kwargs):
        if kwargs["status"] == "started":
            return {"status": "ok"}
        raise OSError("disk unavailable")

    def remote(**kwargs):
        calls.append(kwargs)
        return {"status": "completed", "stdout": "JOB_ID=12345\n", "exit_code": 0}

    monkeypatch.setattr(module, "record_daily_execution", record)
    monkeypatch.setattr(module, "run_remote_process", remote)
    result = module.md_engine_gromacs_run(gromacs_request(operation="submit", execute=True))
    assert result["status"] == "submitted"
    assert result["job_id"] == "12345"
    assert result["execution_record"]["status"] == "failed"
    assert result["retry_permitted"] is False
    assert len(calls) == 1


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
def test_gromacs_configured_daily_submit_persists_real_receipts(tmp_path, monkeypatch, mode):
    module = load_md_engine()
    project = tmp_path / "project"
    project.mkdir()
    evidence = tmp_path / "evidence"
    evidence.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_EXECUTION_MODE", mode)
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence))
    monkeypatch.setattr(
        module,
        "run_remote_process",
        lambda **_: {"status": "completed", "stdout": "JOB_ID=12345\n", "exit_code": 0},
    )
    result = module.md_engine_gromacs_run(
        gromacs_request(
            project_root=str(project),
            operation="submit",
            execute=True,
            run_id="daily-valid",
            resources={"nodes": 1, "cpus_per_task": 16, "walltime": "00:30:00"},
        )
    )
    assert result["status"] == "submitted", result
    assert result["execution_record"]["status"] == "ok"
    from project_tasks import _task_authority_store

    rows = [item.payload for item in _task_authority_store({"project_root": str(project)}).read_scope("daily_execution", limit=100)]
    rows.sort(key=lambda row: row["recorded_at_ns"])
    assert [row["status"] for row in rows] == ["started", "submitted"]
    assert {row["execution_mode"] for row in rows} == {mode}
    assert rows[-1]["job_id"] == "12345"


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


def test_gromacs_controlled_analyze_requires_authorization_before_remote_call(
    monkeypatch: Any,
) -> None:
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

    with execution_mode_scope("controlled"):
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


def test_gromacs_controlled_analyze_builds_cluster_energy_command_and_manifest(
    monkeypatch: Any,
) -> None:
    module = load_md_engine()
    calls: list[dict[str, Any]] = []

    def fake_remote_process(**kwargs: Any) -> dict[str, Any]:
        calls.append(kwargs)
        return {
            "status": "completed",
            "stdout": (
                f"CHEM_MD_INPUT before source {'b' * 64} 12\n"
                f"CHEM_MD_INPUT after source {'b' * 64} 12\n"
                f"{'a' * 64} potential.xvg\n"
            ),
            "stderr": "",
            "exit_code": 0,
        }

    monkeypatch.setattr(
        module,
        "validate_authorization_ticket_scope",
        lambda **_kwargs: {"status": "authorized", "authorization_id": "ticket-1"},
    )
    monkeypatch.setattr(module, "run_remote_process", fake_remote_process)

    with execution_mode_scope("controlled"):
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
    assert 'analysis_output=' in command and 'cmp -s' in command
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
            "stdout": (
                f"CHEM_MD_INPUT before source {'b' * 64} 12\n"
                f"CHEM_MD_INPUT after source {'b' * 64} 12\n"
                f"{'a' * 64} potential.xvg\n"
            ),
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
