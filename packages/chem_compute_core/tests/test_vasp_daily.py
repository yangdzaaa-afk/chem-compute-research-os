from __future__ import annotations

import hashlib
import importlib
import os
import shlex
import subprocess
from pathlib import Path

import pytest
from _mcp_test_helpers import import_vasp_server, write_minimal_vasp_input_set


@pytest.fixture
def daily(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    import_vasp_server()
    module = importlib.reload(importlib.import_module("servers.vasp_daily"))
    vasp = module.vasp
    workdir = tmp_path / "remote project" / "task one"
    write_minimal_vasp_input_set(workdir)
    (workdir / "INCAR").write_text("ENCUT = 400\nEDIFF = 1E-5\nIBRION = 2\nNSW = 3\n")
    (workdir / "candidate-source.json").write_text('{"candidate_id":"fixture"}\n')
    snapshot = {
        "status": "ok",
        "snapshot_workdir": str(workdir),
        "remote": {
            "status": "ok",
            "files": [
                {
                    "name": name,
                    "sha256": hashlib.sha256((workdir / name).read_bytes()).hexdigest(),
                    "size": (workdir / name).stat().st_size,
                }
                for name in ("INCAR", "POSCAR", "KPOINTS", "POTCAR", "candidate-source.json")
            ],
        },
    }
    monkeypatch.setattr(vasp, "vasp_validate_input_set", lambda _: snapshot)
    monkeypatch.setattr(
        vasp, "validate_vasp_mutation_authorization", lambda *a, **k: {"status": "authorized"}
    )
    monkeypatch.setattr(
        vasp, "build_vasp_submit_structure_preflight_gate", lambda *a, **k: {"status": "PASS"}
    )
    execution = {"node_status": {"status": "completed"}, "queue": {"status": "completed"}}
    monkeypatch.setattr(
        vasp,
        "collect_vasp_scheduler_snapshot",
        lambda *a, **k: (
            [
                {
                    "node": "node-a",
                    "cpus": 16,
                    "state": "idle",
                    "eligible_partitions": ["short"],
                }
            ],
            [],
            execution,
        ),
    )
    arguments = {
        "target": "test-cluster",
        "remote_root": str(workdir.parent),
        "workdir": str(workdir),
        "task_family": "relax",
        "logical_task_id": "daily-relax",
        "resources": {"nodes": 1, "ntasks": 2, "walltime": "00:05:00", "partition": "short"},
    }
    return module, arguments, workdir, snapshot


def _prepared_input_identity(workdir: Path) -> dict[str, dict[str, str | int]]:
    names = ("INCAR", "POSCAR", "KPOINTS", "POTCAR", "candidate-source.json")
    identity = {}
    for name in names:
        data = (workdir / name).read_bytes()
        identity[name] = {"sha256": hashlib.sha256(data).hexdigest()}
        if name == "POTCAR":
            identity[name]["bytes"] = len(data)
    return identity


def _update_snapshot_identity(snapshot: dict, workdir: Path, name: str) -> None:
    data = (workdir / name).read_bytes()
    next_row = {"name": name, "sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}
    rows = snapshot["remote"]["files"]
    for index, row in enumerate(rows):
        if row["name"] == name:
            rows[index] = next_row
            return
    rows.append(next_row)


def _write_squeue_fixture(bindir: Path, steps: str = "") -> None:
    squeue = bindir / "squeue"
    squeue.write_text(
        "#!/bin/sh\nset -eu\ntest -d .chem-compute-daily-submit.lock\n"
        "touch squeue-called\n" + steps
    )
    squeue.chmod(0o755)


def test_daily_vasp_preview_needs_no_decision_or_signature_services(daily) -> None:
    module, arguments, _, _ = daily
    result = module.daily_vasp_submit(arguments)
    assert result["status"] == "planned", result
    assert result["selected_partition"] == "short"
    assert result["authorization"]["status"] == "not_required"
    assert not result["publication_ready"]


@pytest.mark.parametrize("condition", ["valid", "active_job", "input_drift", "bad_geometry", "backup_conflict"])
def test_adsorption_submit_centers_rechecks_and_runs_only_the_centered_inputs(
    daily, monkeypatch, tmp_path, condition,
):
    from servers.vasp_submit_input_gates import build_vasp_submit_structure_preflight_gate

    module, arguments, workdir, snapshot = daily
    poscar = """periodic adsorption
1.0
10 0 0
0 10 0
0 0 20
Pt O
2 2
Selective dynamics
Direct
0.1 0.1 0.3 F F F
0.3 0.1 0.4 F F F
0.98 0.5 0.6 T T T
0.02 0.52 0.6 T T T
"""
    incar = "ENCUT=400\nEDIFF=1E-5\nEDIFFG=-0.03\nIBRION=2\nNSW=10\nISIF=2\nDIPOL=.5 .5 .5 # origin\n"
    for name, content in {
        "POSCAR": poscar, "INCAR": incar,
        "POTCAR": "TITEL = PAW_PBE Pt 06Sep2000\nEnd of Dataset\nTITEL = PAW_PBE O 08Apr2002\nEnd of Dataset\n",
    }.items():
        (workdir / name).write_text(content)
        _update_snapshot_identity(snapshot, workdir, name)
    monkeypatch.setattr(module.vasp, "build_vasp_submit_structure_preflight_gate", build_vasp_submit_structure_preflight_gate)
    arguments = {
        **arguments, "task_family": "adsorption", "adsorbate_indices": [2, 3],
        "slab_indices": [0, 1], "fixed_layer_indices": [0, 1],
        "adsorbate_bond_pairs": [[2, 3]], "require_selective_dynamics": True,
        "min_adsorbate_height": 1.0, "min_adsorbate_slab_distance": 20.0 if condition == "bad_geometry" else 1.0,
        "min_lateral_image_distance": 6.0, "min_vacuum_thickness": 12.0,
        "expected_input_identity": _prepared_input_identity(workdir),
    }
    preview = module.daily_vasp_submit(arguments)
    assert (workdir / "POSCAR").read_text() == poscar
    if condition == "bad_geometry":
        assert "structure_preflight_failed" in preview["blockers"]
        assert not preview["can_submit"]
        return
    assert preview["can_submit"], preview
    assert preview["adsorption_centering"]["rechecked"] is True
    assert preview["adsorption_centering"]["published"] is False
    if condition == "backup_conflict":
        backup = "INCAR.before-centering." + hashlib.sha256(incar.encode()).hexdigest()
        (workdir / backup).write_text("existing user file\n")
    bindir = tmp_path / "bin"
    bindir.mkdir()
    active_row = f"printf '%s\\n' {shlex.quote(arguments['logical_task_id'] + '|' + str(workdir))}\n" if condition == "active_job" else ""
    _write_squeue_fixture(bindir, active_row)
    sbatch = bindir / "sbatch"
    sbatch.write_text("#!/bin/sh\ncat > received.sbatch\nprintf '12345;test-cluster\\n'\n")
    sbatch.chmod(0o755)

    def execute(**request):
        if condition == "input_drift":
            (workdir / "POSCAR").write_text(poscar + "\n")
        completed = subprocess.run(
            ["bash", "-c", shlex.split(request["remote_command"])[2]],
            capture_output=True, text=True,
            env={**os.environ, "PATH": str(bindir) + ":" + os.environ["PATH"]},
        )
        return {"status": "completed" if completed.returncode == 0 else "failed",
                "exit_code": completed.returncode, "stdout": completed.stdout, "stderr": completed.stderr}

    monkeypatch.setattr(module, "run_remote_process", execute)
    result = module.daily_vasp_submit({**arguments, "dry_run": False}, expected_plan=preview)
    if condition != "valid":
        assert not result["submission_performed"], result
        if condition != "backup_conflict":
            assert not list(workdir.glob("POSCAR.before-centering.*"))
        else:
            assert (workdir / backup).read_text() == "existing user file\n"
            assert (workdir / "INCAR").read_text() == incar
        assert not (workdir / "received.sbatch").exists()
        assert (workdir / "POSCAR").read_text().strip() == poscar.strip()
        return
    assert result["job_id"] == "12345", result
    normalization = result["adsorption_centering"]
    assert normalization["published"] is True
    for name, original in (("POSCAR", poscar), ("INCAR", incar)):
        change = normalization["files"][name]
        assert (workdir / change["backup_path"]).read_text() == original
        assert (workdir / name).read_text() == change["content"]
        assert result["input_identity"][name]["sha256"] == change["sha256"]
        assert change["sha256"] in (workdir / "received.sbatch").read_text()
        assert result["source_input_identity"][name]["sha256"] == hashlib.sha256(original.encode()).hexdigest()


@pytest.mark.parametrize("dry_run", [True, False])
def test_daily_vasp_reuses_one_scheduler_snapshot_for_conflict_and_resources(daily, monkeypatch, dry_run):
    module, arguments, _, _ = daily
    snapshot = module.vasp.collect_vasp_scheduler_snapshot
    calls = []

    def observed(*args, **kwargs):
        calls.append((args, kwargs))
        return snapshot(*args, **kwargs)

    monkeypatch.setattr(module.vasp, "collect_vasp_scheduler_snapshot", observed)
    monkeypatch.setattr(module, "submit_daily_script", lambda **kwargs: {
        "status": "submitted", "submission_performed": True, "job_id": "12345",
    })
    result = module.daily_vasp_submit({**arguments, "dry_run": dry_run})

    assert result["status"] == ("planned" if dry_run else "submitted"), result
    assert len(calls) == 1


def test_daily_vasp_submitted_job_records_completed_execution(daily, monkeypatch):
    module, arguments, _, _ = daily
    recorded = []
    monkeypatch.setattr(module, "validate_project_lease_scope", lambda *a, **k: {"status": "authorized"})
    monkeypatch.setattr(
        module, "record_project_execution",
        lambda values: recorded.append(values) or {"status": "ok"},
    )
    monkeypatch.setattr(module, "submit_daily_script", lambda **k: {
        "status": "submitted", "submission_performed": True, "job_id": "12345",
    })

    result = module.daily_vasp_submit({
        **arguments, "dry_run": False, "project_lease_path": "/tmp/lease.json",
    })

    assert result["status"] == "submitted", result
    assert recorded[-1]["event"] == "completed"
    assert recorded[-1]["status"] == "submitted"
    assert recorded[-1]["job_ids"] == ["12345"]


@pytest.mark.parametrize("job_name", [None, "ZRT_PHE_END_R1"])
@pytest.mark.parametrize("candidate_count", [1, 4])
def test_daily_vasp_submits_reviewed_script_without_rewriting(
    daily, monkeypatch, tmp_path, job_name, candidate_count
):
    module, arguments, workdir, _ = daily
    script = """#!/bin/bash -l
#SBATCH --job-name=daily-relax
#SBATCH --partition=short
#SBATCH --nodelist=node-a
#SBATCH --nodes=1
#SBATCH --ntasks=2
#SBATCH --cpus-per-task=1
#SBATCH --exclusive
#SBATCH --mem=1G
#SBATCH --time=00:05:00
#SBATCH --output=slurm-%j.out
set -euo pipefail
test "$(lscpu -p=CORE,SOCKET | wc -l)" -gt 1
export I_MPI_FABRICS='shm'
mpirun -np "${SLURM_NTASKS}" vasp_std

"""
    candidates = [f"node-{chr(ord('a') + index)}" for index in range(candidate_count)]
    original_snapshot = module.vasp.collect_vasp_scheduler_snapshot

    def scheduler_snapshot(*args):
        nodes, jobs, execution = original_snapshot(*args)
        return [{**nodes[0], "node": name} for name in candidates], jobs, execution

    monkeypatch.setattr(module.vasp, "collect_vasp_scheduler_snapshot", scheduler_snapshot)
    script = script.replace("--nodelist=node-a", "--nodelist=" + ",".join(candidates))
    arguments["authorized_nodes"] = candidates
    arguments["resources"]["mem"] = "1024M"
    if job_name is not None:
        arguments["job_name"] = job_name
        mismatched = module.daily_vasp_submit(
            {
                **arguments,
                "reviewed_slurm_script": script,
                "reviewed_slurm_script_sha256": hashlib.sha256(script.encode()).hexdigest(),
            }
        )
        assert mismatched["blockers"] == ["reviewed_slurm_script_resource_mismatch:job-name"]
        script = script.replace("--job-name=daily-relax", f"--job-name={job_name}")
    arguments.update(
        dry_run=False,
        reviewed_slurm_script=script,
        reviewed_slurm_script_sha256=hashlib.sha256(script.encode()).hexdigest(),
    )
    bindir = tmp_path / "bin"
    bindir.mkdir()
    _write_squeue_fixture(bindir)
    sbatch = bindir / "sbatch"
    sbatch.write_text(
        '#!/bin/bash\ntest -z "${SBATCH_NTASKS:-}" || exit 1\n'
        'test -z "${SLURM_CLUSTERS:-}" || exit 1\n'
        'cat >received.sbatch\nprintf "12345;test-cluster\\n"\n'
    )
    sbatch.chmod(0o755)

    def execute(**request):
        completed = subprocess.run(
            ["bash", "-c", shlex.split(request["remote_command"])[2]],
            capture_output=True,
            text=True,
            env={
                **os.environ,
                "PATH": str(bindir) + ":" + os.environ["PATH"],
                "SBATCH_NTASKS": "99",
                "SLURM_CLUSTERS": "other-cluster",
            },
        )
        return {
            "status": "completed" if completed.returncode == 0 else "failed",
            "exit_code": completed.returncode,
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }

    monkeypatch.setattr(module, "run_remote_process", execute)
    result = module.daily_vasp_submit({**arguments, "reviewed_slurm_script": script + "#"})
    assert result["blockers"] == ["reviewed_slurm_script_sha256_mismatch"]
    old_directive = script.replace("set -euo pipefail", "#SLURM --ntasks=99\nset -euo pipefail")
    result = module.daily_vasp_submit({
        **arguments,
        "reviewed_slurm_script": old_directive,
        "reviewed_slurm_script_sha256": hashlib.sha256(old_directive.encode()).hexdigest(),
    })
    assert result["blockers"] == ["reviewed_slurm_script_directive_invalid"]
    result = module.daily_vasp_submit({**arguments, "authorized_nodes": ["node-b"]})
    assert "reviewed_slurm_script_nodes_outside_eligible_scope" in result["blockers"]
    assert not (workdir / "received.sbatch").exists()
    result = module.daily_vasp_submit(arguments)
    assert result["job_id"] == "12345", result
    assert result["selected_nodes"] == candidates
    assert result["logical_task_id"] == "daily-relax"
    assert result["job_name"] == (job_name or "daily-relax")
    assert (workdir / "received.sbatch").read_bytes() == script.encode()
    assert result["reviewed_slurm_script_sha256"] == arguments["reviewed_slurm_script_sha256"]
    assert not module.daily_vasp_submit(arguments)["submission_performed"]


def test_reviewed_slurm_script_accepts_equivalent_short_options_and_scoped_chdir(daily):
    module, arguments, _, _ = daily
    resources = {**arguments["resources"], "mem": "1024M"}
    script = """#!/bin/bash
#SBATCH -J daily-relax
#SBATCH -p short
#SBATCH -N 1
#SBATCH -n 2
#SBATCH -c 1
#SBATCH -w node-a
#SBATCH --mem=1024M
#SBATCH -t 00:05:00
#SBATCH -D /scratch/project/task-1
#SBATCH -o slurm.%j.out
#SBATCH -e slurm.%j.err
#SBATCH --signal=B:USR1@180
set -euo pipefail
mpirun -np \"${SLURM_NTASKS}\" vasp_std
"""

    nodes = module.validate_reviewed_slurm_script(
        script,
        hashlib.sha256(script.encode()).hexdigest(),
        resources,
        "daily-relax",
        "/scratch/project/task-1",
    )

    assert nodes == ["node-a"]
    with pytest.raises(ValueError, match="resource_mismatch:chdir"):
        module.validate_reviewed_slurm_script(
            script,
            hashlib.sha256(script.encode()).hexdigest(),
            resources,
            "daily-relax",
            "/scratch/project/other-task",
        )


def test_reviewed_slurm_script_rejects_chdir_outside_the_task_root(daily):
    module, arguments, _, _ = daily
    script = """#!/bin/bash
#SBATCH -J daily-relax
#SBATCH -p short
#SBATCH -N 1
#SBATCH -n 2
#SBATCH -w node-a
#SBATCH -t 00:05:00
#SBATCH -D /scratch/project/neighbor
vasp_std
"""
    with pytest.raises(ValueError, match="reviewed_slurm_script_resource_mismatch:chdir"):
        module.validate_reviewed_slurm_script(
            script,
            hashlib.sha256(script.encode()).hexdigest(),
            arguments["resources"],
            "daily-relax",
            "/scratch/project/task-1",
        )


@pytest.mark.parametrize("hosts,nodes", [("node-a,node-a", 1), ("node-a,../x", 1), ("node-a", 2), ("", 1)])
def test_reviewed_script_rejects_duplicate_invalid_or_insufficient_nodes(daily, hosts, nodes):
    module, arguments, _, _ = daily
    resources = {**arguments["resources"], "nodes": nodes}
    script = (
        "#!/bin/bash\n#SBATCH --job-name=daily-relax\n#SBATCH --partition=short\n"
        f"#SBATCH --nodes={nodes}\n#SBATCH --ntasks=2\n#SBATCH --time=00:05:00\n"
        + (f"#SBATCH --nodelist={hosts}\n" if hosts else "") + "vasp_std\n"
    )
    with pytest.raises(ValueError, match="reviewed_slurm_script_"):
        module.validate_reviewed_slurm_script(script, hashlib.sha256(script.encode()).hexdigest(), resources, "daily-relax")


@pytest.mark.parametrize("allowed", [["node-a", "node-a"], ["../node-a"], [1], "node-a"])
def test_daily_vasp_rejects_invalid_authorized_node_collection(daily, allowed):
    module, arguments, _, _ = daily
    result = module.daily_vasp_submit({**arguments, "authorized_nodes": allowed})
    assert "authorized_nodes_invalid" in result["blockers"]
    assert not result["submission_performed"]


def test_reviewed_candidate_set_rejects_unavailable_member(daily, monkeypatch):
    module, arguments, _, _ = daily
    original = module.vasp.collect_vasp_scheduler_snapshot

    def snapshot(*args):
        nodes, jobs, execution = original(*args)
        return [*nodes, {**nodes[0], "node": "node-b", "state": "down"}], jobs, execution

    monkeypatch.setattr(module.vasp, "collect_vasp_scheduler_snapshot", snapshot)
    script = (
        "#!/bin/bash\n#SBATCH --job-name=daily-relax\n#SBATCH --partition=short\n"
        "#SBATCH --nodes=1\n#SBATCH --ntasks=2\n#SBATCH --time=00:05:00\n"
        "#SBATCH --nodelist=node-a,node-b\nvasp_std\n"
    )
    result = module.daily_vasp_submit({
        **arguments, "authorized_nodes": ["node-a", "node-b"],
        "reviewed_slurm_script": script,
        "reviewed_slurm_script_sha256": hashlib.sha256(script.encode()).hexdigest(),
    })
    assert "reviewed_slurm_script_nodes_outside_eligible_scope" in result["blockers"]
    assert not result["submission_performed"]


def test_reviewed_candidate_set_must_match_authorized_nodes(daily):
    module, arguments, _, _ = daily
    script = (
        "#!/bin/bash\n#SBATCH --job-name=daily-relax\n#SBATCH --partition=short\n"
        "#SBATCH --nodes=1\n#SBATCH --ntasks=2\n#SBATCH --time=00:05:00\n"
        "#SBATCH --nodelist=node-a\nvasp_std\n"
    )
    result = module.daily_vasp_submit({
        **arguments,
        "authorized_nodes": ["node-a", "node-b"],
        "reviewed_slurm_script": script,
        "reviewed_slurm_script_sha256": hashlib.sha256(script.encode()).hexdigest(),
    })
    assert "reviewed_slurm_script_node_scope_mismatch" in result["blockers"]
    assert not result["submission_performed"]


def test_reviewed_candidate_set_requires_explicit_authorized_nodes(daily):
    module, arguments, _, _ = daily
    script = (
        "#!/bin/bash\n#SBATCH --job-name=daily-relax\n#SBATCH --partition=short\n"
        "#SBATCH --nodes=1\n#SBATCH --ntasks=2\n#SBATCH --time=00:05:00\n"
        "#SBATCH --nodelist=node-a\nvasp_std\n"
    )
    result = module.daily_vasp_submit({
        **arguments,
        "reviewed_slurm_script": script,
        "reviewed_slurm_script_sha256": hashlib.sha256(script.encode()).hexdigest(),
    })
    assert "reviewed_slurm_script_authorized_nodes_required" in result["blockers"]
    assert not result["submission_performed"]


def test_daily_vasp_renders_explicit_job_name(daily) -> None:
    module, arguments, _, _ = daily
    result = module.daily_vasp_submit({**arguments, "job_name": "ZRT_PHE_END_R1"})
    assert result["status"] == "planned", result
    assert "#SBATCH --job-name=ZRT_PHE_END_R1" in result["slurm_script"].splitlines()


def test_daily_vasp_checks_logical_task_conflicts_with_explicit_job_name(daily, monkeypatch) -> None:
    module, arguments, _, _ = daily
    snapshot = module.vasp.collect_vasp_scheduler_snapshot

    def with_active_attempt(*args):
        nodes, _, execution = snapshot(*args)
        active = {
            "job_id": "123",
            "name": arguments["logical_task_id"],
            "state": "RUNNING",
            "workdir": f"{arguments['remote_root']}/previous-attempt",
        }
        return nodes, [active], execution

    monkeypatch.setattr(module.vasp, "collect_vasp_scheduler_snapshot", with_active_attempt)
    result = module.daily_vasp_submit({**arguments, "job_name": "ZRT_PHE_END_R1"})
    assert result["can_submit"] is False
    assert "existing_active_job_same_logical_task_id" in result["blockers"]


@pytest.mark.parametrize("changed_name", ["INCAR", "POSCAR", "candidate-source.json"])
def test_daily_vasp_rejects_prepared_input_identity_drift_before_scheduler(
    daily, monkeypatch, changed_name
) -> None:
    module, arguments, workdir, snapshot = daily
    expected = _prepared_input_identity(workdir)
    (workdir / changed_name).write_bytes(
        (workdir / changed_name).read_bytes() + b"drift\n"
    )
    _update_snapshot_identity(snapshot, workdir, changed_name)
    arguments = {**arguments, "expected_input_identity": expected}
    monkeypatch.setattr(
        module.vasp,
        "collect_vasp_scheduler_snapshot",
        lambda *a, **k: pytest.fail("scheduler must not be queried after input drift"),
    )
    result = module.daily_vasp_submit(arguments)
    assert result["submission_performed"] is False
    assert f"prepared_input_identity_changed:{changed_name}" in result["blockers"]


def test_daily_vasp_accepts_unchanged_prepared_identity_and_submits(daily, monkeypatch) -> None:
    module, arguments, workdir, _ = daily
    arguments = {
        **arguments,
        "dry_run": False,
        "expected_input_identity": _prepared_input_identity(workdir),
    }
    calls = []
    monkeypatch.setattr(
        module,
        "submit_daily_script",
        lambda **kwargs: calls.append(kwargs)
        or {"status": "submitted", "submission_performed": True, "job_id": "123"},
    )
    result = module.daily_vasp_submit(arguments)
    assert result["submission_performed"] is True, result
    assert len(calls) == 1


@pytest.mark.parametrize("missing_name", ["POSCAR", "candidate-source.json"])
def test_daily_vasp_rejects_missing_prepared_identity_entry_before_scheduler(
    daily, monkeypatch, missing_name
) -> None:
    module, arguments, workdir, _ = daily
    expected = _prepared_input_identity(workdir)
    expected.pop(missing_name)
    arguments = {**arguments, "expected_input_identity": expected}
    monkeypatch.setattr(
        module.vasp,
        "collect_vasp_scheduler_snapshot",
        lambda *a, **k: pytest.fail("scheduler must not be queried for incomplete identity"),
    )
    result = module.daily_vasp_submit(arguments)
    assert f"prepared_input_identity_missing:{missing_name}" in result["blockers"]


def test_daily_vasp_missing_budget_requires_partition_query(daily, monkeypatch) -> None:
    module, arguments, _, _ = daily
    arguments["resources"].pop("walltime")
    monkeypatch.setattr(
        module.vasp, "vasp_validate_input_set", lambda _: pytest.fail("remote read")
    )
    monkeypatch.setattr(
        module,
        "run_remote_process",
        lambda **_: {"status": "failed", "stderr": "scontrol unavailable"},
    )
    result = module.daily_vasp_submit(arguments)
    assert "partition_limits_unavailable" in result["blockers"]


def test_daily_vasp_omitted_walltime_uses_unlimited_partition_default(daily) -> None:
    module, arguments, _, _ = daily
    arguments["resources"].pop("walltime")
    arguments["fixture_partition_stdout"] = (
        "PartitionName=short DefaultTime=NONE MaxTime=UNLIMITED Nodes=node-a\n"
    )
    result = module.daily_vasp_submit(arguments)
    assert result["status"] == "planned", result
    assert result["resources"]["walltime"] == "UNLIMITED"
    assert "#SBATCH --time=" not in result["slurm_script"]
    assert result["partition_limits"]["effective_walltime"] == "UNLIMITED"


@pytest.mark.parametrize(
    ("default", "maximum", "effective"),
    [("01:30:00", "04:00:00", "01:30:00"), ("NONE", "2-00:00:00", "48:00:00")],
)
def test_daily_vasp_omitted_walltime_uses_partition_default(daily, default, maximum, effective) -> None:
    module, arguments, _, _ = daily
    arguments["resources"].pop("walltime")
    arguments["fixture_partition_stdout"] = (
        f"PartitionName=short MaxTime={maximum} DefaultTime={default} Nodes=node-a\n"
    )
    result = module.daily_vasp_submit(arguments)
    assert result["status"] == "planned", result
    assert result["resources"]["walltime"] == effective
    assert f"#SBATCH --time={effective}" in result["slurm_script"]


def test_daily_vasp_omitted_walltime_checks_effective_lease_limit(daily, monkeypatch) -> None:
    from servers.authorization import evaluate_resource_scope

    module, arguments, _, _ = daily
    arguments["resources"].pop("walltime")
    arguments.update(dry_run=False, project_lease_path="lease.yaml")
    monkeypatch.setattr(
        module, "run_remote_process",
        lambda **_: {"status": "completed", "stdout": "PartitionName=short DefaultTime=NONE MaxTime=UNLIMITED"},
    )

    def check_lease(*_, resources, **_kwargs):
        checked = evaluate_resource_scope(
            {"resource_budget": "nodes<=1; ntasks<=2", "walltime_budget": "00:05:00"},
            resources,
        )
        return {"status": "denied", "blockers": checked["blockers"]}

    monkeypatch.setattr(module, "validate_project_lease_scope", check_lease)
    monkeypatch.setattr(module.vasp, "vasp_validate_input_set", lambda _: pytest.fail("remote input read"))
    result = module.daily_vasp_submit(arguments)
    assert result["blockers"] == ["authorization_walltime_budget_exceeded"]
    assert result["submission_performed"] is False


def test_daily_vasp_unlimited_walltime_omits_scheduler_time(daily, monkeypatch) -> None:
    module, arguments, _, _ = daily
    arguments["resources"]["walltime"] = "UNLIMITED"
    result = module.daily_vasp_submit(arguments)
    assert result["status"] == "planned", result
    assert "#SBATCH --time=" not in result["slurm_script"]
    assert result["resources"]["walltime"] == "UNLIMITED"


def test_reviewed_script_requires_no_time_for_unlimited_walltime(daily) -> None:
    module, arguments, _, _ = daily
    resources = {**arguments["resources"], "walltime": "UNLIMITED"}
    script = (
        "#!/bin/bash\n#SBATCH --job-name=daily-relax\n#SBATCH --partition=short\n"
        "#SBATCH --nodelist=node-a\n#SBATCH --nodes=1\n#SBATCH --ntasks=2\n"
        "set -euo pipefail\n"
    )
    digest = hashlib.sha256(script.encode()).hexdigest()
    assert module.validate_reviewed_slurm_script(script, digest, resources, "daily-relax") == ["node-a"]
    finite_script = script.replace("#SBATCH --ntasks=2\n", "#SBATCH --ntasks=2\n#SBATCH --time=01:00:00\n")
    with pytest.raises(ValueError, match="resource_mismatch:time"):
        module.validate_reviewed_slurm_script(
            finite_script,
            hashlib.sha256(finite_script.encode()).hexdigest(),
            resources,
            "daily-relax",
        )


def test_daily_vasp_memory_reaches_scheduler_and_authorization(daily, monkeypatch) -> None:
    module, arguments, _, _ = daily
    arguments["resources"]["mem"] = "1.5G"
    arguments["dry_run"] = False
    checked = []
    monkeypatch.setattr(
        module.vasp,
        "validate_vasp_mutation_authorization",
        lambda args, **kwargs: (
            checked.append(args) or {"status": "denied", "blockers": ["test-stop"]}
        ),
    )
    assert module.daily_vasp_submit(arguments)["blockers"] == ["test-stop"]
    assert checked[0]["resources"]["mem"] == "1536M"
    arguments["dry_run"] = True
    result = module.daily_vasp_submit(arguments)
    assert result["status"] == "planned"
    assert "#SBATCH --mem=1536M" in result["slurm_script"]


def test_daily_vasp_missing_memory_is_checked_against_declared_cap(daily, monkeypatch) -> None:
    from servers.authorization import evaluate_resource_scope

    module, arguments, _, _ = daily
    arguments["dry_run"] = False

    def authorization(args, **kwargs):
        scope = evaluate_resource_scope({"resource_budget": "max_mem=1G"}, args["resources"])
        return {"status": "denied", "blockers": scope["blockers"]}

    monkeypatch.setattr(module.vasp, "validate_vasp_mutation_authorization", authorization)
    assert "authorization_memory_scope_invalid" in module.daily_vasp_submit(arguments)["blockers"]


@pytest.mark.parametrize("memory", ["unlimited", "1G\n#SBATCH --exclusive", "0", "1K"])
def test_daily_vasp_invalid_memory_stops_before_remote_read(daily, monkeypatch, memory) -> None:
    module, arguments, _, _ = daily
    arguments["resources"]["mem"] = memory
    monkeypatch.setattr(
        module.vasp, "vasp_validate_input_set", lambda _: pytest.fail("remote read")
    )
    assert module.daily_vasp_submit(arguments)["blockers"] == [
        "memory_must_be_positive_whole_megabytes"
    ]


def test_daily_vasp_requires_explicit_task_family(daily, monkeypatch) -> None:
    module, arguments, _, _ = daily
    arguments.pop("task_family")
    monkeypatch.setattr(
        module.vasp, "vasp_validate_input_set", lambda _: pytest.fail("remote read")
    )
    assert "explicit_task_family_required" in module.daily_vasp_submit(arguments)["blockers"]


def test_daily_vasp_denied_ticket_stops_before_remote_read(daily, monkeypatch) -> None:
    module, arguments, _, _ = daily
    arguments["dry_run"] = False
    monkeypatch.setattr(
        module.vasp,
        "validate_vasp_mutation_authorization",
        lambda *a, **k: {
            "status": "denied",
            "blockers": ["authorization_resource_budget_exceeded"],
        },
    )
    monkeypatch.setattr(
        module.vasp, "vasp_validate_input_set", lambda _: pytest.fail("remote read")
    )
    assert module.daily_vasp_submit(arguments)["blockers"] == [
        "authorization_resource_budget_exceeded"
    ]


def test_daily_vasp_keeps_family_scientific_checks(daily) -> None:
    module, arguments, workdir, _ = daily
    (workdir / "INCAR").write_text("IBRION = -1\nNSW = 0\n")
    result = module.daily_vasp_submit(arguments)
    assert "family_preflight_failed" in result["blockers"]


@pytest.mark.parametrize(
    "damage",
    [
        "existing_output",
        "restart_output",
        "stdout_log",
        "broken_output_link",
        "changed_input",
        "changed_input_during_queue_check",
        "late_workdir_conflict",
        "late_logical_task_conflict",
        "unrelated_queue_entry",
        "queue_failed",
        "symlink",
        "duplicate",
        "normal",
    ],
)
def test_daily_vasp_remote_guard_and_submission(daily, monkeypatch, tmp_path, damage) -> None:
    module, arguments, workdir, _ = daily
    arguments["dry_run"] = False
    if damage == "existing_output":
        (workdir / "OUTCAR").write_text("preserve\n")
    if damage == "broken_output_link":
        (workdir / "OUTCAR").symlink_to(tmp_path / "absent")
    if damage == "restart_output":
        (workdir / "WAVECAR").write_text("preserve restart\n")
    if damage == "stdout_log":
        (workdir / "stdout").write_text("preserve log\n")
    if damage == "changed_input":
        (workdir / "POTCAR").write_text("changed potential\n")
    if damage == "duplicate":
        (workdir / ".chem-compute-daily-submit.lock").mkdir()
    if damage == "symlink":
        outside = tmp_path / "outside"
        outside.mkdir()
        relocated = outside / workdir.name
        workdir.rename(relocated)
        workdir.symlink_to(relocated, target_is_directory=True)
    bindir = tmp_path / "bin"
    bindir.mkdir()
    logical_id = arguments["logical_task_id"]
    queue_rows = {
        "late_workdir_conflict": f"other-job|{workdir.resolve()}",
        "late_logical_task_conflict": f"{logical_id}|{workdir}-other",
        "unrelated_queue_entry": f"{logical_id}-other|{workdir}-other",
    }
    queue_steps = {
        "changed_input_during_queue_check": "printf '%s\\n' 'late input change' > POTCAR\n",
        "queue_failed": "exit 1\n",
        **{case: f"printf '%s\\n' {shlex.quote(row)}\n" for case, row in queue_rows.items()},
    }
    _write_squeue_fixture(bindir, queue_steps.get(damage, ""))
    sbatch = bindir / "sbatch"
    sbatch.write_text("#!/bin/sh\ntouch sbatch-called\ncat >/dev/null\nprintf '12345;test-cluster\\n'\n")
    sbatch.chmod(0o755)

    def execute(**kwargs):
        command = kwargs["remote_command"]
        # The production path uses SSH; execute only its generated shell in this sandbox.
        script = shlex.split(command)[2]
        completed = subprocess.run(
            ["bash", "-c", script],
            capture_output=True,
            text=True,
            env={**os.environ, "PATH": str(bindir) + ":" + os.environ["PATH"]},
        )
        return {
            "status": "completed" if completed.returncode == 0 else "failed",
            "exit_code": completed.returncode,
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }

    monkeypatch.setattr(module, "run_remote_process", execute)
    result = module.daily_vasp_submit(arguments)
    submitted = damage in {"normal", "unrelated_queue_entry"}
    assert result["submission_performed"] is submitted, result
    assert (workdir / "sbatch-called").exists() is submitted
    if damage in queue_steps or damage == "normal":
        assert (workdir / "squeue-called").is_file()
    blockers = {
        "changed_input_during_queue_check": "submit_input_or_output_guard_failed",
        "late_workdir_conflict": "existing_active_job_same_workdir",
        "late_logical_task_conflict": "existing_active_job_same_logical_task_id",
        "queue_failed": "scheduler_observation_failed",
    }
    if damage in blockers:
        assert result["status"] == "blocked", result
        assert blockers[damage] in result["blockers"]
    if damage in queue_steps and not submitted:
        assert not (workdir / ".chem-compute-daily-submit.lock").exists()
    if damage == "normal":
        assert result["job_id"] == "12345"
        assert (
            workdir / ".chem-compute-daily-submit.lock" / "job-id"
        ).read_text().strip() == "12345;test-cluster"
        duplicate = module.daily_vasp_submit(arguments)
        assert duplicate["status"] == "uncertain", duplicate
        assert not duplicate["retry_permitted"]
    if damage == "existing_output":
        assert (workdir / "OUTCAR").read_text() == "preserve\n"


def test_daily_vasp_scheduler_failure_does_not_submit(daily, monkeypatch) -> None:
    module, arguments, _, _ = daily
    arguments["dry_run"] = False
    monkeypatch.setattr(
        module.vasp,
        "collect_vasp_scheduler_snapshot",
        lambda *a, **k: ([], [], {"queue": {"status": "failed"}}),
    )
    monkeypatch.setattr(module, "run_remote_process", lambda **k: pytest.fail("remote write"))
    assert "scheduler_observation_failed" in module.daily_vasp_submit(arguments)["blockers"]


def test_daily_vasp_multi_node_requires_enough_tasks(daily) -> None:
    module, arguments, _, _ = daily
    arguments["resources"].update({"nodes": 3, "ntasks": 2})
    assert "ntasks_must_cover_requested_nodes" in module.daily_vasp_submit(arguments)["blockers"]


def test_daily_vasp_multi_node_preserves_explicit_resources(daily, monkeypatch) -> None:
    module, arguments, _, _ = daily
    arguments["resources"].update({"nodes": 2, "ntasks": 4})
    execution = {"node_status": {"status": "completed"}, "queue": {"status": "completed"}}
    monkeypatch.setattr(
        module.vasp,
        "collect_vasp_scheduler_snapshot",
        lambda *a, **k: (
            [
                {"node": node, "cpus": 8, "state": "idle", "eligible_partitions": ["short"]}
                for node in ("node-a", "node-b")
            ],
            [],
            execution,
        ),
    )
    result = module.daily_vasp_submit(arguments)
    assert result["status"] == "planned", result
    assert "#SBATCH --nodes=2" in result["slurm_script"]
    assert "#SBATCH --ntasks=4" in result["slurm_script"]
    assert "#SBATCH --nodelist=" not in result["slurm_script"]


def test_daily_vasp_configures_mpi_after_module_load(daily):
    module, arguments, _, _ = daily
    arguments.update(
        {
            "module": "vasp/custom",
            "mpi_library": "/cluster libraries/libpmi2.so",
            "mpi_type": "pmi2",
        }
    )
    result = module.daily_vasp_submit(arguments)
    assert result["status"] == "planned", result
    script = result["slurm_script"]
    assert "test -f '/cluster libraries/libpmi2.so'" in script
    assert "export I_MPI_PMI_LIBRARY='/cluster libraries/libpmi2.so'" in script
    assert "srun --mpi='pmi2' vasp_std" in script
    assert (
        script.index("module load vasp/custom")
        < script.index("export I_MPI_PMI_LIBRARY")
        < script.index("srun --mpi=")
    )


def test_daily_script_classifies_missing_launcher_before_start(daily, tmp_path):
    from chem_compute_vasp.text_output import parse_vasp_stderr

    module, arguments, _, _ = daily
    preview = module.daily_vasp_submit({**arguments, "launcher": "mpirun"})
    line = next(
        line for line in preview["slurm_script"].splitlines()
        if "vasp_launcher_missing" in line
    )
    result = subprocess.run(
        ["/bin/bash", "-c", line], env={"PATH": str(tmp_path)}, capture_output=True, check=False
    )
    assert result.returncode == 97
    stderr = tmp_path / "stderr"
    stderr.write_bytes(result.stderr)
    assert "launcher_missing" in parse_vasp_stderr(stderr)["markers"]


def test_daily_vasp_reads_optional_mpi_environment(daily, monkeypatch):
    module, arguments, _, _ = daily
    monkeypatch.setenv("CHEM_COMPUTE_VASP_PMI_LIBRARY", "/site/mpi/libpmi.so")
    monkeypatch.setenv("CHEM_COMPUTE_VASP_MPI_TYPE", "pmix_v3")
    script = module.daily_vasp_submit(arguments)["slurm_script"]
    assert "export I_MPI_PMI_LIBRARY='/site/mpi/libpmi.so'" in script
    assert "srun --mpi='pmix_v3' vasp_std" in script


@pytest.mark.parametrize("library_exists", [True, False])
def test_daily_vasp_mpi_runtime_requires_library_and_passes_launcher_configuration(
    daily, tmp_path, library_exists
):
    module, arguments, workdir, _ = daily
    library = tmp_path / "mpi libraries" / "libpmi.so"
    library.parent.mkdir()
    if library_exists:
        library.write_text("fake PMI library fixture")
    arguments.update({"mpi_library": str(library), "mpi_type": "pmi2"})
    script = module.daily_vasp_submit(arguments)["slurm_script"]
    bindir = tmp_path / "mpi-bin"
    bindir.mkdir()
    launcher = bindir / "srun"
    launcher.write_text('#!/bin/sh\nprintf "%s|%s\\n" "$I_MPI_PMI_LIBRARY" "$*"\n')
    launcher.chmod(0o755)
    executable = bindir / "vasp_std"
    executable.write_text("#!/bin/sh\nexit 0\n")
    executable.chmod(0o755)
    completed = subprocess.run(
        ["bash", "-c", script],
        cwd=workdir,
        capture_output=True,
        text=True,
        env={**os.environ, "PATH": str(bindir) + ":" + os.environ["PATH"]},
    )
    assert (completed.returncode == 0) is library_exists
    if library_exists:
        assert completed.stdout.strip() == f"{library}|--mpi=pmi2 vasp_std"
    else:
        assert not completed.stdout


@pytest.mark.parametrize(
    ("field", "value", "blocker"),
    [
        ("mpi_library", "/site/libpmi.so;touch /tmp/pwned", "mpi_library_invalid"),
        ("mpi_library", "/site/$(touch /tmp/pwned)/libpmi.so", "mpi_library_invalid"),
        ("mpi_library", "relative/libpmi.so", "mpi_library_invalid"),
        ("mpi_library", "/site/../other/libpmi.so", "mpi_library_invalid"),
        ("mpi_type", "pmi2;touch /tmp/pwned", "mpi_type_invalid"),
        ("mpi_type", "pmi2\nexport BAD=1", "mpi_type_invalid"),
    ],
)
def test_daily_vasp_rejects_invalid_mpi_configuration_before_remote_read(
    daily, monkeypatch, field, value, blocker
):
    module, arguments, _, _ = daily
    arguments[field] = value
    monkeypatch.setattr(
        module.vasp, "vasp_validate_input_set", lambda _: pytest.fail("remote read")
    )
    assert blocker in module.daily_vasp_submit(arguments)["blockers"]
