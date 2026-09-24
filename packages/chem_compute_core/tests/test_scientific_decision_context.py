import pytest
from chem_compute_core.contracts import (
    EngineFamily,
    ScientificDecisionBinding,
    ScientificDecisionConsumption,
    ScientificDecisionContext,
    scientific_decision_content_sha256,
)
from pydantic import ValidationError


def _context(**updates: object) -> ScientificDecisionContext:
    decisions = _decision_payloads()
    payload = {
        "research_decision_package_ref": "rdp-1",
        "method_decision_ref": "method-1",
        "modeling_decision_ref": "model-1",
        "parameter_decision_set_refs": ("params-1",),
        "research_decision_package_version": 1,
        "research_decision_package_sha256": scientific_decision_content_sha256(
            "research_decision_package", "rdp-1", 1, decisions["research_decision_package"]
        ),
        "method_decision_version": 1,
        "method_decision_sha256": scientific_decision_content_sha256(
            "method_decision", "method-1", 1, decisions["method_decision"]
        ),
        "modeling_decision_version": 2,
        "modeling_decision_sha256": scientific_decision_content_sha256(
            "modeling_decision", "model-1", 2, decisions["modeling_decision"]
        ),
        "parameter_decision_set_versions": (1,),
        "parameter_decision_set_sha256": (
            scientific_decision_content_sha256(
                "parameter_decision_set", "params-1", 1, decisions["parameter_decision_set"]
            ),
        ),
        "task_graph_ref": "graph-1",
        "task_center_admission_ref": "admission-1",
        "state_center_snapshot_ref": "snapshot-1",
        "state_center_snapshot_sha256": "e" * 64,
    }
    payload.update(updates)
    return ScientificDecisionContext.model_validate(payload)


def test_context_is_frozen_and_carries_all_decisions():
    context = _context()
    assert context.parameter_decision_set_refs == ("params-1",)
    with pytest.raises(ValidationError):
        context.task_graph_ref = "other"  # type: ignore[misc]


def test_context_rejects_missing_decision_binding():
    with pytest.raises(ValidationError):
        _context(parameter_decision_set_versions=(1, 2))


def test_context_validates_engine_bindings():
    context = _context()
    context.validate_engine_bindings(
        research_decision_package_ref="rdp-1",
        method_decision_ref="method-1",
        modeling_decision_ref="model-1",
        parameter_decision_set_refs=["params-1"],
        task_graph_ref="graph-1",
    )


@pytest.mark.parametrize(
    ("field", "value"),
    [("task_graph_ref", "graph-2"), ("parameter_decision_set_refs", ["params-2"])],
)
def test_context_rejects_engine_binding_drift(field: str, value: object):
    context = _context()
    bindings = {
        "research_decision_package_ref": "rdp-1",
        "method_decision_ref": "method-1",
        "modeling_decision_ref": "model-1",
        "parameter_decision_set_refs": ["params-1"],
        "task_graph_ref": "graph-1",
    }
    bindings[field] = value
    with pytest.raises(ValueError, match="decision_context"):
        context.validate_engine_bindings(**bindings)


def _binding(kind: str, ref: str, version: int, _digest: str, payload: dict[str, object]):
    return ScientificDecisionBinding(
        decision_kind=kind,
        decision_ref=ref,
        version=version,
        content_sha256=scientific_decision_content_sha256(kind, ref, version, payload),
        payload=payload,
    )


def _decision_payloads() -> dict[str, dict[str, object]]:
    return {
        "research_decision_package": {
            "research_decision_package_id": "rdp-1",
            "method_decision_ref": "method-1",
            "modeling_decision_ref": "model-1",
            "parameter_decision_set_refs": ["params-1"],
        },
        "method_decision": {
            "method_decision_id": "method-1",
            "selected_workflow_ref": "workflow-1",
            "method_profile_ref": "vasp.profile.v1",
        },
        "modeling_decision": {
            "modeling_decision_id": "model-1",
            "selected_workflow_ref": "workflow-1",
        },
        "parameter_decision_set": {
            "parameter_decision_set_id": "params-1",
            "selected_workflow_ref": "workflow-1",
            "domain": "vasp",
        },
    }


def _consumption(*, parameter_values: dict[str, object] | None = None):
    payloads = _decision_payloads()
    if parameter_values is not None:
        payloads["parameter_decision_set"]["parameter_values"] = parameter_values
    return ScientificDecisionConsumption.issue(
        research_decision_package=_binding(
            "research_decision_package", "rdp-1", 1, "", payloads["research_decision_package"]
        ),
        method_decision=_binding("method_decision", "method-1", 1, "", payloads["method_decision"]),
        modeling_decision=_binding(
            "modeling_decision", "model-1", 2, "", payloads["modeling_decision"]
        ),
        parameter_decision_sets=(
            _binding(
                "parameter_decision_set", "params-1", 1, "", payloads["parameter_decision_set"]
            ),
        ),
    )


def test_decision_consumption_binds_three_decisions_to_rdp_and_context():
    context = _context()
    consumption = _consumption()
    bound_context = context.model_copy(update={"decision_consumption": consumption})
    assert bound_context.require_decision_consumption(EngineFamily.VASP) is consumption


def test_decision_binding_rejects_a_forged_content_hash():
    payload = _decision_payloads()["method_decision"]
    with pytest.raises(ValidationError, match="content hash mismatch"):
        ScientificDecisionBinding(
            decision_kind="method_decision",
            decision_ref="method-1",
            version=1,
            content_sha256="0" * 64,
            payload=payload,
        )


def test_decision_consumption_revalidates_nested_payload_mutation():
    context = _context()
    consumption = _consumption()
    consumption.method_decision.payload["method_profile_ref"] = "forged.profile.v1"
    with pytest.raises(ValidationError, match="content hash mismatch"):
        context.model_copy(
            update={"decision_consumption": consumption}
        ).require_decision_consumption(EngineFamily.VASP)


def test_decision_consumption_rejects_context_hash_drift():
    context = _context()
    consumption = _consumption()
    with pytest.raises(ValueError, match="version/hash"):
        context.model_copy(
            update={
                "decision_consumption": consumption,
                "method_decision_sha256": "f" * 64,
            }
        ).require_decision_consumption(EngineFamily.VASP)


def test_decision_consumption_exposes_authoritative_engine_parameters():
    consumption = _consumption(parameter_values={"incar.ENCUT": 520})
    assert consumption.parameter_values_for_engine(EngineFamily.VASP) == {"incar.ENCUT": 520}
