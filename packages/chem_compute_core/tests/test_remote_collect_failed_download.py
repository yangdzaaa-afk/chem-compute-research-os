"""A failed transfer cannot publish stale local archives or overwrite user results."""

import io
import tarfile
from hashlib import sha256
from pathlib import Path

import pytest
from _mcp_router_helpers import load_chem_mcp_server, load_mcp_module


def _archive(path, members):
    with tarfile.open(path, "w:gz") as handle:
        for name, content in members.items():
            item = tarfile.TarInfo(name)
            item.size = len(content)
            handle.addfile(item, io.BytesIO(content))


def _files(directory):
    return {
        str(path.relative_to(directory)): (path.read_bytes(), path.stat().st_mtime_ns)
        for path in directory.rglob("*")
        if path.is_file()
    }


@pytest.fixture(params=("vasp", "gaussian"))
def collector_case(request, tmp_path, monkeypatch):
    server = load_chem_mcp_server()
    engine = request.param
    remote = "/synthetic/collection"
    directory = tmp_path / "user-results"
    directory.mkdir()
    filename = "OUTCAR" if engine == "vasp" else "job.log"
    filename_holder = {"value": filename}
    archive = directory / f"remote_{engine}_artifacts.tgz"
    manifest = directory / "gaussian_collect_manifest.json"
    output = directory / filename
    output.write_bytes(b"user-owned output from a different successful run\n")
    calls = []
    transfers = []
    authorization = {
        "status": "authorized",
        "target": "synthetic.invalid",
        "requested_paths": [remote],
        "path_scopes": [remote],
        "artifact_request": [filename],
    }
    monkeypatch.setattr(load_mcp_module('mcp_vasp_archive_collection'), "validate_remote_authorization", lambda *a, **kw: authorization)
    monkeypatch.setattr(load_mcp_module('mcp_archive_collection'), "admit_remote_mutation", lambda *a, **kw: (None, authorization))
    monkeypatch.setattr(load_mcp_module('mcp_transfer'), "admit_remote_mutation", lambda *a, **kw: (None, authorization))
    monkeypatch.setattr(load_mcp_module('mcp_vasp_archive_collection'), "admit_remote_mutation", lambda *a, **kw: (None, authorization))
    monkeypatch.setattr("mcp_archive_collection.admit_remote_mutation", lambda *a, **kw: (None, authorization))
    monkeypatch.setattr(
        load_mcp_module('mcp_artifact_collection'),
        "resolve_remote_transfer_source",
        lambda target, path, **kw: {"status": "completed", "path": path},
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_transfer'),
        "resolve_remote_transfer_source",
        lambda target, path, **kw: {"status": "completed", "path": path},
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_vasp_archive_collection'),
        "resolve_remote_transfer_source",
        lambda target, path, **kw: {"status": "completed", "path": path},
    )

    def run_remote(**kwargs):
        calls.append(kwargs)
        tool = kwargs["tool_id"]
        if tool in {"remote-list-vasp-artifacts", "remote-list-gaussian-artifacts"}:
            return {"status": "completed", "stdout": filename_holder["value"] + "\n"}
        if tool == "remote-pack-vasp-artifacts":
            return {
                "status": "completed",
                "stdout": remote + "/.chem_compute_vasp_artifacts.ABC123\n",
            }
        assert tool == "remote-cleanup-vasp-artifact-archive", tool
        return {"status": "completed", "stdout": ""}

    monkeypatch.setattr(load_mcp_module('mcp_artifact_collection'), "run_remote_process", run_remote)
    monkeypatch.setattr(load_mcp_module('mcp_transfer_ports'), "run_remote_process", run_remote)
    monkeypatch.setattr(load_mcp_module('mcp_vasp_archive_collection'), "run_remote_process", run_remote)
    monkeypatch.setattr(load_mcp_module('mcp_artifact_collection'), "remote_pack", lambda *a, **kw: {"status": "completed"})
    arguments = {
        "backend": "remote",
        "target": "synthetic.invalid",
        "remote_workdir": remote,
        "local_dir": str(directory),
        "artifact_names": [filename],
        "dry_run": False,
        "timeout_seconds": 1,
    }
    handler = (
        server.remote_collect_vasp_artifacts
        if engine == "vasp"
        else server.remote_collect_gaussian_outputs
    )
    return {
        "server": server,
        "engine": engine,
        "directory": directory,
        "filename": filename,
        "filename_holder": filename_holder,
        "archive": archive,
        "manifest": manifest,
        "output": output,
        "calls": calls,
        "transfers": transfers,
        "arguments": arguments,
        "handler": handler,
    }


def _transfer(c, monkeypatch, status, *, downloaded=None):
    def get(arguments):
        c["transfers"].append(arguments)
        assert Path(arguments["local_path"]) == c["archive"]
        if downloaded is not None:
            _archive(c["archive"], {c["filename"]: downloaded})
        return {
            "status": status,
            "blockers": ["synthetic transfer failed"] if status != "completed" else [],
        }

    monkeypatch.setattr(load_mcp_module(c["handler"].__module__), "remote_transfer_get", get)


def _assert_no_publication(c, result):
    assert str(result["status"]).lower() not in {"ok", "completed", "collected"}, result
    assert not result.get("artifacts"), result
    assert not result.get("output_refs"), result
    assert len(c["transfers"]) == 1
    if c["engine"] == "vasp":
        assert result["cleanup_result"]["status"] == "completed"
        assert [call["tool_id"] for call in c["calls"]] == [
            "remote-list-vasp-artifacts",
            "remote-pack-vasp-artifacts",
            "remote-cleanup-vasp-artifact-archive",
        ]


@pytest.mark.parametrize("status", ["failed", "BLOCK"])
@pytest.mark.parametrize("stale_archive", [False, True])
def test_failed_download_preserves_existing_outputs_and_manifest(
    collector_case, monkeypatch, status, stale_archive
):
    c = collector_case
    if status == "failed":
        c["manifest"].write_bytes(b'{"user_owned_manifest": true}\n')
    if stale_archive:
        _archive(
            c["archive"],
            {
                c["filename"]: b"stale archive would overwrite the user output\n",
                "archive-only.txt": b"stale archive would publish this unrelated file\n",
            },
        )
    _transfer(c, monkeypatch, status)
    before = _files(c["directory"])
    result = c["handler"](c["arguments"])
    assert _files(c["directory"]) == before, result
    assert result["get_result"] == {
        "status": status,
        "blockers": ["synthetic transfer failed"],
    }
    _assert_no_publication(c, result)


def test_completed_download_without_archive_is_not_a_successful_collection(
    collector_case, monkeypatch
):
    c = collector_case
    c["manifest"].write_bytes(b'{"user_owned_manifest": true}\n')
    assert not c["archive"].exists()
    _transfer(c, monkeypatch, "completed")
    before = _files(c["directory"])
    result = c["handler"](c["arguments"])
    assert _files(c["directory"]) == before, result
    assert result["get_result"] == {"status": "completed", "blockers": []}
    _assert_no_publication(c, result)


def test_successful_download_still_extracts_actual_archive_and_reports_content(
    collector_case, monkeypatch
):
    c = collector_case
    c["output"].unlink()
    content = b"successfully downloaded current output\n"
    _transfer(c, monkeypatch, "completed", downloaded=content)
    result = c["handler"](c["arguments"])
    assert result["status"] == "ok", result
    assert c["output"].read_bytes() == content
    assert len(result["artifacts"]) == 1
    artifact = result["artifacts"][0]
    assert artifact["exists"] and artifact["path"] == str(c["output"])
    assert artifact["sha256"] == sha256(content).hexdigest()
    assert len(c["transfers"]) == 1
    if c["engine"] == "vasp":
        assert c["calls"][-1]["tool_id"] == "remote-cleanup-vasp-artifact-archive"
    else:
        assert c["manifest"].is_file()
        assert result["output_refs"] == [str(c["manifest"])]


@pytest.mark.parametrize("name", ["POSCAR", "CONTCAR"])
def test_remote_vasp_structure_archive_extracts_with_vesta_extension(
    collector_case, monkeypatch, name
):
    c = collector_case
    if c["engine"] != "vasp":
        pytest.skip("VASP collection only")
    c["filename"] = name
    c["filename_holder"]["value"] = name
    c["output"] = c["directory"] / f"{name}.vasp"
    c["arguments"]["artifact_names"] = [name]
    content = b"downloaded VASP structure\n"
    _transfer(c, monkeypatch, "completed", downloaded=content)

    result = c["handler"](c["arguments"])

    assert result["status"] == "ok", result
    assert c["output"].read_bytes() == content
    assert not (c["directory"] / name).exists()
    assert result["artifacts"][0]["path"] == str(c["output"])
