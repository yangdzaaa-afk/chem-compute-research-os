"""Result parsing and independent scientific qualification adaptation."""
from __future__ import annotations

from canonical_parsing import parse_canonical_result
from chem_mcp_shared import JsonDict
from mcp_gaussian_parse import gaussian_parse_tool_selection as gaussian_parse_tool_selection
from mcp_lifecycle_values import (
    has_any_lifecycle_evidence,
    lifecycle_mcp_acceptance_gap,
    lifecycle_planned_response,
    lifecycle_qualification_missing_input_response,
    lifecycle_qualification_response,
    lifecycle_result_response,
    lifecycle_target_tool,
)
from mcp_operation_values import optional_string as optional_string
from mcp_project_context import normalize_engine_name as normalize_engine_name
from mcp_router_call import lifecycle_delegate_tool


def vasp_parse_tool_name(value: object) -> str:
    parser = str(value or "vasprun").strip().lower().replace("-", "_")
    mapping = {
        "vasprun": "vasp_parse_vasprun",
        "vasprun_xml": "vasp_parse_vasprun",
        "oszicar": "vasp_parse_oszicar",
        "outcar": "vasp_parse_outcar_summary",
        "outcar_summary": "vasp_parse_outcar_summary",
    }
    return mapping.get(parser, parser if parser.startswith("vasp_parse_") else "vasp_parse_vasprun")


def parser_backend_receipt(
    *, engine: str, tool: str, backend: str, backend_detail: str
) -> JsonDict:
    return {
        "engine": engine,
        "tool": tool,
        "backend": backend,
        "backend_detail": backend_detail,
        "parser_success_is_scientific_success": False,
        "normal_termination_is_scientific_success": False,
        "result_qualification_required": True,
        "publication_ready": False,
        "can_promote_to_success": False,
        "can_promote_to_claim_evidence": False,
    }


def lifecycle_parse_missing_input_response(
    *,
    engine: str,
    target_tool: JsonDict,
    receipt: JsonDict,
    missing_input_options: list[str],
) -> JsonDict:
    return lifecycle_planned_response(
        engine=engine,
        action="parse",
        target_tool=target_tool,
        status="BLOCK",
        extra={
            "blockers": ["parse_required_input_missing"],
            "missing_input_options": missing_input_options,
            "parser_backend_receipt": receipt,
            "parser_success_is_scientific_success": False,
            "gap": lifecycle_mcp_acceptance_gap(
                engine=engine,
                lifecycle_stage="parsed",
                missing_tool_or_gate="parse_input",
                required_behavior=(
                    "Parse only when the required output path or bounded inline text is "
                    "provided, and return a structured blocker instead of raising an "
                    "exception."
                ),
                candidate_test=("test_compute_router_lifecycle_facades_route_without_promotion"),
            ),
        },
    )


def chem_compute_real_run_parse(arguments: JsonDict) -> JsonDict:
    engine = normalize_engine_name(arguments.get("engine"))
    if arguments.get("parser") == "vasp_submission":
        from servers.vasp_submission_outputs import vasp_submission_outputs

        if engine != "vasp":
            return {"status": "BLOCK", "blockers": ["original_vasp_submission_required"]}
        allowed = {"engine", "parser", "submission_output", "execute", "dry_run"}
        if any(value is not None and key not in allowed for key, value in arguments.items()):
            return {
                "status": "BLOCK",
                "blockers": ["original_submission_identity_override_forbidden"],
            }
        payload = arguments.get("submission_output")
        if not isinstance(payload, dict) or payload.get("operation") != "parse":
            return {"status": "BLOCK", "blockers": ["original_submission_parse_request_required"]}
        return vasp_submission_outputs(
            {
                **payload,
                "execute": arguments.get("execute") is True,
                "dry_run": arguments.get("dry_run") is True or payload.get("dry_run") is True,
            }
        )
    if arguments.get("parser") == "canonical":
        return parse_canonical_result(
            engine=engine,
            payload=arguments.get("canonical_input"),
            execute=arguments.get("execute", True),
        )
    if engine == "gaussian":
        server = "gaussian"
        tool, backend, backend_detail = gaussian_parse_tool_selection(arguments.get("parser"))
        if not tool or not backend or not backend_detail:
            parser_name = str(arguments.get("parser") or "").strip() or "default"
            return lifecycle_planned_response(
                engine=engine,
                action="parse",
                target_tool={},
                status="BLOCK",
                extra={
                    "blockers": ["unsupported_gaussian_parser"],
                    "requested_parser": parser_name,
                    "supported_gaussian_parsers": [
                        "text_summary",
                        "log_summary",
                        "cclib_fchk",
                    ],
                    "gap": lifecycle_mcp_acceptance_gap(
                        engine=engine,
                        lifecycle_stage="parsed",
                        missing_tool_or_gate=f"gaussian_parser:{parser_name}",
                        required_behavior=(
                            "Route Gaussian parsing through a registered parser backend and "
                            "return a parser receipt that keeps parser success separate from "
                            "scientific qualification."
                        ),
                        candidate_test=(
                            "test_gaussian_real_run_parse_blocks_unknown_parser_backend"
                        ),
                    ),
                },
            )
        target_args = {
            key: arguments[key]
            for key in ["path", "log_text", "max_bytes", "python", "timeout_seconds"]
            if key in arguments and arguments[key] is not None
        }
        if backend == "cclib":
            target_args["use_cclib"] = True
    elif engine == "vasp":
        server = "vasp"
        tool = vasp_parse_tool_name(arguments.get("parser"))
        backend = tool.removeprefix("vasp_parse_")
        backend_detail = "VASP parser"
        target_args = {
            key: arguments[key]
            for key in ["path", "max_bytes"]
            if key in arguments and arguments[key] is not None
        }
    else:
        return lifecycle_planned_response(
            engine=engine,
            action="parse",
            target_tool={},
            status="BLOCK",
            extra={"blockers": ["unsupported_engine"], "supported_engines": ["vasp", "gaussian"]},
        )
    target_tool = lifecycle_target_tool(server, tool, target_args)
    receipt = parser_backend_receipt(
        engine=engine,
        tool=tool,
        backend=backend,
        backend_detail=backend_detail,
    )
    if engine == "gaussian":
        input_options = ["path"] if backend == "cclib" else ["path", "log_text"]
        if not any(optional_string(target_args.get(key)) for key in input_options):
            return lifecycle_parse_missing_input_response(
                engine=engine,
                target_tool=target_tool,
                receipt=receipt,
                missing_input_options=input_options,
            )
    elif not optional_string(target_args.get("path")):
        return lifecycle_parse_missing_input_response(
            engine=engine,
            target_tool=target_tool,
            receipt=receipt,
            missing_input_options=["path"],
        )
    if arguments.get("execute") is False:
        return lifecycle_planned_response(
            engine=engine,
            action="parse",
            target_tool=target_tool,
            extra={"parser_backend_receipt": receipt},
        )
    delegated = lifecycle_delegate_tool(server=server, tool=tool, arguments=target_args)
    return lifecycle_result_response(
        engine=engine,
        action="parse",
        target_tool=target_tool,
        delegated=delegated,
        extra={"parser_backend_receipt": receipt},
    )


def gaussian_gate_tool_for_family(task_family: str) -> str:
    family = task_family.strip().lower().replace("-", "_")
    mapping = {
        "sp": "gaussian_gate_single_point",
        "single_point": "gaussian_gate_single_point",
        "opt": "gaussian_gate_minimum",
        "freq": "gaussian_gate_thermochemistry",
        "opt_freq": "gaussian_gate_thermochemistry",
        "ts": "gaussian_gate_transition_state",
        "transition_state": "gaussian_gate_transition_state",
        "irc": "gaussian_gate_irc",
        "scan": "gaussian_gate_scan",
        "td": "gaussian_gate_tddft",
        "tddft": "gaussian_gate_tddft",
        "nmr": "gaussian_gate_nmr",
        "oniom": "gaussian_gate_oniom",
        "counterpoise": "gaussian_gate_counterpoise",
    }
    return mapping.get(family, "gaussian_gate_single_point")


def chem_compute_real_run_qualify(arguments: JsonDict) -> JsonDict:
    engine = normalize_engine_name(arguments.get("engine"))
    if arguments.get("parser") == "canonical":
        return parse_canonical_result(
            engine=engine,
            payload=arguments.get("canonical_input"),
            action="qualification",
            execute=arguments.get("execute", True),
        )
    task_family = optional_string(arguments.get("task_family")) or "static"
    gate_args = dict(arguments.get("gate_arguments") or {})
    if engine == "vasp":
        server = "vasp"
        tool = optional_string(arguments.get("gate_tool")) or "vasp_acceptance_by_family"
        target_args = {
            "workdir": arguments.get("workdir"),
            "task_family": task_family,
            **gate_args,
        }
    elif engine == "gaussian":
        server = "gaussian"
        tool = optional_string(arguments.get("gate_tool")) or gaussian_gate_tool_for_family(
            task_family
        )
        target_args = gate_args
    else:
        return lifecycle_planned_response(
            engine=engine,
            action="qualify",
            target_tool={},
            status="BLOCK",
            extra={"blockers": ["unsupported_engine"], "supported_engines": ["vasp", "gaussian"]},
        )
    target_tool = lifecycle_target_tool(server, tool, target_args)
    if arguments.get("execute") is False:
        return lifecycle_planned_response(
            engine=engine,
            action="qualify",
            target_tool=target_tool,
            extra={"claim_release_performed": False},
        )
    evidence_keys = [
        "path",
        "log_text",
        "parsed_result_ref",
        "collected_manifest_ref",
        "parser_backend_receipt",
        "parser_receipt",
        "result_manifest_ref",
    ]
    if engine == "vasp":
        has_evidence = bool(
            optional_string(arguments.get("workdir"))
        ) or has_any_lifecycle_evidence(arguments, gate_args, evidence_keys)
        missing_options = [
            "workdir",
            "parsed_result_ref",
            "collected_manifest_ref",
            "gate_arguments",
        ]
    else:
        has_evidence = bool(gate_args) or has_any_lifecycle_evidence(
            arguments, gate_args, evidence_keys
        )
        missing_options = [
            "path",
            "log_text",
            "parsed_result_ref",
            "collected_manifest_ref",
            "gate_arguments",
        ]
    if not has_evidence:
        return lifecycle_qualification_missing_input_response(
            engine=engine,
            target_tool=target_tool,
            missing_input_options=missing_options,
        )
    delegated = lifecycle_delegate_tool(server=server, tool=tool, arguments=target_args)
    return lifecycle_qualification_response(
        engine=engine,
        target_tool=target_tool,
        delegated=delegated,
        extra={"claim_release_performed": False},
    )
