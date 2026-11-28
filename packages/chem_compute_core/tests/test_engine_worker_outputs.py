"""Multiple worker outputs remain one bounded, immutable execution attempt."""

import json
import runpy
from pathlib import Path

import chem_compute_core.engine_worker as worker
import pytest

HELPERS = runpy.run_path(str(Path(__file__).with_name("test_engine_worker.py")))


@pytest.fixture
def case(tmp_path, monkeypatch):
    return HELPERS["case"].__wrapped__(tmp_path, monkeypatch)


def _prepare(case, outputs):
    case[3].prepare_worker_workload = lambda request: worker.PreparedEngineWorkload(
        request.resources, lambda: outputs
    )


def test_multiple_outputs_have_distinct_ids_and_one_persisted_bundle(case):
    outputs = tuple(
        worker.EngineWorkerOutput(f"output-{i}.json", b"{}", "application/json", "raw_output")
        for i in range(2)
    )
    _prepare(case, outputs)
    bundle = HELPERS["_execute"](case)
    assert len(bundle.artifacts) == len({a.artifact_id for a in bundle.artifacts}) == 2
    assert json.loads((case[6] / "artifact_bundle.json").read_bytes()) == bundle.model_dump(
        mode="json"
    )
    for artifact, output in zip(bundle.artifacts, outputs, strict=True):
        assert artifact.byte_size == len(output.content)
        assert (case[6] / output.filename).read_bytes() == output.content


@pytest.mark.parametrize(
    "kind",
    [
        "empty",
        "list",
        "over-count",
        "bad-member",
        "same-name",
        "case-collision",
        "reserved",
        "sum-limit",
        "long-name",
    ],
)
def test_all_output_names_and_combined_budget_are_checked_before_any_publication(case, kind):
    def item(name, content=b"{}"):
        return worker.EngineWorkerOutput(name, content, "application/json", "raw_output")

    valid = item("first.json")
    outputs = {
        "empty": (),
        "list": [valid],
        "over-count": tuple(item(f"output-{i}.json") for i in range(17)),
        "bad-member": (valid, object()),
        "same-name": (valid, valid),
        "case-collision": (valid, item("FIRST.JSON")),
        "reserved": (valid, item("STARTED.JSON")),
        "sum-limit": (valid, item("second.json", b"x" * 99)),
        "long-name": (valid, item("x" * 241)),
    }[kind]
    _prepare(case, outputs)
    with pytest.raises(ValueError, match="worker_output_invalid_or_over_budget"):
        HELPERS["_execute"](case)
    assert {p.name for p in case[6].iterdir()} == {
        "started.json",
        "execution_started.json",
        "failed.json",
    }
    failure = json.loads((case[6] / "failed.json").read_bytes())
    status = failure["worker_execution_status"]
    assert status["workload_started"] is True
    assert status["task_exit_status"] == "returned"
    assert status["output_capacity_check"] == "post_generation_rejected"
    assert status["artifact_count"] == 0
    assert status["artifact_bundle_written"] is False
