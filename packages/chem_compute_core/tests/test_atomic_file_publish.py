"""Local publication exposes complete bytes and never replaces an existing name."""

from __future__ import annotations

import errno
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from chem_compute_core.file_output import publish_new_bytes


def test_publish_complete_bytes_after_flush_and_sync(tmp_path, monkeypatch):
    from chem_compute_core import file_output

    target = tmp_path / "new" / "labels.csv"
    content = b"feature,target\n1,2\n"
    link = file_output.os.link
    events = []

    def synced(fd):
        events.append("sync")

    def inspect_link(source, destination):
        assert events == ["sync"]
        assert Path(source).parent == target.parent
        assert Path(source).read_bytes() == content
        assert not target.exists()
        link(source, destination)
        events.append("publish")

    monkeypatch.setattr(file_output.os, "fsync", synced)
    monkeypatch.setattr(file_output.os, "link", inspect_link)
    assert publish_new_bytes(target, content) == len(content)
    assert target.read_bytes() == content
    assert events == ["sync", "publish"]
    assert list(target.parent.iterdir()) == [target]


@pytest.mark.parametrize("kind", ["file", "directory", "symlink", "broken_symlink"])
def test_existing_target_is_never_replaced(tmp_path, kind):
    target = tmp_path / "target"
    if kind == "directory":
        target.mkdir()
    elif kind in {"symlink", "broken_symlink"}:
        source = tmp_path / "original"
        if kind == "symlink":
            source.write_bytes(b"original")
        target.symlink_to(source)
    else:
        target.write_bytes(b"original")
    names = sorted(p.name for p in tmp_path.iterdir())
    with pytest.raises(FileExistsError):
        publish_new_bytes(target, b"replacement")
    assert sorted(p.name for p in tmp_path.iterdir()) == names
    if kind == "file":
        assert target.read_bytes() == b"original"
    elif kind in {"symlink", "broken_symlink"}:
        assert target.is_symlink()
        if kind == "symlink":
            assert source.read_bytes() == b"original"
        else:
            assert not source.exists()


@pytest.mark.parametrize("failure", ["sync", "link", "unsupported", "competitor"])
def test_failures_do_not_publish_partial_content_or_remove_other_files(
    tmp_path, monkeypatch, failure
):
    from chem_compute_core import file_output

    target = tmp_path / "labels.csv"
    unrelated = tmp_path / ".chem-publish-unrelated.tmp"
    unrelated.write_bytes(b"keep")

    def fail(*args):
        if failure == "competitor":
            target.write_bytes(b"competitor")
            raise FileExistsError("created by another writer")
        raise OSError(errno.ENOTSUP if failure == "unsupported" else errno.EIO, "injected")

    monkeypatch.setattr(file_output.os, "fsync" if failure == "sync" else "link", fail)
    with pytest.raises(OSError):
        publish_new_bytes(target, b"complete content")
    assert unrelated.read_bytes() == b"keep"
    assert sorted(p.name for p in tmp_path.iterdir()) == (
        sorted([unrelated.name, target.name]) if failure == "competitor" else [unrelated.name]
    )
    if failure == "competitor":
        assert target.read_bytes() == b"competitor"
    else:
        assert not target.exists()


@pytest.mark.parametrize("failure", ["short_write", "write_error", "flush_error"])
def test_partial_staging_write_never_becomes_final_file(tmp_path, monkeypatch, failure):
    from chem_compute_core import file_output

    original = file_output.tempfile.NamedTemporaryFile
    target = tmp_path / "labels.csv"

    class FaultyStaging:
        def __init__(self, **kwargs):
            self.file = original(**kwargs)
            self.name = self.file.name

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return self.file.__exit__(*args)

        def write(self, data):
            self.file.write(data[:3])
            if failure == "write_error":
                raise OSError("write failed")
            return 3 if failure == "short_write" else len(data)

        def flush(self):
            if failure == "flush_error":
                raise OSError("flush failed")
            self.file.flush()

        def fileno(self):
            return self.file.fileno()

    monkeypatch.setattr(file_output.tempfile, "NamedTemporaryFile", FaultyStaging)
    with pytest.raises(OSError):
        publish_new_bytes(target, b"full dataset content")
    assert list(tmp_path.iterdir()) == []


def test_concurrent_publish_has_one_complete_winner(tmp_path):
    target = tmp_path / "labels.csv"

    def publish(index):
        data = str(index).encode() * 10000
        try:
            publish_new_bytes(target, data)
        except FileExistsError:
            return None
        return data

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(publish, range(8)))
    winners = [data for data in results if data is not None]
    assert len(winners) == 1
    assert target.read_bytes() == winners[0]
    assert list(tmp_path.iterdir()) == [target]


def test_invalid_content_fails_before_creating_parent(tmp_path):
    with pytest.raises(TypeError):
        publish_new_bytes(tmp_path / "missing" / "labels.csv", "not bytes")
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("before_publish", [False, True])
def test_cleanup_failure_preserves_original_error_or_complete_publication(
    tmp_path, monkeypatch, before_publish
):
    from chem_compute_core import file_output

    target = tmp_path / "labels.csv"

    def cleanup_error(path, **kwargs):
        raise OSError(errno.EACCES, "cleanup failed")

    def sync_error(fd):
        raise OSError(errno.EIO, "primary write failed")

    monkeypatch.setattr(Path, "unlink", cleanup_error)
    if before_publish:
        monkeypatch.setattr(file_output.os, "fsync", sync_error)
    with pytest.raises(OSError) as caught:
        publish_new_bytes(target, b"complete content")
    if before_publish:
        assert caught.value.errno == errno.EIO
        assert "staging cleanup failed" in caught.value.__notes__[0]
        assert not target.exists()
    else:
        assert caught.value.errno == errno.EACCES
        assert target.read_bytes() == b"complete content"
    assert len(list(tmp_path.glob(".chem-publish-*.tmp"))) == 1
