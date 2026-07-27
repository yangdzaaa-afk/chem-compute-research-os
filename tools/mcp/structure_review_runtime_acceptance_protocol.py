from __future__ import annotations

import base64
import json
import os
import tempfile
from collections.abc import Mapping
from datetime import timedelta
from hashlib import sha256
from pathlib import Path
from typing import IO, Protocol

import anyio
from mcp.client.stdio import stdio_client

from mcp import ClientSession, StdioServerParameters

INSTALLED_MCP_TOOL_TIMEOUT = timedelta(seconds=300)
INSTALLED_MCP_SESSION_TIMEOUT = 360


class StructureReviewDeploymentError(RuntimeError):
    pass


class InstalledMcpAcceptancePlan(Protocol):
    task_id: str
    acceptance_scenario: str
    installation_root: Path
    acceptance_project_root: Path
    main_python_executable: Path
    package_names: tuple[str, ...]


def _installed_pythonpath(plan: InstalledMcpAcceptancePlan) -> str:
    roots = [
        plan.installation_root / "packages" / package_name / "src"
        for package_name in plan.package_names
    ]
    return os.pathsep.join(str(path) for path in (*roots, plan.installation_root))


def _run_installed_mcp_prepare_acceptance(
    plan: InstalledMcpAcceptancePlan,
    _materialized: object,
) -> dict[str, object]:
    if plan.acceptance_scenario == "ordered_neb_qualification":
        return anyio.run(_run_installed_neb_project_acceptance_session, plan)
    input_root = plan.acceptance_project_root / "tasks" / "installed-mcp-acceptance"
    input_root.mkdir(parents=True, exist_ok=False)
    poscar = input_root / "POSCAR"
    with poscar.open("xb") as stream:
        stream.write(b"Si\n1.0\n5 0 0\n0 5 0\n0 0 5\nSi\n1\nDirect\n0 0 0\n")
    request_id = f"{plan.task_id.lower()}-installed-prepare-smoke"
    return anyio.run(_run_installed_mcp_acceptance_session, plan, poscar, request_id)


def _installed_mcp_server_parameters(
    plan: InstalledMcpAcceptancePlan,
) -> StdioServerParameters:
    return StdioServerParameters(
        command=str(plan.main_python_executable),
        args=[
            str(plan.installation_root / "tools" / "mcp" / "chem_mcp_server.py"),
            "--server",
            "compute",
        ],
        env={
            "CHEM_COMPUTE_INSTALL_ROOT": str(plan.installation_root),
            "OPENBLAS_NUM_THREADS": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONPATH": _installed_pythonpath(plan),
        },
        cwd=plan.installation_root,
    )


def _installed_mcp_stderr_capture() -> IO[str]:
    return tempfile.TemporaryFile(mode="w+", encoding="utf-8")


async def _run_installed_mcp_acceptance_session(
    plan: InstalledMcpAcceptancePlan,
    poscar: Path,
    request_id: str,
) -> dict[str, object]:
    stage = "transport_open"
    with _installed_mcp_stderr_capture() as stderr:
        try:
            with anyio.fail_after(INSTALLED_MCP_SESSION_TIMEOUT):
                async with stdio_client(
                    _installed_mcp_server_parameters(plan), errlog=stderr
                ) as streams:
                    async with ClientSession(
                        *streams,
                        read_timeout_seconds=INSTALLED_MCP_TOOL_TIMEOUT,
                    ) as session:
                        stage = "session_initialize"
                        await session.initialize()
                        stage = "prepare_call"
                        prepare_result = await session.call_tool(
                            "chem_compute_call_tool",
                            {
                                "server": "structure",
                                "tool": "structure_review_prepare_vasp",
                                "arguments": {
                                    "request_id": request_id,
                                    "invocation_kind": "manual",
                                    "project_root": str(plan.acceptance_project_root),
                                    "review_subject_locator": str(poscar),
                                    "raw_source_locators": [str(poscar)],
                                },
                            },
                            read_timeout_seconds=INSTALLED_MCP_TOOL_TIMEOUT,
                        )
                        stage = "prepare_decode"
                        prepare_response = {
                            "result": prepare_result.model_dump(
                                mode="json", by_alias=True, exclude_none=True
                            )
                        }
                        stage = "prepare_validate"
                        prepare_acceptance = _validate_installed_mcp_prepare_response(
                            prepare_response
                        )
                        stage = "finalize_call"
                        finalize_result = await session.call_tool(
                            "chem_compute_call_tool",
                            {
                                "server": "structure",
                                "tool": "structure_review_finalize_vasp",
                                "arguments": {
                                    "project_root": str(plan.acceptance_project_root),
                                    "preparation_ref": prepare_acceptance["preparation_ref"],
                                    "reviewer_outputs": [
                                        {
                                            "reviewer_role": role,
                                            "outcome": "block",
                                            "findings": [],
                                            "limitations": [
                                                "installed transport acceptance only; no visual or scientific pass decision"
                                            ],
                                        }
                                        for role in (
                                            "visual_geometry_reviewer",
                                            "vasp_task_family_reviewer",
                                            "adversarial_consistency_reviewer",
                                        )
                                    ],
                                },
                            },
                            read_timeout_seconds=INSTALLED_MCP_TOOL_TIMEOUT,
                        )
                        stage = "finalize_decode"
                        finalize_response = {
                            "result": finalize_result.model_dump(
                                mode="json", by_alias=True, exclude_none=True
                            )
                        }
                        stage = "finalize_validate"
                        finalize_acceptance = _validate_installed_mcp_finalize_response(
                            finalize_response
                        )
        except StructureReviewDeploymentError:
            raise
        except Exception as exc:
            stderr.flush()
            stderr.seek(0)
            raise _installed_mcp_failure(
                stage=stage,
                exc=exc,
                stderr_text=stderr.read(),
            ) from exc
    return {
        "status": "pass",
        "request_id": request_id,
        "fresh_process_started": True,
        "prepare": prepare_acceptance,
        "finalize": finalize_acceptance,
        "acceptance_review_is_scientific_decision": False,
    }


async def _run_installed_neb_project_acceptance_session(
    plan: InstalledMcpAcceptancePlan,
) -> dict[str, object]:
    stage = "transport_open"
    task_ref = {
        "ref_id": f"{plan.task_id.lower()}-installed-automatic-lifecycle",
        "ref_type": "calculation_task",
    }
    arguments = {
        "project_root": str(plan.acceptance_project_root),
        "task_ref": task_ref,
    }
    with _installed_mcp_stderr_capture() as stderr:
        try:
            with anyio.fail_after(INSTALLED_MCP_SESSION_TIMEOUT):
                async with stdio_client(
                    _installed_mcp_server_parameters(plan), errlog=stderr
                ) as streams:
                    async with ClientSession(
                        *streams,
                        read_timeout_seconds=INSTALLED_MCP_TOOL_TIMEOUT,
                    ) as session:
                        stage = "session_initialize"
                        await session.initialize()
                        stage = "discovery_call"
                        discovery_result = await session.call_tool(
                            "chem_compute_list_tools",
                            {"server": "vasp"},
                            read_timeout_seconds=INSTALLED_MCP_TOOL_TIMEOUT,
                        )
                        discovery = _validate_installed_neb_project_discovery_response(
                            {
                                "result": discovery_result.model_dump(
                                    mode="json", by_alias=True, exclude_none=True
                                )
                            }
                        )
                        stage = "candidate_call"
                        candidate_result = await session.call_tool(
                            "chem_compute_call_tool",
                            {
                                "server": "vasp",
                                "tool": "vasp_neb_qualify_project",
                                "arguments": arguments,
                            },
                            read_timeout_seconds=INSTALLED_MCP_TOOL_TIMEOUT,
                        )
                        candidate = _validate_installed_neb_project_qualification_response(
                            {
                                "result": candidate_result.model_dump(
                                    mode="json", by_alias=True, exclude_none=True
                                )
                            },
                            expect_blocked=False,
                        )
                        stage = "drift_materialization"
                        drift_path = (
                            plan.acceptance_project_root
                            / "tasks"
                            / "installed-automatic-lifecycle"
                            / "01"
                            / "OSZICAR"
                        )
                        original = drift_path.read_bytes()
                        if not original:
                            raise StructureReviewDeploymentError(
                                "installed NEB drift target is empty"
                            )
                        drifted = original[:-1] + bytes([original[-1] ^ 1])
                        drift_path.write_bytes(drifted)
                        if drift_path.stat().st_size != len(original):
                            raise StructureReviewDeploymentError(
                                "installed NEB drift changed file size"
                            )
                        stage = "drift_call"
                        drift_result = await session.call_tool(
                            "chem_compute_call_tool",
                            {
                                "server": "vasp",
                                "tool": "vasp_neb_qualify_project",
                                "arguments": arguments,
                            },
                            read_timeout_seconds=INSTALLED_MCP_TOOL_TIMEOUT,
                        )
                        drift = _validate_installed_neb_project_qualification_response(
                            {
                                "result": drift_result.model_dump(
                                    mode="json", by_alias=True, exclude_none=True
                                )
                            },
                            expect_blocked=True,
                        )
        except StructureReviewDeploymentError:
            raise
        except Exception as exc:
            stderr.flush()
            stderr.seek(0)
            raise _installed_mcp_failure(
                stage=stage,
                exc=exc,
                stderr_text=stderr.read(),
            ) from exc
    return {
        "status": "pass",
        "fresh_process_started": True,
        "task_ref": task_ref,
        "discovery": discovery,
        "candidate": candidate,
        "drift": drift,
        "drift_relative_path": "tasks/installed-automatic-lifecycle/01/OSZICAR",
        "drift_before_sha256": sha256(original).hexdigest(),
        "drift_after_sha256": sha256(drifted).hexdigest(),
        "drift_size_unchanged": len(original) == len(drifted),
        "acceptance_review_is_scientific_decision": False,
    }


def _installed_mcp_failure(
    *,
    stage: str,
    exc: Exception,
    stderr_text: str,
) -> StructureReviewDeploymentError:
    exception_fingerprint = (f"{type(exc).__module__}.{type(exc).__qualname__}:{exc}").encode(
        "utf-8", errors="replace"
    )
    detail = _nested_deployment_error_detail(exc)
    detail_field = f" detail={detail}" if detail is not None else ""
    return StructureReviewDeploymentError(
        "installed MCP SDK acceptance failed: "
        f"stage={stage} "
        f"exception_type={type(exc).__name__} "
        f"exception_sha256={sha256(exception_fingerprint).hexdigest()} "
        f"stderr_sha256={sha256(stderr_text.encode('utf-8')).hexdigest()}"
        f"{detail_field}"
    )


def _nested_deployment_error_detail(exc: BaseException) -> str | None:
    if isinstance(exc, StructureReviewDeploymentError):
        return str(exc)
    if not isinstance(exc, BaseExceptionGroup):
        return None
    details = tuple(
        detail
        for nested in exc.exceptions
        if (detail := _nested_deployment_error_detail(nested)) is not None
    )
    if not details:
        return None
    return ";".join(dict.fromkeys(details))


def _validate_installed_mcp_prepare_response(
    response: Mapping[str, object],
) -> dict[str, object]:
    router_payload, domain_result, content = _installed_mcp_domain_result(
        response,
        operation="prepare",
    )
    if domain_result.get("status") != "prepared_for_codex_review":
        raise StructureReviewDeploymentError("installed MCP prepare result status mismatch")
    preparation_ref = domain_result.get("preparation_ref")
    if not isinstance(preparation_ref, dict) or preparation_ref.get("ref_type") != (
        "vasp_structure_review_preparation"
    ):
        raise StructureReviewDeploymentError("installed MCP preparation ref is invalid")
    reviewer_prompts = domain_result.get("reviewer_prompts")
    if not isinstance(reviewer_prompts, list):
        raise StructureReviewDeploymentError("installed MCP reviewer prompts are invalid")
    reviewer_roles = [
        item.get("reviewer_role") for item in reviewer_prompts if isinstance(item, dict)
    ]
    expected_roles = [
        "visual_geometry_reviewer",
        "vasp_task_family_reviewer",
        "adversarial_consistency_reviewer",
    ]
    if reviewer_roles != expected_roles:
        raise StructureReviewDeploymentError("installed MCP reviewer roster mismatch")
    if not isinstance(domain_result.get("output_schema"), dict):
        raise StructureReviewDeploymentError("installed MCP output schema is missing")
    image_rows = domain_result.get("images")
    if not isinstance(image_rows, list) or not image_rows:
        raise StructureReviewDeploymentError("installed MCP image bindings are missing")
    expected_bindings: dict[tuple[str, str], Mapping[str, object]] = {}
    for row in image_rows:
        if not isinstance(row, dict):
            raise StructureReviewDeploymentError("installed MCP image binding is invalid")
        backend_id = row.get("backend_id")
        view_id = row.get("view_id")
        if not isinstance(backend_id, str) or not isinstance(view_id, str):
            raise StructureReviewDeploymentError("installed MCP image binding is incomplete")
        key = (backend_id, view_id)
        if key in expected_bindings:
            raise StructureReviewDeploymentError("installed MCP image binding is duplicated")
        expected_bindings[key] = row
    required_bindings = {
        (backend_id, view_id)
        for backend_id in ("ovito-tachyon", "ase-pyvista-vtk")
        for view_id in ("TOP", "SIDE-U", "SIDE-V", "OBLIQUE")
    }
    if set(expected_bindings) != required_bindings:
        raise StructureReviewDeploymentError("installed MCP image binding roster mismatch")

    image_content = [item for item in content[1:] if item.get("type") == "image"]
    if len(image_content) != len(expected_bindings):
        raise StructureReviewDeploymentError("installed MCP image content count mismatch")
    observed_bindings: set[tuple[str, str]] = set()
    image_sha256s: list[str] = []
    for item in image_content:
        metadata = item.get("_meta")
        if not isinstance(metadata, dict):
            raise StructureReviewDeploymentError("installed MCP image metadata is missing")
        key = (metadata.get("backend_id"), metadata.get("view_id"))
        if not all(isinstance(value, str) for value in key) or key not in expected_bindings:
            raise StructureReviewDeploymentError("installed MCP image metadata is unbound")
        if key in observed_bindings:
            raise StructureReviewDeploymentError("installed MCP image content is duplicated")
        data = item.get("data")
        if item.get("mimeType") != "image/png" or not isinstance(data, str):
            raise StructureReviewDeploymentError("installed MCP image content type is invalid")
        try:
            pixels = base64.b64decode(data, validate=True)
        except (ValueError, TypeError) as exc:
            raise StructureReviewDeploymentError(
                "installed MCP image content is not valid base64"
            ) from exc
        if not pixels.startswith(b"\x89PNG\r\n\x1a\n"):
            raise StructureReviewDeploymentError("installed MCP image is not a PNG")
        digest = sha256(pixels).hexdigest()
        expected = expected_bindings[key]
        if digest != expected.get("artifact_sha256") or metadata != expected:
            raise StructureReviewDeploymentError("installed MCP image evidence mismatch")
        observed_bindings.add(key)
        image_sha256s.append(digest)
    if "__mcp_content__" in json.dumps(router_payload, sort_keys=True):
        raise StructureReviewDeploymentError(
            "installed MCP image pixels leaked into structured content"
        )
    return {
        "status": "pass",
        "router_call_status": router_payload.get("call_status"),
        "router_result_status": router_payload.get("result_status"),
        "preparation_ref": preparation_ref,
        "review_packet_sha256": domain_result.get("review_packet_sha256"),
        "reviewer_roles": reviewer_roles,
        "image_count": len(image_content),
        "image_sha256s": sorted(image_sha256s),
        "pixels_outside_structured_content": True,
    }


def _validate_installed_mcp_finalize_response(
    response: Mapping[str, object],
) -> dict[str, object]:
    _router_payload, domain_result, _content = _installed_mcp_domain_result(
        response,
        operation="finalize",
        allow_blockers=True,
    )
    if domain_result.get("status") != "ok" or domain_result.get("outcome") != "fail":
        raise StructureReviewDeploymentError(
            "installed MCP block reviews must reduce to a non-authorizing fail receipt"
        )
    receipt_ref = domain_result.get("review_receipt_ref")
    if not isinstance(receipt_ref, dict) or receipt_ref.get("ref_type") != (
        "structure_review_receipt"
    ):
        raise StructureReviewDeploymentError("installed MCP final receipt ref is invalid")
    boundary_fields = (
        "execution_authorized",
        "materialization_permitted",
        "runner_dispatch_permitted",
        "scientific_success",
        "claim_release_performed",
        "capability_promotion_performed",
    )
    if any(domain_result.get(field) is not False for field in boundary_fields):
        raise StructureReviewDeploymentError(
            "installed MCP acceptance crossed a prohibited authority boundary"
        )
    return {
        "status": "pass",
        "outcome": "fail",
        "review_receipt_ref": receipt_ref,
        "execution_authorized": False,
        "scientific_success": False,
        "capability_promotion_performed": False,
    }


def _validate_installed_neb_project_discovery_response(
    response: Mapping[str, object],
) -> dict[str, object]:
    discovery_payload, _content = _installed_mcp_payload(
        response,
        operation="NEB project discovery",
    )
    tools = discovery_payload.get("tools")
    if discovery_payload.get("status") != "ok" or not isinstance(tools, list):
        raise StructureReviewDeploymentError("installed NEB project discovery failed")
    tool = next(
        (
            row
            for row in tools
            if isinstance(row, dict) and row.get("name") == "vasp_neb_qualify_project"
        ),
        None,
    )
    if tool is None:
        raise StructureReviewDeploymentError("installed NEB project tool is missing")
    schema = tool.get("inputSchema")
    if not isinstance(schema, dict) or schema.get("required") != [
        "project_root",
        "task_ref",
    ]:
        raise StructureReviewDeploymentError("installed NEB project tool schema mismatch")
    return {
        "status": "pass",
        "router_status": discovery_payload.get("status"),
        "server": discovery_payload.get("server"),
        "tool_count": discovery_payload.get("tool_count"),
        "tool": "vasp_neb_qualify_project",
        "required_arguments": schema.get("required"),
    }


def _validate_installed_neb_project_qualification_response(
    response: Mapping[str, object],
    *,
    expect_blocked: bool,
) -> dict[str, object]:
    router_payload, domain_result, _content = _installed_mcp_domain_result(
        response,
        operation="NEB project qualification",
        allow_blockers=expect_blocked,
    )
    expected_status = "blocked" if expect_blocked else "internal_review_candidate"
    expected_router_status = "blocked" if expect_blocked else "ok"
    if (
        router_payload.get("status") != expected_router_status
        or router_payload.get("result_status") != expected_router_status
        or domain_result.get("status") != expected_status
    ):
        raise StructureReviewDeploymentError("installed NEB project qualification status mismatch")
    boundary_fields = (
        "scientific_success",
        "claim_release_performed",
        "capability_promotion_performed",
    )
    if any(domain_result.get(field) is not False for field in boundary_fields):
        raise StructureReviewDeploymentError(
            "installed NEB project qualification crossed an authority boundary"
        )
    blockers = domain_result.get("blockers")
    if expect_blocked:
        if not isinstance(blockers, list) or "neb_file_hash_mismatch" not in blockers:
            raise StructureReviewDeploymentError("installed NEB project drift blocker is missing")
        if domain_result.get("full_artifact_readback_verified") is not False:
            raise StructureReviewDeploymentError(
                "installed blocked NEB project reported artifact readback"
            )
    else:
        qualification = domain_result.get("qualification")
        if (
            blockers not in ([], ())
            or domain_result.get("full_artifact_readback_verified") is not True
            or not isinstance(qualification, dict)
            or qualification.get("qualification_ceiling") != "internal_review_candidate"
            or qualification.get("scientific_success") is not False
        ):
            raise StructureReviewDeploymentError(
                "installed NEB project candidate evidence mismatch"
            )
    return {
        "status": "pass",
        "router_status": router_payload.get("status"),
        "qualification_status": expected_status,
        "blockers": blockers,
        "full_artifact_readback_verified": domain_result.get("full_artifact_readback_verified"),
        "scientific_success": False,
        "claim_release_performed": False,
        "capability_promotion_performed": False,
    }


def _installed_mcp_payload(
    response: Mapping[str, object],
    *,
    operation: str,
) -> tuple[dict[str, object], list[dict[str, object]]]:
    if "error" in response:
        raise StructureReviewDeploymentError(f"installed MCP {operation} returned a protocol error")
    result = response.get("result")
    if not isinstance(result, dict) or result.get("isError") is not False:
        raise StructureReviewDeploymentError(f"installed MCP {operation} result is invalid")
    raw_content = result.get("content")
    if not isinstance(raw_content, list) or not raw_content:
        raise StructureReviewDeploymentError(f"installed MCP {operation} content is missing")
    content = [item for item in raw_content if isinstance(item, dict)]
    if len(content) != len(raw_content) or content[0].get("type") != "text":
        raise StructureReviewDeploymentError(f"installed MCP {operation} content is invalid")
    summary = content[0].get("text")
    if not isinstance(summary, str):
        raise StructureReviewDeploymentError(f"installed MCP {operation} summary is invalid")
    try:
        router_payload = json.loads(summary)
    except json.JSONDecodeError as exc:
        raise StructureReviewDeploymentError(
            f"installed MCP {operation} summary is invalid JSON"
        ) from exc
    if not isinstance(router_payload, dict) or result.get("structuredContent") != router_payload:
        raise StructureReviewDeploymentError(
            f"installed MCP {operation} structured content mismatch"
        )
    return router_payload, content


def _installed_mcp_domain_result(
    response: Mapping[str, object],
    *,
    operation: str,
    allow_blockers: bool = False,
) -> tuple[dict[str, object], dict[str, object], list[dict[str, object]]]:
    router_payload, content = _installed_mcp_payload(response, operation=operation)
    domain_result = router_payload.get("result")
    if not isinstance(domain_result, dict):
        raise StructureReviewDeploymentError(f"installed MCP {operation} domain result is missing")
    blockers = domain_result.get("blockers")
    if not allow_blockers and isinstance(blockers, list) and blockers:
        raise StructureReviewDeploymentError(f"installed MCP {operation} blocked: {blockers}")
    return router_payload, domain_result, content


__all__ = [
    "INSTALLED_MCP_SESSION_TIMEOUT",
    "INSTALLED_MCP_TOOL_TIMEOUT",
    "StructureReviewDeploymentError",
    "_installed_mcp_failure",
    "_installed_mcp_server_parameters",
    "_installed_mcp_stderr_capture",
    "_installed_pythonpath",
    "_run_installed_mcp_prepare_acceptance",
    "_validate_installed_mcp_finalize_response",
    "_validate_installed_mcp_prepare_response",
    "_validate_installed_neb_project_discovery_response",
    "_validate_installed_neb_project_qualification_response",
]
