import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from chem_compute_core.contracts import (
    CanonicalStructure,
    ComputeAuthorization,
    CoordinateSet,
    DomainRef,
    EngineFamily,
    MaterializedInputBundle,
    MethodProfile,
)
from pydantic import ValidationError

import chem_compute_vasp as vasp
from chem_compute_vasp import (
    ForbiddenSideEffectError,
    QualificationBoundaryError,
    VaspInputMaterializationAuthorizationPreview,
    VaspInputMaterializationReadiness,
    VaspInputPreviewReceipt,
    VaspInputPreviewRequest,
    VaspInputRenderingRequest,
    build_vasp_preview_materialized_input_bundle,
    compile_vasp_input_preview,
    evaluate_vasp_input_materialization_readiness,
    preview_vasp_input_materialization_authorization,
    render_vasp_input_bundle,
)

FIXTURE_PATH = (
    Path(__file__).resolve().parents[3]
    / "fixtures"
    / "vasp"
    / "adsorption_minimal_request.json"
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
        expires_at=datetime.now(UTC)
        + (timedelta(hours=-1) if expired else timedelta(hours=1)),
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
        provenance_refs=[DomainRef(ref_id="provenance.structure.fixture", ref_type="provenance_event")],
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
        kpoints={"mode": "gamma", "mesh": (3, 3, 1), "shift": (0.0, 0.0, 0.0)},
        potcar_policy={
            "policy_ref": "potcar-policy.fixture",
            "element_order": ["Pt", "C", "O"],
            "potential_refs": ["potcar.pt.fixture", "potcar.c.fixture", "potcar.o.fixture"],
            "content_hashes": [
                "sha256:pt-fixture",
                "sha256:c-fixture",
                "sha256:o-fixture",
            ],
        },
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
        "vasp-input-materialization-authorization."
        "vasp-input-preview.adsorption.fixture"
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
        "vasp-final-input-materialization-preflight."
        "vasp-input-preview.adsorption.fixture"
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
    assert rendered["INCAR"].content.splitlines() == [
        "EDIFF = 1e-05",
        "ENCUT = 400",
        "ISMEAR = 0",
    ]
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


def test_vasp_input_rendering_rejects_missing_potcar_policy() -> None:
    payload = _input_rendering_request().model_dump(mode="python")
    del payload["potcar_policy"]

    with pytest.raises(ValidationError, match="potcar_policy"):
        VaspInputRenderingRequest.model_validate(payload)
