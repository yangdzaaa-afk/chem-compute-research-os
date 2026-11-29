"""Invoke existing Gaussian log parsers and project measured results without changing scientific qualification."""
from __future__ import annotations

from pathlib import Path

from chem_mcp_shared import JsonDict
from mcp_operation_values import optional_string as optional_string
from mcp_project_context import (
    _project_facade_delegated_blocked as _project_facade_delegated_blocked,
)
from mcp_project_context import _project_facade_result_payload as _project_facade_result_payload


def _project_facade_gaussian_parse_snapshot(path: Path, *, parser_tool: str, max_bytes: object=None, collection: JsonDict | None=None, delegate) -> JsonDict:
    from output_identity import verified_output_snapshot

    try:
        with verified_output_snapshot([path], collection=collection) as snapshot:
            delegated = delegate(
                server="gaussian",
                tool=parser_tool,
                arguments={
                    "path": str(snapshot.directory / path.name),
                    "use_cclib": True,
                    **({"max_bytes": max_bytes} if max_bytes is not None else {}),
                },
            )
        if not _project_facade_delegated_blocked(delegated):
            parsed = _project_facade_result_payload(delegated).get("parsed", {})
            cclib = parsed.get("cclib", {}) if isinstance(parsed, dict) else {}
            geometry_xyz = cclib.get("geometry_xyz") if isinstance(cclib, dict) else None
            delegated["output_binding"] = {
                "output_identity": snapshot.identity,
                "output_origin": snapshot.origin,
                "parser_contract": "chem.compute.gaussian.text-summary.v3",
                "parser_parameters": {"max_bytes": max_bytes},
                "structure_preview_unavailable": not bool(geometry_xyz),
                "visualization_structures": [
                    {
                        "role": "observed",
                        "format": "xyz",
                        "source_name": path.name,
                        "data": geometry_xyz,
                    }
                ]
                if geometry_xyz
                else [],
            }
        return delegated
    except (ValueError, OSError) as exc:
        code = (
            str(exc)
            if isinstance(exc, ValueError) and str(exc).startswith("output_")
            else "output_snapshot_failed"
        )
        return {
            "status": "blocked",
            "blockers": [code],
            "result": {"status": "blocked", "blockers": [code]},
        }


def _project_facade_gaussian_analysis_result(
    delegated: JsonDict,
    *,
    parser_backend: str,
) -> tuple[JsonDict, list[str]]:
    result = _project_facade_result_payload(delegated)
    parsed = result.get("parsed") if isinstance(result.get("parsed"), dict) else {}
    warnings: list[str] = []
    if not parsed:
        warnings.append("gaussian_parser_warning")
    if not parsed.get("normal_termination"):
        warnings.append("gaussian_normal_termination_missing")
    if parsed.get("error_termination"):
        warnings.append("gaussian_error_termination")
    failure_class = optional_string(parsed.get("failure_class"))
    if failure_class and failure_class != "none":
        warnings.append("gaussian_failure_marker")
    if int(parsed.get("imaginary_frequency_count") or 0) > 0:
        warnings.append("imaginary_frequencies")
    thermochemistry = parsed.get("thermochemistry")
    if parsed.get("thermochemistry_requested"):
        thermal_count = (
            sum(value is not None for value in thermochemistry.values())
            if isinstance(thermochemistry, dict)
            else 0
        )
        if thermal_count == 0:
            warnings.append("gaussian_thermochemistry_unavailable")
        elif thermal_count < 8:
            warnings.append("gaussian_thermochemistry_incomplete")
    route_metadata = parsed.get("route_metadata")
    if not isinstance(route_metadata, dict) or not optional_string(
        route_metadata.get("route_line")
    ):
        warnings.append("gaussian_route_metadata_missing")
    observations: list[str] = []
    if parsed.get("normal_termination"):
        observations.append("gaussian_normal_termination_observed")
    if parsed.get("last_scf_energy_hartree") is not None:
        observations.append("gaussian_scf_energy_observed")
    if parsed.get("frequencies_cm1"):
        observations.append(f"gaussian_frequency_count:{len(parsed['frequencies_cm1'])}")
    if isinstance(thermochemistry, dict) and any(
        value is not None for value in thermochemistry.values()
    ):
        observations.append("gaussian_thermochemistry_fields_observed")
    analysis_result = {
        **parsed,
        "parser_backend": parser_backend,
        "parser_status": str(result.get("status") or delegated.get("result_status") or "unknown"),
        "observations": observations,
        "scientific_warnings": sorted(set(warnings)),
    }
    return analysis_result, sorted(set(warnings))


def _project_facade_gaussian_analysis_feedback(
    analysis_result: JsonDict,
    *,
    scientific_warnings: list[str],
) -> JsonDict:
    normal = bool(analysis_result.get("normal_termination"))
    return {
        "status": "observed" if normal and not scientific_warnings else "review",
        "observations": list(analysis_result.get("observations") or []),
        "possible_explanation": (
            "Gaussian 日志显示了可解析的能量/频率或热化学观察; 这些观察仍取决于方法、参考态和收敛条件。"
            if normal
            else "Gaussian 日志未形成完整的正常终止证据, 当前只能作为不完整或失败运行的线索。"
        ),
        "experiment_correspondence": "可与实验能量、频率、热化学趋势或反应现象进行条件化对照。",
        "uncertainty": sorted(
            set(
                [
                    *scientific_warnings,
                    "method_basis_and_reference_state_not_independently_reviewed",
                    "parser_success_and_normal_termination_are_not_scientific_qualification",
                ]
            )
        ),
        "next_steps": [
            "核对方法、基组、荷电/自旋和 route",
            "检查 SCF/优化/频率收敛以及虚频是否符合任务目的",
            "需要文章或正式证据时再进入热化学参考态和结果资格流程",
        ],
        "parser_success_is_scientific_success": False,
        "normal_termination_is_scientific_success": False,
        "can_promote_to_success": False,
        "publication_ready": False,
    }


def gaussian_parse_tool_selection(value: object) -> tuple[str | None, str | None, str | None]:
    parser = str(value or "text_summary").strip().lower().replace("-", "_")
    mapping = {
        "summary": ("gaussian_parse_log_summary", "text_summary", "text log summary"),
        "text": ("gaussian_parse_log_summary", "text_summary", "text log summary"),
        "text_summary": ("gaussian_parse_log_summary", "text_summary", "text log summary"),
        "log": ("gaussian_parse_log_summary", "text_summary", "text log summary"),
        "log_summary": ("gaussian_parse_log_summary", "text_summary", "text log summary"),
        "gaussian_parse_log_summary": (
            "gaussian_parse_log_summary",
            "text_summary",
            "text log summary",
        ),
        "cclib": ("gaussian_parse_fchk_with_cclib", "cclib", "cclib fchk parser"),
        "fchk": ("gaussian_parse_fchk_with_cclib", "cclib", "cclib fchk parser"),
        "cclib_fchk": ("gaussian_parse_fchk_with_cclib", "cclib", "cclib fchk parser"),
        "fchk_cclib": ("gaussian_parse_fchk_with_cclib", "cclib", "cclib fchk parser"),
        "gaussian_parse_fchk_with_cclib": (
            "gaussian_parse_fchk_with_cclib",
            "cclib",
            "cclib fchk parser",
        ),
    }
    return mapping.get(parser, (None, None, None))
