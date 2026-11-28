"""Daily materialization over original synthetic archives and external local files."""

import copy
import json
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path

import pytest
from test_fixed_state_artifact_archive_mcp import accepted_case as accepted_case
from test_fixed_state_artifact_archive_mcp import archive
from test_fixed_state_artifact_archive_mcp import archive_case as archive_case
from test_fixed_state_artifact_archive_mcp import bound_case as bound_case
from test_fixed_state_artifact_archive_mcp import byte_case as byte_case
from test_fixed_state_artifact_archive_mcp import lease_context as lease_context
from test_fixed_state_artifact_archive_mcp import preparation_case as preparation_case
from test_fixed_state_artifact_archive_mcp import project_authority_case as project_authority_case
from test_fixed_state_artifact_archive_mcp import publication_case as publication_case
from test_fixed_state_artifact_archive_mcp import queued_publication as queued_publication
from test_fixed_state_artifact_archive_mcp import reconciliation_case as reconciliation_case
from test_ml_candidate_predictions_mcp import _call
from test_project_fixed_state_lifecycle import _change
from test_project_mcp_router import load_chem_mcp_server


def test_original_archive_materialization_and_inspection_are_callable_source_tools():
    load_chem_mcp_server()
    from servers.ml_train import tools

    found = {t.name: t for t in tools()}
    assert "ml_train_materialize_vasp_state_artifact" in found
    assert "ml_train_inspect_vasp_state_materialization" in found
    assert not found["ml_train_materialize_vasp_state_artifact"].annotations["readOnlyHint"]
    assert found["ml_train_inspect_vasp_state_materialization"].annotations["readOnlyHint"]


def test_prepared_publication_has_an_explicit_readonly_source_reconciler():
    load_chem_mcp_server()
    from servers.ml_train import tools

    tool = next(
        (t for t in tools() if t.name == "ml_train_reconcile_vasp_state_materialization"), None
    )
    assert tool is not None, "daily publication cannot recover its retained preparation"
    assert tool.annotations["readOnlyHint"] and tool.annotations["idempotentHint"]
    assert {"preparation_path", "preparation_sha256"} <= set(tool.input_schema["required"])
    assert "materialization_project_lease_path" not in tool.input_schema["properties"]


@pytest.fixture
def materialization_case(archive_case, request):
    from chem_compute_ops.artifact_local_materialization import ARTIFACT_MATERIALIZATION_PROFILE
    from servers import authorization as auth

    c = archive_case
    filename = getattr(request, "param", "OUTCAR")
    if filename != "OUTCAR":
        import base64

        from chem_compute_ops.ssh_slurm_runner import RemoteCommandResult

        c["archive_payload"]["filename"] = filename
        c["read_payload"]["filename"] = filename
        c["content"] = filename.encode()
        response = json.loads(c["responses"][0].stdout)
        response.update(
            filename=filename,
            sha256=sha256(c["content"]).hexdigest(),
            byte_size=len(c["content"]),
            content_base64=base64.b64encode(c["content"]).decode("ascii"),
        )
        c["responses"][:] = [RemoteCommandResult(0, json.dumps(response))]
    archived = archive(c)
    assert archived["result_status"] == "ok", archived
    c["archived"] = archived["result"]
    output = c["archive_evidence"] / "materialized-files"
    output.mkdir()
    created = auth.authorization_create_project_lease(
        {
            **c["base"]["args"],
            "lease_id": "synthetic.materialization",
            "target": "local",
            "allowed_operations": ["materialize"],
            "runner_profile_refs": [ARTIFACT_MATERIALIZATION_PROFILE],
        }
    )
    payload = copy.deepcopy(c["read_payload"])
    payload.pop("project_lease_path")
    payload.update(
        checkpoint_path=c["archived"]["checkpoint"]["path"],
        checkpoint_sha256=c["archived"]["checkpoint"]["sha256"],
        destination_directory=str(output),
        operation_dir=str(output.with_name("materialization-attempt")),
        materialization_project_lease_path=created["lease_path"],
        operator="synthetic",
        purpose="bounded synthetic original-file materialization",
    )
    c["materialize_payload"] = payload
    return c


def materialize(c, payload=None):
    return _call(
        Path(c["read_payload"]["project_root"]),
        "ml_train_materialize_vasp_state_artifact",
        payload or c["materialize_payload"],
        c["base"]["base"]["mode"],
    )


def inspect_materialization(c, pinned):
    payload = copy.deepcopy(c["read_payload"])
    payload.pop("project_lease_path")
    payload.update(
        checkpoint_path=c["archived"]["checkpoint"]["path"],
        checkpoint_sha256=c["archived"]["checkpoint"]["sha256"],
        receipt_path=pinned["path"],
        receipt_sha256=pinned["sha256"],
    )
    return _call(
        Path(payload["project_root"]),
        "ml_train_inspect_vasp_state_materialization",
        payload,
        c["base"]["base"]["mode"],
    )


def files(c):
    return {p: p.read_bytes() for p in c["archive_evidence"].rglob("*") if p.is_file()}


def calls(c):
    return sum(len(e.calls) for e in c["executors"])


@pytest.mark.parametrize("preparation_case", ["assist", "reproducible"], indirect=True)
@pytest.mark.parametrize(
    "byte_case", [b"OUTCAR", b"", b"\0\xffbinary"], ids=["text", "empty", "binary"], indirect=True
)
def test_materialize_original_archive_and_inspect_readonly_without_collect_or_archive_permission(
    materialization_case,
):
    c = materialization_case
    for lease in (c["base"]["lease"], Path(c["archive_payload"]["archive_project_lease_path"])):
        _change(lease, revoked_at=datetime.now(UTC).isoformat())
    before = calls(c)
    result = materialize(c)
    assert result["result_status"] == "ok", result
    value = result["result"]
    assert value["local_file_verified"] and value["publication_may_have_occurred"]
    assert Path(value["local_path"]).read_bytes() == c["content"]
    assert value["original_artifact"] == c["archived"]["original_artifact"]
    assert value["archived_artifact"] == c["archived"]["archived_artifact"]
    assert not value["artifact_read_attempted"] and not value["object_write_attempted"]
    assert calls(c) == before
    snapshot = files(c)
    recovered = inspect_materialization(c, value["receipt"])
    assert recovered["result_status"] == "ok", recovered
    assert recovered["result"]["materialization_receipt_id"] == value["materialization_receipt_id"]
    assert not recovered["result"]["side_effects_executed"]
    assert files(c) == snapshot and calls(c) == before


@pytest.mark.parametrize(
    "fault",
    [
        "missing",
        "archive_lease",
        "collect_lease",
        "expired",
        "revoked",
        "target",
        "operation",
        "engine",
        "profile",
        "artifacts",
        "storage",
        "future_created",
    ],
)
def test_independent_current_materialization_authority_enforced_before_publication(
    materialization_case, fault
):
    c = materialization_case
    payload = c["materialize_payload"]
    lease = Path(payload["materialization_project_lease_path"])
    if fault == "missing":
        payload["materialization_project_lease_path"] = str(lease.with_name("missing.yaml"))
    elif fault in {"archive_lease", "collect_lease"}:
        payload["materialization_project_lease_path"] = c["archive_payload"][
            "archive_project_lease_path" if fault == "archive_lease" else "project_lease_path"
        ]
    else:
        changes = {
            "expired": {"expires_at": (datetime.now(UTC) - timedelta(days=1)).isoformat()},
            "revoked": {"revoked_at": datetime.now(UTC).isoformat()},
            "target": {"target": "other.invalid"},
            "operation": {"allowed_operations": ["archive"]},
            "engine": {"engines": ["ml"]},
            "profile": {"runner_profile_refs": ["other.profile"]},
            "artifacts": {"expected_artifacts": ["vasprun.xml"]},
            "storage": {
                "resource_limits": {**c["base"]["args"]["resource_limits"], "max_storage_gb": 0}
            },
            "future_created": {"created_at": (datetime.now(UTC) + timedelta(days=1)).isoformat()},
        }[fault]
        _change(lease, **changes)
    before = calls(c)
    result = materialize(c)
    assert result["result_status"] != "ok", result
    assert not result["result"]["materialization_call_attempted"]
    assert list(Path(payload["destination_directory"]).iterdir()) == []
    assert not Path(payload["operation_dir"]).exists()
    assert calls(c) == before


@pytest.mark.parametrize(
    "fault",
    [
        "outside",
        "missing_directory",
        "directory_link",
        "operation_exists",
        "operation_link",
        "overlap_output",
        "overlap_store",
        "same_file",
        "different_file",
        "file_link",
        "broken_link",
        "checkpoint",
        "max_bytes",
        "float_budget",
        "boolean_budget",
        "caller_ticket",
        "environment",
    ],
)
def test_invalid_materialization_scope_never_publishes_or_transports(
    materialization_case, tmp_path, monkeypatch, fault
):
    c = materialization_case
    payload = c["materialize_payload"]
    directory, operation = Path(payload["destination_directory"]), Path(payload["operation_dir"])
    target = directory / payload["filename"]
    if fault == "outside":
        payload["destination_directory"] = str(tmp_path)
    elif fault == "missing_directory":
        payload["destination_directory"] += "-missing"
    elif fault == "directory_link":
        moved = directory.with_name("moved-output")
        directory.rename(moved)
        directory.symlink_to(moved, target_is_directory=True)
    elif fault == "operation_exists":
        operation.mkdir()
    elif fault == "operation_link":
        operation.symlink_to(directory, target_is_directory=True)
    elif fault == "overlap_output":
        payload["operation_dir"] = str(directory / "operation")
    elif fault == "overlap_store":
        payload["destination_directory"] = c["archive_payload"]["destination"]["profile"][
            "base_uri"
        ].removeprefix("file://")
    elif fault in {"same_file", "different_file"}:
        target.write_bytes(c["content"] if fault == "same_file" else b"different")
    elif fault in {"file_link", "broken_link"}:
        target.symlink_to(
            Path(c["archived"]["checkpoint"]["path"])
            if fault == "file_link"
            else directory / "missing-file"
        )
    elif fault == "checkpoint":
        payload["checkpoint_sha256"] = "0" * 64
    elif fault == "max_bytes":
        payload["max_bytes"] = 1
    elif fault == "float_budget":
        payload["max_bytes"] = float(payload["max_bytes"])
    elif fault == "boolean_budget":
        payload["max_bytes"] = True
    elif fault == "caller_ticket":
        payload["authorization_ticket"] = {}
    else:
        monkeypatch.delenv("CHEM_COMPUTE_EVIDENCE_ROOT")
    before, snapshot = calls(c), files(c)
    result = materialize(c)
    assert result["result_status"] != "ok", result
    if result.get("result") is not None:
        assert not result["result"]["materialization_call_attempted"]
    assert calls(c) == before and files(c) == snapshot


@pytest.mark.parametrize("phase", ["intent", "before_publish", "after_publish", "receipt_returned"])
@pytest.mark.parametrize("fault", ["revocation", "source"])
def test_source_and_parent_drift_are_checked_at_publication_boundaries(
    materialization_case, monkeypatch, phase, fault
):
    from servers import ml_state_artifact_materialization as module

    c = materialization_case
    target = Path(c["materialize_payload"]["destination_directory"]) / "OUTCAR"

    def drift():
        if fault == "revocation":
            _change(
                Path(c["materialize_payload"]["materialization_project_lease_path"]),
                revoked_at=datetime.now(UTC).isoformat(),
            )
        else:
            path = Path(c["base"]["config"].publication_binding_path)
            path.write_bytes(path.read_bytes() + b" ")

    if phase in {"intent", "receipt_returned"}:
        save = module._Records.save

        def changed(self, name, value):
            record = save(self, name, value)
            if name == (
                "materialization-intent.json"
                if phase == "intent"
                else "materialization-observed.json"
            ):
                drift()
            return record

        monkeypatch.setattr(module._Records, "save", changed)
    elif phase == "before_publish":
        from chem_compute_ops import artifact_local_materialization as ops

        admission = ops._admission

        def changed(*args, **kwargs):
            result = admission(*args, **kwargs)
            drift()
            return result

        monkeypatch.setattr(ops, "_admission", changed)
    else:
        from chem_compute_ops import artifact_local_materialization as ops

        publish = ops.publish_new_bytes

        def changed(*args, **kwargs):
            result = publish(*args, **kwargs)
            drift()
            return result

        monkeypatch.setattr(ops, "publish_new_bytes", changed)
    result = materialize(c)
    assert result["result_status"] != "ok", result
    value = result["result"]
    assert not value["local_file_verified"]
    source_failed_during_archive_read = fault == "source" and phase == "intent"
    if source_failed_during_archive_read:
        # The original archive reader rejects this before write admission. The
        # application cannot classify an arbitrary callee exception as no write.
        assert value["publication_may_have_occurred"] is None
        assert "authorization_receipt" not in value
    else:
        assert value["publication_may_have_occurred"] == (
            phase in {"after_publish", "receipt_returned"}
        )
    assert target.exists() == (phase in {"after_publish", "receipt_returned"})
    if target.exists():
        assert target.read_bytes() == c["content"]
    if phase != "receipt_returned" and not source_failed_during_archive_read:
        assert value["authorization_receipt"]["gate_status"] == "pass"
    elif phase == "receipt_returned":
        assert value["observed_materialization_receipt"]


@pytest.mark.parametrize("preparation_case", ["assist", "reproducible"], indirect=True)
@pytest.mark.parametrize(
    "fault", ["publish_reply", "intent_record", "observed_record", "final_record"]
)
def test_interrupted_publication_is_not_adopted_or_automatically_repeated(
    materialization_case, monkeypatch, fault
):
    from servers import ml_state_artifact_materialization as module

    from chem_compute_ops import artifact_local_materialization as ops

    c = materialization_case
    target = Path(c["materialize_payload"]["destination_directory"]) / "OUTCAR"
    if fault == "publish_reply":
        publish = ops.publish_new_bytes

        def changed(*args, **kwargs):
            publish(*args, **kwargs)
            raise OSError("UNVERIFIED_PUBLICATION_OUTPUT")

        monkeypatch.setattr(ops, "publish_new_bytes", changed)
    else:
        name = {
            "intent_record": "materialization-intent.json",
            "observed_record": "materialization-observed.json",
            "final_record": "materialization-receipt.json",
        }[fault]
        save = module._Records.save

        def changed(self, current, value):
            if current == name:
                raise OSError("UNVERIFIED_PUBLICATION_OUTPUT")
            return save(self, current, value)

        monkeypatch.setattr(module._Records, "save", changed)
    result = materialize(c)
    assert result["result_status"] != "ok", result
    assert "UNVERIFIED_PUBLICATION_OUTPUT" not in json.dumps(result)
    value = result["result"]
    assert value["publication_may_have_occurred"] == (fault != "intent_record")
    assert target.exists() == (fault != "intent_record")
    if target.exists():
        payload = copy.deepcopy(c["materialize_payload"])
        payload["operation_dir"] += "-retry"
        snapshot, count = files(c), calls(c)
        repeated = materialize(c, payload)
        assert repeated["result_status"] != "ok", repeated
        assert not repeated["result"]["materialization_call_attempted"]
        assert files(c) == snapshot and calls(c) == count
    if fault == "publish_reply":
        assert value["receipt"] is None
        assert not list(Path(c["materialize_payload"]["operation_dir"]).glob("*recovery*"))
    if fault in {"observed_record", "final_record"}:
        if fault == "observed_record":
            assert value["receipt"] is not None
            assert value["receipt"]["path"].endswith("materialization-recovery-receipt.json")
        else:
            assert value["receipt"]["path"].endswith("materialization-observed.json")
        snapshot, count = files(c), calls(c)
        recovered = inspect_materialization(c, value["receipt"])
        assert recovered["result_status"] == "ok", recovered
        assert (
            recovered["result"]["materialization_receipt_id"]
            == value["observed_materialization_receipt"]["receipt_id"]
        )
        assert not recovered["result"]["side_effects_executed"]
        assert files(c) == snapshot and calls(c) == count


@pytest.mark.parametrize(
    "fault",
    ["observed_reply", "fallback_write", "existing_fallback", "linked_fallback", "source_drift"],
)
def test_observed_receipt_recovery_preserves_no_overwrite_and_reader_validation(
    materialization_case, monkeypatch, fault
):
    from servers import ml_state_artifact_materialization as module

    c = materialization_case
    operation = Path(c["materialize_payload"]["operation_dir"])
    fallback = operation / "materialization-recovery-receipt.json"
    original_save = module._Records.save
    sentinel = b"existing receipt must survive"
    external = c["archive_evidence"] / "unrelated-receipt.json"

    def interrupted(self, name, value):
        if name == "materialization-observed.json":
            if fault == "observed_reply":
                original_save(self, name, value)
            elif fault == "existing_fallback":
                fallback.write_bytes(sentinel)
            elif fault == "linked_fallback":
                external.write_bytes(sentinel)
                fallback.symlink_to(external)
            elif fault == "source_drift":
                binding = Path(c["base"]["config"].publication_binding_path)
                binding.write_bytes(binding.read_bytes() + b" ")
            raise OSError("UNVERIFIED_RECEIPT_SAVE_OUTPUT")
        if name == fallback.name and fault == "fallback_write":
            raise OSError("UNVERIFIED_RECOVERY_SAVE_OUTPUT")
        return original_save(self, name, value)

    monkeypatch.setattr(module._Records, "save", interrupted)
    count = calls(c)
    result = materialize(c)
    assert result["result_status"] != "ok", result
    assert "UNVERIFIED_" not in json.dumps(result)
    value = result["result"]
    assert value["publication_may_have_occurred"] and not value["local_file_verified"]
    assert value["observed_materialization_receipt"]
    target = Path(c["materialize_payload"]["destination_directory"]) / "OUTCAR"
    assert target.read_bytes() == c["content"] and calls(c) == count
    snapshot = files(c)
    if fault in {"observed_reply", "source_drift"}:
        assert value["receipt"] is not None
        assert value["receipt"]["path"] == str(fallback)
        assert sha256(fallback.read_bytes()).hexdigest() == value["receipt"]["sha256"]
        if fault == "observed_reply":
            assert (
                operation / "materialization-observed.json"
            ).read_bytes() == fallback.read_bytes()
        recovered = inspect_materialization(c, value["receipt"])
        if fault == "source_drift":
            assert recovered["result_status"] != "ok", recovered
        else:
            assert recovered["result_status"] == "ok", recovered
            assert (
                recovered["result"]["materialization_receipt_id"]
                == value["observed_materialization_receipt"]["receipt_id"]
            )
    else:
        assert value["receipt"] is None
        if fault == "existing_fallback":
            assert fallback.read_bytes() == sentinel
        elif fault == "linked_fallback":
            assert fallback.is_symlink() and external.read_bytes() == sentinel
        else:
            assert not fallback.exists()
        assert (operation / "failure.json").is_file()
    assert files(c) == snapshot and calls(c) == count


def test_expired_current_authority_does_not_prevent_readonly_receipt_replay(materialization_case):
    c = materialization_case
    result = materialize(c)
    assert result["result_status"] == "ok", result
    value = result["result"]
    _change(
        Path(c["materialize_payload"]["materialization_project_lease_path"]),
        expires_at=(datetime.now(UTC) - timedelta(days=1)).isoformat(),
    )
    payload = copy.deepcopy(c["materialize_payload"])
    payload["resume_from"] = value["receipt"]
    snapshot, count = files(c), calls(c)
    for restored in (inspect_materialization(c, value["receipt"]), materialize(c, payload)):
        assert restored["result_status"] == "ok", restored
        assert not restored["result"]["side_effects_executed"]
        assert not restored["result"]["internal_ticket_issue_attempted"]
        assert not restored["result"]["operation_directory_claimed"]
    assert files(c) == snapshot and calls(c) == count


@pytest.mark.parametrize(
    "fault", ["receipt", "file", "directory", "destination", "archive", "max_bytes"]
)
def test_readonly_replay_rejects_changed_sources_and_local_identity(materialization_case, fault):
    c = materialization_case
    result = materialize(c)
    assert result["result_status"] == "ok", result
    value = result["result"]
    payload = copy.deepcopy(c["materialize_payload"])
    payload["resume_from"] = value["receipt"]
    if fault == "receipt":
        path = Path(value["receipt"]["path"])
        path.write_bytes(path.read_bytes() + b" ")
    elif fault == "file":
        Path(value["local_path"]).write_bytes(b"xxxxxx")
    elif fault == "directory":
        directory = Path(payload["destination_directory"])
        directory.rename(directory.with_name("moved-output"))
        directory.mkdir()
        (directory / "OUTCAR").write_bytes(c["content"])
    elif fault == "destination":
        payload["destination_directory"] += "-other"
    elif fault == "max_bytes":
        payload["max_bytes"] = 1
    else:
        checkpoint = json.loads(Path(payload["checkpoint_path"]).read_text())["checkpoint"]
        path = Path(checkpoint["raw_write_receipt"]["object_uri"].removeprefix("file://"))
        path.write_bytes(b"xxxxxx")
    snapshot, count = files(c), calls(c)
    recovered = materialize(c, payload)
    assert recovered["result_status"] != "ok", recovered
    assert not recovered["result"]["internal_ticket_issue_attempted"]
    assert files(c) == snapshot and calls(c) == count


@pytest.mark.parametrize("inspect", [False, True])
def test_controlled_handlers_refuse_before_parsing(monkeypatch, inspect):
    from chem_compute_core.execution_mode import execution_mode_scope

    load_chem_mcp_server()
    from servers import ml_state_artifact_materialization as module

    monkeypatch.setattr(module, "_schema", lambda **kw: pytest.fail("controlled parsed"))
    with execution_mode_scope("controlled"):
        value = module._operation({}, inspect=inspect)
    assert value["blockers"] == ["state_materialization_daily_mode_required"]
    assert not value["side_effects_executed"]


@pytest.mark.parametrize(
    "materialization_case",
    ["POSCAR", "INCAR", "KPOINTS", "POTCAR", "vasprun.xml", "CONTCAR"],
    indirect=True,
)
def test_each_other_original_file_keeps_original_role_and_identity(materialization_case):
    c = materialization_case
    result = materialize(c)
    assert result["result_status"] == "ok", result
    value = result["result"]
    assert Path(value["local_path"]).name == c["materialize_payload"]["filename"]
    assert Path(value["local_path"]).read_bytes() == c["content"]
    assert value["original_artifact"] == c["archived"]["original_artifact"]
    restored = inspect_materialization(c, value["receipt"])
    assert restored["result_status"] == "ok", restored


@pytest.mark.parametrize(
    "fault", ["command", "artifacts", "target", "ticket_id", "operator", "extra_actions"]
)
def test_issued_ticket_cannot_expand_or_change_exact_projection(
    materialization_case, monkeypatch, fault
):
    from servers import authorization as auth

    c = materialization_case
    issue = auth.issue_project_operation_ticket

    def changed(*args, **kwargs):
        result = issue(*args, **kwargs)
        path = Path(result["ticket_path"])
        changes = {
            "command": {"allowed_commands": ["unrelated command"]},
            "artifacts": {"expected_artifacts": ["*"]},
            "target": {"target": "cluster:other.invalid"},
            "ticket_id": {"authorization_id": "forged.ticket"},
            "operator": {"operator": "other"},
            "extra_actions": {
                "allowed_actions": ["artifact.materialize", "materialize", "run.submit"]
            },
        }[fault]
        _change(path, **changes)
        return result

    monkeypatch.setattr(auth, "issue_project_operation_ticket", changed)
    result = materialize(c)
    assert result["result_status"] != "ok", result
    assert not result["result"]["materialization_call_attempted"]
    assert list(Path(c["materialize_payload"]["destination_directory"]).iterdir()) == []


def test_complete_archive_required_before_materialization_authority_is_issued(materialization_case):
    c = materialization_case
    payload = c["materialize_payload"]
    wrapper = json.loads(Path(payload["checkpoint_path"]).read_text())
    wrapper["checkpoint"].update(
        descriptor_write_receipt=None,
        descriptor_admission_receipt=None,
        descriptor_destination=None,
        pending_write="descriptor",
    )
    raw = json.dumps(wrapper).encode()
    path = c["archive_evidence"] / "partial-checkpoint.json"
    path.write_bytes(raw)
    payload.update(checkpoint_path=str(path), checkpoint_sha256=sha256(raw).hexdigest())
    snapshot = files(c)
    result = materialize(c)
    assert result["result_status"] != "ok", result
    assert not result["result"]["internal_ticket_issue_attempted"]
    assert not result["result"]["materialization_call_attempted"]
    assert files(c) == snapshot


@pytest.mark.parametrize("fault", [None, "observed_record"], ids=["complete", "recovery"])
def test_materialization_receipt_recovers_in_new_source_process_without_transport_or_writes(
    materialization_case, tmp_path, monkeypatch, fault
):
    import os
    import subprocess
    import sys

    c = materialization_case
    if fault:
        from servers import ml_state_artifact_materialization as module

        original_save = module._Records.save

        def interrupted(self, name, value):
            if name == "materialization-observed.json":
                raise OSError("observed receipt save interrupted")
            return original_save(self, name, value)

        monkeypatch.setattr(module._Records, "save", interrupted)
    result = materialize(c)
    assert (result["result_status"] == "ok") == (fault is None), result
    value = result["result"]
    assert value["receipt"] is not None
    receipt_id = (
        value["materialization_receipt_id"]
        if fault is None
        else value["observed_materialization_receipt"]["receipt_id"]
    )
    original = (
        value["original_artifact"]
        if fault is None
        else value["observed_materialization_receipt"]["original_artifact"]
    )
    _change(
        Path(c["materialize_payload"]["materialization_project_lease_path"]),
        expires_at=(datetime.now(UTC) - timedelta(days=1)).isoformat(),
    )
    payload = copy.deepcopy(c["read_payload"])
    payload.pop("project_lease_path")
    payload.update(
        checkpoint_path=c["archived"]["checkpoint"]["path"],
        checkpoint_sha256=c["archived"]["checkpoint"]["sha256"],
        receipt_path=value["receipt"]["path"],
        receipt_sha256=value["receipt"]["sha256"],
    )
    source = tmp_path / "restart-request.json"
    source.write_text(
        json.dumps(
            {
                "arguments": payload,
                "profile": c["executors"][-1].transport_profile.model_dump(mode="json"),
            }
        )
    )
    script = tmp_path / "read_after_restart.py"
    script.write_text("""import json
import sys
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
        raise AssertionError('materialization inspector must never invoke executor')
runtime._transport_profile = lambda: profile
runtime._runner = lambda p, store, namespace: SshSlurmRunner(transport_profile=p, executor=Forbidden(), state_store=store, state_namespace=namespace)
result = router.chem_compute_call_tool({'server':'ml-train','tool':'ml_train_inspect_vasp_state_materialization','execution_mode':'assist','arguments':c['arguments']})
print(json.dumps(result))
""")
    snapshot = files(c)
    response = subprocess.run(
        [sys.executable, str(script), str(source), str(Path(__file__).resolve().parent)],
        capture_output=True,
        text=True,
        env={
            **{k: v for k, v in os.environ.items() if k != "CHEM_COMPUTE_EVIDENCE_ROOT"},
            "PYTHONDONTWRITEBYTECODE": "1",
        },
        timeout=45,
    )
    assert response.returncode == 0, response.stderr
    restored = json.loads(response.stdout)
    assert restored["result_status"] == "ok", restored
    assert restored["result"]["materialization_receipt_id"] == receipt_id
    assert restored["result"]["original_artifact"] == original
    assert not restored["result"]["side_effects_executed"]
    assert files(c) == snapshot


def _materialized_energy_case(reconciliation_case):
    import base64
    from types import SimpleNamespace

    from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
    from chem_compute_ops.ssh_slurm_runner import RemoteCommandResult
    from test_collected_input_binding_mcp import HELPERS, synthetic_output_bytes
    from test_fixed_state_reconciliation_mcp import _invoke as reconcile

    c = reconciliation_case
    base = c["base"]
    config = base["config"]
    project = Path(config.project_root)
    workdir = Path(config.publication_binding_path).parent
    payload = base["spec"].task_payload
    prepared = payload["prepared_input"]["render_receipt"]["request"]
    synthetic = HELPERS["HELPERS"]["_request"](project, state=payload["state_ref"])
    for name, content in synthetic_output_bytes(
        synthetic, len(prepared["coordinate_set"]["atom_labels"])
    ).items():
        (workdir / name).write_bytes(content)
    (workdir / "CONTCAR").write_bytes((workdir / "POSCAR").read_bytes())
    names = base["entry"].collection_package.expected_required_files
    content = {name: (workdir / name).read_bytes() for name in names}
    c["responses"][-1] = RemoteCommandResult(
        0,
        json.dumps(
            {
                "schema_version": "chem.compute.remote-artifact-manifest.v1",
                "artifacts": [
                    {
                        "filename": name,
                        "sha256": sha256(content[name]).hexdigest(),
                        "byte_size": len(content[name]),
                    }
                    for name in names
                ],
            }
        ),
    )
    completed = reconcile(c)
    assert completed["result_status"] == "ok", completed
    runtime = copy.deepcopy(c["request"]["runtime"])
    runtime.pop("ticket_paths")
    c["read_payload"] = {
        **copy.deepcopy(c["request"]),
        "runtime": runtime,
        "expected_runtime_sha256": sha(runtime),
        "filename": "OUTCAR",
        "max_bytes": 128000,
        "expected_collection_sha256": completed["result"]["collection_result_sha256"],
        "project_lease_path": str(base["lease"]),
    }
    c["collection"] = completed["result"]["collection_result"]

    def response(name):
        c["content"] = content[name]
        c["responses"][:] = [
            RemoteCommandResult(
                0,
                json.dumps(
                    {
                        "schema_version": "chem.compute.remote-artifact-bytes.v1",
                        "filename": name,
                        "sha256": sha256(content[name]).hexdigest(),
                        "byte_size": len(content[name]),
                        "content_base64": base64.b64encode(content[name]).decode("ascii"),
                    }
                ),
            )
        ]

    response("OUTCAR")
    archive_case.__wrapped__(c)
    materialization_case.__wrapped__(c, SimpleNamespace(param="OUTCAR"))
    pins = {}
    for name in ["OUTCAR", *(n for n in names if n != "OUTCAR")]:
        if name != "OUTCAR":
            response(name)
            c["read_payload"]["filename"] = name
            c["archive_payload"].update(
                filename=name,
                operation_dir=str(
                    Path(c["archive_payload"]["operation_dir"]).parent / ("archive-" + name)
                ),
            )
            c["archive_payload"]["destination"]["object_key"] = "raw/" + name
            c["archive_payload"]["destination"]["idempotency_key"] = "archive." + name
            archived = archive(c)
            assert archived["result_status"] == "ok", archived
            c["archived"] = archived["result"]
        c["materialize_payload"].update(
            filename=name,
            checkpoint_path=c["archived"]["checkpoint"]["path"],
            checkpoint_sha256=c["archived"]["checkpoint"]["sha256"],
            operation_dir=str(c["archive_evidence"] / ("materialize-" + name)),
        )
        count = calls(c)
        result = materialize(c)
        assert result["result_status"] == "ok", result
        assert calls(c) == count
        pins[name] = {
            "checkpoint_path": c["archived"]["checkpoint"]["path"],
            "checkpoint_sha256": c["archived"]["checkpoint"]["sha256"],
            "receipt_path": result["result"]["receipt"]["path"],
            "receipt_sha256": result["result"]["receipt"]["sha256"],
        }
        assert result["result"]["original_artifact"] == c["archived"]["original_artifact"]
    output = c["materialize_payload"]["destination_directory"]
    assert {p.name: p.read_bytes() for p in Path(output).iterdir()} == content
    c.update(energy_pins=pins, energy_output=output)
    return c


@pytest.mark.parametrize("preparation_case", ["assist", "reproducible"], indirect=True)
def test_seven_source_tool_materializations_feed_original_energy_binding(reconciliation_case):
    from test_ml_state_collection_mcp import _review
    from test_vasp_electrochemistry_mcp import _call as energy_call

    from chem_compute_vasp import modeling

    c = _materialized_energy_case(reconciliation_case)
    base = c["base"]
    config = base["config"]
    project = Path(config.project_root)
    payload = base["spec"].task_payload
    prepared = payload["prepared_input"]["render_receipt"]["request"]
    output = c["energy_output"]
    bundle = c["collection"]["artifact_bundle"]
    ids = {item["uri"].rsplit("/", 1)[-1]: item["artifact_id"] for item in bundle["artifacts"]}
    collection = _call(
        project,
        "ml_train_prepare_published_state_collection",
        {
            "project_root": str(project),
            "publication_binding_path": config.publication_binding_path,
            "publication_binding_sha256": config.publication_binding_sha256,
            "source": {
                "task_id": base["spec"].task_id,
                "run_id": bundle["run_id"],
                "state_ref": payload["state_ref"],
                "output_directory": output,
                "artifact_bundle": bundle,
                "file_artifact_ids": {
                    name: ids[name] for name in ("OUTCAR", "vasprun.xml", "CONTCAR", "POSCAR")
                },
                "collection_evidence_ref": "synthetic.collection."
                + c["read_payload"]["expected_collection_sha256"],
                "execution_evidence_ref": "synthetic.execution",
                "expected_atom_count": len(prepared["coordinate_set"]["atom_labels"]),
                "energy_kind": "free_energy",
                "structure_identity_ref": payload["structure_identity_ref"],
                "method_profile_ref": prepared["method_profile"]["profile_id"],
                "reference_state_refs": ["reference.synthetic.v1"],
            },
            "input_file_artifact_ids": {
                name: ids[name] for name in ("POSCAR", "INCAR", "KPOINTS", "POTCAR")
            },
        },
        base["base"]["mode"],
    )
    assert collection["result_status"] == "ok", collection
    energy = modeling.bind_vasp_collected_energy_state(_review(collection["result"]["source"]))
    bound = energy_call(
        project,
        "bind_state",
        {"request": energy.request.model_dump(mode="json")},
        base["base"]["mode"],
    )
    assert bound["result_status"] == "ok", bound
    assert bound["result"]["receipt"]["request"]["artifact_bundle"] == bundle
    (Path(output) / "INCAR").write_bytes(b"changed")
    with pytest.raises(ValueError):
        modeling.validate_vasp_collected_energy_receipt(energy)
