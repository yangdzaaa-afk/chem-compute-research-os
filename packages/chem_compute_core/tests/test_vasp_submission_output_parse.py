"""Parse original service output bytes without a persistent local materialization."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import _vasp_submission_output_cases as output_cases
import pytest
from _vasp_submission_parser_cases import (
    FILES as FILES,
)
from _vasp_submission_parser_cases import (
    FIXTURES as FIXTURES,
)
from _vasp_submission_parser_cases import (
    POSCAR as POSCAR,
)
from _vasp_submission_parser_cases import (
    _assert_no_parse as _assert_no_parse,
)
from _vasp_submission_parser_cases import (
    _byte_response as _byte_response,
)
from _vasp_submission_parser_cases import (
    _collect as _collect,
)
from _vasp_submission_parser_cases import (
    _files as _files,
)
from _vasp_submission_parser_cases import (
    _real_input_approval as _real_input_approval,
)
from _vasp_submission_parser_cases import (
    _respond as _respond,
)
from _vasp_submission_parser_cases import (
    original_submission_case as original_submission_case,
)
from _vasp_submission_parser_cases import (
    outputs_case as outputs_case,
)
from _vasp_submission_parser_cases import (
    parse_case as parse_case,
)
from _vasp_submission_parser_cases import (
    parser_schema_case as parser_schema_case,
)
from _vasp_submission_parser_cases import (
    submission_case as submission_case,
)
from chem_compute_ops.ssh_slurm_runner import RemoteCommandResult

import chem_compute_core as core


def test_original_four_file_bytes_reach_actual_directory_parser_without_writes(
    parse_case, monkeypatch
):
    case = parse_case
    collected = _collect(case)
    before = _files(case.project.parent)
    _respond(case)
    count = len(case.executor.calls)
    actual_semantic = case.outputs.parse_ase_vasp_semantic
    actual_parse = case.outputs.parse_vasp_real_output_directory
    snapshots, parser_errors = [], []

    def semantic(path, **kwargs):
        snapshots.append(path.parent)
        try:
            return actual_semantic(path, **kwargs)
        except Exception as error:
            parser_errors.append(f"{type(error).__name__}: {error}")
            raise

    def parse(*args, **kwargs):
        assert kwargs.get("run_handle") is None
        try:
            return actual_parse(*args, **kwargs)
        except Exception as error:
            parser_errors.append(f"{type(error).__name__}: {error}")
            raise

    monkeypatch.setattr(case.outputs, "parse_ase_vasp_semantic", semantic)
    monkeypatch.setattr(case.outputs, "parse_vasp_real_output_directory", parse)
    result = case.outputs.vasp_submission_outputs(case.parse_payload)
    assert result["status"] == "parsed", (parser_errors, result.get("reason"), result["status"])
    package = result["parser_package"]
    handle = case.original.runner_result.run_handle
    originals = collected["collection"]["artifact_bundle"]["artifacts"]
    assert package["task_id"] == handle.task_id
    assert package["run_label"] == handle.run_id
    assert package["parsed_result"]["parser_id"] == "vasp.output.real_directory.v2"
    assert package["parser_quality_gate"]["status"] == "pass", package
    assert package["artifact_receipts"] == originals
    assert package["parsed_result"]["artifact_refs"] == [item["artifact_id"] for item in originals]
    assert package["parser_receipt"] == result["parser_receipt"]
    receipt = core.ParserReceipt.model_validate(result["parser_receipt"])
    assert receipt.ref().model_dump(mode="json") == result["parser_receipt_ref"]
    assert receipt.canonical_execution_context is None
    assert package["canonical_execution_chain"] is None
    assert "output_directory" not in package
    assert result["temporary_snapshot_removed"] is True
    assert snapshots and all(not directory.exists() for directory in snapshots)
    assert result["parsed_source_files"] == list(FILES)
    assert result["parser_output_source_uri"] == (
        "ssh://cluster.fixture" + handle.remote_execution_binding.remote_workdir
    )
    assert len(result["authorization_receipts"]) == 4
    assert all(item["action"] == "run.collect" for item in result["authorization_receipts"])
    assert not result["collection_write_attempted"]
    assert not result["local_files_materialized"]
    assert not result["artifact_promotion_performed"]
    assert not result["can_promote_to_success"]
    assert len(case.executor.calls) == count + 4
    assert all(command[0] == "python3" for _, _, command, _ in case.executor.calls[count:])
    assert _files(case.project.parent) == before

    _respond(case)
    replay = case.server.invoke_mcp_tool(
        "compute",
        "chem_compute_real_run_parse",
        case.server.build_tools("compute"),
        {
            "engine": "vasp",
            "parser": "vasp_submission",
            "submission_output": result["replay_request"],
            "execute": True,
        },
        execution_mode="assist",
    )
    assert replay["call_status"] == "ok", replay
    assert replay["result_status"] == "ok", json.dumps(replay, indent=2)
    replayed = replay["payload"]
    assert replayed["status"] == "parsed", json.dumps(replayed, indent=2)
    assert replayed["parser_receipt"] == result["parser_receipt"]
    assert replayed["parse_sha256"] == result["parse_sha256"]
    assert _files(case.project.parent) == before


def test_original_seven_file_collection_reads_only_four_parser_files(parse_case):
    case = parse_case
    case.payload["artifact_names"] = [
        "INCAR",
        "OUTCAR",
        "OSZICAR",
        "vasprun.xml",
        "CONTCAR",
        "KPOINTS",
        "POSCAR",
    ]
    case.parser_bytes.update(INCAR=b"ENCUT = 400\n", OSZICAR=b"1 F= -10.0\n", KPOINTS=b"Gamma\n")
    collected = _collect(case)
    original_by_name = dict(
        zip(
            case.payload["artifact_names"],
            collected["collection"]["artifact_bundle"]["artifacts"],
            strict=True,
        )
    )
    _respond(case)
    before, count = _files(case.project), len(case.executor.calls)
    result = case.outputs.vasp_submission_outputs(case.parse_payload)
    assert result["status"] == "parsed", json.dumps(result, indent=2)
    assert result["parser_package"]["artifact_receipts"] == [
        original_by_name[name] for name in FILES
    ]
    assert result["parsed_source_files"] == list(FILES)
    assert result["replay_request"]["artifact_names"] == case.payload["artifact_names"]
    assert result["replay_request"]["max_transfer_bytes"] == case.payload["max_transfer_bytes"]
    assert len(case.executor.calls) == count + 4
    assert len(result["authorization_receipts"]) == 4
    assert _files(case.project) == before


def test_wrong_parse_pin_discards_parser_package_and_removes_snapshot(parse_case):
    case = parse_case
    _collect(case)
    _respond(case)
    before, count = _files(case.project), len(case.executor.calls)
    result = case.outputs.vasp_submission_outputs(
        case.parse_payload | {"expected_parse_sha256": "0" * 64}
    )
    _assert_no_parse(result)
    assert result["temporary_snapshot_removed"] is True
    assert len(case.executor.calls) == count + 4
    assert len(result["authorization_receipts"]) == 4
    assert _files(case.project) == before


@pytest.mark.parametrize(
    "fault",
    [
        "per_file_budget",
        "total_budget",
        "missing_file",
        "poscar_hash",
        "source_pin",
        "collection_pin",
    ],
)
def test_preflight_refuses_before_any_remote_bytes(parse_case, fault):
    case = parse_case
    if fault == "missing_file":
        case.payload["artifact_names"].remove("POSCAR")
    elif fault == "poscar_hash":
        case.parser_bytes["POSCAR"] += b"\nchanged after original submission\n"
    _collect(case)
    payload = copy.deepcopy(case.parse_payload)
    if fault == "per_file_budget":
        payload["max_bytes"] = max(map(len, case.parser_bytes.values())) - 1
    elif fault == "total_budget":
        payload["max_total_parser_bytes"] = sum(map(len, case.parser_bytes.values())) - 1
    elif fault == "source_pin":
        payload["expected_source_sha256"] = "0" * 64
    elif fault == "collection_pin":
        payload["expected_collection_sha256"] = "0" * 64
    before, count = _files(case.project), len(case.executor.calls)
    case.executor.responses = []
    _assert_no_parse(case.outputs.vasp_submission_outputs(payload))
    assert len(case.executor.calls) == count
    assert _files(case.project) == before


@pytest.mark.parametrize("fault", ["transport", "hash", "wrong_file"])
def test_read_failure_discards_complete_parse_and_unverified_remote_text(parse_case, fault):
    case = parse_case
    _collect(case)
    _respond(case)
    marker = "UNVERIFIED_PARSE_BYTES_123"
    if fault == "transport":
        case.executor.responses[1] = RemoteCommandResult(1, marker, marker)
    elif fault == "hash":
        case.executor.responses[1] = _byte_response("vasprun.xml", b"different output")
    else:
        case.executor.responses[1] = _byte_response("OUTCAR", case.parser_bytes["OUTCAR"])
    before = _files(case.project)
    result = case.outputs.vasp_submission_outputs(case.parse_payload)
    _assert_no_parse(result)
    assert marker not in json.dumps(result)
    assert "content_base64" not in result
    assert len(result["authorization_receipts"]) == 2
    assert all(item["action"] == "run.collect" for item in result["authorization_receipts"])
    assert _files(case.project) == before


@pytest.mark.parametrize("fault", ["source", "collection"])
def test_source_drift_after_actual_parser_discards_parser_package(parse_case, monkeypatch, fault):
    case = parse_case
    _collect(case)
    _respond(case)
    actual = getattr(case.outputs, "parse_vasp_real_output_directory", None)
    assert actual is not None, "original outputs have no real directory parser"
    invoked = []

    def parse_then_drift(*args, **kwargs):
        package = actual(*args, **kwargs)
        assert package.parser_receipt is not None
        invoked.append(package.parser_receipt.receipt_id)
        if fault == "source":
            case.evidence = case.evidence.model_copy(update={"scheduler_job_id": "999"})
        else:
            monkeypatch.setattr(
                output_cases.SshSlurmRunner,
                "read_artifact_collection",
                lambda *args: None,
            )
        return package

    monkeypatch.setattr(case.outputs, "parse_vasp_real_output_directory", parse_then_drift)
    before = _files(case.project)
    result = case.outputs.vasp_submission_outputs(case.parse_payload)
    _assert_no_parse(result)
    assert len(invoked) == 1
    assert result["temporary_snapshot_removed"] is True
    assert _files(case.project) == before


def test_quality_blockers_survive_successful_byte_transport(parse_case):
    case = parse_case
    case.parser_bytes["OUTCAR"] = b"vasp.6.4.3 incomplete output\n"
    _collect(case)
    _respond(case)
    result = case.outputs.vasp_submission_outputs(case.parse_payload)
    assert result["status"] == "parsed", json.dumps(result, indent=2)
    assert result["parser_package"]["parser_quality_gate"]["status"] == "blocked"
    assert result["parser_package"]["parser_quality_gate"]["blockers"]
    assert result["parser_receipt"]["status"] == "blocked"
    assert not result["can_promote_to_success"]


@pytest.mark.parametrize(("fault", "after_reads"), [("source", 2), ("authority", 3)])
def test_mid_read_source_or_current_authority_drift_stops_before_next_file(
    parse_case, monkeypatch, fault, after_reads
):
    case = parse_case
    _collect(case)
    _respond(case)
    actual_run = case.executor.run
    byte_calls = []

    def read_then_drift(**kwargs):
        response = actual_run(**kwargs)
        byte_calls.append(kwargs["command"])
        if len(byte_calls) == after_reads:
            if fault == "source":
                case.evidence = case.evidence.model_copy(update={"scheduler_job_id": "999"})
            else:
                resolved = case.project_authority.resolved
                case.project_authority.resolved = resolved.model_copy(
                    update={
                        "authorization": resolved.authorization.model_copy(
                            update={"allowed_commands": ["sbatch submit.sh", "squeue *", "sacct *"]}
                        )
                    }
                )
        return response

    monkeypatch.setattr(case.executor, "run", read_then_drift)
    before = _files(case.project)
    result = case.outputs.vasp_submission_outputs(case.parse_payload)
    _assert_no_parse(result)
    assert len(byte_calls) == after_reads
    assert len(result["authorization_receipts"]) == after_reads
    assert _files(case.project) == before


@pytest.mark.parametrize("exception_type", [ValueError, IndexError, ImportError])
def test_actual_parser_exception_removes_private_snapshot(parse_case, monkeypatch, exception_type):
    case = parse_case
    _collect(case)
    _respond(case)
    snapshots = []

    def failing_parser(request, **kwargs):
        directory = Path(request.output_directory)
        assert directory.is_dir()
        assert {path.name for path in directory.iterdir()} == set(FILES)
        snapshots.append(directory)
        raise exception_type("UNVERIFIED_PARSER_EXCEPTION_123")

    monkeypatch.setattr(case.outputs, "parse_vasp_real_output_directory", failing_parser)
    before = _files(case.project)
    result = case.outputs.vasp_submission_outputs(case.parse_payload)
    _assert_no_parse(result)
    assert len(snapshots) == 1
    assert not snapshots[0].exists()
    assert result["temporary_snapshot_removed"] is True
    assert len(result["authorization_receipts"]) == 4
    assert "UNVERIFIED_PARSER_EXCEPTION_123" not in json.dumps(result)
    assert _files(case.project) == before


def test_missing_semantic_backend_is_refused_before_remote_bytes(parse_case, monkeypatch):
    case = parse_case
    _collect(case)
    actual_import = case.outputs.import_module

    def missing_backend(name, *args, **kwargs):
        if name == "ase.io":
            raise ImportError("UNVERIFIED_BACKEND_IMPORT_123")
        return actual_import(name, *args, **kwargs)

    monkeypatch.setattr(case.outputs, "import_module", missing_backend)
    before, count = _files(case.project), len(case.executor.calls)
    result = case.outputs.vasp_submission_outputs(case.parse_payload)
    _assert_no_parse(result)
    assert len(case.executor.calls) == count
    assert not result.get("authorization_receipts")
    assert "UNVERIFIED_BACKEND_IMPORT_123" not in json.dumps(result)
    assert _files(case.project) == before


@pytest.mark.parametrize("preview", ["default", "dry_run"])
def test_parser_preview_does_not_open_source_or_read_bytes(
    parser_schema_case, monkeypatch, preview
):
    case = parser_schema_case
    payload = case.payload.copy()
    payload.pop("execute")
    if preview == "dry_run":
        payload.update(execute=True, dry_run=True)
    monkeypatch.setattr(
        case.outputs,
        "build_vasp_submission_output_source",
        lambda *args, **kwargs: pytest.fail("preview opened original submission source"),
    )
    result = case.outputs.vasp_submission_outputs(payload)
    assert result["status"] == "planned", result
    assert not result["remote_read_attempted"]
    assert not result.get("parser_package")


@pytest.mark.parametrize("field", ["max_bytes", "max_total_parser_bytes"])
@pytest.mark.parametrize("value", [True, 1.0, "1024", -1])
def test_parser_budgets_reject_coercion_before_source_read(
    parser_schema_case, monkeypatch, field, value
):
    case = parser_schema_case
    monkeypatch.setattr(
        case.outputs,
        "build_vasp_submission_output_source",
        lambda *args, **kwargs: pytest.fail("invalid parser budget opened source"),
    )
    _assert_no_parse(case.outputs.vasp_submission_outputs(case.payload | {field: value}))


@pytest.mark.parametrize(
    ("field", "maximum"),
    [("max_bytes", 8 * 1024 * 1024), ("max_total_parser_bytes", 32 * 1024 * 1024)],
)
def test_parser_budgets_reject_values_above_protocol_cap(
    parser_schema_case, monkeypatch, field, maximum
):
    case = parser_schema_case
    monkeypatch.setattr(
        case.outputs,
        "build_vasp_submission_output_source",
        lambda *args, **kwargs: pytest.fail("oversized parser budget opened source"),
    )
    _assert_no_parse(case.outputs.vasp_submission_outputs(case.payload | {field: maximum + 1}))


@pytest.mark.parametrize(
    "field",
    ["expected_source_sha256", "expected_collection_sha256", "max_bytes", "max_total_parser_bytes"],
)
def test_parser_requires_original_pins_and_both_byte_budgets(
    parser_schema_case, monkeypatch, field
):
    case = parser_schema_case
    payload = case.payload.copy()
    payload.pop(field)
    monkeypatch.setattr(
        case.outputs,
        "build_vasp_submission_output_source",
        lambda *args, **kwargs: pytest.fail("incomplete parser request opened source"),
    )
    _assert_no_parse(case.outputs.vasp_submission_outputs(payload))
