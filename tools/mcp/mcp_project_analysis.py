"""Project analysis selection and verified MD result handoff; host owns task recording."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    configured_execution_mode,
    normalize_execution_mode,
)
from chem_compute_md.msd_profile import GromacsMsdParameters
from chem_mcp_shared import JsonDict
from mcp_gaussian_analysis import _project_facade_gaussian_analyze
from mcp_md_collection import _project_facade_collect_gromacs_artifacts
from mcp_operation_values import optional_string as optional_string
from mcp_profiles import PROJECT_FACADE_CONTRACT_VERSION as PROJECT_FACADE_CONTRACT_VERSION
from mcp_project_context import (
    _project_facade_compose_arguments as _project_facade_compose_arguments,
)
from mcp_project_context import _project_facade_project_and_task as _project_facade_project_and_task
from mcp_project_context import _project_facade_projection as _project_facade_projection
from mcp_project_context import (
    _project_facade_remote_lease_block as _project_facade_remote_lease_block,
)
from mcp_project_context import (
    _project_facade_resolve_local_path as _project_facade_resolve_local_path,
)
from mcp_project_context import _project_facade_result_payload as _project_facade_result_payload
from mcp_project_context import normalize_engine_name as normalize_engine_name
from mcp_vasp_analysis import _project_facade_vasp_analyze
from servers.authorization import issue_project_operation_ticket as issue_project_operation_ticket
from servers.authorization import validate_project_lease_scope


def _infer_analyze_backend(arguments: JsonDict, engine: str | None) -> str:
    """Default to local analysis when the caller points at existing local output.

    Without this, "analyze my existing VASP/Gaussian output" silently fell back
    to the remote backend and blocked on ``remote_workdir_required``.
    An explicit ``backend`` or any ``remote_workdir`` keeps the remote default.
    """

    if optional_string(arguments.get("remote_workdir")):
        return "remote"
    if engine == "vasp":
        output_dir = optional_string(arguments.get("vasp_output_dir"))
        if output_dir and Path(output_dir).expanduser().is_dir():
            return "local"
    if engine == "gaussian":
        log_path = optional_string(arguments.get("log_path"))
        if log_path and Path(log_path).expanduser().is_file():
            return "local"
    return "remote"


def chem_compute_project_analyze(arguments: JsonDict, *, engine_call, native_application, delegate, checksum_tool, download, resolve_source) -> JsonDict:
    """Analyze MD/Gaussian/VASP results, locally or from the project cluster."""

    if shared := native_application("analyze", arguments):
        return shared

    project_root, task_id, workdir, error = _project_facade_project_and_task(arguments)
    engine = normalize_engine_name(arguments.get("engine"))
    backend = optional_string(arguments.get("backend")) or _infer_analyze_backend(arguments, engine)
    execute_requested = arguments.get("execute") is True
    if error is not None or project_root is None or task_id is None or workdir is None:
        return {
            "contract_version": PROJECT_FACADE_CONTRACT_VERSION,
            "action": "analyze",
            "engine": engine,
            **(error or {"status": "blocked", "blockers": ["project_context_invalid"]}),
            "execution_allowed": False,
            "execute_requested": execute_requested,
            "quality_status": "not_evaluated",
            "scientific_warnings": [],
            "evidence_level": "none",
            "can_promote_to_success": False,
        }
    if arguments.get("parse") is True:
        blockers = []
        if engine not in {"vasp", "gaussian"} or backend == "local":
            blockers.append("collect_parse_requires_remote_vasp_or_gaussian")
        if any(
            arguments.get(key) is not None
            for key in (
                "collector", "submission_output", "source_attestation", "collect_arguments",
                "manifest_path",
            )
        ):
            blockers.append("collect_parse_requires_standard_collection")
        if engine == "gaussian":
            if arguments.get("analysis_kind") not in {None, "log"}:
                blockers.append("collect_parse_gaussian_analysis_kind_must_be_log")
            names = arguments.get("artifact_names")
            if names:
                log_name = arguments.get("gaussian_log_name")
                if len(names) != 1 or (log_name is not None and log_name != names[0]):
                    blockers.append("collect_parse_requires_one_gaussian_log")
                else:
                    arguments = {**arguments, "gaussian_log_name": names[0]}
        if blockers:
            return _project_facade_projection(
                action="analyze",
                project_root=project_root,
                task_id=task_id,
                engine=engine,
                workdir=workdir,
                backend=backend,
                delegated={"status": "blocked", "blockers": blockers},
                execution_allowed=False,
                execute_requested=execute_requested,
            )
    require_authenticated_source = arguments.get("require_authenticated_source", False)
    if type(require_authenticated_source) is not bool:
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated={
                "status": "blocked",
                "blockers": ["authenticated_source_requirement_invalid"],
            },
            execution_allowed=False,
            execute_requested=execute_requested,
        )
    if require_authenticated_source:
        collection_origin = "local_import" if backend == "local" else "generic_remote_transfer"
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated={
                "status": "blocked",
                "blockers": ["authenticated_source_required_for_project_collection"],
                "collection_origin": collection_origin,
                "source_issuance_authenticated": False,
            },
            execution_allowed=False,
            execute_requested=execute_requested,
            extra={
                "details": {
                    "collection": {
                        "collection_origin": collection_origin,
                        "source_issuance_authenticated": False,
                    }
                }
            },
        )
    if engine == "gaussian":
        return _project_facade_gaussian_analyze(
            arguments,
            project_root=project_root,
            task_id=task_id,
            workdir=workdir,
            backend=backend,
            execute_requested=execute_requested,
        delegate=delegate, checksum_tool=checksum_tool, download=download, resolve_source=resolve_source)
    if engine == "vasp":
        return _project_facade_vasp_analyze(
            arguments,
            project_root=project_root,
            task_id=task_id,
            workdir=workdir,
            backend=backend,
            execute_requested=execute_requested,
        delegate=delegate, checksum_tool=checksum_tool, download=download, resolve_source=resolve_source)
    if engine != "md":
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated={
                "status": "blocked",
                "blockers": ["md_analysis_engine_required"],
            },
            execution_allowed=False,
            execute_requested=execute_requested,
        )
    return _analyze_gromacs_outputs(arguments=arguments, project_root=project_root, task_id=task_id, engine=engine, workdir=workdir, backend=backend, execute_requested=execute_requested, engine_call=engine_call, checksum_tool=checksum_tool, download=download, delegate=delegate)


def _project_facade_gromacs_plot_result(
    analysis_result: object, *, collection: JsonDict
) -> JsonDict:
    """Parse only verified collected XVG bytes; a bad binding yields no numeric data."""
    from chem_compute_core.contracts import ArtifactBundle, ArtifactReceipt
    from chem_compute_md.local_output import parse_md_artifacts
    from chem_compute_md.msd_fit import MsdFitParameters
    from output_identity import verified_output_snapshot

    result = dict(analysis_result) if isinstance(analysis_result, dict) else {}
    result.pop("sampling_diagnostics", None)
    result.pop("msd_fit_diagnostics", None)
    # Recompute diagnostics from verified bytes; never retain caller-supplied summaries.
    parser_parameters = dict(result.get("parser_parameters", {}))
    for key in ("msd_fit_diagnostics", "msd_fit_diagnostics_sha256"):
        parser_parameters.pop(key, None)
    result["parser_parameters"] = parser_parameters
    artifacts = [
        item
        for item in collection.get("artifacts", [])
        if isinstance(item, dict) and str(item.get("name", "")).endswith(".xvg")
    ]
    if collection.get("collection_status") != "completed" or len(artifacts) != 1:
        return {"output_binding_error": "output_collection_incomplete"}
    item = artifacts[0]
    try:
        path = Path(item["local_path"])
        with verified_output_snapshot([path], collection=collection) as snapshot:
            details = snapshot.identity[path.name]
            plot_data = None
            try:
                msd_fit = None
                if (
                    result.get("analysis_kind") == "msd"
                    and isinstance(result.get("msd_parameters"), dict)
                    and result["msd_parameters"].get("profile_id")
                    == GromacsMsdParameters.profile_id
                ):
                    msd = result["msd_parameters"]
                    method = GromacsMsdParameters.model_validate(
                        {key: msd[key] for key in GromacsMsdParameters.model_fields}
                    ).observation()
                    if method != msd:
                        raise ValueError("msd_method_observation_mismatch")
                    msd_fit = MsdFitParameters(
                        dimensions=method["dimensions"],
                        time_unit=method["time_unit"],
                        msd_unit=method["msd_unit"],
                        fit_start=method["msd_fit_start_ps"],
                        fit_end=method["msd_fit_end_ps"],
                    )
                parsed = parse_md_artifacts(
                    ArtifactBundle(
                        run_id="md.analysis.plot",
                        artifacts=[
                            ArtifactReceipt(
                                artifact_id="sha256:" + details["sha256"],
                                uri=str(snapshot.directory / path.name),
                                sha256=details["sha256"],
                                byte_size=details["bytes"],
                                media_type="text/plain",
                                role="analysis",
                            )
                        ],
                    ),
                    include_plot_data=True,
                    include_sampling_diagnostics=result.get("analysis_kind") == "energy",
                    msd_fit_parameters=msd_fit,
                )
                file_data = parsed.data["files"][0]
                plot_data = file_data["plot_data"]
                if (
                    result.get("analysis_kind") == "msd"
                    and result.get("msd_parameters", {}).get("profile_id")
                    == GromacsMsdParameters.profile_id
                ):
                    # The explicit msd method pins ps/nm^2; preserve raw XVG metadata too.
                    plot_data = {
                        **plot_data,
                        "x_axis_label": "时间间隔 (ps)",
                        "y_axis_label": "MSD (nm²)",
                        "series": [
                            {**series, "label": result["msd_parameters"]["analysis_selection"]}
                            for series in plot_data["series"]
                        ],
                    }
                if "sampling_diagnostics" in file_data:
                    diagnostic = file_data["sampling_diagnostics"]
                    result["sampling_diagnostics"] = diagnostic
                    result["parser_parameters"] = {
                        **result.get("parser_parameters", {}),
                        "sampling_diagnostics": {
                            key: diagnostic[key]
                            for key in ("profile_id", "parameters", "software_versions", "status")
                            if key in diagnostic
                        },
                        "sampling_diagnostics_sha256": hashlib.sha256(
                            json.dumps(diagnostic, sort_keys=True, allow_nan=False).encode()
                        ).hexdigest(),
                    }
                if "msd_fit_diagnostics" in file_data:
                    diagnostic = file_data["msd_fit_diagnostics"]
                    result["msd_fit_diagnostics"] = diagnostic
                    result["parser_parameters"].update(
                        msd_fit_diagnostics={
                            key: diagnostic[key]
                            for key in ("profile_id", "parameters", "software_versions", "status")
                            if key in diagnostic
                        },
                        msd_fit_diagnostics_sha256=hashlib.sha256(
                            json.dumps(diagnostic, sort_keys=True, allow_nan=False).encode()
                        ).hexdigest(),
                    )
            except (ValueError, KeyError):
                result.pop("plot_data", None)
                result["plot_warning"] = "曲线未更新: XVG 数据格式无法解析; 已回收的原文件保留"
                result["scientific_warnings"] = [
                    *result.get("scientific_warnings", []),
                    result["plot_warning"],
                ]
        result.update(
            output_identity=snapshot.identity,
            output_origin=snapshot.origin,
        )
        if plot_data is not None:
            result.update(plot_data=plot_data, parser_contract="chem.compute.md.xvg.v1")
    except (ValueError, OSError, KeyError) as exc:
        code = (
            str(exc)
            if isinstance(exc, ValueError) and str(exc).startswith("output_")
            else "output_parse_failed"
        )
        return {"output_binding_error": code}
    return result


def _project_facade_gromacs_analysis_feedback(
    analysis_result: object,
    *,
    collection_status: object,
    scientific_warnings: list[str],
) -> JsonDict:
    result = analysis_result if isinstance(analysis_result, dict) else {}
    completed = collection_status == "completed"
    return {
        "status": "observed" if completed else "review",
        "observations": list(result.get("observations") or []),
        "possible_explanation": result.get("scientific_interpretation")
        or "GROMACS 分析表提供了条件化观察, 不能单独证明科学结论。",
        "experiment_correspondence": "可与实验能量、扩散或时间趋势进行定性对照。",
        "uncertainty": sorted(
            set(
                [
                    *scientific_warnings,
                    "analysis_window_and_selection_not_independently_reviewed",
                    "statistical_convergence_not_evaluated",
                ]
            )
        ),
        "next_steps": [
            "检查单位、PBC 和选择项",
            "评估采样窗口、自相关和重复轨迹",
            "需要文章或正式证据时再进入统计资格流程",
        ],
        "can_promote_to_success": False,
        "publication_ready": False,
    }


def _analyze_gromacs_outputs(*, arguments, project_root, task_id, engine, workdir, backend, execute_requested, engine_call, checksum_tool, download, delegate):
    """Prepare the existing remote GROMACS analysis without changing units or sampling claims."""
    if backend == "local":
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated={
                "status": "blocked",
                "blockers": ["md_gromacs_remote_backend_required"],
                "warnings": ["GROMACS 分析只调用集群软件, 不在本机安装或执行 GROMACS。"],
            },
            execution_allowed=False,
            execute_requested=execute_requested,
        )

    normalized_arguments, argument_error = _project_facade_compose_arguments(
        arguments,
        project_root=project_root,
        task_id=task_id,
        workdir=workdir,
        backend=backend,
        nested_key="analyze_arguments",
    )
    if argument_error is not None:
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated=argument_error,
            execution_allowed=False,
            execute_requested=execute_requested,
        )
    arguments = normalized_arguments
    execution_mode = normalize_execution_mode(
        arguments.get("execution_mode"),
        default=active_execution_mode() or configured_execution_mode(),
    )
    read_only_remote_analysis = execution_mode in {
        ExecutionMode.ASSIST,
        ExecutionMode.REPRODUCIBLE,
    }
    remote_workdir = optional_string(arguments.get("remote_workdir"))
    analysis_source = optional_string(arguments.get("analysis_source_path"))
    analysis_index = optional_string(arguments.get("analysis_index_path"))
    output_name = optional_string(arguments.get("analysis_output_name"))
    if arguments.get("remote_root"):
        from project_layout import analysis_directory

        arguments = {**arguments, "analysis_dir": str(analysis_directory(arguments, persist=execute_requested, remote=True))}
    remote_paths = [
        path
        for path in (remote_workdir, arguments.get("tpr_path"), analysis_source, analysis_index, arguments.get("analysis_dir"))
        if optional_string(path)
    ]
    lease_block = None
    if not read_only_remote_analysis:
        lease_block = _project_facade_remote_lease_block(
            arguments,
            project_root=project_root,
            engine=engine,
            operation="analyze",
            remote_paths=remote_paths,
        )
    if lease_block is not None:
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine=engine,
            workdir=workdir,
            backend=backend,
            delegated=lease_block,
            execution_allowed=False,
            execute_requested=execute_requested,
        )

    internal_authorization: JsonDict | None = None
    project_authorization: JsonDict | None = None
    if (
        execute_requested
        and backend != "local"
        and not read_only_remote_analysis
        and not optional_string(arguments.get("authorization_ticket_path"))
    ):
        if optional_string(arguments.get("project_lease_path")) or optional_string(
            arguments.get("lease_id")
        ):
            project_authorization = validate_project_lease_scope(
                {**arguments, "project_root": str(project_root)},
                target=optional_string(arguments.get("target")),
                engine="md",
                operation="analyze",
                remote_paths=remote_paths,
                resources=dict(arguments.get("resources") or {}),
            )
            if project_authorization.get("status") != "authorized":
                return _project_facade_projection(
                    action="analyze",
                    project_root=project_root,
                    task_id=task_id,
                    engine=engine,
                    workdir=workdir,
                    backend=backend,
                    delegated={
                        "status": "blocked",
                        "blockers": list(
                            project_authorization.get("blockers") or ["project_lease_required"]
                        ),
                        "authorization": project_authorization,
                    },
                    execution_allowed=False,
                    execute_requested=execute_requested,
                    extra={"project_authorization": project_authorization},
                )
            arguments.update(
                {
                    "project_lease_path": project_authorization["lease_path"],
                    "lease_id": project_authorization["lease_id"],
                    "project_operation": "analyze",
                }
            )
        else:
            internal_authorization = issue_project_operation_ticket(
                arguments,
                action="md_engine_gromacs_run",
                engine="md",
                operation="analyze",
                target=optional_string(arguments.get("target")),
                remote_paths=remote_paths,
                expected_artifacts=[output_name] if output_name else [],
                command_candidates=["md_engine_gromacs_run", "analyze", "gmx"],
            )
            if internal_authorization.get("status") != "authorized":
                return _project_facade_projection(
                    action="analyze",
                    project_root=project_root,
                    task_id=task_id,
                    engine=engine,
                    workdir=workdir,
                    backend=backend,
                    delegated=internal_authorization,
                    execution_allowed=False,
                    execute_requested=execute_requested,
                    extra={"internal_authorization": internal_authorization},
                )
            arguments["authorization_ticket_path"] = internal_authorization["ticket_path"]

    engine_result = engine_call(
        engine=engine,
        action="analyze",
        arguments=arguments,
    )
    return _project_gromacs_analysis_result(arguments=arguments, project_root=project_root, task_id=task_id, engine=engine, workdir=workdir, backend=backend, execute_requested=execute_requested, remote_workdir=remote_workdir, output_name=output_name, engine_result=engine_result, internal_authorization=internal_authorization, project_authorization=project_authorization, lease_block=lease_block, checksum_tool=checksum_tool, download=download)


def _project_gromacs_analysis_result(*, arguments, project_root, task_id, engine, workdir, backend, execute_requested, remote_workdir, output_name, engine_result, internal_authorization, project_authorization, lease_block, checksum_tool, download):
    """Collect and parse only the analysis artifact bound to this task and operation."""
    extra: JsonDict = {}
    if project_authorization:
        extra["project_authorization"] = project_authorization
    elif internal_authorization:
        extra["internal_authorization"] = internal_authorization
    result_payload = _project_facade_result_payload(engine_result)
    execution = result_payload.get("execution")
    if isinstance(execution, dict) and execution.get("status") == "failed":
        extra["gromacs_execution"] = {
            key: execution[key]
            for key in (
                "status",
                "failure_class",
                "exit_code",
                "stdout",
                "stderr",
                "duration_seconds",
            )
            if key in execution
        }
    if (
        execute_requested
        and backend != "local"
        and remote_workdir
        and output_name
        and str(result_payload.get("status") or "").lower() in {"ok", "completed"}
    ):
        from project_layout import analysis_directory

        local_dir_value = optional_string(arguments.get("local_dir")) or str(
            analysis_directory(arguments)
        )
        local_dir, local_dir_error = _project_facade_resolve_local_path(
            local_dir_value,
            project_root=project_root,
            field="local_dir",
        )
        if local_dir_error is not None or local_dir is None:
            engine_result = {
                **engine_result,
                "result": {
                    **result_payload,
                    "status": "blocked",
                    "blockers": [
                        *list(result_payload.get("blockers") or []),
                        *(
                            list(local_dir_error.get("blockers") or ["local_dir_invalid"])
                            if local_dir_error
                            else ["local_dir_invalid"]
                        ),
                    ],
                },
            }
        else:
            transfer_arguments = dict(arguments)
            transfer_arguments["artifact_names"] = [output_name]
            engine_result, collection, handoff = _project_facade_collect_gromacs_artifacts(
                engine_result,
                arguments=transfer_arguments,
                project_root=project_root,
                local_dir=local_dir,
                remote_workdir=str(arguments.get("analysis_dir") or remote_workdir),
            checksum_tool=checksum_tool, download=download)
            analysis_result = _project_facade_result_payload(engine_result).get(
                "analysis_result", result_payload.get("analysis_result", {})
            )
            analysis_result = _project_facade_gromacs_plot_result(
                analysis_result, collection=collection
            )
            if analysis_result.get("output_binding_error"):
                engine_result = {
                    **engine_result,
                    "status": "blocked",
                    "result_status": "blocked",
                    "result": {
                        "status": "blocked",
                        "blockers": [analysis_result["output_binding_error"]],
                    },
                }
            extra.update(
                {
                    **{
                        key: analysis_result[key]
                        for key in (
                            "output_identity",
                            "output_origin",
                            "parser_contract",
                            "analysis_input_identity",
                            "parser_parameters",
                        )
                        if key in analysis_result
                    },
                    "gromacs_analysis": collection,
                    "analysis_handoff": handoff,
                    "analysis_result": analysis_result,
                    "analysis_feedback": _project_facade_gromacs_analysis_feedback(
                        analysis_result,
                        collection_status=collection.get("collection_status"),
                        scientific_warnings=list(
                            _project_facade_result_payload(engine_result).get(
                                "scientific_warnings", []
                            )
                        ),
                    ),
                    "analyze_executed": bool(engine_result.get("side_effects_executed")),
                }
            )
    elif result_payload.get("analysis_result") is not None:
        extra["analysis_result"] = result_payload["analysis_result"]
        extra["analysis_feedback"] = _project_facade_gromacs_analysis_feedback(
            result_payload["analysis_result"],
            collection_status="not_transferred",
            scientific_warnings=list(result_payload.get("scientific_warnings") or []),
        )
    if internal_authorization:
        extra["internal_authorization"] = internal_authorization
    return _project_facade_projection(
        action="analyze",
        project_root=project_root,
        task_id=task_id,
        engine=engine,
        workdir=workdir,
        backend=backend,
        delegated=engine_result,
        execution_allowed=lease_block is None,
        execute_requested=execute_requested,
        extra=extra or None,
    )
