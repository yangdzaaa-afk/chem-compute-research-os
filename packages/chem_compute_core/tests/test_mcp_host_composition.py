from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


def test_host_composition_preserves_store_identity_and_service_defaults() -> None:
    runtime = Path(__file__).resolve().parents[3] / "tools" / "mcp"
    code = """
import sys
from chem_compute_ops import project_task_store as store
before = store.task_integrations()
import project_host
import project_tasks
from chem_compute_core.transport_observation import TransportKind
import mcp_loader
first = mcp_loader.load_server_module('remote-cluster')
second = mcp_loader.load_server_module('remote-cluster')
assert first.TransportKind is second.TransportKind is TransportKind
assert project_tasks is store
assert project_tasks.TaskIntegrations is store.TaskIntegrations
assert store.task_integrations() is before
assert 'chem_mcp_server' not in sys.modules
assert 'test_chem_mcp_server' not in sys.modules
with store.task_integrations_scope(store.TaskIntegrations(thread_identity=lambda: 'http')):
    handler = project_host.bind_mcp_task_integrations(lambda _: store.task_integrations())
    assert handler({}).thread_identity is project_host._thread_identity
    assert store.task_integrations().thread_identity() == 'http'
assert store.task_integrations() is before
"""
    process = subprocess.run(
        [sys.executable, "-c", code],
        cwd=runtime,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert process.returncode == 0, process.stderr
