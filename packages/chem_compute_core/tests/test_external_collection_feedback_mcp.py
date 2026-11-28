"""Original materializations outside the project require current explicit read scope."""

import copy
import json
from pathlib import Path

import pytest
from _mcp_test_helpers import call_mcp_tool, initialize_mcp, start_mcp_server
from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from test_fixed_state_artifact_materialization_mcp import calls
from test_materialized_collection_feedback_mcp import _collected_update_request, _materialized_pair
from test_materialized_collection_feedback_mcp import accepted_case as accepted_case
from test_materialized_collection_feedback_mcp import bound_case as bound_case
from test_materialized_collection_feedback_mcp import (
    electrochemical_candidate as electrochemical_candidate,
)
from test_materialized_collection_feedback_mcp import preparation_case as preparation_case
from test_materialized_collection_feedback_mcp import (
    project_authority_case as project_authority_case,
)
from test_materialized_collection_feedback_mcp import publication_case as publication_case
from test_materialized_collection_feedback_mcp import queued_publication as queued_publication
from test_materialized_collection_feedback_mcp import reconciliation_case as reconciliation_case
from test_materialized_state_collection_mcp import energy_request, recover
from test_ml_collected_label_update_mcp import APPLY, PREPARE
from test_ml_feedback_mcp import _files
from test_ml_label_update_mcp import _call as label_call
from test_ml_round_preparation_mcp import _call as round_call
from test_ml_state_collection_mcp import _review
from test_prepared_state_feedback_mcp import _round_request
from test_project_fixed_state_authority import lease_context as original_lease_context
from test_vasp_electrochemistry_mcp import _call as energy_call

from chem_compute_vasp import modeling


@pytest.fixture
def lease_context(tmp_path, monkeypatch):
    authorization, args = original_lease_context.__wrapped__(tmp_path, monkeypatch)
    evidence = tmp_path.parent / (tmp_path.name + "-external")
    evidence.mkdir()
    args["evidence_root"] = str(evidence)
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence))
    return authorization, args


@pytest.mark.parametrize("preparation_case", ["assist", "reproducible"], indirect=True)
@pytest.mark.parametrize("lost_publication_reply", ["ordinary", "reconciled", "persisted"])
def test_external_original_states_feed_labels_and_next_round_only_with_current_scope(
    tmp_path,
    monkeypatch,
    reconciliation_case,
    queued_publication,
    lease_context,
    electrochemical_candidate,
    lost_publication_reply,
):
    recovered = []
    if lost_publication_reply == "reconciled":
        from test_fixed_state_materialization_reconciliation_mcp import recover_publications

        recovered = recover_publications(monkeypatch)
    elif lost_publication_reply == "persisted":
        from test_fixed_state_materialization_record_mcp import recover_persisted_publications

        recovered = recover_persisted_publications(monkeypatch)
    evidence = Path(lease_context[1]["evidence_root"])
    first, second = _materialized_pair(
        tmp_path,
        monkeypatch,
        reconciliation_case,
        queued_publication,
        lease_context,
        second_evidence=evidence / "second-evidence",
    )
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence))
    scope = {"collected_read_root": str(evidence)}
    mode = first["base"]["base"]["mode"]
    receipts = []
    from servers import ml_materialized_state_collection as module

    for c in (first, second):
        c["energy_request"] = energy_request(c)
        c["energy_request"]["energy_selection"]["reference_state_refs"] = ["reference.che.v1"]
        assert not Path(c["energy_output"]).is_relative_to(tmp_path)
        with monkeypatch.context() as denied:
            denied.setattr(
                module,
                "_read_receipt",
                lambda *a, **k: pytest.fail("out-of-scope bytes read"),
            )
            assert recover(c)["result_status"] != "ok"
        request = {**c["energy_request"], **scope}
        result = recover(c, request)
        assert result["result_status"] == "ok", json.dumps(result)
        restored = recover(c, result["result"]["replay_request"])
        assert restored["result"] == result["result"]
        reviewed = _review(result["result"]["source"])
        bound = energy_call(
            tmp_path, "bind_state", {"request": reviewed.model_dump(mode="json"), **scope}, mode
        )
        assert bound["result_status"] == "ok", json.dumps(bound)
        receipts.append(
            modeling.VaspCollectedEnergyReceipt.model_validate_json(
                json.dumps(bound["result"]["receipt"])
            )
        )
    request = _collected_update_request(
        tmp_path, first, receipts, electrochemical_candidate["base"]
    )
    # An admitted collection directory grants neither dataset nor queue scope.
    database_copy = evidence / "copied-queue.sqlite"
    database_copy.write_bytes(Path(request["request"]["queue_database_path"]).read_bytes())
    base_path = Path(request["request"]["base_snapshot"]["source_hashes"][0]["source_path"])
    dataset_copy = evidence / "copied-base.csv"
    dataset_copy.write_bytes(base_path.read_bytes())
    project_before, evidence_before = _files(tmp_path), _files(evidence)
    count = calls(first) + calls(second)
    assert label_call(tmp_path, PREPARE, request, mode)["result_status"] != "ok"
    for fault in ("destination", "queue", "base"):
        denied_request = copy.deepcopy(request)
        denied_request.update(scope)
        raw = denied_request["request"]
        if fault == "destination":
            raw["destination"] = str(evidence / "unauthorized-labels.csv")
        elif fault == "queue":
            raw["queue_database_path"] = str(database_copy)
        else:
            raw["base_snapshot"]["source_hashes"][0]["source_path"] = str(dataset_copy)
        assert label_call(tmp_path, PREPARE, denied_request, mode)["result_status"] != "ok"
    prepared = label_call(tmp_path, PREPARE, {**request, **scope}, mode)
    assert prepared["result_status"] == "ok", json.dumps(prepared)
    replay = prepared["result"]["replay_request"]
    assert prepared["result"]["preparation"]["collected_read_root"] == str(evidence)
    denied = copy.deepcopy(replay)
    denied.pop("collected_read_root")
    assert label_call(tmp_path, APPLY, denied, mode)["result_status"] != "ok"
    forged = copy.deepcopy(replay)
    forged["expected_preparation"]["collected_read_root"] = str(evidence / "second-evidence")
    forged["expected_preparation_sha256"] = sha(forged["expected_preparation"])
    assert label_call(tmp_path, APPLY, forged, mode)["result_status"] != "ok"
    assert _files(tmp_path) == project_before and _files(evidence) == evidence_before
    applied = label_call(tmp_path, APPLY, replay, mode)
    assert applied["result_status"] == "ok", json.dumps(applied)
    value = applied["result"]
    updated = value["dataset_update"]["updated_snapshot"]
    assert updated["row_count"] == 5 and updated["group_columns"] == [
        "reaction_edge_ref",
        "structure_identity_refs",
    ]
    assert "collected_read_root" not in value["feedback_request"]
    round_request = _round_request(value["feedback_request"], {"result": value})
    assert round_call(tmp_path, round_request, mode)["result_status"] != "ok"
    nested = copy.deepcopy(round_request)
    nested["feedback_request"].update(scope)
    assert round_call(tmp_path, nested, mode)["result_status"] != "ok"
    next_round = round_call(tmp_path, {**round_request, **scope}, mode)
    assert next_round["result_status"] == "ok", json.dumps(next_round)
    assert (
        next_round["result"]["training_preparation"]["input_preview"]["dataset_snapshot"] == updated
    )
    assert not next_round["result"]["training_executed"]
    # Scope is current call input, including in a fresh source process; the
    # saved feedback deliberately carries no read authority.
    process = start_mcp_server(
        "compute",
        env_overrides={
            "CHEM_COMPUTE_PROJECT_ROOT": str(tmp_path),
            "CHEM_COMPUTE_EXECUTION_MODE": mode,
            "CHEM_COMPUTE_EVIDENCE_ROOT": str(evidence),
            "CHEM_COMPUTE_AUTHORITY_DB": "",
            "PYTHONDONTWRITEBYTECODE": "1",
            "TMPDIR": str(tmp_path),
        },
    )
    try:
        initialize_mcp(process)
        for declared in (False, True):
            arguments = copy.deepcopy(next_round["result"]["replay_request"])
            if not declared:
                arguments.pop("collected_read_root")
            restored = call_mcp_tool(
                process,
                "chem_compute_call_tool",
                {
                    "server": "ml-train",
                    "tool": "ml_train_prepare_collected_next_round",
                    "execution_mode": mode,
                    "arguments": arguments,
                },
            )
            if declared:
                assert restored["result_status"] == "ok", json.dumps(restored)
                assert restored["result"] == next_round["result"]
            else:
                assert restored["result_status"] != "ok", restored
    finally:
        process.terminate()
        process.wait(timeout=15)
    project_after = _files(tmp_path)
    assert {
        k: v for k, v in project_after.items() if not k.startswith("new-labels/")
    } == project_before
    assert _files(evidence) == evidence_before
    assert calls(first) + calls(second) == count
    if lost_publication_reply != "ordinary":
        assert len(recovered) == 14
    (Path(first["energy_output"]) / "INCAR").write_bytes(b"changed input after completed feedback")
    drifted = _files(evidence)
    assert recover(first, {**first["energy_request"], **scope})["result_status"] != "ok"
    assert label_call(tmp_path, PREPARE, {**request, **scope}, mode)["result_status"] != "ok"
    assert _files(tmp_path) == project_after and _files(evidence) == drifted
