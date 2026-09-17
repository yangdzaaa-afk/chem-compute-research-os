from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from chem_compute_md import MdBackendPreview, MdBackendPreviewRequest, preview_md_backend

FIXTURE_PATH = (
    Path(__file__).resolve().parents[3]
    / "fixtures"
    / "md"
    / "diffusion_backend_preview_request.json"
)

FORBIDDEN_OUTPUT_FIELDS = {
    "run_handle",
    "remote_submit_receipt",
    "accepted_claim",
    "scientific_conclusion",
    "capability_promoted",
    "final_success",
    "trajectory_artifact",
}


def _fixture() -> dict:
    return json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))


def test_preview_md_backend_returns_local_preview_without_forbidden_outputs() -> None:
    preview = preview_md_backend(MdBackendPreviewRequest(**_fixture()))

    assert isinstance(preview, MdBackendPreview)
    assert preview.preview_id == "md-backend.diffusion.fixture.preview"
    assert preview.selected_backend == "openmm"
    assert preview.unsupported_reasons == []
    assert preview.required_features == [
        "periodic_boundary_conditions",
        "diffusion_analysis",
    ]
    assert preview.backend_profile_ref == "md.backend.openmm.local.v1"
    assert preview.runner_profile_ref == "runner.md.openmm.local.v1"
    assert preview.supported_ensembles == ["NVE", "NVT", "NPT"]
    assert preview.trajectory_formats == ["dcd", "pdbx", "xtc"]
    assert "periodic_boundary_conditions" in preview.supported_features
    assert preview.qualification_ceiling == "fixture_validated_only"
    assert preview.side_effect_level == "P0"
    assert preview.trajectory_artifact_ref is None
    assert FORBIDDEN_OUTPUT_FIELDS.isdisjoint(preview.model_dump())


def test_md_backend_preview_requires_candidate_backends() -> None:
    payload = _fixture() | {"candidate_backends": []}

    with pytest.raises(ValidationError, match="candidate_backends"):
        MdBackendPreviewRequest(**payload)


def test_md_backend_preview_requires_research_decision_ref() -> None:
    payload = _fixture() | {"research_decision_package_ref": " "}

    with pytest.raises(ValidationError, match="research_decision_package_ref"):
        MdBackendPreviewRequest(**payload)


def test_md_backend_preview_rejects_candidate_without_required_features() -> None:
    payload = _fixture() | {
        "candidate_backends": ["lammps"],
        "required_features": ["diffusion_analysis"],
    }

    preview = preview_md_backend(MdBackendPreviewRequest(**payload))

    assert preview.selected_backend is None
    assert preview.backend_profile_ref is None
    assert preview.unsupported_required_features == ["diffusion_analysis"]
    assert "required_features_not_supported:diffusion_analysis" in preview.unsupported_reasons
