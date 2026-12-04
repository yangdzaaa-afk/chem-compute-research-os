"""Explicit cross-engine composition for ordinary project applications."""

from __future__ import annotations

from typing import Any

from chem_compute_core.project_ports import ProjectEnginePort
from chem_compute_gaussian.project_engine import GaussianProjectEngine
from chem_compute_md.project_engine import MdProjectEngine
from chem_compute_ml.project_engine import MlProjectEngine
from chem_compute_vasp.project_engine import VaspProjectEngine


def build_project_engines(runtime: Any, configuration: Any=None) -> dict[str, ProjectEnginePort]:
    """Bind existing domain adapters to a host-supplied execution port."""
    adapters = [VaspProjectEngine(runtime), GaussianProjectEngine(runtime),
                MdProjectEngine(runtime), MlProjectEngine(runtime)]
    return {adapter.engine_id: adapter for adapter in adapters}
