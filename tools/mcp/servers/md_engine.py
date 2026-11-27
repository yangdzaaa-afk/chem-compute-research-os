"""MCP adapter for the shared ordinary engine application implementation."""

import sys

from chem_compute_core.project_runtime_ports import configure_project_runtime
from chem_compute_ops.project_execution import ProjectExecutionRuntime

from chem_compute_md import daily_runtime as _implementation

configure_project_runtime(ProjectExecutionRuntime())
def __getattr__(name):
    return getattr(_implementation, name)


sys.modules[__name__] = _implementation
