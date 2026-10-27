from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/mcp"))
from chem_compute_core.execution_mode import execution_mode_scope
from servers import md_analysis as analysis


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
def test_ordinary_statistics_need_no_research_refs(tmp_path, mode):
    table = tmp_path / "energy.dat"
    table.write_text("step potential\n0 -1\n1 -3\n")
    with execution_mode_scope(mode):
        energy = analysis.md_analysis_energy_table({"path": str(table), "column": "potential"})
        histogram = analysis.md_analysis_rdf_from_distances(
            {"distances": [0.2, 0.8, 1.2], "bin_width": 0.5, "r_max": 1.1}
        )
        diffusion = analysis.md_analysis_diffusion_from_msd(
            {
                "time": [0, 1, 2],
                "msd": [0, 6, 12],
                "dimensions": 3,
                "time_unit": "ps",
                "msd_unit": "nm^2",
                "fit_start": 0,
                "fit_end": 2,
            }
        )
    assert energy["mean"] == -2
    assert histogram["analysis_kind"] == "pair_distance_histogram"
    assert histogram["normalized"] is False
    assert sum(row["count"] for row in histogram["bins"]) == 2
    assert histogram["bins"][-1]["r_max"] == 1.1
    assert diffusion["msd_fit_diagnostics"]["candidate_diffusion_cm2_s"] == pytest.approx(0.01)
    assert diffusion["estimate_only"] is True
    assert diffusion["units_validated"] is False
    for result in (energy, histogram, diffusion):
        assert result["status"] == "ok"
        assert result["readiness"]["references_validated"] is False
        assert not result["publication_ready"]
        assert not result["can_promote_to_claim_evidence"]


def test_controlled_ref_presence_is_not_scientific_validation():
    with execution_mode_scope("controlled"):
        missing = analysis.md_analysis_readiness_gate({})
        present = analysis.md_analysis_readiness_gate(
            dict.fromkeys(
                ("topology_ref", "force_field_ref", "method_profile_ref", "sampling_ref"),
                "unverified",
            )
        )
    assert missing["status"] == "BLOCK"
    assert present["status"] == "PASS"
    assert present["references_validated"] is False
    assert present["publication_ready"] is False


@pytest.mark.parametrize(
    "changes",
    [
        {"bin_width": 0},
        {"bin_width": -1},
        {"r_max": float("inf")},
        {"distances": [float("nan")]},
        {"distances": [-1]},
        {"r_max": 1e9},
    ],
)
def test_histogram_rejects_invalid_or_unbounded_inputs(changes):
    with execution_mode_scope("assist"), pytest.raises(ValueError):
        analysis.md_analysis_rdf_from_distances(
            {"distances": [1], "bin_width": 0.5, "r_max": 3, **changes}
        )


@pytest.mark.parametrize(
    "changes",
    [
        {"time": [1, 1, 1]},
        {"time": [0, 2, 1]},
        {"time": [0, 1, float("inf")]},
        {"msd": [0, -1, 2]},
        {"msd": [0, float("nan"), 2]},
        {"dimensions": 0},
        {"dimensions": 4},
        {"msd": [4, 2, 0]},
    ],
)
def test_msd_fit_rejects_invalid_or_nonphysical_inputs(changes):
    with execution_mode_scope("assist"), pytest.raises(ValueError):
        analysis.md_analysis_diffusion_from_msd(
            {
                "time": [0, 1, 2],
                "msd": [0, 2, 4],
                "dimensions": 3,
                "time_unit": "ps",
                "msd_unit": "nm^2",
                "fit_start": 0,
                "fit_end": 2,
                **changes,
            }
        )


@pytest.mark.parametrize("missing", ["dimensions", "time_unit", "msd_unit", "fit_start", "fit_end"])
def test_msd_tool_has_no_implicit_units_dimension_or_fit_window(missing):
    arguments = {
        "time": [0, 1, 2],
        "msd": [0, 6, 12],
        "dimensions": 3,
        "time_unit": "ps",
        "msd_unit": "nm^2",
        "fit_start": 0,
        "fit_end": 2,
    }
    arguments.pop(missing)
    with execution_mode_scope("assist"), pytest.raises(ValueError):
        analysis.md_analysis_diffusion_from_msd(arguments)
    spec = next(t for t in analysis.tools() if t.name == "md_analysis_diffusion_from_msd")
    assert missing in spec.input_schema["required"]
