import importlib
import importlib.util

import chem_compute_core.contracts as contracts
import pytest
from chem_compute_core.contracts import (
    ArtifactRole,
    AtomIdentityMap,
    CanonicalMolecule,
    CanonicalStructure,
    ClaimEligibility,
    CollectionPackage,
    ConsistencyCheck,
    ConversionReceipt,
    CoordinateSet,
    DomainRef,
    EvidenceLevel,
    EvidencePackage,
    ExecutionPackage,
    GateResult,
    GateStatus,
    HandoffKind,
    HandoffPackage,
    KnowledgeBindingPackage,
    NegativeResultKind,
    NegativeResultPackage,
    Quantity,
    QuantityKind,
    ReportLevel,
    ReportPackage,
    ResultPackage,
    ReviewKind,
    ReviewPackage,
    Severity,
    StructureConditionSet,
    StructureUnitConversion,
    TopologyDescriptor,
    TopologyReviewPacket,
)
from chem_compute_core.plugin import PluginRegistry
from pydantic import ValidationError

import chem_compute_core as core


def _ref(ref_id: str, ref_type: str) -> DomainRef:
    return DomainRef(ref_id=ref_id, ref_type=ref_type)


def test_core_model_coverage_audit_identifies_current_gaps_without_public_export() -> None:
    spec = importlib.util.find_spec("chem_compute_core._model_coverage_audit")
    assert spec is not None, "core model coverage audit module must exist"

    audit_module = importlib.import_module("chem_compute_core._model_coverage_audit")
    findings = {
        finding.design_object: finding
        for finding in audit_module.audit_core_model_coverage()
    }

    assert set(findings) == {
        "Mission",
        "Campaign",
        "TaskGraph",
        "TaskNode",
        "ExecutionAttempt",
        "Artifact",
        "EvidencePackage",
        "ResultPackage",
    }
    assert findings["Mission"].status == audit_module.ModelCoverageStatus.IMPLEMENTED
    assert findings["Campaign"].status == audit_module.ModelCoverageStatus.IMPLEMENTED
    assert findings["TaskGraph"].status == audit_module.ModelCoverageStatus.IMPLEMENTED
    assert findings["EvidencePackage"].status == audit_module.ModelCoverageStatus.IMPLEMENTED

    assert findings["TaskNode"].status == audit_module.ModelCoverageStatus.PARTIAL
    assert "result_ceiling" in findings["TaskNode"].missing_fields
    assert "output_role_plan" in findings["TaskNode"].partial_fields

    assert findings["ExecutionAttempt"].status == audit_module.ModelCoverageStatus.PARTIAL
    assert {"status", "started_at", "finished_at", "raw_artifact_refs"}.issubset(
        findings["ExecutionAttempt"].missing_fields
    )

    assert findings["Artifact"].status == audit_module.ModelCoverageStatus.PARTIAL
    assert {"created_at", "sensitive_scan_status"}.issubset(
        findings["Artifact"].missing_fields
    )

    assert findings["ResultPackage"].status == audit_module.ModelCoverageStatus.IMPLEMENTED
    assert findings["ResultPackage"].current_models == ("contracts.ResultPackage",)

    assert "audit_core_model_coverage" not in core.__all__
    assert not hasattr(core, "audit_core_model_coverage")


def test_structure_data_flow_audit_maps_common_capability_owners() -> None:
    spec = importlib.util.find_spec("chem_compute_core._structure_flow_audit")
    assert spec is not None, "structure data-flow audit module must exist"

    audit_module = importlib.import_module("chem_compute_core._structure_flow_audit")
    findings = {
        finding.capability_id: finding
        for finding in audit_module.audit_structure_data_flow()
    }

    assert set(findings) == {
        "structure_source_resolution",
        "canonical_structure_model",
        "conversion_receipt",
        "topology_review",
        "reference_state",
        "structure_scientific_validation_gates",
        "unit_condition_consistency",
        "vasp_structure_preview",
    }
    assert findings["canonical_structure_model"].owner_package == "chem_compute_core"
    assert findings["canonical_structure_model"].status == (
        audit_module.StructureFlowAuditStatus.IMPLEMENTED
    )
    assert "contracts.CanonicalStructure" in findings["canonical_structure_model"].current_models
    assert "contracts.CoordinateSet" in findings["canonical_structure_model"].current_models
    assert findings["canonical_structure_model"].missing_fields == ()

    assert findings["conversion_receipt"].owner_package == "chem_compute_core"
    assert findings["conversion_receipt"].status == audit_module.StructureFlowAuditStatus.IMPLEMENTED
    assert "contracts.ConversionReceipt" in findings["conversion_receipt"].current_models
    assert "input_format" in findings["conversion_receipt"].implemented_fields
    assert findings["conversion_receipt"].missing_fields == ()
    assert findings["topology_review"].owner_package == "chem_compute_core"
    assert findings["reference_state"].owner_package == "chem_compute_core"
    assert findings["unit_condition_consistency"].status == (
        audit_module.StructureFlowAuditStatus.IMPLEMENTED
    )
    assert "condition_signature" in findings["unit_condition_consistency"].implemented_fields
    assert findings["unit_condition_consistency"].next_task == "PROM-T0019"
    assert findings["unit_condition_consistency"].missing_fields == ()
    assert findings["structure_scientific_validation_gates"].status == (
        audit_module.StructureFlowAuditStatus.IMPLEMENTED
    )
    assert (
        "structure_validation.validate_method_profile_integrity"
        in findings["structure_scientific_validation_gates"].current_models
    )
    assert findings["structure_scientific_validation_gates"].next_task == "PROM-T0019"

    assert findings["vasp_structure_preview"].owner_package == "chem_compute_vasp"
    assert "chem_compute_vasp.structure_ops.VaspStructurePreview" in (
        findings["vasp_structure_preview"].current_models
    )
    assert findings["vasp_structure_preview"].status == (
        audit_module.StructureFlowAuditStatus.PARTIAL
    )

    for finding in findings.values():
        assert finding.source_anchors
        assert finding.owner_package

    assert "audit_structure_data_flow" not in core.__all__
    assert not hasattr(core, "audit_structure_data_flow")


def test_gate_result_contract() -> None:
    gate = GateResult(
        gate_id="gate.test",
        status=GateStatus.PASS,
        severity=Severity.INFO,
        message="ok",
    )
    assert gate.status == GateStatus.PASS


def test_plugin_registry_empty() -> None:
    registry = PluginRegistry()
    assert registry.list_ids() == []


def test_parser_and_qualification_contracts_are_public_core_exports() -> None:
    assert "ParserReceipt" in core.__all__
    assert "QualificationResult" in core.__all__
    assert core.ParserReceipt is contracts.ParserReceipt
    assert core.QualificationResult is contracts.QualificationResult


def test_execution_and_collection_packages_preserve_minimum_field_contracts() -> None:
    execution = ExecutionPackage(
        execution_package_id="exec.pkg.local.preview.001",
        mission_ref=_ref("mission.preview.001", "mission"),
        task_graph_ref=_ref("taskgraph.preview.001", "task_graph"),
        node_ref=_ref("node.preview.001", "task_node"),
        capability_ref=_ref("capability.vasp.preview", "capability"),
        engine_or_provider_ref=_ref("engine.vasp", "engine"),
        authorization_ticket_ref=_ref("auth.ticket.preview.001", "authorization_ticket"),
        materialized_input_refs=[_ref("input.bundle.preview.001", "materialized_input")],
        runner_profile_ref="local.noop",
        command_or_submission_descriptor="noop: preview execution package only",
        expected_artifact_roles=[ArtifactRole.LOG, "evidence_packet"],
        collect_policy="collect planned local preview artifacts only",
        failure_policy="return negative-result package instead of claim release",
    )
    collection = CollectionPackage(
        collection_package_id="collect.pkg.local.preview.001",
        execution_attempt_ref=execution.ref(),
        source_locations=["work/local-preview"],
        artifact_role_plan={"preview.log": ArtifactRole.LOG},
        sensitive_scan_required=True,
        max_transfer_bytes=4096,
        expected_required_files=["preview.log"],
        missing_file_policy="block report and emit negative-result package",
    )

    assert execution.authorization_ticket_ref.ref_type == "authorization_ticket"
    assert execution.ref().ref_type == "execution_package"
    assert collection.execution_attempt_ref == execution.ref()
    assert collection.ref().ref_type == "collection_package"


def test_evidence_package_enforces_claim_eligibility_ceiling() -> None:
    evidence = EvidencePackage(
        evidence_package_id="evidence.pkg.dry-run.001",
        artifact_refs=[_ref("artifact.preview.log", "artifact")],
        gate_refs=[_ref("gate.preview", "gate_result")],
        evidence_level=EvidenceLevel.DRY_RUN,
        claim_eligibility_ceiling=ClaimEligibility.ENGINEERING_VALIDATION,
        limitations=["dry-run evidence cannot support accepted or external claims"],
    )

    assert evidence.ref().ref_type == "evidence_package"

    with pytest.raises(ValidationError, match="dry_run evidence cannot support"):
        EvidencePackage(
            evidence_package_id="evidence.pkg.invalid.001",
            artifact_refs=[_ref("artifact.preview.log", "artifact")],
            evidence_level=EvidenceLevel.DRY_RUN,
            claim_eligibility_ceiling=ClaimEligibility.EXTERNAL_RELEASE,
            limitations=["invalid ceiling should be rejected"],
        )


def test_report_handoff_review_and_negative_result_packages_keep_claim_boundaries() -> None:
    evidence_ref = _ref("evidence.pkg.dry-run.001", "evidence_package")
    report = ReportPackage(
        report_package_id="report.pkg.dry-run.001",
        mission_ref=_ref("mission.preview.001", "mission"),
        report_level=ReportLevel.DRY_RUN,
        evidence_package_refs=[evidence_ref],
        qualification_summary="Engineering-only dry-run report.",
        blocked_reasons=["no authorized real compute evidence"],
        next_actions=["request authorization before remote execution"],
    )
    handoff = HandoffPackage(
        handoff_package_id="handoff.pkg.repair.001",
        handoff_kind=HandoffKind.REPAIR,
        source_object_ref=report.ref(),
        target_context_ref=_ref("repair.context.preview.001", "repair_context"),
        state_snapshot_ref=_ref("state.snapshot.preview.001", "state_snapshot"),
        evidence_refs=[evidence_ref],
        limitations=["handoff is not authoritative state"],
        required_next_actions=["reproduce failure before patching"],
    )
    review = ReviewPackage(
        review_package_id="review.pkg.method.001",
        review_kind=ReviewKind.METHOD,
        subject_ref=report.ref(),
        evidence_refs=[evidence_ref],
        allowed_decisions=["request_more_evidence", "reject_claim_release"],
    )
    negative = NegativeResultPackage(
        negative_result_package_id="negative.pkg.preview.001",
        trigger_ref=report.ref(),
        negative_result_kind=NegativeResultKind.INSUFFICIENT_EVIDENCE,
        artifact_refs=[_ref("artifact.preview.log", "artifact")],
        what_is_still_usable=["local command wiring evidence"],
        what_is_forbidden_to_claim=["scientific success", "external release"],
    )

    assert report.ref().ref_type == "report_package"
    assert handoff.ref().ref_type == "handoff_package"
    assert review.ref().ref_type == "review_package"
    assert negative.ref().ref_type == "negative_result_package"

    with pytest.raises(ValidationError, match="what_is_forbidden_to_claim"):
        NegativeResultPackage(
            negative_result_package_id="negative.pkg.invalid.001",
            trigger_ref=report.ref(),
            negative_result_kind=NegativeResultKind.INCONCLUSIVE,
            what_is_forbidden_to_claim=[],
        )


def test_result_package_requires_evidence_and_preserves_claim_boundary() -> None:
    result = ResultPackage(
        result_package_id="result.pkg.local.001",
        result_state="completed",
        evidence_refs=[_ref("evidence.pkg.local.001", "evidence_package")],
        claim_refs=[_ref("claim.local.001", "claim")],
        limitations=["local lineage reconstruction is not claim release"],
    )

    assert result.ref().ref_type == "result_package"
    with pytest.raises(ValidationError, match="evidence refs must reference evidence"):
        ResultPackage(
            result_package_id="result.pkg.invalid.001",
            result_state="completed",
            evidence_refs=[_ref("artifact.invalid.001", "artifact")],
            limitations=["invalid evidence ref"],
        )


def test_package_contracts_are_exported_from_core_package() -> None:
    assert core.ExecutionPackage is ExecutionPackage
    assert core.CollectionPackage is CollectionPackage
    assert core.EvidencePackage is EvidencePackage
    assert core.ResultPackage is ResultPackage
    assert core.ReportPackage is ReportPackage
    assert core.HandoffPackage is HandoffPackage
    assert core.ReviewPackage is ReviewPackage
    assert core.NegativeResultPackage is NegativeResultPackage


def test_shared_dto_schema_version_registry_accepts_current_and_rejects_unknown() -> None:
    assert hasattr(contracts, "registered_schema_versions")
    assert hasattr(contracts, "validate_registered_schema_version")
    assert hasattr(contracts, "SchemaCompatibility")

    registry = contracts.registered_schema_versions()
    expected_schema_ids = {
        "chem_compute_core.contracts.ExecutionPackage",
        "chem_compute_core.contracts.CollectionPackage",
        "chem_compute_core.contracts.EvidencePackage",
        "chem_compute_core.contracts.ResultPackage",
        "chem_compute_core.contracts.ReportPackage",
        "chem_compute_core.contracts.HandoffPackage",
        "chem_compute_core.contracts.ReviewPackage",
        "chem_compute_core.contracts.NegativeResultPackage",
    }
    assert expected_schema_ids.issubset(registry)

    evidence_schema = registry["chem_compute_core.contracts.EvidencePackage"]
    assert evidence_schema.current_version == "v1"
    assert evidence_schema.compatibility["v1"] == contracts.SchemaCompatibility.CURRENT
    assert "v0" in evidence_schema.migration_placeholders

    for schema_id in expected_schema_ids:
        assert contracts.validate_registered_schema_version(schema_id, "v1") == registry[
            schema_id
        ]
    with pytest.raises(ValueError, match="unknown schema id"):
        contracts.validate_registered_schema_version(
            "chem_compute_core.contracts.UnknownPackage",
            "v1",
        )
    with pytest.raises(ValueError, match="unsupported schema version"):
        contracts.validate_registered_schema_version(
            "chem_compute_core.contracts.EvidencePackage",
            "v9",
        )


def test_authoritative_reference_graph_accepts_legal_refs_and_rejects_bad_edges() -> None:
    assert hasattr(contracts, "AuthoritativeReference")
    assert hasattr(contracts, "AuthoritativeReferenceGraph")

    mission = _ref("mission.alpha", "mission")
    campaign = _ref("campaign.alpha", "campaign")
    task_graph = _ref("task_graph.alpha", "task_graph")
    node = _ref("node.alpha", "node")
    authorization = _ref("ticket.alpha", "authorization_ticket")
    graph = contracts.AuthoritativeReferenceGraph(
        graph_id="reference.graph.valid",
        object_refs=[mission, campaign, task_graph, node, authorization],
        references=[
            contracts.AuthoritativeReference(source_ref=mission, target_ref=campaign),
            contracts.AuthoritativeReference(
                source_ref=campaign,
                target_ref=task_graph,
            ),
            contracts.AuthoritativeReference(source_ref=task_graph, target_ref=node),
            contracts.AuthoritativeReference(source_ref=node, target_ref=authorization),
        ],
    )
    assert contracts.AuthoritativeReferenceGraph.model_validate(
        graph.model_dump()
    ) == graph

    with pytest.raises(ValidationError, match="illegal reference mission -> artifact"):
        contracts.AuthoritativeReferenceGraph(
            graph_id="reference.graph.illegal",
            object_refs=[mission, _ref("artifact.alpha", "artifact")],
            references=[
                contracts.AuthoritativeReference(
                    source_ref=mission,
                    target_ref=_ref("artifact.alpha", "artifact"),
                )
            ],
        )
    with pytest.raises(ValidationError, match="orphan reference target"):
        contracts.AuthoritativeReferenceGraph(
            graph_id="reference.graph.orphan",
            object_refs=[mission],
            references=[
                contracts.AuthoritativeReference(source_ref=mission, target_ref=campaign)
            ],
        )
    with pytest.raises(ValidationError, match="cyclic authoritative reference"):
        contracts.AuthoritativeReferenceGraph(
            graph_id="reference.graph.cycle",
            object_refs=[mission, campaign],
            references=[
                contracts.AuthoritativeReference(source_ref=mission, target_ref=campaign),
                contracts.AuthoritativeReference(source_ref=campaign, target_ref=mission),
            ],
        )


def test_projection_safe_dump_uses_stable_envelope_and_hides_internal_fields() -> None:
    assert hasattr(contracts, "projection_safe_dump")
    assert hasattr(contracts, "PROJECTION_SAFE_PAYLOAD_SCHEMA_VERSION")

    evidence = EvidencePackage(
        evidence_package_id="evidence.pkg.projection.001",
        artifact_refs=[_ref("artifact.raw.out", "artifact")],
        parsed_result_refs=[_ref("parsed.energy", "parsed_result")],
        analysis_result_refs=[_ref("analysis.energy", "analysis_result")],
        gate_refs=[_ref("gate.energy", "gate_result")],
        reference_state_ref=_ref("reference.state.energy", "reference_state"),
        source_quality_refs=[_ref("source.quality.internal", "source_quality")],
        evidence_level=EvidenceLevel.DRY_RUN,
        claim_eligibility_ceiling=ClaimEligibility.ENGINEERING_VALIDATION,
        limitations=["projection is engineering review only"],
    )

    projection = contracts.projection_safe_dump(
        evidence,
        schema_id="chem_compute_core.contracts.EvidencePackage",
        hidden_fields={"source_quality_refs"},
    )

    assert set(projection) == {
        "schema_version",
        "contract_schema_id",
        "contract_schema_version",
        "payload",
    }
    assert projection["schema_version"] == contracts.PROJECTION_SAFE_PAYLOAD_SCHEMA_VERSION
    assert projection["contract_schema_version"] == "v1"
    assert projection["payload"]["artifact_refs"] == [
        {"ref_id": "artifact.raw.out", "ref_type": "artifact"}
    ]
    assert "source_quality_refs" not in projection["payload"]

    with pytest.raises(ValueError, match="unsupported schema version"):
        contracts.projection_safe_dump(
            evidence,
            schema_id="chem_compute_core.contracts.EvidencePackage",
            schema_version="v9",
        )


def test_knowledge_binding_package_preserves_source_and_claim_boundaries() -> None:
    binding = KnowledgeBindingPackage(
        knowledge_binding_package_id="knowledge.binding.primary.001",
        source_record_refs=[_ref("source.record.primary.001", "source_record")],
        document_artifact_refs=[_ref("artifact.paper.pdf", "artifact")],
        chunk_refs=[_ref("chunk.paper.methods", "knowledge_chunk")],
        normalized_entity_refs=[_ref("entity.co2", "normalized_entity")],
        evidence_candidate_refs=[_ref("evidence.candidate.primary", "evidence_candidate")],
        writeback_scope="local_knowledge_index_only",
        source_type="primary_research",
        source_quality_gate_status=GateStatus.PASS,
        evidence_level=EvidenceLevel.PRIMARY_LITERATURE,
        claim_eligibility_ceiling=ClaimEligibility.ACCEPTED_CLAIM,
        limitations=["literature evidence still requires method/profile review"],
        can_support_accepted_claim=True,
    )

    assert binding.ref().ref_type == "knowledge_binding_package"

    with pytest.raises(ValidationError, match="can_support_accepted_claim"):
        KnowledgeBindingPackage(
            knowledge_binding_package_id="knowledge.binding.background.001",
            source_record_refs=[_ref("source.record.review.001", "source_record")],
            document_artifact_refs=[_ref("artifact.review.pdf", "artifact")],
            chunk_refs=[_ref("chunk.review.summary", "knowledge_chunk")],
            normalized_entity_refs=[_ref("entity.co2", "normalized_entity")],
            evidence_candidate_refs=[_ref("evidence.candidate.review", "evidence_candidate")],
            writeback_scope="local_knowledge_index_only",
            source_type="review",
            source_quality_gate_status=GateStatus.WARN,
            evidence_level=EvidenceLevel.LITERATURE_BACKGROUND,
            claim_eligibility_ceiling=ClaimEligibility.BACKGROUND_ONLY,
            limitations=["background-only source"],
            can_support_accepted_claim=True,
        )


def test_canonical_structure_conversion_and_topology_contracts_block_partial_inputs() -> None:
    structure = CanonicalStructure(
        canonical_object_id="canonical.structure.ni111.001",
        source_artifact_ref=_ref("artifact.poscar.ni111", "artifact"),
        representation_kind="periodic_structure",
        element_symbols=["Ni"],
        coordinate_ref=_ref("coords.ni111.cartesian", "coordinate_set"),
        cell_ref=_ref("cell.ni111", "cell"),
        charge=0,
        spin_multiplicity=1,
        provenance_refs=[_ref("provenance.structure.import", "provenance_event")],
    )
    molecule = CanonicalMolecule(
        canonical_object_id="canonical.molecule.co2.001",
        source_artifact_ref=_ref("artifact.xyz.co2", "artifact"),
        representation_kind="molecule",
        element_symbols=["C", "O", "O"],
        coordinate_ref=_ref("coords.co2.cartesian", "coordinate_set"),
        charge=0,
        spin_multiplicity=1,
        provenance_refs=[_ref("provenance.molecule.import", "provenance_event")],
    )
    receipt = ConversionReceipt(
        conversion_receipt_id="conversion.receipt.xyz-to-canonical.001",
        input_object_ref=_ref("artifact.xyz.co2", "artifact"),
        output_object_ref=molecule.ref(),
        conversion_rule_ref=_ref("conversion.rule.xyz-canonical", "conversion_rule"),
        unit_transformation_refs=[_ref("unit.angstrom", "unit_transformation")],
        information_loss=["bond order inferred, not source-provided"],
        warnings=["formal charge came from route context"],
    )
    topology = TopologyReviewPacket(
        topology_review_packet_id="topology.review.co2.001",
        system_ref=molecule.ref(),
        missing_atoms=[],
        missing_bonds=["C-O bond order"],
        charge_balance_status=GateStatus.WARN,
        parameterization_status=GateStatus.BLOCKED,
        human_review_required=True,
        blockers=["missing bond order blocks direct engine input"],
    )

    assert structure.ref().ref_type == "canonical_structure"
    assert receipt.output_object_ref == molecule.ref()
    assert topology.ref().ref_type == "topology_review_packet"

    with pytest.raises(ValidationError):
        CanonicalMolecule(
            canonical_object_id="canonical.molecule.invalid",
            source_artifact_ref=_ref("artifact.xyz.invalid", "artifact"),
            representation_kind="molecule",
            element_symbols=["H"],
            coordinate_ref=_ref("coords.invalid", "coordinate_set"),
            charge=0,
            provenance_refs=[_ref("provenance.invalid", "provenance_event")],
        )


def test_conversion_receipt_records_formats_tool_profile_and_topology_changes() -> None:
    receipt = ConversionReceipt(
        conversion_receipt_id="conversion.receipt.xyz-to-canonical.002",
        input_object_ref=_ref("artifact.xyz.co2", "artifact"),
        output_object_ref=_ref("canonical.molecule.co2.002", "canonical_molecule"),
        conversion_rule_ref=_ref("conversion.rule.xyz-canonical", "conversion_rule"),
        unit_transformation_refs=[_ref("unit.angstrom", "unit_transformation")],
        input_format="xyz",
        output_format="canonical_molecule",
        conversion_tool_ref=_ref("tool.openbabel", "conversion_tool"),
        conversion_profile_ref=_ref("profile.xyz-to-canonical", "conversion_profile"),
        atom_identity_map_ref=_ref("atom-map.co2.002", "atom_identity_map"),
        topology_changed=True,
        topology_changes=["bond order inferred from interatomic distances"],
        warnings=["topology changed during conversion"],
    )

    payload = receipt.model_dump(mode="json")

    assert payload["input_format"] == "xyz"
    assert payload["output_format"] == "canonical_molecule"
    assert payload["conversion_tool_ref"]["ref_id"] == "tool.openbabel"
    assert payload["conversion_profile_ref"]["ref_id"] == "profile.xyz-to-canonical"
    assert payload["atom_identity_map_ref"]["ref_id"] == "atom-map.co2.002"
    assert payload["topology_changed"] is True
    assert payload["topology_changes"] == ["bond order inferred from interatomic distances"]
    assert payload["warnings"] == ["topology changed during conversion"]


def test_conversion_receipt_rejects_silent_topology_changes() -> None:
    with pytest.raises(ValidationError, match="topology-changing conversions require warnings"):
        ConversionReceipt(
            conversion_receipt_id="conversion.receipt.silent-topology",
            input_object_ref=_ref("artifact.xyz.co2", "artifact"),
            output_object_ref=_ref("canonical.molecule.co2.003", "canonical_molecule"),
            conversion_rule_ref=_ref("conversion.rule.xyz-canonical", "conversion_rule"),
            unit_transformation_refs=[_ref("unit.angstrom", "unit_transformation")],
            input_format="xyz",
            output_format="canonical_molecule",
            topology_changed=True,
            topology_changes=["bond order inferred from interatomic distances"],
        )


def test_shared_structure_models_cover_coordinates_units_conditions_and_serialization() -> None:
    coordinates = CoordinateSet(
        coordinate_set_id="coords.ni111.cartesian",
        coordinate_system="cartesian",
        unit="angstrom",
        atom_labels=["Ni", "Ni"],
        coordinates=[(0.0, 0.0, 0.0), (2.49, 0.0, 0.0)],
        source_ref=_ref("artifact.poscar.ni111", "artifact"),
    )
    atom_map = AtomIdentityMap(
        atom_identity_map_id="atom-map.ni111.001",
        source_object_ref=_ref("artifact.poscar.ni111", "artifact"),
        target_object_ref=_ref("canonical.structure.ni111.001", "canonical_structure"),
        atom_mappings={"0": "Ni:0", "1": "Ni:1"},
    )
    unit_conversion = StructureUnitConversion(
        unit_conversion_id="unit.angstrom-to-nm",
        quantity_kind=QuantityKind.LENGTH,
        input_unit="angstrom",
        output_unit="nm",
        scale_factor=0.1,
    )
    condition_set = StructureConditionSet(
        condition_set_id="condition.surface.ambient.001",
        temperature=Quantity(kind=QuantityKind.TEMPERATURE, value=298.15, unit="K"),
        pressure=Quantity(kind=QuantityKind.PRESSURE, value=1.0, unit="bar"),
        standard_state="surface",
        solvent_model="vacuum",
        electrochemical_context={"pH": "not_applicable"},
    )
    topology = TopologyDescriptor(
        topology_descriptor_id="topology.ni111.001",
        system_ref=_ref("canonical.structure.ni111.001", "canonical_structure"),
        atom_count=2,
        bond_count=0,
        source_ref=_ref("artifact.poscar.ni111", "artifact"),
    )
    structure = CanonicalStructure(
        canonical_object_id="canonical.structure.ni111.001",
        source_artifact_ref=_ref("artifact.poscar.ni111", "artifact"),
        representation_kind="periodic_structure",
        element_symbols=["Ni"],
        coordinate_ref=coordinates.ref(),
        coordinate_units=coordinates.unit,
        cell_ref=_ref("cell.ni111", "cell"),
        charge=0,
        spin_multiplicity=1,
        provenance_refs=[_ref("provenance.structure.import", "provenance_event")],
        atom_identity_map_ref=atom_map.ref(),
        topology_ref=topology.ref(),
        condition_set_ref=condition_set.ref(),
        periodic_boundary_flags=(True, True, True),
        source_metadata={"format": "POSCAR"},
    )

    assert coordinates.atom_count == 2
    assert coordinates.ref().ref_type == "coordinate_set"
    assert unit_conversion.convert_value(2.5) == 0.25
    assert topology.ref().ref_type == "topology_descriptor"
    assert condition_set.ref().ref_type == "condition_set"
    assert structure.model_dump(mode="json")["periodic_boundary_flags"] == [
        True,
        True,
        True,
    ]


def test_coordinate_set_rejects_missing_or_mismatched_coordinates() -> None:
    with pytest.raises(ValidationError, match="coordinates"):
        CoordinateSet(
            coordinate_set_id="coords.empty",
            coordinate_system="cartesian",
            unit="angstrom",
            atom_labels=["H"],
            coordinates=[],
            source_ref=_ref("artifact.xyz.empty", "artifact"),
        )

    with pytest.raises(ValidationError, match="atom_labels"):
        CoordinateSet(
            coordinate_set_id="coords.mismatch",
            coordinate_system="cartesian",
            unit="angstrom",
            atom_labels=["H", "H"],
            coordinates=[(0.0, 0.0, 0.0)],
            source_ref=_ref("artifact.xyz.mismatch", "artifact"),
        )


def test_structure_unit_conversion_rejects_silent_or_invalid_conversion() -> None:
    with pytest.raises(ValidationError, match="scale_factor"):
        StructureUnitConversion(
            unit_conversion_id="unit.invalid",
            quantity_kind=QuantityKind.LENGTH,
            input_unit="angstrom",
            output_unit="nm",
            scale_factor=0.0,
        )

    with pytest.raises(ValidationError, match="same-unit"):
        StructureUnitConversion(
            unit_conversion_id="unit.silent",
            quantity_kind=QuantityKind.LENGTH,
            input_unit="angstrom",
            output_unit="angstrom",
            scale_factor=0.1,
        )


def test_consistency_check_requires_reference_state_and_unit_conversion_refs() -> None:
    check = ConsistencyCheck(
        consistency_check_id="consistency.energy.compare.001",
        input_refs=[
            _ref("analysis.vasp.energy", "analysis_result"),
            _ref("analysis.gaussian.energy", "analysis_result"),
        ],
        reference_state_ref=_ref("reference.state.energy.zero.001", "reference_state"),
        unit_conversion_refs=[_ref("unit.hartree-to-ev", "unit_transformation")],
        status=GateStatus.BLOCKED,
        blockers=["reference state mismatch blocks direct comparison"],
    )

    assert check.ref().ref_type == "consistency_check"

    with pytest.raises(ValidationError, match="unit_conversion_refs"):
        ConsistencyCheck(
            consistency_check_id="consistency.energy.invalid",
            input_refs=[_ref("analysis.vasp.energy", "analysis_result")],
            reference_state_ref=_ref("reference.state.energy.zero.001", "reference_state"),
            unit_conversion_refs=[],
            status=GateStatus.PASS,
        )


def test_consistency_check_rejects_incompatible_units_and_mixed_conditions() -> None:
    with pytest.raises(ValidationError, match="reference_state_ref"):
        ConsistencyCheck(
            consistency_check_id="consistency.energy.missing-reference",
            input_refs=[_ref("analysis.vasp.energy", "analysis_result")],
            unit_conversion_refs=[_ref("unit.hartree-to-ev", "unit_transformation")],
            status=GateStatus.PASS,
        )

    with pytest.raises(ValidationError, match="reference_state"):
        ConsistencyCheck(
            consistency_check_id="consistency.energy.invalid-reference-kind",
            input_refs=[_ref("analysis.vasp.energy", "analysis_result")],
            reference_state_ref=_ref("analysis.vasp.energy", "analysis_result"),
            unit_conversion_refs=[_ref("unit.hartree-to-ev", "unit_transformation")],
            status=GateStatus.PASS,
        )

    with pytest.raises(ValidationError, match="unit_transformation"):
        ConsistencyCheck(
            consistency_check_id="consistency.energy.invalid-conversion-kind",
            input_refs=[_ref("analysis.vasp.energy", "analysis_result")],
            reference_state_ref=_ref("reference.state.energy.zero.001", "reference_state"),
            unit_conversion_refs=[_ref("analysis.vasp.energy", "analysis_result")],
            status=GateStatus.PASS,
        )

    with pytest.raises(ValidationError, match="incompatible units"):
        ConsistencyCheck(
            consistency_check_id="consistency.energy.incompatible-units",
            input_refs=[_ref("analysis.vasp.energy", "analysis_result")],
            reference_state_ref=_ref("reference.state.energy.zero.001", "reference_state"),
            unit_conversion_refs=[],
            input_unit="hartree",
            reference_unit="eV",
            status=GateStatus.PASS,
        )

    with pytest.raises(ValidationError, match="mixed-condition comparisons"):
        ConsistencyCheck(
            consistency_check_id="consistency.energy.mixed-conditions",
            input_refs=[
                _ref("analysis.vasp.energy.298k", "analysis_result"),
                _ref("analysis.gaussian.energy.0k", "analysis_result"),
            ],
            reference_state_ref=_ref("reference.state.energy.zero.001", "reference_state"),
            unit_conversion_refs=[_ref("unit.hartree-to-ev", "unit_transformation")],
            condition_signature={"temperature": "298.15 K", "pressure": "1 bar"},
            reference_condition_signature={"temperature": "0 K", "pressure": "1 bar"},
            status=GateStatus.PASS,
        )

    blocked = ConsistencyCheck(
        consistency_check_id="consistency.energy.mixed-conditions.blocked",
        input_refs=[
            _ref("analysis.vasp.energy.298k", "analysis_result"),
            _ref("analysis.gaussian.energy.0k", "analysis_result"),
        ],
        reference_state_ref=_ref("reference.state.energy.zero.001", "reference_state"),
        unit_conversion_refs=[_ref("unit.hartree-to-ev", "unit_transformation")],
        condition_signature={"temperature": "298.15 K", "pressure": "1 bar"},
        reference_condition_signature={"temperature": "0 K", "pressure": "1 bar"},
        status=GateStatus.BLOCKED,
        blockers=["mixed thermodynamic conditions block direct comparison"],
    )

    assert blocked.status == GateStatus.BLOCKED


def test_common_capability_contracts_are_exported_from_core_package() -> None:
    assert core.AtomIdentityMap is AtomIdentityMap
    assert core.KnowledgeBindingPackage is KnowledgeBindingPackage
    assert core.CoordinateSet is CoordinateSet
    assert core.CanonicalStructure is CanonicalStructure
    assert core.CanonicalMolecule is CanonicalMolecule
    assert core.ConversionReceipt is ConversionReceipt
    assert core.StructureConditionSet is StructureConditionSet
    assert core.StructureUnitConversion is StructureUnitConversion
    assert core.TopologyDescriptor is TopologyDescriptor
    assert core.TopologyReviewPacket is TopologyReviewPacket
    assert core.ConsistencyCheck is ConsistencyCheck
    assert core.Quantity is Quantity
    assert core.QuantityKind is QuantityKind
