import hashlib
from types import SimpleNamespace

import numpy as np
import pytest
from chem_compute_core.contracts import ArtifactReceipt
from pymatgen.electronic_structure.core import OrbitalType, Spin

from chem_compute_vasp import dos


def artifact(tmp_path):
    path = tmp_path / "vasprun.xml"
    path.write_text("<modeling/>")
    return ArtifactReceipt(
        artifact_id="xml",
        uri=str(path),
        sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        byte_size=path.stat().st_size,
        media_type="application/xml",
        role="output",
    )


@pytest.fixture
def parsed(monkeypatch):
    total = SimpleNamespace(
        energies=np.array([3.0, 4.0, 5.0]),
        densities={Spin.up: np.array([1.0, 2.0, 3.0]), Spin.down: np.array([2.0, 4.0, 6.0])},
    )
    complete = SimpleNamespace(
        pdos={"site": {}},
        get_spd_dos=lambda: {OrbitalType.s: total},
        get_element_spd_dos=lambda el: {OrbitalType.d: total},
    )
    run = SimpleNamespace(
        tdos=total, efermi=4.0, parameters={}, complete_dos=complete, atomic_symbols=["Fe", "O"]
    )
    monkeypatch.setattr(dos, "_load_vasprun", lambda path: run)
    return run


@pytest.mark.parametrize(
    "projection,elements,labels",
    [
        ("total", [], ["Total ↑", "Total ↓"]),
        ("spd", [], ["Total ↑", "Total ↓", "s ↑", "s ↓"]),
        ("element_spd", ["Fe"], ["Total ↑", "Total ↓", "Fe d ↑", "Fe d ↓"]),
    ],
)
def test_dos_reference_spin_projection_and_source(tmp_path, parsed, projection, elements, labels):
    source = artifact(tmp_path)
    result = dos.parse_vasp_dos(source, projection=projection, elements=elements)
    assert result["source_sha256"] == source.sha256
    assert result["fermi_energy_ev"] == 4.0
    assert result["energy_reference"] == "E-E_F"
    assert result["y_axis_unit"] == "states/eV/cell"
    assert [s["label"] for s in result["series"]] == labels
    assert result["series"][1]["points"] == [[-1.0, 2.0], [0.0, 4.0], [1.0, 6.0]]
    assert result["sampled"] is False


@pytest.mark.parametrize(
    "case,code",
    [
        ("fermi", "fermi"),
        ("nan", "finite"),
        ("missing", "missing"),
        ("pdos", "projection"),
        ("partial", "data_invalid"),
        ("soc", "noncollinear"),
        ("grid", "grid"),
        ("length", "shape"),
        ("points", "point_limit"),
    ],
)
def test_dos_rejects_unusable_arrays(tmp_path, parsed, case, code):
    if case == "fermi":
        parsed.efermi = None
    if case == "nan":
        parsed.tdos.densities[Spin.up][1] = np.nan
    if case == "missing":
        parsed.tdos = None
    if case == "pdos":
        parsed.complete_dos.pdos = {}
    if case == "partial":
        parsed.dos_has_errors = True
    if case == "soc":
        parsed.parameters["LNONCOLLINEAR"] = True
    if case == "grid":
        parsed.tdos.energies = np.array([3.0, 5.0, 4.0])
    if case == "length":
        parsed.tdos.densities[Spin.up] = np.array([1.0])
    if case == "points":
        parsed.tdos.energies = np.arange(10001.0)
    with pytest.raises(ValueError, match=code):
        dos.parse_vasp_dos(artifact(tmp_path), projection="spd")


def test_dos_source_must_match_before_and_after_parse(tmp_path, parsed, monkeypatch):
    source = artifact(tmp_path)
    with pytest.raises(ValueError, match="hash"):
        dos.parse_vasp_dos(source.model_copy(update={"sha256": "0" * 64}))

    def changing(path):
        path.write_text("<changed/>")
        return parsed

    monkeypatch.setattr(dos, "_load_vasprun", changing)
    with pytest.raises(ValueError, match="artifact"):
        dos.parse_vasp_dos(source)


def test_dos_selection_and_budget_fail_before_parsing(tmp_path, parsed):
    source = artifact(tmp_path)
    for projection, elements in [
        ("bad", []),
        ("element_spd", []),
        ("element_spd", ["Fe"] * 5),
        ("total", ["Fe"]),
    ]:
        with pytest.raises(ValueError, match="selection"):
            dos.parse_vasp_dos(source, projection=projection, elements=elements)
    with pytest.raises(ValueError, match="element_missing"):
        dos.parse_vasp_dos(source, projection="element_spd", elements=["Cu"])
    with pytest.raises(ValueError, match="size_limit"):
        dos.parse_vasp_dos(source.model_copy(update={"byte_size": 128_000_001}))


def test_dos_bad_xml_is_explicit(tmp_path):
    source = artifact(tmp_path)
    with pytest.raises(ValueError, match="xml_parse_failed"):
        dos.parse_vasp_dos(source)


def test_dos_unpolarized_and_incomplete_spin_channels(tmp_path, parsed):
    parsed.tdos.densities.pop(Spin.down)
    result = dos.parse_vasp_dos(artifact(tmp_path))
    assert [s["label"] for s in result["series"]] == ["Total"]
    assert result["series"][0]["spin"] == "unpolarized"
    parsed.parameters["ISPIN"] = 2
    with pytest.raises(ValueError, match="spin_channels_missing"):
        dos.parse_vasp_dos(artifact(tmp_path))


def test_dos_total_payload_budget_and_projection_grid(tmp_path, parsed):
    parsed.tdos.energies = np.arange(10000.0)
    parsed.complete_dos.get_spd_dos = lambda: {
        k: parsed.tdos for k in (OrbitalType.s, OrbitalType.p, OrbitalType.d)
    }
    with pytest.raises(ValueError, match="total_point_limit"):
        dos.parse_vasp_dos(artifact(tmp_path), projection="spd")
    parsed.tdos.energies = np.array([3.0, 4.0, 5.0])
    other = SimpleNamespace(energies=np.array([3.0, 4.1, 5.0]), densities=parsed.tdos.densities)
    parsed.complete_dos.get_spd_dos = lambda: {OrbitalType.s: other}
    with pytest.raises(ValueError, match="grid_mismatch"):
        dos.parse_vasp_dos(artifact(tmp_path), projection="spd")
