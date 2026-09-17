from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

MdProductionMaturity = Literal["fixture_only", "preview_only"]


class MdProductionAuditEntry(BaseModel):
    capability_id: str
    current_maturity: MdProductionMaturity
    module_refs: list[str] = Field(default_factory=list)
    blockers: list[str] = Field(default_factory=list)
    followup_task_id: str
    production_ready: bool = False

    @model_validator(mode="after")
    def enforce_nonproduction_boundary(self) -> MdProductionAuditEntry:
        if self.production_ready:
            raise ValueError("SYS-T0048 audit entries cannot claim production readiness")
        return self


class MdProductionAudit(BaseModel):
    audit_id: str = "md.production-readiness.audit.v1"
    owner_package: str = "chem_compute_md"
    entries: list[MdProductionAuditEntry]
    followup_task_ids: list[str]
    production_ready: bool = False
    scientific_result_capable: bool = False
    capability_promotion_permitted: bool = False

    @model_validator(mode="after")
    def enforce_audit_boundary(self) -> MdProductionAudit:
        if self.followup_task_ids != ["SYS-T0049", "SYS-T0050", "SYS-T0051", "SYS-T0052"]:
            raise ValueError("MD audit must map to the queued follow-up tasks")
        if any(
            [
                self.production_ready,
                self.scientific_result_capable,
                self.capability_promotion_permitted,
            ]
        ):
            raise ValueError("SYS-T0048 audit cannot promote MD capability")
        return self


def audit_md_production_readiness() -> MdProductionAudit:
    return MdProductionAudit(
        entries=[
            MdProductionAuditEntry(
                capability_id="md.system_preparation_preview",
                current_maturity="preview_only",
                module_refs=["system_prepare.py"],
                blockers=["system_assets_not_materialized", "final_system_approval_missing"],
                followup_task_id="SYS-T0049",
            ),
            MdProductionAuditEntry(
                capability_id="md.backend_protocol_and_execution_preview",
                current_maturity="preview_only",
                module_refs=["backend_select.py", "protocol_compile.py", "execution_preview.py"],
                blockers=["backend_protocol_not_lowered", "authorized_submit_missing"],
                followup_task_id="SYS-T0050",
            ),
            MdProductionAuditEntry(
                capability_id="md.trajectory_and_analysis",
                current_maturity="fixture_only",
                module_refs=["trajectory_index.py", "analyze.py"],
                blockers=["fixture_metrics_only", "statistical_qualification_missing"],
                followup_task_id="SYS-T0051",
            ),
            MdProductionAuditEntry(
                capability_id="md.recovery_policy",
                current_maturity="fixture_only",
                module_refs=["recovery.py"],
                blockers=["not_bound_to_real_trajectory_failures", "recovery_actions_not_proven"],
                followup_task_id="SYS-T0052",
            ),
        ],
        followup_task_ids=["SYS-T0049", "SYS-T0050", "SYS-T0051", "SYS-T0052"],
    )
