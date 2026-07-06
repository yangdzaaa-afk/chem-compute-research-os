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
from chem_compute_campaign.vasp_preview_bridge import (
    VaspPreviewBridgeRequest,
    compile_vasp_preview_from_research_decision,
)

__all__ = [
    "CampaignDryRunReceipt",
    "CampaignDryRunSpec",
    "CampaignSpecModel",
    "CandidateWorkflowModel",
    "CandidateWorkflowSetModel",
    "MethodDecisionModel",
    "MethodModelingParameterDecisionModel",
    "ModelingDecisionModel",
    "ParameterDecisionSetModel",
    "ResearchContextPackageModel",
    "ResearchDecisionPackageModel",
    "ResearchQuestionModel",
    "SelectedWorkflowDecisionModel",
    "SourceNeedSet",
    "VaspPreviewBridgeRequest",
    "WorkflowScoreMatrixModel",
    "__version__",
    "build_campaign_dry_run_cli_payload",
    "build_campaign_dry_run_cli_payload_from_spec",
    "build_campaign_plan_cli_payload",
    "build_campaign_spec_validation_cli_payload",
    "build_research_context_package",
    "build_research_question_from_mission",
    "compile_campaign_spec_from_research_decision",
    "compile_research_decision_package",
    "compile_task_graph_from_research_decision",
    "compile_vasp_preview_from_research_decision",
    "generate_candidate_workflows",
    "infer_source_needs_for_research_question",
    "orchestrate_campaign_dry_run",
    "score_candidate_workflows",
    "select_candidate_workflow",
    "select_method_and_parameters",
]
__version__ = "0.1.0"
