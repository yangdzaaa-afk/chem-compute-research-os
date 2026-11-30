"""Campaign summaries isolate malformed rows and preserve input failures."""

import copy
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools" / "mcp"))
from servers import vasp


def _healthy_row(workdir):
    return {
        "workdir": workdir,
        "name": "relax",
        "files": {name: {"exists": True, "size": 1} for name in ("OUTCAR", "OSZICAR", "CONTCAR")},
        "outcar_summary": {
            "completed": True,
            "reached_required_accuracy": True,
            "nelm_reached": False,
            "error_markers": [],
        },
        "outcar_tail": (
            "reached required accuracy - stopping structural energy minimisation\n"
            "General timing and accounting informations for this job:\n"
        ),
        "stderr_summary": {"markers": []},
        "metrics": {"ionic_steps": 1, "energy_toten_ev": -2.5},
        "family_inputs": {"metadata": {"task_family": "relax"}, "incar_text": "NSW=40"},
    }


@pytest.fixture
def fetch(monkeypatch):
    builds = []

    def fake_build(workdirs):
        builds.append(list(workdirs))
        return "fixture summary command"

    monkeypatch.setattr('servers.vasp_campaign_snapshot.build_remote_campaign_summary_script', fake_build)

    def run(workdirs, rows=(), *, stdout=None):
        if stdout is None:
            stdout = "\n".join(json.dumps(row) for row in rows)
        monkeypatch.setattr(
            'servers.vasp_campaign_snapshot.run_remote_process',
            lambda **_kwargs: {"status": "completed", "stdout": stdout, "stderr": ""},
        )
        return vasp.fetch_remote_campaign_task_summary_batch("fixture-target", workdirs, 30, {})

    run.builds = builds
    return run


def _assert_isolated(tasks, bad="/campaign/a/relax", good="/campaign/b/relax"):
    assert len(tasks) == 2
    by_path = {task["source_workdir"]: task for task in tasks}
    assert set(by_path) == {bad, good}
    assert by_path[bad]["state"] == "blocked"
    assert by_path[good]["state"] == "finished"


@pytest.mark.parametrize("broken_kind", ["malformed", "recursion"])
def test_bad_json_does_not_swallow_healthy_rows(fetch, broken_kind):
    paths = ["/campaign/a/relax", "/campaign/b/relax"]
    broken = '{"workdir":'
    if broken_kind == "recursion":
        depth = 10_000
        broken = '{"nested":' + "[" * depth + "0" + "]" * depth + "}"
        with pytest.raises(RecursionError):
            json.loads(broken)
    stdout = broken + "\n" + json.dumps(_healthy_row(paths[1]))

    _assert_isolated(fetch(paths, stdout=stdout))


@pytest.mark.parametrize(
    "field",
    ["files", "outcar_summary", "stderr_summary", "metrics", "family_inputs", "metadata"],
)
@pytest.mark.parametrize("invalid", [None, [], "broken", 7])
def test_wrong_object_type_blocks_only_its_own_path(fetch, field, invalid):
    paths = ["/campaign/a/relax", "/campaign/b/relax"]
    bad = _healthy_row(paths[0])
    if field == "metadata":
        bad["family_inputs"][field] = invalid
    else:
        bad[field] = invalid

    tasks = fetch(paths, [bad, _healthy_row(paths[1])])

    _assert_isolated(tasks)
    assert next(task for task in tasks if task["source_workdir"] == paths[0])["remote_error"] == (
        "remote_summary_invalid_row"
    )


@pytest.mark.parametrize("field", ["completed", "reached_required_accuracy"])
def test_string_false_completion_evidence_cannot_finish_a_task(fetch, field):
    path = "/campaign/a/relax"
    row = _healthy_row(path)
    row["outcar_summary"][field] = "false"

    tasks = fetch([path], [row])

    assert len(tasks) == 1
    assert tasks[0]["source_workdir"] == path
    assert tasks[0]["state"] == "blocked"
    assert tasks[0]["remote_error"] == "remote_summary_invalid_row"


@pytest.mark.parametrize("unknown", ["/other/relax", None, 7, ["/campaign/a/relax"]])
def test_unknown_or_nonstring_response_paths_are_ignored(fetch, unknown):
    path = "/campaign/a/relax"
    tasks = fetch([path], [_healthy_row(unknown), _healthy_row(path)])

    assert len(tasks) == 1
    assert tasks[0]["source_workdir"] == path
    assert tasks[0]["state"] == "finished"


@pytest.mark.parametrize("duplicate", ["healthy-first", "healthy-last", "both-healthy"])
def test_duplicate_responses_block_instead_of_selecting_a_successful_row(fetch, duplicate):
    paths = ["/campaign/a/relax", "/campaign/b/relax"]
    healthy = _healthy_row(paths[0])
    error = {"workdir": paths[0], "family_error": "fixture input unreadable"}
    duplicates = [healthy, error] if duplicate == "healthy-first" else [error, healthy]
    if duplicate == "both-healthy":
        duplicates = [healthy, copy.deepcopy(healthy)]

    tasks = fetch(paths, [*duplicates, _healthy_row(paths[1])])

    _assert_isolated(tasks)
    assert next(task for task in tasks if task["source_workdir"] == paths[0])["remote_error"] == (
        "remote_summary_duplicate_row"
    )


def test_response_order_follows_requested_paths(fetch):
    paths = [f"/campaign/{name}/relax" for name in ("a", "b", "c")]

    tasks = fetch(paths, [_healthy_row(path) for path in reversed(paths)])

    assert [task["source_workdir"] for task in tasks] == paths
    assert all(task["state"] == "finished" for task in tasks)


def test_missing_response_is_restored_at_its_requested_position(fetch):
    paths = ["/campaign/a/relax", "/campaign/b/relax"]

    tasks = fetch(paths, [_healthy_row(paths[1])])

    assert [task["source_workdir"] for task in tasks] == paths
    _assert_isolated(tasks)
    assert tasks[0]["remote_error"] == "remote_summary_missing_row"


@pytest.mark.parametrize("missing", [False, True])
def test_duplicate_requests_read_once_and_return_each_original_item(fetch, missing):
    paths = ["/campaign/a/relax", "/campaign/b/relax", "/campaign/a/relax"]
    rows = [_healthy_row(paths[1])]
    if not missing:
        rows.append(_healthy_row(paths[0]))

    tasks = fetch(paths, rows)

    assert fetch.builds == [[paths[0], paths[1]]]
    assert [task["source_workdir"] for task in tasks] == paths
    assert tasks[0]["state"] == tasks[2]["state"] == ("blocked" if missing else "finished")
    assert tasks[1]["state"] == "finished"


@pytest.mark.parametrize("scheduler_state", ["RUNNING", "PENDING"])
@pytest.mark.parametrize("failure", ["remote-input", "remote-missing", "local-input"])
def test_scheduler_activity_does_not_hide_blocked_input_evidence(
    tmp_path, scheduler_state, failure
):
    path = str(tmp_path / "relax")
    if failure == "local-input":
        workdir = Path(path)
        workdir.mkdir()
        (workdir / "INCAR").mkdir()
        task = vasp.classify_vasp_task_dir(workdir, {})
        assert "campaign_family_input_failed" in task["stderr_markers"]
    elif failure == "remote-input":
        task = vasp.classify_remote_campaign_summary(
            {"workdir": path, "family_error": "campaign_family_input_unreadable:INCAR"}, {}
        )
    else:
        task = vasp.remote_campaign_summary_error_task(path, "remote_summary_missing_row")
    before = copy.deepcopy(task)

    vasp.apply_scheduler_state_to_campaign_tasks(
        [task], [{"workdir": path, "state": scheduler_state, "job_id": "123", "name": "job"}]
    )

    assert task["state"] == "blocked"
    assert task["stderr_markers"] == before["stderr_markers"]
    assert task.get("remote_error") == before.get("remote_error")
    assert task["scheduler_state"] == scheduler_state
    assert task["scheduler_job_id"] == "123"
    assert task["scheduler_job_name"] == "job"


@pytest.mark.parametrize("scheduler_state", ["RUNNING", "PENDING"])
@pytest.mark.parametrize("initial", ["finished", "continuable"])
def test_scheduler_activity_still_overrides_healthy_task_state(scheduler_state, initial):
    path = "/campaign/a/relax"
    row = _healthy_row(path)
    if initial == "continuable":
        row["outcar_summary"]["completed"] = False
    task = vasp.classify_remote_campaign_summary(row, {})
    assert task["state"] == initial

    vasp.apply_scheduler_state_to_campaign_tasks(
        [task], [{"workdir": path, "state": scheduler_state, "job_id": "123", "name": "job"}]
    )

    assert task["state"] == scheduler_state.lower()
    assert task["scheduler_state"] == scheduler_state
    assert task["scheduler_job_id"] == "123"
