from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from typing import Any

import pytest
from chem_compute_core.contracts import EngineFamily
from chem_compute_vasp.production_structure_review import (
    ProductionVaspStructureReviewRequestResolver,
    VaspDualRenderBackend,
    VaspDualRenderBackendError,
)
from chem_compute_vasp.structure_review_profiles import (
    OVITO_INTEL_MAC_RENDER_PROFILE,
    OVITO_RENDER_PROFILE,
    REQUIRED_VIEW_IDS,
    RenderBackendProfile,
)
from PIL import Image, ImageDraw

from chem_compute_core import (
    ArtifactDigestBinding,
    DomainRef,
    RenderBackendReceipt,
    RenderedViewArtifact,
    ResolvedEvidenceEnvelope,
    ResolvedStructureReviewRequest,
    StructureReviewAuthorityResolutionReceipt,
    StructureReviewImageSource,
    StructureReviewReplayDocument,
    StructureReviewRequest,
    TypedStorageReadReceipt,
    canonical_model_sha256,
    canonical_structure_image_sequence_sha256,
    canonical_structure_image_source_manifest_sha256,
)

_NOW = datetime(2026, 7, 25, 8, 0, tzinfo=UTC)
_FIXTURE = (
    Path(__file__).resolve().parents[3]
    / "fixtures"
    / "core"
    / "structure_review"
    / "complete_pass.json"
)
_POSCAR = b"Si\n1.0\n5 0 0\n0 5 0\n0 0 5\nSi\n1\nDirect\n0 0 0\n"
_PNG = b"\x89PNG\r\n\x1a\nproduction-review"


class _ArtifactWriter:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.payload_by_ref: dict[str, bytes] = {}

    def write_artifact(self, **kwargs: Any) -> DomainRef:
        self.calls.append(kwargs)
        content = kwargs["content"]
        logical_ref = kwargs.get("logical_ref")
        object_type = kwargs["object_type"]
        digest = sha256(content).hexdigest()
        result = logical_ref or DomainRef(
            ref_id=f"stored.{object_type}.{digest}",
            ref_type=object_type,
        )
        self.payload_by_ref[result.ref_id] = content
        return result


def _replay() -> StructureReviewReplayDocument:
    return StructureReviewReplayDocument.model_validate_json(_FIXTURE.read_bytes())


def _evidence(content: Any, object_type: str) -> ResolvedEvidenceEnvelope:
    digest = canonical_model_sha256(content)
    object_ref = DomainRef(ref_id=f"test.{object_type}.{digest}", ref_type=object_type)
    resolver_ref = DomainRef(ref_id="test.resolver.v1", ref_type="resolver")
    issuer_ref = DomainRef(ref_id="test.authority.v1", ref_type="authority")
    manifest_sha256 = sha256(f"manifest:{digest}".encode("ascii")).hexdigest()
    fresh_until = _NOW + timedelta(days=1)
    read_receipt = TypedStorageReadReceipt.issue(
        storage_profile_ref=DomainRef(ref_id="test.store.v1", ref_type="storage_profile"),
        resolver_profile_ref=resolver_ref,
        object_ref=object_ref,
        object_type=object_type,
        schema_id=f"schema.{object_type}",
        schema_version="1.0.0",
        revision="1",
        object_sha256=digest,
        manifest_sha256=manifest_sha256,
        issuer_authority_ref=issuer_ref,
        authority_snapshot_sha256="a" * 64,
        read_at=_NOW,
        fresh_until=fresh_until,
    )
    return ResolvedEvidenceEnvelope[type(content)].issue(
        object_ref=object_ref,
        object_type=object_type,
        schema_id=f"schema.{object_type}",
        schema_version="1.0.0",
        revision="1",
        content=content,
        manifest_sha256=manifest_sha256,
        storage_read_receipt=read_receipt,
        resolver_profile_ref=resolver_ref,
        issuer_id="test.structure-review-store",
        issuer_authority_ref=issuer_ref,
        authority_snapshot_sha256="a" * 64,
        resolved_at=_NOW,
        fresh_until=fresh_until,
    )


def _authority_for(request: StructureReviewRequest) -> ResolvedEvidenceEnvelope:
    authority = StructureReviewAuthorityResolutionReceipt.resolve(
        request=request,
        authority_snapshot_evidence=_replay().authority_snapshot_evidence,
        issued_at=_NOW,
    )
    assert authority.blockers == ()
    return _evidence(authority, "structure_review_authority_resolution_receipt")


def _authority_for_profile(
    request: StructureReviewRequest,
    review_profile: str,
) -> ResolvedEvidenceEnvelope:
    replay = _replay()
    snapshot = replay.authority_snapshot_evidence.content.model_copy(
        update={
            "task_family": review_profile,
            "review_profile": review_profile,
            "expected_hashes": (),
        }
    )
    authority = StructureReviewAuthorityResolutionReceipt.resolve(
        request=request,
        authority_snapshot_evidence=_evidence(
            snapshot,
            "structure_review_authority_snapshot",
        ),
        issued_at=_NOW,
    )
    assert authority.blockers == ()
    return _evidence(authority, "structure_review_authority_resolution_receipt")


def _resolved_neb_request(
    tmp_path: Path,
) -> tuple[ResolvedStructureReviewRequest, _ArtifactWriter]:
    sources = []
    for image_id, role, coordinate in (
        ("00", "initial", "0.00 0 0"),
        ("01", "internal", "0.10 0 0"),
        ("02", "final", "0.20 0 0"),
    ):
        path = tmp_path / image_id / "POSCAR"
        path.parent.mkdir()
        content = _POSCAR.replace(b"0 0 0\n", f"{coordinate}\n".encode("ascii"))
        path.write_bytes(content)
        sources.append(
            StructureReviewImageSource(
                image_id=image_id,
                role=role,
                raw_source_locator=str(path),
                expected_sha256=sha256(content).hexdigest(),
            )
        )
    candidate_ref = DomainRef(
        ref_id="vasp-neb-candidate.fixture.render.001",
        ref_type="vasp_input_candidate",
    )
    request = StructureReviewRequest(
        request_id="review.production.neb-render-sequence",
        engine_family=EngineFamily.VASP,
        invocation_kind="pre_submit",
        review_subject_ref=candidate_ref,
        input_candidate_ref=candidate_ref,
        raw_source_locators=tuple(item.raw_source_locator for item in sources),
        image_sources=tuple(sources),
        caller_claims=(("review_profile", "neb"), ("task_family", "neb")),
    )
    writer = _ArtifactWriter()
    resolver = ProductionVaspStructureReviewRequestResolver(
        artifact_writer=writer,
        runtime_fingerprint_sha256="9" * 64,
    )
    return resolver.resolve(request, _authority_for_profile(request, "neb")), writer


def test_request_resolver_reads_and_persists_only_the_controlled_structure_input(
    tmp_path: Path,
) -> None:
    poscar = tmp_path / "POSCAR"
    poscar.write_bytes(_POSCAR)
    request = StructureReviewRequest(
        request_id="review.production.request",
        engine_family=EngineFamily.VASP,
        invocation_kind="manual",
        review_subject_locator=str(poscar),
        raw_source_locators=(str(poscar),),
    )
    writer = _ArtifactWriter()
    resolver = ProductionVaspStructureReviewRequestResolver(
        artifact_writer=writer,
        runtime_fingerprint_sha256="9" * 64,
    )

    resolved = resolver.resolve(request, _authority_for(request))

    expected_sha256 = sha256(_POSCAR).hexdigest()
    expected_source_manifest_sha256 = sha256(
        json.dumps(
            {
                "schema_version": "chem_compute_vasp.raw_source_manifest.v1",
                "raw_source_locator": str(poscar.resolve()),
                "raw_input_sha256": expected_sha256,
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()
    assert resolved.request_sha256 == canonical_model_sha256(request)
    assert resolved.review_subject_sha256 == expected_sha256
    assert resolved.subject_manifest_sha256 == expected_source_manifest_sha256
    assert resolved.raw_source_bindings == (
        ArtifactDigestBinding(
            role="review_subject",
            logical_path=str(poscar.resolve()),
            media_type="text/x-vasp-poscar",
            byte_size=len(_POSCAR),
            sha256=expected_sha256,
        ),
    )
    assert resolved.semantic.atom_order == ("Si",)
    assert resolved.runtime_fingerprint_sha256 == "9" * 64
    assert len(writer.calls) == 1
    assert writer.calls[0]["object_type"] == "structure_review_input"
    assert writer.calls[0]["retention_class"] == "one_year"
    assert writer.calls[0]["content"] == _POSCAR


def test_request_resolver_binds_every_ordered_neb_image_and_sequence_semantic(
    tmp_path: Path,
) -> None:
    sources = []
    expected_hashes = []
    for image_id, role, coordinate in (
        ("00", "initial", "0.00 0 0"),
        ("01", "internal", "0.10 0 0"),
        ("02", "final", "0.20 0 0"),
    ):
        path = tmp_path / image_id / "POSCAR"
        path.parent.mkdir()
        content = _POSCAR.replace(b"0 0 0\n", f"{coordinate}\n".encode("ascii"))
        path.write_bytes(content)
        digest = sha256(content).hexdigest()
        expected_hashes.append(digest)
        sources.append(
            StructureReviewImageSource(
                image_id=image_id,
                role=role,
                raw_source_locator=str(path),
                expected_sha256=digest,
            )
        )
    candidate_ref = DomainRef(
        ref_id="vasp-neb-candidate.fixture.001",
        ref_type="vasp_input_candidate",
    )
    request = StructureReviewRequest(
        request_id="review.production.neb-sequence",
        engine_family=EngineFamily.VASP,
        invocation_kind="pre_submit",
        review_subject_ref=candidate_ref,
        input_candidate_ref=candidate_ref,
        raw_source_locators=tuple(item.raw_source_locator for item in sources),
        image_sources=tuple(sources),
        caller_claims=(("review_profile", "neb"), ("task_family", "neb")),
    )
    writer = _ArtifactWriter()
    resolver = ProductionVaspStructureReviewRequestResolver(
        artifact_writer=writer,
        runtime_fingerprint_sha256="9" * 64,
    )

    resolved = resolver.resolve(request, _authority_for_profile(request, "neb"))

    assert resolved.review_subject_ref == candidate_ref
    assert resolved.input_candidate_ref == candidate_ref
    assert resolved.review_subject_sha256 == resolved.input_candidate_sha256
    assert resolved.review_subject_sha256 == canonical_structure_image_source_manifest_sha256(
        tuple(sources)
    )
    assert tuple(item.image_id for item in resolved.image_sequence) == ("00", "01", "02")
    assert tuple(item.role.value for item in resolved.image_sequence) == (
        "initial",
        "internal",
        "final",
    )
    assert tuple(item.raw_source_binding.sha256 for item in resolved.image_sequence) == tuple(
        expected_hashes
    )
    assert resolved.raw_source_bindings == tuple(
        item.raw_source_binding for item in resolved.image_sequence
    )
    assert resolved.canonical_semantic_sha256 == canonical_structure_image_sequence_sha256(
        resolved.image_sequence
    )
    assert resolved.semantic == resolved.image_sequence[0].semantic
    assert len(writer.calls) == 4
    assert [call["object_type"] for call in writer.calls] == [
        "structure_review_input",
        "structure_review_input",
        "structure_review_input",
        "structure_review_input_sequence",
    ]


def test_request_resolver_rejects_neb_image_hash_drift_before_any_write(
    tmp_path: Path,
) -> None:
    sources = []
    for image_id, role, coordinate in (
        ("00", "initial", "0.00 0 0"),
        ("01", "internal", "0.10 0 0"),
        ("02", "final", "0.20 0 0"),
    ):
        path = tmp_path / image_id / "POSCAR"
        path.parent.mkdir()
        content = _POSCAR.replace(b"0 0 0\n", f"{coordinate}\n".encode("ascii"))
        path.write_bytes(content)
        sources.append(
            StructureReviewImageSource(
                image_id=image_id,
                role=role,
                raw_source_locator=str(path),
                expected_sha256=("f" * 64 if image_id == "01" else sha256(content).hexdigest()),
            )
        )
    candidate_ref = DomainRef(
        ref_id="vasp-neb-candidate.fixture.hash-drift",
        ref_type="vasp_input_candidate",
    )
    request = StructureReviewRequest(
        request_id="review.production.neb-hash-drift",
        engine_family=EngineFamily.VASP,
        invocation_kind="pre_submit",
        review_subject_ref=candidate_ref,
        input_candidate_ref=candidate_ref,
        raw_source_locators=tuple(item.raw_source_locator for item in sources),
        image_sources=tuple(sources),
        caller_claims=(("review_profile", "neb"), ("task_family", "neb")),
    )
    writer = _ArtifactWriter()
    resolver = ProductionVaspStructureReviewRequestResolver(
        artifact_writer=writer,
        runtime_fingerprint_sha256="9" * 64,
    )

    with pytest.raises(ValueError, match="VASP NEB image hash mismatch:01"):
        resolver.resolve(request, _authority_for_profile(request, "neb"))

    assert writer.calls == []


def test_request_resolver_rejects_potcar_class_inputs_before_read(tmp_path: Path) -> None:
    potcar = tmp_path / "POTCAR"
    potcar.write_bytes(b"must-not-be-read")
    request = StructureReviewRequest(
        request_id="review.production.potcar",
        engine_family=EngineFamily.VASP,
        invocation_kind="manual",
        review_subject_locator=str(potcar),
    )
    writer = _ArtifactWriter()
    resolver = ProductionVaspStructureReviewRequestResolver(
        artifact_writer=writer,
        runtime_fingerprint_sha256="9" * 64,
    )

    with pytest.raises(ValueError, match="POTCAR-class"):
        resolver.resolve(request, _authority_for(request))

    assert writer.calls == []


def test_pre_submit_request_resolver_rejects_authority_candidate_hash_drift_before_write(
    tmp_path: Path,
) -> None:
    poscar = tmp_path / "POSCAR"
    poscar.write_bytes(_POSCAR)
    candidate_ref = DomainRef(
        ref_id="vasp-input.authority-drift.v1",
        ref_type="vasp_rendered_input",
    )
    actual_sha256 = sha256(_POSCAR).hexdigest()
    authority_candidate_sha256 = "0" * 64
    request = StructureReviewRequest(
        request_id="review.production.authority-drift",
        engine_family=EngineFamily.VASP,
        invocation_kind="pre_submit",
        review_subject_locator=str(poscar),
        review_subject_ref=candidate_ref,
        input_candidate_locator=str(poscar),
        input_candidate_ref=candidate_ref,
        raw_source_locators=(str(poscar),),
        expected_hashes=(
            ("input_candidate", authority_candidate_sha256),
            ("review_subject", actual_sha256),
        ),
    )
    replay = _replay()
    expected_hashes = dict(replay.authority_snapshot_evidence.content.expected_hashes)
    expected_hashes.update(
        input_candidate=authority_candidate_sha256,
        review_subject=actual_sha256,
    )
    snapshot = replay.authority_snapshot_evidence.content.model_copy(
        update={"expected_hashes": tuple(sorted(expected_hashes.items()))}
    )
    snapshot_evidence = _evidence(snapshot, "structure_review_authority_snapshot")
    authority = StructureReviewAuthorityResolutionReceipt.resolve(
        request=request,
        authority_snapshot_evidence=snapshot_evidence,
        issued_at=_NOW,
    )
    assert authority.blockers == ()
    authority_evidence = _evidence(
        authority,
        "structure_review_authority_resolution_receipt",
    )
    writer = _ArtifactWriter()
    resolver = ProductionVaspStructureReviewRequestResolver(
        artifact_writer=writer,
        runtime_fingerprint_sha256="9" * 64,
    )

    with pytest.raises(ValueError, match="authority candidate hash mismatch"):
        resolver.resolve(request, authority_evidence)

    assert writer.calls == []


def test_pre_submit_request_resolver_reuses_identical_subject_candidate_artifact(
    tmp_path: Path,
) -> None:
    poscar = tmp_path / "POSCAR"
    poscar.write_bytes(_POSCAR)
    candidate_sha256 = sha256(_POSCAR).hexdigest()
    candidate_ref = DomainRef(
        ref_id=f"vasp-input-candidate.{candidate_sha256}",
        ref_type="vasp_input_candidate",
    )
    request = StructureReviewRequest(
        request_id="review.production.identical-subject-candidate",
        engine_family=EngineFamily.VASP,
        invocation_kind="pre_submit",
        review_subject_locator=str(poscar),
        review_subject_ref=candidate_ref,
        input_candidate_locator=str(poscar),
        input_candidate_ref=candidate_ref,
        raw_source_locators=(str(poscar),),
        expected_hashes=(
            ("input_candidate", candidate_sha256),
            ("review_subject", candidate_sha256),
        ),
    )
    snapshot = _replay().authority_snapshot_evidence.content.model_copy(
        update={"expected_hashes": request.expected_hashes}
    )
    authority = StructureReviewAuthorityResolutionReceipt.resolve(
        request=request,
        authority_snapshot_evidence=_evidence(
            snapshot,
            "structure_review_authority_snapshot",
        ),
        issued_at=_NOW,
    )
    assert authority.blockers == ()
    writer = _ArtifactWriter()
    resolver = ProductionVaspStructureReviewRequestResolver(
        artifact_writer=writer,
        runtime_fingerprint_sha256="9" * 64,
    )

    resolved = resolver.resolve(
        request,
        _evidence(authority, "structure_review_authority_resolution_receipt"),
    )

    assert resolved.review_subject_ref == candidate_ref
    assert resolved.input_candidate_ref == candidate_ref
    assert len(writer.calls) == 1
    assert writer.calls[0]["object_type"] == "structure_review_input"


def _resolved_request(tmp_path: Path) -> ResolvedStructureReviewRequest:
    poscar = tmp_path / "POSCAR"
    poscar.write_bytes(_POSCAR)
    raw_sha256 = sha256(_POSCAR).hexdigest()
    replay = _replay()
    payload = replay.resolved_request.model_dump(mode="python")
    payload.update(
        review_subject_sha256=raw_sha256,
        raw_source_bindings=(
            ArtifactDigestBinding(
                role="review_subject",
                logical_path=str(poscar.resolve()),
                media_type="text/x-vasp-poscar",
                byte_size=len(_POSCAR),
                sha256=raw_sha256,
            ),
        ),
        subject_manifest_sha256="8" * 64,
    )
    return ResolvedStructureReviewRequest.model_validate(payload)


def _resolved_request_with_review_profile(
    tmp_path: Path,
    review_profile: str,
) -> ResolvedStructureReviewRequest:
    resolved = _resolved_request(tmp_path)
    snapshot = resolved.authority_snapshot_evidence.content.model_copy(
        update={"review_profile": review_profile}
    )
    snapshot_evidence = _evidence(snapshot, "structure_review_authority_snapshot")
    authority = StructureReviewAuthorityResolutionReceipt.resolve(
        request=resolved.authority_resolution_evidence.content.request,
        authority_snapshot_evidence=snapshot_evidence,
        issued_at=_NOW,
    )
    authority_evidence = _evidence(
        authority,
        "structure_review_authority_resolution_receipt",
    )
    payload = resolved.model_dump(mode="python")
    payload.update(
        authority_snapshot_evidence=snapshot_evidence,
        authority_resolution_evidence=authority_evidence,
    )
    return ResolvedStructureReviewRequest.model_validate(payload)


def _fake_renderer(calls: list[Any], semantic_sha256: Any):
    def render(request: Any, **kwargs: Any) -> RenderBackendReceipt:
        calls.append((request, kwargs))
        output = Path(request.output_directory)
        output.mkdir(parents=True, exist_ok=True)
        produced = []
        for view_id in REQUIRED_VIEW_IDS:
            panel = output / f"{view_id}.png"
            image = Image.new("RGBA", (256, 256), (255, 255, 255, 255))
            draw = ImageDraw.Draw(image)
            draw.rectangle((32, 32, 224, 224), outline=(24, 24, 24, 255), width=4)
            draw.ellipse((96, 96, 160, 160), fill=(64, 128, 192, 255))
            draw.text((8, 8), view_id, fill=(0, 0, 0, 255))
            image.save(panel, format="PNG", compress_level=9)
            digest = sha256(panel.read_bytes()).hexdigest()
            produced.append(
                RenderedViewArtifact(
                    view_id=view_id,
                    artifact_ref=DomainRef(
                        ref_id=f"rendered-view.{request.profile.backend_id}.{view_id}",
                        ref_type="rendered_view_manifest",
                    ),
                    artifact_sha256=digest,
                    canonical_png_sha256=digest,
                    pixel_sha256=digest,
                    width=256,
                    height=256,
                    color_mode="RGBA",
                    non_background_fraction=0.5,
                )
            )
        contact = Image.new("RGBA", (512, 512), (255, 255, 255, 255))
        for index, view_id in enumerate(REQUIRED_VIEW_IDS):
            with Image.open(output / f"{view_id}.png") as panel:
                contact.paste(panel.convert("RGBA"), ((index % 2) * 256, (index // 2) * 256))
        contact.save(output / "contact-sheet.png", format="PNG", compress_level=9)
        resolved_semantic_sha256 = (
            semantic_sha256(request) if callable(semantic_sha256) else semantic_sha256
        )
        return RenderBackendReceipt.issue(
            backend_id=request.profile.backend_id,
            backend_version=request.profile.backend_version,
            parser_path_id=request.profile.parser_path_id,
            parser_version=request.profile.parser_version,
            renderer_id=request.profile.renderer_id,
            renderer_version=request.profile.renderer_version,
            raw_input_sha256=request.raw_input_sha256,
            source_manifest_sha256="1" * 64,
            semantic_sha256=resolved_semantic_sha256,
            render_profile_ref=DomainRef(
                ref_id=request.profile.profile_id,
                ref_type="render_profile",
            ),
            render_config_sha256="3" * 64,
            camera_manifest_sha256="4" * 64,
            scene_manifest_sha256="5" * 64,
            required_view_ids=REQUIRED_VIEW_IDS,
            produced_views=tuple(produced),
            started_at=_NOW,
            completed_at=_NOW,
            exit_status="completed",
        )

    return render


@pytest.mark.parametrize("ovito_profile", [OVITO_RENDER_PROFILE, OVITO_INTEL_MAC_RENDER_PROFILE])
def test_dual_render_backend_runs_independent_chains_and_persists_bound_images(
    tmp_path: Path,
    ovito_profile: RenderBackendProfile,
) -> None:
    resolved = _resolved_request(tmp_path)
    writer = _ArtifactWriter()
    ovito_calls: list[Any] = []
    pyvista_calls: list[Any] = []
    backend = VaspDualRenderBackend(
        artifact_writer=writer,
        output_root=tmp_path / "render-work",
        ovito_profile=ovito_profile,
        main_python_executable=Path("B:/Chem_Compute/.venv-main/Scripts/python.exe"),
        ovito_python_executable=Path("B:/Chem_Compute/.venv-main/Scripts/python.exe"),
        render_python_executable=Path("B:/Chem_Compute/.venv-main/Scripts/python.exe"),
        ovito_renderer=_fake_renderer(ovito_calls, resolved.canonical_semantic_sha256),
        pyvista_renderer=_fake_renderer(pyvista_calls, resolved.canonical_semantic_sha256),
        consensus_validator=lambda *_args: resolved.canonical_semantic_sha256,
    )

    result = backend.run(resolved)

    assert len(result.render_receipts) == 2
    assert len(ovito_calls) == 1
    assert len(pyvista_calls) == 1
    first_request = ovito_calls[0][0]
    assert first_request.profile.profile_id == ovito_profile.profile_id
    assert first_request.profile.parser_version == ovito_profile.parser_version
    second_request = pyvista_calls[0][0]
    assert ovito_calls[0][1]["timeout_seconds"] == 240
    assert pyvista_calls[0][1]["timeout_seconds"] == 240
    assert first_request.raw_source_locator == second_request.raw_source_locator
    assert first_request.raw_input_sha256 == second_request.raw_input_sha256
    assert first_request.output_directory != second_request.output_directory
    image_writes = [
        call for call in writer.calls if call["object_type"] == "rendered_structure_image"
    ]
    assert len(image_writes) == 10
    assert all(call["retention_class"] == "one_year" for call in image_writes)
    assert len(result.artifact_refs) == 10


def test_dual_render_backend_rejects_single_structure_neb_before_rendering(
    tmp_path: Path,
) -> None:
    resolved = _resolved_request_with_review_profile(tmp_path, "neb")
    writer = _ArtifactWriter()
    ovito_calls: list[Any] = []
    pyvista_calls: list[Any] = []
    output_root = tmp_path / "render-work"
    backend = VaspDualRenderBackend(
        artifact_writer=writer,
        output_root=output_root,
        main_python_executable=Path("B:/Chem_Compute/.venv-main/Scripts/python.exe"),
        ovito_python_executable=Path("B:/Chem_Compute/.venv-main/Scripts/python.exe"),
        render_python_executable=Path("B:/Chem_Compute/.venv-main/Scripts/python.exe"),
        ovito_renderer=_fake_renderer(
            ovito_calls,
            resolved.canonical_semantic_sha256,
        ),
        pyvista_renderer=_fake_renderer(
            pyvista_calls,
            resolved.canonical_semantic_sha256,
        ),
    )

    with pytest.raises(
        VaspDualRenderBackendError,
        match="multi_structure_review_required",
    ):
        backend.run(resolved)

    assert ovito_calls == []
    assert pyvista_calls == []
    assert writer.calls == []
    assert not output_root.exists()


def test_dual_render_backend_reviews_every_ordered_neb_image_and_path(
    tmp_path: Path,
) -> None:
    resolved, writer = _resolved_neb_request(tmp_path)
    semantic_by_raw_sha256 = {
        image.raw_source_binding.sha256: image.semantic_sha256 for image in resolved.image_sequence
    }
    ovito_calls: list[Any] = []
    pyvista_calls: list[Any] = []
    backend = VaspDualRenderBackend(
        artifact_writer=writer,
        output_root=tmp_path / "render-work",
        main_python_executable=Path("B:/Chem_Compute/.venv-main/Scripts/python.exe"),
        ovito_python_executable=Path("B:/Chem_Compute/.venv-main/Scripts/python.exe"),
        render_python_executable=Path("B:/Chem_Compute/.venv-main/Scripts/python.exe"),
        ovito_renderer=_fake_renderer(
            ovito_calls,
            lambda request: semantic_by_raw_sha256[request.raw_input_sha256],
        ),
        pyvista_renderer=_fake_renderer(
            pyvista_calls,
            lambda request: semantic_by_raw_sha256[request.raw_input_sha256],
        ),
        consensus_validator=(
            lambda _path, raw_sha256, *_outputs: semantic_by_raw_sha256[raw_sha256]
        ),
    )

    result = backend.run(resolved)

    assert tuple(receipt.backend_id for receipt in result.render_receipts) == (
        "ovito-tachyon",
        "ase-pyvista-vtk",
    )
    assert all(
        receipt.covered_image_ids == ("00", "01", "02") for receipt in result.render_receipts
    )
    assert tuple(
        (receipt.backend_id, receipt.image_id, receipt.image_role.value)
        for receipt in result.image_render_receipts
    ) == (
        ("ovito-tachyon", "00", "initial"),
        ("ovito-tachyon", "01", "internal"),
        ("ovito-tachyon", "02", "final"),
        ("ase-pyvista-vtk", "00", "initial"),
        ("ase-pyvista-vtk", "01", "internal"),
        ("ase-pyvista-vtk", "02", "final"),
    )
    assert len(ovito_calls) == len(pyvista_calls) == 3
    assert result.neb_path_evidence is not None
    assert result.neb_path_evidence.image_ids == ("00", "01", "02")
    assert result.neb_path_evidence.barrier_qualification_performed is False
    assert result.neb_path_evidence.scientific_success is False
    assert result.deterministic_findings == ()
    assert len(result.artifact_refs) == 40


def test_dual_render_backend_blocks_semantic_consensus_drift(tmp_path: Path) -> None:
    resolved = _resolved_request(tmp_path)
    backend = VaspDualRenderBackend(
        artifact_writer=_ArtifactWriter(),
        output_root=tmp_path / "render-work",
        main_python_executable=Path("B:/Chem_Compute/.venv-main/Scripts/python.exe"),
        ovito_python_executable=Path("B:/Chem_Compute/.venv-main/Scripts/python.exe"),
        render_python_executable=Path("B:/Chem_Compute/.venv-main/Scripts/python.exe"),
        ovito_renderer=_fake_renderer([], resolved.canonical_semantic_sha256),
        pyvista_renderer=_fake_renderer([], resolved.canonical_semantic_sha256),
        consensus_validator=lambda *_args: "7" * 64,
    )

    with pytest.raises(VaspDualRenderBackendError, match="semantic consensus mismatch"):
        backend.run(resolved)
