from __future__ import annotations

import pytest
from chem_compute_campaign.task_graph import CampaignDagNodeSpec

from chem_compute_campaign import (
    CampaignDagScheduleStatus,
    CampaignMultiEngineDryRunRequest,
    orchestrate_multi_engine_campaign_dry_run,
)

FORBIDDEN_OUTPUT_FIELDS = {
    "run_handle",
    "remote_submit_receipt",
    "accepted_claim",
    "scientific_conclusion",
    "capability_promoted",
    "final_success",
}


def test_multi_engine_campaign_dry_run_emits_reportable_evidence_refs() -> None:
    receipt = orchestrate_multi_engine_campaign_dry_run(
        CampaignMultiEngineDryRunRequest(
            campaign_id="campaign.multi-engine.dry-run",
            research_decision_package_ref="research-decision.multi-engine.001",
            task_graph_ref="task-graph.multi-engine.001",
            selected_workflow_ref="workflow.multi-engine.001",
            nodes=(
                _node(
                    "vasp_relax",
                    "vasp",
                    evidence_output_refs=("evidence.expected.vasp.relax",),
                ),
                _node(
                    "gaussian_ts",
                    "gaussian",
                    depends_on=("vasp_relax",),
                    evidence_output_refs=("evidence.expected.gaussian.ts",),
                ),
            ),
        )
    )

    assert receipt.schedule.status == CampaignDagScheduleStatus.COMPLETED
    assert receipt.workflow_graph.graph_id == "task-graph.multi-engine.001"
    assert [node.node_id for node in receipt.workflow_graph.nodes] == [
        "vasp_relax",
        "gaussian_ts",
    ]
    assert receipt.workflow_graph.nodes[1].depends_on == ["vasp_relax"]
    assert receipt.engine_family_order == ("vasp", "gaussian")
    assert receipt.engine_package_refs == (
        "chem_compute_vasp",
        "chem_compute_gaussian",
    )
    assert receipt.reportable_evidence_refs == (
        "evidence.campaign.multi-engine.dry-run.vasp_relax.dry_run",
        "evidence.campaign.multi-engine.dry-run.gaussian_ts.dry_run",
        "evidence.campaign.multi-engine.dry-run.report",
    )
    assert [item.node_id for item in receipt.node_evidence] == [
        "vasp_relax",
        "gaussian_ts",
    ]
    assert receipt.node_evidence[0].expected_evidence_refs == (
        "evidence.expected.vasp.relax",
    )
    assert receipt.dispatch_approved is False
    assert receipt.real_compute_approved is False
    assert receipt.persistent_writes_approved is False
    assert receipt.claim_release_allowed is False
    assert FORBIDDEN_OUTPUT_FIELDS.isdisjoint(receipt.model_dump())


def test_multi_engine_campaign_dry_run_requires_at_least_two_engine_families() -> None:
    with pytest.raises(ValueError, match="at least two engine families"):
        CampaignMultiEngineDryRunRequest(
            campaign_id="campaign.single-engine.dry-run",
            research_decision_package_ref="research-decision.single-engine.001",
            task_graph_ref="task-graph.single-engine.001",
            selected_workflow_ref="workflow.single-engine.001",
            nodes=(
                _node("vasp_relax", "vasp"),
                _node("vasp_static", "vasp", depends_on=("vasp_relax",)),
            ),
        )


def test_multi_engine_campaign_dry_run_requires_node_evidence_outputs() -> None:
    with pytest.raises(ValueError, match="evidence_output_refs"):
        CampaignMultiEngineDryRunRequest(
            campaign_id="campaign.missing-evidence.dry-run",
            research_decision_package_ref="research-decision.missing-evidence.001",
            task_graph_ref="task-graph.missing-evidence.001",
            selected_workflow_ref="workflow.missing-evidence.001",
            nodes=(
                _node("vasp_relax", "vasp", evidence_output_refs=()),
                _node("gaussian_ts", "gaussian", depends_on=("vasp_relax",)),
            ),
        )


def _node(
    node_id: str,
    engine_family: str,
    *,
    depends_on: tuple[str, ...] = (),
    evidence_output_refs: tuple[str, ...] = ("evidence.expected",),
) -> CampaignDagNodeSpec:
    owner_package = (
        "chem_compute_md" if engine_family == "md" else f"chem_compute_{engine_family}"
    )
    return CampaignDagNodeSpec(
        node_id=node_id,
        engine_family=engine_family,
        owner_package=owner_package,
        node_type="engine_task_plan",
        task_ref_id=f"task.{node_id}",
        task_ref_type="domain_task_plan",
        depends_on=depends_on,
        evidence_output_refs=evidence_output_refs,
    )
