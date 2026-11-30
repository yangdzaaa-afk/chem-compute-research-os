from __future__ import annotations

from copy import deepcopy
from pathlib import Path

import pytest
from _mcp_router_helpers import load_mcp_module
from test_project_task_continuation import seed

pytest_plugins = ["test_daily_project_flow"]


def test_confirmed_submission_is_reused_without_dispatch_or_new_event(project, monkeypatch):
    server, args, _ = project
    from project_tasks import latest_task

    args = seed(args)
    previous = latest_task(args)
    monkeypatch.setattr(
        load_mcp_module('mcp_project_submission'), "_project_facade_daily_submit", lambda *a, **k: pytest.fail("duplicate dispatch")
    )
    result = server.chem_compute_project_submit({**args, "execute": True})
    assert result["status"] == "already_running", result
    assert result["job_id"] == "123"
    assert result["execution_performed"] is False
    assert result["task_card"]["next_action"] == "monitor"
    assert latest_task(args)["event_id"] == previous["event_id"]


@pytest.mark.parametrize("change", [
    "resources", "parameters", "local_input", "job_ids", "inline_input", "local_bundle",
])
def test_changed_submission_identity_does_not_reuse_job(project, monkeypatch, change):
    server, args, _ = project
    args = seed(args)
    monkeypatch.setattr(
        load_mcp_module('mcp_project_submission'), "_project_facade_daily_submit", lambda *a, **k: pytest.fail("duplicate dispatch")
    )
    if change == "local_input":
        (Path(args["workdir"]) / "POSCAR").write_text("changed geometry")
    elif change == "job_ids":
        args[change] = ["999"]
    elif change == "inline_input":
        args["input_bundle_arguments"] = {"poscar_content": "new geometry"}
    elif change == "local_bundle":
        args["local_bundle_dir"] = str(Path(args["project_root"]) / "different-inputs")
    else:
        args[change] = {"ntasks": 8} if change == "resources" else {"ENCUT": 600}
    result = server.chem_compute_project_submit({**args, "execute": True})
    assert result["status"] == "blocked", result
    assert result["next_action"] == "reconcile"
    assert result["retry_permitted"] is False


def test_uncertain_submission_stays_uncertain_without_dispatch(project, monkeypatch):
    server, args, _ = project
    args = seed(args, job=False)
    monkeypatch.setattr(
        load_mcp_module('mcp_project_submission'), "_project_facade_daily_submit", lambda *a, **k: pytest.fail("uncertain dispatch")
    )
    result = server.chem_compute_project_submit({**args, "execute": True})
    assert result["status"] == "uncertain", result
    assert result["next_action"] == "reconcile"
    assert result["retry_permitted"] is False
    assert result.get("job_id") is None


@pytest.mark.parametrize("terminal_status", ["completed", "failed", "cancelled", "timeout"])
def test_known_terminal_job_is_reused_with_observed_status(project, monkeypatch, terminal_status):
    server, args, _ = project
    from project_tasks import latest_task, save_task_event

    args = seed(args)
    save_task_event(args, action="status", result={
        "status": terminal_status,
        "scheduler_terminal_confirmed": True,
    })
    previous = latest_task(args)
    monkeypatch.setattr(
        load_mcp_module('mcp_project_submission'), "_project_facade_daily_submit", lambda *a, **k: pytest.fail("terminal dispatch")
    )
    result = server.chem_compute_project_submit({**args, "execute": True})
    assert result["status"] == terminal_status, result
    assert result["job_id"] == "123"
    assert result["submission_reused"] is True
    assert result["execution_performed"] is False
    assert not result["blockers"]
    assert latest_task(args)["event_id"] == previous["event_id"]


def test_corrected_inputs_keep_goal_and_become_submit_ready(project):
    _, args, _ = project
    from project_tasks import latest_task, save_task_event, task_recovery_card

    args["task_intent"] = {"goal": "优化后提交", "stop_after": "submitted"}
    save_task_event(args, action="prepare", result={
        "status": "ok", "input_identity": {"POSCAR": {"sha256": "a" * 64}}
    })
    save_task_event({**args, "input_revision_reason": "清理速度段"}, action="prepare", result={
        "status": "ok", "input_identity": {"POSCAR": {"sha256": "b" * 64}}
    })
    record = latest_task(args)
    card = task_recovery_card(record)
    assert card["goal"] == "优化后提交"
    assert card["submission_state"] == "submit_ready"
    assert card["next_action"] == "submit"
    assert card["input_revision"] == 2


@pytest.mark.parametrize("status", ["submitted", "uncertain"])
def test_inline_preparation_identity_is_saved_with_submit(project, status):
    _, args, _ = project
    from project_host import project_task_call
    from project_tasks import latest_task

    plan = {
        "input_snapshot_hash": "a" * 64,
        "resource_plan_sha256": "b" * 64,
        "script_sha256": "c" * 64,
        "lease_id": "inline-lease",
        "lease_scope_sha256": "d" * 64,
        "authorized_nodes": ["cn-test"],
    }
    model_identity = {"sha256": "e" * 64}

    @project_task_call
    def fake_project_submit(values):
        return {
            "status": status,
            **({"job_id": "123"} if status == "submitted" else {"blockers": ["response_lost"]}),
            "preparation_plan": plan,
            "prepare_stages": {"readback_verified": True},
            "model_identity": model_identity,
            "input_identity": {"POSCAR": {"sha256": "f" * 64}},
        }

    fake_project_submit({**args, "execute": True})
    record = latest_task(args)
    assert record["preparation_plan"] == plan
    assert record["model_identity"] == model_identity
    assert record["context"]["authorized_nodes"] == ["cn-test"]
    assert record["input_revision"] >= 1


@pytest.mark.parametrize("changed_source", [False, True])
def test_repeated_input_reference_checks_source_bytes(project, monkeypatch, changed_source):
    server, args, _ = project
    from project_tasks import latest_task, save_task_event

    args = seed(args)
    source = Path(args["project_root"]) / "selected.POSCAR"
    source.write_text("original geometry")
    args["input_bundle_arguments"] = {"poscar_path": str(source)}
    save_task_event(args, action="submit", result={"status": "submitted", "job_id": "123"})
    previous = latest_task(args)
    assert "submission_prepare_request_sha256" in previous
    if changed_source:
        source.write_text("changed geometry")
    monkeypatch.setattr(
        load_mcp_module('mcp_project_submission'), "_project_facade_prepare", lambda *a, **k: pytest.fail("duplicate prepare")
    )
    result = server.chem_compute_project_submit({**args, "execute": True})
    assert result["status"] == ("blocked" if changed_source else "already_running"), result
    assert latest_task(args)["event_id"] == previous["event_id"]


def test_reuse_compares_effective_nested_resources(project, monkeypatch):
    server, args, _ = project
    import project_background
    from project_host import project_task_call
    from project_tasks import latest_task

    args = {**seed(args), "resources": {"ntasks": 1}, "submit_arguments": {"resources": {"ntasks": 8}}}
    from project_tasks import save_task_event

    save_task_event(args, action="submit", result={"status": "submitted", "job_id": "123"})
    monkeypatch.setattr(project_background, "register_submission_monitor", lambda *a: {
        "status": "skipped", "reason": "test",
    })

    @project_task_call
    def fake_project_submit(values):
        return {"status": "submitted", "job_id": "123", "submit_executed": True}

    # Exercise monitor-event persistence without reusing the seeded job.
    fresh = {**args, "task_id": "nested-resources"}
    fake_project_submit({**fresh, "execute": True})
    assert latest_task(fresh)["context"]["resources"] == {"ntasks": 8}
    assert latest_task(args)["context"]["resources"] == {"ntasks": 8}
    monkeypatch.setattr(
        load_mcp_module('mcp_project_submission'), "_project_facade_daily_submit", lambda *a, **k: pytest.fail("duplicate dispatch")
    )
    assert server.chem_compute_project_submit({**args, "execute": True})["status"] == "already_running"
    changed = {key: value for key, value in args.items() if key != "submit_arguments"}
    result = server.chem_compute_project_submit({**changed, "execute": True})
    assert result["status"] == "blocked", result
    assert result["next_action"] == "reconcile"


def test_prepared_inline_submit_block_preserves_new_plan_context(project):
    _, args, _ = project
    from project_tasks import latest_task, save_task_event

    save_task_event({**args, "resources": {"ntasks": 1}}, action="prepare", result={
        "status": "planned", "preparation_plan": {"resource_plan_sha256": "a" * 64},
    })
    plan = {"resource_plan_sha256": "b" * 64}
    save_task_event({**args, "resources": {"ntasks": 2}}, action="submit", result={
        "status": "blocked", "blockers": ["existing_active_job_same_logical_task_id"],
        "prepare_stages": {"readback_verified": True}, "preparation_plan": plan,
        "input_identity": {"POSCAR": {"sha256": "c" * 64}},
    })
    record = latest_task(args)
    assert record["context"]["resources"] == {"ntasks": 2}
    assert record["preparation_plan"] == plan
    assert record["input_identity"]["POSCAR"]["sha256"] == "c" * 64


def test_submission_request_merge_matches_facade_nested_overrides(project):
    _server, args, _ = project
    from project_tasks import _submission_request_arguments

    request = {
        **args,
        "resources": {"ntasks": 1, "partition": "old", "walltime": "00:01:00"},
        "parameters": {"ENCUT": 400, "ISPIN": 2},
        "submit_arguments": {
            "resources": {"ntasks": 8},
            "parameters": {"ENCUT": 600},
            "target": "ignored-nested-target",
        },
    }
    composed, error = load_mcp_module('mcp_project_context')._project_facade_compose_arguments(
        deepcopy(request), project_root=Path(args["project_root"]), task_id=args["task_id"],
        workdir=Path(args["project_root"]) / args["task_id"], backend="remote",
        nested_key="submit_arguments",
    )
    assert error is None
    effective = _submission_request_arguments(request)
    for key in ("resources", "parameters", "target"):
        assert effective[key] == composed[key]
    assert request["submit_arguments"]["resources"] == {"ntasks": 8}


def test_task_reference_rechecks_generated_gaussian_bundle(project, monkeypatch):
    import hashlib

    server, args, _ = project
    from project_tasks import save_task_event

    args = {**args, "engine": "gaussian", "input_file": "generated.gjf"}
    bundle = Path(args["project_root"]) / "generated-inputs"
    bundle.mkdir()
    path = bundle / args["input_file"]
    path.write_text("prepared molecular input\n")
    save_task_event(args, action="submit", result={
        "status": "submitted", "job_id": "123", "input_file": args["input_file"],
        "input_identity": {path.name: {"sha256": hashlib.sha256(path.read_bytes()).hexdigest()}},
        "prepare_stages": {"readback_verified": True, "local_bundle_dir": str(bundle)},
    })
    monkeypatch.setattr(
        load_mcp_module('mcp_project_submission'), "_project_facade_daily_submit", lambda *a, **k: pytest.fail("duplicate dispatch")
    )
    key = {"project_root": args["project_root"], "task_id": args["task_id"], "execute": True}
    assert server.chem_compute_project_submit(key)["status"] == "already_running"
    path.write_text("changed molecular input\n")
    assert server.chem_compute_project_submit(key)["status"] == "blocked"
