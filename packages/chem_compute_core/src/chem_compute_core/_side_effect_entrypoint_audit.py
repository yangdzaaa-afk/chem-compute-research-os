from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace

REQUIRED_SIDE_EFFECT_SURFACES: tuple[str, ...] = (
    "authorization",
    "cli",
    "compute",
    "developer_tooling",
    "queue",
    "remote",
    "runner",
    "storage",
)


@dataclass(frozen=True)
class SideEffectEntryPoint:
    entrypoint_id: str
    surface: str
    owner: str
    source_refs: tuple[str, ...]
    trigger: str
    side_effect_level: str
    mutates_state: bool
    consumes_real_resources: bool
    requires_authorization: bool
    current_gate_status: str
    followup_task: str
    notes: str
    current_gate_strength: str = ""
    missing_production_blocker: str = ""
    next_code_files: tuple[str, ...] = ()
    next_test_files: tuple[str, ...] = ()


@dataclass(frozen=True)
class SideEffectProductionGap:
    current_gate_strength: str
    missing_production_blocker: str
    followup_task: str
    next_code_files: tuple[str, ...]
    next_test_files: tuple[str, ...]


def _side_effect_entrypoint_inventory() -> tuple[SideEffectEntryPoint, ...]:
    return (
        SideEffectEntryPoint(
            entrypoint_id="cli.dev_verify.local_process",
            surface="cli",
            owner="chem_compute_cli",
            source_refs=("packages/chem_compute_cli/src/chem_compute_cli/main.py:36",),
            trigger="chem-compute dev verify",
            side_effect_level="P1",
            mutates_state=False,
            consumes_real_resources=False,
            requires_authorization=False,
            current_gate_status="developer_local_command_only",
            followup_task="SYS-T0011",
            notes="Runs repository verification through the local Python process; no product state write or real compute.",
        ),
        SideEffectEntryPoint(
            entrypoint_id="cli.campaign_dry_run.noop_runner",
            surface="cli",
            owner="chem_compute_cli,chem_compute_campaign",
            source_refs=(
                "packages/chem_compute_cli/src/chem_compute_cli/main.py:50",
                "packages/chem_compute_campaign/src/chem_compute_campaign/cli_dry_run.py:31",
            ),
            trigger="chem-compute campaign dry-run",
            side_effect_level="P0",
            mutates_state=False,
            consumes_real_resources=False,
            requires_authorization=False,
            current_gate_status="dry_run_only_with_local_noop_authorization",
            followup_task="SYS-T0010",
            notes="Builds a dry-run receipt and no-op runner authorization; live providers, stores, and real execution stay disabled.",
        ),
        SideEffectEntryPoint(
            entrypoint_id="cli.readonly_projection_and_validation",
            surface="cli",
            owner="chem_compute_cli,chem_compute_ops",
            source_refs=(
                "packages/chem_compute_cli/src/chem_compute_cli/main.py:87",
                "packages/chem_compute_cli/src/chem_compute_cli/main.py:107",
                "packages/chem_compute_cli/src/chem_compute_cli/main.py:124",
            ),
            trigger="chem-compute campaign plan, ops projection, validate campaign-spec",
            side_effect_level="P0",
            mutates_state=False,
            consumes_real_resources=False,
            requires_authorization=False,
            current_gate_status="read_only_projection",
            followup_task="SYS-T0011",
            notes="Reads JSON input and emits projections or validation results without storing authoritative state.",
        ),
        SideEffectEntryPoint(
            entrypoint_id="cli.run_local_fake_lifecycle",
            surface="cli",
            owner="chem_compute_cli,chem_compute_ops",
            source_refs=(
                "packages/chem_compute_cli/src/chem_compute_cli/main.py:224",
                "packages/chem_compute_cli/src/chem_compute_cli/main.py:291",
                "packages/chem_compute_cli/src/chem_compute_cli/main.py:329",
                "packages/chem_compute_cli/src/chem_compute_cli/main.py:371",
                "packages/chem_compute_cli/src/chem_compute_cli/main.py:426",
            ),
            trigger="chem-compute run submit, observe, logs, collect, and cancel",
            side_effect_level="P2",
            mutates_state=True,
            consumes_real_resources=False,
            requires_authorization=True,
            current_gate_status="local_fake_runner_ticket_and_receipt_ref",
            followup_task="SYS-T0011",
            notes=(
                "CLI run commands require an authorization ticket file, reject id-only "
                "authorization, block non-local.fake profiles, and expose runner decision "
                "receipt refs; pre-runner CLI refusals still require promotion review."
            ),
        ),
        SideEffectEntryPoint(
            entrypoint_id="core.runner_protocols.submit_collect_ports",
            surface="runner",
            owner="chem_compute_core",
            source_refs=("packages/chem_compute_core/src/chem_compute_core/contracts.py:1319",),
            trigger="Runner.submit and CalculationEngine.submit/collect protocol implementations",
            side_effect_level="P1-P5",
            mutates_state=True,
            consumes_real_resources=True,
            requires_authorization=True,
            current_gate_status="interface_only_pending_gate_wiring",
            followup_task="SYS-T0011",
            notes="Core defines the ports; concrete runner/storage implementations must enforce tickets before real effects.",
        ),
        SideEffectEntryPoint(
            entrypoint_id="core.noop_runner.authorized_execute",
            surface="runner",
            owner="chem_compute_core",
            source_refs=("packages/chem_compute_core/src/chem_compute_core/noop_runner.py:99",),
            trigger="NoOpRunner.submit and execute_authorized_no_op_run",
            side_effect_level="P2",
            mutates_state=True,
            consumes_real_resources=False,
            requires_authorization=True,
            current_gate_status="ticket_and_receipt_gated",
            followup_task="SYS-T0010",
            notes=(
                "Checks ticket projection, plugin, runner profile, expiry, command preview, "
                "and resource budget, then emits a content-addressed authorization receipt "
                "before any local in-memory no-op handle."
            ),
        ),
        SideEffectEntryPoint(
            entrypoint_id="core.artifact_store.write_port",
            surface="storage",
            owner="chem_compute_core",
            source_refs=(
                "packages/chem_compute_core/src/chem_compute_core/contracts.py",
                "packages/chem_compute_core/src/chem_compute_core/object_store.py",
                "packages/chem_compute_ops/src/chem_compute_ops/local_artifact_store.py",
                "packages/chem_compute_ops/src/chem_compute_ops/s3_artifact_store.py",
            ),
            trigger="ArtifactStore.write and RetainedArtifactStore.rollback adapters",
            side_effect_level="P1-P5",
            mutates_state=True,
            consumes_real_resources=True,
            requires_authorization=True,
            current_gate_status="ticket_and_receipt_gated_local_and_s3_adapters",
            followup_task="PROM-T0028",
            notes=(
                "The versioned port has an authorized local adapter with immutable content "
                "round trips plus an isolated S3/MinIO adapter with retention verification "
                "and exact-version rollback; shared production storage remains blocked."
            ),
        ),
        SideEffectEntryPoint(
            entrypoint_id="core.authorization.ticket_models",
            surface="authorization",
            owner="chem_compute_core",
            source_refs=("packages/chem_compute_core/src/chem_compute_core/authorization.py:14",),
            trigger="ApprovalRequest, ApprovalDecision, AuthorizationTicket builders",
            side_effect_level="P0",
            mutates_state=False,
            consumes_real_resources=False,
            requires_authorization=False,
            current_gate_status="versioned_content_addressed_decision_receipts",
            followup_task="SYS-T0010",
            notes=(
                "Rejects unbounded scope and P4+ tickets without allowed commands, and emits "
                "versioned content-addressed approval/refusal receipts with stable DomainRef "
                "identities; durable persistence is not part of these models."
            ),
        ),
        SideEffectEntryPoint(
            entrypoint_id="vasp.input_preview.no_write_bundle",
            surface="compute",
            owner="chem_compute_vasp",
            source_refs=("packages/chem_compute_vasp/src/chem_compute_vasp/input_compile.py:108",),
            trigger="VASP input preview receipt and MaterializedInputBundle preview",
            side_effect_level="P0",
            mutates_state=False,
            consumes_real_resources=False,
            requires_authorization=False,
            current_gate_status="blocked_by_design",
            followup_task="SYS-T0011",
            notes="Validators reject writes, run-directory creation, final input approval, and runner dispatch.",
        ),
        SideEffectEntryPoint(
            entrypoint_id="vasp.input_materialization.preview",
            surface="storage",
            owner="chem_compute_vasp",
            source_refs=("packages/chem_compute_vasp/src/chem_compute_vasp/input_compile.py:260",),
            trigger="preview_vasp_input_materialization_authorization",
            side_effect_level="P0",
            mutates_state=False,
            consumes_real_resources=False,
            requires_authorization=False,
            current_gate_status="blocked_by_design",
            followup_task="SYS-T0011",
            notes="Checks filesystem authorization shape while still refusing actual materialization or final input approval.",
        ),
        SideEffectEntryPoint(
            entrypoint_id="vasp.execution_preview.submit_block",
            surface="compute",
            owner="chem_compute_vasp",
            source_refs=(
                "packages/chem_compute_vasp/src/chem_compute_vasp/execution_preview.py:17",
            ),
            trigger="VASP execution preview",
            side_effect_level="P0",
            mutates_state=False,
            consumes_real_resources=False,
            requires_authorization=False,
            current_gate_status="blocked_by_design",
            followup_task="SYS-T0011",
            notes="scheduler_submit_permitted must stay false and preview recommends compute authorization before submit.",
        ),
        SideEffectEntryPoint(
            entrypoint_id="gaussian.execution_preview.submit_block",
            surface="compute",
            owner="chem_compute_gaussian",
            source_refs=(
                "packages/chem_compute_gaussian/src/chem_compute_gaussian/execution_preview.py:17",
            ),
            trigger="Gaussian execution preview",
            side_effect_level="P0",
            mutates_state=False,
            consumes_real_resources=False,
            requires_authorization=False,
            current_gate_status="blocked_by_design",
            followup_task="SYS-T0011",
            notes="scheduler_submit_permitted must stay false and runtime readiness remains pre-submit only.",
        ),
        SideEffectEntryPoint(
            entrypoint_id="md.execution_preview.submit_block",
            surface="compute",
            owner="chem_compute_md",
            source_refs=("packages/chem_compute_md/src/chem_compute_md/execution_preview.py:21",),
            trigger="MD execution preview",
            side_effect_level="P0",
            mutates_state=False,
            consumes_real_resources=False,
            requires_authorization=False,
            current_gate_status="blocked_by_design",
            followup_task="SYS-T0011",
            notes="Scheduler submit is forbidden in preview and requires real-compute authorization before future dispatch.",
        ),
        SideEffectEntryPoint(
            entrypoint_id="ml.training_preview.registry_block",
            surface="storage",
            owner="chem_compute_ml",
            source_refs=("packages/chem_compute_ml/src/chem_compute_ml/training_preview.py:68",),
            trigger="ML training preview",
            side_effect_level="P0",
            mutates_state=False,
            consumes_real_resources=False,
            requires_authorization=False,
            current_gate_status="blocked_by_design",
            followup_task="SYS-T0011",
            notes="Model registry writes are explicitly forbidden by preview validators.",
        ),
        SideEffectEntryPoint(
            entrypoint_id="gaussian.toolkit.write_input",
            surface="storage",
            owner="chem_compute_gaussian",
            source_refs=(
                "packages/chem_compute_gaussian/src/chem_compute_gaussian/toolkit.py:171",
            ),
            trigger="write_gaussian_input and render_recovery_input",
            side_effect_level="P1",
            mutates_state=True,
            consumes_real_resources=False,
            requires_authorization=False,
            current_gate_status="explicit_output_path_local_write",
            followup_task="SYS-T0011",
            notes="Developer-tool local file write only; output remains below product evidence and claim-release boundaries.",
        ),
        SideEffectEntryPoint(
            entrypoint_id="ops.event_replay.projection_only",
            surface="queue",
            owner="chem_compute_ops",
            source_refs=("packages/chem_compute_ops/src/chem_compute_ops/event_replay.py:28",),
            trigger="build_event_replay_plan",
            side_effect_level="P0",
            mutates_state=False,
            consumes_real_resources=False,
            requires_authorization=False,
            current_gate_status="blocked_by_design",
            followup_task="SYS-T0011",
            notes="Rejects non-P0 replay requests and keeps queue_publish in forbidden outputs.",
        ),
        SideEffectEntryPoint(
            entrypoint_id="lit.crossref.dry_run_preview",
            surface="remote",
            owner="chem_compute_lit",
            source_refs=("packages/chem_compute_lit/src/chem_compute_lit/crossref.py:35",),
            trigger="CrossrefDryRunAdapter.search_works",
            side_effect_level="P0",
            mutates_state=False,
            consumes_real_resources=False,
            requires_authorization=False,
            current_gate_status="dry_run_no_network",
            followup_task="SYS-T0011",
            notes="Renders a redacted official API request preview from fixtures and does not perform a live network call.",
        ),
        SideEffectEntryPoint(
            entrypoint_id="tools.execution_queue_writers",
            surface="developer_tooling",
            owner="tools",
            source_refs=(
                "tools/agent_task_queue.py:1501",
                "tools/system_completion_plan.py:1133",
                "tools/new_task.py:21",
                "tools/update_execution_ledger.py",
            ),
            trigger="--write queue, plan, task, and ledger maintenance commands",
            side_effect_level="P2",
            mutates_state=True,
            consumes_real_resources=False,
            requires_authorization=False,
            current_gate_status="operator_explicit_write_flag_or_direct_tool",
            followup_task="SYS-T0011",
            notes="Mutates repository execution docs only; not a product runtime store or compute action.",
        ),
        SideEffectEntryPoint(
            entrypoint_id="tools.local_validation_processes",
            surface="developer_tooling",
            owner="tools",
            source_refs=(
                "tools/run_focused_tests.py:68",
                "tools/start_task_context.py:46",
                "tools/closeout_check.py:66",
            ),
            trigger="focused tests, startup context, and closeout checks",
            side_effect_level="P1",
            mutates_state=False,
            consumes_real_resources=False,
            requires_authorization=False,
            current_gate_status="local_developer_process_only",
            followup_task="SYS-T0011",
            notes="Launches local Python/Git/code-graph commands and may read local SQLite metadata.",
        ),
        SideEffectEntryPoint(
            entrypoint_id="mcp.authorization.create_ticket",
            surface="authorization",
            owner="tools/mcp",
            source_refs=("tools/mcp/servers/authorization.py:107",),
            trigger="authorization_create_ticket",
            side_effect_level="P1",
            mutates_state=True,
            consumes_real_resources=False,
            requires_authorization=False,
            current_gate_status="writes_authorization_record_only",
            followup_task="SYS-T0010",
            notes="Creates a YAML ticket under the authorization root from explicit operator, target, budget, commands, and stop condition.",
        ),
        SideEffectEntryPoint(
            entrypoint_id="mcp.authorization.record_execution",
            surface="authorization",
            owner="tools/mcp",
            source_refs=("tools/mcp/servers/authorization.py:284",),
            trigger="authorization_record_execution",
            side_effect_level="P2",
            mutates_state=True,
            consumes_real_resources=False,
            requires_authorization=True,
            current_gate_status="ticket_path_required_before_append",
            followup_task="SYS-T0012",
            notes="Appends execution JSONL next to an existing ticket and may append COMPUTE_RUN_REGISTRY when requested.",
        ),
        SideEffectEntryPoint(
            entrypoint_id="mcp.remote_shell.classified",
            surface="remote",
            owner="tools/mcp",
            source_refs=("tools/mcp/chem_mcp_server.py:6048",),
            trigger="remote_run_shell",
            side_effect_level="P3-P5",
            mutates_state=True,
            consumes_real_resources=True,
            requires_authorization=True,
            current_gate_status="classified_and_high_risk_requires_ticket",
            followup_task="SYS-T0011",
            notes="Classifies shell text; P4/P5 commands call remote_authorization_block and bare sbatch is blocked without a workdir.",
        ),
        SideEffectEntryPoint(
            entrypoint_id="mcp.remote_scheduler.mutation",
            surface="queue",
            owner="tools/mcp",
            source_refs=("tools/mcp/chem_mcp_server.py:9417",),
            trigger="remote_scheduler sbatch/scancel/qsub/qdel",
            side_effect_level="P4",
            mutates_state=True,
            consumes_real_resources=True,
            requires_authorization=True,
            current_gate_status="remote_authorization_block",
            followup_task="SYS-T0011",
            notes="Scheduler mutations require ticket validation; sbatch also normalizes or blocks missing workdir/chdir.",
        ),
        SideEffectEntryPoint(
            entrypoint_id="mcp.real_run.submit_cancel",
            surface="compute",
            owner="tools/mcp",
            source_refs=(
                "tools/mcp/chem_mcp_server.py:429",
                "tools/mcp/chem_mcp_server.py:1766",
                "tools/mcp/chem_mcp_server.py:7486",
            ),
            trigger="chem_compute_real_run_submit and real-run cancel routes",
            side_effect_level="P5",
            mutates_state=True,
            consumes_real_resources=True,
            requires_authorization=True,
            current_gate_status="authorization_ticket_required",
            followup_task="SYS-T0011",
            notes="Delegates to engine submit/cancel tools only after authorization and keeps scheduler success separate from scientific success.",
        ),
        SideEffectEntryPoint(
            entrypoint_id="mcp.gaussian.remote_submit",
            surface="compute",
            owner="tools/mcp",
            source_refs=(
                "tools/mcp/chem_mcp_server.py:6653",
                "tools/mcp/chem_mcp_server.py:6891",
            ),
            trigger="remote_submit_gaussian_slurm, remote_submit_gaussian_pbs, remote_submit_canonical_gaussian_task",
            side_effect_level="P5",
            mutates_state=True,
            consumes_real_resources=True,
            requires_authorization=True,
            current_gate_status="authorization_ticket_required",
            followup_task="SYS-T0011",
            notes="Requires Gaussian authorization before writing submit scripts or invoking scheduler submit.",
        ),
        SideEffectEntryPoint(
            entrypoint_id="mcp.remote_artifact_collect",
            surface="storage",
            owner="tools/mcp",
            source_refs=("tools/mcp/chem_mcp_server.py:9816",),
            trigger="remote_collect_vasp_artifacts and related transfer collectors",
            side_effect_level="P4",
            mutates_state=True,
            consumes_real_resources=True,
            requires_authorization=True,
            current_gate_status="remote_collect_requires_ticket_unless_dry_run_or_local",
            followup_task="SYS-T0011",
            notes="Remote non-dry-run artifact collection validates authorization before copying into local directories.",
        ),
        SideEffectEntryPoint(
            entrypoint_id="mcp.remote_status_queue_probe",
            surface="remote",
            owner="tools/mcp",
            source_refs=(
                "tools/mcp/servers/remote_cluster.py:16",
                "tools/mcp/chem_mcp_server.py:5006",
            ),
            trigger="remote_slurm_queue, node status, job detail, and remote project tree probes",
            side_effect_level="P3",
            mutates_state=False,
            consumes_real_resources=True,
            requires_authorization=False,
            current_gate_status="remote_read_only_probe",
            followup_task="SYS-T0011",
            notes="Runs bounded remote reads such as squeue/find/tail; does not submit, cancel, or write product stores.",
        ),
        SideEffectEntryPoint(
            entrypoint_id="mcp.local_artifact_writers",
            surface="storage",
            owner="tools/mcp",
            source_refs=(
                "tools/mcp/servers/qc_workflow.py:83",
                "tools/mcp/servers/report_render.py:99",
                "tools/mcp/servers/notebook_experiment.py:93",
                "tools/mcp/servers/visualization.py:109",
                "tools/mcp/servers/spectroscopy.py:126",
            ),
            trigger="developer MCP render/export helpers with explicit output paths",
            side_effect_level="P1-P2",
            mutates_state=True,
            consumes_real_resources=False,
            requires_authorization=False,
            current_gate_status="explicit_local_output_path_only",
            followup_task="SYS-T0011",
            notes="Writes local developer artifacts only; these are not product object-store writes or accepted evidence promotion.",
        ),
        SideEffectEntryPoint(
            entrypoint_id="mcp.remote_file_stage_and_snapshot",
            surface="remote",
            owner="tools/mcp",
            source_refs=(
                "tools/mcp/chem_mcp_shared.py:272",
                "tools/mcp/chem_mcp_server.py:3909",
                "tools/mcp/chem_mcp_server.py:6171",
            ),
            trigger="remote snapshots, remote stage bundles, and remote file rewrites",
            side_effect_level="P3-P4",
            mutates_state=True,
            consumes_real_resources=True,
            requires_authorization=True,
            current_gate_status="remote_writes_require_ticket",
            followup_task="SYS-T0011",
            notes="Read-only snapshots are P3; remote file writes/staging require authorization before mutation.",
        ),
        SideEffectEntryPoint(
            entrypoint_id="mcp.mlip.remote_runtime",
            surface="compute",
            owner="tools/mcp",
            source_refs=("tools/mcp/servers/mlip.py:333",),
            trigger="MLIP remote score, relax, batch run, status, and collect helpers",
            side_effect_level="P3-P4",
            mutates_state=True,
            consumes_real_resources=True,
            requires_authorization=True,
            current_gate_status="remote_write_paths_authorization_gated",
            followup_task="SYS-T0011",
            notes="Remote read/status probes are P3; batch manifest/run/collect paths are P4 and call the remote authorization gate.",
        ),
    )


def _gap(
    *,
    current_gate_strength: str,
    missing_production_blocker: str,
    followup_task: str,
    next_code_files: tuple[str, ...],
    next_test_files: tuple[str, ...],
) -> SideEffectProductionGap:
    return SideEffectProductionGap(
        current_gate_strength=current_gate_strength,
        missing_production_blocker=missing_production_blocker,
        followup_task=followup_task,
        next_code_files=next_code_files,
        next_test_files=next_test_files,
    )


CORE_AUTH_FILES = ("packages/chem_compute_core/src/chem_compute_core/authorization.py",)
CORE_AUTH_TESTS = (
    "packages/chem_compute_core/tests/test_authorization_ticket.py",
    "packages/chem_compute_core/tests/test_side_effect_entrypoint_audit.py",
)
CLI_RUN_FILES = ("packages/chem_compute_cli/src/chem_compute_cli/main.py",)
CLI_RUN_TESTS = ("packages/chem_compute_cli/tests/test_run_cli.py",)
RUNNER_FILES = (
    "packages/chem_compute_core/src/chem_compute_core/contracts.py",
    "packages/chem_compute_core/src/chem_compute_core/noop_runner.py",
    "packages/chem_compute_ops/src/chem_compute_ops/local_fake_runner.py",
    "packages/chem_compute_ops/src/chem_compute_ops/ssh_slurm_runner.py",
)
RUNNER_TESTS = (
    "packages/chem_compute_core/tests/test_runner_port_contracts.py",
    "packages/chem_compute_core/tests/test_noop_runner.py",
    "packages/chem_compute_ops/tests/test_local_fake_runner.py",
    "packages/chem_compute_ops/tests/test_ssh_slurm_runner.py",
)
STORAGE_FILES = (
    "packages/chem_compute_core/src/chem_compute_core/object_store.py",
    "packages/chem_compute_ops/src/chem_compute_ops/local_artifact_store.py",
    "packages/chem_compute_ops/src/chem_compute_ops/s3_artifact_store.py",
    "packages/chem_compute_core/src/chem_compute_core/metadata_store.py",
    "packages/chem_compute_knowledge/src/chem_compute_knowledge/vector_index.py",
)
STORAGE_TESTS = (
    "packages/chem_compute_core/tests/test_object_store.py",
    "packages/chem_compute_ops/tests/test_local_artifact_store.py",
    "packages/chem_compute_ops/tests/test_s3_artifact_store.py",
    "packages/chem_compute_core/tests/test_metadata_store_profile.py",
    "packages/chem_compute_knowledge/tests/test_vector_index.py",
)
MCP_REMOTE_FILES = (
    "tools/mcp/chem_mcp_server.py",
    "tools/mcp/chem_mcp_shared.py",
    "tools/mcp/servers/remote_cluster.py",
)
MCP_REMOTE_TESTS = (
    "packages/chem_compute_core/tests/test_project_mcp_remote.py",
    "packages/chem_compute_core/tests/test_project_mcp_router.py",
)


SIDE_EFFECT_PRODUCTION_GAPS: dict[str, SideEffectProductionGap] = {
    "cli.dev_verify.local_process": _gap(
        current_gate_strength="developer_local_only",
        missing_production_blocker="No production blocker is missing; keep dev verify outside product side-effect authority.",
        followup_task="none",
        next_code_files=("packages/chem_compute_cli/src/chem_compute_cli/main.py",),
        next_test_files=(
            "packages/chem_compute_cli/tests/test_import.py",
            "packages/chem_compute_core/tests/test_side_effect_entrypoint_audit.py",
        ),
    ),
    "cli.campaign_dry_run.noop_runner": _gap(
        current_gate_strength="dry_run_local_authorization",
        missing_production_blocker="No production blocker is missing; dry-run runner admission is explicitly separate from the profile-bound real transport.",
        followup_task="none",
        next_code_files=(
            "packages/chem_compute_campaign/src/chem_compute_campaign/cli_dry_run.py",
            "packages/chem_compute_cli/src/chem_compute_cli/main.py",
        ),
        next_test_files=(
            "packages/chem_compute_cli/tests/test_campaign_dry_run_cli.py",
            "packages/chem_compute_campaign/tests/test_vasp_preview_bridge.py",
        ),
    ),
    "cli.readonly_projection_and_validation": _gap(
        current_gate_strength="read_only_no_mutation",
        missing_production_blocker="No production blocker is missing; projection commands must stay P0 until explicit write workflows exist.",
        followup_task="none",
        next_code_files=("packages/chem_compute_cli/src/chem_compute_cli/main.py",),
        next_test_files=(
            "packages/chem_compute_cli/tests/test_ops_projection_cli.py",
            "packages/chem_compute_cli/tests/test_campaign_plan_cli.py",
        ),
    ),
    "cli.run_local_fake_lifecycle": _gap(
        current_gate_strength="ticket_file_and_runner_receipt_ref",
        missing_production_blocker=(
            "PROM-T0004 must keep promotion blocked until CLI refusals that occur before "
            "runner admission expose the same authorization receipt contract."
        ),
        followup_task="PROM-T0004",
        next_code_files=CLI_RUN_FILES,
        next_test_files=CLI_RUN_TESTS,
    ),
    "core.runner_protocols.submit_collect_ports": _gap(
        current_gate_strength="ticket_and_transport_profile_bound",
        missing_production_blocker="PROM-T0022 must add complete integration references before PROM-T0023 exercises the profile-bound runner on real infrastructure.",
        followup_task="PROM-T0022",
        next_code_files=RUNNER_FILES,
        next_test_files=RUNNER_TESTS,
    ),
    "core.noop_runner.authorized_execute": _gap(
        current_gate_strength="ticket_projection_and_receipt_ref_required",
        missing_production_blocker=(
            "No PROM-T0003 receipt blocker remains; PROM-T0004 must review process-local "
            "journal and real-transport debt before promotion."
        ),
        followup_task="PROM-T0004",
        next_code_files=(
            "packages/chem_compute_core/src/chem_compute_core/noop_runner.py",
            "packages/chem_compute_core/src/chem_compute_core/authorization.py",
        ),
        next_test_files=(
            "packages/chem_compute_core/tests/test_noop_runner.py",
            "packages/chem_compute_core/tests/test_authorization_ticket.py",
        ),
    ),
    "core.artifact_store.write_port": _gap(
        current_gate_strength=(
            "exact_profile_ticket_secret_before_connect_versioned_retention_rollback"
        ),
        missing_production_blocker=(
            "Shared S3 verified-TLS/HA/replication qualification, production backup, "
            "and durable provenance/evidence binding remain required."
        ),
        followup_task="PROM-T0028",
        next_code_files=STORAGE_FILES,
        next_test_files=STORAGE_TESTS,
    ),
    "core.authorization.ticket_models": _gap(
        current_gate_strength="versioned_content_addressed_decision_receipts",
        missing_production_blocker=(
            "No PROM-T0003 core receipt blocker remains; PROM-T0004 must review durable "
            "persistence, signatures, and downstream entrypoint coverage before promotion."
        ),
        followup_task="PROM-T0004",
        next_code_files=CORE_AUTH_FILES,
        next_test_files=CORE_AUTH_TESTS,
    ),
    "vasp.input_preview.no_write_bundle": _gap(
        current_gate_strength="blocked_no_write_preview",
        missing_production_blocker="PROM-T0029 must keep final VASP input materialization behind decision, structure, POTCAR, and ticket gates.",
        followup_task="PROM-T0029",
        next_code_files=("packages/chem_compute_vasp/src/chem_compute_vasp/input_compile.py",),
        next_test_files=("packages/chem_compute_vasp/tests/test_input_preview_compile.py",),
    ),
    "vasp.input_materialization.preview": _gap(
        current_gate_strength="blocked_no_write_authorization_preview",
        missing_production_blocker="PROM-T0029 must replace preview-only authorization checks with approved final-input materialization gates.",
        followup_task="PROM-T0029",
        next_code_files=("packages/chem_compute_vasp/src/chem_compute_vasp/input_compile.py",),
        next_test_files=("packages/chem_compute_vasp/tests/test_input_preview_compile.py",),
    ),
    "vasp.execution_preview.submit_block": _gap(
        current_gate_strength="blocked_no_submit_preview",
        missing_production_blocker="PROM-T0031 must submit only through promoted runner transport and compute authorization.",
        followup_task="PROM-T0031",
        next_code_files=("packages/chem_compute_vasp/src/chem_compute_vasp/execution_preview.py",),
        next_test_files=("packages/chem_compute_vasp/tests/test_production_audit.py",),
    ),
    "gaussian.execution_preview.submit_block": _gap(
        current_gate_strength="blocked_no_submit_preview",
        missing_production_blocker="PROM-T0035 must submit only through promoted runner transport and compute authorization.",
        followup_task="PROM-T0035",
        next_code_files=(
            "packages/chem_compute_gaussian/src/chem_compute_gaussian/execution_preview.py",
        ),
        next_test_files=("packages/chem_compute_gaussian/tests/test_production_audit.py",),
    ),
    "md.execution_preview.submit_block": _gap(
        current_gate_strength="blocked_no_submit_preview",
        missing_production_blocker="PROM-T0039 must submit only through promoted runner transport and compute authorization.",
        followup_task="PROM-T0039",
        next_code_files=("packages/chem_compute_md/src/chem_compute_md/execution_preview.py",),
        next_test_files=("packages/chem_compute_md/tests/test_production_audit.py",),
    ),
    "ml.training_preview.registry_block": _gap(
        current_gate_strength="blocked_no_registry_write_preview",
        missing_production_blocker="PROM-T0043 must gate model downloads, training, and registry writes with authorization records.",
        followup_task="PROM-T0043",
        next_code_files=("packages/chem_compute_ml/src/chem_compute_ml/training_preview.py",),
        next_test_files=("packages/chem_compute_ml/tests/test_production_audit.py",),
    ),
    "gaussian.toolkit.write_input": _gap(
        current_gate_strength="explicit_local_output_path",
        missing_production_blocker="PROM-T0033 must keep production Gaussian input approval separate from developer local file writes.",
        followup_task="PROM-T0033",
        next_code_files=("packages/chem_compute_gaussian/src/chem_compute_gaussian/toolkit.py",),
        next_test_files=("packages/chem_compute_gaussian/tests/test_toolkit.py",),
    ),
    "ops.event_replay.projection_only": _gap(
        current_gate_strength="blocked_replay_no_queue_publish",
        missing_production_blocker="PROM-T0012 must gate queue consumers and event writes with authorization and idempotency.",
        followup_task="PROM-T0012",
        next_code_files=("packages/chem_compute_ops/src/chem_compute_ops/event_replay.py",),
        next_test_files=("packages/chem_compute_ops/tests/test_event_replay.py",),
    ),
    "lit.crossref.dry_run_preview": _gap(
        current_gate_strength="dry_run_no_network",
        missing_production_blocker="No production blocker is missing for fixture preview; live provider calls require source and secret governance.",
        followup_task="none",
        next_code_files=("packages/chem_compute_lit/src/chem_compute_lit/crossref.py",),
        next_test_files=("packages/chem_compute_lit/tests/test_crossref_dry_run_adapter.py",),
    ),
    "tools.execution_queue_writers": _gap(
        current_gate_strength="operator_explicit_repo_write",
        missing_production_blocker="No product blocker is missing; these tools must remain repository-maintenance writers, not runtime stores.",
        followup_task="none",
        next_code_files=("tools/agent_task_queue.py", "tools/system_completion_plan.py"),
        next_test_files=("packages/chem_compute_core/tests/test_repo_contract_verifier.py",),
    ),
    "tools.local_validation_processes": _gap(
        current_gate_strength="developer_local_process",
        missing_production_blocker="No product blocker is missing; validation helpers must not become runtime execution ports.",
        followup_task="none",
        next_code_files=("tools/run_focused_tests.py", "tools/start_task_context.py"),
        next_test_files=(
            "packages/chem_compute_core/tests/test_run_focused_tests.py",
            "packages/chem_compute_core/tests/test_start_task_context.py",
        ),
    ),
    "mcp.authorization.create_ticket": _gap(
        current_gate_strength="local_ticket_file_write",
        missing_production_blocker=(
            "PROM-T0004 must keep promotion blocked while the developer MCP still uses its "
            "separate file-ticket shape without the core authorization receipt contract."
        ),
        followup_task="PROM-T0004",
        next_code_files=("tools/mcp/servers/authorization.py", CORE_AUTH_FILES[0]),
        next_test_files=(
            "packages/chem_compute_core/tests/test_project_mcp_router.py",
            "packages/chem_compute_core/tests/test_authorization_ticket.py",
        ),
    ),
    "mcp.authorization.record_execution": _gap(
        current_gate_strength="ticket_path_required_before_append",
        missing_production_blocker=(
            "PROM-T0004 must keep promotion blocked until developer MCP execution records "
            "cite core authorization receipt refs instead of only ticket paths."
        ),
        followup_task="PROM-T0004",
        next_code_files=("tools/mcp/servers/authorization.py",),
        next_test_files=("packages/chem_compute_core/tests/test_project_mcp_router.py",),
    ),
    "mcp.remote_shell.classified": _gap(
        current_gate_strength="developer_ticket_gate_and_shared_profile_projection",
        missing_production_blocker="No product runner blocker is missing; generic MCP remote shell remains a developer-only operation and cannot supply RunnerPort evidence.",
        followup_task="none",
        next_code_files=MCP_REMOTE_FILES,
        next_test_files=MCP_REMOTE_TESTS,
    ),
    "mcp.remote_scheduler.mutation": _gap(
        current_gate_strength="developer_ticket_gate_and_shared_profile_projection",
        missing_production_blocker="No product runner blocker is missing; direct MCP scheduler mutation remains developer-only and cannot bypass or qualify the shared runner.",
        followup_task="none",
        next_code_files=MCP_REMOTE_FILES,
        next_test_files=MCP_REMOTE_TESTS,
    ),
    "mcp.real_run.submit_cancel": _gap(
        current_gate_strength="developer_ticket_gate_and_shared_profile_projection",
        missing_production_blocker="No product runner blocker is missing; MCP submit/cancel remains an operator tool and PROM-T0023 must validate the product RunnerPort separately.",
        followup_task="none",
        next_code_files=("tools/mcp/chem_mcp_server.py", *RUNNER_FILES),
        next_test_files=(*MCP_REMOTE_TESTS, *RUNNER_TESTS),
    ),
    "mcp.gaussian.remote_submit": _gap(
        current_gate_strength="gaussian_remote_submit_ticket_required",
        missing_production_blocker="PROM-T0035 must prove Gaussian qualification through promoted runner transport and durable evidence refs.",
        followup_task="PROM-T0035",
        next_code_files=(
            "tools/mcp/chem_mcp_server.py",
            "packages/chem_compute_ops/src/chem_compute_ops/ssh_slurm_runner.py",
        ),
        next_test_files=(
            "packages/chem_compute_core/tests/test_project_mcp_gaussian.py",
            "packages/chem_compute_ops/tests/test_ssh_slurm_runner.py",
        ),
    ),
    "mcp.remote_artifact_collect": _gap(
        current_gate_strength="developer_collect_ticket_and_profile_boundary",
        missing_production_blocker="No product runner blocker is missing; MCP byte transfer remains developer-only while RunnerPort collection emits bounded artifact receipts.",
        followup_task="none",
        next_code_files=MCP_REMOTE_FILES,
        next_test_files=MCP_REMOTE_TESTS,
    ),
    "mcp.remote_status_queue_probe": _gap(
        current_gate_strength="developer_read_only_probe_and_profile_boundary",
        missing_production_blocker="No product runner blocker is missing; MCP read-only probes remain non-authoritative developer observations.",
        followup_task="none",
        next_code_files=MCP_REMOTE_FILES,
        next_test_files=MCP_REMOTE_TESTS,
    ),
    "mcp.local_artifact_writers": _gap(
        current_gate_strength="explicit_local_developer_output",
        missing_production_blocker="PROM-T0005 must separate developer local writes from product object-store writes and receipts.",
        followup_task="PROM-T0005",
        next_code_files=("tools/mcp/servers/report_render.py", "tools/mcp/servers/qc_workflow.py"),
        next_test_files=("packages/chem_compute_core/tests/test_project_mcp_misc.py",),
    ),
    "mcp.remote_file_stage_and_snapshot": _gap(
        current_gate_strength="developer_write_ticket_and_profile_boundary",
        missing_production_blocker="No product runner blocker is missing; MCP staging remains developer-only and final engine materialization/storage tasks own production bytes.",
        followup_task="none",
        next_code_files=MCP_REMOTE_FILES,
        next_test_files=MCP_REMOTE_TESTS,
    ),
    "mcp.mlip.remote_runtime": _gap(
        current_gate_strength="mlip_remote_ticket_required",
        missing_production_blocker="PROM-T0043 must gate ML model/runtime downloads, remote runs, and collection with authorization records.",
        followup_task="PROM-T0043",
        next_code_files=("tools/mcp/servers/mlip.py",),
        next_test_files=("packages/chem_compute_core/tests/test_project_mcp_mlip.py",),
    ),
}


def side_effect_entrypoint_audit() -> tuple[SideEffectEntryPoint, ...]:
    return tuple(_attach_production_gap(entry) for entry in _side_effect_entrypoint_inventory())


def _attach_production_gap(entry: SideEffectEntryPoint) -> SideEffectEntryPoint:
    gap = SIDE_EFFECT_PRODUCTION_GAPS[entry.entrypoint_id]
    return replace(
        entry,
        current_gate_strength=gap.current_gate_strength,
        missing_production_blocker=gap.missing_production_blocker,
        followup_task=gap.followup_task,
        next_code_files=gap.next_code_files,
        next_test_files=gap.next_test_files,
    )


def audit_side_effect_entrypoint_coverage(
    entries: Iterable[SideEffectEntryPoint] | None = None,
) -> dict[str, object]:
    audited_entries = tuple(entries or side_effect_entrypoint_audit())
    covered_surfaces = {entry.surface for entry in audited_entries}
    missing_required_surfaces = [
        surface for surface in REQUIRED_SIDE_EFFECT_SURFACES if surface not in covered_surfaces
    ]
    ungated_high_risk = [
        entry.entrypoint_id
        for entry in audited_entries
        if _is_high_risk(entry)
        and not entry.requires_authorization
        and not entry.current_gate_status.startswith("blocked")
    ]
    missing_production_gap_classification = [
        entry.entrypoint_id
        for entry in audited_entries
        if not entry.current_gate_strength
        or not entry.missing_production_blocker
        or not entry.next_code_files
        or not entry.next_test_files
    ]
    return {
        "entrypoint_count": len(audited_entries),
        "covered_surfaces": sorted(covered_surfaces),
        "missing_required_surfaces": missing_required_surfaces,
        "ungated_high_risk_entrypoints": ungated_high_risk,
        "missing_production_gap_classification": (missing_production_gap_classification),
        "mutating_entrypoint_count": sum(1 for entry in audited_entries if entry.mutates_state),
        "real_resource_entrypoint_count": sum(
            1 for entry in audited_entries if entry.consumes_real_resources
        ),
    }


def _is_high_risk(entry: SideEffectEntryPoint) -> bool:
    return any(level in entry.side_effect_level for level in ("P4", "P5", "P6"))
