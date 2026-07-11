from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

GaussianProductionMaturity = Literal["fixture_only", "preview_only"]


class GaussianProductionAuditEntry(BaseModel):
    capability_id: str
    current_maturity: GaussianProductionMaturity
    module_refs: list[str] = Field(default_factory=list)
    blockers: list[str] = Field(default_factory=list)
    followup_task_id: str
    production_ready: bool = False

    @model_validator(mode="after")
    def enforce_nonproduction_boundary(self) -> GaussianProductionAuditEntry:
        if self.production_ready:
            raise ValueError("SYS-T0043 audit entries cannot claim production readiness")
        return self


class GaussianProductionAudit(BaseModel):
    audit_id: str = "gaussian.production-readiness.audit.v1"
    owner_package: str = "chem_compute_gaussian"
    entries: list[GaussianProductionAuditEntry]
    followup_task_ids: list[str]
    production_ready: bool = False
    scientific_result_capable: bool = False
    capability_promotion_permitted: bool = False

    @model_validator(mode="after")
    def enforce_audit_boundary(self) -> GaussianProductionAudit:
        if self.followup_task_ids != ["SYS-T0044", "SYS-T0045", "SYS-T0046", "SYS-T0047"]:
            raise ValueError("Gaussian audit must map to the queued follow-up tasks")
        if any(
            [
                self.production_ready,
                self.scientific_result_capable,
                self.capability_promotion_permitted,
            ]
        ):
            raise ValueError("SYS-T0043 audit cannot promote Gaussian capability")
        return self


def audit_gaussian_production_readiness() -> GaussianProductionAudit:
    return GaussianProductionAudit(
        entries=[
            GaussianProductionAuditEntry(
                capability_id="gaussian.molecule_route_and_input_preview",
                current_maturity="preview_only",
                module_refs=["molecule_ops.py", "route_compile.py", "input_preview.py"],
                blockers=["final_gjf_not_materialized", "route_profile_not_approved"],
                followup_task_id="SYS-T0044",
            ),
            GaussianProductionAuditEntry(
                capability_id="gaussian.preflight_and_execution_preview",
                current_maturity="preview_only",
                module_refs=["preflight.py", "execution_preview.py"],
                blockers=["runner_ready_submit_package_missing", "authorized_submit_missing"],
                followup_task_id="SYS-T0045",
            ),
            GaussianProductionAuditEntry(
                capability_id="gaussian.parser_and_thermochemistry",
                current_maturity="fixture_only",
                module_refs=["parse.py", "thermochemistry.py"],
                blockers=["fixture_log_replay_only", "real_result_qualification_missing"],
                followup_task_id="SYS-T0046",
            ),
            GaussianProductionAuditEntry(
                capability_id="gaussian.recovery_policy",
                current_maturity="fixture_only",
                module_refs=["recovery.py"],
                blockers=["not_bound_to_real_log_failures", "retry_actions_not_proven"],
                followup_task_id="SYS-T0047",
            ),
        ],
        followup_task_ids=["SYS-T0044", "SYS-T0045", "SYS-T0046", "SYS-T0047"],
    )
