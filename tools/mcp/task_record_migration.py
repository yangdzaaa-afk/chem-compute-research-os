"""Compatibility import for the shared production implementation."""

import sys

from chem_compute_ops import task_record_migration as _implementation


def __getattr__(name):
    return getattr(_implementation, name)


sys.modules[__name__] = _implementation
