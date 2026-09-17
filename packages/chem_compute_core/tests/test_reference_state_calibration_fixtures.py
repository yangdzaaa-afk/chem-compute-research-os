from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import Any, cast

import pytest
from chem_compute_core.contracts import (
    CanonicalMolecule,
    ClaimEligibility,
    ClaimReleaseDecision,
    ClaimReleasePolicy,
    ClaimReleaseState,
    ConsistencyCheck,
    CoordinateSet,
    EvidenceLedger,
    EvidenceLevel,
    EvidenceRecord,
    GateStatus,
    MethodProfile,
    ReferenceState,
    ScientificRuleKernel,
    StructureConditionSet,
    StructureUnitConversion,
    TopologyDescriptor,
    TopologyReviewPacket,
)
from chem_compute_core.structure_validation import (
    validate_reference_state_completeness,
    validate_structure_scientific_inputs,
)
from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[3]
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "reference_state_calibration"


def _load(name: str) -> dict[str, Any]:
    return cast(
        dict[str, Any],
        json.loads((FIXTURES / name).read_text(encoding="utf-8")),
    )


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _canonical_sha256(value: Any) -> str:
    payload = json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    ).encode()
    return hashlib.sha256(payload).hexdigest()


def _gate_sha256(gate: Any) -> str:
    return _canonical_sha256(gate.model_dump(mode="json"))


def _assert_artifact_binding(item: dict[str, Any]) -> None:
    if fixture_path := item.get("fixture_path"):
        path = FIXTURES / fixture_path
    elif tracked_path := item.get("tracked_path"):
        path = ROOT / tracked_path
    else:
        return
    assert path.is_file(), path
    assert path.stat().st_size == item["size"]
    assert _sha256(path) == item["sha256"]


def test_recorded_real_h2_calibration_replays_all_shared_scientific_gates() -> None:
    package = _load("h2_thermo_41472_package.json")
    structure = CanonicalMolecule.model_validate(package["canonical_molecule"])
    coordinates = CoordinateSet.model_validate(package["coordinate_set"])
    topology = TopologyDescriptor.model_validate(package["topology_descriptor"])
    review = TopologyReviewPacket.model_validate(package["topology_review_packet"])
    conversions = [
        StructureUnitConversion.model_validate(item)
        for item in package["unit_conversions"]
    ]
    method = MethodProfile.model_validate(package["method_profile"])
    condition = StructureConditionSet.model_validate(package["condition_set"])
    reference = ReferenceState.model_validate(package["reference_state"])

    gates = validate_structure_scientific_inputs(
        structure=structure,
        coordinates=coordinates,
        topology=topology,
        topology_review=review,
        unit_conversions=conversions,
        reference_state=reference,
        condition_set=condition,
        method_profile=method,
        previous_method_profile=method.model_copy(deep=True),
    )

    assert [gate.status for gate in gates] == [GateStatus.PASS] * 4
    expected_gates = {item["gate_id"]: item for item in package["gate_evidence"]}
    assert set(expected_gates) == {gate.gate_id for gate in gates}
    for gate in gates:
        expected = expected_gates[gate.gate_id]
        assert expected["status"] == gate.status.value
        assert _gate_sha256(gate) == expected["payload_sha256"]
        datetime.fromisoformat(expected["evaluated_at"])

    profile_gate = next(
        gate for gate in gates if gate.gate_id == "core.structure.method_profile.v1"
    )
    assert (
        f"method_profile_sha256:{package['method_profile_sha256']}"
        in profile_gate.evidence_refs
    )
    assert reference.reference_value is not None
    assert reference.reference_value.value == pytest.approx(-1.116427)
    assert reference.reference_value.unit == "hartree"
    assert condition.temperature is not None
    assert condition.temperature.value == pytest.approx(298.15)
    assert condition.pressure is not None
    assert condition.pressure.value == pytest.approx(1.0)
    assert condition.pressure.unit == "atm"


def test_recorded_real_h2_calibration_binds_sources_hashes_and_conditions() -> None:
    package = _load("h2_thermo_41472_package.json")
    assert package["source"]["job_id"] == "41472"
    assert package["source"]["scheduler_state"] == "COMPLETED"
    assert package["source"]["normal_termination"] is True
    assert package["source"]["authorization_id"] == (
        "auth.prom-t0019-gaussian-h2-thermo-20260717-v3"
    )
    assert package["source"]["runner_profile"] == (
        "yzw-cluster.gaussian.reference-state-calibration.v3"
    )
    assert len({item["artifact_id"] for item in package["source_artifacts"]}) == len(
        package["source_artifacts"]
    )
    for item in package["source_artifacts"]:
        _assert_artifact_binding(item)
        if item.get("remote_sha256"):
            assert item["remote_sha256"] == item["sha256"]

    authorization_created_at = datetime.fromisoformat(
        package["source"]["authorization_declared_created_at"]
    )
    preflight_evaluated_at = datetime.fromisoformat(
        package["source"]["preflight_evaluated_at"]
    )
    orchestration_started_at = datetime.fromisoformat(
        package["source"]["orchestration_started_at"]
    )
    assert authorization_created_at <= preflight_evaluated_at <= orchestration_started_at
    assert package["source"]["authorization_timeline_basis"] == (
        "same_host_declared_time_preflight_and_orchestrator_sequence"
    )

    input_text = (FIXTURES / "h2_thermo_41472.gjf").read_text(encoding="ascii")
    log_text = (FIXTURES / "h2_thermo_41472.log").read_text(
        encoding="utf-8", errors="replace"
    )
    assert "#p HF/STO-3G Opt Freq=ReadIsotopes SCF=Tight NoSymm" in input_text
    assert input_text.endswith("298.15 1.0 1.0\n1\n1\n\n")
    for marker in package["expected_log_markers"]:
        assert marker in log_text
    assert package["parsed_projection"] == {
        "last_scf_energy_hartree": -1.11750588511,
        "frequency_count": 1,
        "frequencies_cm1": [5481.1263],
        "imaginary_frequency_count": 0,
        "optimization_completed": True,
        "stationary_point_found": True,
        "sum_electronic_thermal_gibbs_hartree": -1.116427,
    }


def test_recorded_real_calibration_policy_cannot_release_scientific_claims() -> None:
    package = _load("h2_thermo_41472_package.json")
    policy = ClaimReleasePolicy.model_validate(package["claim_release_policy"])
    evidence = EvidenceRecord.model_validate(package["evidence_record"])
    ledger = EvidenceLedger.model_validate(package["evidence_ledger"])
    kernel = ScientificRuleKernel.model_validate(package["scientific_rule_kernel"])
    consistency = ConsistencyCheck.model_validate(package["consistency_check"])

    assert evidence.level == EvidenceLevel.AUTHORIZED_REAL_COMPUTE
    assert evidence.claim_eligibility == ClaimEligibility.ENGINEERING_VALIDATION
    assert ledger.records == [evidence]
    assert ledger.rule_kernel_ref == kernel.ref()
    assert consistency.status == GateStatus.PASS
    assert package["qualification_ceiling"] == "engineering_validation"
    assert package["final_input_approved"] is False
    assert package["publication_ready"] is False
    assert package["claim_release_performed"] is False
    assert package["capability_promotion_performed"] is False
    assert not policy.allows_state([evidence], ClaimReleaseState.INTERNAL_REVIEW)
    assert not policy.allows_state([evidence], ClaimReleaseState.ACCEPTED)
    with pytest.raises(ValidationError):
        ClaimReleaseDecision(
            decision_id="decision.h2.calibration.invalid-release",
            claim_ref=package["claim_ref"],
            target_state=ClaimReleaseState.ACCEPTED,
            policy=policy,
            evidence_records=[evidence],
            decided_by="fixture-test",
        )


def test_prior_real_h2_single_point_remains_blocked_without_fabricated_conditions() -> None:
    package = _load("h2_sp_41300_incomplete_package.json")
    structure = CanonicalMolecule.model_validate(package["canonical_molecule"])
    method = MethodProfile.model_validate(package["method_profile"])
    condition = StructureConditionSet.model_validate(package["condition_set"])
    reference = ReferenceState.model_validate(package["reference_state"])
    evidence = EvidenceRecord.model_validate(package["evidence_record"])

    gate = validate_reference_state_completeness(
        structure=structure,
        reference_state=reference,
        condition_set=condition,
        method_profile=method,
    )

    assert gate.status == GateStatus.FAIL
    assert set(gate.blockers) >= {
        "missing_reference_temperature",
        "missing_reference_pressure",
        "missing_reference_standard_state",
        "missing_reference_solvent_model",
        "missing_reference_electrochemical_context",
    }
    assert condition.temperature is None
    assert condition.pressure is None
    assert condition.standard_state is None
    assert condition.solvent_model is None
    assert condition.electrochemical_context == {}
    assert evidence.claim_eligibility == ClaimEligibility.ENGINEERING_VALIDATION
    assert package["reference_state_complete"] is False
    assert package["final_input_approved"] is False
    for item in package["source_artifacts"]:
        _assert_artifact_binding(item)


def test_calibration_fixture_detects_artifact_and_method_profile_tampering(
    tmp_path: Path,
) -> None:
    package = _load("h2_thermo_41472_package.json")
    source_log = FIXTURES / "h2_thermo_41472.log"
    tampered_log = tmp_path / "h2_thermo_41472.log"
    tampered_log.write_bytes(source_log.read_bytes() + b"\nmodified\n")
    log_binding = next(
        item for item in package["source_artifacts"] if item["role"] == "log"
    )
    assert _sha256(tampered_log) != log_binding["sha256"]

    method = MethodProfile.model_validate(package["method_profile"])
    changed = method.model_copy(
        update={"parameters": {**method.parameters, "basis": "6-31G"}}
    )
    changed_gate = validate_structure_scientific_inputs(
        structure=CanonicalMolecule.model_validate(package["canonical_molecule"]),
        coordinates=CoordinateSet.model_validate(package["coordinate_set"]),
        topology=TopologyDescriptor.model_validate(package["topology_descriptor"]),
        topology_review=TopologyReviewPacket.model_validate(
            package["topology_review_packet"]
        ),
        unit_conversions=[
            StructureUnitConversion.model_validate(item)
            for item in package["unit_conversions"]
        ],
        reference_state=ReferenceState.model_validate(package["reference_state"]),
        condition_set=StructureConditionSet.model_validate(package["condition_set"]),
        method_profile=changed,
        previous_method_profile=method,
    )[-1]
    assert changed_gate.status == GateStatus.FAIL
    assert "method_profile_changed_without_version_bump" in changed_gate.blockers
    assert (
        f"method_profile_sha256:{package['method_profile_sha256']}"
        in changed_gate.evidence_refs
    )
