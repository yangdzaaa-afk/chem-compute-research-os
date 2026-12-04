"""Local collection preserves existing outputs and rejects conflicts before copying."""

import builtins
import json
import os
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import pytest
from _mcp_router_helpers import load_chem_mcp_server, load_mcp_module


@pytest.fixture
def collection_case(tmp_path):
    source = tmp_path / "source"
    destination = tmp_path / "user-results"
    source.mkdir()
    destination.mkdir()
    return SimpleNamespace(server=load_chem_mcp_server(), source=source, destination=destination)


def _write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


def _files(directory):
    return {
        path.relative_to(directory).as_posix(): (path.read_bytes(), path.stat().st_mtime_ns)
        for path in directory.rglob("*")
        if path.is_file()
    }


def _arguments(case, names, **options):
    return {
        "backend": "local",
        "remote_workdir": str(case.source),
        "local_dir": str(case.destination),
        "artifact_names": names,
        **options,
    }


def _assert_not_published(result):
    assert str(result["status"]).lower() not in {"ok", "completed", "collected"}, result
    assert not result.get("artifacts"), result
    assert not result.get("output_refs"), result


def test_local_vasp_checks_all_targets_before_copying_any_new_file(collection_case):
    case = collection_case
    _write(case.source / "new-first.txt", b"new first output\n")
    _write(case.source / "OUTCAR", b"new OUTCAR\n")
    _write(case.destination / "OUTCAR", b"user-owned previous OUTCAR\n")
    before = _files(case.destination)
    result = case.server.remote_collect_vasp_artifacts(
        _arguments(case, ["new-first.txt", "OUTCAR"])
    )
    assert _files(case.destination) == before, result
    _assert_not_published(result)


def test_local_vasp_never_removes_an_existing_output_directory(collection_case):
    case = collection_case
    _write(case.source / "new-first.txt", b"new first output\n")
    _write(case.source / "bundle" / "new.txt", b"new bundle output\n")
    _write(case.destination / "bundle" / "marker.txt", b"user-owned directory marker\n")
    before = _files(case.destination)
    result = case.server.remote_collect_vasp_artifacts(
        _arguments(case, ["new-first.txt", "bundle"])
    )
    assert _files(case.destination) == before, result
    _assert_not_published(result)


@pytest.mark.parametrize("collision", ["job.log", "gaussian_collect_manifest.json"])
def test_local_gaussian_preserves_existing_outputs_and_manifest_before_any_copy(
    collection_case, collision
):
    case = collection_case
    _write(case.source / "first.log", b"new first Gaussian output\n")
    _write(case.source / "job.log", b"new Gaussian output\n")
    _write(case.destination / collision, b"user-owned prior output or manifest\n")
    before = _files(case.destination)
    result = case.server.remote_collect_gaussian_outputs(_arguments(case, ["first.log", "job.log"]))
    assert _files(case.destination) == before, result
    _assert_not_published(result)


@pytest.mark.parametrize("backend", ["local", "remote"])
def test_hash_wrapper_existing_manifest_blocks_before_delegating_collection(
    collection_case, monkeypatch, backend
):
    case = collection_case
    manifest = _write(case.destination / "artifact_manifest.json", b"user-owned hash manifest\n")
    before = _files(case.destination)
    calls = []

    def collect(*args, **kwargs):
        calls.append((args, kwargs))
        return {"status": "BLOCK", "blockers": ["collection_should_not_have_started"]}

    monkeypatch.setattr(case.server, "remote_collect_vasp_artifacts", collect)
    monkeypatch.setattr(load_mcp_module("mcp_artifact_collection"), "_collect_vasp_artifacts_after_authorization", collect)
    monkeypatch.setattr(
        case.server,
        "admit_remote_mutation",
        lambda *a, **kw: (None, {"status": "authorized", "path_scopes": ["/synthetic/source"]}),
    )
    result = case.server.transfer_collect_task_artifacts_with_hash(
        {
            "backend": backend,
            "source_dir": str(case.source) if backend == "local" else "/synthetic/source",
            "local_dir": str(case.destination),
            "artifact_names": ["OUTCAR"],
            "manifest_path": str(manifest),
        }
    )
    assert calls == [], result
    assert _files(case.destination) == before, result
    _assert_not_published(result)


def test_local_hash_wrapper_preserves_existing_manifest_and_does_not_copy_outputs(collection_case):
    case = collection_case
    _write(case.source / "OUTCAR", b"new OUTCAR\n")
    manifest = _write(case.destination / "artifact_manifest.json", b"user-owned hash manifest\n")
    before = _files(case.destination)
    result = case.server.transfer_collect_task_artifacts_with_hash(
        {
            "backend": "local",
            "source_dir": str(case.source),
            "local_dir": str(case.destination),
            "artifact_names": ["OUTCAR"],
            "manifest_path": str(manifest),
        }
    )
    assert _files(case.destination) == before, result
    _assert_not_published(result)


def test_local_vasp_collects_new_files_and_directories_without_changing_unrelated_results(
    collection_case,
):
    case = collection_case
    content = b"current OUTCAR\n"
    _write(case.source / "OUTCAR", content)
    _write(case.source / "diagnostics" / "nested" / "log.txt", b"diagnostic bytes\n")
    unrelated = _write(case.destination / "unrelated.txt", b"unrelated user content\n")
    before = unrelated.read_bytes(), unrelated.stat().st_mtime_ns
    result = case.server.remote_collect_vasp_artifacts(_arguments(case, ["OUTCAR", "diagnostics"]))
    assert result["status"] == "ok", result
    assert (case.destination / "OUTCAR").read_bytes() == content
    assert (case.destination / "diagnostics" / "nested" / "log.txt").read_bytes() == (
        b"diagnostic bytes\n"
    )
    assert (unrelated.read_bytes(), unrelated.stat().st_mtime_ns) == before
    artifacts = {item["name"]: item for item in result["artifacts"]}
    assert artifacts["OUTCAR"]["sha256"] == sha256(content).hexdigest()
    assert artifacts["diagnostics"]["exists"]
    assert Path(artifacts["diagnostics"]["path"]).is_dir()


@pytest.mark.parametrize("name", ["POSCAR", "CONTCAR"])
def test_local_vasp_structures_are_saved_with_vesta_extension(collection_case, name):
    case = collection_case
    content = b"VASP structure bytes\n"
    _write(case.source / name, content)

    result = case.server.remote_collect_vasp_artifacts(_arguments(case, [name]))

    target = case.destination / f"{name}.vasp"
    assert result["status"] == "ok", result
    assert target.read_bytes() == content
    assert not (case.destination / name).exists()
    assert result["artifacts"][0]["path"] == str(target)


def test_local_vasp_structure_rename_respects_existing_vesta_file(collection_case):
    case = collection_case
    _write(case.source / "POSCAR", b"new structure\n")
    _write(case.destination / "POSCAR.vasp", b"user-owned structure\n")
    before = _files(case.destination)

    result = case.server.remote_collect_vasp_artifacts(_arguments(case, ["POSCAR"]))

    assert _files(case.destination) == before
    _assert_not_published(result)


@pytest.mark.parametrize("recursive", [False, True])
def test_local_gaussian_collects_globbed_files_and_preserves_recursive_paths(
    collection_case, recursive
):
    case = collection_case
    _write(case.source / "job.log", b"top-level Gaussian output\n")
    _write(case.source / "nested" / "result.log", b"nested Gaussian output\n")
    result = case.server.remote_collect_gaussian_outputs(
        _arguments(case, ["*.log"], recursive=recursive)
    )
    assert result["status"] == "ok", result
    expected = {"job.log", "nested/result.log"} if recursive else {"job.log"}
    assert {item["relative_source"] for item in result["artifacts"]} == expected
    for item in result["artifacts"]:
        path = case.destination / item["relative_source"]
        assert item["path"] == str(path)
        assert path.read_bytes() == (case.source / item["relative_source"]).read_bytes()
        assert item["sha256"] == sha256(path.read_bytes()).hexdigest()
    manifest = case.destination / "gaussian_collect_manifest.json"
    assert result["output_refs"] == [str(manifest)]
    assert json.loads(manifest.read_text())["artifacts"] == result["artifacts"]


def test_local_gaussian_rejects_distinct_sources_that_flatten_to_one_filename(collection_case):
    case = collection_case
    _write(case.source / "one" / "job.log", b"first source\n")
    _write(case.source / "two" / "job.log", b"second source\n")
    result = case.server.remote_collect_gaussian_outputs(
        _arguments(case, ["one/job.log", "two/job.log"], recursive=False)
    )
    assert _files(case.destination) == {}, result
    _assert_not_published(result)


def test_local_gaussian_deduplicates_one_source_matched_by_multiple_patterns(collection_case):
    case = collection_case
    _write(case.source / "job.log", b"one Gaussian source\n")
    result = case.server.remote_collect_gaussian_outputs(_arguments(case, ["*.log", "job.log"]))
    assert result["status"] == "ok", result
    assert len(result["artifacts"]) == 1
    assert result["artifacts"][0]["relative_source"] == "job.log"
    assert (case.destination / "job.log").read_bytes() == b"one Gaussian source\n"


@pytest.mark.parametrize("engine", ["vasp", "gaussian"])
@pytest.mark.parametrize("stale_target", [False, True])
def test_missing_local_source_cannot_be_replaced_by_an_old_destination(
    collection_case, engine, stale_target
):
    case = collection_case
    name = "OUTCAR" if engine == "vasp" else "job.log"
    if stale_target:
        _write(case.destination / name, b"old unrelated output\n")
    before = _files(case.destination)
    handler = (
        case.server.remote_collect_vasp_artifacts
        if engine == "vasp"
        else case.server.remote_collect_gaussian_outputs
    )
    result = handler(_arguments(case, [name]))
    observed = _files(case.destination)
    diagnostic = observed.pop("gaussian_collect_manifest.json", None)
    assert observed == before, result
    assert str(result["status"]).lower() not in {"ok", "completed", "collected"}, result
    assert all(
        not item.get("exists") and not item.get("sha256") for item in result.get("artifacts", [])
    )
    if diagnostic is not None:
        saved = json.loads(diagnostic[0])
        assert all(not item.get("exists") for item in saved.get("artifacts", []))


def test_local_vasp_keeps_optional_missing_outputs_explicit_without_blocking_existing_sources(
    collection_case,
):
    case = collection_case
    _write(case.source / "OUTCAR", b"current OUTCAR\n")
    result = case.server.remote_collect_vasp_artifacts(_arguments(case, ["OUTCAR", "OSZICAR"]))
    assert result["status"] == "ok", result
    artifacts = {item["name"]: item for item in result["artifacts"]}
    assert artifacts["OUTCAR"]["exists"]
    assert artifacts["OUTCAR"]["sha256"] == sha256(b"current OUTCAR\n").hexdigest()
    assert not artifacts["OSZICAR"]["exists"]
    assert artifacts["OSZICAR"]["sha256"] is None
    assert not (case.destination / "OSZICAR").exists()


def test_hash_wrapper_does_not_adopt_a_stale_path_marked_missing_by_the_collector(
    collection_case, monkeypatch
):
    case = collection_case
    output = _write(case.destination / "OUTCAR", b"unrelated previous OUTCAR\n")
    before = _files(case.destination)
    monkeypatch.setattr(
        case.server,
        "remote_collect_vasp_artifacts",
        lambda arguments: {
            "status": "ok",
            "artifacts": [{"name": "OUTCAR", "path": str(output), "exists": False, "sha256": None}],
        },
    )
    result = case.server.transfer_collect_task_artifacts_with_hash(
        {
            "backend": "local",
            "source_dir": str(case.source),
            "local_dir": str(case.destination),
            "artifact_names": ["OUTCAR"],
        }
    )
    assert _files(case.destination) == before, result
    _assert_not_published(result)


@pytest.mark.parametrize("engine", ["vasp", "gaussian"])
def test_local_collection_exclusive_leaf_creation_preserves_a_concurrent_user_file(
    collection_case, monkeypatch, engine
):
    case = collection_case
    name = "OUTCAR" if engine == "vasp" else "job.log"
    _write(case.source / name, b"new collected bytes\n")
    target = case.destination / name
    open_file = builtins.open
    appeared = []

    def racing_open(path, mode="r", *args, **kwargs):
        if (
            isinstance(path, (str, os.PathLike))
            and Path(path) == target
            and "x" in mode
            and not appeared
        ):
            with open_file(path, "xb") as handle:
                handle.write(b"concurrent user output\n")
            appeared.append((target.read_bytes(), target.stat().st_mtime_ns))
        return open_file(path, mode, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", racing_open)
    handler = (
        case.server.remote_collect_vasp_artifacts
        if engine == "vasp"
        else case.server.remote_collect_gaussian_outputs
    )
    result = handler(_arguments(case, [name]))
    assert appeared, "local collection did not use exclusive leaf creation"
    assert (target.read_bytes(), target.stat().st_mtime_ns) == appeared[0]
    _assert_not_published(result)


@pytest.mark.parametrize("engine", ["gaussian", "hash_wrapper"])
def test_local_manifest_publication_race_preserves_the_concurrent_manifest(
    collection_case, monkeypatch, engine
):
    case = collection_case
    name = "job.log" if engine == "gaussian" else "OUTCAR"
    manifest_name = (
        "gaussian_collect_manifest.json" if engine == "gaussian" else "artifact_manifest.json"
    )
    _write(case.source / name, b"new collected output\n")
    manifest = case.destination / manifest_name
    link = os.link
    appeared = []

    def racing_link(source, destination, *args, **kwargs):
        if Path(destination) == manifest and not appeared:
            with manifest.open("xb") as handle:
                handle.write(b"concurrent user manifest\n")
            appeared.append((manifest.read_bytes(), manifest.stat().st_mtime_ns))
        return link(source, destination, *args, **kwargs)

    monkeypatch.setattr(os, "link", racing_link)
    if engine == "gaussian":
        result = case.server.remote_collect_gaussian_outputs(_arguments(case, [name]))
    else:
        result = case.server.transfer_collect_task_artifacts_with_hash(
            {
                "backend": "local",
                "source_dir": str(case.source),
                "local_dir": str(case.destination),
                "artifact_names": [name],
            }
        )
    assert appeared, "manifest did not reach exclusive publication"
    assert (manifest.read_bytes(), manifest.stat().st_mtime_ns) == appeared[0]
    assert not list(case.destination.glob(".chem-publish-*"))
    _assert_not_published(result)


@pytest.mark.parametrize("names_form", ["omitted", "empty", "windows_separator"])
def test_hash_wrapper_checks_effective_vasp_names_before_delegating_collection(
    collection_case, monkeypatch, names_form
):
    case = collection_case
    relative = "nested/OUTCAR" if names_form == "windows_separator" else "OUTCAR"
    _write(case.source / relative, b"current source output\n")
    calls = []

    def collect(arguments):
        calls.append(arguments)
        return {"status": "BLOCK", "blockers": ["collection_should_not_have_started"]}

    monkeypatch.setattr(case.server, "remote_collect_vasp_artifacts", collect)
    arguments = {
        "backend": "local",
        "source_dir": str(case.source),
        "local_dir": str(case.destination),
        "manifest_path": str(case.destination / relative),
    }
    if names_form == "empty":
        arguments["artifact_names"] = []
    elif names_form == "windows_separator":
        arguments["artifact_names"] = [r"nested\OUTCAR"]
    before = _files(case.destination)
    result = case.server.transfer_collect_task_artifacts_with_hash(arguments)
    assert calls == [], result
    assert _files(case.destination) == before, result
    _assert_not_published(result)


@pytest.mark.parametrize("relation", ["manifest_inside_artifact", "artifact_inside_manifest"])
def test_hash_wrapper_rejects_manifest_and_artifact_ancestor_collisions_before_collection(
    collection_case, monkeypatch, relation
):
    case = collection_case
    _write(case.source / "bundle" / "OUTCAR", b"source output\n")
    calls = []

    def collect(arguments):
        calls.append(arguments)
        return {"status": "BLOCK", "blockers": ["collection_should_not_have_started"]}

    monkeypatch.setattr(case.server, "remote_collect_vasp_artifacts", collect)
    name = "bundle" if relation == "manifest_inside_artifact" else "bundle/OUTCAR"
    manifest = (
        case.destination / "bundle" / "manifest.json"
        if relation == "manifest_inside_artifact"
        else case.destination / "bundle"
    )
    result = case.server.transfer_collect_task_artifacts_with_hash(
        {
            "backend": "local",
            "source_dir": str(case.source),
            "local_dir": str(case.destination),
            "artifact_names": [name],
            "manifest_path": str(manifest),
        }
    )
    assert calls == [], result
    assert _files(case.destination) == {}, result
    _assert_not_published(result)


def test_local_vasp_rejects_a_symlink_source_without_reading_outside_the_source_root(
    collection_case, tmp_path
):
    case = collection_case
    outside = _write(tmp_path / "outside.txt", b"user-owned outside bytes\n")
    before = outside.read_bytes(), outside.stat().st_mtime_ns
    linked = case.source / "OUTCAR"
    linked.symlink_to(outside)
    result = case.server.remote_collect_vasp_artifacts(_arguments(case, ["OUTCAR"]))
    assert linked.is_symlink()
    assert (outside.read_bytes(), outside.stat().st_mtime_ns) == before
    assert _files(case.destination) == {}, result
    _assert_not_published(result)


def test_local_gaussian_preserves_a_symlink_target_and_the_external_user_file(
    collection_case, tmp_path
):
    case = collection_case
    _write(case.source / "job.log", b"new Gaussian output\n")
    outside = _write(tmp_path / "outside.txt", b"user-owned outside bytes\n")
    before = outside.read_bytes(), outside.stat().st_mtime_ns
    target = case.destination / "job.log"
    target.symlink_to(outside)
    link_before = target.lstat()
    result = case.server.remote_collect_gaussian_outputs(_arguments(case, ["job.log"]))
    assert target.is_symlink()
    assert target.lstat().st_ino == link_before.st_ino
    assert target.lstat().st_mtime_ns == link_before.st_mtime_ns
    assert (outside.read_bytes(), outside.stat().st_mtime_ns) == before
    _assert_not_published(result)


def test_hash_wrapper_preserves_a_dangling_manifest_link_before_collection(
    collection_case, monkeypatch, tmp_path
):
    case = collection_case
    _write(case.source / "OUTCAR", b"current output\n")
    missing = tmp_path / "absent-user-manifest.json"
    manifest = case.destination / "artifact_manifest.json"
    manifest.symlink_to(missing)
    link_before = manifest.lstat()
    calls = []

    def collect(arguments):
        calls.append(arguments)
        return {"status": "BLOCK", "blockers": ["collection_should_not_have_started"]}

    monkeypatch.setattr(case.server, "remote_collect_vasp_artifacts", collect)
    result = case.server.transfer_collect_task_artifacts_with_hash(
        {
            "backend": "local",
            "source_dir": str(case.source),
            "local_dir": str(case.destination),
            "artifact_names": ["OUTCAR"],
        }
    )
    assert calls == [], result
    assert manifest.is_symlink() and not missing.exists()
    assert manifest.lstat().st_ino == link_before.st_ino
    assert manifest.lstat().st_mtime_ns == link_before.st_mtime_ns
    assert not (case.destination / "OUTCAR").exists()
    _assert_not_published(result)
