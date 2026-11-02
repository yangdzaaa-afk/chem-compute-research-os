"""Synthetic original queue/archives/materializations close the label preparation loop."""

import copy
import csv
import io
import json
import runpy
from pathlib import Path

import pytest
from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from test_fixed_state_artifact_materialization_mcp import _materialized_energy_case, calls
from test_materialized_state_collection_mcp import accepted_case as accepted_case
from test_materialized_state_collection_mcp import bound_case as bound_case
from test_materialized_state_collection_mcp import energy_request, recover
from test_materialized_state_collection_mcp import lease_context as lease_context
from test_materialized_state_collection_mcp import project_authority_case as project_authority_case
from test_materialized_state_collection_mcp import publication_case as publication_case
from test_materialized_state_collection_mcp import queued_publication as queued_publication
from test_materialized_state_collection_mcp import reconciliation_case as reconciliation_case
from test_ml_candidate_predictions_mcp import FIXTURE
from test_ml_collected_label_update_mcp import APPLY, PREPARE, _next_round
from test_ml_feedback_mcp import _files
from test_ml_label_update_mcp import _call
from test_ml_state_collection_mcp import _review
from test_ml_vasp_preparation_mcp import preparation_case as original_preparation_case

import chem_compute_ml as ml
from chem_compute_vasp import modeling


@pytest.fixture
def electrochemical_candidate(monkeypatch):
    original = FIXTURE["_label_identity_case"]
    training_helpers = FIXTURE["HELPERS"]["HELPERS"]
    original_training = training_helpers["training_payload"]
    context = {}

    def training_payload(preview):
        payload = original_training(preview)
        recipe = context["base"].feature_recipe
        payload["model_output_contract"].update(
            target_column=recipe.target_column, feature_columns=list(recipe.feature_columns)
        )
        return payload

    def candidate(project):
        request, predictions, daily = original(project)
        helpers = FIXTURE["HELPERS"]
        electrochem = runpy.run_path(
            str(Path(__file__).parents[2] / "chem_compute_ml/tests/test_electrochemical_dataset.py")
        )
        rows = [electrochem["_row"](f"edge.base.{i}") for i in range(4)]
        rows[2]["split"], rows[3]["split"] = "validation", "test"
        freeze = electrochem["_request"](project, rows)
        freeze = freeze.model_copy(
            update={
                "split_strategy": freeze.split_strategy.model_copy(
                    update={"group_columns": ("reaction_edge_ref", "structure_identity_refs")}
                )
            }
        )
        base = ml.freeze_dataset_snapshot(freeze)
        recipe = base.feature_recipe
        evaluation_request = request["evaluation_receipt"]["request"]
        evaluation_request["dataset_snapshot"] = base.model_dump(mode="json")
        path = Path(evaluation_request["prediction_artifact"]["uri"])
        evaluation_payload = json.loads(path.read_text())
        lineage = dict(
            dataset_ref=base.dataset_id,
            dataset_content_hash=base.content_hash,
            dataset_validation_sha256=sha(base.model_dump(mode="json")),
            feature_recipe_ref=recipe.recipe_id,
            feature_recipe_sha256=sha(recipe.model_dump(mode="json")),
            target_column=recipe.target_column,
        )
        evaluation_payload.update(
            **lineage,
            predictions=[
                {"row_sha256": sha(row), "prediction": float(row[recipe.target_column]) + 0.5}
                for row in csv.DictReader(io.StringIO(Path(freeze.source_path).read_text()))
                if row["split"] == "validation"
            ],
        )
        helpers["_rewrite"](evaluation_request, evaluation_payload)
        evaluation = helpers["_evaluate"](evaluation_request)
        request["evaluation_receipt"] = evaluation.model_dump(mode="json")
        predictions.update(**lineage, evaluation_receipt_sha256=evaluation.receipt_sha256)
        pool = Path(request["pool_artifact"]["uri"])
        pool_rows = list(csv.DictReader(io.StringIO(pool.read_text())))
        for row in pool_rows:
            for name in recipe.feature_columns:
                row.setdefault(name, "0")
        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=list(pool_rows[0]))
        writer.writeheader()
        writer.writerows(pool_rows)
        pool.write_text(buffer.getvalue())
        daily.update(
            dataset_snapshot=base.model_dump(mode="json"),
            target_spec={"column": recipe.target_column},
            feature_spec={"columns": list(recipe.feature_columns)},
            split_spec=base.split_spec,
        )
        context["base"] = base
        return request, predictions, daily

    monkeypatch.setitem(FIXTURE, "_label_identity_case", candidate)
    monkeypatch.setitem(training_helpers, "training_payload", training_payload)
    return context


@pytest.fixture
def preparation_case(tmp_path, monkeypatch, request, electrochemical_candidate):
    value = original_preparation_case.__wrapped__(tmp_path, monkeypatch, request)
    for source in value["structure_requests"].values():
        source["method_profile"]["profile_id"] = "method.surface.v1"
    return value


def _materialized_pair(
    tmp_path,
    monkeypatch,
    reconciliation_case,
    queued_publication,
    lease_context,
    *,
    second_evidence=None,
):
    first = _materialized_energy_case(reconciliation_case)
    publication = copy.deepcopy(queued_publication)
    specs = publication["admission_request"]["plan_request"]["expected_plan"]["task_specs"]
    other = next(s for s in specs if s["task_id"] != publication["task_id"])
    publication.update(
        task_id=other["task_id"],
        task_spec_sha256=sha(other),
        workdir=str(tmp_path / "published-second"),
    )
    # One original candidate/queue, isolated records for each synthetic original run.
    authorization, args = lease_context
    evidence = second_evidence or tmp_path / "second-evidence"
    evidence.mkdir()
    args = {**args, "evidence_root": str(evidence)}
    args.pop("project_lease_path", None)
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence))
    bound = bound_case.__wrapped__(tmp_path, publication)
    authority = project_authority_case.__wrapped__(
        tmp_path, monkeypatch, bound, (authorization, args)
    )
    accepted = accepted_case.__wrapped__(tmp_path, authority)
    from test_fixed_state_reconciliation_mcp import reconciliation_case as reconcile_fixture

    second = _materialized_energy_case(
        reconcile_fixture.__wrapped__(tmp_path, monkeypatch, accepted)
    )
    return first, second


def _collected_update_request(project, first, receipts, base):
    reaction = modeling.ElectrochemicalReactionRequest(
        reservoir_convention={"potential_scale": "RHE", "potential_reference_scale": "RHE"},
        request_id="request.original.materialized",
        edge_ref="reaction.A",
        stoichiometry={receipts[0].state.state_ref: -1.0, receipts[1].state.state_ref: 1.0},
        states=tuple(r.state for r in receipts),
        method_profile_ref=receipts[0].request.method_profile_ref,
        reference_state_refs=receipts[0].request.reference_state_refs,
        potential_reference_ref="reference.rhe.v1",
        ph_reference_ref="reference.ph.v1",
    )
    return {
        "request": {
            "queue_database_path": first["base"]["base"]["request"]["admission_request"][
                "plan_request"
            ]["preparation_request"]["queue_database_path"],
            "round_id": "round.original.materialized",
            "campaign_id": first["base"]["spec"].campaign_id,
            "graph_id": first["base"]["spec"].graph_id,
            "base_snapshot": base.model_dump(mode="json"),
            "dataset_id": "dataset.original.materialized.next",
            "destination": str(project / "new-labels" / "labels.csv"),
            "collected_reactions": [
                {
                    "request": reaction.model_dump(mode="json"),
                    "energy_receipts": [r.model_dump(mode="json") for r in receipts],
                }
            ],
            "reaction_task_bindings": {reaction.request_id: receipts[0].request.task_id},
            "label_splits": {reaction.request_id: "train"},
        }
    }


@pytest.mark.parametrize("preparation_case", ["assist", "reproducible"], indirect=True)
@pytest.mark.parametrize("lost_publication_reply", [False, True], ids=["ordinary", "reconciled"])
def test_original_materializations_reach_labels_freeze_and_next_round(
    tmp_path,
    monkeypatch,
    reconciliation_case,
    queued_publication,
    lease_context,
    electrochemical_candidate,
    lost_publication_reply,
):
    recovered = []
    if lost_publication_reply:
        from test_fixed_state_materialization_reconciliation_mcp import recover_publications

        recovered = recover_publications(monkeypatch)
    first, second = _materialized_pair(
        tmp_path, monkeypatch, reconciliation_case, queued_publication, lease_context
    )
    mode = first["base"]["base"]["mode"]
    receipts = []
    for c in (first, second):
        c["energy_request"] = energy_request(c)
        c["energy_request"]["energy_selection"]["reference_state_refs"] = ["reference.che.v1"]
        result = recover(c)
        assert result["result_status"] == "ok", result
        # Explicit independent synthetic reviews; the recovery tool never creates them.
        receipts.append(
            modeling.bind_vasp_collected_energy_state(_review(result["result"]["source"]))
        )
        assert not result["result"]["review_gates_created"]
    assert len({r.request.run_id for r in receipts}) == 2
    request = _collected_update_request(
        tmp_path, first, receipts, electrochemical_candidate["base"]
    )
    snapshot = _files(tmp_path)
    count = calls(first) + calls(second)
    prepared = _call(tmp_path, PREPARE, request, mode)
    assert prepared["result_status"] == "ok", json.dumps(prepared, ensure_ascii=False)
    assert _files(tmp_path) == snapshot
    applied = _call(tmp_path, APPLY, prepared["result"]["replay_request"], mode)
    assert applied["result_status"] == "ok", json.dumps(applied, ensure_ascii=False)
    result = applied["result"]
    after_update = _files(tmp_path)
    assert {k: v for k, v in after_update.items() if not k.startswith("new-labels/")} == snapshot
    assert result["dataset_materialized"] and result["feedback_verified"]
    assert len(result["plan"]["result_bindings"][0]["prepared_state_task_bindings"]) == 2
    updated = result["dataset_update"]["updated_snapshot"]
    assert updated["group_columns"] == ["reaction_edge_ref", "structure_identity_refs"]
    assert updated["row_count"] == 5
    next_round = _next_round(tmp_path, result, mode)
    assert next_round["result_status"] == "ok", next_round
    assert (
        next_round["result"]["training_preparation"]["input_preview"]["dataset_snapshot"] == updated
    )
    assert not next_round["result"]["training_executed"]
    assert not result["queue_mutation_performed"] and not result["runner_dispatch_permitted"]
    assert _files(tmp_path) == after_update
    assert calls(first) + calls(second) == count
    if lost_publication_reply:
        assert len(recovered) == 14  # Both original states, all seven files, full composites.
