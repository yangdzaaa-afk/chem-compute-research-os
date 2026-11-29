from __future__ import annotations

from pathlib import Path

from tools.mcp.runtime_parity import compare_runtime_files, file_hashes, runtime_content_sha256


def test_source_wrapper_catalog_matches_all_server_choices(monkeypatch) -> None:
    root = Path(__file__).parents[3]
    monkeypatch.syspath_prepend(str(root / "tools" / "mcp"))
    from chem_mcp_server import SERVER_CHOICES

    wrapper_root = Path(__file__).parents[3] / "tools" / "mcp" / "wrappers"
    wrapper_names = {
        path.stem.removeprefix("chem-").removesuffix("-mcp")
        for path in wrapper_root.glob("chem-*-mcp.ps1")
    }
    assert wrapper_names == set(SERVER_CHOICES)


def test_server_version_includes_source_commit(monkeypatch) -> None:
    root = Path(__file__).parents[3]
    monkeypatch.syspath_prepend(str(root / "tools" / "mcp"))
    from chem_mcp_server import runtime_server_version

    monkeypatch.setenv("CHEM_COMPUTE_SOURCE_COMMIT", "abcdef0123456789")
    assert runtime_server_version() == "0.1.0+abcdef012345"


def test_server_version_falls_back_to_runtime_bytes(monkeypatch) -> None:
    root = Path(__file__).parents[3]
    monkeypatch.syspath_prepend(str(root / "tools" / "mcp"))
    from chem_mcp_server import runtime_server_version

    monkeypatch.delenv("CHEM_COMPUTE_SOURCE_COMMIT", raising=False)
    assert runtime_server_version().startswith("0.1.0+sha256.")


def test_runtime_parity_detects_missing_and_changed_files(tmp_path: Path) -> None:
    source = tmp_path / "source"
    installed = tmp_path / "installed"
    source.mkdir()
    installed.mkdir()
    (source / "chem_mcp_server.py").write_text("source\n", encoding="utf-8")
    (source / "runtime_probe.py").write_text("probe\n", encoding="utf-8")
    (installed / "chem_mcp_server.py").write_text("installed\n", encoding="utf-8")
    report = compare_runtime_files(source, installed)
    assert report["status"] == "drift"
    assert report["drifted"] == ["chem_mcp_server.py"]
    assert report["missing"] == ["runtime_probe.py"]


def test_runtime_parity_matches_identical_file_trees(tmp_path: Path) -> None:
    source = tmp_path / "source"
    installed = tmp_path / "installed"
    source.mkdir()
    installed.mkdir()
    (source / "runtime_probe.py").write_bytes(b"probe\n")
    (installed / "runtime_probe.py").write_bytes(b"probe\n")
    assert file_hashes(source) == file_hashes(installed)
    assert compare_runtime_files(source, installed)["status"] == "match"


def test_runtime_identity_includes_extracted_handlers_and_engine_sources(tmp_path: Path) -> None:
    runtime = tmp_path / "tools" / "mcp"
    source = tmp_path / "packages" / "engine" / "src"
    runtime.mkdir(parents=True)
    source.mkdir(parents=True)
    (runtime / "chem_mcp_server.py").write_text("# stable entry\n")
    handler = runtime / "mcp_catalog.py"
    handler.write_text("# first implementation\n")
    before = runtime_content_sha256(runtime, tmp_path / "packages")
    handler.write_text("# changed implementation\n")
    runtime_content_sha256.cache_clear()
    moved = runtime_content_sha256(runtime, tmp_path / "packages")
    assert moved != before
    (source / "parser.py").write_text("# changed parser\n")
    runtime_content_sha256.cache_clear()
    assert runtime_content_sha256(runtime, tmp_path / "packages") != moved
