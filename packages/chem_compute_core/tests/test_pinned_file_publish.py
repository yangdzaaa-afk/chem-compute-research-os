"""Descriptor-relative publication cannot follow replaced directory names."""

import errno
import os
from pathlib import Path

import pytest
from chem_compute_core.file_output import PinnedOutputDirectory, publish_new_bytes

from chem_compute_core import file_output


def test_staged_callback_observes_synced_identity_before_final_name(tmp_path, monkeypatch):
    synced = []
    original_sync = os.fsync

    def sync(descriptor):
        original_sync(descriptor)
        synced.append(os.fstat(descriptor).st_ino)

    monkeypatch.setattr(os, "fsync", sync)
    observed = []

    def before_link(staging_filename, identity):
        assert isinstance(identity, tuple) and len(identity) == 7
        assert synced == [identity[1]]
        assert not (tmp_path / "output").exists()
        staged = list(tmp_path.glob(".chem-publish-*.tmp"))
        assert len(staged) == 1 and staged[0].stat().st_ino == identity[1]
        assert staged[0].name == staging_filename
        assert staged[0].read_bytes() == b"content"
        observed.append(identity)

    with PinnedOutputDirectory(tmp_path) as directory:
        publish_new_bytes(Path("output"), b"content", parent_fd=directory.fd, on_staged=before_link)
        assert directory.read_bytes("output", max_bytes=7)[1][:5] == observed[0][:5]
    assert [p.name for p in tmp_path.iterdir()] == ["output"]


@pytest.mark.parametrize("fault", ["raises", "return", "content", "rename", "alias"])
def test_staged_callback_failure_or_drift_prevents_final_publication(tmp_path, fault):
    def before_link(staging_filename, identity):
        stage = tmp_path / staging_filename
        if fault == "raises":
            raise OSError("preparation persistence failed")
        if fault == "return":
            return False
        if fault == "content":
            stage.write_bytes(b"changed")
        elif fault == "rename":
            stage.rename(tmp_path / "original-stage")
            stage.write_bytes(b"unknown replacement")
        else:
            os.link(stage, tmp_path / "extra-alias")

    with PinnedOutputDirectory(tmp_path) as directory, pytest.raises((OSError, ValueError)):
        publish_new_bytes(Path("output"), b"content", parent_fd=directory.fd, on_staged=before_link)
    assert not (tmp_path / "output").exists()
    if fault == "rename":
        assert next(tmp_path.glob(".chem-publish-*.tmp")).read_bytes() == b"unknown replacement"
    elif fault == "alias":
        assert (tmp_path / "extra-alias").read_bytes() == b"content"
    else:
        assert list(tmp_path.iterdir()) == []


def test_staged_callback_requires_pinned_directory_without_creating_paths(tmp_path):
    path = tmp_path / "missing" / "output"
    with pytest.raises(ValueError):
        publish_new_bytes(path, b"content", on_staged=lambda name, identity: None)
    assert not path.parent.exists()
    with PinnedOutputDirectory(tmp_path) as directory, pytest.raises(ValueError):
        publish_new_bytes(Path("output"), b"content", parent_fd=directory.fd, on_staged=False)
    assert list(tmp_path.iterdir()) == []


def test_random_staging_collision_never_creates_final_name_as_stage(tmp_path, monkeypatch):
    monkeypatch.setattr(file_output.secrets, "token_hex", lambda count: "a" * 32)
    with (
        PinnedOutputDirectory(tmp_path) as directory,
        pytest.raises(ValueError, match="must differ"),
    ):
        publish_new_bytes(
            Path(".chem-publish-" + "a" * 32 + ".tmp"), b"content", parent_fd=directory.fd
        )
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("data", [b"", b"\0\xffbytes"])
def test_pinned_publication_reads_complete_unique_file(tmp_path, data):
    with PinnedOutputDirectory(tmp_path) as directory:
        assert publish_new_bytes(Path("output"), data, parent_fd=directory.fd) == len(data)
        content, identity = directory.read_bytes("output", max_bytes=len(data))
        assert content == data
        assert identity[:2] == (tmp_path.stat().st_dev, (tmp_path / "output").stat().st_ino)
    assert directory.fd is None
    assert [p.name for p in tmp_path.iterdir()] == ["output"]


@pytest.mark.parametrize("kind", ["file", "directory", "link", "broken"])
def test_pinned_publish_never_overwrites_existing_name(tmp_path, kind):
    target = tmp_path / "output"
    source = tmp_path / "source"
    if kind == "file":
        target.write_bytes(b"original")
    elif kind == "directory":
        target.mkdir()
    else:
        if kind == "link":
            source.write_bytes(b"original")
        target.symlink_to(source)
    before = sorted(p.name for p in tmp_path.iterdir())
    with PinnedOutputDirectory(tmp_path) as directory, pytest.raises(FileExistsError):
        publish_new_bytes(Path("output"), b"replacement", parent_fd=directory.fd)
    assert sorted(p.name for p in tmp_path.iterdir()) == before
    if kind in {"link", "broken"}:
        assert target.is_symlink()
    elif kind == "file":
        assert target.read_bytes() == b"original"


@pytest.mark.parametrize("level", ["parent", "ancestor"])
def test_directory_replacement_during_publish_does_not_redirect_write(tmp_path, monkeypatch, level):
    parent = tmp_path / "parent"
    output = parent / "output"
    output.mkdir(parents=True)
    redirected = tmp_path / "redirected"
    (redirected / "output").mkdir(parents=True)
    moved = tmp_path / "moved"
    real_link = os.link

    def replacement(*args, **kwargs):
        (output if level == "parent" else parent).rename(moved)
        (output if level == "parent" else parent).symlink_to(redirected, target_is_directory=True)
        return real_link(*args, **kwargs)

    with PinnedOutputDirectory(output) as directory:
        monkeypatch.setattr(os, "link", replacement)
        publish_new_bytes(Path("result"), b"complete", parent_fd=directory.fd)
        with pytest.raises(ValueError, match="directory identity"):
            directory.verify()
    actual = moved if level == "parent" else moved / "output"
    assert (actual / "result").read_bytes() == b"complete"
    assert sorted(p.relative_to(redirected).as_posix() for p in redirected.rglob("*")) == ["output"]


@pytest.mark.parametrize("failure", ["sync", "link", "unsupported", "competitor", "cleanup"])
def test_pinned_failures_retain_final_and_unrelated_staging(tmp_path, monkeypatch, failure):
    unrelated = tmp_path / ".chem-publish-unrelated.tmp"
    unrelated.write_bytes(b"keep")

    def fail(*args, **kwargs):
        if failure == "competitor":
            (tmp_path / "result").write_bytes(b"competitor")
            raise FileExistsError("concurrent writer")
        raise OSError(errno.ENOTSUP if failure == "unsupported" else errno.EIO, "injected")

    monkeypatch.setattr(os, {"sync": "fsync", "cleanup": "unlink"}.get(failure, "link"), fail)
    with PinnedOutputDirectory(tmp_path) as directory, pytest.raises(OSError):
        publish_new_bytes(Path("result"), b"complete", parent_fd=directory.fd)
    assert unrelated.read_bytes() == b"keep"
    if failure in {"competitor", "cleanup"}:
        assert (tmp_path / "result").read_bytes() == (
            b"competitor" if failure == "competitor" else b"complete"
        )
    else:
        assert not (tmp_path / "result").exists()
    stages = [p for p in tmp_path.glob(".chem-publish-*.tmp") if p != unrelated]
    assert len(stages) == (1 if failure == "cleanup" else 0)


@pytest.mark.parametrize("moment", ["before_link", "after_link"])
def test_replaced_staging_or_final_is_detected_without_removing_unknown_file(
    tmp_path, monkeypatch, moment
):
    real_link = os.link

    def changed(source, target, **kwargs):
        if moment == "before_link":
            (tmp_path / source).rename(tmp_path / "original-stage")
            (tmp_path / source).write_bytes(b"foreign")
        result = real_link(source, target, **kwargs)
        if moment == "after_link":
            (tmp_path / target).unlink()
            (tmp_path / target).write_bytes(b"foreign")
        return result

    monkeypatch.setattr(os, "link", changed)
    with (
        PinnedOutputDirectory(tmp_path) as directory,
        pytest.raises(ValueError, match="publication identity"),
    ):
        publish_new_bytes(Path("result"), b"complete", parent_fd=directory.fd)
    assert (tmp_path / "result").read_bytes() == b"foreign"
    if moment == "before_link":
        assert [p.read_bytes() for p in tmp_path.glob(".chem-publish-*.tmp")] == [b"foreign"]


@pytest.mark.parametrize("failure", ["short", "write", "flush"])
def test_incomplete_pinned_staging_is_never_published(tmp_path, monkeypatch, failure):
    real_fdopen = os.fdopen

    class Faulty:
        def __init__(self, descriptor, mode):
            self.file = real_fdopen(descriptor, mode)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return self.file.__exit__(*args)

        def write(self, data):
            self.file.write(data[:2])
            if failure == "write":
                raise OSError("write")
            return 2 if failure == "short" else len(data)

        def flush(self):
            if failure == "flush":
                raise OSError("flush")
            self.file.flush()

        def fileno(self):
            return self.file.fileno()

    monkeypatch.setattr(os, "fdopen", Faulty)
    with PinnedOutputDirectory(tmp_path) as directory, pytest.raises(OSError):
        publish_new_bytes(Path("result"), b"complete", parent_fd=directory.fd)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("kind", ["symlink", "missing", "file", "unsupported"])
def test_invalid_directory_is_refused_and_opened_descriptors_close(tmp_path, monkeypatch, kind):
    path = tmp_path / "parent" / "child"
    path.parent.mkdir()
    if kind == "symlink":
        path.symlink_to(tmp_path, target_is_directory=True)
    elif kind == "file":
        path.write_bytes(b"regular")
    if kind == "unsupported":
        monkeypatch.setattr(file_output, "_PINNED_IO_SUPPORTED", False)
    opened = []
    real_open = os.open

    def tracked(*args, **kwargs):
        descriptor = real_open(*args, **kwargs)
        opened.append(descriptor)
        return descriptor

    monkeypatch.setattr(os, "open", tracked)
    with pytest.raises((OSError, NotImplementedError)), PinnedOutputDirectory(path):
        pytest.fail("invalid directory opened")
    for descriptor in opened:
        with pytest.raises(OSError):
            os.fstat(descriptor)


@pytest.mark.parametrize("kind", ["symlink", "directory", "fifo", "alias", "budget"])
def test_pinned_read_rejects_links_nonfiles_and_budget(tmp_path, kind):
    target = tmp_path / "output"
    if kind == "directory":
        target.mkdir()
    elif kind == "fifo":
        os.mkfifo(target)
    elif kind == "symlink":
        (tmp_path / "other").write_bytes(b"content")
        target.symlink_to(tmp_path / "other")
    else:
        target.write_bytes(b"content")
        if kind == "alias":
            os.link(target, tmp_path / "alias")
    with PinnedOutputDirectory(tmp_path) as directory, pytest.raises(ValueError):
        directory.read_bytes("output", max_bytes=1 if kind == "budget" else 100)


@pytest.mark.parametrize("moment", ["open", "read"])
def test_read_refuses_file_replacement_in_the_read_window(tmp_path, monkeypatch, moment):
    target = tmp_path / "output"
    target.write_bytes(b"original")
    real_open = os.open
    real_fdopen = os.fdopen

    def replace():
        target.rename(tmp_path / "old")
        target.write_bytes(b"original")

    def changed_open(name, *args, **kwargs):
        if name == "output":
            replace()
        return real_open(name, *args, **kwargs)

    class ChangedRead:
        def __init__(self, descriptor, mode):
            self.file = real_fdopen(descriptor, mode)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return self.file.__exit__(*args)

        def fileno(self):
            return self.file.fileno()

        def read(self, amount):
            result = self.file.read(amount)
            replace()
            return result

    with PinnedOutputDirectory(tmp_path) as directory:
        monkeypatch.setattr(os, "open", changed_open) if moment == "open" else monkeypatch.setattr(
            os, "fdopen", ChangedRead
        )
        with pytest.raises(ValueError, match="file changed"):
            directory.read_bytes("output", max_bytes=100)
    assert target.read_bytes() == b"original"


@pytest.mark.parametrize("name", ["../other", "parent/child", "..", "bad\\name", "bad\nname"])
def test_pinned_publish_requires_one_safe_filename(tmp_path, name):
    with PinnedOutputDirectory(tmp_path) as directory, pytest.raises(ValueError):
        publish_new_bytes(Path(name), b"content", parent_fd=directory.fd)
    assert list(tmp_path.iterdir()) == []


def test_unsupported_pinned_publication_never_uses_path_fallback(tmp_path, monkeypatch):
    with PinnedOutputDirectory(tmp_path) as directory:
        monkeypatch.setattr(file_output, "_PINNED_IO_SUPPORTED", False)
        with pytest.raises(NotImplementedError):
            publish_new_bytes(Path("output"), b"content", parent_fd=directory.fd)
    assert list(tmp_path.iterdir()) == []


def test_primary_pinned_write_error_survives_cleanup_failure(tmp_path, monkeypatch):
    def sync_fail(*args):
        raise OSError(errno.EIO, "primary")

    def cleanup_fail(*args, **kwargs):
        raise OSError(errno.EACCES, "cleanup")

    monkeypatch.setattr(os, "fsync", sync_fail)
    monkeypatch.setattr(os, "unlink", cleanup_fail)
    with PinnedOutputDirectory(tmp_path) as directory, pytest.raises(OSError) as caught:
        publish_new_bytes(Path("result"), b"content", parent_fd=directory.fd)
    assert caught.value.errno == errno.EIO
    assert "cleanup failed" in caught.value.__notes__[0]
    assert not (tmp_path / "result").exists()


def test_failed_file_wrapper_closes_owned_descriptor_without_unknown_cleanup(tmp_path, monkeypatch):
    descriptors = []

    def fail(descriptor, mode):
        descriptors.append(descriptor)
        raise OSError("file wrapper failure")

    monkeypatch.setattr(os, "fdopen", fail)
    with PinnedOutputDirectory(tmp_path) as directory, pytest.raises(OSError):
        publish_new_bytes(Path("result"), b"content", parent_fd=directory.fd)
    assert len(descriptors) == 1
    with pytest.raises(OSError):
        os.fstat(descriptors[0])
    assert not (tmp_path / "result").exists()
    assert len(list(tmp_path.glob(".chem-publish-*.tmp"))) == 1
