from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from typing import Any

import pytest
from chem_compute_core.contracts import (
    ArtifactReceipt,
    ArtifactRole,
    CanonicalMolecule,
    ComputeAuthorization,
    DomainRef,
    EngineFamily,
    FailureRecord,
    GateStatus,
    MaterializedInputBundle,
    MaterializedInputFile,
    ScientificDecisionBinding,
    ScientificDecisionConsumption,
    ScientificDecisionContext,
    scientific_decision_content_sha256,
)
from chem_compute_core.input_manifest import (
    compiled_input_file_binding,
    issue_decision_bound_input_manifest,
)
from chem_compute_gaussian.input_preview import _compiled_preview_bytes
from pydantic import ValidationError

import chem_compute_core as core
import chem_compute_gaussian as gaussian

FIXTURE_PATH = (
    Path(__file__).resolve().parents[3] / "fixtures" / "gaussian" / "opt_freq_minimal_request.json"
)
LOG_FIXTURE_PATH = Path(__file__).parent / "fixtures" / "gaussian_opt_freq_minimal.txt"
FINAL_INPUT_APPROVAL_FIXTURE_PATH = (
    Path(__file__).resolve().parents[3]
    / "fixtures"
    / "core"
    / "final_input_approval_complete_request.json"
)


def _fixture_payload() -> dict[str, Any]:
    return json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))


def _route_preview() -> gaussian.GaussianRoutePreview:
    return gaussian.compile_gaussian_route_preview(
        gaussian.GaussianRoutePreviewRequest.model_validate(_fixture_payload())
    )


def _canonical_molecule() -> CanonicalMolecule:
    return CanonicalMolecule(
        canonical_object_id="canonical-molecule.water.fixture",
        source_artifact_ref=DomainRef(
            ref_id="artifact.molecule.water.fixture",
            ref_type="artifact",
        ),
        representation_kind="molecule",
        element_symbols=["O", "H", "H"],
        coordinate_ref=DomainRef(
            ref_id="coordinates.water.fixture",
            ref_type="coordinate_set",
        ),
        charge=0,
        spin_multiplicity=1,
        provenance_refs=[
            DomainRef(
                ref_id="provenance.gaussian-molecule.fixture",
                ref_type="provenance_event",
            )
        ],
    )


def _molecule_preview() -> gaussian.GaussianMoleculePreview:
    route_preview = _route_preview()
    return gaussian.build_gaussian_molecule_preview(
        gaussian.GaussianMoleculePreviewRequest(
            request_id="gaussian-molecule.opt-freq.fixture",
            research_decision_package_ref=route_preview.research_decision_package_ref,
            modeling_decision_ref="modeling-decision.gaussian.water.fixture",
            parameter_decision_set_refs=["parameter-decision.gaussian.opt-freq.fixture"],
            route_preview=route_preview,
            canonical_molecule=_canonical_molecule(),
            source_refs=["DESIGN-DOC-0056", "PLAN-B009"],
        )
    )


def _input_preview() -> gaussian.GaussianInputPreviewPackage:
    preview = gaussian.build_gaussian_input_preview(_molecule_preview())
    return preview.model_copy(
        update={
            "decision_bound_input_manifest": issue_decision_bound_input_manifest(
                engine_family=EngineFamily.GAUSSIAN,
                candidate_ref=preview.input_preview_id,
                decision_context=_decision_context(),
                files=(
                    compiled_input_file_binding(
                        relative_path="gaussian-input-preview.json",
                        role="gaussian_compiled_input_preview",
                        content=_compiled_preview_bytes(preview),
                    ),
                ),
            )
        }
    )


def _resolved_decision_binding(**fields: Any) -> ScientificDecisionBinding:
    fields["content_sha256"] = scientific_decision_content_sha256(
        fields["decision_kind"],
        fields["decision_ref"],
        fields["version"],
        fields["payload"],
    )
    return ScientificDecisionBinding(**fields)


def _decision_context() -> ScientificDecisionContext:
    consumption = ScientificDecisionConsumption.issue(
        research_decision_package=_resolved_decision_binding(
            decision_kind="research_decision_package",
            decision_ref="research-decision.gaussian.fixture",
            version=1,
            content_sha256="a" * 64,
            payload={
                "research_decision_package_id": "research-decision.gaussian.fixture",
                "method_decision_ref": "method-decision.gaussian.opt-freq.fixture",
                "modeling_decision_ref": "modeling-decision.gaussian.water.fixture",
                "parameter_decision_set_refs": ["parameter-decision.gaussian.opt-freq.fixture"],
            },
        ),
        method_decision=_resolved_decision_binding(
            decision_kind="method_decision",
            decision_ref="method-decision.gaussian.opt-freq.fixture",
            version=1,
            content_sha256="b" * 64,
            payload={
                "method_decision_id": "method-decision.gaussian.opt-freq.fixture",
                "selected_workflow_ref": "workflow.gaussian.fixture",
                "method_profile_ref": "gaussian.fixture.explicit.v1@1.0.0",
            },
        ),
        modeling_decision=_resolved_decision_binding(
            decision_kind="modeling_decision",
            decision_ref="modeling-decision.gaussian.water.fixture",
            version=1,
            content_sha256="c" * 64,
            payload={
                "modeling_decision_id": "modeling-decision.gaussian.water.fixture",
                "selected_workflow_ref": "workflow.gaussian.fixture",
            },
        ),
        parameter_decision_sets=(
            _resolved_decision_binding(
                decision_kind="parameter_decision_set",
                decision_ref="parameter-decision.gaussian.opt-freq.fixture",
                version=1,
                content_sha256="d" * 64,
                payload={
                    "parameter_decision_set_id": "parameter-decision.gaussian.opt-freq.fixture",
                    "selected_workflow_ref": "workflow.gaussian.fixture",
                    "domain": "gaussian",
                    "parameter_values": {},
                },
            ),
        ),
    )
    return ScientificDecisionContext(
        research_decision_package_ref="research-decision.gaussian.fixture",
        research_decision_package_version=1,
        research_decision_package_sha256=consumption.research_decision_package.content_sha256,
        method_decision_ref="method-decision.gaussian.opt-freq.fixture",
        method_decision_version=1,
        method_decision_sha256=consumption.method_decision.content_sha256,
        modeling_decision_ref="modeling-decision.gaussian.water.fixture",
        modeling_decision_version=1,
        modeling_decision_sha256=consumption.modeling_decision.content_sha256,
        parameter_decision_set_refs=("parameter-decision.gaussian.opt-freq.fixture",),
        parameter_decision_set_versions=(1,),
        parameter_decision_set_sha256=tuple(
            item.content_sha256 for item in consumption.parameter_decision_sets
        ),
        task_graph_ref="task-graph.gaussian.fixture",
        task_center_admission_ref="admission.gaussian.fixture",
        state_center_snapshot_ref="snapshot.gaussian.fixture",
        state_center_snapshot_sha256="e" * 64,
        decision_consumption=consumption,
    )


def _final_input_approval(
    preview: gaussian.GaussianInputPreviewPackage,
) -> core.FinalInputApprovalDecision:
    payload = json.loads(FINAL_INPUT_APPROVAL_FIXTURE_PATH.read_text(encoding="utf-8"))
    payload["engine_family"] = "gaussian"
    payload["input_candidate_ref"] = {
        "ref_id": preview.input_preview_id,
        "ref_type": "gaussian_input_preview",
    }
    payload["input_candidate_sha256"] = preview.decision_bound_input_manifest.candidate_sha256
    payload["compiled_input_manifest"] = preview.decision_bound_input_manifest.model_dump(
        mode="json"
    )
    old_canonical_ref = payload["canonical_object_ref"]["ref_id"]
    old_coordinate_ref = payload["coordinate_set_ref"]["ref_id"]
    payload["canonical_object_ref"] = {
        "ref_id": preview.canonical_object_ref,
        "ref_type": "canonical_molecule",
    }
    payload["coordinate_set_ref"] = {
        "ref_id": preview.coordinate_set_ref,
        "ref_type": "coordinate_set",
    }
    payload["research_decision_package_ref"]["ref_id"] = preview.research_decision_package_ref
    payload["modeling_decision_ref"]["ref_id"] = preview.modeling_decision_ref
    payload["method_decision_ref"]["ref_id"] = preview.method_decision_ref
    payload["parameter_decision_set_refs"] = [
        {"ref_id": ref, "ref_type": "parameter_decision_set"}
        for ref in preview.parameter_decision_set_refs
    ]
    payload["method_profile_ref"]["ref_id"] = preview.method_profile_ref
    payload["method_profile_engine_family"] = preview.method_profile_engine_family.value
    payload["method_profile_sha256"] = preview.method_profile_sha256
    for gate in payload["structure_gates"]:
        gate["evidence_refs"] = [
            preview.canonical_object_ref
            if ref == old_canonical_ref
            else preview.coordinate_set_ref
            if ref == old_coordinate_ref
            else ref
            for ref in gate["evidence_refs"]
        ]
    payload["structure_gates"][-1]["evidence_refs"] = [
        f"method_profile:{preview.method_profile_ref}",
        f"method_profile_engine_family:{preview.method_profile_engine_family.value}",
        f"method_profile_sha256:{preview.method_profile_sha256}",
    ]
    request = core.FinalInputApprovalRequest.model_validate(payload)
    return core.evaluate_final_input_approval(request)


def _gaussian_runner_submit_preflight_request(
    tmp_path: Path,
    *,
    final_input_approval: core.FinalInputApprovalDecision | None = None,
    expected_artifact_roles: list[str] | None = None,
) -> gaussian.GaussianRunnerSubmitPreflightRequest:
    return gaussian.GaussianRunnerSubmitPreflightRequest(
        request_id="gaussian-runner-submit.fixture",
        mission_ref=DomainRef(
            ref_id="mission.gaussian.fixture",
            ref_type="mission",
        ),
        task_graph_ref=DomainRef(
            ref_id="task-graph.gaussian.fixture",
            ref_type="task_graph",
        ),
        node_ref=DomainRef(
            ref_id="node.gaussian.opt-freq.fixture",
            ref_type="task_node",
        ),
        capability_ref=DomainRef(
            ref_id="capability.gaussian.opt-freq.run",
            ref_type="capability",
        ),
        input_preview=_input_preview(),
        materialized_input_bundle=MaterializedInputBundle(
            task_id="task.gaussian.runner-submit.fixture",
            workdir=tmp_path / "gaussian-runner-submit",
            artifact_refs=["artifact.gaussian.input.fixture"],
            command_preview=["g16 < input.gjf > input.log"],
            file_manifest=[
                MaterializedInputFile(
                    relative_path="input.gjf",
                    role="gjf_input",
                    description="Approved Gaussian input deck.",
                    write_mode="materialized_by_authorized_input_step",
                )
            ],
        ),
        final_input_approval=final_input_approval,
        authorization=ComputeAuthorization(
            authorization_id="authorization.gaussian.runner-submit.fixture",
            operator="codex-gpt-5",
            purpose="Gaussian runner submit preflight fixture.",
            allowed_plugins=["gaussian.default"],
            allowed_runner_profiles=["runner.slurm.fixture"],
            max_walltime_minutes=120,
            expires_at=datetime.now(UTC) + timedelta(hours=1),
            allowed_commands=["g16 < input.gjf > input.log"],
            max_nodes=2,
            max_cpus=32,
            stop_conditions=[
                "stop on scheduler failure",
                "stop on Gaussian error termination",
                "stop on artifact collection failure",
            ],
        ),
        resource_envelope=gaussian.GaussianResourceEnvelope(
            runner_profile_ref="runner.slurm.fixture",
            node_count=1,
            cpu_count=16,
            walltime_minutes=90,
            stop_conditions=[
                "stop on scheduler failure",
                "stop on Gaussian error termination",
                "stop on artifact collection failure",
            ],
        ),
        expected_artifact_roles=expected_artifact_roles
        or [
            "gjf_input",
            "gaussian_log",
            "checkpoint",
            "formatted_checkpoint",
            "stdout_log",
            "stderr_log",
        ],
        submission_command="g16 < input.gjf > input.log",
    )


def test_gaussian_molecule_and_input_previews_stay_local_without_final_gjf() -> None:
    molecule_preview = _molecule_preview()
    input_preview = gaussian.build_gaussian_input_preview(molecule_preview)
    dumped = input_preview.model_dump(mode="json")

    assert isinstance(molecule_preview, gaussian.GaussianMoleculePreview)
    assert molecule_preview.preview_id == "gaussian-molecule.opt-freq.fixture.preview"
    assert molecule_preview.canonical_molecule_ref == "canonical-molecule.water.fixture"
    assert molecule_preview.charge == 0
    assert molecule_preview.spin_multiplicity == 1
    assert molecule_preview.planned_molecule_roles == [
        "molecule",
        "charge_spin_resolved",
        "opt_freq_route_preview",
    ]
    assert molecule_preview.molecule_preview_ready is True
    assert molecule_preview.geometry_materialized is False
    assert molecule_preview.final_molecule_approved is False
    assert molecule_preview.rejected_remote_execution is True
    assert molecule_preview.evidence_level == "dry_run"
    assert molecule_preview.qualification_ceiling == "fixture_validated_only"

    assert isinstance(input_preview, gaussian.GaussianInputPreviewPackage)
    assert input_preview.gjf_preview_ready is True
    assert input_preview.writes_files is False
    assert input_preview.creates_run_directory is False
    assert input_preview.final_input_approved is False
    assert input_preview.task_graph_ref == "task-graph.gaussian.fixture"
    assert input_preview.route_lines == [
        "# method.gaussian.b3lyp.fixture/basis.6-31g-star.fixture opt freq"
    ]
    assert input_preview.charge_multiplicity_line == "0 1"
    assert input_preview.input_sections == [
        "link0",
        "route",
        "title",
        "charge_multiplicity",
        "molecule_geometry_ref",
    ]
    assert "RunHandle" not in dumped
    assert "scientific_conclusion" not in dumped
    assert "accepted_claim" not in dumped


def test_gaussian_preflight_and_execution_preview_block_submit() -> None:
    preflight = gaussian.evaluate_gaussian_local_preflight(_input_preview())
    execution_preview = gaussian.build_gaussian_execution_preview(preflight)
    dumped = execution_preview.model_dump(mode="json")

    assert isinstance(preflight, gaussian.GaussianLocalPreflightPackage)
    assert preflight.preflight_passed is False
    assert preflight.ready_for_authorization is False
    assert preflight.runner_dispatch_permitted is False
    assert preflight.filesystem_materialized is False
    assert preflight.final_input_approved is False
    assert [gate.status for gate in preflight.gates] == [
        GateStatus.PASS,
        GateStatus.PASS,
        GateStatus.BLOCKED,
        GateStatus.BLOCKED,
    ]
    assert "final_input_approval_required_before_materialization" in preflight.blockers
    assert "real_compute_authorization_required_before_submit" in preflight.blockers

    assert isinstance(execution_preview, gaussian.GaussianExecutionPreview)
    assert execution_preview.scheduler_submit_permitted is False
    assert execution_preview.remote_mutation_permitted is False
    assert execution_preview.runner_dispatch_permitted is False
    assert execution_preview.rejected_remote_execution is True
    assert execution_preview.expected_artifact_roles == [
        "gjf_input",
        "gaussian_log",
        "checkpoint",
        "formatted_checkpoint",
        "stdout_log",
        "stderr_log",
    ]
    assert any("blocked" in item for item in execution_preview.command_preview)
    assert "external_id" not in dumped
    assert "run_handle" not in dumped


def test_gaussian_runner_submit_preflight_blocks_missing_final_approval(tmp_path) -> None:
    request = _gaussian_runner_submit_preflight_request(tmp_path)

    package = gaussian.build_gaussian_runner_submit_package(request)

    assert package.preflight_passed is False
    assert package.runner_submit_request is None
    assert "final_input_approval_required" in package.blockers
    assert package.runner_dispatch_permitted is False
    assert package.remote_mutation_permitted is False
    assert package.next_actions == [
        "resolve_preflight_blockers",
        "do_not_create_runner_submit_request_until_all_gates_pass",
    ]


def test_gaussian_runner_submit_preflight_builds_core_request_without_dispatch(
    tmp_path,
) -> None:
    request = _gaussian_runner_submit_preflight_request(
        tmp_path,
        final_input_approval=_final_input_approval(_input_preview()),
    )

    package = gaussian.build_gaussian_runner_submit_package(request)

    assert package.preflight_passed is True
    assert package.runner_submit_request is not None
    assert package.runner_submit_request.runner_profile_id == "runner.slurm.fixture"
    assert (
        package.runner_submit_request.execution_package.authorization_ticket_ref.ref_id
        == "authorization.gaussian.runner-submit.fixture"
    )
    assert (
        package.runner_submit_request.input_bundle.task_id == "task.gaussian.runner-submit.fixture"
    )
    assert (
        package.runner_submit_request.execution_package.materialized_input_refs[0].ref_id
        == "materialized-input-bundle.task.gaussian.runner-submit.fixture"
    )
    assert (
        package.runner_submit_request.execution_package.expected_artifact_roles
        == package.expected_artifact_roles
    )
    assert package.resource_envelope.stop_conditions == (
        package.runner_submit_request.authorization.stop_conditions
    )
    assert package.runner_dispatch_permitted is False
    assert package.remote_mutation_permitted is False
    assert package.side_effect_level == "P0"
    assert package.qualification_ceiling == "engineering_validation"


def test_gaussian_runner_submit_preflight_blocks_missing_gjf_manifest(
    tmp_path,
) -> None:
    request = _gaussian_runner_submit_preflight_request(
        tmp_path,
        final_input_approval=_final_input_approval(_input_preview()),
    )
    incomplete_bundle = request.materialized_input_bundle.model_copy(update={"file_manifest": []})

    package = gaussian.build_gaussian_runner_submit_package(
        request.model_copy(update={"materialized_input_bundle": incomplete_bundle})
    )

    assert package.preflight_passed is False
    assert package.runner_submit_request is None
    assert "gaussian_gjf_materialized_input_required" in package.blockers


def test_gaussian_runner_submit_preflight_blocks_missing_expected_log_and_checkpoint(
    tmp_path,
) -> None:
    request = _gaussian_runner_submit_preflight_request(
        tmp_path,
        final_input_approval=_final_input_approval(_input_preview()),
        expected_artifact_roles=["gjf_input", "gaussian_log"],
    )

    package = gaussian.build_gaussian_runner_submit_package(request)

    assert package.preflight_passed is False
    assert package.runner_submit_request is None
    assert "gaussian_expected_artifact_roles_incomplete" in package.blockers


def test_gaussian_runner_submit_preflight_blocks_authorization_scope_mismatch(
    tmp_path,
) -> None:
    request = _gaussian_runner_submit_preflight_request(
        tmp_path,
        final_input_approval=_final_input_approval(_input_preview()),
    )
    unauthorized = request.authorization.model_copy(update={"allowed_commands": []})

    package = gaussian.build_gaussian_runner_submit_package(
        request.model_copy(update={"authorization": unauthorized})
    )

    assert package.preflight_passed is False
    assert package.runner_submit_request is None
    assert "authorization_submission_command_not_allowed" in package.blockers


def test_gaussian_runner_submit_preflight_blocks_resource_budget_excess(
    tmp_path,
) -> None:
    request = _gaussian_runner_submit_preflight_request(
        tmp_path,
        final_input_approval=_final_input_approval(_input_preview()),
    )
    over_budget = request.resource_envelope.model_copy(update={"cpu_count": 33})

    package = gaussian.build_gaussian_runner_submit_package(
        request.model_copy(update={"resource_envelope": over_budget})
    )

    assert package.preflight_passed is False
    assert package.runner_submit_request is None
    assert "authorization_cpu_budget_exceeded" in package.blockers


def test_gaussian_runner_submit_preflight_blocks_missing_authorized_stop_condition(
    tmp_path,
) -> None:
    request = _gaussian_runner_submit_preflight_request(
        tmp_path,
        final_input_approval=_final_input_approval(_input_preview()),
    )
    incomplete_stop_conditions = request.authorization.model_copy(
        update={
            "stop_conditions": [
                "stop on scheduler failure",
                "stop on artifact collection failure",
            ]
        }
    )

    package = gaussian.build_gaussian_runner_submit_package(
        request.model_copy(update={"authorization": incomplete_stop_conditions})
    )

    assert package.preflight_passed is False
    assert package.runner_submit_request is None
    assert "authorization_stop_conditions_incomplete" in package.blockers


def test_gaussian_parse_thermochemistry_and_recovery_stay_fixture_bound() -> None:
    artifact = ArtifactReceipt(
        artifact_id="artifact.fixture.gaussian-log.opt-freq",
        uri=f"fixture://{LOG_FIXTURE_PATH.name}",
        sha256="c" * 64,
        byte_size=LOG_FIXTURE_PATH.stat().st_size,
        media_type="text/plain",
        role=ArtifactRole.RAW_OUTPUT,
        producing_run_id="run.fixture.gaussian.opt-freq",
    )

    parsed_package = gaussian.parse_gaussian_log_fixture(
        task_id="task.gaussian.opt-freq.fixture",
        artifact=artifact,
        text=LOG_FIXTURE_PATH.read_text(encoding="utf-8"),
    )
    analysis = gaussian.analyze_gaussian_thermochemistry(
        parsed_package.parsed_result,
    )
    recovery = gaussian.classify_gaussian_failure(
        FailureRecord(
            run_id="run.fixture.gaussian.opt-freq",
            failure_type="scf_convergence",
            message="SCF convergence was not proven by fixture replay.",
            evidence_refs=[parsed_package.parser_quality_gate.gate_id],
        )
    )

    assert isinstance(parsed_package, gaussian.GaussianParsedOutputPackage)
    assert parsed_package.parser_quality_gate.status == GateStatus.PASS
    assert parsed_package.parsed_result.data["last_scf_energy_hartree"] == -76.4
    assert parsed_package.parsed_result.data["imaginary_frequency_count"] == 0
    assert parsed_package.evidence_record.level == "parser_replay"
    assert parsed_package.claim_eligibility_ceiling == "engineering_validation"
    assert parsed_package.rejected_scientific_claims == [
        "thermochemistry_final",
        "reaction_profile_final",
        "published_scientific_conclusion",
    ]

    assert analysis.summary["claim_eligibility_ceiling"] == "engineering_validation"
    assert analysis.summary["normal_termination"] is True
    assert analysis.gate_results[0].status == GateStatus.BLOCKED
    assert "authorized_real_compute_required" in analysis.gate_results[0].blockers
    assert "reference_state_required" in analysis.gate_results[0].blockers
    assert "citation_gate_required" in analysis.gate_results[0].blockers

    assert recovery.recoverable is True
    assert recovery.strategy == "gaussian_retry_preparation_requires_review"
    assert recovery.gate_result is not None
    assert recovery.gate_result.status == GateStatus.BLOCKED
    assert "add_scf_xqc" in recovery.actions


def test_gaussian_final_input_approval_consumes_only_bound_core_decisions() -> None:
    preview = _input_preview()
    approval = _final_input_approval(preview)

    accepted = gaussian.validate_gaussian_final_input_approval(preview, approval)
    missing_reference = core.evaluate_final_input_approval(
        approval.request.model_copy(update={"reference_state_ref": None})
    )
    blocked = gaussian.validate_gaussian_final_input_approval(
        preview,
        missing_reference,
    )
    mismatched = gaussian.validate_gaussian_final_input_approval(
        preview.model_copy(update={"input_preview_id": "gaussian-input-preview.other"}),
        approval,
    )
    changed_content = gaussian.validate_gaussian_final_input_approval(
        preview.model_copy(update={"route_lines": ["#p hf/sto-3g"]}),
        approval,
    )
    changed_structure = gaussian.validate_gaussian_final_input_approval(
        preview.model_copy(update={"canonical_object_ref": "canonical-molecule.other"}),
        approval,
    )

    assert accepted.status == GateStatus.PASS
    assert blocked.status == GateStatus.BLOCKED
    assert "missing_reference_state_ref" in blocked.blockers
    assert mismatched.status == GateStatus.FAIL
    assert "final_input_approval_candidate_mismatch" in mismatched.blockers
    assert changed_content.status == GateStatus.FAIL
    assert "gaussian_compiled_input_manifest_content_mismatch" in changed_content.blockers
    assert changed_structure.status == GateStatus.FAIL
    assert "gaussian_compiled_input_manifest_content_mismatch" in changed_structure.blockers
    unbound = gaussian.validate_gaussian_final_input_approval(
        preview.model_copy(update={"decision_bound_input_manifest": None}),
        approval,
    )
    assert unbound.status == GateStatus.FAIL
    assert "gaussian_compiled_input_manifest_required" in unbound.blockers


def test_gaussian_runner_submit_preflight_rejects_tampered_core_approval(
    tmp_path: Path,
) -> None:
    approval = _final_input_approval(_input_preview())
    tampered = approval.model_copy(update={"execution_authorized": True})

    with pytest.raises(ValidationError, match="cannot authorize side effects"):
        _gaussian_runner_submit_preflight_request(
            tmp_path,
            final_input_approval=tampered,
        )


def _rendered_gaussian_input(
    preview: gaussian.GaussianInputPreviewPackage,
) -> gaussian.GaussianGjfRenderingReceipt:
    gjf_text = (
        "%chk=water.fixture.chk\n"
        "%mem=1024MB\n"
        "%nprocshared=2\n"
        "#p hf/sto-3g sp\n\n"
        "Water fixture\n\n"
        "0 1\n"
        "O 0.000000 0.000000 0.000000\n"
        "H 0.000000 0.000000 0.960000\n\n"
    )
    manifest = issue_decision_bound_input_manifest(
        engine_family=EngineFamily.GAUSSIAN,
        candidate_ref=preview.input_preview_id,
        decision_context=_decision_context(),
        files=(
            compiled_input_file_binding(
                relative_path="input.gjf",
                role="gaussian_input",
                content=gjf_text.encode("utf-8"),
            ),
        ),
    )
    return gaussian.GaussianGjfRenderingReceipt(
        render_id="gaussian-gjf-render.materialization.fixture",
        input_preview_ref=preview.input_preview_id,
        method_profile_ref=preview.method_profile_ref,
        route_line="#p hf/sto-3g sp",
        gjf_text=gjf_text,
        compiled_bytes_sha256=sha256(gjf_text.encode("utf-8")).hexdigest(),
        decision_bound_input_manifest=manifest,
    )


def _materialization_authorization(*, allowed: bool = True) -> ComputeAuthorization:
    return ComputeAuthorization(
        authorization_id="authorization.gaussian.materialization.fixture",
        operator="codex-test",
        purpose="Gaussian final input materialization fixture.",
        allowed_plugins=["gaussian.default"],
        allowed_runner_profiles=[],
        max_walltime_minutes=10,
        expires_at=datetime.now(UTC) + timedelta(hours=1),
        allowed_commands=["gaussian.input.materialize"] if allowed else [],
        stop_conditions=["stop on filesystem mismatch"],
        authorization_ticket_ref="authorization.gaussian.materialization.fixture",
        approval_decision_ref="approval.gaussian.materialization.fixture",
        side_effect_level="P2",
        allowed_actions=["gaussian.input.materialize"] if allowed else [],
        target_environment="local",
    )


def _materialization_request(
    tmp_path: Path,
    *,
    rendered: gaussian.GaussianGjfRenderingReceipt,
    approval: core.FinalInputApprovalDecision | None,
    authorization: ComputeAuthorization,
) -> gaussian.GaussianInputMaterializationRequest:
    authorized_root = tmp_path / "authorized"
    authorized_root.mkdir()
    return gaussian.GaussianInputMaterializationRequest(
        materialization_id="gaussian-materialization.fixture",
        input_preview=_input_preview(),
        rendered_input=rendered,
        final_input_approval=approval,
        authorization=authorization,
        workdir=authorized_root / "task-0001",
        authorized_workdir=authorized_root,
    )


def test_gaussian_final_input_materialization_writes_and_reads_back_approved_bytes(
    tmp_path: Path,
) -> None:
    preview = _input_preview()
    rendered = _rendered_gaussian_input(preview)
    approval = _final_input_approval(preview).request.model_copy(
        update={
            "input_candidate_sha256": rendered.decision_bound_input_manifest.candidate_sha256,
            "compiled_input_manifest": rendered.decision_bound_input_manifest,
        }
    )
    decision = core.evaluate_final_input_approval(approval)

    receipt = gaussian.materialize_gaussian_final_input(
        _materialization_request(
            tmp_path,
            rendered=rendered,
            approval=decision,
            authorization=_materialization_authorization(),
        )
    )

    path = receipt.workdir / "input.gjf"
    data = path.read_bytes()
    assert data == rendered.gjf_text.encode("utf-8")
    assert receipt.readback_verified is True
    assert receipt.files[0].byte_size == len(data)
    assert receipt.files[0].content_sha256 == sha256(data).hexdigest()
    assert receipt.runner_dispatch_permitted is False


def test_gaussian_final_input_materialization_rejects_existing_target(
    tmp_path: Path,
) -> None:
    preview = _input_preview()
    rendered = _rendered_gaussian_input(preview)
    approval_request = _final_input_approval(preview).request.model_copy(
        update={
            "input_candidate_sha256": rendered.decision_bound_input_manifest.candidate_sha256,
            "compiled_input_manifest": rendered.decision_bound_input_manifest,
        }
    )
    authorized_root = tmp_path / "authorized"
    target = authorized_root / "task-0001"
    target.mkdir(parents=True)
    with pytest.raises(
        gaussian.GaussianQualificationBoundaryError, match="materialization_target_exists"
    ):
        gaussian.materialize_gaussian_final_input(
            gaussian.GaussianInputMaterializationRequest(
                materialization_id="gaussian-materialization.existing",
                input_preview=preview,
                rendered_input=rendered,
                final_input_approval=core.evaluate_final_input_approval(approval_request),
                authorization=_materialization_authorization(),
                workdir=target,
                authorized_workdir=authorized_root,
            )
        )


def test_gaussian_final_input_materialization_rejects_manifest_mismatch(
    tmp_path: Path,
) -> None:
    preview = _input_preview()
    rendered = _rendered_gaussian_input(preview)
    mismatched_approval = _final_input_approval(preview).request.model_copy(
        update={
            "input_candidate_sha256": rendered.decision_bound_input_manifest.candidate_sha256,
        }
    )
    with pytest.raises(
        gaussian.GaussianQualificationBoundaryError,
        match="compiled_input_manifest_candidate_sha256_mismatch",
    ):
        gaussian.materialize_gaussian_final_input(
            _materialization_request(
                tmp_path,
                rendered=rendered,
                approval=core.evaluate_final_input_approval(mismatched_approval),
                authorization=_materialization_authorization(),
            )
        )


def test_gaussian_final_input_materialization_rejects_missing_authorization(
    tmp_path: Path,
) -> None:
    preview = _input_preview()
    rendered = _rendered_gaussian_input(preview)
    approval_request = _final_input_approval(preview).request.model_copy(
        update={
            "input_candidate_sha256": rendered.decision_bound_input_manifest.candidate_sha256,
            "compiled_input_manifest": rendered.decision_bound_input_manifest,
        }
    )
    with pytest.raises(
        gaussian.GaussianQualificationBoundaryError,
        match="action_not_authorized",
    ):
        gaussian.materialize_gaussian_final_input(
            _materialization_request(
                tmp_path,
                rendered=rendered,
                approval=core.evaluate_final_input_approval(approval_request),
                authorization=_materialization_authorization(allowed=False),
            )
        )
