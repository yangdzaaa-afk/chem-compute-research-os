from __future__ import annotations

import json
from hashlib import sha256
from pathlib import Path

import pytest
from chem_compute_vasp.neb_continuation_staging import (
    VaspNebContinuationStagingError,
    VaspNebContinuationStagingRequest,
    VaspNebContinuationStagingService,
)


def _write_poscar(path: Path, *, symbol: str = "Cu") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"fixture\n1.0\n3.0 0.0 0.0\n0.0 3.0 0.0\n0.0 0.0 10.0\n{symbol}\n1\nDirect\n0.0 0.0 0.0\n",
        encoding="utf-8",
    )


def _continuation_root(tmp_path: Path) -> Path:
    source = tmp_path / "continuation"
    source.mkdir()
    (source / "INCAR").write_text(
        "IMAGES = 2\nLCLIMB = .TRUE.\nSPRING = -5\nIBRION = 3\nPOTIM = 0\n"
        "IOPT = 3\nEDIFFG = -0.03\nNSW = 240\nLWAVE = .FALSE.\nLCHARG = .FALSE.\n",
        encoding="utf-8",
    )
    (source / "KPOINTS").write_text("Gamma\n0\nGamma\n1 1 1\n0 0 0\n", encoding="utf-8")
    (source / "POTCAR").write_bytes(b"POTCAR fixture bytes must not be returned")
    (source / "POTCAR.manifest.json").write_text(
        json.dumps(
            {
                "content_hashes": ["sha256:" + "a" * 64],
                "element_order": ["Cu"],
                "policy_ref": "potcar-policy.fixture",
                "potential_refs": ["PBE/Cu"],
            },
            sort_keys=True,
            separators=(",", ":"),
        ),
        encoding="utf-8",
    )
    (source / "submit.vasp").write_text("#!/bin/sh\nvasp_std\n", encoding="utf-8")
    _write_poscar(source / "00" / "POSCAR")
    _write_poscar(source / "01" / "CONTCAR")
    _write_poscar(source / "02" / "CONTCAR")
    _write_poscar(source / "03" / "POSCAR")
    return source


def _request(source: Path, tmp_path: Path) -> VaspNebContinuationStagingRequest:
    return VaspNebContinuationStagingRequest(
        source_root=source.absolute(),
        staging_root=(tmp_path / "staging").absolute(),
        task_id="cu-fe-neb-continuation.fixture",
        neb_images=2,
        submit_script_name="submit.vasp",
    )


def test_neb_continuation_staging_rewrites_internal_contcars_without_exposing_potcar(
    tmp_path: Path,
) -> None:
    source = _continuation_root(tmp_path)
    service = VaspNebContinuationStagingService()
    plan = service.plan(_request(source, tmp_path))

    receipt = service.materialize(plan)

    assert receipt.already_materialized is False
    assert receipt.staged_locator.is_dir()
    assert (receipt.staged_locator / "01" / "POSCAR").read_bytes() == (
        source / "01" / "CONTCAR"
    ).read_bytes()
    assert (receipt.staged_locator / "02" / "POSCAR").read_bytes() == (
        source / "02" / "CONTCAR"
    ).read_bytes()
    assert {binding.label for binding in receipt.input_manifest.files} == {
        "00/POSCAR",
        "01/POSCAR",
        "02/POSCAR",
        "03/POSCAR",
        "INCAR",
        "KPOINTS",
        "POTCAR",
        "POTCAR.manifest.json",
        "NEB_IMAGES.manifest.json",
        "submit.sh",
    }
    assert (
        receipt.input_manifest.structure_sha256
        == sha256((receipt.staged_locator / "NEB_IMAGES.manifest.json").read_bytes()).hexdigest()
    )
    assert (
        receipt.input_manifest.script_sha256
        == sha256((receipt.staged_locator / "submit.sh").read_bytes()).hexdigest()
    )
    assert (receipt.staged_locator / "submit.sh").read_bytes() == (
        source / "submit.vasp"
    ).read_bytes()
    lineage = (receipt.staged_locator / "NEB_IMAGES.manifest.json").read_text(encoding="utf-8")
    assert "01/CONTCAR" in lineage
    assert "POTCAR fixture bytes" not in lineage
    assert service.materialize(plan).already_materialized is True


def test_neb_continuation_staging_blocks_incar_image_drift(tmp_path: Path) -> None:
    source = _continuation_root(tmp_path)
    incar = source / "INCAR"
    incar.write_text(
        incar.read_text(encoding="utf-8").replace("IMAGES = 2", "IMAGES = 3"), encoding="utf-8"
    )

    with pytest.raises(VaspNebContinuationStagingError, match="continuation_incar_images_mismatch"):
        VaspNebContinuationStagingService().plan(_request(source, tmp_path))


def test_neb_continuation_staging_blocks_species_drift(tmp_path: Path) -> None:
    source = _continuation_root(tmp_path)
    _write_poscar(source / "02" / "CONTCAR", symbol="Fe")

    with pytest.raises(
        VaspNebContinuationStagingError, match="continuation_species_or_atom_count_mismatch"
    ):
        VaspNebContinuationStagingService().plan(_request(source, tmp_path))
