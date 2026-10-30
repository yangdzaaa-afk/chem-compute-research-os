"""Explicit cleanup removes only the original staged alias and recovers original evidence."""

import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from .test_artifact_local_materialization import _case
from .test_artifact_materialization_reconciliation import _files, _lost_reply, _reconcile
from .test_local_artifact_store import _ticket


def _retained(case, tmp_path, monkeypatch):
    from chem_compute_core import file_output

    def failed_cleanup(*args, **kwargs):
        raise OSError("synthetic interruption before staging unlink")

    with monkeypatch.context() as interrupted:
        interrupted.setattr(file_output.os, "unlink", failed_cleanup)
        return _lost_reply(case, tmp_path, monkeypatch)


def _plan(preparation, case, **kwargs):
    from chem_compute_ops.materialization_staging_cleanup import (
        plan_materialization_staging_cleanup,
    )

    return plan_materialization_staging_cleanup(
        preparation,
        runner=case[2],
        artifact_store=case[3],
        collection_request=case[0].collection_request,
        max_bytes=kwargs.get("max_bytes", case[0].max_bytes),
    )


def _request(plan):
    from chem_compute_ops.materialization_staging_cleanup import (
        STAGING_CLEANUP_ACTION,
        STAGING_CLEANUP_PROFILE,
        ArtifactMaterializationStagingCleanupRequest,
        materialization_staging_cleanup_command,
    )

    ticket = _ticket(STAGING_CLEANUP_PROFILE, storage_bytes=4096)
    ticket.allowed_actions = [STAGING_CLEANUP_ACTION]
    ticket.allowed_commands = [materialization_staging_cleanup_command(plan)]
    return ArtifactMaterializationStagingCleanupRequest(
        plan=plan, authorization_ticket=ticket, operator="fixture", purpose="retain original result"
    )


def _cleanup(request, case, **kwargs):
    from chem_compute_ops.materialization_staging_cleanup import (
        cleanup_materialization_staging_alias,
    )

    return cleanup_materialization_staging_alias(
        request,
        runner=case[2],
        artifact_store=case[3],
        collection_request=case[0].collection_request,
        **kwargs,
    )


@pytest.mark.parametrize("content", [b"original", b"", b"\0\xffbinary"])
def test_explicit_current_cleanup_reconciles_only_the_original_staging_alias(
    tmp_path, monkeypatch, content
):
    from chem_compute_ops.materialization_staging_cleanup import (
        read_materialization_staging_cleanup,
    )

    case = _case(tmp_path, content)
    preparation = _retained(case, tmp_path, monkeypatch)
    directory = Path(case[0].destination_directory)
    final = directory / case[0].checkpoint.request.filename
    staging = directory / preparation.staging_filename
    unrelated = directory / ".chem-publish-unrelated.tmp"
    unrelated.write_bytes(b"keep")
    before, calls = _files(tmp_path), len(case[1].calls)
    plan = _plan(preparation, case)
    assert plan.file_identity[6] == 2 and _files(tmp_path) == before
    with pytest.raises(ValueError, match="without aliases"):
        _reconcile(preparation, case)
    receipt = _cleanup(_request(plan), case)
    assert not staging.exists() and final.read_bytes() == content
    assert receipt.reconciliation.preparation == preparation
    assert receipt.reconciliation.receipt.file_identity[:5] == preparation.staged_file_identity[:5]
    assert receipt.reconciliation.receipt.file_identity[6] == 1
    assert unrelated.read_bytes() == b"keep" and len(case[1].calls) == calls
    before = _files(tmp_path)
    assert (
        read_materialization_staging_cleanup(
            receipt,
            runner=case[2],
            artifact_store=case[3],
            collection_request=case[0].collection_request,
        )
        == receipt
    )
    assert _reconcile(preparation, case) == receipt.reconciliation
    assert _files(tmp_path) == before


@pytest.mark.parametrize(
    "fault",
    [
        "missing",
        "expired",
        "materialize",
        "record",
        "archive",
        "command",
        "profile",
        "target",
        "budget",
        "infinite",
        "nan",
        "boolean",
        "operator",
        "purpose",
    ],
)
def test_current_cleanup_authority_is_independent_and_required(tmp_path, monkeypatch, fault):
    from chem_compute_ops.materialization_staging_cleanup import (
        ArtifactMaterializationStagingCleanupError,
    )

    case = _case(tmp_path)
    prep = _retained(case, tmp_path, monkeypatch)
    request = _request(_plan(prep, case))
    ticket = request.authorization_ticket
    if fault == "missing":
        request = request.model_copy(update={"authorization_ticket": None})
    elif fault == "expired":
        ticket.expires_at = datetime.now(UTC) - timedelta(days=1)
    elif fault in {"materialize", "record", "archive"}:
        ticket.allowed_actions = [
            {
                "materialize": "artifact.materialize",
                "record": "artifact.materialization.record",
                "archive": "object_store.write",
            }[fault]
        ]
    elif fault == "command":
        ticket.allowed_commands = ["*"]
    elif fault == "profile":
        ticket.runner_profile_refs = ["ops.artifact_materialization.v1"]
    elif fault == "target":
        ticket.target_environment = "cluster:fixture"
    elif fault in {"budget", "infinite", "nan", "boolean"}:
        ticket.resource_limits["storage_bytes"] = {
            "budget": 0,
            "infinite": float("inf"),
            "nan": float("nan"),
            "boolean": True,
        }[fault]
    else:
        request = request.model_copy(update={fault: " "})
    snapshot, calls = _files(tmp_path), len(case[1].calls)
    with pytest.raises((ArtifactMaterializationStagingCleanupError, ValueError)) as stopped:
        _cleanup(request, case)
    if isinstance(stopped.value, ArtifactMaterializationStagingCleanupError):
        assert not stopped.value.unlink_attempted and not stopped.value.unlink_may_have_occurred
    assert _files(tmp_path) == snapshot and len(case[1].calls) == calls


@pytest.mark.parametrize(
    "fault",
    [
        "same_bytes_new_inode",
        "extra",
        "missing_stage",
        "missing_final",
        "stage_link",
        "directory",
        "content",
        "ctime",
        "collection",
        "prepared",
    ],
)
def test_original_plan_or_source_drift_never_removes_a_name(tmp_path, monkeypatch, fault):
    from chem_compute_ops.materialization_staging_cleanup import (
        ArtifactMaterializationStagingCleanupError,
    )

    case = _case(tmp_path)
    prep = _retained(case, tmp_path, monkeypatch)
    plan = _plan(prep, case)
    request = _request(plan)
    directory = Path(case[0].destination_directory)
    final, stage = (
        directory / case[0].checkpoint.request.filename,
        directory / prep.staging_filename,
    )
    if fault == "same_bytes_new_inode":
        final.rename(tmp_path / "original-final")
        stage.rename(tmp_path / "original-stage")
        final.write_bytes(b"original")
        os.utime(final, ns=(final.stat().st_atime_ns, prep.staged_file_identity[4]))
        os.link(final, stage)
    elif fault == "extra":
        os.link(final, tmp_path / "third-link")
    elif fault == "missing_stage":
        stage.unlink()
    elif fault == "missing_final":
        final.unlink()
    elif fault == "stage_link":
        stage.unlink()
        stage.symlink_to(final)
    elif fault == "directory":
        directory.rename(tmp_path / "original-directory")
        directory.mkdir()
        final.write_bytes(b"original")
        os.link(final, stage)
    elif fault == "content":
        before = final.stat()
        final.write_bytes(b"modified")
        os.utime(final, ns=(before.st_atime_ns, before.st_mtime_ns))
    elif fault == "ctime":
        os.chmod(final, final.stat().st_mode & 0o777)
    elif fault == "collection":
        case = (
            case[0].model_copy(
                update={
                    "collection_request": case[0].collection_request.model_copy(
                        update={"request_id": "wrong-collection"}
                    )
                }
            ),
            *case[1:],
        )
    else:
        raw = prep.model_dump(mode="json")
        raw["archive_checkpoint_sha256"] = "0" * 64
        from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
        from chem_compute_ops.artifact_local_materialization import (
            ArtifactMaterializationPreparation,
        )

        raw["preparation_id"] = "artifact.materialization.preparation." + sha(
            {k: v for k, v in raw.items() if k != "preparation_id"}
        )
        altered = ArtifactMaterializationPreparation.model_validate(raw)
        with pytest.raises(ValueError):
            _plan(altered, case)
        return
    snapshot = _files(tmp_path)
    with pytest.raises(ArtifactMaterializationStagingCleanupError) as stopped:
        _cleanup(request, case)
    assert not stopped.value.unlink_attempted
    assert _files(tmp_path) == snapshot


@pytest.mark.parametrize("budget", [True, 1.0, -1, 0, 4097])
def test_plan_budget_rejected_before_archive_access(tmp_path, monkeypatch, budget):
    from chem_compute_ops import materialization_staging_cleanup as module

    case = _case(tmp_path)
    prep = _retained(case, tmp_path, monkeypatch)
    monkeypatch.setattr(
        module, "_prepared_archive", lambda *a: pytest.fail("invalid budget read archive")
    )
    with pytest.raises(ValueError):
        _plan(prep, case, max_bytes=budget)


@pytest.mark.parametrize("phase", [1, 2, 3])
@pytest.mark.parametrize("fault", ["return", "expiry", "raises"])
def test_current_guard_is_checked_before_and_after_unlink(tmp_path, monkeypatch, phase, fault):
    from chem_compute_ops import materialization_staging_cleanup as module

    case = _case(tmp_path)
    prep = _retained(case, tmp_path, monkeypatch)
    request = _request(_plan(prep, case))
    count = 0

    def guard():
        nonlocal count
        count += 1
        if count == phase:
            if fault == "return":
                return False
            if fault == "expiry":
                monkeypatch.setattr(module, "_admission", lambda request, **kw: admission_fail)
            else:
                raise ValueError("PRIVATE_GUARD_FAILURE")

    admission_fail = module._admission(request.model_copy(update={"authorization_ticket": None}))
    with pytest.raises(module.ArtifactMaterializationStagingCleanupError) as stopped:
        _cleanup(request, case, revalidate=guard)
    error = stopped.value
    assert "PRIVATE" not in str(error)
    assert error.unlink_attempted == (phase == 3)
    assert error.unlink_returned == (phase == 3)
    assert (error.reconciliation is not None) == (phase == 3)
    assert (Path(case[0].destination_directory) / prep.staging_filename).exists() == (phase != 3)
    assert (
        Path(case[0].destination_directory) / case[0].checkpoint.request.filename
    ).read_bytes() == b"original"


@pytest.mark.parametrize("fault", ["before", "reply", "after"])
def test_unlink_interruption_requires_explicit_read_and_never_blind_retry(
    tmp_path, monkeypatch, fault
):
    from chem_compute_core import file_output
    from chem_compute_ops import materialization_staging_cleanup as module

    case = _case(tmp_path)
    prep = _retained(case, tmp_path, monkeypatch)
    request = _request(_plan(prep, case))
    unlink = file_output.os.unlink

    def interrupted(name, **kw):
        if fault == "before":
            raise OSError("PRIVATE_UNLINK_FAILURE")
        unlink(name, **kw)
        if fault == "reply":
            raise OSError("PRIVATE_UNLINK_REPLY_LOST")

    with monkeypatch.context() as failure:
        failure.setattr(file_output.os, "unlink", interrupted)
        if fault == "after":
            failure.setattr(
                module,
                "reconcile_materialized_artifact",
                lambda *a, **kw: (_ for _ in ()).throw(ValueError("PRIVATE_POSTCHECK")),
            )
        with pytest.raises(module.ArtifactMaterializationStagingCleanupError) as stopped:
            _cleanup(request, case)
    error = stopped.value
    assert error.unlink_attempted and error.unlink_returned == (fault == "after")
    assert error.unlink_may_have_occurred == (True if fault == "after" else None)
    assert "PRIVATE" not in str(error)
    if fault != "before":
        recovered = _reconcile(prep, case)
        assert recovered.receipt.file_identity[6] == 1
        snapshot = _files(tmp_path)
        with pytest.raises(module.ArtifactMaterializationStagingCleanupError) as repeated:
            _cleanup(request, case)
        assert not repeated.value.unlink_attempted
        assert _files(tmp_path) == snapshot


def test_receipt_historical_read_is_explicit_after_current_authority_expiry(tmp_path, monkeypatch):
    from chem_compute_ops import materialization_staging_cleanup as module

    case = _case(tmp_path)
    prep = _retained(case, tmp_path, monkeypatch)
    request = _request(_plan(prep, case))
    receipt = _cleanup(request, case)
    # This mutates the original caller model, not the retained receipt snapshot.
    request.authorization_ticket.expires_at = datetime.now(UTC) - timedelta(days=1)
    import chem_compute_core.authorization as authorization

    current = datetime.now(UTC) + timedelta(days=2)

    class Future:
        @classmethod
        def now(cls, *args):
            return current

    monkeypatch.setattr(authorization, "datetime", Future)
    monkeypatch.setattr(os, "unlink", lambda *a, **kw: pytest.fail("historical read unlinked"))
    snapshot = _files(tmp_path)
    assert (
        module.read_materialization_staging_cleanup(
            receipt,
            runner=case[2],
            artifact_store=case[3],
            collection_request=case[0].collection_request,
        )
        == receipt
    )
    assert _files(tmp_path) == snapshot


@pytest.mark.parametrize(
    "fault", ["plan_id", "identity_float", "receipt_id", "reappeared", "ctime"]
)
def test_persisted_cleanup_identity_or_postcleanup_drift_is_rejected(tmp_path, monkeypatch, fault):
    from chem_compute_ops import materialization_staging_cleanup as module

    case = _case(tmp_path)
    prep = _retained(case, tmp_path, monkeypatch)
    plan = _plan(prep, case)
    if fault in {"plan_id", "identity_float"}:
        raw = plan.model_dump(mode="json")
        if fault == "plan_id":
            raw["plan_id"] = "wrong"
        else:
            raw["file_identity"][0] = float(raw["file_identity"][0])
        with pytest.raises(ValueError):
            module.ArtifactMaterializationStagingCleanupPlan.model_validate(raw)
        return
    receipt = _cleanup(_request(plan), case)
    if fault == "receipt_id":
        raw = receipt.model_dump(mode="json")
        raw["receipt_id"] = "wrong"
        with pytest.raises(ValueError):
            module.ArtifactMaterializationStagingCleanupReceipt.model_validate(raw)
        return
    final = receipt.reconciliation.receipt.path
    if fault == "reappeared":
        (final.parent / prep.staging_filename).write_bytes(b"foreign")
    else:
        os.chmod(final, final.stat().st_mode & 0o777)
    snapshot = _files(tmp_path)
    with pytest.raises(ValueError):
        module.read_materialization_staging_cleanup(
            receipt,
            runner=case[2],
            artifact_store=case[3],
            collection_request=case[0].collection_request,
        )
    assert _files(tmp_path) == snapshot
