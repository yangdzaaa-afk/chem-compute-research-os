import pytest
from chem_compute_md.rdf_profile import GromacsRdfParameters


def parameters(**updates):
    return dict(
        analysis_reference="Oxygen",
        analysis_selection="Water",
        rdf_bin_width_nm=0.01,
        rdf_max_radius_nm=0.5,
        analysis_start_ps=0.0,
        analysis_end_ps=1.0,
        rdf_use_exclusions=False,
        **updates,
    )


def test_profile_keeps_all_actual_choices_and_group_expressions():
    p = GromacsRdfParameters.model_validate(parameters())
    assert p.group_expression("Oxygen") == 'group "Oxygen"'
    assert p.group_expression("0") == "group 0"
    assert p.profile_id == "gromacs.rdf.atom-pair.v1"
    assert p.rdf_use_exclusions is False


@pytest.mark.parametrize(
    ("field", "bad"),
    [
        ("rdf_bin_width_nm", True),
        ("rdf_bin_width_nm", 0),
        ("rdf_max_radius_nm", float("nan")),
        ("rdf_max_radius_nm", float("inf")),
        ("analysis_start_ps", -1),
        ("analysis_end_ps", 0),
        ("rdf_use_exclusions", "yes"),
        ("analysis_reference", "Water; group System"),
        ("analysis_selection", "$(touch file)"),
        ("analysis_selection", "Oxygen\nSystem"),
        ("rdf_bin_width_nm", 1e-12),
        ("rdf_max_radius_nm", 0.001),
    ],
)
def test_invalid_choices_are_rejected(field, bad):
    data = parameters()
    data[field] = bad
    with pytest.raises(ValueError):
        GromacsRdfParameters.model_validate(data)


@pytest.mark.parametrize(
    "field",
    [
        "analysis_reference",
        "rdf_bin_width_nm",
        "rdf_max_radius_nm",
        "analysis_start_ps",
        "analysis_end_ps",
        "rdf_use_exclusions",
    ],
)
def test_scientific_choices_are_not_invented(field):
    data = parameters()
    data.pop(field)
    with pytest.raises(ValueError):
        GromacsRdfParameters.model_validate(data)
