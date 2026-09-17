from __future__ import annotations

import pytest

from chem_compute_campaign import (
    CampaignOrchestrationGap,
    audit_campaign_orchestration_gaps,
)


def test_campaign_orchestration_gap_audit_links_gaps_to_following_sys_tasks() -> None:
    audit = audit_campaign_orchestration_gaps()

    assert audit.task_id == "SYS-T0058"
    assert audit.status == "analysis_only"
    assert set(audit.source_anchors) == {
        "01_总系统/01_总系统主骨架.md:15",
        "02_控制与编排/06_修复与优化中心.md:3",
        "07_附录/18_典型端到端场景详链.md:5",
    }

    gaps = {gap.gap_id: gap for gap in audit.gaps}
    assert set(gaps) == {
        "hypothesis_routing_to_executable_dag",
        "multi_engine_dag_scheduler",
        "active_learning_campaign_admission",
        "repair_branch_orchestration",
        "cross_engine_dry_run_e2e",
    }
    assert {gap.following_task_id for gap in audit.gaps} == {
        "SYS-T0059",
        "SYS-T0060",
        "SYS-T0061",
    }

    assert gaps["hypothesis_routing_to_executable_dag"].following_task_id == "SYS-T0059"
    assert gaps["multi_engine_dag_scheduler"].following_task_id == "SYS-T0059"
    assert gaps["active_learning_campaign_admission"].following_task_id == "SYS-T0059"
    assert gaps["repair_branch_orchestration"].following_task_id == "SYS-T0060"
    assert gaps["cross_engine_dry_run_e2e"].following_task_id == "SYS-T0061"
    assert all(gap.status == "open" for gap in audit.gaps)
    assert all(gap.hard_gate == "none" for gap in audit.gaps)


def test_campaign_orchestration_gap_requires_following_queue_task() -> None:
    with pytest.raises(ValueError, match="following_task_id"):
        CampaignOrchestrationGap(
            gap_id="bad_self_link",
            area="dag_scheduling",
            current_evidence=("existing evidence",),
            required_capability="must point to a future queue task",
            following_task_id="SYS-T0058",
            following_task_title="Audit campaign orchestration gaps",
            design_anchors=("01_总系统/01_总系统主骨架.md:15",),
            existing_assets=("chem_compute_campaign",),
            missing_edges=("future edge",),
            boundary="audit only",
        )
