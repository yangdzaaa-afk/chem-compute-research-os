from __future__ import annotations

import numpy as np
import pytest
from chem_compute_vasp.modeling import LocalStructureSnapshot, PhononAnalysisRequest
from chem_compute_vasp.modeling import phonon as module
from phonopy.physical_units import get_physical_units


def test_public_cm1_frequency_and_cutoff_convert_phonopy_thz(monkeypatch):
    observed = {}

    class Phonon:
        def produce_force_constants(self, *_args, **_kwargs):
            pass

        def run_mesh(self, _mesh):
            pass

        def get_mesh_dict(self):
            return {"frequencies": np.array([[-1., 2., 3.]]), "qpoints": [[0, 0, 0]], "weights": [1]}

        def run_thermal_properties(self, **kwargs):
            observed.update(kwargs)

        def get_thermal_properties_dict(self):
            return {"temperatures": [300], "free_energy": [1.], "entropy": [2.], "heat_capacity": [3.]}

    monkeypatch.setattr(module, "_prepare_phonopy", lambda _: (Phonon(), 1, 1))
    source = LocalStructureSnapshot.from_payload(
        structure_id="units-test", species=["Cu"], lattice_angstrom=(np.eye(3) * 4).tolist(),
        fractional_coordinates=[[0, 0, 0]],
    )
    factor = get_physical_units().THzToCm
    request = PhononAnalysisRequest(request_id="units", source_structure=source,
        supercell_matrix=((1, 0, 0), (0, 1, 0), (0, 0, 1)), forces=(((0., 0., 0.),),),
        cutoff_frequency_cm1=factor, imaginary_frequency_tolerance_cm1=2 * factor)
    result = module.analyze_phonon_force_set(request)
    assert result.frequencies_cm1[0] == pytest.approx([-factor, 2 * factor, 3 * factor])
    assert observed["cutoff_frequency"] == pytest.approx(1.)
    assert result.imaginary_frequency_count == 0
