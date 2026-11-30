"""Source-backed local VASP input publication; no engine or remote execution."""

from __future__ import annotations

import errno
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from _mcp_router_helpers import load_mcp_module
from _mcp_test_helpers import (
    call_mcp_tool,
    import_vasp_server,
    initialize_mcp,
    start_mcp_server,
    write_adsorption_vasp_input_set,
)

compiler = load_mcp_module("servers.vasp_input_compiler")


@pytest.fixture
def inputs(tmp_path, monkeypatch):
    source = tmp_path / "source"
    write_adsorption_vasp_input_set(source)
    monkeypatch.setenv("CHEM_COMPUTE_PROJECT_ROOT", str(tmp_path))
    return {
        "project_root": str(tmp_path),
        "workdir": str(tmp_path / "task"),
        "task_family": "static",
        "poscar_path": str(source / "POSCAR"),
        "potcar_path": str(source / "POTCAR"),
        "parameter_reasons": {
            name: f"测试夹具显式说明 {name} 的输入依据。"
            for name in ("ENCUT", "EDIFF", "ISMEAR", "SIGMA", "NSW", "LCHARG", "LWAVE")
        },
        "write": True,
    }


def _files(workdir):
    return {p.name: p.read_bytes() for p in Path(workdir).iterdir() if p.is_file()}


def _stats(workdir):
    return {p.name: (p.stat().st_ino, p.stat().st_mtime_ns) for p in Path(workdir).iterdir()}


def test_direct_retry_preserves_complete_input_bytes_and_metadata(inputs):
    vasp = import_vasp_server()
    first = vasp.vasp_input_bundle_compile(inputs)
    before, stats = _files(inputs["workdir"]), _stats(inputs["workdir"])
    second = vasp.vasp_input_bundle_compile(inputs)
    assert second["status"] == "compiled"
    assert _files(inputs["workdir"]) == before
    assert _stats(inputs["workdir"]) == stats
    assert second["submit_handoff"] == first["submit_handoff"]
    assert second["publication"]["written_files"] == []
    assert set(second["publication"]["reused_files"]) == set(before)
    assert (
        second["submit_handoff"]["input_bundle_summary"]["potcar_summary"]["content_preview"]
        is None
    )


def test_input_bundle_falls_back_to_exclusive_creation_without_hard_links(inputs, monkeypatch):
    vasp = import_vasp_server()

    def no_hard_links(path, raw):
        raise OSError(errno.ENOTSUP, "hard links are not supported by this filesystem")

    monkeypatch.setattr(compiler, "publish_new_bytes", no_hard_links)
    result = vasp.vasp_input_bundle_compile(inputs)

    assert result["status"] == "compiled"
    assert result["publication"]["publication_mode"] == "exclusive_create"
    assert set(result["publication"]["written_files"]) == {
        "INCAR",
        "KPOINTS",
        "runbook.md",
        "POSCAR",
        "POTCAR",
    }
    assert all((Path(inputs["workdir"]) / name).is_file() for name in result["publication"]["written_files"])


@pytest.mark.parametrize("conflict", ["INCAR", "KPOINTS", "runbook.md", "POSCAR", "POTCAR"])
def test_any_known_conflict_blocks_before_creating_other_inputs(inputs, conflict):
    vasp = import_vasp_server()
    workdir = Path(inputs["workdir"])
    workdir.mkdir()
    (workdir / conflict).write_bytes(b"preserve this unrelated content\n")
    before, stats = _files(workdir), _stats(workdir)
    result = vasp.vasp_input_bundle_compile(inputs)
    assert result["status"] == "BLOCK"
    assert result["blockers"] == ["local_output_exists"]
    assert "submit_handoff" not in result
    assert _files(workdir) == before
    assert _stats(workdir) == stats


@pytest.mark.parametrize("position", range(5))
def test_partial_publication_can_resume_without_rewriting_completed_inputs(
    inputs, monkeypatch, position
):
    vasp = import_vasp_server()
    publish = compiler.publish_new_bytes
    calls = []

    def interrupted(path, raw):
        if len(calls) == position:
            raise OSError("synthetic process interruption before publication")
        calls.append(path.name)
        return publish(path, raw)

    monkeypatch.setattr(compiler, "publish_new_bytes", interrupted)
    with pytest.raises(OSError, match="synthetic process interruption"):
        vasp.vasp_input_bundle_compile(inputs)
    assert not calls or len(_files(inputs["workdir"])) == position
    before = _files(inputs["workdir"]) if calls else {}
    stats = _stats(inputs["workdir"]) if calls else {}
    monkeypatch.setattr(compiler, "publish_new_bytes", publish)
    result = vasp.vasp_input_bundle_compile(inputs)
    assert result["status"] == "compiled"
    assert set(result["publication"]["reused_files"]) == set(before)
    assert len(result["publication"]["written_files"]) == 5 - position
    assert all(_files(inputs["workdir"])[name] == raw for name, raw in before.items())
    assert all(_stats(inputs["workdir"])[name] == value for name, value in stats.items())


def test_cleanup_failure_after_complete_publication_is_recoverable(inputs, monkeypatch):
    vasp = import_vasp_server()
    publish = compiler.publish_new_bytes

    def interrupted(path, raw):
        publish(path, raw)
        raise OSError("synthetic cleanup failure after link")

    monkeypatch.setattr(compiler, "publish_new_bytes", interrupted)
    with pytest.raises(OSError, match="synthetic cleanup failure"):
        vasp.vasp_input_bundle_compile(inputs)
    before, stats = _files(inputs["workdir"]), _stats(inputs["workdir"])
    monkeypatch.setattr(compiler, "publish_new_bytes", publish)
    result = vasp.vasp_input_bundle_compile(inputs)
    assert result["status"] == "compiled"
    assert set(result["publication"]["reused_files"]) == set(before)
    assert all(_stats(inputs["workdir"])[name] == value for name, value in stats.items())


@pytest.mark.parametrize("same_content", [False, True])
def test_file_created_after_preflight_is_never_truncated(inputs, monkeypatch, same_content):
    vasp = import_vasp_server()
    publish = compiler.publish_new_bytes
    raced = []

    def competing_write(path, raw):
        if not raced:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw if same_content else b"concurrent writer must survive\n")
            raced.append((path, path.read_bytes(), path.stat().st_ino))
        return publish(path, raw)

    monkeypatch.setattr(compiler, "publish_new_bytes", competing_write)
    result = vasp.vasp_input_bundle_compile(inputs)
    path, raw, inode = raced[0]
    assert path.read_bytes() == raw
    assert path.stat().st_ino == inode
    assert result["status"] == ("compiled" if same_content else "BLOCK")
    if same_content:
        assert path.name in result["publication"]["reused_files"]
    else:
        assert "submit_handoff" not in result
        assert set(_files(inputs["workdir"])) == {path.name}


def test_same_request_concurrent_publication_is_reusable(inputs):
    vasp = import_vasp_server()
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: vasp.vasp_input_bundle_compile(inputs), range(4)))
    assert all(r["status"] == "compiled" for r in results)
    assert all(r["submit_handoff"] == results[0]["submit_handoff"] for r in results)
    assert set(_files(inputs["workdir"])) == {"INCAR", "KPOINTS", "runbook.md", "POSCAR", "POTCAR"}


@pytest.mark.parametrize("target", ["INCAR", "KPOINTS", "runbook.md", "POSCAR", "POTCAR"])
@pytest.mark.parametrize("kind", ["directory", "symlink", "dangling_symlink"])
def test_unsafe_target_blocks_without_touching_existing_content(inputs, target, kind):
    vasp = import_vasp_server()
    workdir = Path(inputs["workdir"])
    workdir.mkdir()
    sentinel = workdir.parent / "sentinel"
    sentinel.write_bytes(b"untouched sentinel\n")
    path = workdir / target
    if kind == "directory":
        path.mkdir()
    else:
        path.symlink_to(sentinel if kind == "symlink" else sentinel.with_name("absent"))
    result = vasp.vasp_input_bundle_compile(inputs)
    assert result["status"] == "BLOCK"
    assert "submit_handoff" not in result
    assert {p.name for p in workdir.iterdir()} == {target}
    assert sentinel.read_bytes() == b"untouched sentinel\n"


def test_preview_remains_read_only_even_with_conflicting_files(inputs):
    vasp = import_vasp_server()
    workdir = Path(inputs["workdir"])
    assert vasp.vasp_input_bundle_compile({**inputs, "write": False})["status"] == "preview"
    assert not workdir.exists()
    workdir.mkdir()
    (workdir / "INCAR").write_bytes(b"unrelated existing parameters\n")
    before = _files(workdir)
    assert vasp.vasp_input_bundle_compile({**inputs, "write": False})["status"] == "preview"
    assert _files(workdir) == before


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
def test_daily_router_allows_identical_retry_without_research_authority(inputs, monkeypatch, mode):
    from _mcp_router_helpers import load_chem_mcp_server

    server = load_chem_mcp_server()
    monkeypatch.setattr(
        load_mcp_module('mcp_invocation'), "_ensure_controlled_authority", lambda *a: pytest.fail("research gate")
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_router_call'), "_ensure_controlled_authority", lambda *a: pytest.fail("research gate")
    )

    def call():
        outcome = server.chem_compute_call_tool(
            {
                "server": "vasp",
                "tool": "vasp_input_bundle_compile",
                "arguments": inputs,
                "execution_mode": mode,
            }
        )
        assert outcome["result_status"] == "ok", outcome
        assert outcome["result"]["status"] == "compiled", outcome
        return outcome["result"]

    first = call()
    stats = _stats(inputs["workdir"])
    second = call()
    assert second["submit_handoff"] == first["submit_handoff"]
    assert _stats(inputs["workdir"]) == stats
    assert second["publication"]["written_files"] == []


def test_new_source_process_resumes_partial_input_bundle(inputs, monkeypatch):
    vasp = import_vasp_server()
    publish = compiler.publish_new_bytes

    def interrupted(path, raw):
        if path.name == "POSCAR":
            raise OSError("synthetic process interruption")
        return publish(path, raw)

    monkeypatch.setattr(compiler, "publish_new_bytes", interrupted)
    with pytest.raises(OSError, match="synthetic process interruption"):
        vasp.vasp_input_bundle_compile(inputs)
    stats = _stats(inputs["workdir"])
    for _ in range(2):
        process = start_mcp_server("vasp")
        try:
            initialize_mcp(process)
            result = call_mcp_tool(process, "vasp_input_bundle_compile", inputs)
            assert result["status"] == "compiled", result
            assert all(_stats(inputs["workdir"])[name] == value for name, value in stats.items())
            stats = _stats(inputs["workdir"])
            assert result["submit_handoff"]["input_bundle_gate_status"] == "PASS"
            assert (
                result["submit_handoff"]["input_bundle_summary"]["materialization_preflight"][
                    "final_input_approved"
                ]
                is False
            )
        finally:
            process.kill()
            process.wait(timeout=10)


def test_conflicting_requests_cannot_publish_a_mixed_bundle(inputs):
    vasp = import_vasp_server()
    requests = [
        {**inputs, "incar_overrides": {"ENCUT": encut}, "kpoints": mesh}
        for encut, mesh in [(400, [2, 2, 1]), (500, [3, 3, 1])]
    ]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(vasp.vasp_input_bundle_compile, requests))
    assert sorted(r["status"] for r in results) == ["BLOCK", "compiled"]
    winner = next(r for r in results if r["status"] == "compiled")
    workdir = Path(inputs["workdir"])
    assert (workdir / "INCAR").read_text() == winner["files"]["INCAR"]["content"]
    assert (workdir / "KPOINTS").read_text() == winner["files"]["KPOINTS"]["content"]


def test_written_potcar_check_uses_published_snapshot_not_later_source(inputs, monkeypatch):
    vasp = import_vasp_server()
    publish = compiler.publish_new_bytes
    source = Path(inputs["potcar_path"])
    expected = source.read_bytes()

    def source_changes(path, raw):
        if path.name == "POTCAR":
            source.write_bytes(b"unrelated newer source\n")
        return publish(path, raw)

    monkeypatch.setattr(compiler, "publish_new_bytes", source_changes)
    result = vasp.vasp_input_bundle_compile(inputs)
    assert result["status"] == "compiled"
    assert (Path(inputs["workdir"]) / "POTCAR").read_bytes() == expected
    assert result["potcar_order"]["status"] == "ok"
    assert result["submit_handoff"]["input_bundle_gate_status"] == "PASS"
    # A later retry uses the current request sources and must refuse the drift.
    assert vasp.vasp_input_bundle_compile(inputs)["status"] == "BLOCK"


@pytest.mark.parametrize("source_name", ["poscar_path", "potcar_path"])
def test_linked_source_is_rejected_before_any_write(inputs, source_name):
    vasp = import_vasp_server()
    source = Path(inputs[source_name])
    alias = source.with_suffix(".link")
    alias.symlink_to(source)
    result = vasp.vasp_input_bundle_compile({**inputs, source_name: str(alias)})
    assert result["status"] == "BLOCK"
    assert not Path(inputs["workdir"]).exists()


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
def test_daily_router_rejects_workdir_alias_even_within_project(inputs, mode):
    from _mcp_router_helpers import load_chem_mcp_server

    actual = Path(inputs["project_root"]) / "actual"
    actual.mkdir()
    alias = actual.with_name("alias")
    alias.symlink_to(actual, target_is_directory=True)
    result = load_chem_mcp_server().chem_compute_call_tool(
        {
            "server": "vasp",
            "tool": "vasp_input_bundle_compile",
            "arguments": {**inputs, "workdir": str(alias)},
            "execution_mode": mode,
        }
    )
    assert result["result"]["status"] == "BLOCK", result
    assert list(actual.iterdir()) == []


def test_change_during_publication_cannot_emit_success_handoff(inputs, monkeypatch):
    vasp = import_vasp_server()
    publish = compiler.publish_new_bytes

    def changed(path, raw):
        published = publish(path, raw)
        if path.name == "POTCAR":
            (path.parent / "INCAR").write_bytes(b"external modification\n")
        return published

    monkeypatch.setattr(compiler, "publish_new_bytes", changed)
    result = vasp.vasp_input_bundle_compile(inputs)
    assert result["status"] == "BLOCK"
    assert "submit_handoff" not in result
    assert (Path(inputs["workdir"]) / "INCAR").read_bytes() == b"external modification\n"


@pytest.mark.parametrize("source_name", ["poscar_path", "potcar_path"])
def test_missing_explicit_source_cannot_silently_reuse_old_target(inputs, source_name):
    vasp = import_vasp_server()
    assert vasp.vasp_input_bundle_compile(inputs)["status"] == "compiled"
    before, stats = _files(inputs["workdir"]), _stats(inputs["workdir"])
    missing = str(Path(inputs[source_name]).with_suffix(".missing"))
    with pytest.raises(FileNotFoundError, match="VASP input source missing"):
        vasp.vasp_input_bundle_compile({**inputs, source_name: missing})
    assert _files(inputs["workdir"]) == before
    assert _stats(inputs["workdir"]) == stats


def test_existing_in_place_structure_sources_are_preserved(inputs):
    vasp = import_vasp_server()
    workdir = Path(inputs["workdir"])
    write_adsorption_vasp_input_set(workdir)
    # Keep only geometry and potentials, as supplied by a structure-preparation step.
    for name in ("INCAR", "KPOINTS"):
        (workdir / name).unlink()
    stats = _stats(workdir)
    request = {
        key: value for key, value in inputs.items() if key not in ("poscar_path", "potcar_path")
    }
    result = vasp.vasp_input_bundle_compile(request)
    assert result["status"] == "compiled"
    assert all(_stats(workdir)[name] == value for name, value in stats.items())
    assert set(result["publication"]["reused_files"]) == {"POSCAR", "POTCAR"}


def test_unrelated_outputs_and_unknown_staging_are_preserved(inputs):
    vasp = import_vasp_server()
    workdir = Path(inputs["workdir"])
    workdir.mkdir()
    preserved = {"OUTCAR": b"old result\n", ".chem-publish-unknown.tmp": b"unknown staging\n"}
    for name, raw in preserved.items():
        (workdir / name).write_bytes(raw)
    stats = _stats(workdir)
    result = vasp.vasp_input_bundle_compile(inputs)
    assert result["status"] == "compiled"
    assert all((workdir / name).read_bytes() == raw for name, raw in preserved.items())
    assert all(_stats(workdir)[name] == value for name, value in stats.items())
