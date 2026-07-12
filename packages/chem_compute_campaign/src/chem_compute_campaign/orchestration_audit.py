from __future__ import annotations

from typing import Final

from pydantic import BaseModel, ConfigDict, Field, model_validator

_SOURCE_ANCHORS: Final[tuple[str, ...]] = (
    "01_总系统/01_总系统主骨架.md:15",
    "02_控制与编排/06_修复与优化中心.md:3",
    "07_附录/18_典型端到端场景详链.md:5",
)

_FOLLOWING_TASKS: Final[dict[str, str]] = {
    "SYS-T0059": "Implement multi-engine DAG scheduler",
    "SYS-T0060": "Implement repair branch orchestration",
    "SYS-T0061": "Implement campaign dry-run e2e",
}

_REQUIRED_GAP_IDS: Final[frozenset[str]] = frozenset(
    {
        "hypothesis_routing_to_executable_dag",
        "multi_engine_dag_scheduler",
        "active_learning_campaign_admission",
        "repair_branch_orchestration",
        "cross_engine_dry_run_e2e",
    }
)


class CampaignOrchestrationGap(BaseModel):
    model_config = ConfigDict(frozen=True)

    gap_id: str
    area: str
    current_evidence: tuple[str, ...] = Field(min_length=1)
    required_capability: str
    following_task_id: str
    following_task_title: str
    design_anchors: tuple[str, ...] = Field(min_length=1)
    existing_assets: tuple[str, ...] = Field(default_factory=tuple)
    missing_edges: tuple[str, ...] = Field(min_length=1)
    boundary: str
    status: str = "open"
    hard_gate: str = "none"

    @model_validator(mode="after")
    def validate_following_task(self) -> CampaignOrchestrationGap:
        _require_non_empty(self.gap_id, "gap_id")
        _require_non_empty(self.area, "area")
        _require_non_empty(self.required_capability, "required_capability")
        _require_non_empty(self.boundary, "boundary")
        expected_title = _FOLLOWING_TASKS.get(self.following_task_id)
        if expected_title is None:
            raise ValueError(
                "following_task_id must point to a following SYS-P014 task"
            )
        if self.following_task_title != expected_title:
            raise ValueError("following_task_title must match the queue task title")
        if self.status != "open":
            raise ValueError("orchestration gaps must stay open in SYS-T0058")
        if self.hard_gate != "none":
            raise ValueError("SYS-T0058 gap audit cannot introduce a hard gate")
        return self


class CampaignOrchestrationGapAudit(BaseModel):
    model_config = ConfigDict(frozen=True)

    audit_id: str
    task_id: str = "SYS-T0058"
    package_id: str = "SYS-P014"
    status: str = "analysis_only"
    source_anchors: tuple[str, ...] = _SOURCE_ANCHORS
    inspected_current_components: tuple[str, ...] = Field(default_factory=tuple)
    legacy_references: tuple[str, ...] = Field(default_factory=tuple)
    oss_references: tuple[str, ...] = Field(default_factory=tuple)
    gaps: tuple[CampaignOrchestrationGap, ...] = Field(min_length=1)
    non_goals: tuple[str, ...] = Field(default_factory=tuple)

    @model_validator(mode="after")
    def validate_audit_coverage(self) -> CampaignOrchestrationGapAudit:
        if self.task_id != "SYS-T0058":
            raise ValueError("campaign orchestration audit task_id must be SYS-T0058")
        if self.package_id != "SYS-P014":
            raise ValueError("campaign orchestration audit package_id must be SYS-P014")
        if self.status != "analysis_only":
            raise ValueError("SYS-T0058 is an audit-only task")
        gap_ids = {gap.gap_id for gap in self.gaps}
        if gap_ids != _REQUIRED_GAP_IDS:
            raise ValueError("campaign orchestration audit must cover all required gaps")
        return self


def audit_campaign_orchestration_gaps() -> CampaignOrchestrationGapAudit:
    """Map current campaign orchestration gaps to the next SYS-P014 tasks."""
    return CampaignOrchestrationGapAudit(
        audit_id="campaign-orchestration-gap-audit.SYS-T0058",
        inspected_current_components=(
            "chem_compute_campaign.research_decision",
            "chem_compute_campaign.task_graph",
            "chem_compute_campaign.campaign_plan",
            "chem_compute_campaign.dry_run",
            "chem_compute_ml.active_learning",
            "chem_compute_core.repair_contracts",
        ),
        legacy_references=(
            "D:/SYSTEM/Desktop/codex-main/chemistry_programs/"
            "vasp_calculDFT/automation/services/mission_control_loop_service.py",
            "D:/SYSTEM/Desktop/codex-main/chemistry_programs/"
            "machine_learning/providers/agent/orchestration_provider/provider.py",
        ),
        oss_references=(
            "NetworkX topological sort DAG behavior reference",
            "Dask delayed task-graph behavior reference",
            "Prefect task dependency orchestration behavior reference",
            "jobflow computational workflow behavior reference",
        ),
        gaps=(
            CampaignOrchestrationGap(
                gap_id="hypothesis_routing_to_executable_dag",
                area="hypothesis_routing",
                current_evidence=(
                    "research_decision.py builds ResearchDecisionPackage and "
                    "compile_task_graph_from_research_decision delegates to a "
                    "decision-bound graph preview",
                    "task_graph.py:130-132 still validates exactly one "
                    "engine_task_plan node",
                ),
                required_capability=(
                    "route selected hypotheses into executable DAG nodes without "
                    "skipping ResearchDecisionPackage refs"
                ),
                following_task_id="SYS-T0059",
                following_task_title=_FOLLOWING_TASKS["SYS-T0059"],
                design_anchors=(
                    _SOURCE_ANCHORS[0],
                    "docs/07_WORKFLOW_DAG_CONTRACT.md:55",
                ),
                existing_assets=(
                    "ResearchDecisionPackageModel",
                    "compile_research_decision_task_graph",
                    "WorkflowGraph",
                ),
                missing_edges=(
                    "selected workflow routes are not yet expanded into "
                    "scheduler-owned executable nodes",
                    "hypothesis routing does not yet drive multiple engine "
                    "families in one schedulable graph",
                ),
                boundary=(
                    "analysis only; no final input approval, runner dispatch, "
                    "claim release, or capability promotion"
                ),
            ),
            CampaignOrchestrationGap(
                gap_id="multi_engine_dag_scheduler",
                area="dag_scheduling",
                current_evidence=(
                    "task_graph.py emits a deterministic five-node linear plan",
                    "campaign_plan.py currently validates only the canonical "
                    "VASP dry-run engine/method pair for CLI plan specs",
                ),
                required_capability=(
                    "schedule VASP, Gaussian, MD, and ML nodes only after their "
                    "dependencies pass and propagate failure states"
                ),
                following_task_id="SYS-T0059",
                following_task_title=_FOLLOWING_TASKS["SYS-T0059"],
                design_anchors=(
                    _SOURCE_ANCHORS[0],
                    _SOURCE_ANCHORS[2],
                    "docs/07_WORKFLOW_DAG_CONTRACT.md:5",
                ),
                existing_assets=(
                    "WorkflowNode.depends_on",
                    "WorkflowEdge",
                    "_engine_binding_for_workflow_type",
                    "VASP/Gaussian/MD/ML local domain chain previews",
                ),
                missing_edges=(
                    "no scheduler state model for pending/runnable/running/"
                    "failed/blocked/completed nodes",
                    "no dependency-aware execution order across multiple "
                    "engine families",
                    "no failure propagation from domain-chain preview or "
                    "runner status into campaign node state",
                ),
                boundary=(
                    "implementation belongs to SYS-T0059; this audit does not "
                    "create a workflow runtime or queue consumer"
                ),
            ),
            CampaignOrchestrationGap(
                gap_id="active_learning_campaign_admission",
                area="active_learning",
                current_evidence=(
                    "chem_compute_ml.active_learning emits side-effect-free "
                    "MlCampaignTaskProposal records",
                    "no campaign module consumes those proposals into DAG nodes "
                    "or review-gated task candidates",
                ),
                required_capability=(
                    "admit ML uncertainty-ranked proposals into campaign-owned "
                    "task graph candidates after review gates"
                ),
                following_task_id="SYS-T0059",
                following_task_title=_FOLLOWING_TASKS["SYS-T0059"],
                design_anchors=(
                    _SOURCE_ANCHORS[0],
                    _SOURCE_ANCHORS[2],
                    "docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md:53",
                ),
                existing_assets=(
                    "MlActiveLearningBridge",
                    "MlCampaignTaskProposal",
                    "compile_research_decision_task_graph",
                ),
                missing_edges=(
                    "campaign-side proposal admission and review gate are absent",
                    "accepted proposals are not converted into dependent "
                    "VASP/Gaussian/MD validation nodes",
                    "proposal evidence does not yet become scheduler input",
                ),
                boundary=(
                    "proposal-only; no campaign task mutation, external "
                    "evaluation request, registry write, or model promotion"
                ),
            ),
            CampaignOrchestrationGap(
                gap_id="repair_branch_orchestration",
                area="repair_branch",
                current_evidence=(
                    "chem_compute_core.repair_contracts defines repair "
                    "admission, attempt, recovery event, and reentry records",
                    "engine recovery policies return review-only RecoveryPlan "
                    "objects but campaign has no sandbox branch orchestration",
                ),
                required_capability=(
                    "create repair branch admission, sandbox execution, "
                    "validation, and mainline reentry orchestration"
                ),
                following_task_id="SYS-T0060",
                following_task_title=_FOLLOWING_TASKS["SYS-T0060"],
                design_anchors=(
                    _SOURCE_ANCHORS[1],
                    "docs/12_VALIDATION_AND_GATE_CONTRACT.md",
                ),
                existing_assets=(
                    "RepairAdmissionRecordModel",
                    "RepairAttemptModel",
                    "ReentryDecisionModel",
                    "VASP/Gaussian/MD/ML recovery classifiers",
                ),
                missing_edges=(
                    "no campaign-owned repair admission service",
                    "no isolated repair branch/sandbox execution contract",
                    "no validation-to-reentry decision path that prevents "
                    "unverified repair output from replacing mainline state",
                ),
                boundary=(
                    "implementation belongs to SYS-T0060; this audit performs "
                    "no patch, sandbox mutation, validation execution, or reentry"
                ),
            ),
            CampaignOrchestrationGap(
                gap_id="cross_engine_dry_run_e2e",
                area="e2e_campaign_dry_run",
                current_evidence=(
                    "dry_run.py orchestrates one local no-op runner path with "
                    "VASP-specific preview bindings",
                    "end-to-end scenario design requires VASP, Gaussian, MD, "
                    "and ML chains to be traversable with evidence refs",
                ),
                required_capability=(
                    "run a multi-engine campaign dry-run from research decision "
                    "through engine packages to reportable evidence refs"
                ),
                following_task_id="SYS-T0061",
                following_task_title=_FOLLOWING_TASKS["SYS-T0061"],
                design_anchors=(
                    _SOURCE_ANCHORS[2],
                    "docs/15_TEST_AND_EVIDENCE_CONTRACT.md",
                ),
                existing_assets=(
                    "orchestrate_campaign_dry_run",
                    "CampaignDryRunReceipt",
                    "VASP/Gaussian/MD/ML local domain chain previews",
                    "MlActiveLearningBridge",
                ),
                missing_edges=(
                    "no campaign dry-run traverses at least two engine families",
                    "no cross-engine receipt binds per-engine evidence refs into "
                    "one campaign evidence path",
                    "no dry-run acceptance fixture proves downstream report "
                    "qualification boundaries across engines",
                ),
                boundary=(
                    "implementation belongs to SYS-T0061; this audit performs "
                    "no real compute, runner dispatch, artifact-store write, or "
                    "claim release"
                ),
            ),
        ),
        non_goals=(
            "do not import legacy workflow frameworks",
            "do not adopt a workflow dependency in the audit task",
            "do not use installed MCP runtime copies for debugging",
            "do not mark preview, fixture, or dry-run evidence as promotion",
        ),
    )


def _require_non_empty(value: str, field_name: str) -> None:
    if not value.strip():
        raise ValueError(f"{field_name} must be non-empty")
