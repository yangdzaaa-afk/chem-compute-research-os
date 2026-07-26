from __future__ import annotations

import json
import shutil
import tempfile
from collections.abc import Callable
from hashlib import sha256
from pathlib import Path
from typing import Protocol, runtime_checkable

from chem_compute_core.contracts import EngineFamily

from chem_compute_core import (
    ArtifactDigestBinding,
    DomainRef,
    ResolvedEvidenceEnvelope,
    ResolvedStructureReviewRequest,
    StructureReviewAuthorityResolutionReceipt,
    StructureReviewRequest,
    StructureSemantic,
    canonical_model_sha256,
    canonical_structure_semantic_sha256,
)

from .render_ovito import render_ovito_raw_vasp
from .render_pyvista import render_pyvista_raw_vasp
from .structure_review_profiles import (
    OVITO_RENDER_PROFILE,
    PYVISTA_RENDER_PROFILE,
    RawVaspRenderRequest,
)
from .structure_review_rules import (
    StructureSemanticRecord,
    compare_three_parser_semantics,
    load_backend_semantic,
    parse_pymatgen_vasp_semantic,
)
from .structure_review_service import VaspStructureReviewBackendResult


class VaspDualRenderBackendError(RuntimeError):
    """Fail-closed production adapter boundary for dual-render review."""


@runtime_checkable
class StructureReviewArtifactWriter(Protocol):
    def write_artifact(
        self,
        *,
        content: bytes,
        object_type: str,
        media_type: str,
        retention_class: str,
        producer_ref: str,
        logical_ref: DomainRef | None = None,
    ) -> DomainRef: ...


class ProductionVaspStructureReviewRequestResolver:
    def __init__(
        self,
        *,
        artifact_writer: StructureReviewArtifactWriter,
        runtime_fingerprint_sha256: str,
        max_input_bytes: int = 10_000_000,
    ) -> None:
        _require_sha256(runtime_fingerprint_sha256, "runtime fingerprint")
        if max_input_bytes < 1:
            raise ValueError("maximum structure input size must be positive")
        self._artifact_writer = artifact_writer
        self._runtime_fingerprint_sha256 = runtime_fingerprint_sha256
        self._max_input_bytes = max_input_bytes

    def resolve(
        self,
        request: StructureReviewRequest,
        authority_resolution_evidence: ResolvedEvidenceEnvelope[
            StructureReviewAuthorityResolutionReceipt
        ],
    ) -> ResolvedStructureReviewRequest:
        checked_request = StructureReviewRequest.model_validate(request.model_dump(mode="python"))
        if checked_request.engine_family != EngineFamily.VASP:
            raise ValueError("production VASP review resolver requires engine_family=vasp")
        authority = ResolvedEvidenceEnvelope[
            StructureReviewAuthorityResolutionReceipt
        ].model_validate(authority_resolution_evidence.model_dump(mode="python"))
        if authority.content.request != checked_request:
            raise ValueError("structure-review authority request mismatch")
        if authority.content.blockers:
            raise ValueError("blocked structure-review authority cannot resolve a request")
        if checked_request.review_subject_locator is None:
            raise ValueError("production VASP review currently requires a local subject locator")
        subject_path = _controlled_vasp_structure_path(checked_request.review_subject_locator)
        supplied_raw_paths = tuple(
            _controlled_vasp_structure_path(value) for value in checked_request.raw_source_locators
        )
        if supplied_raw_paths and supplied_raw_paths != (subject_path,):
            raise ValueError(
                "production VASP review requires one raw source identical to the subject"
            )
        raw_bytes = subject_path.read_bytes()
        if not raw_bytes:
            raise ValueError("VASP structure input is empty")
        if len(raw_bytes) > self._max_input_bytes:
            raise ValueError("VASP structure input exceeds the configured byte limit")
        raw_sha256 = sha256(raw_bytes).hexdigest()
        authority_hashes = dict(authority.content.resolved_requirements.expected_hashes)
        expected_subject_sha256 = authority_hashes.get("review_subject")
        if expected_subject_sha256 is not None and expected_subject_sha256 != raw_sha256:
            raise ValueError("structure-review authority subject hash mismatch")
        candidate_bytes: bytes | None = None
        input_candidate_sha256: str | None = None
        if checked_request.input_candidate_locator is not None:
            candidate_path = _controlled_vasp_structure_path(
                checked_request.input_candidate_locator
            )
            candidate_bytes = candidate_path.read_bytes()
            if not candidate_bytes:
                raise ValueError("VASP input candidate is empty")
            if len(candidate_bytes) > self._max_input_bytes:
                raise ValueError("VASP input candidate exceeds the configured byte limit")
            input_candidate_sha256 = sha256(candidate_bytes).hexdigest()
            expected_candidate_sha256 = authority_hashes.get("input_candidate")
            if (
                expected_candidate_sha256 is not None
                and expected_candidate_sha256 != input_candidate_sha256
            ):
                raise ValueError("structure-review authority candidate hash mismatch")
        semantic_record = parse_pymatgen_vasp_semantic(
            subject_path,
            expected_sha256=raw_sha256,
        )
        semantic = _core_semantic(semantic_record)
        subject_ref = self._artifact_writer.write_artifact(
            content=raw_bytes,
            object_type="structure_review_input",
            media_type="text/x-vasp-poscar",
            retention_class="one_year",
            producer_ref=checked_request.request_id,
            logical_ref=checked_request.review_subject_ref,
        )
        raw_binding = ArtifactDigestBinding(
            role="review_subject",
            logical_path=str(subject_path),
            media_type="text/x-vasp-poscar",
            byte_size=len(raw_bytes),
            sha256=raw_sha256,
        )
        input_candidate_ref: DomainRef | None = checked_request.input_candidate_ref
        if candidate_bytes is not None:
            if (
                checked_request.input_candidate_ref == subject_ref
                and input_candidate_sha256 == raw_sha256
            ):
                input_candidate_ref = subject_ref
            else:
                input_candidate_ref = self._artifact_writer.write_artifact(
                    content=candidate_bytes,
                    object_type="structure_review_input_candidate",
                    media_type="text/x-vasp-poscar",
                    retention_class="one_year",
                    producer_ref=checked_request.request_id,
                    logical_ref=checked_request.input_candidate_ref,
                )
        elif input_candidate_ref is not None:
            raise ValueError("input candidate refs require a trusted local candidate locator")
        subject_manifest_sha256 = _canonical_sha256(
            {
                "review_subject_ref": subject_ref.model_dump(mode="json"),
                "raw_source_bindings": [raw_binding.model_dump(mode="json")],
                "semantic_sha256": canonical_structure_semantic_sha256(semantic),
            }
        )
        return ResolvedStructureReviewRequest(
            request_id=checked_request.request_id,
            request_sha256=canonical_model_sha256(checked_request),
            invocation_kind=checked_request.invocation_kind,
            engine_family=checked_request.engine_family,
            review_subject_ref=subject_ref,
            review_subject_sha256=raw_sha256,
            input_candidate_ref=input_candidate_ref,
            input_candidate_sha256=input_candidate_sha256,
            raw_source_bindings=(raw_binding,),
            subject_manifest_sha256=subject_manifest_sha256,
            semantic=semantic,
            canonical_semantic_sha256=canonical_structure_semantic_sha256(semantic),
            authority_snapshot_evidence=authority.content.authority_snapshot_evidence,
            authority_resolution_evidence=authority,
            runtime_fingerprint_sha256=self._runtime_fingerprint_sha256,
        )


class VaspDualRenderBackend:
    def __init__(
        self,
        *,
        artifact_writer: StructureReviewArtifactWriter,
        output_root: Path,
        main_python_executable: Path,
        ovito_python_executable: Path,
        render_python_executable: Path,
        ovito_renderer: Callable[..., object] = render_ovito_raw_vasp,
        pyvista_renderer: Callable[..., object] = render_pyvista_raw_vasp,
        consensus_validator: Callable[..., str] | None = None,
        timeout_seconds: int = 240,
    ) -> None:
        if timeout_seconds < 1:
            raise ValueError("render timeout must be positive")
        self._artifact_writer = artifact_writer
        self._output_root = output_root.resolve(strict=False)
        self._main_python_executable = main_python_executable
        self._ovito_python_executable = ovito_python_executable
        self._render_python_executable = render_python_executable
        self._ovito_renderer = ovito_renderer
        self._pyvista_renderer = pyvista_renderer
        self._consensus_validator = consensus_validator or _validate_semantic_consensus
        self._timeout_seconds = timeout_seconds

    def run(self, request: ResolvedStructureReviewRequest) -> VaspStructureReviewBackendResult:
        checked = ResolvedStructureReviewRequest.model_validate(request.model_dump(mode="python"))
        bindings = [
            binding for binding in checked.raw_source_bindings if binding.role == "review_subject"
        ]
        if len(bindings) != 1:
            raise VaspDualRenderBackendError("exactly one review-subject raw binding is required")
        binding = bindings[0]
        raw_path = _controlled_vasp_structure_path(binding.logical_path)
        actual_sha256 = sha256(raw_path.read_bytes()).hexdigest()
        if actual_sha256 != binding.sha256 or actual_sha256 != checked.review_subject_sha256:
            raise VaspDualRenderBackendError("raw structure input hash drift")
        requirements = checked.resolved_requirements
        review_profile = requirements.review_profile or requirements.task_family
        if review_profile == "neb":
            raise VaspDualRenderBackendError("multi_structure_review_required")
        try:
            ovito_profile = OVITO_RENDER_PROFILE.for_system_kind(review_profile)
            pyvista_profile = PYVISTA_RENDER_PROFILE.for_system_kind(review_profile)
        except ValueError as exc:
            raise VaspDualRenderBackendError("unsupported VASP review task family") from exc
        self._output_root.mkdir(parents=True, exist_ok=True)
        run_root = Path(
            tempfile.mkdtemp(prefix="structure-review-", dir=str(self._output_root))
        ).resolve()
        ovito_output = run_root / "ovito"
        pyvista_output = run_root / "pyvista"
        ovito_request = RawVaspRenderRequest.create(
            raw_source=raw_path,
            output_directory=ovito_output,
            profile=ovito_profile,
        )
        pyvista_request = RawVaspRenderRequest.create(
            raw_source=raw_path,
            output_directory=pyvista_output,
            profile=pyvista_profile,
        )
        try:
            ovito_receipt = self._ovito_renderer(
                ovito_request,
                python_executable=self._ovito_python_executable,
                timeout_seconds=self._timeout_seconds,
            )
            pyvista_receipt = self._pyvista_renderer(
                pyvista_request,
                main_python_executable=self._main_python_executable,
                render_python_executable=self._render_python_executable,
                timeout_seconds=self._timeout_seconds,
            )
            receipts = (
                _checked_render_receipt(ovito_receipt),
                _checked_render_receipt(pyvista_receipt),
            )
            consensus_sha256 = self._consensus_validator(
                raw_path,
                actual_sha256,
                ovito_output,
                pyvista_output,
            )
            if consensus_sha256 != checked.canonical_semantic_sha256:
                raise VaspDualRenderBackendError("semantic consensus mismatch")
            if any(receipt.semantic_sha256 != consensus_sha256 for receipt in receipts):
                raise VaspDualRenderBackendError("render receipt semantic hash mismatch")
            artifact_refs = self._persist_images(
                checked.request_id,
                receipts,
                (ovito_output, pyvista_output),
            )
        except VaspDualRenderBackendError:
            raise
        except Exception as exc:
            raise VaspDualRenderBackendError("dual-render production backend failed") from exc
        shutil.rmtree(run_root)
        return VaspStructureReviewBackendResult(
            render_receipts=receipts,
            artifact_refs=artifact_refs,
        )

    def _persist_images(
        self,
        request_id: str,
        receipts: tuple,
        output_directories: tuple[Path, Path],
    ) -> tuple[DomainRef, ...]:
        artifact_refs: list[DomainRef] = []
        for receipt, output_directory in zip(receipts, output_directories, strict=True):
            for view in receipt.produced_views:
                panel = output_directory / f"{view.view_id}.png"
                content = panel.read_bytes()
                if sha256(content).hexdigest() != view.artifact_sha256:
                    raise VaspDualRenderBackendError("rendered panel hash drift before persistence")
                stored_ref = self._artifact_writer.write_artifact(
                    content=content,
                    object_type="rendered_structure_image",
                    media_type="image/png",
                    retention_class="one_year",
                    producer_ref=request_id,
                    logical_ref=view.artifact_ref,
                )
                if stored_ref != view.artifact_ref:
                    raise VaspDualRenderBackendError("rendered panel artifact ref drift")
                artifact_refs.append(stored_ref)
            contact_sheet = output_directory / "contact-sheet.png"
            contact_bytes = contact_sheet.read_bytes()
            contact_sha256 = sha256(contact_bytes).hexdigest()
            contact_ref = DomainRef(
                ref_id=f"rendered-contact-sheet.{receipt.backend_id}.{contact_sha256}",
                ref_type="rendered_contact_sheet",
            )
            stored_contact_ref = self._artifact_writer.write_artifact(
                content=contact_bytes,
                object_type="rendered_structure_image",
                media_type="image/png",
                retention_class="one_year",
                producer_ref=request_id,
                logical_ref=contact_ref,
            )
            if stored_contact_ref != contact_ref:
                raise VaspDualRenderBackendError("contact-sheet artifact ref drift")
            artifact_refs.append(stored_contact_ref)
        return tuple(artifact_refs)


def _validate_semantic_consensus(
    raw_path: Path,
    raw_sha256: str,
    ovito_output: Path,
    pyvista_output: Path,
) -> str:
    ovito_semantic = load_backend_semantic(ovito_output)
    pyvista_semantic = load_backend_semantic(pyvista_output)
    pymatgen_semantic = parse_pymatgen_vasp_semantic(
        raw_path,
        expected_sha256=raw_sha256,
    )
    comparison = compare_three_parser_semantics(
        ovito_semantic,
        pyvista_semantic,
        pymatgen_semantic,
    )
    return comparison.canonical_semantic_sha256


def _core_semantic(record: StructureSemanticRecord) -> StructureSemantic:
    constraints: list[tuple[str, tuple[int, ...]]] = []
    selective = record.selective_dynamics_fixed
    if selective is not None:
        for axis, axis_name in enumerate(("x", "y", "z")):
            indices = tuple(index for index, fixed in enumerate(selective) if fixed[axis])
            if indices:
                constraints.append((f"selective_fixed_{axis_name}", indices))
    return StructureSemantic(
        periodic=any(record.pbc),
        pbc=record.pbc,
        lattice=record.lattice_angstrom,
        atom_order=record.species,
        fractional_coordinates=record.wrapped_fractional_coordinates,
        constraints=tuple(constraints),
    )


def _checked_render_receipt(value: object):
    try:
        return value.__class__.model_validate(value.model_dump(mode="python"))
    except (AttributeError, TypeError, ValueError) as exc:
        raise VaspDualRenderBackendError("renderer returned an invalid typed receipt") from exc


def _controlled_vasp_structure_path(value: str) -> Path:
    path = Path(value).expanduser().resolve(strict=True)
    if not path.is_file():
        raise ValueError("VASP structure locator must resolve to a file")
    if "POTCAR" in path.name.upper():
        raise ValueError("POTCAR-class inputs are forbidden in structure review")
    return path


def _canonical_sha256(payload: object) -> str:
    return sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def _require_sha256(value: str, label: str) -> str:
    if len(value) != 64 or any(character not in "0123456789abcdef" for character in value):
        raise ValueError(f"{label} must be lowercase SHA-256")
    return value


__all__ = [
    "ProductionVaspStructureReviewRequestResolver",
    "StructureReviewArtifactWriter",
    "VaspDualRenderBackend",
    "VaspDualRenderBackendError",
]
