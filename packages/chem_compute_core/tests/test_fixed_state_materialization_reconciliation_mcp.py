"""Daily lost-reply recovery retains original preparations without new writes."""

import copy
import json
import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path

import pytest
from test_fixed_state_artifact_materialization_mcp import accepted_case as accepted_case
from test_fixed_state_artifact_materialization_mcp import archive_case as archive_case
from test_fixed_state_artifact_materialization_mcp import bound_case as bound_case
from test_fixed_state_artifact_materialization_mcp import byte_case as byte_case
from test_fixed_state_artifact_materialization_mcp import (
    calls,
    files,
    inspect_materialization,
    materialize,
)
from test_fixed_state_artifact_materialization_mcp import lease_context as lease_context
from test_fixed_state_artifact_materialization_mcp import (
    materialization_case as materialization_case,
)
from test_fixed_state_artifact_materialization_mcp import preparation_case as preparation_case
from test_fixed_state_artifact_materialization_mcp import (
    project_authority_case as project_authority_case,
)
from test_fixed_state_artifact_materialization_mcp import publication_case as publication_case
from test_fixed_state_artifact_materialization_mcp import queued_publication as queued_publication
from test_fixed_state_artifact_materialization_mcp import reconciliation_case as reconciliation_case
from test_ml_candidate_predictions_mcp import _call
from test_project_fixed_state_lifecycle import _change

TOOL = "ml_train_reconcile_vasp_state_materialization"


def reconciliation_payload(c, pin):
    payload = copy.deepcopy(c["read_payload"])
    payload.pop("project_lease_path")
    payload.update(
        checkpoint_path=c["archived"]["checkpoint"]["path"],
        checkpoint_sha256=c["archived"]["checkpoint"]["sha256"],
        preparation_path=pin["path"],
        preparation_sha256=pin["sha256"],
    )
    return payload


def reconcile(c, pin, payload=None):
    return _call(
        Path(c["read_payload"]["project_root"]),
        TOOL,
        payload or reconciliation_payload(c, pin),
        c["base"]["base"]["mode"],
    )


def retain(c, result):
    from servers.ml_training_publication import _canonical

    value = result["result"]
    raw = _canonical(value["reconciliation_document"])
    assert sha256(raw).hexdigest() == value["reconciliation_sha256"]
    path = Path(c["materialize_payload"]["operation_dir"]) / "caller-retained-reconciliation.json"
    with path.open("xb") as stream:
        stream.write(raw)
    return {"path": str(path), "sha256": sha256(raw).hexdigest()}


def lose_reply(monkeypatch):
    from chem_compute_ops import artifact_local_materialization as ops

    publish = ops.publish_new_bytes

    def interrupted(*args, **kwargs):
        publish(*args, **kwargs)
        raise OSError("PRIVATE_LOST_PUBLICATION_REPLY")

    monkeypatch.setattr(ops, "publish_new_bytes", interrupted)


def recover_publications(monkeypatch):
    """Fixture actor explicitly retains every full reconciliation for downstream pins."""
    import test_fixed_state_artifact_materialization_mcp as original

    lose_reply(monkeypatch)
    recovered = []
    original_materialize = original.materialize

    def materialize_then_reconcile(c, payload=None):
        failed = original_materialize(c, payload)
        assert failed["result_status"] != "ok", failed
        assert failed["result"]["receipt"] is None
        result = reconcile(c, failed["result"]["preparation"])
        assert result["result_status"] == "ok", result
        result["result"]["receipt"] = retain(c, result)
        recovered.append(result["result"]["receipt"])
        return result

    monkeypatch.setattr(original, "materialize", materialize_then_reconcile)
    return recovered


@pytest.mark.parametrize("preparation_case", ["assist", "reproducible"], indirect=True)
@pytest.mark.parametrize("byte_case", [b"OUTCAR", b"", b"\0\xffbinary"], indirect=True)
def test_lost_reply_is_explicitly_reconciled_without_authority_or_writes(
    materialization_case, monkeypatch
):
    from servers import authorization as auth
    from servers import ml_state_artifact_materialization as module

    c = materialization_case
    lose_reply(monkeypatch)
    failed = materialize(c)
    assert failed["result_status"] != "ok", failed
    assert "PRIVATE_LOST_PUBLICATION_REPLY" not in json.dumps(failed)
    value = failed["result"]
    assert value["receipt"] is None and value["preparation"] is not None
    assert value["publication_may_have_occurred"]
    _change(
        Path(c["materialize_payload"]["materialization_project_lease_path"]),
        expires_at=(datetime.now(UTC) - timedelta(days=1)).isoformat(),
    )
    monkeypatch.delenv("CHEM_COMPUTE_EVIDENCE_ROOT")

    def forbidden(*args, **kwargs):
        raise AssertionError("historical reconciliation cannot write or issue tickets")

    monkeypatch.setattr(module._Records, "save", forbidden)
    monkeypatch.setattr(auth, "issue_project_operation_ticket", forbidden)
    snapshot, count = files(c), calls(c)
    result = reconcile(c, value["preparation"])
    assert result["result_status"] == "ok", result
    restored = result["result"]
    assert restored["local_file_verified"] and not restored["side_effects_executed"]
    assert not restored["internal_ticket_issue_attempted"]
    assert not restored["operation_directory_claimed"] and not restored["records"]
    composite = restored["reconciliation_document"]["reconciliation"]
    assert composite["preparation"]["authorization_receipt"]["gate_status"] == "pass"
    assert composite["receipt"]["original_artifact"] == c["archived"]["original_artifact"]
    assert files(c) == snapshot and calls(c) == count
    pin = retain(c, result)  # Explicit caller persistence, outside the read-only tool.
    snapshot = files(c)
    checked = inspect_materialization(c, pin)
    assert checked["result_status"] == "ok", checked
    assert checked["result"]["materialization_receipt_id"] == composite["receipt"]["receipt_id"]
    assert files(c) == snapshot and calls(c) == count


@pytest.mark.parametrize("fault", ["save", "revocation", "source"])
def test_preparation_persistence_and_postsave_guards_precede_final_publication(
    materialization_case, monkeypatch, fault
):
    from servers import ml_state_artifact_materialization as module

    c = materialization_case
    save = module._Records.save

    def changed(self, name, value):
        if name != "materialization-prepared.json":
            return save(self, name, value)
        target = Path(c["materialize_payload"]["destination_directory"]) / "OUTCAR"
        assert not target.exists()
        staging = value["preparation"]["staging_filename"]
        assert target.with_name(staging).read_bytes() == c["content"]
        if fault == "save":
            raise OSError("preparation persistence unavailable")
        pin = save(self, name, value)
        if fault == "revocation":
            _change(
                Path(c["materialize_payload"]["materialization_project_lease_path"]),
                revoked_at=datetime.now(UTC).isoformat(),
            )
        else:
            path = Path(c["base"]["config"].publication_binding_path)
            path.write_bytes(path.read_bytes() + b" ")
        return pin

    monkeypatch.setattr(module._Records, "save", changed)
    result = materialize(c)
    assert result["result_status"] != "ok", result
    assert not list(Path(c["materialize_payload"]["destination_directory"]).iterdir())
    assert result["result"]["receipt"] is None


@pytest.mark.parametrize(
    "fault", ["pin", "source", "budget", "outside", "inode", "missing", "alias", "content"]
)
def test_explicit_preparation_cannot_adopt_wrong_source_scope_or_file(
    materialization_case, monkeypatch, fault
):
    c = materialization_case
    lose_reply(monkeypatch)
    failed = materialize(c)
    pin = failed["result"]["preparation"]
    assert pin is not None, failed
    payload = reconciliation_payload(c, pin)
    target = Path(c["materialize_payload"]["destination_directory"]) / "OUTCAR"
    if fault == "pin":
        payload["preparation_sha256"] = "0" * 64
    elif fault == "source":
        payload["expected_collection_sha256"] = "0" * 64
    elif fault == "budget":
        payload["max_bytes"] = 0
    elif fault == "outside":
        payload["preparation_path"] = str(Path(c["read_payload"]["project_root"]) / "not-scoped")
    elif fault == "inode":
        identity = target.stat()
        content = target.read_bytes()
        target.rename(target.with_name("held-original"))
        target.write_bytes(content)
        os.utime(target, ns=(identity.st_atime_ns, identity.st_mtime_ns))
    elif fault == "missing":
        target.rename(target.with_name("held-original"))
    elif fault == "alias":
        os.link(target, target.with_name("remaining-staging-alias"))
    else:
        target.write_bytes(b"changed")
    snapshot, count = files(c), calls(c)
    result = reconcile(c, pin, payload)
    assert result["result_status"] != "ok", result
    assert not result["result"]["local_file_verified"]
    assert files(c) == snapshot and calls(c) == count


def test_complete_reconciliation_reader_rejects_later_ctime_change(
    materialization_case, monkeypatch
):
    c = materialization_case
    lose_reply(monkeypatch)
    failed = materialize(c)
    result = reconcile(c, failed["result"]["preparation"])
    assert result["result_status"] == "ok", result
    pin = retain(c, result)
    assert inspect_materialization(c, pin)["result_status"] == "ok"
    target = Path(result["result"]["local_path"])
    os.chmod(target, target.stat().st_mode & 0o777)
    snapshot, count = files(c), calls(c)
    checked = inspect_materialization(c, pin)
    assert checked["result_status"] != "ok", checked
    assert files(c) == snapshot and calls(c) == count


def test_prepared_and_complete_recovery_restart_without_transport_or_storage_writes(
    materialization_case, tmp_path, monkeypatch
):
    c = materialization_case
    lose_reply(monkeypatch)
    failed = materialize(c)
    payload = reconciliation_payload(c, failed["result"]["preparation"])
    source = tmp_path / "restart-preparation.json"
    source.write_text(
        json.dumps(
            {
                "arguments": payload,
                "profile": c["executors"][-1].transport_profile.model_dump(mode="json"),
            }
        )
    )
    script = tmp_path / "reconcile_after_restart.py"
    script.write_text("""import json
import sys
from pathlib import Path
from datetime import UTC, datetime, timedelta
sys.path.insert(0, sys.argv[2])
from test_project_mcp_router import load_chem_mcp_server
from chem_compute_ops.ssh_slurm_runner import SshSlurmRunner, SshSlurmTransportProfile
from chem_compute_ops.local_artifact_store import LocalArtifactStoreAdapter
from chem_compute_ops import artifact_local_materialization as ops
router = load_chem_mcp_server()
from servers import ml_state_reconciliation as runtime
from servers import authorization as auth
from servers.ml_training_publication import _Records
c = json.loads(Path(sys.argv[1]).read_text())
profile = SshSlurmTransportProfile.model_validate(c['profile'])
def forbidden(*args, **kwargs):
    raise AssertionError('read-only restart cannot execute or write')
class Forbidden:
    transport_profile = profile
    run = forbidden
runtime._transport_profile = lambda: profile
runtime._runner = lambda p, store, namespace: SshSlurmRunner(transport_profile=p, executor=Forbidden(), state_store=store, state_namespace=namespace)
LocalArtifactStoreAdapter.write = forbidden
_Records.save = forbidden
auth.issue_project_operation_ticket = forbidden
admission = ops._admission
ops._admission = lambda *a, **kw: admission(*a, **({'now': datetime.now(UTC) + timedelta(days=3650)} if 'now' not in kw else kw))
result = router.chem_compute_call_tool({'server':'ml-train','tool':sys.argv[3],'execution_mode':'assist','arguments':c['arguments']})
print(json.dumps(result))
""")
    env = {k: v for k, v in os.environ.items() if k != "CHEM_COMPUTE_EVIDENCE_ROOT"}
    env["PYTHONDONTWRITEBYTECODE"] = "1"

    def restarted(tool):
        snapshot = files(c)
        response = subprocess.run(
            [sys.executable, str(script), str(source), str(Path(__file__).parent), tool],
            capture_output=True,
            text=True,
            env=env,
            timeout=45,
        )
        assert response.returncode == 0, response.stderr
        result = json.loads(response.stdout)
        assert result["result_status"] == "ok", result
        assert not result["result"]["side_effects_executed"]
        assert files(c) == snapshot
        return result

    result = restarted(TOOL)
    pin = retain(c, result)
    payload.pop("preparation_path")
    payload.pop("preparation_sha256")
    payload.update(receipt_path=pin["path"], receipt_sha256=pin["sha256"])
    value = json.loads(source.read_text())
    value["arguments"] = payload
    source.write_text(json.dumps(value))
    checked = restarted("ml_train_inspect_vasp_state_materialization")
    assert (
        checked["result"]["materialization_receipt_id"]
        == result["result"]["materialization_receipt_id"]
    )


@pytest.mark.parametrize("fault", ["version", "source", "extra"])
def test_preparation_wrapper_integrity_is_checked_even_with_a_new_byte_pin(
    materialization_case, monkeypatch, fault
):
    from servers.ml_training_publication import _canonical

    c = materialization_case
    lose_reply(monkeypatch)
    failed = materialize(c)
    pin = failed["result"]["preparation"]
    value = json.loads(Path(pin["path"]).read_text())
    if fault == "version":
        value["schema_version"] = "chem.compute.ml.state-artifact-materialization-receipt.v1"
    elif fault == "source":
        value["source_sha256"] = "0" * 64
    else:
        value["untrusted"] = True
    path = Path(pin["path"]).with_name("caller-replaced-preparation.json")
    raw = _canonical(value)
    path.write_bytes(raw)
    snapshot, count = files(c), calls(c)
    result = reconcile(c, {"path": str(path), "sha256": sha256(raw).hexdigest()})
    assert result["result_status"] != "ok", result
    assert files(c) == snapshot and calls(c) == count


def test_returned_reconciliation_obeys_the_same_record_read_budget(
    materialization_case, monkeypatch
):
    from servers import ml_state_artifact_materialization as module

    c = materialization_case
    lose_reply(monkeypatch)
    failed = materialize(c)
    pin = failed["result"]["preparation"]
    monkeypatch.setattr(module, "MAX_RECORD_BYTES", Path(pin["path"]).stat().st_size + 1)
    snapshot, count = files(c), calls(c)
    result = reconcile(c, pin)
    assert result["result_status"] != "ok", result
    assert "reconciliation_document" not in result["result"]
    assert files(c) == snapshot and calls(c) == count


def test_controlled_reconciliation_refuses_before_schema_or_runtime(monkeypatch):
    from chem_compute_core.execution_mode import execution_mode_scope
    from test_project_mcp_router import load_chem_mcp_server

    load_chem_mcp_server()
    from servers import ml_state_artifact_materialization as module

    monkeypatch.setattr(module, "_schema", lambda **kw: pytest.fail("controlled parsed"))
    with execution_mode_scope("controlled"):
        result = module.ml_train_reconcile_vasp_state_materialization({})
    assert result["blockers"] == ["state_materialization_daily_mode_required"]
    assert not result["side_effects_executed"]
