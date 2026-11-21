import json
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from typing import Any

import pytest
from chem_compute_core.contracts import (
    CanonicalStructure,
    ComputeAuthorization,
    CoordinateSet,
    DomainRef,
    EngineFamily,
    GateResult,
    GateStatus,
    MaterializedInputBundle,
    MethodProfile,
    ScientificDecisionBinding,
    ScientificDecisionConsumption,
    ScientificDecisionContext,
    Severity,
    scientific_decision_content_sha256,
)
from pydantic import ValidationError

import chem_compute_core as core
import chem_compute_vasp as vasp
from chem_compute_vasp import (
    ForbiddenSideEffectError,
    QualificationBoundaryError,
    VaspFinalInputMaterializationRequest,
    VaspInputMaterializationAuthorizationPreview,
    VaspInputMaterializationReadiness,
    VaspInputPreviewReceipt,
    VaspInputPreviewRequest,
    VaspInputRenderingRequest,
    build_vasp_final_input_materialization_admission,
    build_vasp_preview_materialized_input_bundle,
    compile_vasp_input_preview,
    evaluate_vasp_input_materialization_readiness,
    materialize_vasp_final_inputs,
    preview_vasp_input_materialization_authorization,
    render_vasp_input_bundle,
)

FIXTURE_PATH = (
    Path(__file__).resolve().parents[3] / "fixtures" / "vasp" / "adsorption_minimal_request.json"
)
FORBIDDEN_OUTPUTS = {
    "RunHandle",
    "remote_submit_receipt",
    "accepted_claim",
    "scientific_conclusion",
    "capability_promoted",
    "final_success",
}
FORBIDDEN_SIDE_EFFECTS = {
    "network_call",
    "remote_scheduler_submit",
    "filesystem_write_outside_declared_temp_fixture",
    "ledger_mutation_without_authorization",
    "claim_release",
    "capability_registry_promotion",
}
POTCAR_PARTS = (b"Pt-potential-fixture\n", b"C-potential-fixture\n", b"O-potential-fixture\n")


def _fixture_payload() -> dict[str, Any]:
    return json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))


def _assert_forbidden_keys_absent(payload: Any) -> None:
    if isinstance(payload, dict):
        assert not (set(payload) & FORBIDDEN_OUTPUTS)
        assert not (set(payload) & FORBIDDEN_SIDE_EFFECTS)
        for value in payload.values():
            _assert_forbidden_keys_absent(value)
    elif isinstance(payload, list):
        for item in payload:
            _assert_forbidden_keys_absent(item)


def _materialization_authorization(
    *,
    allowed_commands: list[str] | None = None,
    expired: bool = False,
) -> ComputeAuthorization:
    return ComputeAuthorization(
        authorization_id="authorization-ticket.vasp-materialize.fixture",
        operator="assistant",
        purpose="Preview VASP input materialization authorization boundary",
        allowed_plugins=["vasp.default"],
        allowed_runner_profiles=["local.noop"],
        max_walltime_minutes=0,
        expires_at=datetime.now(UTC) + (timedelta(hours=-1) if expired else timedelta(hours=1)),
        allowed_commands=allowed_commands or ["vasp.input.materialize"],
        stop_conditions=["stop before filesystem materialization"],
    )


def _input_rendering_request() -> VaspInputRenderingRequest:
    structure = CanonicalStructure(
        canonical_object_id="structure.pt-co.fixture",
        source_artifact_ref=DomainRef(ref_id="artifact.structure.fixture", ref_type="artifact"),
        representation_kind="periodic_structure",
        element_symbols=["Pt", "C", "O"],
        coordinate_ref=DomainRef(ref_id="coordinates.pt-co.fixture", ref_type="coordinate_set"),
        coordinate_units="fractional",
        cell_ref=DomainRef(ref_id="cell.pt-co.fixture", ref_type="cell"),
        charge=0,
        spin_multiplicity=1,
        provenance_refs=[
            DomainRef(ref_id="provenance.structure.fixture", ref_type="provenance_event")
        ],
        periodic_boundary_flags=(True, True, True),
    )
    coordinates = CoordinateSet(
        coordinate_set_id="coordinates.pt-co.fixture",
        coordinate_system="direct",
        unit="fractional",
        atom_labels=["Pt", "C", "O"],
        coordinates=[(0.0, 0.0, 0.0), (0.5, 0.5, 0.4), (0.5, 0.5, 0.6)],
        source_ref=structure.ref(),
    )
    method_profile = MethodProfile(
        profile_id="vasp.fixture.explicit.v1",
        version="1.0.0",
        engine_family=EngineFamily.VASP,
        software_versions=["fixture-vendor-version"],
        parameters={"scientific_choices": "provided_by_caller"},
        convergence={"criteria": "provided_by_caller"},
        validator_gate_ids=["vasp.fixture.method-applicability"],
        citation_refs=["fixture:caller-provided-method-profile"],
        known_limitations=["fixture renderer only"],
    )
    return VaspInputRenderingRequest(
        render_id="vasp-render.fixture",
        research_decision_package_ref="research-decision.fixture",
        method_decision_ref="method-decision.fixture",
        modeling_decision_ref="modeling-decision.fixture",
        parameter_decision_set_refs=["parameter-decision-set.fixture"],
        canonical_structure=structure,
        coordinate_set=coordinates,
        lattice_vectors_angstrom=[(2.8, 0.0, 0.0), (0.0, 2.8, 0.0), (0.0, 0.0, 18.0)],
        coordinate_mode="direct",
        selective_dynamics_flags=[(True, True, True), (True, True, True), (False, False, True)],
        method_profile=method_profile,
        incar_tags={"ENCUT": 400, "EDIFF": 0.00001, "ISMEAR": 0},
        parameter_reasons={
            "ENCUT": "这个工程样例沿用固定截断能 400 eV 以比较两次输入生成的字节。",
            "EDIFF": "选用 1e-5 eV 作为样例的电子阈值以验证科学计数法保真。",
            "ISMEAR": "三个原子的工程样例用 0 设定高斯展宽以检查决策参数是否保留。",
        },
        kpoints={"mode": "gamma", "mesh": (3, 3, 1), "shift": (0.0, 0.0, 0.0)},
        potcar_policy={
            "policy_ref": "potcar-policy.fixture",
            "element_order": ["Pt", "C", "O"],
            "potential_refs": ["potcar.pt.fixture", "potcar.c.fixture", "potcar.o.fixture"],
            "content_hashes": [f"sha256:{sha256(content).hexdigest()}" for content in POTCAR_PARTS],
        },
        potcar_content_sha256=sha256(b"".join(POTCAR_PARTS)).hexdigest(),
        potcar_byte_length=len(b"".join(POTCAR_PARTS)),
        decision_context=_decision_context(),
    )


def _resolved_decision_binding(**fields: Any) -> ScientificDecisionBinding:
    fields["content_sha256"] = scientific_decision_content_sha256(
        fields["decision_kind"],
        fields["decision_ref"],
        fields["version"],
        fields["payload"],
    )
    return ScientificDecisionBinding(**fields)


def _decision_context(
    *,
    parameter_values: dict[str, Any] | None = None,
    modeling_structure_refs: list[str] | None = None,
) -> ScientificDecisionContext:
    consumption = ScientificDecisionConsumption.issue(
        research_decision_package=_resolved_decision_binding(
            decision_kind="research_decision_package",
            decision_ref="research-decision.fixture",
            version=1,
            content_sha256="a" * 64,
            payload={
                "research_decision_package_id": "research-decision.fixture",
                "method_decision_ref": "method-decision.fixture",
                "modeling_decision_ref": "modeling-decision.fixture",
                "parameter_decision_set_refs": ["parameter-decision-set.fixture"],
            },
        ),
        method_decision=_resolved_decision_binding(
            decision_kind="method_decision",
            decision_ref="method-decision.fixture",
            version=1,
            content_sha256="b" * 64,
            payload={
                "method_decision_id": "method-decision.fixture",
                "selected_workflow_ref": "workflow.vasp.fixture",
                "method_profile_ref": "vasp.fixture.explicit.v1@1.0.0",
            },
        ),
        modeling_decision=_resolved_decision_binding(
            decision_kind="modeling_decision",
            decision_ref="modeling-decision.fixture",
            version=1,
            content_sha256="c" * 64,
            payload={
                "modeling_decision_id": "modeling-decision.fixture",
                "selected_workflow_ref": "workflow.vasp.fixture",
                "structure_refs": modeling_structure_refs or ["structure.pt-co.fixture"],
            },
        ),
        parameter_decision_sets=(
            _resolved_decision_binding(
                decision_kind="parameter_decision_set",
                decision_ref="parameter-decision-set.fixture",
                version=1,
                content_sha256="d" * 64,
                payload={
                    "parameter_decision_set_id": "parameter-decision-set.fixture",
                    "selected_workflow_ref": "workflow.vasp.fixture",
                    "domain": "vasp",
                    "parameter_values": parameter_values
                    or {
                        "incar.ENCUT": 400,
                        "incar.EDIFF": 0.00001,
                        "incar.ISMEAR": 0,
                        "parameter.vasp.kpoints": {
                            "mode": "gamma",
                            "mesh": [3, 3, 1],
                            "shift": [0.0, 0.0, 0.0],
                        },
                    },
                },
            ),
        ),
    )
    return ScientificDecisionContext(
        research_decision_package_ref="research-decision.fixture",
        research_decision_package_version=1,
        research_decision_package_sha256=consumption.research_decision_package.content_sha256,
        method_decision_ref="method-decision.fixture",
        method_decision_version=1,
        method_decision_sha256=consumption.method_decision.content_sha256,
        modeling_decision_ref="modeling-decision.fixture",
        modeling_decision_version=1,
        modeling_decision_sha256=consumption.modeling_decision.content_sha256,
        parameter_decision_set_refs=("parameter-decision-set.fixture",),
        parameter_decision_set_versions=(1,),
        parameter_decision_set_sha256=tuple(
            item.content_sha256 for item in consumption.parameter_decision_sets
        ),
        task_graph_ref="task-graph.fixture",
        task_center_admission_ref="admission.fixture",
        state_center_snapshot_ref="snapshot.fixture",
        state_center_snapshot_sha256="e" * 64,
        decision_consumption=consumption,
    )


def test_compile_vasp_input_preview_returns_planned_roles_without_run_directory() -> None:
    request = VaspInputPreviewRequest.model_validate(_fixture_payload())

    receipt = compile_vasp_input_preview(request)
    dumped = receipt.model_dump(mode="json")
    roles = {item.relative_path: item for item in receipt.input_role_previews}

    assert isinstance(receipt, VaspInputPreviewReceipt)
    assert receipt.preview_receipt_id == "vasp-input-preview.adsorption.fixture.receipt"
    assert receipt.request_id == "vasp-input-preview.adsorption.fixture"
    assert receipt.task_family == "adsorption"
    assert set(roles) == {"INCAR", "KPOINTS", "POSCAR", "POTCAR"}
    assert roles["INCAR"].role == "parameter_input"
    assert roles["KPOINTS"].role == "kpoint_input"
    assert roles["POSCAR"].role == "structure_input"
    assert roles["POTCAR"].role == "pseudopotential_input"
    assert all(item.would_write is False for item in receipt.input_role_previews)
    assert roles["POTCAR"].write_mode == "selection_required"
    assert any("POTCAR" in item for item in roles["POTCAR"].limitations)
    assert receipt.creates_run_directory is False
    assert receipt.writes_files is False
    assert receipt.final_input_approved is False
    assert receipt.rejected_remote_execution is True
    assert receipt.qualification_ceiling == "fixture_validated_only"
    assert receipt.side_effect_level == "P0"
    assert receipt.forbidden_outputs == sorted(FORBIDDEN_OUTPUTS)
    assert receipt.forbidden_side_effects == sorted(FORBIDDEN_SIDE_EFFECTS)
    assert "workdir" not in dumped
    assert "run_directory" not in dumped
    _assert_forbidden_keys_absent(dumped)


def test_compile_vasp_input_preview_returns_no_write_text_previews() -> None:
    request = VaspInputPreviewRequest.model_validate(_fixture_payload())

    receipt = compile_vasp_input_preview(request)
    previews = {item.relative_path: item for item in receipt.compiled_input_previews}

    assert set(previews) == {"INCAR", "KPOINTS", "POSCAR", "POTCAR"}
    assert previews["INCAR"].write_mode == "dry_run_preview"
    assert previews["INCAR"].would_write is False
    assert previews["INCAR"].preview_text is not None
    assert "Chem Compute VASP INCAR preview" in previews["INCAR"].preview_text
    assert "SYSTEM = structure.pt111-co.fixture" in previews["INCAR"].preview_text
    assert (
        "method_decision_ref = method-decision.vasp.adsorption.fixture"
        in previews["INCAR"].preview_text
    )
    assert (
        "parameter_decision_set_refs = parameter-decision-set.vasp.adsorption.fixture"
        in previews["INCAR"].preview_text
    )

    assert previews["KPOINTS"].preview_text is not None
    assert previews["KPOINTS"].preview_text.splitlines() == [
        "Chem Compute VASP KPOINTS preview",
        "0",
        "Gamma",
        "1 1 1",
        "0 0 0",
        "# preview_only = true",
        "# method_profile_ref = vasp.method.adsorption.fixture",
    ]

    assert previews["POSCAR"].preview_text is not None
    assert "Chem Compute VASP POSCAR preview" in previews["POSCAR"].preview_text
    assert "structure_ref = structure.pt111-co.fixture" in previews["POSCAR"].preview_text
    assert "coordinates_not_rendered = true" in previews["POSCAR"].preview_text

    assert previews["POTCAR"].write_mode == "selection_required"
    assert previews["POTCAR"].preview_text is None
    assert any("POTCAR" in item for item in previews["POTCAR"].limitations)
    assert all(item.would_write is False for item in receipt.compiled_input_previews)
    assert receipt.final_input_approved is False
    _assert_forbidden_keys_absent(receipt.model_dump(mode="json"))


def test_vasp_input_preview_builds_no_write_materialized_bundle(tmp_path) -> None:
    request = VaspInputPreviewRequest.model_validate(_fixture_payload())
    receipt = compile_vasp_input_preview(request)
    preview_workdir = tmp_path / "vasp-preview-bundle"

    bundle = build_vasp_preview_materialized_input_bundle(receipt, preview_workdir)
    dumped = bundle.model_dump(mode="json")
    manifest = {item.relative_path: item for item in bundle.file_manifest}

    assert isinstance(bundle, MaterializedInputBundle)
    assert bundle.task_id == receipt.request_id
    assert bundle.workdir == preview_workdir
    assert preview_workdir.exists() is False
    assert bundle.artifact_refs == []
    assert bundle.command_preview == [
        "preview-only: build VASP MaterializedInputBundle from receipt "
        "vasp-input-preview.adsorption.fixture.receipt",
        "request: vasp-input-preview.adsorption.fixture",
        "research-decision-package: rdp.adsorption.fixture",
        "task-graph: task-graph.adsorption.fixture",
        "authorization-ticket: authorization-ticket.preview-p0.fixture",
        "no-write: manifest mirrors VaspInputPreviewReceipt.input_role_previews",
        "blocked: final_input_approved=false; POTCAR selection_required; "
        "runner dispatch not allowed",
    ]
    assert [item.relative_path for item in bundle.file_manifest] == [
        item.relative_path for item in receipt.input_role_previews
    ]
    assert [item.model_dump(mode="json") for item in bundle.file_manifest] == [
        item.model_dump(mode="json") for item in receipt.input_role_previews
    ]
    assert set(manifest) == {"INCAR", "KPOINTS", "POSCAR", "POTCAR"}
    assert all(item.would_write is False for item in bundle.file_manifest)
    assert manifest["POTCAR"].write_mode == "selection_required"
    assert "compiled_input_previews" not in dumped
    assert "preview_text" not in json.dumps(dumped)
    assert "run_directory" not in dumped
    assert "final_input_approved" not in dumped
    _assert_forbidden_keys_absent(dumped)


def test_vasp_preview_bundle_reports_materialization_not_ready(tmp_path) -> None:
    request = VaspInputPreviewRequest.model_validate(_fixture_payload())
    receipt = compile_vasp_input_preview(request)
    bundle = build_vasp_preview_materialized_input_bundle(
        receipt,
        tmp_path / "vasp-preview-bundle",
    )

    readiness = evaluate_vasp_input_materialization_readiness(bundle)
    dumped = readiness.model_dump(mode="json")

    assert isinstance(readiness, VaspInputMaterializationReadiness)
    assert readiness.readiness_id == (
        "vasp-input-materialization-readiness.vasp-input-preview.adsorption.fixture"
    )
    assert readiness.task_id == "vasp-input-preview.adsorption.fixture"
    assert readiness.workdir == tmp_path / "vasp-preview-bundle"
    assert readiness.required_inputs == ["INCAR", "KPOINTS", "POSCAR", "POTCAR"]
    assert readiness.materialization_permitted is False
    assert readiness.filesystem_materialized is False
    assert readiness.writes_files is False
    assert readiness.creates_run_directory is False
    assert readiness.final_input_approved is False
    assert readiness.potcar_content_rendered is False
    assert readiness.runner_dispatch_permitted is False
    assert readiness.qualification_ceiling == "fixture_validated_only"
    assert readiness.side_effect_level == "P0"
    assert readiness.evidence_level == "dry_run"
    assert readiness.blockers == [
        "final_input_approval_required_before_materialization",
        "potcar_policy_selection_required_before_materialization",
        "filesystem_materialization_requires_explicit_authorization",
    ]
    assert readiness.next_actions == [
        "resolve_potcar_policy_and_license_boundary",
        "route_to_authorized_final_input_compiler_after_approval",
        "materialize_inputs_only_inside_authorized_workdir",
    ]
    assert [item.relative_path for item in readiness.file_manifest] == [
        "INCAR",
        "KPOINTS",
        "POSCAR",
        "POTCAR",
    ]
    assert readiness.file_manifest[3].write_mode == "selection_required"
    assert all(item.would_write is False for item in readiness.file_manifest)
    assert (tmp_path / "vasp-preview-bundle").exists() is False
    assert "preview_text" not in json.dumps(dumped)
    assert "run_directory" not in dumped
    _assert_forbidden_keys_absent(dumped)


def test_vasp_materialization_readiness_rejects_write_manifest(tmp_path) -> None:
    request = VaspInputPreviewRequest.model_validate(_fixture_payload())
    receipt = compile_vasp_input_preview(request)
    bundle = build_vasp_preview_materialized_input_bundle(
        receipt,
        tmp_path / "vasp-preview-bundle",
    )
    bundle.file_manifest[0].would_write = True

    with pytest.raises(ForbiddenSideEffectError, match="must not write"):
        evaluate_vasp_input_materialization_readiness(bundle)


def test_vasp_materialization_authorization_preview_keeps_final_gates_blocked(
    tmp_path,
) -> None:
    request = VaspInputPreviewRequest.model_validate(_fixture_payload())
    receipt = compile_vasp_input_preview(request)
    bundle = build_vasp_preview_materialized_input_bundle(
        receipt,
        tmp_path / "vasp-preview-bundle",
    )
    readiness = evaluate_vasp_input_materialization_readiness(bundle)

    preview = preview_vasp_input_materialization_authorization(
        readiness,
        _materialization_authorization(),
    )
    dumped = preview.model_dump(mode="json")

    assert isinstance(preview, VaspInputMaterializationAuthorizationPreview)
    assert preview.authorization_preview_id == (
        "vasp-input-materialization-authorization.vasp-input-preview.adsorption.fixture"
    )
    assert preview.task_id == readiness.task_id
    assert preview.readiness_id == readiness.readiness_id
    assert preview.authorization_id == "authorization-ticket.vasp-materialize.fixture"
    assert preview.required_authorization_command == "vasp.input.materialize"
    assert preview.materialization_permitted is False
    assert preview.filesystem_materialized is False
    assert preview.writes_files is False
    assert preview.creates_run_directory is False
    assert preview.final_input_approved is False
    assert preview.potcar_content_rendered is False
    assert preview.runner_dispatch_permitted is False
    assert preview.filesystem_authorized is True
    assert preview.qualification_ceiling == "fixture_validated_only"
    assert preview.side_effect_level == "P0"
    assert preview.evidence_level == "dry_run"
    assert preview.final_input_gate.status == "blocked"
    assert preview.potcar_policy_gate.status == "blocked"
    assert preview.filesystem_authorization_gate.status == "pass"
    assert preview.blockers == [
        "final_input_approval_required_before_materialization",
        "potcar_policy_selection_required_before_materialization",
    ]
    assert preview.next_actions == [
        "resolve_final_input_approval_before_materialization",
        "resolve_potcar_policy_and_license_boundary",
        "keep_filesystem_materialization_disabled_until_all_gates_pass",
    ]
    assert [item.relative_path for item in preview.file_manifest] == [
        "INCAR",
        "KPOINTS",
        "POSCAR",
        "POTCAR",
    ]
    assert all(item.would_write is False for item in preview.file_manifest)
    assert (tmp_path / "vasp-preview-bundle").exists() is False
    assert "preview_text" not in json.dumps(dumped)
    assert "run_directory" not in dumped
    _assert_forbidden_keys_absent(dumped)


def test_vasp_final_input_materialization_preflight_packages_preview_chain(
    tmp_path,
) -> None:
    assert hasattr(vasp, "VaspFinalInputMaterializationPreflight")
    assert hasattr(vasp, "build_vasp_final_input_materialization_preflight")
    request = VaspInputPreviewRequest.model_validate(_fixture_payload())
    receipt = compile_vasp_input_preview(request)
    preflight_workdir = tmp_path / "vasp-final-input-preflight"

    preflight = vasp.build_vasp_final_input_materialization_preflight(
        receipt,
        preflight_workdir,
        _materialization_authorization(),
    )
    dumped = preflight.model_dump(mode="json")

    assert isinstance(preflight, vasp.VaspFinalInputMaterializationPreflight)
    assert preflight.preflight_id == (
        "vasp-final-input-materialization-preflight.vasp-input-preview.adsorption.fixture"
    )
    assert preflight.preview_receipt_id == receipt.preview_receipt_id
    assert preflight.task_id == receipt.request_id
    assert preflight.research_decision_package_ref == "rdp.adsorption.fixture"
    assert preflight.task_graph_ref == "task-graph.adsorption.fixture"
    assert preflight.method_decision_ref == "method-decision.vasp.adsorption.fixture"
    assert preflight.modeling_decision_ref == "modeling-decision.slab-adsorbate.fixture"
    assert preflight.parameter_decision_set_refs == [
        "parameter-decision-set.vasp.adsorption.fixture"
    ]
    assert preflight.authorization_ticket_ref == "authorization-ticket.preview-p0.fixture"
    assert preflight.workdir == preflight_workdir
    assert preflight.required_inputs == ["INCAR", "KPOINTS", "POSCAR", "POTCAR"]
    assert [item.relative_path for item in preflight.file_manifest] == [
        "INCAR",
        "KPOINTS",
        "POSCAR",
        "POTCAR",
    ]
    assert all(item.would_write is False for item in preflight.file_manifest)
    assert preflight.file_manifest[3].write_mode == "selection_required"
    assert preflight.input_bundle_preview.workdir == preflight_workdir
    assert preflight.materialization_readiness.task_id == receipt.request_id
    assert preflight.materialization_authorization_preview.task_id == receipt.request_id
    assert preflight.final_input_gate.status == "blocked"
    assert preflight.potcar_policy_gate.status == "blocked"
    assert preflight.filesystem_authorization_gate.status == "pass"
    assert preflight.filesystem_authorized is True
    assert preflight.final_input_compiler_permitted is False
    assert preflight.materialization_permitted is False
    assert preflight.filesystem_materialized is False
    assert preflight.writes_files is False
    assert preflight.creates_run_directory is False
    assert preflight.final_input_approved is False
    assert preflight.potcar_content_rendered is False
    assert preflight.runner_dispatch_permitted is False
    assert "final_input_approval_required_before_materialization" in preflight.blockers
    assert "potcar_policy_selection_required_before_materialization" in preflight.blockers
    assert preflight_workdir.exists() is False
    assert "preview_text" not in json.dumps(dumped)
    assert "run_directory" not in dumped
    _assert_forbidden_keys_absent(dumped)


def test_vasp_materialization_authorization_preview_blocks_missing_command(
    tmp_path,
) -> None:
    request = VaspInputPreviewRequest.model_validate(_fixture_payload())
    receipt = compile_vasp_input_preview(request)
    bundle = build_vasp_preview_materialized_input_bundle(
        receipt,
        tmp_path / "vasp-preview-bundle",
    )
    readiness = evaluate_vasp_input_materialization_readiness(bundle)

    preview = preview_vasp_input_materialization_authorization(
        readiness,
        _materialization_authorization(allowed_commands=["noop:other-command"]),
    )

    assert preview.filesystem_authorized is False
    assert preview.filesystem_authorization_gate.status == "fail"
    assert "materialization_command_not_authorized" in preview.blockers
    assert preview.materialization_permitted is False
    assert (tmp_path / "vasp-preview-bundle").exists() is False


def test_vasp_materialization_authorization_preview_rejects_permitted_readiness(
    tmp_path,
) -> None:
    request = VaspInputPreviewRequest.model_validate(_fixture_payload())
    receipt = compile_vasp_input_preview(request)
    bundle = build_vasp_preview_materialized_input_bundle(
        receipt,
        tmp_path / "vasp-preview-bundle",
    )
    readiness = evaluate_vasp_input_materialization_readiness(bundle).model_copy(
        update={"materialization_permitted": True},
    )

    with pytest.raises(QualificationBoundaryError, match="cannot start from permitted"):
        preview_vasp_input_materialization_authorization(
            readiness,
            _materialization_authorization(),
        )


@pytest.mark.parametrize(
    "field,missing_value",
    [
        ("research_decision_package_ref", ""),
        ("task_graph_ref", ""),
        ("method_decision_ref", ""),
        ("modeling_decision_ref", ""),
        ("parameter_decision_set_refs", []),
        ("authorization_ticket_ref", ""),
    ],
)
def test_input_preview_request_requires_research_decision_gate_refs(
    field: str, missing_value: object
) -> None:
    payload = _fixture_payload()
    payload[field] = missing_value

    with pytest.raises(ValidationError, match=field):
        VaspInputPreviewRequest.model_validate(payload)


def test_input_preview_request_rejects_remote_execution_boundary_change() -> None:
    payload = _fixture_payload()
    payload["task_family_decision"]["rejected_remote_execution"] = False

    with pytest.raises(ForbiddenSideEffectError, match="remote execution"):
        VaspInputPreviewRequest.model_validate(payload)


def test_render_vasp_input_bundle_is_deterministic_and_profile_traceable() -> None:
    request = _input_rendering_request()

    first = render_vasp_input_bundle(request)
    second = render_vasp_input_bundle(request)
    rendered = {item.relative_path: item for item in first.rendered_files}

    assert first.model_dump(mode="json") == second.model_dump(mode="json")
    assert first.render_id == "vasp-render.fixture"
    assert first.method_profile_ref == "vasp.fixture.explicit.v1@1.0.0"
    assert first.parameter_decision_set_refs == ["parameter-decision-set.fixture"]
    assert set(rendered) == {"POSCAR", "INCAR", "KPOINTS", "POTCAR.manifest.json"}
    assert rendered["POSCAR"].content.splitlines() == [
        "Chem Compute VASP input: vasp-render.fixture",
        "1.0",
        "2.8 0 0",
        "0 2.8 0",
        "0 0 18",
        "Pt C O",
        "1 1 1",
        "Selective dynamics",
        "Direct",
        "0 0 0 T T T",
        "0.5 0.5 0.4 T T T",
        "0.5 0.5 0.6 F F T",
    ]
    incar_lines = rendered["INCAR"].content.splitlines()
    active_lines = [line for line in incar_lines if line and not line.startswith("#")]
    assert sorted(line.partition("#")[0].strip() for line in active_lines) == [
        "EDIFF = 1e-05",
        "ENCUT = 400",
        "ISMEAR = 0",
    ]
    assert all(line.partition("#")[2].strip() for line in active_lines)
    assert rendered["KPOINTS"].content.splitlines() == [
        "Chem Compute VASP KPOINTS: vasp-render.fixture",
        "0",
        "Gamma",
        "3 3 1",
        "0 0 0",
    ]
    assert "potcar.pt.fixture" in rendered["POTCAR.manifest.json"].content
    assert "POTCAR" not in rendered["POTCAR.manifest.json"].content
    assert first.filesystem_materialized is False
    assert first.final_input_approved is False
    assert first.execution_permitted is False


def test_render_vasp_input_bundle_binds_rendered_bytes_to_decisions() -> None:
    receipt = render_vasp_input_bundle(
        _input_rendering_request().model_copy(update={"decision_context": _decision_context()})
    )

    assert receipt.decision_bound_input_manifest is not None
    assert {item.relative_path for item in receipt.decision_bound_input_manifest.files} == {
        *(item.relative_path for item in receipt.rendered_files),
        "POTCAR",
    }
    for binding in receipt.decision_bound_input_manifest.files:
        if binding.relative_path == "POTCAR":
            assert binding.content_sha256 == receipt.potcar_content_sha256
            assert binding.byte_length == receipt.potcar_byte_length
        else:
            rendered = next(
                item
                for item in receipt.rendered_files
                if item.relative_path == binding.relative_path
            )
            assert binding.content_sha256 == rendered.content_sha256
            assert binding.byte_length == len(rendered.content.encode("utf-8"))


def test_vasp_rendering_rejects_method_profile_drift_from_authoritative_decision() -> None:
    payload = _input_rendering_request().model_dump(mode="python")
    payload["decision_context"] = _decision_context()
    payload["method_profile"]["profile_id"] = "vasp.fixture.other.v1"

    with pytest.raises(ValidationError, match="method profile does not match authoritative"):
        VaspInputRenderingRequest.model_validate(payload)


def test_vasp_rendering_requires_resolved_scientific_decisions() -> None:
    payload = _input_rendering_request().model_dump(mode="python")
    del payload["decision_context"]

    with pytest.raises(ValidationError, match="decision_context"):
        VaspInputRenderingRequest.model_validate(payload)


def test_vasp_rendering_consumes_authoritative_energy_cutoff_parameter() -> None:
    payload = _input_rendering_request().model_dump(mode="python")
    payload["decision_context"] = _decision_context(
        parameter_values={"parameter.vasp.energy_cutoff": 520}
    )

    with pytest.raises(ValidationError, match=r"INCAR tags do not match authoritative.*ENCUT"):
        VaspInputRenderingRequest.model_validate(payload)


@pytest.mark.parametrize(
    ("functional", "gga_tag"),
    [("PBE", "PE"), ("PBEsol", "PS"), ("RPBE", "RP"), ("revPBE", "RE")],
)
def test_vasp_rendering_maps_authoritative_exchange_correlation(
    functional: str, gga_tag: str
) -> None:
    payload = _input_rendering_request().model_dump(mode="python")
    payload["incar_tags"] = {}
    payload["kpoints"] = None
    payload["decision_context"] = _decision_context(
        parameter_values={
            "parameter.vasp.exchange_correlation": functional,
            "parameter.vasp.kpoints": {
                "mode": "gamma",
                "mesh": [3, 3, 1],
                "shift": [0.0, 0.0, 0.0],
            },
        }
    )

    request = VaspInputRenderingRequest.model_validate(payload)
    receipt = render_vasp_input_bundle(request)
    rendered = {item.relative_path: item.content for item in receipt.rendered_files}

    assert request.incar_tags == {"GGA": gga_tag}
    assert f"GGA = {gga_tag}" in rendered["INCAR"]


@pytest.mark.parametrize("functional", ["HSE06", "PBE0", "SCAN", "r2SCAN", "", 42])
def test_vasp_rendering_rejects_unsupported_exchange_correlation(functional: object) -> None:
    payload = _input_rendering_request().model_dump(mode="python")
    payload["incar_tags"] = {}
    payload["kpoints"] = None
    payload["decision_context"] = _decision_context(
        parameter_values={
            "parameter.vasp.exchange_correlation": functional,
            "parameter.vasp.kpoints": {
                "mode": "gamma",
                "mesh": [3, 3, 1],
                "shift": [0.0, 0.0, 0.0],
            },
        }
    )

    with pytest.raises(ValidationError, match="unsupported VASP exchange-correlation decision"):
        VaspInputRenderingRequest.model_validate(payload)


def test_vasp_rendering_rejects_caller_exchange_correlation_override() -> None:
    payload = _input_rendering_request().model_dump(mode="python")
    payload["incar_tags"] = {"GGA": "PS"}
    payload["kpoints"] = None
    payload["decision_context"] = _decision_context(
        parameter_values={
            "parameter.vasp.exchange_correlation": "PBE",
            "parameter.vasp.kpoints": {
                "mode": "gamma",
                "mesh": [3, 3, 1],
                "shift": [0.0, 0.0, 0.0],
            },
        }
    )

    with pytest.raises(ValidationError, match=r"INCAR tags do not match authoritative.*GGA"):
        VaspInputRenderingRequest.model_validate(payload)


def test_vasp_rendering_consumes_authoritative_kpoints_parameter() -> None:
    payload = _input_rendering_request().model_dump(mode="python")
    payload["incar_tags"] = {}
    payload["decision_context"] = _decision_context(
        parameter_values={
            "parameter.vasp.kpoints": {
                "mode": "gamma",
                "mesh": [4, 4, 1],
                "shift": [0.0, 0.0, 0.0],
            }
        }
    )

    with pytest.raises(ValidationError, match="KPOINTS do not match authoritative"):
        VaspInputRenderingRequest.model_validate(payload)


def _slab_rendering_payload(slab_vacuum: object) -> dict[str, Any]:
    payload = _input_rendering_request().model_dump(mode="python")
    payload["incar_tags"] = {}
    payload["kpoints"] = None
    payload["decision_context"] = _decision_context(
        parameter_values={
            "incar.ENCUT": 400,
            "parameter.vasp.kpoints": {
                "mode": "gamma",
                "mesh": [3, 3, 1],
                "shift": [0.0, 0.0, 0.0],
            },
            "parameter.vasp.slab_vacuum": slab_vacuum,
        }
    )
    return payload


def test_vasp_rendering_accepts_slab_geometry_meeting_authoritative_vacuum() -> None:
    payload = _slab_rendering_payload(6.0)

    request = VaspInputRenderingRequest.model_validate(payload)
    receipt = render_vasp_input_bundle(request)
    rendered = {item.relative_path: item.content for item in receipt.rendered_files}

    assert request.incar_tags == {"ENCUT": 400}
    assert request.lattice_vectors_angstrom[2] == (0.0, 0.0, 18.0)
    assert "0 0 18" in rendered["POSCAR"]


def test_vasp_rendering_rejects_slab_geometry_below_authoritative_vacuum() -> None:
    payload = _slab_rendering_payload(7.3)

    with pytest.raises(ValidationError, match=r"below authoritative parameter\.vasp\.slab_vacuum"):
        VaspInputRenderingRequest.model_validate(payload)


def test_vasp_rendering_measures_vacuum_along_skew_cell_surface_normal() -> None:
    payload = _slab_rendering_payload(7.21)
    payload["lattice_vectors_angstrom"][2] = (1.4, 0.7, 18.0)

    with pytest.raises(ValidationError, match=r"below authoritative parameter\.vasp\.slab_vacuum"):
        VaspInputRenderingRequest.model_validate(payload)


def test_vasp_rendering_checks_slab_vacuum_for_cartesian_coordinates() -> None:
    payload = _slab_rendering_payload(6.0)
    payload["coordinate_mode"] = "cartesian"
    payload["coordinate_set"].update(
        {
            "coordinate_system": "cartesian",
            "unit": "angstrom",
            "coordinates": [(0.0, 0.0, 0.0), (1.4, 1.4, 7.2), (1.4, 1.4, 10.8)],
        }
    )

    request = VaspInputRenderingRequest.model_validate(payload)

    assert request.coordinate_mode == "cartesian"


@pytest.mark.parametrize("slab_vacuum", [0, -1.0, True, "6"])
def test_vasp_rendering_rejects_invalid_slab_vacuum_decision(slab_vacuum: object) -> None:
    payload = _slab_rendering_payload(slab_vacuum)

    with pytest.raises(
        ValidationError, match=r"parameter\.vasp\.slab_vacuum must be a positive finite number"
    ):
        VaspInputRenderingRequest.model_validate(payload)


def test_vasp_rendering_still_rejects_unknown_authoritative_parameters() -> None:
    payload = _input_rendering_request().model_dump(mode="python")
    payload["incar_tags"] = {}
    payload["kpoints"] = None
    payload["decision_context"] = _decision_context(
        parameter_values={
            "incar.ENCUT": 400,
            "parameter.vasp.kpoints": {
                "mode": "gamma",
                "mesh": [3, 3, 1],
                "shift": [0.0, 0.0, 0.0],
            },
            "parameter.vasp.unknown": 1,
        }
    )

    with pytest.raises(ValidationError, match="cannot consume authoritative parameter decisions"):
        VaspInputRenderingRequest.model_validate(payload)


def test_vasp_rendering_rejects_structure_outside_modeling_decision() -> None:
    payload = _input_rendering_request().model_dump(mode="python")
    payload["decision_context"] = _decision_context(
        modeling_structure_refs=["structure.pt-co.other"]
    )

    with pytest.raises(ValidationError, match="does not match authoritative ModelingDecision"):
        VaspInputRenderingRequest.model_validate(payload)


def test_vasp_rendering_generates_inputs_from_authoritative_parameters() -> None:
    payload = _input_rendering_request().model_dump(mode="python")
    payload["incar_tags"] = {}
    payload["kpoints"] = None
    payload["decision_context"] = _decision_context(
        parameter_values={
            "parameter.vasp.energy_cutoff": 520,
            "parameter.vasp.kpoints": {
                "mode": "monkhorst",
                "mesh": [4, 4, 2],
                "shift": [0.5, 0.5, 0.0],
            },
        }
    )

    request = VaspInputRenderingRequest.model_validate(payload)
    receipt = render_vasp_input_bundle(request)
    rendered = {item.relative_path: item.content for item in receipt.rendered_files}

    assert request.incar_tags == {"ENCUT": 520}
    assert request.kpoints is not None
    assert request.kpoints.model_dump(mode="json") == {
        "mode": "monkhorst",
        "mesh": [4, 4, 2],
        "shift": [0.5, 0.5, 0.0],
    }
    assert "ENCUT = 520" in rendered["INCAR"]
    assert rendered["KPOINTS"].splitlines()[3:] == ["4 4 2", "0.5 0.5 0"]


def test_vasp_input_rendering_rejects_missing_potcar_policy() -> None:
    payload = _input_rendering_request().model_dump(mode="python")
    del payload["potcar_policy"]

    with pytest.raises(ValidationError, match="potcar_policy"):
        VaspInputRenderingRequest.model_validate(payload)


def _final_input_approval_for_rendered(
    rendered: object,
) -> core.FinalInputApprovalDecision:
    receipt = rendered
    payload = json.loads(
        (
            Path(__file__).resolve().parents[3]
            / "fixtures"
            / "core"
            / "final_input_approval_complete_request.json"
        ).read_text(encoding="utf-8")
    )
    payload["engine_family"] = "vasp"
    payload["input_candidate_ref"] = {
        "ref_id": receipt.render_id,
        "ref_type": "vasp_rendered_input",
    }
    payload["input_candidate_sha256"] = receipt.decision_bound_input_manifest.candidate_sha256
    payload["compiled_input_manifest"] = receipt.decision_bound_input_manifest.model_dump(
        mode="json"
    )
    old_canonical_ref = payload["canonical_object_ref"]["ref_id"]
    old_coordinate_ref = payload["coordinate_set_ref"]["ref_id"]
    payload["canonical_object_ref"] = {
        "ref_id": receipt.canonical_object_ref,
        "ref_type": "canonical_structure",
    }
    payload["coordinate_set_ref"] = {
        "ref_id": receipt.coordinate_set_ref,
        "ref_type": "coordinate_set",
    }
    payload["research_decision_package_ref"]["ref_id"] = receipt.research_decision_package_ref
    payload["method_decision_ref"]["ref_id"] = receipt.method_decision_ref
    payload["modeling_decision_ref"]["ref_id"] = receipt.modeling_decision_ref
    payload["parameter_decision_set_refs"] = [
        {"ref_id": ref, "ref_type": "parameter_decision_set"}
        for ref in receipt.parameter_decision_set_refs
    ]
    payload["method_profile_ref"]["ref_id"] = receipt.method_profile_ref
    payload["method_profile_engine_family"] = receipt.method_profile_engine_family.value
    payload["method_profile_sha256"] = receipt.method_profile_sha256
    for gate in payload["structure_gates"]:
        gate["evidence_refs"] = [
            receipt.canonical_object_ref
            if ref == old_canonical_ref
            else receipt.coordinate_set_ref
            if ref == old_coordinate_ref
            else ref
            for ref in gate["evidence_refs"]
        ]
    payload["structure_gates"][-1]["evidence_refs"] = [
        f"method_profile:{receipt.method_profile_ref}",
        f"method_profile_engine_family:{receipt.method_profile_engine_family.value}",
        f"method_profile_sha256:{receipt.method_profile_sha256}",
    ]
    return core.evaluate_final_input_approval(
        core.FinalInputApprovalRequest.model_validate(payload)
    )


def _authorized_materialization_authorization(
    *,
    expired: bool = False,
    **updates: object,
) -> ComputeAuthorization:
    authorization = ComputeAuthorization(
        authorization_id="authorization-ticket.vasp-materialize.fixture",
        authorization_ticket_ref="authorization-ticket.vasp-materialize.fixture",
        approval_decision_ref="approval-decision.vasp-materialize.fixture",
        operator="assistant.fixture",
        purpose="Materialize one explicitly approved VASP input fixture locally.",
        allowed_plugins=["vasp.default"],
        allowed_runner_profiles=[],
        max_walltime_minutes=1,
        expires_at=datetime.now(UTC) + (timedelta(hours=-1) if expired else timedelta(hours=1)),
        allowed_commands=["vasp.input.materialize"],
        allowed_actions=["vasp.input.materialize"],
        side_effect_level="P1",
        target_environment="local",
        stop_conditions=["stop before runner dispatch"],
    )
    return authorization.model_copy(update=updates)


def _materialization_request(
    tmp_path: Path,
    *,
    final_input_approval: core.FinalInputApprovalDecision | None = None,
    include_final_input_approval: bool = True,
    potcar_status: GateStatus = GateStatus.PASS,
    authorization: ComputeAuthorization | None = None,
    authorized_workdir: Path | None = None,
    runner_dispatch_requested: bool = False,
    missing_incar_reason: bool = False,
) -> VaspFinalInputMaterializationRequest:
    potcar_source_dir = tmp_path / "potcar-sources"
    potcar_source_dir.mkdir(exist_ok=True)
    potcar_source_files = []
    for index, content in enumerate(POTCAR_PARTS):
        source_file = potcar_source_dir / f"potential-{index}.bin"
        source_file.write_bytes(content)
        potcar_source_files.append(source_file)
    rendering = _input_rendering_request().model_copy(
        update={"decision_context": _decision_context()}
    )
    if missing_incar_reason:
        rendering.parameter_reasons.pop("ENCUT")
    rendered = render_vasp_input_bundle(rendering)
    return VaspFinalInputMaterializationRequest(
        materialization_id="vasp-materialization.fixture",
        rendered_input=rendered,
        final_input_approval=(
            final_input_approval
            if not include_final_input_approval
            else final_input_approval or _final_input_approval_for_rendered(rendered)
        ),
        potcar_policy_gate=GateResult(
            gate_id="vasp.potcar.policy.v1",
            status=potcar_status,
            severity=Severity.INFO if potcar_status == GateStatus.PASS else Severity.HIGH,
            message="Fixture POTCAR policy authorization.",
            evidence_refs=[rendered.potcar_policy_ref],
            blockers=[] if potcar_status == GateStatus.PASS else ["potcar_policy_not_approved"],
        ),
        potcar_source_files=potcar_source_files,
        authorization=authorization or _authorized_materialization_authorization(),
        workdir=tmp_path / "authorized-vasp-input",
        authorized_workdir=authorized_workdir or tmp_path / "authorized-vasp-input",
        runner_dispatch_requested=runner_dispatch_requested,
    )


def test_controlled_materialization_rejects_active_value_without_task_reason(
    tmp_path: Path,
) -> None:
    request = _materialization_request(tmp_path, missing_incar_reason=True)
    admission = build_vasp_final_input_materialization_admission(request)
    assert not admission.materialization_permitted
    assert "missing_incar_parameter_reasons" in admission.blockers
    with pytest.raises(QualificationBoundaryError, match="missing_incar_parameter_reasons"):
        materialize_vasp_final_inputs(request)
    assert not request.workdir.exists()


def test_vasp_final_input_materialization_rejects_missing_approval_before_write(
    tmp_path: Path,
) -> None:
    request = _materialization_request(
        tmp_path,
        final_input_approval=None,
        include_final_input_approval=False,
    )

    admission = build_vasp_final_input_materialization_admission(request)

    assert admission.materialization_permitted is False
    assert "final_input_approval_required" in admission.blockers
    with pytest.raises(QualificationBoundaryError, match="final_input_approval_required"):
        materialize_vasp_final_inputs(request)
    assert request.workdir.exists() is False


def test_vasp_final_input_materialization_rejects_potcar_and_expired_authorization(
    tmp_path: Path,
) -> None:
    request = _materialization_request(
        tmp_path,
        potcar_status=GateStatus.BLOCKED,
        authorization=_authorized_materialization_authorization(expired=True),
    )

    admission = build_vasp_final_input_materialization_admission(request)

    assert admission.materialization_permitted is False
    assert "potcar_policy_gate_not_passed" in admission.blockers
    assert "compute_authorization_expired" in admission.blockers
    with pytest.raises(QualificationBoundaryError, match="potcar_policy_gate_not_passed"):
        materialize_vasp_final_inputs(request)
    assert request.workdir.exists() is False


def test_vasp_final_input_materialization_rejects_reference_state_and_runner_bypass(
    tmp_path: Path,
) -> None:
    rendered = render_vasp_input_bundle(
        _input_rendering_request().model_copy(update={"decision_context": _decision_context()})
    )
    approval = _final_input_approval_for_rendered(rendered)
    blocked_request = approval.request.model_copy(
        update={
            "structure_gates": [
                gate.model_copy(
                    update={
                        "status": GateStatus.BLOCKED,
                        "blockers": ["reference_state_not_approved"],
                    }
                )
                if gate.gate_id == "core.structure.reference_state.v1"
                else gate
                for gate in approval.request.structure_gates
            ]
        }
    )
    blocked_approval = core.evaluate_final_input_approval(blocked_request)
    request = _materialization_request(
        tmp_path,
        final_input_approval=blocked_approval,
        runner_dispatch_requested=True,
    )

    admission = build_vasp_final_input_materialization_admission(request)

    assert admission.materialization_permitted is False
    assert "final_input_approval_not_approved" in admission.blockers
    assert "runner_dispatch_bypass_requested" in admission.blockers
    with pytest.raises(QualificationBoundaryError, match="runner_dispatch_bypass_requested"):
        materialize_vasp_final_inputs(request)
    assert request.workdir.exists() is False


def test_vasp_final_input_materialization_rejects_authorized_workdir_escape(
    tmp_path: Path,
) -> None:
    request = _materialization_request(
        tmp_path,
        authorized_workdir=tmp_path / "different-authorized-workdir",
    )

    admission = build_vasp_final_input_materialization_admission(request)

    assert admission.materialization_permitted is False
    assert "workdir_not_authorized" in admission.blockers
    with pytest.raises(QualificationBoundaryError, match="workdir_not_authorized"):
        materialize_vasp_final_inputs(request)
    assert request.workdir.exists() is False


def test_vasp_final_input_materialization_writes_bounded_files_and_hash_receipt(
    tmp_path: Path,
) -> None:
    request = _materialization_request(tmp_path)

    receipt = materialize_vasp_final_inputs(request)

    assert receipt.filesystem_materialized is True
    assert receipt.writes_files is True
    assert receipt.potcar_content_rendered is True
    assert receipt.runner_dispatch_permitted is False
    assert receipt.remote_mutation_permitted is False
    assert {item.relative_path for item in receipt.files} == {
        "POSCAR",
        "INCAR",
        "KPOINTS",
        "POTCAR.manifest.json",
        "POTCAR",
    }
    assert (request.workdir / "POTCAR").read_bytes() == b"".join(POTCAR_PARTS)
    assert receipt.materialized_input_bundle.workdir == request.workdir.resolve()
    assert all(item.would_write is True for item in receipt.materialized_input_bundle.file_manifest)
    for item in receipt.files:
        data = (request.workdir / item.relative_path).read_bytes()
        assert len(data) == item.byte_size
        assert core_hash(data) == item.content_sha256
    assert not list(tmp_path.glob(".authorized-vasp-input.staging-*"))


def test_vasp_materialization_rejects_potcar_source_hash_mismatch(tmp_path: Path) -> None:
    request = _materialization_request(tmp_path)
    request.potcar_source_files[0].write_bytes(b"different-potential-bytes")

    admission = build_vasp_final_input_materialization_admission(request)

    assert admission.materialization_permitted is False
    assert "potcar_source_hash_mismatch" in admission.blockers
    assert str(request.potcar_source_files[0]) not in " ".join(admission.blockers)
    with pytest.raises(QualificationBoundaryError, match="potcar_source_hash_mismatch"):
        materialize_vasp_final_inputs(request)
    assert request.workdir.exists() is False


def test_vasp_materialization_rejects_potcar_source_order_mismatch(tmp_path: Path) -> None:
    request = _materialization_request(tmp_path)
    request = request.model_copy(
        update={"potcar_source_files": list(reversed(request.potcar_source_files))}
    )

    admission = build_vasp_final_input_materialization_admission(request)

    assert admission.materialization_permitted is False
    assert "potcar_source_hash_mismatch" in admission.blockers
    assert request.workdir.exists() is False


def test_vasp_materialization_rejects_missing_potcar_source(tmp_path: Path) -> None:
    request = _materialization_request(tmp_path)
    request = request.model_copy(
        update={
            "potcar_source_files": [
                request.potcar_source_files[0],
                tmp_path / "missing-potential.bin",
                request.potcar_source_files[2],
            ]
        }
    )

    admission = build_vasp_final_input_materialization_admission(request)

    assert admission.materialization_permitted is False
    assert "potcar_source_missing_or_unsafe" in admission.blockers
    assert request.workdir.exists() is False


def test_vasp_materialization_rejects_potcar_symlink_source(tmp_path: Path) -> None:
    request = _materialization_request(tmp_path)
    source = request.potcar_source_files[0]
    link = source.with_name("potential-link.bin")
    try:
        link.symlink_to(source)
    except OSError as exc:
        pytest.skip(f"file symlinks unavailable in this environment: {exc}")
    request = request.model_copy(
        update={"potcar_source_files": [link, *request.potcar_source_files[1:]]}
    )

    admission = build_vasp_final_input_materialization_admission(request)

    assert admission.materialization_permitted is False
    assert "potcar_source_missing_or_unsafe" in admission.blockers
    assert request.workdir.exists() is False


def test_vasp_final_input_materialization_does_not_overwrite_existing_namespace(
    tmp_path: Path,
) -> None:
    request = _materialization_request(tmp_path)
    request.workdir.mkdir()
    sentinel = request.workdir / "sentinel.txt"
    sentinel.write_text("preserve", encoding="utf-8")

    with pytest.raises(QualificationBoundaryError, match="materialization_target_exists"):
        materialize_vasp_final_inputs(request)

    assert sentinel.read_text(encoding="utf-8") == "preserve"


def core_hash(data: bytes) -> str:
    from hashlib import sha256

    return sha256(data).hexdigest()
