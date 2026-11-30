"""The facade carries geometry only from the verified parser snapshot."""

import hashlib

from _mcp_router_helpers import load_mcp_module

XYZ = "2\nObserved\nH 0 0 0\nH 0 0 0.74\n"


def test_gaussian_snapshot_carries_geometry_and_original_log_hash(tmp_path, monkeypatch):
    path = tmp_path / "hydrogen.log"
    path.write_text("original log")

    def parse(**kwargs):
        assert kwargs["arguments"]["use_cclib"] is True
        return {"result": {"status": "ok", "parsed": {"cclib": {"geometry_xyz": XYZ}}}}

    monkeypatch.setattr(load_mcp_module('mcp_project_analysis_ports'), "lifecycle_delegate_tool", parse)
    result = load_mcp_module('mcp_project_analysis_ports')._project_facade_gaussian_parse_snapshot(
        path, parser_tool="gaussian_parse_log_summary"
    )
    binding = result["output_binding"]
    assert binding["visualization_structures"][0]["data"] == XYZ
    assert binding["visualization_structures"][0]["source_name"] == path.name
    assert (
        binding["output_identity"][path.name]["sha256"]
        == hashlib.sha256(path.read_bytes()).hexdigest()
    )


def test_vasp_geometry_comes_from_collected_snapshot_not_leftovers(tmp_path, monkeypatch):
    contcar = tmp_path / "CONTCAR"
    contcar.write_text("Si\n1\n1 0 0\n0 1 0\n0 0 1\nSi\n1\nDirect\n0 0 0\n")
    outcar = tmp_path / "OUTCAR"
    outcar.write_text("collected")
    monkeypatch.setattr(
        load_mcp_module('mcp_vasp_parse'), "_project_facade_vasp_parse_snapshot", lambda *a, **k: {"status": "ok"}
    )
    options = dict(
        project_root=tmp_path,
        task_id="si",
        workdir=tmp_path,
        output_dir=tmp_path,
        backend="local",
        execute_requested=False,
    )
    local = load_mcp_module('mcp_project_analysis_ports')._project_facade_vasp_parse_local_outputs({}, **options)
    assert local["visualization_structures"][0]["data"] == contcar.read_text()
    collected = load_mcp_module('mcp_project_analysis_ports')._project_facade_vasp_parse_local_outputs(
        {},
        collection={
            "collection_status": "completed",
            "artifacts": [
                {
                    "name": "OUTCAR",
                    "local_path": str(outcar),
                    "local_sha256": hashlib.sha256(outcar.read_bytes()).hexdigest(),
                    "size": outcar.stat().st_size,
                }
            ],
        },
        **options,
    )
    assert not collected.get("visualization_structures")
