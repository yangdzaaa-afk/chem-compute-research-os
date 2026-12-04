from __future__ import annotations

import shlex
import subprocess
import sys
from pathlib import Path

import pytest
from _mcp_router_helpers import load_mcp_module

pytest_plugins = ["test_daily_project_flow", "test_vasp_daily"]


def tool(name, executor, facade=None):
    from project_host import project_task_tools

    return next(
        t.handler
        for t in project_task_tools(executor, facade=facade)
        if t.name == "chem_compute_project_" + name
    )


def calculation_bundle(arguments, name="Cu111_static_01"):
    path = Path(arguments["project_root"]) / "03_计算" / name
    path.mkdir(parents=True, exist_ok=True)
    return path


def test_busy_nodes_queue_and_launcher_is_explicit(daily, monkeypatch):
    module, args, _, _ = daily
    monkeypatch.setattr(
        module.vasp,
        "collect_vasp_scheduler_snapshot",
        lambda *a: (
            [
                {"node": "n1", "cpus": 52, "state": "allocated", "eligible_partitions": ["short"]},
                {"node": "n2", "cpus": 52, "state": "mixed", "eligible_partitions": ["short"]},
            ],
            [],
            {"node_status": {"status": "completed"}, "queue": {"status": "completed"}},
        ),
    )
    result = module.daily_vasp_submit({**args, "launcher": "mpirun", "authorized_nodes": ["n1"]})
    assert result["can_submit"], result
    assert "mpirun -np 2 vasp_std" in result["slurm_script"]
    assert "#SBATCH --exclude=n2" in result["slurm_script"]
    assert "#SBATCH --nodelist" not in result["slurm_script"]


@pytest.mark.parametrize(
    "changes,blocker",
    [
        ({"launcher": "srun; rm"}, "launcher_must_be_srun_or_mpirun"),
        ({"scheduler_dependency": "afterok:1\ncommand"}, "scheduler_dependency_invalid"),
        ({"array": "0-3%2"}, "array_requires_independent_task_workdirs_use_project_batch"),
    ],
)
def test_scheduler_options_cannot_be_silently_ignored(daily, changes, blocker):
    module, args, _, _ = daily
    assert blocker in module.daily_vasp_submit({**args, **changes})["blockers"]


def queue_dependency(tmp_path, rows, cap=2, requested=1):
    from chem_compute_core.slurm_queue import project_queue_guard

    guard = project_queue_guard(str(tmp_path), cap, requested)
    # Execute the exact cluster-compatible Python program embedded in the guard.
    command = shlex.split(guard[-1].split(" | ", 1)[1].removesuffix(")"))
    result = subprocess.run(
        [sys.executable, *command[1:]], input=rows, text=True, capture_output=True
    )
    return result


def test_project_queue_limits_total_nodes_and_includes_legacy_jobs(tmp_path):
    rows = "\n".join(f"{i}|{tmp_path}/legacy-{i}|1" for i in range(1, 5)) + "\n"
    result = queue_dependency(tmp_path, rows)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "afterany:1:2:3"
    assert queue_dependency(tmp_path, rows, requested=2).stdout.strip() == "afterany:1:2:3:4"
    assert queue_dependency(tmp_path, f"1|{tmp_path}-other/task|99\n").stdout.strip() == ""


def test_project_queue_rejects_incomplete_own_queue_evidence(tmp_path):
    assert queue_dependency(tmp_path, f"1_[1-3]|{tmp_path}/task|1\n").returncode != 0
    assert queue_dependency(tmp_path, f"1|{tmp_path}/task|unknown\n").returncode != 0


def test_project_queue_counts_jobs_running_at_project_root(tmp_path):
    result = queue_dependency(tmp_path, f"1|{tmp_path}|1\n", cap=1)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "afterany:1"


@pytest.mark.parametrize(
    "owner,path,accepted",
    [
        ("me", "/scratch/project/calculations/Cu111_static_01", True),
        ("other", "/scratch/project/calculations/Cu111_static_01", False),
        ("me", "/scratch/project/other", False),
    ],
)
def test_existing_ssh_job_adoption_checks_owner_and_exact_path(project, owner, path, accepted):
    _, args, _ = project

    def executor(**kwargs):
        return {
            "status": "completed",
            "stdout": (
                f"OWNER=me\nWORKDIR={args['remote_workdir']}\n"
                f"SCHEDULER_WORKDIR={args['remote_workdir']}\n"
                f"123|{owner}|{path}|RUNNING\n"
            ),
        }

    result = tool("adopt", executor)({**args, "job_id": "123", "execute": True})
    assert (result["status"] == "adopted") is accepted
    if accepted:
        from project_tasks import latest_task

        assert latest_task(args)["job_ids"] == ["123"]
        assert not result["history_is_authorization"]


def test_existing_ssh_job_adoption_preserves_independent_scheduler_workdir(project):
    _, args, _ = project
    scheduler_workdir = args["remote_root"] + "/control"

    def executor(**kwargs):
        assert scheduler_workdir in kwargs["remote_command"]
        return {
            "status": "completed",
            "stdout": (
                f"OWNER=me\nWORKDIR={args['remote_workdir']}\n"
                f"SCHEDULER_WORKDIR={scheduler_workdir}\n"
                f"123|me|{scheduler_workdir}|RUNNING\n"
            ),
        }

    values = {**args, "job_id": "123", "scheduler_workdir": scheduler_workdir, "execute": True}
    result = tool("adopt", executor)(values)

    assert result["status"] == "adopted", result
    assert result["job_identity"]["remote_workdir"] == args["remote_workdir"]
    assert result["job_identity"]["scheduler_workdir"] == scheduler_workdir
    from project_tasks import latest_task

    assert latest_task(values)["context"]["scheduler_workdir"] == scheduler_workdir


@pytest.mark.parametrize("mismatched", [None, "POTCAR", "POSCAR"])
def test_existing_job_adoption_binds_complete_remote_input_identity(project, mismatched):
    _, args, _ = project
    from project_tasks import latest_task

    hashes = {name: f"{index:064x}" for index, name in enumerate(("INCAR", "POSCAR", "KPOINTS", "POTCAR"), 1)}

    def executor(**kwargs):
        assert 'file="$path"/\'POTCAR\'' in shlex.split(kwargs["remote_command"])[2]
        observed = {**hashes, **({mismatched: "f" * 64} if mismatched else {})}
        return {"status": "completed", "stdout": (
            f"OWNER=me\nWORKDIR={args['remote_workdir']}\nSCHEDULER_WORKDIR={args['remote_workdir']}\n"
            f"SOURCE=sacct\n123|me|{args['remote_workdir']}|COMPLETED|0:0\n"
            + "".join(f"INPUT|{name}|{digest}\n" for name, digest in observed.items())
        )}

    result = tool("adopt", executor)({**args, "job_id": "123", "execute": True, "input_hashes": hashes})
    if mismatched:
        assert result["status"] == "blocked"
        assert result["input_identity_mismatches"] == [{"field": mismatched, "expected_sha256": hashes[mismatched], "observed_sha256": "f" * 64}]
        assert latest_task(args) is None
    else:
        assert result["status"] == "adopted", result
        identity = latest_task(args)["input_identity"]
        assert {name: details["sha256"] for name, details in identity.items()} == hashes
        assert identity["POTCAR"]["content_redacted"] is True
        assert result["scheduler_terminal_confirmed"] is True


def test_adoption_hashes_never_skip_owner_or_workdir_check(project):
    _, args, _ = project
    hashes = {name: "a" * 64 for name in ("INCAR", "POSCAR", "KPOINTS", "POTCAR")}

    def executor(**kwargs):
        return {"status": "completed", "stdout": (
            f"OWNER=me\nWORKDIR={args['remote_workdir']}\nSCHEDULER_WORKDIR={args['remote_workdir']}\n"
            f"SOURCE=sacct\n123|other|{args['remote_workdir']}|COMPLETED|0:0\n"
            + "".join(f"INPUT|{name}|{digest}\n" for name, digest in hashes.items())
        )}

    result = tool("adopt", executor)({**args, "job_id": "123", "execute": True, "input_hashes": hashes})
    assert result["blockers"] == ["job_owner_or_workdir_not_verified"]


def test_historical_job_continues_through_adopt_reconcile_and_cancel(project, monkeypatch):
    server, args, _ = project
    from project_tasks import latest_task
    from servers.authorization import authorization_create_project_lease

    workdir = args["remote_workdir"]
    identity = {"project_root": args["project_root"], "task_id": args["task_id"]}
    requested = {
        **identity,
        **{key: args[key] for key in ("engine", "target", "remote_root", "remote_workdir")},
        "job_id": "123",
        "execute": True,
    }
    wrong_owner_accounting = f"ACCOUNT|123|COMPLETED|0:0|other|{workdir}|"
    terminal_accounting = f"ACCOUNT|123|CANCELLED|0:15|me|{workdir}|"
    accounting_rows = iter([wrong_owner_accounting, terminal_accounting])

    def executor(**call):
        command = call["remote_command"]
        if call["tool_id"] == "scancel":
            assert '%i|%u|%Z' in command
            assert "HISTORICAL_JOB_OWNER_MISMATCH" in command
            return {"status": "completed", "stdout": ""}
        assert call["side_effect_level"] == "P3_remote_probe"
        if "OWNER=" in command:
            return {
                "status": "completed",
                "stdout": f"OWNER=me\nWORKDIR={workdir}\nSCHEDULER_WORKDIR={workdir}\nSOURCE=squeue\n123|me|{workdir}|RUNNING\n",
            }
        assert "HISTORICAL_JOB_OWNER_MISMATCH" in command
        return {
            "status": "completed",
            "stdout": f"WORKDIR={workdir}\n999|{workdir}\n{next(accounting_rows)}\n",
        }

    monkeypatch.setattr(load_mcp_module("mcp_router_catalog"), "run_remote_process", executor)
    tools = server.build_tools("compute")

    def invoke(action, values):
        reply = server.invoke_mcp_tool(
            "compute", f"chem_compute_project_{action}", tools, values, execution_mode="assist"
        )
        assert reply["call_status"] == "ok", reply
        return reply["payload"]

    missing = invoke("cancel", requested)
    assert missing["blockers"] == ["task_record_missing"]
    next_action = missing["next_action"]
    assert next_action["tool"] == "chem_compute_project_adopt"
    assert missing["resume_tool"] == "chem_compute_project_cancel"
    adopted = invoke("adopt", next_action["arguments"])
    assert adopted["status"] == "adopted"
    assert adopted["job_identity"]["owner"] == "me"
    assert adopted["job_identity"]["scheduler_workdir"] == workdir
    assert adopted["job_identity"]["source"] == "squeue"
    assert adopted["history_is_authorization"] is False
    assert invoke("cancel", {**identity, "execute": True})["status"] in {"blocked", "missing"}

    reconciled = invoke("reconcile", {**identity, "execute": True})
    assert reconciled["job_ids"] == ["123"]
    assert reconciled["matching_active_job_ids"] == []
    assert not reconciled["scheduler_terminal_confirmed"]
    assert latest_task(identity)["job_ids"] == ["123"]

    lease = authorization_create_project_lease(
        {
            **args,
            "engines": ["vasp"],
            "allowed_operations": ["cancel"],
            "resource_budget": "nodes<=1; ntasks<=2",
            "walltime_budget": "00:02:00",
            "ttl_seconds": 600,
        }
    )
    assert lease["status"] == "ok"
    cancelled = invoke("cancel", {**identity, "execute": True, "project_lease_path": lease["lease_path"]})
    assert cancelled["status"] == "cancel_requested"
    assert cancelled["scheduler_terminal_confirmed"] is False
    terminal = invoke("reconcile", {**identity, "execute": True})
    assert terminal["scheduler_terminal_confirmed"] is True
    assert terminal["accounting"]["123"] == {"state": "CANCELLED", "exit_code": "0:15"}
    assert latest_task(identity)["historical_job"]["history_is_authorization"] is False


def test_remote_only_potcar_staging_is_scoped_and_hash_verified(project, monkeypatch, tmp_path):
    _, args, _ = project
    import project_vasp

    root = tmp_path / "remote"
    root.mkdir()
    potential = root / "calculations" / "potential_01" / "POTCAR"
    potential.parent.mkdir(parents=True)
    potential.write_text("test fixture; no licensed potential\n")
    local = calculation_bundle(args)
    for name in ("POSCAR", "INCAR", "KPOINTS"):
        (local / name).write_text(name + "\n")
    values = {
        **args,
        "remote_root": str(root),
        "remote_workdir": str(root / "calculations" / "fresh_01"),
        "local_bundle_dir": str(local),
        "remote_input_sources": {"POTCAR": str(potential)},
        "execute": True,
    }

    def mutation(arguments, executor, command, **kwargs):
        p = subprocess.run(["bash", "-c", command], text=True, capture_output=True)
        return {
            "status": "completed" if p.returncode == 0 else "failed",
            "stdout": p.stdout,
            "stderr": p.stderr,
        }

    # macOS lacks GNU readlink -m; stage itself is validated against GNU backend in live smoke.
    preview = project_vasp.stage_remote_inputs({**values, "execute": False}, None)
    assert (
        "POTCAR" in preview["remote_command"]
        and "sha256sum --status -c" in preview["remote_command"]
    )
    monkeypatch.setattr(project_vasp, "mutation", mutation)
    with pytest.raises(ValueError, match="outside_project"):
        project_vasp.stage_remote_inputs(
            {**values, "remote_input_sources": {"POTCAR": "/other/POTCAR"}}, None
        )


def test_remote_potcar_generation_stages_only_nonlicensed_inputs(project, monkeypatch, tmp_path):
    import hashlib

    import project_vasp

    _, args, _ = project
    local = calculation_bundle(args)
    payloads = {
        name: (name + " fixture\n").encode()
        for name in ("INCAR", "POSCAR", "KPOINTS", "candidate-source.json")
    }
    for name, data in payloads.items():
        (local / name).write_bytes(data)

    remote_workdir = "/scratch/project/calculations/potcar-deferred_01"
    observed = {}

    def mutation(arguments, executor, command, **kwargs):
        observed.update(arguments=arguments, command=command, **kwargs)
        return {
            "status": "completed",
            "stdout": "".join(
                f"{hashlib.sha256(data).hexdigest()}  {name}\n"
                f"__CHEM_INPUT_SIZE__ {len(data)} {name}\n" for name, data in payloads.items()
            ),
        }

    monkeypatch.setattr(project_vasp, "mutation", mutation)
    result = project_vasp.stage_remote_inputs(
        {
            **args,
            "remote_root": "/scratch/project",
            "remote_workdir": remote_workdir,
            "local_bundle_dir": str(local),
            "candidate_source_path": str(local / "candidate-source.json"),
            "generate_remote_potcar": True,
            "execute": True,
        },
        None,
    )

    assert result["status"] == "prepared"
    assert result["readback_verified"] is True
    assert set(result["input_identity"]) == {
        "INCAR",
        "POSCAR",
        "KPOINTS",
    }
    assert "POTCAR" not in observed["command"]
    assert observed["paths"] == ["/scratch/project", remote_workdir]
    assert not (local / "POTCAR").exists()


def test_public_batch_requires_independent_task_directories(project):
    _, args, _ = project
    result = tool("batch", None, facade={})({**args, "tasks": [args, args]})
    assert result["status"] == "blocked"


def test_batch_isolates_one_failed_prepare_and_continues_other_tasks(project):
    _, args, _ = project
    submitted = []

    def prepare(values):
        return {"status": "blocked" if values["task_id"] == "one" else "prepared"}

    def submit(values):
        submitted.append(values["task_id"])
        return {"status": "submitted", "job_id": "123"}

    result = tool("batch", None, facade={"prepare": prepare, "submit": submit})({
        **args, "tasks": [
            {"task_id": "one", "remote_workdir": args["remote_root"] + "/one"},
            {"task_id": "two", "remote_workdir": args["remote_root"] + "/two"},
        ],
    })
    assert result["status"] == "partial", result
    assert submitted == ["two"]
    assert [row["task_id"] for row in result["tasks"]] == ["one", "two"]


def test_batch_retry_uses_existing_submit_identity_check_before_reusing_job(project, monkeypatch):
    import project_vasp

    _, args, _ = project
    monkeypatch.setattr(project_vasp, "hydrate_task", lambda values: (values, {"job_ids": ["123"]}))
    seen = []

    def submit(values):
        seen.append(values)
        return {"status": "blocked", "blockers": ["input_identity_changed:INCAR"]}

    result = tool("batch", None, facade={
        "prepare": lambda _: pytest.fail("confirmed job must not be prepared again"),
        "submit": submit,
    })({
        **args, "tasks": [{
            "task_id": "existing", "remote_workdir": args["remote_root"] + "/existing",
            "expected_input_identity": {"INCAR": {"sha256": "b" * 64}},
        }],
    })
    assert result["status"] == "partial"
    assert result["tasks"][0]["submission"]["blockers"] == ["input_identity_changed:INCAR"]
    assert seen[0]["expected_input_identity"]["INCAR"]["sha256"] == "b" * 64


def test_batch_uncertain_submission_never_reports_completion(project):
    _, args, _ = project
    result = tool("batch", None, facade={
        "prepare": lambda _: {"status": "prepared"},
        "submit": lambda _: {"status": "uncertain", "submission_attempted": True},
    })({
        **args, "tasks": [{"task_id": "uncertain", "remote_workdir": args["remote_root"] + "/uncertain"}],
    })
    assert result["status"] == "partial"
    assert result["tasks"][0]["submission"]["status"] == "uncertain"


@pytest.mark.parametrize("potential_metadata", [{}, {"potential_family": "PBE", "potential_mapping": {"Sn": "Sn_d"}}])
def test_public_prepare_accepts_cluster_only_potcar_and_runs_preflight(project, monkeypatch, potential_metadata):
    import project_vasp
    from servers import vasp_daily

    server, args, _ = project
    seen = []
    preflight_seen = []
    identity = {"POTCAR": {"sha256": "a" * 64, "bytes": 230210}}
    monkeypatch.setattr(
        project_vasp,
        "stage_remote_inputs",
        lambda values, executor: (
            seen.append(values) or {"status": "prepared", "readback_verified": True, "input_identity": identity}
        ),
    )
    monkeypatch.setattr(
        vasp_daily,
        "daily_vasp_submit",
        lambda values, plan_only=False: {"status": "planned"} if plan_only else (
            preflight_seen.append(values) or {"status": "planned", "can_submit": True, "blockers": []}
        ),
    )
    result = server.invoke_mcp_tool(
        "compute",
        "chem_compute_project_prepare",
        server.build_tools("compute"),
        {
            **args,
            "remote_input_sources": {"POTCAR": "/scratch/project/reference/POTCAR"},
            "preflight_arguments": potential_metadata,
            "launcher": "mpirun",
            "execute": True,
        },
        execution_mode="assist",
    )
    assert result["call_status"] == "ok", result
    assert seen[0]["launcher"] == "mpirun"
    assert not result["payload"].get("blockers"), result
    assert result["payload"]["input_identity"] == identity
    for key, value in potential_metadata.items():
        assert preflight_seen[0][key] == value


@pytest.mark.parametrize("frozen_inputs", [False, True])
def test_public_prepare_generates_missing_potcar_remotely_and_records_identity(
    project, monkeypatch, frozen_inputs
):
    import hashlib
    import json

    import project_vasp
    from servers import vasp_daily

    server, args, evidence = project
    from servers import authorization

    lease = authorization.authorization_create_project_lease(
        {
            "project_root": args["project_root"],
            "evidence_root": str(evidence),
            "target": args["target"],
            "remote_root": args["remote_root"],
            "engines": ["vasp"],
            "allowed_operations": ["prepare"],
            "resource_budget": "nodes<=1; ntasks<=2",
            "walltime_budget": "00:02:00",
            "expected_artifacts": ["POTCAR"],
            "ttl_seconds": 600,
        }
    )
    assert lease["status"] == "ok", lease
    args["project_lease_path"] = lease["lease_path"]
    local_bundle = calculation_bundle(args)
    frozen_bytes = {
        "INCAR": b"# Frozen teacher input\r\nENCUT = 450\r\n",
        "POSCAR": b"Cu\n1\n3 0 0\n0 3 0\n0 0 12\nCu\n1\nDirect\n0 0 0\n",
        "KPOINTS": b"# Frozen mesh\n0\nGamma\n3 3 1\n0 0 0\n",
    } if frozen_inputs else {}
    for name, data in frozen_bytes.items():
        (local_bundle / name).write_bytes(data)
    calls = []
    staged_hashes = {
        name: f"{index:064x}" for index, name in enumerate(("INCAR", "POSCAR", "KPOINTS"), 1)
    }
    potcar_hash = "a" * 64

    monkeypatch.setattr(
        server,
        "issue_project_operation_ticket",
        lambda *_args, **_kwargs: pytest.fail(
            "project preparation must reuse its lease without deriving a POTCAR ticket"
        ),
    )

    def stage(values, executor):
        calls.append(("stage", values))
        assert values["generate_remote_potcar"] is True
        assert "POTCAR" not in values.get("remote_input_sources", {})
        return {
            "status": "prepared",
            "readback_verified": True,
            "execution": {"status": "completed"},
            "input_identity": {name: {"sha256": digest} for name, digest in staged_hashes.items()},
        }

    def delegate(*, server: str, tool: str, arguments: dict[str, object]):
        calls.append(("delegate", tool, arguments))
        if tool == "vasp_input_bundle_compile":
            assert arguments["defer_potcar"] is True
            assert arguments["write"] is True
            assert "project_root" not in arguments
            return {"call_status": "ok", "result": {"status": "partial"}}
        if tool == "generate_potcar_default":
            assert arguments["write"] is True
            assert "authorization_ticket_path" not in arguments
            assert arguments["project_lease_path"] == lease["lease_path"]
            assert arguments["project_operation"] == "prepare"
            return {
                "call_status": "ok",
                "result": {
                    "status": "written",
                    "execution_performed": True,
                    "files_written": True,
                    "output": {
                        "sha256": "sha256:" + potcar_hash,
                        "byte_size": 1234,
                        "content_redacted": True,
                    },
                    "verification": {
                        "status": "ok",
                        "potcar_sha256": "sha256:" + potcar_hash,
                    },
                },
            }
        raise AssertionError(f"unexpected delegated VASP tool: {tool}")

    def preflight(values, *, plan_only=False):
        if plan_only:
            return {"status": "planned"}
        calls.append(("preflight", values))
        assert values["workdir"] == args["remote_workdir"]
        return {"status": "planned", "can_submit": True, "blockers": []}

    monkeypatch.setattr(project_vasp, "stage_remote_inputs", stage)
    monkeypatch.setattr("mcp_project_preparation.lifecycle_delegate_tool", delegate)
    monkeypatch.setattr(vasp_daily, "daily_vasp_submit", preflight)

    result = server.invoke_mcp_tool(
        "compute",
        "chem_compute_project_prepare",
        server.build_tools("compute"),
        {
            **args,
            "local_bundle_dir": str(local_bundle),
            **({"input_bundle_arguments": {"task_family": "static"}} if not frozen_inputs else {}),
            "project_lease_path": lease["lease_path"],
            "execute": True,
        },
        execution_mode="assist",
    )

    assert result["call_status"] == "ok", result
    payload = result["payload"]
    assert payload["status"] == "planned"
    assert payload["prepare_stages"]["readback_verified"] is True
    assert payload["prepare_stages"]["submission_preflight"]["can_submit"] is True
    assert set(payload["input_identity"]) == {"INCAR", "POSCAR", "KPOINTS", "POTCAR"}
    assert payload["input_identity"]["POTCAR"] == {
        "sha256": potcar_hash,
        "bytes": 1234,
        "source": "remote_vaspkit_default",
        "content_redacted": True,
    }
    assert payload["source_mode"] == "real.remote"
    assert payload["execution_performed"] is True
    assert payload["files_written"] is True
    assert all((local_bundle / name).read_bytes() == data for name, data in frozen_bytes.items())
    if frozen_inputs:
        assert not any(call[:2] == ("delegate", "vasp_input_bundle_compile") for call in calls)
    assert payload["side_effects_executed"] is True
    assert payload["mutating_side_effects_executed"] is True
    stage_envelope = server.mcp_success_call_result(payload).structuredContent["stage_response"]
    expected_input_hash = hashlib.sha256(
        json.dumps(
            {
                name: details["sha256"].lower()
                for name, details in sorted(payload["input_identity"].items())
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()
    assert payload["input_hash"] == expected_input_hash
    assert stage_envelope["source_mode"] == "real.remote"
    assert stage_envelope["execution_requested"] is True
    assert stage_envelope["execution_performed"] is True
    assert stage_envelope["files_written"] is True
    assert stage_envelope["input_hash"] == expected_input_hash
    assert stage_envelope["scientific_qualification_passed"] is False
    assert stage_envelope["claim_release_allowed"] is False
    assert [entry[0] for entry in calls if entry[0] in {"stage", "preflight"}] == [
        "stage",
        "preflight",
    ]
    assert [entry[1] for entry in calls if entry[0] == "delegate"] == [
        *([] if frozen_inputs else ["vasp_input_bundle_compile"]),
        "generate_potcar_default",
    ]
    assert not any(entry[0] == "ticket" for entry in calls)
    assert not (local_bundle / "POTCAR").exists()


def test_public_prepare_stops_after_remote_potcar_generation_failure(project, monkeypatch):
    import project_vasp
    from servers import vasp_daily

    server, args, evidence = project
    from servers import authorization

    lease = authorization.authorization_create_project_lease(
        {
            "project_root": args["project_root"],
            "evidence_root": str(evidence),
            "target": args["target"],
            "remote_root": args["remote_root"],
            "engines": ["vasp"],
            "allowed_operations": ["prepare"],
            "resource_budget": "nodes<=1; ntasks<=2",
            "walltime_budget": "00:02:00",
            "expected_artifacts": ["POTCAR"],
            "ttl_seconds": 600,
        }
    )
    assert lease["status"] == "ok", lease
    calls = []
    monkeypatch.setattr(
        server,
        "issue_project_operation_ticket",
        lambda *_args, **_kwargs: pytest.fail(
            "project preparation must reuse its lease without deriving a POTCAR ticket"
        ),
    )
    monkeypatch.setattr(
        project_vasp,
        "stage_remote_inputs",
        lambda *_args, **_kwargs: {
            "status": "prepared",
            "readback_verified": True,
            "input_identity": {
                name: {"sha256": f"{index:064x}"}
                for index, name in enumerate(("INCAR", "POSCAR", "KPOINTS"), 1)
            },
        },
    )

    def delegate(*, server: str, tool: str, arguments: dict[str, object]):
        calls.append(tool)
        if tool == "vasp_input_bundle_compile":
            return {"call_status": "ok", "result": {"status": "partial"}}
        if tool == "generate_potcar_default":
            assert arguments["project_lease_path"] == lease["lease_path"]
            assert arguments["project_operation"] == "prepare"
            return {
                "call_status": "ok",
                "result": {
                    "status": "blocked",
                    "blockers": ["remote_vaspkit_command_failed"],
                    "output": {"content_redacted": True},
                },
            }
        raise AssertionError(f"unexpected delegated VASP tool: {tool}")

    monkeypatch.setattr("mcp_project_preparation.lifecycle_delegate_tool", delegate)
    monkeypatch.setattr(
        vasp_daily, "daily_vasp_submit",
        lambda values, plan_only=False: {"status": "planned"} if plan_only else calls.append("preflight"),
    )
    result = server.invoke_mcp_tool(
        "compute",
        "chem_compute_project_prepare",
        server.build_tools("compute"),
        {
            **args,
            "local_bundle_dir": str(calculation_bundle(args)),
            "input_bundle_arguments": {"task_family": "static"},
            "project_lease_path": lease["lease_path"],
            "execute": True,
        },
        execution_mode="assist",
    )

    assert result["call_status"] == "ok", result
    assert result["payload"]["status"] == "blocked"
    assert result["payload"]["blockers"] == ["remote_vaspkit_command_failed"]
    assert calls == ["vasp_input_bundle_compile", "generate_potcar_default"]
    assert "POTCAR" not in str(result["payload"]["prepare_stages"].get("input_identity", {}))


def test_public_prepare_preview_cannot_write_local_inputs_or_remote_potcar(project, monkeypatch):
    import project_vasp
    from servers import vasp_daily

    server, args, _ = project
    monkeypatch.setattr(
        vasp_daily.vasp, "collect_vasp_scheduler_snapshot",
        lambda *a: (
            [{"node": "node-a", "cpus": 32, "eligible_partitions": [args["resources"]["partition"]]}],
            [],
            {},
        ),
    )
    local_bundle = calculation_bundle(args)
    calls = []
    monkeypatch.setattr("mcp_vasp_staging._project_facade_remote_lease_block", lambda *a, **k: None)
    monkeypatch.setattr(
        server,
        "issue_project_operation_ticket",
        lambda *_args, **_kwargs: pytest.fail("preview must not issue a remote mutation ticket"),
    )

    def delegate(*, server: str, tool: str, arguments: dict[str, object]):
        calls.append((tool, arguments))
        if tool == "vasp_input_bundle_compile":
            return {"call_status": "ok", "result": {"status": "preview"}}
        if tool == "generate_potcar_default":
            assert arguments["write"] is False
            return {"call_status": "ok", "result": {"status": "preview"}}
        raise AssertionError(f"unexpected delegated VASP tool: {tool}")

    monkeypatch.setattr("mcp_project_preparation.lifecycle_delegate_tool", delegate)
    monkeypatch.setattr(
        project_vasp,
        "stage_remote_inputs",
        lambda *_args, **_kwargs: pytest.fail("preview must not stage remote inputs"),
    )
    result = server.invoke_mcp_tool(
        "compute",
        "chem_compute_project_prepare",
        server.build_tools("compute"),
        {
            **args,
            "local_bundle_dir": str(local_bundle),
            "input_bundle_arguments": {"task_family": "static", "write": True},
            "execute": False,
        },
        execution_mode="assist",
    )

    assert result["call_status"] == "ok", result
    assert result["payload"]["status"] == "planned"
    assert calls[0][1]["write"] is False
    assert [name for name, _ in calls] == [
        "vasp_input_bundle_compile",
        "generate_potcar_default",
    ]
    assert not any(local_bundle.iterdir())


def test_public_prepare_rejects_conflicting_local_and_remote_poscar_sources(project, monkeypatch):
    server, args, _ = project
    local_bundle = calculation_bundle(args)
    (local_bundle / "POSCAR").write_text("local structure fixture\n", encoding="utf-8")
    monkeypatch.setattr(
        server,
        "lifecycle_delegate_tool",
        lambda **_kwargs: pytest.fail("conflicting POSCAR sources must block before delegation"),
    )
    result = server.chem_compute_project_prepare(
        {
            **args,
            "local_bundle_dir": str(local_bundle),
            "remote_input_sources": {"POSCAR": args["remote_workdir"] + "/POSCAR"},
            "execute": True,
        }
    )

    assert result["status"] == "blocked"
    assert result["blockers"] == ["vasp_poscar_source_conflict"]


def test_public_tools_are_discoverable_in_assist_mode(project):
    server, _, _ = project
    names = set(server.build_tools("compute"))
    assert {
        "chem_compute_project_adopt",
        "chem_compute_project_advance",
        "chem_compute_project_free_energy",
        "chem_compute_project_batch",
    } <= names
    result = server.invoke_mcp_tool(
        "compute",
        "chem_compute_project_route",
        server.build_tools("compute"),
        {},
        execution_mode="assist",
    )
    assert result["call_status"] == "ok", result
    assert result["payload"]["steps"] == ["chem_compute_project_submit(execute=true)"]
    assert "no mandatory status" in result["payload"]["after_submit"]


STATIC_PARAMETER_REASONS = {
    "IBRION": "在已优化结构上只计算静态电子能量。",
    "NSW": "保留已通过受力检查的坐标以避免再移动原子。",
    "ISTART": "本阶段没有校验过的波函数文件。波函数从头初始化。",
    "ICHARG": "本阶段没有传入电荷密度文件。电荷密度从原子电荷叠加起算。",
}


def scientific_source(args, *, workdir=None):
    from project_tasks import save_task_event

    path = Path(workdir) if workdir is not None else Path(args["project_root"]) / args["task_id"]
    path.mkdir(parents=True)
    geometry = "H\n1\n10 0 0\n0 10 0\n0 0 10\nH\n1\nSelective dynamics\nCartesian\n0 0 0 T T T\n"
    for name in ("POSCAR", "CONTCAR"):
        (path / name).write_text(geometry)
    (path / "OUTCAR").write_text(
        "Iteration 1( 1)\nEDIFF is reached\nTOTAL-FORCE\n---\n0 0 0 .04 0 0\n\nreached required accuracy\nGeneral timing and accounting informations\n"
    )
    (path / "INCAR").write_text("NSW=800\nIBRION=2\nISTART=0\nICHARG=2\n")
    for name in ("KPOINTS", "POTCAR"):
        (path / name).write_text("fixture\n")
    args = {
        **args,
        "workdir": str(path),
        "scientific_spec": {
            "method_profile": "test",
            "method_version": "1",
            "force_threshold_ev_per_ang": 0.05,
        },
    }
    save_task_event(args, action="submit_intent", result={"status": "submitted", "job_id": "123"})
    return args, path


def test_advance_prepares_and_submits_only_after_independent_science_gate(project):
    _, args, _ = project
    args, path = scientific_source(args)
    calls = []
    facade = {
        "prepare": lambda values: calls.append(("prepare", values)) or {"status": "prepared"},
        "submit": lambda values: (
            calls.append(("submit", values)) or {"status": "submitted", "submit_executed": True}
        ),
    }
    values = {
        **args,
        "new_task_id": "static-next",
        "new_remote_workdir": "/scratch/project/calculations/static_next_01",
        "execute": True,
        "submit_next": True,
        "stage_incar_overrides": {"IBRION": -1, "NSW": 0, "ISTART": 0, "ICHARG": 2},
        "parameter_reasons": STATIC_PARAMETER_REASONS,
    }
    result = tool("advance", None, facade)(values)
    assert result["submission_performed"], result
    assert [action for action, _ in calls] == ["prepare", "submit"]
    assert calls[-1][1]["scheduler_dependency"] == "afterok:123"
    assert calls[-1][1]["scientific_spec"] == args["scientific_spec"]
    assert Path(result["next_task"]["workdir"]).relative_to(args["project_root"]).parts[0] == "03_计算"
    assert (Path(result["next_task"]["workdir"]) / "POSCAR").read_text() == (
        path / "CONTCAR"
    ).read_text()


def test_advance_failed_science_creates_no_next_task(project):
    _, args, _ = project
    args, path = scientific_source(args)
    (path / "OUTCAR").write_text("incomplete calculation\n")
    result = tool("advance", None)(
        {
            **args,
            "new_task_id": "blocked-next",
            "new_remote_workdir": "/scratch/project/calculations/blocked_next_01",
            "execute": True,
        }
    )
    assert result["status"] == "blocked"
    assert not (Path(args["project_root"]) / "03_计算" / "daily_1_静态计算_01").exists()


def test_reusing_accepted_terminal_source_does_not_depend_on_retired_slurm_id(project):
    from project_tasks import save_task_event

    _, args, _ = project
    args, _ = scientific_source(args)
    save_task_event(
        args,
        action="reconcile",
        result={"status": "observed", "scheduler_terminal_confirmed": True},
    )
    result = tool("advance", None)(
        {
            **args,
            "new_task_id": "historical-static",
            "new_remote_workdir": "/scratch/project/calculations/historical_static_01",
            "stage_incar_overrides": {"IBRION": -1, "NSW": 0, "ISTART": 0, "ICHARG": 2},
        }
    )
    assert result["status"] == "planned", result
    assert "scheduler_dependency" not in result["next_task"]


def test_geometry_recovery_uses_contcar_and_preserves_source(project, monkeypatch):
    import json

    import project_vasp
    from project_tasks import save_task_event

    _, args, _ = project
    args, path = scientific_source(args)
    save_task_event(args, action="reconcile", result={
        "status": "observed", "scheduler_terminal_confirmed": True,
    })
    observed_scripts = []

    def executor(**kwargs):
        command = kwargs["remote_command"]
        observed_scripts.append(command)
        assert args["remote_workdir"] + "/CONTCAR" not in command
        assert "base64" not in command
        assert "recover_on_cluster" in command
        assert (path / "CONTCAR").read_text() not in command
        return {"status": "completed", "stdout": json.dumps({
            "status": "prepared", "readback_verified": True,
            "potcar": {"action": "reused_parent"},
        })}

    monkeypatch.setattr(
        project_vasp, "mutation",
        lambda arguments, call, script, **kwargs: call(remote_command=script),
    )
    request = {
        **args, "recovery_mode": "final_geometry", "new_task_id": "restart",
        "new_remote_workdir": "/scratch/project/calculations/restart_01",
    }
    preview = tool("recover", executor)(request)
    assert preview["status"] == "planned", preview
    assert preview["source_contcar"] == args["remote_workdir"] + "/CONTCAR"
    assert not observed_scripts
    result = tool("recover", executor)({**request, "execute": True})
    assert result["status"] == "prepared", result
    assert result["potcar"]["action"] == "reused_parent"
    assert not list((Path(args["project_root"]) / "03_计算").glob("*restart*"))
    assert len(observed_scripts) == 1


@pytest.mark.skipif(sys.platform == "win32", reason="Remote command requires Bash")
@pytest.mark.parametrize("shape", ["valid", "missing", "invalid"])
def test_project_remote_vaspkit_dos_verifies_derived_tables(project, tmp_path, monkeypatch, shape):
    import hashlib
    import os

    server, args, _ = project
    remote_root = tmp_path / "cluster"
    source = remote_root / "job"
    source.mkdir(parents=True)
    (source / "INCAR").write_text("ISPIN = 1\n")
    raw = source / "DOSCAR"
    with raw.open("wb") as file:
        file.truncate(40 * 1024 * 1024)
    binary = tmp_path / "vaspkit"
    standard_table = "# Energy DOS\n-1 0\n0 1\n"
    tdos = "not a table\n" if shape == "invalid" else standard_table
    binary.write_text(
        "#!/bin/sh\n"
        "test \"$*\" = '-task 111' && test -s DOSCAR || exit 9\n"
        "printf '%s\\n' 'VASPKIT Version 1.3.0'\n"
        + f"printf %s {shlex.quote(tdos)} > TDOS.dat\n"
        + ("" if shape == "missing" else f"printf %s {shlex.quote(standard_table)} > ITDOS.dat\n")
    )
    binary.chmod(0o700)
    remote_calls = []
    transferred_outputs = []

    def fake_ssh(**kwargs):
        remote_calls.append(kwargs)
        assert kwargs["expected_outputs"] == []
        command = shlex.split(kwargs["remote_command"])
        if command[:2] == ["bash", "-lc"]:
            code = command[2]
            shell_arguments = command[3:]
        else:
            code = command[-1]
            shell_arguments = []
        result = subprocess.run(
            ["bash", "-c", code, *shell_arguments],
            env={**os.environ, "PATH": os.pathsep.join([str(tmp_path), os.environ["PATH"]])},
            capture_output=True, text=True, check=True,
        )
        return {
            "status": "completed", "stdout": result.stdout, "exit_code": result.returncode,
            "execution_location": "remote_target",
        }

    def resolve_source(_target, path, **_kwargs):
        return {"status": "completed", "path": path}

    def transfer_output(values):
        transferred_outputs.append(values["remote_path"])
        source_path = Path(values["remote_path"])
        local_path = Path(values["local_path"])
        local_path.parent.mkdir(parents=True, exist_ok=True)
        local_path.write_bytes(source_path.read_bytes())
        return {
            "status": "completed",
            "artifacts": [{"size": local_path.stat().st_size}],
        }

    def checksum_output(values):
        digest = hashlib.sha256(Path(values["path"]).read_bytes()).hexdigest()
        return {"status": "completed", "stdout": f"{digest}  {values['path']}\n"}

    monkeypatch.setattr("mcp_vaspkit_tools.run_remote_process", fake_ssh)
    monkeypatch.setattr("mcp_project_results.resolve_remote_transfer_source", resolve_source)
    monkeypatch.setattr("mcp_project_results.remote_transfer_get", transfer_output)
    monkeypatch.setattr("mcp_project_results.remote_checksum", checksum_output)
    monkeypatch.setattr("mcp_vaspkit_analysis._project_facade_remote_lease_block", lambda *a, **k: None)
    result = server.invoke_mcp_tool(
        "compute", "chem_compute_project_analyze", server.build_tools("compute"),
        {
            "project_root": args["project_root"], "task_id": args["task_id"],
            "engine": "vasp", "backend": "remote", "target": args["target"],
            "remote_root": str(remote_root), "remote_workdir": str(source),
            "parser": "vaspkit", "analysis_kind": "dos", "execute": True,
        },
        execution_mode="assist",
    )["payload"]
    assert sum(call["tool_id"] == "vaspkit" for call in remote_calls) == 1
    assert len(transferred_outputs) == (2 if shape == "valid" else 0), result.get("blockers")
    assert raw.stat().st_size == 40 * 1024 * 1024
    assert not (Path(args["project_root"]) / args["task_id"]).exists()
    if shape == "valid":
        assert result["status"] == "ok", result["blockers"]
        analysis = result["analysis_result"]
        assert analysis["execution_location"] == "remote_target"
        tdos = analysis["artifacts"]["TDOS.dat"]
        assert tdos["sha256"] == hashlib.sha256(standard_table.encode()).hexdigest()
        assert tdos["summary"]["rows"] == 2
        assert sorted(p.name for p in Path(tdos["path"]).parent.iterdir()) == ["ITDOS.dat", "TDOS.dat"]
    else:
        assert result["status"] == "blocked", result
        assert result["blockers"] == [
            "remote_vaspkit_output_missing:ITDOS.dat" if shape == "missing"
            else "vaspkit_table_unparseable:TDOS.dat"
        ]
        assert not list(source.glob("vaspkit-*"))


def test_electronic_recovery_requires_reasons_for_inherited_incar_tags(project, monkeypatch):
    import base64
    import json

    import project_vasp
    from servers import vasp

    _, args, _ = project
    args, source = scientific_source(args)
    monkeypatch.setattr(
        vasp,
        "vasp_validate_input_set",
        lambda _: {
            "status": "ok",
            "snapshot_workdir": str(source),
            "remote": {"files": [{"name": "POTCAR", "sha256": "a" * 64}]},
        },
    )
    staged = []
    monkeypatch.setattr(
        project_vasp,
        "stage_remote_inputs",
        lambda values, executor: staged.append(values) or {"status": "staged"},
    )

    def executor(**kwargs):
        if kwargs["tool_id"] == "read_contcar":
            stdout = base64.b64encode((source / "CONTCAR").read_bytes()).decode()
        else:
            assert kwargs["tool_id"] == "checkpoint_integrity"
            stdout = json.dumps(
                {
                    "CHGCAR": {
                        "sha256": "b" * 64,
                        "cell": [10, 0, 0, 0, 10, 0, 0, 0, 10],
                        "atom_counts": [1],
                        "symbols": ["H"],
                        "density_grids": 1,
                    }
                }
            )
        return {"status": "completed", "stdout": stdout}

    record = {"task_id": args["task_id"], "scheduler_terminal_confirmed": True}
    request = {
        **args,
        "recovery_mode": "electronic",
        "electronic_restart_mode": "charge",
        "new_task_id": "restart-checked-charge",
        "new_remote_workdir": "/scratch/project/calculations/restart_checked_charge_01",
        "execute": True,
    }
    from project_layout import recovery_paths

    destination = Path(recovery_paths(args, request)["workdir"])
    missing = project_vasp.recover_remote_geometry(request, args, record, executor)
    assert missing["blockers"] == ["missing_incar_parameter_reasons"]
    assert missing["missing_incar_parameter_reasons"] == ["IBRION", "NSW"]
    assert not destination.exists()
    assert staged == []

    result = project_vasp.recover_remote_geometry(
        request
        | {
            "parameter_reasons": {
                "IBRION": "保留父任务的结构优化算法以继续该氢原子弛豫。",
                "NSW": "延用父任务的上限以允许继续优化已核验的结构。",
            }
        },
        args,
        record,
        executor,
    )
    assert result["status"] == "staged", result
    incar = (destination / "INCAR").read_text(encoding="utf-8")
    assert "ICHARG = 1  # 从已校验的 CHGCAR 读取初始电荷密度。" in incar
    assert "NSW = 800  # 延用父任务的上限" in incar


def test_final_geometry_recovery_executes_remote_script_and_records_receipt(project, monkeypatch):
    import json

    import project_tasks
    import project_vasp

    _, source, _ = project
    new_task_id = "daily-1-geometry-v1"
    new_remote_workdir = f"{source['remote_root']}/calculations/{new_task_id}_01"
    request = {
        **source,
        "recovery_mode": "final_geometry",
        "new_task_id": new_task_id,
        "new_remote_workdir": new_remote_workdir,
        "execute": True,
    }
    record = {"task_id": source["task_id"], "scheduler_terminal_confirmed": True}
    receipt = {
        "status": "prepared",
        "task_id": new_task_id,
        "remote_workdir": new_remote_workdir,
        "execution_location": "remote_target",
        "readback_verified": True,
        "source_contcar_sha256": "a" * 64,
        "potcar": {"action": "reused_parent", "sha256": "b" * 64, "content_redacted": True},
    }
    execution_calls = []

    def fake_executor(**kwargs):
        execution_calls.append(kwargs)
        return {
            "status": "completed",
            "stdout": json.dumps(receipt),
            "exit_code": 0,
            "execution_location": "remote_target",
        }

    def fake_mutation(arguments, executor, script, *, paths, action):
        assert paths == [source["remote_workdir"], new_remote_workdir]
        assert action == "daily_vasp_prepare"
        return executor(
            target=arguments["target"],
            remote_command="bash -lc " + project_vasp.quote_linux(script),
            timeout_seconds=120,
            tool_id=action,
            side_effect_level="P4_remote_write",
            expected_outputs=[],
        )

    monkeypatch.setattr(project_vasp, "mutation", fake_mutation)
    monkeypatch.setattr(project_tasks, "save_task_event", lambda *_args, **_kwargs: "chem-task://test/recovered")

    result = project_vasp.recover_remote_geometry(request, source, record, fake_executor)

    assert result["status"] == "prepared", result
    assert result["execution_location"] == "remote_target"
    assert result["readback_verified"] is True
    assert result["potcar"]["action"] == "reused_parent"
    assert result["task_record_ref"] == "chem-task://test/recovered"
    assert len(execution_calls) == 1
    assert execution_calls[0]["tool_id"] == "daily_vasp_prepare"
    remote_script = shlex.split(execution_calls[0]["remote_command"])[-1]
    assert "def recover_on_cluster(config)" in remote_script
    assert "CONTCAR" in remote_script
    assert not list((Path(source["project_root"]) / "03_计算").glob("*geometry*"))


def test_project_concurrency_limit_comes_from_lease_not_call(project):
    from servers.authorization import (
        authorization_create_project_lease,
        issue_project_operation_ticket,
        validate_authorization_ticket_scope,
    )

    _, args, _ = project
    lease = authorization_create_project_lease(
        {
            **args,
            "resource_budget": "nodes<=2; ntasks<=104",
            "walltime_budget": "01:00:00",
            "max_concurrent_nodes": 1,
            "ttl_seconds": 600,
        }
    )
    derived = issue_project_operation_ticket(
        {**args, "project_lease_path": lease["lease_path"], "max_concurrent_nodes": 99},
        action="submit_canonical_vasp_task",
        engine="vasp",
        operation="submit",
        target=args["target"],
        remote_paths=[args["remote_workdir"]],
    )
    from servers.authorization import project_authorization_scope

    with project_authorization_scope(args["project_root"]):
        checked = validate_authorization_ticket_scope(
            ticket_path=derived["ticket_path"],
            command_candidates=["submit_canonical_vasp_task"],
            target=args["target"],
            remote_paths=[args["remote_workdir"]],
            resources=args["resources"],
        )
    assert checked["status"] == "authorized", checked
    assert checked["resource_limits"]["max_concurrent_nodes"] == 1
