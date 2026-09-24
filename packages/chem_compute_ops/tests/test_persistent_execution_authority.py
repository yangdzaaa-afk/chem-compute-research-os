from __future__ import annotations

from types import SimpleNamespace

import pytest
from chem_compute_ops.persistent_task_authority import (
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
        record = SimpleNamespace(
            decision_ref=kwargs["research_decision_package_ref"],
            version=kwargs["research_decision_package_version"],
            content_sha256=kwargs["research_decision_package_sha256"],
            payload={
                "research_decision_package_id": kwargs["research_decision_package_ref"],
                "method_decision_ref": "method-1",
                "modeling_decision_ref": "model-1",
                "parameter_decision_set_refs": ["params-1"],
            },
        )
        model = SimpleNamespace(
            model_dump=lambda **dump_kwargs: {
                "research_decision_package_id": self.package_id
            }
        )
        return {
            "research_decision_package": {"record": record, "model": model},
            "method_decision": {
                "record": SimpleNamespace(
                    decision_ref="method-1",
                    version=1,
                    content_sha256="b" * 64,
                    payload={
                        "method_decision_id": "method-1",
                        "selected_workflow_ref": "workflow-1",
                        "method_profile_ref": "vasp.profile.v1",
                    },
                )
            },
            "modeling_decision": {
                "record": SimpleNamespace(
                    decision_ref="model-1",
                    version=1,
                    content_sha256="c" * 64,
                    payload={
                        "modeling_decision_id": "model-1",
                        "selected_workflow_ref": "workflow-1",
                    },
                )
            },
            "parameter_decision_sets": [
                {
                    "record": SimpleNamespace(
                        decision_ref="params-1",
                        version=1,
                        content_sha256="d" * 64,
                        payload={
                            "parameter_decision_set_id": "params-1",
                            "selected_workflow_ref": "workflow-1",
                            "domain": "vasp",
                        },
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
    return {
        "research_decision_package_ref": "rdp-1",
        "research_decision_package_version": 1,
        "research_decision_package_sha256": "a" * 64,
        "method_decision_ref": "method-1",
        "method_decision_version": 1,
        "method_decision_sha256": "b" * 64,
        "modeling_decision_ref": "model-1",
        "modeling_decision_version": 1,
        "modeling_decision_sha256": "c" * 64,
        "parameter_decision_set_refs": ["params-1"],
        "parameter_decision_set_versions": [1],
        "parameter_decision_set_sha256": ["d" * 64],
        "task_graph_ref": "graph-1",
        "task_center_admission_ref": "admission-1",
        "state_center_snapshot_ref": snapshot_ref,
        "state_center_snapshot_sha256": digest,
    }


def _resolver() -> tuple[PersistentExecutionAuthorityResolver, object]:
    store = object()
    snapshot = SimpleNamespace(
        admission=SimpleNamespace(
            admission_id="admission-1",
            research_decision_package_ref="rdp-1",
        ),
        research_decision_package=SimpleNamespace(
            model_dump=lambda **kwargs: {"research_decision_package_id": "rdp-1"}
        ),
        task_graph=SimpleNamespace(
            model_dump=lambda **kwargs: {
                "task_graph_id": "graph-1",
                "decision_authority_source": "durable_authority",
                "research_decision_package_version": 1,
                "research_decision_package_sha256": "a" * 64,
                "method_decision_ref": "method-1",
                "method_decision_version": 1,
                "method_decision_sha256": "b" * 64,
                "modeling_decision_ref": "model-1",
                "modeling_decision_version": 1,
                "modeling_decision_sha256": "c" * 64,
                "parameter_decision_set_refs": ["params-1"],
                "parameter_decision_set_versions": [1],
                "parameter_decision_set_sha256": ["d" * 64],
            }
        ),
        revision=3,
        payload_sha256="e" * 64,
    )
    return (
        PersistentExecutionAuthorityResolver(
            decision_resolver=_DecisionResolver(store),
            task_authority=_TaskAuthority(store, snapshot),
        ),
        snapshot,
    )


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
    snapshot = SimpleNamespace(
        admission=SimpleNamespace(
            admission_id="admission-1",
            research_decision_package_ref="rdp-1",
        ),
        research_decision_package=SimpleNamespace(
            model_dump=lambda **kwargs: {"research_decision_package_id": "rdp-1"}
        ),
        task_graph=SimpleNamespace(
            model_dump=lambda **kwargs: {
                "task_graph_id": "graph-1",
                "decision_authority_source": "durable_authority",
                "research_decision_package_version": 1,
                "research_decision_package_sha256": "a" * 64,
                "method_decision_ref": "method-1",
                "method_decision_version": 1,
                "method_decision_sha256": "b" * 64,
                "modeling_decision_ref": "model-1",
                "modeling_decision_version": 1,
                "modeling_decision_sha256": "c" * 64,
                "parameter_decision_set_refs": ["params-1"],
                "parameter_decision_set_versions": [1],
                "parameter_decision_set_sha256": ["d" * 64],
            }
        ),
        revision=3,
        payload_sha256="e" * 64,
    )
    resolver = PersistentExecutionAuthorityResolver(
        decision_resolver=_DecisionResolver(store, package_id="rdp-drift"),
        task_authority=_TaskAuthority(store, snapshot),
    )
    with pytest.raises(
        PersistentTaskAuthorityIntegrityError, match="package content"
    ):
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
        )
