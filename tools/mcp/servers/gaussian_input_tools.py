"""Adapt Gaussian input rendering, reason checks and log parsing to MCP."""

from __future__ import annotations

import re
from pathlib import Path

from chem_mcp_shared import JsonDict, optional_string

from servers.gaussian_batch_tools import validate_manual_molecule_source_contract
from servers.gaussian_toolkit_runtime import gaussian_product, toolkit

GAUSSIAN_CRITICAL_REASON_FIELDS = {
    "method",
    "basis",
    "job_type",
    "charge",
    "multiplicity",
    "nprocshared",
    "mem",
    "chk",
}


GAUSSIAN_FAMILY_REASON_FIELDS = {
    "opt": {"opt_settings", "scf_settings"},
    "freq": {"freq", "temperature", "scale_factor_policy"},
    "opt_freq": {"opt_settings", "freq", "scf_settings"},
    "td": {"td_settings", "states"},
    "irc": {"irc_direction", "stepsize", "maxpoints"},
    "scan": {"modredundant", "scan_coordinate"},
}


def gaussian_build_postprocess_node(arguments: JsonDict) -> JsonDict:
    try:
        request = gaussian_product.GaussianPostprocessNodeRequest.model_validate(
            arguments["request"]
        )
        plan = gaussian_product.build_gaussian_postprocess_node(request)
    except (KeyError, TypeError, ValueError):
        return {
            "contract_version": "chem_compute_gaussian.checkpoint_postprocess.v1",
            "status": "BLOCK",
            "capability_ref": "capability.gaussian.checkpoint_postprocess",
            "blockers": ["gaussian_postprocess_request_invalid"],
            "formal_execution_path": "RunnerPort.submit",
            "direct_utility_execution_performed": False,
            "runner_dispatch_performed": False,
            "scientific_success": False,
            "claim_release_performed": False,
            "capability_promotion_performed": False,
        }
    return {
        "contract_version": plan.contract_version,
        "status": "ok" if plan.ready_for_materialization else "BLOCK",
        "capability_ref": plan.task_node.capability_ref,
        "node_plan": plan.model_dump(mode="json"),
        "blockers": plan.blockers,
        "formal_execution_path": "RunnerPort.submit",
        "direct_utility_execution_performed": False,
        "runner_dispatch_performed": False,
        "scientific_success": False,
        "claim_release_performed": False,
        "capability_promotion_performed": False,
    }


def gaussian_route_check(arguments: JsonDict) -> JsonDict:
    return toolkit.audit_route(arguments)


def normalize_gaussian_reason_mapping(value: object) -> dict[str, str]:
    if not isinstance(value, dict):
        return {}
    return {
        str(key).strip().lower(): str(raw).strip() for key, raw in value.items() if str(key).strip()
    }


def normalize_gaussian_task_family(value: object) -> str:
    text = str(value or "sp").strip().lower().replace("-", "_")
    aliases = {
        "single_point": "sp",
        "singlepoint": "sp",
        "optimization": "opt",
        "optfreq": "opt_freq",
        "opt_freq": "opt_freq",
        "td_dft": "td",
        "tddft": "td",
    }
    return aliases.get(text, text or "sp")


def parse_gaussian_route_for_reason_fields(route: str) -> JsonDict:
    cleaned = route.strip()
    cleaned = re.sub(r"^#\s*[a-z]*\s*", "", cleaned, flags=re.I)
    tokens = [token.strip() for token in cleaned.split() if token.strip()]
    method = None
    basis = None
    job_tokens = []
    scf_settings = None
    for token in tokens:
        lower = token.lower()
        if "/" in token and method is None:
            method, basis = token.split("/", 1)
            continue
        if lower.startswith("opt"):
            job_tokens.append("opt")
        elif lower.startswith("freq"):
            job_tokens.append("freq")
        elif lower.startswith("td"):
            job_tokens.append("td")
        elif lower.startswith("irc"):
            job_tokens.append("irc")
        elif lower.startswith("scan") or "modredundant" in lower:
            job_tokens.append("scan")
        if lower.startswith("scf"):
            scf_settings = token
    job_type = "_".join(dict.fromkeys(job_tokens)) if job_tokens else "sp"
    return {
        "method": method,
        "basis": basis,
        "job_type": job_type,
        "opt_settings": "opt" if "opt" in job_tokens else None,
        "freq": "freq" if "freq" in job_tokens else None,
        "scf_settings": scf_settings,
        "td_settings": "td" if "td" in job_tokens else None,
        "irc_direction": "irc" if "irc" in job_tokens else None,
        "modredundant": "scan" if "scan" in job_tokens else None,
    }


def gaussian_reason_source_gate(decision_refs: object, manual: object) -> JsonDict:
    refs = decision_refs if isinstance(decision_refs, dict) else {}
    required_refs = [
        "research_decision_package_ref",
        "method_decision_ref",
        "modeling_decision_ref",
        "parameter_decision_set_ref",
    ]
    missing_refs = [name for name in required_refs if not optional_string(refs.get(name))]
    if not missing_refs:
        return {"status": "PASS", "mode": "research_decision_package", "missing_refs": []}
    manual_gate = validate_manual_molecule_source_contract(manual)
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
            "gaussian_parameter_reason_decision_refs_missing",
            *manual_gate.get("blockers", []),
        ],
    }


def gaussian_parameter_reason_coverage(arguments: JsonDict) -> JsonDict:
    route = str(arguments.get("route") or "")
    link0 = arguments.get("link0") if isinstance(arguments.get("link0"), dict) else {}
    family = normalize_gaussian_task_family(arguments.get("task_family"))
    reasons = normalize_gaussian_reason_mapping(arguments.get("parameter_reasons") or {})
    route_parts = parse_gaussian_route_for_reason_fields(route)
    values = {
        "method": route_parts.get("method"),
        "basis": route_parts.get("basis"),
        "job_type": route_parts.get("job_type"),
        "charge": arguments.get("charge"),
        "multiplicity": arguments.get("multiplicity"),
        "nprocshared": link0.get("nprocshared") or link0.get("%nprocshared"),
        "mem": link0.get("mem") or link0.get("%mem"),
        "chk": link0.get("chk") or link0.get("%chk"),
        "opt_settings": route_parts.get("opt_settings"),
        "freq": route_parts.get("freq"),
        "scf_settings": route_parts.get("scf_settings"),
        "td_settings": route_parts.get("td_settings"),
        "irc_direction": route_parts.get("irc_direction"),
        "modredundant": route_parts.get("modredundant"),
    }
    fields = set(GAUSSIAN_CRITICAL_REASON_FIELDS)
    fields.update(GAUSSIAN_FAMILY_REASON_FIELDS.get(family, set()))
    missing = []
    covered = []
    for field in sorted(fields):
        value = values.get(field)
        if value in (None, ""):
            continue
        reason = reasons.get(field)
        if not reason:
            missing.append(field)
            continue
        covered.append(
            {
                "name": field,
                "value": str(value),
                "reason": reason,
                "coverage_status": "covered",
            }
        )
    source_gate = gaussian_reason_source_gate(
        arguments.get("decision_refs"),
        arguments.get("manual_reproduction_contract"),
    )
    blockers = []
    if source_gate["status"] != "PASS":
        blockers.append("gaussian_parameter_reason_source_missing")
    if missing:
        blockers.append("gaussian_critical_parameter_reasons_missing")
    return {
        "schema_version": "chem_compute_gaussian_parameter_reason_coverage.v1",
        "engine": "gaussian",
        "task_family": family,
        "route_fields": route_parts,
        "covered_parameters": covered,
        "missing_parameters": missing,
        "decision_source_gate": source_gate,
        "gate_status": "PASS" if not blockers else "BLOCK",
        "blockers": blockers,
        "gaussian_normal_termination": None,
        "publication_ready": False,
        "can_promote_to_success": False,
    }


def render_handler(kind: str):
    def _handler(arguments: JsonDict) -> JsonDict:
        return toolkit.write_gaussian_input(kind, arguments)

    return _handler


def audit_handler(kind: str):
    def _handler(arguments: JsonDict) -> JsonDict:
        if kind == "route":
            return toolkit.audit_route(arguments)
        if kind == "charge_multiplicity":
            return toolkit.audit_charge_multiplicity(arguments)
        if kind == "modredundant":
            text = str(
                arguments.get("text")
                or arguments.get("modredundant")
                or (
                    Path(str(arguments["path"])).read_text(encoding="utf-8", errors="replace")
                    if arguments.get("path")
                    else ""
                )
            )
            findings = toolkit.audit_modredundant_scan_lines(text)
            return toolkit.boundary_payload(
                {
                    "warnings": [],
                    "blockers": ["modredundant_scan_initial_value_missing"] if findings else [],
                    "modredundant_findings": findings,
                    "audit_kind": kind,
                    "input_refs": [str(arguments["path"])] if arguments.get("path") else [],
                },
                status="ok" if not findings else "BLOCK",
                scientific_gate_status="not_evaluated",
                side_effect_level="P0_readonly",
            )
        payload = toolkit.audit_input_text(arguments)
        payload["audit_kind"] = kind
        if kind == "resource_policy":
            warnings = payload.setdefault("warnings", [])
            max_mem = arguments.get("max_memory_gb")
            max_nproc = arguments.get("max_nprocshared")
            text = str(arguments.get("text") or "")
            if (
                max_mem is not None
                and (match := re.search(r"%mem=(\d+)\s*gb", text, re.I))
                and int(match.group(1)) > float(max_mem)
            ):
                payload.setdefault("blockers", []).append("memory_exceeds_policy")
            if (
                max_nproc is not None
                and (match := re.search(r"%nprocshared=(\d+)", text, re.I))
                and int(match.group(1)) > int(max_nproc)
            ):
                payload.setdefault("blockers", []).append("nprocshared_exceeds_policy")
            if not warnings and not payload.get("blockers"):
                payload["status"] = "PASS"
        return payload

    return _handler


def parse_handler(kind: str):
    def _handler(arguments: JsonDict) -> JsonDict:
        args = dict(arguments)
        if kind != "generic" and "use_cclib" not in args:
            args["use_cclib"] = False
        if arguments.get("log_text") and not arguments.get("path"):
            parsed = toolkit.parse_gaussian_text(str(arguments["log_text"]))
            return toolkit.boundary_payload(
                {"kind": kind, "parsed": parsed},
                status="ok",
                gaussian_normal_termination=bool(parsed["normal_termination"]),
                scientific_gate_status="not_evaluated",
                side_effect_level="P0_readonly",
            )
        return toolkit.parse_gaussian_file(args, kind=kind)

    return _handler


def gate_handler(kind: str):
    def _handler(arguments: JsonDict) -> JsonDict:
        return toolkit.gate_gaussian_result(kind, arguments)

    return _handler


def gaussian_classify_error(arguments: JsonDict) -> JsonDict:
    text = str(arguments.get("log_text") or arguments.get("text") or "")
    if not text and arguments.get("path"):
        text = Path(str(arguments["path"])).resolve().read_text(encoding="utf-8", errors="replace")
    classified = toolkit.classify_error_text(text)
    return toolkit.boundary_payload(
        classified,
        status="ok",
        gaussian_normal_termination="normal termination of gaussian" in text.lower(),
        scientific_gate_status="not_evaluated",
        side_effect_level="P0_readonly",
    )
