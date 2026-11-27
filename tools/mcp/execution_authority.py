"""Compatibility import for the shared production implementation."""

import sys

from chem_compute_core import execution_authority as _implementation


def __getattr__(name):
    return getattr(_implementation, name)


sys.modules[__name__] = _implementation
