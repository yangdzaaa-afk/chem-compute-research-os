from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta
from typing import ClassVar

import numpy as np
import pytest
from ase.calculators.calculator import Calculator, all_changes
from chem_compute_vasp.modeling import (
    AdsorbateModelingRequest,
    CandidateManifestEntry,
    CandidateScreeningReceipt,
    CandidateStructureManifest,
    LocalMLIPScreeningSpec,
    LocalModelCandidate,
    LocalStructureSnapshot,
    StructureScreeningRequest,
    StructureScreeningWorkflowRequest,
    build_vasp_candidate_prepare_preview,
    issue_adsorbate_candidate_manifest,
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


def _manifest(
    *,
    snapshots: tuple[LocalStructureSnapshot, ...] | None = None,
    geometry_groups: tuple[str | None, ...] | None = None,
) -> CandidateStructureManifest:
    snapshots = snapshots or (_snapshot(structure_id="candidate-a"), _snapshot(structure_id="candidate-b", shift=0.01))
    entries = tuple(
        CandidateManifestEntry(
            candidate_id=f"candidate-{index}",
            source_ref=f"fixture:screening/candidate:candidate-{index}",
            geometry_group=geometry_groups[index] if geometry_groups else None,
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


def _adsorbate_request() -> AdsorbateModelingRequest:
    return AdsorbateModelingRequest(
        request_id="ag-no2",
        slab=_snapshot(structure_id="ag-slab"),
        adsorbate=LocalStructureSnapshot.from_payload(
            structure_id="no2",
            species=["N", "O", "O"],
            lattice_angstrom=[[8, 0, 0], [0, 8, 0], [0, 0, 8]],
            fractional_coordinates=[[0.5, 0.5, 0.5], [0.62, 0.5, 0.5], [0.44, 0.6, 0.5]],
            pbc=(False, False, False),
        ),
        distance_angstrom=2,
        site_kinds=("ontop",),
        coverage_fractions=(1.0,),
        max_configurations=2,
    )


def _candidate_output(candidates: list[LocalModelCandidate]) -> dict[str, object]:
    def encoded(value):
        return hashlib.sha256(
            json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()

    return {
        "status": "ok",
        "operation": "adsorbate_coverage_enumeration",
        "candidate_count": len(candidates),
        "candidates": [item.model_dump(mode="json") for item in candidates],
        "input_sha256": encoded([item.input_sha256 for item in candidates]),
        "output_sha256": encoded([item.output_sha256 for item in candidates]),
    }


def _adsorbate_candidate(request: AdsorbateModelingRequest, snapshot: LocalStructureSnapshot):
    return LocalModelCandidate.issue(
        candidate_id=f"{snapshot.structure_id}.candidate",
        operation="adsorbate_coverage_enumeration",
        source_structure_ref=request.slab.structure_id,
        structure=snapshot,
        decision_context=request.decision_context,
        algorithm_id="fixture.adsorbate-generator",
        algorithm_version="1",
        input_payload={"request_id": request.request_id},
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


def test_geometry_dedup_clusters_reordered_relaxed_candidates_and_hands_off_best() -> None:
    source = _snapshot(structure_id="candidate-a")
    order = (2, 1, 3, 0)
    reordered = LocalStructureSnapshot.from_payload(
        structure_id="candidate-b-reordered",
        species=[source.species[index] for index in order],
        lattice_angstrom=source.lattice_angstrom,
        fractional_coordinates=[source.fractional_coordinates[index] for index in order],
        pbc=source.pbc,
        constraints=((order.index(1),),),
        atom_identity=[source.atom_identity[index] for index in order],
    )
    manifest = _manifest(snapshots=(source, reordered))
    request = _request(manifest, top_k=2).model_copy(
        update={"deduplicate_geometry": True, "geometry_match_ltol": 0.1, "geometry_match_stol": 0.2}
    )
    receipt = prescreen_candidate_manifest(request)

    assert receipt.deduplicate_geometry is True
    assert receipt.geometry_match_ltol == 0.1
    assert len(receipt.geometry_clusters) == 1
    cluster = receipt.geometry_clusters[0]
    assert cluster.member_candidate_ids == ("candidate-0", "candidate-1")
    assert cluster.representative_candidate_id == "candidate-0"
    assert cluster.selection_reason == "lowest_screening_energy_then_candidate_id"
    assert receipt.selected_candidate_ids == ("candidate-0",)
    preview = build_vasp_candidate_prepare_preview(
        manifest=manifest,
        receipt=receipt,
        output_ref=screening_output_ref(receipt),
    )
    assert len(preview.selected_candidates) == 1
    assert preview.selected_candidates[0].candidate_id == "candidate-0"


def test_geometry_dedup_keeps_explicit_substrate_groups_separate() -> None:
    manifest = _manifest(
        snapshots=(_snapshot(structure_id="same-a"), _snapshot(structure_id="same-b")),
        geometry_groups=("substrate:cu111", "substrate:ag111"),
    )
    request = _request(manifest, top_k=2).model_copy(update={"deduplicate_geometry": True})
    receipt = prescreen_candidate_manifest(request)
    assert len(receipt.geometry_clusters) == 2
    assert {cluster.geometry_group for cluster in receipt.geometry_clusters} == {
        "substrate:cu111",
        "substrate:ag111",
    }
    assert len(receipt.selected_candidate_ids) == 2


class _FixedForceCalculator(Calculator):
    implemented_properties: ClassVar[list[str]] = ["energy", "forces"]

    def calculate(self, atoms=None, properties=("energy",), system_changes=all_changes):
        super().calculate(atoms, properties, system_changes)
        self.results["energy"] = -1.25
        self.results["forces"] = np.full((len(atoms), 3), 0.1)


def _mlip_screening_request(
    manifest: CandidateStructureManifest,
    *,
    optimizer_id: str = "none",
    fmax_ev_per_angstrom: float | None = None,
    max_steps: int | None = None,
) -> StructureScreeningRequest:
    return StructureScreeningRequest(
        manifest=manifest,
        mode="execute_local",
        backend="local_mlip",
        local_mlip=LocalMLIPScreeningSpec(
            model_id="chgnet",
            weights_path="/models/chgnet-r2scan.pth.tar",
            weights_sha256="a" * 64,
            device="cpu",
            optimizer_id=optimizer_id,
            fmax_ev_per_angstrom=fmax_ev_per_angstrom,
            max_steps=max_steps,
        ),
        metric="potential_energy",
        unit="eV",
        top_k=1,
        tie_break="score_ascending_candidate_id",
        failure_policy="fail_all",
        receipt_ttl_seconds=600,
    )


def test_local_mlip_prescreen_binds_model_weights_forces_and_prepare_preview() -> None:
    manifest = _manifest()
    request = _mlip_screening_request(manifest)
    receipt = prescreen_candidate_manifest(
        request,
        calculator_factory=_FixedForceCalculator,
        backend_version="0.4.2",
    )

    assert receipt.backend == "local_mlip"
    assert receipt.model_id == "chgnet"
    assert receipt.weights_sha256 == "a" * 64
    assert receipt.device == "cpu"
    for score in receipt.candidate_scores:
        assert score.forces_ev_per_angstrom == ((0.1, 0.1, 0.1),) * 4
        assert score.force_max_ev_per_angstrom == pytest.approx(3**0.5 * 0.1)
        assert score.forces_sha256

    preview = build_vasp_candidate_prepare_preview(
        manifest=manifest,
        receipt=receipt,
        output_ref=screening_output_ref(receipt),
    )
    assert preview.scientific_qualification_passed is False
    assert preview.screening_receipt.backend_version == "0.4.2"
    assert preview.selected_candidates[0].structure == manifest.candidates[0].structure


def test_local_mlip_short_relaxation_requires_explicit_limits_and_returns_structure() -> None:
    manifest = _manifest()
    with pytest.raises(ValidationError, match="explicit fmax_ev_per_angstrom and max_steps"):
        _mlip_screening_request(manifest, optimizer_id="FIRE")

    request = _mlip_screening_request(
        manifest,
        optimizer_id="FIRE",
        fmax_ev_per_angstrom=0.01,
        max_steps=3,
    )
    receipt = prescreen_candidate_manifest(
        request,
        calculator_factory=_FixedForceCalculator,
        backend_version="0.4.2",
    )
    score = receipt.candidate_scores[0]

    assert score.optimizer_id == "FIRE"
    assert score.optimizer_converged is False
    assert 0 < score.optimizer_steps <= 3
    assert score.optimized_structure is not None
    assert score.structure_sha256 == score.optimized_structure.content_sha256
    assert score.input_structure_sha256 == manifest.candidates[0].structure.content_sha256
    assert score.optimized_structure.atom_identity == manifest.candidates[0].structure.atom_identity
    preview = build_vasp_candidate_prepare_preview(
        manifest=manifest,
        receipt=receipt,
        output_ref=screening_output_ref(receipt),
    )
    assert preview.selected_candidates[0].structure == score.optimized_structure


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


def test_adsorbate_candidate_output_becomes_a_bound_structure_manifest() -> None:
    request = _adsorbate_request()
    candidate = _adsorbate_candidate(request, _snapshot(structure_id="generated-a"))
    manifest = issue_adsorbate_candidate_manifest(
        _candidate_output([candidate]),
        request,
        manifest_id="generated-manifest",
        source_ref="campaign:adsorbate-screen/generated",
    )

    entry = manifest.candidates[0]
    assert manifest.source_kind == "campaign_candidate_manifest"
    assert entry.candidate_id == candidate.candidate_id
    assert entry.source_ref == f"{manifest.source_ref}/candidate:{candidate.candidate_id}"
    assert entry.structure_sha256 == candidate.structure.content_sha256
    assert entry.structure == candidate.structure


@pytest.mark.parametrize("invalid_output", ["missing_snapshot", "hash_mismatch", "unknown_source", "aggregate_hash"])
def test_adsorbate_candidate_output_rejects_missing_or_unbound_data(invalid_output) -> None:
    request = _adsorbate_request()
    candidate = _adsorbate_candidate(request, _snapshot(structure_id="generated-a"))
    output = _candidate_output([candidate])
    if invalid_output == "missing_snapshot":
        output["candidates"][0].pop("structure")
    elif invalid_output == "hash_mismatch":
        output["candidates"][0]["output_sha256"] = "0" * 64
    elif invalid_output == "unknown_source":
        output["candidates"][0]["source_structure_ref"] = "unknown:slab"
    else:
        output["output_sha256"] = "0" * 64

    with pytest.raises((ValidationError, ValueError)):
        issue_adsorbate_candidate_manifest(
            output,
            request,
            manifest_id="invalid-manifest",
            source_ref="campaign:adsorbate-screen/invalid",
        )


def test_adsorbate_manifest_rejects_heterogeneous_output_and_multiple_coverages() -> None:
    request = _adsorbate_request()
    candidates = [
        _adsorbate_candidate(request, _snapshot(structure_id="generated-a")),
        _adsorbate_candidate(
            request,
            LocalStructureSnapshot.from_payload(
                structure_id="generated-b",
                species=["Ag"],
                lattice_angstrom=[[8, 0, 0], [0, 8, 0], [0, 0, 8]],
                fractional_coordinates=[[0.5, 0.5, 0.5]],
            ),
        ),
    ]
    with pytest.raises(ValidationError, match="heterogeneous"):
        issue_adsorbate_candidate_manifest(
            _candidate_output(candidates),
            request,
            manifest_id="heterogeneous-manifest",
            source_ref="campaign:adsorbate-screen/heterogeneous",
        )

    payload = {
        "adsorbate_request": {
            **request.model_dump(mode="json"),
            "coverage_fractions": [0.5, 1.0],
        },
        "mode": "execute_local",
        "backend": "ase_emt",
        "metric": "potential_energy",
        "unit": "eV",
        "top_k": 1,
        "tie_break": "score_ascending_candidate_id",
        "failure_policy": "fail_all",
        "receipt_ttl_seconds": 300,
    }
    with pytest.raises(ValidationError, match="one coverage_fraction"):
        StructureScreeningWorkflowRequest.model_validate(payload)


def _canonical_hash(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
