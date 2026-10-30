"""Authorized durable reconciliation removes manual evidence-file preparation."""

import json
import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from test_fixed_state_artifact_materialization_mcp import materialize
from test_fixed_state_materialization_reconciliation_mcp import accepted_case as accepted_case
from test_fixed_state_materialization_reconciliation_mcp import archive_case as archive_case
from test_fixed_state_materialization_reconciliation_mcp import bound_case as bound_case
from test_fixed_state_materialization_reconciliation_mcp import byte_case as byte_case
from test_fixed_state_materialization_reconciliation_mcp import (
    calls,
    files,
    inspect_materialization,
    lose_reply,
    reconcile,
    reconciliation_payload,
)
from test_fixed_state_materialization_reconciliation_mcp import lease_context as lease_context
from test_fixed_state_materialization_reconciliation_mcp import (
    materialization_case as materialization_case,
)
from test_fixed_state_materialization_reconciliation_mcp import preparation_case as preparation_case
from test_fixed_state_materialization_reconciliation_mcp import (
    project_authority_case as project_authority_case,
)
from test_fixed_state_materialization_reconciliation_mcp import publication_case as publication_case
from test_fixed_state_materialization_reconciliation_mcp import (
    queued_publication as queued_publication,
)
from test_fixed_state_materialization_reconciliation_mcp import (
    reconciliation_case as reconciliation_case,
)
from test_ml_candidate_predictions_mcp import _call
from test_project_fixed_state_lifecycle import _change
from test_project_mcp_router import load_chem_mcp_server

TOOL = "ml_train_persist_vasp_state_materialization_reconciliation"


def test_complete_reconciliation_can_be_saved_by_an_explicit_source_tool():
    load_chem_mcp_server()
    from servers.ml_train import tools

    tool = next((t for t in tools() if t.name == TOOL), None)
    assert tool is not None, "verified reconciliation still requires a manual file write"
    assert not tool.annotations["readOnlyHint"] and not tool.annotations["idempotentHint"]
    assert {
        "preparation_path",
        "materialization_project_lease_path",
        "operation_dir",
        "max_total_record_bytes",
    } <= set(tool.input_schema["required"])


def record_payload(c, pin):
    return {
        **reconciliation_payload(c, pin),
        "operation_dir": str(c["archive_evidence"] / "persist-reconciliation"),
        "materialization_project_lease_path": c["materialize_payload"][
            "materialization_project_lease_path"
        ],
        "operator": "synthetic",
        "purpose": "retain the complete original observation for daily recovery",
        "max_total_record_bytes": 2_000_000,
    }


def persist(c, payload):
    return _call(Path(payload["project_root"]), TOOL, payload, c["base"]["base"]["mode"])


def recover_persisted_publications(monkeypatch):
    import test_fixed_state_artifact_materialization_mcp as original

    lose_reply(monkeypatch)
    materialize_original = original.materialize
    saved = []

    def materialize_then_persist(c, payload=None):
        failed = materialize_original(c, payload)
        assert failed["result_status"] != "ok", failed
        request = record_payload(c, failed["result"]["preparation"])
        request["operation_dir"] = str(c["archive_evidence"] / ("persist-" + request["filename"]))
        result = persist(c, request)
        assert result["result_status"] == "ok", result
        saved.append(result["result"]["receipt"])
        return result

    monkeypatch.setattr(original, "materialize", materialize_then_persist)
    return saved


@pytest.fixture
def lost_case(materialization_case, monkeypatch):
    c = materialization_case
    lose_reply(monkeypatch)
    failed = materialize(c)
    assert failed["result_status"] != "ok", failed
    assert failed["result"]["receipt"] is None
    c["persist_payload"] = record_payload(c, failed["result"]["preparation"])
    return c


@pytest.mark.parametrize("preparation_case", ["assist", "reproducible"], indirect=True)
@pytest.mark.parametrize("byte_case", [b"OUTCAR", b"", b"\0\xffbinary"], indirect=True)
def test_verified_original_observation_is_saved_and_read_by_the_original_inspector(
    lost_case, monkeypatch
):
    from servers import ml_state_artifact_materialization as module

    c = lost_case
    monkeypatch.setattr(
        module,
        "materialize_archived_artifact",
        lambda *a, **kw: pytest.fail("original payload republished"),
    )
    snapshot, count = files(c), calls(c)
    result = persist(c, c["persist_payload"])
    assert result["result_status"] == "ok", result
    value = result["result"]
    assert value["local_file_verified"] and value["record_write_attempted"]
    assert not value["materialization_call_attempted"]
    assert value["record_publication_may_have_occurred"]
    operation = Path(c["persist_payload"]["operation_dir"])
    assert {p.name for p in operation.iterdir()} == {
        "reconciliation-intent.json",
        "materialization-reconciliation.json",
    }
    assert value["record_bytes"] == sum(p.stat().st_size for p in operation.iterdir())
    saved = json.loads(Path(value["receipt"]["path"]).read_text())
    assert saved["reconciliation"]["preparation"]["request"]["checkpoint"]
    intent = json.loads((operation / "reconciliation-intent.json").read_text())
    assert intent["authorization_ticket"]["allowed_actions"] == [module.RECORD_ACTION]
    command = json.loads(intent["command"])
    assert command["operation_dir"] == str(operation)
    assert command["reconciliation_sha256"] == value["receipt"]["sha256"]
    assert command["original_artifact"] == c["archived"]["original_artifact"]
    assert all(p.read_bytes() == content for p, content in snapshot.items())
    snapshot = files(c)
    checked = inspect_materialization(c, value["receipt"])
    assert checked["result_status"] == "ok", checked
    assert checked["result"]["materialization_receipt_id"] == value["materialization_receipt_id"]
    assert files(c) == snapshot and calls(c) == count


@pytest.mark.parametrize(
    "fault", ["expired", "revoked", "archive", "profile", "artifacts", "storage"]
)
def test_historical_evidence_never_grants_current_record_write_permission(lost_case, fault):
    c = lost_case
    payload = c["persist_payload"]
    lease = Path(payload["materialization_project_lease_path"])
    if fault == "archive":
        payload["materialization_project_lease_path"] = c["archive_payload"][
            "archive_project_lease_path"
        ]
    else:
        changes = {
            "expired": {"expires_at": (datetime.now(UTC) - timedelta(days=1)).isoformat()},
            "revoked": {"revoked_at": datetime.now(UTC).isoformat()},
            "profile": {"runner_profile_refs": ["other.profile"]},
            "artifacts": {"expected_artifacts": ["vasprun.xml"]},
            "storage": {
                "resource_limits": {**c["base"]["args"]["resource_limits"], "max_storage_gb": 0}
            },
        }[fault]
        _change(lease, **changes)
    before, count = files(c), calls(c)
    result = persist(c, payload)
    assert result["result_status"] != "ok", result
    assert not result["result"]["record_write_attempted"]
    assert not Path(payload["operation_dir"]).exists()
    assert all(p.read_bytes() == raw for p, raw in before.items())
    restored = reconcile(
        c, {"path": payload["preparation_path"], "sha256": payload["preparation_sha256"]}
    )
    assert restored["result_status"] == "ok", restored
    assert calls(c) == count


@pytest.mark.parametrize("fault", ["action", "command", "directory"])
def test_record_ticket_is_bound_to_its_own_action_and_exact_descriptor(
    lost_case, monkeypatch, fault
):
    import yaml
    from servers import authorization as auth

    c = lost_case
    issue = auth.issue_project_operation_ticket

    def spoofed(*args, **kwargs):
        issued = issue(*args, **kwargs)
        path = Path(issued["ticket_path"])
        ticket = yaml.safe_load(path.read_text())
        if fault == "action":
            ticket["allowed_actions"] = ["artifact.materialize", "materialize"]
        elif fault == "command":
            ticket["allowed_commands"] = ["*"]
        else:
            commands = ticket["allowed_commands"]
            descriptor = next(s for s in commands if s.startswith("{"))
            value = json.loads(descriptor)
            value["operation_dir"] += "-other"
            commands[commands.index(descriptor)] = json.dumps(
                value, sort_keys=True, separators=(",", ":")
            )
        _change(path, **ticket)
        return issued

    monkeypatch.setattr(auth, "issue_project_operation_ticket", spoofed)
    result = persist(c, c["persist_payload"])
    assert result["result_status"] != "ok", result
    assert not result["result"]["record_write_attempted"]
    assert not Path(c["persist_payload"]["operation_dir"]).exists()


@pytest.mark.parametrize(
    "fault", ["exists", "output", "store", "preparation", "outside", "link", "no_environment"]
)
def test_record_paths_require_a_fresh_independent_evidence_namespace(lost_case, monkeypatch, fault):
    c = lost_case
    payload = c["persist_payload"]
    operation = Path(payload["operation_dir"])
    if fault == "exists":
        operation.mkdir()
        (operation / "keep").write_bytes(b"existing record")
    elif fault == "output":
        payload["operation_dir"] = str(
            Path(c["materialize_payload"]["destination_directory"]) / "new-records"
        )
    elif fault == "store":
        payload["operation_dir"] = str(c["archive_evidence"] / "archive-store" / "new-records")
    elif fault == "preparation":
        payload["operation_dir"] = str(Path(payload["preparation_path"]).parent / "new-records")
    elif fault == "outside":
        payload["operation_dir"] = str(Path(payload["project_root"]) / "ungranted-records")
    elif fault == "link":
        destination = operation.with_name("linked-destination")
        destination.mkdir()
        operation.symlink_to(destination, target_is_directory=True)
    else:
        monkeypatch.delenv("CHEM_COMPUTE_EVIDENCE_ROOT")
    snapshot, count = files(c), calls(c)
    result = persist(c, payload)
    assert result["result_status"] != "ok", result
    assert not result["result"]["record_write_attempted"]
    assert not result["result"]["internal_ticket_issue_attempted"]
    assert files(c) == snapshot and calls(c) == count


def test_record_schema_and_integer_budget_fail_before_opening_runtime(lost_case, monkeypatch):
    from chem_compute_core.execution_mode import execution_mode_scope
    from servers import ml_state_artifact_materialization as module

    c = lost_case
    monkeypatch.setattr(module, "_load", lambda *a: pytest.fail("invalid budget opened runtime"))
    for value in (True, 1.0, -1, 128_000_001):
        payload = {**c["persist_payload"], "max_total_record_bytes": value}
        snapshot = files(c)
        result = persist(c, payload)
        assert result["result_status"] != "ok", result
        if result["result"] is not None:
            assert not result["result"]["runtime_store_open_attempted"]
        with execution_mode_scope("assist"):
            direct = module.ml_train_persist_vasp_state_materialization_reconciliation(payload)
        assert direct["status"] == "BLOCK" and not direct["runtime_store_open_attempted"]
        assert files(c) == snapshot


@pytest.mark.parametrize("limit", ["caller", "parent"])
def test_budget_counts_intent_and_complete_document_before_record_writes(lost_case, limit):
    from servers.ml_training_publication import _canonical

    c = lost_case
    payload = c["persist_payload"]
    read = reconcile(
        c, {"path": payload["preparation_path"], "sha256": payload["preparation_sha256"]}
    )
    assert read["result_status"] == "ok", read
    size = len(_canonical(read["result"]["reconciliation_document"]))
    if limit == "caller":
        payload["max_total_record_bytes"] = size
    else:
        _change(
            Path(payload["materialization_project_lease_path"]),
            resource_limits={
                **c["base"]["args"]["resource_limits"],
                "max_storage_gb": (size + 1) / 1024**3,
            },
        )
    result = persist(c, payload)
    assert result["result_status"] != "ok", result
    assert not result["result"]["record_write_attempted"]
    assert not Path(payload["operation_dir"]).exists()


@pytest.mark.parametrize("fault", ["unchanged", "digest", "ctime"])
def test_selected_previous_observation_cannot_be_refreshed(lost_case, fault):
    c = lost_case
    payload = c["persist_payload"]
    read = reconcile(
        c, {"path": payload["preparation_path"], "sha256": payload["preparation_sha256"]}
    )
    assert read["result_status"] == "ok", read
    payload["expected_reconciliation_sha256"] = read["result"]["reconciliation_sha256"]
    if fault == "digest":
        payload["expected_reconciliation_sha256"] = "0" * 64
    elif fault == "ctime":
        target = Path(read["result"]["local_path"])
        os.chmod(target, target.stat().st_mode & 0o777)
    snapshot = files(c)
    result = persist(c, payload)
    if fault == "unchanged":
        assert result["result_status"] == "ok", result
        assert result["result"]["receipt"]["sha256"] == payload["expected_reconciliation_sha256"]
        return
    assert result["result_status"] != "ok", result
    assert not result["result"]["internal_ticket_issue_attempted"]
    assert files(c) == snapshot


@pytest.mark.parametrize("phase", ["intent", "receipt"])
@pytest.mark.parametrize("fault", ["revocation", "source", "file"])
def test_record_boundaries_recheck_current_authority_source_and_first_identity(
    lost_case, monkeypatch, phase, fault
):
    from servers import ml_state_artifact_materialization as module

    c = lost_case
    save = module._Records.save

    def changed(self, name, value):
        pin = save(self, name, value)
        if name == (
            "reconciliation-intent.json" if phase == "intent" else module.RECONCILIATION_FILENAME
        ):
            if fault == "revocation":
                _change(
                    Path(c["persist_payload"]["materialization_project_lease_path"]),
                    revoked_at=datetime.now(UTC).isoformat(),
                )
            elif fault == "source":
                source = Path(c["base"]["config"].publication_binding_path)
                source.write_bytes(source.read_bytes() + b" ")
            else:
                target = Path(c["materialize_payload"]["destination_directory"]) / "OUTCAR"
                os.chmod(target, target.stat().st_mode & 0o777)
        return pin

    monkeypatch.setattr(module._Records, "save", changed)
    result = persist(c, c["persist_payload"])
    assert result["result_status"] != "ok", result
    value = result["result"]
    assert not value["materialization_call_attempted"] and not value["local_file_verified"]
    assert (value["receipt"] is not None) == (phase == "receipt")
    assert value["record_publication_may_have_occurred"] == (phase == "receipt")
    if phase == "receipt":
        snapshot = files(c)
        checked = inspect_materialization(c, value["receipt"])
        assert (checked["result_status"] == "ok") == (fault == "revocation"), checked
        assert files(c) == snapshot


@pytest.mark.parametrize("fault", ["intent", "receipt", "receipt_reply"])
def test_record_interruption_preserves_uncertainty_and_never_retries_or_overwrites(
    lost_case, monkeypatch, fault
):
    from servers import ml_state_artifact_materialization as module
    from servers import ml_training_publication as publication

    c = lost_case
    if fault == "receipt_reply":
        publish = publication.publish_new_bytes

        def interrupted(path, raw, **kwargs):
            result = publish(path, raw, **kwargs)
            if path.name == module.RECONCILIATION_FILENAME:
                raise OSError("PRIVATE_RECORD_REPLY_LOST")
            return result

        monkeypatch.setattr(publication, "publish_new_bytes", interrupted)
    else:
        save = module._Records.save

        def interrupted(self, name, value):
            if name == (
                "reconciliation-intent.json"
                if fault == "intent"
                else module.RECONCILIATION_FILENAME
            ):
                raise OSError("PRIVATE_RECORD_REPLY_LOST")
            return save(self, name, value)

        monkeypatch.setattr(module._Records, "save", interrupted)
    failed = persist(c, c["persist_payload"])
    assert failed["result_status"] != "ok", failed
    assert "PRIVATE_RECORD_REPLY_LOST" not in json.dumps(failed)
    value = failed["result"]
    assert value["receipt"] is None
    assert value["record_publication_may_have_occurred"] == (None if fault != "intent" else False)
    snapshot, count = files(c), calls(c)
    repeated = persist(c, c["persist_payload"])
    assert repeated["result_status"] != "ok", repeated
    assert not repeated["result"]["record_write_attempted"]
    assert files(c) == snapshot and calls(c) == count
    if fault == "receipt_reply":
        attempt = next(
            r
            for r in value["record_attempts"]
            if r["path"].endswith(module.RECONCILIATION_FILENAME)
        )
        assert not attempt["publication_confirmed"]
        checked = inspect_materialization(c, {k: attempt[k] for k in ("path", "sha256")})
        assert checked["result_status"] == "ok", checked
        assert files(c) == snapshot


def test_persisted_composite_recovers_in_a_new_source_process_without_current_write_authority(
    lost_case, tmp_path, monkeypatch
):
    c = lost_case
    saved = persist(c, c["persist_payload"])
    assert saved["result_status"] == "ok", saved
    pin = saved["result"]["receipt"]
    _change(
        Path(c["persist_payload"]["materialization_project_lease_path"]),
        expires_at=(datetime.now(UTC) - timedelta(days=1)).isoformat(),
    )
    payload = reconciliation_payload(
        c,
        {
            "path": c["persist_payload"]["preparation_path"],
            "sha256": c["persist_payload"]["preparation_sha256"],
        },
    )
    payload.pop("preparation_path")
    payload.pop("preparation_sha256")
    payload.update(receipt_path=pin["path"], receipt_sha256=pin["sha256"])
    manifest = tmp_path / "persisted-restart.json"
    manifest.write_text(
        json.dumps(
            {
                "arguments": payload,
                "profile": c["executors"][-1].transport_profile.model_dump(mode="json"),
            }
        )
    )
    script = tmp_path / "inspect_persisted.py"
    script.write_text("""import json
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[2])
from test_project_mcp_router import load_chem_mcp_server
from chem_compute_ops.ssh_slurm_runner import SshSlurmRunner, SshSlurmTransportProfile
from chem_compute_ops.local_artifact_store import LocalArtifactStoreAdapter
router = load_chem_mcp_server()
from servers import ml_state_reconciliation as runtime
from servers import authorization as auth
from servers.ml_training_publication import _Records
c = json.loads(Path(sys.argv[1]).read_text())
profile = SshSlurmTransportProfile.model_validate(c['profile'])
def forbidden(*a, **kw):
    raise AssertionError('historical inspector cannot execute or write')
class Forbidden:
    transport_profile = profile
    run = forbidden
runtime._transport_profile = lambda: profile
runtime._runner = lambda p, store, namespace: SshSlurmRunner(transport_profile=p, executor=Forbidden(), state_store=store, state_namespace=namespace)
LocalArtifactStoreAdapter.write = forbidden
_Records.save = forbidden
auth.issue_project_operation_ticket = forbidden
result = router.chem_compute_call_tool({'server':'ml-train','tool':'ml_train_inspect_vasp_state_materialization','execution_mode':'assist','arguments':c['arguments']})
print(json.dumps(result))
""")
    compile(script.read_text(), str(script), "exec")
    snapshot = files(c)
    response = subprocess.run(
        [sys.executable, str(script), str(manifest), str(Path(__file__).parent)],
        capture_output=True,
        text=True,
        env={
            **{k: v for k, v in os.environ.items() if k != "CHEM_COMPUTE_EVIDENCE_ROOT"},
            "PYTHONDONTWRITEBYTECODE": "1",
        },
        timeout=45,
    )
    assert response.returncode == 0, response.stderr
    result = json.loads(response.stdout)
    assert result["result_status"] == "ok", result
    assert (
        result["result"]["materialization_receipt_id"]
        == saved["result"]["materialization_receipt_id"]
    )
    assert not result["result"]["side_effects_executed"]
    assert files(c) == snapshot


def test_controlled_record_handler_refuses_before_parsing(monkeypatch):
    from chem_compute_core.execution_mode import execution_mode_scope

    load_chem_mcp_server()
    from servers import ml_state_artifact_materialization as module

    monkeypatch.setattr(module, "_schema", lambda **kw: pytest.fail("controlled parsed"))
    with execution_mode_scope("controlled"):
        result = module.ml_train_persist_vasp_state_materialization_reconciliation({})
    assert result["blockers"] == ["state_materialization_daily_mode_required"]
    assert not result["side_effects_executed"]


@pytest.mark.parametrize("phase", ["intent", "publisher_directory", "publisher_link"])
def test_record_directory_replacement_never_redirects_a_write(lost_case, monkeypatch, phase):
    from servers import ml_state_artifact_materialization as module
    from servers import ml_training_publication as publication

    c = lost_case
    operation = Path(c["persist_payload"]["operation_dir"])
    moved = operation.with_name("original-record-directory")
    replacement = operation.with_name("replacement-record-directory")

    def replace_directory():
        operation.rename(moved)
        if phase == "publisher_link":
            replacement.mkdir()
            operation.symlink_to(replacement, target_is_directory=True)
        else:
            operation.mkdir()

    if phase == "intent":
        save = module._Records.save

        def changed(self, name, value):
            pin = save(self, name, value)
            if name == "reconciliation-intent.json":
                replace_directory()
            return pin

        monkeypatch.setattr(module._Records, "save", changed)
    else:
        publish = publication.publish_new_bytes

        def changed(path, raw, **kwargs):
            if path.name == module.RECONCILIATION_FILENAME:
                replace_directory()
                assert kwargs["parent_fd"] is not None
            return publish(path, raw, **kwargs)

        monkeypatch.setattr(publication, "publish_new_bytes", changed)
    snapshot, count = files(c), calls(c)
    failed = persist(c, c["persist_payload"])
    assert failed["result_status"] != "ok", failed
    value = failed["result"]
    assert not value["local_file_verified"] and value["receipt"] is None
    assert value["record_publication_may_have_occurred"] == (False if phase == "intent" else None)
    assert not list(operation.iterdir())
    assert (moved / "reconciliation-intent.json").is_file()
    assert (moved / module.RECONCILIATION_FILENAME).is_file() == (phase != "intent")
    assert all(p.read_bytes() == raw for p, raw in snapshot.items())
    assert calls(c) == count
    if phase != "intent":
        assert not value["record_attempts"][-1]["publication_confirmed"]


@pytest.mark.parametrize("pinned", [False, True])
def test_shared_record_writer_preserves_default_and_optional_pinned_behavior(tmp_path, pinned):
    from contextlib import nullcontext

    from chem_compute_core.file_output import PinnedOutputDirectory

    load_chem_mcp_server()
    from servers.ml_training_publication import _Records

    operation = tmp_path / "records"
    operation.mkdir()
    with PinnedOutputDirectory(operation) if pinned else nullcontext() as directory:
        records = _Records(operation, [tmp_path], "0" * 64, pinned_directory=directory)
        pin = records.save("record.json", {"synthetic": True})
        assert json.loads(Path(pin["path"]).read_text()) == {"synthetic": True}
        assert records.saved == [pin] and records.attempts[0]["publication_confirmed"]
        with pytest.raises(FileExistsError):
            records.save("record.json", {"synthetic": False})
        assert len(records.saved) == 1 and not records.attempts[-1]["publication_confirmed"]
    assert json.loads((operation / "record.json").read_text()) == {"synthetic": True}


def test_shared_record_writer_requires_the_exact_open_pinned_directory(tmp_path):
    from chem_compute_core.file_output import PinnedOutputDirectory

    load_chem_mcp_server()
    from servers.ml_training_publication import _Records

    other = tmp_path / "other"
    other.mkdir()
    with (
        PinnedOutputDirectory(tmp_path) as directory,
        pytest.raises(ValueError, match="directory_mismatch"),
    ):
        _Records(other, [tmp_path], "0" * 64, pinned_directory=directory)
    with pytest.raises(ValueError, match="not open"):
        _Records(tmp_path, [tmp_path], "0" * 64, pinned_directory=directory)
