"""State assignment and budget logic consume trusted opaque engine receipts."""

from __future__ import annotations

import copy
import json
from datetime import UTC, datetime

import pytest
from chem_compute_core.durable_state import durable_state_payload_sha256 as sha

from chem_compute_campaign import compile_ml_candidate_state_plan
from chem_compute_core import DomainRef, QueueTaskRecord, QueueTaskSpec, QueueTaskState


@pytest.fixture
def case():
    roles = {
        "contract_version": "chem_compute_ml.candidate_label_identity.v1",
        "reaction_column": "reaction",
        "structure_columns": ["initial", "final"],
    }
    lineage = {
        "contract_version": "chem_compute_ml.prediction_provenance.v1",
        "dataset_ref": "dataset.fixture",
        "dataset_content_hash": "3" * 64,
        "dataset_validation_sha256": "4" * 64,
        "evaluation_receipt_sha256": "5" * 64,
        "feature_recipe_ref": "recipe.fixture",
        "feature_recipe_sha256": "6" * 64,
        "split_strategy_ref": "split.fixture",
        "group_columns": ["structure_group", "reaction_group"],
        "model_artifact_ref": "artifact.fixture.model",
        "model_artifact_sha256": "7" * 64,
        "model_family": "fixture-model",
        "model_output_contract_ref": "model.output.fixture",
        "training_profile_ref": "training.profile.fixture",
        "training_preview_ref": "training.preview.fixture",
        "training_determinism_key": "8" * 64,
        "training_evidence_ref": "evidence.training.fixture",
        "benchmark_id": "benchmark.fixture",
        "benchmark_payload_sha256": "9" * 64,
        "candidate_pool_ref": "pool.fixture",
        "source_refs": ["source.fixture"],
        "candidate_prediction_binding_required": True,
        "candidate_prediction_binding": {
            "contract_version": "chem_compute_ml.candidate_prediction_binding.v1",
            "receipt_sha256": "1" * 64,
            "prediction_artifact_ref": "artifact.fixture.prediction",
            "prediction_sha256": "a" * 64,
            "evaluation_receipt_sha256": "5" * 64,
            "feature_recipe_ref": "recipe.fixture",
            "feature_recipe_sha256": "6" * 64,
            "model_artifact_ref": "artifact.fixture.model",
            "model_artifact_sha256": "7" * 64,
            "inference_run_id": "inference.fixture",
            "inference_profile_ref": "inference.profile.fixture",
            "uncertainty_profile_ref": "uncertainty.profile.fixture",
            "label_identity_spec": roles,
            "candidate": {
                "candidate_ref": "candidate.fixture",
                "score": 0.7,
                "uncertainty": 0.1,
                "candidate_row_sha256": "2" * 64,
                "identity_refs": {"reaction": "reaction.fixture", "initial": "a", "final": "b"},
            },
        },
    }
    task = QueueTaskRecord(
        spec=QueueTaskSpec(
            task_id="campaign.fixture.ml-proposal.fixture",
            campaign_id="campaign.fixture",
            graph_id="graph.fixture",
            node_id="ml-proposal.fixture",
            engine_family="vasp",
            runner_profile_ref="runner.fixture",
            task_payload={
                "proposal_id": "proposal.fixture",
                "candidate_ref": "candidate.fixture",
                "selection_score": 0.7,
                "uncertainty": 0.1,
                "prediction_provenance": lineage,
                "prediction_provenance_sha256": sha(lineage),
            },
            authorization_ref=DomainRef(ref_type="authorization", ref_id="enqueue-only.fixture"),
            decision_package_ref=DomainRef(ref_type="preparation", ref_id="daily.fixture"),
            evidence_refs=("evidence.fixture",),
            depends_on_task_ids=("external.prerequisite",),
            enqueued_at=datetime(2026, 10, 29, tzinfo=UTC),
        ),
        state=QueueTaskState.PENDING,
        state_updated_at=datetime(2026, 10, 29, tzinfo=UTC),
    )
    resources = {
        "max_cpus": 1,
        "max_nodes": 1,
        "max_gpus": 0,
        "max_walltime_minutes": 2,
        "max_storage_gb": 0.5,
    }
    inputs = {
        k: {"render_receipt": {"opaque_fixture": k}, "receipt_sha256": sha({"opaque_fixture": k})}
        for k in ("a", "b")
    }
    preparation = {
        "schema_version": "chem.compute.ml.vasp-candidate-preparation.v1",
        "execution_mode": "assist",
        "task_id": task.spec.task_id,
        "task_sha256": sha(task.model_dump(mode="json")),
        "candidate_ref": "candidate.fixture",
        "proposal_id": "proposal.fixture",
        "prediction_provenance": lineage,
        "structure_inputs": inputs,
        "reaction_edge_ref": "reaction.fixture",
        "label_identity_spec": roles,
        "runner_dispatch_permitted": False,
        "filesystem_materialized": False,
        "qualification_ceiling": "engineering_validation",
    }
    return {
        "parent_task": task,
        "preparation": preparation,
        "state_assignments": {
            "state." + k: {"structure_identity_ref": k, "resource_hints": dict(resources)}
            for k in inputs
        },
        "resource_budget": {k: v * 2 for k, v in resources.items()},
        "preparation_validator": lambda _: copy.deepcopy(preparation),
    }


def test_core_specs_preserve_lineage_inputs_dependencies_and_authority_scope(case):
    before = copy.deepcopy(case["preparation"])
    plan = compile_ml_candidate_state_plan(**case)
    assert plan.preparation_sha256 == sha(before)
    assert not plan.runner_dispatch_permitted
    assert not plan.queue_mutation_performed
    assert plan.resource_totals == plan.resource_budget
    parent = case["parent_task"].spec
    for task in plan.task_specs:
        payload = task.task_payload
        assert payload["prediction_provenance"] == parent.task_payload["prediction_provenance"]
        assert payload["parent_task_id"] == parent.task_id
        assert payload["candidate_state_plan_id"] == plan.plan_id
        assert (
            payload["prepared_input"]
            == before["structure_inputs"][payload["structure_identity_ref"]]
        )
        assert task.depends_on_task_ids == ("external.prerequisite",)
        assert parent.task_id not in task.depends_on_task_ids
        assert task.authorization_ref == parent.authorization_ref
        assert task.enqueued_at == parent.enqueued_at
    # Mutating returned nested structures cannot alter source observations.
    plan.task_specs[0].task_payload["prediction_provenance"]["modified"] = True
    assert case["preparation"] == before
    assert "modified" not in parent.task_payload["prediction_provenance"]


def test_order_independent_json_round_trip(case):
    first = compile_ml_candidate_state_plan(**case).model_dump(mode="json")
    case["preparation"] = json.loads(json.dumps(case["preparation"]))
    case["state_assignments"] = dict(reversed(list(case["state_assignments"].items())))
    second = compile_ml_candidate_state_plan(**case).model_dump(mode="json")
    assert first == second


def test_model_binding_drift_is_rejected_during_state_plan_recovery(case):
    mutated = copy.deepcopy(case)
    parent_payload = mutated["parent_task"].spec.task_payload
    lineage = parent_payload["prediction_provenance"]
    lineage["model_artifact_ref"] = "artifact.forged.model"
    mutated["parent_task"] = mutated["parent_task"].model_copy(deep=True)
    mutated["parent_task"].spec.task_payload["prediction_provenance"] = lineage
    mutated["parent_task"].spec.task_payload["prediction_provenance_sha256"] = sha(lineage)
    mutated["preparation"] = copy.deepcopy(mutated["preparation"])
    mutated["preparation"]["prediction_provenance"] = lineage
    mutated["preparation"]["task_sha256"] = sha(mutated["parent_task"].model_dump(mode="json"))
    mutated["preparation_validator"] = lambda _: copy.deepcopy(mutated["preparation"])

    with pytest.raises(ValueError, match="model or feature binding mismatch"):
        compile_ml_candidate_state_plan(**mutated)


def test_decimal_storage_caps_do_not_reject_an_exact_budget(case):
    case["state_assignments"]["state.a"]["resource_hints"]["max_storage_gb"] = 0.1
    case["state_assignments"]["state.b"]["resource_hints"]["max_storage_gb"] = 0.2
    case["resource_budget"]["max_storage_gb"] = 0.3
    plan = compile_ml_candidate_state_plan(**case)
    assert plan.resource_totals.max_storage_gb == 0.3


def test_storage_sum_cannot_round_away_an_excess(case):
    case["state_assignments"]["state.a"]["resource_hints"]["max_storage_gb"] = 1e16
    case["resource_budget"]["max_storage_gb"] = 1e16
    with pytest.raises(ValueError, match="aggregate"):
        compile_ml_candidate_state_plan(**case)


@pytest.mark.parametrize(
    "change", ["missing", "duplicate", "extra", "blank", "untrimmed", "wrong_structure"]
)
def test_exact_explicit_state_coverage(case, change):
    states = case["state_assignments"]
    if change == "missing":
        states.pop("state.b")
    elif change == "duplicate":
        states["state.b"]["structure_identity_ref"] = "a"
    elif change == "extra":
        states["state.c"] = copy.deepcopy(states["state.a"])
    elif change in {"blank", "untrimmed"}:
        states[" " if change == "blank" else " state.a"] = states.pop("state.a")
    else:
        states["state.b"]["structure_identity_ref"] = "elsewhere"
    with pytest.raises(ValueError):
        compile_ml_candidate_state_plan(**case)


@pytest.mark.parametrize(
    "field", ["max_cpus", "max_nodes", "max_gpus", "max_walltime_minutes", "max_storage_gb"]
)
def test_no_silent_budget_multiplication(case, field):
    case["state_assignments"]["state.a"]["resource_hints"][field] = 3
    with pytest.raises(ValueError, match="aggregate"):
        compile_ml_candidate_state_plan(**case)


@pytest.mark.parametrize("value", [True, "2", -1, None, float("inf"), float("nan")])
@pytest.mark.parametrize("target", ["state", "budget"])
def test_resource_caps_are_explicit_strict_and_finite(case, value, target):
    resources = (
        case["resource_budget"]
        if target == "budget"
        else case["state_assignments"]["state.a"]["resource_hints"]
    )
    resources["max_cpus"] = value
    with pytest.raises(ValueError):
        compile_ml_candidate_state_plan(**case)


@pytest.mark.parametrize("target", ["state", "budget"])
def test_incomplete_resource_caps_are_not_filled_from_parent(case, target):
    resources = (
        case["resource_budget"]
        if target == "budget"
        else case["state_assignments"]["state.a"]["resource_hints"]
    )
    resources.pop("max_nodes")
    with pytest.raises(ValueError):
        compile_ml_candidate_state_plan(**case)


@pytest.mark.parametrize("change", ["none", "false", "drift", "mutation"])
def test_trusted_revalidation_is_required_and_cannot_repair_preparation(case, change):
    if change == "none":
        case["preparation_validator"] = None
    elif change == "false":
        case["preparation_validator"] = False
    elif change == "drift":
        case["preparation_validator"] = lambda _: {"different": True}
    else:

        def mutate(payload):
            payload["candidate_ref"] = "other"
            return payload

        case["preparation_validator"] = mutate
    with pytest.raises(ValueError):
        compile_ml_candidate_state_plan(**case)


@pytest.mark.parametrize(
    "change",
    [
        "task",
        "candidate",
        "proposal",
        "mode",
        "lineage",
        "roles",
        "input_hash",
        "input_extra",
        "dispatch",
        "materialized",
    ],
)
def test_preparation_must_match_current_task_and_complete_receipts(case, change):
    data = case["preparation"]
    if change in {"task", "candidate", "proposal"}:
        data[
            {"task": "task_sha256", "candidate": "candidate_ref", "proposal": "proposal_id"}[change]
        ] = "other"
    elif change == "mode":
        data["execution_mode"] = "controlled"
    elif change == "lineage":
        data["prediction_provenance"] = {"forged": True}
    elif change == "roles":
        data["label_identity_spec"] = {}
    elif change == "input_hash":
        data["structure_inputs"]["a"]["receipt_sha256"] = "0" * 64
    elif change == "input_extra":
        data["structure_inputs"]["a"]["extra"] = True
    elif change == "dispatch":
        data["runner_dispatch_permitted"] = True
    else:
        data["filesystem_materialized"] = True
    with pytest.raises(ValueError):
        compile_ml_candidate_state_plan(**case)


@pytest.mark.parametrize("change", ["state", "claim", "run", "evidence", "engine"])
def test_parent_that_started_execution_cannot_be_expanded(case, change):
    parent = case["parent_task"]
    changes = {
        "state": {"state": QueueTaskState.COMPLETED},
        "claim": {"dispatch_claim_id": "claim"},
        "run": {"run_id": "run"},
        "evidence": {"produced_evidence_refs": ("output",)},
    }
    if change == "engine":
        parent = parent.model_copy(
            update={"spec": parent.spec.model_copy(update={"engine_family": "md"})}
        )
    else:
        parent = parent.model_copy(update=changes[change])
    case["parent_task"] = parent
    case["preparation"]["task_sha256"] = sha(parent.model_dump(mode="json"))
    with pytest.raises(ValueError):
        compile_ml_candidate_state_plan(**case)
