import json
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from typing import Any

import pytest
from chem_compute_core.contracts import (
    ArtifactReceipt,
    ArtifactRole,
    CanonicalStructure,
    CompiledInputFileBinding,
    ComputeAuthorization,
    DomainRef,
    EngineFamily,
    FailureRecord,
    GateResult,
    GateStatus,
    MaterializedInputBundle,
    MaterializedInputFile,
    ScientificDecisionBinding,
    ScientificDecisionConsumption,
    ScientificDecisionContext,
    Severity,
    scientific_decision_content_sha256,
)
from chem_compute_core.input_manifest import (
    compiled_input_file_binding,
    issue_decision_bound_input_manifest,
)
from pydantic import ValidationError

import chem_compute_core as core
import chem_compute_vasp as vasp
from chem_compute_vasp import (
    VaspInputPreviewRequest,
    VaspInputRenderingReceipt,
    VaspRenderedInputFile,
    VaspResourceEnvelope,
    VaspRunnerSubmitPreflightRequest,
    build_vasp_runner_submit_package,
    compile_vasp_input_preview,
)

FIXTURE_PATH = (
    Path(__file__).resolve().parents[3] / "fixtures" / "vasp" / "adsorption_minimal_request.json"
)
OSZICAR_FIXTURE_PATH = Path(__file__).parent / "fixtures" / "oszicar_minimal_converged.txt"
FINAL_INPUT_APPROVAL_FIXTURE_PATH = (
    Path(__file__).resolve().parents[3]
    / "fixtures"
    / "core"
    / "final_input_approval_complete_request.json"
)
METHOD_PROFILE_SHA256 = "a" * 64


def _fixture_payload() -> dict[str, Any]:
    return json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))


def _canonical_structure() -> CanonicalStructure:
    return CanonicalStructure(
        canonical_object_id="canonical-structure.pt111-co.fixture",
        source_artifact_ref=DomainRef(
            ref_id="artifact.structure.pt111-co.fixture",
            ref_type="artifact",
        ),
        representation_kind="periodic_structure",
        element_symbols=["Pt", "C", "O"],
        coordinate_ref=DomainRef(
            ref_id="coordinates.pt111-co.fixture",
            ref_type="coordinate_set",
        ),
        cell_ref=DomainRef(ref_id="cell.pt111.fixture", ref_type="periodic_cell"),
        charge=0,
        spin_multiplicity=1,
        provenance_refs=[
            DomainRef(
                ref_id="provenance.structure-preview.fixture",
                ref_type="provenance_event",
            )
        ],
    )


def _authorization() -> ComputeAuthorization:
    return ComputeAuthorization(
        authorization_id="authorization-ticket.vasp-domain.fixture",
        operator="assistant",
        purpose="Preview VASP local domain chain boundaries",
        allowed_plugins=["vasp.default"],
        allowed_runner_profiles=["local.noop"],
        max_walltime_minutes=0,
        expires_at=datetime.now(UTC) + timedelta(hours=1),
        allowed_commands=["vasp.input.materialize"],
        stop_conditions=["stop before final input or runner submission"],
    )


def _input_preflight(tmp_path):
    request = VaspInputPreviewRequest.model_validate(_fixture_payload())
    receipt = compile_vasp_input_preview(request)
    return vasp.build_vasp_final_input_materialization_preflight(
        receipt,
        tmp_path / "vasp-domain-preview",
        _authorization(),
    )


def _rendering_receipt() -> VaspInputRenderingReceipt:
    potcar_content = b"domain-fixture-potcar"
    potcar_digest = sha256(potcar_content).hexdigest()

    def rendered_file(relative_path: str, role: str, content: str) -> VaspRenderedInputFile:
        return VaspRenderedInputFile(
            relative_path=relative_path,
            role=role,
            content=content,
            content_sha256=sha256(content.encode("utf-8")).hexdigest(),
        )

    receipt = VaspInputRenderingReceipt(
        render_id="vasp-render.domain-preflight.fixture",
        canonical_object_ref=_canonical_structure().canonical_object_id,
        coordinate_set_ref=_canonical_structure().coordinate_ref.ref_id,
        research_decision_package_ref="research-decision.vasp.fixture",
        method_decision_ref="method-decision.vasp.fixture",
        modeling_decision_ref="modeling-decision.vasp.fixture",
        parameter_decision_set_refs=["parameter-decision-set.vasp.fixture"],
        method_profile_ref="vasp.fixture.explicit.v1@1.0.0",
        method_profile_engine_family=EngineFamily.VASP,
        method_profile_sha256=METHOD_PROFILE_SHA256,
        potcar_policy_ref="potcar-policy.vasp.fixture",
        potcar_content_sha256=potcar_digest,
        potcar_byte_length=len(potcar_content),
        rendered_files=[
            rendered_file("POSCAR", "structure_input", "poscar"),
            rendered_file("INCAR", "parameter_input", "incar"),
            rendered_file("KPOINTS", "kpoint_input", "kpoints"),
            rendered_file(
                "POTCAR.manifest.json",
                "pseudopotential_manifest",
                json.dumps(
                    {
                        "policy_ref": "potcar-policy.vasp.fixture",
                        "content_rendering": "digest_bound_not_embedded",
                        "content_hashes": ["sha256:" + "1" * 64],
                        "potcar_content_sha256": potcar_digest,
                        "potcar_byte_length": len(potcar_content),
                        "element_order": ["Pt"],
                        "potential_refs": ["potcar.pt.fixture"],
                    }
                ),
            ),
        ],
    )
    return receipt.model_copy(
        update={
            "decision_bound_input_manifest": issue_decision_bound_input_manifest(
                engine_family=EngineFamily.VASP,
                candidate_ref=receipt.render_id,
                decision_context=_decision_context(),
                files=(
                    *(
                        compiled_input_file_binding(
                            relative_path=item.relative_path,
                            role=item.role,
                            content=item.content.encode("utf-8"),
                        )
                        for item in receipt.rendered_files
                    ),
                    CompiledInputFileBinding(
                        relative_path="POTCAR",
                        role="pseudopotential_input",
                        byte_length=len(potcar_content),
                        content_sha256=potcar_digest,
                    ),
                ),
                potcar_content_sha256=potcar_digest,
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
            decision_ref="research-decision.vasp.fixture",
            version=1,
            content_sha256="a" * 64,
            payload={
                "research_decision_package_id": "research-decision.vasp.fixture",
                "method_decision_ref": "method-decision.vasp.fixture",
                "modeling_decision_ref": "modeling-decision.vasp.fixture",
                "parameter_decision_set_refs": ["parameter-decision-set.vasp.fixture"],
            },
        ),
        method_decision=_resolved_decision_binding(
            decision_kind="method_decision",
            decision_ref="method-decision.vasp.fixture",
            version=1,
            content_sha256="b" * 64,
            payload={
                "method_decision_id": "method-decision.vasp.fixture",
                "selected_workflow_ref": "workflow.vasp.fixture",
                "method_profile_ref": "vasp.fixture.explicit.v1@1.0.0",
            },
        ),
        modeling_decision=_resolved_decision_binding(
            decision_kind="modeling_decision",
            decision_ref="modeling-decision.vasp.fixture",
            version=1,
            content_sha256="c" * 64,
            payload={
                "modeling_decision_id": "modeling-decision.vasp.fixture",
                "selected_workflow_ref": "workflow.vasp.fixture",
            },
        ),
        parameter_decision_sets=(
            _resolved_decision_binding(
                decision_kind="parameter_decision_set",
                decision_ref="parameter-decision-set.vasp.fixture",
                version=1,
                content_sha256="d" * 64,
                payload={
                    "parameter_decision_set_id": "parameter-decision-set.vasp.fixture",
                    "selected_workflow_ref": "workflow.vasp.fixture",
                    "domain": "vasp",
                    "parameter_values": {},
                },
            ),
        ),
    )
    return ScientificDecisionContext(
        research_decision_package_ref="research-decision.vasp.fixture",
        research_decision_package_version=1,
        research_decision_package_sha256=consumption.research_decision_package.content_sha256,
        method_decision_ref="method-decision.vasp.fixture",
        method_decision_version=1,
        method_decision_sha256=consumption.method_decision.content_sha256,
        modeling_decision_ref="modeling-decision.vasp.fixture",
        modeling_decision_version=1,
        modeling_decision_sha256=consumption.modeling_decision.content_sha256,
        parameter_decision_set_refs=("parameter-decision-set.vasp.fixture",),
        parameter_decision_set_versions=(1,),
        parameter_decision_set_sha256=tuple(
            item.content_sha256 for item in consumption.parameter_decision_sets
        ),
        task_graph_ref="task-graph.vasp.fixture",
        task_center_admission_ref="admission.vasp.fixture",
        state_center_snapshot_ref="snapshot.vasp.fixture",
        state_center_snapshot_sha256="e" * 64,
        decision_consumption=consumption,
    )


def _final_input_approval(
    receipt: VaspInputRenderingReceipt,
) -> core.FinalInputApprovalDecision:
    payload = json.loads(FINAL_INPUT_APPROVAL_FIXTURE_PATH.read_text(encoding="utf-8"))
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
    request = core.FinalInputApprovalRequest.model_validate(payload)
    return core.evaluate_final_input_approval(request)


def _materialized_input_bundle(tmp_path) -> MaterializedInputBundle:
    return MaterializedInputBundle(
        task_id="task.vasp.runner-submit.fixture",
        workdir=tmp_path / "vasp-runner-submit",
        file_manifest=[
            MaterializedInputFile(
                relative_path=name,
                role=role,
                description=f"authorized fixture {name}",
                write_mode="authorized_materialized",
                would_write=True,
            )
            for name, role in (
                ("POSCAR", "structure_input"),
                ("INCAR", "parameter_input"),
                ("KPOINTS", "kpoint_input"),
                ("POTCAR", "pseudopotential_input"),
            )
        ],
    )


def _runner_submit_preflight_request(
    tmp_path,
    *,
    final_input_approval: core.FinalInputApprovalDecision | None,
    potcar_policy_status: GateStatus,
) -> VaspRunnerSubmitPreflightRequest:
    return VaspRunnerSubmitPreflightRequest(
        request_id="vasp-runner-submit-preflight.fixture",
        mission_ref=DomainRef(ref_id="mission.vasp.fixture", ref_type="mission"),
        task_graph_ref=DomainRef(ref_id="task-graph.vasp.fixture", ref_type="task_graph"),
        node_ref=DomainRef(ref_id="node.vasp.fixture", ref_type="task_node"),
        capability_ref=DomainRef(ref_id="capability.vasp.fixture", ref_type="capability"),
        rendered_input_receipt=_rendering_receipt(),
        materialized_input_bundle=_materialized_input_bundle(tmp_path),
        final_input_approval=final_input_approval,
        potcar_policy_gate=GateResult(
            gate_id="vasp.potcar.policy.fixture",
            status=potcar_policy_status,
            severity=Severity.INFO if potcar_policy_status == GateStatus.PASS else Severity.HIGH,
            message="fixture potcar policy gate",
            blockers=[] if potcar_policy_status == GateStatus.PASS else ["potcar_policy_pending"],
        ),
        authorization=ComputeAuthorization(
            authorization_id="authorization.vasp.runner-submit.fixture",
            operator="assistant",
            purpose="Build a no-dispatch VASP runner submit request fixture",
            allowed_plugins=["vasp.default"],
            allowed_runner_profiles=["runner.slurm.fixture"],
            max_walltime_minutes=30,
            max_nodes=1,
            max_cpus=16,
            expires_at=datetime.now(UTC) + timedelta(hours=1),
            allowed_commands=["vasp.run"],
            stop_conditions=["stop on scheduler failure"],
        ),
        resource_envelope=VaspResourceEnvelope(
            runner_profile_ref="runner.slurm.fixture",
            node_count=1,
            cpu_count=16,
            walltime_minutes=30,
            stop_conditions=["stop on scheduler failure"],
        ),
        expected_artifact_roles=["stdout_log", "stderr_log", "OSZICAR", "OUTCAR"],
        submission_command="vasp.run",
    )


def test_vasp_structure_preview_plans_periodic_adsorption_roles_without_outputs() -> None:
    request = VaspInputPreviewRequest.model_validate(_fixture_payload())

    structure_preview = vasp.build_vasp_structure_preview(
        vasp.VaspStructurePreviewRequest(
            request_id="vasp-structure-preview.adsorption.fixture",
            research_decision_package_ref=request.research_decision_package_ref,
            modeling_decision_ref=request.modeling_decision_ref,
            parameter_decision_set_refs=request.parameter_decision_set_refs,
            task_family_decision=request.task_family_decision,
            canonical_structure=_canonical_structure(),
            source_refs=["DESIGN-DOC-0086", "PLAN-B008"],
        )
    )
    dumped = structure_preview.model_dump(mode="json")

    assert isinstance(structure_preview, vasp.VaspStructurePreview)
    assert structure_preview.preview_id == ("vasp-structure-preview.adsorption.fixture.preview")
    assert structure_preview.canonical_structure_ref == ("canonical-structure.pt111-co.fixture")
    assert structure_preview.task_family == "adsorption"
    assert structure_preview.planned_structure_roles == [
        "periodic_structure",
        "surface_or_adsorbate_spec",
    ]
    assert structure_preview.structure_preview_ready is True
    assert structure_preview.structure_materialized is False
    assert structure_preview.writes_files is False
    assert structure_preview.creates_run_directory is False
    assert structure_preview.final_structure_approved is False
    assert structure_preview.rejected_remote_execution is True
    assert structure_preview.evidence_level == "dry_run"
    assert structure_preview.qualification_ceiling == "fixture_validated_only"
    assert "RunHandle" not in dumped
    assert "scientific_conclusion" not in dumped


def test_vasp_local_preflight_keeps_final_input_and_execution_blocked(tmp_path) -> None:
    request = VaspInputPreviewRequest.model_validate(_fixture_payload())
    structure_preview = vasp.build_vasp_structure_preview(
        vasp.VaspStructurePreviewRequest(
            request_id="vasp-structure-preview.adsorption.fixture",
            research_decision_package_ref=request.research_decision_package_ref,
            modeling_decision_ref=request.modeling_decision_ref,
            parameter_decision_set_refs=request.parameter_decision_set_refs,
            task_family_decision=request.task_family_decision,
            canonical_structure=_canonical_structure(),
        )
    )
    input_preflight = _input_preflight(tmp_path)

    preflight = vasp.evaluate_vasp_local_preflight(
        structure_preview=structure_preview,
        input_preflight=input_preflight,
    )
    dumped = preflight.model_dump(mode="json")

    assert isinstance(preflight, vasp.VaspLocalPreflightPackage)
    assert preflight.preflight_passed is False
    assert preflight.ready_for_authorization is False
    assert preflight.runner_dispatch_permitted is False
    assert preflight.filesystem_materialized is False
    assert preflight.final_input_approved is False
    assert "final_input_approval_required_before_materialization" in preflight.blockers
    assert "potcar_policy_selection_required_before_materialization" in preflight.blockers
    assert [gate.status for gate in preflight.gates] == [
        GateStatus.PASS,
        GateStatus.BLOCKED,
        GateStatus.BLOCKED,
        GateStatus.PASS,
    ]
    assert (tmp_path / "vasp-domain-preview").exists() is False
    assert "external_id" not in dumped
    assert "job_id" not in dumped


def test_vasp_execution_preview_builds_submission_descriptor_without_submit(
    tmp_path,
) -> None:
    request = VaspInputPreviewRequest.model_validate(_fixture_payload())
    structure_preview = vasp.build_vasp_structure_preview(
        vasp.VaspStructurePreviewRequest(
            request_id="vasp-structure-preview.adsorption.fixture",
            research_decision_package_ref=request.research_decision_package_ref,
            modeling_decision_ref=request.modeling_decision_ref,
            parameter_decision_set_refs=request.parameter_decision_set_refs,
            task_family_decision=request.task_family_decision,
            canonical_structure=_canonical_structure(),
        )
    )
    preflight = vasp.evaluate_vasp_local_preflight(
        structure_preview=structure_preview,
        input_preflight=_input_preflight(tmp_path),
    )

    execution_preview = vasp.build_vasp_execution_preview(preflight)
    dumped = execution_preview.model_dump(mode="json")

    assert isinstance(execution_preview, vasp.VaspExecutionPreview)
    assert execution_preview.scheduler_submit_permitted is False
    assert execution_preview.remote_mutation_permitted is False
    assert execution_preview.runner_dispatch_permitted is False
    assert execution_preview.rejected_remote_execution is True
    assert execution_preview.expected_artifact_roles == [
        "INCAR",
        "KPOINTS",
        "POSCAR",
        "POTCAR",
        "stdout_log",
        "stderr_log",
        "OSZICAR",
        "OUTCAR",
    ]
    assert "real_compute_authorization_required_before_submit" in execution_preview.blockers
    assert any("blocked" in item for item in execution_preview.command_preview)
    assert "RunHandle" not in dumped
    assert "external_id" not in dumped


def test_vasp_parse_analyze_and_recovery_stay_fixture_bound() -> None:
    artifact = ArtifactReceipt(
        artifact_id="artifact.fixture.oszicar.domain-chain",
        uri=f"fixture://{OSZICAR_FIXTURE_PATH.name}",
        sha256="b" * 64,
        byte_size=OSZICAR_FIXTURE_PATH.stat().st_size,
        media_type="text/plain",
        role=ArtifactRole.RAW_OUTPUT,
        producing_run_id="run.fixture.oszicar.domain-chain",
    )

    parsed_package = vasp.parse_vasp_oszicar_fixture(
        task_id="task.vasp.domain-chain.fixture",
        artifact=artifact,
        text=OSZICAR_FIXTURE_PATH.read_text(encoding="utf-8"),
    )
    analysis = vasp.analyze_vasp_parsed_result(parsed_package.parsed_result)
    recovery = vasp.classify_vasp_failure(
        FailureRecord(
            run_id="run.fixture.oszicar.domain-chain",
            failure_type="scf_nonconverged",
            message="SCF convergence was not proven by fixture replay.",
            evidence_refs=[parsed_package.parser_quality_gate.gate_id],
        )
    )

    assert isinstance(parsed_package, vasp.VaspParsedOutputPackage)
    assert parsed_package.parser_quality_gate.status == GateStatus.PASS
    assert parsed_package.evidence_record.level == "parser_replay"
    assert parsed_package.claim_eligibility_ceiling == "engineering_validation"
    assert parsed_package.canonical_execution_chain is None
    assert parsed_package.rejected_scientific_claims == [
        "adsorption_energy",
        "relaxed_structure_final",
        "published_scientific_conclusion",
    ]
    assert analysis.summary["claim_eligibility_ceiling"] == "engineering_validation"
    assert analysis.gate_results[0].status == GateStatus.BLOCKED
    assert "authorized_real_compute_required" in analysis.gate_results[0].blockers
    assert "reference_state_required" in analysis.gate_results[0].blockers

    assert recovery.recoverable is True
    assert recovery.strategy == "vasp_recovery_review_required"
    assert recovery.gate_result is not None
    assert recovery.gate_result.status == GateStatus.BLOCKED
    assert "review_method_profile_before_retry" in recovery.actions


@pytest.mark.parametrize("task_ref_type", ["calculation_task", "task", "domain_task_plan"])
def test_vasp_oszicar_parser_binds_the_returned_canonical_execution_chain(
    task_ref_type: str,
) -> None:
    task_id = "task.vasp.domain-chain.run"
    context = core.CanonicalExecutionContext.issue(
        research_decision_package_ref=DomainRef(
            ref_id="rdp.vasp.domain-chain.run", ref_type="research_decision_package"
        ),
        task_graph_ref=DomainRef(ref_id="graph.vasp.domain-chain.run", ref_type="task_graph"),
        task_ref=DomainRef(ref_id=task_id, ref_type=task_ref_type),
        submission_request_ref=DomainRef(
            ref_id="submit.vasp.domain-chain.run", ref_type="submission_request"
        ),
        run_ref=DomainRef(ref_id="run.vasp.domain-chain.run", ref_type="run"),
    )
    artifact = ArtifactReceipt(
        artifact_id="artifact.fixture.oszicar.domain-chain.run",
        uri=f"fixture://{OSZICAR_FIXTURE_PATH.name}",
        sha256="c" * 64,
        byte_size=OSZICAR_FIXTURE_PATH.stat().st_size,
        media_type="text/plain",
        role=ArtifactRole.RAW_OUTPUT,
        producing_run_id="run.vasp.domain-chain.run",
    )

    package = vasp.parse_vasp_oszicar_fixture(
        task_id=task_id,
        artifact=artifact,
        text=OSZICAR_FIXTURE_PATH.read_text(encoding="utf-8"),
        run_handle=core.RunHandle(
            run_id="run.vasp.domain-chain.run",
            task_id=task_id,
            runner_profile_id="local.fake",
            canonical_execution_chain=context.bind_run(context.run_ref),
        ),
    )

    assert package.parser_receipt.task_ref == context.task_ref
    assert package.qualification_result.task_ref == context.task_ref
    assert package.canonical_execution_chain is not None
    assert package.canonical_execution_chain.parser_receipt_ref == package.parser_receipt.ref()
    assert (
        package.canonical_execution_chain.qualification_result_ref
        == package.qualification_result.ref()
    )


def test_vasp_runner_submit_preflight_blocks_incomplete_final_inputs(tmp_path) -> None:
    request = _runner_submit_preflight_request(
        tmp_path,
        final_input_approval=None,
        potcar_policy_status=GateStatus.BLOCKED,
    )

    package = build_vasp_runner_submit_package(request)

    assert package.preflight_passed is False
    assert package.runner_submit_request is None
    assert "final_input_approval_required" in package.blockers
    assert "potcar_policy_gate_not_passed" in package.blockers
    assert package.runner_dispatch_permitted is False
    assert package.remote_mutation_permitted is False


def test_vasp_runner_submit_preflight_defers_runner_request_to_service(tmp_path) -> None:
    request = _runner_submit_preflight_request(
        tmp_path,
        final_input_approval=_final_input_approval(_rendering_receipt()),
        potcar_policy_status=GateStatus.PASS,
    )

    package = build_vasp_runner_submit_package(request)

    assert package.preflight_passed is True
    assert package.runner_submit_request is None
    assert package.execution_package is not None
    assert package.execution_package.authorization_ticket_ref.ref_id == (
        "authorization.vasp.runner-submit.fixture"
    )
    assert (
        package.execution_package.materialized_input_refs[0].ref_id
        == "materialized-input-bundle.task.vasp.runner-submit.fixture"
    )
    assert package.execution_package.expected_artifact_roles == (package.expected_artifact_roles)
    assert "pass_execution_package_to_VaspSubmissionService" in package.next_actions
    assert package.runner_dispatch_permitted is False
    assert package.remote_mutation_permitted is False


def test_vasp_runner_submit_preflight_blocks_missing_materialized_file(tmp_path) -> None:
    request = _runner_submit_preflight_request(
        tmp_path,
        final_input_approval=_final_input_approval(_rendering_receipt()),
        potcar_policy_status=GateStatus.PASS,
    )
    incomplete_bundle = request.materialized_input_bundle.model_copy(
        update={
            "file_manifest": [
                item
                for item in request.materialized_input_bundle.file_manifest
                if item.relative_path != "POTCAR"
            ]
        }
    )

    package = build_vasp_runner_submit_package(
        request.model_copy(update={"materialized_input_bundle": incomplete_bundle})
    )

    assert package.preflight_passed is False
    assert package.runner_submit_request is None
    assert "materialized_input_files_incomplete" in package.blockers


def test_vasp_runner_submit_preflight_blocks_authorization_scope_mismatch(tmp_path) -> None:
    request = _runner_submit_preflight_request(
        tmp_path,
        final_input_approval=_final_input_approval(_rendering_receipt()),
        potcar_policy_status=GateStatus.PASS,
    )
    unauthorized = request.authorization.model_copy(update={"allowed_commands": []})

    package = build_vasp_runner_submit_package(
        request.model_copy(update={"authorization": unauthorized})
    )

    assert package.preflight_passed is False
    assert package.runner_submit_request is None
    assert "authorization_submission_command_not_allowed" in package.blockers


def test_vasp_runner_submit_preflight_blocks_resource_budget_excess(tmp_path) -> None:
    request = _runner_submit_preflight_request(
        tmp_path,
        final_input_approval=_final_input_approval(_rendering_receipt()),
        potcar_policy_status=GateStatus.PASS,
    )
    over_budget = request.resource_envelope.model_copy(update={"cpu_count": 17})

    package = build_vasp_runner_submit_package(
        request.model_copy(update={"resource_envelope": over_budget})
    )

    assert package.preflight_passed is False
    assert package.runner_submit_request is None
    assert "authorization_cpu_budget_exceeded" in package.blockers


def test_vasp_runner_submit_preflight_blocks_missing_authorized_stop_condition(
    tmp_path,
) -> None:
    request = _runner_submit_preflight_request(
        tmp_path,
        final_input_approval=_final_input_approval(_rendering_receipt()),
        potcar_policy_status=GateStatus.PASS,
    )
    incomplete_stop_conditions = request.resource_envelope.model_copy(
        update={
            "stop_conditions": [
                "stop on scheduler failure",
                "stop on artifact collection failure",
            ]
        }
    )

    package = build_vasp_runner_submit_package(
        request.model_copy(update={"resource_envelope": incomplete_stop_conditions})
    )

    assert package.preflight_passed is False
    assert package.runner_submit_request is None
    assert "authorization_stop_conditions_incomplete" in package.blockers


def test_vasp_final_input_approval_consumes_only_bound_core_decisions() -> None:
    receipt = _rendering_receipt()
    approval = _final_input_approval(receipt)

    accepted = vasp.validate_vasp_final_input_approval(receipt, approval)
    missing_conversion = core.evaluate_final_input_approval(
        approval.request.model_copy(update={"conversion_receipt_refs": []})
    )
    blocked = vasp.validate_vasp_final_input_approval(receipt, missing_conversion)
    mismatched = vasp.validate_vasp_final_input_approval(
        receipt.model_copy(update={"render_id": "vasp-render.other"}),
        approval,
    )
    changed_content = vasp.validate_vasp_final_input_approval(
        receipt.model_copy(update={"potcar_policy_ref": "potcar-policy.other"}),
        approval,
    )
    changed_structure = vasp.validate_vasp_final_input_approval(
        receipt.model_copy(update={"canonical_object_ref": "canonical-structure.other"}),
        approval,
    )

    assert accepted.status == GateStatus.PASS
    assert blocked.status == GateStatus.BLOCKED
    assert "missing_conversion_receipt_refs" in blocked.blockers
    assert mismatched.status == GateStatus.FAIL
    assert "invalid_vasp_rendered_input_candidate" in mismatched.blockers
    assert changed_content.status == GateStatus.FAIL
    assert "invalid_vasp_rendered_input_candidate" in changed_content.blockers
    assert changed_structure.status == GateStatus.FAIL
    assert "vasp_canonical_object_mismatch" in changed_structure.blockers
    unbound = vasp.validate_vasp_final_input_approval(
        receipt.model_copy(update={"decision_bound_input_manifest": None}),
        approval,
    )
    assert unbound.status == GateStatus.FAIL
    assert "vasp_compiled_input_manifest_required" in unbound.blockers


def test_vasp_runner_submit_preflight_rejects_tampered_core_approval(tmp_path) -> None:
    approval = _final_input_approval(_rendering_receipt())
    tampered = approval.model_copy(update={"execution_authorized": True})

    with pytest.raises(ValidationError, match="cannot authorize side effects"):
        _runner_submit_preflight_request(
            tmp_path,
            final_input_approval=tampered,
            potcar_policy_status=GateStatus.PASS,
        )
