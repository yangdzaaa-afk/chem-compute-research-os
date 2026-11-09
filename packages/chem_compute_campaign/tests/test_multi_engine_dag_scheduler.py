from __future__ import annotations

import pytest
from chem_compute_core.recovery_receipts import build_completion_output_receipt

from chem_compute_campaign import (
    CampaignDagNodeResult,
    CampaignDagNodeSpec,
    CampaignDagNodeState,
    CampaignDagScheduleStatus,
    schedule_multi_engine_campaign_dag,
)


def _completed_result(
    node_id: str,
    evidence_ref: str,
    *,
    snapshot_stale: bool = False,
) -> CampaignDagNodeResult:
    task_id = f"task.{node_id}"
    run_id = f"run.{node_id}"
    attempt_id = f"attempt.{node_id}.1"
    return CampaignDagNodeResult(
        node_id=node_id,
        state=CampaignDagNodeState.COMPLETED,
        evidence_refs=(evidence_ref,),
        run_id=run_id,
        attempt_id=attempt_id,
        completion_receipt=build_completion_output_receipt(
            task_id=task_id,
            run_id=run_id,
            attempt_id=attempt_id,
            output_refs=(evidence_ref,),
        ),
        snapshot_stale=snapshot_stale,
    )


def test_multi_engine_dag_scheduler_releases_nodes_after_dependencies() -> None:
    nodes = _multi_engine_nodes()

    initial = schedule_multi_engine_campaign_dag(nodes, graph_id="campaign-dag.multi")

    assert initial.execution_order == (
        "vasp_relax",
        "gaussian_ts",
        "md_sampling",
        "ml_next_candidate",
    )
    assert initial.runnable_node_ids == ("vasp_relax",)
    initial_states = {node.node_id: node for node in initial.nodes}
    assert initial_states["vasp_relax"].state == CampaignDagNodeState.RUNNABLE
    assert initial_states["gaussian_ts"].state == CampaignDagNodeState.PENDING
    assert initial_states["md_sampling"].state == CampaignDagNodeState.PENDING
    assert initial_states["ml_next_candidate"].state == CampaignDagNodeState.PENDING
    assert initial_states["gaussian_ts"].runnable_after == ("vasp_relax",)
    assert initial_states["ml_next_candidate"].runnable_after == (
        "gaussian_ts",
        "md_sampling",
    )
    workflow_graph = initial.to_workflow_graph()
    assert workflow_graph.nodes[0].task_ref.ref_type == "domain_task_plan"
    assert workflow_graph.nodes[0].depends_on == []

    after_vasp = schedule_multi_engine_campaign_dag(
        nodes,
        graph_id="campaign-dag.multi",
        results=(
            _completed_result("vasp_relax", "evidence.vasp.relax"),
        ),
    )

    assert set(after_vasp.runnable_node_ids) == {"gaussian_ts", "md_sampling"}
    after_vasp_states = {node.node_id: node for node in after_vasp.nodes}
    assert after_vasp_states["vasp_relax"].state == CampaignDagNodeState.COMPLETED
    assert after_vasp_states["vasp_relax"].produced_evidence_refs == (
        "evidence.vasp.relax",
    )
    assert after_vasp_states["gaussian_ts"].resource_hints == {
        "cpus": 16,
        "walltime_minutes": 120,
    }

    after_domain_validation = schedule_multi_engine_campaign_dag(
        nodes,
        graph_id="campaign-dag.multi",
        results=(
            _completed_result("vasp_relax", "evidence.vasp.relax"),
            _completed_result("gaussian_ts", "evidence.gaussian.ts"),
            _completed_result("md_sampling", "evidence.md.sampling"),
        ),
    )

    assert after_domain_validation.runnable_node_ids == ("ml_next_candidate",)
    assert after_domain_validation.status == CampaignDagScheduleStatus.RUNNABLE


def test_multi_engine_dag_scheduler_propagates_failure_to_dependents() -> None:
    schedule = schedule_multi_engine_campaign_dag(
        _multi_engine_nodes(),
        graph_id="campaign-dag.failure",
        results=(
            _completed_result("vasp_relax", "evidence.vasp.relax"),
            CampaignDagNodeResult(
                node_id="gaussian_ts",
                state=CampaignDagNodeState.FAILED,
                failure_class="gaussian_scf_nonconvergence",
                failure_message="SCF did not converge in the dry-run fixture.",
                evidence_refs=("evidence.gaussian.failure",),
            ),
            _completed_result("md_sampling", "evidence.md.sampling"),
        ),
    )

    states = {node.node_id: node for node in schedule.nodes}
    assert states["gaussian_ts"].state == CampaignDagNodeState.FAILED
    assert states["gaussian_ts"].failure_class == "gaussian_scf_nonconvergence"
    assert states["ml_next_candidate"].state == CampaignDagNodeState.BLOCKED
    assert states["ml_next_candidate"].blocked_by == (
        "gaussian_ts:failed:gaussian_scf_nonconvergence",
    )
    assert schedule.status == CampaignDagScheduleStatus.BLOCKED
    assert schedule.runnable_node_ids == ()
    assert schedule.dispatch_approved is False
    assert schedule.real_compute_approved is False


def test_multi_engine_dag_scheduler_rejects_invalid_dependency_graphs() -> None:
    with pytest.raises(ValueError, match="unknown dependency"):
        schedule_multi_engine_campaign_dag(
            (
                _node("vasp_relax", "vasp", depends_on=("missing_node",)),
            )
        )
    with pytest.raises(ValueError, match="cycle"):
        schedule_multi_engine_campaign_dag(
            (
                _node("vasp_relax", "vasp", depends_on=("ml_next_candidate",)),
                _node("ml_next_candidate", "ml", depends_on=("vasp_relax",)),
            )
        )


@pytest.mark.parametrize(
    ("result", "expected_blocker"),
    [
        (
            CampaignDagNodeResult(
                node_id="vasp_relax",
                state=CampaignDagNodeState.COMPLETED,
                evidence_refs=("evidence.vasp.relax",),
            ),
            "dependency_completion_receipt_missing",
        ),
        (
            CampaignDagNodeResult(
                node_id="vasp_relax",
                state=CampaignDagNodeState.COMPLETED,
                evidence_refs=("evidence.vasp.relax",),
                run_id="run.vasp_relax",
                attempt_id="attempt.vasp_relax",
                completion_receipt=build_completion_output_receipt(
                    task_id="task.other",
                    run_id="run.vasp_relax",
                    attempt_id="attempt.vasp_relax",
                    output_refs=("evidence.vasp.relax",),
                ),
            ),
            "dependency_completion_task_mismatch",
        ),
        (
            _completed_result("vasp_relax", "evidence.vasp.relax", snapshot_stale=True),
            "dependency_snapshot_stale",
        ),
    ],
)
def test_dag_completion_receipt_is_required_and_bound(result, expected_blocker) -> None:
    schedule = schedule_multi_engine_campaign_dag(
        _multi_engine_nodes(),
        graph_id="campaign-dag.receipt-gate",
        results=(result,),
    )

    states = {node.node_id: node for node in schedule.nodes}
    assert states["vasp_relax"].state == CampaignDagNodeState.BLOCKED
    assert expected_blocker in states["vasp_relax"].blocked_by
    assert states["gaussian_ts"].state == CampaignDagNodeState.BLOCKED
    assert states["md_sampling"].state == CampaignDagNodeState.BLOCKED
    assert schedule.runnable_node_ids == ()


def test_dag_completion_receipt_must_match_current_run_and_attempt() -> None:
    result = _completed_result("vasp_relax", "evidence.vasp.relax").model_copy(
        update={"run_id": "run.stale", "attempt_id": "attempt.stale"}
    )

    schedule = schedule_multi_engine_campaign_dag(
        _multi_engine_nodes(),
        graph_id="campaign-dag.receipt-attempt-mismatch",
        results=(result,),
    )

    parent = schedule.nodes[0]
    assert parent.state == CampaignDagNodeState.BLOCKED
    assert parent.blocked_by == (
        "dependency_completion_run_mismatch",
        "dependency_completion_attempt_mismatch",
    )
    assert schedule.runnable_node_ids == ()


def test_dag_completion_receipt_must_cover_declared_outputs() -> None:
    schedule = schedule_multi_engine_campaign_dag(
        _multi_engine_nodes(),
        graph_id="campaign-dag.expected-output-gate",
        results=(_completed_result("vasp_relax", "evidence.unexpected.vasp"),),
    )

    states = {node.node_id: node for node in schedule.nodes}
    assert states["vasp_relax"].state == CampaignDagNodeState.BLOCKED
    assert states["vasp_relax"].blocked_by == (
        "dependency_completion_expected_outputs_missing",
    )
    assert states["gaussian_ts"].state == CampaignDagNodeState.BLOCKED
    assert states["md_sampling"].state == CampaignDagNodeState.BLOCKED
    assert schedule.runnable_node_ids == ()


def _multi_engine_nodes() -> tuple[CampaignDagNodeSpec, ...]:
    return (
        _node(
            "vasp_relax",
            "vasp",
            evidence_output_refs=("evidence.vasp.relax",),
            resource_hints={"cpus": 32, "walltime_minutes": 240},
        ),
        _node(
            "gaussian_ts",
            "gaussian",
            depends_on=("vasp_relax",),
            evidence_output_refs=("evidence.gaussian.ts",),
            resource_hints={"cpus": 16, "walltime_minutes": 120},
        ),
        _node(
            "md_sampling",
            "md",
            depends_on=("vasp_relax",),
            evidence_output_refs=("evidence.md.sampling",),
            resource_hints={"cpus": 64, "walltime_minutes": 360},
        ),
        _node(
            "ml_next_candidate",
            "ml",
            depends_on=("gaussian_ts", "md_sampling"),
            evidence_output_refs=("evidence.ml.proposal",),
            resource_hints={"cpus": 8, "walltime_minutes": 30},
        ),
    )


def _node(
    node_id: str,
    engine_family: str,
    *,
    depends_on: tuple[str, ...] = (),
    evidence_output_refs: tuple[str, ...] = ("evidence.expected",),
    resource_hints: dict[str, int] | None = None,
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
        resource_hints=resource_hints or {"cpus": 1, "walltime_minutes": 1},
        evidence_output_refs=evidence_output_refs,
    )
