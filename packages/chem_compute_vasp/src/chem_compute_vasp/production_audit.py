from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

VaspProductionMaturity = Literal["fixture_only", "preview_only", "contract_only"]


class VaspProductionAuditEntry(BaseModel):
    capability_id: str
    current_maturity: VaspProductionMaturity
    module_refs: list[str] = Field(default_factory=list)
    blockers: list[str] = Field(default_factory=list)
    followup_task_id: str
    production_ready: bool = False

    @model_validator(mode="after")
    def enforce_nonproduction_boundary(self) -> VaspProductionAuditEntry:
        if self.production_ready:
            raise ValueError("SYS-T0038 audit entries cannot claim production readiness")
        return self


class VaspProductionAudit(BaseModel):
    audit_id: str = "vasp.production-readiness.audit.v1"
    owner_package: str = "chem_compute_vasp"
    entries: list[VaspProductionAuditEntry]
    followup_task_ids: list[str]
    production_ready: bool = False
    scientific_result_capable: bool = False
    capability_promotion_permitted: bool = False

    @model_validator(mode="after")
    def enforce_audit_boundary(self) -> VaspProductionAudit:
        expected_followups = ["SYS-T0039", "SYS-T0040", "SYS-T0041", "SYS-T0042"]
        if self.followup_task_ids != expected_followups:
            raise ValueError("VASP production audit must map to the queued follow-up tasks")
        if any(
            [
                self.production_ready,
                self.scientific_result_capable,
                self.capability_promotion_permitted,
            ]
        ):
            raise ValueError("SYS-T0038 audit cannot promote VASP production capability")
        return self


def audit_vasp_production_readiness() -> VaspProductionAudit:
    return VaspProductionAudit(
        entries=[
            VaspProductionAuditEntry(
                capability_id="vasp.task_family_and_structure_preview",
                current_maturity="preview_only",
                module_refs=["task_families.py", "structure_ops.py"],
                blockers=[
                    "fixture_task_family_decision_only",
                    "structure_materialization_not_implemented",
                ],
                followup_task_id="SYS-T0039",
            ),
            VaspProductionAuditEntry(
                capability_id="vasp.input_preview",
                current_maturity="preview_only",
                module_refs=["input_compile.py", "plugin.py"],
                blockers=[
                    "poscar_incar_kpoints_not_rendered",
                    "potcar_selection_and_policy_missing",
                    "final_input_approval_missing",
                ],
                followup_task_id="SYS-T0039",
            ),
            VaspProductionAuditEntry(
                capability_id="vasp.preflight_and_execution_preview",
                current_maturity="preview_only",
                module_refs=["preflight.py", "execution_preview.py"],
                blockers=[
                    "runner_ready_execution_package_missing",
                    "authorized_submit_and_monitoring_missing",
                ],
                followup_task_id="SYS-T0040",
            ),
            VaspProductionAuditEntry(
                capability_id="vasp.runner_port_delegation",
                current_maturity="contract_only",
                module_refs=["plugin.py"],
                blockers=[
                    "only_local_fake_runner_evidence",
                    "remote_artifact_collection_not_bound_to_vasp",
                ],
                followup_task_id="SYS-T0040",
            ),
            VaspProductionAuditEntry(
                capability_id="vasp.parser_and_analysis",
                current_maturity="fixture_only",
                module_refs=["fixture_replay.py", "parse.py", "analyze.py"],
                blockers=[
                    "oszicar_fixture_replay_only",
                    "outcar_and_vasprun_parser_missing",
                    "convergence_and_adsorption_evidence_missing",
                ],
                followup_task_id="SYS-T0041",
            ),
            VaspProductionAuditEntry(
                capability_id="vasp.recovery_policy",
                current_maturity="fixture_only",
                module_refs=["recovery.py"],
                blockers=[
                    "failure_classification_not_bound_to_real_outputs",
                    "restart_and_recovery_actions_not_proven",
                ],
                followup_task_id="SYS-T0042",
            ),
        ],
        followup_task_ids=["SYS-T0039", "SYS-T0040", "SYS-T0041", "SYS-T0042"],
    )
