from __future__ import annotations

import hashlib
import importlib
import json
import os
import shlex
import subprocess
import sys

import pytest

pytest_plugins = ["test_vasp_daily"]


@pytest.fixture
def cluster(daily, monkeypatch, tmp_path):
    module, arguments, workdir, _ = daily
    jobsub = importlib.import_module("cluster_jobsub")
    shared = importlib.import_module("chem_mcp_shared")
    bindir = tmp_path / "bin"
    bindir.mkdir()
    command = bindir / "jobsub"
    command.write_text(f"#!{sys.executable}\n" + '''
import json
import pathlib
import sys

args = sys.argv[1:]
if "--help" in args:
    print("jobsub --task --software --version --variant --batch --output-dir --force --dry-run")
    raise SystemExit(0)
if "--list" in args:
    print("SOFTWARE VERSION VARIANTS")
    print("vasp-cpu 6.3.2-baolu std gam ncl")
    print("future-code 2030.2 experimental")
    print("cp2k 2026.1 -")
    raise SystemExit(0)
def option(name, default=""):
    return args[args.index(name) + 1] if name in args else default
software = option("-s", "future-code")
version = option("-v", "2026.1" if software == "cp2k" else "2030.2")
variant = option("-k", "std" if software == "vasp-cpu" else "")
partition = option("-p", "short")
name = option("-J")
if "--batch" in args:
    answers = sys.stdin.read().splitlines()
    if "-s" in args:
        assert software == "cp2k" and option("--task") == "3"
        assert answers == ["4", ""]
    else:
        assert answers == ["3", "new-software", "new-version"]
script = f"#!/bin/bash\\n#SBATCH --job-name={name}\\n#SBATCH -t 999:00:00\\n#SBATCH -p {partition}\\n#SBATCH -N 1\\n#SBATCH --ntasks-per-node=16\\n\\n# native environment\\nprintf application\\n"
if software == "cp2k":
    script = script.replace("--ntasks-per-node=16", "-n 8\\n#SBATCH --cpus-per-task=2")
if "--dry-run" in args:
    print(f"[jobsub] 任务=完整软件列表 软件={software} 版本={version} 变体={variant or '-'} 分区={partition} 作业名={name}", file=sys.stderr)
    sys.stdout.write(script)
else:
    filename = f"jobsub_{software}_{version}" + (f"_{variant}" if variant else "") + ".slurm"
    pathlib.Path(filename).write_text(script)
    pathlib.Path("do.pbs").write_text(script)
    with pathlib.Path("jobsub.log").open("a") as handle:
        handle.write(json.dumps(args) + "\\n")
    print("已生成: " + filename)
''')
    command.chmod(0o755)
    sbatch = bindir / "sbatch"
    sbatch.write_text(f"#!{sys.executable}\n" + '''
import json
import pathlib
import sys
args = sys.argv[1:]
filename = next(arg for arg in args if arg.endswith(".slurm"))
assert pathlib.Path(filename).read_bytes() == pathlib.Path("do.pbs").read_bytes()
pathlib.Path("sbatch-arguments.json").write_text(json.dumps(args))
print("17001;fixture")
''')
    sbatch.chmod(0o755)
    squeue = bindir / "squeue"
    squeue.write_text("#!/bin/sh\nexit 0\n")
    squeue.chmod(0o755)

    def execute(**request):
        completed = subprocess.run(
            ["bash", "-c", shlex.split(request["remote_command"])[2]],
            capture_output=True, text=True,
            env={**os.environ, "PATH": str(bindir) + os.pathsep + os.environ["PATH"]},
        )
        return {
            "status": "completed" if completed.returncode == 0 else "failed",
            "exit_code": completed.returncode, "stdout": completed.stdout, "stderr": completed.stderr,
        }

    monkeypatch.setattr(shared, "run_remote_process", execute)
    monkeypatch.setattr(module, "run_remote_process", execute)
    monkeypatch.delenv("CHEM_COMPUTE_VASP_JOBSUB_PROFILES", raising=False)
    return jobsub, module, arguments, workdir, command


def test_native_catalog_and_future_software_need_no_schema_updates(cluster):
    jobsub, _, _, workdir, command = cluster
    catalog = jobsub.remote_jobsub({"target": "test-cluster", "action": "list", "command": str(command)})
    assert catalog["status"] == "ok"
    assert catalog["catalog"][1] == {"software": "future-code", "version": "2030.2", "variants": ["experimental"]}
    preview = jobsub.remote_jobsub({
        "target": "test-cluster", "action": "preview", "job_name": "future-task",
        "jobsub": {"command": str(command), "software": "future-code", "version": "2030.2", "variant": "experimental", "task": 4},
    })
    assert preview["status"] == "preview", preview
    assert preview["script_filename"] == "jobsub_future-code_2030.2_experimental.slurm"
    assert preview["generation_argv"][1:3] == ["--task", "4"]
    assert not list(workdir.glob("jobsub*"))
    batch = jobsub.remote_jobsub({
        "target": "test-cluster", "action": "preview", "job_name": "batch-task", "command": str(command),
        "batch_answers": ["3", "new-software", "new-version"],
    })
    assert batch["script_filename"] == "jobsub_future-code_2030.2.slurm"
    help_result = jobsub.remote_jobsub({"target": "test-cluster", "action": "help", "command": str(command)})
    assert "--batch" in help_result["text"]


def test_menu_batch_can_fill_only_unspecified_native_options(cluster):
    from _mcp_router_helpers import load_chem_mcp_server

    _, _, _, _, command = cluster
    server = load_chem_mcp_server()
    response = server.chem_compute_call_tool({
        "server": "remote-cluster", "tool": "remote_jobsub",
        "arguments": {
            "target": "test-cluster", "action": "preview",
            "jobsub": {"command": str(command), "software": "cp2k", "task": 3},
            "batch_answers": ["4", ""],
        },
    })
    preview = response["result"]
    assert preview["status"] == "preview", response
    assert preview["profile"]["version"] == "2026.1"
    assert preview["generation_argv"][1:6] == ["--batch", "--task", "3", "-s", "cp2k"]


def test_daily_vasp_uses_target_profile_and_submits_native_file(cluster, monkeypatch):
    _, daily, arguments, workdir, command = cluster
    profile = {"command": str(command), "software": "vasp-cpu", "version": "6.3.2-baolu", "variant": "std"}
    monkeypatch.setenv("CHEM_COMPUTE_VASP_JOBSUB_PROFILES", json.dumps({arguments["target"]: profile}))
    preview = daily.daily_vasp_submit(arguments)
    assert preview["status"] == "planned", preview
    assert "# native environment" in preview["slurm_script"]
    assert "module load" not in preview["slurm_script"]
    assert not list(workdir.glob("jobsub*"))
    replay = daily.daily_vasp_submit({**arguments, "resources": preview["resources"]})
    assert replay["resource_plan_sha256"] == preview["resource_plan_sha256"]
    result = daily.daily_vasp_submit({**arguments, "dry_run": False})
    assert result["status"] == "submitted", result
    assert result["job_id"] == "17001"
    generated = workdir / result["jobsub"]["script_filename"]
    assert generated.read_text() == preview["slurm_script"]
    assert result["jobsub"]["generated_files"]["do.pbs"]["sha256"] == preview["script_sha256"]
    argv = json.loads((workdir / "sbatch-arguments.json").read_text())
    assert "--ntasks=2" in argv
    assert "--time=00:05:00" in argv
    assert argv[-1] == generated.name
    duplicate = daily.daily_vasp_submit({**arguments, "dry_run": False})
    assert duplicate["submission_uncertain"] is True


def test_generic_generate_then_submit_preserves_threaded_template_and_input_argument(cluster, monkeypatch):
    jobsub, _, _, workdir, command = cluster
    auth = importlib.import_module("servers.authorization")
    scopes, records = [], []

    def authorize(*args, **values):
        scopes.append(values)
        return {"status": "authorized", "lease_path": "/fixture/lease.yaml", "lease_id": "fixture", "resource_limits": {}}

    monkeypatch.setattr(auth, "validate_project_lease_scope", authorize)
    monkeypatch.setattr(auth, "record_project_execution", lambda values: records.append(values) or {"status": "ok"})
    input_path = workdir / "calculation.inp"
    input_path.write_text("CP2K input\n")
    args = {
        "target": "test-cluster", "workdir": str(workdir), "remote_root": str(workdir.parent),
        "jobsub": {"command": str(command), "software": "cp2k", "version": "2026.1"},
        "input_hashes": {input_path.name: hashlib.sha256(input_path.read_bytes()).hexdigest()},
        "script_arguments": [input_path.name], "job_name": "cp2k-task",
    }
    generated = jobsub.remote_jobsub({**args, "action": "generate"})
    assert generated["status"] == "generated", generated
    assert not (workdir / "sbatch-arguments.json").exists()
    assert scopes[-1]["resources"]["ntasks"] == 16
    assert generated["jobsub"]["resources"]["cpus_per_task"] == 2
    result = jobsub.remote_jobsub({**args, "action": "submit"})
    assert result["job_id"] == "17001", result
    argv = json.loads((workdir / "sbatch-arguments.json").read_text())
    assert argv[-2:] == ["jobsub_cp2k_2026.1.slurm", input_path.name]
    assert "--cpus-per-task=1" not in argv
    assert len((workdir / "jobsub.log").read_text().splitlines()) == 1
    assert [record["event"] for record in records] == ["started", "completed", "started", "completed"]


def test_cpu_only_submit_receipt_preserves_final_resources(cluster, monkeypatch):
    jobsub, _, args, workdir, command = cluster
    auth = importlib.import_module("servers.authorization")
    project_root = workdir.parent / "local-project"
    evidence_root = workdir.parent / "evidence"
    project_root.mkdir()
    evidence_root.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_PROJECT_ROOT", str(project_root))
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence_root))
    monkeypatch.delenv("CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT", raising=False)
    lease = auth.authorization_create_project_lease({
        "project_root": str(project_root),
        "evidence_root": str(evidence_root),
        "target": args["target"],
        "remote_root": str(workdir.parent),
        "engines": ["vasp"],
        "allowed_operations": ["submit"],
        "resource_budget": "max_nodes=1 max_ntasks=64 gpus<=0",
        "walltime_budget": "24:00:00",
        "ttl_seconds": 600,
    })
    input_path = workdir / "INCAR"
    input_path.write_text("ENCUT = 400\n")
    resources = {
        "nodes": 1,
        "ntasks": 64,
        "gpus": 0,
        "partition": "Samsung256",
        "walltime": "24:00:00",
    }
    result = jobsub.remote_jobsub({
        "action": "submit",
        "target": args["target"],
        "workdir": str(workdir),
        "remote_root": str(workdir.parent),
        "jobsub": {
            "command": str(command),
            "software": "vasp-cpu",
            "version": "6.3.2-baolu",
            "variant": "std",
        },
        "resources": resources,
        "project_lease_path": lease["lease_path"],
        "input_hashes": {input_path.name: hashlib.sha256(input_path.read_bytes()).hexdigest()},
    })

    assert result["status"] == "submitted", result
    receipt_resources = result["execution_record"]["record"]["resources"]
    assert {key: receipt_resources[key] for key in resources} == resources
    assert receipt_resources["gpus"] == 0


@pytest.mark.parametrize("condition", ["accepted", "distant", "hash_drift", "task_context_conflict"])
def test_vasp_jobsub_enforces_restored_project_science_on_exact_remote_bytes(cluster, monkeypatch, condition):
    from _mcp_test_helpers import write_adsorption_vasp_input_set

    jobsub, daily, args, workdir, command = cluster
    auth = importlib.import_module("servers.authorization")
    tasks = importlib.import_module("project_tasks")
    write_adsorption_vasp_input_set(workdir)
    source_hash = hashlib.sha256((workdir / "POSCAR").read_bytes()).hexdigest()
    policy = {
        "version": "test-project-v1", "adsorbate_indices": [2], "slab_indices": [0, 1],
        "anchor_indices": [2], "allowed_anchor_elements": ["H"],
        "contact": {"max_distance_angstrom": 2 if condition == "distant" else 3},
    }

    def hydrate(values):
        assert values["remote_workdir"] == str(workdir)
        assert values["target"] == args["target"]
        if condition == "task_context_conflict":
            raise ValueError("task_context_conflict:remote_workdir")
        return {**values, "adsorption_scientific_policy": policy}, {}

    monkeypatch.setattr(tasks, "hydrate_task", hydrate)
    monkeypatch.setattr(daily.vasp, "vasp_validate_input_set", lambda _: {
        "status": "ok", "snapshot_workdir": str(workdir),
        "remote": {"files": [{"name": "POSCAR", "sha256": source_hash}]},
    })
    monkeypatch.setattr(auth, "validate_project_lease_scope", lambda *a, **k: {
        "status": "authorized", "lease_path": "/fixture/lease", "lease_id": "fixture",
    })
    monkeypatch.setattr(auth, "record_project_execution", lambda _: {"status": "ok"})
    result = jobsub.remote_jobsub({
        "action": "submit", "target": args["target"], "task_id": "science-task", "project_root": str(workdir.parent),
        "workdir": str(workdir), "remote_root": str(workdir.parent),
        "input_hashes": {"POSCAR": "0" * 64 if condition == "hash_drift" else source_hash},
        "jobsub": {"command": str(command), "software": "vasp-cpu", "version": "6.3.2-baolu", "variant": "std"},
    })
    if condition == "accepted":
        assert result["status"] == "submitted", result
        assert result["adsorption_scientific_review"]["status"] == "PASS"
        assert result["adsorption_scientific_review"]["poscar_sha256"] == source_hash
    else:
        assert result["status"] == "blocked", result
        assert not (workdir / "sbatch-arguments.json").exists()
        expected = {
            "distant": "adsorption_policy_anchor_contact_missing",
            "hash_drift": "adsorption_policy_final_poscar_hash_mismatch",
            "task_context_conflict": "task_context_conflict:remote_workdir",
        }[condition]
        assert expected in result["blockers"]


@pytest.mark.parametrize("damage", ["changed_script", "symlink", "changed_input"])
def test_jobsub_submission_preserves_conflicting_files(cluster, damage):
    _, daily, args, workdir, command = cluster
    args = {**args, "jobsub": {"command": str(command), "version": "6.3.2-baolu", "variant": "std"}, "dry_run": False}
    path = workdir / "do.pbs"
    if damage == "changed_script":
        path.write_text("existing user script\n")
    elif damage == "symlink":
        path.symlink_to(workdir / "INCAR")
    else:
        (workdir / "POTCAR").write_text("changed input\n")
    result = daily.daily_vasp_submit(args)
    assert not result["submission_performed"], result
    assert not (workdir / "sbatch-arguments.json").exists()
    if damage == "changed_script":
        assert path.read_text() == "existing user script\n"


def test_gpu_template_resources_and_native_generation_force(cluster, monkeypatch):
    jobsub, _, args, workdir, command = cluster
    script = "#!/bin/bash\n#SBATCH -N 2\n#SBATCH --cpus-per-task=4\n#SBATCH --gres=gpu:a100:2\n#SBATCH -p gpu\n#SBATCH -t 04:00:00\n\ntrue\n"
    assert jobsub.jobsub_script_resources(script) == {
        "nodes": 2, "ntasks": 2, "cpus_per_task": 4, "gpus": 4,
        "partition": "gpu", "walltime": "04:00:00",
    }
    auth = importlib.import_module("servers.authorization")
    monkeypatch.setattr(auth, "validate_project_lease_scope", lambda *a, **k: {
        "status": "authorized", "lease_path": "/fixture/lease", "lease_id": "fixture",
    })
    monkeypatch.setattr(auth, "record_project_execution", lambda _: {"status": "ok"})
    (workdir / "do.pbs").write_text("old generated script\n")
    result = jobsub.remote_jobsub({
        "action": "generate", "target": args["target"], "force": True,
        "workdir": str(workdir), "remote_root": str(workdir.parent),
        "jobsub": {"command": str(command), "software": "future-code", "version": "2030.2"},
    })
    assert result["status"] == "generated", result
    assert "# native environment" in (workdir / "do.pbs").read_text()
    assert "--force" in json.loads((workdir / "jobsub.log").read_text())


@pytest.mark.parametrize("resources,gpus,option", [
    ({"nodes": 1}, 2, "--nodes=1"),
    ({"gpus": 2}, 2, "--gres=gpu:a100:1"),
    ({"gpus": 0}, 0, "--gres=none"),
])
def test_resource_overrides_account_for_per_node_gpu_directives(cluster, resources, gpus, option):
    jobsub, _, _, _, _ = cluster
    script = "#!/bin/bash -l\n#SBATCH -N 2\n#SBATCH --ntasks-per-node=4\n#SBATCH --gres=gpu:a100:2\n\ntrue\n"
    plan = jobsub.plan_jobsub_submission(
        {"software": "future-code", "version": "2030.2", "variant": "experimental"},
        target="test-cluster", family="", job_name="gpu-task", resources=resources,
        excluded_nodes=[], timeout_seconds=10,
        executor=lambda **_: {"status": "completed", "stdout": script},
    )
    assert plan["resources"]["gpus"] == gpus
    assert option in plan["sbatch_options"]
    assert plan["slurm_script"] == script


@pytest.mark.parametrize("failure", ["active_workdir", "transport_exception"])
def test_generic_submission_records_failure_and_preserves_active_workdir(cluster, monkeypatch, failure):
    jobsub, _, args, workdir, command = cluster
    auth = importlib.import_module("servers.authorization")
    shared = importlib.import_module("chem_mcp_shared")
    records = []
    monkeypatch.setattr(auth, "validate_project_lease_scope", lambda *a, **k: {
        "status": "authorized", "lease_path": "/fixture/lease", "lease_id": "fixture",
    })
    monkeypatch.setattr(auth, "record_project_execution", lambda values: records.append(values) or {"status": "ok"})
    if failure == "active_workdir":
        (command.parent / "squeue").write_text("#!/bin/sh\nprintf '%s\\n' " + shlex.quote("user-job|" + str(workdir)) + "\n")
    else:
        execute = shared.run_remote_process

        def failing_transport(**request):
            if request["tool_id"] == "sbatch":
                raise TimeoutError("connection lost")
            return execute(**request)

        monkeypatch.setattr(shared, "run_remote_process", failing_transport)
    arguments = {
        "action": "submit", "target": args["target"],
        "workdir": str(workdir), "remote_root": str(workdir.parent),
        "input_hashes": {"POSCAR": hashlib.sha256((workdir / "POSCAR").read_bytes()).hexdigest()},
        "jobsub": {"command": str(command), "software": "future-code", "version": "2030.2"},
    }
    if failure == "transport_exception":
        with pytest.raises(TimeoutError):
            jobsub.remote_jobsub(arguments)
    else:
        result = jobsub.remote_jobsub(arguments)
        assert result["status"] == "blocked", result
        assert result["blockers"] == ["existing_active_job_same_workdir"]
        assert not (workdir / ".chem-compute-daily-submit.lock").exists()
    assert not (workdir / "do.pbs").exists()
    assert not (workdir / "sbatch-arguments.json").exists()
    assert [record["event"] for record in records] == ["started", "failed"]


def test_jobsub_is_discoverable_through_router(cluster):
    from _mcp_router_helpers import load_chem_mcp_server

    _, _, _, _, command = cluster
    server = load_chem_mcp_server()
    tool = server.build_tools("remote-cluster")["remote_jobsub"]
    software_schema = tool.input_schema["properties"]["jobsub"]["properties"]["software"]
    assert "enum" not in software_schema
    assert "remote_jobsub" in server.MCP_DISCOVERY_STAGE_TOOLS["submit"]
    response = server.chem_compute_call_tool({
        "server": "remote-cluster", "tool": "remote_jobsub",
        "arguments": {"target": "test-cluster", "action": "list", "command": str(command)},
    })
    assert response["result"]["status"] == "ok", response
