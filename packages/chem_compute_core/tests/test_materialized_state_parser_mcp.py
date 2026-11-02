"""Daily parsing preserves original collected identities over verified local bytes."""

import copy
import json
import os
import sqlite3
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from test_fixed_state_artifact_materialization_mcp import _materialized_energy_case, calls, files
from test_fixed_state_artifact_materialization_mcp import accepted_case as accepted_case
from test_fixed_state_artifact_materialization_mcp import bound_case as bound_case
from test_fixed_state_artifact_materialization_mcp import lease_context as lease_context
from test_fixed_state_artifact_materialization_mcp import preparation_case as preparation_case
from test_fixed_state_artifact_materialization_mcp import (
    project_authority_case as project_authority_case,
)
from test_fixed_state_artifact_materialization_mcp import publication_case as publication_case
from test_fixed_state_artifact_materialization_mcp import queued_publication as queued_publication
from test_fixed_state_artifact_materialization_mcp import reconciliation_case as reconciliation_case
from test_materialized_state_collection_mcp import energy_request
from test_ml_candidate_predictions_mcp import _call
from test_ml_feedback_mcp import _files
from test_project_mcp_router import load_chem_mcp_server

TOOL = "ml_train_parse_materialized_vasp_state"
PARSED_FILES = ("OUTCAR", "vasprun.xml", "CONTCAR", "POSCAR")


@pytest.fixture
def materialized_parser_case(reconciliation_case):
    c = _materialized_energy_case(reconciliation_case)
    request = energy_request(c)
    request.pop("energy_selection")
    request.pop("expected_recovery_sha256", None)
    c["parse_request"] = request
    return c


def parse(c, payload=None):
    return _call(
        Path(c["parse_request"]["project_root"]),
        TOOL,
        c["parse_request"] if payload is None else payload,
        c["base"]["base"]["mode"],
    )


def assert_no_parsed_result(result):
    assert result["result_status"] != "ok", result
    value = result.get("result") or {}
    for field in ("parser_package", "parser_receipt", "parser_receipt_ref", "parse_sha256"):
        assert not value.get(field), (field, result)
    assert not value.get("side_effects_executed", False)


def stable_observation(value):
    result = copy.deepcopy(value)
    result["parser_package"]["provenance_event"].pop("occurred_at")
    return result


def test_daily_parser_tool_is_discovered_with_a_pure_parse_schema():
    load_chem_mcp_server()
    from servers.ml_train import tools

    tool = next((t for t in tools() if t.name == TOOL), None)
    assert tool is not None, "verified local VASP outputs have no daily parser consumer"
    assert tool.annotations["readOnlyHint"] and tool.annotations["idempotentHint"]
    assert not tool.annotations["destructiveHint"] and not tool.annotations["openWorldHint"]
    assert "energy_selection" not in tool.input_schema["properties"]
    assert "expected_recovery_sha256" not in tool.input_schema["properties"]
    assert "expected_parse_sha256" in tool.input_schema["properties"]
    assert {"materializations", "max_total_bytes"} <= set(tool.input_schema["required"])


@pytest.mark.parametrize("preparation_case", ["assist", "reproducible"], indirect=True)
def test_original_materializations_reach_real_parser_without_research_or_energy_choices(
    materialized_parser_case,
):
    from chem_compute_core.contracts import ParserReceipt

    c = materialized_parser_case
    snapshot, count = files(c), calls(c)
    project_snapshot = _files(Path(c["parse_request"]["project_root"]))
    assert "energy_selection" not in c["parse_request"]
    assert c["base"]["handle"].canonical_execution_context is None
    result = parse(c)
    assert result["result_status"] == "ok", json.dumps(result, indent=2)
    value = result["result"]
    package = value["parser_package"]
    assert value["task_id"] == c["base"]["spec"].task_id
    assert value["run_id"] == c["base"]["handle"].run_id
    assert package["task_id"] == value["task_id"]
    assert package["run_label"] == value["run_id"]
    assert package["output_directory"] == c["energy_output"]
    assert package["parsed_result"]["parser_id"] == "vasp.output.real_directory.v2"
    assert package["parsed_result"]["data"]["output_source"] == "real_directory"
    assert package["parser_quality_gate"]["status"] == "pass", package
    assert package["canonical_execution_chain"] is None
    original = c["collection"]["artifact_bundle"]["artifacts"]
    expected = {
        name: next(a for a in original if a["uri"].rsplit("/", 1)[-1] == name)
        for name in PARSED_FILES
    }
    assert package["artifact_receipts"] == [expected[name] for name in PARSED_FILES]
    assert package["parsed_result"]["artifact_refs"] == [
        expected[name]["artifact_id"] for name in PARSED_FILES
    ]
    receipt = ParserReceipt.model_validate(value["parser_receipt"])
    assert receipt.model_dump(mode="json") == package["parser_receipt"]
    assert receipt.canonical_execution_context is None
    assert value["parser_receipt_ref"] == receipt.ref().model_dump(mode="json")
    assert {r.ref_id for r in receipt.artifact_refs} == {
        expected[name]["artifact_id"] for name in PARSED_FILES
    }
    assert len(value["materialization_receipt_ids"]) == 7
    assert value["original_collection_sha256"] == c["parse_request"]["expected_collection_sha256"]
    assert value["original_collection_verified"] and value["local_files_verified"]
    assert value["parser_invoked"] and value["read_only"]
    assert not value["side_effects_executed"] and not value["review_gates_created"]
    assert not value["queue_mutation_performed"] and not value["runner_dispatch_permitted"]
    assert value["replay_request"]["expected_parse_sha256"] == value["parse_sha256"]
    from servers.ml_vasp_parser_checkpoint import inspect_ml_vasp_parser_checkpoint

    checkpoint = inspect_ml_vasp_parser_checkpoint(value["parser_checkpoint"])
    assert checkpoint.parse_sha256 == value["parse_sha256"]
    assert checkpoint.collection_sha256 == value["original_collection_sha256"]
    assert set(checkpoint.materialization_receipt_ids) == set(PARSED_FILES) | {
        "INCAR",
        "KPOINTS",
        "POTCAR",
    }
    assert "output_directory" not in checkpoint.parser_package
    again = parse(c, value["replay_request"])
    assert again["result_status"] == "ok", again
    assert stable_observation(again["result"]) == stable_observation(value)
    assert files(c) == snapshot and calls(c) == count
    assert _files(Path(c["parse_request"]["project_root"])) == project_snapshot


def test_controlled_parser_refuses_before_schema_or_runtime(monkeypatch):
    from chem_compute_core.execution_mode import execution_mode_scope

    load_chem_mcp_server()
    from servers import ml_materialized_state_collection as module

    handler = getattr(module, TOOL, None)
    assert handler is not None, "daily parser handler is absent"
    monkeypatch.setattr(module, "_schema", lambda *a, **kw: pytest.fail("controlled parsed"))
    with execution_mode_scope("controlled"):
        value = handler({})
    assert value["blockers"]
    assert not value["readback_attempted"]
    assert not value["runtime_store_open_attempted"]
    assert not value.get("parser_package") and not value.get("parser_receipt")


def test_untrusted_request_sources_pins_and_scopes_never_return_a_parser_receipt(
    materialized_parser_case,
):
    c = materialized_parser_case
    snapshot, count = files(c), calls(c)
    mutations = []
    for field, values in {
        "max_total_bytes": [True, 1.0, "1000000", -1, 0, 256 * 1024**2 + 1],
        "expected_runtime_sha256": ["0" * 64],
        "expected_collection_sha256": ["0" * 64],
        "expected_parse_sha256": ["0" * 64],
        "task_id": ["unrelated.task"],
        "run_id": ["caller.run"],
        "source": [{}],
        "artifact_bundle": [{}],
        "file_artifact_ids": [{}],
        "input_file_artifact_ids": [{}],
        "ticket_paths": [[]],
        "energy_selection": [{"energy_kind": "free_energy"}],
        "expected_recovery_sha256": ["0" * 64],
        "collected_read_root": [str(Path(c["energy_output"]) / "narrower")],
    }.items():
        for value in values:
            request = copy.deepcopy(c["parse_request"])
            request[field] = value
            mutations.append(request)
    for fault in ("missing", "extra", "swap", "checkpoint", "receipt", "outside"):
        request = copy.deepcopy(c["parse_request"])
        pins = request["materializations"]
        if fault == "missing":
            pins.pop("INCAR")
        elif fault == "extra":
            pins["unrelated"] = pins["OUTCAR"]
        elif fault == "swap":
            pins["OUTCAR"], pins["INCAR"] = pins["INCAR"], pins["OUTCAR"]
        elif fault in {"checkpoint", "receipt"}:
            pins["OUTCAR"][fault + "_sha256"] = "0" * 64
        else:
            pins["OUTCAR"]["receipt_path"] = str(
                Path(c["energy_output"]).parent.parent / "outside.json"
            )
        mutations.append(request)
    for request in mutations:
        assert_no_parsed_result(parse(c, request))
    assert files(c) == snapshot and calls(c) == count


def _queue_database(c):
    return c["base"]["base"]["request"]["admission_request"]["plan_request"]["preparation_request"][
        "queue_database_path"
    ]


@pytest.mark.parametrize(
    "fault", ["bytes", "file_identity", "directory_identity", "receipt", "manifest", "source"]
)
def test_saved_materialized_bytes_identities_receipts_and_manifest_are_revalidated(
    materialized_parser_case, fault
):
    c = materialized_parser_case
    path = Path(c["energy_output"]) / "INCAR"
    count = calls(c)
    if fault == "bytes":
        path.write_bytes(b"changed input")
    elif fault == "file_identity":
        moved = path.with_name("original-INCAR")
        path.rename(moved)
        path.write_bytes(moved.read_bytes())
    elif fault == "directory_identity":
        directory = path.parent
        moved_directory = directory.with_name("original-materialized")
        directory.rename(moved_directory)
        directory.mkdir()
        for item in moved_directory.iterdir():
            (directory / item.name).write_bytes(item.read_bytes())
    elif fault == "receipt":
        receipt = Path(c["parse_request"]["materializations"]["OUTCAR"]["receipt_path"])
        receipt.write_bytes(receipt.read_bytes() + b" ")
    elif fault == "manifest":
        database = c["parse_request"]["runtime"]["runner_database_path"]
        with sqlite3.connect(database) as connection:
            rows = connection.execute(
                "SELECT rowid FROM durable_state_records "
                "WHERE scope LIKE 'ops.ssh_slurm_collections.%'"
            ).fetchall()
            assert rows, "fixture has no durable original collection"
            connection.execute(
                "UPDATE durable_state_records SET payload_sha256=? "
                "WHERE scope LIKE 'ops.ssh_slurm_collections.%'",
                ("0" * 64,),
            )
    else:
        from test_ml_collected_feedback_mcp import _mutate_task

        _mutate_task(
            _queue_database(c), c["base"]["spec"].task_id, lambda row: row.update(state="failed")
        )
    assert_no_parsed_result(parse(c))
    assert calls(c) == count


@pytest.mark.parametrize("fault", ["local_file", "original_history"])
def test_drift_after_actual_parser_discards_the_complete_parser_package(
    materialized_parser_case, monkeypatch, fault
):
    from servers import ml_materialized_state_collection as module
    from test_ml_collected_feedback_mcp import _mutate_task

    c = materialized_parser_case
    actual_parse = module.parse_vasp_real_output_directory
    invoked = []

    def drift(*args, **kwargs):
        package = actual_parse(*args, **kwargs)
        assert package.parser_receipt is not None
        invoked.append(package.parser_receipt.receipt_id)
        if fault == "local_file":
            (Path(c["energy_output"]) / "INCAR").write_bytes(b"changed after real parser")
        else:
            _mutate_task(
                _queue_database(c),
                c["base"]["spec"].task_id,
                lambda row: row.update(state="failed"),
            )
        return package

    monkeypatch.setattr(module, "parse_vasp_real_output_directory", drift)
    count = calls(c)
    assert_no_parsed_result(parse(c))
    assert len(invoked) == 1, "the test never reached the real domain parser"
    assert calls(c) == count


def test_new_process_replays_saved_parse_without_transport_or_any_file_writes(
    materialized_parser_case, tmp_path
):
    c = materialized_parser_case
    value = parse(c)
    assert value["result_status"] == "ok", value
    source = tmp_path / "restart-request.json"
    source.write_text(
        json.dumps(
            {
                "arguments": value["result"]["replay_request"],
                "profile": c["executors"][-1].transport_profile.model_dump(mode="json"),
            }
        )
    )
    script = tmp_path / "restart.py"
    script.write_text("""import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[2])
from test_project_mcp_router import load_chem_mcp_server
from chem_compute_ops.ssh_slurm_runner import SshSlurmRunner, SshSlurmTransportProfile
router = load_chem_mcp_server()
from servers import ml_state_reconciliation as runtime
c = json.loads(Path(sys.argv[1]).read_text())
profile = SshSlurmTransportProfile.model_validate(c['profile'])
class Forbidden:
    transport_profile = profile
    def run(self, **kwargs):
        raise AssertionError('daily parser invoked executor')
runtime._transport_profile = lambda: profile
runtime._runner = lambda p, store, namespace: SshSlurmRunner(transport_profile=p, executor=Forbidden(), state_store=store, state_namespace=namespace)
print(json.dumps(router.chem_compute_call_tool({'server':'ml-train','tool':'ml_train_parse_materialized_vasp_state','execution_mode':'assist','arguments':c['arguments']})))
""")
    snapshot, count = files(c), calls(c)
    project_snapshot = _files(Path(c["parse_request"]["project_root"]))
    runtime = c["parse_request"]["runtime"]
    database_paths = [
        Path(runtime[n + "_database_path"]) for n in ("runner", "adapter", "dispatcher")
    ]
    databases = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in database_paths}
    result = subprocess.run(
        [sys.executable, str(script), str(source), str(Path(__file__).parent)],
        capture_output=True,
        text=True,
        env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
        timeout=45,
    )
    assert result.returncode == 0, result.stderr
    restored = json.loads(result.stdout)
    assert restored["result_status"] == "ok", restored
    assert stable_observation(restored["result"]) == stable_observation(value["result"])
    assert files(c) == snapshot and calls(c) == count
    assert _files(Path(c["parse_request"]["project_root"])) == project_snapshot
    assert {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in database_paths} == databases


def test_parse_digest_ignores_only_observation_time_and_binds_changed_parser_content(
    materialized_parser_case, monkeypatch
):
    from chem_compute_core.contracts import ParserReceipt
    from servers import ml_materialized_state_collection as module

    c = materialized_parser_case
    actual_parse = module.parse_vasp_real_output_directory
    observation = datetime(2026, 1, 1, tzinfo=UTC)
    changed_content = False

    def observed(*args, **kwargs):
        package = actual_parse(*args, **kwargs)
        package = package.model_copy(
            update={
                "provenance_event": package.provenance_event.model_copy(
                    update={"occurred_at": observation}
                )
            }
        )
        if not changed_content:
            return package
        parsed = package.parsed_result.model_copy(
            update={"data": {**package.parsed_result.data, "parser_content_revision": "changed"}}
        )
        old = package.parser_receipt
        assert old is not None
        receipt = ParserReceipt.from_parsed_result(
            engine=old.engine,
            parsed_result=parsed,
            canonical_execution_context=old.canonical_execution_context,
            artifact_refs=old.artifact_refs,
            source_artifacts=package.artifact_receipts,
            evidence_ref=old.evidence_ref,
            gate_ref=old.gate_ref,
            provenance_ref=old.provenance_ref,
            evidence_level=old.evidence_level,
            claim_eligibility_ceiling=old.claim_eligibility_ceiling,
            status=old.status,
            limitations=old.limitations,
        )
        return package.model_copy(update={"parsed_result": parsed, "parser_receipt": receipt})

    monkeypatch.setattr(module, "parse_vasp_real_output_directory", observed)
    first = parse(c)
    assert first["result_status"] == "ok", first
    observation += timedelta(days=10)
    later = parse(c, first["result"]["replay_request"])
    assert later["result_status"] == "ok", later
    assert (
        first["result"]["parser_package"]["provenance_event"]["occurred_at"]
        != later["result"]["parser_package"]["provenance_event"]["occurred_at"]
    )
    assert stable_observation(first["result"]) == stable_observation(later["result"])
    changed_content = True
    changed = parse(c)
    assert changed["result_status"] == "ok", changed
    assert changed["result"]["parse_sha256"] != first["result"]["parse_sha256"]
    assert changed["result"]["parser_receipt"] != first["result"]["parser_receipt"]
    assert_no_parsed_result(parse(c, first["result"]["replay_request"]))
