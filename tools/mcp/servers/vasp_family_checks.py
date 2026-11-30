"""Existing task family acceptance and input/output checks."""

from __future__ import annotations

import re
from pathlib import Path

from chem_compute_vasp.daily_inputs import check_relax as check_relax
from chem_compute_vasp.daily_inputs import check_static as check_static
from chem_compute_vasp.daily_inputs import existing_names as existing_names
from chem_compute_vasp.daily_inputs import int_or_none as int_or_none
from chem_compute_vasp.daily_inputs import normalize_task_family as normalize_task_family
from chem_compute_vasp.text_output import parse_poscar_summary, parse_runbook_summary
from chem_mcp_shared import (
    MAX_REMOTE_SNAPSHOT_FILE_BYTES,
    JsonDict,
    normalize_remote_target,
    optional_string,
)

from servers.vasp_incar_profiles import INCAR_PROFILES


def vasp_acceptance_check(arguments: JsonDict) -> JsonDict:
    from servers.vasp_campaign_paths import snapshot_remote_single_vasp_workdir
    from servers.vasp_convergence import vasp_diagnose_convergence
    from servers.vasp_incar_profiles import normalize_profile, vasp_validate_incar_profile
    from servers.vasp_input_checks import vasp_validate_input_set
    from servers.vasp_values import is_remote_backend, resolve_vasp_backend

    if is_remote_backend(resolve_vasp_backend(arguments)):
        target = normalize_remote_target(optional_string(arguments.get("target")))
        source_workdir = str(arguments["workdir"])
        snapshot = snapshot_remote_single_vasp_workdir(
            source_workdir=source_workdir,
            target=target,
            fixture_mode=optional_string(arguments.get("remote_fixture_mode")),
            max_file_bytes=int(
                arguments.get("remote_max_file_bytes") or MAX_REMOTE_SNAPSHOT_FILE_BYTES
            ),
            prefix="chem_compute_vasp_acceptance_",
        )
        if snapshot.get("status") != "ok" or not snapshot.get("local_workdir"):
            return {
                "status": "rejected",
                "backend": "remote",
                "target": target,
                "workdir": source_workdir,
                "source_workdir": source_workdir,
                "blockers": ["remote_snapshot_failed"],
                "missing_outputs": [],
                "failure_class": "remote_snapshot_failed",
                "remote": {
                    "status": snapshot.get("status"),
                    "files": snapshot.get("files", []),
                    "execution": snapshot.get("execution", {}),
                },
            }
        local_arguments = dict(arguments)
        local_arguments["backend"] = "local"
        local_arguments["workdir"] = str(snapshot["local_workdir"])
        local_arguments["remote_file_metadata"] = {
            str(item.get("name")): dict(item)
            for item in snapshot.get("files", [])
            if item.get("name")
        }
        result = vasp_acceptance_check(local_arguments)
        result["backend"] = "remote"
        result["target"] = target
        result["source_workdir"] = source_workdir
        result["snapshot_workdir"] = str(snapshot["local_workdir"])
        result["remote"] = {
            "status": snapshot.get("status"),
            "files": snapshot.get("files", []),
            "execution": snapshot.get("execution", {}),
        }
        result["workdir"] = source_workdir
        return result
    task_type = optional_string(arguments.get("task_type"))
    workdir = Path(str(arguments["workdir"])).resolve()
    normalized_task_type = normalize_profile(task_type) if task_type else ""
    require_contcar = bool(arguments.get("require_contcar", normalized_task_type not in {"phonon"}))
    input_summary = vasp_validate_input_set(
        {
            "workdir": str(workdir),
            "remote_file_metadata": arguments.get("remote_file_metadata"),
        }
    )
    diagnosis = vasp_diagnose_convergence(
        {
            "workdir": str(workdir),
            "runbook": arguments.get("runbook"),
            "task_type": task_type,
            "expected_frequency_modes": arguments.get("expected_frequency_modes"),
            "allowed_imaginary_mode_count": arguments.get("allowed_imaginary_mode_count"),
            "imaginary_mode_tolerance_cm1": arguments.get("imaginary_mode_tolerance_cm1"),
        }
    )
    profile_summary = (
        vasp_validate_incar_profile(
            {
                "workdir": str(workdir),
                "profile": task_type,
                "runbook": arguments.get("runbook"),
            }
        )
        if task_type and normalize_profile(task_type) in INCAR_PROFILES
        else None
    )
    required_outputs = ["OUTCAR", "OSZICAR"]
    if require_contcar:
        required_outputs.append("CONTCAR")
    missing_outputs = [name for name in required_outputs if not (workdir / name).exists()]
    checks = {
        "input_set_valid": input_summary["status"] == "ok",
        "required_outputs_present": not missing_outputs,
        "stderr_clean": not (diagnosis.get("stderr_summary") or {}).get("markers"),
        "outcar_completed": bool((diagnosis.get("outcar_summary") or {}).get("completed")),
        "required_accuracy": (diagnosis.get("convergence") or {}).get("status") == "converged",
        "no_outcar_errors": not (diagnosis.get("outcar_summary") or {}).get("error_markers"),
        "no_nelm_reached": not (diagnosis.get("outcar_summary") or {}).get("nelm_reached"),
        "contcar_parseable": bool(diagnosis.get("contcar_summary")) if require_contcar else True,
        "method_profile_valid": profile_summary["status"] == "ok" if profile_summary else True,
    }
    if diagnosis.get("runbook_summary"):
        runbook_text = diagnosis["runbook_summary"]["lower_text"]
        declared_task_names = {
            str(arguments["task_type"]).lower(),
            normalized_task_type,
        }
        checks["runbook_mentions_task_type"] = not arguments.get("task_type") or any(
            name in runbook_text for name in declared_task_names
        )
    blockers = [name for name, passed in checks.items() if not passed]
    frequency_review = diagnosis.get("frequency_review")
    if isinstance(frequency_review, dict):
        blockers.extend(str(item) for item in frequency_review.get("blockers") or [])
    status = (
        "accepted" if not blockers and diagnosis["failure_class"] == "converged" else "rejected"
    )
    return {
        "status": status,
        "workdir": str(workdir),
        "task_type": optional_string(arguments.get("task_type")),
        "checks": checks,
        "blockers": blockers,
        "missing_outputs": missing_outputs,
        "failure_class": diagnosis["failure_class"],
        "input_summary": input_summary,
        "profile_summary": profile_summary,
        "diagnosis": diagnosis,
        "frequency_review": frequency_review,
    }


def vasp_task_family_check(arguments: JsonDict) -> JsonDict:
    from servers.vasp_campaign_paths import snapshot_remote_single_vasp_workdir
    from servers.vasp_values import is_remote_backend

    if is_remote_backend(arguments.get("backend")):
        target = normalize_remote_target(optional_string(arguments.get("target")))
        source_workdir = str(arguments["workdir"])
        snapshot = snapshot_remote_single_vasp_workdir(
            source_workdir=source_workdir,
            target=target,
            fixture_mode=optional_string(arguments.get("remote_fixture_mode")),
            max_file_bytes=int(
                arguments.get("remote_max_file_bytes") or MAX_REMOTE_SNAPSHOT_FILE_BYTES
            ),
            prefix="chem_compute_vasp_family_",
        )
        if snapshot.get("status") != "ok" or not snapshot.get("local_workdir"):
            family = str(arguments["task_family"]).strip().lower().replace("-", "_")
            mode = optional_string(arguments.get("mode")) or "acceptance"
            return {
                "status": "needs_attention",
                "backend": "remote",
                "target": target,
                "workdir": source_workdir,
                "source_workdir": source_workdir,
                "task_family": normalize_task_family(family),
                "mode": mode,
                "blockers": ["remote_snapshot_failed"],
                "warnings": [],
                "details": {},
                "input_check_status": "blocked",
                "scientific_qualification_status": "not_evaluated",
                "qualification_boundary": "Input and task-family checks do not establish scientific qualification.",
                "remote": {
                    "status": snapshot.get("status"),
                    "files": snapshot.get("files", []),
                    "execution": snapshot.get("execution", {}),
                },
            }
        local_arguments = dict(arguments)
        local_arguments["backend"] = "local"
        local_arguments["workdir"] = str(snapshot["local_workdir"])
        local_arguments["remote_file_metadata"] = {
            str(item.get("name")): dict(item)
            for item in snapshot.get("files", [])
            if item.get("name")
        }
        result = vasp_task_family_check(local_arguments)
        result["backend"] = "remote"
        result["target"] = target
        result["source_workdir"] = source_workdir
        result["snapshot_workdir"] = str(snapshot["local_workdir"])
        result["remote"] = {
            "status": snapshot.get("status"),
            "files": snapshot.get("files", []),
            "execution": snapshot.get("execution", {}),
        }
        result["workdir"] = source_workdir
        return result
    workdir = Path(str(arguments["workdir"])).resolve()
    family = str(arguments["task_family"]).strip().lower().replace("-", "_")
    mode = optional_string(arguments.get("mode")) or "acceptance"
    return vasp_family_result(
        workdir,
        family,
        mode,
        remote_file_metadata=arguments.get("remote_file_metadata"),
    )


def vasp_family_result(
    workdir: Path,
    family: str,
    mode: str,
    *,
    profile: str | None = None,
    runbook: object | None = None,
    remote_file_metadata: object | None = None,
) -> JsonDict:
    from servers.vasp_convergence import vasp_diagnose_convergence
    from servers.vasp_incar_profiles import normalize_profile, vasp_validate_incar_profile
    from servers.vasp_input_checks import vasp_validate_input_set

    family = normalize_task_family(family)
    if family not in TASK_FAMILY_CHECKS:
        raise ValueError(f"unsupported VASP task family: {family}")
    input_arguments: JsonDict = {"workdir": str(workdir)}
    if remote_file_metadata is not None:
        input_arguments["remote_file_metadata"] = remote_file_metadata
    input_summary = vasp_validate_input_set(input_arguments)
    diagnosis = vasp_diagnose_convergence({"workdir": str(workdir)})
    incar = parse_incar(workdir / "INCAR")
    files = {path.name: path for path in workdir.iterdir()} if workdir.exists() else {}
    result = TASK_FAMILY_CHECKS[family](workdir, incar, files, diagnosis, mode)
    effective_profile = normalize_profile(profile or family)
    require_runbook_profile = False
    profile_summary = (
        vasp_validate_incar_profile(
            {
                "workdir": str(workdir),
                "profile": effective_profile,
                "runbook": runbook,
                "require_runbook_profile": require_runbook_profile,
            }
        )
        if effective_profile in INCAR_PROFILES
        else None
    )
    common_blockers = []
    if input_summary["status"] != "ok":
        common_blockers.append("input_set_invalid")
    if (diagnosis.get("stderr_summary") or {}).get("markers"):
        common_blockers.append("stderr_has_error_markers")
    if mode != "preflight" and profile_summary and profile_summary["status"] != "ok":
        common_blockers.append("method_profile_invalid")
    blockers = [*common_blockers, *result["blockers"]]
    status = "ok" if not blockers else "needs_attention"
    return {
        "status": status,
        "workdir": str(workdir),
        "task_family": family,
        "profile": effective_profile,
        "mode": mode,
        "blockers": blockers,
        "warnings": result["warnings"],
        "details": result["details"],
        "input_summary": input_summary,
        "input_check_status": "passed" if input_summary["status"] == "ok" else "blocked",
        "scientific_qualification_status": "not_evaluated",
        "qualification_boundary": (
            "This task-family result reports input and readiness checks only; it does not "
            "establish scientific qualification or change scientific thresholds."
        ),
        "profile_summary": profile_summary,
        "diagnosis_failure_class": diagnosis["failure_class"],
    }


def parse_incar(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    return parse_incar_text(path.read_text(encoding="utf-8", errors="replace"))


def parse_incar_text(text: str) -> dict[str, str]:
    settings = {}
    for raw_line in text.splitlines():
        line = raw_line.split("#", 1)[0].split("!", 1)[0].strip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        settings[key.strip().upper()] = value.strip()
    return settings


def check_neb(
    workdir: Path, incar: dict[str, str], _files: dict[str, Path], _diagnosis: JsonDict, _mode: str
) -> JsonDict:
    image_dirs = sorted(
        (
            path
            for path in workdir.iterdir()
            if path.is_dir() and re.fullmatch(r"\d{2,}", path.name)
        ),
        key=lambda path: int(path.name),
    )
    blockers = []
    warnings = []
    if len(image_dirs) < 3:
        blockers.append("neb_requires_endpoint_and_image_directories")
    if "IMAGES" not in incar:
        blockers.append("incar_missing_images")
    if not any((workdir / name).exists() for name in ["neb.dat", "NEB.dat"]):
        warnings.append("neb_dat_missing")
    missing_poscar = [path.name for path in image_dirs if not (path / "POSCAR").exists()]
    if missing_poscar:
        blockers.append("neb_image_missing_poscar")
    outcar_ready = [path.name for path in image_dirs if (path / "OUTCAR").exists()]
    return {
        "blockers": blockers,
        "warnings": warnings,
        "details": {
            "image_dirs": [path.name for path in image_dirs],
            "outcar_ready_images": outcar_ready,
            "missing_poscar_images": missing_poscar,
            "ibrion": incar.get("IBRION"),
            "images": incar.get("IMAGES"),
            "lclimb": incar.get("LCLIMB"),
        },
    }


def check_dos_band(
    workdir: Path, incar: dict[str, str], files: dict[str, Path], _diagnosis: JsonDict, mode: str
) -> JsonDict:
    blockers = []
    warnings = []
    if "KPOINTS" not in files:
        blockers.append("missing_kpoints")
    if mode != "preflight" and not any(
        name in files for name in ["DOSCAR", "EIGENVAL", "vasprun.xml"]
    ):
        blockers.append("missing_dos_band_outputs")
    if incar.get("ICHARG") not in {"11", "11 # non-self-consistent"} and "CHGCAR" not in files:
        warnings.append("static_chgcar_prerequisite_not_seen")
    return {
        "blockers": blockers,
        "warnings": warnings,
        "details": {
            "outputs": existing_names(files, ["DOSCAR", "EIGENVAL", "PROCAR", "vasprun.xml"]),
            "icharg": incar.get("ICHARG"),
            "lorbit": incar.get("LORBIT"),
            "nedos": incar.get("NEDOS"),
        },
    }


def check_phonon(
    workdir: Path, incar: dict[str, str], files: dict[str, Path], _diagnosis: JsonDict, mode: str
) -> JsonDict:
    blockers = []
    warnings = []
    ibrion = incar.get("IBRION")
    if ibrion not in {"5", "6", "7", "8"} and "phonopy_disp.yaml" not in files:
        blockers.append("phonon_requires_dfpt_or_displacement_metadata")
    if mode != "preflight" and not any(
        name in files
        for name in ["FORCE_CONSTANTS", "force_constants.hdf5", "vasprun.xml", "OUTCAR"]
    ):
        blockers.append("missing_phonon_force_artifact")
    if "NFREE" not in incar and ibrion in {"5", "6"}:
        warnings.append("nfree_not_explicit")
    return {
        "blockers": blockers,
        "warnings": warnings,
        "details": {
            "ibrion": ibrion,
            "nfree": incar.get("NFREE"),
            "artifacts": existing_names(
                files,
                ["FORCE_CONSTANTS", "force_constants.hdf5", "phonopy_disp.yaml", "vasprun.xml"],
            ),
        },
    }


def check_aimd(
    _workdir: Path, incar: dict[str, str], files: dict[str, Path], _diagnosis: JsonDict, mode: str
) -> JsonDict:
    blockers = []
    warnings = []
    if not incar.get("NSW") or int_or_none(incar.get("NSW")) in {None, 0}:
        blockers.append("aimd_requires_positive_nsw")
    if "POTIM" not in incar:
        blockers.append("aimd_missing_potim")
    if "TEBEG" not in incar:
        warnings.append("tebeg_not_explicit")
    if mode != "preflight" and not any(
        name in files for name in ["XDATCAR", "vasprun.xml", "OSZICAR"]
    ):
        blockers.append("missing_aimd_trajectory_or_energy_output")
    return {
        "blockers": blockers,
        "warnings": warnings,
        "details": {
            "nsw": incar.get("NSW"),
            "potim": incar.get("POTIM"),
            "tebeg": incar.get("TEBEG"),
            "teend": incar.get("TEEND"),
            "smass": incar.get("SMASS"),
            "outputs": existing_names(files, ["XDATCAR", "OSZICAR", "vasprun.xml"]),
        },
    }


def check_soc_magnetism(
    _workdir: Path, incar: dict[str, str], files: dict[str, Path], _diagnosis: JsonDict, mode: str
) -> JsonDict:
    from servers.vasp_output_routes import truthy

    blockers = []
    warnings = []
    if truthy(incar.get("LSORBIT")) and "SAXIS" not in incar:
        warnings.append("soc_saxis_not_explicit")
    if truthy(incar.get("LNONCOLLINEAR")) and "MAGMOM" not in incar:
        blockers.append("noncollinear_missing_magmom")
    if (
        not truthy(incar.get("LSORBIT"))
        and not truthy(incar.get("LNONCOLLINEAR"))
        and "MAGMOM" not in incar
    ):
        blockers.append("magnetism_settings_not_detected")
    if mode != "preflight" and not any(name in files for name in ["OUTCAR", "vasprun.xml"]):
        blockers.append("missing_magnetic_output")
    return {
        "blockers": blockers,
        "warnings": warnings,
        "details": {
            "lsorbit": incar.get("LSORBIT"),
            "lnoncollinear": incar.get("LNONCOLLINEAR"),
            "saxis": incar.get("SAXIS"),
            "magmom_present": "MAGMOM" in incar,
        },
    }


def check_charge_post(
    _workdir: Path, incar: dict[str, str], files: dict[str, Path], _diagnosis: JsonDict, mode: str
) -> JsonDict:
    from servers.vasp_output_routes import truthy

    blockers = []
    warnings = []
    if mode != "preflight" and not any(
        name in files for name in ["CHGCAR", "AECCAR0", "AECCAR2", "ELFCAR", "LOCPOT"]
    ):
        blockers.append("missing_charge_density_artifact")
    if "CHGCAR" in files and not {"AECCAR0", "AECCAR2"}.issubset(files):
        warnings.append("bader_all_electron_pair_missing")
    if not truthy(incar.get("LAECHG")) and not truthy(incar.get("LELF")) and "LVTOT" not in incar:
        warnings.append("charge_post_incar_flags_not_explicit")
    return {
        "blockers": blockers,
        "warnings": warnings,
        "details": {
            "artifacts": existing_names(
                files, ["CHGCAR", "AECCAR0", "AECCAR2", "ELFCAR", "LOCPOT"]
            ),
            "laechg": incar.get("LAECHG"),
            "lelf": incar.get("LELF"),
            "lvtot": incar.get("LVTOT"),
        },
    }


def check_defect(
    workdir: Path, incar: dict[str, str], files: dict[str, Path], _diagnosis: JsonDict, mode: str
) -> JsonDict:
    blockers = []
    warnings = []
    metadata = existing_names(
        files, ["defect.json", "defect.yaml", "correction.json", "vasprun.xml", "LOCPOT"]
    )
    if not metadata:
        blockers.append("missing_defect_metadata_or_alignment_artifacts")
    if "NELECT" not in incar:
        warnings.append("charge_state_nelect_not_explicit")
    if mode != "preflight" and not any(
        path.name.startswith("charge_") for path in workdir.iterdir() if path.is_dir()
    ):
        warnings.append("charge_state_directory_pattern_not_seen")
    return {
        "blockers": blockers,
        "warnings": warnings,
        "details": {"metadata": metadata, "nelect": incar.get("NELECT")},
    }


def check_hybrid(
    _workdir: Path, incar: dict[str, str], files: dict[str, Path], _diagnosis: JsonDict, mode: str
) -> JsonDict:
    from servers.vasp_output_routes import truthy

    blockers = []
    warnings = []
    if not truthy(incar.get("LHFCALC")) and not any(
        key in incar for key in ["ALGO", "HFSCREEN", "AEXX"]
    ):
        blockers.append("hybrid_or_many_body_settings_not_detected")
    if mode != "preflight" and "WAVECAR" not in files and "CHGCAR" not in files:
        warnings.append("expensive_run_restart_artifacts_not_seen")
    if "KPOINTS" not in files:
        blockers.append("missing_kpoints")
    return {
        "blockers": blockers,
        "warnings": warnings,
        "details": {
            "lhfcalc": incar.get("LHFCALC"),
            "hfscreen": incar.get("HFSCREEN"),
            "aexx": incar.get("AEXX"),
            "algo": incar.get("ALGO"),
            "restart_artifacts": existing_names(files, ["WAVECAR", "CHGCAR"]),
        },
    }


def check_elastic_eos(
    workdir: Path, incar: dict[str, str], files: dict[str, Path], _diagnosis: JsonDict, mode: str
) -> JsonDict:
    series_dirs = [
        path.name
        for path in workdir.iterdir()
        if path.is_dir() and re.search(r"(strain|vol|eos|scale)", path.name, re.I)
    ]
    blockers = []
    warnings = []
    if mode != "preflight" and len(series_dirs) < 2 and "OUTCAR" not in files:
        blockers.append("elastic_eos_requires_series_or_outcar")
    if "ISIF" not in incar:
        warnings.append("isif_not_explicit")
    if mode != "preflight" and not any(
        name in files for name in ["OUTCAR", "vasprun.xml", "eos.json", "elastic.json"]
    ):
        blockers.append("missing_stress_or_fit_output")
    return {
        "blockers": blockers,
        "warnings": warnings,
        "details": {
            "series_dirs": series_dirs,
            "isif": incar.get("ISIF"),
            "outputs": existing_names(files, ["OUTCAR", "vasprun.xml", "eos.json", "elastic.json"]),
        },
    }


def check_restart(
    _workdir: Path, _incar: dict[str, str], files: dict[str, Path], diagnosis: JsonDict, _mode: str
) -> JsonDict:
    blockers = []
    warnings = []
    if "CONTCAR" not in files:
        blockers.append("restart_missing_contcar")
    if "WAVECAR" not in files and "CHGCAR" not in files:
        warnings.append("restart_wave_or_charge_artifacts_not_seen")
    if (diagnosis.get("stderr_summary") or {}).get("markers"):
        blockers.append("previous_run_has_stderr_errors")
    return {
        "blockers": blockers,
        "warnings": warnings,
        "details": {
            "artifacts": existing_names(
                files, ["STOPCAR", "WAVECAR", "CHGCAR", "CONTCAR", "OSZICAR", "OUTCAR"]
            )
        },
    }


def check_slab(
    workdir: Path, incar: dict[str, str], files: dict[str, Path], diagnosis: JsonDict, mode: str
) -> JsonDict:
    result = check_relax(workdir, incar, files, diagnosis, mode)
    if "POSCAR" in files:
        summary = parse_poscar_summary(files["POSCAR"])
        if summary and summary.get("coordinate_mode") and len(summary.get("counts", [])) > 0:
            result["details"]["poscar_atom_count"] = summary["atom_count"]
    if "LDIPOL" not in incar:
        result["warnings"].append("slab_ldipol_not_explicit")
    return result


def check_adsorption(
    workdir: Path, incar: dict[str, str], files: dict[str, Path], diagnosis: JsonDict, mode: str
) -> JsonDict:
    result = check_slab(workdir, incar, files, diagnosis, mode)
    runbook = (
        parse_runbook_summary(workdir / "runbook.md") if (workdir / "runbook.md").exists() else {}
    )
    if runbook and not runbook.get("mentions_adsorption"):
        result["warnings"].append("runbook_does_not_mention_adsorption")
    return result


TASK_FAMILY_CHECKS = {
    "static": check_static,
    "relax": check_relax,
    "slab": check_slab,
    "adsorption": check_adsorption,
    "neb": check_neb,
    "dos_band": check_dos_band,
    "phonon": check_phonon,
    "aimd": check_aimd,
    "soc_magnetism": check_soc_magnetism,
    "charge_post": check_charge_post,
    "defect": check_defect,
    "hybrid": check_hybrid,
    "elastic_eos": check_elastic_eos,
    "restart": check_restart,
}
