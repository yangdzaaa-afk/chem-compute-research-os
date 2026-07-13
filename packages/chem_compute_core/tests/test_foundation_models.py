from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from chem_compute_core.contracts import (
    ArtifactReceipt,
    ArtifactRole,
    CalculationTask,
    ComputeAuthorization,
    DomainRef,
    EngineFamily,
    GateResult,
    GateStatus,
    MethodProfile,
    MethodProfileRef,
    ProvenanceEvent,
    ProvenanceEventKind,
    Quantity,
    QuantityKind,
    RunStatus,
    ScientificSystem,
    SystemKind,
    WorkflowEdge,
    WorkflowGraph,
    WorkflowNode,
)
from pydantic import ValidationError


def test_method_profile_requires_traceable_scientific_defaults() -> None:
    profile = MethodProfile(
        profile_id="vasp.relax.pbe.v1",
        version="1.0.0",
        engine_family=EngineFamily.VASP,
        software_versions=["VASP 6.x"],
        parameters={"encut_ev": 520, "ediff": 1e-5},
        convergence={"energy_ev": 1e-5},
        validator_gate_ids=["vasp.convergence.energy"],
        citation_refs=["doi:10.1103/PhysRevB.54.11169"],
        known_limitations=["Example profile for dry-run contract tests."],
    )

    assert profile.ref() == MethodProfileRef(profile_id="vasp.relax.pbe.v1", version="1.0.0")


def test_method_profile_rejects_hidden_defaults() -> None:
    with pytest.raises(ValidationError):
        MethodProfile(
            profile_id="vasp.relax.incomplete",
            version="1.0.0",
            engine_family=EngineFamily.VASP,
            software_versions=[],
            parameters={},
            convergence={},
            validator_gate_ids=[],
            citation_refs=[],
            known_limitations=[],
        )


def test_scientific_system_and_task_use_stable_references() -> None:
    system = ScientificSystem(
        system_id="sys.demo-structure",
        kind=SystemKind.PERIODIC_STRUCTURE,
        composition="Si2",
        structure_ref=DomainRef(ref_id="artifact:poscar-si", ref_type="artifact"),
    )
    task = CalculationTask(
        task_id="task.relax-si",
        engine_family=EngineFamily.VASP,
        method_profile=MethodProfileRef(profile_id="vasp.relax.pbe.v1", version="1.0.0"),
        system_ref=system.ref(),
        requested_properties=["relaxed_structure", "energy"],
    )

    assert task.method_profile_id == "vasp.relax.pbe.v1"
    assert task.system_ref == DomainRef(ref_id="sys.demo-structure", ref_type="system")


def test_workflow_graph_rejects_edges_to_unknown_nodes() -> None:
    node = WorkflowNode(
        node_id="node.relax", task_ref=DomainRef(ref_id="task.relax-si", ref_type="task")
    )

    with pytest.raises(ValidationError):
        WorkflowGraph(
            graph_id="wf.bad",
            nodes=[node],
            edges=[WorkflowEdge(source_node_id="node.relax", target_node_id="node.static")],
        )


def test_provenance_event_binds_task_run_artifacts_gates_and_authorization() -> None:
    authorization = ComputeAuthorization(
        authorization_id="auth.demo",
        operator="codex",
        purpose="dry-run foundation test",
        allowed_plugins=["vasp.default"],
        allowed_runner_profiles=["local.dry_run"],
        max_walltime_minutes=10,
        expires_at=datetime.now(UTC) + timedelta(hours=1),
        allowed_commands=["vasp_std"],
        stop_conditions=["dry-run only"],
    )
    event = ProvenanceEvent(
        event_id="prov.demo",
        kind=ProvenanceEventKind.RUN_COMPLETED,
        task_ref=DomainRef(ref_id="task.relax-si", ref_type="task"),
        run_ref=DomainRef(ref_id="run.demo", ref_type="run"),
        authorization_ref=authorization.ref(),
        artifact_refs=[DomainRef(ref_id="artifact:outcar", ref_type="artifact")],
        gate_refs=[DomainRef(ref_id="gate:vasp.convergence", ref_type="gate_result")],
    )

    assert event.kind == ProvenanceEventKind.RUN_COMPLETED
    assert event.authorization_ref.ref_id == "auth.demo"


def test_compute_authorization_schema_tracks_ticket_projection_fields() -> None:
    authorization = ComputeAuthorization(
        authorization_id="auth.ticket.demo",
        operator="codex",
        purpose="contract alignment test",
        allowed_plugins=["vasp.default"],
        allowed_runner_profiles=["local.fake"],
        max_walltime_minutes=10,
        expires_at=datetime.now(UTC) + timedelta(hours=1),
        allowed_commands=["fake-run"],
        stop_conditions=["local fake runner only"],
        authorization_ticket_ref="ticket.demo",
        allowed_actions=["run.submit"],
        target_environment="local",
    )
    schema_path = Path(__file__).resolve().parents[3] / "schemas" / "compute_authorization.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))

    assert authorization.authorization_ticket_ref == "ticket.demo"
    assert authorization.allowed_actions == ["run.submit"]
    assert authorization.target_environment == "local"
    assert {
        "authorization_ticket_ref",
        "approval_decision_ref",
        "side_effect_level",
        "allowed_actions",
        "target_environment",
    } <= schema["properties"].keys()


def test_artifact_receipt_and_quantity_contracts_are_explicit() -> None:
    receipt = ArtifactReceipt(
        artifact_id="artifact:outcar",
        uri="s3://chem-compute-artifacts/runs/run.demo/OUTCAR",
        sha256="0" * 64,
        byte_size=123,
        media_type="text/plain",
        role=ArtifactRole.RAW_OUTPUT,
        producing_run_id="run.demo",
    )
    energy = Quantity(
        kind=QuantityKind.ENERGY,
        value=-10.5,
        unit="eV",
        uncertainty=None,
    )
    gate = GateResult(
        gate_id="vasp.energy",
        status=GateStatus.PASS,
        message="energy parsed",
        evidence_refs=[receipt.artifact_id],
        metrics={"energy": energy},
    )

    assert receipt.role == ArtifactRole.RAW_OUTPUT
    assert gate.metrics["energy"].unit == "eV"
    assert RunStatus.SUCCEEDED == "succeeded"
