"""Reject contradictory collection declarations before durable lifecycle writes."""

from __future__ import annotations

import pytest
from _mcp_router_helpers import load_mcp_module
from chem_compute_core.execution_lifecycle import ExecutionActionKind
from test_canonical_parser_mcp import (
    _collected_identities,
)
from test_canonical_parser_mcp import (
    canonical_case as canonical_case,
)


def _collect_state(case) -> dict:
    current = case.attempt
    return {
        "current": current,
        "binding": dict(case.binding),
        "action_kind": ExecutionActionKind.COLLECT,
        "canonical_tool": "chem_compute_real_run_collect",
        "history_revision": len(
            case.authority.read_execution_attempt_history(current.attempt_ref.ref_id)
        ),
        "task_authority": case.authority,
        "base": {
            field: getattr(current, field)
            for field in (
                "attempt_ref",
                "action_id",
                "attempt_number",
                "task_graph_ref",
                "task_node_ref",
                "task_ref",
                "decision_package_ref",
                "authority_snapshot_ref",
                "authority_snapshot_sha256",
                "authorization_ref",
                "input_refs",
                "input_sha256",
                "idempotency_key",
            )
        },
    }


def _collect_payload(case) -> dict:
    identities = _collected_identities(case.sources)
    declaration = {
        "run_ref": case.attempt.run_ref.model_dump(mode="json"),
        "artifact_refs": [item.artifact_ref.model_dump(mode="json") for item in identities],
    }
    return {
        "status": "ok",
        **declaration,
        "result": dict(declaration),
        "collected_artifacts": [item.model_dump(mode="json") for item in identities],
    }


@pytest.mark.parametrize("location", ("binding", "payload", "result"))
@pytest.mark.parametrize("field", ("artifact_refs", "run_ref"))
@pytest.mark.parametrize("corruption", ("conflict", "empty", "malformed"))
def test_collect_rejects_every_conflicting_identity_declaration(
    canonical_case, location: str, field: str, corruption: str
) -> None:
    case = canonical_case("gaussian", stop_at_observed=True)
    state = _collect_state(case)
    payload = _collect_payload(case)
    declaration = (
        state["binding"]
        if location == "binding"
        else payload["result"]
        if location == "result"
        else payload
    )
    if corruption == "conflict":
        declaration[field] = (
            [{"ref_id": "artifact.conflicting", "ref_type": "artifact"}]
            if field == "artifact_refs"
            else {"ref_id": "run.conflicting", "ref_type": "run"}
        )
    elif corruption == "empty":
        declaration[field] = [] if field == "artifact_refs" else ""
    else:
        declaration[field] = {"unexpected": "not-a-reference"}
    history_before = case.authority.read_execution_attempt_history(case.attempt.attempt_ref.ref_id)

    with pytest.raises(ValueError):
        load_mcp_module("mcp_lifecycle_binding")._record_execution_lifecycle(state, payload=payload)

    assert (
        case.authority.read_execution_attempt_history(case.attempt.attempt_ref.ref_id)
        == history_before
    )


def test_parse_cannot_add_missing_collection_facts_after_collection(canonical_case) -> None:
    case = canonical_case("gaussian", collected_binding=False)
    state = _collect_state(case)
    state["action_kind"] = ExecutionActionKind.PARSE
    state["canonical_tool"] = "chem_compute_real_run_parse"
    history_before = case.authority.read_execution_attempt_history(case.attempt.attempt_ref.ref_id)

    with pytest.raises(ValueError, match="only be issued by collection"):
        load_mcp_module("mcp_lifecycle_binding")._record_execution_lifecycle(
            state, payload=_collect_payload(case)
        )

    assert (
        case.authority.read_execution_attempt_history(case.attempt.attempt_ref.ref_id)
        == history_before
    )
