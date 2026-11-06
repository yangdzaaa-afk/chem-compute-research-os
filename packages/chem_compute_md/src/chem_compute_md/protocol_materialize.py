"""MD protocol materialization for production execution.

This module materializes approved MD topology, parameter, protocol, backend,
and resource packages from research decisions and structure evidence after
final input approval gates pass.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import ClassVar

from chem_compute_core.authorization import (
    AuthorizationTicketModel,
    SideEffectLevel,
    build_compute_authorization_evidence_receipt,
    validate_authorization_ticket_for_side_effect,
)
from chem_compute_core.contracts import (
    ComputeAuthorization,
    DomainRef,
    EvidenceLevel,
    GateResult,
    GateStatus,
    Severity,
)
from chem_compute_core.file_output import PinnedOutputDirectory, publish_new_bytes
from chem_compute_core.final_input_approval import FinalInputApprovalDecision
from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_md.final_input_approval import validate_md_final_input_approval
from chem_compute_md.protocol_compile import (
    MdProtocolPreviewPackage,
    MdResourceEnvelope,
    MdTrajectoryExpectation,
    compiled_md_protocol_bytes,
    decision_bound_manifest_for_protocol,
)
from chem_compute_md.system_prepare import MdSystemPreparationPreview
from chem_compute_md.task_families import (
    MdForbiddenSideEffectError,
    MdQualificationBoundaryError,
    require_non_empty,
    require_non_empty_list,
)

MD_PROTOCOL_MATERIALIZATION_CONTRACT_VERSION = "chem_compute_md.protocol_materialization.v1"
_MD_PROTOCOL_MATERIALIZATION_ACTION = "md.input.materialize"
_MD_PLUGIN_ID = "md.default"
_MD_PROTOCOL_FILENAME = "md-protocol-preview.json"
_MINIMUM_SIDE_EFFECT_LEVEL = SideEffectLevel.P1
_PINNED_IO_BLOCKER = "pinned_output_directory_unavailable"


class MaterializedMdProtocolPackage(BaseModel):
    """Materialized MD protocol package ready for authorized execution.

    This package represents an approved MD protocol that has passed final input
    approval gates and is ready for authorized materialization and execution.
    Unlike preview packages, this contains approved topology refs, protocol refs,
    and sampling defaults that have been validated through research decision gates.
    """

    materialized_protocol_id: str
    protocol_preview_ref: str
    system_preview_ref: str
    research_decision_package_ref: str
    task_graph_ref: str
    final_input_approval_ref: str

    # Approved topology and parameter refs
    topology_ref: str
    parameter_ref: str
    coordinate_ref: str
    force_field_ref: str

    # Approved protocol settings
    ensemble: str
    temperature_k: float
    pressure_bar: float | None = None
    timestep_fs: float
    duration_ps: float

    # Approved sampling defaults (must be explicitly approved)
    sampling_strategy_ref: str
    equilibration_steps: int = Field(ge=0)
    production_steps: int = Field(ge=1)
    output_interval_steps: int = Field(ge=1)

    # Backend and resource configuration
    selected_backend: str
    runner_profile_ref: str
    resource_envelope: MdResourceEnvelope
    trajectory_expectations: tuple[MdTrajectoryExpectation, ...] = Field(min_length=1)

    # Analysis targets
    analysis_targets: tuple[str, ...] = Field(default_factory=tuple)

    # Execution control
    materialization_approved: bool = True
    execution_gated: bool = True
    requires_compute_authorization: bool = True
    runner_bypass_blocked: bool = True

    # Evidence and qualification
    evidence_level: EvidenceLevel = EvidenceLevel.DRY_RUN
    qualification_ceiling: str = "engineering_validation"

    # Source traceability
    source_refs: tuple[str, ...] = Field(default_factory=tuple)
    approval_gate_refs: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_materialized_protocol(self) -> MaterializedMdProtocolPackage:
        require_non_empty(self.materialized_protocol_id, "materialized_protocol_id")
        require_non_empty(self.protocol_preview_ref, "protocol_preview_ref")
        require_non_empty(self.system_preview_ref, "system_preview_ref")
        require_non_empty(
            self.research_decision_package_ref,
            "research_decision_package_ref",
        )
        require_non_empty(self.task_graph_ref, "task_graph_ref")
        require_non_empty(self.final_input_approval_ref, "final_input_approval_ref")

        # Validate required refs
        require_non_empty(self.topology_ref, "topology_ref")
        require_non_empty(self.parameter_ref, "parameter_ref")
        require_non_empty(self.coordinate_ref, "coordinate_ref")
        require_non_empty(self.force_field_ref, "force_field_ref")
        require_non_empty(self.sampling_strategy_ref, "sampling_strategy_ref")
        require_non_empty(self.selected_backend, "selected_backend")
        require_non_empty(self.runner_profile_ref, "runner_profile_ref")

        # Validate execution control boundaries
        if not self.materialization_approved:
            raise MdQualificationBoundaryError(
                "Materialized MD protocol must have materialization_approved=True"
            )
        if not self.execution_gated:
            raise MdForbiddenSideEffectError(
                "Materialized MD protocol must keep execution_gated=True"
            )
        if not self.requires_compute_authorization:
            raise MdForbiddenSideEffectError(
                "Materialized MD protocol must require compute authorization"
            )
        if not self.runner_bypass_blocked:
            raise MdForbiddenSideEffectError(
                "Materialized MD protocol must block direct runner bypass"
            )

        # Validate sampling parameters
        if self.production_steps <= 0:
            raise ValueError("production_steps must be positive")
        if self.output_interval_steps <= 0:
            raise ValueError("output_interval_steps must be positive")
        if self.output_interval_steps > self.production_steps:
            raise ValueError("output_interval_steps cannot exceed production_steps")

        # Validate temperature and timestep
        if self.temperature_k <= 0:
            raise ValueError("temperature_k must be positive")
        if self.timestep_fs <= 0:
            raise ValueError("timestep_fs must be positive")
        if self.duration_ps <= 0:
            raise ValueError("duration_ps must be positive")

        # Validate approval gate refs
        require_non_empty_list(list(self.approval_gate_refs), "approval_gate_refs")

        return self


class MaterializeMdProtocolRequest(BaseModel):
    """Request to materialize an approved MD protocol package."""

    request_id: str
    protocol_preview: MdProtocolPreviewPackage
    system_preview: MdSystemPreparationPreview
    final_input_approval_decision: FinalInputApprovalDecision

    # Approved sampling defaults (must be explicitly provided)
    sampling_strategy_ref: str
    equilibration_steps: int = Field(ge=0)
    production_steps: int = Field(ge=1)
    output_interval_steps: int = Field(ge=1)

    # Analysis targets
    analysis_targets: list[str] = Field(default_factory=list)

    # Source traceability
    source_refs: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_request(self) -> MaterializeMdProtocolRequest:
        require_non_empty(self.request_id, "request_id")
        require_non_empty(self.sampling_strategy_ref, "sampling_strategy_ref")

        # Validate preview readiness
        if not self.protocol_preview.materialization_preview_ready:
            raise MdQualificationBoundaryError(
                "Protocol preview must be materialization_preview_ready"
            )
        if self.protocol_preview.blockers:
            raise MdQualificationBoundaryError(
                f"Cannot materialize blocked protocol: {self.protocol_preview.blockers}"
            )

        # Validate approval decision
        if not self.final_input_approval_decision.approved:
            raise MdQualificationBoundaryError("Cannot materialize without approved decision")
        if self.final_input_approval_decision.blockers:
            raise MdQualificationBoundaryError(
                f"Cannot materialize with approval blockers: "
                f"{self.final_input_approval_decision.blockers}"
            )

        # Validate consistency
        if (
            self.protocol_preview.research_decision_package_ref
            != self.system_preview.research_decision_package_ref
        ):
            raise MdQualificationBoundaryError(
                "Protocol and system must share research_decision_package_ref"
            )
        if self.protocol_preview.task_graph_ref != self.system_preview.task_graph_ref:
            raise MdQualificationBoundaryError("Protocol and system must share task_graph_ref")

        # Validate sampling parameters
        if self.production_steps <= 0:
            raise ValueError("production_steps must be positive")
        if self.output_interval_steps <= 0:
            raise ValueError("output_interval_steps must be positive")
        if self.output_interval_steps > self.production_steps:
            raise ValueError("output_interval_steps cannot exceed production_steps")

        return self


class MdProtocolByteMaterializationRequest(BaseModel):
    """Request for one approved local write of the compiled MD protocol bytes."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    materialization_id: str = Field(min_length=1)
    protocol_preview: MdProtocolPreviewPackage
    system_preview: MdSystemPreparationPreview
    final_input_approval_decision: FinalInputApprovalDecision
    authorization: ComputeAuthorization
    workdir: Path
    authorized_workdir: Path
    runner_dispatch_requested: bool = False

    @model_validator(mode="after")
    def validate_request(self) -> MdProtocolByteMaterializationRequest:
        if not self.materialization_id.strip():
            raise ValueError("materialization_id is required")
        if not self.workdir.parts or not self.authorized_workdir.parts:
            raise ValueError("workdir and authorized_workdir are required")
        if self.runner_dispatch_requested:
            raise MdForbiddenSideEffectError(
                "MD protocol byte materialization cannot request runner dispatch"
            )
        return self


class MdProtocolMaterializationAdmission(BaseModel):
    """Side-effect-free admission result for the MD protocol byte write."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    admission_id: str
    materialization_id: str
    protocol_preview_ref: str
    workdir: Path
    gates: list[GateResult] = Field(min_length=1)
    blockers: list[str] = Field(default_factory=list)
    materialization_permitted: bool = False
    writes_files: bool = False
    creates_run_directory: bool = False
    runner_dispatch_permitted: bool = False
    remote_mutation_permitted: bool = False
    qualification_ceiling: str = "authorized_local_materialization_candidate"
    side_effect_level: str = "P1"
    evidence_level: str = "authorization_preflight"

    _REQUIRED_GATE_IDS: ClassVar[frozenset[str]] = frozenset(
        {
            "md.input_materialization.final_input_approval",
            "md.input_materialization.authorization",
            "md.input_materialization.filesystem",
        }
    )

    @model_validator(mode="after")
    def validate_admission(self) -> MdProtocolMaterializationAdmission:
        if not self.admission_id.strip() or not self.materialization_id.strip():
            raise ValueError("admission_id and materialization_id are required")
        if {gate.gate_id for gate in self.gates} != self._REQUIRED_GATE_IDS:
            raise MdQualificationBoundaryError(
                "MD materialization admission must expose the three required gates"
            )
        expected_permitted = (
            all(gate.status == GateStatus.PASS for gate in self.gates) and not self.blockers
        )
        if self.materialization_permitted != expected_permitted:
            raise MdQualificationBoundaryError(
                "MD materialization permission must mirror all gate results"
            )
        if self.materialization_permitted and self.blockers:
            raise MdQualificationBoundaryError(
                "a permitted MD materialization admission cannot retain blockers"
            )
        if self.writes_files or self.creates_run_directory:
            raise MdQualificationBoundaryError(
                "MD materialization admission must remain side-effect free"
            )
        if self.runner_dispatch_permitted or self.remote_mutation_permitted:
            raise MdQualificationBoundaryError(
                "MD materialization admission cannot permit runner or remote mutation"
            )
        if self.side_effect_level != "P1":
            raise MdQualificationBoundaryError("MD materialization admission must remain at P1")
        return self


class MdProtocolByteMaterializationReceipt(BaseModel):
    """Receipt for one authorized MD protocol file and exact local readback."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    contract_version: str = MD_PROTOCOL_MATERIALIZATION_CONTRACT_VERSION
    receipt_id: str
    materialization_id: str
    protocol_preview_ref: str
    system_preview_ref: str
    workdir: Path
    relative_path: str = _MD_PROTOCOL_FILENAME
    role: str = "md_compiled_protocol"
    content_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    byte_size: int = Field(gt=0)
    final_input_approval_ref: DomainRef
    authorization_ref: DomainRef
    authorization_receipt_ref: DomainRef
    manifest_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    final_input_gate: GateResult
    authorization_gate: GateResult
    filesystem_gate: GateResult
    readback_gate: GateResult
    authorized_at: datetime
    filesystem_materialized: bool = True
    writes_files: bool = True
    creates_run_directory: bool = False
    runner_dispatch_permitted: bool = False
    remote_mutation_permitted: bool = False
    scientific_success: bool = False
    claim_release_performed: bool = False
    capability_promotion_performed: bool = False
    qualification_ceiling: str = "authorized_local_materialization"
    evidence_level: str = "authorized_local_materialization"
    side_effect_level: str = "P1"
    artifact_store_authoritative: bool = False
    limitations: list[str] = Field(
        default_factory=lambda: [
            "Local MD protocol-byte materialization only; no MD executable was invoked.",
            "The file is bound to the approved decision-bound protocol manifest and exact readback.",
            "The receipt is not a durable artifact or provenance-store record.",
            "No runner dispatch, remote mutation, scientific qualification, claim release, or promotion occurred.",
        ]
    )

    @model_validator(mode="after")
    def validate_receipt(self) -> MdProtocolByteMaterializationReceipt:
        if self.contract_version != MD_PROTOCOL_MATERIALIZATION_CONTRACT_VERSION:
            raise ValueError("MD materialization contract version mismatch")
        if not self.receipt_id.strip() or not self.materialization_id.strip():
            raise ValueError("receipt_id and materialization_id are required")
        if not self.protocol_preview_ref.strip() or not self.system_preview_ref.strip():
            raise ValueError("preview refs are required")
        if not self.workdir.is_absolute():
            raise ValueError("materialized workdir must be absolute")
        if self.relative_path != _MD_PROTOCOL_FILENAME:
            raise ValueError("MD materialization filename is fixed")
        if not self.role.strip():
            raise ValueError("materialized file role is required")
        if self.final_input_approval_ref.ref_type != "final_input_approval":
            raise ValueError("final_input_approval_ref must be a final_input_approval ref")
        if self.authorization_ref.ref_type != "compute_authorization":
            raise ValueError("authorization_ref must be a compute_authorization ref")
        if self.authorization_receipt_ref.ref_type != "authorization_receipt":
            raise ValueError("authorization_receipt_ref must be an authorization_receipt ref")
        for gate_name, gate in (
            ("final-input", self.final_input_gate),
            ("authorization", self.authorization_gate),
            ("filesystem", self.filesystem_gate),
            ("readback", self.readback_gate),
        ):
            if gate.status != GateStatus.PASS:
                raise MdQualificationBoundaryError(
                    f"a materialization receipt requires a passing {gate_name} gate"
                )
        if not self.filesystem_materialized or not self.writes_files:
            raise MdQualificationBoundaryError(
                "a materialization receipt must record the completed local write"
            )
        if (
            self.creates_run_directory
            or self.runner_dispatch_permitted
            or self.remote_mutation_permitted
            or self.scientific_success
            or self.claim_release_performed
            or self.capability_promotion_performed
            or self.artifact_store_authoritative
        ):
            raise MdQualificationBoundaryError(
                "MD materialization receipt cannot claim execution or release outcomes"
            )
        return self


def build_md_protocol_byte_materialization_admission(
    request: MdProtocolByteMaterializationRequest,
    *,
    now: datetime | None = None,
) -> MdProtocolMaterializationAdmission:
    """Evaluate MD byte-materialization gates without writing a file."""

    checked_request = MdProtocolByteMaterializationRequest.model_validate(
        request.model_dump(mode="python")
    )
    final_input_gate = validate_md_final_input_approval(
        checked_request.system_preview,
        checked_request.protocol_preview,
        checked_request.final_input_approval_decision,
    ).model_copy(update={"gate_id": "md.input_materialization.final_input_approval"})
    authorization_gate = _authorization_gate(
        checked_request.authorization,
        checked_request.protocol_preview,
        now=now,
    )
    filesystem_gate = _filesystem_gate(checked_request)
    gates = [final_input_gate, authorization_gate, filesystem_gate]
    blockers = list(dict.fromkeys(blocker for gate in gates for blocker in gate.blockers))
    permitted = all(gate.status == GateStatus.PASS for gate in gates) and not blockers
    return MdProtocolMaterializationAdmission(
        admission_id=(
            f"md-protocol-byte-materialization-admission.{checked_request.materialization_id}"
        ),
        materialization_id=checked_request.materialization_id,
        protocol_preview_ref=checked_request.protocol_preview.protocol_preview_id,
        workdir=_absolute_without_resolving(checked_request.workdir),
        gates=gates,
        blockers=blockers,
        materialization_permitted=permitted,
    )


def materialize_md_protocol_bytes(
    request: MdProtocolByteMaterializationRequest,
    *,
    clock: Callable[[], datetime] | None = None,
) -> MdProtocolByteMaterializationReceipt:
    """Write and read back one approved MD protocol file in an authorized directory.

    The destination directory must already exist and be exactly the declared
    authorized directory. The fixed file name is published exclusively, so a
    pre-existing file or a concurrent publisher is refused without replacement.
    """

    checked_request = MdProtocolByteMaterializationRequest.model_validate(
        request.model_dump(mode="python")
    )
    current_time = clock or (lambda: datetime.now(UTC))
    last_time: datetime | None = None

    def sample_time() -> datetime:
        nonlocal last_time
        value = current_time()
        if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
            raise MdQualificationBoundaryError(
                "MD materialization clock requires an aware datetime"
            )
        value = value.astimezone(UTC)
        if last_time is not None and value < last_time:
            raise MdQualificationBoundaryError("MD materialization clock moved backwards")
        last_time = value
        return value

    admission_time = sample_time()
    admission = build_md_protocol_byte_materialization_admission(
        checked_request,
        now=admission_time,
    )
    if not admission.materialization_permitted:
        raise MdQualificationBoundaryError(
            "MD protocol byte materialization denied: " + ", ".join(admission.blockers)
        )

    try:
        protocol_bytes = compiled_md_protocol_bytes(
            checked_request.system_preview,
            checked_request.protocol_preview,
        )
        expected_manifest = decision_bound_manifest_for_protocol(
            checked_request.system_preview,
            checked_request.protocol_preview,
        )
    except (TypeError, ValueError) as exc:
        raise MdQualificationBoundaryError(
            "MD decision-bound protocol bytes could not be recomputed"
        ) from exc
    manifest_file = next(
        (item for item in expected_manifest.files if item.relative_path == _MD_PROTOCOL_FILENAME),
        None,
    )
    if manifest_file is None:
        raise MdQualificationBoundaryError("MD protocol byte binding is missing")
    actual_sha256 = sha256(protocol_bytes).hexdigest()
    if (
        len(protocol_bytes) != manifest_file.byte_length
        or actual_sha256 != manifest_file.content_sha256
    ):
        raise MdQualificationBoundaryError("MD protocol byte binding changed before write")

    target = _absolute_without_resolving(checked_request.workdir)
    authorization_checks: list[tuple[GateResult, datetime]] = []
    staged_identity: tuple[int, ...] | None = None

    def authorize_current() -> tuple[GateResult, datetime]:
        checked_at = sample_time()
        gate = _authorization_gate(
            checked_request.authorization,
            checked_request.protocol_preview,
            now=checked_at,
        )
        if gate.status != GateStatus.PASS:
            raise MdQualificationBoundaryError(
                "MD protocol byte materialization authorization failed: " + ", ".join(gate.blockers)
            )
        return gate, checked_at

    def revalidate_before_publish(_staging_name: str, identity: tuple[int, ...]) -> None:
        nonlocal staged_identity
        directory.verify()
        authorization_checks.append(authorize_current())
        staged_identity = identity

    try:
        with PinnedOutputDirectory(target) as directory:
            directory.verify()
            authorize_current()
            written = publish_new_bytes(
                Path(_MD_PROTOCOL_FILENAME),
                protocol_bytes,
                parent_fd=directory.fd,
                on_staged=revalidate_before_publish,
            )
            readback, readback_identity = directory.read_bytes(
                _MD_PROTOCOL_FILENAME,
                max_bytes=len(protocol_bytes),
            )
            directory.verify()
    except FileExistsError as exc:
        raise MdQualificationBoundaryError("materialization_target_exists") from exc
    except MdQualificationBoundaryError:
        raise
    except (NotImplementedError, OSError, ValueError) as exc:
        raise MdQualificationBoundaryError(
            f"MD protocol materialization filesystem failure: {exc}"
        ) from exc

    readback_sha256 = sha256(readback).hexdigest()
    if written != len(protocol_bytes) or len(readback) != len(protocol_bytes):
        raise MdQualificationBoundaryError("MD protocol materialization byte length mismatch")
    if (
        readback_sha256 != actual_sha256
        or readback != protocol_bytes
        or not authorization_checks
        or staged_identity is None
        or readback_identity[:2] != staged_identity[:2]
    ):
        raise MdQualificationBoundaryError("MD protocol materialization readback mismatch")

    final_input_gate, _initial_authorization_gate, filesystem_gate = admission.gates
    authorization_gate, authorized_at = authorization_checks[-1]
    authorization_receipt = build_compute_authorization_evidence_receipt(
        checked_request.authorization,
        gate=authorization_gate,
        action=_MD_PROTOCOL_MATERIALIZATION_ACTION,
        target_environment="local",
        authoritative_refs=[
            checked_request.materialization_id,
            checked_request.protocol_preview.protocol_preview_id,
            checked_request.final_input_approval_decision.approval_id,
        ],
        runner_profile_ref=checked_request.protocol_preview.resource_envelope.runner_profile_ref,
        command=_MD_PROTOCOL_MATERIALIZATION_ACTION,
        requested_resources={"storage_bytes": len(protocol_bytes)},
        now=authorized_at,
    )
    readback_gate = GateResult(
        gate_id="md.input_materialization.readback",
        status=GateStatus.PASS,
        severity=Severity.INFO,
        message="The MD protocol bytes were read back exactly after publication.",
        evidence_refs=[
            checked_request.protocol_preview.protocol_preview_id,
            f"sha256:{readback_sha256}",
        ],
        blockers=[],
        recommendations=[],
    )
    return MdProtocolByteMaterializationReceipt(
        receipt_id=f"md-protocol-byte-materialization.{checked_request.materialization_id}",
        materialization_id=checked_request.materialization_id,
        protocol_preview_ref=checked_request.protocol_preview.protocol_preview_id,
        system_preview_ref=checked_request.system_preview.preview_id,
        workdir=target,
        content_sha256=readback_sha256,
        byte_size=len(readback),
        final_input_approval_ref=checked_request.final_input_approval_decision.ref(),
        authorization_ref=checked_request.authorization.ref(),
        authorization_receipt_ref=authorization_receipt.ref(),
        manifest_sha256=expected_manifest.manifest_sha256,
        final_input_gate=final_input_gate,
        authorization_gate=authorization_gate,
        filesystem_gate=filesystem_gate,
        readback_gate=readback_gate,
        authorized_at=authorized_at,
    )


def _authorization_gate(
    authorization: ComputeAuthorization,
    protocol_preview: MdProtocolPreviewPackage,
    *,
    now: datetime | None,
) -> GateResult:
    blockers: list[str] = []
    action = _MD_PROTOCOL_MATERIALIZATION_ACTION
    runner_profile_ref = protocol_preview.resource_envelope.runner_profile_ref
    if authorization.authorization_ticket_ref is None:
        blockers.append("missing_authorization_ticket")
    elif authorization.authorization_ticket_ref != authorization.authorization_id:
        blockers.append("authorization_ticket_projection_mismatch")
    if authorization.approval_decision_ref is None:
        blockers.append("missing_approval_decision_ref")
    if action not in authorization.allowed_actions:
        blockers.append("action_not_authorized")
    if action not in authorization.allowed_commands:
        blockers.append("command_not_authorized")
    if _MD_PLUGIN_ID not in authorization.allowed_plugins:
        blockers.append("plugin_not_authorized")
    if authorization.target_environment != "local":
        blockers.append("target_environment_not_authorized")
    if runner_profile_ref not in authorization.allowed_runner_profiles:
        blockers.append("runner_profile_not_authorized")
    if authorization.side_effect_level is None:
        blockers.append("missing_side_effect_level")
    else:
        try:
            level = SideEffectLevel(authorization.side_effect_level)
        except ValueError:
            blockers.append("invalid_side_effect_level")
        else:
            order = {item: index for index, item in enumerate(SideEffectLevel)}
            if order[level] < order[_MINIMUM_SIDE_EFFECT_LEVEL]:
                blockers.append("authorization_side_effect_level_insufficient")
    if not authorization.stop_conditions:
        blockers.append("missing_stop_conditions")

    ticket: AuthorizationTicketModel | None = None
    if (
        not blockers
        and authorization.authorization_ticket_ref is not None
        and authorization.approval_decision_ref is not None
        and authorization.side_effect_level is not None
    ):
        try:
            ticket = AuthorizationTicketModel(
                authorization_ticket_id=authorization.authorization_ticket_ref,
                approval_decision_ref=authorization.approval_decision_ref,
                side_effect_level=SideEffectLevel(authorization.side_effect_level),
                allowed_actions=list(authorization.allowed_actions),
                runner_profile_refs=list(authorization.allowed_runner_profiles),
                allowed_commands=list(authorization.allowed_commands),
                resource_limits={
                    "storage_bytes": int(authorization.max_storage_gb * 1024**3),
                    "max_walltime_minutes": authorization.max_walltime_minutes,
                    "max_nodes": authorization.max_nodes,
                    "max_cpus": authorization.max_cpus,
                    "max_gpus": authorization.max_gpus,
                    "max_storage_gb": authorization.max_storage_gb,
                },
                target_environment=authorization.target_environment,
                stop_conditions=list(authorization.stop_conditions),
                expires_at=authorization.expires_at,
            )
        except (TypeError, ValueError):
            blockers.append("invalid_authorization_ticket_projection")

    if ticket is not None:
        bound_file = next(
            (
                item
                for item in (
                    protocol_preview.decision_bound_input_manifest.files
                    if protocol_preview.decision_bound_input_manifest is not None
                    else ()
                )
                if item.relative_path == _MD_PROTOCOL_FILENAME
            ),
            None,
        )
        ticket_gate = validate_authorization_ticket_for_side_effect(
            ticket,
            action=action,
            target_environment="local",
            operator=authorization.operator,
            purpose=authorization.purpose,
            runner_profile_ref=runner_profile_ref,
            command=action,
            requested_resources={
                "storage_bytes": bound_file.byte_length if bound_file is not None else 0
            },
            now=now,
        )
        blockers.extend(ticket_gate.blockers)
        evidence_refs = ticket_gate.evidence_refs
    else:
        evidence_refs = [authorization.authorization_id]
    blockers = list(dict.fromkeys(blockers))
    return GateResult(
        gate_id="md.input_materialization.authorization",
        status=GateStatus.PASS if not blockers else GateStatus.FAIL,
        severity=Severity.INFO if not blockers else Severity.HIGH,
        message=(
            "Ticket-backed local MD protocol materialization authorization passed."
            if not blockers
            else "Ticket-backed local MD protocol materialization authorization failed."
        ),
        evidence_refs=list(dict.fromkeys([*evidence_refs, authorization.authorization_id])),
        blockers=blockers,
        recommendations=[] if not blockers else ["resolve_authorization_gate"],
    )


def _filesystem_gate(request: MdProtocolByteMaterializationRequest) -> GateResult:
    blockers: list[str] = []
    if not request.workdir.is_absolute() or not request.authorized_workdir.is_absolute():
        blockers.append("workdir_must_be_absolute")
    else:
        workdir = _absolute_without_resolving(request.workdir)
        authorized = _absolute_without_resolving(request.authorized_workdir)
        if workdir != authorized:
            blockers.append("workdir_not_authorized")
        if workdir.is_symlink():
            blockers.append("authorized_workdir_symlinked")
        if not workdir.exists() or not workdir.is_dir():
            blockers.append("authorized_workdir_unavailable")
        if any(parent.is_symlink() for parent in (workdir, *workdir.parents)):
            blockers.append("authorized_workdir_parent_symlinked")
        target = workdir / _MD_PROTOCOL_FILENAME
        if target.exists() or target.is_symlink():
            blockers.append("materialization_target_exists")
    blockers = list(dict.fromkeys(blockers))
    return GateResult(
        gate_id="md.input_materialization.filesystem",
        status=GateStatus.PASS if not blockers else GateStatus.BLOCKED,
        severity=Severity.INFO if not blockers else Severity.HIGH,
        message=(
            "The declared MD protocol directory is bounded and available for one exclusive write."
            if not blockers
            else "The MD protocol directory or fixed file is outside the authorized boundary."
        ),
        evidence_refs=[str(_absolute_without_resolving(request.authorized_workdir))],
        blockers=blockers,
        recommendations=[] if not blockers else ["use a fresh authorized local directory"],
    )


def _absolute_without_resolving(path: Path) -> Path:
    return Path(os.path.abspath(os.fspath(path.expanduser())))


def _utc_timestamp(value: datetime | None) -> datetime:
    timestamp = value or datetime.now(UTC)
    if timestamp.tzinfo is None:
        return timestamp.replace(tzinfo=UTC)
    return timestamp.astimezone(UTC)


def materialize_md_protocol(
    request: MaterializeMdProtocolRequest,
) -> MaterializedMdProtocolPackage:
    """Materialize an approved MD protocol package for production execution.

    This function creates a production-ready MD protocol package that has passed
    final input approval gates. The materialized package contains approved
    topology refs, protocol refs, and sampling defaults.

    Args:
        request: Materialization request with approved protocol preview,
                system preview, final input approval decision, and sampling defaults.

    Returns:
        Materialized MD protocol package ready for authorized execution.

    Raises:
        MdQualificationBoundaryError: If approval is missing, blockers exist,
                                     or required refs are missing.
        MdForbiddenSideEffectError: If execution control boundaries are violated.
        ValueError: If sampling parameters are invalid.
    """
    protocol_preview = request.protocol_preview
    system_preview = request.system_preview
    approval_decision = request.final_input_approval_decision

    # Extract topology and parameter refs from system preview
    topology_ref = _extract_topology_ref(system_preview)
    parameter_ref = _extract_parameter_ref(system_preview)
    coordinate_ref = system_preview.coordinate_set_ref

    # Extract approval gate refs
    approval_gate_refs = _extract_approval_gate_refs(approval_decision)

    # Build materialized protocol package
    return MaterializedMdProtocolPackage(
        materialized_protocol_id=f"{request.request_id}.materialized",
        protocol_preview_ref=protocol_preview.protocol_preview_id,
        system_preview_ref=system_preview.preview_id,
        research_decision_package_ref=protocol_preview.research_decision_package_ref,
        task_graph_ref=protocol_preview.task_graph_ref,
        final_input_approval_ref=approval_decision.approval_id,
        topology_ref=topology_ref,
        parameter_ref=parameter_ref,
        coordinate_ref=coordinate_ref,
        force_field_ref=protocol_preview.force_field_ref,
        ensemble=protocol_preview.ensemble,
        temperature_k=protocol_preview.temperature_k,
        pressure_bar=protocol_preview.pressure_bar,
        timestep_fs=protocol_preview.timestep_fs,
        duration_ps=protocol_preview.duration_ps,
        sampling_strategy_ref=request.sampling_strategy_ref,
        equilibration_steps=request.equilibration_steps,
        production_steps=request.production_steps,
        output_interval_steps=request.output_interval_steps,
        selected_backend=protocol_preview.selected_backend or "unknown",
        runner_profile_ref=protocol_preview.resource_envelope.runner_profile_ref,
        resource_envelope=protocol_preview.resource_envelope,
        trajectory_expectations=tuple(protocol_preview.trajectory_expectations),
        analysis_targets=tuple(request.analysis_targets),
        source_refs=tuple(request.source_refs),
        approval_gate_refs=tuple(approval_gate_refs),
    )


def _extract_topology_ref(system_preview: MdSystemPreparationPreview) -> str:
    """Extract topology ref from system preview."""
    if not system_preview.topology_asset_refs:
        raise MdQualificationBoundaryError("System preview must have topology_asset_refs")
    # Use first topology asset ref as primary topology ref
    return system_preview.topology_asset_refs[0]


def _extract_parameter_ref(system_preview: MdSystemPreparationPreview) -> str:
    """Extract parameter ref from system preview."""
    # Use force field ref as parameter ref
    return system_preview.force_field_ref


def _extract_approval_gate_refs(
    approval_decision: FinalInputApprovalDecision,
) -> list[str]:
    """Extract approval gate refs from approval decision."""
    gate_refs = []

    # Add final input approval gate ref
    gate_refs.append(f"final_input_approval.{approval_decision.approval_id}")

    # Add any additional gate refs from approval request
    if hasattr(approval_decision.request, "validation_receipt_refs"):
        gate_refs.extend(approval_decision.request.validation_receipt_refs)

    return gate_refs


__all__ = [
    "MD_PROTOCOL_MATERIALIZATION_CONTRACT_VERSION",
    "MaterializeMdProtocolRequest",
    "MaterializedMdProtocolPackage",
    "MdProtocolByteMaterializationReceipt",
    "MdProtocolByteMaterializationRequest",
    "MdProtocolMaterializationAdmission",
    "build_md_protocol_byte_materialization_admission",
    "materialize_md_protocol",
    "materialize_md_protocol_bytes",
]
