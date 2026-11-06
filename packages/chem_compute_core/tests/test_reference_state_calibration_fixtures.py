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
