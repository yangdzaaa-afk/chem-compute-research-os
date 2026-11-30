"""Cluster-side VASP recovery using the installed VASPKIT and shared audits."""

from __future__ import annotations

import hashlib
import json
import math
import posixpath
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from chem_compute_vasp.daily_science import _read_single_vasp, compare_geometry_text, incar_values
from chem_compute_vasp.force_metrics import poscar_mask_text
from chem_compute_vasp.vaspkit_runtime import (
    VASPKIT_FIXED_STRUCTURE,
    vaspkit_task_error,
    vaspkit_version_from_output,
)
from chem_mcp_shared import (
    quote_linux,
    remote_python_functions,
)
from servers import structure, vasp
from servers.structure import parse_poscar, resolve_selective_dynamics_policy
from servers.vasp import (
    parse_potcar_metadata_bytes,
    vaspkit_constraint_menu,
    vaspkit_constraint_readback,
)


def analysis_script(*, root, workdir, task, inputs, outputs, timeout, analysis_dir):
    config = {"root": root, "workdir": workdir, "task": task,
              "inputs": inputs, "outputs": outputs, "timeout": timeout, "analysis_dir": analysis_dir}
    helpers = remote_python_functions(
        vaspkit_task_error, vaspkit_version_from_output, _run_vaspkit,
        vaspkit_table_summary, vaspkit_band_gap_summary, analyze_on_cluster,
    )
    return "\n".join([
        "set -euo pipefail",
        "python3 - " + quote_linux(json.dumps(config)) + " <<'PY'",
        "import hashlib, json, math, re, shutil, subprocess, sys, tempfile",
        "from pathlib import Path",
        helpers,
        "print(json.dumps(analyze_on_cluster(json.loads(sys.argv[1])), allow_nan=False))",
        "PY",
    ])


def vaspkit_table_summary(name, lines):
    rows = 0
    last_row = None
    label_header = False
    for raw in lines:
        fields = raw.split()
        if name == "KLABELS" and fields[:1] == ["K-Label"]:
            label_header = True
            continue
        if not fields or fields[0].startswith(("#", "*")):
            continue
        if name == "KLABELS" and len(fields) >= 2:
            fields = fields[1:]
        try:
            row = [float(field) for field in fields]
        except ValueError as exc:
            raise ValueError("vaspkit_table_unparseable:" + name) from exc
        if len(row) < (1 if name == "KLABELS" else 2) or not all(map(math.isfinite, row)):
            raise ValueError("vaspkit_table_unparseable:" + name)
        rows += 1
        last_row = row
    min_rows = 2 if name in {"BAND.dat", "REFORMATTED_BAND.dat"} else 1
    if rows < min_rows or (name == "KLABELS" and not label_header):
        raise ValueError("vaspkit_table_unparseable:" + name)
    return {"rows": rows, "last_abscissa": last_row[0], "last_ordinates": last_row[1:5]}


def vaspkit_band_gap_summary(output, fermi=None):
    rows = {}
    for name, label in (
        ("band_gap_ev", "Band Gap (eV)"), ("vbm_ev", "Eigenvalue of VBM (eV)"),
        ("cbm_ev", "Eigenvalue of CBM (eV)"), ("fermi_energy_ev", "Fermi Energy (eV)"),
    ):
        match = re.search(r"(?m)^\s*" + re.escape(label) + r":([^\r\n]+)", output)
        if match:
            try:
                values = [float(field) for field in match[1].split()]
            except ValueError:
                return None
        elif name == "fermi_energy_ev" and fermi is not None:
            values = [fermi]
        else:
            return None
        if len(values) not in {1, 2, 3} or not all(map(math.isfinite, values)):
            return None
        rows[name] = values
    count = len(rows["band_gap_ev"])
    if any(len(values) != count for values in rows.values()):
        return None
    summary = {name: values[-1] for name, values in rows.items()}
    character = re.search(r"(?m)^\s*Band Character:\s*([^\r\n]+)", output)
    if character:
        summary["band_character"] = character[1].strip()
    if count > 1:
        summary["spin_channels"] = {
            spin: {name: values[index] for name, values in rows.items()}
            for index, spin in enumerate(("up", "down", "total")[:count])
        }
        if count == 2:
            summary = {key: value for key, value in summary.items() if key not in rows}
    for name, label in (
        ("vbm_cbm_band_indexes", "Band Indexes"),
        ("vbm_cbm_kpoint_indexes", "Kpt Indexes"),
    ):
        match = re.search(r"(?m)^\s*" + label + r" of VBM & CBM:\s*(\d+)\s+(\d+)", output)
        if match:
            summary[name] = [int(match[1]), int(match[2])]
    return summary


def analyze_on_cluster(config):
    scratch = None
    keep = False
    try:
        root, source = Path(config["root"]), Path(config["workdir"])
        if (
            source.resolve() != source or root.resolve() != root
            or root not in source.parents or not source.is_dir()
        ):
            raise ValueError("remote_vaspkit_workdir_unavailable_or_unsafe")
        inputs = {}
        input_identity = {}
        for name in config["inputs"]:
            path = source / name
            if path.is_symlink() or not path.is_file() or path.stat().st_size == 0:
                raise ValueError("remote_vaspkit_input_missing_or_unsafe:" + name)
            stat = path.stat()
            inputs[name] = (stat.st_ino, stat.st_size, stat.st_mtime_ns)
            digest = hashlib.sha256()
            with path.open("rb") as file:
                for block in iter(lambda: file.read(1024 * 1024), b""):
                    digest.update(block)
            input_identity[name] = {"sha256": digest.hexdigest(), "bytes": stat.st_size, "path": str(path)}
        task = config["task"]
        timeout = config["timeout"]
        destination = Path(config["analysis_dir"])
        if (destination.parent != root / "analyses" or destination.resolve() != destination
                or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*_\d{2,}", destination.name)):
            raise ValueError("remote_vaspkit_analysis_directory_invalid")
        scratch = Path(tempfile.mkdtemp(prefix="chem-vaspkit-" + task + "-"))
        for name in inputs:
            (scratch / name).symlink_to(source / name)
        output = _run_vaspkit(scratch, ["vaspkit", "-task", task], timeout=timeout)
        version = vaspkit_version_from_output(output)
        for name, identity in inputs.items():
            path = source / name
            stat = path.stat()
            if path.is_symlink() or (stat.st_ino, stat.st_size, stat.st_mtime_ns) != identity:
                raise ValueError("remote_vaspkit_input_changed:" + name)
        if task == "911":
            with (source / "DOSCAR").open(encoding="utf-8", errors="replace") as doscar:
                for _ in range(5):
                    doscar.readline(65536)
                fermi = float(doscar.readline(65536).split()[3])
            summary = vaspkit_band_gap_summary(output, fermi)
            if summary is None:
                raise ValueError("vaspkit_band_gap_summary_not_parseable")
            return {"status": "completed", "version": version, "artifacts": [],
                    "analysis_summary": summary, "files_written": False, "exit_code": 0,
                    "input_identity": input_identity}
        expected = config["outputs"]
        if task == "116":
            with (source / "INCAR").open(encoding="utf-8", errors="replace") as incar:
                settings = incar.read(1024 * 1024)
            spin_values = re.findall(
                r"(?im)(?:^|;)\s*ISPIN\s*=\s*([12])\b",
                re.sub(r"[#!][^\r\n]*", "", settings),
            )
            stem = "LDOS_ELEMENTS" if version == "1.3.0" else "PDOS_ELEMENTS"
            suffixes = ["_UP.dat", "_DW.dat"] if spin_values[-1:] == ["2"] else [".dat"]
            expected = [stem + suffix for suffix in suffixes]
        artifacts = []
        for name in expected:
            path = scratch / name
            if path.is_symlink() or not path.is_file() or path.stat().st_size == 0:
                raise ValueError("remote_vaspkit_output_missing:" + name)
            with path.open(encoding="utf-8") as file:
                summary = vaspkit_table_summary(name, file)
            digest = hashlib.sha256()
            with path.open("rb") as file:
                for block in iter(lambda: file.read(1024 * 1024), b""):
                    digest.update(block)
            artifacts.append({"name": name, "path": str(path), "size": path.stat().st_size,
                              "sha256": digest.hexdigest(), "summary": summary, "exists": True})
        destination.parent.mkdir(exist_ok=True)
        destination.mkdir(exist_ok=True)
        for item in artifacts:
            path = destination / item["name"]
            if path.exists() or path.is_symlink():
                if path.is_symlink() or not path.is_file():
                    raise ValueError("remote_vaspkit_analysis_destination_conflict")
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                if digest != item["sha256"]:
                    raise ValueError("remote_vaspkit_analysis_destination_conflict")
            else:
                try:
                    with path.open("xb") as output_file, Path(item["path"]).open("rb") as input_file:
                        shutil.copyfileobj(input_file, output_file)
                except FileExistsError:
                    if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest() != item["sha256"]:
                        raise ValueError("remote_vaspkit_analysis_destination_conflict") from None
            item["path"] = str(path)
            readback = hashlib.sha256()
            with path.open("rb") as output_file:
                for block in iter(lambda: output_file.read(1024 * 1024), b""):
                    readback.update(block)
            if readback.hexdigest() != item["sha256"]:
                raise ValueError("remote_vaspkit_analysis_readback_conflict")
        return {"status": "completed", "version": version, "artifacts": artifacts,
                "files_written": True, "exit_code": 0, "output_dir": str(destination),
                "source_dir": str(source), "task": task, "temporary_cleanup": "removed",
                "input_identity": input_identity}
    except (ValueError, IndexError, OSError) as exc:
        detail = str(exc)
        blocker = detail if re.fullmatch(r"[a-z][a-zA-Z0-9_:.]+", detail) else "remote_vaspkit_analysis_failed"
        return {"status": "failed", "blockers": [blocker], "artifacts": [], "files_written": False}
    finally:
        if scratch is not None and not keep:
            shutil.rmtree(str(scratch), ignore_errors=True)


def recovery_script(source, arguments, record, *, old, new):
    spec = dict(source.get("scientific_spec") or {})
    if spec.get("frozen_parent_path"):
        from servers.authorization import assert_no_reparse_path

        root = Path(source["project_root"]).resolve()
        path = Path(spec.pop("frozen_parent_path")).absolute()
        assert_no_reparse_path(root, path)
        if not path.is_file() or not 0 < path.stat().st_size <= 32_768:
            raise ValueError("remote_geometry_frozen_reference_unavailable_or_oversized")
        spec["frozen_parent_text"] = path.read_text(encoding="utf-8")
    input_hashes = {
        name: details["sha256"].removeprefix("sha256:")
        for name, details in (record.get("input_identity") or {}).items()
        if name in {"POSCAR", "INCAR", "KPOINTS", "POTCAR"} and details.get("sha256")
    }
    family = vasp.normalize_potential_family(
        arguments.get("potential_family") or source.get("potential_family")
    )
    raw_mapping = arguments.get("potential_mapping", source.get("potential_mapping"))
    mapping = vasp.normalize_potential_mapping(raw_mapping)
    if raw_mapping is not None and (
        not mapping
        or any(
            not re.fullmatch(r"[A-Z][a-z]?", element)
            or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_.]*", potential)
            for element, potential in mapping.items()
        )
    ):
        raise ValueError("vaspkit_potential_mapping_invalid")
    config = {
        "root": posixpath.normpath(source["remote_root"]),
        "old": posixpath.normpath(old),
        "new": posixpath.normpath(new),
        "spec": spec,
        "policy": arguments.get("selective_dynamics_policy"),
        "family": family,
        "mapping": mapping,
        "parent_hashes": input_hashes,
    }
    helpers = remote_python_functions(
        _read_single_vasp,
        poscar_mask_text,
        compare_geometry_text,
        incar_values,
        structure.invert_3x3,
        structure.cart_to_frac,
        structure.frac_to_cart,
        parse_poscar,
        structure.normalize_selective_dynamics_policy,
        structure.infer_slab_layers,
        resolve_selective_dynamics_policy,
        vasp.poscar_geometry_matches,
        vaspkit_constraint_menu,
        vaspkit_constraint_readback,
        parse_potcar_metadata_bytes,
        vaspkit_version_from_output,
        vaspkit_task_error,
        _read_source,
        _run_vaspkit,
        _potential_matches,
        _recover_in_workdir,
        recover_on_cluster,
    )
    return "\n".join([
        "set -euo pipefail",
        "python3 - " + quote_linux(json.dumps(config, ensure_ascii=True)) + " <<'PY'",
        "import hashlib, io, json, math, re, shutil, subprocess, sys, tempfile",
        "from pathlib import Path",
        f"VASPKIT_FIXED_STRUCTURE = {VASPKIT_FIXED_STRUCTURE!r}",
        helpers,
        "print(json.dumps(recover_on_cluster(json.loads(sys.argv[1])), allow_nan=False))",
        "PY",
    ])


def _read_source(folder, name, limit=8_000_000):
    path = folder / name
    if path.is_symlink() or not path.is_file():
        raise ValueError("remote_recovery_missing_or_unsafe:" + name)
    with path.open("rb") as file:
        data = file.read(limit + 1)
    if not 0 < len(data) <= limit:
        raise ValueError("remote_recovery_empty_or_oversized:" + name)
    return data


def _run_vaspkit(folder, args, menu=None, timeout=45):
    try:
        result = subprocess.run(
            args, cwd=str(folder), input=menu or "", encoding="utf-8", errors="replace",
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout,
        )
    except FileNotFoundError as exc:
        raise ValueError("remote_vaspkit_or_pty_unavailable") from exc
    except subprocess.TimeoutExpired as exc:
        raise ValueError("remote_vaspkit_timeout") from exc
    error = vaspkit_task_error(result.stdout)
    if error:
        raise ValueError(error)
    if result.returncode:
        raise ValueError("remote_vaspkit_nonzero_exit")
    return result.stdout


def _potential_matches(metadata, symbols, config):
    mapping = {
        item["element"]: item["potential"] for item in metadata.get("potential_mapping") or []
    }
    family = (metadata.get("potential_family") or "").replace("PAW_", "", 1)
    return (
        metadata["symbols"] == symbols
        and metadata["dataset_end_count"] == len(symbols)
        and set(mapping) == set(symbols)
        and bool(family)
        and (not config["family"] or family == config["family"])
        and (config["mapping"] is None or mapping == config["mapping"])
    )


def _recover_in_workdir(scratch, contents, potcar, symbols, config):
    for name, data in contents.items():
        (scratch / name).write_bytes(data)
    constraint = None
    version = None
    if config["policy"] is not None:
        original = parse_poscar(scratch / "POSCAR")
        resolved = resolve_selective_dynamics_policy(original, config["policy"])
        if resolved["status"] != "PASS":
            raise ValueError(",".join(resolved["blockers"]))
        if resolved["expected_fixed_indices"]:
            version = vaspkit_version_from_output(_run_vaspkit(scratch, ["vaspkit", "-help"]))
            menu = vaspkit_constraint_menu(resolved, version=version)
            _run_vaspkit(
                scratch, ["script", "-qefc", "stty -echo && exec vaspkit", "/dev/null"],
                "\n".join([*menu, "0", "0"]) + "\n",
            )
            generated = _read_source(scratch, VASPKIT_FIXED_STRUCTURE)
            fixed = scratch / VASPKIT_FIXED_STRUCTURE
            blocker = vaspkit_constraint_readback(
                original, parse_poscar(fixed), resolved["expected_flags"]
            )
            if blocker:
                raise ValueError(blocker)
            fixed.replace(scratch / "POSCAR")
            contents["POSCAR"] = generated
            constraint = {
                **resolved["summary"], "task_code": "402", "menu_mode": menu[3],
                "version": version, "status": "verified", "interactive_transport": "remote_tty",
            }
        else:
            if any(not all(row) for row in original["selective_flags"]):
                raise ValueError("vaspkit_constraint_cannot_clear_all_flags")
            constraint = {**resolved["summary"], "status": "verified", "mode": "all_atoms_mobile"}
    metadata = parse_potcar_metadata_bytes(potcar or b"")
    if potcar and _potential_matches(metadata, symbols, config):
        action = "reused_parent"
        (scratch / "POTCAR").write_bytes(potcar)
    else:
        mapping = config["mapping"]
        if mapping is None:
            _run_vaspkit(scratch, ["vaspkit", "-task", "103"])
        else:
            if set(mapping) != set(symbols):
                raise ValueError("vaspkit_potential_mapping_species_mismatch")
            _run_vaspkit(scratch, ["vaspkit"], "\n".join(["104", *(mapping[s] for s in symbols)]) + "\n")
        potcar = _read_source(scratch, "POTCAR", 64 * 1024 * 1024)
        metadata = parse_potcar_metadata_bytes(potcar)
        if not _potential_matches(metadata, symbols, config):
            raise ValueError("remote_geometry_potcar_verification_failed")
        action = "generated_with_vaspkit"
    contents["POTCAR"] = potcar
    identity = {}
    for name, expected in contents.items():
        actual = _read_source(scratch, name, 64 * 1024 * 1024 if name == "POTCAR" else 8_000_000)
        digest = hashlib.sha256(actual).hexdigest()
        if digest != hashlib.sha256(expected).hexdigest():
            raise ValueError("remote_geometry_input_changed:" + name)
        identity[name] = {"sha256": digest, "bytes": len(actual)}

    return identity, constraint, {
        "action": action, "content_redacted": True,
        "potential_family": metadata["potential_family"],
        "potential_mapping": metadata["potential_mapping"],
        "dataset_end_count": metadata["dataset_end_count"],
        "titles": re.findall(r"(?m)^\s*TITEL\s*=\s*([^\r\n]{1,160})", potcar.decode("latin-1")),
        **identity["POTCAR"],
    }


def recover_on_cluster(config):
    try:
        root, parent, child = (Path(config[key]) for key in ("root", "old", "new"))
        if any(path.resolve() != path for path in (root, parent, child)):
            raise ValueError("remote_recovery_path_identity_conflict")
        if not parent.is_dir() or root not in parent.parents or root not in child.parents:
            raise ValueError("remote_recovery_path_outside_project")
        if child == parent or parent in child.parents or child.exists():
            raise ValueError("remote_recovery_destination_conflict")
        geometry = _read_source(parent, "CONTCAR")
        original = _read_source(parent, "POSCAR")
        contents = {
            "INCAR": _read_source(parent, "INCAR"), "KPOINTS": _read_source(parent, "KPOINTS"),
            "POSCAR": geometry,
        }
        potcar_path = parent / "POTCAR"
        potcar = (
            _read_source(parent, "POTCAR", 64 * 1024 * 1024)
            if potcar_path.exists() or potcar_path.is_symlink() else None
        )
        parent_data = dict(contents, POSCAR=original, POTCAR=potcar)
        for name, digest in config["parent_hashes"].items():
            if not parent_data[name] or hashlib.sha256(parent_data[name]).hexdigest() != digest:
                raise ValueError("remote_recovery_parent_input_changed:" + name)
        settings = incar_values(contents["INCAR"].decode("utf-8"))
        if settings.get("ISTART", "0") != "0" or settings.get("ICHARG", "2") != "2":
            raise ValueError("geometry_restart_requires_explicit_fresh_electronic_start")
        reference = original.decode("utf-8")
        current = geometry.decode("utf-8")
        check = compare_geometry_text(reference, current, config["spec"])
        if check["blockers"]:
            return {"status": "blocked", "blockers": check["blockers"], "geometry": check}
        # Use element groups in the VASP 5/6 header to verify licensed datasets.
        symbols = current.splitlines()[5].split()
        if any(not re.fullmatch(r"[A-Z][a-z]?", symbol) for symbol in symbols):
            raise ValueError("remote_geometry_potcar_species_header_invalid")
        child.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".chem-vasp-recover-", dir=str(child.parent)) as temp:
            scratch = Path(temp) / "inputs"
            scratch.mkdir()
            identity, constraint, potential = _recover_in_workdir(
                scratch, contents, potcar, symbols, config
            )
            for item in scratch.iterdir():
                if item.name not in identity:
                    if item.is_dir() and not item.is_symlink():
                        shutil.rmtree(str(item))
                    else:
                        item.unlink()
            # GNU mv with -T avoids nesting the bundle in a concurrent destination.
            subprocess.run(["mv", "-nT", "--", str(scratch), str(child)], check=True)
            if scratch.exists():
                raise ValueError("remote_recovery_destination_conflict")
        return {
            "status": "prepared", "readback_verified": True,
            "geometry": check, "input_identity": identity,
            "source_contcar_sha256": hashlib.sha256(geometry).hexdigest(),
            "selective_dynamics_policy": constraint, "potcar": potential,
        }
    except ImportError:
        return {"status": "blocked", "blockers": ["remote_geometry_requires_ase_and_numpy"]}
    except (ValueError, IndexError, KeyError, OSError, subprocess.SubprocessError) as exc:
        detail = str(exc)
        blocker = detail if re.fullmatch(r"[a-z][a-z0-9_:,A-Z]+", detail) else "remote_geometry_recovery_failed"
        return {"status": "blocked", "blockers": blocker.split(",")}
