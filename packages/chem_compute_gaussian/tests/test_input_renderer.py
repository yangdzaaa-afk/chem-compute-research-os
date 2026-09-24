from typing import Any

import pytest
from pydantic import ValidationError

from chem_compute_core import (
    ScientificDecisionBinding,
    ScientificDecisionConsumption,
    ScientificDecisionContext,
    scientific_decision_content_sha256,
)
from chem_compute_gaussian import (
    GaussianGjfRenderingRequest,
    GaussianResourceDirective,
    render_gaussian_gjf_preview,
)


def _resolved_decision_binding(**fields: Any) -> ScientificDecisionBinding:
    fields["content_sha256"] = scientific_decision_content_sha256(
        fields["decision_kind"],
        fields["decision_ref"],
        fields["version"],
        fields["payload"],
    )
    return ScientificDecisionBinding(**fields)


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


def _decision_context() -> ScientificDecisionContext:
    consumption = ScientificDecisionConsumption.issue(
        research_decision_package=_resolved_decision_binding(
            decision_kind="research_decision_package",
            decision_ref="rdp.gaussian.fixture",
            version=1,
            content_sha256="a" * 64,
            payload={
                "research_decision_package_id": "rdp.gaussian.fixture",
                "method_decision_ref": "method.gaussian.fixture",
                "modeling_decision_ref": "modeling.gaussian.fixture",
                "parameter_decision_set_refs": ["params.gaussian.fixture"],
            },
        ),
        method_decision=_resolved_decision_binding(
            decision_kind="method_decision",
            decision_ref="method.gaussian.fixture",
            version=1,
            content_sha256="b" * 64,
            payload={
                "method_decision_id": "method.gaussian.fixture",
                "selected_workflow_ref": "workflow.gaussian.fixture",
                "method_profile_ref": "gaussian.fixture.profile",
            },
        ),
        modeling_decision=_resolved_decision_binding(
            decision_kind="modeling_decision",
            decision_ref="modeling.gaussian.fixture",
            version=1,
            content_sha256="c" * 64,
            payload={
                "modeling_decision_id": "modeling.gaussian.fixture",
                "selected_workflow_ref": "workflow.gaussian.fixture",
            },
        ),
        parameter_decision_sets=(
            _resolved_decision_binding(
                decision_kind="parameter_decision_set",
                decision_ref="params.gaussian.fixture",
                version=1,
                content_sha256="d" * 64,
                payload={
                    "parameter_decision_set_id": "params.gaussian.fixture",
                    "selected_workflow_ref": "workflow.gaussian.fixture",
                    "domain": "gaussian",
                    "parameter_values": {
                        "gaussian.method_spec": "B3LYP",
                        "gaussian.basis_spec": "6-31G(d)",
                        "gaussian.solvent_model": "SMD,Solvent=Water",
                        "gaussian.job_keywords": ["opt", "freq"],
                    },
                },
            ),
        ),
    )
    return ScientificDecisionContext(
        research_decision_package_ref="rdp.gaussian.fixture",
        research_decision_package_version=1,
        research_decision_package_sha256=consumption.research_decision_package.content_sha256,
        method_decision_ref="method.gaussian.fixture",
        method_decision_version=1,
        method_decision_sha256=consumption.method_decision.content_sha256,
        modeling_decision_ref="modeling.gaussian.fixture",
        modeling_decision_version=1,
        modeling_decision_sha256=consumption.modeling_decision.content_sha256,
        parameter_decision_set_refs=("params.gaussian.fixture",),
        parameter_decision_set_versions=(1,),
        parameter_decision_set_sha256=tuple(
            item.content_sha256 for item in consumption.parameter_decision_sets
        ),
        task_graph_ref="graph.gaussian.fixture",
        task_center_admission_ref="admission.gaussian.fixture",
        state_center_snapshot_ref="snapshot.gaussian.fixture",
        state_center_snapshot_sha256="e" * 64,
        decision_consumption=consumption,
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


def test_gaussian_gjf_renderer_binds_exact_bytes_to_decisions() -> None:
    request = _request().model_copy(
        update={
            "research_decision_package_ref": "rdp.gaussian.fixture",
            "method_decision_ref": "method.gaussian.fixture",
            "modeling_decision_ref": "modeling.gaussian.fixture",
            "parameter_decision_set_refs": ["params.gaussian.fixture"],
            "decision_context": _decision_context(),
        }
    )

    receipt = render_gaussian_gjf_preview(request)

    assert receipt.decision_bound_input_manifest is not None
    file_binding = receipt.decision_bound_input_manifest.files[0]
    assert file_binding.relative_path == "input.gjf"
    assert file_binding.byte_length == len(receipt.gjf_text.encode("utf-8"))
    assert file_binding.content_sha256 == receipt.compiled_bytes_sha256


def test_gaussian_gjf_renderer_rejects_authoritative_parameter_drift() -> None:
    request = _request().model_copy(
        update={
            "research_decision_package_ref": "rdp.gaussian.fixture",
            "method_decision_ref": "method.gaussian.fixture",
            "modeling_decision_ref": "modeling.gaussian.fixture",
            "parameter_decision_set_refs": ["params.gaussian.fixture"],
            "decision_context": _decision_context(),
            "method_spec": "PBE0",
        }
    )

    with pytest.raises(ValidationError, match=r"gaussian\.method_spec"):
        GaussianGjfRenderingRequest.model_validate(request.model_dump(mode="python"))
