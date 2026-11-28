from __future__ import annotations

import importlib
from pathlib import Path

import pytest
from chem_compute_core.service_backends import EmbeddingSettings, SearchRecord


def test_service_domain_is_discoverable_and_invokes_production_workflow(tmp_path, monkeypatch):
    mcp_root = Path(__file__).resolve().parents[3] / "tools/mcp"
    monkeypatch.syspath_prepend(str(mcp_root))
    server = importlib.import_module("chem_mcp_server")
    monkeypatch.setenv("CHEM_COMPUTE_TOOL_PROFILE", "daily")
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(tmp_path / "evidence"))
    root = tmp_path / "project"
    root.mkdir()
    (root / "result.txt").write_text("MCP file content")
    discovered = server.chem_compute_list_tools({"server": "services", "execution_mode": "assist"})
    assert discovered["status"] == "ok", discovered
    tools = server.build_tools("services")
    assert "services_migration_rollback" in tools
    for action, extra in (("services_status", {}), ("services_file_put", {"source": "result.txt"})):
        result = server.invoke_mcp_tool(
            "services",
            action,
            tools,
            {"project_root": str(root), "config_path": str(tmp_path / "missing.json"), **extra},
            execution_mode="assist",
        )
        assert result["handler_executed"] is True, result
        assert result["payload"]["status"] == "ok", result
    assert "services" in server.compute_domain_servers()


def test_service_models_reject_invalid_vectors_and_secret_provider_urls():
    with pytest.raises(ValueError):
        SearchRecord(vector_id="one", source_ref="doc", embedding=[float("nan")])
    with pytest.raises(ValueError):
        EmbeddingSettings(
            provider="openai", model="name", dimension=3, base_url="https://user:secret@host/v1"
        )
