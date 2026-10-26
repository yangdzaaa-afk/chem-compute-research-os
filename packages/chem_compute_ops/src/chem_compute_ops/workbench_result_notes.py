"""Read-only wording over existing engine observations; never a scientific gate."""

from collections.abc import Mapping, Sequence
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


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
    recorded_at: str
    use_limit: str = "可查看输出和阶段趋势; 正式科学结论仍需按计算目的核查方法、参考态与证据。"


_MESSAGES = {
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
    "gaussian_route_metadata_missing": ("review", "方法和计算任务说明尚不完整"),
    "imaginary_frequencies": ("review", "检测到虚频, 需结合稳定态或过渡态目的判断"),
}


def diagnostic_needs_attention(code: str) -> bool:
    """Unknown diagnostics stay visible for review; explicit unknown statistics are info."""
    return _MESSAGES.get(code, ("review", ""))[0] == "review"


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
        findings.append("曲线可用于查看已采集区间的变化; 统计收敛与采样充分性尚需单独核查。")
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
    state = "review" if review else "observed" if data else "missing"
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
