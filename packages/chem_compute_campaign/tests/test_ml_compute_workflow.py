"""Finite ML wiring tests; domain replies below are control-flow fixtures."""

from __future__ import annotations

from dataclasses import replace

import pytest
from chem_compute_campaign.workflow_recipe_registry import (
    WorkflowStepInvocation,
    default_workflow_recipe_registry,
)
from chem_compute_core.workflow_envelope import NextStageHandoff, output_refs_sha256

from chem_compute_campaign import ml_compute_workflow as workflow


def invocation(tmp_path, stage, config, **kwargs):
    recipe, _ = workflow.registered_ml_compute_workflow()
    return WorkflowStepInvocation(
        workflow_id="fixture.ml.workflow",
        recipe_id=recipe.recipe_id,
        stage=next(item for item in recipe.stages if item.stage_id == stage),
        attempt_id="fixture.attempt." + stage,
        project_root=str(tmp_path),
        arguments={"request": config, **kwargs},
    )


def test_hash_bound_freeze_output_feeds_inputs_and_forces_real_project(tmp_path, monkeypatch):
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(tmp_path / "evidence"))
    config = {"ranking": {"top_k": 1}, "dataset": {"dataset_id": "fixture"}, "input_request": {}}
    calls = []

    def invoke(tool, args):
        calls.append((tool, args))
        if args["tool"] == "ml_data_freeze_dataset":
            return {
                "call_status": "ok",
                "result": {
                    "status": "ok",
                    "snapshot": {"fixture": "frozen"},
                    "split_spec": {"seed": 17},
                },
            }
        assert args["arguments"]["request"]["dataset_snapshot"] == {"fixture": "frozen"}
        assert args["arguments"]["request"]["split_spec"] == {"seed": 17}
        assert args["arguments"]["project_root"] == str(tmp_path)
        return {"call_status": "ok", "result": {"status": "ok", "preview": {"fixture": "inputs"}}}

    first = invocation(tmp_path, "freeze", config)
    receipt = workflow._advance(first, invoke)
    assert receipt.state == "completed" and receipt.backend == "local"
    assert receipt.scientific_qualification_passed is False
    handoff = NextStageHandoff(
        workflow_id=first.workflow_id,
        recipe_id=first.recipe_id,
        next_stage="prepare-inputs",
        next_tool="chem_compute_call_tool",
        input_refs=receipt.output_refs,
        input_hash=output_refs_sha256(receipt.output_refs),
        predecessor_refs=(receipt.receipt_ref,),
        side_effect_level="local_write",
    )
    second = replace(
        invocation(
            tmp_path,
            "prepare-inputs",
            config,
            previous=receipt.output_refs[0].model_dump(mode="json"),
        ),
        handoffs=(handoff,),
    )
    result = workflow._advance(second, invoke)
    assert result.input_refs == receipt.output_refs
    assert len(calls) == 2
    assert result.output_collected and result.integrity_passed

    # A different request cannot consume an otherwise valid frozen output.
    changed = replace(
        second,
        arguments={**second.arguments, "request": {**config, "dataset": {"dataset_id": "changed"}}},
    )
    with pytest.raises(ValueError, match="request_changed"):
        workflow._advance(changed, invoke)
    from chem_compute_core.local_engine_files import local_reference_path

    path = local_reference_path(receipt.output_refs[0].ref_id)
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(ValueError, match="predecessor_hash_mismatch"):
        workflow._advance(second, invoke)
    assert len(calls) == 2


@pytest.mark.parametrize("status", ["failed", "cancelled", "unknown", "waiting"])
def test_failed_domain_never_creates_success_output(tmp_path, monkeypatch, status):
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(tmp_path / "evidence"))
    config = {"ranking": {"top_k": 1}, "dataset": {}}
    with pytest.raises(ValueError, match="workflow_ml_domain_blocked"):
        workflow._advance(
            invocation(tmp_path, "freeze", config),
            lambda *_: {"call_status": "ok", "result": {"status": status}},
        )
    directory = next((tmp_path / ".chem-compute" / "ml-recipe").iterdir())
    assert (directory / "freeze.response.json").exists()
    assert not (directory / "freeze.json").exists()


def test_authorization_is_explicit_and_preserves_caps_and_command():
    config = {"compute_authorized": False}
    with pytest.raises(ValueError, match="explicit_compute_authorization_required"):
        workflow._authority(config, profile="fixture.profile")
    config.update(
        compute_authorized=True,
        authorization_ref="fixture.user.authorization",
        authorization_expires_at="2099-01-01T00:00:00Z",
        resource_limits={"max_cpus": 1},
    )
    ticket = workflow._authority(
        config, profile="fixture.profile", commands=["fixed worker command"]
    )
    assert ticket["resource_limits"] == config["resource_limits"]
    assert ticket["allowed_commands"] == ["fixed worker command"]
    assert ticket["allowed_actions"] == ["run.execute"]
    assert ticket["runner_profile_refs"] == ["fixture.profile"]


def rank_context(tmp_path):
    handoff = {
        "handoff": {
            "training_preview": {
                "model_output_contract": {"observed": True},
                "metric_results": {"mae": 0.5},
            },
            "request": {"validation_receipt": {"evaluation": {"fixture": "evaluation"}}},
        }
    }
    raw = workflow._bytes(handoff)
    path = tmp_path / "handoff.json"
    path.write_bytes(raw)
    imported = {"request": {"candidate_pool_ref": "fixture.pool"}}
    return {
        "evaluate": {
            "publication": {"receipt_path": str(path), "receipt_sha256": workflow._digest(raw)}
        },
        "import-predictions": {
            "receipt": imported,
            "benchmark_payload": {"fixture": "derived benchmark"},
        },
        "training-manifest": {
            "manifest": {"request": {"training_preparation": {"request_id": "fixture.training"}}}
        },
    }


@pytest.mark.parametrize(
    "override", [None, "benchmark_payload", "candidate_predictions", "training_preview"]
)
def test_rank_consumes_actual_import_response_and_rejects_manual_scores(
    tmp_path, monkeypatch, override
):
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(tmp_path))
    directory = tmp_path / ".chem-compute" / "ml-recipe" / workflow._digest(b"fixture.ml.workflow")
    directory.mkdir(parents=True)
    context = rank_context(tmp_path)
    config = {"ranking": {"top_k": 1}}
    if override:
        config["ranking"][override] = {"fixture": "caller score"}
    calls = []

    def invoke(tool, args):
        calls.append(args)
        request = args["arguments"]["request"]
        assert request["candidate_predictions"] == context["import-predictions"]["receipt"]
        assert request["benchmark_payload"] == context["import-predictions"]["benchmark_payload"]
        assert args["arguments"]["evaluation_request"]["prediction_evaluation"] == {
            "fixture": "evaluation"
        }
        return {"call_status": "ok", "result": {"status": "ok", "snapshot": {}}}

    if override:
        with pytest.raises(ValueError, match="scores_are_predecessor_outputs"):
            workflow._execute_stage(
                invocation(tmp_path, "rank", config), invoke, config, context, tmp_path
            )
        assert not calls
    else:
        result = workflow._execute_stage(
            invocation(tmp_path, "rank", config), invoke, config, context, tmp_path
        )
        assert result["ranking_request"]["request"]["candidate_pool_ref"] == "fixture.pool"


def test_selected_candidate_keeps_all_structure_roles_and_only_its_states(tmp_path, monkeypatch):
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(tmp_path))
    roles = {"reactant": "structure.r", "product": "structure.p", "ts": "structure.ts"}
    imported = {
        "request": {"label_identity_spec": {"structure_columns": list(roles)}},
        "candidate_scores": [{"candidate_ref": "selected", "identity_refs": roles}],
    }
    config = {
        "candidate_queue": {"queue_database_path": str(tmp_path / "queue.sqlite")},
        "structure_requests": {ref: {"fixture": ref} for ref in (*roles.values(), "other")},
        "state_assignments": {
            ref: {"structure_identity_ref": ref} for ref in (*roles.values(), "other")
        },
        "state_resource_budget": {"max_cpus": 1},
    }
    context = {
        "rank": {
            "snapshot": {
                "request": {"candidate_predictions": imported},
                "bridge": {"campaign_task_proposals": [{"candidate_ref": "selected"}]},
            },
            "snapshot_sha256": "a" * 64,
        },
        "enqueue-candidate": {
            "task": {"spec": {"task_id": "selected.task"}},
            "task_sha256": "b" * 64,
        },
    }
    calls = []

    def invoke(tool, args):
        calls.append(args)
        request = args["arguments"]
        if args["tool"] == "ml_train_prepare_vasp_candidate":
            assert set(request["structure_requests"]) == set(roles.values())
            return {
                "call_status": "ok",
                "result": {
                    "status": "ok",
                    "replay_request": {},
                    "preparation": {"structure_inputs": request["structure_requests"]},
                },
            }
        assert set(request["state_assignments"]) == set(roles.values())
        return {"call_status": "ok", "result": {"status": "ok"}}

    context["prepare-vasp"] = workflow._execute_stage(
        invocation(tmp_path, "prepare-vasp", config), invoke, config, context, tmp_path
    )
    workflow._execute_stage(
        invocation(tmp_path, "plan-states", config), invoke, config, context, tmp_path
    )
    assert len(calls) == 2


def test_registered_recipe_is_finite_and_uses_original_router():
    registry = default_workflow_recipe_registry()
    recipe = registry.recipe(workflow.RECIPE_ID, mode="execute")
    assert [stage.stage_id for stage in recipe.stages] == list(workflow._STAGES)
    assert all(stage.tool_name == "chem_compute_call_tool" for stage in recipe.stages)
    assert recipe.stages[-1].stage_id == "enqueue-states"
    assert not any(stage.stage_id == "submit" for stage in recipe.stages)
