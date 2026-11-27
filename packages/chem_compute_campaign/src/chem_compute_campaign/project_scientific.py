"""Composition root for optional project scientific file adapters."""

from __future__ import annotations

from chem_compute_core.project_scientific import ProjectScientificAdapter


def build_scientific_adapters() -> list[ProjectScientificAdapter]:
    from chem_compute_gaussian.workbench_adapter import GaussianWorkbenchAdapter
    from chem_compute_md.workbench_adapter import MdWorkbenchAdapter
    from chem_compute_ml.workbench_adapter import MlWorkbenchAdapter
    from chem_compute_vasp.workbench_adapter import VaspWorkbenchAdapter

    return [
        VaspWorkbenchAdapter(),
        GaussianWorkbenchAdapter(),
        MdWorkbenchAdapter(),
        MlWorkbenchAdapter(),
    ]
