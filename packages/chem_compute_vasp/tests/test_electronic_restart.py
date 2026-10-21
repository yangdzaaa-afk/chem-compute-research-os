from __future__ import annotations

import ast
import struct
from pathlib import Path

import pytest
from chem_compute_vasp.electronic_restart import validate_restart

from chem_compute_vasp import checkpoint_probe

POSCAR = "H\n1\n5 0 0\n0 5 0\n0 0 5\nH\n1\nDirect\n0 0 0\n"


def wave(path, *, truncate=False):
    data = bytearray(4 * 128)
    struct.pack_into("<3d", data, 0, 128, 1, 45200)
    struct.pack_into("<12d", data, 128, 1, 1, 300, 5, 0, 0, 0, 5, 0, 0, 0, 5)
    path.write_bytes(data[:-1] if truncate else data)


def test_wavecar_header_dimensions_hash_and_truncation(tmp_path):
    path = tmp_path / "WAVECAR"
    wave(path)
    (tmp_path / "OUTCAR").write_text("NKPTS = 1 NBANDS = 1\n")
    metadata = checkpoint_probe.inspect_directory(str(tmp_path), ["WAVECAR"])
    assert metadata["WAVECAR"]["nbands"] == 1
    assert validate_restart("ENCUT=300\nISPIN=1\n", POSCAR, metadata, "wavefunction") == {
        "ISTART": 1,
        "ICHARG": 0,
        "NBANDS": 1,
    }
    wave(path, truncate=True)
    with pytest.raises(ValueError, match="truncated"):
        checkpoint_probe.inspect_directory(str(tmp_path), ["WAVECAR"])


def test_charge_grid_and_explicit_restart(tmp_path):
    path = tmp_path / "CHGCAR"
    path.write_text(POSCAR + "\n2 1 1\n1.0 2.0\n")
    metadata = {"CHGCAR": checkpoint_probe.inspect_file(str(path), "CHGCAR")}
    assert validate_restart("ENCUT=300", POSCAR, metadata, "charge") == {"ISTART": 0, "ICHARG": 1}
    path.write_text(POSCAR + "\n2 1 1\n1.0\n")
    with pytest.raises(ValueError, match="truncated"):
        checkpoint_probe.inspect_file(str(path), "CHGCAR")


@pytest.mark.parametrize(
    "incar,error",
    [
        ("ENCUT=400", "parameters"),
        ("ENCUT=300; ISIF=3", "fixed_cell"),
        ("ENCUT=300; LSORBIT=.TRUE.", "specialized"),
        ("ENCUT=300; NBANDS=2", "nbands"),
    ],
)
def test_checkpoint_incompatible_settings_rejected(tmp_path, incar, error):
    path = tmp_path / "WAVECAR"
    wave(path)
    metadata = {"WAVECAR": checkpoint_probe.inspect_file(str(path), "WAVECAR")}
    with pytest.raises(ValueError, match=error):
        validate_restart(incar, POSCAR, metadata, "wavefunction")


def test_remote_probe_stays_python36_compatible():
    ast.parse(Path(checkpoint_probe.__file__).read_text(), feature_version=(3, 6))


def test_charge_augmentation_and_magnetization_are_complete(tmp_path):
    path = tmp_path / "CHGCAR"
    density = POSCAR + "\n2 1 1\n1.0 2.0\naugmentation occupancies 1 2\n0.1 0.2\n"
    path.write_text(density + "\n2 1 1\n0.1 0.2\naugmentation occupancies 1 2\n0.3 0.4\n")
    details = checkpoint_probe.inspect_file(str(path), "CHGCAR")
    assert details["augmentation_blocks"] == 2
    assert validate_restart("ISPIN=2", POSCAR, {"CHGCAR": details}, "charge")["ICHARG"] == 1
    with pytest.raises(ValueError, match="magnetization"):
        validate_restart("ISPIN=1", POSCAR, {"CHGCAR": details}, "charge")
    path.write_text(density + "\n2 1 1\n0.1\n")
    with pytest.raises(ValueError, match="truncated"):
        checkpoint_probe.inspect_file(str(path), "CHGCAR")
    path.write_text(density + "augmentation occupancies 1 2\n0.3\n")
    with pytest.raises(ValueError, match="truncated"):
        checkpoint_probe.inspect_file(str(path), "CHGCAR")
