"""Public cleanup removes only the original retained alias, with durable no-retry intent."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
import test_vasp_submission_local_parse as local_cases
import test_vasp_submission_materialization as cases
import test_vasp_submission_materialization_recovery as recovery
import yaml
from chem_compute_core.durable_state import durable_state_payload_sha256 as digest
from chem_compute_ops.materialization_staging_cleanup import STAGING_CLEANUP_PROFILE
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore

from chem_compute_core import file_output

original_submission_case = recovery.original_submission_case
outputs_case = recovery.outputs_case
archive_case = recovery.archive_case
materialization_case = recovery.materialization_case
schema_case = recovery.schema_case
ordinary_approval_cache = recovery.ordinary_approval_cache
parse_case = recovery.parse_case
local_parse_case = recovery.local_parse_case


@pytest.mark.parametrize("failed", ["main", "cleanup", "both"])
def test_cleanup_failed_fresh_read_never_returns_cached_latest(schema_case, monkeypatch, failed):
    module = schema_case.materializer

    def record(name, payload):
        return SimpleNamespace(
            key=SimpleNamespace(entity_id=name),
            revision=1,
            payload=payload,
            model_dump=lambda **kw: {"synthetic_record": name, "payload": payload},
        )

    main = record(
        "original-main",
        {
            "receipt": None,
            "preparation": {},
            "active": True,
            "publication_pending": True,
        },
    )
    cleanup = record("cached-cleanup", {"receipt": {"synthetic": True}})

    def unreadable():
        raise OSError("PRIVATE_LATEST_UNREADABLE")

    class Cleaner:
        def __init__(self, **kw):
            pass

        def read(self, *a):
            return cleanup

        def verify_completed(self, *a, **kw):
            raise ValueError("PRIVATE_REPLAY_POSTCHECK")

        def read_latest_record(self, *a):
            return unreadable() if failed in {"cleanup", "both"} else cleanup

    monkeypatch.setattr(module, "DurableMaterializationStagingCleaner", Cleaner)
    monkeypatch.setattr(module, "SqliteDurableStateStore", lambda **kw: object())
    request = SimpleNamespace(
        operation="inspect_cleanup",
        max_total_record_bytes=128000000,
        expected_cleanup_record_sha256=digest(cleanup.model_dump()),
        expected_record_sha256=digest(main.model_dump()),
        max_bytes=4096,
    )
    materializer = SimpleNamespace(
        read=lambda *a: unreadable() if failed in {"main", "both"} else main,
    )
    result = module._staging_cleanup(
        request,
        source=SimpleNamespace(state_database=Path("/not-opened/state.sqlite3")),
        collection=None,
        latest=main,
        runner=None,
        store=None,
        source_guard=lambda: None,
        state={},
        evidence=None,
        store_root=None,
        materializer=materializer,
        result=lambda **kw: {"staging_cleanup_verified": False, "local_file_verified": False, **kw},
    )
    assert result["status"] == "BLOCK", result
    assert not result["staging_cleanup_verified"] and not result["local_file_verified"]
    assert "PRIVATE_" not in json.dumps(result)
    if failed in {"main", "both"}:
        assert result["latest_state_read_failed"]
        assert "record" not in result and "record_sha256" not in result
        assert "materialization_complete" not in result
    if failed in {"cleanup", "both"}:
        assert result["cleanup_state_read_failed"]
        assert "cleanup_record" not in result and "cleanup_record_sha256" not in result
        assert "cleanup_complete" not in result


@pytest.fixture
def submission_case(request, monkeypatch, ordinary_approval_cache):
    if (
        request.node.originalname
        == "test_retained_alias_cleanup_reaches_real_parser_and_new_process"
    ):
        return local_cases.submission_case.__wrapped__(request, monkeypatch)
    return recovery.submission_case.__wrapped__(request, monkeypatch, ordinary_approval_cache)


def _retained(case, monkeypatch, payload=None):
    unlink = file_output.os.unlink

    def retained(name, **kwargs):
        if str(name).startswith(".chem-publish-"):
            raise OSError("PRIVATE_RETAIN_STAGING_ALIAS")
        return unlink(name, **kwargs)

    with monkeypatch.context() as interrupted:
        interrupted.setattr(file_output.os, "unlink", retained)
        pending = recovery._lose_reply(case, monkeypatch, payload)
    preparation = pending["materialization_preparation"]
    directory = Path(preparation["request"]["destination_directory"])
    final = directory / preparation["request"]["checkpoint"]["request"]["filename"]
    staging = directory / preparation["staging_filename"]
    assert final.stat().st_ino == staging.stat().st_ino
    assert final.stat().st_nlink == staging.stat().st_nlink == 2
    return pending, final, staging


def _cleanup_payload(payload, pending, lease):
    return recovery._reconcile_payload(payload, pending) | {
        "operation": "cleanup_staging",
        "materialization_project_lease_path": lease,
    }


def _inspect(payload, cleanup_pin=None):
    result = {
        key: value
        for key, value in payload.items()
        if key
        not in {
            "materialization_project_lease_path",
            "operator",
            "purpose",
        }
    } | {"operation": "inspect_cleanup"}
    if cleanup_pin is not None:
        result["expected_cleanup_record_sha256"] = cleanup_pin
    return result


def _lease(case):
    original = yaml.safe_load(Path(case.archive_payload["archive_project_lease_path"]).read_text())
    return case.auth.authorization_create_project_lease(
        {
            **original,
            "lease_id": "fixture.original-service.staging-cleanup",
            "allowed_operations": ["materialize"],
            "runner_profile_refs": [STAGING_CLEANUP_PROFILE],
            "expected_artifacts": list(case.materialize_payload["artifact_names"]),
        }
    )["lease_path"]


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
def test_original_two_links_require_cleanup_then_independent_confirmation(
    materialization_case, monkeypatch, tmp_path, mode
):
    case = materialization_case
    pending, final, staging = _retained(case, monkeypatch)
    reconciliation = recovery._reconcile_payload(case.materialize_payload, pending)
    blocked = cases._call(case, reconciliation, mode)
    assert blocked["status"] == "BLOCK", blocked
    assert final.stat().st_nlink == 2 and staging.exists()
    unrelated = case.directory / ".chem-publish-unrelated.tmp"
    unrelated.write_bytes(b"preserve unrelated work")
    content, inode = final.read_bytes(), final.stat().st_ino
    payload = _cleanup_payload(case.materialize_payload, pending, _lease(case))
    recovery._forbid_publication(case, monkeypatch)
    cleaned = cases._call(case, payload, mode)
    assert cleaned["status"] == "staging_cleaned", json.dumps(cleaned, indent=2)
    assert cleaned["staging_cleanup_verified"] and cleaned["cleanup_complete"]
    assert not cleaned["reconciliation_confirmed"]
    assert not cleaned["local_files_materialized"]
    assert cleaned["record"] == pending["record"]
    assert cleaned["record_sha256"] == digest(pending["record"])
    assert cleaned["cleanup_record_sha256"] == digest(cleaned["cleanup_record"])
    assert not staging.exists() and final.stat().st_nlink == 1
    assert final.read_bytes() == content and final.stat().st_ino == inode
    assert unrelated.read_bytes() == b"preserve unrelated work"
    # An existing intent, including successful completion, cannot authorize another unlink.
    repeat = cases._call(case, payload, mode)
    assert repeat["status"] == "BLOCK", repeat
    assert not repeat["internal_ticket_issue_attempted"]
    assert not repeat["unlink_attempted"]
    confirmed = cases._call(case, reconciliation, mode)
    assert confirmed["status"] == "reconciled", confirmed
    exact = payload | {
        "expected_record_sha256": confirmed["record_sha256"],
        "expected_cleanup_record_sha256": cleaned["cleanup_record_sha256"],
    }
    Path(payload["materialization_project_lease_path"]).unlink()
    cases._never_publish(monkeypatch)
    monkeypatch.setattr(
        file_output.os, "unlink", lambda *a, **kw: pytest.fail("read-only cleanup replay unlinked")
    )
    for changes in (
        {"expected_cleanup_record_sha256": "0" * 64},
        {"expected_record_sha256": digest(pending["record"])},
        {"max_total_record_bytes": 0},
        {"max_bytes": 0},
    ):
        refused = cases._call(case, exact | changes, mode)
        assert refused["status"] == "BLOCK", refused
        assert not refused["unlink_attempted"]
        assert not refused["internal_ticket_issue_attempted"]
        assert not refused["database_write_attempted"]
    for replay_payload, status in (
        (exact, "staging_cleaned"),
        (_inspect(exact), "inspected_cleanup"),
    ):
        replay = cases._call(case, replay_payload, mode)
        assert replay["status"] == status, replay
        assert replay["cleanup_record"] == cleaned["cleanup_record"]
        assert replay["staging_cleanup_verified"] and replay["cleanup_complete"]
        assert not replay["unlink_attempted"]
        assert not replay["database_write_attempted"]
        assert not replay["internal_ticket_issue_attempted"]
    restarted = recovery._new_process_replay(case, _inspect(exact), tmp_path)
    assert restarted["status"] == "inspected_cleanup", restarted
    assert restarted["cleanup_record"] == cleaned["cleanup_record"]
    assert restarted["staging_cleanup_verified"]


@pytest.mark.parametrize("fault", ["before", "reply", "after"])
def test_unknown_cleanup_never_reissues_unlink_and_inspection_remains_readonly(
    materialization_case, monkeypatch, fault
):
    case = materialization_case
    pending, final, staging = _retained(case, monkeypatch)
    payload = _cleanup_payload(case.materialize_payload, pending, _lease(case))
    original = file_output.os.unlink

    def interrupted(name, **kwargs):
        if name == staging.name:
            if fault == "before":
                raise OSError("PRIVATE_UNLINK_BEFORE")
            original(name, **kwargs)
            if fault == "reply":
                raise OSError("PRIVATE_UNLINK_REPLY")
            return None
        return original(name, **kwargs)

    with monkeypatch.context() as failure:
        failure.setattr(file_output.os, "unlink", interrupted)
        if fault == "after":
            from chem_compute_ops import materialization_staging_cleanup as runtime

            failure.setattr(
                runtime,
                "reconcile_materialized_artifact",
                lambda *a, **kw: (_ for _ in ()).throw(ValueError("PRIVATE_AFTER")),
            )
        stopped = cases._call(case, payload)
    assert stopped["status"] == "BLOCK", stopped
    assert stopped["unlink_attempted"]
    assert stopped["unlink_returned"] == (fault == "after")
    assert not stopped["cleanup_complete"]
    assert "PRIVATE_" not in json.dumps(stopped)
    assert stopped["record"] == pending["record"]
    assert staging.exists() == (fault == "before")
    assert final.exists()
    pin = stopped["cleanup_record_sha256"]
    if fault != "before":
        confirmed = cases._call(
            case, recovery._reconcile_payload(case.materialize_payload, pending)
        )
        assert confirmed["status"] == "reconciled", confirmed
        payload["expected_record_sha256"] = confirmed["record_sha256"]
    # Freeze all mutations after the unknown outcome, then inspect and retry the original intent.
    cases._never_publish(monkeypatch)
    monkeypatch.setattr(
        file_output.os,
        "unlink",
        lambda *a, **kw: pytest.fail("unknown cleanup blindly retried unlink"),
    )
    inspected = cases._call(case, _inspect(payload, pin))
    assert inspected["status"] == "inspected_cleanup", inspected
    assert not inspected["cleanup_complete"]
    assert not inspected["staging_cleanup_verified"]
    assert inspected["cleanup_record"] == stopped["cleanup_record"]
    retried = cases._call(case, payload | {"expected_cleanup_record_sha256": pin})
    assert retried["status"] == "BLOCK", retried
    for value in (inspected, retried):
        assert not value["unlink_attempted"]
        assert not value["internal_ticket_issue_attempted"]
        assert not value["database_write_attempted"]


def test_cleanup_rejects_wrong_pins_scope_and_file_identity_without_unlink(
    materialization_case, monkeypatch
):
    case = materialization_case
    pending, final, staging = _retained(case, monkeypatch)
    payload = _cleanup_payload(case.materialize_payload, pending, _lease(case))

    def rejected(patch):
        value = cases._call(case, payload | patch)
        assert value["status"] == "BLOCK", value
        assert not value["unlink_attempted"]
        assert final.exists() and staging.exists()

    for field in (
        "expected_record_sha256",
        "expected_source_sha256",
        "expected_collection_sha256",
        "expected_archive_checkpoint_sha256",
    ):
        rejected({field: "0" * 64})
    rejected({"materialization_id": "artifact-materialization." + "0" * 64})
    rejected({"max_total_record_bytes": 0})
    rejected({"max_bytes": 0})
    rejected({"expected_cleanup_record_sha256": "0" * 64})
    lease = Path(payload["materialization_project_lease_path"])
    original = lease.read_bytes()
    for changes in (
        {"allowed_operations": ["archive"]},
        {"runner_profile_refs": ["ops.artifact_materialization.local.v1"]},
        {"target": "ssh"},
        {"revoked_at": "2000-01-01T00:00:00Z"},
    ):
        value = yaml.safe_load(original)
        value.update(changes)
        lease.write_text(yaml.safe_dump(value))
        rejected({})
        lease.write_bytes(original)
    with monkeypatch.context() as changed:
        changed.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(case.project))
        rejected({})
    third = case.directory / "third-link"
    file_output.os.link(final, third)
    rejected({})
    third.unlink()
    original_alias = case.directory / "original-alias"
    staging.rename(original_alias)
    staging.write_bytes(final.read_bytes())
    rejected({})
    staging.unlink()
    original_alias.rename(staging)


@pytest.fixture
def local_materialization_hook(monkeypatch):
    def cleanup_last(case, payload):
        if payload["filename"] != "POSCAR":
            return case.materializer.vasp_submission_materialization(payload)
        case.materialize_payload = payload
        pending, _, _ = _retained(case, monkeypatch, payload)
        reconciliation = recovery._reconcile_payload(payload, pending)
        assert cases._call(case, reconciliation)["status"] == "BLOCK"
        cleaned = cases._call(case, _cleanup_payload(payload, pending, _lease(case)))
        assert cleaned["status"] == "staging_cleaned", json.dumps(cleaned, indent=2)
        confirmed = cases._call(case, reconciliation)
        assert confirmed["status"] == "reconciled", confirmed
        return confirmed

    return cleanup_last


def test_retained_alias_cleanup_reaches_real_parser_and_new_process(
    local_parse_case, monkeypatch, tmp_path
):
    case = local_parse_case
    assert case.materialized["POSCAR"]["status"] == "reconciled"
    local_cases._forbid_persistent_and_remote(case, monkeypatch)
    parsed = local_cases._call(case)
    assert parsed["status"] == "parsed", parsed
    assert parsed["parser_package"]["parser_quality_gate"]["status"] == "pass"
    assert parsed["parser_package"]["parsed_result"]["parser_id"] == "vasp.output.real_directory.v2"
    local_cases._new_process(case, parsed, tmp_path)


def _schema_payload(case, operation):
    payload = recovery._schema_payload(case) | {"operation": "cleanup_staging"}
    return _inspect(payload) if operation == "inspect_cleanup" else payload


@pytest.mark.parametrize("operation", ["cleanup_staging", "inspect_cleanup"])
@pytest.mark.parametrize("mode", ["assist", "reproducible"])
@pytest.mark.parametrize("dry_run", [False, True])
@pytest.mark.parametrize("budget", [0, 128000000])
def test_cleanup_preview_has_no_filesystem_or_database_io(
    schema_case, monkeypatch, operation, mode, dry_run, budget
):
    case = schema_case
    payload = _schema_payload(case, operation) | {"execute": dry_run, "dry_run": dry_run}
    payload["max_total_record_bytes"] = budget
    tools = case.server.build_tools("vasp")

    def forbidden(*a, **kw):
        raise AssertionError("cleanup preview performed I/O")

    monkeypatch.setattr(case.materializer, "build_vasp_submission_output_source", forbidden)
    monkeypatch.setattr(SqliteDurableStateStore, "__init__", forbidden)
    monkeypatch.setattr("builtins.open", forbidden)
    monkeypatch.setattr(Path, "open", forbidden)
    result = case.server.invoke_mcp_tool(
        "vasp", "vasp_submission_materialization", tools, payload, execution_mode=mode
    )
    assert result["call_status"] == "ok", result
    assert result["payload"]["status"] == "planned", result
    for field in (
        "unlink_attempted",
        "database_write_attempted",
        "internal_ticket_issue_attempted",
        "local_files_materialized",
        "materialization_call_attempted",
    ):
        assert not result["payload"][field], field


@pytest.mark.parametrize("operation", ["cleanup_staging", "inspect_cleanup"])
@pytest.mark.parametrize("value", [True, 1.0, "1024", -1, 128000001])
def test_cleanup_strict_record_budget_rejected_before_source(
    schema_case, monkeypatch, operation, value
):
    case = schema_case
    payload = _schema_payload(case, operation) | {"max_total_record_bytes": value}
    monkeypatch.setattr(
        case.materializer,
        "build_vasp_submission_output_source",
        lambda *a, **kw: pytest.fail("invalid cleanup budget opened source"),
    )
    assert cases._call(case, payload)["status"] == "BLOCK"


@pytest.mark.parametrize(
    "field",
    [
        "destination_directory",
        "state_database",
        "preparation",
        "authorization_ticket",
        "staging_filename",
        "cleanup_record",
    ],
)
@pytest.mark.parametrize("operation", ["cleanup_staging", "inspect_cleanup"])
def test_cleanup_forbids_caller_state_or_delete_target_before_io(
    schema_case, monkeypatch, field, operation
):
    case = schema_case
    payload = _schema_payload(case, operation) | {field: "/caller/forged"}
    monkeypatch.setattr(
        case.materializer,
        "build_vasp_submission_output_source",
        lambda *a, **kw: pytest.fail("forged cleanup opened source"),
    )
    assert cases._call(case, payload)["status"] == "BLOCK"


@pytest.mark.parametrize(
    "operation,field",
    [
        (operation, field)
        for operation in ("cleanup_staging", "inspect_cleanup")
        for field in ("materialization_id", "expected_record_sha256", "max_total_record_bytes")
    ]
    + [
        ("cleanup_staging", field)
        for field in (
            "materialization_project_lease_path",
            "operator",
            "purpose",
        )
    ],
)
def test_cleanup_requires_explicit_pins_and_current_scope_before_io(
    schema_case, monkeypatch, operation, field
):
    case = schema_case
    payload = _schema_payload(case, operation)
    payload.pop(field)
    monkeypatch.setattr(
        case.materializer,
        "build_vasp_submission_output_source",
        lambda *a, **kw: pytest.fail("missing cleanup field opened source"),
    )
    assert cases._call(case, payload)["status"] == "BLOCK"
