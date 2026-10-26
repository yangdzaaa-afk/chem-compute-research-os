import pytest
from chem_compute_md.msd_profile import GromacsMsdParameters
from pydantic import ValidationError


def settings(**overrides):
    return {
        "analysis_selection": "System",
        "analysis_start_ps": 100.0,
        "analysis_end_ps": 200.0,
        "msd_restart_ps": 10.0,
        "msd_max_lag_ps": 50.0,
        "msd_fit_start_ps": 10.0,
        "msd_fit_end_ps": 40.0,
        **overrides,
    }


def test_explicit_atom_3d_profile_distinguishes_lag_from_absolute_time():
    params = GromacsMsdParameters.model_validate(settings())
    data = params.observation()
    assert data["profile_id"] == "gromacs.msd.atom-3d.v1"
    assert data["dimensions"] == 3
    assert data["time_unit"] == "ps" and data["msd_unit"] == "nm^2"
    assert data["fit_time_origin"] == "lag_from_reference"
    assert data["position_type"] == "atom"
    assert data["periodic"] is True and data["make_molecules_whole"] is True
    assert data["qualification"] == "observable_not_statistical_acceptance"


@pytest.mark.parametrize(
    "overrides",
    [
        {"analysis_selection": 'System"; touch injected'},
        {"analysis_selection": "System\nOther"},
        {"analysis_start_ps": float("nan")},
        {"analysis_start_ps": False},
        {"analysis_end_ps": 99.0},
        {"msd_restart_ps": 0.0},
        {"msd_restart_ps": 101.0},
        {"msd_max_lag_ps": 101.0},
        {"msd_max_lag_ps": float("inf")},
        {"msd_fit_start_ps": -1.0},
        {"msd_fit_end_ps": 10.0},
        {"msd_fit_end_ps": 51.0},
        {"msd_fit_end_ps": "40"},
        {"msd_restart_ps": True},
        {"dimensions": 2},
    ],
)
def test_invalid_or_unsupported_method_settings_are_rejected(overrides):
    with pytest.raises(ValidationError):
        GromacsMsdParameters.model_validate(settings(**overrides))


@pytest.mark.parametrize("missing", list(settings()))
def test_no_hidden_fit_or_analysis_defaults(missing):
    values = settings()
    values.pop(missing)
    with pytest.raises(ValidationError):
        GromacsMsdParameters.model_validate(values)


@pytest.mark.parametrize(
    "version,accepted",
    [
        ("2022.2", False),
        ("2023.4", False),
        ("2024.5", False),
        ("2025.0", True),
        ("2025.3", True),
        ("2025.4-conda_forge", True),
        ("2026.1", True),
        ("2025.0-dev", False),
        ("", False),
    ],
)
def test_runtime_requires_known_stable_fixed_msd_implementation(version, accepted):
    from chem_compute_md.msd_profile import supported_gromacs_msd_version

    assert supported_gromacs_msd_version(version) is accepted
