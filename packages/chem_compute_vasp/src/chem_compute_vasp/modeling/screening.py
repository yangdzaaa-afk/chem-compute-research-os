from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta
from typing import Any, Literal, cast

from chem_compute_core.workflow_envelope import OutputRef
from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_vasp.modeling.adapters import (
    VaspStructureInputs,
    snapshot_to_pymatgen,
    snapshot_to_vasp_structure_inputs,
)
from chem_compute_vasp.modeling.adsorption import AdsorbateModelingRequest
from chem_compute_vasp.modeling.common import LocalModelCandidate, dependency_version
from chem_compute_vasp.modeling.structures import LocalStructureSnapshot

_SOURCE_PREFIX = {
    "campaign_candidate_manifest": "campaign:",
    "structure_provider_record": "provider:",
    "fixture": "fixture:",
}
_ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$"


class CandidateManifestEntry(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    candidate_id: str = Field(min_length=1, pattern=_ID_PATTERN)
    source_ref: str = Field(min_length=1)
    geometry_group: str | None = Field(default=None, min_length=1, max_length=128)
    structure_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    structure: LocalStructureSnapshot

    @model_validator(mode="after")
    def validate_snapshot_binding(self) -> CandidateManifestEntry:
        checked = LocalStructureSnapshot.model_validate_json(self.structure.model_dump_json())
        if self.structure_sha256 != checked.content_sha256:
            raise ValueError("candidate structure hash does not match its snapshot")
        if not self.source_ref.strip():
            raise ValueError("candidate source_ref is required")
        return self


class CandidateStructureManifest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["chem.compute.candidate-structure-manifest.v1"] = (
        "chem.compute.candidate-structure-manifest.v1"
    )
    manifest_id: str = Field(min_length=1, pattern=_ID_PATTERN)
    source_kind: Literal[
        "campaign_candidate_manifest", "structure_provider_record", "fixture"
    ]
    source_ref: str = Field(min_length=1)
    candidates: tuple[CandidateManifestEntry, ...] = Field(min_length=1, max_length=128)
    content_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def validate_manifest(self) -> CandidateStructureManifest:
        prefix = _SOURCE_PREFIX[self.source_kind]
        if not self.source_ref.startswith(prefix):
            raise ValueError("candidate manifest source_ref does not match source_kind")
        if not self.source_ref.strip() or self.source_ref.strip() != self.source_ref:
            raise ValueError("candidate manifest source_ref must be a canonical non-empty reference")
        candidate_ids = [item.candidate_id for item in self.candidates]
        if len(candidate_ids) != len(set(candidate_ids)):
            raise ValueError("candidate manifest contains duplicate candidate ids")
        source_refs = [item.source_ref for item in self.candidates]
        if len(source_refs) != len(set(source_refs)):
            raise ValueError("candidate manifest contains duplicate candidate source refs")
        if any(
            item.source_ref != f"{self.source_ref}/candidate:{item.candidate_id}"
            for item in self.candidates
        ):
            raise ValueError("candidate source_ref is not bound to its manifest and candidate id")
        signatures = {_candidate_signature(item.structure) for item in self.candidates}
        if len(signatures) != 1:
            raise ValueError("candidate manifest contains heterogeneous structures")
        if self.content_sha256 != _digest(self.payload()):
            raise ValueError("candidate manifest hash does not match its content")
        return self

    @classmethod
    def issue(
        cls,
        *,
        manifest_id: str,
        source_kind: Literal[
            "campaign_candidate_manifest", "structure_provider_record", "fixture"
        ],
        source_ref: str,
        candidates: tuple[CandidateManifestEntry, ...] | list[CandidateManifestEntry],
    ) -> CandidateStructureManifest:
        payload: dict[str, Any] = {
            "schema_version": "chem.compute.candidate-structure-manifest.v1",
            "manifest_id": manifest_id,
            "source_kind": source_kind,
            "source_ref": source_ref,
            "candidates": [item.model_dump(mode="json") for item in candidates],
        }
        return cls(**payload, content_sha256=_digest(payload))

    def payload(self) -> dict[str, Any]:
        return self.model_dump(mode="json", exclude={"content_sha256"})


class LocalMLIPScreeningSpec(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    model_id: Literal["chgnet", "sevennet", "mattersim", "mace", "matgl", "orb", "upet"]
    weights_path: str = Field(min_length=1)
    weights_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    device: Literal["cpu", "mps", "cuda"]
    model_modal: str | None = None
    variant: Literal["generic", "mp"] = "generic"
    head: str | None = None
    dtype: Literal["float32", "float64"] = "float32"
    python_environment: str | None = Field(default=None, min_length=1, max_length=64, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
    runtime_timeout_seconds: int = Field(default=600, ge=1, le=900)
    optimizer_id: Literal["none", "BFGS", "FIRE"] = "none"
    fmax_ev_per_angstrom: float | None = Field(default=None, gt=0, le=0.5)
    max_steps: int | None = Field(default=None, ge=1, le=50)

    @model_validator(mode="after")
    def validate_relaxation(self) -> LocalMLIPScreeningSpec:
        if self.model_id != "mace" and (self.head is not None or self.variant != "generic"):
            raise ValueError("head and variant are supported only for MACE checkpoints")
        if self.model_id == "sevennet" and not self.model_modal:
            raise ValueError("sevennet model_modal is required to select the checkpoint mode")
        if self.model_id != "sevennet" and self.model_modal is not None:
            raise ValueError("model_modal is supported only for SevenNet checkpoints")
        if self.optimizer_id == "none":
            if self.fmax_ev_per_angstrom is not None or self.max_steps is not None:
                raise ValueError("relaxation settings require an explicit optimizer_id")
        elif self.fmax_ev_per_angstrom is None or self.max_steps is None:
            raise ValueError("relaxation requires explicit fmax_ev_per_angstrom and max_steps")
        return self


class StructureScreeningRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    manifest: CandidateStructureManifest
    mode: Literal["preview", "execute_local"]
    backend: Literal["ase_emt", "local_mlip"]
    local_mlip: LocalMLIPScreeningSpec | None = None
    metric: Literal["potential_energy"]
    unit: Literal["eV"]
    top_k: int = Field(ge=1, le=128)
    deduplicate_geometry: bool = False
    geometry_match_ltol: float = Field(default=0.2, ge=0, le=0.5)
    geometry_match_stol: float = Field(default=0.3, ge=0, le=1)
    geometry_match_angle_tol_deg: float = Field(default=5, ge=0, le=10)
    tie_break: Literal["score_ascending_candidate_id"]
    failure_policy: Literal["fail_all"]
    receipt_ttl_seconds: int = Field(ge=1, le=3600)

    @model_validator(mode="after")
    def validate_top_k(self) -> StructureScreeningRequest:
        if self.top_k > len(self.manifest.candidates):
            raise ValueError("top_k cannot exceed candidate count")
        if (self.backend == "local_mlip") != (self.local_mlip is not None):
            raise ValueError("local_mlip configuration is required only for backend=local_mlip")
        return self


class StructureScreeningWorkflowRequest(BaseModel):
    """Project-level request for a supplied manifest or generated adsorbate candidates."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    project_root: str | None = Field(default=None, min_length=1, exclude=True)
    manifest: CandidateStructureManifest | None = None
    adsorbate_request: AdsorbateModelingRequest | None = None
    mode: Literal["preview", "execute_local"]
    backend: Literal["ase_emt", "local_mlip"]
    local_mlip: LocalMLIPScreeningSpec | None = None
    metric: Literal["potential_energy"]
    unit: Literal["eV"]
    top_k: int = Field(ge=1, le=128)
    deduplicate_geometry: bool = False
    geometry_match_ltol: float = Field(default=0.2, ge=0, le=0.5)
    geometry_match_stol: float = Field(default=0.3, ge=0, le=1)
    geometry_match_angle_tol_deg: float = Field(default=5, ge=0, le=10)
    tie_break: Literal["score_ascending_candidate_id"]
    failure_policy: Literal["fail_all"]
    receipt_ttl_seconds: int = Field(ge=1, le=3600)

    @model_validator(mode="after")
    def validate_source(self) -> StructureScreeningWorkflowRequest:
        if (self.manifest is None) == (self.adsorbate_request is None):
            raise ValueError("provide exactly one of manifest or adsorbate_request")
        if self.manifest is not None and self.top_k > len(self.manifest.candidates):
            raise ValueError("top_k cannot exceed candidate count")
        if (self.backend == "local_mlip") != (self.local_mlip is not None):
            raise ValueError("local_mlip configuration is required only for backend=local_mlip")
        if self.adsorbate_request is not None:
            if len(self.adsorbate_request.coverage_fractions) != 1:
                raise ValueError("one coverage_fraction is required for structure screening")
            if self.adsorbate_request.max_configurations > 128:
                raise ValueError("adsorbate candidate count limit is 128")
        return self


class CandidateScore(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    candidate_id: str
    structure_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    input_structure_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    atom_identity_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    atom_count: int = Field(ge=1)
    score: float
    rank: int = Field(ge=1)
    optimized_structure: LocalStructureSnapshot | None = None
    forces_ev_per_angstrom: tuple[tuple[float, float, float], ...] | None = None
    force_max_ev_per_angstrom: float | None = Field(default=None, ge=0)
    forces_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    optimizer_id: str | None = None
    optimizer_converged: bool | None = None
    optimizer_steps: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def validate_structure_and_forces(self) -> CandidateScore:
        expected_structure_sha256 = (
            self.optimized_structure.content_sha256
            if self.optimized_structure is not None
            else self.input_structure_sha256
        )
        if self.structure_sha256 != expected_structure_sha256:
            raise ValueError("candidate score structure hash does not match its snapshot")
        if self.optimized_structure is not None and len(self.optimized_structure.species) != self.atom_count:
            raise ValueError("optimized structure atom count does not match the input")
        if self.optimizer_id is None:
            if self.optimized_structure is not None or self.optimizer_converged is not None or self.optimizer_steps is not None:
                raise ValueError("optimization results require an optimizer_id")
        elif self.optimized_structure is None or self.optimizer_converged is None or self.optimizer_steps is None:
            raise ValueError("optimizer_id requires an optimized structure and convergence receipt")
        if self.forces_ev_per_angstrom is None:
            if self.force_max_ev_per_angstrom is not None or self.forces_sha256 is not None:
                raise ValueError("force summaries require per-atom force values")
        else:
            if self.force_max_ev_per_angstrom is None or self.forces_sha256 is None:
                raise ValueError("per-atom forces require maximum-force and hash summaries")
            if len(self.forces_ev_per_angstrom) == 0 or any(
                not all(math.isfinite(component) for component in row)
                for row in self.forces_ev_per_angstrom
            ):
                raise ValueError("per-atom forces must be non-empty and finite")
            if self.forces_sha256 != _digest(self.forces_ev_per_angstrom):
                raise ValueError("per-atom force hash does not match its values")
            maximum = max(
                math.sqrt(sum(component**2 for component in row))
                for row in self.forces_ev_per_angstrom
            )
            if not math.isclose(maximum, self.force_max_ev_per_angstrom, rel_tol=1e-10):
                raise ValueError("maximum force does not match per-atom force values")
            if len(self.forces_ev_per_angstrom) != self.atom_count:
                raise ValueError("per-atom force count does not match the screened structure")
        return self


class CandidateGeometryCluster(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    cluster_id: str = Field(min_length=1)
    geometry_group: str = Field(min_length=1)
    member_candidate_ids: tuple[str, ...] = Field(min_length=1)
    representative_candidate_id: str
    representative_score_ev: float
    representative_structure_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    selection_reason: Literal["lowest_screening_energy_then_candidate_id"] = (
        "lowest_screening_energy_then_candidate_id"
    )

    @model_validator(mode="after")
    def validate_representative(self) -> CandidateGeometryCluster:
        if self.representative_candidate_id not in self.member_candidate_ids:
            raise ValueError("geometry cluster representative must be a member")
        if len(self.member_candidate_ids) != len(set(self.member_candidate_ids)):
            raise ValueError("geometry cluster contains duplicate member ids")
        return self


class CandidateScreeningReceipt(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["chem.compute.candidate-screening-receipt.v1"] = (
        "chem.compute.candidate-screening-receipt.v1"
    )
    manifest_id: str
    manifest_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_kind: str
    source_ref: str
    screening_mode: Literal["execute_local"]
    backend: Literal["ase_emt", "local_mlip"]
    backend_version: str = Field(min_length=1)
    model_id: str | None = None
    model_modal: str | None = None
    weights_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    device: str | None = None
    metric: Literal["potential_energy"]
    unit: Literal["eV"]
    top_k: int = Field(ge=1)
    deduplicate_geometry: bool = False
    geometry_match_ltol: float = Field(default=0.2, ge=0, le=0.5)
    geometry_match_stol: float = Field(default=0.3, ge=0, le=1)
    geometry_match_angle_tol_deg: float = Field(default=5, ge=0, le=10)
    tie_break: Literal["score_ascending_candidate_id"]
    failure_policy: Literal["fail_all"]
    created_at: datetime
    expires_at: datetime
    candidate_scores: tuple[CandidateScore, ...] = Field(min_length=1)
    geometry_clusters: tuple[CandidateGeometryCluster, ...] = ()
    selected_candidate_ids: tuple[str, ...] = Field(min_length=1)
    output_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    qualification_ceiling: Literal["engineering_candidate_ranking"] = (
        "engineering_candidate_ranking"
    )

    @model_validator(mode="after")
    def validate_receipt(self) -> CandidateScreeningReceipt:
        if self.created_at.tzinfo is None or self.expires_at.tzinfo is None:
            raise ValueError("screening receipt timestamps must be timezone-aware")
        if self.expires_at <= self.created_at:
            raise ValueError("screening receipt expiry must follow creation")
        if self.backend == "local_mlip":
            if not all((self.model_id, self.weights_sha256, self.device)):
                raise ValueError("local MLIP receipt requires model, weights and device provenance")
            if any(item.forces_ev_per_angstrom is None for item in self.candidate_scores):
                raise ValueError("local MLIP receipt requires per-atom forces for every candidate")
        elif any((self.model_id, self.model_modal, self.weights_sha256, self.device)):
            raise ValueError("ASE EMT receipt cannot contain MLIP provenance")
        if self.top_k > len(self.candidate_scores):
            raise ValueError("screening receipt top_k exceeds candidate count")
        if len({item.candidate_id for item in self.candidate_scores}) != len(self.candidate_scores):
            raise ValueError("screening receipt contains duplicate candidates")
        if any(not math.isfinite(item.score) for item in self.candidate_scores):
            raise ValueError("screening receipt scores must be finite")
        score_order = tuple(
            item.candidate_id
            for item in sorted(self.candidate_scores, key=lambda item: (item.score, item.candidate_id))
        )
        if tuple(item.rank for item in sorted(self.candidate_scores, key=lambda item: item.rank)) != tuple(
            range(1, len(self.candidate_scores) + 1)
        ):
            raise ValueError("screening receipt ranks are not contiguous")
        rank_order = tuple(
            item.candidate_id
            for item in sorted(self.candidate_scores, key=lambda item: item.rank)
        )
        if rank_order != score_order:
            raise ValueError("screening receipt ranking does not match its score and tie-break")
        score_by_id = {item.candidate_id: item for item in self.candidate_scores}
        if self.deduplicate_geometry:
            cluster_members = [
                candidate_id
                for cluster in self.geometry_clusters
                for candidate_id in cluster.member_candidate_ids
            ]
            if sorted(cluster_members) != sorted(score_by_id):
                raise ValueError("geometry clusters must cover every candidate exactly once")
            cluster_by_representative = {
                cluster.representative_candidate_id: cluster for cluster in self.geometry_clusters
            }
            if len(cluster_by_representative) != len(self.geometry_clusters):
                raise ValueError("geometry clusters contain duplicate representatives")
            expected_order = tuple(
                sorted(
                    cluster_by_representative,
                    key=lambda candidate_id: (score_by_id[candidate_id].score, candidate_id),
                )
            )
            for cluster in self.geometry_clusters:
                representative = score_by_id[cluster.representative_candidate_id]
                if (
                    cluster.representative_score_ev != representative.score
                    or cluster.representative_structure_sha256 != representative.structure_sha256
                ):
                    raise ValueError("geometry cluster representative provenance does not match its score")
        else:
            if self.geometry_clusters:
                raise ValueError("geometry clusters require deduplicate_geometry")
            expected_order = score_order
        if self.selected_candidate_ids != expected_order[: self.top_k]:
            raise ValueError("screening receipt selected candidates do not match top_k")
        if self.output_sha256 != _digest(self.payload()):
            raise ValueError("screening receipt output hash does not match its content")
        return self

    @classmethod
    def issue(
        cls,
        *,
        manifest: CandidateStructureManifest,
        request: StructureScreeningRequest,
        score_values: dict[str, float],
        backend_version: str,
        created_at: datetime,
        score_metadata: Mapping[str, Mapping[str, Any]] | None = None,
        geometry_clusters: tuple[CandidateGeometryCluster, ...] | list[CandidateGeometryCluster] = (),
    ) -> CandidateScreeningReceipt:
        ordered = sorted(score_values.items(), key=lambda item: (item[1], item[0]))
        entries = {item.candidate_id: item for item in manifest.candidates}
        score_metadata = score_metadata or {}
        cluster_rows = tuple(geometry_clusters)
        selected_order = (
            tuple(
                cluster.representative_candidate_id
                for cluster in sorted(
                    cluster_rows,
                    key=lambda cluster: (score_values[cluster.representative_candidate_id], cluster.representative_candidate_id),
                )
            )
            if request.deduplicate_geometry
            else tuple(candidate_id for candidate_id, _score in ordered)
        )
        records = tuple(
            CandidateScore(
                candidate_id=candidate_id,
                structure_sha256=(
                    score_metadata.get(candidate_id, {}).get("optimized_structure")
                    or entries[candidate_id].structure
                ).content_sha256,
                input_structure_sha256=entries[candidate_id].structure_sha256,
                atom_identity_sha256=_digest(
                    [item.model_dump(mode="json") for item in entries[candidate_id].structure.atom_identity]
                ),
                atom_count=len(entries[candidate_id].structure.species),
                score=float(score),
                rank=rank,
                **dict(score_metadata.get(candidate_id) or {}),
            )
            for rank, (candidate_id, score) in enumerate(ordered, start=1)
        )
        payload: dict[str, Any] = {
            "schema_version": "chem.compute.candidate-screening-receipt.v1",
            "manifest_id": manifest.manifest_id,
            "manifest_sha256": manifest.content_sha256,
            "source_kind": manifest.source_kind,
            "source_ref": manifest.source_ref,
            "screening_mode": "execute_local",
            "backend": request.backend,
            "backend_version": backend_version,
            "model_id": request.local_mlip.model_id if request.local_mlip else None,
            "model_modal": request.local_mlip.model_modal if request.local_mlip else None,
            "weights_sha256": request.local_mlip.weights_sha256 if request.local_mlip else None,
            "device": request.local_mlip.device if request.local_mlip else None,
            "metric": request.metric,
            "unit": request.unit,
            "top_k": request.top_k,
            "deduplicate_geometry": request.deduplicate_geometry,
            "geometry_match_ltol": request.geometry_match_ltol,
            "geometry_match_stol": request.geometry_match_stol,
            "geometry_match_angle_tol_deg": request.geometry_match_angle_tol_deg,
            "tie_break": request.tie_break,
            "failure_policy": request.failure_policy,
            "created_at": _timestamp(created_at),
            "expires_at": _timestamp(created_at + timedelta(seconds=request.receipt_ttl_seconds)),
            "candidate_scores": [item.model_dump(mode="json") for item in records],
            "geometry_clusters": [item.model_dump(mode="json") for item in cluster_rows],
            "selected_candidate_ids": list(selected_order[: request.top_k]),
            "qualification_ceiling": "engineering_candidate_ranking",
        }
        normalized = cls.model_construct(
            **{
                **payload,
                "created_at": created_at,
                "expires_at": created_at + timedelta(seconds=request.receipt_ttl_seconds),
                "candidate_scores": records,
                "geometry_clusters": cluster_rows,
                "selected_candidate_ids": selected_order[: request.top_k],
            },
            output_sha256="",
        ).model_dump(mode="json", exclude={"output_sha256"})
        return cls(**payload, output_sha256=_digest(normalized))

    def payload(self) -> dict[str, Any]:
        return self.model_dump(mode="json", exclude={"output_sha256"})


class ScreeningOutputRef(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    ref: OutputRef


class CandidatePrepareRow(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    poscar_row: int = Field(ge=1)
    element: str
    fractional_coordinates: tuple[float, float, float]
    source_index: int = Field(ge=0)
    parent_source_index: int | None = Field(default=None, ge=0)
    role: str
    constraint_identity: str
    selective_dynamics: tuple[bool, bool, bool]


class CandidatePreparePreview(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    candidate_id: str
    candidate_rank: int = Field(ge=1)
    engineering_score: float
    score_unit: Literal["eV"]
    structure_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    structure: LocalStructureSnapshot
    element_order: tuple[str, ...] = Field(min_length=1)
    atom_rows: tuple[CandidatePrepareRow, ...] = Field(min_length=1)
    poscar_preview: str = Field(min_length=1)
    source_mode: Literal["preview"] = "preview"
    would_write: Literal[False] = False
    potcar_materialized: Literal[False] = False
    remote_upload_performed: Literal[False] = False
    scheduler_submit_performed: Literal[False] = False

    @model_validator(mode="after")
    def validate_structure_binding(self) -> CandidatePreparePreview:
        if self.structure.content_sha256 != self.structure_sha256:
            raise ValueError("candidate prepare preview structure hash mismatch")
        return self


class VaspCandidatePreparePreview(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["chem.compute.vasp.candidate-prepare-preview.v1"] = (
        "chem.compute.vasp.candidate-prepare-preview.v1"
    )
    manifest_id: str
    manifest_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_manifest: CandidateStructureManifest
    screening_receipt: CandidateScreeningReceipt
    screening_receipt_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    screening_output_ref: OutputRef
    top_k: int = Field(ge=1)
    selected_candidates: tuple[CandidatePreparePreview, ...] = Field(min_length=1)
    input_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    output_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_mode: Literal["preview"] = "preview"
    qualification_ceiling: Literal["engineering_candidate_ranking"] = (
        "engineering_candidate_ranking"
    )
    scientific_qualification_passed: Literal[False] = False
    vasp_calculation_performed: Literal[False] = False

    @model_validator(mode="after")
    def validate_hashes(self) -> VaspCandidatePreparePreview:
        if (
            self.source_manifest.manifest_id != self.manifest_id
            or self.source_manifest.content_sha256 != self.manifest_sha256
            or self.screening_receipt.manifest_id != self.manifest_id
            or self.screening_receipt.manifest_sha256 != self.manifest_sha256
            or self.screening_receipt.output_sha256 != self.screening_receipt_sha256
            or self.screening_output_ref != screening_output_ref(self.screening_receipt)
            or tuple(item.candidate_id for item in self.selected_candidates)
            != self.screening_receipt.selected_candidate_ids
        ):
            raise ValueError("prepare preview sources do not match its candidate handoff")
        if self.input_sha256 != _digest(
            {"manifest_sha256": self.manifest_sha256, "screening_receipt_sha256": self.screening_receipt_sha256}
        ):
            raise ValueError("prepare preview input hash does not match its screening handoff")
        if self.output_sha256 != _digest(self.payload()):
            raise ValueError("prepare preview output hash does not match its content")
        return self

    @classmethod
    def issue(
        cls,
        *,
        manifest: CandidateStructureManifest,
        receipt: CandidateScreeningReceipt,
        output_ref: OutputRef,
        selected_candidates: tuple[CandidatePreparePreview, ...],
    ) -> VaspCandidatePreparePreview:
        input_hash = _digest(
            {"manifest_sha256": manifest.content_sha256, "screening_receipt_sha256": receipt.output_sha256}
        )
        payload: dict[str, Any] = {
            "schema_version": "chem.compute.vasp.candidate-prepare-preview.v1",
            "manifest_id": manifest.manifest_id,
            "manifest_sha256": manifest.content_sha256,
            "source_manifest": manifest.model_dump(mode="json"),
            "screening_receipt": receipt.model_dump(mode="json"),
            "screening_receipt_sha256": receipt.output_sha256,
            "screening_output_ref": output_ref.model_dump(mode="json"),
            "top_k": receipt.top_k,
            "selected_candidates": [item.model_dump(mode="json") for item in selected_candidates],
            "input_sha256": input_hash,
            "source_mode": "preview",
            "qualification_ceiling": "engineering_candidate_ranking",
            "scientific_qualification_passed": False,
            "vasp_calculation_performed": False,
        }
        return cls(**payload, output_sha256=_digest(payload))

    def payload(self) -> dict[str, Any]:
        return self.model_dump(mode="json", exclude={"output_sha256"})


def prescreen_candidate_manifest(
    request: StructureScreeningRequest,
    *,
    now: datetime | None = None,
    calculator_factory: Callable[[], Any] | None = None,
    backend_version: str | None = None,
) -> CandidateScreeningReceipt:
    """Run a bounded local engineering backend on manifest snapshots."""

    if request.mode != "execute_local":
        raise ValueError("local prescreen requires mode=execute_local")
    from chem_compute_vasp.modeling.adapters import snapshot_to_ase

    scores: dict[str, float] = {}
    score_metadata: dict[str, dict[str, Any]] = {}
    for entry in request.manifest.candidates:
        try:
            atoms = snapshot_to_ase(entry.structure)
            if request.backend == "ase_emt":
                from ase.calculators.emt import EMT

                atoms.calc = cast(Any, EMT)()
            elif calculator_factory is None:
                raise ValueError("local_mlip_calculator_factory_required")
            else:
                atoms.calc = calculator_factory()
            optimizer_metadata: dict[str, Any] = {}
            if request.local_mlip and request.local_mlip.optimizer_id != "none":
                from ase.optimize import BFGS, FIRE

                optimizer_type = {"BFGS": BFGS, "FIRE": FIRE}[request.local_mlip.optimizer_id]
                optimizer = optimizer_type(atoms, logfile=None)
                converged = bool(
                    optimizer.run(
                        fmax=request.local_mlip.fmax_ev_per_angstrom,
                        steps=request.local_mlip.max_steps,
                    )
                )
                from chem_compute_vasp.modeling.adapters import snapshot_from_ase

                optimized_structure = snapshot_from_ase(
                    atoms,
                    structure_id=f"{entry.structure.structure_id}.local-mlip",
                    constraints=entry.structure.constraints,
                    atom_identity=entry.structure.atom_identity,
                )
                optimizer_metadata = {
                    "optimized_structure": optimized_structure,
                    "optimizer_id": request.local_mlip.optimizer_id,
                    "optimizer_converged": converged,
                    "optimizer_steps": int(getattr(optimizer, "nsteps", 0)),
                }
            score = float(atoms.get_potential_energy())
            forces = (
                atoms.get_forces(apply_constraint=False)
                if request.backend == "local_mlip"
                else None
            )
        except Exception as exc:
            if request.failure_policy == "fail_all":
                raise ValueError(
                    f"prescreen backend failed for candidate {entry.candidate_id}"
                ) from exc
            raise ValueError("prescreen failure policy is not registered") from exc
        if not math.isfinite(score):
            raise ValueError(f"prescreen returned a non-finite score for {entry.candidate_id}")
        scores[entry.candidate_id] = score
        if forces is not None:
            force_rows = tuple(
                tuple(float(component) for component in row)
                for row in forces.tolist()
            )
            if not all(math.isfinite(component) for row in force_rows for component in row):
                raise ValueError(f"prescreen returned non-finite forces for {entry.candidate_id}")
            score_metadata[entry.candidate_id] = {
                **optimizer_metadata,
                "forces_ev_per_angstrom": force_rows,
                "force_max_ev_per_angstrom": max(
                    (math.sqrt(sum(component**2 for component in row)) for row in force_rows),
                    default=0.0,
                ),
                "forces_sha256": _digest(force_rows),
            }
        elif optimizer_metadata:
            score_metadata[entry.candidate_id] = optimizer_metadata
    return build_candidate_screening_receipt(
        request,
        score_values=scores,
        score_metadata=score_metadata,
        backend_version=backend_version or dependency_version("ase"),
        now=now or datetime.now(UTC),
    )


def build_candidate_screening_receipt(
    request: StructureScreeningRequest,
    *,
    score_values: dict[str, float],
    score_metadata: Mapping[str, Mapping[str, Any]],
    backend_version: str,
    now: datetime,
) -> CandidateScreeningReceipt:
    """Bind externally executed local-MC inference scores to this manifest."""
    geometry_clusters = (
        _cluster_scored_geometries(
            request.manifest,
            score_values,
            score_metadata,
            ltol=request.geometry_match_ltol,
            stol=request.geometry_match_stol,
            angle_tol=request.geometry_match_angle_tol_deg,
        )
        if request.deduplicate_geometry
        else ()
    )
    return CandidateScreeningReceipt.issue(
        manifest=request.manifest,
        request=request,
        score_values=score_values,
        backend_version=backend_version,
        created_at=now,
        score_metadata=score_metadata,
        geometry_clusters=geometry_clusters,
    )


def _cluster_scored_geometries(
    manifest: CandidateStructureManifest,
    scores: Mapping[str, float],
    score_metadata: Mapping[str, Mapping[str, Any]],
    *,
    ltol: float,
    stol: float,
    angle_tol: float,
) -> tuple[CandidateGeometryCluster, ...]:
    """Cluster equivalent screened/relaxed geometries and choose the best-scored member."""
    from pymatgen.analysis.structure_matcher import StructureMatcher

    matcher = StructureMatcher(
        ltol=ltol,
        stol=stol,
        angle_tol=angle_tol,
        primitive_cell=False,
        scale=False,
        attempt_supercell=False,
        allow_subset=False,
    )
    entries = {entry.candidate_id: entry for entry in manifest.candidates}
    clusters: list[dict[str, Any]] = []
    ordered_ids = sorted(scores, key=lambda candidate_id: (scores[candidate_id], candidate_id))
    for candidate_id in ordered_ids:
        entry = entries[candidate_id]
        snapshot = score_metadata.get(candidate_id, {}).get("optimized_structure") or entry.structure
        fixed_indices = {
            atom_index for group in snapshot.constraints for atom_index in group
        }
        composition = tuple(sorted(snapshot.species))
        fixed_composition = tuple(sorted(snapshot.species[index] for index in fixed_indices))
        geometry_group = entry.geometry_group or manifest.source_ref
        compatibility = (
            geometry_group,
            composition,
            snapshot.pbc,
            fixed_composition,
        )
        structure = snapshot_to_pymatgen(snapshot)
        match_cluster: dict[str, Any] | None = None
        for cluster in clusters:
            if cluster["compatibility"] != compatibility:
                continue
            mapping = cast(Any, matcher.get_mapping)(cluster["reference_structure"], structure)
            if mapping is None:
                continue
            representative_fixed = cluster["fixed_indices"]
            if any(
                (index in representative_fixed) != (int(mapping[index]) in fixed_indices)
                for index in range(len(mapping))
            ):
                continue
            match_cluster = cluster
            break
        if match_cluster is None:
            clusters.append(
                {
                    "compatibility": compatibility,
                    "geometry_group": geometry_group,
                    "representative_candidate_id": candidate_id,
                    "representative_structure": snapshot,
                    "reference_structure": structure,
                    "fixed_indices": fixed_indices,
                    "member_candidate_ids": [candidate_id],
                }
            )
        else:
            match_cluster["member_candidate_ids"].append(candidate_id)

    result: list[CandidateGeometryCluster] = []
    for cluster in clusters:
        representative_id = cluster["representative_candidate_id"]
        representative_snapshot = cluster["representative_structure"]
        cluster_hash = _digest(
            {
                "geometry_group": cluster["geometry_group"],
                "representative_candidate_id": representative_id,
                "member_candidate_ids": sorted(cluster["member_candidate_ids"]),
            }
        )
        result.append(
            CandidateGeometryCluster(
                cluster_id=f"geometry-{cluster_hash[:20]}",
                geometry_group=cluster["geometry_group"],
                member_candidate_ids=tuple(sorted(cluster["member_candidate_ids"])),
                representative_candidate_id=representative_id,
                representative_score_ev=scores[representative_id],
                representative_structure_sha256=representative_snapshot.content_sha256,
            )
        )
    return tuple(result)


def screening_output_ref(receipt: CandidateScreeningReceipt) -> OutputRef:
    checked = CandidateScreeningReceipt.model_validate_json(receipt.model_dump_json())
    return OutputRef(
        workflow_id=f"screen.{checked.manifest_id}",
        recipe_id="vasp.structure-screening.v1",
        stage_id="prescreen",
        attempt_id=f"attempt.{checked.output_sha256[:20]}",
        ref_id=f"screening:{checked.manifest_id}",
        sha256=checked.output_sha256,
        media_type="application/vnd.chem-compute.screening-receipt+json",
    )


def issue_adsorbate_candidate_manifest(
    output: Mapping[str, Any],
    request: AdsorbateModelingRequest,
    *,
    manifest_id: str,
    source_ref: str,
) -> CandidateStructureManifest:
    """Validate the bounded MCP candidate output and bind its snapshots into a manifest."""

    if output.get("status") != "ok" or output.get("operation") != "adsorbate_coverage_enumeration":
        raise ValueError("adsorbate candidate generator returned an unknown result")
    raw_candidates = output.get("candidates")
    count = output.get("candidate_count")
    if (
        not isinstance(raw_candidates, list)
        or not isinstance(count, int)
        or isinstance(count, bool)
        or count != len(raw_candidates)
        or not 1 <= count <= 128
    ):
        raise ValueError("adsorbate candidate count is invalid")

    checked: list[LocalModelCandidate] = []
    for raw_candidate in raw_candidates:
        candidate = LocalModelCandidate.model_validate(raw_candidate)
        if (
            candidate.operation != "adsorbate_coverage_enumeration"
            or candidate.source_structure_ref != request.slab.structure_id
            or candidate.decision_context != request.decision_context
        ):
            raise ValueError("adsorbate candidate source or decision context does not match request")
        snapshot = LocalStructureSnapshot.model_validate_json(candidate.structure.model_dump_json())
        structure_digest = _digest(snapshot.payload())
        if snapshot.content_sha256 != structure_digest or candidate.output_sha256 != structure_digest:
            raise ValueError("adsorbate candidate structure hash does not match its snapshot")
        checked.append(candidate.model_copy(update={"structure": snapshot}))

    if len({item.candidate_id for item in checked}) != len(checked):
        raise ValueError("adsorbate candidate ids are duplicated")
    if output.get("input_sha256") != _digest([item.input_sha256 for item in checked]):
        raise ValueError("adsorbate candidate input aggregate hash does not match")
    if output.get("output_sha256") != _digest([item.output_sha256 for item in checked]):
        raise ValueError("adsorbate candidate output aggregate hash does not match")
    if not request.slab.structure_id.strip() or request.slab.structure_id.strip() != request.slab.structure_id:
        raise ValueError("adsorbate candidate source reference is not canonical")

    entries = tuple(
        CandidateManifestEntry(
            candidate_id=item.candidate_id,
            source_ref=f"{source_ref}/candidate:{item.candidate_id}",
            geometry_group=f"substrate:{request.slab.content_sha256}",
            structure_sha256=item.structure.content_sha256,
            structure=item.structure,
        )
        for item in checked
    )
    return CandidateStructureManifest.issue(
        manifest_id=manifest_id,
        source_kind="campaign_candidate_manifest",
        source_ref=source_ref,
        candidates=entries,
    )


def build_vasp_candidate_prepare_preview(
    *,
    manifest: CandidateStructureManifest,
    receipt: CandidateScreeningReceipt,
    output_ref: OutputRef,
    now: datetime | None = None,
) -> VaspCandidatePreparePreview:
    """Consume a fresh prescreen output ref and render selected POSCAR rows in memory."""

    checked_manifest = CandidateStructureManifest.model_validate_json(manifest.model_dump_json())
    checked_receipt = CandidateScreeningReceipt.model_validate_json(receipt.model_dump_json())
    actual_ref = screening_output_ref(checked_receipt)
    if output_ref != actual_ref:
        raise ValueError("screening OutputRef does not match the supplied receipt hash")
    if checked_receipt.manifest_id != checked_manifest.manifest_id or (
        checked_receipt.manifest_sha256 != checked_manifest.content_sha256
    ):
        raise ValueError("screening receipt is bound to a different candidate manifest")
    if (now or datetime.now(UTC)) >= checked_receipt.expires_at:
        raise ValueError("screening receipt has expired")

    entries = {item.candidate_id: item for item in checked_manifest.candidates}
    scores = {item.candidate_id: item for item in checked_receipt.candidate_scores}
    previews: list[CandidatePreparePreview] = []
    for candidate_id in checked_receipt.selected_candidate_ids:
        entry = entries.get(candidate_id)
        score = scores.get(candidate_id)
        if entry is None or score is None:
            raise ValueError("screening receipt candidate identity does not match manifest")
        input_snapshot = entry.structure
        snapshot = score.optimized_structure or input_snapshot
        if snapshot.pbc != (True, True, True):
            raise ValueError("VASP reevaluation preview requires a fully periodic structure")
        if score.input_structure_sha256 != input_snapshot.content_sha256:
            raise ValueError("screening receipt input structure hash does not match manifest snapshot")
        if score.structure_sha256 != snapshot.content_sha256:
            raise ValueError("screening receipt structure hash does not match manifest snapshot")
        identity_sha256 = _digest(
            [item.model_dump(mode="json") for item in snapshot.atom_identity]
        )
        if score.atom_identity_sha256 != identity_sha256:
            raise ValueError("screening receipt atom identity does not match manifest snapshot")
        inputs = snapshot_to_vasp_structure_inputs(snapshot)
        previews.append(_candidate_prepare_preview(entry, score, inputs, snapshot=snapshot))
    return VaspCandidatePreparePreview.issue(
        manifest=checked_manifest,
        receipt=checked_receipt,
        output_ref=actual_ref,
        selected_candidates=tuple(previews),
    )


def _candidate_prepare_preview(
    entry: CandidateManifestEntry,
    score: CandidateScore,
    inputs: VaspStructureInputs,
    *,
    snapshot: LocalStructureSnapshot | None = None,
) -> CandidatePreparePreview:
    snapshot = snapshot or entry.structure
    row_bindings: list[CandidatePrepareRow] = []
    fixed = {index for group in snapshot.constraints for index in group}
    for row_index, (symbol, coordinates, identity, source_index, flags) in enumerate(
        zip(
            inputs.coordinate_set.atom_labels,
            inputs.coordinate_set.coordinates,
            inputs.atom_identity_by_row,
            inputs.source_index_by_row,
            inputs.selective_dynamics_flags,
            strict=True,
        ),
        start=1,
    ):
        source_row = next(
            index
            for index, item in enumerate(snapshot.atom_identity)
            if item.source_index == source_index
        )
        expected_identity = snapshot.atom_identity[source_row]
        expected_flags = (False, False, False) if source_row in fixed else (True, True, True)
        if identity != expected_identity or symbol != snapshot.species[source_row]:
            raise ValueError("VASP element grouping changed atom identity mapping")
        if not _fractional_coordinates_match(
            coordinates, snapshot.fractional_coordinates[source_row]
        ):
            raise ValueError("VASP element grouping changed coordinate identity mapping")
        if flags != expected_flags or identity.constraint_identity != _constraint_identity(
            source_row, snapshot.constraints
        ):
            raise ValueError("VASP Selective Dynamics flags do not match atom constraints")
        row_bindings.append(
            CandidatePrepareRow(
                poscar_row=row_index,
                element=symbol,
                fractional_coordinates=coordinates,
                source_index=source_index,
                parent_source_index=identity.parent_source_index,
                role=identity.role,
                constraint_identity=identity.constraint_identity,
                selective_dynamics=flags,
            )
        )
    if len({row.source_index for row in row_bindings}) != len(snapshot.species):
        raise ValueError("VASP prepare preview atom mapping is incomplete")
    element_order = tuple(dict.fromkeys(inputs.coordinate_set.atom_labels))
    counts = [inputs.coordinate_set.atom_labels.count(element) for element in element_order]
    lines = [
        f"Chem Compute structure screening preview: {entry.candidate_id}",
        "1.0",
        *[" ".join(_number(value) for value in row) for row in inputs.lattice_vectors_angstrom],
        " ".join(element_order),
        " ".join(str(count) for count in counts),
        "Selective dynamics",
        "Direct",
    ]
    for row in row_bindings:
        flag_text = " ".join("T" if enabled else "F" for enabled in row.selective_dynamics)
        lines.append(f"{' '.join(_number(value) for value in row.fractional_coordinates)} {flag_text}")
    return CandidatePreparePreview(
        candidate_id=entry.candidate_id,
        candidate_rank=score.rank,
        engineering_score=score.score,
        score_unit="eV",
        structure_sha256=score.structure_sha256,
        structure=snapshot,
        element_order=element_order,
        atom_rows=tuple(row_bindings),
        poscar_preview="\n".join(lines),
    )


def _candidate_signature(snapshot: LocalStructureSnapshot) -> tuple[Any, ...]:
    by_source = tuple(
        sorted(
            (
                item.source_index,
                -1 if item.parent_source_index is None else item.parent_source_index,
                item.element,
                item.role,
                item.constraint_identity,
            )
            for item in snapshot.atom_identity
        )
    )
    return (
        tuple(sorted(snapshot.species)),
        snapshot.pbc,
        tuple(tuple(round(value, 8) for value in row) for row in snapshot.lattice_angstrom),
        by_source,
    )


def _constraint_identity(index: int, constraints: tuple[tuple[int, ...], ...]) -> str:
    groups = tuple(str(group_index) for group_index, group in enumerate(constraints) if index in group)
    return "free" if not groups else "fixed:" + ",".join(groups)


def _number(value: float) -> str:
    return f"{float(value):.10f}".rstrip("0").rstrip(".") or "0"


def _fractional_coordinates_match(
    actual: tuple[float, float, float], expected: tuple[float, float, float]
) -> bool:
    return all(
        abs((float(left) - float(right)) - round(float(left) - float(right))) <= 1e-10
        for left, right in zip(actual, expected, strict=True)
    )


def _digest(payload: Any) -> str:
    encoded = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
        default=lambda value: value.isoformat() if isinstance(value, datetime) else str(value),
    ).encode()
    return hashlib.sha256(encoded).hexdigest()


def _timestamp(value: datetime) -> str:
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")
