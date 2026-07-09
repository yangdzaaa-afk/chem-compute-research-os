"""Cross-engine campaign planner."""

from chem_compute_campaign.campaign_plan import (
    build_campaign_plan_cli_payload,
    build_campaign_spec_validation_cli_payload,
)
from chem_compute_campaign.cli_dry_run import (
    build_campaign_dry_run_cli_payload,
    build_campaign_dry_run_cli_payload_from_spec,
)
from chem_compute_campaign.dry_run import (
    CampaignDryRunReceipt,
    CampaignDryRunSpec,
    orchestrate_campaign_dry_run,
)
from chem_compute_campaign.mission_service import (
    MissionDraft,
    MissionDraftRequest,
    MissionSeedReceipt,
    MissionSeedRequest,
    build_mission_draft,
    build_mission_seed,
)
from chem_compute_campaign.models import CampaignModel
from chem_compute_campaign.research_decision import (
    CampaignSpecModel,
    CandidateWorkflowModel,
    CandidateWorkflowSetModel,
    MethodDecisionModel,
    MethodModelingParameterDecisionModel,
    ModelingDecisionModel,
    ParameterDecisionSetModel,
    ResearchContextPackageModel,
    ResearchDecisionPackageModel,
    ResearchQuestionModel,
    SelectedWorkflowDecisionModel,
    SourceNeedSet,
    WorkflowScoreMatrixModel,
    build_research_context_package,
    build_research_question_from_mission,
    compile_campaign_spec_from_research_decision,
    compile_research_decision_package,
    compile_task_graph_from_research_decision,
    generate_candidate_workflows,
    infer_source_needs_for_research_question,
    score_candidate_workflows,
    select_candidate_workflow,
    select_method_and_parameters,
)
from chem_compute_campaign.task_graph import TaskGraphModel, TaskNodeModel
from chem_compute_campaign.vasp_preview_bridge import (
    VaspPreviewBridgeRequest,
    VaspPreviewReadinessGateRequest,
    compile_vasp_preview_from_research_decision,
    compile_vasp_preview_from_task_center_readiness,
)

__all__ = [
    "CampaignDryRunReceipt",
    "CampaignDryRunSpec",
    "CampaignSpecModel",
    "CandidateWorkflowModel",
    "CandidateWorkflowSetModel",
    "MissionDraft",
    "MissionDraftRequest",
    "MissionSeedReceipt",
    "MissionSeedRequest",
    "MethodDecisionModel",
    "MethodModelingParameterDecisionModel",
    "ModelingDecisionModel",
    "ParameterDecisionSetModel",
    "ResearchContextPackageModel",
    "ResearchDecisionPackageModel",
    "ResearchQuestionModel",
    "SelectedWorkflowDecisionModel",
    "SourceNeedSet",
    "TaskGraphModel",
    "TaskNodeModel",
    "VaspPreviewBridgeRequest",
    "VaspPreviewReadinessGateRequest",
    "WorkflowScoreMatrixModel",
    "__version__",
    "build_campaign_dry_run_cli_payload",
    "build_campaign_dry_run_cli_payload_from_spec",
    "build_campaign_plan_cli_payload",
    "build_campaign_spec_validation_cli_payload",
    "build_mission_draft",
    "build_mission_seed",
    "build_research_context_package",
    "build_research_question_from_mission",
    "compile_campaign_spec_from_research_decision",
    "compile_research_decision_package",
    "compile_task_graph_from_research_decision",
    "compile_vasp_preview_from_research_decision",
    "compile_vasp_preview_from_task_center_readiness",
    "generate_candidate_workflows",
    "infer_source_needs_for_research_question",
    "orchestrate_campaign_dry_run",
    "score_candidate_workflows",
    "select_candidate_workflow",
    "select_method_and_parameters",
]
__version__ = "0.1.0"
