from __future__ import annotations

import importlib

import pytest
from _mcp_test_helpers import import_vasp_server


def test_vasp_wrapped_iteration_warning_and_final_large_log(tmp_path):
    vasp = import_vasp_server()
    path = tmp_path / "OUTCAR"
    path.write_text(
        "vasp.6\n"
        + "padding\n" * 1000
        + "The electronic self-consistency was not achieved in the given\nnumber of steps (NELM).\nfree  energy   TOTEN  = -2.0 eV\nGeneral timing and accounting informations\n"
    )
    summary = vasp.vasp_parse_outcar_summary({"path": str(path), "max_bytes": 512})
    assert summary["nelm_reached"]
    assert summary["total_energy_ev"] == -2.0
    assert summary["truncated"]
    result = vasp.classify_vasp_convergence(
        task_type="static",
        incar={},
        oszicar_summary={},
        outcar_summary={**summary, "reached_required_accuracy": True},
    )
    assert result["status"] != "converged"


@pytest.mark.parametrize(
    "arguments",
    [
        {"step": -1},
        {"step": 0},
        {"step": 1e-12},
        {"fwhm": -2},
        {"x_max": float("inf")},
        {"x_min": 4, "x_max": 2},
    ],
)
def test_spectrum_invalid_grid_is_bounded(arguments):
    import_vasp_server()
    module = importlib.import_module("tools.mcp.servers.spectroscopy")
    assert module.spectroscopy_broaden_ir(arguments)["status"] == "BLOCK"


def test_reaction_missing_and_zero_energies():
    import_vasp_server()
    module = importlib.import_module("tools.mcp.servers.reaction_profile")
    assert module.reaction_profile_energy_table({"nodes": [{"label": "a"}]})["status"] == "BLOCK"
    result = module.reaction_profile_energy_table(
        {"nodes": [{"label": "a", "energy_hartree": 0}, {"label": "b", "energy_hartree": 1}]}
    )
    assert result["reference_energy_hartree"] == 0
