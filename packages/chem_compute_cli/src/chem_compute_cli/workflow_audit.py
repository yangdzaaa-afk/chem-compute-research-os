from __future__ import annotations

from dataclasses import asdict, dataclass

TASK_ID = "SYS-T0066"
HARD_GATE = "none"
COMPLETION_BOUNDARY = "read_only_gap_audit_no_public_cli_contract_change"

SOURCE_ANCHORS: tuple[str, ...] = (
    "03_执行与数据/13_chem-compute命令族目标映射.md:14",
    "03_执行与数据/04_网页与服务接口层.md:3",
    "03_执行与数据/09_入口动作映射_Web_API_CLI_Chat.md:3",
    "docs/13_CLI_CONTRACT.md",
)


@dataclass(frozen=True)
class CliCommandCoverage:
    command: str
    workflow_ids: tuple[str, ...]
    target_service: str
    output_contract: str
    coverage_level: str
    notes: str

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass(frozen=True)
class RequiredWorkflowSurface:
    workflow_id: str
    label: str
    target_service: str
    expected_commands: tuple[str, ...]
    source_anchors: tuple[str, ...]
    required_output_contracts: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass(frozen=True)
class CliWorkflowGap:
    workflow_id: str
    target_service: str
    expected_commands: tuple[str, ...]
    current_coverage: str
    hard_gate: str
    reason: str

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass(frozen=True)
class CliWorkflowFinding:
    finding_id: str
    status: str
    severity: str
    message: str
    affected_workflows: tuple[str, ...]
    source_anchors: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass(frozen=True)
class CliWorkflowGapAudit:
    task_id: str
    hard_gate: str
    completion_boundary: str
    source_anchors: tuple[str, ...]
    current_commands: tuple[CliCommandCoverage, ...]
    required_workflows: tuple[RequiredWorkflowSurface, ...]
    missing_commands: tuple[CliWorkflowGap, ...]
    unsafe_shortcuts: tuple[CliWorkflowFinding, ...]
    output_contract_gaps: tuple[CliWorkflowFinding, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "task_id": self.task_id,
            "hard_gate": self.hard_gate,
            "completion_boundary": self.completion_boundary,
            "source_anchors": list(self.source_anchors),
            "current_commands": [
                command.to_dict() for command in self.current_commands
            ],
            "required_workflows": [
                workflow.to_dict() for workflow in self.required_workflows
            ],
            "missing_commands": [gap.to_dict() for gap in self.missing_commands],
            "unsafe_shortcuts": [
                finding.to_dict() for finding in self.unsafe_shortcuts
            ],
            "output_contract_gaps": [
                finding.to_dict() for finding in self.output_contract_gaps
            ],
        }


def audit_cli_workflow_gaps() -> CliWorkflowGapAudit:
    """Return the read-only CLI/API workflow gap audit for SYS-T0066."""
    current_commands = _current_command_coverage()
    required_workflows = _required_workflow_surfaces()
    return CliWorkflowGapAudit(
        task_id=TASK_ID,
        hard_gate=HARD_GATE,
        completion_boundary=COMPLETION_BOUNDARY,
        source_anchors=SOURCE_ANCHORS,
        current_commands=current_commands,
        required_workflows=required_workflows,
        missing_commands=_missing_commands(current_commands, required_workflows),
        unsafe_shortcuts=_unsafe_shortcut_findings(),
        output_contract_gaps=_output_contract_gap_findings(),
    )


def _current_command_coverage() -> tuple[CliCommandCoverage, ...]:
    return (
        CliCommandCoverage(
            command="chem-compute version",
            workflow_ids=("diagnostics",),
            target_service="chem_compute_cli",
            output_contract="text",
            coverage_level="implemented",
            notes="Version probe only; not an operator workflow surface.",
        ),
        CliCommandCoverage(
            command="chem-compute dev verify",
            workflow_ids=("developer_validation",),
            target_service="tools/verify_repo_contracts.py",
            output_contract="process_exit_code",
            coverage_level="implemented",
            notes="Developer-only local verification wrapper.",
        ),
        CliCommandCoverage(
            command="chem-compute plugin list",
            workflow_ids=("plugin_inventory",),
            target_service="chem_compute_core.plugin_registry",
            output_contract="text_lines",
            coverage_level="implemented",
            notes="Static plugin list; no inspect JSON contract yet.",
        ),
        CliCommandCoverage(
            command="chem-compute campaign dry-run",
            workflow_ids=("campaign_dry_run",),
            target_service="chem_compute_campaign",
            output_contract="json",
            coverage_level="partial",
            notes=(
                "Dry-run receipt only; no Mission creation, authoritative state "
                "write, submit, or accepted science."
            ),
        ),
        CliCommandCoverage(
            command="chem-compute campaign plan",
            workflow_ids=("task_graph_compile",),
            target_service="chem_compute_campaign",
            output_contract="json",
            coverage_level="partial",
            notes=(
                "Spec-backed dry-run plan only; not an authoritative "
                "Mission-backed TaskGraph compile."
            ),
        ),
        CliCommandCoverage(
            command="chem-compute mission create",
            workflow_ids=("mission_creation",),
            target_service="chem_compute_campaign",
            output_contract="json",
            coverage_level="implemented",
            notes=(
                "Local Mission/Campaign/TaskGraph seed only; no authoritative "
                "state-store write, submit, or accepted science."
            ),
        ),
        CliCommandCoverage(
            command="chem-compute decision review",
            workflow_ids=("decision_review", "task_graph_compile"),
            target_service="chem_compute_campaign",
            output_contract="json",
            coverage_level="implemented",
            notes=(
                "ResearchDecisionPackage validation and TaskGraph preview only; "
                "no final input compilation, runner dispatch, or accepted science."
            ),
        ),
        CliCommandCoverage(
            command="chem-compute run submit",
            workflow_ids=("submit",),
            target_service="chem_compute_core.RunnerPort",
            output_contract="json",
            coverage_level="implemented",
            notes=(
                "Authorization-gated local.fake submit only; no SSH/SLURM, remote "
                "mutation, production runner dispatch, or accepted science."
            ),
        ),
        CliCommandCoverage(
            command="chem-compute run observe",
            workflow_ids=("monitor_status",),
            target_service="chem_compute_core.RunnerPort",
            output_contract="json",
            coverage_level="implemented",
            notes=(
                "Authorization-gated local.fake queue observation only; no remote "
                "scheduler query or scientific success claim."
            ),
        ),
        CliCommandCoverage(
            command="chem-compute run logs",
            workflow_ids=("log_inspect",),
            target_service="chem_compute_core.RunnerPort",
            output_contract="json",
            coverage_level="implemented",
            notes=(
                "Authorization-gated local.fake log read only; no remote log "
                "transfer, artifact-store write, or accepted science."
            ),
        ),
        CliCommandCoverage(
            command="chem-compute run collect",
            workflow_ids=("artifact_collect",),
            target_service="chem_compute_core.RunnerPort",
            output_contract="json",
            coverage_level="implemented",
            notes=(
                "Authorization-gated local.fake memory artifact collection only; "
                "no object-store write, remote transfer, or accepted science."
            ),
        ),
        CliCommandCoverage(
            command="chem-compute run cancel",
            workflow_ids=("cancel",),
            target_service="chem_compute_core.RunnerPort",
            output_contract="json",
            coverage_level="implemented",
            notes=(
                "Authorization-gated local.fake cancellation only; no remote "
                "scheduler cancellation or accepted science."
            ),
        ),
        CliCommandCoverage(
            command="chem-compute artifact inspect",
            workflow_ids=("evidence_inspect",),
            target_service="chem_compute_core",
            output_contract="json",
            coverage_level="implemented",
            notes=(
                "Read-only evidence package assembly inspection; no artifact-store "
                "write, evidence-ledger write, claim release, or accepted science."
            ),
        ),
        CliCommandCoverage(
            command="chem-compute provenance trace",
            workflow_ids=("evidence_inspect",),
            target_service="chem_compute_core",
            output_contract="json",
            coverage_level="implemented",
            notes=(
                "Read-only evidence lineage trace from caller-supplied assembly; "
                "no provenance-store write or accepted science."
            ),
        ),
        CliCommandCoverage(
            command="chem-compute claim review",
            workflow_ids=("evidence_inspect",),
            target_service="chem_compute_knowledge",
            output_contract="json",
            coverage_level="implemented",
            notes=(
                "Read-only claim/evidence binding review with negative evidence "
                "blockers; no claim release or accepted science."
            ),
        ),
        CliCommandCoverage(
            command="chem-compute ops projection",
            workflow_ids=("report_preview",),
            target_service="chem_compute_ops",
            output_contract="json",
            coverage_level="implemented",
            notes=(
                "Read-only report projection from an existing dry-run receipt, "
                "including negative-result template and qualification ceiling."
            ),
        ),
        CliCommandCoverage(
            command="chem-compute ops repair-admit",
            workflow_ids=("repair_reentry",),
            target_service="chem_compute_ops",
            output_contract="json",
            coverage_level="implemented",
            notes=(
                "Local repair admission receipt only; no patch application, "
                "validation subprocess, mainline mutation, or claim release."
            ),
        ),
        CliCommandCoverage(
            command="chem-compute ops repair-verify",
            workflow_ids=("repair_reentry",),
            target_service="chem_compute_ops",
            output_contract="json",
            coverage_level="implemented",
            notes=(
                "Local repair verification receipt only; validation commands are "
                "recorded but not executed by this CLI command."
            ),
        ),
        CliCommandCoverage(
            command="chem-compute ops repair-reenter",
            workflow_ids=("repair_reentry",),
            target_service="chem_compute_ops",
            output_contract="json",
            coverage_level="implemented",
            notes=(
                "Local reentry decision receipt only; no mainline state replacement "
                "or side-effect replay."
            ),
        ),
        CliCommandCoverage(
            command="chem-compute validate campaign-spec",
            workflow_ids=("campaign_spec_validation",),
            target_service="chem_compute_campaign",
            output_contract="json",
            coverage_level="implemented",
            notes="Validation-only spec check with no provider, runner, or store side effects.",
        ),
    )


def _required_workflow_surfaces() -> tuple[RequiredWorkflowSurface, ...]:
    cli_contract_anchor = ("docs/13_CLI_CONTRACT.md",)
    entry_anchor = ("03_执行与数据/09_入口动作映射_Web_API_CLI_Chat.md:3",)
    service_anchor = ("03_执行与数据/04_网页与服务接口层.md:3",)
    command_anchor = ("03_执行与数据/13_chem-compute命令族目标映射.md:14",)
    return (
        RequiredWorkflowSurface(
            workflow_id="mission_creation",
            label="Create Mission",
            target_service="chem_compute_campaign",
            expected_commands=("chem-compute mission create",),
            source_anchors=entry_anchor + service_anchor,
            required_output_contracts=(
                "machine_readable_json",
                "authoritative_mission_ref",
                "request_accepted_or_blocked_status",
            ),
        ),
        RequiredWorkflowSurface(
            workflow_id="decision_review",
            label="Review research decisions",
            target_service="chem_compute_campaign",
            expected_commands=(
                "chem-compute decision review",
                "chem-compute claim review",
            ),
            source_anchors=entry_anchor + cli_contract_anchor,
            required_output_contracts=(
                "machine_readable_json",
                "research_decision_package_refs",
                "operator_review_status",
            ),
        ),
        RequiredWorkflowSurface(
            workflow_id="task_graph_compile",
            label="Compile TaskGraph",
            target_service="chem_compute_campaign",
            expected_commands=("chem-compute campaign plan",),
            source_anchors=command_anchor + service_anchor,
            required_output_contracts=(
                "machine_readable_json",
                "mission_ref",
                "task_graph_ref",
                "qualification_ceiling",
            ),
        ),
        RequiredWorkflowSurface(
            workflow_id="submit",
            label="Submit authorized work",
            target_service="chem_compute_core.RunnerPort",
            expected_commands=(
                "chem-compute run submit",
                "chem-compute campaign submit",
            ),
            source_anchors=cli_contract_anchor + entry_anchor,
            required_output_contracts=(
                "machine_readable_json",
                "authorization_denial_shape",
                "runner_submit_receipt",
                "no_scientific_success_claim",
            ),
        ),
        RequiredWorkflowSurface(
            workflow_id="monitor_status",
            label="Monitor status",
            target_service="chem_compute_ops",
            expected_commands=(
                "chem-compute run observe",
                "chem-compute campaign status",
            ),
            source_anchors=cli_contract_anchor + service_anchor,
            required_output_contracts=(
                "machine_readable_json",
                "authoritative_refs",
                "stale_projection_marker",
            ),
        ),
        RequiredWorkflowSurface(
            workflow_id="log_inspect",
            label="Read execution logs",
            target_service="chem_compute_core.RunnerPort",
            expected_commands=("chem-compute run logs",),
            source_anchors=cli_contract_anchor + SOURCE_ANCHORS[:1],
            required_output_contracts=(
                "machine_readable_json",
                "bounded_log_refs",
                "authorization_denial_shape",
            ),
        ),
        RequiredWorkflowSurface(
            workflow_id="artifact_collect",
            label="Collect artifacts",
            target_service="chem_compute_core.RunnerPort",
            expected_commands=("chem-compute run collect",),
            source_anchors=cli_contract_anchor + service_anchor,
            required_output_contracts=(
                "machine_readable_json",
                "artifact_receipt_refs",
                "authorization_denial_shape",
            ),
        ),
        RequiredWorkflowSurface(
            workflow_id="cancel",
            label="Cancel execution",
            target_service="chem_compute_core.RunnerPort",
            expected_commands=("chem-compute run cancel",),
            source_anchors=cli_contract_anchor + SOURCE_ANCHORS[:1],
            required_output_contracts=(
                "machine_readable_json",
                "authorization_denial_shape",
                "cancel_receipt",
            ),
        ),
        RequiredWorkflowSurface(
            workflow_id="evidence_inspect",
            label="Inspect evidence and provenance",
            target_service="chem_compute_core",
            expected_commands=(
                "chem-compute artifact inspect",
                "chem-compute provenance trace",
                "chem-compute claim review",
            ),
            source_anchors=cli_contract_anchor + service_anchor,
            required_output_contracts=(
                "machine_readable_json",
                "artifact_refs",
                "evidence_refs",
                "claim_eligibility_ceiling",
            ),
        ),
        RequiredWorkflowSurface(
            workflow_id="report_preview",
            label="Preview reports",
            target_service="chem_compute_ops",
            expected_commands=("chem-compute ops projection",),
            source_anchors=service_anchor + entry_anchor,
            required_output_contracts=(
                "machine_readable_json",
                "report_bundle_view",
                "qualification_ceiling",
            ),
        ),
        RequiredWorkflowSurface(
            workflow_id="repair_reentry",
            label="Admit repair and re-entry",
            target_service="chem_compute_ops",
            expected_commands=(
                "chem-compute ops repair-admit",
                "chem-compute ops repair-verify",
                "chem-compute ops repair-reenter",
            ),
            source_anchors=entry_anchor + command_anchor,
            required_output_contracts=(
                "machine_readable_json",
                "repair_attempt_ref",
                "validation_evidence_ref",
                "reentry_status",
            ),
        ),
    )


def _missing_commands(
    current_commands: tuple[CliCommandCoverage, ...],
    required_workflows: tuple[RequiredWorkflowSurface, ...],
) -> tuple[CliWorkflowGap, ...]:
    current_by_workflow = {
        workflow_id: command
        for command in current_commands
        for workflow_id in command.workflow_ids
    }
    gaps: list[CliWorkflowGap] = []
    for workflow in required_workflows:
        current = current_by_workflow.get(workflow.workflow_id)
        if current is None:
            gaps.append(
                CliWorkflowGap(
                    workflow_id=workflow.workflow_id,
                    target_service=workflow.target_service,
                    expected_commands=workflow.expected_commands,
                    current_coverage="missing",
                    hard_gate=_hard_gate_for_workflow(workflow.workflow_id),
                    reason="No current CLI command covers this required workflow surface.",
                )
            )
            continue
        if current.coverage_level == "partial":
            gaps.append(
                CliWorkflowGap(
                    workflow_id=workflow.workflow_id,
                    target_service=workflow.target_service,
                    expected_commands=workflow.expected_commands,
                    current_coverage=f"partial:{current.command}",
                    hard_gate=_hard_gate_for_workflow(workflow.workflow_id),
                    reason=current.notes,
                )
            )
    return tuple(gaps)


def _hard_gate_for_workflow(workflow_id: str) -> str:
    if workflow_id in {"submit", "artifact_collect", "cancel", "log_inspect"}:
        return "authorization_behavior"
    if workflow_id in {"mission_creation", "decision_review", "task_graph_compile"}:
        return "public_contract_change"
    return "none"


def _unsafe_shortcut_findings() -> tuple[CliWorkflowFinding, ...]:
    return (
        CliWorkflowFinding(
            finding_id="direct_runner_bypass",
            status="forbidden",
            severity="high",
            message=(
                "CLI/API surfaces must not call SSH, Slurm, local subprocess runners, "
                "or engine executables directly; execution must go through RunnerPort."
            ),
            affected_workflows=(
                "submit",
                "monitor_status",
                "log_inspect",
                "artifact_collect",
                "cancel",
            ),
            source_anchors=SOURCE_ANCHORS,
        ),
        CliWorkflowFinding(
            finding_id="authorization_bypass",
            status="forbidden",
            severity="high",
            message=(
                "Real compute, remote mutation, log reads, artifact collection, and "
                "cancellation need authorization denial/acceptance output before any "
                "runner adapter is reached."
            ),
            affected_workflows=(
                "submit",
                "log_inspect",
                "artifact_collect",
                "cancel",
            ),
            source_anchors=SOURCE_ANCHORS,
        ),
        CliWorkflowFinding(
            finding_id="scientific_success_claim",
            status="forbidden",
            severity="high",
            message=(
                "CLI success must mean request accepted, projection served, or local "
                "validation passed; it must not claim scientific success or accepted results."
            ),
            affected_workflows=(
                "submit",
                "monitor_status",
                "evidence_inspect",
                "report_preview",
            ),
            source_anchors=SOURCE_ANCHORS,
        ),
        CliWorkflowFinding(
            finding_id="entrypoint_state_authority",
            status="forbidden",
            severity="medium",
            message=(
                "CLI/API/Web/Chat entrypoints must not become authoritative state stores "
                "or write projections back as truth."
            ),
            affected_workflows=(
                "mission_creation",
                "monitor_status",
                "report_preview",
                "repair_reentry",
            ),
            source_anchors=SOURCE_ANCHORS,
        ),
    )


def _output_contract_gap_findings() -> tuple[CliWorkflowFinding, ...]:
    return (
        CliWorkflowFinding(
            finding_id="standard_json_envelope",
            status="open_gap",
            severity="medium",
            message=(
                "Workflow commands need one stable machine-readable envelope for "
                "action status, authoritative refs, qualification ceiling, and errors; "
                "current outputs mix JSON payloads, text lines, and process exit only."
            ),
            affected_workflows=(
                "mission_creation",
                "decision_review",
                "submit",
                "monitor_status",
                "evidence_inspect",
                "report_preview",
                "repair_reentry",
            ),
            source_anchors=("docs/13_CLI_CONTRACT.md",),
        ),
        CliWorkflowFinding(
            finding_id="authorization_denial_shape",
            status="closed_for_run_cli_slice",
            severity="medium",
            message=(
                "Run submit, log, collect, and cancel commands now emit a JSON denial "
                "shape and exit-code mapping for the local.fake CLI slice; Web/API "
                "parity and real runner adapters remain separately gated."
            ),
            affected_workflows=(
                "submit",
                "log_inspect",
                "artifact_collect",
                "cancel",
            ),
            source_anchors=("docs/13_CLI_CONTRACT.md",),
        ),
        CliWorkflowFinding(
            finding_id="qualification_ceiling",
            status="open_gap",
            severity="medium",
            message=(
                "Projection, evidence, report, and status outputs need explicit "
                "qualification ceilings so dry-run or scheduler success is not upgraded "
                "to accepted scientific success."
            ),
            affected_workflows=(
                "monitor_status",
                "evidence_inspect",
                "report_preview",
                "task_graph_compile",
            ),
            source_anchors=SOURCE_ANCHORS,
        ),
        CliWorkflowFinding(
            finding_id="authoritative_ref_shape",
            status="open_gap",
            severity="medium",
            message=(
                "Mission, TaskGraph, runner attempt, artifact, evidence, claim, and repair "
                "outputs need shared authoritative refs before Web/API/CLI/Chat surfaces "
                "can stay consistent."
            ),
            affected_workflows=(
                "mission_creation",
                "task_graph_compile",
                "monitor_status",
                "evidence_inspect",
                "repair_reentry",
            ),
            source_anchors=SOURCE_ANCHORS,
        ),
    )
