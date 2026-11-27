from __future__ import annotations

import copy

import numpy as np
import pytest
from chem_compute_core.project_scientific import ScientificEditError
from chem_compute_md.workbench_adapter import MdWorkbenchAdapter

GRO = (
    b"exact title\n    2\n"
    b"    7MOL      O   41   0.100   0.200   0.300  0.0123 -0.0045  0.0067\n"
    b"    7MOL      H   42   0.400   0.500   0.600  0.0001  0.0002  0.0003\n"
    b"   2.00000   3.00000   4.00000   0.10000   0.20000   0.30000   0.40000   0.50000   0.60000\n"
)


def _geometry(dto):
    return {
        key: copy.deepcopy(dto[key]) for key in ("symbols", "positions", "cell", "pbc", "site_ids")
    }


def test_gro_golden_nm_conversion_nonorthogonal_cell_and_lossless_atom_metadata():
    adapter = MdWorkbenchAdapter()
    dto = adapter.read_structure("conf.gro", GRO)
    assert dto["editable"] and dto["metadata"]["requires_tpr_recompile"]
    np.testing.assert_allclose(dto["positions"], [[1, 2, 3], [4, 5, 6]], atol=1e-12)
    np.testing.assert_allclose(dto["cell"], [[20, 1, 2], [3, 30, 4], [5, 6, 40]], atol=1e-12)
    assert adapter.write_structure("conf.gro", GRO, _geometry(dto)) == GRO
    edited = _geometry(dto)
    edited["positions"][0][2] += 0.1
    output = adapter.write_structure("conf.gro", GRO, edited)
    assert output.splitlines()[0] == GRO.splitlines()[0]
    for before, after in zip(GRO.splitlines()[2:4], output.splitlines()[2:4], strict=True):
        assert before[:20] == after[:20] and before[44:] == after[44:]
    np.testing.assert_allclose(
        adapter.read_structure("conf.gro", output)["positions"], edited["positions"], atol=1e-12
    )


def test_gro_ambiguous_elements_and_unrepresentable_precision_block():
    adapter = MdWorkbenchAdapter()
    ambiguous = GRO.replace(b"MOL      O", b"MOL     OW")
    dto = adapter.read_structure("conf.gro", ambiguous)
    assert not dto["editable"] and "topology_mapping" in dto["blockers"][0]
    edited = _geometry(adapter.read_structure("conf.gro", GRO))
    edited["positions"][0][0] += 0.0001
    with pytest.raises(ScientificEditError, match="precision"):
        adapter.write_structure("conf.gro", GRO, edited)


def test_mdp_updates_preserve_unknown_settings_comments_and_recompile_notice():
    adapter = MdWorkbenchAdapter()
    content = b"; original comment\r\nintegrator = md\r\ndt = 0.002 ; ps comment\r\ncustom-field = custom value\r\n"
    output = adapter.write_parameters("run.mdp", content, {"updates": {"dt": 0.001, "nsteps": 100}})
    assert b"custom-field = custom value\r\n" in output and b"; original comment\r\n" in output
    dto = adapter.read_parameters("run.mdp", output)
    values = {field["key"]: field["value"] for field in dto["fields"]}
    assert values["dt"] == "0.001" and values["nsteps"] == "100"
    assert dto["metadata"]["requires_tpr_recompile"]
    assert adapter.write_parameters("run.mdp", content, {"updates": {}}) == content
