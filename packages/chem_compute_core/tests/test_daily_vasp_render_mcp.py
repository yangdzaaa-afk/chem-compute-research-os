"""Source-backed daily rendering only; no files, engine, model or authority store."""

from __future__ import annotations

import importlib
import json
import runpy
import sys
from pathlib import Path

import pytest
from chem_compute_core.execution_mode import execution_mode_scope


@pytest.fixture
def case():
    root = Path(__file__).parents[3]
    sys.path.insert(0, str(root / "tools/mcp"))
    module = importlib.import_module("servers.vasp_modeling_tools")
    helpers = runpy.run_path(
        str(root / "packages/chem_compute_vasp/tests/test_daily_input_rendering.py")
    )
    payload = helpers["daily_payload"]()
    payload.pop("execution_mode")
    return module, payload


def call(name, arguments, mode):
    import chem_mcp_server

    return chem_mcp_server.chem_compute_call_tool(
        {
            "server": "vasp",
            "tool": name,
            "execution_mode": mode,
            "arguments": arguments,
        }
    )


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
def test_daily_render_and_restore_through_source_router(case, mode):
    _, request = case
    result = call("vasp_input_render_daily", {"request": request}, mode)
    assert result["status"] == "ok", result
    content = result["result"]
    assert content["side_effects_executed"] is False
    assert content["render_receipt"]["request"]["execution_mode"] == mode
    restored = call(
        "vasp_input_restore_daily",
        {
            "receipt": content["render_receipt"],
            "receipt_sha256": content["receipt_sha256"],
        },
        mode,
    )
    assert restored["status"] == "ok", restored
    assert restored["result"]["render_receipt"] == content["render_receipt"]
    assert "decision_bound_input_manifest" not in content["render_receipt"]


def test_preview_lists_enabled_values_without_task_reasons(case):
    _, request = case
    request["parameter_reasons"].pop("ENCUT")
    preview = call("vasp_input_render_daily", {"request": request}, "assist")
    assert preview["result_status"] == "ok", preview
    result = preview["result"]
    assert result["missing_incar_parameter_reasons"] == ["ENCUT"]
    assert "missing_incar_parameter_reasons" not in result["render_receipt"]


@pytest.mark.parametrize("mode", ["assist", "reproducible", "controlled"])
def test_daily_tools_publish_strict_readonly_schema(case, mode):
    import chem_mcp_server
    import jsonschema

    for name in ("vasp_input_render_daily", "vasp_input_restore_daily"):
        tool = chem_mcp_server.build_tools("vasp")[name]
        assert tool.annotations["readOnlyHint"] is True
        assert tool.annotations["openWorldHint"] is False
        schema = chem_mcp_server.mcp_tool_input_schema("vasp", tool, mode=mode)
        jsonschema.Draft202012Validator.check_schema(schema)
        assert schema["additionalProperties"] is False


def test_controlled_cannot_use_daily_entry(case):
    module, request = case
    result = call("vasp_input_render_daily", {"request": request}, "controlled")
    assert result["status"] != "ok", result
    with execution_mode_scope("controlled"), pytest.raises(ValueError, match="daily VASP"):
        module.vasp_input_render_daily({"request": request, "execution_mode": "assist"})


@pytest.mark.parametrize(
    "outer,inner",
    [("assist", "reproducible"), ("assist", "controlled"), ("reproducible", "assist")],
)
def test_embedded_mode_cannot_override_route(case, outer, inner):
    module, request = case
    request["execution_mode"] = inner
    result = call("vasp_input_render_daily", {"request": request}, outer)
    assert result["status"] != "ok", result
    with execution_mode_scope(outer), pytest.raises(ValueError, match="active route"):
        module.vasp_input_render_daily({"request": request})


def test_restore_does_not_relabel_original_mode(case):
    module, request = case
    with execution_mode_scope("assist"):
        result = module.vasp_input_render_daily({"request": request})
    with execution_mode_scope("reproducible"), pytest.raises(ValueError, match="active route"):
        module.vasp_input_restore_daily(
            {
                "receipt": result["render_receipt"],
                "receipt_sha256": result["receipt_sha256"],
            }
        )


@pytest.mark.parametrize("field", ["workdir", "project_root", "write"])
def test_new_daily_tool_rejects_mutating_or_authority_arguments(case, field):
    _, request = case
    result = call("vasp_input_render_daily", {"request": request, field: "unexpected"}, "assist")
    assert result["status"] != "ok", result


def test_router_ignores_outer_daily_research_context_but_request_cannot_embed_it(case):
    module, request = case
    # Existing daily router removes irrelevant outer research context. It must
    # not bind, persist, or copy it into this new rendering contract.
    result = call("vasp_input_render_daily", {"request": request, "decision_context": {}}, "assist")
    assert result["status"] == "ok", result
    assert "decision_context" not in result["result"]["render_receipt"]["request"]
    request["decision_context"] = {}
    assert call("vasp_input_render_daily", {"request": request}, "assist")["status"] != "ok"
    with execution_mode_scope("assist"), pytest.raises(ValueError):
        module.vasp_input_render_daily({"request": request})


def test_direct_daily_render_never_reads_writes_or_executes(case, monkeypatch):
    module, request = case

    def forbidden(*args, **kwargs):
        raise AssertionError("render attempted filesystem or process activity")

    import subprocess

    for name in ("open", "read_bytes", "read_text", "write_bytes", "write_text", "mkdir"):
        monkeypatch.setattr(Path, name, forbidden)
    monkeypatch.setattr(subprocess, "run", forbidden)
    monkeypatch.setattr(subprocess, "Popen", forbidden)
    with execution_mode_scope("assist"):
        result = module.vasp_input_render_daily({"request": request})
        restored = module.vasp_input_restore_daily(
            {
                "receipt": result["render_receipt"],
                "receipt_sha256": result["receipt_sha256"],
            }
        )
    assert restored["render_receipt"] == result["render_receipt"]
    assert "POTCAR" not in {f["relative_path"] for f in result["render_receipt"]["rendered_files"]}
    assert json.dumps(result, allow_nan=False)
