"""VASP submission input, structure and decision source gates."""

from __future__ import annotations

from pathlib import Path

from chem_compute_vasp.daily_inputs import positive_int as positive_int
from chem_mcp_shared import JsonDict, optional_string

from servers.vasp_input_contracts import STRUCTURE_PACKAGE_REQUIRED_FAMILIES


def build_vasp_submit_parameter_reason_gate(
    arguments: JsonDict, *, family: str, family_workdir: Path | None
) -> JsonDict:
    from servers.vasp_family_checks import parse_incar
    from servers.vasp_input_contracts import vasp_parameter_reason_coverage

    if family_workdir is None or not (family_workdir / "INCAR").is_file():
        return {
            "schema_version": "chem_compute_vasp_parameter_reason_coverage.v1",
            "engine": "vasp",
            "task_family": family,
            "critical_parameter_names": [],
            "covered_parameters": [],
            "missing_parameters": [],
            "decision_source_gate": {"status": "BLOCK", "mode": "missing"},
            "gate_status": "BLOCK",
            "blockers": ["parameter_reason_incar_snapshot_missing"],
            "qualification_ceiling": "parameter_reason_audit_only",
            "publication_ready": False,
            "can_promote_to_success": False,
        }
    decision_refs = {
        name: arguments.get(name)
        for name in [
            "research_decision_package_ref",
            "method_decision_ref",
            "modeling_decision_ref",
            "parameter_decision_set_ref",
        ]
    }
    return vasp_parameter_reason_coverage(
        {
            "task_family": family,
            "incar": parse_incar(family_workdir / "INCAR"),
            "parameter_reasons": arguments.get("parameter_reasons") or {},
            "decision_refs": decision_refs,
            "manual_reproduction_contract": arguments.get("manual_reproduction_contract"),
        }
    )


def build_vasp_submit_chain_consistency_gate(
    *,
    structure_package: JsonDict,
    input_bundle: JsonDict,
    decision_source: JsonDict,
) -> JsonDict:
    method_profile_ref = optional_string(decision_source.get("method_decision_ref"))
    if decision_source.get("mode") == "manual_reproduction":
        method_profile_ref = None
    return build_vasp_chain_consistency_gate(
        structure_package_ref=optional_string(structure_package.get("structure_package_ref")),
        input_bundle_ref=optional_string(input_bundle.get("input_bundle_ref")),
        method_profile_ref=method_profile_ref,
        structure_package_summary=structure_package.get("structure_package_summary"),
        input_bundle_summary=input_bundle.get("input_bundle_summary"),
        mismatch_prefix="submit_chain",
        require_method_chain=decision_source.get("mode") != "manual_reproduction",
    )


def build_vasp_chain_consistency_gate(
    *,
    structure_package_ref: str | None,
    input_bundle_ref: str | None,
    method_profile_ref: str | None,
    structure_package_summary: object,
    input_bundle_summary: object,
    mismatch_prefix: str,
    require_method_chain: bool = True,
) -> JsonDict:
    structure_summary = summary_dict(structure_package_summary)
    input_summary = summary_dict(input_bundle_summary)
    canonical_structure_hash = optional_string(structure_summary.get("canonical_structure_hash"))
    poscar_content_hash = optional_string(input_summary.get("poscar_content_hash"))
    structure_summary_ref = optional_string(structure_summary.get("structure_package_ref"))
    input_summary_ref = optional_string(input_summary.get("input_bundle_ref"))
    blockers: list[str] = []
    missing = []
    if not structure_package_ref:
        missing.append("structure_package_ref")
    if not input_bundle_ref:
        missing.append("input_bundle_ref")
    if require_method_chain and not method_profile_ref:
        missing.append("method_profile_ref")
    if not structure_summary_ref:
        missing.append("structure_package_summary.structure_package_ref")
    if not input_summary_ref:
        missing.append("input_bundle_summary.input_bundle_ref")
    if missing:
        blockers.append(f"{mismatch_prefix}_refs_missing")
    if (
        structure_package_ref
        and structure_summary_ref
        and structure_package_ref != structure_summary_ref
    ):
        blockers.append("structure_package_ref_mismatch")
    if input_bundle_ref and input_summary_ref and input_bundle_ref != input_summary_ref:
        blockers.append("input_bundle_ref_mismatch")
    if (
        canonical_structure_hash
        and poscar_content_hash
        and canonical_structure_hash != poscar_content_hash
    ):
        blockers.append("structure_input_poscar_hash_mismatch")
    structure_key = ref_chain_key(structure_package_ref)
    input_key = ref_chain_key(input_bundle_ref)
    method_key = ref_chain_key(method_profile_ref)
    return {
        "status": "PASS" if not blockers else "BLOCK",
        "structure_package_ref": structure_package_ref,
        "structure_package_summary_ref": structure_summary_ref,
        "input_bundle_ref": input_bundle_ref,
        "input_bundle_summary_ref": input_summary_ref,
        "canonical_structure_hash": canonical_structure_hash,
        "poscar_content_hash": poscar_content_hash,
        "method_profile_ref": method_profile_ref,
        "method_chain_required": require_method_chain,
        "chain_keys": {
            "structure": structure_key,
            "input": input_key,
            "method": method_key,
        },
        "consistency_model": "self_summary_ref_alignment",
        "cross_artifact_suffix_matching_required": False,
        "missing_refs": missing,
        "blockers": sorted(set(blockers)),
        "evidence_ceiling": "developer_tool_chain_consistency_only",
        "qualification_boundary": (
            "This gate checks bounded MCP handoff ref consistency only; it does not "
            "resolve refs, approve final inputs, submit real compute, or release claims"
        ),
        "can_promote_to_success": False,
        "publication_ready": False,
    }


def ref_chain_key(ref: str | None) -> str | None:
    if not ref:
        return None
    value = str(ref)
    if ":" in value:
        return value.rsplit(":", 1)[1]
    return value


def build_vasp_submit_structure_preflight_gate(
    arguments: JsonDict, *, family: str, family_workdir: Path | None
) -> JsonDict:
    from servers.vasp_compute_audit import (
        build_structure_preflight_section,
        structure_preflight_audit_status,
    )

    project_adsorption = arguments.get("adsorption_scientific_policy") is not None or arguments.get("adsorption_scientific_review") is not None
    required = family in STRUCTURE_PACKAGE_REQUIRED_FAMILIES or project_adsorption
    if family_workdir is None:
        return {
            "status": "BLOCK" if required else "PASS",
            "task_family": family,
            "required_for_task_family": required,
            "structure_path": None,
            "structure_source": None,
            "problems": ["structure_preflight_snapshot_missing"] if required else [],
            "warnings": [],
            "preflight": None,
            "evidence_ceiling": "developer_tool_structure_preflight_only",
            "qualification_boundary": (
                "VASP safe-submit requires a task-family structure preflight for "
                "structure-sensitive families before scheduler submission; this is not "
                "final input approval or claim evidence"
            ),
            "can_promote_to_success": False,
            "publication_ready": False,
        }
    if family == "adsorption" or project_adsorption:
        contract_problems = adsorption_submit_contract_problems(arguments)
        if contract_problems:
            return {
                "status": "BLOCK",
                "task_family": family,
                "required_for_task_family": True,
                "structure_path": str(family_workdir / "POSCAR"),
                "structure_source": None,
                "problems": contract_problems,
                "warnings": [],
                "preflight": None,
                "evidence_ceiling": "developer_tool_structure_preflight_only",
                "qualification_boundary": (
                    "Adsorption safe-submit requires explicit atom groups, geometry "
                    "thresholds, selective dynamics, and an exact fixed-atom mask"
                ),
                "can_promote_to_success": False,
                "publication_ready": False,
            }
    preflight = build_structure_preflight_section(
        family_workdir,
        {
            **arguments,
            "task_family": "adsorption" if project_adsorption else family,
            "stage": "adsorption" if project_adsorption else family,
            "structure_preflight": True,
            "_structure_input_only": True,
        },
    )
    if preflight is None:
        return {
            "status": "BLOCK" if required else "PASS",
            "task_family": family,
            "required_for_task_family": required,
            "structure_path": None,
            "structure_source": None,
            "problems": ["structure_preflight_missing"] if required else [],
            "warnings": [],
            "preflight": None,
            "evidence_ceiling": "developer_tool_structure_preflight_only",
            "qualification_boundary": (
                "VASP safe-submit requires a task-family structure preflight for "
                "structure-sensitive families before scheduler submission; this is not "
                "final input approval or claim evidence"
            ),
            "can_promote_to_success": False,
            "publication_ready": False,
        }
    status = structure_preflight_audit_status(preflight)
    return {
        "status": status,
        "task_family": family,
        "required_for_task_family": required,
        "structure_path": preflight.get("structure_path"),
        "structure_source": preflight.get("structure_source"),
        "problems": preflight.get("problems", []),
        "warnings": preflight.get("warnings", []),
        "preflight": preflight,
        **({"adsorption_scientific_review": preflight["adsorption_scientific_review"]} if preflight.get("adsorption_scientific_review") else {}),
        **({"adsorption_centering": preflight["adsorption_centering"]} if preflight.get("adsorption_centering") else {}),
        "evidence_ceiling": "developer_tool_structure_preflight_only",
        "qualification_boundary": (
            "VASP safe-submit requires a task-family structure preflight for "
            "structure-sensitive families before scheduler submission; this is not "
            "final input approval or claim evidence"
        ),
        "can_promote_to_success": False,
        "publication_ready": False,
    }


def adsorption_submit_contract_problems(arguments: JsonDict) -> list[str]:
    problems: list[str] = []
    scientific_policy = arguments.get("adsorption_scientific_policy") or {}
    policy = arguments.get("selective_dynamics_policy")
    if isinstance(policy, dict):
        groups = policy.get("groups")
        roles = (
            [group.get("role") for group in groups if isinstance(group, dict)]
            if isinstance(groups, list)
            else []
        )
        if roles.count("adsorbate") != 1:
            problems.append("selective_dynamics_policy_adsorbate_group_required")
    else:
        for field in ["adsorbate_indices", "slab_indices", "fixed_layer_indices"]:
            value = arguments.get(field) or scientific_policy.get(field)
            if not isinstance(value, list) or not value:
                problems.append(f"{field}_required")
    if policy is None and arguments.get("require_selective_dynamics") is not True:
        problems.append("selective_dynamics_requirement_missing")
    for field in [
        "min_adsorbate_height",
        "min_adsorbate_slab_distance",
        "min_lateral_image_distance",
        "min_vacuum_thickness",
    ]:
        value = arguments.get(field)
        if value is None:
            problems.append(f"{field}_required")
            continue
        try:
            positive = float(value) > 0
        except (TypeError, ValueError):
            positive = False
        if not positive:
            problems.append(f"{field}_invalid")
    return problems


def build_vasp_submit_input_bundle_gate(arguments: JsonDict) -> JsonDict:
    from servers.vasp_values import is_remote_backend, resolve_vasp_backend

    required_ref_fields = [
        "input_bundle_ref",
        "input_bundle_manifest_ref",
        "input_bundle_gate_ref",
        "final_input_materialization_preflight_ref",
        "materialization_authorization_preview_ref",
    ]
    refs = {field: optional_string(arguments.get(field)) for field in required_ref_fields}
    missing = [field for field, value in refs.items() if not value]
    gate_status = (optional_string(arguments.get("input_bundle_gate_status")) or "").upper()
    summary_workdir = None
    if not is_remote_backend(resolve_vasp_backend(arguments)):
        summary_workdir = optional_string(arguments.get("workdir"))
    summary_check = verify_vasp_input_bundle_summary(
        arguments.get("input_bundle_summary"),
        refs=refs,
        gate_status=gate_status,
        workdir=summary_workdir,
        task_family=optional_string(arguments.get("task_family")),
    )
    blockers = []
    if missing:
        blockers.append("input_bundle_refs_missing")
    if gate_status not in {"PASS", "OK"}:
        blockers.append("input_bundle_gate_not_passed")
    if summary_check["status"] != "PASS":
        blockers.append("input_bundle_summary_missing")
    return {
        "status": "PASS" if not blockers else "BLOCK",
        "input_bundle_ref": refs["input_bundle_ref"],
        "input_bundle_manifest_ref": refs["input_bundle_manifest_ref"],
        "input_bundle_gate_ref": refs["input_bundle_gate_ref"],
        "input_bundle_gate_status": gate_status or None,
        "final_input_materialization_preflight_ref": refs[
            "final_input_materialization_preflight_ref"
        ],
        "materialization_authorization_preview_ref": refs[
            "materialization_authorization_preview_ref"
        ],
        "missing_refs": missing,
        "summary_verified": summary_check["status"] == "PASS",
        "input_bundle_summary": summary_check["summary"],
        "potcar_summary": summary_check["potcar_summary"],
        "summary_blockers": summary_check["blockers"],
        "blockers": sorted(set(blockers + summary_check["blockers"])),
        "evidence_ceiling": "developer_tool_input_bundle_handoff_only",
        "qualification_boundary": (
            "VASP safe-submit requires bounded input bundle and final-input/materialization "
            "preflight refs plus a machine-checkable input/POTCAR summary before scheduler "
            "submission; these refs and summaries are not final input approval, POTCAR content "
            "approval, materialization permission, or claim evidence"
        ),
        "final_input_approved": False,
        "materialization_permitted": False,
        "can_promote_to_success": False,
        "publication_ready": False,
    }


def verify_vasp_input_bundle_summary(
    summary: object,
    *,
    refs: dict[str, str | None],
    gate_status: str,
    workdir: str | None,
    task_family: str | None = None,
) -> JsonDict:
    from servers.vasp_input_contracts import (
        build_vasp_input_file_manifest,
        build_vasp_input_identity_manifest,
        validate_vasp_input_identity_manifest,
    )

    if not isinstance(summary, dict):
        return {
            "status": "BLOCK",
            "summary": None,
            "potcar_summary": None,
            "blockers": ["input_bundle_summary_missing"],
        }
    blockers: list[str] = []
    for field in [
        "input_bundle_ref",
        "input_bundle_manifest_ref",
        "input_bundle_gate_ref",
        "final_input_materialization_preflight_ref",
        "materialization_authorization_preview_ref",
    ]:
        value = optional_string(summary.get(field))
        if value and refs[field] and value != refs[field]:
            blockers.append(f"{field}_summary_mismatch")
    summary_gate_status = (optional_string(summary.get("input_bundle_gate_status")) or "").upper()
    if summary_gate_status not in {"PASS", "OK"} or summary_gate_status != gate_status:
        blockers.append("input_bundle_gate_status_mismatch")
    materialization_preflight = summary_dict(summary.get("materialization_preflight"))
    if (
        optional_string(materialization_preflight.get("preflight_ref"))
        != refs["final_input_materialization_preflight_ref"]
    ):
        blockers.append("materialization_preflight_ref_mismatch")
    preflight_status = (optional_string(materialization_preflight.get("status")) or "").upper()
    if preflight_status not in {"PASS", "OK"}:
        blockers.append("materialization_preflight_not_passed")
    if materialization_preflight.get("final_input_approved") is True:
        blockers.append("final_input_approval_claimed")
    if materialization_preflight.get("materialization_permitted") is True:
        blockers.append("materialization_permission_claimed")
    authorization_preview = summary_dict(summary.get("materialization_authorization_preview"))
    if (
        optional_string(authorization_preview.get("authorization_preview_ref"))
        != refs["materialization_authorization_preview_ref"]
    ):
        blockers.append("materialization_authorization_preview_ref_mismatch")
    if authorization_preview.get("materialization_permitted") is True:
        blockers.append("authorization_preview_materialization_permission_claimed")
    file_manifest = summary_dict(summary.get("file_manifest"))
    required_files = ["INCAR", "KPOINTS", "POSCAR", "POTCAR"]
    for name in required_files:
        if not isinstance(file_manifest.get(name), dict):
            blockers.append(f"{name.lower()}_manifest_missing")
    if workdir:
        workdir_path = Path(workdir)
        blockers.extend(validate_vasp_input_manifest_against_workdir(file_manifest, workdir_path))
        identity_manifest = summary_dict(summary.get("input_identity_manifest"))
        if not identity_manifest:
            blockers.append("input_identity_manifest_missing")
        else:
            actual_identity = build_vasp_input_identity_manifest(
                file_manifest=build_vasp_input_file_manifest(workdir_path),
                task_family=task_family
                or optional_string(identity_manifest.get("task_family"))
                or "unspecified",
                poscar_path=workdir_path / "POSCAR",
                potcar_path=workdir_path / "POTCAR",
            )
            blockers.extend(str(item) for item in actual_identity.get("blockers") or [])
            identity_check = validate_vasp_input_identity_manifest(
                expected_manifest=identity_manifest,
                actual_manifest=actual_identity,
                workdir=workdir_path,
                task_family=task_family,
            )
            blockers.extend(identity_check["blockers"])
    potcar_summary = verify_vasp_potcar_safe_summary(
        summary.get("potcar_summary"),
        file_manifest=file_manifest,
        workdir=workdir,
    )
    if potcar_summary["status"] != "PASS":
        blockers.extend(potcar_summary["blockers"])
    return {
        "status": "PASS" if not blockers else "BLOCK",
        "summary": compact_vasp_input_bundle_summary(summary),
        "potcar_summary": potcar_summary["summary"],
        "blockers": sorted(set(blockers)),
    }


def validate_vasp_input_manifest_against_workdir(
    file_manifest: JsonDict, workdir: Path
) -> list[str]:
    from servers.vasp_values import file_sha256_ref

    blockers: list[str] = []
    for name in ["INCAR", "KPOINTS", "POSCAR", "POTCAR"]:
        path = workdir / name
        manifest = summary_dict(file_manifest.get(name))
        if not path.exists() or not path.is_file():
            blockers.append(f"{name.lower()}_file_missing")
            continue
        expected_hash = optional_string(manifest.get("content_hash"))
        if expected_hash and expected_hash != file_sha256_ref(path):
            blockers.append(f"{name.lower()}_hash_mismatch")
        expected_size = positive_int(manifest.get("byte_size"), default=-1)
        if expected_size > 0 and expected_size != path.stat().st_size:
            blockers.append(f"{name.lower()}_byte_size_mismatch")
    return blockers


def verify_vasp_potcar_safe_summary(
    summary: object,
    *,
    file_manifest: JsonDict,
    workdir: str | None,
) -> JsonDict:
    from servers.vasp_input_checks import vasp_potcar_verify_order

    if not isinstance(summary, dict):
        return {
            "status": "BLOCK",
            "summary": None,
            "blockers": ["potcar_summary_missing"],
        }
    blockers: list[str] = []
    content_preview = summary.get("content_preview")
    if content_preview is not None and content_preview != "":
        blockers.append("potcar_content_not_redacted")
    if summary.get("licensed_material") is not True:
        blockers.append("potcar_license_boundary_missing")
    if summary.get("content_redacted") is not True:
        blockers.append("potcar_content_not_redacted")
    potcar_manifest = summary_dict(file_manifest.get("POTCAR"))
    manifest_hash = optional_string(potcar_manifest.get("content_hash"))
    summary_hash = optional_string(summary.get("content_hash"))
    if not summary_hash:
        blockers.append("potcar_hash_missing")
    if manifest_hash and summary_hash and manifest_hash != summary_hash:
        blockers.append("potcar_manifest_hash_mismatch")
    manifest_size = positive_int(potcar_manifest.get("byte_size"), default=-1)
    summary_size = positive_int(summary.get("byte_size"), default=-1)
    if manifest_size > 0 and summary_size > 0 and manifest_size != summary_size:
        blockers.append("potcar_manifest_size_mismatch")
    problems = summary.get("problems")
    if isinstance(problems, list) and problems:
        blockers.extend(str(problem) for problem in problems)
    poscar_symbols = [str(item) for item in summary.get("poscar_symbols") or []]
    potcar_symbols = [str(item) for item in summary.get("potcar_symbols") or []]
    if not poscar_symbols:
        blockers.append("potcar_poscar_symbols_missing")
    if not potcar_symbols:
        blockers.append("potcar_symbols_missing")
    if poscar_symbols and potcar_symbols and poscar_symbols != potcar_symbols:
        blockers.append("potcar_symbol_order_mismatch")
    if workdir:
        local_order = vasp_potcar_verify_order(
            {
                "poscar_path": str(Path(workdir) / "POSCAR"),
                "potcar_path": str(Path(workdir) / "POTCAR"),
            }
        )
        if local_order["status"] != "ok":
            blockers.extend(str(problem) for problem in local_order.get("problems", []))
        if poscar_symbols and local_order.get("poscar_symbols") != poscar_symbols:
            blockers.append("potcar_poscar_symbols_workdir_mismatch")
        if potcar_symbols and local_order.get("potcar_symbols") != potcar_symbols:
            blockers.append("potcar_symbols_workdir_mismatch")
    return {
        "status": "PASS" if not blockers else "BLOCK",
        "summary": compact_vasp_potcar_summary(summary),
        "blockers": sorted(set(blockers)),
    }


def compact_vasp_input_bundle_summary(summary: JsonDict) -> JsonDict:
    file_manifest = summary_dict(summary.get("file_manifest"))
    poscar_manifest = summary_dict(file_manifest.get("POSCAR"))
    return {
        "input_bundle_ref": optional_string(summary.get("input_bundle_ref")),
        "input_bundle_manifest_ref": optional_string(summary.get("input_bundle_manifest_ref")),
        "input_bundle_gate_ref": optional_string(summary.get("input_bundle_gate_ref")),
        "final_input_materialization_preflight_ref": optional_string(
            summary.get("final_input_materialization_preflight_ref")
        ),
        "materialization_authorization_preview_ref": optional_string(
            summary.get("materialization_authorization_preview_ref")
        ),
        "has_materialization_preflight": isinstance(summary.get("materialization_preflight"), dict),
        "has_materialization_authorization_preview": isinstance(
            summary.get("materialization_authorization_preview"), dict
        ),
        "file_manifest_names": sorted(str(name) for name in file_manifest),
        "poscar_content_hash": optional_string(poscar_manifest.get("content_hash")),
        "input_manifest_sha256": optional_string(
            summary_dict(summary.get("input_identity_manifest")).get("manifest_sha256")
        ),
        "task_family": optional_string(
            summary_dict(summary.get("input_identity_manifest")).get("task_family")
        ),
        "potential_family": optional_string(
            summary_dict(summary.get("input_identity_manifest")).get("potential_family")
        ),
        "species_order": [
            str(item)
            for item in summary_dict(summary.get("input_identity_manifest")).get("species_order")
            or []
        ],
        "has_potcar_summary": isinstance(summary.get("potcar_summary"), dict),
    }


def compact_vasp_potcar_summary(summary: JsonDict) -> JsonDict:
    return {
        "status": optional_string(summary.get("status")),
        "potcar_spec_ref": optional_string(summary.get("potcar_spec_ref")),
        "poscar_symbols": [str(item) for item in summary.get("poscar_symbols") or []],
        "potcar_symbols": [str(item) for item in summary.get("potcar_symbols") or []],
        "species_order": [str(item) for item in summary.get("species_order") or []],
        "potential_family": optional_string(summary.get("potential_family")),
        "potential_mapping": summary.get("potential_mapping"),
        "entry_count": positive_int(summary.get("entry_count"), default=0),
        "content_hash": optional_string(summary.get("content_hash")),
        "byte_size": positive_int(summary.get("byte_size"), default=0),
        "licensed_material": summary.get("licensed_material") is True,
        "content_redacted": summary.get("content_redacted") is True
        and summary.get("content_preview") in (None, ""),
    }


def build_vasp_submit_decision_source_gate(arguments: JsonDict) -> JsonDict:
    c2_ref_fields = [
        "research_decision_package_ref",
        "method_decision_ref",
        "modeling_decision_ref",
        "parameter_decision_set_ref",
    ]
    c2_refs = {field: optional_string(arguments.get(field)) for field in c2_ref_fields}
    missing_c2 = [field for field, value in c2_refs.items() if not value]
    manual_mode = arguments.get("manual_reproduction_mode") is True
    manual_ref_fields = [
        "manual_parameter_source_ref",
        "manual_user_parameter_ref",
        "manual_reproduction_qualification_ceiling",
    ]
    manual_refs = {field: optional_string(arguments.get(field)) for field in manual_ref_fields}
    missing_manual = [field for field, value in manual_refs.items() if not value]
    forbid_auto_upgrade = arguments.get("manual_reproduction_forbid_auto_upgrade") is True
    if not missing_c2 and not manual_mode:
        return {
            "status": "PASS",
            "mode": "research_decision_package",
            **c2_refs,
            "missing_refs": [],
            "blockers": [],
            "evidence_ceiling": "developer_tool_submit_gate_only",
            "qualification_boundary": (
                "C2 decision refs are carried as submit gate refs only; they are not revalidated "
                "against a persistent decision store by this MCP tool"
            ),
            "can_promote_to_success": False,
            "publication_ready": False,
        }
    if manual_mode and not missing_manual and forbid_auto_upgrade:
        return {
            "status": "PASS",
            "mode": "manual_reproduction",
            "manual_parameter_source_ref": manual_refs["manual_parameter_source_ref"],
            "manual_user_parameter_ref": manual_refs["manual_user_parameter_ref"],
            "manual_reproduction_qualification_ceiling": manual_refs[
                "manual_reproduction_qualification_ceiling"
            ],
            "forbid_auto_upgrade": True,
            "missing_refs": [],
            "blockers": [],
            "evidence_ceiling": manual_refs["manual_reproduction_qualification_ceiling"],
            "qualification_boundary": (
                "Manual reproduction mode carries user-supplied parameter/source refs only; "
                "it cannot auto-upgrade to C2 approval, final input approval, or claim evidence"
            ),
            "can_promote_to_success": False,
            "publication_ready": False,
        }
    blockers = []
    if missing_c2:
        blockers.append("c2_decision_refs_missing")
    if manual_mode and missing_manual:
        blockers.append("manual_reproduction_refs_missing")
    if manual_mode and not forbid_auto_upgrade:
        blockers.append("manual_reproduction_auto_upgrade_not_forbidden")
    if not manual_mode:
        blockers.append("manual_reproduction_mode_not_enabled")
    return {
        "status": "BLOCK",
        "mode": "manual_reproduction" if manual_mode else "missing",
        **c2_refs,
        "manual_parameter_source_ref": manual_refs["manual_parameter_source_ref"],
        "manual_user_parameter_ref": manual_refs["manual_user_parameter_ref"],
        "manual_reproduction_qualification_ceiling": manual_refs[
            "manual_reproduction_qualification_ceiling"
        ],
        "forbid_auto_upgrade": forbid_auto_upgrade,
        "missing_refs": missing_c2 if not manual_mode else missing_manual,
        "blockers": blockers,
        "evidence_ceiling": "blocked_before_submit",
        "qualification_boundary": (
            "VASP safe-submit requires complete C2 decision refs or an explicit manual "
            "reproduction contract before scheduler submission"
        ),
        "can_promote_to_success": False,
        "publication_ready": False,
    }


def build_vasp_submit_structure_package_gate(arguments: JsonDict, *, family: str) -> JsonDict:
    required = family in STRUCTURE_PACKAGE_REQUIRED_FAMILIES
    required_ref_fields = [
        "structure_package_ref",
        "source_artifact_ref",
        "canonical_object_ref",
        "conversion_receipt_ref",
        "lineage_ref",
        "task_family_structure_gate_ref",
    ]
    refs = {field: optional_string(arguments.get(field)) for field in required_ref_fields}
    missing = [field for field, value in refs.items() if not value]
    refs_supplied = any(refs.values())
    gate_status = (
        optional_string(arguments.get("task_family_structure_gate_status")) or ""
    ).upper()
    summary_check = verify_vasp_structure_package_summary(
        arguments.get("structure_package_summary"),
        refs=refs,
        family=family,
        gate_status=gate_status,
    )
    blockers = []
    if required and missing:
        blockers.append("structure_package_refs_missing")
    if required and gate_status not in {"PASS", "OK"}:
        blockers.append("task_family_structure_gate_not_passed")
    if (required or refs_supplied) and summary_check["status"] != "PASS":
        blockers.append("structure_package_summary_missing")
    status = "PASS" if not blockers else "BLOCK"
    return {
        "status": status,
        "task_family": family,
        "required_for_task_family": required,
        "structure_package_ref": refs["structure_package_ref"],
        "source_artifact_ref": refs["source_artifact_ref"],
        "canonical_object_ref": refs["canonical_object_ref"],
        "conversion_receipt_ref": refs["conversion_receipt_ref"],
        "lineage_ref": refs["lineage_ref"],
        "task_family_structure_gate_ref": refs["task_family_structure_gate_ref"],
        "task_family_structure_gate_status": gate_status or None,
        "summary_verified": summary_check["status"] == "PASS",
        "structure_package_summary": summary_check["summary"],
        "missing_refs": missing,
        "summary_blockers": summary_check["blockers"],
        "blockers": blockers + summary_check["blockers"],
        "evidence_ceiling": "developer_tool_structure_handoff_only",
        "qualification_boundary": (
            "VASP safe-submit requires MCP structure handoff refs for structure-sensitive families; "
            "these refs and summaries are not final input approval or claim evidence"
        ),
        "can_promote_to_success": False,
        "publication_ready": False,
    }


def verify_vasp_structure_package_summary(
    summary: object,
    *,
    refs: dict[str, str | None],
    family: str,
    gate_status: str,
) -> JsonDict:
    if not isinstance(summary, dict):
        return {
            "status": "BLOCK",
            "summary": None,
            "blockers": ["structure_package_summary_missing"],
        }
    blockers: list[str] = []
    package_ref = optional_string(summary.get("structure_package_ref"))
    if package_ref and package_ref != refs["structure_package_ref"]:
        blockers.append("structure_package_ref_mismatch")
    for field in [
        "source_artifact_ref",
        "canonical_object_ref",
        "conversion_receipt_ref",
        "lineage_ref",
        "task_family_structure_gate_ref",
    ]:
        value = optional_string(summary.get(field))
        if value and refs[field] and value != refs[field]:
            blockers.append(f"{field}_mismatch")
    source_artifact = summary_dict(summary.get("source_artifact"))
    canonical_object = summary_dict(summary.get("canonical_object"))
    conversion_receipt = summary_dict(summary.get("conversion_receipt"))
    lineage = summary_dict(summary.get("lineage"))
    gate = summary_dict(summary.get("task_family_structure_gate"))
    manifest = summary_dict(summary.get("handoff_manifest"))
    if source_artifact.get("source_artifact_ref") != refs["source_artifact_ref"]:
        blockers.append("source_artifact_summary_mismatch")
    if canonical_object.get("canonical_object_id") != refs["canonical_object_ref"]:
        blockers.append("canonical_object_summary_mismatch")
    if canonical_object.get("source_artifact_ref") != refs["source_artifact_ref"]:
        blockers.append("canonical_source_ref_mismatch")
    if conversion_receipt.get("conversion_receipt_id") != refs["conversion_receipt_ref"]:
        blockers.append("conversion_receipt_summary_mismatch")
    if conversion_receipt.get("input_ref") != refs["source_artifact_ref"]:
        blockers.append("conversion_receipt_input_mismatch")
    if conversion_receipt.get("output_ref") != refs["canonical_object_ref"]:
        blockers.append("conversion_receipt_output_mismatch")
    if lineage.get("lineage_ref") != refs["lineage_ref"]:
        blockers.append("lineage_summary_mismatch")
    parent_refs = lineage.get("parent_refs")
    if not isinstance(parent_refs, list) or refs["source_artifact_ref"] not in parent_refs:
        blockers.append("lineage_parent_missing_source_artifact")
    if lineage.get("output_ref") != refs["canonical_object_ref"]:
        blockers.append("lineage_output_mismatch")
    if gate.get("gate_ref") != refs["task_family_structure_gate_ref"]:
        blockers.append("task_family_gate_summary_mismatch")
    gate_summary_status = (optional_string(gate.get("status")) or "").upper()
    if gate_summary_status not in {"PASS", "OK"} or gate_summary_status != gate_status:
        blockers.append("task_family_gate_status_mismatch")
    gate_family = optional_string(gate.get("task_family"))
    if gate_family and gate_family != family:
        blockers.append("task_family_gate_family_mismatch")
    artifact_hash = optional_string(source_artifact.get("content_hash"))
    canonical_hash = optional_string(canonical_object.get("structure_hash"))
    receipt_input_hash = optional_string(conversion_receipt.get("input_content_hash"))
    receipt_output_hash = optional_string(conversion_receipt.get("output_content_hash"))
    if not artifact_hash:
        blockers.append("source_artifact_hash_missing")
    if not canonical_hash:
        blockers.append("canonical_structure_hash_missing")
    if receipt_input_hash and artifact_hash and receipt_input_hash != artifact_hash:
        blockers.append("conversion_receipt_input_hash_mismatch")
    if receipt_output_hash and canonical_hash and receipt_output_hash != canonical_hash:
        blockers.append("conversion_receipt_output_hash_mismatch")
    if manifest:
        manifest_source = summary_dict(manifest.get("source_artifact"))
        manifest_canonical = summary_dict(manifest.get("canonical_object"))
        manifest_receipt = summary_dict(manifest.get("conversion_receipt"))
        if manifest_source.get("content_hash") != artifact_hash:
            blockers.append("handoff_manifest_source_hash_mismatch")
        if manifest_canonical.get("structure_hash") != canonical_hash:
            blockers.append("handoff_manifest_canonical_hash_mismatch")
        if manifest_receipt.get("input_content_hash") != artifact_hash:
            blockers.append("handoff_manifest_receipt_hash_mismatch")
        if manifest_receipt.get("output_content_hash") not in {None, canonical_hash}:
            blockers.append("handoff_manifest_receipt_output_hash_mismatch")
    return {
        "status": "PASS" if not blockers else "BLOCK",
        "summary": compact_vasp_structure_package_summary(summary),
        "blockers": sorted(set(blockers)),
    }


def summary_dict(value: object) -> JsonDict:
    return dict(value) if isinstance(value, dict) else {}


def compact_vasp_structure_package_summary(summary: JsonDict) -> JsonDict:
    canonical_object = summary_dict(summary.get("canonical_object"))
    return {
        "structure_package_ref": optional_string(summary.get("structure_package_ref")),
        "source_artifact_ref": optional_string(summary.get("source_artifact_ref")),
        "canonical_object_ref": optional_string(summary.get("canonical_object_ref")),
        "conversion_receipt_ref": optional_string(summary.get("conversion_receipt_ref")),
        "lineage_ref": optional_string(summary.get("lineage_ref")),
        "task_family_structure_gate_ref": optional_string(
            summary.get("task_family_structure_gate_ref")
        ),
        "canonical_structure_hash": optional_string(canonical_object.get("structure_hash")),
        "has_source_artifact": isinstance(summary.get("source_artifact"), dict),
        "has_canonical_object": isinstance(summary.get("canonical_object"), dict),
        "has_conversion_receipt": isinstance(summary.get("conversion_receipt"), dict),
        "has_lineage": isinstance(summary.get("lineage"), dict),
        "has_task_family_structure_gate": isinstance(
            summary.get("task_family_structure_gate"), dict
        ),
        "has_handoff_manifest": isinstance(summary.get("handoff_manifest"), dict),
    }
