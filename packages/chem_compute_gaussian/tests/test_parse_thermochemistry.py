from __future__ import annotations

from pathlib import Path

from chem_compute_core import CanonicalExecutionChain, QualificationResult
from chem_compute_core.contracts import (
    ArtifactReceipt,
    ArtifactRole,
    ClaimEligibility,
    DomainRef,
    EvidenceLevel,
    GateStatus,
)

import chem_compute_gaussian as gaussian

FIXTURE_DIR = Path(__file__).parent / "fixtures"
THERMO_LOG = FIXTURE_DIR / "gaussian_opt_freq_thermo_realistic.txt"
ERROR_LOG = FIXTURE_DIR / "gaussian_error_termination.txt"


def _artifact(path: Path, artifact_id: str) -> ArtifactReceipt:
    return ArtifactReceipt(
        artifact_id=artifact_id,
        uri=f"fixture://{path.name}",
        sha256="d" * 64,
        byte_size=path.stat().st_size,
        media_type="text/plain",
        role=ArtifactRole.RAW_OUTPUT,
        producing_run_id=f"run.{artifact_id}",
    )


def test_gaussian_log_parser_extracts_route_frequencies_and_thermochemistry() -> None:
    artifact = _artifact(THERMO_LOG, "artifact.fixture.gaussian-thermo")

    package = gaussian.parse_gaussian_log_fixture(
        task_id="task.gaussian.thermo.fixture",
        artifact=artifact,
        text=THERMO_LOG.read_text(encoding="utf-8"),
    )
    data = package.parsed_result.data
    analysis = gaussian.analyze_gaussian_thermochemistry(
        package.parsed_result,
        reference_state_ref="reference-state.gaussian.fixture",
        method_profile_ref="method-profile.gaussian.b3lyp-631gd.fixture",
        citation_ref="citation.gaussian.thermo.fixture",
    )

    assert package.parser_quality_gate.status == GateStatus.PASS
    assert data["route_metadata"]["method"] == "B3LYP"
    assert data["route_metadata"]["basis"] == "6-31G(d)"
    assert data["route_metadata"]["job_keywords"] == ["Opt", "Freq", "SCF=Tight"]
    assert data["frequency_count"] == 3
    assert data["imaginary_frequency_count"] == 0
    assert data["thermochemistry"]["zero_point_correction_hartree"] == 0.021234
    assert data["thermochemistry"]["sum_electronic_thermal_gibbs_hartree"] == -76.396544
    assert package.evidence_record.metadata["thermochemistry_available"] is True
    assert package.parser_receipt.task_ref.ref_id == package.parsed_result.task_id
    assert package.parser_receipt.parsed_result_ref.ref_type == "parsed_result"
    assert package.parser_receipt.claim_eligibility_ceiling.value == "engineering_validation"
    assert package.evidence_record.metadata["failure_class"] == "none"

    assert analysis.summary["thermochemistry_available"] is True
    assert analysis.summary["route_metadata"]["method"] == "B3LYP"
    assert analysis.summary["imaginary_frequency_count"] == 0
    assert "authorized_real_compute_required" in analysis.gate_results[0].blockers
    assert "reference_state_required" not in analysis.gate_results[0].blockers
    assert analysis.gate_results[0].status == GateStatus.BLOCKED


def test_gaussian_log_parser_binds_error_termination_to_evidence() -> None:
    artifact = _artifact(ERROR_LOG, "artifact.fixture.gaussian-error")

    package = gaussian.parse_gaussian_log_fixture(
        task_id="task.gaussian.error.fixture",
        artifact=artifact,
        text=ERROR_LOG.read_text(encoding="utf-8"),
    )
    data = package.parsed_result.data

    assert package.parser_quality_gate.status == GateStatus.BLOCKED
    assert data["normal_termination"] is False
    assert data["error_termination"] is True
    assert data["termination_status"] == "error"
    assert data["failure_class"] == "link9999"
    assert "gaussian_normal_termination_missing" in package.parser_quality_gate.blockers
    assert "gaussian_failure_marker:link9999" in package.parser_quality_gate.blockers
    assert package.evidence_record.metadata["failure_class"] == "link9999"
    assert package.evidence_record.metadata["parser_blockers"] == package.parser_quality_gate.blockers


def test_gaussian_parser_qualification_binds_canonical_execution_chain() -> None:
    artifact = _artifact(THERMO_LOG, "artifact.fixture.gaussian-chain")
    package = gaussian.parse_gaussian_log_fixture(
        task_id="task.gaussian.chain.fixture",
        artifact=artifact,
        text=THERMO_LOG.read_text(encoding="utf-8"),
    )
    qualification = QualificationResult.issue(
        parser_receipt=package.parser_receipt,
        qualification_gate_refs=[
            DomainRef(ref_id=package.parser_quality_gate.gate_id, ref_type="gate_result")
        ],
        evidence_ref=package.evidence_record.ref(),
        evidence_level=EvidenceLevel.PARSER_REPLAY,
        claim_eligibility_ceiling=ClaimEligibility.ENGINEERING_VALIDATION,
        status=package.parser_quality_gate.status,
        limitations=["fixture replay only", "authorized real compute required"],
    )
    chain = CanonicalExecutionChain.issue(
        research_decision_package_ref=DomainRef(
            ref_id="rdp.gaussian.fixture", ref_type="research_decision_package"
        ),
        task_graph_ref=DomainRef(ref_id="graph.gaussian.fixture", ref_type="task_graph"),
        task_ref=DomainRef(ref_id=package.parsed_result.task_id, ref_type="calculation_task"),
        submission_request_ref=DomainRef(
            ref_id="submit.gaussian.fixture", ref_type="submission_request"
        ),
        run_ref=DomainRef(ref_id="run.gaussian.fixture", ref_type="run"),
    )
    bound = chain.bind_parser_receipt(package.parser_receipt).bind_qualification_result(
        qualification
    )

    assert bound.parser_receipt_ref == package.parser_receipt.ref()
    assert bound.qualification_result_ref == qualification.ref()
    assert qualification.scientific_claims_permitted is False
