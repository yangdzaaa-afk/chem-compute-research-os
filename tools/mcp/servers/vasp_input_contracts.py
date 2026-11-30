"""VASP input identity, parameter reasons and handoff contracts."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from chem_compute_vasp.daily_inputs import normalize_task_family as normalize_task_family
from chem_compute_vasp.daily_inputs import parse_potcar_metadata as parse_potcar_metadata
from chem_compute_vasp.daily_inputs import positive_int as positive_int
from chem_compute_vasp.text_output import parse_poscar_summary
from chem_mcp_shared import JsonDict, optional_string

STRUCTURE_PACKAGE_REQUIRED_FAMILIES = {
    "adsorption",
    "slab",
    "surface",
    "interface",
    "defect",
    "neb",
    "aimd",
}


VASP_CRITICAL_INCAR_PARAMS = {
    "ENCUT",
    "ISPIN",
    "ISMEAR",
    "SIGMA",
    "EDIFF",
    "EDIFFG",
    "ISIF",
    "IBRION",
    "NSW",
    "MAGMOM",
    "LDAU",
    "LDAUU",
    "LDAUL",
    "LDAUJ",
}


VASP_FAMILY_REASON_PARAMS = {
    "neb": {"IMAGES", "LCLIMB", "SPRING", "IOPT", "POTIM", "LWAVE", "LCHARG"},
    "band": {"ICHARG", "LWAVE", "LORBIT"},
    "dos": {"NEDOS", "LORBIT", "ISMEAR", "SIGMA"},
    "phonon": {"IBRION", "POTIM", "NFREE"},
    "aimd": {"MDALGO", "TEBEG", "TEEND", "POTIM", "NSW", "SMASS"},
    "soc": {"LSORBIT", "SAXIS", "MAGMOM", "GGA_COMPAT"},
    "hybrid": {"LHFCALC", "HFSCREEN", "AEXX", "ALGO", "TIME"},
}


def vasp_materialize_input_bundle(arguments: JsonDict) -> JsonDict:
    """Delegate controlled VASP input staging to the shared MCP transfer boundary."""
    from mcp_vasp_materialization import materialize_vasp_input_bundle

    return materialize_vasp_input_bundle(arguments)


def normalize_incar_mapping(value: object) -> dict[str, str]:
    if not isinstance(value, dict):
        return {}
    return {
        str(key).strip().upper(): str(raw).strip() for key, raw in value.items() if str(key).strip()
    }


def normalize_reason_mapping(value: object) -> dict[str, str]:
    if not isinstance(value, dict):
        return {}
    return {
        str(key).strip().upper(): str(raw).strip() for key, raw in value.items() if str(key).strip()
    }


def validate_manual_reproduction_contract(value: object) -> JsonDict:
    if value is None:
        return {"status": "BLOCK", "blockers": [], "contract": None}
    if not isinstance(value, dict):
        return {
            "status": "BLOCK",
            "blockers": ["manual_reproduction_contract_invalid_type"],
            "contract": None,
            "expected_type": "object",
            "actual_type": type(value).__name__,
        }
    required_fields = ["source_ref", "operator", "reason", "qualification_ceiling"]
    contract = {field: optional_string(value.get(field)) for field in required_fields}
    missing = [field for field, item in contract.items() if not item]
    blockers = [f"manual_reproduction_{field}_missing" for field in missing]
    if value.get("forbid_claim_evidence") is not True:
        blockers.append("manual_reproduction_claim_evidence_not_forbidden")
    return {
        "status": "PASS" if not blockers else "BLOCK",
        "blockers": blockers,
        "contract": {
            **contract,
            "forbid_claim_evidence": bool(value.get("forbid_claim_evidence")),
            "publication_ready": False,
            "can_promote_to_claim_evidence": False,
        }
        if not blockers
        else None,
    }


def parameter_reason_source_gate(decision_refs: object, manual: object) -> JsonDict:
    refs = decision_refs if isinstance(decision_refs, dict) else {}
    required_refs = [
        "research_decision_package_ref",
        "method_decision_ref",
        "modeling_decision_ref",
        "parameter_decision_set_ref",
    ]
    missing_refs = [name for name in required_refs if not optional_string(refs.get(name))]
    if not missing_refs:
        return {
            "status": "PASS",
            "mode": "research_decision_package",
            "missing_refs": [],
            "manual_reproduction_contract": None,
        }
    manual_gate = validate_manual_reproduction_contract(manual)
    if manual_gate["status"] == "PASS":
        return {
            "status": "PASS",
            "mode": "manual_reproduction",
            "missing_refs": [],
            "manual_reproduction_contract": manual_gate["contract"],
        }
    return {
        "status": "BLOCK",
        "mode": "missing",
        "missing_refs": missing_refs,
        "blockers": [
            "parameter_reason_decision_refs_missing",
            *manual_gate.get("blockers", []),
        ],
        "manual_reproduction_contract": None,
    }


def critical_vasp_reason_parameters(family: str, incar: dict[str, str]) -> set[str]:
    from servers.vasp_output_routes import truthy

    params = set(VASP_CRITICAL_INCAR_PARAMS)
    params.update(VASP_FAMILY_REASON_PARAMS.get(family, set()))
    if truthy(incar.get("LDAU")):
        params.update({"LDAUL", "LDAUU", "LDAUJ"})
    return params


def vasp_parameter_reason_coverage(arguments: JsonDict) -> JsonDict:
    incar = normalize_incar_mapping(arguments.get("incar"))
    family = normalize_task_family(str(arguments.get("task_family") or "static"))
    reasons = normalize_reason_mapping(
        arguments.get("parameter_reasons") or arguments.get("_reasons") or {}
    )
    source_gate = parameter_reason_source_gate(
        arguments.get("decision_refs"),
        arguments.get("manual_reproduction_contract"),
    )
    critical = critical_vasp_reason_parameters(family, incar)
    missing = []
    covered = []
    for name in sorted(critical):
        if name not in incar:
            continue
        reason = reasons.get(name)
        if not reason:
            missing.append(name)
            continue
        covered.append(
            {
                "name": name,
                "value": incar[name],
                "reason": reason,
                "coverage_status": "covered",
            }
        )
    blockers = []
    if source_gate["status"] != "PASS":
        blockers.append("parameter_reason_source_missing")
    if missing:
        blockers.append("critical_parameter_reasons_missing")
    return {
        "schema_version": "chem_compute_vasp_parameter_reason_coverage.v1",
        "engine": "vasp",
        "task_family": family,
        "critical_parameter_names": sorted(critical),
        "covered_parameters": covered,
        "missing_parameters": missing,
        "decision_source_gate": source_gate,
        "gate_status": "PASS" if not blockers else "BLOCK",
        "blockers": blockers,
        "qualification_ceiling": "parameter_reason_audit_only",
        "publication_ready": False,
        "can_promote_to_success": False,
    }


def build_vasp_input_bundle_submit_handoff(
    *,
    workdir: Path,
    family: str,
    input_summary: JsonDict | None,
    potcar_summary: JsonDict | None,
    planned_input_bytes: dict[str, bytes] | None = None,
    poscar_path: Path | None = None,
    potcar_path: Path | None = None,
    potential_family: str | None = None,
    potential_mapping: object = None,
) -> JsonDict:
    from servers.vasp_values import stable_json_hash

    manifest = build_vasp_input_file_manifest(workdir, planned_bytes=planned_input_bytes)
    identity_manifest = build_vasp_input_identity_manifest(
        file_manifest=manifest,
        task_family=family,
        poscar_path=poscar_path or (workdir / "POSCAR"),
        potcar_path=potcar_path or (workdir / "POTCAR"),
        potential_family=potential_family,
        potential_mapping=potential_mapping,
    )
    basis = {
        "workdir": str(workdir),
        "family": family,
        "manifest": manifest,
        "input_identity_manifest": identity_manifest,
        "input_status": (input_summary or {}).get("status"),
    }
    bundle_hash = stable_json_hash(basis)
    input_bundle_ref = f"input-bundle:{bundle_hash[:16]}"
    input_bundle_manifest_ref = f"input-bundle-manifest:{bundle_hash[16:32]}"
    input_bundle_gate_ref = f"input-bundle-gate:{bundle_hash[32:48]}"
    preflight_ref = f"vasp-final-input-preflight:{bundle_hash[48:64]}"
    authorization_preview_ref = f"vasp-materialization-authorization-preview:{bundle_hash[:12]}"
    gate_blockers = []
    if not input_summary or input_summary.get("status") != "ok":
        gate_blockers.append("input_set_invalid")
    if potcar_summary and potcar_summary.get("status") != "ok":
        gate_blockers.extend(str(item) for item in potcar_summary.get("problems") or [])
    gate_blockers.extend(str(item) for item in identity_manifest.get("blockers") or [])
    gate_status = "PASS" if not gate_blockers else "BLOCK"
    safe_potcar_summary = build_vasp_potcar_safe_handoff_summary(
        workdir=workdir,
        potcar_summary=potcar_summary,
        manifest=manifest,
        bundle_hash=bundle_hash,
    )
    return {
        "input_bundle_ref": input_bundle_ref,
        "input_bundle_manifest_ref": input_bundle_manifest_ref,
        "input_bundle_gate_ref": input_bundle_gate_ref,
        "input_bundle_gate_status": gate_status,
        "final_input_materialization_preflight_ref": preflight_ref,
        "materialization_authorization_preview_ref": authorization_preview_ref,
        "input_bundle_summary": {
            "input_bundle_ref": input_bundle_ref,
            "input_bundle_manifest_ref": input_bundle_manifest_ref,
            "input_bundle_gate_ref": input_bundle_gate_ref,
            "input_bundle_gate_status": gate_status,
            "final_input_materialization_preflight_ref": preflight_ref,
            "materialization_authorization_preview_ref": authorization_preview_ref,
            "workdir": str(workdir),
            "materialization_preflight": {
                "preflight_ref": preflight_ref,
                "status": gate_status,
                "final_input_approved": False,
                "materialization_permitted": False,
                "blockers": sorted(set(gate_blockers)),
            },
            "materialization_authorization_preview": {
                "authorization_preview_ref": authorization_preview_ref,
                "status": gate_status,
                "materialization_permitted": False,
            },
            "file_manifest": manifest,
            "input_identity_manifest": identity_manifest,
            "potcar_summary": safe_potcar_summary,
            "qualification_boundary": (
                "This handoff summary is a local MCP input-bundle check only. It does not "
                "approve final VASP input, grant materialization permission, expose POTCAR "
                "content, submit compute, or support claim evidence."
            ),
            "can_promote_to_success": False,
            "publication_ready": False,
        },
    }


def build_vasp_input_file_manifest(
    workdir: Path,
    *,
    planned_bytes: dict[str, bytes] | None = None,
    remote_file_metadata: object = None,
) -> JsonDict:
    from servers.vasp_values import file_sha256_ref

    roles = {
        "INCAR": "control",
        "KPOINTS": "kpoints",
        "POSCAR": "structure",
        "POTCAR": "licensed_potential",
    }
    manifest: JsonDict = {}
    for name, role in roles.items():
        path = workdir / name
        raw = (planned_bytes or {}).get(name)
        if raw is not None:
            entry = {
                "role": role,
                "content_hash": "sha256:" + hashlib.sha256(raw).hexdigest(),
                "byte_size": len(raw),
            }
        elif path.exists() and path.is_file():
            entry = {
                "role": role,
                "content_hash": file_sha256_ref(path),
                "byte_size": path.stat().st_size,
            }
        else:
            remote_entry = (
                remote_file_metadata.get(name) if isinstance(remote_file_metadata, dict) else None
            )
            remote_hash = optional_string(
                remote_entry.get("sha256") if isinstance(remote_entry, dict) else None
            )
            remote_size = remote_entry.get("size") if isinstance(remote_entry, dict) else None
            if (
                isinstance(remote_hash, str)
                and re.fullmatch(r"[0-9a-fA-F]{64}", remote_hash)
                and type(remote_size) is int
                and remote_size > 0
                and remote_entry.get("exists") is True
            ):
                entry = {
                    "role": role,
                    "content_hash": "sha256:" + remote_hash.lower(),
                    "byte_size": remote_size,
                }
            else:
                entry = {"role": role, "content_hash": None, "byte_size": None}
        if name == "POTCAR":
            entry.update({"licensed_material": True, "content_redacted": True})
        manifest[name] = entry
    return manifest


def build_vasp_input_identity_manifest(
    *,
    file_manifest: JsonDict,
    task_family: str,
    poscar_path: Path,
    potcar_path: Path,
    potential_family: str | None = None,
    potential_mapping: object = None,
) -> JsonDict:
    from servers.vasp_input_checks import normalize_potential_family, normalize_potential_mapping
    from servers.vasp_submit_input_gates import summary_dict
    from servers.vasp_values import stable_json_hash

    structure = parse_poscar_summary(poscar_path)
    potcar_metadata_path = potcar_path
    if not potcar_metadata_path.is_file() and (potcar_path.parent / "POTCAR.symbols").is_file():
        potcar_metadata_path = potcar_path.parent / "POTCAR.symbols"
    potcar = parse_potcar_metadata(potcar_metadata_path)
    declared_mapping = normalize_potential_mapping(potential_mapping)
    actual_mapping = potcar.get("potential_mapping")
    family = optional_string(potcar.get("potential_family"))
    species_order = [str(item) for item in (structure or {}).get("symbols") or []]
    mapping = actual_mapping
    file_hashes = {
        name: optional_string(summary_dict(file_manifest.get(name)).get("content_hash"))
        for name in ("POSCAR", "POTCAR", "INCAR", "KPOINTS")
    }
    body: JsonDict = {
        "schema": "chem.vasp.input-manifest.v1",
        "task_family": task_family,
        "file_hashes": file_hashes,
        "species_order": species_order,
        "structure_identity_sha256": file_hashes["POSCAR"],
        "potential_family": family,
        "potential_family_source": potcar.get("family_source"),
        "potential_mapping": mapping,
        "potential_mapping_source": potcar.get("mapping_source"),
        "content_redacted": True,
        "blockers": [],
    }
    if not body["species_order"]:
        body["blockers"].append("poscar_identity_unavailable")
    potcar_symbols = [str(item) for item in potcar.get("symbols") or []]
    if potcar_symbols != species_order:
        body["blockers"].append("potcar_symbol_order_mismatch")
    if potential_family:
        if not family:
            body["blockers"].append("potential_family_unverified")
        elif normalize_potential_family(potential_family) != normalize_potential_family(family):
            body["blockers"].append("potential_family_mismatch")
    if potential_mapping is not None:
        if declared_mapping is None or set(declared_mapping) != set(species_order):
            body["blockers"].append("potential_mapping_species_mismatch")
        elif not isinstance(actual_mapping, list):
            body["blockers"].append("potential_mapping_unverified")
        else:
            expected_mapping = [
                {"element": symbol, "potential": declared_mapping[symbol]}
                for symbol in species_order
            ]
            if expected_mapping != actual_mapping:
                body["blockers"].append("potential_mapping_mismatch")
    body["blockers"] = sorted(set(body["blockers"]))
    body["manifest_sha256"] = "sha256:" + stable_json_hash(body)
    return body


def validate_vasp_input_identity_manifest(
    *,
    expected_manifest: JsonDict,
    actual_manifest: JsonDict,
    workdir: Path,
    task_family: str | None = None,
) -> JsonDict:
    from servers.vasp_input_checks import normalize_potential_family
    from servers.vasp_submit_input_gates import summary_dict
    from servers.vasp_values import stable_json_hash

    blockers = []
    expected_digest = optional_string(expected_manifest.get("manifest_sha256"))
    digest_basis = dict(expected_manifest)
    digest_basis.pop("manifest_sha256", None)
    if not expected_digest or expected_digest != "sha256:" + stable_json_hash(digest_basis):
        blockers.append("input_manifest_digest_mismatch")
    expected_hashes = summary_dict(expected_manifest.get("file_hashes"))
    actual_hashes = summary_dict(actual_manifest.get("file_hashes"))
    for name in ("POSCAR", "POTCAR", "INCAR", "KPOINTS"):
        expected_hash = optional_string(expected_hashes.get(name))
        if expected_hash and expected_hash != optional_string(actual_hashes.get(name)):
            blockers.append(f"{name.lower()}_hash_mismatch")
    expected_structure = optional_string(expected_manifest.get("structure_identity_sha256"))
    if expected_structure and expected_structure != optional_string(
        actual_manifest.get("structure_identity_sha256")
    ):
        blockers.append("structure_identity_mismatch")
    expected_order = [str(item) for item in expected_manifest.get("species_order") or []]
    actual_order = [str(item) for item in actual_manifest.get("species_order") or []]
    if expected_order and expected_order != actual_order:
        blockers.append("species_order_mismatch")
    expected_family = optional_string(expected_manifest.get("potential_family"))
    actual_family = optional_string(actual_manifest.get("potential_family"))
    if expected_family:
        if not actual_family:
            blockers.append("potential_family_unverified")
        elif normalize_potential_family(expected_family) != normalize_potential_family(
            actual_family
        ):
            blockers.append("potential_family_mismatch")
    expected_mapping = expected_manifest.get("potential_mapping")
    actual_mapping = actual_manifest.get("potential_mapping")
    if isinstance(expected_mapping, list) and expected_mapping:
        if not isinstance(actual_mapping, list):
            blockers.append("potential_mapping_unverified")
        elif expected_mapping != actual_mapping:
            blockers.append("potential_mapping_mismatch")
    expected_family_task = optional_string(expected_manifest.get("task_family"))
    if (
        task_family
        and expected_family_task
        and normalize_task_family(task_family) != normalize_task_family(expected_family_task)
    ):
        blockers.append("task_family_mismatch")
    return {
        "status": "PASS" if not blockers else "BLOCK",
        "blockers": sorted(set(blockers)),
        "expected_manifest_sha256": expected_digest,
        "actual_manifest_sha256": optional_string(actual_manifest.get("manifest_sha256")),
        "can_promote_to_success": False,
    }


def build_vasp_potcar_safe_handoff_summary(
    *,
    workdir: Path,
    potcar_summary: JsonDict | None,
    manifest: JsonDict,
    bundle_hash: str,
) -> JsonDict:
    from servers.vasp_submit_input_gates import summary_dict
    from servers.vasp_values import path_redacted

    manifest_potcar = summary_dict(manifest.get("POTCAR"))
    order = potcar_summary or {}
    return {
        "status": order.get("status") or "missing",
        "potcar_spec_ref": f"potcar-spec:{bundle_hash[:16]}",
        "poscar_symbols": [str(item) for item in order.get("poscar_symbols") or []],
        "potcar_symbols": [str(item) for item in order.get("potcar_symbols") or []],
        "species_order": [str(item) for item in order.get("species_order") or []],
        "potential_family": optional_string(order.get("potential_family")),
        "potential_mapping": order.get("potential_mapping"),
        "entry_count": positive_int(order.get("entry_count"), default=0),
        "content_hash": optional_string(manifest_potcar.get("content_hash")),
        "byte_size": manifest_potcar.get("byte_size"),
        "licensed_material": True,
        "content_redacted": True,
        "content_preview": None,
        "problems": [str(problem) for problem in order.get("problems") or []],
        "source_path_redacted": path_redacted(workdir / "POTCAR"),
        "qualification_boundary": (
            "POTCAR is licensed material; MCP handoff exposes order/hash/size only and "
            "never returns POTCAR content."
        ),
    }
