"""Successful archive downloads must preserve existing user-owned results."""

import io
import os
import tarfile
from pathlib import Path

import pytest
from _mcp_router_helpers import load_chem_mcp_server, load_mcp_module
from test_remote_collect_failed_download import (
    _archive,
    _assert_no_publication,
)
from test_remote_collect_failed_download import collector_case as collector_case


def _download_archive(case, monkeypatch, members):
    def download(arguments):
        case["transfers"].append(arguments)
        _archive(Path(arguments["local_path"]), members)
        case["downloaded_snapshot"] = _snapshot(Path(arguments["local_path"]))
        return {"status": "completed"}

    monkeypatch.setattr(load_mcp_module(case["handler"].__module__), "remote_transfer_get", download)


def _snapshot(path):
    return path.read_bytes(), path.stat().st_mtime_ns


def _list_first_member(case, monkeypatch):
    case["arguments"]["artifact_names"].append("new-first.txt")
    module = load_mcp_module(case["handler"].__module__)
    run_remote = module.run_remote_process

    def list_members(**kwargs):
        result = run_remote(**kwargs)
        if kwargs["tool_id"] in {"remote-list-vasp-artifacts", "remote-list-gaussian-artifacts"}:
            return result | {"stdout": "new-first.txt\n" + result["stdout"]}
        return result

    monkeypatch.setattr(module, "run_remote_process", list_members)


def test_successful_download_cannot_overwrite_existing_output_or_publish_a_partial_archive(
    collector_case, monkeypatch
):
    case = collector_case
    before = _snapshot(case["output"])
    _list_first_member(case, monkeypatch)
    _download_archive(
        case,
        monkeypatch,
        {
            "new-first.txt": b"this first archive member must not be published\n",
            case["filename"]: b"new archive content must not replace the user's output\n",
        },
    )
    result = case["handler"](case["arguments"])
    assert _snapshot(case["output"]) == before, result
    assert not (case["directory"] / "new-first.txt").exists(), result
    _assert_no_publication(case, result)


@pytest.mark.parametrize("collector_case", ["gaussian"], indirect=True)
def test_successful_download_cannot_replace_an_existing_collection_manifest(
    collector_case, monkeypatch
):
    case = collector_case
    case["output"].unlink()
    case["manifest"].write_bytes(b'{"user_owned_manifest": true}\n')
    before = _snapshot(case["manifest"])
    _list_first_member(case, monkeypatch)
    _download_archive(
        case,
        monkeypatch,
        {
            "new-first.txt": b"must not publish before discovering manifest collision\n",
            case["filename"]: b"new Gaussian output\n",
        },
    )
    result = case["handler"](case["arguments"])
    assert _snapshot(case["manifest"]) == before, result
    assert not case["output"].exists(), result
    assert not (case["directory"] / "new-first.txt").exists(), result
    _assert_no_publication(case, result)


def _archive_entries(path, entries):
    with tarfile.open(path, "w:gz") as archive:
        for name, content, kind, linkname in entries:
            member = tarfile.TarInfo(name)
            member.type = kind
            member.linkname = linkname
            member.size = len(content)
            archive.addfile(member, io.BytesIO(content) if content else None)


def _regular(name, content=b"new archive bytes\n"):
    return name, content, tarfile.REGTYPE, ""


def _extract(archive, destination, **options):
    server = load_chem_mcp_server()
    with tarfile.open(archive, "r:gz") as handle:
        server.safe_extract_tar(handle, destination, **options)


def test_safe_nested_archive_streams_regular_files_and_preserves_unrelated_content(
    tmp_path, monkeypatch
):
    destination = tmp_path / "output"
    destination.mkdir()
    unrelated = destination / "unrelated.txt"
    unrelated.write_bytes(b"unrelated user file\n")
    before = _snapshot(unrelated)
    content = b"streamed bytes\n" * 100_000
    archive = tmp_path / "safe.tgz"
    _archive_entries(
        archive,
        [("nested", b"", tarfile.DIRTYPE, ""), _regular("nested/payload.txt", content)],
    )
    original_read = tarfile.ExFileObject.read
    read_sizes = []

    def bounded_read(self, size=-1):
        assert size > 0, "archive payload must be copied in bounded chunks"
        read_sizes.append(size)
        return original_read(self, size)

    monkeypatch.setattr(tarfile.ExFileObject, "read", bounded_read)
    _extract(archive, destination, expected_paths=("nested",))
    assert (destination / "nested" / "payload.txt").read_bytes() == content
    assert _snapshot(unrelated) == before
    assert read_sizes


def test_existing_safe_directory_keeps_its_permissions_and_unrelated_files(tmp_path):
    destination = tmp_path / "output"
    nested = destination / "nested"
    nested.mkdir(parents=True)
    nested.chmod(0o750)
    unrelated = nested / "unrelated.txt"
    unrelated.write_bytes(b"user-owned existing nested file\n")
    before = _snapshot(unrelated)
    archive = tmp_path / "nested.tgz"
    _archive_entries(
        archive,
        [("nested", b"", tarfile.DIRTYPE, ""), _regular("nested/new.txt")],
    )
    _extract(archive, destination, expected_paths=("nested/new.txt",))
    assert nested.stat().st_mode & 0o777 == 0o750
    assert _snapshot(unrelated) == before
    assert (nested / "new.txt").read_bytes() == b"new archive bytes\n"


def test_existing_symlink_parent_cannot_redirect_nested_archive_publication(tmp_path):
    destination = tmp_path / "output"
    real = destination / "real"
    real.mkdir(parents=True)
    linked = destination / "nested"
    linked.symlink_to(real, target_is_directory=True)
    archive = tmp_path / "linked-parent.tgz"
    _archive(archive, {"new-first.txt": b"must not publish", "nested/payload.txt": b"new bytes"})
    with pytest.raises((ValueError, OSError, tarfile.TarError)):
        _extract(archive, destination)
    assert linked.is_symlink()
    assert list(real.iterdir()) == []
    assert not (destination / "new-first.txt").exists()


@pytest.mark.parametrize("kind", ["file", "directory", "symlink", "dangling_symlink", "hardlink"])
def test_archive_target_collisions_preserve_user_entries_before_any_member_is_written(
    tmp_path, kind
):
    destination = tmp_path / "output"
    destination.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_bytes(b"user-owned linked bytes\n")
    outside_before = _snapshot(outside)
    target = destination / "payload.txt"
    if kind == "file":
        target.write_bytes(b"user-owned output\n")
    elif kind == "directory":
        target.mkdir()
        (target / "marker.txt").write_bytes(b"user-owned directory contents\n")
    elif kind == "symlink":
        target.symlink_to(outside)
    elif kind == "dangling_symlink":
        target.symlink_to(tmp_path / "absent.txt")
    else:
        os.link(outside, target)
    before = target.lstat()
    content = _snapshot(target) if target.is_file() else None
    archive = tmp_path / "collision.tgz"
    _archive(archive, {"new-first.txt": b"do not publish", "payload.txt": b"replacement"})
    with pytest.raises((ValueError, OSError, tarfile.TarError)):
        _extract(archive, destination)
    assert target.lstat().st_ino == before.st_ino
    assert target.lstat().st_mtime_ns == before.st_mtime_ns
    if content is not None:
        assert _snapshot(target) == content
    if kind == "directory":
        assert (target / "marker.txt").read_bytes() == b"user-owned directory contents\n"
    if kind == "dangling_symlink":
        assert target.is_symlink() and not target.exists()
    assert _snapshot(outside) == outside_before
    assert not (destination / "new-first.txt").exists()


@pytest.mark.parametrize("kind", [tarfile.SYMTYPE, tarfile.LNKTYPE])
def test_even_internal_archive_links_are_rejected_before_regular_file_publication(tmp_path, kind):
    destination = tmp_path / "output"
    destination.mkdir()
    archive = tmp_path / "links.tgz"
    _archive_entries(
        archive,
        [_regular("new-first.txt"), ("internal-link", b"", kind, "new-first.txt")],
    )
    with pytest.raises((ValueError, OSError, tarfile.TarError)):
        _extract(archive, destination)
    assert list(destination.iterdir()) == []


@pytest.mark.parametrize("second_name", ["payload.txt", "./payload.txt"])
def test_duplicate_canonical_archive_names_are_rejected_before_writing(tmp_path, second_name):
    destination = tmp_path / "output"
    destination.mkdir()
    archive = tmp_path / "duplicate.tgz"
    _archive_entries(archive, [_regular("payload.txt"), _regular(second_name, b"second")])
    with pytest.raises((ValueError, OSError, tarfile.TarError)):
        _extract(archive, destination)
    assert list(destination.iterdir()) == []


@pytest.mark.parametrize("reversed_order", [False, True])
def test_file_parent_conflicts_are_rejected_before_any_member_is_written(tmp_path, reversed_order):
    destination = tmp_path / "output"
    destination.mkdir()
    entries = [_regular("nested"), _regular("nested/payload.txt")]
    if reversed_order:
        entries.reverse()
    archive = tmp_path / "file-parent.tgz"
    _archive_entries(archive, [_regular("new-first.txt"), *entries])
    with pytest.raises((ValueError, OSError, tarfile.TarError)):
        _extract(archive, destination)
    assert list(destination.iterdir()) == []


def test_late_destination_race_is_rejected_by_exclusive_creation(tmp_path, monkeypatch):
    destination = tmp_path / "output"
    destination.mkdir()
    target = destination / "payload.txt"
    archive = tmp_path / "race.tgz"
    _archive(archive, {target.name: b"archive bytes must not win the race"})
    original_open = Path.open
    appeared = []

    def racing_open(path, mode="r", *args, **kwargs):
        if path == target and "x" in mode and not appeared:
            with original_open(path, "xb") as handle:
                handle.write(b"concurrent user bytes\n")
            appeared.append(_snapshot(path))
        return original_open(path, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", racing_open)
    with pytest.raises((ValueError, OSError, tarfile.TarError)):
        _extract(archive, destination)
    assert appeared, "extraction did not use exclusive file creation"
    assert _snapshot(target) == appeared[0]


@pytest.mark.parametrize("difference", ["missing", "extra"])
def test_archive_must_match_the_remote_file_listing_before_publication(
    collector_case, monkeypatch, difference
):
    case = collector_case
    case["output"].unlink()
    members = {"unlisted.txt": b"must not extract unlisted file"}
    if difference == "extra":
        members[case["filename"]] = b"listed output"
    _download_archive(case, monkeypatch, members)
    result = case["handler"](case["arguments"])
    assert not case["output"].exists(), result
    assert not (case["directory"] / "unlisted.txt").exists(), result
    assert not case["manifest"].exists(), result
    _assert_no_publication(case, result)


@pytest.mark.parametrize("reserved", ["archive", "manifest"])
def test_archive_cannot_replace_its_download_or_publish_a_reserved_manifest(
    collector_case, monkeypatch, reserved
):
    case = collector_case
    case["output"].unlink()
    name = case[reserved].name
    _download_archive(
        case,
        monkeypatch,
        {case["filename"]: b"listed output", name: b"reserved archive member"},
    )
    result = case["handler"](case["arguments"])
    assert _snapshot(case["archive"]) == case["downloaded_snapshot"], result
    assert not case["output"].exists(), result
    assert not case["manifest"].exists(), result
    _assert_no_publication(case, result)


def test_reserved_member_is_rejected_even_when_explicitly_in_the_expected_listing(tmp_path):
    destination = tmp_path / "output"
    destination.mkdir()
    archive = tmp_path / "reserved.tgz"
    _archive(archive, {"manifest.json": b"remote manifest content"})
    server = load_chem_mcp_server()
    with (
        tarfile.open(archive, "r:gz") as handle,
        pytest.raises((ValueError, OSError, tarfile.TarError)),
    ):
        server.safe_extract_tar(
            handle,
            destination,
            expected_paths=("manifest.json",),
            reserved_names=("manifest.json",),
        )
    assert list(destination.iterdir()) == []


def test_existing_local_archive_is_rejected_by_the_real_download_guard(collector_case, monkeypatch):
    case = collector_case
    _archive(case["archive"], {case["filename"]: b"old archive bytes"})
    archive_before = _snapshot(case["archive"])
    output_before = _snapshot(case["output"])
    transfer_get = case["server"].remote_transfer_get

    def guarded_download(arguments):
        case["transfers"].append(arguments)
        return transfer_get(arguments)

    monkeypatch.setattr(load_mcp_module(case["handler"].__module__), "remote_transfer_get", guarded_download)
    monkeypatch.setattr("mcp_transfer.remote_read_path_blocker", lambda *a, **kw: None)
    monkeypatch.setattr(
        load_mcp_module("mcp_transfer_ports"),
        "run_process",
        lambda **kw: pytest.fail("existing archive reached the transfer process"),
    )
    result = case["handler"](case["arguments"])
    assert result["get_result"]["blockers"] == ["local_destination_exists"], result
    assert _snapshot(case["archive"]) == archive_before
    assert _snapshot(case["output"]) == output_before
    _assert_no_publication(case, result)


def test_special_archive_member_is_rejected_before_any_regular_file_is_written(tmp_path):
    destination = tmp_path / "output"
    destination.mkdir()
    archive = tmp_path / "fifo.tgz"
    _archive_entries(
        archive,
        [_regular("new-first.txt"), ("named-pipe", b"", tarfile.FIFOTYPE, "")],
    )
    with pytest.raises((ValueError, OSError, tarfile.TarError)):
        _extract(archive, destination)
    assert list(destination.iterdir()) == []


@pytest.mark.parametrize("collector_case", ["gaussian"], indirect=True)
def test_manifest_publication_race_preserves_the_concurrent_user_manifest(
    collector_case, monkeypatch
):
    case = collector_case
    case["output"].unlink()
    _download_archive(case, monkeypatch, {case["filename"]: b"collected Gaussian output\n"})
    link = os.link
    appeared = []

    def racing_link(source, destination, *args, **kwargs):
        if Path(destination) == case["manifest"] and not appeared:
            with case["manifest"].open("xb") as handle:
                handle.write(b'{"concurrent_user_manifest": true}\n')
            appeared.append(_snapshot(case["manifest"]))
        return link(source, destination, *args, **kwargs)

    monkeypatch.setattr(os, "link", racing_link)
    result = case["handler"](case["arguments"])
    assert appeared, "manifest did not reach exclusive publication"
    assert _snapshot(case["manifest"]) == appeared[0]
    assert not list(case["directory"].glob(".chem-publish-*"))
    _assert_no_publication(case, result)


@pytest.mark.parametrize("collector_case", ["gaussian"], indirect=True)
@pytest.mark.parametrize("directory_only", [False, True])
def test_gaussian_listed_output_must_be_a_regular_file_not_an_archive_directory(
    collector_case, monkeypatch, directory_only
):
    case = collector_case
    case["output"].unlink()

    def download(arguments):
        case["transfers"].append(arguments)
        entries = [(case["filename"], b"", tarfile.DIRTYPE, "")]
        if not directory_only:
            entries.append(_regular(case["filename"] + "/child.txt"))
        _archive_entries(Path(arguments["local_path"]), entries)
        return {"status": "completed"}

    monkeypatch.setattr(load_mcp_module(case["handler"].__module__), "remote_transfer_get", download)
    result = case["handler"](case["arguments"])
    assert not case["output"].exists(), result
    assert not case["manifest"].exists(), result
    _assert_no_publication(case, result)


@pytest.mark.parametrize(
    "reserved", ["gaussian_collect_manifest.json", "remote_vasp_artifacts.tgz"]
)
def test_implicit_archive_parent_cannot_claim_a_reserved_output_name(tmp_path, reserved):
    destination = tmp_path / "output"
    destination.mkdir()
    archive = tmp_path / "reserved-parent.tgz"
    child = reserved + "/child.txt"
    _archive(archive, {"new-first.txt": b"must not publish", child: b"reserved namespace"})
    with pytest.raises((ValueError, OSError, tarfile.TarError)):
        _extract(
            archive,
            destination,
            expected_paths=("new-first.txt", child),
            reserved_names=(reserved,),
        )
    assert list(destination.iterdir()) == []
