from __future__ import annotations

import json

import pytest
from chem_compute_core.stage_response import build_stage_response, stage_response_from_payload


@pytest.mark.parametrize("source_mode", ["preview", "dry_run"])
def test_preview_is_limited_to_plan_stage(source_mode: str) -> None:
    response = build_stage_response(
        source_mode=source_mode,
        execution_requested=True,
        execution_performed=True,
        files_written=True,
        scheduler_accepted=True,
        output_collected=True,
        output_parsed=True,
        scientific_qualification_passed=True,
        evidence_recorded=True,
        claim_release_allowed=True,
    )

    assert response["stage"] == "plan_created"
    assert response["qualification_ceiling"] == "dry_run"
    assert response["execution_requested"] is True
    assert response["execution_performed"] is False
    assert response["files_written"] is False
    assert response["scheduler_accepted"] is False
    assert response["output_collected"] is False
    assert response["scientific_qualification_passed"] is False
    assert response["claim_release_allowed"] is False

    command_preview = build_stage_response(
        source_mode=source_mode,
        stage="command_generated",
    )
    assert command_preview["stage"] == "command_generated"


def test_fixture_parser_success_is_not_scientific_or_claim_success() -> None:
    response = build_stage_response(
        source_mode="fixture",
        execution_completed=True,
        output_collected=True,
        output_parsed=True,
        integrity_passed=True,
        scientific_qualification_passed=True,
        evidence_recorded=True,
        claim_release_allowed=True,
    )

    assert response["stage"] == "evidence_recorded"
    assert response["qualification_ceiling"] == "fixture_only"
    assert response["output_parsed"] is True
    assert response["scientific_qualification_passed"] is False
    assert response["evidence_recorded"] is True
    assert response["claim_release_allowed"] is False
    assert "simulated_evidence_only" in response["blockers"]


def test_scheduler_acceptance_does_not_imply_collected_output() -> None:
    response = build_stage_response(
        source_mode="real.remote",
        backend="slurm",
        execution_requested=True,
        scheduler_accepted=True,
    )

    assert response["stage"] == "scheduler_accepted"
    assert response["scheduler_accepted"] is True
    assert response["output_collected"] is False
    assert response["output_parsed"] is False
    assert response["scientific_qualification_passed"] is False


def test_parser_failure_fixture_stops_before_scientific_qualification() -> None:
    parser_failure_fixture = {
        "source_mode": "fixture",
        "execution_completed": True,
        "output_collected": True,
        "output_parsed": False,
        "integrity_passed": False,
        "blockers": ["parser_failed"],
    }
    response = build_stage_response(**parser_failure_fixture)

    assert response["stage"] == "output_collected"
    assert response["output_collected"] is True
    assert response["output_parsed"] is False
    assert response["scientific_qualification_passed"] is False
    assert response["claim_release_allowed"] is False
    assert response["blockers"] == ["parser_failed", "simulated_evidence_only"]


def test_parser_success_with_failed_science_gate_stops_at_integrity() -> None:
    response = build_stage_response(
        source_mode="real.local",
        backend="local",
        execution_completed=True,
        output_collected=True,
        output_parsed=True,
        integrity_passed=True,
        scientific_qualification_passed=False,
    )

    assert response["stage"] == "integrity_passed"
    assert response["output_parsed"] is True
    assert response["integrity_passed"] is True
    assert response["scientific_qualification_passed"] is False
    assert response["claim_release_allowed"] is False


def test_science_pass_without_evidence_receipt_cannot_release_claim() -> None:
    response = build_stage_response(
        source_mode="real.local",
        backend="local",
        execution_performed=True,
        process_started=True,
        execution_completed=True,
        output_collected=True,
        output_parsed=True,
        integrity_passed=True,
        scientific_qualification_passed=True,
        evidence_recorded=False,
        claim_release_allowed=True,
        run_id="run.1",
        attempt_id="attempt.1",
        input_hash="sha256:input",
        output_hash="sha256:output",
    )

    assert response["scientific_qualification_passed"] is True
    assert response["evidence_recorded"] is False
    assert response["claim_release_allowed"] is False
    assert response["qualification_ceiling"] == "scientific_qualification"
    assert "evidence_receipt_missing" in response["blockers"]


def test_claim_release_requires_explicit_complete_real_evidence() -> None:
    response = build_stage_response(
        source_mode="real.local",
        backend="local",
        execution_requested=True,
        execution_performed=True,
        process_started=True,
        execution_completed=True,
        output_collected=True,
        output_parsed=True,
        integrity_passed=True,
        scientific_qualification_passed=True,
        evidence_recorded=True,
        claim_release_allowed=True,
        run_id="run.1",
        attempt_id="attempt.1",
        input_hash="sha256:input",
        output_hash="sha256:output",
    )

    assert response["claim_release_allowed"] is True
    assert response["stage"] == "claim_release_allowed"
    assert response["qualification_ceiling"] == "claim_release"


def test_unknown_source_mode_and_backend_fail_closed() -> None:
    unknown_mode = build_stage_response(
        source_mode="productionish",
        scientific_qualification_passed=True,
        claim_release_allowed=True,
    )
    unknown_backend = build_stage_response(
        source_mode="real.local",
        backend="custom-runner-typo",
        execution_completed=True,
        output_collected=True,
        output_parsed=True,
        integrity_passed=True,
        scientific_qualification_passed=True,
        evidence_recorded=True,
        claim_release_allowed=True,
    )

    assert unknown_mode["source_mode"] == "unknown"
    assert unknown_mode["scientific_qualification_passed"] is False
    assert unknown_mode["claim_release_allowed"] is False
    assert "unknown_source_mode" in unknown_mode["blockers"]
    assert unknown_backend["scientific_qualification_passed"] is False
    assert unknown_backend["claim_release_allowed"] is False
    assert unknown_backend["qualification_ceiling"] == "not_qualified"
    assert "unknown_backend" in unknown_backend["blockers"]
    assert unknown_backend["backend"] == "custom-runner-typo"


def test_neb_review_backend_is_recognized_exactly() -> None:
    reviewed = build_stage_response(source_mode="real.local", backend="local.neb-review")
    unknown = build_stage_response(source_mode="real.local", backend="local.neb-review-typo")
    assert reviewed["backend"] == "local.neb-review"
    assert "unknown_backend" not in reviewed["blockers"]
    assert unknown["backend"] == "local.neb-review-typo"
    assert "unknown_backend" in unknown["blockers"]
    for backend in ("remote-slurm", "ssh_slurm", "local_neb-review"):
        near_match = build_stage_response(source_mode="real.remote", backend=backend)
        assert near_match["backend"] == backend
        assert "unknown_backend" in near_match["blockers"]


def test_empty_and_malformed_output_fail_closed() -> None:
    empty = build_stage_response(
        source_mode="real.local",
        output_collected=True,
        output_parsed=True,
        integrity_passed=True,
        output_size_bytes=0,
        scientific_qualification_passed=True,
    )
    malformed = build_stage_response(
        source_mode="real.local",
        output_collected=True,
        output_parsed=True,
        integrity_passed=True,
        output_well_formed=False,
        scientific_qualification_passed=True,
    )

    assert empty["output_collected"] is True
    assert empty["output_parsed"] is False
    assert empty["scientific_qualification_passed"] is False
    assert "empty_output" in empty["blockers"]
    assert malformed["output_parsed"] is False
    assert malformed["integrity_passed"] is False
    assert malformed["scientific_qualification_passed"] is False
    assert "malformed_output" in malformed["blockers"]


def test_local_fake_runner_and_json_serialization_keep_legacy_fields_compatible() -> None:
    response = build_stage_response(
        source_mode="local.fake",
        backend="local.fake",
        execution_requested=True,
        execution_performed=True,
        scheduler_accepted=True,
        output_collected=True,
        output_parsed=True,
        scientific_qualification_passed=True,
        claim_release_allowed=True,
    )
    legacy_payload = {"status": "collected", "result": {"id": "old-client"}, **response}
    decoded = json.loads(json.dumps(legacy_payload))

    assert decoded["status"] == "collected"
    assert decoded["result"] == {"id": "old-client"}
    assert decoded["source_mode"] == "local.fake"
    assert decoded["scheduler_accepted"] is False
    assert decoded["output_parsed"] is True
    assert decoded["scientific_qualification_passed"] is False
    assert decoded["claim_release_allowed"] is False


def test_payload_projection_keeps_nested_stage_receipt_authoritative() -> None:
    response = stage_response_from_payload(
        {
            "stage_response": {
                "source_mode": "real.local",
                "backend": "local",
                "output_collected": True,
                "output_parsed": False,
                "integrity_passed": False,
                "stage": "output_collected",
            },
            # A stale or untrusted wrapper must not promote the receipt.
            "source_mode": "real.local",
            "output_collected": True,
            "output_parsed": True,
            "integrity_passed": True,
            "scientific_qualification_passed": True,
            "claim_release_allowed": True,
        }
    )

    assert response["stage"] == "output_collected"
    assert response["output_parsed"] is False
    assert response["integrity_passed"] is False
    assert response["scientific_qualification_passed"] is False
    assert response["claim_release_allowed"] is False


def test_payload_projection_accepts_verified_flat_parser_result_without_nested_receipt() -> None:
    response = stage_response_from_payload(
        {
            "status": "ok",
            "source_mode": "real.local",
            "backend": "local",
            "execution_completed": True,
            "output_collected": True,
            "output_parsed": True,
            "integrity_passed": True,
            "output_identity": {
                "OUTCAR": {"sha256": "a" * 64, "bytes": 123},
            },
            "output_origin": "local_import",
            "parser_contract": "chem.compute.vasp.output.v2",
        }
    )

    # The generic projector preserves explicit parser facts for a flat result,
    # while still leaving qualification and claim release independent.
    assert response["stage"] == "integrity_passed"
    assert response["output_parsed"] is True
    assert response["integrity_passed"] is True
    assert response["scientific_qualification_passed"] is False
    assert response["claim_release_allowed"] is False
