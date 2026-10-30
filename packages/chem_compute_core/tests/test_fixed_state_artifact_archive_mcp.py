"""Daily original-state archival over synthetic transport and external local stores."""

import copy
import json
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path

import pytest
from test_fixed_state_artifact_read_mcp import accepted_case as accepted_case
from test_fixed_state_artifact_read_mcp import bound_case as bound_case
from test_fixed_state_artifact_read_mcp import byte_case as byte_case
from test_fixed_state_artifact_read_mcp import lease_context as lease_context
from test_fixed_state_artifact_read_mcp import preparation_case as preparation_case
from test_fixed_state_artifact_read_mcp import project_authority_case as project_authority_case
from test_fixed_state_artifact_read_mcp import publication_case as publication_case
from test_fixed_state_artifact_read_mcp import queued_publication as queued_publication
from test_fixed_state_artifact_read_mcp import reconciliation_case as reconciliation_case
from test_ml_candidate_predictions_mcp import _call
from test_project_fixed_state_lifecycle import _change
from test_project_mcp_router import load_chem_mcp_server


def test_original_state_archive_and_readback_are_callable_source_tools():
    load_chem_mcp_server()
    from servers.ml_train import tools

    found = {t.name: t for t in tools()}
    for name in ("ml_train_archive_vasp_state_artifact", "ml_train_inspect_vasp_state_archive"):
        assert name in found, "original artifact archival has no daily source tool"
    assert not found["ml_train_archive_vasp_state_artifact"].annotations["readOnlyHint"]
    assert found["ml_train_inspect_vasp_state_archive"].annotations["readOnlyHint"]


@pytest.mark.parametrize("inspect", [False, True])
def test_controlled_handler_refuses_before_parsing_or_opening_state(monkeypatch, inspect):
    from chem_compute_core.execution_mode import execution_mode_scope

    load_chem_mcp_server()
    from servers import ml_state_artifact_archive as module

    monkeypatch.setattr(module, "_schema", lambda **kw: pytest.fail("controlled parsed"))
    with execution_mode_scope("controlled"):
        value = module._operation({}, inspect=inspect)
    assert value["blockers"] == ["state_artifact_archive_daily_mode_required"]
    assert not value["side_effects_executed"]


@pytest.fixture
def archive_case(byte_case):
    from chem_compute_core.object_store import ObjectStoreNamespacePolicy, ObjectStoreProfile
    from servers import authorization as auth

    c = byte_case
    context = c["read_payload"]["runtime"]["authorization_context"]
    evidence = auth.configured_authorization_context(context, create_directories=False)[
        "evidence_root"
    ]
    parent = evidence / "archive-operations"
    parent.mkdir()
    args = {
        **c["base"]["args"],
        "lease_id": "synthetic.local.archive",
        "target": "local",
        "allowed_operations": ["archive"],
        "runner_profile_refs": ["synthetic.archive"],
    }
    created = auth.authorization_create_project_lease(args)
    profile = ObjectStoreProfile(
        profile_id="synthetic.archive",
        backend="local_file",
        base_uri="file://" + str(evidence / "archive-store"),
        authorization_ref="project.synthetic.archive",
    )
    policy = ObjectStoreNamespacePolicy(
        namespace_id="original-state", allowed_prefixes=("raw/",), max_object_bytes=2_000_000
    )
    c["archive_payload"] = {
        **copy.deepcopy(c["read_payload"]),
        "archive_project_lease_path": created["lease_path"],
        "operation_dir": str(parent / "first"),
        "max_total_archive_bytes": 2_000_000,
        "destination": {
            "profile": profile.model_dump(mode="json"),
            "namespace_policy": policy.model_dump(mode="json"),
            "object_key": "raw/state-output",
            "operator": "synthetic",
            "purpose": "bounded synthetic archive",
            "idempotency_key": "synthetic.archive",
        },
    }
    c["archive_evidence"] = evidence
    return c


def archive(c, payload=None):
    return _call(
        Path(c["read_payload"]["project_root"]),
        "ml_train_archive_vasp_state_artifact",
        payload or c["archive_payload"],
        c["base"]["base"]["mode"],
    )


def inspect_archive(c, checkpoint):
    payload = copy.deepcopy(c["read_payload"])
    payload.pop("project_lease_path")
    payload.update(checkpoint_path=checkpoint["path"], checkpoint_sha256=checkpoint["sha256"])
    return _call(
        Path(payload["project_root"]),
        "ml_train_inspect_vasp_state_archive",
        payload,
        c["base"]["base"]["mode"],
    )


@pytest.mark.parametrize(
    "byte_case", [b"OUTCAR", b"", b"\0\xffbinary"], ids=["text", "empty", "binary"], indirect=True
)
@pytest.mark.parametrize("preparation_case", ["assist", "reproducible"], indirect=True)
def test_archive_then_read_original_identity_without_transport_or_writes(archive_case):
    c = archive_case
    result = archive(c)
    assert result["result_status"] == "ok", json.dumps(
        result.get("error") or result.get("result") or result
    )
    value = result["result"]
    assert (
        value["complete"] and value["artifact_read_attempted"] and value["object_write_attempted"]
    )
    checkpoint = json.loads(Path(value["checkpoint"]["path"]).read_text())["checkpoint"]
    raw = Path(checkpoint["raw_write_receipt"]["object_uri"].removeprefix("file://"))
    assert raw.read_bytes() == c["content"]
    original = next(
        a for a in c["collection"]["artifact_bundle"]["artifacts"] if a["uri"].endswith("/OUTCAR")
    )
    assert value["original_artifact"] == original
    before = {p: p.read_bytes() for p in c["archive_evidence"].rglob("*") if p.is_file()}
    calls = sum(len(e.calls) for e in c["executors"])
    recovered = inspect_archive(c, value["checkpoint"])
    assert recovered["result_status"] == "ok", recovered
    assert recovered["result"]["original_artifact"] == original
    assert recovered["result"]["archived_artifact"] == value["archived_artifact"]
    assert (
        not recovered["result"]["artifact_read_attempted"]
        and not recovered["result"]["object_write_attempted"]
    )
    assert not recovered["result"]["side_effects_executed"]
    assert calls == sum(len(e.calls) for e in c["executors"])
    assert before == {p: p.read_bytes() for p in c["archive_evidence"].rglob("*") if p.is_file()}


def _calls(c):
    return sum(len(e.calls) for e in c["executors"])


def _files(c):
    return {p: p.read_bytes() for p in c["archive_evidence"].rglob("*") if p.is_file()}


def _checkpoint(value):
    return json.loads(Path(value["checkpoint"]["path"]).read_text())["checkpoint"]


def _resume(c, value):
    payload = copy.deepcopy(c["archive_payload"])
    payload["resume_from"] = value["checkpoint"]
    payload["operation_dir"] += "-resume"
    return payload


@pytest.mark.parametrize(
    "filename", ["POSCAR", "INCAR", "KPOINTS", "POTCAR", "vasprun.xml", "CONTCAR"]
)
def test_other_original_files_archive_with_original_identity_and_role(archive_case, filename):
    import base64

    from chem_compute_ops.ssh_slurm_runner import RemoteCommandResult

    c = archive_case
    c["archive_payload"]["filename"] = filename
    content = filename.encode()
    response = json.loads(c["responses"][0].stdout)
    response.update(
        filename=filename,
        sha256=sha256(content).hexdigest(),
        byte_size=len(content),
        content_base64=base64.b64encode(content).decode("ascii"),
    )
    c["responses"][:] = [RemoteCommandResult(0, json.dumps(response))]
    result = archive(c)
    assert result["result_status"] == "ok", result
    original = next(
        a
        for a in c["collection"]["artifact_bundle"]["artifacts"]
        if a["uri"].endswith("/" + filename)
    )
    assert result["result"]["original_artifact"] == original
    checkpoint = _checkpoint(result["result"])
    assert (
        Path(checkpoint["raw_write_receipt"]["object_uri"].removeprefix("file://")).read_bytes()
        == content
    )


@pytest.mark.parametrize(
    "fault",
    [
        "missing",
        "collect_lease",
        "expired",
        "revoked",
        "target",
        "operation",
        "engine",
        "profile",
        "storage",
        "descriptor",
        "glob",
        "malformed",
        "future_created",
    ],
)
def test_independent_current_local_archive_scope_required_before_transport(archive_case, fault):
    c = archive_case
    payload = c["archive_payload"]
    lease = Path(payload["archive_project_lease_path"])
    if fault == "missing":
        payload["archive_project_lease_path"] = str(lease.with_name("missing.yaml"))
    elif fault == "collect_lease":
        payload["archive_project_lease_path"] = payload["project_lease_path"]
    else:
        limits = c["base"]["args"]["resource_limits"]
        changes = {
            "expired": {"expires_at": (datetime.now(UTC) - timedelta(days=1)).isoformat()},
            "revoked": {"revoked_at": datetime.now(UTC).isoformat()},
            "target": {"target": "unrelated.invalid"},
            "operation": {"allowed_operations": ["collect"]},
            "engine": {"engines": ["ml"]},
            "profile": {"runner_profile_refs": ["other.profile"]},
            "storage": {"resource_limits": {**limits, "max_storage_gb": 1 / 1024**3}},
            "descriptor": {"expected_artifacts": ["OUTCAR"]},
            "glob": {"expected_artifacts": ["*.json"]},
            "malformed": {"expected_artifacts": ["*", {"invalid": True}]},
            "future_created": {"created_at": (datetime.now(UTC) + timedelta(days=1)).isoformat()},
        }[fault]
        _change(lease, **changes)
    calls = _calls(c)
    result = archive(c)
    assert result["result_status"] != "ok", result
    assert _calls(c) == calls
    if result.get("result") is None:
        assert result["error"]["code"] == "schema_validation_failed"
    else:
        assert not result["result"]["artifact_read_attempted"]
        assert not result["result"]["object_write_attempted"]
    assert not Path(payload["operation_dir"]).exists()


@pytest.mark.parametrize(
    "fault",
    [
        "operation_outside",
        "operation_existing",
        "operation_link",
        "store_outside",
        "store_link",
        "overlap",
        "overwrite",
        "non_local",
        "boolean_budget",
        "small_total",
        "caller_ticket",
        "caller_command",
    ],
)
def test_invalid_destination_and_budget_do_not_read_or_write_objects(archive_case, tmp_path, fault):
    c = archive_case
    payload = c["archive_payload"]
    destination = payload["destination"]
    operation = Path(payload["operation_dir"])
    if fault == "operation_outside":
        payload["operation_dir"] = str(tmp_path / "outside-operation")
    elif fault == "operation_existing":
        operation.mkdir()
    elif fault == "operation_link":
        operation.symlink_to(operation.parent, target_is_directory=True)
    elif fault == "store_outside":
        destination["profile"]["base_uri"] = "file://" + str(tmp_path / "outside-store")
    elif fault == "store_link":
        store = c["archive_evidence"] / "archive-store"
        store.symlink_to(operation.parent, target_is_directory=True)
    elif fault == "overlap":
        destination["profile"]["base_uri"] = "file://" + str(operation / "store")
    elif fault == "overwrite":
        destination["namespace_policy"]["overwrite_allowed"] = True
    elif fault == "non_local":
        destination["profile"]["target_environment"] = "cluster:other.invalid"
    elif fault == "boolean_budget":
        payload["max_total_archive_bytes"] = True
    elif fault == "small_total":
        payload["max_total_archive_bytes"] = len(c["content"]) - 1
    elif fault == "caller_ticket":
        destination["authorization_ticket"] = None
    else:
        destination["authorization_command"] = "untrusted command"
    calls = _calls(c)
    result = archive(c)
    assert result["result_status"] != "ok", result
    assert _calls(c) == calls
    if result.get("result") is None:
        assert result["error"]
    else:
        assert not result["result"]["artifact_read_attempted"]
        assert not result["result"]["object_write_attempted"]


def _raw_only(c):
    limits = c["base"]["args"]["resource_limits"]
    _change(
        Path(c["archive_payload"]["archive_project_lease_path"]),
        resource_limits={**limits, "max_storage_gb": len(c["content"]) / 1024**3},
    )
    result = archive(c)
    assert result["result_status"] != "ok", result
    value = result["result"]
    assert value["stage"] == "descriptor_admission", value
    assert value["write_admission_receipt"]["gate_status"] == "fail"
    checkpoint = _checkpoint(value)
    assert checkpoint["raw_write_receipt"] and checkpoint["pending_write"] is None
    return value


def test_confirmed_raw_resumes_descriptor_with_current_write_scope_and_no_read_permission(
    archive_case,
):
    c = archive_case
    value = _raw_only(c)
    _change(
        Path(c["archive_payload"]["archive_project_lease_path"]),
        resource_limits=c["base"]["args"]["resource_limits"],
    )
    _change(c["base"]["lease"], revoked_at=datetime.now(UTC).isoformat())
    calls = _calls(c)
    payload = _resume(c, value)
    result = archive(c, payload)
    assert result["result_status"] == "ok", result
    assert result["result"]["complete"]
    assert not result["result"]["artifact_read_attempted"]
    assert _calls(c) == calls
    assert (
        _checkpoint(result["result"])["raw_write_receipt"]
        == _checkpoint(value)["raw_write_receipt"]
    )
    assert [
        Path(r["path"]).name for r in result["result"]["records"] if "write-intent" in r["path"]
    ] == ["write-intent-2.json"]


def test_resume_failure_retains_prior_checkpoint_pointer(archive_case, monkeypatch):
    from servers import ml_state_artifact_archive as module

    c = archive_case
    value = _raw_only(c)
    _change(
        Path(c["archive_payload"]["archive_project_lease_path"]),
        resource_limits=c["base"]["args"]["resource_limits"],
    )
    monkeypatch.setattr(
        module,
        "archive_ssh_slurm_artifact",
        lambda *a, **kw: (_ for _ in ()).throw(ValueError("synthetic pre-checkpoint failure")),
    )
    result = archive(c, _resume(c, value))
    assert result["result_status"] != "ok", result
    assert result["result"]["operation_directory_claimed"]
    assert result["result"]["checkpoint"] == value["checkpoint"]


@pytest.mark.parametrize("kind", ["raw", "descriptor"])
def test_unknown_write_is_never_reissued_or_adopted(archive_case, monkeypatch, kind):
    from chem_compute_ops.local_artifact_store import LocalArtifactStoreAdapter

    c = archive_case
    write = LocalArtifactStoreAdapter.write
    writes = []

    def uncertain(self, request):
        writes.append(request.object_key)
        receipt = write(self, request)
        if request.object_key.endswith(".archive.json") == (kind == "descriptor"):
            raise OSError("UNVERIFIED_WRITE_OUTPUT")
        return receipt

    monkeypatch.setattr(LocalArtifactStoreAdapter, "write", uncertain)
    result = archive(c)
    assert result["result_status"] != "ok", result
    assert "UNVERIFIED_WRITE_OUTPUT" not in json.dumps(result)
    value = result["result"]
    assert _checkpoint(value)["pending_write"] == kind
    before, calls, attempted = _files(c), _calls(c), list(writes)
    recovered = archive(c, _resume(c, value))
    assert recovered["result_status"] != "ok", recovered
    assert recovered["result"]["checkpoint"] == value["checkpoint"]
    assert _files(c) == before
    assert _calls(c) == calls and writes == attempted


@pytest.mark.parametrize("field", ["max_bytes", "max_total_archive_bytes"])
def test_archive_budgets_require_integer_json_types_before_ticket_issue(archive_case, field):
    c = archive_case
    c["archive_payload"][field] = float(c["archive_payload"][field])
    before, calls = _files(c), _calls(c)
    result = archive(c)
    assert result["result_status"] != "ok", result
    assert not result["result"]["internal_ticket_issue_attempted"]
    assert not result["result"]["artifact_read_attempted"]
    assert not result["result"]["object_write_attempted"]
    assert _calls(c) == calls and _files(c) == before


def test_total_archive_budget_includes_descriptor_payload(archive_case):
    c = archive_case
    c["archive_payload"]["max_total_archive_bytes"] = len(c["content"])
    result = archive(c)
    assert result["result_status"] != "ok", result
    assert _checkpoint(result["result"])["pending_write"] == "descriptor"
    assert _checkpoint(result["result"])["descriptor_write_receipt"] is None
    assert not (Path(c["archive_payload"]["operation_dir"]) / "write-response-2.json").exists()


@pytest.mark.parametrize("stream", ["stdout", "stderr"])
def test_transport_failure_suppresses_unverified_output_and_preserves_read_receipt(
    archive_case, stream
):
    from chem_compute_ops.ssh_slurm_runner import RemoteCommandResult

    c = archive_case
    c["responses"][:] = [RemoteCommandResult(1, **{stream: "UNVERIFIED_BYTE_PAYLOAD"})]
    result = archive(c)
    assert result["result_status"] != "ok", result
    value = result["result"]
    assert "UNVERIFIED_BYTE_PAYLOAD" not in json.dumps(result)
    assert "UNVERIFIED_BYTE_PAYLOAD" not in "".join(
        p.read_text() for p in Path(c["archive_payload"]["operation_dir"]).glob("*.json")
    )
    assert value["read_authorization_receipt"]["gate_status"] == "pass"
    assert value["artifact_read_attempted"] and not value["object_write_attempted"]


@pytest.mark.parametrize(
    "when",
    [
        "intent",
        "write_returned",
        "transport_read_lease",
        "transport_archive_lease",
        "transport_source",
    ],
)
def test_current_authority_and_source_are_rechecked_at_side_effect_boundaries(
    archive_case, monkeypatch, when
):
    from chem_compute_ops.local_artifact_store import LocalArtifactStoreAdapter
    from servers import ml_state_artifact_archive as module

    c = archive_case
    archive_lease = Path(c["archive_payload"]["archive_project_lease_path"])
    if when == "intent":
        save = module._Records.save

        def changed(self, name, value):
            record = save(self, name, value)
            if name == "write-intent-1.json":
                _change(archive_lease, revoked_at=datetime.now(UTC).isoformat())
            return record

        monkeypatch.setattr(module._Records, "save", changed)
    elif when == "write_returned":
        write = LocalArtifactStoreAdapter.write

        def changed(self, request):
            receipt = write(self, request)
            _change(archive_lease, revoked_at=datetime.now(UTC).isoformat())
            return receipt

        monkeypatch.setattr(LocalArtifactStoreAdapter, "write", changed)
    else:
        factory = c["module"]._runner

        def runner(*args):
            bottom = factory(*args)
            read = bottom.read_artifact_bytes

            def changed(*args, **kwargs):
                response = read(*args, **kwargs)
                if when == "transport_source":
                    path = Path(c["base"]["config"].publication_binding_path)
                    path.write_bytes(path.read_bytes() + b" ")
                else:
                    _change(
                        c["base"]["lease"] if when == "transport_read_lease" else archive_lease,
                        revoked_at=datetime.now(UTC).isoformat(),
                    )
                return response

            bottom.read_artifact_bytes = changed
            return bottom

        monkeypatch.setattr(c["module"], "_runner", runner)
    result = archive(c)
    assert result["result_status"] != "ok", result
    value = result["result"]
    assert value["artifact_read_attempted"]
    if when == "write_returned":
        assert value["object_write_attempted"]
        assert _checkpoint(value)["pending_write"] == "raw"
        observed = [r for r in value["records"] if "observed-write-response" in r["path"]]
        assert len(observed) == 1
        assert json.loads(Path(observed[0]["path"]).read_text())["status"] == "stored"
    else:
        assert not value["object_write_attempted"]


def test_completed_recovery_reads_only_after_both_current_leases_expire(archive_case):
    c = archive_case
    result = archive(c)
    assert result["result_status"] == "ok", result
    value = result["result"]
    expired = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    for path in (c["base"]["lease"], Path(c["archive_payload"]["archive_project_lease_path"])):
        _change(path, expires_at=expired)
    before, calls = _files(c), _calls(c)
    for recovered in (inspect_archive(c, value["checkpoint"]), archive(c, _resume(c, value))):
        assert recovered["result_status"] == "ok", recovered
        assert recovered["result"]["complete"]
        assert not recovered["result"]["side_effects_executed"]
        assert not recovered["result"]["internal_ticket_issue_attempted"]
        assert not recovered["result"]["operation_directory_claimed"]
    assert _calls(c) == calls
    assert _files(c) == before


@pytest.mark.parametrize("fault", ["key", "checkpoint", "raw", "descriptor", "collection"])
def test_recovery_rejects_drift_without_writes(archive_case, fault):
    c = archive_case
    result = archive(c)
    assert result["result_status"] == "ok", result
    value = result["result"]
    checkpoint = _checkpoint(value)
    payload = _resume(c, value)
    if fault == "key":
        payload["destination"]["object_key"] += "-other"
    elif fault == "checkpoint":
        path = Path(value["checkpoint"]["path"])
        path.write_bytes(path.read_bytes() + b" ")
    elif fault in {"raw", "descriptor"}:
        path = Path(checkpoint[fault + "_write_receipt"]["object_uri"].removeprefix("file://"))
        path.write_bytes(path.read_bytes() + b" ")
    else:
        payload["expected_collection_sha256"] = "0" * 64
    before, calls = _files(c), _calls(c)
    recovered = archive(c, payload)
    assert recovered["result_status"] != "ok", recovered
    assert not recovered["result"]["object_write_attempted"]
    assert not recovered["result"]["internal_ticket_issue_attempted"]
    assert _calls(c) == calls and _files(c) == before


def test_archive_inspection_recovers_in_a_new_source_process_without_executor_or_writes(
    archive_case, tmp_path
):
    import os
    import subprocess
    import sys

    c = archive_case
    result = archive(c)
    assert result["result_status"] == "ok", result
    payload = copy.deepcopy(c["read_payload"])
    payload.pop("project_lease_path")
    payload.update(
        checkpoint_path=result["result"]["checkpoint"]["path"],
        checkpoint_sha256=result["result"]["checkpoint"]["sha256"],
    )
    config = {
        "arguments": payload,
        "profile": c["executors"][-1].transport_profile.model_dump(mode="json"),
    }
    source = tmp_path / "restart-request.json"
    source.write_text(json.dumps(config))
    script = tmp_path / "inspect_after_restart.py"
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
        raise AssertionError('archive inspector must not invoke executor')
runtime._transport_profile = lambda: profile
runtime._runner = lambda p, store, namespace: SshSlurmRunner(transport_profile=p, executor=Forbidden(), state_store=store, state_namespace=namespace)
result = router.chem_compute_call_tool({'server':'ml-train','tool':'ml_train_inspect_vasp_state_archive','execution_mode':'assist','arguments':c['arguments']})
print(json.dumps(result))
""")
    before = _files(c)
    completed = subprocess.run(
        [sys.executable, str(script), str(source), str(Path(__file__).resolve().parent)],
        capture_output=True,
        text=True,
        env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
        timeout=45,
    )
    assert completed.returncode == 0, completed.stderr
    recovered = json.loads(completed.stdout)
    assert recovered["result_status"] == "ok", recovered
    assert recovered["result"]["original_artifact"] == result["result"]["original_artifact"]
    assert recovered["result"]["archived_artifact"] == result["result"]["archived_artifact"]
    assert not recovered["result"]["side_effects_executed"]
    assert _files(c) == before
