"""Read-only wording over existing engine observations; never a scientific gate."""

import re
from collections.abc import Mapping, Sequence
from math import isfinite
from typing import Any, Literal, cast

from pydantic import BaseModel, ConfigDict, Field

from chem_compute_ops.workbench_gaussian_geometry import gaussian_geometry_findings


class WorkbenchDiagnostic(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str
    message: str
    level: Literal["info", "review"] = "review"


class WorkbenchResultNote(BaseModel):
    model_config = ConfigDict(extra="forbid")
    state: Literal["observed", "review", "missing"]
    summary: str
    findings: list[str] = Field(default_factory=list)
    next_actions: list[str] = Field(default_factory=list)
    diagnostics: list[WorkbenchDiagnostic] = Field(default_factory=list)
    source_id: str
    calculation_id: str | None = None
    recorded_at: str
    use_limit: str = "可查看输出和阶段趋势; 正式科学结论仍需按计算目的核查方法、参考态与证据。"


_MESSAGES: dict[str, tuple[Literal["info", "review"], str]] = {
    "workbench_result_identity_changed": (
        "review",
        "同一计算身份绑定的输入或分析来源发生变化, 现有图形已标为过期, 需重新核对来源和版本。",
    ),
    "gromacs_msd_requires_stable_2025_or_newer": (
        "review",
        "当前 GROMACS 版本不能用于本次均方位移分析; 此方法要求稳定的 2025 或更新版, 旧版有时间取整和滞后分组缺陷, 程序未生成可信曲线。",
    ),
    "scheduler_branch_requires_review": ("review", "部分作业已失败或取消, 请核查对应作业状态"),
    "thermodynamic_convergence_not_evaluated": ("info", "热力学统计收敛尚未评估"),
    "statistical_convergence_not_evaluated": ("info", "统计收敛尚未评估"),
    "trajectory_sampling_not_qualified": ("info", "轨迹的有效采样量尚未核查"),
    "diffusion_or_other_observable_not_claim_ready": ("info", "输运等观测量尚未完成用途核查"),
    "vasp_not_converged": ("review", "现有解析报告未达到所需收敛条件"),
    "vasp_electronic_not_converged": ("review", "输出报告电子迭代未收敛"),
    "vasp_runtime_error": ("review", "输出中出现运行错误标记"),
    "vasp_output_missing": ("review", "缺少能量或收敛检查所需的输出文件"),
    "vasp_contcar_missing": ("review", "尚未收回最终结构"),
    "vasp_vasprun_missing": ("review", "尚未收回完整 XML 输出"),
    "vasp_energy_missing": ("review", "尚未解析到能量"),
    "vasp_force_missing": ("review", "尚未解析到最大力"),
    "vasp_dos_settings_not_evaluated": (
        "info",
        "态密度的方法、k 点采样、展宽和投影设置尚未独立评估",
    ),
    "vasp_dos_convergence_not_evaluated": (
        "info",
        "态密度曲线已读取, 电子自洽与采样收敛仍需单独核查",
    ),
    "vasp_dos_unavailable": (
        "review",
        "本次态密度解析未完成; 若已有有效曲线则保留上次结果, 请核查 XML 完整性、费米能和投影数据。",
    ),
    "gaussian_normal_termination_missing": ("review", "输出未提供正常终止标记"),
    "gaussian_error_termination": ("review", "输出中出现异常终止标记"),
    "gaussian_failure_marker": ("review", "输出包含需要核查的错误诊断"),
    "gaussian_parser_warning": ("review", "解析器报告部分输出需要核查"),
    "gaussian_thermochemistry_unavailable": ("review", "尚未得到热化学校正数据"),
    "gaussian_thermochemistry_incomplete": ("review", "热化学数据尚不完整, 缺项保持空缺"),
    "gaussian_route_metadata_missing": ("review", "方法和计算任务说明尚不完整"),
    "imaginary_frequencies": ("review", "检测到虚频, 需结合稳定态或过渡态目的判断"),
}


def diagnostic_needs_attention(code: str) -> bool:
    """Unknown diagnostics stay visible for review; explicit unknown statistics are info."""
    return _MESSAGES.get(code, ("review", ""))[0] == "review"


def safe_failure_diagnosis(value: Any, *, job_ids: Sequence[Any] = ()) -> dict[str, Any]:
    """Keep only fixed failure codes and bounded log-observation metadata.

    The task authority needs enough information to reconstruct a safe review
    note after a restart, but must never retain raw log text, paths, or parser
    messages.  Unknown codes and unbound job identities are discarded.
    """

    if not isinstance(value, Mapping):
        return {}
    schema_version = value.get("schema_version")
    if schema_version not in {
        "chem.compute.md.failure-diagnosis.v1",
        "chem.compute.vasp.failure-diagnosis.v1",
        "chem.compute.gaussian.failure-diagnosis.v1",
    }:
        return {}
    diagnosis_job_id = value.get("job_id")
    if not isinstance(diagnosis_job_id, (str, int)):
        return {}
    diagnosis_job_id = str(diagnosis_job_id)[:256]
    known_jobs = {str(item)[:256] for item in job_ids if isinstance(item, (str, int))}
    if known_jobs and diagnosis_job_id not in known_jobs:
        return {}
    observations: list[dict[str, str]] = []
    raw_observations = value.get("observations")
    if isinstance(raw_observations, list):
        for item in raw_observations:
            code = item.get("code") if isinstance(item, Mapping) else None
            if (
                isinstance(code, str)
                and code in _FAILURE_MESSAGES
                and code not in {row["code"] for row in observations}
            ):
                observations.append({"code": code})
    logs: list[dict[str, Any]] = []
    raw_logs = value.get("logs")
    allowed_log_statuses = {"observed", "missing", "unavailable", "rejected"}
    if isinstance(raw_logs, list):
        for item in raw_logs[:32]:
            if not isinstance(item, Mapping) or item.get("status") not in allowed_log_statuses:
                continue
            logs.append({"status": item["status"], "truncated": item.get("truncated") is True})
    output: dict[str, Any] = {
        "schema_version": schema_version,
        "job_id": diagnosis_job_id,
        "observations": observations,
        "logs": logs,
    }
    failure_domain = value.get("failure_domain")
    if failure_domain in {"cluster_environment", "input", "software", "resource", "scheduler"}:
        output["failure_domain"] = failure_domain
    expected = value.get("expected_log_count")
    if type(expected) is int and 0 <= expected <= 32:
        output["expected_log_count"] = expected
    log_observation = value.get("log_observation")
    if log_observation in {
        "task_directory_unavailable",
        "scheduler_workdir_conflict",
        "log_read_unavailable",
        "bounded_log_observation",
    }:
        output["log_observation"] = log_observation
    return output


_FAILURE_MESSAGES = {
    "scheduler_time_limit": (
        "调度器报告作业达到时间上限。",
        "核查实际运行时长和可用续算文件, 在原资源范围内制定续算方案。",
    ),
    "scheduler_out_of_memory": (
        "调度器报告内存不足。",
        "核查申请内存、峰值用量与体系规模; 超出已允许资源范围时再询问。",
    ),
    "scheduler_node_failure": (
        "调度器报告节点故障。",
        "核查节点与软件环境, 保留原输出后制定恢复方案。",
    ),
    "scheduler_boot_failure": (
        "调度器报告节点启动失败。",
        "核查节点与软件环境, 在已允许的节点范围内重新准备; 不直接重投。",
    ),
    "scheduler_cancelled": (
        "调度器报告作业已取消。",
        "核对取消原因和当前计划, 避免恢复已经主动停止的任务。",
    ),
    "scheduler_preempted": ("调度器报告作业被抢占。", "核查检查点和队列策略后制定恢复方案。"),
    "gromacs_segmentation_fault": (
        "任务目录日志出现段错误; 该症状不能单独确定是输入、内存还是软件环境问题。",
        "核对日志所属运行, 检查 TPR 可读性及 GROMACS/MPI 环境, 再定位异常来源。",
    ),
    "gromacs_constraint_warning": (
        "任务目录日志出现约束警告; 尚未确定根因。",
        "核查结构接触、拓扑、平衡过程及时间步设置, 不直接放宽约束或修改科学参数。",
    ),
    "gromacs_fatal_error": (
        "任务目录日志出现 GROMACS 致命错误标记; 具体原因仍需读取对应上下文。",
        "核对原始错误上下文和输入一致性后制定修复方案。",
    ),
    "gromacs_domain_decomposition": (
        "任务目录日志报告无法进行当前并行域分解。",
        "核对模拟盒尺寸、相互作用范围和并行规模的匹配。",
    ),
    "gromacs_disk_full": (
        "任务目录日志出现存储空间不足标记。",
        "检查目标文件系统容量与配额, 保留现有输出并避免自动删除。",
    ),
}

_QUANTUM_FAILURES = {
    "vasp_launcher_missing": "启动节点的环境找不到计划使用的 MPI 启动器。",
    "vasp_executable_missing": "启动节点的环境找不到计划使用的 VASP 可执行文件。",
    "vasp_mpi_library_missing": "启动节点找不到计划使用的 MPI 库文件。",
    "vasp_module_missing": "启动节点的模块环境找不到计划加载的模块。",
    "vasp_zbrent_fatal_error": "VASP 日志出现 ZBRENT 搜索错误。",
    "vasp_edddav_error": "VASP 日志出现 EDDDAV 对角化错误。",
    "vasp_eddrmm_error": "VASP 日志出现 EDDRMM 迭代错误。",
    "vasp_very_bad_news": "VASP 日志出现严重错误标记。",
    "vasp_brmix_serious": "VASP 日志出现电荷混合异常标记。",
    "vasp_zhegv_failed": "VASP 日志出现 ZHEGV 求解失败。",
    "vasp_internal_error": "VASP 日志出现内部子程序错误。",
    "vasp_segmentation_fault": "任务目录日志出现段错误。",
    "vasp_walltime_stop": "任务目录日志出现运行时间限制标记。",
    "vasp_out_of_memory": "任务目录日志出现内存不足标记。",
    "vasp_mpi_abort": "任务目录日志出现 MPI 中止标记。",
    "vasp_forrtl_error": "任务目录日志出现 Fortran 运行错误。",
    "vasp_traceback": "任务目录日志出现程序异常回溯。",
    "vasp_slurm_cancelled": "任务目录日志出现调度取消标记。",
    "vasp_vasp_error": "任务目录日志出现 VASP 迭代错误。",
    "gaussian_scf_convergence": "Gaussian 日志出现自洽迭代未收敛标记。",
    "gaussian_opt_convergence": "Gaussian 日志出现结构优化停止或迭代上限标记。",
    "gaussian_input_parse_error": "Gaussian 日志出现输入数值解析错误。",
    "gaussian_basis_error": "Gaussian 日志出现基组数据或输入读取错误。",
    "gaussian_memory_error": "Gaussian 日志出现内存分配错误。",
    "gaussian_syntax_error": "Gaussian 日志出现输入语法错误。",
    "gaussian_link9999": "Gaussian 日志出现 Link 9999 异常终止。",
    "gaussian_error_termination": "Gaussian 日志出现异常终止标记。",
}
_FAILURE_MESSAGES.update(
    {
        code: (
            message + " 该症状尚不能单独确定根因。",
            "核对日志所属运行、原始上下文、输入和软件环境, 再制定修复方案; 不直接修改科学参数或重投。",
        )
        for code, message in _QUANTUM_FAILURES.items()
    }
)

# A missing launcher is an execution-environment failure on the selected node.
# Keep the recovery instruction actionable while leaving retry orchestration to
# the caller, which must select a currently authorized node and bind a new plan.
_FAILURE_MESSAGES["vasp_launcher_missing"] = (
    "启动节点环境找不到计划使用的 MPI 启动器; 这是集群节点环境故障, 不是 MCP 故障。",
    "核对失败节点和日志, 在现有授权范围内选择可用节点, 用同一输入快照重新准备并提交; 不直接自动重投, MCP 不自动盲重投。",
)


def build_status_note(
    *, status: str, diagnosis: Any, job_id: Any, source_id: str, recorded_at: str
) -> WorkbenchResultNote:
    """Fixed language over scheduler evidence and recognized codes; no raw log text."""
    findings: list[str] = []
    actions: list[str] = []
    diagnostics: list[WorkbenchDiagnostic] = []
    data = diagnosis if isinstance(diagnosis, Mapping) else {}
    if (
        status not in {"failed", "cancelled"}
        or data.get("schema_version")
        not in {
            "chem.compute.md.failure-diagnosis.v1",
            "chem.compute.vasp.failure-diagnosis.v1",
            "chem.compute.gaussian.failure-diagnosis.v1",
        }
        or data.get("job_id") != job_id
    ):
        data = {}
    seen: set[str] = set()
    observations = data.get("observations", [])
    for item in observations if isinstance(observations, list) else []:
        code = item.get("code") if isinstance(item, Mapping) else None
        if isinstance(code, str) and code in _FAILURE_MESSAGES and code not in seen:
            seen.add(code)
            message, action = _FAILURE_MESSAGES[code]
            findings.append(message)
            actions.append(action)
            diagnostics.append(WorkbenchDiagnostic(code=code, message=message))
    if data:
        logs = data.get("logs", [])
        observed = (
            [row for row in logs if isinstance(row, Mapping) and row.get("status") == "observed"]
            if isinstance(logs, list)
            else []
        )
        findings.append("日志来自当前任务目录; 尚未独立证明属于此次作业, 需核对运行与文件时间。")
        if len(observed) != data.get("expected_log_count", 3):
            findings.append("部分诊断日志缺失、读取失败或不安全; 这不改变已确认的作业状态。")
        if data.get("log_observation") == "scheduler_workdir_conflict":
            findings.append("调度记录的目录与当前任务目录不一致; 本次未额外读取任务日志。")
        if any(row.get("truncated") is True for row in observed):
            findings.append("仅检查了日志末尾片段; 更早的错误可能未包含在本次读取中。")
        if not any(code.startswith(("gromacs_", "vasp_", "gaussian_")) for code in seen):
            findings.append("已读取的日志片段未识别出已知错误标记; 不能据此排除错误或确定根因。")
    elif status in {"failed", "cancelled"}:
        findings.append("作业已确认终止; 尚无可用于定位原因的日志诊断。")
    else:
        findings.append("本次操作未提供可靠的作业终态; 查询失败不代表计算作业已失败或停止。")
    if not actions:
        actions.append(
            "核查作业记录、原始日志与输入, 由 Codex 在已允许范围内制定下一步; 不重复提交状态不明的任务。"
        )
    return WorkbenchResultNote(
        state="review",
        summary={
            "failed": "计算作业失败, 已保留状态与可用诊断",
            "cancelled": "计算作业已取消, 需核对停止原因",
        }.get(status, "作业状态尚未确认, 继续核查队列与连接"),
        findings=findings,
        next_actions=list(dict.fromkeys(actions)),
        diagnostics=diagnostics,
        source_id=source_id,
        recorded_at=recorded_at,
        use_limit="本记录用于定位运行问题, 不确认根因、不触发重投, 也不代表科学结果合格。",
    )


def build_result_note(
    *,
    engine: str,
    analysis: Any,
    warnings: Sequence[str],
    blockers: Sequence[str],
    operation_status: str,
    source_id: str,
    recorded_at: str,
) -> WorkbenchResultNote:
    """Consume already parsed facts, without selecting methods or evaluating numbers."""
    data = analysis if isinstance(analysis, Mapping) else {}
    codes = list(dict.fromkeys([*blockers, *warnings]))
    findings: list[str] = []
    actions: list[str] = []
    if engine == "vasp":
        is_dos = (
            isinstance(data.get("plot_data"), Mapping)
            and data["plot_data"].get("schema_version") == "chem.compute.vasp.dos-plot.v1"
        )
        if is_dos:
            findings.append("已读取态密度曲线, 能量以本次输出的费米能为零点; 自旋通道保留原值。")
            actions.append(
                "核对态密度所用结构、k 点采样、展宽及投影设置; 不同任务各自归零不代表共同绝对能量参考。"
            )
        convergence = data.get("convergence")
        convergence = convergence if isinstance(convergence, Mapping) else {}
        outcar = data.get("outcar_summary")
        outcar = outcar if isinstance(outcar, Mapping) else {}
        if convergence.get("status") == "not_converged":
            codes.append("vasp_not_converged")
        if outcar.get("nelm_reached") is True:
            codes.append("vasp_electronic_not_converged")
        if outcar.get("error_markers"):
            codes.append("vasp_runtime_error")
        if data.get("failure_class") == "completed_without_required_accuracy":
            codes.append("vasp_not_converged")
        if convergence.get("status") == "converged":
            findings.append("现有解析报告出现收敛标志; 仍需核对其任务类型和方法条件。")
        elif convergence.get("status") != "not_converged" and not is_dos:
            findings.append("收敛证据尚未提供; 能量或最大力的单个数值不能替代收敛检查。")
        actions.append(
            "核对电子自洽与采样收敛、所用结构和参考态, 再决定态密度的科研用途。"
            if is_dos
            else "结合任务类型检查电子与几何收敛、最终结构及参考态, 再决定后续分析。"
        )
    elif engine == "gaussian":
        findings.extend(_gaussian_observed_conditions(data))
        findings.extend(gaussian_geometry_findings(data))
        if data.get("normal_termination") is True:
            findings.append("输出包含正常终止标记; 方法、优化和频率检查仍需分别核对。")
        else:
            findings.append("正常终止证据尚未提供。")
            if data:
                codes.append("gaussian_normal_termination_missing")
        if data.get("error_termination") is True:
            codes.append("gaussian_error_termination")
        count = data.get("imaginary_frequency_count")
        if isinstance(count, int) and not isinstance(count, bool) and count > 0:
            codes.append("imaginary_frequencies")
        if "imaginary_frequencies" in codes:
            actions.append("确认计算目标是稳定态还是过渡态, 检查虚频振动模式及其与反应坐标的关系。")
        actions.append("核对方法、基组、荷电与自旋, 以及该任务所需的优化和热化学证据。")
    elif engine in {"gromacs", "md"}:
        findings.append(
            "曲线可用于查看已采集区间的变化; 统计收敛与采样充分性尚需单独核查。"
            if isinstance(data.get("plot_data"), Mapping)
            else "本记录未包含可核验的科研曲线; 方法设置与诊断可供核查, 统计收敛与采样充分性尚未评估。"
        )
        if data.get("analysis_input_identity"):
            findings.append(
                "本次分析输入已进行前后内容与文件信息核对; 未检测到变化。此核对不提供不可变快照, 也不证明轨迹属于某次作业。"
            )
        findings.extend(_md_sampling_findings(data))
        rdf = data.get("rdf_parameters")
        if (
            data.get("analysis_kind") == "rdf"
            and isinstance(rdf, Mapping)
            and rdf.get("profile_id") == "gromacs.rdf.atom-pair.v1"
        ):
            findings.append(
                "径向分布采用三维周期原子对模型, 按球壳体积和所选粒子密度归一化; 非均匀界面/薄层不能直接套用均匀体相解释。"
            )
            groups = [rdf.get(key) for key in ("analysis_reference", "analysis_selection")]
            if all(
                isinstance(v, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _+().:-]{0,119}", v)
                for v in groups
            ):
                findings.append(f"参考原子组 {groups[0]}, 邻居原子组 {groups[1]}。")
            numbers = [
                rdf.get(key)
                for key in (
                    "analysis_start_ps",
                    "analysis_end_ps",
                    "rdf_bin_width_nm",
                    "rdf_max_radius_nm",
                )
            ]
            if all(_finite_observation(v) for v in numbers):
                findings.append(
                    f"分析窗口 {numbers[0]:.6g} 至 {numbers[1]:.6g} ps, 分箱宽度 {numbers[2]:.6g} nm, 最大距离 {numbers[3]:.6g} nm。"
                )
            if type(rdf.get("rdf_use_exclusions")) is bool:
                findings.append(
                    "已使用拓扑中的排除关系。"
                    if rdf["rdf_use_exclusions"]
                    else "未使用拓扑中的排除关系; 同组归一化仍按 N*M, 不按排除后的配对数重标。"
                )
        msd = data.get("msd_parameters")
        if (
            data.get("analysis_kind") == "msd"
            and isinstance(msd, Mapping)
            and msd.get("profile_id") == "gromacs.msd.atom-3d.v1"
        ):
            software = data.get("gromacs_version")
            if isinstance(software, str) and re.fullmatch(r"[0-9A-Za-z_.+-]{1,80}", software):
                findings.append(f"实际 GROMACS 版本 {software}。")
            findings.append(
                "本次均方位移方法设置为三维静态原子组, 使用周期边界和分子完整性处理; 不等同于分子质心位移。"
            )
            group = msd.get("analysis_selection")
            if isinstance(group, str) and re.fullmatch(
                r"[A-Za-z0-9][A-Za-z0-9 _+().:-]{0,119}", group
            ):
                findings.append(f"所选原子组 {group}。")
            numbers = [
                msd.get(key)
                for key in (
                    "analysis_start_ps",
                    "analysis_end_ps",
                    "msd_restart_ps",
                    "msd_max_lag_ps",
                    "msd_fit_start_ps",
                    "msd_fit_end_ps",
                )
            ]
            if all(_finite_observation(v) for v in numbers):
                findings.append(
                    f"模拟绝对时间窗口 {numbers[0]:.6g} 至 {numbers[1]:.6g} ps; "
                    f"参考起点间隔 {numbers[2]:.6g} ps, 最大时间间隔 {numbers[3]:.6g} ps。"
                )
                findings.append(
                    f"拟合时间间隔 {numbers[4]:.6g} 至 {numbers[5]:.6g} ps, 相对各参考起点, 并非模拟绝对时间。"
                )
            findings.append(
                "曲线或直线拟合不证明已进入线性扩散区; 软件两半拟合差不是置信区间, 采样与扩散系数科学资格未评估。"
            )
            from chem_compute_ops.workbench_msd import verified_msd_fit

            diagnostic = verified_msd_fit(data)
            if diagnostic is not None:
                if diagnostic.get("native_fit", {}).get("status") == "nonfinite":
                    findings.append(
                        "原生扩散拟合为非有限值, 未使用该D; 保留原始文件, 使用独立显式区间诊断。"
                    )
                if diagnostic.get("status") == "estimated":
                    d = diagnostic
                    findings.append(
                        f"完整原始 {d['sample_count']} 点中选中 {d['fit_count']} 点; "
                        f"实际拟合区间 {d['actual_fit_window'][0]:.6g} 至 {d['actual_fit_window'][1]:.6g} ps。"
                    )
                    findings.append(
                        f"候选 D = {d['candidate_diffusion_cm2_s']:.6g} cm²/s, "
                        f"按斜率/(2*3)及 nm²/ps 到 cm²/s 的0.01因子转换; "
                        f"截距 {d['intercept']:.6g} nm², 残差 RMSE {d['residual_rmse']:.6g} nm²。"
                    )
                    r2, alpha = d.get("r_squared"), d.get("log_log_exponent")
                    if _finite_observation(r2):
                        findings.append(f"描述性线性拟合 R² = {r2:.6g}; 高拟合度不证明扩散。")
                    if _finite_observation(alpha):
                        findings.append(
                            f"同区间正值的 log-log 幂指数 alpha = {alpha:.6g}; 接近2提示短时平方增长, 接近1仅是进一步核查线性区的线索。"
                        )
                    findings.append(
                        "MSD点彼此相关, 不将普通最小二乘误差当作扩散系数置信区间; 未自动确认扩散区或科学合格。"
                    )
                else:
                    reason = {
                        "too_few_fit_points": "所选区间不足3个数据点",
                        "fit_window_outside_data": "所选拟合区间超出实际曲线范围",
                        "negative_msd_slope": "所选区间斜率为负",
                        "raw_statistics_limit_exceeded": "完整数据超过本地统计容量",
                        "expected_single_static_atom_group": "当前诊断要求单个静态原子组",
                        "msd_fit_dependencies_unavailable": "需要安装NumPy和SciPy分析依赖",
                        "numerical_fit_failed": "数值拟合不能得到有限结果",
                        "time_not_strictly_increasing": "时间间隔不严格递增",
                        "invalid_msd_values": "时间或均方位移存在无效数值",
                    }.get(cast(str, diagnostic.get("reason")), "数据或方法条件不足")
                    findings.append(f"独立拟合诊断暂不可用: {reason}, 原始MSD曲线保留。")
        actions.append("检查分析区间、选择组、单位和周期边界, 再评估有效采样量、自相关与重复轨迹。")
    else:
        findings.append("已返回的输出可供查看; 其方法适用性和收敛证据需按计算目的核查。")
        actions.append("根据当前任务的引擎检查输出完整性、方法条件和证据。")
    diagnostics = []
    for code in dict.fromkeys(codes):
        level, message = _MESSAGES.get(
            code, ("review", "存在尚未归类的诊断, 请展开详情核查原始记录。")
        )
        diagnostics.append(WorkbenchDiagnostic(code=code, message=message, level=level))
    findings.extend(dict.fromkeys(item.message for item in diagnostics if item.level == "review"))
    review = (
        bool(blockers)
        or operation_status in {"blocked", "failed", "review"}
        or any(item.level == "review" for item in diagnostics)
    )
    state: Literal["observed", "review", "missing"] = (
        "review" if review else "observed" if data else "missing"
    )
    return WorkbenchResultNote(
        state=state,
        summary={
            "review": "已有输出需要核查",
            "observed": "已有输出可查看, 使用前仍需核查条件",
            "missing": "尚无可解读的分析证据",
        }[state],
        findings=findings,
        next_actions=actions,
        diagnostics=diagnostics,
        source_id=source_id,
        recorded_at=recorded_at,
    )


def _gaussian_observed_conditions(data: Mapping[str, Any]) -> list[str]:
    """Show finite structured facts and fixed labels, never arbitrary route/log text."""
    findings: list[str] = []
    route = data.get("route_metadata")
    route = route if isinstance(route, Mapping) else {}
    pair = [route.get(key) for key in ("method", "basis")]
    if all(
        isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9+*(),._-]{1,96}", value)
        for value in pair
    ):
        findings.append(f"日志记录的方法/基组: {pair[0]}/{pair[1]}。")
    charge, multiplicity = data.get("charge"), data.get("multiplicity")
    if all(
        isinstance(value, int) and not isinstance(value, bool) for value in (charge, multiplicity)
    ):
        findings.append(f"日志记录的电荷: {charge}; 自旋多重度: {multiplicity}。")
    history = data.get("route_history")
    history = history if isinstance(history, list) else [route]
    kinds: list[str] = []
    for item in history[-64:]:
        keywords = item.get("job_keywords") if isinstance(item, Mapping) else None
        if not isinstance(keywords, list):
            continue
        for token in keywords:
            if not isinstance(token, str):
                continue
            key = re.split(r"[=(]", token.lower(), maxsplit=1)[0]
            label = {"opt": "结构优化", "freq": "振动频率", "sp": "单点能", "irc": "反应路径"}.get(
                key
            )
            if label and label not in kinds:
                kinds.append(label)
    if kinds:
        findings.append("已记录的计算内容: " + "、".join(kinds) + "。")
    if data.get("optimization_completed") is True:
        findings.append("日志出现优化完成标记; 最终几何及驻点性质仍需核查。")
    count = data.get("frequency_count")
    if isinstance(count, int) and not isinstance(count, bool) and count > 0:
        findings.append(f"已读取 {count} 个频率值; 频率数量和振动模式需结合体系核查。")
    conditions = data.get("conditions")
    conditions = conditions if isinstance(conditions, Mapping) else {}
    values = []
    for field, label, unit in (
        ("temperature_kelvin", "温度", "K"),
        ("pressure_atm", "压力", "atm"),
    ):
        value = conditions.get(field)
        if _finite_observation(value):
            values.append(f"{label} {value:g} {unit}")
    if values:
        findings.append("日志热化学条件: " + "; ".join(values) + "。")
    thermal = data.get("thermochemistry")
    thermal = thermal if isinstance(thermal, Mapping) else {}
    for fields in (
        (
            ("zero_point_correction_hartree", "零点校正"),
            ("thermal_correction_energy_hartree", "内能热校正"),
            ("thermal_correction_enthalpy_hartree", "焓热校正"),
            ("thermal_correction_gibbs_hartree", "Gibbs 自由能热校正"),
        ),
        (
            ("sum_electronic_zero_point_hartree", "电子能加零点能"),
            ("sum_electronic_thermal_energy_hartree", "电子能加热内能"),
            ("sum_electronic_thermal_enthalpy_hartree", "电子能加热焓"),
            ("sum_electronic_thermal_gibbs_hartree", "电子能加热 Gibbs 自由能"),
        ),
    ):
        items = [
            f"{label} {thermal[key]:.6f}"
            for key, label in fields
            if _finite_observation(thermal.get(key))
        ]
        if items:
            findings.append("; ".join(items) + " (Hartree)。")
    if data.get("thermochemistry_requested"):
        available = sum(_finite_observation(value) for value in thermal.values())
        findings.append(
            f"当前阶段已读取热化学字段 {available}/8; 缺项不填零, 标准态和校正方案仍需核查。"
        )
        if not values:
            findings.append("日志尚未提供可读取的热化学温压条件。")
    elif not any(_finite_observation(value) for value in thermal.values()) and route.get(
        "route_line"
    ):
        findings.append("当前阶段未请求频率热化学计算; 没有热化学校正不作为单点任务失败依据。")
    return findings


def _finite_observation(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and isfinite(value)


def _md_sampling_findings(data: Mapping[str, Any]) -> list[str]:
    diagnostic = data.get("sampling_diagnostics")
    if data.get("analysis_kind") != "energy" or not isinstance(diagnostic, Mapping):
        return []
    findings = [
        "采样诊断使用全部原始时间点, 未删除平衡段或使用绘图抽稀点。误差估计以平稳采样为前提, 不证明科学收敛; 慢时间尺度与独立重复尚未评估。"
    ]
    reasons = {
        "too_few_samples": "原始时间点过少, 暂不能估计相关性误差",
        "constant_series": "序列恒定, 不能据此推断独立样本量或零误差",
        "numerical_estimate_failed": "数值条件不足以可靠估计误差",
        "time_grid_not_uniform_increasing": "时间点未等间距严格递增, 未自动插值或重采样",
        "raw_statistics_limit_exceeded": "原始统计数据超出本次容量上限, 未用部分点替代",
        "sampling_dependencies_unavailable": "缺少统计依赖, 需安装 chem-compute-md[sampling] 所列科学库",
    }
    if diagnostic.get("reason") in reasons:
        findings.append(reasons[diagnostic["reason"]] + "; 原曲线保留。")
    count = diagnostic.get("sample_count")
    unit = str(diagnostic.get("value_axis_label", "单位未标注"))[:160]
    for series in diagnostic.get("series", [])[:32]:
        if not isinstance(series, Mapping):
            continue
        label = str(series.get("label", "数据列"))[:160]
        keys = (
            "mean",
            "sample_sd",
            "statistical_inefficiency",
            "effective_sample_count",
            "correlated_sem",
        )
        values = [series.get(k) for k in keys]
        if series.get("status") == "estimated" and all(_finite_observation(v) for v in values):
            mean, sd, g, effective, error = values
            findings.append(
                f"{label}: 原始 {count} 点, 均值 {mean:.6g}, 样本标准差 {sd:.6g}, 相关性因子 {g:.5g}, 估计有效样本 {effective:.6g}, 相关性修正均值标准误 {error:.6g}; 数值单位沿用 {unit}。"
            )
        else:
            findings.append(
                f"{label}: {reasons.get(cast(str, series.get('reason')), '暂无法可靠估计采样误差')}。"
            )
    return findings
