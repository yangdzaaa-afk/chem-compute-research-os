import pytest
from pydantic import ValidationError

from chem_compute_gaussian import (
    GaussianGjfRenderingRequest,
    GaussianResourceDirective,
    render_gaussian_gjf_preview,
)


def _request() -> GaussianGjfRenderingRequest:
    return GaussianGjfRenderingRequest(
        request_id="gaussian-gjf.explicit.fixture",
        input_preview_ref="gaussian-input-preview.explicit.fixture",
        method_profile_ref="gaussian.explicit.profile.v1@1.0.0",
        method_spec="B3LYP",
        basis_spec="6-31G(d)",
        job_keywords=["opt", "freq"],
        solvent_model="SMD,Solvent=Water",
        constraints=[],
        resource=GaussianResourceDirective(
            checkpoint_name="explicit.fixture.chk",
            memory_mb=2048,
            cpu_count=4,
        ),
        title="Explicit Gaussian fixture",
        charge=0,
        multiplicity=1,
        geometry_lines=["O 0.000000 0.000000 0.000000"],
    )


def test_gaussian_gjf_renderer_requires_explicit_profile_and_is_deterministic() -> None:
    first = render_gaussian_gjf_preview(_request())
    second = render_gaussian_gjf_preview(_request())

    assert first.gjf_text == second.gjf_text
    assert first.compiled_bytes_sha256 == second.compiled_bytes_sha256
    assert first.gjf_text.splitlines() == [
        "%chk=explicit.fixture.chk",
        "%mem=2048MB",
        "%nprocshared=4",
        "#p B3LYP/6-31G(d) opt freq scrf=(SMD,Solvent=Water)",
        "",
        "Explicit Gaussian fixture",
        "",
        "0 1",
        "O 0.000000 0.000000 0.000000",
    ]
    assert first.gjf_text.endswith("\n")
    assert first.writes_files is False
    assert first.remote_submit_permitted is False
    assert "scientific_conclusion" not in first.model_dump(mode="json")


def test_gaussian_gjf_renderer_rejects_missing_method_instead_of_defaulting() -> None:
    payload = _request().model_dump()
    payload["method_spec"] = " "

    with pytest.raises(ValidationError, match="method_spec"):
        GaussianGjfRenderingRequest.model_validate(payload)
