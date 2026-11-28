from __future__ import annotations

import errno
import hashlib
import json
import multiprocessing
from datetime import UTC, datetime
from pathlib import Path

import pytest
from chem_compute_core.durable_state import DurableStateKey, DurableStateWriteRequest
from chem_compute_ops.project_file_store import ProjectFileError, ProjectFileStore
from chem_compute_ops.project_identity import bind_project_directory, directory_identity
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore

from chem_compute_ops import project_identity


def _digest(value: str | bytes) -> str:
    return hashlib.sha256(value.encode() if isinstance(value, str) else value).hexdigest()


def _store(project: Path, evidence: Path, **kwargs) -> ProjectFileStore:
    project.mkdir(exist_ok=True)
    database = SqliteDurableStateStore(database_path=evidence / "daily-tasks" / "authority.sqlite3")
    return ProjectFileStore(project, evidence, durable_store=database, **kwargs)


@pytest.fixture
def files(tmp_path):
    return _store(tmp_path / "project", tmp_path / "evidence")


def test_save_real_bytes_conflicts_with_original_document_hash_and_restores_history(files):
    original = files.save("notes.txt", {"content": "original", "format": "text"})
    loaded = files.get("notes.txt")
    current = files.save("notes.txt", {"content": "agent change", "base_sha256": loaded["hash"]})
    with pytest.raises(ProjectFileError) as error:
        files.save("notes.txt", {"content": "browser buffer", "base_sha256": loaded["hash"]})
    assert error.value.status_code == 409
    assert error.value.details["current_sha256"] == _digest("agent change")
    assert error.value.details["proposed_sha256"] == _digest("browser buffer")
    assert (files.root / "notes.txt").read_text() == "agent change"
    restored = files.restore_revision(
        "notes.txt", original["revision_id"], base_sha256=current["hash"]
    )
    assert restored["hash"] == _digest("original")
    assert len(files.list_revisions("notes.txt")) == 3


def test_noop_preserves_original_bytes_and_inode(files):
    path = files.root / "input.txt"
    path.write_bytes(b"line\r\n  unusual spacing\r\n")
    before = path.stat()
    loaded = files.get("input.txt")
    result = files.save("input.txt", {"content": loaded["content"], "base_sha256": loaded["hash"]})
    assert result["unchanged"]
    assert path.stat().st_ino == before.st_ino
    assert path.read_bytes() == b"line\r\n  unusual spacing\r\n"


def test_contents_new_copy_rename_checkpoint_delete_and_binary_download(files):
    folder = files.new_untitled(type="directory")
    first = files.new_untitled(folder["path"], ext=".dat")
    second = files.new_untitled(folder["path"], ext=".dat")
    assert first["path"] != second["path"]
    saved = files.save(
        first["path"], {"content": "YmluYXJ5AA==", "format": "base64", "base_sha256": first["hash"]}
    )
    checkpoint = files.create_checkpoint(first["path"])
    changed = files.save(first["path"], {"content": "new", "base_sha256": saved["hash"]})
    restored = files.restore_checkpoint(
        first["path"], checkpoint["id"], base_sha256=changed["hash"]
    )
    assert files.download(first["path"])[0] == b"binary\0"
    copied = files.copy(first["path"])
    renamed = files.rename(copied["path"], "renamed.dat", base_sha256=copied["hash"])
    assert renamed["hash"] == restored["hash"]
    files.delete_checkpoint(first["path"], checkpoint["id"])
    assert files.list_checkpoints(first["path"]) == []
    deleted = files.delete("renamed.dat", base_sha256=renamed["hash"])
    assert deleted["deleted"] and not (files.root / "renamed.dat").exists()
    assert files.list_revisions("renamed.dat")[-1]["action"] == "delete"


def test_external_editor_change_is_visible_and_never_uses_latest_get_as_base(files):
    path = files.root / "INCAR"
    path.write_text("ENCUT = 400\n")
    loaded = files.get("INCAR")
    path.write_text("ENCUT = 500\n")
    assert files.fingerprint("INCAR")["hash"] == _digest("ENCUT = 500\n")
    with pytest.raises(ProjectFileError, match="file_revision_conflict"):
        files.save("INCAR", {"content": "ENCUT = 600\n", "base_sha256": loaded["hash"]})
    assert path.read_text() == "ENCUT = 500\n"


def test_directory_browsing_only_stats_direct_children(files, monkeypatch):
    (files.root / "notes.txt").write_text("root file")
    nested = files.root / "inputs"
    nested.mkdir()
    (nested / "POSCAR").write_text("structure")
    (nested / "deep").mkdir()
    (nested / "deep" / "OUTCAR").write_text("calculation output")

    def forbidden(*args, **kwargs):
        pytest.fail("ordinary directory browsing must not read or hash file bytes")

    monkeypatch.setattr(files, "_read", forbidden)
    monkeypatch.setattr(files, "_directory_manifest", forbidden)
    for path, expected in (("", {"inputs", "notes.txt"}), ("inputs", {"POSCAR", "deep"})):
        listing = files.get(path)
        assert {item["name"] for item in listing["content"]} == expected
        assert listing["hash"] is None
        assert all(item["hash"] is None for item in listing["content"])
        assert all(item["content"] is None for item in listing["content"])


def test_explicit_metadata_still_returns_exact_file_and_directory_hashes(files):
    (files.root / "inputs").mkdir()
    path = files.root / "inputs" / "POSCAR"
    path.write_text("first structure")
    assert files.get("inputs/POSCAR", content=False)["hash"] == _digest("first structure")
    original = files.get("inputs", content=False)["hash"]
    assert original
    path.write_text("external change")
    assert files.get("inputs", content=False)["hash"] != original
    with pytest.raises(ProjectFileError, match="file_revision_conflict"):
        files.rename("inputs", "renamed", base_sha256=original)


def test_directory_listing_uses_one_protection_snapshot_but_save_checks_current_state(tmp_path):
    protected = set()
    snapshots = []

    def snapshot():
        snapshots.append(frozenset(protected))
        return snapshots[-1].__contains__

    files = _store(
        tmp_path / "project",
        tmp_path / "evidence",
        is_protected=protected.__contains__,
        protection_snapshot=snapshot,
    )
    (files.root / "inputs").mkdir()
    path = files.root / "inputs" / "POSCAR"
    path.write_text("structure")
    listing = files.get("inputs")
    assert len(snapshots) == 1
    assert listing["content"][0]["writable"]
    protected.add("inputs/POSCAR")
    with pytest.raises(ProjectFileError, match="immutable_run_input"):
        files.save("inputs/POSCAR", {"content": "changed", "base_sha256": _digest("structure")})
    assert len(snapshots) == 1
    assert not files.get("inputs")["content"][0]["writable"]
    assert len(snapshots) == 2
    assert path.read_text() == "structure"


def test_file_saved_db_failure_is_partial_success_and_restart_repairs(files):
    underlying = files.durable_store

    class Unavailable:
        def read(self, key):
            return underlying.read(key)

        def compare_and_set(self, request):
            raise OSError("database unavailable")

    files.durable_store = Unavailable()
    result = files.save("unbound.txt", {"content": "saved with no task"})
    assert result["saved"] and result["recording_status"] == "pending"
    assert (files.root / "unbound.txt").read_text() == "saved with no task"
    files.durable_store = underlying
    replay = files.reconcile()
    assert replay[0]["recording_status"] == "recorded"
    assert files.list_revisions("unbound.txt")[0]["id"] == result["revision_id"]
    assert files.reconcile() == []


def test_prepared_run_keeps_project_and_ancestor_creation_writable_but_blocks_tree_mutation(
    tmp_path, monkeypatch
):
    from chem_compute_campaign.project_workbench import build_project_engines
    from chem_compute_ops.project_application import ProjectApplication
    from chem_compute_ops.project_execution import ProjectExecutionRuntime

    root = tmp_path / "project"
    root.mkdir()
    evidence = tmp_path / "evidence"
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence))
    monkeypatch.delenv("CHEM_COMPUTE_TASK_AUTHORITY_DSN", raising=False)
    monkeypatch.delenv("CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT", raising=False)
    (root / "inputs").mkdir()
    (root / "inputs/water.gjf").write_text(
        "%nprocshared=1\n%mem=1GB\n#p hf/sto-3g sp\n\nwater\n\n0 1\n"
        "O 0.0 0.0 0.0\nH 0.0 0.0 0.95\nH 0.9 0.0 -0.3\n\n"
    )
    application = ProjectApplication(
        root,
        configuration={
            "backend": "remote",
            "target": "fixture",
            "remote_root": "/fixture/project",
            "resources": {
                "nodes": 1,
                "ntasks": 1,
                "mem": "1GB",
                "partition": "test",
                "walltime": "00:01:00",
            },
        },
        engines=build_project_engines(ProjectExecutionRuntime()),
    )
    prepared = application.call(
        "prepare",
        {
            "task_id": "water",
            "engine": "gaussian",
            "input_file": "inputs/water.gjf",
            "display_name": "water",
            "remote_name": "water_sp",
            "execute": True,
        },
    )
    assert prepared["status"] == "prepared", prepared.get("blockers")
    record = application.task("water")
    bundle = Path(record["preparation_plan"]["local_bundle_dir"])
    relative_bundle = bundle.relative_to(root).as_posix()
    files = ProjectFileStore(
        root,
        Path(application.authority_context["evidence_root"]),
        durable_store=application.durable_store,
        is_protected=application.is_protected,
    )
    assert application.is_protected("")
    assert application.is_protected("03_计算")
    assert files.get("")["writable"] is True
    assert files.get("03_计算")["writable"] is True
    assert files.get(relative_bundle)["writable"] is False
    assert files.get(relative_bundle + "/water.gjf")["writable"] is False
    created = files.new_untitled(ext=".txt")
    assert created["saved"] and (root / created["path"]).is_file()
    uploaded = files.save(
        "upload.txt", {"type": "file", "format": "base64", "content": "dXBsb2FkZWQ="}
    )
    assert uploaded["saved"] and (root / "upload.txt").read_text() == "uploaded"
    files.new_untitled("03_计算", type="directory")
    for operation in (
        lambda: files.rename("03_计算", "moved"),
        lambda: files.delete("03_计算"),
        lambda: files.new_untitled(relative_bundle),
        lambda: files.save(relative_bundle + "/new.txt", {"content": "blocked"}),
    ):
        with pytest.raises(ProjectFileError, match="immutable_run_input"):
            operation()


def test_all_write_routes_respect_immutable_input_bindings(tmp_path):
    protected = set()
    files = _store(tmp_path / "project", tmp_path / "evidence", is_protected=protected.__contains__)
    original = files.save("source", {"content": "original"})
    checkpoint = files.create_checkpoint("source")
    files.save("history", {"type": "directory"})
    frozen = files.save("history/POSCAR", {"content": "run input"})
    protected.update({"source", "history/POSCAR"})
    attempts = [
        lambda: files.save("source", {"content": "overwrite", "base_sha256": original["hash"]}),
        lambda: files.rename("source", "renamed", base_sha256=original["hash"]),
        lambda: files.delete("source", base_sha256=original["hash"]),
        lambda: files.restore_checkpoint("source", checkpoint["id"], base_sha256=original["hash"]),
        lambda: files.rename("history", "past"),
        lambda: files.save(
            "history/POSCAR", {"content": "overwrite", "base_sha256": frozen["hash"]}
        ),
    ]
    for attempt in attempts:
        with pytest.raises(ProjectFileError, match="immutable_run_input"):
            attempt()
    assert (files.root / "source").read_text() == "original"
    assert (files.root / "history/POSCAR").read_text() == "run input"
    assert files.copy("source")["saved"]


@pytest.mark.parametrize(
    "relative", ["../outside", "/etc/passwd", "a/../../outside", "a\\outside", ".git/config"]
)
def test_project_paths_cannot_escape(files, relative):
    with pytest.raises(ProjectFileError):
        files.get(relative)
    with pytest.raises(ProjectFileError):
        files.save(relative, {"content": "no"})


def test_symlinks_large_files_sensitive_bodies_and_directories(files, tmp_path):
    external = tmp_path / "outside"
    external.mkdir()
    (external / "private").write_text("private")
    (files.root / "escape").symlink_to(external, target_is_directory=True)
    (files.root / "POTCAR").write_text("licensed potential body")
    assert files.get("POTCAR")["content"] is None
    assert files.get("POTCAR")["redacted"]
    assert "licensed" not in str(files.get())
    for operation in (
        lambda: files.get("escape/private"),
        lambda: files.save("escape/new", {"content": "no"}),
        lambda: files.download("POTCAR"),
    ):
        with pytest.raises(ProjectFileError):
            operation()
    assert "escape" not in files.snapshot()
    assert not (external / "new").exists()
    files.max_file_bytes = 8
    (files.root / "large").write_bytes(b"x" * 9)
    assert files.get("large", content=False)["hash"] is None
    with pytest.raises(ProjectFileError) as error:
        files.get("large")
    assert error.value.status_code == 413
    assert files.snapshot()["large"]["size"] == 9


def _race_save(root, evidence, base, barrier, output, value):
    files = _store(Path(root), Path(evidence))
    barrier.wait()
    try:
        result = files.save("shared", {"content": value, "base_sha256": base})
        output.put(("saved", result["hash"]))
    except ProjectFileError as exc:
        output.put(("conflict", exc.code))


def test_cooperating_processes_share_one_cas_lock(files):
    original = files.save("shared", {"content": "initial"})
    context = multiprocessing.get_context("spawn")
    barrier = context.Barrier(2)
    output = context.Queue()
    processes = [
        context.Process(
            target=_race_save,
            args=(
                str(files.root),
                str(files.evidence_root),
                original["hash"],
                barrier,
                output,
                value,
            ),
        )
        for value in ("first", "second")
    ]
    for process in processes:
        process.start()
    try:
        results = [output.get(timeout=20) for _ in processes]
    finally:
        for process in processes:
            process.join(timeout=20)
            assert process.exitcode == 0
    assert sorted(result[0] for result in results) == ["conflict", "saved"]
    assert (files.root / "shared").read_text() in {"first", "second"}
    assert len(files.list_revisions("shared")) == 2


def test_directory_rename_preserves_nested_history_checkpoints_and_old_facts(files):
    files.save("inputs", {"type": "directory"})
    files.save("inputs/sub", {"type": "directory"})
    original = files.save("inputs/sub/POSCAR", {"content": "original"})
    checkpoint = files.create_checkpoint("inputs/sub/POSCAR")
    latest = files.save(
        "inputs/sub/POSCAR", {"content": "current", "base_sha256": original["hash"]}
    )
    before = files.list_revisions("inputs/sub/POSCAR")
    loaded = files.get("inputs", content=False)
    assert loaded["hash"]
    renamed = files.rename("inputs", "renamed", base_sha256=loaded["hash"])
    assert renamed["recording_status"] == "recorded"
    assert not (files.root / "inputs").exists()
    assert (files.root / "renamed/sub/POSCAR").read_text() == "current"
    assert files.list_revisions("inputs/sub/POSCAR")[: len(before)] == before
    assert files.list_revisions("renamed/sub/POSCAR")[: len(before)] == before
    restored = files.restore_checkpoint(
        "renamed/sub/POSCAR", checkpoint["id"], base_sha256=latest["hash"]
    )
    assert restored["hash"] == original["hash"]


def test_directory_rename_cas_and_symlink_protection(files, tmp_path):
    files.save("inputs", {"type": "directory"})
    first = files.save("inputs/file", {"content": "one"})
    loaded = files.get("inputs", content=False)
    files.save("inputs/file", {"content": "two", "base_sha256": first["hash"]})
    with pytest.raises(ProjectFileError, match="file_revision_conflict"):
        files.rename("inputs", "renamed", base_sha256=loaded["hash"])
    assert (files.root / "inputs/file").read_text() == "two"
    (files.root / "inputs/link").symlink_to(tmp_path / "external")
    with pytest.raises(ProjectFileError, match="unsupported_link"):
        files.rename("inputs", "renamed", base_sha256=files.get("inputs", content=False)["hash"])
    assert not (files.root / "renamed").exists()


def test_directory_rename_db_failure_reports_moved_bytes_and_reconciles(files):
    files.save("inputs", {"type": "directory"})
    original = files.save("inputs/source", {"content": "original"})
    checkpoint = files.create_checkpoint("inputs/source")
    loaded = files.get("inputs", content=False)
    underlying = files.durable_store

    class FailAfterFirstEffect:
        writes = 0

        def read(self, key):
            return underlying.read(key)

        def compare_and_set(self, request):
            self.writes += 1
            if self.writes > 1:
                raise OSError("interrupted metadata recording")
            return underlying.compare_and_set(request)

    files.durable_store = FailAfterFirstEffect()
    result = files.rename("inputs", "renamed", base_sha256=loaded["hash"])
    assert result["saved"] and result["recording_status"] == "pending"
    assert not (files.root / "inputs").exists()
    assert (files.root / "renamed/source").read_text() == "original"
    files.durable_store = underlying
    assert files.reconcile()[0]["recording_status"] == "recorded"
    assert files.list_checkpoints("renamed/source")[0]["id"] == checkpoint["id"]
    assert files.read_revision("renamed/source", original["revision_id"]) == b"original"
    assert files.reconcile() == []


def test_raw_editor_during_directory_rename_is_detected_before_atomic_move(files, monkeypatch):
    files.save("inputs", {"type": "directory"})
    files.save("inputs/source", {"content": "initial"})
    loaded = files.get("inputs", content=False)
    journal = files._journal

    def change_after_intent(operation):
        journal(operation)
        if operation.get("node_type") == "directory" and operation["phase"] == "prepared":
            (files.root / "inputs/source").write_text("external edit")

    monkeypatch.setattr(files, "_journal", change_after_intent)
    with pytest.raises(ProjectFileError, match="external_directory_modified_before_rename"):
        files.rename("inputs", "renamed", base_sha256=loaded["hash"])
    assert (files.root / "inputs/source").read_text() == "external edit"
    assert not (files.root / "renamed").exists()
    assert files.reconcile() == []


def test_new_file_save_works_without_hardlinks_on_exfat(files, monkeypatch):
    import chem_compute_ops.project_file_store as module

    def unsupported(*args, **kwargs):
        raise OSError(errno.ENOTSUP, "hard links unsupported")

    monkeypatch.setattr(module.os, "link", unsupported)
    result = files.save("new.txt", {"content": "new file"})
    assert result["saved"] and (files.root / "new.txt").read_text() == "new file"


def test_replaced_project_root_does_not_inherit_an_old_project_file_history(files):
    files.save("same", {"content": "previous project"})
    files.root.rename(files.root.with_name("old-project"))
    files.root.mkdir()
    replacement = ProjectFileStore(
        files.root, files.evidence_root, durable_store=files.durable_store
    )
    with pytest.raises(ProjectFileError, match="identity_mismatch"):
        replacement.list_revisions("same")


def test_legacy_file_history_reopens_and_preserves_checkpoints_and_cas(files):
    bind_project_directory(files.root, files.durable_store)
    saved = files.save("notes.txt", {"content": "original"})
    checkpoint = files.create_checkpoint("notes.txt")
    changed = files.save("notes.txt", {"content": "changed", "base_sha256": saved["hash"]})
    key = files._key("notes.txt")
    record = files.durable_store.read(key)
    legacy = {
        key: value
        for key, value in record.payload.items()
        if key not in {"root_identity", "root_directory_identity"}
    }
    receipt = files.durable_store.compare_and_set(
        DurableStateWriteRequest(
            key=record.key,
            schema_ref=record.schema_ref,
            expected_revision=record.revision,
            payload=legacy,
            recorded_at=datetime.now(UTC),
        )
    )
    reopened = _store(files.root, files.evidence_root)
    assert reopened.list_checkpoints("notes.txt") == [checkpoint]
    assert reopened.list_revisions("notes.txt") == legacy["revisions"]
    assert reopened.durable_store.read(key).revision == receipt.current_revision
    with pytest.raises(ProjectFileError, match="file_revision_conflict"):
        reopened.save("notes.txt", {"content": "stale", "base_sha256": saved["hash"]})
    restored = reopened.restore_checkpoint(
        "notes.txt", checkpoint["id"], base_sha256=changed["hash"]
    )
    assert restored["recording_status"] == "recorded"
    assert reopened.get("notes.txt")["content"] == "original"
    current = reopened.durable_store.read(key)
    assert current.payload["root_identity"] == list(reopened._root_identity)
    assert current.payload["revisions"][:-1] == legacy["revisions"]
    assert reopened.list_checkpoints("notes.txt") == [checkpoint]


@pytest.mark.parametrize("platform", ["darwin", "linux"])
@pytest.mark.parametrize("identity_format", ["legacy_pair", "early_without_identity"])
def test_file_history_and_checkpoints_survive_macos_remount_without_rebinding(
    files, monkeypatch, platform, identity_format
):
    actual = directory_identity(files.root)
    if "birthtime_ns" not in actual:
        pytest.skip("legacy remount recovery requires filesystem creation-time evidence")
    monkeypatch.setattr(project_identity.sys, "platform", platform)
    bind_project_directory(files.root, files.durable_store)
    saved = files.save("notes.txt", {"content": "original"})
    checkpoint = files.create_checkpoint("notes.txt")
    changed = files.save("notes.txt", {"content": "changed", "base_sha256": saved["hash"]})
    binding_key = DurableStateKey(
        scope="project_directory_identity", entity_id=files.project_identity
    )
    binding = files.durable_store.read(binding_key)
    old_identity = {
        key: value for key, value in actual.items() if key != "birthtime_ns"
    }
    old_identity["device"] -= 1
    files.durable_store.compare_and_set(
        DurableStateWriteRequest(
            key=binding_key,
            schema_ref=binding.schema_ref,
            expected_revision=binding.revision,
            payload=old_identity,
            recorded_at=datetime.now(UTC),
        )
    )
    binding_before = files.durable_store.read(binding_key)
    record = files.durable_store.read(files._key("notes.txt"))
    legacy = dict(record.payload)
    legacy.pop("root_directory_identity", None)
    if identity_format == "legacy_pair":
        legacy["root_identity"] = [old_identity["device"], old_identity["inode"]]
    else:
        legacy.pop("root_identity")
    files.durable_store.compare_and_set(
        DurableStateWriteRequest(
            key=record.key,
            schema_ref=record.schema_ref,
            expected_revision=record.revision,
            payload=legacy,
            recorded_at=datetime.now(UTC),
        )
    )
    history_before = files.durable_store.read(record.key)
    reopened = _store(files.root, files.evidence_root)
    if platform == "linux":
        with pytest.raises(ProjectFileError, match="file_revision_identity_mismatch"):
            reopened.list_revisions("notes.txt")
        return
    assert reopened.list_checkpoints("notes.txt") == [checkpoint]
    assert reopened.list_revisions("notes.txt") == legacy["revisions"]
    assert reopened.durable_store.read(record.key) == history_before
    assert reopened.durable_store.read(binding_key) == binding_before
    with pytest.raises(ProjectFileError, match="file_revision_conflict"):
        reopened.save("notes.txt", {"content": "stale draft", "base_sha256": saved["hash"]})
    assert (files.root / "notes.txt").read_text() == "changed"
    restored = reopened.restore_checkpoint(
        "notes.txt", checkpoint["id"], base_sha256=changed["hash"]
    )
    assert restored["recording_status"] == "recorded"
    assert (files.root / "notes.txt").read_text() == "original"
    current = reopened.durable_store.read(record.key)
    assert current.payload["revisions"][:-1] == legacy["revisions"]
    assert current.payload["root_identity"] == list(reopened._root_identity)
    assert current.payload["root_directory_identity"] == actual
    assert reopened.list_checkpoints("notes.txt") == [checkpoint]
    assert reopened.durable_store.read(binding_key) == binding_before


def test_legacy_pending_write_reconciles_with_the_same_directory_binding(files, monkeypatch):
    bind_project_directory(files.root, files.durable_store)

    def unavailable(_request):
        raise OSError("database unavailable")

    with monkeypatch.context() as patch:
        patch.setattr(files.durable_store, "compare_and_set", unavailable)
        saved = files.save("notes.txt", {"content": "saved before DB interruption"})
    assert saved["recording_status"] == "pending"
    intent_path = files.directory / "intents" / (saved["revision_id"] + ".json")
    operation = json.loads(intent_path.read_text())
    del operation["root_identity"]
    operation.pop("root_directory_identity", None)
    files._journal(operation)
    reopened = _store(files.root, files.evidence_root)
    assert reopened.reconcile()[0]["recording_status"] == "recorded"
    assert reopened.list_revisions("notes.txt")[0]["id"] == saved["revision_id"]
    assert json.loads(intent_path.read_text())["root_identity"] == list(reopened._root_identity)
    assert reopened.reconcile() == []


@pytest.mark.parametrize("binding", ["missing", "different", "replaced", "created_on_restart"])
def test_legacy_history_requires_the_existing_matching_directory_binding(files, binding, monkeypatch):
    files.save("same", {"content": "previous project"})
    key = files._key("same")
    record = files.durable_store.read(key)
    files.durable_store.compare_and_set(
        DurableStateWriteRequest(
            key=key,
            schema_ref=record.schema_ref,
            expected_revision=record.revision,
            payload={
                key: value
                for key, value in record.payload.items()
                if key not in {"root_identity", "root_directory_identity"}
            },
            recorded_at=datetime.now(UTC),
        )
    )
    if binding == "replaced":
        bind_project_directory(files.root, files.durable_store)
        files.root.rename(files.root.with_name("old-project"))
        files.root.mkdir()
    elif binding == "created_on_restart":
        from chem_compute_ops.project_application import ProjectApplication

        files.root.rename(files.root.with_name("old-project"))
        files.root.mkdir()
        monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(files.evidence_root))
        monkeypatch.delenv("CHEM_COMPUTE_TASK_AUTHORITY_DSN", raising=False)
        monkeypatch.setattr(
            "chem_compute_ops.project_application._task_authority_store",
            lambda _configuration: files.durable_store,
        )
        application = ProjectApplication(files.root)
        assert application.directory_identity["inode"] == files.root.stat().st_ino
    elif binding == "different":
        files.durable_store.compare_and_set(
            DurableStateWriteRequest(
                key=DurableStateKey(
                    scope="project_directory_identity", entity_id=files.project_identity
                ),
                schema_ref="chem_compute.project.directory_identity.v1",
                expected_revision=0,
                payload={"project_root": str(files.root), "device": -1, "inode": -1},
                recorded_at=datetime.now(UTC),
            )
        )
    reopened = _store(files.root, files.evidence_root)
    with pytest.raises(ProjectFileError, match="file_revision_identity_mismatch"):
        reopened.list_revisions("same")


def test_snapshot_hashes_only_changed_small_files_and_never_calls_models_or_authority(
    files, monkeypatch
):
    (files.root / "input").write_bytes(b"one")
    (files.root / "large").write_bytes(b"x" * 9)
    files.max_file_bytes = 8
    original_read = files._read
    calls = []

    def read(path):
        calls.append(path)
        return original_read(path)

    def forbidden(*args, **kwargs):
        raise AssertionError("snapshot must not use Contents models or task protection lookups")

    monkeypatch.setattr(files, "_read", read)
    monkeypatch.setattr(files, "_model", forbidden)
    monkeypatch.setattr(files, "is_protected", forbidden)
    first = files.snapshot()
    assert calls == ["input"] and first["large"]["hash"] is None
    calls.clear()
    assert files.snapshot() == first and calls == []
    (files.root / "input").write_bytes(b"two")
    changed = files.snapshot()
    assert calls == ["input"] and changed["input"]["hash"] == _digest(b"two")
    (files.root / "input").unlink()
    files.snapshot()
    assert "input" not in files._fingerprint_cache


def test_scientific_save_uses_real_file_cas_mapping_and_shared_history(files):
    from chem_compute_campaign.project_scientific import build_scientific_adapters
    from chem_compute_core.project_scientific import ProjectScientificRegistry

    files.registry = ProjectScientificRegistry(build_scientific_adapters())
    content = b"source\n1\n3 0 0\n0 3 0\n0 0 3\nSi\n1\nDirect\n0 0 0\n"
    (files.root / "POSCAR").write_bytes(content)
    dto = files.get_structure("POSCAR")
    assert (files.root / "POSCAR").read_bytes() == content
    geometry = {key: dto[key] for key in ("symbols", "positions", "cell", "pbc", "site_ids")}
    geometry["positions"] = [[0.5, 0.5, 0.5]]
    result = files.save_structure(
        "POSCAR", {"base_sha256": dto["source_sha256"], "geometry": geometry}
    )
    assert result["hash"] == result["structure"]["source_sha256"]
    assert (
        result["structure"]["metadata"]["site_id_mapping"][dto["site_ids"][0]]
        == result["structure"]["site_ids"][0]
    )
    assert files.read_revision("POSCAR", files.list_revisions("POSCAR")[0]["id"]) == content
    with pytest.raises(ProjectFileError, match="file_revision_conflict"):
        files.save_structure("POSCAR", {"base_sha256": dto["source_sha256"], "geometry": geometry})
    new_dto = result["structure"]
    new_geometry = {
        key: new_dto[key] for key in ("symbols", "positions", "cell", "pbc", "site_ids")
    }
    with pytest.raises(ProjectFileError, match="target_format_not_supported"):
        files.save_structure(
            "POSCAR",
            {"base_sha256": result["hash"], "geometry": new_geometry, "save_as": "wrong.xyz"},
        )
    assert not (files.root / "wrong.xyz").exists()
    files.is_protected = lambda path: path == "POSCAR"
    with pytest.raises(ProjectFileError, match="immutable_run_input"):
        files.save_structure("POSCAR", {"base_sha256": result["hash"], "geometry": new_geometry})
    candidate = files.save_structure(
        "POSCAR",
        {"base_sha256": result["hash"], "geometry": new_geometry, "save_as": "candidate.vasp"},
    )
    assert candidate["saved"]


def test_parameters_save_preserves_unknown_raw_fields_and_checks_protection(files):
    from chem_compute_campaign.project_scientific import build_scientific_adapters
    from chem_compute_core.project_scientific import ProjectScientificRegistry

    files.registry = ProjectScientificRegistry(build_scientific_adapters())
    (files.root / "INCAR").write_bytes(b"ENCUT=400\nUSER_FUTURE=custom\n")
    loaded = files.get_parameters("INCAR")
    result = files.save_parameters(
        "INCAR", {"base_sha256": loaded["source_sha256"], "updates": {"ENCUT": 520}}
    )
    assert b"USER_FUTURE=custom\n" in (files.root / "INCAR").read_bytes()
    assert result["parameters"]["source_sha256"] == result["hash"]
    files.is_protected = lambda path: path == "INCAR"
    with pytest.raises(ProjectFileError, match="immutable_run_input"):
        files.save_parameters("INCAR", {"base_sha256": result["hash"], "updates": {"ENCUT": 600}})


def test_parameter_reads_expose_writable_state_for_sealed_inputs(files):
    from chem_compute_campaign.project_scientific import build_scientific_adapters
    from chem_compute_core.project_scientific import ProjectScientificRegistry

    files.registry = ProjectScientificRegistry(build_scientific_adapters())
    content = b"ENCUT=400\nUSER_FUTURE=custom\n"
    (files.root / "INCAR").write_bytes(content)
    writable = files.get_parameters("INCAR")
    assert writable["writable"] is True

    files.is_protected = lambda path: path == "INCAR"
    sealed = files.get_parameters("INCAR")
    assert sealed["writable"] is False
    assert sealed["raw_text"] == content.decode()
    assert sealed["source_sha256"] == writable["source_sha256"]
    assert sealed["fields"] == writable["fields"]
    with pytest.raises(ProjectFileError, match="immutable_run_input") as error:
        files.save_parameters(
            "INCAR", {"base_sha256": sealed["source_sha256"], "updates": {"ENCUT": 600}}
        )
    assert error.value.status_code == 409
    assert (files.root / "INCAR").read_bytes() == content
