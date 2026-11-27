from __future__ import annotations

import io
from pathlib import Path

from chem_compute_campaign.project_fields import build_project_field_registry


def test_composition_resolves_gaussian_cube_without_an_engine_hint():
    repo = Path(__file__).resolve().parents[3]
    path = repo / "packages/chem_compute_gaussian/tests/fixtures/nonorthogonal_origin.cube"
    result = build_project_field_registry().read_field("observed.cube", io.BytesIO(path.read_bytes()), resolution=2)
    assert result["engine"] == "gaussian"
    assert result["schema_version"] == "chem_compute.core.project_field.v1"
    assert result["source_dimensions"] == [4, 3, 3]
    assert result["dimensions"] == [2, 2, 2]
    assert result["sample_indices"] == [[0, 2], [0, 2], [0, 2]]
    assert len(result["values"]) == 8
