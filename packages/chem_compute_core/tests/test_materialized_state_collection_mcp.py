"""Original saved materializations feed energy preparation without hand-filled IDs."""

import copy
import json
import os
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
from test_ml_candidate_predictions_mcp import _call
from test_ml_feedback_mcp import _files
from test_project_mcp_router import load_chem_mcp_server

TOOL = "ml_train_prepare_materialized_state_collection"


@pytest.fixture
def materialized_energy_case(reconciliation_case):
    c = _materialized_energy_case(reconciliation_case)
    c["energy_request"] = energy_request(c)
    return c


def recover(c, payload=None):
    return _call(
        Path(c["energy_request"]["project_root"]),
        TOOL,
        payload or c["energy_request"],
        c["base"]["base"]["mode"],
    )


def energy_request(c):
    payload = copy.deepcopy(c["read_payload"])
    for field in ("filename", "max_bytes", "project_lease_path"):
        payload.pop(field)
    return {
        **payload,
        "materializations": c["energy_pins"],
        "max_total_bytes": 1_000_000,
        "energy_selection": {
            "energy_kind": "free_energy",
            "reference_state_refs": ["reference.synthetic.v1"],
        },
    }


def test_materialized_state_collection_is_a_readonly_source_tool():
    load_chem_mcp_server()
    from servers.ml_train import tools

    tool = next((t for t in tools() if t.name == TOOL), None)
    assert tool is not None, "saved materialization receipts have no energy preparation consumer"
    assert tool.annotations["readOnlyHint"] and tool.annotations["idempotentHint"]


@pytest.mark.parametrize("preparation_case", ["assist", "reproducible"], indirect=True)
def test_original_receipts_derive_complete_energy_source_and_replay(materialized_energy_case):
    from test_ml_state_collection_mcp import _review

    from chem_compute_vasp import modeling

    c = materialized_energy_case
    snapshot, count = files(c), calls(c)
    project_snapshot = _files(Path(c["energy_request"]["project_root"]))
    result = recover(c)
    assert result["result_status"] == "ok", result
    value = result["result"]
    source = value["source"]
    assert source["artifact_bundle"] == c["collection"]["artifact_bundle"]
    assert source["task_id"] == c["base"]["spec"].task_id
    assert source["run_id"] == c["base"]["handle"].run_id
    assert source["output_directory"] == c["energy_output"]
    assert len(value["materialization_receipt_ids"]) == 7
    assert value["original_collection_verified"] and not value["side_effects_executed"]
    assert not value["review_gates_created"] and not value["runner_dispatch_permitted"]
    bound = modeling.bind_vasp_collected_energy_state(_review(source))
    assert bound.request.artifact_bundle.model_dump(mode="json") == source["artifact_bundle"]
    again = recover(c, value["replay_request"])
    assert again["result_status"] == "ok", again
    assert again["result"] == value
    assert files(c) == snapshot and calls(c) == count
    assert _files(Path(c["energy_request"]["project_root"])) == project_snapshot


def test_bad_requests_and_source_pins_cannot_prepare_energy(materialized_energy_case):
    c = materialized_energy_case
    snapshot, count = files(c), calls(c)
    mutations = []
    for field, values in {
        "max_total_bytes": [True, 1.0, "1000000", -1, 0, 256 * 1024**2 + 1],
        "expected_runtime_sha256": ["0" * 64],
        "expected_collection_sha256": ["0" * 64],
        "expected_recovery_sha256": ["0" * 64],
        "task_id": ["unknown.task"],
        "run_id": ["caller.run"],
        "source": [{}],
        "artifact_bundle": [{}],
        "input_file_artifact_ids": [{}],
        "ticket_paths": [[]],
    }.items():
        for value in values:
            request = copy.deepcopy(c["energy_request"])
            request[field] = value
            mutations.append(request)
    for fault in ("missing", "extra", "swap", "checkpoint", "receipt", "outside", "reference"):
        request = copy.deepcopy(c["energy_request"])
        pins = request["materializations"]
        if fault == "missing":
            pins.pop("INCAR")
        elif fault == "extra":
            pins["unrelated"] = pins["OUTCAR"]
        elif fault == "swap":
            pins["OUTCAR"], pins["INCAR"] = pins["INCAR"], pins["OUTCAR"]
        elif fault in {"checkpoint", "receipt"}:
            pins["OUTCAR"][fault + "_sha256"] = "0" * 64
        elif fault == "outside":
            pins["OUTCAR"]["receipt_path"] = str(
                Path(c["energy_output"]).parent.parent / "outside.json"
            )
        else:
            request["energy_selection"]["reference_state_refs"] = []
        mutations.append(request)
    for request in mutations:
        result = recover(c, request)
        assert result["result_status"] != "ok", request
        assert not (result.get("result") or {}).get("side_effects_executed", False)
    assert files(c) == snapshot and calls(c) == count


@pytest.mark.parametrize(
    "fault",
    ["bytes", "file_identity", "directory_identity", "after_prepare", "history_after_prepare"],
)
def test_changed_materialized_identity_blocks_recovery(
    materialized_energy_case, monkeypatch, fault
):
    c = materialized_energy_case
    path = Path(c["energy_output"]) / "INCAR"

    def change():
        if fault == "history_after_prepare":
            from test_ml_collected_feedback_mcp import _mutate_task

            publication = c["base"]["base"]["request"]
            database = publication["admission_request"]["plan_request"]["preparation_request"][
                "queue_database_path"
            ]
            _mutate_task(
                database, c["base"]["spec"].task_id, lambda row: row.update(state="failed")
            )
        elif fault == "bytes":
            path.write_bytes(b"changed")
        elif fault == "directory_identity":
            directory = path.parent
            directory.rename(directory.with_name("old-materialized"))
            directory.mkdir()
            for item in directory.with_name("old-materialized").iterdir():
                (directory / item.name).write_bytes(item.read_bytes())
        else:
            path.rename(path.with_name("old-INCAR"))
            path.write_bytes(path.with_name("old-INCAR").read_bytes())

    if fault in {"after_prepare", "history_after_prepare"}:
        from servers import ml_materialized_state_collection as module

        prepare = module.ml_train_prepare_published_state_collection

        def drift(*args, **kwargs):
            result = prepare(*args, **kwargs)
            assert result["status"] == "ok", result
            change()
            return result

        monkeypatch.setattr(module, "ml_train_prepare_published_state_collection", drift)
    else:
        change()
    count = calls(c)
    result = recover(c)
    assert result["result_status"] != "ok", result
    assert not result["result"]["side_effects_executed"] and calls(c) == count


def test_individually_valid_receipts_require_one_directory(materialized_energy_case):
    from test_fixed_state_artifact_materialization_mcp import materialize

    c = materialized_energy_case
    name = c["materialize_payload"]["filename"]
    output = Path(c["energy_output"]).with_name("other-materialized")
    output.mkdir()
    payload = copy.deepcopy(c["materialize_payload"])
    payload.update(
        destination_directory=str(output), operation_dir=str(output.with_name("other-op"))
    )
    value = materialize(c, payload)
    assert value["result_status"] == "ok", value
    request = copy.deepcopy(c["energy_request"])
    request["materializations"][name].update(
        receipt_path=value["result"]["receipt"]["path"],
        receipt_sha256=value["result"]["receipt"]["sha256"],
    )
    snapshot, count = files(c), calls(c)
    result = recover(c, request)
    assert result["result_status"] != "ok", result
    assert files(c) == snapshot and calls(c) == count


def test_historical_read_survives_expired_authority_and_new_process(
    materialized_energy_case, monkeypatch, tmp_path
):
    from test_project_fixed_state_lifecycle import _change

    c = materialized_energy_case
    for path in (
        c["base"]["lease"],
        c["archive_payload"]["archive_project_lease_path"],
        c["materialize_payload"]["materialization_project_lease_path"],
    ):
        _change(
            Path(path),
            expires_at=(datetime.now(UTC) - timedelta(days=1)).isoformat(),
            revoked_at=datetime.now(UTC).isoformat(),
        )
    monkeypatch.delenv("CHEM_COMPUTE_EVIDENCE_ROOT", raising=False)
    value = recover(c)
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
        raise AssertionError('energy preparation invoked executor')
runtime._transport_profile = lambda: profile
runtime._runner = lambda p, store, namespace: SshSlurmRunner(transport_profile=p, executor=Forbidden(), state_store=store, state_namespace=namespace)
print(json.dumps(router.chem_compute_call_tool({'server':'ml-train','tool':'ml_train_prepare_materialized_state_collection','execution_mode':'assist','arguments':c['arguments']})))
""")
    snapshot, count = files(c), calls(c)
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
    assert restored["result"] == value["result"]
    assert files(c) == snapshot and calls(c) == count


def test_controlled_refuses_before_schema_or_runtime(monkeypatch):
    from chem_compute_core.execution_mode import execution_mode_scope

    load_chem_mcp_server()
    from servers import ml_materialized_state_collection as module

    monkeypatch.setattr(module, "_schema", lambda: pytest.fail("controlled parsed"))
    with execution_mode_scope("controlled"):
        result = module.ml_train_prepare_materialized_state_collection({})
    assert result["blockers"] == ["materialized_state_collection_daily_mode_required"]
    assert not result["readback_attempted"]
