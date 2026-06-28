from __future__ import annotations

import importlib.util
import re
from pathlib import Path
from types import ModuleType
from typing import Any

JsonDict = dict[str, Any]


def load_vasp_audit_utils() -> ModuleType:
    module_path = Path(__file__).with_name("vasp_audit_utils.py")
    spec = importlib.util.spec_from_file_location("chem_compute_mcp_vasp_audit_utils", module_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load VASP audit utils from {module_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_UTILS = load_vasp_audit_utils()
fatal_stderr = _UTILS.fatal_stderr
file_record = _UTILS.file_record
int_or_none = _UTILS.int_or_none
inventory_files = _UTILS.inventory_files
lattice_length = _UTILS.lattice_length
normalize_family = _UTILS.normalize_family
normalized_value = _UTILS.normalized_value
parse_incar = _UTILS.parse_incar
parse_kpoints = _UTILS.parse_kpoints
parse_oszicar = _UTILS.parse_oszicar
parse_outcar = _UTILS.parse_outcar
parse_poscar = _UTILS.parse_poscar
parse_potcar = _UTILS.parse_potcar
parse_scheduler_script = _UTILS.parse_scheduler_script
read_metadata = _UTILS.read_metadata
read_runbook = _UTILS.read_runbook
recommended_followup_tools = _UTILS.recommended_followup_tools
text_key_hits = _UTILS.text_key_hits
truthy = _UTILS.truthy
compact_parsed = _UTILS.compact_parsed

RISK_LEVELS = ["PASS", "WARN", "REVIEW", "BLOCK", "FAIL", "RUNNING", "PENDING"]
RISK_PRIORITY = {
    "PASS": 0,
    "WARN": 1,
    "RUNNING": 2,
    "PENDING": 3,
    "REVIEW": 4,
    "BLOCK": 5,
    "FAIL": 6,
}

CATALOG: list[JsonDict] = [
    {
        "id": "directory_integrity",
        "number": 1,
        "title": "目录与文件完整性",
        "owner_mcp": "chem-vasp",
        "checks": [
            "INCAR/POSCAR/POTCAR/KPOINTS required input files",
            "task-stage output files",
            "restart artifacts",
            "empty/truncated critical files",
            "submit script and runbook/provenance hints",
        ],
    },
    {
        "id": "structure_format",
        "number": 2,
        "title": "POSCAR/CONTCAR 结构格式检查",
        "owner_mcp": "chem-structure",
        "checks": [
            "lattice determinant and volume",
            "coordinate mode",
            "element/count/coordinate consistency",
            "NaN/Inf/overlap checks",
            "CONTCAR continuity",
        ],
    },
    {
        "id": "potcar_consistency",
        "number": 3,
        "title": "POSCAR/POTCAR 一致性",
        "owner_mcp": "chem-vasp",
        "checks": ["symbol order", "entry count", "ENMAX/ENMIN", "mixed TITEL/VRHFIN hints"],
    },
    {
        "id": "geometry_reasonableness",
        "number": 4,
        "title": "几何合理性检查",
        "owner_mcp": "chem-structure",
        "checks": ["minimum distance", "vacuum thickness", "slab/object z placement"],
    },
    {
        "id": "adsorption_site",
        "number": 5,
        "title": "吸附位点检查",
        "owner_mcp": "chem-structure",
        "checks": ["adsorbate anchor", "target site", "site id", "coverage/provenance"],
    },
    {
        "id": "slab_surface",
        "number": 6,
        "title": "slab/surface 专项检查",
        "owner_mcp": "chem-structure",
        "checks": ["miller/layers/fixed layer", "KPOINTS z=1", "LDIPOL/IDIPOL"],
    },
    {
        "id": "isolated_reference",
        "number": 7,
        "title": "孤立对象或参考态专项检查",
        "owner_mcp": "chem-structure",
        "checks": ["large box", "gamma KPOINTS", "charge/spin/reference consistency"],
    },
    {
        "id": "bulk_parent",
        "number": 8,
        "title": "bulk/parent 结构检查",
        "owner_mcp": "chem-structure",
        "checks": ["parent source", "relaxed parent", "downstream lineage"],
    },
    {
        "id": "interface_heterostructure",
        "number": 9,
        "title": "interface/heterostructure 检查",
        "owner_mcp": "chem-structure",
        "checks": ["lattice match", "strain", "registry", "interface gap"],
    },
    {
        "id": "defect_dopant",
        "number": 10,
        "title": "defect/dopant 检查",
        "owner_mcp": "chem-defect",
        "checks": ["defect type", "site index", "charge state", "NELECT/correction files"],
    },
    {
        "id": "incar_consistency",
        "number": 11,
        "title": "INCAR 通用一致性检查",
        "owner_mcp": "chem-vasp",
        "checks": ["common VASP tags", "family-specific semantic conflicts"],
    },
    {
        "id": "kpoints",
        "number": 12,
        "title": "KPOINTS 检查",
        "owner_mcp": "chem-vaspkit-vtst",
        "checks": ["parseability", "task-family sampling mode", "slab non-periodic direction"],
    },
    {
        "id": "slurm_submit",
        "number": 13,
        "title": "Slurm/提交脚本检查",
        "owner_mcp": "chem-remote-cluster",
        "checks": ["resources", "module/executable", "stdout/stderr", "workdir hints"],
    },
    {
        "id": "relax_running",
        "number": 14,
        "title": "relax 运行中检查",
        "owner_mcp": "chem-vasp",
        "checks": ["file growth proxy", "ionic/electronic progress", "fatal stderr"],
    },
    {
        "id": "relax_acceptance",
        "number": 15,
        "title": "relax 完成验收",
        "owner_mcp": "chem-vasp",
        "checks": ["OUTCAR completion", "required accuracy", "CONTCAR", "NELM/fatal markers"],
    },
    {
        "id": "static_acceptance",
        "number": 16,
        "title": "static 完成验收",
        "owner_mcp": "chem-vasp",
        "checks": ["OUTCAR completion", "TOTEN", "NSW=0/IBRION=-1", "static source"],
    },
    {
        "id": "neb",
        "number": 17,
        "title": "NEB 专项检查",
        "owner_mcp": "chem-vaspkit-vtst",
        "checks": ["image directories", "IMAGES", "neb.dat", "image outputs"],
    },
    {
        "id": "dos_band",
        "number": 18,
        "title": "DOS/band 专项检查",
        "owner_mcp": "chem-electronic-post",
        "checks": ["CHGCAR/ICHARG", "line/dense KPOINTS", "DOSCAR/EIGENVAL/PROCAR"],
    },
    {
        "id": "aimd",
        "number": 19,
        "title": "AIMD 专项检查",
        "owner_mcp": "chem-md-engine",
        "checks": ["MDALGO/NSW/POTIM/temperature", "XDATCAR", "OSZICAR drift"],
    },
    {
        "id": "phonon",
        "number": 20,
        "title": "phonon/finite displacement 检查",
        "owner_mcp": "chem-electronic-post",
        "checks": ["DFPT/displacement settings", "FORCE_CONSTANTS", "phonopy YAML"],
    },
    {
        "id": "soc_magnetism",
        "number": 21,
        "title": "magnetism/SOC 检查",
        "owner_mcp": "chem-vasp",
        "checks": ["ISPIN/MAGMOM", "LSORBIT/SAXIS", "noncollinear format"],
    },
    {
        "id": "hybrid_high_cost",
        "number": 22,
        "title": "hybrid/HSE/GW/RPA 高成本任务检查",
        "owner_mcp": "chem-vasp",
        "checks": ["PBE/preconverged inputs", "CHGCAR/WAVECAR", "cost gate"],
    },
    {
        "id": "postprocess_readiness",
        "number": 23,
        "title": "后处理 readiness",
        "owner_mcp": "chem-electronic-post",
        "checks": ["Bader", "DOS/band", "charge density", "LOBSTER", "phonopy", "VASPKIT"],
    },
    {
        "id": "energy_analysis",
        "number": 24,
        "title": "能量分析一致性",
        "owner_mcp": "chem-knowledge-claim",
        "checks": ["static energy source", "reference completeness", "unit/profile consistency"],
    },
    {
        "id": "provenance",
        "number": 25,
        "title": "provenance/可复现性检查",
        "owner_mcp": "chem-vasp",
        "checks": ["stage/logical/parent/job refs", "checksums", "acceptance/failure record"],
    },
    {
        "id": "risk_output",
        "number": 26,
        "title": "风险等级输出",
        "owner_mcp": "chem-vasp",
        "checks": ["PASS/WARN/REVIEW/BLOCK/FAIL/RUNNING/PENDING", "structured finding fields"],
    },
]

SLAB_FAMILIES = {"slab", "adsorption", "interface", "heterostructure"}
RELAX_FAMILIES = {"relax", "slab", "adsorption", "interface", "heterostructure", "defect"}
STATIC_FAMILIES = {"static"}
ISOLATED_FAMILIES = {"isolated", "gas", "gas_reference", "reference"}


def rule_catalog(_arguments: JsonDict | None = None) -> JsonDict:
    return {
        "status": "ok",
        "section_count": len(CATALOG),
        "section_ids": [section["id"] for section in CATALOG],
        "risk_levels": RISK_LEVELS,
        "sections": CATALOG,
    }


def build_task_readiness_audit(arguments: JsonDict) -> JsonDict:
    workdir = Path(str(arguments["workdir"])).resolve()
    raw_family = str(arguments.get("task_family") or "generic").strip().lower().replace("-", "_")
    family = normalize_family(raw_family)
    stage = str(arguments.get("stage") or "preflight").strip().lower().replace("-", "_")
    runbook_text = read_runbook(workdir, arguments.get("runbook"))
    metadata = read_metadata(workdir, arguments.get("metadata_path"))
    files = inventory_files(workdir)
    runbook_keys = text_key_hits(runbook_text)
    for key in runbook_keys:
        runbook_keys[key] = bool(runbook_keys[key] or key in metadata)
    parsed = {
        "incar": parse_incar(workdir / "INCAR"),
        "kpoints": parse_kpoints(workdir / "KPOINTS"),
        "poscar": parse_poscar(workdir / "POSCAR"),
        "contcar": parse_poscar(workdir / "CONTCAR"),
        "potcar": parse_potcar(workdir / "POTCAR"),
        "outcar": parse_outcar(workdir / "OUTCAR"),
        "oszicar": parse_oszicar(workdir / "OSZICAR"),
        "scheduler": parse_scheduler_script(workdir),
        "runbook_keys": runbook_keys,
    }
    findings: list[JsonDict] = []
    context = {
        "workdir": workdir,
        "raw_family": raw_family,
        "family": family,
        "stage": stage,
        "runbook_text": runbook_text,
        "metadata": metadata,
        "files": files,
        "parsed": parsed,
        "site_spec": arguments.get("site_spec") or {},
    }
    for checker in [
        check_directory_integrity,
        check_structure_format,
        check_potcar_consistency,
        check_geometry_reasonableness,
        check_adsorption_site,
        check_slab_surface,
        check_isolated_reference,
        check_bulk_parent,
        check_interface,
        check_defect_dopant,
        check_incar_consistency,
        check_kpoints,
        check_slurm_submit,
        check_relax_running,
        check_relax_acceptance,
        check_static_acceptance,
        check_neb,
        check_dos_band,
        check_aimd,
        check_phonon,
        check_soc_magnetism,
        check_hybrid_high_cost,
        check_postprocess_readiness,
        check_energy_analysis,
        check_provenance,
    ]:
        checker(context, findings)
    sections = build_section_summary(findings)
    overall = highest_risk([section["status"] for section in sections.values()])
    payload = {
        "status": overall,
        "risk_level": overall,
        "workdir": str(workdir),
        "requested_task_family": raw_family,
        "task_family": family,
        "stage": stage,
        "coverage": {
            "section_count": len(sections),
            "section_ids": list(sections),
            "covered_checklist_numbers": [section["number"] for section in CATALOG],
        },
        "risk_levels": RISK_LEVELS,
        "sections": sections,
        "findings": findings,
        "recommended_followup_tools": recommended_followup_tools(sections),
        "parsed": compact_parsed(parsed),
        "artifact_inventory": files,
        "can_promote_to_success": False,
    }
    payload["sections"]["risk_output"] = risk_output_section(payload)
    payload["status"] = highest_risk(
        [section["status"] for section in payload["sections"].values()]
    )
    payload["risk_level"] = payload["status"]
    return payload


def check_directory_integrity(context: JsonDict, findings: list[JsonDict]) -> None:
    workdir = context["workdir"]
    files = context["files"]
    family = context["family"]
    stage = context["stage"]
    for name in ["INCAR", "POSCAR", "POTCAR", "KPOINTS"]:
        record = files[name]
        if not record["exists"]:
            add(
                findings,
                "directory_integrity",
                f"directory.missing_input.{name}",
                "BLOCK",
                record["path"],
                "missing",
                f"{name} exists",
                "VASP task cannot be prepared or verified",
            )
        elif record["size"] <= 0:
            add(
                findings,
                "directory_integrity",
                f"directory.empty_input.{name}",
                "BLOCK",
                record["path"],
                "0 bytes",
                f"{name} is non-empty",
                "Critical input is unusable",
            )
    if files["POTCAR"]["exists"]:
        add(
            findings,
            "directory_integrity",
            "directory.potcar_git_guard",
            "WARN",
            files["POTCAR"]["path"],
            "POTCAR present",
            "POTCAR must never be committed to Git",
            "Licensed file requires local-only handling",
        )
    expected_outputs = expected_outputs_for(family, stage)
    for name in expected_outputs:
        record = files.get(name) or file_record(workdir / name)
        if not record["exists"]:
            add(
                findings,
                "directory_integrity",
                f"directory.missing_output.{name}",
                "BLOCK" if stage == "acceptance" else "PENDING",
                record["path"],
                "missing",
                f"{name} exists for {stage}",
                "Task cannot be accepted at this stage",
            )
        elif record["size"] <= 0:
            add(
                findings,
                "directory_integrity",
                f"directory.empty_output.{name}",
                "BLOCK",
                record["path"],
                "0 bytes",
                f"{name} is non-empty",
                "Output is empty or truncated",
            )
    restart_seen = [name for name in ["WAVECAR", "CHGCAR", "STOPCAR"] if files[name]["exists"]]
    if restart_seen and stage == "preflight":
        add(
            findings,
            "directory_integrity",
            "directory.restart_artifacts_present",
            "WARN",
            str(workdir),
            restart_seen,
            "restart files are intentional and declared",
            "Stale restart files can contaminate a fresh task",
        )
    if not context["runbook_text"] and not context["metadata"]:
        add(
            findings,
            "directory_integrity",
            "directory.missing_runbook_or_metadata",
            "REVIEW",
            str(workdir),
            "none",
            "runbook/metadata records task source",
            "Task lineage and archive rules are not inspectable",
        )
    if not context["parsed"]["scheduler"]["exists"]:
        add(
            findings,
            "directory_integrity",
            "directory.missing_submit_script",
            "WARN",
            str(workdir),
            "missing",
            "sub.vasp/slurm.sh/submit.sh exists when remote execution is planned",
            "Resource and executable choices cannot be checked",
        )


def check_structure_format(context: JsonDict, findings: list[JsonDict]) -> None:
    for label in ["poscar", "contcar"]:
        summary = context["parsed"][label]
        if label == "contcar" and not summary["exists"]:
            continue
        section = "structure_format"
        evidence = str(context["workdir"] / label.upper())
        if not summary["exists"]:
            add(
                findings,
                section,
                f"structure.{label}.missing",
                "BLOCK",
                evidence,
                "missing",
                f"{label.upper()} exists",
                "Structure file cannot be parsed",
            )
            continue
        if not summary["parseable"]:
            risk = "PENDING" if is_running_contcar_pending(context, label, summary) else "BLOCK"
            add(
                findings,
                section,
                f"structure.{label}.unparseable",
                risk,
                evidence,
                summary.get("problems"),
                "valid POSCAR/CONTCAR format",
                "CONTCAR may still be unavailable while the task is running"
                if risk == "PENDING"
                else "Structure cannot be trusted",
            )
            continue
        if abs(float(summary.get("volume") or 0.0)) < 1e-8:
            add(
                findings,
                section,
                f"structure.{label}.singular_lattice",
                "BLOCK",
                evidence,
                summary.get("volume"),
                "non-singular lattice",
                "Periodic geometry is invalid",
            )
        if not summary.get("selective_flags_ok", True):
            add(
                findings,
                section,
                f"structure.{label}.bad_selective_flags",
                "BLOCK",
                evidence,
                "malformed",
                "Selective dynamics flags are T/F triplets",
                "Fixed/moving layer semantics are invalid",
            )
        if summary.get("min_distance") is not None and summary["min_distance"] < 0.5:
            add(
                findings,
                section,
                f"structure.{label}.atom_overlap",
                "BLOCK",
                evidence,
                summary["min_distance"],
                "minimum distance >= 0.5 Angstrom",
                "Structure likely contains overlapping atoms",
            )
        if any(
            problem in summary.get("problems", [])
            for problem in ["nonfinite_coordinate", "coordinate_count_mismatch"]
        ):
            add(
                findings,
                section,
                f"structure.{label}.coordinate_problem",
                "BLOCK",
                evidence,
                summary.get("problems"),
                "finite coordinates and atom count match",
                "Structure coordinates are invalid",
            )
    poscar = context["parsed"]["poscar"]
    contcar = context["parsed"]["contcar"]
    if (
        poscar.get("parseable")
        and contcar.get("parseable")
        and poscar.get("symbols") != contcar.get("symbols")
    ):
        add(
            findings,
            "structure_format",
            "structure.contcar_symbol_order_changed",
            "BLOCK",
            contcar["path"],
            contcar.get("symbols"),
            "CONTCAR preserves POSCAR element order",
            "Downstream POTCAR/static comparability breaks",
        )


def is_running_contcar_pending(context: JsonDict, label: str, summary: JsonDict) -> bool:
    if label != "contcar" or context.get("stage") != "running":
        return False
    problems = set(summary.get("problems") or [])
    return bool(problems & {"empty", "too_short"})


def check_potcar_consistency(context: JsonDict, findings: list[JsonDict]) -> None:
    poscar = context["parsed"]["poscar"]
    potcar = context["parsed"]["potcar"]
    if not poscar.get("parseable") or not potcar.get("exists"):
        return
    if potcar["symbols"] != poscar["symbols"]:
        add(
            findings,
            "potcar_consistency",
            "potcar.symbol_order_mismatch",
            "BLOCK",
            potcar["path"],
            potcar["symbols"],
            f"POSCAR order {poscar['symbols']}",
            "POTCAR/POSCAR mismatch invalidates VASP input",
        )
    if potcar["entry_count"] != len(poscar["symbols"]):
        add(
            findings,
            "potcar_consistency",
            "potcar.entry_count_mismatch",
            "BLOCK",
            potcar["path"],
            potcar["entry_count"],
            len(poscar["symbols"]),
            "Missing or duplicated pseudopotential entry",
        )
    if len(potcar.get("enmax", [])) < potcar["entry_count"]:
        add(
            findings,
            "potcar_consistency",
            "potcar.enmax_missing",
            "WARN",
            potcar["path"],
            potcar.get("enmax"),
            "ENMAX readable for every entry",
            "ENCUT policy cannot be checked against pseudopotentials",
        )


def check_geometry_reasonableness(context: JsonDict, findings: list[JsonDict]) -> None:
    poscar = context["parsed"]["poscar"]
    if not poscar.get("parseable"):
        return
    if poscar.get("min_distance") is not None and poscar["min_distance"] < 0.7:
        add(
            findings,
            "geometry_reasonableness",
            "geometry.minimum_distance_too_short",
            "BLOCK",
            poscar["path"],
            poscar["min_distance"],
            "minimum distance >= 0.7 Angstrom",
            "Geometry may be collapsed",
        )
    if context["family"] in SLAB_FAMILIES and (poscar.get("vacuum_thickness") or 0.0) < 10.0:
        add(
            findings,
            "geometry_reasonableness",
            "geometry.vacuum_too_thin",
            "BLOCK",
            poscar["path"],
            poscar.get("vacuum_thickness"),
            "vacuum thickness >= 10 Angstrom",
            "Slab periodic images may interact",
        )


def check_adsorption_site(context: JsonDict, findings: list[JsonDict]) -> None:
    if context["family"] != "adsorption":
        return
    keys = context["parsed"]["runbook_keys"]
    site_spec = context.get("site_spec") or {}
    if not (keys.get("site") or keys.get("site_id") or site_spec.get("site_id")):
        add(
            findings,
            "adsorption_site",
            "adsorption.missing_site_provenance",
            "REVIEW",
            str(context["workdir"] / "runbook.md"),
            "site id not declared",
            "adsorption site id/provenance declared",
            "Cannot prove the adsorbate is on the configured target site",
        )
    if not (keys.get("anchor") or site_spec.get("anchor_indices")):
        add(
            findings,
            "adsorption_site",
            "adsorption.missing_anchor_definition",
            "REVIEW",
            str(context["workdir"] / "runbook.md"),
            "anchor not declared",
            "adsorbate anchor atom/group declared",
            "Adsorbate orientation cannot be verified",
        )


def check_slab_surface(context: JsonDict, findings: list[JsonDict]) -> None:
    if context["family"] not in SLAB_FAMILIES:
        return
    kpoints = context["parsed"]["kpoints"]
    incar = context["parsed"]["incar"]["settings"]
    keys = context["parsed"]["runbook_keys"]
    if kpoints.get("mesh") and kpoints["mesh"][2] != 1:
        add(
            findings,
            "slab_surface",
            "kpoints.slab_z_not_one",
            "BLOCK",
            str(context["workdir"] / "KPOINTS"),
            kpoints["mesh"],
            "slab/surface z mesh equals 1",
            "Non-periodic slab direction is over-sampled",
        )
    if "LDIPOL" not in incar:
        add(
            findings,
            "slab_surface",
            "slab.ldipol_not_declared",
            "WARN",
            str(context["workdir"] / "INCAR"),
            "missing",
            "LDIPOL explicitly enabled/disabled by method profile",
            "Dipole correction choice is implicit",
        )
    if "IDIPOL" not in incar and truthy(incar.get("LDIPOL")):
        add(
            findings,
            "slab_surface",
            "slab.idipol_missing",
            "WARN",
            str(context["workdir"] / "INCAR"),
            "missing",
            "IDIPOL follows surface normal",
            "Dipole correction direction is unclear",
        )
    for key, check_id in [
        ("miller", "slab.miller_missing"),
        ("layers", "slab.layers_missing"),
        ("fixed_layer", "slab.fixed_layer_missing"),
        ("clean_parent", "slab.clean_parent_missing"),
    ]:
        if not keys.get(key):
            add(
                findings,
                "slab_surface",
                check_id,
                "REVIEW",
                str(context["workdir"] / "runbook.md"),
                "missing",
                f"{key} recorded",
                "Surface model provenance is incomplete",
            )


def check_isolated_reference(context: JsonDict, findings: list[JsonDict]) -> None:
    if context["family"] not in ISOLATED_FAMILIES:
        return
    poscar = context["parsed"]["poscar"]
    kpoints = context["parsed"]["kpoints"]
    if poscar.get("parseable") and min(lattice_length(row) for row in poscar["lattice"]) < 12.0:
        add(
            findings,
            "isolated_reference",
            "isolated.box_too_small",
            "BLOCK",
            poscar["path"],
            poscar["lattice"],
            "isolated object box dimension >= 12 Angstrom",
            "Periodic image interaction risk",
        )
    if kpoints.get("mesh") and kpoints["mesh"] != [1, 1, 1]:
        add(
            findings,
            "isolated_reference",
            "isolated.kpoints_not_gamma",
            "WARN",
            str(context["workdir"] / "KPOINTS"),
            kpoints["mesh"],
            "isolated reference uses gamma-only unless profile says otherwise",
            "Reference-state comparability may be unclear",
        )


def check_bulk_parent(context: JsonDict, findings: list[JsonDict]) -> None:
    if context["family"] not in {"bulk", "parent"}:
        return
    keys = context["parsed"]["runbook_keys"]
    if not keys.get("parent_stage"):
        add(
            findings,
            "bulk_parent",
            "bulk.parent_stage_missing",
            "REVIEW",
            str(context["workdir"] / "runbook.md"),
            "missing",
            "parent stage/source recorded",
            "Downstream lineage cannot be proven",
        )


def check_interface(context: JsonDict, findings: list[JsonDict]) -> None:
    if context["family"] not in {"interface", "heterostructure"}:
        return
    text = context["runbook_text"].lower()
    for word in ["strain", "registry", "interface", "lattice"]:
        if word not in text:
            add(
                findings,
                "interface_heterostructure",
                f"interface.{word}_missing",
                "REVIEW",
                str(context["workdir"] / "runbook.md"),
                "missing",
                f"{word} recorded",
                "Interface comparability cannot be checked",
            )


def check_defect_dopant(context: JsonDict, findings: list[JsonDict]) -> None:
    if context["family"] != "defect":
        return
    text = context["runbook_text"].lower()
    incar = context["parsed"]["incar"]["settings"]
    for word in ["vacancy", "substitution", "interstitial", "defect"]:
        if word in text:
            break
    else:
        add(
            findings,
            "defect_dopant",
            "defect.type_missing",
            "BLOCK",
            str(context["workdir"] / "runbook.md"),
            "missing",
            "defect type declared",
            "Defect task identity is unknown",
        )
    if "charge" in text and "NELECT" not in incar:
        add(
            findings,
            "defect_dopant",
            "defect.nelect_missing_for_charge_state",
            "WARN",
            str(context["workdir"] / "INCAR"),
            "missing",
            "NELECT declared or charge handling documented",
            "Charged-defect electron count may be ambiguous",
        )


def check_incar_consistency(context: JsonDict, findings: list[JsonDict]) -> None:
    incar = context["parsed"]["incar"]["settings"]
    if not incar:
        return
    for tag in ["ENCUT", "EDIFF"]:
        if tag not in incar:
            add(
                findings,
                "incar_consistency",
                f"incar.{tag.lower()}_missing",
                "WARN",
                str(context["workdir"] / "INCAR"),
                "missing",
                f"{tag} explicit",
                "Method profile comparability is weaker",
            )
    family = context["family"]
    nsw = int_or_none(incar.get("NSW"))
    ibrion = normalized_value(incar.get("IBRION"))
    if family == "static":
        if nsw not in {0, None}:
            add(
                findings,
                "incar_consistency",
                "incar.static_nsw_not_zero",
                "BLOCK",
                str(context["workdir"] / "INCAR"),
                nsw,
                "NSW=0 for static",
                "Static result is not a static calculation",
            )
        if ibrion not in {"-1", None} and nsw == 0:
            add(
                findings,
                "incar_consistency",
                "incar.static_ibrion_not_minus_one",
                "WARN",
                str(context["workdir"] / "INCAR"),
                ibrion,
                "IBRION=-1 or omitted with NSW=0",
                "Static setup is less explicit",
            )
    if family in RELAX_FAMILIES and (nsw is None or nsw <= 0):
        add(
            findings,
            "incar_consistency",
            "incar.relax_nsw_not_positive",
            "BLOCK",
            str(context["workdir"] / "INCAR"),
            nsw,
            "NSW > 0 for relaxation",
            "Relaxation cannot perform ionic updates",
        )
    if family == "aimd":
        for tag in ["NSW", "POTIM", "TEBEG"]:
            if tag not in incar:
                add(
                    findings,
                    "incar_consistency",
                    f"incar.aimd_{tag.lower()}_missing",
                    "BLOCK",
                    str(context["workdir"] / "INCAR"),
                    "missing",
                    f"{tag} explicit for AIMD",
                    "AIMD setup is incomplete",
                )
    if family == "neb" and "IMAGES" not in incar:
        add(
            findings,
            "incar_consistency",
            "incar.neb_images_missing",
            "BLOCK",
            str(context["workdir"] / "INCAR"),
            "missing",
            "IMAGES matches image directories",
            "NEB image count is undefined",
        )


def check_kpoints(context: JsonDict, findings: list[JsonDict]) -> None:
    kpoints = context["parsed"]["kpoints"]
    if not kpoints["exists"]:
        return
    if not kpoints["parseable"]:
        add(
            findings,
            "kpoints",
            "kpoints.unparseable",
            "BLOCK",
            str(context["workdir"] / "KPOINTS"),
            "unparseable",
            "valid KPOINTS file",
            "K-point sampling is unknown",
        )
    if context["raw_family"] == "band" and not kpoints.get("line_mode"):
        add(
            findings,
            "kpoints",
            "kpoints.band_not_line_mode",
            "BLOCK",
            str(context["workdir"] / "KPOINTS"),
            kpoints.get("mode"),
            "line-mode path for band task",
            "Band structure path is not defined",
        )


def check_slurm_submit(context: JsonDict, findings: list[JsonDict]) -> None:
    scheduler = context["parsed"]["scheduler"]
    if not scheduler["exists"]:
        return
    for key, check_id, expected in [
        ("has_module", "slurm.module_missing", "module load declared"),
        (
            "has_vasp_executable",
            "slurm.vasp_executable_missing",
            "vasp_std/vasp_gam/vasp_ncl declared",
        ),
        ("has_walltime", "slurm.walltime_missing", "walltime declared"),
        ("has_ntasks", "slurm.ntasks_missing", "task/core count declared"),
    ]:
        if not scheduler.get(key):
            add(
                findings,
                "slurm_submit",
                check_id,
                "WARN",
                scheduler["path"],
                "missing",
                expected,
                "Remote run resource semantics cannot be checked",
            )


def check_relax_running(context: JsonDict, findings: list[JsonDict]) -> None:
    if context["stage"] != "running" or context["family"] not in RELAX_FAMILIES:
        return
    oszicar = context["parsed"]["oszicar"]
    outcar = context["parsed"]["outcar"]
    if not oszicar["exists"] and not outcar["exists"]:
        add(
            findings,
            "relax_running",
            "running.no_progress_files",
            "PENDING",
            str(context["workdir"]),
            "no OUTCAR/OSZICAR",
            "running task has growing OUTCAR or OSZICAR",
            "Cannot distinguish queued from stalled run",
        )
    if outcar.get("fatal_markers"):
        add(
            findings,
            "relax_running",
            "running.outcar_fatal_marker",
            "FAIL",
            str(context["workdir"] / "OUTCAR"),
            outcar["fatal_markers"],
            "no fatal VASP markers",
            "Running task likely failed",
        )


def check_relax_acceptance(context: JsonDict, findings: list[JsonDict]) -> None:
    if context["stage"] != "acceptance" or context["family"] not in RELAX_FAMILIES:
        return
    outcar = context["parsed"]["outcar"]
    if not outcar.get("completed"):
        add(
            findings,
            "relax_acceptance",
            "relax.outcar_not_completed",
            "BLOCK",
            str(context["workdir"] / "OUTCAR"),
            outcar.get("completed"),
            "OUTCAR normal completion marker",
            "Relax cannot be accepted",
        )
    if not outcar.get("reached_required_accuracy"):
        add(
            findings,
            "relax_acceptance",
            "relax.required_accuracy_missing",
            "BLOCK",
            str(context["workdir"] / "OUTCAR"),
            outcar.get("reached_required_accuracy"),
            "reached required accuracy for relax",
            "Relaxed geometry is not force-converged",
        )
    if not context["parsed"]["contcar"].get("parseable"):
        add(
            findings,
            "relax_acceptance",
            "relax.contcar_unusable",
            "BLOCK",
            str(context["workdir"] / "CONTCAR"),
            context["parsed"]["contcar"].get("problems"),
            "parseable non-empty CONTCAR",
            "Final structure cannot seed static",
        )
    if outcar.get("nelm_reached"):
        add(
            findings,
            "relax_acceptance",
            "relax.nelm_reached",
            "FAIL",
            str(context["workdir"] / "OUTCAR"),
            True,
            "no NELM limit reached",
            "Electronic non-convergence invalidates acceptance",
        )


def check_static_acceptance(context: JsonDict, findings: list[JsonDict]) -> None:
    if context["stage"] != "acceptance" or context["family"] not in STATIC_FAMILIES:
        return
    outcar = context["parsed"]["outcar"]
    if not outcar.get("completed"):
        add(
            findings,
            "static_acceptance",
            "static.outcar_not_completed",
            "BLOCK",
            str(context["workdir"] / "OUTCAR"),
            outcar.get("completed"),
            "OUTCAR normal completion marker",
            "Static task cannot be accepted",
        )
    if outcar.get("toten") is None:
        add(
            findings,
            "static_acceptance",
            "static.toten_missing",
            "BLOCK",
            str(context["workdir"] / "OUTCAR"),
            None,
            "TOTEN energy parseable",
            "Energy table cannot consume this result",
        )
    if fatal_stderr(context):
        add(
            findings,
            "static_acceptance",
            "static.stderr_fatal",
            "FAIL",
            str(context["workdir"] / "vasp.err"),
            "fatal marker",
            "stderr has no fatal markers",
            "Runtime stderr contradicts acceptance",
        )
    incar = context["parsed"]["incar"]["settings"]
    nsw = int_or_none(incar.get("NSW"))
    if nsw not in {0, None}:
        add(
            findings,
            "static_acceptance",
            "static.nsw_not_zero",
            "BLOCK",
            str(context["workdir"] / "INCAR"),
            nsw,
            "NSW=0",
            "Static energy may include ionic relaxation",
        )


def check_neb(context: JsonDict, findings: list[JsonDict]) -> None:
    if context["family"] != "neb":
        return
    workdir = context["workdir"]
    image_dirs = (
        sorted(
            path
            for path in workdir.iterdir()
            if path.is_dir() and re.fullmatch(r"\d{2}", path.name)
        )
        if workdir.exists()
        else []
    )
    if len(image_dirs) < 3:
        add(
            findings,
            "neb",
            "neb.image_dirs_insufficient",
            "BLOCK",
            str(workdir),
            [path.name for path in image_dirs],
            "00/final endpoint and image directories present",
            "NEB path is incomplete",
        )
    if not (workdir / "neb.dat").exists() and context["stage"] == "acceptance":
        add(
            findings,
            "neb",
            "neb.neb_dat_missing",
            "BLOCK",
            str(workdir / "neb.dat"),
            "missing",
            "neb.dat parseable",
            "Barrier cannot be extracted",
        )


def check_dos_band(context: JsonDict, findings: list[JsonDict]) -> None:
    if context["family"] != "dos_band":
        return
    files = context["files"]
    if not files["CHGCAR"]["exists"]:
        add(
            findings,
            "dos_band",
            "dos_band.chgcar_missing",
            "REVIEW",
            files["CHGCAR"]["path"],
            "missing",
            "CHGCAR from accepted static present or ICHARG route documented",
            "Non-self-consistent DOS/band source is unclear",
        )
    if context["stage"] == "acceptance":
        for name in ["DOSCAR", "EIGENVAL"]:
            if not files[name]["exists"]:
                add(
                    findings,
                    "dos_band",
                    f"dos_band.{name.lower()}_missing",
                    "BLOCK",
                    files[name]["path"],
                    "missing",
                    f"{name} exists",
                    "Electronic structure output cannot be parsed",
                )


def check_aimd(context: JsonDict, findings: list[JsonDict]) -> None:
    if context["family"] != "aimd":
        return
    for tag in ["MDALGO", "NSW", "POTIM", "TEBEG"]:
        if tag not in context["parsed"]["incar"]["settings"]:
            add(
                findings,
                "aimd",
                f"aimd.{tag.lower()}_missing",
                "WARN" if tag == "MDALGO" else "BLOCK",
                str(context["workdir"] / "INCAR"),
                "missing",
                f"{tag} declared",
                "AIMD ensemble and integration settings are incomplete",
            )
    if context["stage"] == "acceptance" and not context["files"]["XDATCAR"]["exists"]:
        add(
            findings,
            "aimd",
            "aimd.xdatcar_missing",
            "BLOCK",
            context["files"]["XDATCAR"]["path"],
            "missing",
            "XDATCAR exists",
            "AIMD trajectory cannot be analyzed",
        )


def check_phonon(context: JsonDict, findings: list[JsonDict]) -> None:
    if context["family"] != "phonon":
        return
    if context["stage"] == "acceptance" and not context["files"]["FORCE_CONSTANTS"]["exists"]:
        add(
            findings,
            "phonon",
            "phonon.force_constants_missing",
            "BLOCK",
            context["files"]["FORCE_CONSTANTS"]["path"],
            "missing",
            "FORCE_CONSTANTS or force_constants.hdf5 exists",
            "Phonon postprocessing cannot proceed",
        )


def check_soc_magnetism(context: JsonDict, findings: list[JsonDict]) -> None:
    if context["family"] != "soc_magnetism":
        return
    incar = context["parsed"]["incar"]["settings"]
    if "MAGMOM" not in incar:
        add(
            findings,
            "soc_magnetism",
            "magnetism.magmom_missing",
            "BLOCK",
            str(context["workdir"] / "INCAR"),
            "missing",
            "MAGMOM matches atom count and magnetic order",
            "Initial magnetic state is undefined",
        )
    if truthy(incar.get("LSORBIT")) and "SAXIS" not in incar:
        add(
            findings,
            "soc_magnetism",
            "soc.saxis_missing",
            "WARN",
            str(context["workdir"] / "INCAR"),
            "missing",
            "SAXIS recorded",
            "SOC direction is implicit",
        )


def check_hybrid_high_cost(context: JsonDict, findings: list[JsonDict]) -> None:
    if context["family"] != "hybrid":
        return
    incar = context["parsed"]["incar"]["settings"]
    if not truthy(incar.get("LHFCALC")):
        add(
            findings,
            "hybrid_high_cost",
            "hybrid.lhfcalc_missing",
            "BLOCK",
            str(context["workdir"] / "INCAR"),
            incar.get("LHFCALC"),
            "LHFCALC=.TRUE. for hybrid",
            "Hybrid/HSE route is not declared",
        )
    if not context["files"]["WAVECAR"]["exists"] and not context["files"]["CHGCAR"]["exists"]:
        add(
            findings,
            "hybrid_high_cost",
            "hybrid.preconverged_artifacts_missing",
            "REVIEW",
            str(context["workdir"]),
            "missing",
            "WAVECAR/CHGCAR or preconverged source declared",
            "High-cost run may start from weak initial state",
        )
    if (
        "cost" not in context["runbook_text"].lower()
        and "walltime" not in context["runbook_text"].lower()
    ):
        add(
            findings,
            "hybrid_high_cost",
            "hybrid.cost_gate_missing",
            "REVIEW",
            str(context["workdir"] / "runbook.md"),
            "missing",
            "cost risk and walltime gate recorded",
            "Expensive task lacks explicit budget note",
        )


def check_postprocess_readiness(context: JsonDict, findings: list[JsonDict]) -> None:
    files = context["files"]
    family = context["family"]
    if (
        family in {"charge_post", "adsorption"}
        and files["CHGCAR"]["exists"]
        and (not files["AECCAR0"]["exists"] or not files["AECCAR2"]["exists"])
    ):
        add(
            findings,
            "postprocess_readiness",
            "postprocess.bader_aeccar_pair_missing",
            "WARN",
            str(context["workdir"]),
            "AECCAR0/AECCAR2 missing",
            "Bader all-electron pair available when Bader requested",
            "Bader charge quality may be limited",
        )
    if (
        family == "dos_band"
        and not files["vasprun.xml"]["exists"]
        and not files["EIGENVAL"]["exists"]
    ):
        add(
            findings,
            "postprocess_readiness",
            "postprocess.band_inputs_missing",
            "BLOCK",
            str(context["workdir"]),
            "missing",
            "vasprun.xml or EIGENVAL exists",
            "Band/DOS rendering cannot proceed",
        )
    if family == "phonon" and not files["FORCE_CONSTANTS"]["exists"]:
        add(
            findings,
            "postprocess_readiness",
            "postprocess.phonopy_force_constants_missing",
            "BLOCK",
            files["FORCE_CONSTANTS"]["path"],
            "missing",
            "FORCE_CONSTANTS exists",
            "Phonopy route is not ready",
        )


def check_energy_analysis(context: JsonDict, findings: list[JsonDict]) -> None:
    if context["stage"] not in {"acceptance", "energy_table"}:
        return
    keys = context["parsed"]["runbook_keys"]
    if context["family"] in {"static", "adsorption", "dos_band"} and not keys.get("energy_unit"):
        add(
            findings,
            "energy_analysis",
            "energy.unit_missing",
            "WARN",
            str(context["workdir"] / "runbook.md"),
            "missing",
            "energy unit recorded as eV",
            "Energy table consumers may mix units",
        )
    if context["family"] == "adsorption":
        for key, check_id in [
            ("gas_reference", "energy.gas_reference_missing"),
            ("clean_parent", "energy.clean_parent_missing"),
            ("adsorption_energy_formula", "energy.formula_missing"),
        ]:
            if not keys.get(key):
                add(
                    findings,
                    "energy_analysis",
                    check_id,
                    "REVIEW",
                    str(context["workdir"] / "runbook.md"),
                    "missing",
                    f"{key} recorded",
                    "Adsorption energy cannot be assembled safely",
                )
    if (
        context["family"] == "static"
        and keys.get("energy_source")
        and "static" not in context["runbook_text"].lower()
    ):
        add(
            findings,
            "energy_analysis",
            "energy.source_not_static",
            "BLOCK",
            str(context["workdir"] / "runbook.md"),
            "not static",
            "formal energy comes from accepted static",
            "Relax energy must not enter formal table",
        )


def check_provenance(context: JsonDict, findings: list[JsonDict]) -> None:
    keys = context["parsed"]["runbook_keys"]
    required = {
        "stage_id": "stage id",
        "logical_item": "logical item",
        "parent_stage": "parent stage",
        "input_source": "input source",
        "job_id": "job id",
    }
    for key, label in required.items():
        if not keys.get(key):
            add(
                findings,
                "provenance",
                f"provenance.missing_{key}",
                "REVIEW",
                str(context["workdir"] / "runbook.md"),
                "missing",
                f"{label} recorded",
                "Task cannot be fully traced or reproduced",
            )


def expected_outputs_for(family: str, stage: str) -> list[str]:
    if stage not in {"acceptance", "postprocess", "energy_table"}:
        return []
    outputs = {
        "static": ["OUTCAR", "OSZICAR"],
        "relax": ["OUTCAR", "OSZICAR", "CONTCAR"],
        "slab": ["OUTCAR", "OSZICAR", "CONTCAR"],
        "adsorption": ["OUTCAR", "OSZICAR", "CONTCAR"],
        "neb": ["neb.dat"],
        "dos_band": ["DOSCAR", "EIGENVAL"],
        "phonon": ["FORCE_CONSTANTS"],
        "aimd": ["XDATCAR", "OSZICAR"],
    }
    return outputs.get(family, ["OUTCAR", "OSZICAR"])


def add(
    findings: list[JsonDict],
    section: str,
    check_id: str,
    risk: str,
    evidence_file: object,
    actual_value: object,
    expected_rule: object,
    impact: str,
) -> None:
    findings.append(
        {
            "section": section,
            "check_id": check_id,
            "risk": risk,
            "evidence_file": str(evidence_file),
            "actual_value": actual_value,
            "expected_rule": expected_rule,
            "impact": impact,
        }
    )


def build_section_summary(findings: list[JsonDict]) -> dict[str, JsonDict]:
    sections = {
        section["id"]: {
            "number": section["number"],
            "title": section["title"],
            "owner_mcp": section["owner_mcp"],
            "status": "PASS",
            "finding_count": 0,
            "check_ids": [],
        }
        for section in CATALOG
    }
    for finding in findings:
        section = sections[finding["section"]]
        section["finding_count"] += 1
        section["check_ids"].append(finding["check_id"])
        section["status"] = highest_risk([section["status"], finding["risk"]])
    return sections


def risk_output_section(payload: JsonDict) -> JsonDict:
    required_fields = {"check_id", "evidence_file", "actual_value", "expected_rule", "impact"}
    valid = all(
        required_fields.issubset(finding) and finding.get("risk") in RISK_LEVELS
        for finding in payload["findings"]
    )
    return {
        "number": 26,
        "title": "风险等级输出",
        "owner_mcp": "chem-vasp",
        "status": "PASS" if valid else "FAIL",
        "finding_count": 0,
        "check_ids": [],
        "schema_fields": sorted(required_fields),
        "risk_levels": RISK_LEVELS,
    }


def highest_risk(risks: list[str]) -> str:
    return max(risks or ["PASS"], key=lambda risk: RISK_PRIORITY.get(risk, 0))
