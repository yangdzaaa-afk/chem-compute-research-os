from pathlib import Path

import pytest
from chem_compute_vasp.daily_science import (
    assess_directory,
    compare_geometry_text,
    free_energy_components,
    render_incar_stage,
)
from chem_compute_vasp.model_identity import bind_model_identity, normalize_model_identity_spec


def structure(h=1.0, support=0.0):
    return (
        "OH\n1\n10 0 0\n0 10 0\n0 0 10\nO H\n1 1\nSelective dynamics\nCartesian\n"
        f"{support} 0 0 F F F\n{h} 0 0 T T T\n"
    )


def spec():
    return {
        "method_profile": "test-local",
        "method_version": "1",
        "force_threshold_ev_per_ang": 0.05,
        "bonds": [{"i_1based": 1, "j_1based": 2, "min_ang": 0.8, "max_ang": 1.2}],
        "hydrogen_owners": [{"h_1based": 2, "owner_1based": 1, "max_ang": 1.2}],
        "small_imaginary_policy": "reject",
        "small_imaginary_threshold_cm1": 20,
        "temperature_k": 298.15,
    }


def test_declared_surface_identity_tracks_model_profile_and_prepared_inputs():
    declaration = {
        "adsorbate_name": "4-methylpyridine",
        "coverage_monolayers": 0.3,
        "slab_layers": 6,
        "fixed_bottom_layers": 4,
        "lattice_angstrom": [[10, 0, 0], [0, 10, 0], [0, 0, 24]],
        "vacuum_angstrom": 15,
    }
    declared_spec = {**spec(), "model_identity": declaration}
    inputs = {name: {"sha256": digit * 64} for name, digit in zip(
        ("POSCAR", "INCAR", "KPOINTS", "POTCAR"), "abcd", strict=True
    )}
    original = bind_model_identity(declared_spec, inputs)
    assert original["input_sha256"] == {name: entry["sha256"] for name, entry in inputs.items()}
    assert original["fixed_bottom_layers"] == 4
    assert bind_model_identity(declared_spec, dict(reversed(list(inputs.items())))) == original
    assert bind_model_identity(spec(), {}) is None

    different_kpoints = {**inputs, "KPOINTS": {"sha256": "e" * 64}}
    assert bind_model_identity(declared_spec, different_kpoints)["model_sha256"] != original["model_sha256"]
    assert bind_model_identity({**declared_spec, "method_version": "2"}, inputs)["model_sha256"] != original["model_sha256"]
    with pytest.raises(ValueError, match="vasp_model_identity_input_hashes_missing"):
        bind_model_identity(declared_spec, {"POSCAR": inputs["POSCAR"]})
    with pytest.raises(ValueError, match="vasp_model_identity_declaration_invalid"):
        normalize_model_identity_spec({**declared_spec, "model_identity": {**declaration, "fixed_bottom_layers": 7}})


def outcar(*, cycles=1, imaginary=False, unconverged=False):
    lines = []
    for index in range(cycles):
        lines += [f"Iteration {index + 1}( 1)"]
        if not unconverged:
            lines += ["aborting loop because EDIFF is reached"]
    lines += [
        "energy(sigma->0) = -10.5",
        "TOTAL-FORCE (eV/Angst)",
        "---",
        "0 0 0 .8 0 0",
        "1 0 0 .04 0 0",
        "",
        "reached required accuracy",
    ]
    if cycles > 1:
        for index in range(1, 4):
            label = "f/i" if imaginary and index == 1 else "f"
            lines += [f"{index} {label} = 1 THz 6 2PiTHz 10 cm-1 1.24 meV"]
    return "\n".join([*lines, "General timing and accounting informations", ""])


def directory(tmp_path, **kwargs):
    for name in ("POSCAR", "CONTCAR"):
        (tmp_path / name).write_text(structure())
    (tmp_path / "INCAR").write_text("IBRION = 5\nNFREE = 2\n")
    (tmp_path / "OUTCAR").write_text(outcar(**kwargs))
    return tmp_path


def test_active_force_and_chemical_identity_are_independent(tmp_path):
    root = directory(tmp_path)
    result = assess_directory(root, spec())
    assert result["status"] == "accepted", result
    assert result["summary"]["max_force_ev_per_ang"] == 0.8
    assert result["summary"]["active_max_force_ev_per_ang"] == 0.04
    (root / "CONTCAR").write_text(structure(h=2.2))
    assert "chemical_bond_changed:1:2" in assess_directory(root, spec())["blockers"]


def test_relaxation_xml_integrity_is_independent_of_outcar_convergence(tmp_path):
    root = directory(tmp_path)
    profile = {**spec(), "require_vasprun_xml": True}
    assert assess_directory(root, profile)["blockers"] == ["vasprun_xml_required"]

    xml = root / "vasprun.xml"
    xml.write_text("<modeling><calculation/></modeling>", encoding="utf-8")
    qualified = assess_directory(root, profile)
    assert qualified["status"] == "accepted"
    assert qualified["vasprun_xml"]["status"] == "complete"

    xml.write_text("<modeling><calculation/>", encoding="utf-8")
    blocked = assess_directory(root, profile)
    assert blocked["blockers"] == ["vasprun_xml_incomplete_or_changed"]


def test_frozen_parent_motion_is_rejected():
    assert (
        "frozen_parent_coordinates_changed"
        in compare_geometry_text(structure(), structure(support=0.01), spec())["blockers"]
    )


def test_distinct_mother_structure_checks_explicit_atom_mapping(tmp_path):
    mother = tmp_path / "mother.vasp"
    mother.write_text("O\n1\n10 0 0\n0 10 0\n0 0 10\nO\n1\nCartesian\n0 0 0\n")
    profile = {
        **spec(),
        "frozen_parent_path": str(mother),
        "frozen_parent_map": [{"parent_1based": 1, "current_1based": 1}],
    }
    assert not compare_geometry_text(structure(), structure(), profile)["blockers"]
    assert (
        "frozen_mother_coordinate_changed:1"
        in compare_geometry_text(structure(), structure(support=0.01), profile)["blockers"]
    )


def test_changed_hydrogen_owner_is_rejected():
    first = (
        structure()
        .replace("O H\n1 1", "O H\n2 1")
        .replace("1.0 0 0 T T T", "2 0 0 F F F\n1.2 0 0 T T T")
    )
    rules = {"hydrogen_owners": [{"h_1based": 3, "owner_1based": 1, "max_ang": 1.3}]}
    assert "hydrogen_owner_changed:3" in compare_geometry_text(first, first, rules)["blockers"]


def test_final_electronic_failure_blocks_even_with_ionic_marker(tmp_path):
    assert (
        "final_electronic_cycle_not_converged"
        in assess_directory(directory(tmp_path, unconverged=True), spec())["blockers"]
    )


def test_local_frequency_requires_all_cycles_and_explicit_imaginary_policy(tmp_path):
    root = directory(tmp_path, cycles=7, imaginary=True)
    assert (
        "imaginary_mode_rejected" in assess_directory(root, spec(), stage="frequency")["blockers"]
    )
    profile = {**spec(), "small_imaginary_policy": "absolute_below_threshold"}
    result = assess_directory(root, profile, stage="frequency")
    assert result["status"] == "accepted", result
    assert result["thermochemistry"]["imaginary_corrections"][0]["cm1"] == 10
    assert result["thermochemistry"]["frequency_correction_ev"] < 0
    profile["small_imaginary_threshold_cm1"] = 5
    assert (
        "imaginary_mode_rejected" in assess_directory(root, profile, stage="frequency")["blockers"]
    )
    (root / "OUTCAR").write_text(outcar(cycles=3))
    assert (
        "frequency_displacement_cycles_incomplete"
        in assess_directory(root, spec(), stage="frequency")["blockers"]
    )


def test_free_energy_is_three_signed_ev_components():
    state = {
        "state_id": "s1",
        "unit": "eV",
        "method_profile": "method-v1",
        "temperature_k": 298.15,
        "delta_static_ev": 0.5,
        "delta_frequency_ev": -0.1,
        "delta_reference_ev": 0.2,
        "evidence": ["static:sha256", "freq:sha256"],
    }
    result = free_energy_components(
        [state], {"s1": {"H2": -0.5}}, method_profile="method-v1", temperature_k=298.15
    )
    assert result["rows"][0]["delta_g_ev"] == pytest.approx(0.6)
    with pytest.raises(ValueError, match="unit_mismatch"):
        free_energy_components(
            [{**state, "unit": "Hartree"}],
            {"s1": {"H2": -0.5}},
            method_profile="method-v1",
            temperature_k=298.15,
        )


def test_stage_overrides_remove_semicolon_and_comment_duplicates():
    text = render_incar_stage(
        "NSW = 800; IBRION = 2 # original\nNSW = 5\n", {"NSW": 0, "IBRION": -1}
    )
    assert text.count("NSW =") == 1
    assert "IBRION = -1" in text


def test_scientific_checks_require_versioned_profile(tmp_path: Path):
    with pytest.raises(ValueError, match="method_profile"):
        assess_directory(directory(tmp_path), {})


@pytest.mark.parametrize("stage", ["static", "frequency"])
@pytest.mark.parametrize(
    "token",
    [
        "",
        " ",
        "-10.5 trailing",
        "-10.5e",
        "-10.5E+",
        "-",
        ".",
        "NaN",
        "-Inf",
        "1e309",
        "-10.5 eV",
        "-10.5 3",
    ],
)
def test_final_invalid_sigma_energy_blocks_science_without_old_value_or_toten(
    tmp_path, stage, token
):
    root = directory(tmp_path, cycles=7 if stage == "frequency" else 1)
    text = (
        (root / "OUTCAR")
        .read_text()
        .replace(
            "energy(sigma->0) = -10.5",
            "free energy TOTEN = -444 eV\n"
            "energy(sigma->0) = -12.0\n"
            f"energy without entropy = -11.0 energy(sigma->0) = {token}",
        )
    )
    (root / "OUTCAR").write_text(text)
    result = assess_directory(root, spec(), stage=stage)
    assert result["status"] == "blocked", result
    assert "final_static_energy_missing_or_nonfinite" in result["blockers"]
    assert result["electronic"]["energy_sigma0_ev"] is None
    assert result["summary"]["total_energy_ev"] == -444
    assert result["thermochemistry"] is None


@pytest.mark.parametrize("stage", ["static", "frequency"])
@pytest.mark.parametrize(
    "token,expected",
    [
        ("-10.5", -10.5),
        ("+.25e-1", 0.025),
        ("-1.25E+02", -125.0),
        ("0.", 0.0),
        ("-.5", -0.5),
        ("+0", 0.0),
    ],
)
@pytest.mark.parametrize("prefix", ["", "energy without entropy = -11.0 "])
def test_complete_finite_final_sigma_energy_reaches_actual_science(
    tmp_path, stage, token, expected, prefix
):
    root = directory(tmp_path, cycles=7 if stage == "frequency" else 1)
    text = (
        (root / "OUTCAR")
        .read_text()
        .replace("energy(sigma->0) = -10.5", f"{prefix}energy(sigma->0) = {token}   ")
    )
    (root / "OUTCAR").write_text(text)
    result = assess_directory(root, spec(), stage=stage)
    assert result["status"] == "accepted", result
    assert result["electronic"]["energy_sigma0_ev"] == expected
    if stage == "frequency":
        assert result["thermochemistry"] is not None


@pytest.mark.parametrize("stage", ["relax", "static", "frequency"])
def test_science_reads_original_inputs_separately_from_collected_outputs(tmp_path, stage):
    root = directory(tmp_path, cycles=7 if stage == "frequency" else 1)
    inputs = tmp_path / "original-inputs"
    inputs.mkdir()
    for name in ("POSCAR", "INCAR"):
        (root / name).rename(inputs / name)
    if stage != "relax":
        # Static/frequency geometry is the actual input, regardless of a stale
        # relaxation geometry left beside the output log.
        (root / "CONTCAR").write_text(structure(h=8, support=2))
    result = assess_directory(root, spec(), stage=stage, input_directory=inputs)
    assert result["status"] == "accepted", result
    assert result["summary"]["active_max_force_ev_per_ang"] == 0.04
    assert result["input_sha256"][str(inputs / "INCAR")]
    assert result["input_sha256"][str(inputs / "POSCAR")]
    assert str(root / "POSCAR") not in result["input_sha256"]
    if stage == "frequency":
        assert result["thermochemistry"] is not None
