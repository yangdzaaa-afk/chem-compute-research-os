"""The explicit two-link primitive retains normal single-link read protections."""

import os

import pytest
from chem_compute_core.file_output import PinnedOutputDirectory


def pair(tmp_path, data=b"payload"):
    (tmp_path / "retained").write_bytes(data)
    os.link(tmp_path / "retained", tmp_path / "alias")


@pytest.mark.parametrize("data", [b"", b"\0\xffbinary"])
def test_exact_pair_removal_retains_the_original_inode_and_content(tmp_path, data):
    pair(tmp_path, data)
    (tmp_path / "unrelated").write_bytes(b"keep")
    with PinnedOutputDirectory(tmp_path) as directory:
        with pytest.raises(ValueError, match="without aliases"):
            directory.read_bytes("retained", max_bytes=100)
        content, identity = directory.read_linked_pair("alias", "retained", max_bytes=len(data))
        assert content == data and identity[6] == 2
        after = directory.remove_linked_alias(
            "alias", "retained", expected_identity=identity, max_bytes=len(data)
        )
        assert after[:5] == identity[:5] and after[6] == 1
        assert directory.read_bytes("retained", max_bytes=len(data)) == (data, after)
    assert not (tmp_path / "alias").exists()
    assert (tmp_path / "unrelated").read_bytes() == b"keep"


@pytest.mark.parametrize(
    "fault",
    [
        "extra",
        "independent",
        "link",
        "missing",
        "fifo",
        "directory",
        "budget",
        "same",
        "traversal",
        "identity",
        "closed",
    ],
)
def test_invalid_pair_never_unlinks_an_existing_name(tmp_path, monkeypatch, fault):
    pair(tmp_path)
    alias, retained, maximum = "alias", "retained", 100
    if fault == "extra":
        os.link(tmp_path / alias, tmp_path / "third")
    elif fault in {"independent", "link", "missing", "fifo", "directory"}:
        (tmp_path / alias).unlink()
        if fault == "independent":
            (tmp_path / alias).write_bytes(b"payload")
        elif fault == "link":
            (tmp_path / alias).symlink_to(tmp_path / retained)
        elif fault == "fifo":
            os.mkfifo(tmp_path / alias)
        elif fault == "directory":
            (tmp_path / alias).mkdir()
    elif fault == "budget":
        maximum = 1
    elif fault == "same":
        alias = retained
    elif fault == "traversal":
        alias = "../alias"
    with PinnedOutputDirectory(tmp_path) as directory:
        identity = (0,) * 7
        if fault in {"identity", "closed"}:
            _, identity = directory.read_linked_pair(alias, retained, max_bytes=100)
            if fault == "identity":
                identity = (*identity[:5], identity[5] + 1, identity[6])
            else:
                directory.__exit__()
        snapshot = sorted(p.name for p in tmp_path.iterdir())
        monkeypatch.setattr(os, "unlink", lambda *a, **kw: pytest.fail("invalid pair unlinked"))
        with pytest.raises((ValueError, OSError)):
            directory.remove_linked_alias(
                alias,
                retained,
                expected_identity=identity
                if fault in {"identity", "closed"}
                else (0, 0, 0, 0, 0, 0, 2),
                max_bytes=maximum,
            )
        assert sorted(p.name for p in tmp_path.iterdir()) == snapshot


@pytest.mark.parametrize("phase", ["before", "unlink"])
def test_directory_replacement_cannot_redirect_alias_removal(tmp_path, monkeypatch, phase):
    output = tmp_path / "output"
    output.mkdir()
    pair(output)
    replacement = tmp_path / "replacement"
    replacement.mkdir()
    pair(replacement, b"unrelated")
    moved = tmp_path / "original"
    unlink = os.unlink

    def replace():
        output.rename(moved)
        output.symlink_to(replacement, target_is_directory=True)

    def changed(name, **kwargs):
        replace()
        return unlink(name, **kwargs)

    with PinnedOutputDirectory(output) as directory:
        _, identity = directory.read_linked_pair("alias", "retained", max_bytes=100)
        if phase == "before":
            replace()
        else:
            monkeypatch.setattr(os, "unlink", changed)
        with pytest.raises(ValueError):
            directory.remove_linked_alias(
                "alias", "retained", expected_identity=identity, max_bytes=100
            )
    assert (replacement / "alias").read_bytes() == b"unrelated"
    assert (replacement / "retained").read_bytes() == b"unrelated"
    assert (moved / "retained").read_bytes() == b"payload"
    assert (moved / "alias").exists() == (phase == "before")


@pytest.mark.parametrize("fault", ["raises", "reply", "reappeared", "content", "sync"])
def test_unlink_and_postcheck_errors_preserve_actual_files_without_retry(
    tmp_path, monkeypatch, fault
):
    pair(tmp_path)
    unlink, fsync = os.unlink, os.fsync
    calls = []

    def changed(name, **kwargs):
        calls.append(name)
        if fault == "raises":
            raise OSError("before unlink")
        unlink(name, **kwargs)
        if fault == "reply":
            raise OSError("lost unlink reply")
        if fault == "reappeared":
            (tmp_path / name).write_bytes(b"foreign")
        if fault == "content":
            target = tmp_path / "retained"
            before = target.stat()
            target.write_bytes(b"changed")
            os.utime(target, ns=(before.st_atime_ns, before.st_mtime_ns))

    def sync(fd):
        if fault == "sync":
            raise OSError("directory sync failed")
        return fsync(fd)

    with PinnedOutputDirectory(tmp_path) as directory:
        _, identity = directory.read_linked_pair("alias", "retained", max_bytes=100)
        monkeypatch.setattr(os, "unlink", changed)
        monkeypatch.setattr(os, "fsync", sync)
        with pytest.raises((OSError, ValueError)):
            directory.remove_linked_alias(
                "alias", "retained", expected_identity=identity, max_bytes=100
            )
    assert calls == ["alias"] and (tmp_path / "retained").is_file()
    assert (tmp_path / "alias").exists() == (fault in {"raises", "reappeared"})
