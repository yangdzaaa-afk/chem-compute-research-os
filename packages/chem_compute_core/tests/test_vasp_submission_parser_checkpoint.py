"""Integrity-only tests for the portable VASP parser checkpoint."""

from __future__ import annotations

import pytest
from chem_compute_core.contracts import (
    ClaimEligibility,
    DomainRef,
    EngineFamily,
    EvidenceLevel,
    GateStatus,
    ParserReceipt,
)
from chem_compute_core.durable_state import durable_state_payload_sha256 as digest
from test_project_mcp_router import load_chem_mcp_server

load_chem_mcp_server()
from servers.vasp_submission_parser_checkpoint import (  # noqa: E402
    inspect_vasp_parser_checkpoint,
    issue_vasp_parser_checkpoint,
    parse_identity,
)

FILES = ("OUTCAR", "vasprun.xml", "CONTCAR", "POSCAR")


def _result(*, occurred_at="2026-11-03T00:00:00Z"):
    artifacts = tuple(DomainRef(ref_id=f"artifact.{name}", ref_type="artifact") for name in FILES)
    receipt = ParserReceipt.issue(
        engine=EngineFamily.VASP,
        task_ref=DomainRef(ref_id="task.checkpoint", ref_type="task"),
        parsed_result_ref=DomainRef(ref_id="parsed.checkpoint", ref_type="parsed_result"),
        artifact_refs=artifacts,
        evidence_ref=DomainRef(ref_id="evidence.checkpoint", ref_type="evidence_record"),
        gate_ref=DomainRef(ref_id="gate.checkpoint", ref_type="gate_result"),
        provenance_ref=DomainRef(ref_id="provenance.checkpoint", ref_type="provenance_event"),
        evidence_level=EvidenceLevel.PARSER_REPLAY,
        claim_eligibility_ceiling=ClaimEligibility.ENGINEERING_VALIDATION,
        status=GateStatus.PASS,
        limitations=["fixture-local parser checkpoint"],
    )
    package = {
        "task_id": "task.checkpoint",
        "run_label": "run.checkpoint",
        "parsed_result": {"parser_id": "vasp.output.real_directory.v2", "data": {"value": 1}},
        "parser_receipt": receipt.model_dump(mode="json"),
        "provenance_event": {"occurred_at": occurred_at, "source": "materialized"},
    }
    source = "a" * 64
    collection = "b" * 64
    materialized = "c" * 64
    parse_sha = parse_identity(
        source_sha256=source,
        collection_sha256=collection,
        parser_package={**package, "provenance_event": {"source": "materialized"}},
        materialized_source_sha256=materialized,
    )
    refs = {
        name: {
            "materialization_id": f"artifact-materialization.{index:064x}",
            "record_sha256": f"{index + 10:064x}",
            "archive_id": f"artifact-archive.{index + 20:064x}",
            "archive_record_sha256": f"{index + 30:064x}",
            "archive_checkpoint_sha256": f"{index + 40:064x}",
            "directory_identity": [1, 2],
            "file_identity": [1, 2, 33188, 1, 0, index, 1],
            "sha256": f"{index + 50:064x}",
            "byte_size": index,
        }
        for index, name in enumerate(FILES, 1)
    }
    return {
        "status": "parsed",
        "parser_input_source": "materialized",
        "source_sha256": source,
        "collection_sha256": collection,
        "materialized_source_sha256": materialized,
        "parser_package": package,
        "parser_receipt": receipt.model_dump(mode="json"),
        "parser_receipt_ref": receipt.ref().model_dump(mode="json"),
        "parse_sha256": parse_sha,
        "materialization_refs": refs,
        "replay_request": {"parse_source": "materialized", "expected_parse_sha256": parse_sha},
    }


def test_issue_and_inspect_are_stable_across_observation_timestamps():
    first = issue_vasp_parser_checkpoint(_result(occurred_at="2026-11-03T00:00:00Z"))
    second = issue_vasp_parser_checkpoint(_result(occurred_at="2026-11-03T00:00:01Z"))
    assert first == second
    assert inspect_vasp_parser_checkpoint(first.model_dump(mode="json")) == first


@pytest.mark.parametrize(
    "mutation",
    [
        lambda value: value.update(checkpoint_sha256="0" * 64),
        lambda value: value.update(parse_sha256="0" * 64),
        lambda value: value["materialization_refs"].pop("POSCAR"),
        lambda value: value["materialization_refs"].update(
            INCAR=value["materialization_refs"]["OUTCAR"]
        ),
        lambda value: value.update(
            parser_receipt_ref={"ref_id": "caller", "ref_type": "parser_receipt"}
        ),
        lambda value: value.update(unexpected="caller"),
    ],
)
def test_inspect_rejects_tampering_and_shape_drift(mutation):
    value = issue_vasp_parser_checkpoint(_result()).model_dump(mode="json")
    mutation(value)
    with pytest.raises((TypeError, ValueError)):
        inspect_vasp_parser_checkpoint(value)


def test_checkpoint_helpers_do_not_open_files(monkeypatch):
    import builtins

    def forbidden(*args, **kwargs):
        raise AssertionError("parser checkpoint helper attempted filesystem access")

    monkeypatch.setattr(builtins, "open", forbidden)
    value = issue_vasp_parser_checkpoint(_result())
    assert digest(value.model_dump(mode="json"))
    inspect_vasp_parser_checkpoint(value.model_dump(mode="json"))
