"""Use original store file URIs through current-source tools; fake models only."""

from __future__ import annotations

import copy
import importlib
import json
import runpy
from pathlib import Path
from types import SimpleNamespace

import pytest
from _mcp_test_helpers import call_mcp_tool, initialize_mcp, start_mcp_server
from chem_compute_core.authorization import AuthorizationTicketModel
from chem_compute_core.execution_mode import ExecutionMode
from chem_compute_core.local_engine_files import local_reference_path
from test_project_mcp_router import load_chem_mcp_server

import chem_compute_ml as ml
from chem_compute_core import read_sqlite_queue_tasks

HELPERS = runpy.run_path(
    str(
        Path(__file__).resolve().parents[2]
        / "chem_compute_ml/tests/test_random_forest_candidate_inference.py"
    )
)


@pytest.fixture
def stored_case(tmp_path, monkeypatch, request):
    # Production tools import the preparation function by value. Initialize
    # them before the synthetic fixture substitutes its execution mode.
    load_chem_mcp_server()
    importlib.import_module("servers.ml_train")
    parameter = getattr(request, "param", None)
    mode, source = parameter if isinstance(parameter, tuple) else ("assist", parameter)
    original_preview = ml.prepare_ml_input_object_preview

    def preview(value):
        return original_preview(value.model_copy(update={"execution_mode": ExecutionMode(mode)}))

    monkeypatch.setattr(ml, "prepare_ml_input_object_preview", preview)
    restoration = HELPERS["restoration_case"].__wrapped__(
        tmp_path, monkeypatch, SimpleNamespace(param=source)
    )
    case = HELPERS["inference_case"].__wrapped__(restoration, tmp_path, monkeypatch)
    receipt = HELPERS["_execute"](case)
    artifact = HELPERS["_save"](case, receipt)
    imported = ml.import_ml_random_forest_candidate_inference(
        receipt, artifact, artifact_store=case[1][3]
    )
    handoff = receipt.request.restoration_request.handoff_receipt
    preparation = case[1][5].training_request.manifest.request.training_preparation
    evaluation = {
        **preparation.model_dump(mode="json"),
        "request_id": handoff.request.request_id,
        "model_output_contract": handoff.training_preview.model_output_contract.model_dump(
            mode="json"
        ),
        "metric_results": handoff.training_preview.metric_results,
        "prediction_evaluation": handoff.request.validation_receipt.evaluation.model_dump(
            mode="json"
        ),
        "source_refs": handoff.training_preview.source_refs,
    }
    ranking = HELPERS["HANDOFF"]["_ranking"](handoff, imported).model_dump(
        mode="json", exclude={"training_preview"}
    )
    return case, receipt, artifact, {"evaluation_request": evaluation, "request": ranking}


def _call(project, tool, arguments, mode="assist"):
    return load_chem_mcp_server().chem_compute_call_tool(
        {
            "server": "ml-train",
            "tool": tool,
            "execution_mode": mode,
            "arguments": {"project_root": str(project), **arguments},
        }
    )


@pytest.mark.parametrize(
    "stored_case",
    [
        ("assist", None),
        ("reproducible", None),
        ("assist", "electrochemical"),
        ("reproducible", "electrochemical"),
    ],
    indirect=True,
)
def test_original_stored_file_uris_evaluate_rank_restore_and_enqueue(
    stored_case, tmp_path, monkeypatch
):
    case, receipt, artifact, arguments = stored_case
    handoff = receipt.request.restoration_request.handoff_receipt
    mode = handoff.training_preview.execution_mode.value
    actual = receipt.request.restoration_request.handoff_receipt.request.validation_receipt.evaluation.request.model_artifact
    assert actual.uri.startswith("file://")
    calls = list(case[2].calls)
    predictions = list(case[2].predict_calls)
    before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in tmp_path.rglob("*") if p.is_file()}
    evaluated = _call(
        tmp_path,
        "ml_train_evaluate_predictions",
        {"request": handoff.request.validation_receipt.evaluation.request.model_dump(mode="json")},
        mode,
    )
    assert evaluated["result_status"] == "ok", evaluated
    assert evaluated["result"][
        "receipt"
    ] == handoff.request.validation_receipt.evaluation.model_dump(mode="json")
    imported = _call(
        tmp_path,
        "ml_train_import_candidate_predictions",
        {"request": arguments["request"]["candidate_predictions"]["request"]},
        mode,
    )
    assert imported["result_status"] == "ok", imported
    assert imported["result"]["receipt"] == arguments["request"]["candidate_predictions"]
    result = _call(tmp_path, "ml_train_rank_candidates", arguments, mode)
    assert result["result_status"] == "ok", json.dumps(result)
    ranked = result["result"]
    snapshot = ranked["snapshot"]
    proposals = snapshot["bridge"]["campaign_task_proposals"]
    assert len(proposals) == 2
    lineage = proposals[0]["prediction_provenance"]
    assert lineage["model_artifact_ref"] == actual.artifact_id
    assert (
        lineage["candidate_prediction_binding"]["prediction_artifact_ref"] == artifact.artifact_id
    )
    assert receipt.receipt_sha256 in lineage["source_refs"]
    assert (
        lineage["candidate_prediction_binding"]["uncertainty_profile_ref"]
        == receipt.request.uncertainty_profile_ref
    )
    assert lineage["group_columns"] == list(handoff.training_preview.group_columns)
    restored = _call(
        tmp_path,
        "ml_train_validate_ranking",
        {"snapshot": snapshot, "snapshot_sha256": ranked["snapshot_sha256"]},
        mode,
    )
    assert restored["result_status"] == "ok", restored
    assert restored["result"]["snapshot"] == snapshot
    assert before == {
        p: (p.read_bytes(), p.stat().st_mtime_ns) for p in tmp_path.rglob("*") if p.is_file()
    }
    evidence = tmp_path.parent / (tmp_path.name + "-evidence")
    evidence.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence))
    queue = tmp_path / "queue.sqlite3"
    admission = {
        "ranking_request": arguments,
        "snapshot_sha256": ranked["snapshot_sha256"],
        "proposal_id": proposals[0]["proposal_id"],
        "queue_database_path": str(queue),
        "campaign_id": "campaign.uri.fixture",
        "graph_id": "graph.uri.fixture",
        "engine_family": "vasp",
        "runner_profile_ref": "runner.synthetic",
        "resource_hints": {"max_cpus": 1, "max_walltime_minutes": 5},
    }
    enqueued = _call(tmp_path, "ml_train_enqueue_candidate", admission, mode)
    assert enqueued["result_status"] == "ok", enqueued
    enqueued = enqueued["result"]
    task = enqueued["task"]
    assert task["spec"]["task_payload"]["prediction_provenance"] == lineage
    # A new read-only connection is opened for each restart inspection.
    reloaded = read_sqlite_queue_tasks(database_path=queue, task_ids=[task["spec"]["task_id"]])[0]
    assert reloaded.model_dump(mode="json") == task
    ticket = AuthorizationTicketModel.model_validate(
        json.loads(Path(enqueued["authorization_record_path"]).read_text())["ticket"]
    )
    assert ticket.allowed_actions == ["queue.enqueue"]
    assert enqueued["runner_dispatch_permitted"] is False
    repeated = _call(tmp_path, "ml_train_enqueue_candidate", enqueued["replay_request"], mode)
    assert repeated["result_status"] == "ok", repeated
    assert repeated["result"]["task"] == task
    assert case[2].calls == calls and case[2].predict_calls == predictions


EVALUATION = runpy.run_path(
    str(Path(__file__).resolve().parents[2] / "chem_compute_ml/tests/test_prediction_evaluation.py")
)


@pytest.mark.parametrize("kind", ["file", "localhost", "encoded", "raw_space", "plain"])
@pytest.mark.parametrize("mode", ["assist", "reproducible"])
def test_opaque_artifact_path_spellings_match_core_decoder_without_rewriting(tmp_path, kind, mode):
    request, _, _ = EVALUATION["_case"](tmp_path)
    for name in ("model_artifact", "prediction_artifact"):
        artifact = request[name]
        path = Path(artifact["uri"])
        renamed = tmp_path / ("模型 space % # question ? " + path.name)
        if kind in {"encoded", "plain"}:
            path.rename(renamed)
            uri = renamed.as_uri() if kind == "encoded" else str(renamed)
        elif kind == "raw_space":
            renamed = tmp_path / ("模型 space " + path.name)
            path.rename(renamed)
            uri = "file://" + str(renamed)
        elif kind == "localhost":
            uri = "file://localhost" + str(path)
        else:
            uri = path.as_uri()
        artifact["uri"] = uri
        assert local_reference_path(uri).is_file()
    before = copy.deepcopy(request)
    result = _call(tmp_path, "ml_train_evaluate_predictions", {"request": request}, mode)
    assert result["result_status"] == "ok", result
    for name in ("model_artifact", "prediction_artifact"):
        assert (
            result["result"]["receipt"]["request"][name]
            == ml.MlPredictionEvaluationRequest.model_validate_json(json.dumps(before)).model_dump(
                mode="json"
            )[name]
        )
    assert request == before


def _bad_reference(project, kind):
    inside = project / "model.bin"
    outside = project.parent / (project.name + "-outside.bin")
    outside.write_bytes(b"outside source must not be read")
    if kind == "outside":
        return outside.as_uri()
    if kind == "parent":
        return "file://" + str(project / ".." / outside.name)
    if kind == "encoded_parent":
        return project.as_uri() + "/%2e%2e/" + outside.name
    if kind == "symlink":
        link = project / "alias.bin"
        link.symlink_to(outside)
        return link.as_uri()
    if kind == "parent_symlink":
        link = project / "alias-dir"
        link.symlink_to(project.parent, target_is_directory=True)
        return (link / outside.name).as_uri()
    return {
        "relative": "file:relative.bin",
        "missing": (project / "missing.bin").as_uri(),
        "remote_host": "file://remote.invalid" + str(inside),
        "https": "https://example.invalid/model.bin",
        "s3": "s3://bucket/model.bin",
        "query": inside.as_uri() + "?x=1",
        "fragment": inside.as_uri() + "#x",
        "empty_query": inside.as_uri() + "?",
        "empty_fragment": inside.as_uri() + "#",
        "control": "file://" + str(inside).replace("model.bin", "mo\ndel.bin"),
        "encoded_control": project.as_uri() + "/model%00.bin",
        "credentials": "file://user@localhost" + str(inside),
        "port": "file://localhost:80" + str(inside),
    }[kind]


@pytest.mark.parametrize("role", ["model_artifact", "prediction_artifact"])
@pytest.mark.parametrize(
    "kind",
    [
        "outside",
        "parent",
        "encoded_parent",
        "symlink",
        "parent_symlink",
        "relative",
        "missing",
        "remote_host",
        "https",
        "s3",
        "query",
        "fragment",
        "empty_query",
        "empty_fragment",
        "control",
        "encoded_control",
        "credentials",
        "port",
    ],
)
def test_bad_file_references_block_before_domain_reads(tmp_path, monkeypatch, role, kind):
    request, _, _ = EVALUATION["_case"](tmp_path)
    request[role]["uri"] = _bad_reference(tmp_path, kind)
    load_chem_mcp_server()
    from servers import ml_train

    monkeypatch.setattr(
        ml_train.MlPredictionEvaluationRequest,
        "model_validate_json",
        lambda *a, **kw: pytest.fail("domain request read before project URI scope"),
    )
    result = _call(tmp_path, "ml_train_evaluate_predictions", {"request": request})
    assert result["result_status"] == "blocked", result
    assert result["result"]["blockers"] == ["ml_dataset_source_path_invalid"]


@pytest.mark.parametrize(
    "role", ["pool_artifact", "prediction_artifact", "nested_model", "nested_predictions"]
)
@pytest.mark.parametrize("kind", ["outside", "encoded_parent", "parent_symlink", "query"])
def test_candidate_uri_scope_precedes_every_nested_domain_request(
    stored_case, tmp_path, monkeypatch, role, kind
):
    request = copy.deepcopy(stored_case[3]["request"]["candidate_predictions"]["request"])
    bad = _bad_reference(tmp_path, kind)
    if role.startswith("nested_"):
        field = "model_artifact" if role == "nested_model" else "prediction_artifact"
        request["evaluation_receipt"]["request"][field]["uri"] = bad
    else:
        request[role]["uri"] = bad
    load_chem_mcp_server()
    from servers import ml_train

    monkeypatch.setattr(
        ml_train.MlCandidatePredictionRequest,
        "model_validate_json",
        lambda *a, **kw: pytest.fail("candidate domain construction before scope"),
    )
    result = _call(tmp_path, "ml_train_import_candidate_predictions", {"request": request})
    assert result["result_status"] == "blocked", result
    assert result["result"]["blockers"] == ["ml_dataset_source_path_invalid"]


def test_csv_source_still_requires_plain_absolute_project_path(tmp_path, monkeypatch):
    request, _, _ = EVALUATION["_case"](tmp_path)
    request["dataset_snapshot"]["source_hashes"][0]["source_path"] = (
        tmp_path / "daily.csv"
    ).as_uri()
    load_chem_mcp_server()
    from servers import ml_train

    monkeypatch.setattr(
        ml_train.MlPredictionEvaluationRequest,
        "model_validate_json",
        lambda *a, **kw: pytest.fail("dataset read before plain-path scope"),
    )
    result = _call(tmp_path, "ml_train_evaluate_predictions", {"request": request})
    assert result["result_status"] == "blocked", result
    assert result["result"]["blockers"] == ["ml_dataset_source_path_invalid"]


def test_invalid_uri_blocks_queue_before_evidence_or_database_write(
    stored_case, tmp_path, monkeypatch
):
    arguments = copy.deepcopy(stored_case[3])
    arguments["request"]["candidate_predictions"]["request"]["pool_artifact"]["uri"] = (
        _bad_reference(tmp_path, "encoded_parent")
    )
    load_chem_mcp_server()
    from servers import ml_queue_admission

    monkeypatch.setattr(
        ml_queue_admission,
        "configured_authorization_context",
        lambda *a, **kw: pytest.fail("evidence opened before URI scope"),
    )
    database = tmp_path / "must-not-exist.sqlite3"
    result = _call(
        tmp_path,
        "ml_train_enqueue_candidate",
        {
            "ranking_request": arguments,
            "snapshot_sha256": "0" * 64,
            "proposal_id": "proposal.synthetic",
            "queue_database_path": str(database),
            "campaign_id": "campaign.uri.fixture",
            "graph_id": "graph.uri.fixture",
            "engine_family": "vasp",
            "runner_profile_ref": "runner.synthetic",
            "resource_hints": {"max_cpus": 1, "max_walltime_minutes": 5},
        },
    )
    assert result["result_status"] == "blocked", result
    assert result["result"]["persistence_attempted"] is False
    assert result["result"]["queue_write_attempted"] is False
    assert not database.exists()


def test_new_source_mcp_process_recovers_original_store_results_without_fake_backend(
    stored_case, tmp_path
):
    arguments = stored_case[3]
    expected = _call(tmp_path, "ml_train_rank_candidates", arguments)
    assert expected["result_status"] == "ok", expected
    saved = tmp_path / "ranking-replay.json"
    saved.write_text(json.dumps(expected["result"]))
    original = {
        p: (p.read_bytes(), p.stat().st_mtime_ns) for p in tmp_path.rglob("*") if p.is_file()
    }
    process = start_mcp_server(
        "compute",
        env_overrides={
            "CHEM_COMPUTE_PROJECT_ROOT": str(tmp_path),
            "CHEM_COMPUTE_EXECUTION_MODE": "assist",
            "CHEM_COMPUTE_AUTHORITY_DB": "",
            "CHEM_COMPUTE_EVIDENCE_ROOT": "",
            "PYTHONDONTWRITEBYTECODE": "1",
            "TMPDIR": str(tmp_path),
        },
    )
    try:
        initialize_mcp(process)
        raw = json.loads(saved.read_text())
        restored = call_mcp_tool(
            process,
            "chem_compute_call_tool",
            {
                "server": "ml-train",
                "tool": "ml_train_validate_ranking",
                "arguments": {
                    "project_root": str(tmp_path),
                    "snapshot": raw["snapshot"],
                    "snapshot_sha256": raw["snapshot_sha256"],
                },
            },
            2,
        )
        assert restored["result_status"] == "ok", restored
        assert restored["result"]["snapshot"] == raw["snapshot"]
        repeated = call_mcp_tool(
            process,
            "chem_compute_call_tool",
            {
                "server": "ml-train",
                "tool": "ml_train_rank_candidates",
                "arguments": {"project_root": str(tmp_path), **arguments},
            },
            3,
        )
        assert repeated["result_status"] == "ok", repeated
        assert repeated["result"]["snapshot"] == raw["snapshot"]
    finally:
        process.terminate()
        process.wait(timeout=15)
    assert original == {
        p: (p.read_bytes(), p.stat().st_mtime_ns) for p in tmp_path.rglob("*") if p.is_file()
    }
