from __future__ import annotations

import json
from pathlib import Path

from chem_compute_core.text_hygiene import (
    TextHygienePolicy,
    normalize_text_inputs_in_workdir,
    scan_text_inputs_in_workdir,
    write_text_lf,
)


def test_text_hygiene_detects_and_fixes_crlf_vasp_gaussian_and_slurm(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "task"
    workdir.mkdir()
    incar = workdir / "INCAR"
    gjf = workdir / "input.gjf"
    script = workdir / "submit.sbatch"
    incar.write_bytes(b"ENCUT = 450\r\nISMEAR = 0\r\n")
    gjf.write_bytes(b"\xef\xbb\xbf%chk=a.chk\r\n#p wb97xd/def2svp\r\n\r\n0 1\r\nH 0 0 0\r\n")
    script.write_bytes(b"#!/bin/bash\r\n#SBATCH --nodes=1\r\n")

    audit = scan_text_inputs_in_workdir(workdir)

    assert audit.status == "BLOCK"
    assert {finding.issue for finding in audit.findings} == {"crlf", "utf8_bom"}

    normalized = normalize_text_inputs_in_workdir(workdir, mode="submit")

    assert normalized.status == "ok"
    assert not incar.read_bytes().count(b"\r\n")
    assert not gjf.read_bytes().startswith(b"\xef\xbb\xbf")
    assert script.read_bytes().startswith(b"#!/bin/bash\n")
    assert b"/bin/bash\r" not in script.read_bytes()
    assert {record.action for record in normalized.provenance} == {
        "normalized_lf",
        "removed_utf8_bom",
    }
    assert {record.file_name for record in normalized.provenance} >= {
        "INCAR",
        "input.gjf",
        "submit.sbatch",
    }
    assert all(record.timestamp_utc.endswith("Z") for record in normalized.provenance)


def test_text_hygiene_keeps_lf_files_and_binary_files_unchanged(tmp_path: Path) -> None:
    workdir = tmp_path / "task"
    workdir.mkdir()
    incar = workdir / "INCAR"
    binary = workdir / "WAVECAR"
    incar.write_bytes(b"ENCUT = 450\n")
    binary_payload = b"\x00\x01\r\nbinary\xff"
    binary.write_bytes(binary_payload)

    audit = scan_text_inputs_in_workdir(workdir)
    normalized = normalize_text_inputs_in_workdir(workdir, mode="submit")

    assert audit.status == "ok"
    assert audit.findings == []
    assert normalized.provenance == []
    assert binary.read_bytes() == binary_payload


def test_text_hygiene_submit_blocks_unrepairable_encoding_errors(tmp_path: Path) -> None:
    workdir = tmp_path / "task"
    workdir.mkdir()
    gjf = workdir / "input.gjf"
    gjf.write_bytes(b"#p wb97xd/def2svp\ncomment with latin1 byte \xff\n")

    audit = scan_text_inputs_in_workdir(workdir)
    normalized = normalize_text_inputs_in_workdir(workdir, mode="submit")

    assert audit.status == "BLOCK"
    assert audit.findings[0].issue == "utf8_decode_error"
    assert normalized.status == "BLOCK"
    assert normalized.provenance == []
    assert gjf.read_bytes().endswith(b"\xff\n")


def test_text_hygiene_handles_potcar_only_when_declared_safe_text(tmp_path: Path) -> None:
    workdir = tmp_path / "task"
    workdir.mkdir()
    potcar = workdir / "POTCAR"
    potcar.write_bytes(b"PAW_PBE H\r\nEND\r\n")

    default_audit = scan_text_inputs_in_workdir(workdir)
    default_normalized = normalize_text_inputs_in_workdir(workdir, mode="submit")

    assert default_audit.findings == []
    assert default_normalized.provenance == []
    assert potcar.read_bytes() == b"PAW_PBE H\r\nEND\r\n"

    safe_policy = TextHygienePolicy(treat_potcar_as_text_input=True)
    safe_audit = scan_text_inputs_in_workdir(workdir, policy=safe_policy)
    safe_normalized = normalize_text_inputs_in_workdir(
        workdir,
        mode="submit",
        policy=safe_policy,
    )

    assert safe_audit.status == "BLOCK"
    assert safe_audit.findings[0].file_name == "POTCAR"
    assert safe_normalized.provenance[0].file_name == "POTCAR"
    assert b"\r\n" not in potcar.read_bytes()


def test_text_hygiene_covers_xtb_crest_control_input_and_lammps_data(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "task"
    workdir.mkdir()
    control = workdir / "control"
    crest_input = workdir / "input"
    lammps_data = workdir / "structure.data"
    control.write_bytes(b"$chrg 0\r\n")
    crest_input.write_bytes(b"coord=geom.xyz\r\n")
    lammps_data.write_bytes(b"LAMMPS data file\r\n")

    audit = scan_text_inputs_in_workdir(
        workdir,
        policy=TextHygienePolicy(preflight_issue_status="WARN"),
    )
    normalized = normalize_text_inputs_in_workdir(workdir, mode="submit")

    assert audit.status == "WARN"
    assert {(finding.file_name, finding.role) for finding in audit.findings} == {
        ("control", "xtb_crest:text_input"),
        ("input", "xtb_crest:text_input"),
        ("structure.data", "lammps:data"),
    }
    assert {record.file_name for record in normalized.provenance} == {
        "control",
        "input",
        "structure.data",
    }
    assert b"\r\n" not in control.read_bytes()
    assert b"\r\n" not in crest_input.read_bytes()
    assert b"\r\n" not in lammps_data.read_bytes()


def test_write_text_lf_uses_lf_without_platform_default_newlines(tmp_path: Path) -> None:
    output = tmp_path / "manifest.json"

    write_text_lf(output, json.dumps({"status": "ok"}, indent=2))

    assert output.read_bytes().endswith(b"}\n")
    assert b"\r\n" not in output.read_bytes()
