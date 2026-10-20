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
    assert not summary["truncated"]
    assert summary["consumed_bytes"] == path.stat().st_size
    result = vasp.classify_vasp_convergence(
        task_type="static",
        incar={},
        oszicar_summary={},
        outcar_summary={**summary, "reached_required_accuracy": True},
    )
    assert result["status"] != "converged"


def test_vasp_stream_keeps_middle_errors_and_last_force(tmp_path):
    vasp = import_vasp_server()
    path = tmp_path / "OUTCAR"
    path.write_text(
        "vasp.6\nTOTAL-FORCE (eV/Angst)\n---\n0 0 0 3 4 0\n\n"
        + "padding\n" * 100
        + "BRMIX: very serious problems\n"
        + "padding\n" * 100
        + "TOTAL-FORCE (eV/Angst)\n---\n0 0 0 0.03 0.04 0\n\n"
        + "General timing and accounting informations\n"
    )
    summary = vasp.vasp_parse_outcar_summary({"path": str(path), "max_bytes": 128})
    assert "brmix_serious" in summary["error_markers"]
    assert summary["max_force_ev_per_ang"] == pytest.approx(0.05)
    assert not summary["truncated"]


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


def test_vasprun_stream_counts_all_calculations_and_rejects_incomplete_xml(tmp_path):
    from chem_compute_vasp.text_output import stream_vasprun_summary

    path = tmp_path / "vasprun.xml"
    text = (
        '<modeling><generator><i name="version">6.4.3</i></generator>'
        + "<calculation><energy/></calculation>" * 1000
    )
    path.write_text(text + "</modeling>")
    parsed = stream_vasprun_summary(path, 128)
    assert parsed["calculation_count"] == 1000
    assert parsed["generator_version"] == "6.4.3"
    assert parsed["xml_well_formed"] and not parsed["truncated"]
    path.write_text(text)
    assert stream_vasprun_summary(path, 128)["status"] == "BLOCK"
