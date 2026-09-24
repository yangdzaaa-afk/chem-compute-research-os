import pytest
from chem_compute_core.contracts import (
    EngineFamily,
    ScientificDecisionBinding,
    ScientificDecisionConsumption,
    ScientificDecisionContext,
)
from pydantic import ValidationError


def _context(**updates: object) -> ScientificDecisionContext:
    payload = {
        "research_decision_package_ref": "rdp-1",
        "method_decision_ref": "method-1",
        "modeling_decision_ref": "model-1",
        "parameter_decision_set_refs": ("params-1",),
        "research_decision_package_version": 1,
        "research_decision_package_sha256": "a" * 64,
        "method_decision_version": 1,
        "method_decision_sha256": "b" * 64,
        "modeling_decision_version": 2,
        "modeling_decision_sha256": "c" * 64,
        "parameter_decision_set_versions": (1,),
        "parameter_decision_set_sha256": ("d" * 64,),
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


def _binding(kind: str, ref: str, version: int, digest: str, payload: dict[str, object]):
    return ScientificDecisionBinding(
        decision_kind=kind,
        decision_ref=ref,
        version=version,
        content_sha256=digest,
        payload=payload,
    )


def test_decision_consumption_binds_three_decisions_to_rdp_and_context():
    context = _context()
    consumption = ScientificDecisionConsumption.issue(
        research_decision_package=_binding(
            "research_decision_package",
            "rdp-1",
            1,
            "a" * 64,
            {
                "research_decision_package_id": "rdp-1",
                "method_decision_ref": "method-1",
                "modeling_decision_ref": "model-1",
                "parameter_decision_set_refs": ["params-1"],
            },
        ),
        method_decision=_binding(
            "method_decision",
            "method-1",
            1,
            "b" * 64,
            {"method_decision_id": "method-1", "selected_workflow_ref": "workflow-1", "method_profile_ref": "vasp.profile.v1"},
        ),
        modeling_decision=_binding(
            "modeling_decision",
            "model-1",
            2,
            "c" * 64,
            {"modeling_decision_id": "model-1", "selected_workflow_ref": "workflow-1"},
        ),
        parameter_decision_sets=(
            _binding(
                "parameter_decision_set",
                "params-1",
                1,
                "d" * 64,
                {
                    "parameter_decision_set_id": "params-1",
                    "selected_workflow_ref": "workflow-1",
                    "domain": "vasp",
                },
            ),
        ),
    )
    bound_context = context.model_copy(update={"decision_consumption": consumption})
    assert bound_context.require_decision_consumption(EngineFamily.VASP) is consumption


def test_decision_consumption_rejects_context_hash_drift():
    context = _context()
    consumption = ScientificDecisionConsumption.issue(
        research_decision_package=_binding("research_decision_package", "rdp-1", 1, "a" * 64, {"research_decision_package_id": "rdp-1", "method_decision_ref": "method-1", "modeling_decision_ref": "model-1", "parameter_decision_set_refs": ["params-1"]}),
        method_decision=_binding("method_decision", "method-1", 1, "b" * 64, {"method_decision_id": "method-1", "selected_workflow_ref": "workflow-1", "method_profile_ref": "vasp.profile.v1"}),
        modeling_decision=_binding("modeling_decision", "model-1", 2, "c" * 64, {"modeling_decision_id": "model-1", "selected_workflow_ref": "workflow-1"}),
        parameter_decision_sets=(_binding("parameter_decision_set", "params-1", 1, "d" * 64, {"parameter_decision_set_id": "params-1", "selected_workflow_ref": "workflow-1", "domain": "vasp"}),),
    )
    with pytest.raises(ValueError, match="version/hash"):
        context.model_copy(
            update={
                "decision_consumption": consumption,
                "method_decision_sha256": "f" * 64,
            }
        ).require_decision_consumption(EngineFamily.VASP)


def test_decision_consumption_exposes_authoritative_engine_parameters():
    context = _context()
    consumption = ScientificDecisionConsumption.issue(
        research_decision_package=_binding("research_decision_package", "rdp-1", 1, "a" * 64, {"research_decision_package_id": "rdp-1", "method_decision_ref": "method-1", "modeling_decision_ref": "model-1", "parameter_decision_set_refs": ["params-1"]}),
        method_decision=_binding("method_decision", "method-1", 1, "b" * 64, {"method_decision_id": "method-1", "selected_workflow_ref": "workflow-1", "method_profile_ref": "vasp.profile.v1"}),
        modeling_decision=_binding("modeling_decision", "model-1", 2, "c" * 64, {"modeling_decision_id": "model-1", "selected_workflow_ref": "workflow-1"}),
        parameter_decision_sets=(_binding("parameter_decision_set", "params-1", 1, "d" * 64, {"parameter_decision_set_id": "params-1", "selected_workflow_ref": "workflow-1", "domain": "vasp", "parameter_values": {"incar.ENCUT": 520}}),),
    )
    assert consumption.parameter_values_for_engine(EngineFamily.VASP) == {"incar.ENCUT": 520}
