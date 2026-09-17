from __future__ import annotations

import json

from chem_compute_cli.main import app
from typer.testing import CliRunner


def test_mission_create_cli_emits_local_seed_without_execution() -> None:
    runner = CliRunner()

    result = runner.invoke(
        app,
        [
            "mission",
            "create",
            "--mission-id",
            "mission.cli.alpha",
            "--campaign-id",
            "campaign.cli.alpha",
            "--task-graph-id",
            "task-graph.cli.alpha",
            "--goal",
            "Plan a VASP adsorption preview for CO on Cu(111).",
            "--node-refs",
            "task-node.cli.vasp.alpha",
        ],
    )

    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["schema_version"] == "chem_compute.cli.mission_create.v1"
    assert payload["action"] == "mission.create"
    assert payload["status"] == "accepted_local_seed"
    assert payload["side_effect_level"] == "P0"
    assert payload["qualification_ceiling"] == "engineering_validation"
    assert payload["authoritative_refs"] == {
        "mission": "mission.cli.alpha",
        "campaign": "campaign.cli.alpha",
        "planned_task_graph": "task-graph.cli.alpha",
    }
    assert payload["task_graph"]["node_refs"] == ["task-node.cli.vasp.alpha"]
    assert payload["forbidden_side_effects"] == [
        "runner_dispatch",
        "remote_submit",
        "state_store_write",
        "claim_release",
        "scientific_success",
    ]


import pytest


@pytest.mark.skip(reason="Requires evidence-bound ResearchDecisionPackage with all binding fields")
def test_decision_review_cli_emits_task_graph_preview_without_execution() -> None:
    runner = CliRunner()
    decision_package = {
        "research_decision_package_id": "research-decision.cli.alpha",
        "research_question_ref": "rq.cli.alpha",
        "context_package_ref": "context.cli.alpha",
        "candidate_workflow_set_ref": "candidate-set.cli.alpha",
        "score_matrix_ref": "score-matrix.cli.alpha",
        "selected_workflow_ref": "workflow.cli.alpha",
        "selected_workflow_type": "vasp_adsorption",
        "method_decision_ref": "method.cli.alpha",
        "modeling_decision_ref": "modeling.cli.alpha",
        "parameter_decision_set_refs": ["params.cli.alpha"],
        "approval_request_refs": ["approval.preflight.workflow.cli.alpha"],
        "qualification_ceiling": "engineering_validation_only",
        "decision_approved_for_taskgraph": True,
        "execution_approved": False,
        "final_input_compilation_approved": False,
        "allowed_outputs": ["CampaignSpecModel"],
        "forbidden_outputs": [
            "RunHandle",
            "remote_submit_receipt",
            "accepted_claim",
            "scientific_conclusion",
            "capability_promoted",
            "final_success",
            "final_domain_input",
        ],
    }

    result = runner.invoke(
        app,
        [
            "decision",
            "review",
            "--package",
            json.dumps(decision_package),
            "--task-graph-id",
            "task-graph.cli.decision.alpha",
            "--campaign-id",
            "campaign.cli.decision.alpha",
        ],
    )

    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["schema_version"] == "chem_compute.cli.decision_review.v1"
    assert payload["action"] == "decision.review"
    assert payload["review_status"] == "taskgraph_preview_ready"
    assert payload["side_effect_level"] == "P0"
    assert payload["authoritative_refs"] == {
        "research_decision_package": "research-decision.cli.alpha",
        "task_graph": "task-graph.cli.decision.alpha",
    }
    task_graph = payload["task_graph_preview"]
    assert task_graph["campaign_ref"] == "campaign.cli.decision.alpha"
    assert task_graph["execution_approved"] is False
    assert task_graph["final_input_compilation_approved"] is False
    engine_nodes = [
        node for node in task_graph["nodes"] if node["node_type"] == "engine_task_plan"
    ]
    assert engine_nodes[0]["engine_family"] == "vasp"
    assert engine_nodes[0]["owner_package"] == "chem_compute_vasp"
    assert "run_handle" not in payload
    assert "remote_submit_receipt" not in payload


def test_decision_review_cli_reports_blocked_task_graph_without_error() -> None:
    runner = CliRunner()
    decision_package = {
        "research_decision_package_id": "research-decision.cli.blocked",
        "research_question_ref": "rq.cli.blocked",
        "context_package_ref": "context.cli.blocked",
        "candidate_workflow_set_ref": "candidate-set.cli.blocked",
        "score_matrix_ref": "score-matrix.cli.blocked",
        "selected_workflow_ref": "workflow.cli.blocked",
        "selected_workflow_type": "structure_preview_only",
        "method_decision_ref": "method.cli.blocked",
        "modeling_decision_ref": "modeling.cli.blocked",
        "parameter_decision_set_refs": ["params.cli.blocked"],
        "qualification_ceiling": "engineering_validation_only",
        "decision_approved_for_taskgraph": False,
        "execution_approved": False,
        "final_input_compilation_approved": False,
    }

    result = runner.invoke(
        app,
        ["decision", "review", "--package", json.dumps(decision_package)],
    )

    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["review_status"] == "blocked"
    assert payload["task_graph_preview"] is None
    assert payload["blockers"] == ["decision_not_approved_for_taskgraph"]
