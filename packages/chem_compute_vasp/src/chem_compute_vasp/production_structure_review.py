from __future__ import annotations

import io
import json
import math
import shutil
import tempfile
from collections.abc import Callable
from hashlib import sha256
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from chem_compute_core.contracts import EngineFamily
from PIL import Image, ImageDraw

from chem_compute_core import (
    ArtifactDigestBinding,
    DomainRef,
    RenderBackendReceipt,
    RenderedViewArtifact,
    ResolvedEvidenceEnvelope,
    ResolvedStructureReviewImage,
    ResolvedStructureReviewRequest,
    StructureReviewAuthorityResolutionReceipt,
    StructureReviewImageSource,
    StructureReviewRequest,
    StructureSemantic,
    canonical_model_sha256,
    canonical_structure_image_sequence_sha256,
    canonical_structure_image_source_manifest_sha256,
    canonical_structure_semantic_sha256,
)

from .neb_structure_review import analyze_vasp_neb_image_sequence
from .render_ovito import render_ovito_raw_vasp
from .render_pyvista import render_pyvista_raw_vasp
from .structure_review_profiles import (
    OVITO_INTEL_MAC_RENDER_PROFILE,
    OVITO_RENDER_PROFILE,
    PYVISTA_RENDER_PROFILE,
    REQUIRED_VIEW_IDS,
    RawVaspRenderRequest,
    RenderBackendProfile,
    raw_vasp_source_manifest_sha256,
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
        if checked_request.image_sources:
            return self._resolve_image_sequence(checked_request, authority)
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
        subject_manifest_sha256 = raw_vasp_source_manifest_sha256(
            str(subject_path),
            raw_sha256,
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

    def _resolve_image_sequence(
        self,
        request: StructureReviewRequest,
        authority: ResolvedEvidenceEnvelope[StructureReviewAuthorityResolutionReceipt],
    ) -> ResolvedStructureReviewRequest:
        requirements = authority.content.resolved_requirements
        if (requirements.review_profile or requirements.task_family) != "neb":
            raise ValueError("ordered VASP image sources require the NEB review profile")
        if (
            request.review_subject_locator is not None
            or request.input_candidate_locator is not None
        ):
            raise ValueError("ordered VASP image review forbids ambiguous single-file locators")

        preflight_images: list[
            tuple[StructureReviewImageSource, Path, bytes, str, StructureSemantic]
        ] = []
        for source in request.image_sources:
            if source.raw_source_locator is None:
                raise ValueError("production VASP NEB review requires local image locators")
            path = _controlled_vasp_structure_path(source.raw_source_locator)
            content = path.read_bytes()
            if not content:
                raise ValueError(f"VASP NEB image input is empty:{source.image_id}")
            if len(content) > self._max_input_bytes:
                raise ValueError(
                    f"VASP NEB image input exceeds the configured byte limit:{source.image_id}"
                )
            digest = sha256(content).hexdigest()
            if source.expected_sha256 is not None and source.expected_sha256 != digest:
                raise ValueError(f"VASP NEB image hash mismatch:{source.image_id}")
            semantic_record = parse_pymatgen_vasp_semantic(path, expected_sha256=digest)
            semantic = _core_semantic(semantic_record)
            preflight_images.append((source, path, content, digest, semantic))

        preflight_sources = tuple(
            source.model_copy(
                update={
                    "raw_source_locator": str(path),
                    "expected_sha256": digest,
                }
            )
            for source, path, _content, digest, _semantic in preflight_images
        )
        source_manifest_sha256 = canonical_structure_image_source_manifest_sha256(preflight_sources)
        authority_hashes = dict(requirements.expected_hashes)
        for label in ("review_subject", "input_candidate"):
            expected = authority_hashes.get(label)
            if expected is not None and expected != source_manifest_sha256:
                raise ValueError(f"structure-review authority {label} hash mismatch")
        subject_ref = request.review_subject_ref or DomainRef(
            ref_id=f"vasp-neb-candidate.{source_manifest_sha256}",
            ref_type="vasp_input_candidate",
        )
        input_candidate_ref = request.input_candidate_ref or subject_ref
        if input_candidate_ref != subject_ref:
            raise ValueError("VASP NEB subject and input candidate refs must match")

        resolved_images: list[ResolvedStructureReviewImage] = []
        resolved_sources: list[StructureReviewImageSource] = []
        for source, path, content, digest, semantic in preflight_images:
            source_ref = self._artifact_writer.write_artifact(
                content=content,
                object_type="structure_review_input",
                media_type="text/x-vasp-poscar",
                retention_class="one_year",
                producer_ref=request.request_id,
                logical_ref=source.raw_source_ref,
            )
            if source.raw_source_ref is not None and source_ref != source.raw_source_ref:
                raise ValueError(f"VASP NEB image artifact ref drift:{source.image_id}")
            binding = ArtifactDigestBinding(
                role=f"neb_image:{source.image_id}:{source.role.value}",
                logical_path=str(path),
                media_type="text/x-vasp-poscar",
                byte_size=len(content),
                sha256=digest,
            )
            resolved_images.append(
                ResolvedStructureReviewImage(
                    image_id=source.image_id,
                    role=source.role,
                    source_ref=source_ref,
                    raw_source_binding=binding,
                    semantic=semantic,
                    semantic_sha256=canonical_structure_semantic_sha256(semantic),
                )
            )
            resolved_sources.append(
                source.model_copy(
                    update={
                        "raw_source_locator": str(path),
                        "raw_source_ref": source_ref,
                        "expected_sha256": digest,
                    }
                )
            )

        image_sequence = tuple(resolved_images)
        semantic_sha256 = canonical_structure_image_sequence_sha256(image_sequence)
        manifest_payload = {
            "schema_version": "chem_compute_vasp.neb_structure_sequence.v1",
            "review_subject_ref": subject_ref.model_dump(mode="json"),
            "source_manifest_sha256": source_manifest_sha256,
            "canonical_semantic_sha256": semantic_sha256,
            "images": [
                {
                    "image_id": image.image_id,
                    "role": image.role.value,
                    "source_ref": image.source_ref.model_dump(mode="json"),
                    "raw_source_binding": image.raw_source_binding.model_dump(mode="json"),
                    "semantic_sha256": image.semantic_sha256,
                }
                for image in image_sequence
            ],
        }
        manifest_bytes = json.dumps(
            manifest_payload,
            ensure_ascii=True,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
        stored_manifest_ref = self._artifact_writer.write_artifact(
            content=manifest_bytes,
            object_type="structure_review_input_sequence",
            media_type="application/json",
            retention_class="one_year",
            producer_ref=request.request_id,
            logical_ref=subject_ref,
        )
        if stored_manifest_ref != subject_ref:
            raise ValueError("VASP NEB sequence artifact ref drift")
        subject_manifest_sha256 = _canonical_sha256(manifest_payload)
        return ResolvedStructureReviewRequest(
            request_id=request.request_id,
            request_sha256=canonical_model_sha256(request),
            invocation_kind=request.invocation_kind,
            engine_family=request.engine_family,
            review_subject_ref=subject_ref,
            review_subject_sha256=source_manifest_sha256,
            input_candidate_ref=input_candidate_ref,
            input_candidate_sha256=source_manifest_sha256,
            raw_source_bindings=tuple(image.raw_source_binding for image in image_sequence),
            image_sequence=image_sequence,
            subject_manifest_sha256=subject_manifest_sha256,
            semantic=image_sequence[0].semantic,
            canonical_semantic_sha256=semantic_sha256,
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
        ovito_profile: RenderBackendProfile = OVITO_RENDER_PROFILE,
        ovito_renderer: Callable[..., object] = render_ovito_raw_vasp,
        pyvista_renderer: Callable[..., object] = render_pyvista_raw_vasp,
        consensus_validator: Callable[..., str] | None = None,
        timeout_seconds: int = 240,
    ) -> None:
        if timeout_seconds < 1:
            raise ValueError("render timeout must be positive")
        if ovito_profile not in (OVITO_RENDER_PROFILE, OVITO_INTEL_MAC_RENDER_PROFILE):
            raise ValueError("unsupported OVITO render profile")
        self._ovito_profile = ovito_profile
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
        if checked.image_sequence:
            return self._run_neb_sequence(checked)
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
            ovito_profile = self._ovito_profile.for_system_kind(review_profile)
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

    def _run_neb_sequence(
        self,
        request: ResolvedStructureReviewRequest,
    ) -> VaspStructureReviewBackendResult:
        requirements = request.resolved_requirements
        review_profile = requirements.review_profile or requirements.task_family
        if review_profile != "neb":
            raise VaspDualRenderBackendError(
                "ordered structure images require the VASP NEB review profile"
            )
        ovito_profile = self._ovito_profile.for_system_kind("neb")
        pyvista_profile = PYVISTA_RENDER_PROFILE.for_system_kind("neb")
        path_evidence, findings = analyze_vasp_neb_image_sequence(request.image_sequence)
        self._output_root.mkdir(parents=True, exist_ok=True)
        run_root = Path(
            tempfile.mkdtemp(prefix="structure-review-neb-", dir=str(self._output_root))
        ).resolve()
        ovito_receipts: list[RenderBackendReceipt] = []
        pyvista_receipts: list[RenderBackendReceipt] = []
        ovito_outputs: list[Path] = []
        pyvista_outputs: list[Path] = []
        try:
            for image in request.image_sequence:
                raw_path = _controlled_vasp_structure_path(image.raw_source_binding.logical_path)
                actual_sha256 = sha256(raw_path.read_bytes()).hexdigest()
                if actual_sha256 != image.raw_source_binding.sha256:
                    raise VaspDualRenderBackendError(
                        f"NEB image raw structure hash drift:{image.image_id}"
                    )
                ovito_output = run_root / "ovito" / image.image_id
                pyvista_output = run_root / "pyvista" / image.image_id
                ovito_receipt = _checked_render_receipt(
                    self._ovito_renderer(
                        RawVaspRenderRequest.create(
                            raw_source=raw_path,
                            output_directory=ovito_output,
                            profile=ovito_profile,
                        ),
                        python_executable=self._ovito_python_executable,
                        timeout_seconds=self._timeout_seconds,
                    )
                )
                pyvista_receipt = _checked_render_receipt(
                    self._pyvista_renderer(
                        RawVaspRenderRequest.create(
                            raw_source=raw_path,
                            output_directory=pyvista_output,
                            profile=pyvista_profile,
                        ),
                        main_python_executable=self._main_python_executable,
                        render_python_executable=self._render_python_executable,
                        timeout_seconds=self._timeout_seconds,
                    )
                )
                receipts = (ovito_receipt, pyvista_receipt)
                expected_backend_ids = (
                    ovito_profile.backend_id,
                    pyvista_profile.backend_id,
                )
                for receipt, expected_backend_id in zip(
                    receipts,
                    expected_backend_ids,
                    strict=True,
                ):
                    if receipt.backend_id != expected_backend_id:
                        raise VaspDualRenderBackendError(
                            f"NEB renderer backend identity mismatch:{image.image_id}"
                        )
                    if receipt.raw_input_sha256 != actual_sha256:
                        raise VaspDualRenderBackendError(
                            f"NEB render receipt raw hash mismatch:{image.image_id}"
                        )
                    if receipt.semantic_sha256 != image.semantic_sha256:
                        raise VaspDualRenderBackendError(
                            f"NEB render receipt semantic hash mismatch:{image.image_id}"
                        )
                consensus_sha256 = self._consensus_validator(
                    raw_path,
                    actual_sha256,
                    ovito_output,
                    pyvista_output,
                )
                if consensus_sha256 != image.semantic_sha256:
                    raise VaspDualRenderBackendError(
                        f"NEB semantic consensus mismatch:{image.image_id}"
                    )
                ovito_receipts.append(_bind_receipt_to_image(ovito_receipt, image))
                pyvista_receipts.append(_bind_receipt_to_image(pyvista_receipt, image))
                ovito_outputs.append(ovito_output)
                pyvista_outputs.append(pyvista_output)

            ovito_path_output = run_root / "ovito-path"
            pyvista_path_output = run_root / "pyvista-path"
            path_receipts = (
                _build_neb_path_receipt(
                    request,
                    tuple(ovito_receipts),
                    tuple(ovito_outputs),
                    ovito_path_output,
                ),
                _build_neb_path_receipt(
                    request,
                    tuple(pyvista_receipts),
                    tuple(pyvista_outputs),
                    pyvista_path_output,
                ),
            )
            image_receipts = tuple((*ovito_receipts, *pyvista_receipts))
            image_outputs = tuple((*ovito_outputs, *pyvista_outputs))
            artifact_refs = (
                *self._persist_images(request.request_id, image_receipts, image_outputs),
                *self._persist_images(
                    request.request_id,
                    path_receipts,
                    (ovito_path_output, pyvista_path_output),
                ),
            )
        except VaspDualRenderBackendError:
            raise
        except Exception as exc:
            raise VaspDualRenderBackendError("NEB dual-render production backend failed") from exc
        shutil.rmtree(run_root)
        return VaspStructureReviewBackendResult(
            render_receipts=path_receipts,
            image_render_receipts=image_receipts,
            neb_path_evidence=path_evidence,
            deterministic_findings=findings,
            artifact_refs=tuple(artifact_refs),
        )

    def _persist_images(
        self,
        request_id: str,
        receipts: tuple[RenderBackendReceipt, ...],
        output_directories: tuple[Path, ...],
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


def _bind_receipt_to_image(
    receipt: RenderBackendReceipt,
    image: ResolvedStructureReviewImage,
) -> RenderBackendReceipt:
    values = receipt.model_dump(
        mode="python",
        exclude={"receipt_id", "content_sha256", "render_package_sha256"},
    )
    values.update(image_id=image.image_id, image_role=image.role)
    return RenderBackendReceipt.issue(**values)


def _build_neb_path_receipt(
    request: ResolvedStructureReviewRequest,
    image_receipts: tuple[RenderBackendReceipt, ...],
    image_outputs: tuple[Path, ...],
    output_directory: Path,
) -> RenderBackendReceipt:
    if len(image_receipts) != len(request.image_sequence) or len(image_outputs) != len(
        request.image_sequence
    ):
        raise VaspDualRenderBackendError("NEB path render image count mismatch")
    backend_ids = {receipt.backend_id for receipt in image_receipts}
    if len(backend_ids) != 1:
        raise VaspDualRenderBackendError("NEB path render backend identity mismatch")
    expected_image_ids = tuple(image.image_id for image in request.image_sequence)
    actual_image_ids = tuple(receipt.image_id for receipt in image_receipts)
    if actual_image_ids != expected_image_ids:
        raise VaspDualRenderBackendError("NEB path render image order mismatch")
    first = image_receipts[0]
    identity_fields = (
        "backend_version",
        "parser_path_id",
        "parser_version",
        "renderer_id",
        "renderer_version",
        "render_profile_ref",
        "required_view_ids",
    )
    for receipt in image_receipts[1:]:
        if any(getattr(receipt, field) != getattr(first, field) for field in identity_fields):
            raise VaspDualRenderBackendError("NEB path child render identity drift")
    if tuple(first.required_view_ids) != REQUIRED_VIEW_IDS:
        raise VaspDualRenderBackendError("NEB path child render views mismatch")

    output_directory.mkdir(parents=True, exist_ok=True)
    produced_views = []
    for view_id in REQUIRED_VIEW_IDS:
        destination = output_directory / f"{view_id}.png"
        _write_neb_path_view(
            tuple(directory / f"{view_id}.png" for directory in image_outputs),
            expected_image_ids,
            destination,
        )
        produced_views.append(
            _path_view_artifact(
                destination,
                backend_id=first.backend_id,
                view_id=view_id,
            )
        )
    _write_neb_path_contact_sheet(
        tuple(output_directory / f"{view_id}.png" for view_id in REQUIRED_VIEW_IDS),
        output_directory / "contact-sheet.png",
    )
    child_hashes = tuple(receipt.content_sha256 for receipt in image_receipts)
    warnings = tuple(
        dict.fromkeys(warning for receipt in image_receipts for warning in receipt.warnings)
    )
    limitations = tuple(
        dict.fromkeys(
            (
                *(item for receipt in image_receipts for item in receipt.limitations),
                "NEB visual evidence does not qualify an energy barrier or saddle point.",
            )
        )
    )
    return RenderBackendReceipt.issue(
        backend_id=first.backend_id,
        backend_version=first.backend_version,
        parser_path_id=first.parser_path_id,
        parser_version=first.parser_version,
        renderer_id=first.renderer_id,
        renderer_version=first.renderer_version,
        raw_input_sha256=request.review_subject_sha256,
        source_manifest_sha256=request.subject_manifest_sha256,
        semantic_sha256=request.canonical_semantic_sha256,
        render_profile_ref=first.render_profile_ref,
        render_config_sha256=_canonical_sha256(
            {
                "schema_version": "chem_compute_vasp.neb_path_render_config.v1",
                "backend_id": first.backend_id,
                "image_ids": expected_image_ids,
                "required_view_ids": REQUIRED_VIEW_IDS,
                "child_receipt_sha256": child_hashes,
            }
        ),
        camera_manifest_sha256=_canonical_sha256(
            {
                "schema_version": "chem_compute_vasp.neb_path_camera_manifest.v1",
                "child_camera_manifest_sha256": tuple(
                    receipt.camera_manifest_sha256 for receipt in image_receipts
                ),
            }
        ),
        scene_manifest_sha256=_canonical_sha256(
            {
                "schema_version": "chem_compute_vasp.neb_path_scene_manifest.v1",
                "child_scene_manifest_sha256": tuple(
                    receipt.scene_manifest_sha256 for receipt in image_receipts
                ),
            }
        ),
        required_view_ids=REQUIRED_VIEW_IDS,
        produced_views=tuple(produced_views),
        started_at=min(receipt.started_at for receipt in image_receipts),
        completed_at=max(receipt.completed_at for receipt in image_receipts),
        exit_status="completed",
        warnings=warnings,
        limitations=limitations,
        covered_image_ids=expected_image_ids,
    )


def _write_neb_path_view(
    panel_paths: tuple[Path, ...],
    image_ids: tuple[str, ...],
    destination: Path,
) -> None:
    if len(panel_paths) != len(image_ids) or not panel_paths:
        raise VaspDualRenderBackendError("NEB path contact-sheet inputs mismatch")
    cell_size = 512
    columns = min(4, len(panel_paths))
    rows = math.ceil(len(panel_paths) / columns)
    canvas = Image.new(
        "RGBA",
        (columns * cell_size, rows * cell_size),
        (255, 255, 255, 255),
    )
    draw = ImageDraw.Draw(canvas)
    for index, (panel_path, image_id) in enumerate(zip(panel_paths, image_ids, strict=True)):
        with Image.open(panel_path) as source:
            panel = source.convert("RGBA")
            panel.thumbnail((cell_size - 24, cell_size - 52), Image.Resampling.LANCZOS)
        left = (index % columns) * cell_size
        top = (index // columns) * cell_size
        x = left + (cell_size - panel.width) // 2
        y = top + 40 + (cell_size - 40 - panel.height) // 2
        canvas.paste(panel, (x, y))
        draw.rectangle(
            (left + 4, top + 4, left + cell_size - 5, top + cell_size - 5),
            outline=(32, 32, 32, 255),
            width=2,
        )
        draw.text((left + 12, top + 12), f"image {image_id}", fill=(0, 0, 0, 255))
    canvas.save(destination, format="PNG", compress_level=9)


def _write_neb_path_contact_sheet(
    view_paths: tuple[Path, ...],
    destination: Path,
) -> None:
    if len(view_paths) != len(REQUIRED_VIEW_IDS):
        raise VaspDualRenderBackendError("NEB path view contact-sheet inputs mismatch")
    opened = []
    try:
        for path in view_paths:
            with Image.open(path) as source:
                opened.append(source.convert("RGBA"))
        width = max(image.width for image in opened)
        height = max(image.height for image in opened)
        canvas = Image.new("RGBA", (width * 2, height * 2), (255, 255, 255, 255))
        for index, image in enumerate(opened):
            canvas.paste(image, ((index % 2) * width, (index // 2) * height))
        canvas.save(destination, format="PNG", compress_level=9)
    finally:
        for image in opened:
            image.close()


def _path_view_artifact(
    path: Path,
    *,
    backend_id: str,
    view_id: str,
) -> RenderedViewArtifact:
    artifact_bytes = path.read_bytes()
    with Image.open(io.BytesIO(artifact_bytes)) as source:
        rgba = source.convert("RGBA")
    canonical_stream = io.BytesIO()
    rgba.save(canonical_stream, format="PNG", compress_level=9)
    pixel_encoding = (
        rgba.width.to_bytes(4, "big") + rgba.height.to_bytes(4, "big") + b"RGBA" + rgba.tobytes()
    )
    pixels = tuple(rgba.get_flattened_data())
    non_background = sum(pixel != (255, 255, 255, 255) for pixel in pixels)
    if non_background == 0:
        raise VaspDualRenderBackendError("NEB path contact sheet is blank")
    artifact_sha256 = sha256(artifact_bytes).hexdigest()
    return RenderedViewArtifact(
        view_id=view_id,
        artifact_ref=DomainRef(
            ref_id=(f"rendered-neb-path-view.{backend_id}.{view_id.lower()}.{artifact_sha256}"),
            ref_type="rendered_view_manifest",
        ),
        artifact_sha256=artifact_sha256,
        canonical_png_sha256=sha256(canonical_stream.getvalue()).hexdigest(),
        pixel_sha256=sha256(pixel_encoding).hexdigest(),
        width=rgba.width,
        height=rgba.height,
        color_mode="RGBA",
        non_background_fraction=non_background / len(pixels),
    )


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


def _checked_render_receipt(value: Any) -> RenderBackendReceipt:
    try:
        checked: RenderBackendReceipt = value.__class__.model_validate(
            value.model_dump(mode="python")
        )
        return checked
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
