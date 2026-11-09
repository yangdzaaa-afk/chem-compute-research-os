from __future__ import annotations

from chem_compute_core.contracts import WorkflowGraph
from chem_compute_core.recovery_receipts import build_completion_output_receipt
from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_campaign.task_graph import (
    CampaignDagNodeResult,
    CampaignDagNodeSpec,
    CampaignDagNodeState,
    CampaignDagSchedule,
    CampaignDagScheduleStatus,
    schedule_multi_engine_campaign_dag,
)


class CampaignMultiEngineDryRunRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    campaign_id: str = Field(min_length=1)
    research_decision_package_ref: str = Field(min_length=1)
    task_graph_ref: str = Field(min_length=1)
    selected_workflow_ref: str = Field(min_length=1)
    nodes: tuple[CampaignDagNodeSpec, ...] = Field(min_length=2)
    qualification_ceiling: str = "engineering_validation_only"

    @model_validator(mode="after")
    def validate_multi_engine_request(self) -> CampaignMultiEngineDryRunRequest:
        engine_families = {node.engine_family for node in self.nodes}
        if len(engine_families) < 2:
            raise ValueError("multi-engine campaign dry-run requires at least two engine families")
        for node in self.nodes:
            if not node.evidence_output_refs:
                raise ValueError("multi-engine dry-run nodes require evidence_output_refs")
        return self


class CampaignMultiEngineNodeEvidence(BaseModel):
    model_config = ConfigDict(frozen=True)

    node_id: str = Field(min_length=1)
    engine_family: str = Field(min_length=1)
    owner_package: str = Field(min_length=1)
    task_ref_id: str = Field(min_length=1)
    task_ref_type: str = Field(min_length=1)
    expected_evidence_refs: tuple[str, ...] = Field(min_length=1)
    emitted_evidence_ref: str = Field(min_length=1)
    qualification_ceiling: str = "engineering_validation_only"


class CampaignMultiEngineDryRunReceipt(BaseModel):
    model_config = ConfigDict(frozen=True)

    campaign_id: str = Field(min_length=1)
    research_decision_package_ref: str = Field(min_length=1)
    task_graph_ref: str = Field(min_length=1)
    selected_workflow_ref: str = Field(min_length=1)
    schedule: CampaignDagSchedule
    workflow_graph: WorkflowGraph
    node_evidence: tuple[CampaignMultiEngineNodeEvidence, ...] = Field(min_length=2)
    engine_family_order: tuple[str, ...] = Field(min_length=2)
    engine_package_refs: tuple[str, ...] = Field(min_length=2)
    reportable_evidence_refs: tuple[str, ...] = Field(min_length=3)
    qualification_ceiling: str = "engineering_validation_only"
    dispatch_approved: bool = False
    real_compute_approved: bool = False
    persistent_writes_approved: bool = False
    claim_release_allowed: bool = False

    @model_validator(mode="after")
    def validate_dry_run_boundaries(self) -> CampaignMultiEngineDryRunReceipt:
        if self.schedule.status != CampaignDagScheduleStatus.COMPLETED:
            raise ValueError("multi-engine dry-run schedule must be completed")
        if len(set(self.engine_family_order)) < 2:
            raise ValueError("multi-engine dry-run must traverse at least two engine families")
        if self.schedule.dispatch_approved or self.dispatch_approved:
            raise ValueError("multi-engine dry-run cannot approve dispatch")
        if self.schedule.real_compute_approved or self.real_compute_approved:
            raise ValueError("multi-engine dry-run cannot approve real compute")
        if self.persistent_writes_approved:
            raise ValueError("multi-engine dry-run cannot approve persistent writes")
        if self.claim_release_allowed:
            raise ValueError("multi-engine dry-run cannot release claims")
        emitted_refs = tuple(evidence.emitted_evidence_ref for evidence in self.node_evidence)
        if self.reportable_evidence_refs[: len(emitted_refs)] != emitted_refs:
            raise ValueError("reportable_evidence_refs must start with node evidence refs")
        return self


def orchestrate_multi_engine_campaign_dry_run(
    request: CampaignMultiEngineDryRunRequest,
) -> CampaignMultiEngineDryRunReceipt:
    synthetic_outputs = {
        node.node_id: _node_evidence_ref(request.campaign_id, node.node_id)
        for node in request.nodes
    }
    schedule_nodes = tuple(
        node.model_copy(update={"evidence_output_refs": (synthetic_outputs[node.node_id],)})
        for node in request.nodes
    )
    node_results = tuple(
        CampaignDagNodeResult(
            node_id=node.node_id,
            state=CampaignDagNodeState.COMPLETED,
            evidence_refs=(synthetic_outputs[node.node_id],),
            task_id=node.task_ref_id,
            run_id=f"fixture-run.{request.campaign_id}.{node.node_id}",
            attempt_id=f"fixture-attempt.{request.campaign_id}.{node.node_id}",
            completion_receipt=build_completion_output_receipt(
                task_id=node.task_ref_id,
                run_id=f"fixture-run.{request.campaign_id}.{node.node_id}",
                attempt_id=f"fixture-attempt.{request.campaign_id}.{node.node_id}",
                output_refs=(synthetic_outputs[node.node_id],),
            ),
        )
        for node in schedule_nodes
    )
    schedule = schedule_multi_engine_campaign_dag(
        schedule_nodes,
        graph_id=request.task_graph_ref,
        schedule_id=f"schedule.{request.campaign_id}.multi_engine_dry_run",
        results=node_results,
    )
    requested_nodes = {node.node_id: node for node in request.nodes}
    node_evidence = tuple(
        CampaignMultiEngineNodeEvidence(
            node_id=node.node_id,
            engine_family=node.engine_family,
            owner_package=node.owner_package,
            task_ref_id=node.task_ref_id,
            task_ref_type=node.task_ref_type,
            expected_evidence_refs=requested_nodes[node.node_id].evidence_output_refs,
            emitted_evidence_ref=synthetic_outputs[node.node_id],
            qualification_ceiling=node.qualification_ceiling,
        )
        for node in schedule.nodes
    )
    return CampaignMultiEngineDryRunReceipt(
        campaign_id=request.campaign_id,
        research_decision_package_ref=request.research_decision_package_ref,
        task_graph_ref=request.task_graph_ref,
        selected_workflow_ref=request.selected_workflow_ref,
        schedule=schedule,
        workflow_graph=schedule.to_workflow_graph(),
        node_evidence=node_evidence,
        engine_family_order=tuple(node.engine_family for node in schedule.nodes),
        engine_package_refs=tuple(dict.fromkeys(node.owner_package for node in schedule.nodes)),
        reportable_evidence_refs=(
            *(evidence.emitted_evidence_ref for evidence in node_evidence),
            f"evidence.{request.campaign_id}.report",
        ),
        qualification_ceiling=request.qualification_ceiling,
    )


def _node_evidence_ref(campaign_id: str, node_id: str) -> str:
    return f"evidence.{campaign_id}.{node_id}.dry_run"
