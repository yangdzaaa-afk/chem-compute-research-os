from __future__ import annotations

import hashlib
import re
from datetime import UTC, datetime

from pydantic import BaseModel, Field

from chem_compute_core.authorization import (
    AuthorizationEvidenceReceiptModel,
    AuthorizationReceiptJournal,
    AuthorizationTicketModel,
    build_compute_authorization_evidence_receipt,
    build_compute_authorization_from_ticket,
    evaluate_authorization_ticket_for_side_effect,
)
from chem_compute_core.contracts import (
    ArtifactReceipt,
    ArtifactRole,
    ComputeAuthorization,
    DomainRef,
    GateResult,
    GateStatus,
    MaterializedInputBundle,
    ProvenanceEvent,
    ProvenanceEventKind,
    RunHandle,
    RunObservation,
    RunStatus,
    Severity,
)


class ComputeRunRegistryEntry(BaseModel):
    run_id: str
    authorization_id: str
    task_id: str
    operator: str
    runner_profile: str
    command_job: str
    started: datetime
    finished: datetime
    status: RunStatus | str
    artifact_ids: list[str]
    authorization_receipt_ref: str
    notes: str

    def to_markdown_row(self) -> str:
        status = self.status.value if isinstance(self.status, RunStatus) else str(self.status)
        artifact_ids = ", ".join(self.artifact_ids) if self.artifact_ids else "none"
        notes = f"{self.notes} authorization_receipt_ref={self.authorization_receipt_ref}"
        return (
            f"| {self.run_id} | {self.authorization_id} | {self.task_id} | "
            f"{self.operator} | {self.runner_profile} | {self.command_job} | "
            f"{_format_timestamp(self.started)} | {_format_timestamp(self.finished)} | "
            f"{status} | {artifact_ids} | {notes} |"
        )


class NoOpRunnerAdmissionPreview(BaseModel):
    admission_id: str
    task_id: str
    authorization_id: str
    runner_profile_id: str
    plugin_id: str
    command_preview: list[str]
    authorization_gate: GateResult
    authorization_receipt_ref: DomainRef
    resource_budget_gate: GateResult
    admission_state: str
    dispatch_permitted: bool = False
    external_compute: bool = False
    runner_submit_performed: bool = False
    qualification_ceiling: str = "L3_fixture_local_runner_admission_preview"
    blockers: list[str] = Field(default_factory=list)
    next_actions: list[str] = Field(default_factory=list)
    forbidden_outputs: list[str] = Field(
        default_factory=lambda: [
            "RunHandle",
            "remote_submit_receipt",
            "final_domain_input",
            "persistent_state_write",
            "artifact_store_write",
            "evidence_ledger_write",
            "accepted_claim",
            "scientific_conclusion",
            "capability_promoted",
            "final_success",
        ]
    )


class NoOpRunReceipt(BaseModel):
    admission_preview: NoOpRunnerAdmissionPreview
    handle: RunHandle
    authorization_gate: GateResult
    authorization_receipt: AuthorizationEvidenceReceiptModel
    resource_budget_gate: GateResult
    submitted_observation: RunObservation
    completed_observation: RunObservation
    artifact_receipts: list[ArtifactReceipt]
    provenance_events: list[ProvenanceEvent]
    registry_entry: ComputeRunRegistryEntry


class NoOpRunner:
    """Local runner implementation that records an authorized no-op execution only."""

    def __init__(self, *, profile_id: str = "local.noop", plugin_id: str = "core.noop") -> None:
        self.profile_id = profile_id
        self.plugin_id = plugin_id
        self._handles: dict[str, RunHandle] = {}
        self._authorization_receipts = AuthorizationReceiptJournal()

    def get_authorization_receipt(
        self,
        receipt_ref: DomainRef | str,
    ) -> AuthorizationEvidenceReceiptModel:
        return self._authorization_receipts.get(receipt_ref)

    def authorization_receipt_refs(self) -> list[DomainRef]:
        return self._authorization_receipts.refs()

    def _record_authorization_receipt(
        self,
        receipt: AuthorizationEvidenceReceiptModel,
    ) -> DomainRef:
        return self._authorization_receipts.record(receipt)

    def validate_authorization(
        self,
        *,
        bundle: MaterializedInputBundle,
        authorization: ComputeAuthorization,
    ) -> GateResult:
        blockers: list[str] = []
        recommendations: list[str] = []
        if authorization.authorization_ticket_ref is None:
            blockers.append("missing_authorization_ticket")
            recommendations.append("Build runner authorization from an issued ticket.")
        if "noop_runner_admission" not in authorization.allowed_actions:
            blockers.append("action_not_authorized")
            recommendations.append("Authorize noop_runner_admission before local runner admission.")
        if authorization.target_environment != "local":
            blockers.append("target_environment_not_authorized")
            recommendations.append("Use a ticket scoped to the local runner environment.")
        if self.plugin_id not in authorization.allowed_plugins:
            blockers.append("plugin_not_authorized")
            recommendations.append(f"Add {self.plugin_id} to allowed_plugins.")
        if self.profile_id not in authorization.allowed_runner_profiles:
            blockers.append("runner_profile_not_authorized")
            recommendations.append(f"Add {self.profile_id} to allowed_runner_profiles.")
        expires_at = authorization.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=UTC)
        else:
            expires_at = expires_at.astimezone(UTC)
        if expires_at <= datetime.now(UTC):
            blockers.append("compute_authorization_expired")
            recommendations.append("Create a fresh ComputeAuthorization before submitting.")
        if not bundle.command_preview:
            blockers.append("missing_command_preview")
            recommendations.append("Materialize a no-op command preview before submission.")

        unauthorized_commands = [
            command
            for command in bundle.command_preview
            if command not in authorization.allowed_commands
        ]
        if unauthorized_commands:
            blockers.append("command_not_authorized")
            recommendations.append("Add the no-op command preview to allowed_commands.")

        return GateResult(
            gate_id="core.noop_runner.compute_authorization",
            status=GateStatus.PASS if not blockers else GateStatus.FAIL,
            severity=Severity.INFO if not blockers else Severity.HIGH,
            message=(
                "No-op runner authorization passed."
                if not blockers
                else "No-op runner authorization failed."
            ),
            evidence_refs=[authorization.authorization_id],
            blockers=blockers,
            recommendations=recommendations,
        )

    def validate_resource_budget(self, authorization: ComputeAuthorization) -> GateResult:
        blockers: list[str] = []
        if authorization.max_walltime_minutes < 1:
            blockers.append("max_walltime_minutes_invalid")
        if authorization.max_nodes < 0:
            blockers.append("max_nodes_invalid")
        if authorization.max_cpus < 0:
            blockers.append("max_cpus_invalid")
        if authorization.max_gpus < 0:
            blockers.append("max_gpus_invalid")
        if authorization.max_storage_gb < 0:
            blockers.append("max_storage_gb_invalid")

        return GateResult(
            gate_id="core.noop_runner.resource_budget",
            status=GateStatus.PASS if not blockers else GateStatus.FAIL,
            severity=Severity.INFO if not blockers else Severity.HIGH,
            message=(
                "No-op runner resource budget passed with zero external resource request."
                if not blockers
                else "No-op runner resource budget failed."
            ),
            evidence_refs=[authorization.authorization_id],
            blockers=blockers,
        )

    def submit(
        self,
        bundle: MaterializedInputBundle,
        authorization: ComputeAuthorization,
    ) -> RunHandle:
        authorization_gate = self.validate_authorization(
            bundle=bundle,
            authorization=authorization,
        )
        resource_gate = self.validate_resource_budget(authorization)
        if authorization_gate.status != GateStatus.PASS or resource_gate.status != GateStatus.PASS:
            blockers = authorization_gate.blockers + resource_gate.blockers
            raise ValueError("no-op runner submission blocked: " + ", ".join(blockers))

        handle = RunHandle(
            run_id=f"run.noop.{_slug(bundle.task_id)}.{_slug(self.profile_id)}",
            task_id=bundle.task_id,
            runner_profile_id=self.profile_id,
        )
        self._handles[handle.run_id] = handle
        return handle

    def observe(self, handle: RunHandle) -> RunObservation:
        status = RunStatus.SUCCEEDED if handle.run_id in self._handles else RunStatus.UNKNOWN
        message = (
            "No-op run completed without external execution."
            if status == RunStatus.SUCCEEDED
            else "No-op run handle is unknown."
        )
        return RunObservation(run_id=handle.run_id, status=status, message=message)


def preview_no_op_runner_admission(
    *,
    bundle: MaterializedInputBundle,
    authorization: ComputeAuthorization,
    runner: NoOpRunner,
) -> NoOpRunnerAdmissionPreview:
    admission_id = f"runner.admission_preview.{_slug(bundle.task_id)}.{_slug(runner.profile_id)}"
    authorization_gate = runner.validate_authorization(
        bundle=bundle,
        authorization=authorization,
    )
    resource_budget_gate = runner.validate_resource_budget(authorization)
    blockers = list(dict.fromkeys([*authorization_gate.blockers, *resource_budget_gate.blockers]))
    recommendations = list(
        dict.fromkeys(
            [
                *authorization_gate.recommendations,
                *resource_budget_gate.recommendations,
            ]
        )
    )
    receipt_gate = GateResult(
        gate_id="core.noop_runner.admission",
        status=GateStatus.PASS if not blockers else GateStatus.FAIL,
        severity=Severity.INFO if not blockers else Severity.HIGH,
        message=(
            "No-op runner admission passed." if not blockers else "No-op runner admission failed."
        ),
        evidence_refs=list(
            dict.fromkeys(
                [
                    *authorization_gate.evidence_refs,
                    *resource_budget_gate.evidence_refs,
                ]
            )
        ),
        blockers=blockers,
        recommendations=recommendations,
    )
    requested_resources = {
        "max_walltime_minutes": 0,
        "max_nodes": 0,
        "max_cpus": 0,
        "max_gpus": 0,
        "max_storage_gb": 0.0,
    }
    authorization_receipt = build_compute_authorization_evidence_receipt(
        authorization,
        gate=receipt_gate,
        action="noop_runner_admission",
        target_environment="local",
        authoritative_refs=[admission_id, bundle.task_id],
        runner_profile_ref=runner.profile_id,
        command=bundle.command_preview[0] if bundle.command_preview else None,
        requested_resources=requested_resources,
    )
    authorization_receipt_ref = runner._record_authorization_receipt(authorization_receipt)
    next_actions = (
        [
            *recommendations,
            "Resolve runner admission blockers before any no-op or real runner submission.",
        ]
        if blockers
        else [
            "Use this preview only as local runner-admission evidence; it is not dispatch approval.",
            "Create a separate real runner admission and authorization record before external compute.",
        ]
    )
    return NoOpRunnerAdmissionPreview(
        admission_id=admission_id,
        task_id=bundle.task_id,
        authorization_id=authorization.authorization_id,
        runner_profile_id=runner.profile_id,
        plugin_id=runner.plugin_id,
        command_preview=list(bundle.command_preview),
        authorization_gate=authorization_gate,
        authorization_receipt_ref=authorization_receipt_ref,
        resource_budget_gate=resource_budget_gate,
        admission_state=("admitted_for_noop_receipt_only" if not blockers else "blocked"),
        blockers=blockers,
        next_actions=next_actions,
    )


def preview_no_op_runner_admission_from_ticket(
    *,
    bundle: MaterializedInputBundle,
    authorization_ticket: AuthorizationTicketModel | None,
    runner: NoOpRunner,
    operator: str,
    purpose: str,
) -> NoOpRunnerAdmissionPreview:
    _validate_noop_runner_ticket(
        bundle=bundle,
        authorization_ticket=authorization_ticket,
        runner=runner,
        operator=operator,
        purpose=purpose,
    )
    if authorization_ticket is None:  # unreachable: validation blocks a missing ticket
        raise ValueError("authorization ticket validation blocked: missing ticket")
    authorization = build_compute_authorization_from_ticket(
        authorization_ticket,
        operator=operator,
        purpose=purpose,
    )
    return preview_no_op_runner_admission(
        bundle=bundle,
        authorization=authorization,
        runner=runner,
    )


def execute_authorized_no_op_run(
    *,
    bundle: MaterializedInputBundle,
    authorization: ComputeAuthorization,
    runner: NoOpRunner,
) -> NoOpRunReceipt:
    admission_preview = preview_no_op_runner_admission(
        bundle=bundle,
        authorization=authorization,
        runner=runner,
    )
    authorization_gate = admission_preview.authorization_gate
    authorization_receipt = runner.get_authorization_receipt(
        admission_preview.authorization_receipt_ref
    )
    resource_budget_gate = admission_preview.resource_budget_gate
    if admission_preview.blockers:
        raise ValueError("no-op runner admission blocked: " + ", ".join(admission_preview.blockers))
    handle = runner.submit(bundle, authorization)
    submitted_observation = RunObservation(
        run_id=handle.run_id,
        status=RunStatus.SUBMITTED,
        message="No-op run submitted to local in-memory runner.",
    )
    completed_observation = runner.observe(handle)
    artifact_receipt = _build_log_artifact_receipt(handle, bundle, authorization)
    provenance_events = _build_provenance_events(
        handle=handle,
        authorization=authorization,
        authorization_gate=authorization_gate,
        authorization_receipt_ref=authorization_receipt.ref(),
        resource_budget_gate=resource_budget_gate,
        artifact_receipt=artifact_receipt,
    )
    registry_entry = ComputeRunRegistryEntry(
        run_id=handle.run_id,
        authorization_id=authorization.authorization_id,
        task_id=handle.task_id,
        operator=authorization.operator,
        runner_profile=handle.runner_profile_id,
        command_job="; ".join(bundle.command_preview),
        started=submitted_observation.observed_at,
        finished=completed_observation.observed_at,
        status=completed_observation.status,
        artifact_ids=[artifact_receipt.artifact_id],
        authorization_receipt_ref=authorization_receipt.receipt_id,
        notes="No external compute; local no-op runner receipt only.",
    )
    return NoOpRunReceipt(
        admission_preview=admission_preview,
        handle=handle,
        authorization_gate=authorization_gate,
        authorization_receipt=authorization_receipt,
        resource_budget_gate=resource_budget_gate,
        submitted_observation=submitted_observation,
        completed_observation=completed_observation,
        artifact_receipts=[artifact_receipt],
        provenance_events=provenance_events,
        registry_entry=registry_entry,
    )


def execute_authorized_no_op_run_from_ticket(
    *,
    bundle: MaterializedInputBundle,
    authorization_ticket: AuthorizationTicketModel | None,
    runner: NoOpRunner,
    operator: str,
    purpose: str,
) -> NoOpRunReceipt:
    _validate_noop_runner_ticket(
        bundle=bundle,
        authorization_ticket=authorization_ticket,
        runner=runner,
        operator=operator,
        purpose=purpose,
    )
    if authorization_ticket is None:  # unreachable: validation blocks a missing ticket
        raise ValueError("authorization ticket validation blocked: missing ticket")
    authorization = build_compute_authorization_from_ticket(
        authorization_ticket,
        operator=operator,
        purpose=purpose,
    )
    return execute_authorized_no_op_run(
        bundle=bundle,
        authorization=authorization,
        runner=runner,
    )


def _validate_noop_runner_ticket(
    *,
    bundle: MaterializedInputBundle,
    authorization_ticket: AuthorizationTicketModel | None,
    runner: NoOpRunner,
    operator: str,
    purpose: str,
) -> None:
    command = bundle.command_preview[0] if bundle.command_preview else None
    evaluation = evaluate_authorization_ticket_for_side_effect(
        authorization_ticket,
        action="noop_runner_admission",
        target_environment="local",
        operator=operator,
        purpose=purpose,
        authoritative_refs=[bundle.task_id, runner.profile_id],
        runner_profile_ref=runner.profile_id,
        command=command,
        requested_resources={
            "max_walltime_minutes": 0,
            "max_nodes": 0,
            "max_cpus": 0,
            "max_gpus": 0,
            "max_storage_gb": 0.0,
        },
    )
    runner._record_authorization_receipt(evaluation.receipt)
    if evaluation.gate.status != GateStatus.PASS:
        raise ValueError(
            "authorization ticket validation blocked: " + ", ".join(evaluation.gate.blockers)
        )


def _build_log_artifact_receipt(
    handle: RunHandle,
    bundle: MaterializedInputBundle,
    authorization: ComputeAuthorization,
) -> ArtifactReceipt:
    log_text = "\n".join(
        [
            f"run_id={handle.run_id}",
            f"task_id={handle.task_id}",
            f"authorization_id={authorization.authorization_id}",
            f"runner_profile={handle.runner_profile_id}",
            "external_compute=false",
            *[f"command_preview={command}" for command in bundle.command_preview],
        ]
    )
    encoded = log_text.encode("utf-8")
    return ArtifactReceipt(
        artifact_id=f"artifact.{handle.run_id}.noop_log",
        uri=f"memory://{handle.run_id}/noop-log",
        sha256=hashlib.sha256(encoded).hexdigest(),
        byte_size=len(encoded),
        media_type="text/plain",
        role=ArtifactRole.LOG,
        producing_run_id=handle.run_id,
    )


def _build_provenance_events(
    *,
    handle: RunHandle,
    authorization: ComputeAuthorization,
    authorization_gate: GateResult,
    authorization_receipt_ref: DomainRef,
    resource_budget_gate: GateResult,
    artifact_receipt: ArtifactReceipt,
) -> list[ProvenanceEvent]:
    task_ref = DomainRef(ref_id=handle.task_id, ref_type="calculation_task")
    run_ref = DomainRef(ref_id=handle.run_id, ref_type="run")
    authorization_ref = authorization.ref()
    gate_refs = [
        DomainRef(ref_id=authorization_gate.gate_id, ref_type="gate_result"),
        DomainRef(ref_id=resource_budget_gate.gate_id, ref_type="gate_result"),
    ]
    artifact_refs = [DomainRef(ref_id=artifact_receipt.artifact_id, ref_type="artifact")]
    common_metadata = {
        "runner_profile": handle.runner_profile_id,
        "external_compute": False,
        "no_op": True,
        "authorization_receipt_ref": authorization_receipt_ref.ref_id,
    }
    return [
        ProvenanceEvent(
            event_id=f"prov.{handle.run_id}.authorized",
            kind=ProvenanceEventKind.RUN_AUTHORIZED,
            task_ref=task_ref,
            run_ref=run_ref,
            authorization_ref=authorization_ref,
            gate_refs=gate_refs,
            metadata=common_metadata,
        ),
        ProvenanceEvent(
            event_id=f"prov.{handle.run_id}.submitted",
            kind=ProvenanceEventKind.RUN_SUBMITTED,
            task_ref=task_ref,
            run_ref=run_ref,
            authorization_ref=authorization_ref,
            metadata=common_metadata,
        ),
        ProvenanceEvent(
            event_id=f"prov.{handle.run_id}.observed",
            kind=ProvenanceEventKind.RUN_OBSERVED,
            task_ref=task_ref,
            run_ref=run_ref,
            authorization_ref=authorization_ref,
            metadata=common_metadata,
        ),
        ProvenanceEvent(
            event_id=f"prov.{handle.run_id}.completed",
            kind=ProvenanceEventKind.RUN_COMPLETED,
            task_ref=task_ref,
            run_ref=run_ref,
            authorization_ref=authorization_ref,
            metadata=common_metadata,
        ),
        ProvenanceEvent(
            event_id=f"prov.{handle.run_id}.artifact_registered",
            kind=ProvenanceEventKind.ARTIFACT_REGISTERED,
            task_ref=task_ref,
            run_ref=run_ref,
            authorization_ref=authorization_ref,
            artifact_refs=artifact_refs,
            metadata=common_metadata,
        ),
    ]


def _format_timestamp(value: datetime) -> str:
    return value.astimezone(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _slug(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "-", value).strip("-")
