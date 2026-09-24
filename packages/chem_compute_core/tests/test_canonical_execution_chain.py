from __future__ import annotations

import pytest
from pydantic import ValidationError

from chem_compute_core import CanonicalExecutionChain, DomainRef


def _ref(ref_id: str, ref_type: str) -> DomainRef:
    return DomainRef(ref_id=ref_id, ref_type=ref_type)


def _chain() -> CanonicalExecutionChain:
    return CanonicalExecutionChain.issue(
        research_decision_package_ref=_ref("rdp-1", "research_decision_package"),
        task_graph_ref=_ref("graph-1", "task_graph"),
        task_ref=_ref("task-1", "calculation_task"),
        submission_request_ref=_ref("submit-1", "submission_request"),
        run_ref=_ref("run-1", "run"),
    )


def test_canonical_execution_chain_is_content_addressed_and_stageable() -> None:
    chain = _chain()
    assert chain.chain_id.startswith("execution-chain.")
    assert chain.parser_receipt_ref is None

    parsed = chain.with_stage(
        parser_receipt_ref=_ref("parser-1", "parser_receipt"),
    )
    qualified = parsed.with_stage(
        qualification_result_ref=_ref("qualification-1", "qualification_result"),
    )
    assert qualified.chain_id != chain.chain_id
    assert qualified.parser_receipt_ref == _ref("parser-1", "parser_receipt")
    assert qualified.qualification_result_ref == _ref(
        "qualification-1", "qualification_result"
    )
    assert CanonicalExecutionChain.model_validate(qualified.model_dump()) == qualified


@pytest.mark.parametrize(
    ("field_name", "ref_type"),
    (
        ("task_graph_ref", "run"),
        ("task_ref", "artifact"),
        ("submission_request_ref", "task_graph"),
        ("run_ref", "task_graph"),
    ),
)
def test_canonical_execution_chain_rejects_misbound_stage(
    field_name: str, ref_type: str
) -> None:
    payload = _chain().model_dump(mode="python")
    payload[field_name] = {"ref_id": "wrong", "ref_type": ref_type}
    with pytest.raises(ValidationError, match="must use one of"):
        CanonicalExecutionChain.model_validate(payload)


def test_canonical_execution_chain_rejects_tampered_id() -> None:
    payload = _chain().model_dump(mode="python")
    payload["chain_id"] = "execution-chain.tampered"
    with pytest.raises(ValidationError, match="id mismatch"):
        CanonicalExecutionChain.model_validate(payload)


def test_canonical_execution_chain_rejects_qualification_without_parser() -> None:
    with pytest.raises(ValueError, match="requires parser_receipt_ref"):
        CanonicalExecutionChain.issue(
            research_decision_package_ref=_ref("rdp-1", "research_decision_package"),
            task_graph_ref=_ref("graph-1", "task_graph"),
            task_ref=_ref("task-1", "calculation_task"),
            submission_request_ref=_ref("submit-1", "submission_request"),
            run_ref=_ref("run-1", "run"),
            qualification_result_ref=_ref("qualification-1", "qualification_result"),
        )


def test_canonical_execution_chain_rejects_stage_rebinding() -> None:
    parsed = _chain().with_stage(
        parser_receipt_ref=_ref("parser-1", "parser_receipt"),
    )
    qualified = parsed.with_stage(
        qualification_result_ref=_ref("qualification-1", "qualification_result"),
    )

    with pytest.raises(ValueError, match="parser_receipt_ref is already bound"):
        parsed.with_stage(parser_receipt_ref=_ref("parser-2", "parser_receipt"))
    with pytest.raises(ValueError, match="qualification_result_ref is already bound"):
        qualified.with_stage(
            qualification_result_ref=_ref("qualification-2", "qualification_result")
        )
