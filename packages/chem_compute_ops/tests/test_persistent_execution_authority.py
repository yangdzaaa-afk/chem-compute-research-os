from __future__ import annotations

from types import SimpleNamespace

import pytest
from chem_compute_core.contracts import scientific_decision_content_sha256
from chem_compute_ops.persistent_task_authority import (
    PersistentExecutionAuthorityModels,
    PersistentExecutionAuthorityResolver,
    PersistentTaskAuthorityIntegrityError,
    authority_snapshot_ref,
)


class _DecisionResolver:
    def __init__(self, store: object, package_id: str = "rdp-1") -> None:
        self.store = store
        self.calls = 0
        self.package_id = package_id

    def resolve_decision_bundle(self, **kwargs: object) -> dict[str, object]:
        self.calls += 1
        payloads = _decision_payloads()
        hashes = _decision_hashes(payloads)
        record = SimpleNamespace(
            decision_ref=kwargs["research_decision_package_ref"],
            version=kwargs["research_decision_package_version"],
            content_sha256=hashes["research_decision_package"],
            payload=payloads["research_decision_package"],
        )
        model = SimpleNamespace(
            model_dump=lambda **dump_kwargs: {"research_decision_package_id": self.package_id}
        )
        return {
            "research_decision_package": {"record": record, "model": model},
            "method_decision": {
                "record": SimpleNamespace(
                    decision_ref="method-1",
                    version=1,
                    content_sha256=hashes["method_decision"],
                    payload=payloads["method_decision"],
                )
            },
            "modeling_decision": {
                "record": SimpleNamespace(
                    decision_ref="model-1",
                    version=1,
                    content_sha256=hashes["modeling_decision"],
                    payload=payloads["modeling_decision"],
                )
            },
            "parameter_decision_sets": [
                {
                    "record": SimpleNamespace(
                        decision_ref="params-1",
                        version=1,
                        content_sha256=hashes["parameter_decision_set"],
                        payload=payloads["parameter_decision_set"],
                    )
                }
            ],
            "decisions": kwargs,
        }


class _TaskAuthority:
    def __init__(self, store: object, snapshot: object) -> None:
        self.store = store
        self.snapshot = snapshot

    def read_authority_snapshot(self, admission_id: str, **kwargs: object) -> object:
        assert admission_id == self.snapshot.admission.admission_id
        return self.snapshot


def _context(snapshot_ref: str, digest: str) -> dict[str, object]:
    hashes = _decision_hashes(_decision_payloads())
    return {
        "research_decision_package_ref": "rdp-1",
        "research_decision_package_version": 1,
        "research_decision_package_sha256": hashes["research_decision_package"],
        "method_decision_ref": "method-1",
        "method_decision_version": 1,
        "method_decision_sha256": hashes["method_decision"],
        "modeling_decision_ref": "model-1",
        "modeling_decision_version": 1,
        "modeling_decision_sha256": hashes["modeling_decision"],
        "parameter_decision_set_refs": ["params-1"],
        "parameter_decision_set_versions": [1],
        "parameter_decision_set_sha256": [hashes["parameter_decision_set"]],
        "task_graph_ref": "graph-1",
        "task_node_ref": "node-1",
        "task_center_admission_ref": "admission-1",
        "state_center_snapshot_ref": snapshot_ref,
        "state_center_snapshot_sha256": digest,
    }


def _resolver() -> tuple[PersistentExecutionAuthorityResolver, object]:
    store = object()
    hashes = _decision_hashes(_decision_payloads())
    snapshot = SimpleNamespace(
        admission=SimpleNamespace(
            admission_id="admission-1",
            research_decision_package_ref="rdp-1",
            task_node_refs=["node-1"],
            authorization_ticket_refs=["ticket-1"],
        ),
        research_decision_package=SimpleNamespace(
            model_dump=lambda **kwargs: {"research_decision_package_id": "rdp-1"}
        ),
        task_graph=SimpleNamespace(
            model_dump=lambda **kwargs: {
                "task_graph_id": "graph-1",
                "decision_authority_source": "durable_authority",
                "research_decision_package_version": 1,
                "research_decision_package_sha256": hashes["research_decision_package"],
                "method_decision_ref": "method-1",
                "method_decision_version": 1,
                "method_decision_sha256": hashes["method_decision"],
                "modeling_decision_ref": "model-1",
                "modeling_decision_version": 1,
                "modeling_decision_sha256": hashes["modeling_decision"],
                "parameter_decision_set_refs": ["params-1"],
                "parameter_decision_set_versions": [1],
                "parameter_decision_set_sha256": [hashes["parameter_decision_set"]],
                "nodes": [
                    {
                        "node_id": "node-1",
                        "is_executable": True,
                        "research_decision_package_ref": "rdp-1",
                        "method_decision_ref": "method-1",
                        "modeling_decision_ref": "model-1",
                        "parameter_decision_set_refs": ["params-1"],
                    }
                ],
            }
        ),
        revision=3,
        payload_sha256="e" * 64,
    )
    return (
        PersistentExecutionAuthorityResolver(
            decision_resolver=_DecisionResolver(store),
            task_authority=_TaskAuthority(store, snapshot),
            models=_authority_models(),
        ),
        snapshot,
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


def _decision_hashes(payloads: dict[str, dict[str, object]]) -> dict[str, str]:
    identity_fields = {
        "research_decision_package": "research_decision_package_id",
        "method_decision": "method_decision_id",
        "modeling_decision": "modeling_decision_id",
        "parameter_decision_set": "parameter_decision_set_id",
    }
    return {
        kind: scientific_decision_content_sha256(kind, payload[identity_fields[kind]], 1, payload)
        for kind, payload in payloads.items()
    }


def test_snapshot_reference_is_stable() -> None:
    assert authority_snapshot_ref("admission-1", 3) == "research_task_authority:admission-1:r3"


def test_composite_resolver_binds_decisions_and_state_snapshot() -> None:
    resolver, snapshot = _resolver()
    context = _context(
        authority_snapshot_ref(snapshot.admission.admission_id, snapshot.revision),
        snapshot.payload_sha256,
    )
    receipt = resolver.resolve_execution_context(context)
    assert receipt["task_center_admission_ref"] == "admission-1"
    assert receipt["authorization_ticket_refs"] == ["ticket-1"]
    assert receipt["state_center_snapshot_sha256"] == "e" * 64


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("method_decision_version", 2),
        ("method_decision_sha256", "f" * 64),
        ("parameter_decision_set_sha256", ["f" * 64]),
    ],
)
def test_composite_resolver_rejects_task_graph_decision_authority_drift(
    field: str,
    value: object,
) -> None:
    resolver, snapshot = _resolver()
    graph_payload = snapshot.task_graph.model_dump
    graph = graph_payload()
    graph[field] = value
    snapshot.task_graph = SimpleNamespace(model_dump=lambda **kwargs: graph)
    context = _context(
        authority_snapshot_ref(snapshot.admission.admission_id, snapshot.revision),
        snapshot.payload_sha256,
    )

    with pytest.raises(PersistentTaskAuthorityIntegrityError, match="does not match"):
        resolver.resolve_execution_context(context)


@pytest.mark.parametrize(
    ("node", "match"),
    [
        (None, "task node is missing from durable TaskGraph"),
        (
            {
                "node_id": "node-1",
                "is_executable": False,
                "research_decision_package_ref": "rdp-1",
                "method_decision_ref": "method-1",
                "modeling_decision_ref": "model-1",
                "parameter_decision_set_refs": ["params-1"],
            },
            "must be executable",
        ),
        (
            {
                "node_id": "node-1",
                "is_executable": True,
                "research_decision_package_ref": "rdp-1",
                "method_decision_ref": "method-1",
                "modeling_decision_ref": "model-other",
                "parameter_decision_set_refs": ["params-1"],
            },
            "task node decision bindings do not match",
        ),
    ],
)
def test_composite_resolver_rejects_invalid_task_node(
    node: dict[str, object] | None,
    match: str,
) -> None:
    resolver, snapshot = _resolver()
    graph = snapshot.task_graph.model_dump()
    graph["nodes"] = [] if node is None else [node]
    snapshot.task_graph = SimpleNamespace(model_dump=lambda **kwargs: graph)
    context = _context(
        authority_snapshot_ref(snapshot.admission.admission_id, snapshot.revision),
        snapshot.payload_sha256,
    )

    with pytest.raises(PersistentTaskAuthorityIntegrityError, match=match):
        resolver.resolve_execution_context(context)


def test_composite_resolver_rejects_fixture_projection_bindings() -> None:
    resolver, snapshot = _resolver()
    graph = snapshot.task_graph.model_dump()
    graph["decision_authority_source"] = "fixture_projection"
    snapshot.task_graph = SimpleNamespace(model_dump=lambda **kwargs: graph)
    context = _context(
        authority_snapshot_ref(snapshot.admission.admission_id, snapshot.revision),
        snapshot.payload_sha256,
    )

    with pytest.raises(
        PersistentTaskAuthorityIntegrityError,
        match="fixture projections",
    ):
        resolver.resolve_execution_context(context)


@pytest.mark.parametrize("field", ["state_center_snapshot_ref", "state_center_snapshot_sha256"])
def test_composite_resolver_rejects_state_binding_drift(field: str) -> None:
    resolver, snapshot = _resolver()
    context = _context(
        authority_snapshot_ref(snapshot.admission.admission_id, snapshot.revision),
        snapshot.payload_sha256,
    )
    context[field] = "f" * 64 if field.endswith("sha256") else "wrong"
    with pytest.raises(PersistentTaskAuthorityIntegrityError):
        resolver.resolve_execution_context(context)


def test_composite_resolver_rejects_snapshot_package_content_drift() -> None:
    store = object()
    hashes = _decision_hashes(_decision_payloads())
    snapshot = SimpleNamespace(
        admission=SimpleNamespace(
            admission_id="admission-1",
            research_decision_package_ref="rdp-1",
            task_node_refs=["node-1"],
        ),
        research_decision_package=SimpleNamespace(
            model_dump=lambda **kwargs: {"research_decision_package_id": "rdp-1"}
        ),
        task_graph=SimpleNamespace(
            model_dump=lambda **kwargs: {
                "task_graph_id": "graph-1",
                "decision_authority_source": "durable_authority",
                "research_decision_package_version": 1,
                "research_decision_package_sha256": hashes["research_decision_package"],
                "method_decision_ref": "method-1",
                "method_decision_version": 1,
                "method_decision_sha256": hashes["method_decision"],
                "modeling_decision_ref": "model-1",
                "modeling_decision_version": 1,
                "modeling_decision_sha256": hashes["modeling_decision"],
                "parameter_decision_set_refs": ["params-1"],
                "parameter_decision_set_versions": [1],
                "parameter_decision_set_sha256": [hashes["parameter_decision_set"]],
                "nodes": [
                    {
                        "node_id": "node-1",
                        "is_executable": True,
                        "research_decision_package_ref": "rdp-1",
                        "method_decision_ref": "method-1",
                        "modeling_decision_ref": "model-1",
                        "parameter_decision_set_refs": ["params-1"],
                    }
                ],
            }
        ),
        revision=3,
        payload_sha256="e" * 64,
    )
    resolver = PersistentExecutionAuthorityResolver(
        decision_resolver=_DecisionResolver(store, package_id="rdp-drift"),
        task_authority=_TaskAuthority(store, snapshot),
        models=_authority_models(),
    )
    with pytest.raises(PersistentTaskAuthorityIntegrityError, match="package content"):
        resolver.resolve_execution_context(
            _context(
                authority_snapshot_ref("admission-1", 3),
                "e" * 64,
            )
        )


def test_composite_resolver_rejects_split_store() -> None:
    with pytest.raises(ValueError, match="same durable state store"):
        PersistentExecutionAuthorityResolver(
            decision_resolver=_DecisionResolver(object()),
            task_authority=_TaskAuthority(object(), object()),
            models=_authority_models(),
        )


def _authority_models() -> PersistentExecutionAuthorityModels:
    from chem_compute_campaign.research_decision import (
        CampaignSpecModel,
        MethodDecisionModel,
        ModelingDecisionModel,
        ParameterDecisionSetModel,
        ResearchDecisionPackageModel,
    )
    from chem_compute_campaign.task_graph import ResearchDecisionTaskGraphModel

    return PersistentExecutionAuthorityModels(
        research_decision_package=ResearchDecisionPackageModel,
        method_decision=MethodDecisionModel,
        modeling_decision=ModelingDecisionModel,
        parameter_decision_set=ParameterDecisionSetModel,
        campaign_spec=CampaignSpecModel,
        task_graph=ResearchDecisionTaskGraphModel,
    )
