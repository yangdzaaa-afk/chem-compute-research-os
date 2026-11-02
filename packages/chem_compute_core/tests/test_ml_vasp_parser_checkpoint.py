"""Integrity-only tests for the seven-file ML VASP parser checkpoint."""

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
from servers.ml_vasp_parser_checkpoint import (  # noqa: E402
    inspect_ml_vasp_parser_checkpoint,
    issue_ml_vasp_parser_checkpoint,
)

FILES = ("POSCAR", "INCAR", "KPOINTS", "POTCAR", "OUTCAR", "vasprun.xml", "CONTCAR")


def _result(*, occurred_at="2026-11-03T00:00:00Z"):
    refs = tuple(DomainRef(ref_id=f"artifact.{name}", ref_type="artifact") for name in FILES[:4])
    receipt = ParserReceipt.issue(
        engine=EngineFamily.VASP,
        task_ref=DomainRef(ref_id="task.ml-checkpoint", ref_type="task"),
        parsed_result_ref=DomainRef(ref_id="parsed.ml-checkpoint", ref_type="parsed_result"),
        artifact_refs=refs,
        evidence_ref=DomainRef(ref_id="evidence.ml-checkpoint", ref_type="evidence_record"),
        gate_ref=DomainRef(ref_id="gate.ml-checkpoint", ref_type="gate_result"),
        provenance_ref=DomainRef(ref_id="provenance.ml-checkpoint", ref_type="provenance_event"),
        evidence_level=EvidenceLevel.PARSER_REPLAY,
        claim_eligibility_ceiling=ClaimEligibility.ENGINEERING_VALIDATION,
        status=GateStatus.PASS,
        limitations=["engineering parser replay only"],
    )
    package = {
        "task_id": "task.ml-checkpoint",
        "run_label": "run.ml-checkpoint",
        "output_directory": "/private/temporary/parser-snapshot",
        "parsed_result": {"parser_id": "vasp.output.real_directory.v2", "data": {"value": 1}},
        "parser_receipt": receipt.model_dump(mode="json"),
        "provenance_event": {"occurred_at": occurred_at, "source": "materialized"},
    }
    pins = {
        name: {
            "checkpoint_path": f"/private/evidence/{name}.checkpoint.json",
            "checkpoint_sha256": f"{index:064x}",
            "receipt_path": f"/private/evidence/{name}.receipt.json",
            "receipt_sha256": f"{index + 10:064x}",
        }
        for index, name in enumerate(FILES, 1)
    }
    result = {
        "status": "ok",
        "task_id": "task.ml-checkpoint",
        "run_id": "run.ml-checkpoint",
        "execution_evidence_ref": "runner.acceptance.ml-checkpoint",
        "materialization_receipt_ids": {
            name: f"artifact.materialization.{index:064x}" for index, name in enumerate(FILES, 1)
        },
        "original_collection_sha256": "b" * 64,
        "materializations": pins,
        "parser_package": package,
        "parser_receipt": receipt.model_dump(mode="json"),
        "parser_receipt_ref": receipt.ref().model_dump(mode="json"),
        "parse_sha256": "c" * 64,
    }
    return result


def test_issue_and_inspect_are_stable_and_strip_paths_and_time():
    first = issue_ml_vasp_parser_checkpoint(_result(occurred_at="2026-11-03T00:00:00Z"))
    later = issue_ml_vasp_parser_checkpoint(_result(occurred_at="2026-11-03T00:00:01Z"))
    assert first == later
    assert "output_directory" not in first.parser_package
    assert inspect_ml_vasp_parser_checkpoint(first.model_dump(mode="json")) == first
    assert set(first.materialization_receipt_ids) == set(FILES)
    assert set(first.materialization_facts) == set(FILES)
    assert first.stable_parse_identity_sha256 == later.stable_parse_identity_sha256


def test_materialization_paths_do_not_change_stable_parse_identity():
    first_result = _result()
    second_result = _result()
    for pin in second_result["materializations"].values():
        pin["checkpoint_path"] = "/another/trusted/root/checkpoint.json"
        pin["receipt_path"] = "/another/trusted/root/receipt.json"
    first = issue_ml_vasp_parser_checkpoint(first_result)
    second = issue_ml_vasp_parser_checkpoint(second_result)
    assert first.stable_parse_identity_sha256 == second.stable_parse_identity_sha256
    assert first.checkpoint_sha256 == second.checkpoint_sha256


def test_original_parse_digest_is_bound_by_stable_identity():
    value = issue_ml_vasp_parser_checkpoint(_result()).model_dump(mode="json")
    value["parse_sha256"] = "d" * 64
    value["checkpoint_sha256"] = digest(
        {key: item for key, item in value.items() if key != "checkpoint_sha256"}
    )
    with pytest.raises(ValueError, match="stable parse identity"):
        inspect_ml_vasp_parser_checkpoint(value)


@pytest.mark.parametrize(
    "mutation",
    [
        lambda value: value.update(checkpoint_sha256="0" * 64),
        lambda value: value.update(parse_sha256="0" * 64),
        lambda value: value["materialization_receipt_ids"].pop("POSCAR"),
        lambda value: value["materialization_facts"].update(
            INCAR=value["materialization_facts"]["OUTCAR"]
        ),
        lambda value: value.update(parser_package_sha256="0" * 64),
        lambda value: value.update(stable_parse_identity_sha256="0" * 64),
        lambda value: value.update(
            parser_receipt_ref={"ref_id": "caller", "ref_type": "parser_receipt"}
        ),
        lambda value: value.update(unexpected="caller"),
    ],
)
def test_inspect_rejects_tampering_and_extra_fields(mutation):
    value = issue_ml_vasp_parser_checkpoint(_result()).model_dump(mode="json")
    mutation(value)
    with pytest.raises((TypeError, ValueError)):
        inspect_ml_vasp_parser_checkpoint(value)


def test_inspect_rejects_path_locator_even_when_checkpoint_hash_is_recomputed():
    value = issue_ml_vasp_parser_checkpoint(_result()).model_dump(mode="json")
    value["parser_package"]["parser_output_path"] = "/private/caller/path"
    value["parser_package_sha256"] = digest(value["parser_package"])
    value["checkpoint_sha256"] = digest(
        {k: v for k, v in value.items() if k != "checkpoint_sha256"}
    )
    with pytest.raises(ValueError):
        inspect_ml_vasp_parser_checkpoint(value)


@pytest.mark.parametrize("locator_key", ["source_locator", "submission_locator"])
def test_issuance_rejects_nested_locator(locator_key):
    source = _result()
    source["parser_package"]["nested"] = [{locator_key: "/private/caller/source"}]
    with pytest.raises(ValueError, match="path locators"):
        issue_ml_vasp_parser_checkpoint(source)


@pytest.mark.parametrize("locator_key", ["source_locator", "submission_locator"])
def test_inspection_rejects_nested_locator_even_after_hash_recompute(locator_key):
    value = issue_ml_vasp_parser_checkpoint(_result()).model_dump(mode="json")
    value["parser_package"]["nested"] = [{locator_key: "/private/caller/source"}]
    value["parser_package_sha256"] = digest(value["parser_package"])
    value["checkpoint_sha256"] = digest(
        {key: item for key, item in value.items() if key != "checkpoint_sha256"}
    )
    with pytest.raises(ValueError, match="path locators"):
        inspect_ml_vasp_parser_checkpoint(value)


def test_checkpoint_retains_artifact_uri_provenance():
    source = _result()
    source["parser_package"]["provenance_event"]["source_uri"] = "artifact://original/OUTCAR"
    checked = issue_ml_vasp_parser_checkpoint(source)
    assert checked.parser_package["provenance_event"]["source_uri"] == "artifact://original/OUTCAR"
    assert inspect_ml_vasp_parser_checkpoint(checked.model_dump(mode="json")) == checked


def test_checkpoint_helpers_do_not_open_files(monkeypatch):
    import builtins

    def forbidden(*args, **kwargs):
        raise AssertionError("ML VASP parser checkpoint attempted filesystem access")

    monkeypatch.setattr(builtins, "open", forbidden)
    value = issue_ml_vasp_parser_checkpoint(_result())
    inspect_ml_vasp_parser_checkpoint(value.model_dump(mode="json"))
