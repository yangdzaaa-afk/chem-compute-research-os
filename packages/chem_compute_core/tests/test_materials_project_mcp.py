from __future__ import annotations

import builtins
import json
import sys
import types
from typing import Any

import pytest
from _mcp_router_helpers import load_chem_mcp_server, load_mcp_module
from _mcp_test_helpers import import_structure_server


@pytest.mark.parametrize(
    ("tool_name", "arguments", "sdk_method"),
    [
        ("mp_search", {"query": "Si"}, "search"),
        ("mp_fetch", {"idx": "mp-149"}, "fetch"),
        ("mp_fetch_many", {"str_idxs": "mp-149,Si"}, "fetch_many"),
        ("mp_fetch_all", {}, "fetch_all"),
        (
            "mp_get_phase_diagram_from_elements",
            {"elements": "Li,Fe,O"},
            "get_phase_diagram_from_elements",
        ),
    ],
)
def test_materials_project_tools_lazily_call_official_sdk(
    monkeypatch: pytest.MonkeyPatch,
    tool_name: str,
    arguments: dict[str, Any],
    sdk_method: str,
) -> None:
    structure = import_structure_server()
    calls = []

    class ModelResult:
        def model_dump(self, *, mode: str) -> dict[str, Any]:
            assert mode == "json"
            return {"material_id": "mp-149"}

    class FigureResult:
        def to_json(self) -> str:
            return json.dumps({"data": [], "layout": {"title": "Li-Fe-O"}})

    class FakeMPCoreMCP:
        def __init__(self, *, client_kwargs: dict[str, str]) -> None:
            assert client_kwargs == {"api_key": "test-key"}

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def __getattr__(self, name: str):
            def invoke(**kwargs):
                calls.append((name, kwargs))
                return (
                    FigureResult() if name == "get_phase_diagram_from_elements" else ModelResult()
                )

            return invoke

    mp_api = types.ModuleType("mp_api")
    mp_api.__path__ = []
    mp_mcp = types.ModuleType("mp_api.mcp")
    mp_mcp.__path__ = []
    mp_tools = types.ModuleType("mp_api.mcp.tools")
    mp_tools.MPCoreMCP = FakeMPCoreMCP
    monkeypatch.setitem(sys.modules, "mp_api", mp_api)
    monkeypatch.setitem(sys.modules, "mp_api.mcp", mp_mcp)
    monkeypatch.setitem(sys.modules, "mp_api.mcp.tools", mp_tools)
    monkeypatch.setattr(
        "servers.structure_materials_project._materials_project_sdk_installed", lambda: True
    )
    monkeypatch.setenv("CHEM_COMPUTE_MATERIALS_PROJECT_API_KEY", "test-key")

    result = getattr(structure, tool_name)(arguments)

    assert result["status"] == "ok", result
    assert result["provider"] == "materials_project"
    assert result["operation"] == sdk_method
    assert result["authenticated"] is True
    assert result["secret_values_exposed"] is False
    expected_arguments = dict(arguments)
    if sdk_method == "fetch_many":
        expected_arguments["limit_one_per_chemsys"] = False
    if sdk_method == "get_phase_diagram_from_elements":
        expected_arguments["thermo_type"] = "GGA_GGA+U_R2SCAN"
    assert calls == [(sdk_method, expected_arguments)]
    if sdk_method == "get_phase_diagram_from_elements":
        assert result["result"]["layout"]["title"] == "Li-Fe-O"
    else:
        assert result["result"]["material_id"] == "mp-149"


def test_mp_status_reports_sdk_key_network_and_authentication_independently(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    structure = import_structure_server()
    monkeypatch.setattr(
        "servers.structure_materials_project._materials_project_sdk_installed", lambda: True
    )
    monkeypatch.setattr(
        "servers.structure_materials_project._probe_materials_project_network",
        lambda: {"available": True, "status_code": 401, "error_type": None},
    )
    monkeypatch.setattr(
        "servers.structure_materials_project._probe_materials_project_authentication",
        lambda _key: (False, "MPRestError"),
    )
    monkeypatch.setenv("CHEM_COMPUTE_MATERIALS_PROJECT_API_KEY", "invalid-placeholder")

    result = structure.mp_status({})

    assert result["sdk_installed"] is True
    assert result["api_key_configured"] is True
    assert result["network_available"] is True
    assert result["authenticated"] is False
    assert result["authentication_status"] == "failed"
    assert result["available"] is False
    assert result["secret_values_exposed"] is False


def test_mp_status_does_not_import_sdk_when_it_is_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    structure = import_structure_server()
    monkeypatch.setattr(
        "servers.structure_materials_project._materials_project_sdk_installed", lambda: False
    )
    monkeypatch.setattr(
        "servers.structure_materials_project._probe_materials_project_network",
        lambda: {"available": False, "status_code": None, "error_type": "URLError"},
    )
    monkeypatch.setenv("CHEM_COMPUTE_MATERIALS_PROJECT_API_KEY", "placeholder")
    monkeypatch.setattr(
        "servers.structure_materials_project._probe_materials_project_authentication",
        lambda _key: pytest.fail("authentication must be skipped without the SDK"),
    )

    result = structure.mp_status({})

    assert result["sdk_installed"] is False
    assert result["api_key_configured"] is True
    assert result["network_available"] is False
    assert result["authenticated"] is False
    assert result["available"] is False


def test_structure_server_load_does_not_import_mp_sdk(monkeypatch: pytest.MonkeyPatch) -> None:
    original_import = builtins.__import__

    def guarded_import(name, *args, **kwargs):
        if name == "mp_api" or name.startswith("mp_api."):
            raise AssertionError("mp_api must be imported only when an MP tool is called")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", guarded_import)

    structure = import_structure_server()

    assert "mp_search" in {tool.name for tool in structure.tools()}


def test_compute_router_exposes_mp_tools_and_delegates_through_its_tool_router(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    server = load_chem_mcp_server()
    expected = {
        "chem_compute_mp_status",
        "chem_compute_mp_search",
        "chem_compute_mp_fetch",
        "chem_compute_mp_fetch_many",
        "chem_compute_mp_fetch_all",
        "chem_compute_mp_get_phase_diagram_from_elements",
    }
    calls = []

    def delegate(arguments):
        calls.append(arguments)
        return {"call_status": "ok", "result": {"status": "ok", "provider": "materials_project"}}

    monkeypatch.setattr(load_mcp_module('mcp_router_catalog'), "chem_compute_call_tool", delegate)
    tools = server.build_tools("compute")
    assert expected.issubset(tools)
    result = tools["chem_compute_mp_search"].handler({"query": "Si"})

    assert result == {"status": "ok", "provider": "materials_project"}
    assert calls[0]["server"] == "structure"
    assert calls[0]["tool"] == "mp_search"
    assert calls[0]["arguments"] == {"query": "Si"}


def test_compute_call_tool_can_route_to_mp_tools_without_startup_dependency(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    server = load_chem_mcp_server()
    monkeypatch.delenv("CHEM_COMPUTE_MATERIALS_PROJECT_API_KEY", raising=False)

    result = server.chem_compute_call_tool(
        {
            "server": "structure",
            "tool": "mp_search",
            "arguments": {"query": "Si"},
        }
    )

    assert result["call_status"] == "ok", result
    assert result["result"]["status"] == "blocked"
    assert result["result"]["blockers"] == ["materials_project_api_key_missing"]
