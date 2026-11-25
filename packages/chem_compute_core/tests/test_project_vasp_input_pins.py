"""Saved next-stage potential pins survive all public argument composition."""

from __future__ import annotations

from copy import deepcopy

import pytest

pytest_plugins = ["test_daily_project_flow"]


@pytest.fixture
def pinned_task(project, monkeypatch):
    server, args, _ = project
    from project_tasks import save_task_event

    args = {
        **args,
        "expected_remote_hashes": {"POTCAR": "a" * 64},
        "remote_input_sources": {"POTCAR": "/scratch/project/parent/POTCAR"},
    }
    save_task_event(args, action="prepare", result={"status": "stage_inputs_prepared"})
    calls = []

    def prepare(arguments, **kwargs):
        calls.append(deepcopy(arguments))
        return {"status": "planned"}, {}, None

    def submit(arguments, **kwargs):
        calls.append(deepcopy(arguments))
        return {"status": "planned"}

    monkeypatch.setattr(server, "_project_facade_vasp_prepare", prepare)
    monkeypatch.setattr(server, "_project_facade_daily_submit", submit)
    return server, args, calls


@pytest.mark.parametrize(
    "action,nested", [("prepare", "preflight_arguments"), ("submit", "submit_arguments")]
)
@pytest.mark.parametrize("field", ["expected_remote_hashes", "remote_input_sources"])
@pytest.mark.parametrize("replacement", [None, {}, {"POTCAR": "substituted"}])
def test_public_nested_payload_cannot_replace_restored_input_pins(
    pinned_task, action, nested, field, replacement
):
    server, args, calls = pinned_task
    result = getattr(server, "chem_compute_project_" + action)(
        {
            "project_root": args["project_root"],
            "task_id": args["task_id"],
            "execute": False,
            nested: {field: replacement},
        }
    )
    assert result["status"] == "planned", result
    assert len(calls) == 1
    for name in ("expected_remote_hashes", "remote_input_sources"):
        assert calls[0][name] == args[name]
        assert calls[0][nested][name] == args[name]


@pytest.mark.parametrize("replacement", [None, {}, {"POTCAR": "/scratch/project/other/POTCAR"}])
def test_public_pinned_task_cannot_switch_remote_potential_to_other_or_local_source(
    pinned_task, replacement
):
    server, args, calls = pinned_task
    result = server.chem_compute_project_prepare(
        {
            "project_root": args["project_root"],
            "task_id": args["task_id"],
            "execute": False,
            "remote_input_sources": replacement,
            "local_bundle_dir": "substituted-local-inputs",
        }
    )
    assert result["status"] == "blocked", result
    assert "task_context_conflict:remote_input_sources" in result["blockers"]
    assert calls == []


def test_unpinned_legacy_task_can_still_choose_local_inputs(project):
    _, args, _ = project
    from project_tasks import hydrate_task, save_task_event

    save_task_event(
        {**args, "remote_input_sources": {"POTCAR": "/scratch/project/parent/POTCAR"}},
        action="prepare",
        result={"status": "prepared"},
    )
    hydrated, _ = hydrate_task(
        {
            "project_root": args["project_root"],
            "task_id": args["task_id"],
            "remote_input_sources": {},
        }
    )
    assert hydrated["remote_input_sources"] == {}
