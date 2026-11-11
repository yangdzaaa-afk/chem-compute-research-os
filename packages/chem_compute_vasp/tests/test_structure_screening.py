from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta

import pytest
from chem_compute_vasp.modeling import (
    CandidateManifestEntry,
    CandidateScreeningReceipt,
    CandidateStructureManifest,
    LocalStructureSnapshot,
    StructureScreeningRequest,
    build_vasp_candidate_prepare_preview,
    prescreen_candidate_manifest,
    screening_output_ref,
    snapshot_to_vasp_structure_inputs,
)
from pydantic import ValidationError


def _snapshot(*, structure_id: str = "ag-no2", shift: float = 0.0) -> LocalStructureSnapshot:
    return LocalStructureSnapshot.from_payload(
        structure_id=structure_id,
        species=["O", "Ag", "N", "O"],
        lattice_angstrom=[[8.0, 0.0, 0.0], [0.0, 8.0, 0.0], [0.0, 0.0, 8.0]],
        fractional_coordinates=[
            [0.2 + shift, 0.3, 0.4],
            [0.5, 0.5, 0.5],
            [0.25, 0.3, 0.4],
            [0.3, 0.3, 0.4],
        ],
        constraints=[[1]],
        atom_identity=[
            {
                "source_index": 10,
                "parent_source_index": 0,
                "element": "O",
                "role": "adsorbate",
                "constraint_identity": "free",
            },
            {
                "source_index": 3,
                "parent_source_index": 1,
                "element": "Ag",
                "role": "substrate",
                "constraint_identity": "fixed:0",
            },
            {
                "source_index": 11,
                "parent_source_index": 2,
                "element": "N",
                "role": "adsorbate",
                "constraint_identity": "free",
            },
            {
                "source_index": 12,
                "parent_source_index": 3,
                "element": "O",
                "role": "adsorbate",
                "constraint_identity": "free",
            },
        ],
    )


def _manifest(*, snapshots: tuple[LocalStructureSnapshot, ...] | None = None) -> CandidateStructureManifest:
    snapshots = snapshots or (_snapshot(structure_id="candidate-a"), _snapshot(structure_id="candidate-b", shift=0.01))
    entries = tuple(
        CandidateManifestEntry(
            candidate_id=f"candidate-{index}",
            source_ref=f"fixture:screening/candidate:candidate-{index}",
            structure_sha256=snapshot.content_sha256,
            structure=snapshot,
        )
        for index, snapshot in enumerate(snapshots)
    )
    return CandidateStructureManifest.issue(
        manifest_id="manifest-ag-no2",
        source_kind="fixture",
        source_ref="fixture:screening",
        candidates=entries,
    )


def _request(manifest: CandidateStructureManifest, *, top_k: int = 1) -> StructureScreeningRequest:
    return StructureScreeningRequest(
        manifest=manifest,
        mode="execute_local",
        backend="ase_emt",
        metric="potential_energy",
        unit="eV",
        top_k=top_k,
        tie_break="score_ascending_candidate_id",
        failure_policy="fail_all",
        receipt_ttl_seconds=600,
    )


def test_ase_prescreen_ranks_manifest_and_builds_ag_no2_preview_with_identity_mapping() -> None:
    manifest = _manifest()
    request = _request(manifest, top_k=2)
    receipt = prescreen_candidate_manifest(request)
    assert [item.rank for item in sorted(receipt.candidate_scores, key=lambda item: item.rank)] == [1, 2]
    assert receipt.selected_candidate_ids == tuple(
        item.candidate_id for item in sorted(receipt.candidate_scores, key=lambda item: item.rank)
    )
    assert receipt.qualification_ceiling == "engineering_candidate_ranking"

    output_ref = screening_output_ref(receipt)
    preview = build_vasp_candidate_prepare_preview(
        manifest=manifest,
        receipt=receipt,
        output_ref=output_ref,
    )
    assert preview.scientific_qualification_passed is False
    assert preview.vasp_calculation_performed is False
    assert preview.screening_output_ref.sha256 == receipt.output_sha256
    first = preview.selected_candidates[0]
    assert first.element_order == ("O", "Ag", "N")
    assert [row.element for row in first.atom_rows] == ["O", "O", "Ag", "N"]
    assert [row.source_index for row in first.atom_rows] == [10, 12, 3, 11]
    assert [row.parent_source_index for row in first.atom_rows] == [0, 3, 1, 2]
    assert [row.role for row in first.atom_rows] == ["adsorbate", "adsorbate", "substrate", "adsorbate"]
    assert first.atom_rows[2].selective_dynamics == (False, False, False)
    assert first.atom_rows[0].fractional_coordinates == pytest.approx((0.2, 0.3, 0.4))
    assert first.atom_rows[1].fractional_coordinates == pytest.approx((0.3, 0.3, 0.4))

    inputs = snapshot_to_vasp_structure_inputs(manifest.candidates[0].structure)
    assert inputs.source_index_by_row == (10, 12, 3, 11)
    assert inputs.coordinate_set.coordinates[0] == pytest.approx((0.2, 0.3, 0.4))


def test_manifest_rejects_empty_duplicate_heterogeneous_and_hash_mismatch() -> None:
    snapshot = _snapshot()
    with pytest.raises(ValidationError):
        CandidateStructureManifest.issue(
            manifest_id="empty",
            source_kind="fixture",
            source_ref="fixture:empty",
            candidates=(),
        )

    duplicate = CandidateManifestEntry(
        candidate_id="same",
        source_ref="fixture:dup/candidate:same",
        structure_sha256=snapshot.content_sha256,
        structure=snapshot,
    )
    with pytest.raises(ValidationError, match="duplicate candidate ids"):
        CandidateStructureManifest.issue(
            manifest_id="duplicate",
            source_kind="fixture",
            source_ref="fixture:dup",
            candidates=(
                duplicate,
                duplicate.model_copy(update={"source_ref": "fixture:dup/candidate:other"}),
            ),
        )

    with pytest.raises(ValidationError, match="heterogeneous"):
        _manifest(snapshots=(snapshot, LocalStructureSnapshot.from_payload(
            structure_id="other-composition",
            species=["Ag"],
            lattice_angstrom=[[8, 0, 0], [0, 8, 0], [0, 0, 8]],
            fractional_coordinates=[[0, 0, 0]],
        )))

    with pytest.raises(ValidationError, match="does not match"):
        CandidateManifestEntry(
            candidate_id="bad-hash",
            source_ref="fixture:bad/candidate:bad-hash",
            structure_sha256="0" * 64,
            structure=snapshot,
        )


def test_snapshot_rechecks_hash_identity_and_atom_count_on_json_reentry() -> None:
    snapshot = _snapshot()
    payload = snapshot.model_dump(mode="json")
    payload["fractional_coordinates"] = payload["fractional_coordinates"][:-1]
    payload["content_sha256"] = _canonical_hash({key: value for key, value in payload.items() if key != "content_sha256"})
    with pytest.raises(ValidationError, match="fractional_coordinates"):
        LocalStructureSnapshot.model_validate(payload)

    payload = snapshot.model_dump(mode="json")
    payload["atom_identity"][0]["role"] = "wrong-role"
    with pytest.raises(ValidationError, match="content_sha256"):
        LocalStructureSnapshot.model_validate(payload)
    payload["content_sha256"] = _canonical_hash({key: value for key, value in payload.items() if key != "content_sha256"})
    changed = LocalStructureSnapshot.model_validate(payload)
    assert changed.atom_identity[0].role == "wrong-role"
    assert changed.content_sha256 == _canonical_hash(changed.payload())


def test_stable_tie_break_expiry_and_output_ref_binding_fail_closed() -> None:
    manifest = _manifest(snapshots=(_snapshot(structure_id="same-a"), _snapshot(structure_id="same-b")))
    request = _request(manifest, top_k=1)
    now = datetime(2026, 11, 11, tzinfo=UTC)
    receipt = CandidateScreeningReceipt.issue(
        manifest=manifest,
        request=request,
        score_values={"candidate-0": -2.0, "candidate-1": -2.0},
        backend_version="3.29.0",
        created_at=now,
    )
    assert receipt.selected_candidate_ids == ("candidate-0",)
    ref = screening_output_ref(receipt)
    with pytest.raises(ValueError, match="expired"):
        build_vasp_candidate_prepare_preview(
            manifest=manifest,
            receipt=receipt,
            output_ref=ref,
            now=now + timedelta(seconds=601),
        )
    forged_ref = ref.model_copy(update={"sha256": "f" * 64})
    with pytest.raises(ValueError, match="OutputRef"):
        build_vasp_candidate_prepare_preview(
            manifest=manifest,
            receipt=receipt,
            output_ref=forged_ref,
            now=now + timedelta(seconds=1),
        )
    with pytest.raises(ValueError, match="top_k"):
        _request(manifest, top_k=3)


def test_legacy_snapshot_payload_is_upgraded_only_after_old_hash_verifies() -> None:
    legacy = {
        "structure_id": "legacy-cu",
        "species": ["Cu"],
        "lattice_angstrom": [[3.61, 0.0, 0.0], [0.0, 3.61, 0.0], [0.0, 0.0, 3.61]],
        "fractional_coordinates": [[0.0, 0.0, 0.0]],
        "pbc": [True, True, True],
        "constraints": [],
    }
    legacy["content_sha256"] = _canonical_hash(legacy)
    upgraded = LocalStructureSnapshot.model_validate({**legacy})
    assert upgraded.atom_identity[0].role == "unspecified"
    assert upgraded.content_sha256 != legacy["content_sha256"]
    with pytest.raises(ValidationError, match="legacy content_sha256"):
        LocalStructureSnapshot.model_validate({**legacy, "content_sha256": "0" * 64})


def _canonical_hash(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
