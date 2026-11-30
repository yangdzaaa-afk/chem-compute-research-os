"""The remote original-source parser requires explicit outer execution intent."""

from __future__ import annotations

import _vasp_submission_output_cases as output_cases
import pytest
from jsonschema import Draft202012Validator

original_submission_case = output_cases.original_submission_case
outputs_case = output_cases.outputs_case
submission_case = output_cases.submission_case


def _payload(case):
    return case.payload | {
        "operation": "parse",
        "max_bytes": 4096,
        "max_total_parser_bytes": 16384,
        "expected_source_sha256": "a" * 64,
        "expected_collection_sha256": "b" * 64,
    }


@pytest.mark.parametrize(
    "outer,nested",
    [
        ({}, {}),
        ({"execute": False}, {}),
        ({"execute": True, "dry_run": True}, {}),
        ({"execute": True}, {"dry_run": True}),
    ],
)
def test_parse_facade_previews_without_source_or_transport(outputs_case, outer, nested):
    case = outputs_case
    result = case.server.chem_compute_real_run_parse(
        {
            "engine": "vasp",
            "parser": "vasp_submission",
            "submission_output": _payload(case) | nested,
            **outer,
        }
    )
    assert result["status"] == "planned", result
    assert not case.selected
    assert len(case.executor.calls) == 1


@pytest.mark.parametrize("field", ["path", "max_bytes", "canonical_input", "run_id", "target"])
def test_parse_facade_rejects_outer_overrides(outputs_case, field):
    case = outputs_case
    result = case.server.chem_compute_real_run_parse(
        {
            "engine": "vasp",
            "parser": "vasp_submission",
            "execute": True,
            "submission_output": _payload(case),
            field: "caller-override",
        }
    )
    assert result["status"] == "BLOCK", result
    assert not case.selected
    assert len(case.executor.calls) == 1


def test_parse_facade_cannot_collect_or_be_called_through_collect(outputs_case):
    case = outputs_case
    assert (
        case.server.chem_compute_real_run_parse(
            {
                "engine": "vasp",
                "parser": "vasp_submission",
                "execute": True,
                "submission_output": case.payload,
            }
        )["status"]
        == "BLOCK"
    )
    assert (
        case.server.chem_compute_real_run_collect(
            {
                "engine": "vasp",
                "collector": "vasp_submission",
                "execute": True,
                "submission_output": _payload(case),
            }
        )["status"]
        == "BLOCK"
    )
    assert not case.selected


def test_parse_schema_resolves_nested_definitions(outputs_case):
    case = outputs_case
    tool = next(
        t for t in case.server.compute_router_tools() if t.name == "chem_compute_real_run_parse"
    )
    Draft202012Validator.check_schema(tool.input_schema)
    validator = Draft202012Validator(tool.input_schema)
    payload = {"engine": "vasp", "parser": "vasp_submission", "submission_output": _payload(case)}
    validator.validate(payload)
    assert list(validator.iter_errors(payload | {"engine": "gaussian"}))
    assert list(validator.iter_errors(payload | {"submission_output": case.payload}))
    assert not case.selected
