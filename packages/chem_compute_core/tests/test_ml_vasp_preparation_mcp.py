"""Imported candidates -> existing local queue -> explicit VASP memory inputs."""

from __future__ import annotations

import copy
import csv
import io
import json
import runpy
from pathlib import Path

import pytest
from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from test_ml_candidate_predictions_mcp import FIXTURE, _call
from test_ml_feedback_mcp import _mutate_record

from chem_compute_core import read_sqlite_queue_tasks


@pytest.fixture
def preparation_case(tmp_path, monkeypatch, request):
    mode = getattr(request, "param", "assist")
    request, predictions, daily = FIXTURE["_label_identity_case"](tmp_path)
    daily["execution_mode"] = mode
    request["identity_columns"].append("other_structure")
    request["label_identity_spec"]["structure_columns"].append("other_structure")
    pool = Path(request["pool_artifact"]["uri"])
    rows = list(csv.DictReader(io.StringIO(pool.read_text())))
    for row in rows:
        row["other_structure"] = row["structure_ref"] + ".final"
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    pool.write_text(buffer.getvalue())
    request["pool_artifact"] = FIXTURE["HELPERS"]["_artifact"](
        pool, "pool.fixture.csv", "input", "run.pool"
    )
    predictions.update(
        pool_sha256=request["pool_artifact"]["sha256"],
        identity_columns=request["identity_columns"],
        label_identity_spec=request["label_identity_spec"],
    )
    for item, row in zip(predictions["predictions"], rows, strict=True):
        item["candidate_row_sha256"] = sha(row)
    FIXTURE["rewrite_candidates"](request, predictions, tmp_path)
    ranking, training = FIXTURE["ranking_request"](request, daily)
    ranking.pop("training_preview")
    ranking_request = {"request": ranking, "evaluation_request": training}
    ranked = _call(tmp_path, "ml_train_rank_candidates", ranking_request, mode)
    assert ranked["result_status"] == "ok", ranked
    snapshot = ranked["result"]["snapshot"]
    evidence = tmp_path.parent / (tmp_path.name + "-evidence")
    evidence.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence))
    admitted = _call(
        tmp_path,
        "ml_train_enqueue_candidate",
        {
            "ranking_request": ranking_request,
            "snapshot_sha256": ranked["result"]["snapshot_sha256"],
            "proposal_id": snapshot["bridge"]["campaign_task_proposals"][0]["proposal_id"],
            "queue_database_path": str(tmp_path / "queue.sqlite"),
            "campaign_id": "campaign.preparation",
            "graph_id": "graph.preparation",
            "engine_family": "vasp",
            "runner_profile_ref": "runner.synthetic",
            "resource_hints": {"max_cpus": 1, "max_walltime_minutes": 5},
        },
        mode,
    )
    assert admitted["result_status"] == "ok", admitted
    task = admitted["result"]["task"]
    helpers = runpy.run_path(
        str(Path(__file__).parents[2] / "chem_compute_vasp/tests/test_daily_input_rendering.py")
    )
    inputs = {}
    for identity in ("structure.A", "structure.A.final"):
        payload = helpers["daily_payload"]()
        payload.pop("execution_mode")
        payload["canonical_structure"]["canonical_object_id"] = identity
        payload["coordinate_set"]["source_ref"]["ref_id"] = identity
        payload["render_id"] = "render." + identity
        inputs[identity] = payload
    return {
        "queue_database_path": str(tmp_path / "queue.sqlite"),
        "task_id": task["spec"]["task_id"],
        "task_sha256": admitted["result"]["task_sha256"],
        "snapshot": snapshot,
        "snapshot_sha256": ranked["result"]["snapshot_sha256"],
        "structure_requests": inputs,
    }


def prepare(project, arguments, mode="assist"):
    return _call(project, "ml_train_prepare_vasp_candidate", arguments, mode)


def test_queued_candidate_prepares_all_explicit_structures_and_recovers(tmp_path, preparation_case):
    before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in tmp_path.iterdir() if p.is_file()}
    result = prepare(tmp_path, preparation_case)
    assert result["result_status"] == "ok", result
    content = result["result"]
    assert not content["side_effects_executed"]
    assert not content["runner_dispatch_permitted"]
    assert not content["training_executed"]
    preparation = content["preparation"]
    assert preparation["candidate_ref"] == "candidate.A"
    assert preparation["reaction_edge_ref"] == "reaction.A"
    assert set(preparation["structure_inputs"]) == {"structure.A", "structure.A.final"}
    for identity, item in preparation["structure_inputs"].items():
        request = item["render_receipt"]["request"]
        assert request["canonical_structure"]["canonical_object_id"] == identity
        assert preparation_case["task_id"] in request["source_refs"]
        assert "candidate.A" in request["source_refs"]
        assert "POTCAR" not in {
            f["relative_path"] for f in item["render_receipt"]["rendered_files"]
        }
    restored = prepare(tmp_path, json.loads(json.dumps(content["replay_request"])))
    assert restored["result_status"] == "ok", restored
    assert restored["result"]["preparation"] == preparation
    assert before == {
        p: (p.read_bytes(), p.stat().st_mtime_ns) for p in tmp_path.iterdir() if p.is_file()
    }
    task = read_sqlite_queue_tasks(
        database_path=preparation_case["queue_database_path"],
        task_ids=[preparation_case["task_id"]],
    )[0]
    assert task.run_id is None
    assert sha(task.model_dump(mode="json")) == preparation_case["task_sha256"]


@pytest.mark.parametrize(
    "change",
    [
        "missing",
        "extra",
        "wrong_identity",
        "wrong_mode",
        "task_hash",
        "snapshot_hash",
        "preparation_hash",
        "geometry",
    ],
)
def test_preparation_rejects_identity_and_content_drift(tmp_path, preparation_case, change):
    arguments = copy.deepcopy(preparation_case)
    if change == "missing":
        arguments["structure_requests"].pop("structure.A.final")
    elif change == "extra":
        arguments["structure_requests"]["unrelated"] = arguments["structure_requests"][
            "structure.A"
        ]
    elif change == "wrong_identity":
        arguments["structure_requests"]["structure.A"]["canonical_structure"][
            "canonical_object_id"
        ] = "other"
    elif change == "wrong_mode":
        arguments["structure_requests"]["structure.A"]["execution_mode"] = "controlled"
    elif change == "task_hash":
        arguments["task_sha256"] = "0" * 64
    elif change == "snapshot_hash":
        arguments["snapshot_sha256"] = "0" * 64
    else:
        result = prepare(tmp_path, arguments)
        assert result["result_status"] == "ok", result
        arguments = result["result"]["replay_request"]
        if change == "preparation_hash":
            arguments["expected_preparation_sha256"] = "0" * 64
        else:
            arguments["structure_requests"]["structure.A"]["coordinate_set"]["coordinates"][0][
                0
            ] = 0.2
    result = prepare(tmp_path, arguments)
    assert result["result_status"] != "ok", result
    assert not (result.get("result") or {}).get("runner_dispatch_permitted", False)


@pytest.mark.parametrize(
    "change", ["state", "claim", "runner", "engine", "candidate", "score", "source", "proposal"]
)
def test_repinning_changed_queue_cannot_bypass_candidate_or_state_check(
    tmp_path, preparation_case, change
):
    def mutate(record):
        if change == "state":
            record["state"] = "completed"
            record["completed_at"] = record["spec"]["enqueued_at"]
        elif change == "claim":
            record["dispatch_claim_id"] = "claim.synthetic"
            record["dispatch_claimed_at"] = record["spec"]["enqueued_at"]
            record["dispatch_claim_contract_version"] = "chem_compute_core.queue_dispatch_claim.v1"
        elif change == "runner":
            record["runner_state"] = "running"
        elif change == "engine":
            record["spec"]["engine_family"] = "md"
        else:
            field, value = {
                "candidate": ("candidate_ref", "candidate.B"),
                "score": ("selection_score", 0.1),
                "source": ("prediction_provenance_sha256", "0" * 64),
                "proposal": ("proposal_id", "other"),
            }[change]
            record["spec"]["task_payload"][field] = value

    _mutate_record(preparation_case["queue_database_path"], mutate)
    observed = read_sqlite_queue_tasks(
        database_path=preparation_case["queue_database_path"],
        task_ids=[preparation_case["task_id"]],
    )[0]
    preparation_case["task_sha256"] = sha(observed.model_dump(mode="json"))
    result = prepare(tmp_path, preparation_case)
    assert result["result_status"] == "blocked", result
    assert "preparation" not in result["result"]


@pytest.mark.parametrize(
    "source", ["pool_artifact", "prediction_artifact", "model_artifact", "csv"]
)
def test_replay_rechecks_original_candidate_and_training_sources(
    tmp_path, preparation_case, source
):
    first = prepare(tmp_path, preparation_case)
    assert first["result_status"] == "ok", first
    replay = first["result"]["replay_request"]
    request = replay["snapshot"]["request"]["candidate_predictions"]["request"]
    if source in {"pool_artifact", "prediction_artifact"}:
        path = Path(request[source]["uri"])
    elif source == "model_artifact":
        path = Path(request["evaluation_receipt"]["request"][source]["uri"])
    else:
        path = Path(
            request["evaluation_receipt"]["request"]["dataset_snapshot"]["source_hashes"][0][
                "source_path"
            ]
        )
    path.write_bytes(path.read_bytes() + b"\nchanged synthetic source")
    result = prepare(tmp_path, replay)
    assert result["result_status"] == "blocked", result
    assert "preparation" not in result["result"]


@pytest.mark.parametrize(
    "kind", ["outside", "relative", "parent", "link", "sidecar_link", "missing"]
)
def test_queue_scope_is_checked_before_any_ranking_read(
    tmp_path, preparation_case, monkeypatch, kind
):
    from servers import ml_train

    if kind == "outside":
        path = tmp_path.parent / "unread-outside.sqlite"
    elif kind == "relative":
        path = Path("queue.sqlite")
    elif kind == "parent":
        path = tmp_path / ".." / "queue.sqlite"
    elif kind == "link":
        path = tmp_path / "alias.sqlite"
        path.symlink_to(preparation_case["queue_database_path"])
    elif kind == "sidecar_link":
        path = Path(preparation_case["queue_database_path"])
        Path(str(path) + "-wal").symlink_to(tmp_path.parent / "unread-outside")
    else:
        path = tmp_path / "missing.sqlite"
    preparation_case["queue_database_path"] = str(path)
    monkeypatch.setattr(
        ml_train,
        "ml_train_validate_ranking",
        lambda *a: pytest.fail("ranking read before queue scope"),
    )
    result = prepare(tmp_path, preparation_case)
    assert result["result_status"] == "blocked", result


@pytest.mark.parametrize("field", ["pool_artifact", "prediction_artifact", "model_artifact", "csv"])
def test_ranking_paths_checked_before_queue_or_domain_reads(
    tmp_path, preparation_case, monkeypatch, field
):
    from servers import ml_train, ml_vasp_preparation

    raw = preparation_case["snapshot"]["request"]["candidate_predictions"]["request"]
    outside = str(tmp_path.parent / "unread-source")
    if field in {"pool_artifact", "prediction_artifact"}:
        raw[field]["uri"] = outside
    elif field == "model_artifact":
        raw["evaluation_receipt"]["request"][field]["uri"] = outside
    else:
        raw["evaluation_receipt"]["request"]["dataset_snapshot"]["source_hashes"][0][
            "source_path"
        ] = outside
    preparation_case["snapshot_sha256"] = sha(preparation_case["snapshot"])
    monkeypatch.setattr(
        ml_train.MlRankingSnapshot,
        "model_validate_json",
        lambda *a, **kw: pytest.fail("domain read before source scope"),
    )
    monkeypatch.setattr(
        ml_vasp_preparation,
        "read_sqlite_queue_tasks",
        lambda **kw: pytest.fail("queue read before source scope"),
    )
    result = prepare(tmp_path, preparation_case)
    assert result["result_status"] == "blocked", result


def test_daily_preparation_requires_imported_explicit_identity_roles(tmp_path, preparation_case):
    preparation_case["snapshot"]["request"]["candidate_predictions"] = None
    preparation_case["snapshot_sha256"] = sha(preparation_case["snapshot"])
    result = prepare(tmp_path, preparation_case)
    assert result["result_status"] == "blocked", result


def test_controlled_stops_before_any_request_or_path_handling(monkeypatch):
    from chem_compute_core.execution_mode import execution_mode_scope
    from servers import ml_vasp_preparation

    monkeypatch.setattr(
        ml_vasp_preparation, "resolve_project_root", lambda *a: pytest.fail("request handled")
    )
    with execution_mode_scope("controlled"):
        result = ml_vasp_preparation.ml_train_prepare_vasp_candidate({})
    assert result["status"] == "BLOCK"
    assert result["queue_read_attempted"] is False
    assert result["ranking_read_attempted"] is False


@pytest.mark.parametrize("change", ["render_id", "fixed_flags", "unit", "incar"])
def test_invalid_member_input_never_returns_partial_preparation(tmp_path, preparation_case, change):
    member = preparation_case["structure_requests"]["structure.A.final"]
    if change == "render_id":
        member["render_id"] = preparation_case["structure_requests"]["structure.A"]["render_id"]
    elif change == "fixed_flags":
        member["selective_dynamics_flags"] = [[True, True, True]]
    elif change == "unit":
        member["coordinate_set"]["unit"] = "angstrom"
    else:
        member["incar_tags"]["MAGMOM"] = "1; ENCUT=2"
    result = prepare(tmp_path, preparation_case)
    assert result["result_status"] == "blocked", result
    assert "preparation" not in result["result"]


def test_preparation_does_not_launch_process_or_mutate_queue(
    tmp_path, preparation_case, monkeypatch
):
    from servers import ml_train, ml_vasp_preparation

    from chem_compute_core import SqliteQueueConsumer

    def forbidden(*args, **kwargs):
        pytest.fail("attempted execution or persistent queue mutation")

    monkeypatch.setattr(ml_train, "run_process", forbidden)
    for name in ("enqueue_task", "claim_ready_task", "mark_dispatched", "mark_completed"):
        monkeypatch.setattr(SqliteQueueConsumer, name, forbidden)
    result = prepare(tmp_path, preparation_case)
    assert result["result_status"] == "ok", result
    assert result["result"]["candidate_inputs_revalidated"] is True
    assert ml_vasp_preparation.tools()[0].annotations["openWorldHint"] is False


@pytest.mark.parametrize("preparation_case", ["assist", "reproducible"], indirect=True)
def test_both_daily_modes_and_source_process_recovery(tmp_path, preparation_case):
    from _mcp_test_helpers import call_mcp_tool, initialize_mcp, start_mcp_server

    mode = preparation_case["snapshot"]["request"]["training_preview"]["execution_mode"]
    first = prepare(tmp_path, preparation_case, mode)
    assert first["result_status"] == "ok", first
    process = start_mcp_server(
        "compute",
        env_overrides={
            "CHEM_COMPUTE_PROJECT_ROOT": str(tmp_path),
            "CHEM_COMPUTE_EXECUTION_MODE": mode,
            "CHEM_COMPUTE_AUTHORITY_DB": "",
            "CHEM_COMPUTE_EVIDENCE_ROOT": "",
            "PYTHONDONTWRITEBYTECODE": "1",
            "TMPDIR": str(tmp_path),
        },
    )
    try:
        initialize_mcp(process)
        listing = call_mcp_tool(process, "chem_compute_list_tools", {"server": "ml-train"}, 2)
        tool = next(t for t in listing["tools"] if t["name"] == "ml_train_prepare_vasp_candidate")
        assert tool["annotations"]["readOnlyHint"] is True
        restored = call_mcp_tool(
            process,
            "chem_compute_call_tool",
            {
                "server": "ml-train",
                "tool": tool["name"],
                "execution_mode": mode,
                "arguments": first["result"]["replay_request"],
            },
            3,
        )
        assert restored["result_status"] == "ok", restored
        assert restored["result"]["preparation"] == first["result"]["preparation"]
    finally:
        process.terminate()
        process.wait(timeout=15)
