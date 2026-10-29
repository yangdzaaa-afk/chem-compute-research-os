"""Daily archive publication uses current source, synthetic local data and no models."""

from __future__ import annotations

import copy
import json
import os
import runpy
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from threading import Event
from types import SimpleNamespace

import pytest
from _mcp_test_helpers import call_mcp_tool, initialize_mcp, start_mcp_server
from chem_compute_core.execution_mode import ExecutionMode, execution_mode_scope
from test_project_mcp_router import load_chem_mcp_server

import chem_compute_ml as ml

HELPERS = runpy.run_path(
    str(
        Path(__file__).resolve().parents[2]
        / "chem_compute_ml/tests/test_random_forest_publication.py"
    )
)
PUBLISH = "ml_train_publish_training_archive"
VALIDATE = "ml_train_validate_training_publication"


@pytest.fixture
def case(tmp_path, monkeypatch, request):
    flavor, mode = getattr(request, "param", ("plain", "assist"))
    original, _, calls, spec = HELPERS["publication_case"].__wrapped__(
        tmp_path, monkeypatch, SimpleNamespace(param=flavor)
    )
    raw = original.archive_write_request.content
    if mode == "reproducible":
        prep = spec.training_request.manifest.request.training_preparation
        preview = prep.input_preview.model_copy(update={"execution_mode": ExecutionMode(mode)})
        manifest = ml.compile_ml_training_manifest(
            spec.training_request.manifest.request.model_copy(
                update={"training_preparation": prep.model_copy(update={"input_preview": preview})}
            )
        )
        training = spec.training_request.model_copy(update={"manifest": manifest})
        spec = spec.model_copy(update={"training_request": training})
        raw = ml.canonical_ml_random_forest_archive_bytes(
            ml.compile_ml_random_forest_archive(ml.fit_ml_random_forest(training), spec)
        )
    evidence = tmp_path / "evidence"
    evidence.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence))
    payload = original.model_dump(mode="json")
    write = payload["archive_write_request"]
    write.pop("content")
    write["object_key"] = f"ml/training-archives/{sha256(raw).hexdigest()}.json"
    write["profile"]["base_uri"] = (evidence / "store").as_uri()
    source = tmp_path / "training-archive.json"
    source.write_bytes(raw)
    load_chem_mcp_server()
    from servers import ml_training_publication as module

    return SimpleNamespace(
        payload={
            "project_root": str(tmp_path),
            "archive_path": str(source),
            "archive_sha256": sha256(raw).hexdigest(),
            "operation_dir": str(evidence / "attempt-1"),
            "request": payload,
        },
        module=module,
        calls=calls,
        mode=mode,
        flavor=flavor,
        evidence=evidence,
    )


def _call(payload, *, mode="assist", tool=PUBLISH):
    return load_chem_mcp_server().chem_compute_call_tool(
        {"server": "ml-train", "tool": tool, "execution_mode": mode, "arguments": payload}
    )


def _ok(response):
    assert response["result_status"] == "ok", json.dumps(response, indent=2)
    assert response["result"]["status"] == "ok", response
    return response["result"]


def _blocked(response):
    assert response["result_status"] == "blocked", response
    return response["result"]


def _validation(case, result):
    publication = result["publication"]
    return {
        "project_root": case.payload["project_root"],
        "receipt_path": publication["receipt_path"],
        "receipt_sha256": publication["receipt_sha256"],
        "evidence_root": str(case.evidence),
    }


def _resume(case, result, index):
    checkpoint = next(
        r for r in result["records"] if r["path"].endswith(f"checkpoint-{index}.json")
    )
    return {
        **case.payload,
        "operation_dir": str(case.evidence / "attempt-2"),
        "resume_from": checkpoint,
    }


def test_daily_archive_publication_is_discoverable():
    result = load_chem_mcp_server().chem_compute_list_tools(
        {"server": "ml-train", "execution_mode": "assist"}
    )
    names = {tool["name"] for tool in result["tools"]}
    assert "ml_train_publish_training_archive" in names
    assert "ml_train_validate_training_publication" in names
    entries = {tool["name"]: tool for tool in result["tools"]}
    schema = entries[PUBLISH]["inputSchema"]
    write = schema["$defs"]["ObjectStoreWriteRequest"]
    assert "content" not in write["properties"] and "content" not in write["required"]
    assert write["additionalProperties"] is False
    assert entries[PUBLISH]["annotations"]["readOnlyHint"] is False
    assert entries[VALIDATE]["annotations"]["readOnlyHint"] is True


@pytest.mark.parametrize(
    "case",
    [(f, m) for f in ["plain", "electrochemical"] for m in ["assist", "reproducible"]],
    indirect=True,
)
def test_daily_publication_persists_original_handoff_and_replays_without_writes(case, monkeypatch):
    before = list(case.calls)
    result = _ok(_call(case.payload, mode=case.mode))
    assert result["write_attempted"] is result["side_effects_executed"] is True
    assert result["training_executed"] is result["model_execution_verified"] is False
    expected = 1.75 if case.flavor == "electrochemical" else 0.25
    assert result["metric_results"] == {"mae": expected, "rmse": expected}
    operation = Path(case.payload["operation_dir"])
    assert {p.name for p in operation.iterdir()} == {
        "started.json",
        "publication.json",
        *[
            f"{kind}-{i}.json"
            for kind in ["write-intent", "write-response", "checkpoint"]
            for i in range(1, 4)
        ],
    }
    for record in result["records"]:
        assert sha256(Path(record["path"]).read_bytes()).hexdigest() == record["sha256"]
    receipt = ml.MlRandomForestPublicationReceipt.model_validate_json(
        (operation / "publication.json").read_bytes()
    )
    assert receipt.receipt_sha256 == result["publication"]["content_receipt_sha256"]
    assert result["model_artifact_ref"] == receipt.handoff.model_binding.actual_model_artifact_ref
    assert case.calls == before
    snapshot = {str(p): p.read_bytes() for p in case.evidence.rglob("*") if p.is_file()}
    monkeypatch.delenv("CHEM_COMPUTE_EVIDENCE_ROOT")
    monkeypatch.setattr(
        case.module.LocalArtifactStoreAdapter, "write", lambda *a: pytest.fail("readonly write")
    )
    monkeypatch.setattr(case.module, "publish_new_bytes", lambda *a: pytest.fail("readonly record"))
    verified = _ok(_call(_validation(case, result), mode=case.mode, tool=VALIDATE))
    assert verified["publication_revalidated"] is True
    assert verified["receipt_sha256"] == receipt.receipt_sha256
    assert verified["side_effects_executed"] is False
    assert snapshot == {str(p): p.read_bytes() for p in case.evidence.rglob("*") if p.is_file()}


@pytest.mark.parametrize("failure_index", [2, 3])
def test_confirmed_prefix_resumes_with_explicit_checkpoint_and_new_attempt(
    case, monkeypatch, failure_index
):
    original = case.module.LocalArtifactStoreAdapter.write
    writes = []

    def fail(store, request):
        writes.append(request.role)
        if len(writes) == failure_index:
            raise OSError("synthetic failure before write")
        return original(store, request)

    monkeypatch.setattr(case.module.LocalArtifactStoreAdapter, "write", fail)
    broken = _blocked(_call(case.payload))
    assert len(broken["completed_writes"]) == failure_index - 1
    assert broken["last_write_receipt"] is None
    assert broken["attempted_write"]["role"] == writes[-1]
    prefix = {p.name: p.read_bytes() for p in Path(case.payload["operation_dir"]).iterdir()}
    monkeypatch.setattr(case.module.LocalArtifactStoreAdapter, "write", original)
    result = _ok(_call(_resume(case, broken, failure_index - 1)))
    new_intents = [p for p in result["records"] if "/write-intent-" in p["path"]]
    assert len(new_intents) == 4 - failure_index
    assert prefix == {p.name: p.read_bytes() for p in Path(case.payload["operation_dir"]).iterdir()}


@pytest.mark.parametrize(
    "fault", ["lost_response", "readback", "checkpoint", "response_record", "checkpoint_cleanup"]
)
def test_uncertain_write_or_record_stops_without_blind_retries(case, monkeypatch, fault):
    write = case.module.LocalArtifactStoreAdapter.write
    read = case.module.LocalArtifactStoreAdapter.read
    publish = case.module.publish_new_bytes
    writes = []

    def observed(store, request):
        writes.append(request.role)
        receipt = write(store, request)
        if len(writes) == 2 and fault == "lost_response":
            raise OSError("synthetic lost response")
        return receipt

    def unreadable(store, request):
        if len(writes) == 2 and fault == "readback":
            raise OSError("synthetic failed readback")
        return read(store, request)

    def records(path, raw):
        if path.name == "checkpoint-2.json" and fault in {"checkpoint", "checkpoint_cleanup"}:
            if fault == "checkpoint_cleanup":
                publish(path, raw)
            raise OSError("synthetic checkpoint publication or cleanup failure")
        if path.name == "write-response-2.json" and fault == "response_record":
            raise OSError("synthetic response publication failure")
        return publish(path, raw)

    monkeypatch.setattr(case.module.LocalArtifactStoreAdapter, "write", observed)
    monkeypatch.setattr(case.module.LocalArtifactStoreAdapter, "read", unreadable)
    monkeypatch.setattr(case.module, "publish_new_bytes", records)
    broken = _blocked(_call(case.payload))
    assert writes == ["ml_training_archive", "model"]
    assert broken["stage"] == "model"
    assert broken["write_attempted"] is broken["side_effects_may_have_occurred"] is True
    assert len(broken["completed_writes"]) == (2 if fault.startswith("checkpoint") else 1)
    if fault.startswith("checkpoint"):
        assert broken["last_write_receipt"] is not None
        pending = [a for a in broken["record_attempts"] if not a["publication_confirmed"]]
        assert len(pending) == 1 and pending[0]["path"].endswith("checkpoint-2.json")
    monkeypatch.setattr(case.module.LocalArtifactStoreAdapter, "read", read)
    monkeypatch.setattr(case.module, "publish_new_bytes", publish)
    retried = _blocked(_call(_resume(case, broken, 1)))
    assert len(retried["completed_writes"]) == 1
    assert len(writes) == 3  # one refused original immutable write, never inference/third object
    assert not any(p.name == "checkpoint-3.json" for p in case.evidence.rglob("*"))


@pytest.mark.parametrize(
    "fault",
    [
        "missing",
        "expired",
        "scope",
        "archive_hash",
        "archive_budget",
        "source",
        "mode",
        "unknown",
        "content",
        "nan",
    ],
)
def test_invalid_request_never_writes_objects_and_reports_diagnostic_attempt(
    case, monkeypatch, fault
):
    payload = copy.deepcopy(case.payload)
    write = payload["request"]["archive_write_request"]
    if fault == "missing":
        write["authorization_ticket"] = None
    elif fault == "expired":
        write["authorization_ticket"]["expires_at"] = (
            datetime.now(UTC) - timedelta(seconds=1)
        ).isoformat()
    elif fault == "scope":
        write["authorization_command"] = "unrelated"
    elif fault == "archive_hash":
        payload["archive_sha256"] = "0" * 64
    elif fault == "archive_budget":
        payload["request"]["max_archive_bytes"] = 1
    elif fault in {"unknown", "content", "nan"}:
        if fault == "unknown":
            payload["unexpected"] = True
        elif fault == "content":
            write["content"] = "injected"
        else:
            payload["request"]["max_rows"] = float("nan")
    else:
        path = Path(payload["archive_path"])
        doc = json.loads(path.read_bytes())
        preview = doc["spec"]["training_request"]["manifest"]["request"]["training_preparation"][
            "input_preview"
        ]
        if fault == "mode":
            preview["execution_mode"] = "reproducible"
        else:
            source = Path(preview["dataset_snapshot"]["source_hashes"][0]["source_path"])
            source.write_text("changed")
        path.write_text(json.dumps(doc, sort_keys=True, separators=(",", ":")))
        payload["archive_sha256"] = sha256(path.read_bytes()).hexdigest()
    monkeypatch.setattr(
        case.module.LocalArtifactStoreAdapter, "write", lambda *a: pytest.fail("invalid write")
    )
    if fault in {"unknown", "content", "nan"}:
        response = _call(payload)
        assert response["handler_executed"] is False
        with execution_mode_scope("assist"):
            result = case.module.ml_train_publish_training_archive(payload)
        assert result["status"] == "BLOCK"
    else:
        result = _blocked(_call(payload))
    assert result["write_attempted"] is False
    # Source content validation belongs to the original domain preflight. Its
    # failure may have started a diagnostic attempt, never an object write.
    assert result["side_effects_executed"] is (fault == "source")
    assert Path(payload["operation_dir"]).exists() is (fault == "source")


@pytest.mark.parametrize(
    "fault",
    [
        "archive",
        "store",
        "operation",
        "source",
        "parent",
        "relative",
        "project_alias",
        "source_repo",
        "install_root",
        "evidence_repo",
        "no_evidence",
        "missing_parent",
    ],
)
def test_scope_failures_precede_domain_validation_and_side_effects(
    case, tmp_path, monkeypatch, fault
):
    payload = copy.deepcopy(case.payload)
    outside = tmp_path.parent / "outside"
    if fault in {"archive", "operation"}:
        payload[{"archive": "archive_path", "operation": "operation_dir"}[fault]] = str(outside)
    elif fault == "store":
        payload["request"]["archive_write_request"]["profile"]["base_uri"] = outside.as_uri()
    elif fault == "parent":
        payload["archive_path"] = str(tmp_path / ".." / tmp_path.name / "training-archive.json")
    elif fault == "relative":
        payload["project_root"] = "relative"
    elif fault == "project_alias":
        alias = tmp_path.parent / (tmp_path.name + "-alias")
        alias.symlink_to(tmp_path, target_is_directory=True)
        payload["project_root"] = str(alias)
    elif fault in {"source_repo", "evidence_repo"}:
        root = str(Path(__file__).resolve().parents[3])
        if fault == "source_repo":
            payload["project_root"] = root
        else:
            monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", root)
    elif fault == "install_root":
        monkeypatch.setenv("CHEM_COMPUTE_INSTALL_ROOT", str(case.evidence))
    elif fault == "no_evidence":
        monkeypatch.delenv("CHEM_COMPUTE_EVIDENCE_ROOT")
    elif fault == "missing_parent":
        payload["operation_dir"] = str(case.evidence / "missing" / "attempt")
    else:
        path = Path(payload["archive_path"])
        doc = json.loads(path.read_bytes())
        snapshot = doc["spec"]["training_request"]["manifest"]["request"]["training_preparation"][
            "input_preview"
        ]["dataset_snapshot"]
        snapshot["source_hashes"][0]["source_path"] = str(outside)
        path.write_text(json.dumps(doc))
        payload["archive_sha256"] = sha256(path.read_bytes()).hexdigest()
    monkeypatch.setattr(
        case.module.MlRandomForestPublicationRequest,
        "model_validate",
        lambda *a: pytest.fail("domain before scope"),
    )
    result = _blocked(_call(payload))
    assert result["write_attempted"] is result["side_effects_executed"] is False


@pytest.mark.parametrize("fault", ["archive", "evidence", "store", "operation_parent", "source"])
def test_symlink_scope_rejected_before_domain(case, tmp_path, monkeypatch, fault):
    payload = copy.deepcopy(case.payload)
    if fault == "archive":
        alias = tmp_path / "archive-alias.json"
        alias.symlink_to(payload["archive_path"])
        payload["archive_path"] = str(alias)
    elif fault == "evidence":
        alias = tmp_path / "evidence-alias"
        alias.symlink_to(case.evidence, target_is_directory=True)
        monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(alias))
    elif fault == "store":
        (case.evidence / "store").symlink_to(tmp_path / "store", target_is_directory=True)
    elif fault == "operation_parent":
        alias = case.evidence / "alias"
        alias.symlink_to(case.evidence, target_is_directory=True)
        payload["operation_dir"] = str(alias / "attempt")
    else:
        raw = json.loads(Path(payload["archive_path"]).read_bytes())
        source = Path(
            raw["spec"]["training_request"]["manifest"]["request"]["training_preparation"][
                "input_preview"
            ]["dataset_snapshot"]["source_hashes"][0]["source_path"]
        )
        original = source.with_suffix(".original")
        source.rename(original)
        source.symlink_to(original)
    monkeypatch.setattr(
        case.module.MlRandomForestPublicationRequest,
        "model_validate",
        lambda *a: pytest.fail("domain before symlink scope"),
    )
    result = _blocked(_call(payload))
    assert result["side_effects_executed"] is False


def test_attempt_is_exclusive_under_concurrent_calls_and_never_overwrites(case, monkeypatch):
    write = case.module.LocalArtifactStoreAdapter.write
    started, release = Event(), Event()
    writes = []

    def observed(store, request):
        writes.append(request.role)
        if len(writes) == 1:
            started.set()
            assert release.wait(timeout=15)
        return write(store, request)

    monkeypatch.setattr(case.module.LocalArtifactStoreAdapter, "write", observed)
    with ThreadPoolExecutor(2) as pool:
        winner = pool.submit(_call, case.payload)
        assert started.wait(timeout=15)
        try:
            blocked = _blocked(_call(case.payload))
            assert blocked["side_effects_executed"] is False
        finally:
            release.set()
        result = _ok(winner.result())
    assert writes == ["ml_training_archive", "model", "raw_output"]
    assert _ok(_call(_validation(case, result), tool=VALIDATE))["publication_revalidated"]


@pytest.mark.parametrize("fault", ["hash", "request", "prefix"])
def test_checkpoint_binding_drift_rejected_without_new_attempt(case, monkeypatch, fault):
    first = _ok(_call(case.payload))
    resumed = _resume(case, first, 3)
    if fault == "hash":
        resumed["resume_from"]["sha256"] = "0" * 64
    elif fault == "request":
        resumed["request"]["request_id"] += ".drift"
    else:
        path = Path(resumed["resume_from"]["path"])
        doc = json.loads(path.read_bytes())
        doc["completed_writes"] = []
        alternate = case.evidence / "bad-checkpoint.json"
        alternate.write_text(json.dumps(doc))
        resumed["resume_from"] = {
            "path": str(alternate),
            "sha256": sha256(alternate.read_bytes()).hexdigest(),
        }
    monkeypatch.setattr(
        case.module.LocalArtifactStoreAdapter,
        "write",
        lambda *a: pytest.fail("checkpoint drift wrote"),
    )
    assert _blocked(_call(resumed))["side_effects_executed"] is False
    assert not Path(resumed["operation_dir"]).exists()


@pytest.mark.parametrize("position", ["directory", "object", "manifest"])
def test_declared_artifact_symlink_rejected_before_delegate_io(
    case, tmp_path, monkeypatch, position
):
    payload = case.payload
    profile = payload["request"]["archive_write_request"]["profile"]
    raw = Path(payload["archive_path"]).read_bytes()
    request = ml.MlRandomForestPublicationRequest.model_validate(
        {
            **payload["request"],
            "archive_write_request": {
                **payload["request"]["archive_write_request"],
                "content": raw,
            },
        }
    )
    delegate = case.module.LocalArtifactStoreAdapter(request.archive_write_request.profile)
    write = request.archive_write_request
    object_path, manifest = delegate._object_paths(
        namespace_id=write.namespace_policy.namespace_id,
        object_key=write.object_key,
        content_sha256=payload["archive_sha256"],
        allowed_prefixes=write.namespace_policy.allowed_prefixes,
        denied_prefixes=(),
    )
    assert object_path.is_relative_to(Path(profile["base_uri"].removeprefix("file://")))
    if position == "directory":
        object_path.parent.parent.mkdir(parents=True)
        target = tmp_path / "alias-target"
        target.mkdir()
        object_path.parent.symlink_to(target, target_is_directory=True)
    else:
        object_path.parent.mkdir(parents=True)
        (object_path if position == "object" else manifest).symlink_to(tmp_path / "missing-target")
    monkeypatch.setattr(
        case.module.LocalArtifactStoreAdapter,
        "write",
        lambda *a: pytest.fail("delegate write followed symlink"),
    )
    monkeypatch.setattr(
        case.module.LocalArtifactStoreAdapter,
        "read",
        lambda *a: pytest.fail("delegate read followed symlink"),
    )
    result = _blocked(_call(payload))
    assert result["write_attempted"] is False
    assert not (tmp_path / "missing-target").exists()


@pytest.mark.parametrize("record", ["started.json", "write-intent-1.json"])
def test_record_failure_before_first_object_preserves_attempt_without_writing(
    case, monkeypatch, record
):
    publish = case.module.publish_new_bytes

    def fail(path, raw):
        if path.name == record:
            raise OSError("synthetic record write failure")
        return publish(path, raw)

    monkeypatch.setattr(case.module, "publish_new_bytes", fail)
    monkeypatch.setattr(
        case.module.LocalArtifactStoreAdapter,
        "write",
        lambda *a: pytest.fail("record failure wrote object"),
    )
    result = _blocked(_call(case.payload))
    assert result["write_attempted"] is False
    assert result["side_effects_executed"] is True
    assert any(
        a["path"].endswith(record) and not a["publication_confirmed"]
        for a in result["record_attempts"]
    )


@pytest.mark.parametrize("overlap", ["store_in_attempt", "attempt_in_store", "same"])
def test_operation_and_store_scopes_must_be_separate(case, overlap):
    store = case.evidence / "store"
    if overlap == "store_in_attempt":
        case.payload["operation_dir"] = str(store)
        case.payload["request"]["archive_write_request"]["profile"]["base_uri"] = (
            store / "nested"
        ).as_uri()
    elif overlap == "attempt_in_store":
        store.mkdir()
        case.payload["operation_dir"] = str(store / "attempt")
    else:
        case.payload["operation_dir"] = str(store)
    result = _blocked(_call(case.payload))
    assert result["side_effects_executed"] is False
    assert "attempt_and_store_must_be_separate" in result["message"]


@pytest.mark.parametrize("target", ["operation", "store", "future_install", "source_read"])
def test_broad_evidence_root_cannot_authorize_runtime_target(case, tmp_path, monkeypatch, target):
    root = Path(__file__).resolve().parents[3]
    payload = copy.deepcopy(case.payload)
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", "/")
    if target == "operation":
        payload["operation_dir"] = str(root / "forbidden-publication-attempt")
    elif target == "store":
        payload["request"]["archive_write_request"]["profile"]["base_uri"] = (
            root / "forbidden-publication-store"
        ).as_uri()
    elif target == "future_install":
        install = tmp_path / "future-install"
        monkeypatch.setenv("CHEM_COMPUTE_INSTALL_ROOT", str(install))
        payload["request"]["archive_write_request"]["profile"]["base_uri"] = (
            install / "store"
        ).as_uri()
    else:
        payload["archive_path"] = str(root / "pyproject.toml")
    monkeypatch.setattr(
        case.module.MlRandomForestPublicationRequest,
        "model_validate",
        lambda *a: pytest.fail("runtime path reached domain"),
    )
    result = _blocked(_call(payload))
    assert result["side_effects_executed"] is result["write_attempted"] is False


def test_existing_project_root_exclusions_remain_the_same(case, tmp_path, monkeypatch):
    from servers.authorization import AuthorizationTicketRootPolicyError, resolve_project_root

    assert resolve_project_root(str(tmp_path)) == tmp_path
    root = Path(__file__).resolve().parents[3]
    for value in [root, root / "tools"]:
        with pytest.raises(AuthorizationTicketRootPolicyError, match="project_root_not_configured"):
            resolve_project_root(str(value))
    monkeypatch.setenv("CHEM_COMPUTE_INSTALL_ROOT", str(case.evidence))
    with pytest.raises(AuthorizationTicketRootPolicyError, match="project_root_not_configured"):
        resolve_project_root(str(case.evidence))


@pytest.mark.parametrize(
    "fault", ["hash", "source", "object", "duplicate_json", "missing_evidence"]
)
def test_readonly_revalidation_rejects_drift_without_any_record_writes(case, monkeypatch, fault):
    result = _ok(_call(case.payload))
    validation = _validation(case, result)
    if fault == "hash":
        validation["receipt_sha256"] = "0" * 64
    elif fault == "missing_evidence":
        validation.pop("evidence_root")
        # A missing external root is tested separately below; here an explicit
        # wrong root must not authorize external object reads.
        validation["project_root"] = str(case.evidence / "empty-project")
        Path(validation["project_root"]).mkdir()
        monkeypatch.delenv("CHEM_COMPUTE_EVIDENCE_ROOT")
    elif fault == "duplicate_json":
        path = Path(validation["receipt_path"])
        raw = path.read_bytes()
        alternate = case.evidence / "duplicate-receipt.json"
        alternate.write_bytes(b'{"receipt_sha256":"' + b"0" * 64 + b'",' + raw[1:])
        validation["receipt_path"] = str(alternate)
        validation["receipt_sha256"] = sha256(alternate.read_bytes()).hexdigest()
    else:
        receipt = json.loads(Path(validation["receipt_path"]).read_bytes())
        if fault == "object":
            from chem_compute_core.local_engine_files import local_reference_path

            path = local_reference_path(receipt["write_receipts"][1]["object_uri"])
        else:
            path = Path(
                receipt["handoff"]["request"]["validation_receipt"]["evaluation"]["request"][
                    "dataset_snapshot"
                ]["source_hashes"][0]["source_path"]
            )
        path.write_text("tampered")
    monkeypatch.setattr(
        case.module, "publish_new_bytes", lambda *a: pytest.fail("readonly wrote record")
    )
    monkeypatch.setattr(
        case.module.LocalArtifactStoreAdapter,
        "write",
        lambda *a: pytest.fail("readonly wrote object"),
    )
    rejected = _blocked(_call(validation, tool=VALIDATE))
    assert rejected["write_attempted"] is rejected["side_effects_executed"] is False


def test_external_evidence_root_and_complete_checkpoint_need_no_current_write_ticket(
    case, tmp_path, monkeypatch
):
    evidence = tmp_path.parent / (tmp_path.name + "-external-evidence")
    evidence.mkdir()
    case.evidence = evidence
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence))
    case.payload["operation_dir"] = str(evidence / "attempt-1")
    case.payload["request"]["archive_write_request"]["profile"]["base_uri"] = (
        evidence / "store"
    ).as_uri()
    original = _ok(_call(case.payload))
    # Advance the authorization clock instead of altering any pinned content.
    from chem_compute_core import authorization

    future = datetime.now(UTC) + timedelta(days=2)

    class FutureDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return future.astimezone(tz) if tz is not None else future.replace(tzinfo=None)

    monkeypatch.setattr(authorization, "datetime", FutureDateTime)
    payload = case.payload
    request = ml.MlRandomForestPublicationRequest.model_validate(
        {
            **payload["request"],
            "archive_write_request": {
                **payload["request"]["archive_write_request"],
                "content": Path(payload["archive_path"]).read_bytes(),
            },
        }
    )
    denied = case.module.evaluate_object_store_write_admission(
        request.archive_write_request,
        adapter_profile=request.archive_write_request.profile,
    )
    assert "authorization_ticket_expired" in denied.blockers
    monkeypatch.setattr(
        case.module,
        "evaluate_object_store_write_admission",
        lambda *a, **kw: pytest.fail("complete replay checked write authority"),
    )
    monkeypatch.setattr(
        case.module.LocalArtifactStoreAdapter,
        "write",
        lambda *a: pytest.fail("complete replay wrote object"),
    )
    replayed = _ok(_call(_resume(case, original, 3)))
    assert replayed["write_attempted"] is False
    assert (
        replayed["publication"]["content_receipt_sha256"]
        == original["publication"]["content_receipt_sha256"]
    )
    assert _ok(_call(_validation(case, original), tool=VALIDATE))["publication_revalidated"]


def test_new_source_stdio_resumes_confirmed_prefix_without_models(case, tmp_path, monkeypatch):
    write = case.module.LocalArtifactStoreAdapter.write
    calls = []

    def fail(store, request):
        calls.append(request.role)
        if len(calls) == 2:
            raise OSError("synthetic second write stopped")
        return write(store, request)

    monkeypatch.setattr(case.module.LocalArtifactStoreAdapter, "write", fail)
    broken = _blocked(_call(case.payload))
    resume = _resume(case, broken, 1)
    # sitecustomize guards the actual newly started source stdio process.
    guard = tmp_path / "guard"
    guard.mkdir()
    (guard / "sitecustomize.py").write_text("""import sys
class NoModels:
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'sklearn','skops'}:raise AssertionError('unexpected model import')
sys.meta_path.insert(0,NoModels())
""")
    session = start_mcp_server(
        "compute",
        env_overrides={
            "CHEM_COMPUTE_PROJECT_ROOT": case.payload["project_root"],
            "PYTHONPATH": os.pathsep.join([str(guard), os.environ.get("PYTHONPATH", "")]),
        },
    )
    try:
        initialize_mcp(session)
        output = call_mcp_tool(
            session,
            "chem_compute_call_tool",
            {
                "server": "ml-train",
                "tool": PUBLISH,
                "execution_mode": "assist",
                "arguments": resume,
            },
            2,
        )
        published = _ok(output)
        replay = call_mcp_tool(
            session,
            "chem_compute_call_tool",
            {
                "server": "ml-train",
                "tool": VALIDATE,
                "execution_mode": "assist",
                "arguments": _validation(case, published),
            },
            3,
        )
        assert _ok(replay)["publication_revalidated"]
    finally:
        session.terminate()
        session.wait(timeout=15)
    assert len([r for r in published["records"] if "/write-intent-" in r["path"]]) == 2


@pytest.mark.parametrize("tool", [PUBLISH, VALIDATE])
def test_direct_controlled_handler_rejects_before_parse(monkeypatch, tool):
    from chem_compute_core.execution_mode import execution_mode_scope

    load_chem_mcp_server()
    from servers import ml_training_publication

    monkeypatch.setattr(
        ml_training_publication, "_schema", lambda **kw: pytest.fail("controlled parsed")
    )
    with execution_mode_scope("controlled"):
        result = getattr(ml_training_publication, tool)({})
    assert result["blockers"] == ["ml_publication_daily_mode_required"]


@pytest.mark.parametrize(
    "case", [("plain", "assist"), ("electrochemical", "assist")], indirect=True
)
def test_new_source_process_and_stdio_revalidate_without_model_libraries(case, tmp_path):
    result = _ok(_call(case.payload))
    validation = _validation(case, result)
    script = tmp_path / "replay.py"
    script.write_text("""import sys,json,importlib.util
class NoModels:
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'sklearn','skops'}:raise AssertionError('model library imported')
sys.meta_path.insert(0,NoModels())
sys.path.insert(0,sys.argv[1])
from chem_compute_ops import LocalArtifactStoreAdapter
def forbidden(*a,**kw):raise AssertionError('write on replay')
LocalArtifactStoreAdapter.write=forbidden
import chem_mcp_server as router
from servers import ml_training_publication
ml_training_publication.publish_new_bytes=forbidden
out=router.chem_compute_call_tool({'server':'ml-train','tool':'ml_train_validate_training_publication','execution_mode':'assist','arguments':json.loads(sys.argv[2])})
print(json.dumps(out))
""")
    completed = subprocess.run(
        [
            sys.executable,
            str(script),
            str(Path(__file__).resolve().parents[3] / "tools/mcp"),
            json.dumps(validation),
        ],
        env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
        capture_output=True,
        text=True,
        check=True,
    )
    assert _ok(json.loads(completed.stdout))["publication_revalidated"]
    session = start_mcp_server(
        "compute", env_overrides={"CHEM_COMPUTE_PROJECT_ROOT": str(tmp_path)}
    )
    try:
        initialize_mcp(session)
        output = call_mcp_tool(
            session,
            "chem_compute_call_tool",
            {
                "server": "ml-train",
                "tool": VALIDATE,
                "execution_mode": "assist",
                "arguments": validation,
            },
        )
    finally:
        session.terminate()
        session.wait(timeout=15)
    assert _ok(output)["publication_revalidated"]
