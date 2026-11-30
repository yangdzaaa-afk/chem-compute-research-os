"""Existing VASP input, kpoint and potential ordering validation."""

from __future__ import annotations

import hashlib
import importlib.util
import math
import re
from pathlib import Path

from chem_compute_vasp.daily_inputs import parse_potcar_metadata as parse_potcar_metadata
from chem_compute_vasp.daily_science import incar_values
from chem_compute_vasp.text_output import parse_poscar_summary
from chem_mcp_shared import JsonDict, normalize_remote_target, optional_string

from servers.vasp_incar_profiles import DEFAULT_BAND_LINE_PATH


def vasp_validate_input_set(arguments: JsonDict) -> JsonDict:
    from servers.vasp_campaign_paths import snapshot_remote_single_vasp_workdir
    from servers.vasp_compute_audit import parse_vasp_audit_poscar
    from servers.vasp_input_contracts import (
        build_vasp_input_file_manifest,
        build_vasp_input_identity_manifest,
        validate_vasp_input_identity_manifest,
    )
    from servers.vasp_recovery import replace_snapshot_prefix
    from servers.vasp_values import is_remote_backend

    if is_remote_backend(arguments.get("backend")):
        target = normalize_remote_target(optional_string(arguments.get("target")))
        source_workdir = str(arguments["workdir"])
        snapshot = snapshot_remote_single_vasp_workdir(
            source_workdir=source_workdir,
            target=target,
            fixture_mode=optional_string(arguments.get("remote_fixture_mode")),
            max_file_bytes=int(arguments.get("remote_max_file_bytes") or 2_000_000),
            prefix="chem_compute_vasp_validate_",
            remote_root=optional_string(arguments.get("remote_root")),
        )
        local_arguments = dict(arguments)
        local_arguments["backend"] = "local"
        local_arguments["workdir"] = str(snapshot["local_workdir"])
        local_arguments["remote_file_metadata"] = {
            str(item.get("name")): dict(item)
            for item in snapshot.get("files", [])
            if item.get("name")
        }
        result = vasp_validate_input_set(local_arguments)
        result["backend"] = "remote"
        result["target"] = target
        result["source_workdir"] = source_workdir
        result["snapshot_workdir"] = str(snapshot["local_workdir"])
        result["remote"] = {
            "status": snapshot["status"],
            "files": snapshot.get("files", []),
            "execution": snapshot.get("execution", {}),
        }
        for file_info in result.get("files", {}).values():
            if file_info.get("path"):
                file_info["snapshot_path"] = file_info["path"]
                file_info["path"] = replace_snapshot_prefix(
                    str(file_info["path"]), str(snapshot["local_workdir"]), source_workdir
                )
        structure_summary = result.get("structure")
        if isinstance(structure_summary, dict) and structure_summary.get("path"):
            structure_summary["snapshot_path"] = structure_summary["path"]
            structure_summary["path"] = replace_snapshot_prefix(
                str(structure_summary["path"]), str(snapshot["local_workdir"]), source_workdir
            )
        remote_exists = {
            str(item.get("name")): bool(item.get("exists")) for item in snapshot.get("files", [])
        }
        missing_after_metadata = []
        for name, file_info in result.get("files", {}).items():
            if remote_exists.get(str(name)):
                file_info["exists"] = True
            elif not file_info.get("exists"):
                missing_after_metadata.append(str(name))
        result["problems"] = [
            problem for problem in result.get("problems", []) if problem != "missing_required_files"
        ]
        if missing_after_metadata:
            result["problems"].append("missing_required_files")
        result["status"] = "ok" if not result["problems"] else "invalid"
        result["workdir"] = source_workdir
        return result
    workdir = Path(str(arguments["workdir"])).resolve()
    required = ["INCAR", "POSCAR", "KPOINTS", "POTCAR"]
    files = {name: workdir / name for name in required}
    missing = [name for name, path in files.items() if not path.exists()]
    problems: list[str] = []
    warnings: list[str] = []
    if files["POTCAR"].exists():
        potcar_size = files["POTCAR"].stat().st_size
        if potcar_size <= 0:
            problems.append("empty_potcar")
        warnings.append("POTCAR is licensed material; verify provenance and do not commit it")
    if files["INCAR"].exists():
        incar = incar_values(files["INCAR"].read_text(encoding="utf-8", errors="replace"))
        if "ENCUT" not in incar:
            warnings.append("INCAR missing explicit ENCUT")
        if "EDIFF" not in incar:
            warnings.append("INCAR missing explicit EDIFF")
    if files["KPOINTS"].exists():
        kpoints = files["KPOINTS"].read_text(encoding="utf-8", errors="replace").strip()
        if not kpoints:
            problems.append("empty_kpoints")
    structure_summary = None
    if files["POSCAR"].exists():
        structure_summary = parse_vasp_audit_poscar(files["POSCAR"])
        problems.extend(str(problem) for problem in structure_summary.get("problems") or [])
        selective_policy = arguments.get("selective_dynamics_policy")
        if selective_policy is not None:
            try:
                structure_module = importlib.import_module("servers.structure")
                parsed_structure = structure_module.parse_poscar(files["POSCAR"])
                policy_audit = structure_module.audit_selective_dynamics_policy(
                    parsed_structure, selective_policy
                )
                if policy_audit.get("status") == "PASS":
                    structure_summary["selective_dynamics_policy"] = policy_audit["summary"]
                problems.extend(policy_audit.get("blockers") or [])
            except (OSError, TypeError, ValueError):
                problems.append("selective_dynamics_policy_poscar_invalid")
    remote_file_metadata = arguments.get("remote_file_metadata")
    if missing and isinstance(remote_file_metadata, dict):
        missing = [
            name
            for name in missing
            if not bool(
                (remote_file_metadata.get(name) or {}).get("exists")
                or (remote_file_metadata.get(name) or {}).get("fetched")
            )
        ]
        if not missing:
            problems = [problem for problem in problems if problem != "missing_required_files"]
    if missing:
        problems.append("missing_required_files")
    current_manifest = build_vasp_input_identity_manifest(
        file_manifest=build_vasp_input_file_manifest(
            workdir, remote_file_metadata=remote_file_metadata
        ),
        task_family=optional_string(arguments.get("task_family")) or "unspecified",
        poscar_path=files["POSCAR"],
        potcar_path=files["POTCAR"],
        potential_family=optional_string(arguments.get("potential_family")),
        potential_mapping=arguments.get("potential_mapping"),
    )
    problems.extend(str(item) for item in current_manifest.get("blockers") or [])
    potcar_validation_path = files["POTCAR"]
    if not potcar_validation_path.is_file() and (workdir / "POTCAR.symbols").is_file():
        potcar_validation_path = workdir / "POTCAR.symbols"
    if files["POSCAR"].is_file() and potcar_validation_path.is_file():
        potcar_order = vasp_potcar_verify_order(
            {
                "poscar_path": str(files["POSCAR"]),
                "potcar_path": str(potcar_validation_path),
                "potential_family": arguments.get("potential_family"),
                "potential_mapping": arguments.get("potential_mapping"),
            }
        )
        if potcar_order.get("status") != "ok":
            problems.extend(str(item) for item in potcar_order.get("problems") or [])
    expected_manifest = arguments.get("expected_manifest")
    identity_check = {"status": "not_requested", "blockers": []}
    if isinstance(expected_manifest, dict):
        identity_check = validate_vasp_input_identity_manifest(
            expected_manifest=expected_manifest,
            actual_manifest=current_manifest,
            workdir=workdir,
            task_family=optional_string(arguments.get("task_family")),
        )
        problems.extend(identity_check["blockers"])
    return {
        "status": "ok" if not problems else "invalid",
        "backend": "local",
        "workdir": str(workdir),
        "files": {
            name: {"path": str(path), "exists": path.exists()} for name, path in files.items()
        },
        "structure": structure_summary,
        "problems": problems,
        "warnings": warnings,
        "input_manifest": current_manifest,
        "input_manifest_check": identity_check,
    }


def vasp_kpoints_plan(arguments: JsonDict) -> JsonDict:
    strategy = str(arguments.get("strategy") or "").strip().lower().replace("_", "-")
    mesh_value = arguments.get("mesh", [1, 1, 1])
    shift_value = arguments.get("shift", [0, 0, 0])
    problems = []
    if (
        not isinstance(mesh_value, (list, tuple))
        or len(mesh_value) != 3
        or any(type(value) is not int or value < 1 for value in mesh_value)
    ):
        problems.append("mesh_must_contain_three_positive_integers")
        mesh = []
    else:
        mesh = list(mesh_value)
    if (
        not isinstance(shift_value, (list, tuple))
        or len(shift_value) != 3
        or any(
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(float(value))
            for value in shift_value
        )
    ):
        problems.append("shift_must_contain_three_finite_numbers")
        shift = []
    else:
        shift = [float(value) for value in shift_value]
    if strategy in {"line", "line-mode", "band"}:
        raw_line_path = arguments.get("line_path", DEFAULT_BAND_LINE_PATH)
        points = arguments.get("points_per_segment", 20)
        line_path, line_path_problems = validate_kpoints_line_path(raw_line_path)
        problems.extend(line_path_problems)
        if type(points) is not int or points < 1:
            problems.append("points_per_segment_must_be_positive_integer")
    elif strategy not in {
        "gamma",
        "gamma-only",
        "monkhorst",
        "monkhorst-pack",
        "mp",
        "slab-2d",
        "slab",
        "2d",
    }:
        problems.append("unsupported_kpoints_strategy")
    if problems:
        return {
            "status": "invalid",
            "strategy": strategy,
            "blockers": ["invalid_kpoints"],
            "problems": sorted(set(problems)),
            "content": None,
            "can_promote_to_success": False,
        }
    if strategy in {"gamma", "gamma-only"}:
        mesh = [1, 1, 1]
        shift = [0.0, 0.0, 0.0]
        content = "Gamma\n0\nGamma\n1 1 1\n0 0 0\n"
        mode = "Gamma"
    elif strategy in {"monkhorst", "monkhorst-pack", "mp"}:
        content = f"Monkhorst-Pack\n0\nMonkhorst-Pack\n{mesh[0]} {mesh[1]} {mesh[2]}\n{shift[0]:g} {shift[1]:g} {shift[2]:g}\n"
        mode = "Monkhorst-Pack"
    elif strategy in {"slab-2d", "slab", "2d"}:
        mesh[2] = 1
        shift = [0.0, 0.0, 0.0]
        content = f"Slab 2D Gamma centered\n0\nGamma\n{mesh[0]} {mesh[1]} 1\n0 0 0\n"
        mode = "Slab-2D"
    else:
        content = (
            "\n".join(["Line-mode band path", str(points), "Line-mode", "reciprocal", *line_path])
            + "\n"
        )
        mode = "Line-mode"
    return {
        "status": "ok",
        "strategy": strategy,
        "mode": mode,
        "mesh": mesh,
        "shift": shift,
        "points_per_segment": points if mode == "Line-mode" else None,
        "line_path": line_path if mode == "Line-mode" else None,
        "content": content,
        "can_promote_to_success": False,
    }


def validate_kpoints_line_path(value: object) -> tuple[list[str], list[str]]:
    if not isinstance(value, (list, tuple)):
        return [], ["line_path_must_be_a_list_of_points"]
    points: list[str] = []
    segment_lengths: list[int] = []
    current_segment = 0
    problems = []
    for item in value:
        if not isinstance(item, str):
            problems.append("line_path_point_must_be_text")
            continue
        point = item.strip()
        if not point:
            if current_segment:
                segment_lengths.append(current_segment)
                current_segment = 0
                points.append("")
            continue
        fields = point.split()
        if len(fields) != 4:
            problems.append("line_path_point_requires_label_and_three_coordinates")
            continue
        try:
            coordinates = [float(field) for field in fields[1:]]
        except ValueError:
            problems.append("line_path_coordinates_must_be_numeric")
            continue
        if not all(math.isfinite(value) for value in coordinates):
            problems.append("line_path_coordinates_must_be_finite")
            continue
        if not re.fullmatch(r"[^\s]+", fields[0]):
            problems.append("line_path_label_invalid")
            continue
        points.append(point)
        current_segment += 1
    if current_segment:
        segment_lengths.append(current_segment)
    if sum(segment_lengths) < 2:
        problems.append("line_path_requires_at_least_two_points")
    if any(length < 2 for length in segment_lengths):
        problems.append("line_path_segment_requires_at_least_two_points")
    return points, problems


def vasp_potcar_verify_order(arguments: JsonDict) -> JsonDict:
    from servers.vasp_campaign_paths import snapshot_remote_single_vasp_workdir
    from servers.vasp_values import is_remote_backend, path_name, path_parent

    if is_remote_backend(arguments.get("backend")):
        target = normalize_remote_target(optional_string(arguments.get("target")))
        source_poscar = str(arguments["poscar_path"])
        source_potcar = str(arguments["potcar_path"])
        source_workdir = path_parent(source_poscar)
        snapshot = snapshot_remote_single_vasp_workdir(
            source_workdir=source_workdir,
            target=target,
            fixture_mode=optional_string(arguments.get("remote_fixture_mode")),
            max_file_bytes=int(arguments.get("remote_max_file_bytes") or 2_000_000),
            prefix="chem_compute_vasp_potcar_",
            remote_root=optional_string(arguments.get("remote_root")),
        )
        local_arguments = dict(arguments)
        local_arguments["backend"] = "local"
        local_arguments["poscar_path"] = str(snapshot["local_workdir"] / path_name(source_poscar))
        local_potcar = snapshot["local_workdir"] / path_name(source_potcar)
        if not local_potcar.exists() and (snapshot["local_workdir"] / "POTCAR.symbols").exists():
            local_potcar = snapshot["local_workdir"] / "POTCAR.symbols"
        local_arguments["potcar_path"] = str(local_potcar)
        # The safe proxy contains only VRHFIN/TITEL lines; completeness belongs to
        # the original POTCAR metadata carried by the snapshot protocol.
        local_arguments["require_complete"] = False
        result = vasp_potcar_verify_order(local_arguments)
        remote_potcar_metadata = next(
            (
                item
                for item in snapshot.get("files", [])
                if isinstance(item, dict) and item.get("name") == "POTCAR"
            ),
            {},
        )
        remote_hash = optional_string(remote_potcar_metadata.get("sha256"))
        remote_size = remote_potcar_metadata.get("size")
        remote_dataset_end_count = remote_potcar_metadata.get("dataset_end_count")
        result["potcar_sha256"] = (
            "sha256:" + remote_hash.lower()
            if remote_hash and re.fullmatch(r"[0-9a-fA-F]{64}", remote_hash)
            else None
        )
        result["potcar_byte_size"] = (
            remote_size if type(remote_size) is int and remote_size > 0 else None
        )
        result["potcar_dataset_end_count"] = (
            remote_dataset_end_count
            if type(remote_dataset_end_count) is int and remote_dataset_end_count >= 0
            else None
        )
        if not result["potcar_sha256"] or result["potcar_byte_size"] is None:
            result.setdefault("problems", []).append("potcar_remote_integrity_metadata_unverified")
        if arguments.get("require_complete"):
            if result["potcar_dataset_end_count"] is None:
                result.setdefault("problems", []).append("potcar_dataset_terminator_unverified")
            elif result["potcar_dataset_end_count"] != len(result.get("poscar_symbols") or []):
                result.setdefault("problems", []).append("potcar_dataset_terminator_mismatch")
        result["problems"] = sorted(set(result.get("problems") or []))
        result["status"] = "ok" if not result["problems"] else "invalid"
        result["backend"] = "remote"
        result["target"] = target
        result["source_poscar_path"] = source_poscar
        result["source_potcar_path"] = source_potcar
        result["snapshot_poscar_path"] = local_arguments["poscar_path"]
        result["snapshot_potcar_path"] = local_arguments["potcar_path"]
        result["poscar_path"] = source_poscar
        result["potcar_path"] = source_potcar
        result["remote"] = {
            "status": snapshot["status"],
            "files": snapshot.get("files", []),
            "execution": snapshot.get("execution", {}),
        }
        return result
    poscar_path = Path(str(arguments["poscar_path"])).resolve()
    potcar_path = Path(str(arguments["potcar_path"])).resolve()
    poscar_summary = parse_poscar_summary(poscar_path)
    if not poscar_summary:
        return {
            "status": "invalid",
            "problems": ["poscar_unparseable"],
            "poscar_path": str(poscar_path),
            "can_promote_to_success": False,
        }
    potcar_metadata = parse_potcar_metadata(potcar_path)
    potcar_symbols = {
        "symbols": potcar_metadata["symbols"],
        "entry_count": potcar_metadata["entry_count"],
    }
    expected = poscar_summary["symbols"]
    actual = potcar_symbols["symbols"]
    problems = []
    if actual != expected:
        problems.append("potcar_symbol_order_mismatch")
    if len(actual) != len(expected):
        problems.append("potcar_entry_count_mismatch")
    if arguments.get("require_complete") and potcar_metadata["dataset_end_count"] != len(expected):
        problems.append("potcar_dataset_terminator_mismatch")
    expected_family = optional_string(arguments.get("potential_family"))
    actual_family = optional_string(potcar_metadata.get("potential_family"))
    if expected_family:
        if not actual_family:
            problems.append("potential_family_unverified")
        elif normalize_potential_family(expected_family) != normalize_potential_family(
            actual_family
        ):
            problems.append("potential_family_mismatch")
    expected_mapping = normalize_potential_mapping(arguments.get("potential_mapping"))
    if arguments.get("potential_mapping") is not None:
        if expected_mapping is None or set(expected_mapping) != set(expected):
            problems.append("potential_mapping_species_mismatch")
        elif not potcar_metadata.get("potential_mapping"):
            problems.append("potential_mapping_unverified")
        else:
            actual_mapping = {
                str(item["element"]): str(item["potential"])
                for item in potcar_metadata["potential_mapping"]
            }
            if any(actual_mapping.get(symbol) != expected_mapping[symbol] for symbol in expected):
                problems.append("potential_mapping_mismatch")
    poscar_raw = poscar_path.read_bytes()
    potcar_raw = potcar_path.read_bytes() if potcar_path.is_file() else b""
    return {
        "status": "ok" if not problems else "invalid",
        "backend": "local",
        "poscar_path": str(poscar_path),
        "potcar_path": str(potcar_path),
        "poscar_symbols": expected,
        "potcar_symbols": actual,
        "species_order": expected,
        "potential_family": actual_family,
        "potential_mapping": potcar_metadata.get("potential_mapping"),
        "poscar_sha256": "sha256:" + hashlib.sha256(poscar_raw).hexdigest(),
        "poscar_byte_size": len(poscar_raw),
        "potcar_sha256": "sha256:" + hashlib.sha256(potcar_raw).hexdigest(),
        "potcar_byte_size": len(potcar_raw),
        "content_redacted": True,
        "content_preview": None,
        "problems": problems,
        "can_promote_to_success": False,
    }


def render_incar(settings: dict[str, str]) -> str:
    return "".join(f"{key} = {value}\n" for key, value in sorted(settings.items()))


def parse_potcar_symbols(path: Path) -> JsonDict:
    if not path.exists():
        return {"path": str(path), "symbols": [], "entry_count": 0}
    text = path.read_text(encoding="utf-8", errors="replace")
    symbols = [
        match.group(1) for match in re.finditer(r"VRHFIN\s*=\s*([A-Za-z][A-Za-z]?)\s*:", text)
    ]
    if not symbols:
        symbols = [
            match.group(1)
            for match in re.finditer(r"TITEL\s*=\s*PAW(?:_[A-Z]+)?\s+([A-Za-z][A-Za-z]?)\b", text)
        ]
    return {"path": str(path), "symbols": symbols, "entry_count": len(symbols)}


def normalize_potential_family(value: object) -> str | None:
    text = optional_string(value)
    if not text:
        return None
    normalized = text.upper().replace("-", "_")
    return normalized[4:] if normalized.startswith("PAW_") else normalized


def normalize_potential_mapping(value: object) -> dict[str, str] | None:
    if value is None:
        return None
    if not isinstance(value, dict) or any(
        not isinstance(symbol, str)
        or not symbol.strip()
        or not isinstance(potential, str)
        or not potential.strip()
        for symbol, potential in value.items()
    ):
        return None
    return {symbol.strip(): potential.strip() for symbol, potential in value.items()}
