"""Existing explicit INCAR profiles and runbook selection."""

from __future__ import annotations

import re
from pathlib import Path, PurePosixPath

from chem_compute_core.monitor_snapshot import MonitorLogObservation, MonitorSnapshotReceipt
from chem_compute_core.transport_observation import TransportPathStatus
from chem_compute_vasp.daily_inputs import int_or_none as int_or_none
from chem_mcp_shared import JsonDict, optional_string


def vasp_validate_incar_profile(arguments: JsonDict) -> JsonDict:
    from servers.vasp_neb_observation import (
        _remote_vasp_neb_snapshot,
        _resolve_vasp_neb_parser_input,
        _trusted_remote_vasp_workdir,
    )

    location, workdir, target = _resolve_vasp_neb_parser_input(arguments)
    profile = normalize_profile(str(arguments["profile"]))
    require_runbook_profile = bool(arguments.get("require_runbook_profile", True))
    if location == "remote":
        assert isinstance(workdir, str) and target is not None
        snapshot = _remote_vasp_neb_snapshot(
            arguments,
            remote_workdir=workdir,
            target=target,
        )
        trusted_root = _trusted_remote_vasp_workdir(snapshot, remote_workdir=workdir)
        incar_log = _snapshot_root_parser_log(snapshot, workdir, trusted_root, "INCAR")
        runbook_log = _snapshot_root_parser_log(snapshot, workdir, trusted_root, "runbook.md")
        incar_text = _observed_monitor_log_text(incar_log)
        if arguments.get("runbook") is not None:
            runbook_text = str(arguments.get("runbook") or "")
        else:
            runbook_text = _observed_monitor_log_text(runbook_log)
        result = validate_incar_profile_text(
            incar_text=incar_text,
            runbook_text=runbook_text,
            profile=profile,
            require_runbook_profile=require_runbook_profile,
        )
        blockers = list(result["blockers"])
        if incar_log is None or not incar_text:
            blockers.append("incar_snapshot_missing")
        elif incar_log.truncated:
            blockers.append("incar_snapshot_truncated")
        if arguments.get("runbook") is None and runbook_log is not None and runbook_log.truncated:
            blockers.append("runbook_snapshot_truncated")
        return {
            **result,
            "status": "ok" if not blockers else "invalid",
            "workdir": workdir,
            "remote_workdir": workdir,
            "target": target,
            "blockers": list(dict.fromkeys(blockers)),
            "transport_receipt": snapshot.transport_receipt.model_dump(mode="json"),
        }
    assert isinstance(workdir, Path)
    incar_path = workdir / "INCAR"
    incar_text = (
        incar_path.read_text(encoding="utf-8", errors="replace") if incar_path.exists() else ""
    )
    runbook_text = read_runbook_argument(arguments.get("runbook"), workdir)
    return {
        **validate_incar_profile_text(
            incar_text=incar_text,
            runbook_text=runbook_text,
            profile=profile,
            require_runbook_profile=require_runbook_profile,
        ),
        "workdir": str(workdir),
    }


def _snapshot_root_parser_log(
    snapshot: MonitorSnapshotReceipt,
    remote_workdir: str,
    trusted_root: PurePosixPath,
    logical_name: str,
) -> MonitorLogObservation | None:
    requested_path = str(PurePosixPath(remote_workdir) / logical_name)
    matches = [
        log
        for log in snapshot.logs
        if log.logical_name == logical_name
        and log.source_ref.startswith("parser_file:")
        and log.path_observation.requested_path == requested_path
    ]
    if len(matches) > 1:
        raise ValueError(f"duplicate remote parser-file observation: {logical_name}")
    if not matches:
        return None
    match = matches[0]
    resolved_path = match.path_observation.resolved_path
    if resolved_path is not None and PurePosixPath(resolved_path) != trusted_root / logical_name:
        raise ValueError("remote root parser-file resolved path violates the trusted workdir")
    return match


def _observed_monitor_log_text(log: MonitorLogObservation | None) -> str:
    if log is None:
        return ""
    path_observation = log.path_observation
    if (
        path_observation.status != TransportPathStatus.OBSERVED
        or path_observation.exists is not True
    ):
        return ""
    return str(log.tail)


def validate_incar_profile_text(
    *,
    incar_text: str,
    runbook_text: str,
    profile: str,
    require_runbook_profile: bool,
) -> JsonDict:
    from servers.vasp_family_checks import parse_incar_text

    if profile not in INCAR_PROFILES:
        raise ValueError(f"unsupported INCAR profile: {profile}")
    incar = parse_incar_text(incar_text)
    rules = INCAR_PROFILES[profile]
    blockers = []
    warnings = []
    for key in rules.get("required", []):
        if key not in incar:
            blockers.append(f"missing_required_{key.lower()}")
    for key in rules.get("recommended", []):
        if key not in incar:
            warnings.append(f"missing_recommended_{key.lower()}")
    for key, allowed in rules.get("allowed_values", {}).items():
        if key in incar and normalize_incar_value(incar[key]) not in allowed:
            blockers.append(f"{key.lower()}_value_not_allowed")
    for key, forbidden in rules.get("forbidden_values", {}).items():
        if key in incar and normalize_incar_value(incar[key]) in forbidden:
            blockers.append(f"{key.lower()}_value_forbidden")
    for key in rules.get("positive_integer", []):
        value = int_or_none(incar.get(key))
        if value is None or value <= 0:
            blockers.append(f"{key.lower()}_must_be_positive")
    for key in rules.get("nonnegative_float", []):
        value = float_or_none(incar.get(key)) if key in incar else None
        if key in incar and (value is None or value < 0):
            blockers.append(f"{key.lower()}_must_be_nonnegative")
    for key, minimum in rules.get("minimum_float", {}).items():
        value = float_or_none(incar.get(key)) if key in incar else None
        if key in incar and (value is None or value < float(minimum)):
            blockers.append(f"{key.lower()}_below_minimum")
    apply_profile_combination_rules(profile, incar, blockers, warnings)
    declared_profiles = extract_runbook_profiles(runbook_text)
    method_declared = profile in declared_profiles
    if not declared_profiles and require_runbook_profile:
        blockers.append("runbook_missing_method_profile")
    elif declared_profiles and not method_declared:
        blockers.append("runbook_method_profile_conflict")
    return {
        "status": "ok" if not blockers else "invalid",
        "profile": profile,
        "blockers": blockers,
        "warnings": warnings,
        "settings_seen": {
            key: incar.get(key)
            for key in sorted(set(rules.get("required", []) + rules.get("recommended", [])))
        },
        "method_profile_declared": method_declared,
        "declared_profiles": declared_profiles,
    }


def normalize_profile(profile: str) -> str:
    return {
        "dos_band": "dos",
        "band_structure": "band",
        "md": "aimd",
        "hse06": "hse",
        "soc_magnetism": "soc",
        "frequency": "phonon",
        "freq": "phonon",
    }.get(profile.strip().lower().replace("-", "_"), profile.strip().lower().replace("-", "_"))


def normalize_incar_value(value: str) -> str:
    return value.split()[0].strip().strip(".").upper()


def float_or_none(value: str | None) -> float | None:
    if value is None:
        return None
    try:
        return float(value.split()[0])
    except (ValueError, IndexError):
        return None


def extract_runbook_profiles(text: str) -> list[str]:
    profiles = []
    for match in re.finditer(
        r"\b(?:method_profile|profile)\s*[:=]\s*([A-Za-z0-9_.-]+)", text, flags=re.I
    ):
        profile = normalize_profile(match.group(1))
        if profile not in profiles:
            profiles.append(profile)
    return profiles


def apply_profile_combination_rules(
    profile: str, incar: dict[str, str], blockers: list[str], warnings: list[str]
) -> None:
    from servers.vasp_output_routes import truthy

    nsw = int_or_none(incar.get("NSW"))
    ibrion = normalize_incar_value(incar["IBRION"]) if "IBRION" in incar else None
    isif = normalize_incar_value(incar["ISIF"]) if "ISIF" in incar else None
    if profile == "static" and nsw not in {0, None}:
        blockers.append("static_requires_nsw_zero")
    if profile in {"relax", "slab", "adsorption"} and nsw == 0:
        blockers.append(f"{profile}_requires_ionic_steps")
    if profile == "relax" and ibrion == "-1":
        blockers.append("relax_requires_ionic_optimizer")
    if profile == "slab" and isif and isif not in {"2", "4"}:
        warnings.append("slab_isif_should_not_relax_cell_by_default")
    if profile == "adsorption" and isif and isif not in {"2"}:
        warnings.append("adsorption_isif_should_keep_cell_fixed")
    if profile == "neb" and ibrion not in {"1", "2", "3"}:
        blockers.append("neb_requires_supported_optimizer_ibrion")
    if profile in {"dos", "band"} and nsw != 0:
        blockers.append(f"{profile}_requires_nsw_zero")
    if profile == "dos" and int_or_none(incar.get("NEDOS")) in {None, 0}:
        blockers.append("dos_requires_positive_nedos")
    if profile == "band" and "KPOINTS" in incar:
        warnings.append("band_kpoints_should_be_path_file_not_incar")
    if profile == "aimd":
        if nsw is None or nsw <= 0:
            blockers.append("aimd_requires_positive_nsw")
        if float_or_none(incar.get("POTIM")) in {None, 0.0}:
            blockers.append("aimd_requires_positive_potim")
    if profile == "phonon":
        if ibrion not in {"5", "6", "7", "8"}:
            blockers.append("phonon_requires_supported_ibrion")
        nfree = int_or_none(incar.get("NFREE"))
        if nfree is not None and nfree <= 0:
            blockers.append("phonon_requires_positive_nfree")
    if profile == "soc" and not truthy(incar.get("LSORBIT")):
        blockers.append("soc_requires_lsorbit_true")
    if profile == "hse" and not truthy(incar.get("LHFCALC")):
        blockers.append("hse_requires_lhfcalc_true")


def read_runbook_argument(raw: object, workdir: Path) -> str:
    if raw:
        candidate = Path(str(raw))
        if candidate.exists():
            return candidate.read_text(encoding="utf-8", errors="replace")
        return str(raw)
    default = workdir / "runbook.md"
    if default.exists():
        return default.read_text(encoding="utf-8", errors="replace")
    return ""


def infer_profile_from_runbook_argument(raw: object, workdir: Path) -> str | None:
    raw_text = optional_string(raw)
    if raw_text:
        candidate = normalize_profile(raw_text)
        aliases = {
            "group_lightweight_final_standard": "group_lightweight_final",
            "group_lightweight_standard": "group_lightweight_final",
        }
        candidate = aliases.get(candidate, candidate)
        if candidate in INCAR_PROFILES:
            return candidate
    declared_profiles = extract_runbook_profiles(read_runbook_argument(raw, workdir))
    return declared_profiles[0] if declared_profiles else None


INCAR_PROFILES: dict[str, JsonDict] = {
    "static": {
        "required": ["ENCUT", "EDIFF", "NSW"],
        "recommended": ["ISMEAR", "SIGMA", "LCHARG", "LWAVE"],
        "allowed_values": {"NSW": {"0"}},
        "nonnegative_float": ["SIGMA"],
    },
    "relax": {
        "required": ["ENCUT", "EDIFF", "EDIFFG", "IBRION", "NSW", "ISIF"],
        "recommended": ["ISMEAR", "SIGMA"],
        "positive_integer": ["NSW"],
        "nonnegative_float": ["SIGMA"],
        "forbidden_values": {"IBRION": {"-1"}},
    },
    "slab": {
        "required": ["ENCUT", "EDIFF", "ISMEAR", "SIGMA"],
        "recommended": ["LDIPOL", "IDIPOL", "EDIFFG"],
        "nonnegative_float": ["SIGMA"],
    },
    "adsorption": {
        "required": ["ENCUT", "EDIFF", "ISMEAR", "SIGMA", "EDIFFG"],
        "recommended": ["LDIPOL", "IDIPOL", "IBRION", "NSW"],
        "positive_integer": ["NSW"],
        "nonnegative_float": ["SIGMA"],
    },
    "neb": {
        "required": ["ENCUT", "EDIFF", "IMAGES", "IBRION", "POTIM"],
        "recommended": ["LCLIMB", "EDIFFG", "SPRING"],
        "positive_integer": ["IMAGES"],
        "minimum_float": {"POTIM": 0.0},
    },
    "dos": {
        "required": ["ENCUT", "EDIFF", "NSW", "ICHARG", "LORBIT", "NEDOS"],
        "recommended": ["ISMEAR", "SIGMA"],
        "allowed_values": {"NSW": {"0"}, "ICHARG": {"11"}},
        "positive_integer": ["NEDOS"],
        "nonnegative_float": ["SIGMA"],
    },
    "band": {
        "required": ["ENCUT", "EDIFF", "NSW", "ICHARG"],
        "recommended": ["LORBIT", "LWAVE"],
        "allowed_values": {"NSW": {"0"}, "ICHARG": {"11"}},
    },
    "aimd": {
        "required": ["ENCUT", "EDIFF", "NSW", "POTIM", "TEBEG"],
        "recommended": ["TEEND", "SMASS", "MDALGO"],
        "positive_integer": ["NSW"],
        "minimum_float": {"POTIM": 0.0},
    },
    "phonon": {
        "required": ["ENCUT", "EDIFF", "IBRION", "NFREE"],
        "recommended": ["POTIM"],
        "allowed_values": {"IBRION": {"5", "6", "7", "8"}},
        "positive_integer": ["NFREE"],
        "nonnegative_float": ["POTIM"],
    },
    "soc": {
        "required": ["ENCUT", "EDIFF", "LSORBIT", "MAGMOM"],
        "recommended": ["SAXIS", "LNONCOLLINEAR"],
        "allowed_values": {"LSORBIT": {"T", "TRUE", "1", "YES"}},
    },
    "hse": {
        "required": ["ENCUT", "EDIFF", "LHFCALC", "HFSCREEN"],
        "recommended": ["AEXX", "ALGO", "TIME", "PRECFOCK"],
        "allowed_values": {"LHFCALC": {"T", "TRUE", "1", "YES"}},
    },
    "group_lightweight_final": {
        "required": ["ENCUT", "EDIFF", "PREC"],
        "recommended": ["ISMEAR", "SIGMA"],
        "allowed_values": {"ENCUT": {"400"}, "PREC": {"NORMAL"}},
        "nonnegative_float": ["SIGMA"],
    },
}


DEFAULT_BAND_LINE_PATH = ["G 0.0 0.0 0.0", "X 0.5 0.0 0.0", "M 0.5 0.5 0.0", "G 0.0 0.0 0.0"]


_GROUP_RELAXATION_SCF_DEFAULTS = {"NELMIN": "5", "NELM": "200"}


INCAR_PROFILE_DEFAULTS: dict[str, dict[str, str]] = {
    "static": {
        "ENCUT": "400",
        "EDIFF": "1E-5",
        "NSW": "0",
        "ISMEAR": "0",
        "SIGMA": "0.05",
        "LCHARG": ".TRUE.",
        "LWAVE": ".TRUE.",
    },
    "relax": {
        **_GROUP_RELAXATION_SCF_DEFAULTS,
        "ENCUT": "400",
        "EDIFF": "1E-5",
        "EDIFFG": "-0.03",
        "IBRION": "2",
        "NSW": "80",
        "ISIF": "2",
        "ISMEAR": "0",
        "SIGMA": "0.05",
    },
    "slab": {
        **_GROUP_RELAXATION_SCF_DEFAULTS,
        "ENCUT": "400",
        "EDIFF": "1E-5",
        "EDIFFG": "-0.03",
        "IBRION": "2",
        "NSW": "80",
        "ISIF": "2",
        "ISMEAR": "0",
        "SIGMA": "0.05",
        "LDIPOL": ".TRUE.",
        "IDIPOL": "3",
    },
    "adsorption": {
        **_GROUP_RELAXATION_SCF_DEFAULTS,
        "ENCUT": "400",
        "EDIFF": "1E-5",
        "EDIFFG": "-0.03",
        "IBRION": "2",
        "NSW": "100",
        "ISIF": "2",
        "ISMEAR": "0",
        "SIGMA": "0.05",
        "LDIPOL": ".TRUE.",
        "IDIPOL": "3",
    },
    "neb": {
        "ENCUT": "400",
        "EDIFF": "1E-5",
        "IMAGES": "3",
        "IBRION": "3",
        "POTIM": "0.1",
        "LCLIMB": ".TRUE.",
        "SPRING": "-5",
    },
    "dos": {
        "ENCUT": "400",
        "EDIFF": "1E-5",
        "NSW": "0",
        "ICHARG": "11",
        "LORBIT": "11",
        "NEDOS": "2001",
        "ISMEAR": "0",
        "SIGMA": "0.05",
    },
    "band": {
        "ENCUT": "400",
        "EDIFF": "1E-5",
        "NSW": "0",
        "ICHARG": "11",
        "LORBIT": "11",
        "LWAVE": ".FALSE.",
    },
    "aimd": {
        "ENCUT": "400",
        "EDIFF": "1E-5",
        "NSW": "1000",
        "POTIM": "1.0",
        "TEBEG": "300",
        "TEEND": "300",
        "SMASS": "0",
        "MDALGO": "2",
    },
    "soc": {
        "ENCUT": "400",
        "EDIFF": "1E-6",
        "LSORBIT": ".TRUE.",
        "LNONCOLLINEAR": ".TRUE.",
        "SAXIS": "0 0 1",
        "MAGMOM": "0 0 1",
    },
    "hse": {
        "ENCUT": "400",
        "EDIFF": "1E-6",
        "LHFCALC": ".TRUE.",
        "HFSCREEN": "0.2",
        "AEXX": "0.25",
        "ALGO": "Damped",
        "TIME": "0.4",
    },
    "group_lightweight_final": {
        "ENCUT": "400",
        "EDIFF": "1E-5",
        "PREC": "Normal",
        "ISMEAR": "0",
        "SIGMA": "0.05",
    },
}


POSTPROCESS_INPUTS: dict[str, list[str]] = {
    "vaspkit_dos_postprocess": ["DOSCAR"],
    "vaspkit_band_postprocess": ["EIGENVAL"],
    "vaspkit_neb_postprocess": ["neb.dat"],
    "bader_run_and_parse": ["CHGCAR"],
    "phonopy_run_and_parse": ["FORCE_CONSTANTS"],
    "lobster_run_and_parse": ["lobsterout"],
    "sumo_band_dos_render": ["vasprun.xml"],
    "pyprocar_band_dos_render": ["PROCAR"],
}


VASP_TASK_FAMILY_MATRIX: dict[str, JsonDict] = {
    "static": {
        "required_inputs": ["INCAR", "POSCAR", "KPOINTS", "POTCAR"],
        "expected_outputs": ["OUTCAR", "OSZICAR"],
        "parser": "vasp_acceptance_check",
        "acceptance_rule": "clean stderr, completed OUTCAR, converged OSZICAR, static INCAR profile",
        "kpoints_strategy": "gamma",
        "default_kpoints": [1, 1, 1],
        "postprocess_tools": [],
    },
    "relax": {
        "required_inputs": ["INCAR", "POSCAR", "KPOINTS", "POTCAR"],
        "expected_outputs": ["OUTCAR", "OSZICAR", "CONTCAR"],
        "parser": "vasp_acceptance_check",
        "acceptance_rule": "relax profile valid and CONTCAR present after clean convergence",
        "kpoints_strategy": "gamma",
        "default_kpoints": [2, 2, 2],
        "postprocess_tools": [],
    },
    "slab": {
        "required_inputs": ["INCAR", "POSCAR", "KPOINTS", "POTCAR", "runbook.md"],
        "expected_outputs": ["OUTCAR", "OSZICAR", "CONTCAR"],
        "parser": "vasp_acceptance_by_family",
        "acceptance_rule": "slab profile, vacuum/dipole checks, clean relaxation outputs",
        "kpoints_strategy": "slab-2d",
        "default_kpoints": [3, 3, 1],
        "postprocess_tools": [],
    },
    "adsorption": {
        "required_inputs": ["INCAR", "POSCAR", "KPOINTS", "POTCAR", "runbook.md"],
        "expected_outputs": ["OUTCAR", "OSZICAR", "CONTCAR"],
        "parser": "vasp_acceptance_by_family",
        "acceptance_rule": "adsorption profile, structure preflight, clean relaxation outputs",
        "kpoints_strategy": "slab-2d",
        "default_kpoints": [3, 3, 1],
        "postprocess_tools": ["bader_run_and_parse"],
    },
    "neb": {
        "required_inputs": ["INCAR", "KPOINTS", "POTCAR", "00/POSCAR", "01/POSCAR", "02/POSCAR"],
        "expected_outputs": ["neb.dat"],
        "parser": "vasp_parse_neb",
        "acceptance_rule": "all NEB image directories complete, barrier parsed, forces present",
        "kpoints_strategy": "gamma",
        "default_kpoints": [1, 1, 1],
        "postprocess_tools": ["vaspkit_neb_postprocess"],
    },
    "dos_band": {
        "required_inputs": ["INCAR", "POSCAR", "KPOINTS", "POTCAR", "CHGCAR"],
        "expected_outputs": ["DOSCAR", "EIGENVAL"],
        "parser": "vasp_parse_dos_band",
        "acceptance_rule": "DOS/band outputs parse and static CHGCAR prerequisite is explicit",
        "kpoints_strategy": "line",
        "default_kpoints": [6, 6, 6],
        "postprocess_tools": [
            "vaspkit_dos_postprocess",
            "vaspkit_band_postprocess",
            "sumo_band_dos_render",
            "pyprocar_band_dos_render",
            "lobster_run_and_parse",
        ],
    },
    "phonon": {
        "required_inputs": ["INCAR", "POSCAR", "KPOINTS", "POTCAR"],
        "expected_outputs": ["FORCE_CONSTANTS"],
        "parser": "vasp_parse_phonon",
        "acceptance_rule": "force constants or phonopy metadata parse with imaginary-mode summary",
        "kpoints_strategy": "gamma",
        "default_kpoints": [2, 2, 2],
        "postprocess_tools": ["phonopy_run_and_parse"],
    },
    "aimd": {
        "required_inputs": ["INCAR", "POSCAR", "KPOINTS", "POTCAR"],
        "expected_outputs": ["XDATCAR", "OSZICAR"],
        "parser": "vasp_parse_aimd",
        "acceptance_rule": "AIMD trajectory and temperature/energy drift parse",
        "kpoints_strategy": "gamma",
        "default_kpoints": [1, 1, 1],
        "postprocess_tools": [],
    },
    "defect": {
        "required_inputs": ["INCAR", "POSCAR", "KPOINTS", "POTCAR", "defect metadata"],
        "expected_outputs": ["OUTCAR", "vasprun.xml", "LOCPOT"],
        "parser": "vasp_defect_check",
        "acceptance_rule": "defect metadata, charge-state hints, and alignment artifacts present",
        "kpoints_strategy": "gamma",
        "default_kpoints": [2, 2, 2],
        "postprocess_tools": ["bader_run_and_parse"],
    },
    "hybrid": {
        "required_inputs": ["INCAR", "POSCAR", "KPOINTS", "POTCAR"],
        "expected_outputs": ["OUTCAR", "vasprun.xml"],
        "parser": "vasp_hybrid_check",
        "acceptance_rule": "hybrid/HSE flags explicit and expensive-run restart artifacts tracked",
        "kpoints_strategy": "gamma",
        "default_kpoints": [2, 2, 2],
        "postprocess_tools": ["sumo_band_dos_render", "lobster_run_and_parse"],
    },
    "soc_magnetism": {
        "required_inputs": ["INCAR", "POSCAR", "KPOINTS", "POTCAR", "CHGCAR"],
        "expected_outputs": ["OUTCAR", "vasprun.xml"],
        "parser": "vasp_soc_magnetism_check",
        "acceptance_rule": "SOC/noncollinear settings and magnetic output markers present",
        "kpoints_strategy": "gamma",
        "default_kpoints": [3, 3, 3],
        "postprocess_tools": ["sumo_band_dos_render"],
    },
    "charge_post": {
        "required_inputs": ["CHGCAR", "AECCAR0", "AECCAR2"],
        "expected_outputs": ["CHGCAR"],
        "parser": "vasp_charge_post_check",
        "acceptance_rule": "charge-density artifacts present for Bader/ELF/LOCPOT route",
        "kpoints_strategy": "gamma",
        "default_kpoints": [1, 1, 1],
        "postprocess_tools": ["bader_run_and_parse", "critic2_run_and_parse"],
    },
    "elastic_eos": {
        "required_inputs": ["INCAR", "POSCAR", "KPOINTS", "POTCAR", "series directories"],
        "expected_outputs": ["OUTCAR"],
        "parser": "vasp_parse_elastic_eos",
        "acceptance_rule": "series volume/energy/stress rows parse for fitting",
        "kpoints_strategy": "gamma",
        "default_kpoints": [4, 4, 4],
        "postprocess_tools": [],
    },
    "restart": {
        "required_inputs": ["CONTCAR", "INCAR", "KPOINTS", "POTCAR"],
        "expected_outputs": ["CONTCAR"],
        "parser": "vasp_restart_plan",
        "acceptance_rule": "restart artifacts classified and copy/edit plan produced",
        "kpoints_strategy": "gamma",
        "default_kpoints": [1, 1, 1],
        "postprocess_tools": [],
    },
}
