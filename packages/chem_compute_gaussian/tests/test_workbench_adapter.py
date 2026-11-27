from __future__ import annotations

import copy

import numpy as np
import pytest
from chem_compute_core.project_scientific import ScientificEditError
from chem_compute_gaussian.workbench_adapter import GaussianWorkbenchAdapter

INPUT = b"%chk=original.chk\r\n%mem=4GB\r\n#p UB3LYP/GenECP opt=(tight,maxcycle=90)\r\n geom=connectivity scf=(xqc,maxcycle=300)\r\n\r\nExact title and punctuation!\r\n\r\n-1 2\r\nO 0 0 0\r\nH 0 0 1\r\n\r\n1 2 1.0\r\n2\r\n\r\nO H 0\r\n6-31G*\r\n****\r\n\r\n--Link1--\r\n%chk=original.chk\r\n#p geom=allcheck guess=read freq\r\n\r\n"


def _geometry(dto):
    return {
        key: copy.deepcopy(dto[key]) for key in ("symbols", "positions", "cell", "pbc", "site_ids")
    }


def test_geometry_edit_preserves_full_route_charge_connectivity_gen_and_link1():
    adapter = GaussianWorkbenchAdapter()
    dto = adapter.read_structure("radical.gjf", INPUT)
    assert dto["metadata"]["charge"] == -1 and dto["metadata"]["multiplicity"] == 2
    assert dto["metadata"]["link1_count"] == 1 and dto["editable"]
    np.testing.assert_allclose(dto["positions"], [[0, 0, 0], [0, 0, 1]], atol=1e-12)
    assert adapter.write_structure("radical.gjf", INPUT, _geometry(dto)) == INPUT
    edited = _geometry(dto)
    edited["positions"][1] = [0.25, -0.5, 1.25]
    output = adapter.write_structure("radical.gjf", INPUT, edited)
    assert output.split(b"-1 2\r\n")[0] == INPUT.split(b"-1 2\r\n")[0]
    assert output[output.index(b"\r\n\r\n1 2 1.0") :] == INPUT[INPUT.index(b"\r\n\r\n1 2 1.0") :]
    np.testing.assert_allclose(
        adapter.read_structure("radical.gjf", output)["positions"], edited["positions"], atol=1e-12
    )


def test_bohr_units_are_explicit_and_round_trip_with_golden_length():
    adapter = GaussianWorkbenchAdapter()
    content = b"#p HF/STO-3G units=bohr\n\nHydrogen\n\n0 2\nH 1 0 0\n\n"
    dto = adapter.read_structure("H.com", content)
    assert dto["metadata"]["source_length_unit"] == "bohr"
    assert dto["positions"][0][0] == pytest.approx(0.5291772105638411, abs=1e-12)
    edited = _geometry(dto)
    edited["positions"][0][1] = 2 * 0.5291772105638411
    output = adapter.write_structure("H.com", content, edited)
    assert float(output.splitlines()[5].split()[2]) == pytest.approx(2, abs=1e-12)


@pytest.mark.parametrize(
    "content,blocker",
    [
        (b"#p HF/STO-3G geom=allcheck\n\n", "checkpoint_geometry"),
        (b"#p HF/STO-3G\n\nwater\n\n0 1\nO\nH 1 R\nH 1 R 2 A\n\nR=1\nA=104.5\n", "plain_cartesian"),
        (b"#p HF/STO-3G\n\nwater\n\n0 1\nH 0 0 0 0\n\n", "plain_cartesian"),
    ],
)
def test_unrepresentable_geometry_stays_raw_editable_with_specific_blocker(content, blocker):
    adapter = GaussianWorkbenchAdapter()
    dto = adapter.read_structure("source.gjf", content)
    assert not dto["editable"] and any(blocker in item for item in dto["blockers"])
    assert (
        adapter.write_parameters("source.gjf", content, {"raw_text": content.decode()}) == content
    )


def test_parameter_updates_preserve_unknown_route_options_and_other_segments():
    adapter = GaussianWorkbenchAdapter()
    output = adapter.write_parameters(
        "source.gjf",
        INPUT,
        {"updates": {"%mem": "8GB", "%nprocshared": 4, "charge": 0, "multiplicity": 1}},
    )
    dto = adapter.read_parameters("source.gjf", output)
    fields = {field["key"]: field["value"] for field in dto["fields"]}
    assert fields["%mem"] == "8GB" and fields["%nprocshared"] == "4"
    assert "scf=(xqc,maxcycle=300)" in fields["route"]
    assert output.split(b"--Link1--")[1] == INPUT.split(b"--Link1--")[1]
    assert b"Exact title and punctuation!\r\n" in output
    with pytest.raises(ScientificEditError, match="charge_multiplicity_invalid"):
        adapter.write_parameters("source.gjf", INPUT, {"updates": {"multiplicity": 0}})


def test_simple_xyz_supports_new_sites_without_touching_original_comment():
    adapter = GaussianWorkbenchAdapter()
    content = b"1\nsource exact comment\nH 0 0 0\n"
    dto = adapter.read_structure("candidate.xyz", content)
    edited = _geometry(dto)
    edited["symbols"].append("H")
    edited["positions"].append([0, 0, 0.74])
    edited["site_ids"].append("new:hydrogen")
    output = adapter.write_structure("candidate.xyz", content, edited)
    assert output.splitlines()[1] == b"source exact comment"
    assert adapter.read_structure("candidate.xyz", output)["symbols"] == ["H", "H"]


def test_gaussian_original_container_capabilities_and_explicit_candidate_conversion():
    from chem_compute_core.project_structure_candidates import (
        geometry_from_source,
        serialize_structure_candidate,
    )

    adapter = GaussianWorkbenchAdapter()
    dto = adapter.read_structure("source.gjf", INPUT)
    operations = dto["capabilities"]["operations"]
    assert operations["coordinates"]["supported"]
    assert not any(
        operations[key]["supported"] for key in ("cell", "elements", "atom_count", "constraints")
    )
    geometry = geometry_from_source(dto)
    unchanged = serialize_structure_candidate(
        dto, geometry, "gaussian-input", source_content=INPUT, adapter=adapter
    )
    assert unchanged["content"] == INPUT
    candidate = serialize_structure_candidate(dto, geometry, "xyz", require_ack=False)
    assert "gaussian_input_container_removed" in candidate["conversion_losses"]
    assert "gaussian_route_charge_spin_connectivity_basis" in candidate["requires_regeneration"]
    geometry["symbols"][1] = "He"
    with pytest.raises(ScientificEditError, match="element_change"):
        serialize_structure_candidate(
            dto, geometry, "gaussian-input", source_content=INPUT, adapter=adapter
        )
