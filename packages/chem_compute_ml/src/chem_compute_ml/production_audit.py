from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

MlProductionMaturity = Literal["fixture_only", "preview_only"]


class MlProductionAuditEntry(BaseModel):
    capability_id: str
    current_maturity: MlProductionMaturity
    module_refs: list[str] = Field(default_factory=list)
    blockers: list[str] = Field(default_factory=list)
    followup_task_id: str
    production_ready: bool = False

    @model_validator(mode="after")
    def enforce_nonproduction_boundary(self) -> MlProductionAuditEntry:
        if self.production_ready:
            raise ValueError("SYS-T0053 audit entries cannot claim production readiness")
        return self


class MlProductionAudit(BaseModel):
    audit_id: str = "ml.production-readiness.audit.v1"
    owner_package: str = "chem_compute_ml"
    entries: list[MlProductionAuditEntry]
    followup_task_ids: list[str]
    production_ready: bool = False
    scientific_result_capable: bool = False
    capability_promotion_permitted: bool = False

    @model_validator(mode="after")
    def enforce_audit_boundary(self) -> MlProductionAudit:
        if self.followup_task_ids != ["SYS-T0054", "SYS-T0055", "SYS-T0056", "SYS-T0057"]:
            raise ValueError("ML audit must map to the queued follow-up tasks")
        if any(
            [
                self.production_ready,
                self.scientific_result_capable,
                self.capability_promotion_permitted,
            ]
        ):
            raise ValueError("SYS-T0053 audit cannot promote ML capability")
        return self


def audit_ml_production_readiness() -> MlProductionAudit:
    return MlProductionAudit(
        entries=[
            MlProductionAuditEntry(
                capability_id="ml.dataset_and_input_preview",
                current_maturity="preview_only",
                module_refs=["dataset_ops.py", "input_objects.py"],
                blockers=["dataset_freeze_not_production_governed", "feature_build_missing"],
                followup_task_id="SYS-T0054",
            ),
            MlProductionAuditEntry(
                capability_id="ml.training_and_evaluation_preview",
                current_maturity="preview_only",
                module_refs=["training_preview.py"],
                blockers=["training_not_executed", "benchmark_not_completed"],
                followup_task_id="SYS-T0055",
            ),
            MlProductionAuditEntry(
                capability_id="ml.registry_and_active_learning_preview",
                current_maturity="preview_only",
                module_refs=["active_learning.py", "analyze.py"],
                blockers=["registry_write_not_permitted", "proposal_only_evidence"],
                followup_task_id="SYS-T0056",
            ),
            MlProductionAuditEntry(
                capability_id="ml.external_evaluation_and_recovery",
                current_maturity="fixture_only",
                module_refs=["active_learning.py", "recovery.py"],
                blockers=["external_evaluation_not_executed", "recovery_actions_not_proven"],
                followup_task_id="SYS-T0057",
            ),
        ],
        followup_task_ids=["SYS-T0054", "SYS-T0055", "SYS-T0056", "SYS-T0057"],
    )
