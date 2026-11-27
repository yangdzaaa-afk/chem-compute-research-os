"""Composition root for optional project scalar-field readers."""

from __future__ import annotations

from chem_compute_core.project_field import ProjectFieldRegistry


def build_project_field_registry() -> ProjectFieldRegistry:
    from chem_compute_gaussian.workbench_fields import GaussianCubeFieldReader
    from chem_compute_vasp.workbench_fields import VaspFieldReader

    return ProjectFieldRegistry([VaspFieldReader(), GaussianCubeFieldReader()])
