from __future__ import annotations

import asyncio
import importlib.util
from pathlib import Path

import pytest
from chem_compute_core.contracts import CanonicalExecutionContext, DomainRef
from chem_compute_core.execution_lifecycle import (
    ExecutionActionKind,
    ExecutionAttemptRecord,
    ExecutionLifecycleStage,
)
from pydantic import ValidationError


@pytest.fixture
def authority_module():
    source = Path(__file__).resolve().parents[3] / "tools" / "mcp" / "execution_authority.py"
    spec = importlib.util.spec_from_file_location("test_execution_attempt_scope_authority", source)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _attempt(label: str) -> ExecutionAttemptRecord:
    def ref(name: str, kind: str) -> DomainRef:
        return DomainRef(ref_id=f"{label}.{name}", ref_type=kind)

    context = CanonicalExecutionContext.issue(
        research_decision_package_ref=ref("rdp", "research_decision_package"),
        task_graph_ref=ref("graph", "task_graph"),
        task_ref=ref("task", "domain_task_plan"),
        submission_request_ref=ref("submission", "submission_request"),
        run_ref=ref("run", "run"),
    )
    return ExecutionAttemptRecord.issue(
        attempt_ref=ref("attempt", "execution_attempt"),
        action_id=f"{label}.collect",
        action_kind=ExecutionActionKind.COLLECT,
        action_name="chem_compute_real_run_collect",
        attempt_number=1,
        task_graph_ref=context.task_graph_ref,
        task_node_ref=ref("node", "task_node"),
        task_ref=context.task_ref,
        decision_package_ref=context.research_decision_package_ref,
        authority_snapshot_ref=f"{label}.snapshot",
        authority_snapshot_sha256="1" * 64,
        authorization_ref=ref("authorization", "authorization_ticket"),
        input_refs=(ref("input", "artifact"),),
        input_sha256="2" * 64,
        previous_stage=ExecutionLifecycleStage.OBSERVED,
        stage=ExecutionLifecycleStage.COLLECTED,
        run_ref=context.run_ref,
        artifact_refs=(ref("output", "artifact"),),
        canonical_execution_context=context,
        canonical_execution_chain=context.bind_run(context.run_ref),
        idempotency_key=f"{label}.collect",
    )


def test_execution_attempt_scope_restores_nested_and_empty_scopes(authority_module) -> None:
    first, second = _attempt("first"), _attempt("second")
    assert authority_module.active_execution_attempt() is None
    with authority_module.execution_attempt_scope(first):
        assert authority_module.active_execution_attempt() == first
        with authority_module.execution_attempt_scope(second):
            assert authority_module.active_execution_attempt() == second
            with authority_module.execution_attempt_scope(None):
                assert authority_module.active_execution_attempt() is None
            assert authority_module.active_execution_attempt() == second
        assert authority_module.active_execution_attempt() == first
    assert authority_module.active_execution_attempt() is None


def test_execution_attempt_scope_restores_after_handler_exception(authority_module) -> None:
    first = _attempt("first")
    with authority_module.execution_attempt_scope(first):
        with (
            pytest.raises(RuntimeError, match="handler failed"),
            authority_module.execution_attempt_scope(_attempt("second")),
        ):
            raise RuntimeError("handler failed")
        assert authority_module.active_execution_attempt() == first
    assert authority_module.active_execution_attempt() is None


def test_execution_attempt_scope_snapshots_input_and_every_read(authority_module) -> None:
    attempt = _attempt("first")
    expected = attempt.model_dump(mode="python")
    with authority_module.execution_attempt_scope(attempt):
        attempt.task_ref.ref_id = "caller-mutated-task"
        attempt.artifact_refs[0].ref_id = "caller-mutated-artifact"
        attempt.canonical_execution_context.submission_request_ref.ref_id = "caller-mutated-submit"
        attempt.canonical_execution_chain.run_ref.ref_id = "caller-mutated-run"
        observed = authority_module.active_execution_attempt()
        assert observed.model_dump(mode="python") == expected
        observed.input_refs[0].ref_id = "consumer-mutated-input"
        observed.canonical_execution_chain.task_ref.ref_id = "consumer-mutated-task"
        assert authority_module.active_execution_attempt().model_dump(mode="python") == expected
        assert authority_module.active_execution_attempt() is not observed
    assert authority_module.active_execution_attempt() is None


@pytest.mark.parametrize("field_name", ["action_name", "input_sha256", "payload_sha256"])
def test_execution_attempt_scope_revalidates_copied_records(authority_module, field_name) -> None:
    first = _attempt("first")
    invalid = _attempt("invalid").model_copy(update={field_name: "changed-without-rehash"})
    with authority_module.execution_attempt_scope(first):
        with pytest.raises(ValidationError), authority_module.execution_attempt_scope(invalid):
            pytest.fail("invalid execution attempt entered handler scope")
        assert authority_module.active_execution_attempt() == first
    assert authority_module.active_execution_attempt() is None


def test_execution_attempt_scope_rejects_untyped_caller_payload(authority_module) -> None:
    with (
        pytest.raises(TypeError, match="ExecutionAttemptRecord"),
        authority_module.execution_attempt_scope(_attempt("first").model_dump()),
    ):
        pytest.fail("untyped execution attempt entered handler scope")
    assert authority_module.active_execution_attempt() is None


def test_execution_attempt_scope_isolates_async_handlers(authority_module) -> None:
    first, second, parent = _attempt("first"), _attempt("second"), _attempt("parent")

    async def concurrent_handlers() -> None:
        entered = [asyncio.Event(), asyncio.Event()]

        async def handler(index: int, attempt: ExecutionAttemptRecord) -> None:
            assert authority_module.active_execution_attempt() == parent
            with authority_module.execution_attempt_scope(attempt):
                entered[index].set()
                await entered[1 - index].wait()
                await asyncio.sleep(0)
                assert authority_module.active_execution_attempt() == attempt
            assert authority_module.active_execution_attempt() == parent

        with authority_module.execution_attempt_scope(parent):
            await asyncio.gather(handler(0, first), handler(1, second))
            assert authority_module.active_execution_attempt() == parent
        assert authority_module.active_execution_attempt() is None

    asyncio.run(concurrent_handlers())
