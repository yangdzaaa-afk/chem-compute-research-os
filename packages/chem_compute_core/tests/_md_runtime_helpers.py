"""Deterministic MD request and observation builders shared by router tests."""
from __future__ import annotations

import importlib.util
import os
import sys
import uuid
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest


@pytest.fixture
def isolated_daily_authority(monkeypatch):
    """Keep real receipt assertions within a task-owned PostgreSQL schema."""
    dsn = os.environ.get("CHEM_COMPUTE_TASK_AUTHORITY_DSN", "").strip()
    if not dsn:
        yield
        return
    schema = "test_md_daily_" + uuid.uuid4().hex[:12]
    monkeypatch.setenv("CHEM_COMPUTE_TASK_AUTHORITY_SCHEMA", schema)
    try:
        yield
    finally:
        import psycopg
        from psycopg import sql

        with psycopg.connect(dsn) as connection:
            connection.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(schema)))


def load_md_engine() -> ModuleType:
    tools_root = Path(__file__).resolve().parents[3] / "tools" / "mcp"
    if str(tools_root) not in sys.path:
        sys.path.insert(0, str(tools_root))
    module_name = "test_md_engine_gromacs_source"
    cached = sys.modules.get(module_name)
    if cached is not None:
        return cached
    spec = importlib.util.spec_from_file_location(
        module_name, tools_root / "servers" / "md_engine.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return sys.modules[module_name]


def gromacs_request(**overrides: Any) -> dict[str, Any]:
    request: dict[str, Any] = {
        "operation": "preview",
        "target": "yzw-cluster",
        "remote_workdir": "/home/gengzi/yzw/md/task-1",
        "tpr_path": "md.tpr",
        "deffnm": "nvt",
        "resources": {"nodes": 1, "cpus_per_task": 4, "walltime": "00:10:00"},
    }
    request.update(overrides)
    return request


def rdf_request(**updates):
    data = gromacs_request(
        operation="analyze",
        analysis_kind="rdf",
        analysis_source_path="nvt.xtc",
        analysis_output_name="oxygen-rdf.xvg",
        analysis_selection="Water",
        analysis_reference="Oxygen",
        rdf_bin_width_nm=0.01,
        rdf_max_radius_nm=0.5,
        analysis_start_ps=0.0,
        analysis_end_ps=1.0,
        rdf_use_exclusions=True,
    )
    data.update(updates)
    return data


def manifest(*roles):
    return "".join(
        f"CHEM_MD_INPUT {phase} {role} {'b' * 64} 12\n"
        for phase in ("before", "after")
        for role in roles
    )
