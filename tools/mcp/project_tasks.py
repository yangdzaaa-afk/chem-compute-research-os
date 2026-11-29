"""Historical task-store module identity; host wiring lives in project_host."""

import sys

from chem_compute_ops import project_task_store as _implementation

# Keep one store module and its ContextVar/type identities for historical imports.
sys.modules[__name__] = _implementation
