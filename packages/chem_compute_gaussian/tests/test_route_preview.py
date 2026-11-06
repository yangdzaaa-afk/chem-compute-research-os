from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from chem_compute_gaussian import (
    GaussianRoutePreview,
    GaussianRoutePreviewRequest,
    compile_gaussian_route_preview,
)

FIXTURE_PATH = (
    Path(__file__).resolve().parents[3] / "fixtures" / "gaussian" / "opt_freq_minimal_request.json"
)

FORBIDDEN_OUTPUT_FIELDS = {
    "run_handle",
    "remote_submit_receipt",
    "accepted_claim",
    "scientific_conclusion",
    "capability_promoted",
    "final_success",
}


def _fixture() -> dict:
    return json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))


def test_compile_gaussian_route_preview_returns_local_preview_without_forbidden_outputs() -> None:
    preview = compile_gaussian_route_preview(GaussianRoutePreviewRequest(**_fixture()))

    assert isinstance(preview, GaussianRoutePreview)
    assert preview.preview_id == "gaussian-route.opt-freq.fixture.preview"
    assert preview.method_ref == "method.gaussian.b3lyp.fixture"
    assert preview.basis_ref == "basis.6-31g-star.fixture"
    assert preview.job_type == "opt_freq"
    assert preview.route_lines == [
        "# method.gaussian.b3lyp.fixture/basis.6-31g-star.fixture opt freq"
    ]
    assert preview.qualification_ceiling == "fixture_validated_only"
    assert preview.side_effect_level == "P0"
    assert preview.remote_submit_permitted is False
    assert FORBIDDEN_OUTPUT_FIELDS.isdisjoint(preview.model_dump())


def test_gaussian_route_preview_requires_research_decision_ref() -> None:
    payload = _fixture() | {"research_decision_package_ref": " "}

    with pytest.raises(ValidationError, match="research_decision_package_ref"):
        GaussianRoutePreviewRequest(**payload)


def test_gaussian_route_preview_rejects_unknown_job_type() -> None:
    payload = _fixture() | {"job_type": "unsupported_job"}

    with pytest.raises(ValidationError, match="job_type"):
        GaussianRoutePreviewRequest(**payload)


@pytest.mark.parametrize(
    ("job_type", "keywords"),
    [
        ("irc", "irc=(calcfc,forward,reverse)"),
        ("ts", "opt=(ts,calcfc,noeigentest) freq"),
    ],
)
def test_gaussian_route_preview_supports_mechanism_task_families(
    job_type: str,
    keywords: str,
) -> None:
    payload = _fixture() | {
        "request_id": f"gaussian-route.{job_type}.fixture",
        "job_type": job_type,
    }

    preview = compile_gaussian_route_preview(GaussianRoutePreviewRequest(**payload))

    assert preview.job_type == job_type
    assert preview.route_lines == [
        f"# method.gaussian.b3lyp.fixture/basis.6-31g-star.fixture {keywords}"
    ]
