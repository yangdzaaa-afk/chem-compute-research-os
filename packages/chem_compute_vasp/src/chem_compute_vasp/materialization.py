from __future__ import annotations

import json
import os
import shutil
import stat
import tempfile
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
    MaterializedInputBundle,
    MaterializedInputFile,
    Severity,
)
from chem_compute_core.final_input_approval import FinalInputApprovalDecision
from chem_compute_core.submission_gate import (
    SubmissionHashBinding,
    SubmissionInputManifest,
    TrustedSubmissionReadback,
)
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from chem_compute_vasp.final_input_approval import validate_vasp_final_input_approval
from chem_compute_vasp.incar_annotations import annotation_is_incomplete
from chem_compute_vasp.input_compile import (
    VaspInputRenderingReceipt,
    VaspPotcarPolicyManifest,
)
from chem_compute_vasp.task_families import QualificationBoundaryError

VASP_FINAL_INPUT_MATERIALIZATION_CONTRACT_VERSION = (
    "chem_compute_vasp.final_input_materialization.v1"
)
IMMUTABLE_VASP_STAGING_CONTRACT_VERSION = "chem_compute_vasp.immutable_staging.v1"

_MATERIALIZATION_ACTION = "vasp.input.materialize"
_VASP_PLUGIN_ID = "vasp.default"
_RENDERED_FILE_ORDER = ("POSCAR", "INCAR", "KPOINTS", "POTCAR.manifest.json")
_FILE_ORDER = (*_RENDERED_FILE_ORDER, "POTCAR")
_FILE_SET = frozenset(_FILE_ORDER)
_STAGING_PREFIX = ".authorized-vasp-input.staging-"
_MINIMUM_SIDE_EFFECT_LEVEL = SideEffectLevel.P1
_MANIFEST_CONTENT_MODE = "digest_bound_not_embedded"


class VaspFinalInputMaterializationRequest(BaseModel):
    """Inputs required to perform one bounded, local VASP materialization."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    materialization_id: str = Field(min_length=1)
    rendered_input: VaspInputRenderingReceipt
    final_input_approval: FinalInputApprovalDecision | None = None
    potcar_policy_gate: GateResult
    potcar_source_files: list[Path] = Field(min_length=1)
    authorization: ComputeAuthorization
    workdir: Path
    authorized_workdir: Path
    runner_dispatch_requested: bool = False

    @model_validator(mode="after")
    def validate_request(self) -> VaspFinalInputMaterializationRequest:
        if not self.materialization_id.strip():
            raise ValueError("materialization_id is required")
        if not self.workdir.parts:
            raise ValueError("workdir is required")
        if not self.authorized_workdir.parts:
            raise ValueError("authorized_workdir is required")
        return self


class VaspMaterializedInputFile(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    relative_path: str
    absolute_path: Path
    role: str
    content_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    byte_size: int = Field(ge=1)

    @model_validator(mode="after")
    def validate_file_record(self) -> VaspMaterializedInputFile:
        if not self.relative_path.strip():
            raise ValueError("relative_path is required")
        if not self.role.strip():
            raise ValueError("role is required")
        if not self.absolute_path.is_absolute():
            raise ValueError("absolute_path must be absolute")
        return self


class ImmutableVaspStagingReceipt(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    contract_version: str = IMMUTABLE_VASP_STAGING_CONTRACT_VERSION
    receipt_id: str
    source_ref: DomainRef
    staged_ref: DomainRef
    staged_locator: Path
    manifest: SubmissionInputManifest
    readback: TrustedSubmissionReadback
    overwrite_allowed: bool = False
    reusable: bool = False
    production_isolation_verified: bool = False

    @model_validator(mode="after")
    def validate_receipt(self) -> ImmutableVaspStagingReceipt:
        if self.contract_version != IMMUTABLE_VASP_STAGING_CONTRACT_VERSION:
            raise ValueError("immutable VASP staging contract version mismatch")
        if not self.staged_locator.is_absolute():
            raise ValueError("immutable VASP staging locator must be absolute")
        if self.staged_ref.ref_type != "immutable_vasp_staging":
            raise ValueError("immutable VASP staging ref type mismatch")
        if self.staged_ref.ref_id != self.receipt_id:
            raise ValueError("immutable VASP staging ref id mismatch")
        if self.readback.manifest != self.manifest:
            raise ValueError("immutable VASP staging readback manifest mismatch")
        if self.manifest.namespace != self.staged_locator.name:
            raise ValueError("immutable VASP staging namespace mismatch")
        if self.overwrite_allowed or self.reusable or self.readback.overwrite_allowed:
            raise ValueError("immutable VASP staging cannot permit overwrite or reuse")
        if self.production_isolation_verified or self.readback.production_isolation_verified:
            raise ValueError("local immutable VASP staging cannot claim production isolation")
        return self


class ImmutableVaspStagingService:
    """Local content-addressed staging candidate with trusted readback."""

    def __init__(
        self,
        *,
        staging_root: Path,
        expected_source_manifest: SubmissionInputManifest,
        authorization_ref: str,
        runner_profile_ref: str,
        service_identity: str,
        caller_identity: str,
        scheduler_identity: str,
        isolation_authority_ref: DomainRef,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._staging_root = _absolute_without_resolving(staging_root)
        self._expected_source_manifest = SubmissionInputManifest.model_validate(
            expected_source_manifest.model_dump(mode="python")
        )
        _validate_submission_manifest_labels(self._expected_source_manifest)
        self._authorization_ref = _required_text(
            authorization_ref,
            field="authorization_ref",
        )
        self._runner_profile_ref = _required_text(
            runner_profile_ref,
            field="runner_profile_ref",
        )
        self._service_identity = _required_text(
            service_identity,
            field="service_identity",
        )
        self._caller_identity = _required_text(
            caller_identity,
            field="caller_identity",
        )
        self._scheduler_identity = _required_text(
            scheduler_identity,
            field="scheduler_identity",
        )
        if (
            len(
                {
                    self._service_identity,
                    self._caller_identity,
                    self._scheduler_identity,
                }
            )
            != 3
        ):
            raise ValueError("immutable VASP staging identities must be distinct")
        self._isolation_authority_ref = DomainRef.model_validate(
            isolation_authority_ref.model_dump(mode="python")
        )
        if self._isolation_authority_ref.ref_type != "staging_isolation_authority":
            raise ValueError("staging isolation authority ref type mismatch")
        self._clock = clock or (lambda: datetime.now(UTC))
        self._namespace = _immutable_staging_namespace(
            self._expected_source_manifest,
            authorization_ref=self._authorization_ref,
            runner_profile_ref=self._runner_profile_ref,
        )
        self._expected_staged_manifest = SubmissionInputManifest.issue(
            namespace=self._namespace,
            files=self._expected_source_manifest.files,
            structure_sha256=self._expected_source_manifest.structure_sha256,
            script_sha256=self._expected_source_manifest.script_sha256,
            restart_sha256=self._expected_source_manifest.restart_sha256,
        )

    @property
    def expected_staged_manifest(self) -> SubmissionInputManifest:
        return self._expected_staged_manifest

    def read_local(
        self,
        *,
        source_locator: Path,
        source_ref: DomainRef,
    ) -> TrustedSubmissionReadback:
        DomainRef.model_validate(source_ref.model_dump(mode="python"))
        source = _absolute_without_resolving(source_locator)
        manifest = _read_submission_manifest(
            source,
            expected=self._expected_source_manifest,
            mismatch_prefix="source",
        )
        return TrustedSubmissionReadback.issue(
            manifest=manifest,
            authorization_ref=self._authorization_ref,
            runner_profile_ref=self._runner_profile_ref,
            service_identity=self._service_identity,
            caller_identity=self._caller_identity,
            scheduler_identity=self._scheduler_identity,
            isolation_authority_ref=self._isolation_authority_ref,
            read_at=_utc_timestamp(self._clock()),
            content_addressed=False,
            immutable=False,
            path_safety_verified=True,
            overwrite_allowed=True,
            production_isolation_verified=False,
        )

    def stage(
        self,
        *,
        source_locator: Path,
        source_ref: DomainRef,
    ) -> ImmutableVaspStagingReceipt:
        checked_source_ref = DomainRef.model_validate(source_ref.model_dump(mode="python"))
        source = _absolute_without_resolving(source_locator)
        _assert_safe_existing_directory(source)
        source_manifest = _read_submission_manifest(
            source,
            expected=self._expected_source_manifest,
            mismatch_prefix="source",
        )
        if source_manifest != self._expected_source_manifest:
            raise QualificationBoundaryError("source_manifest_mismatch")

        _prepare_safe_directory(self._staging_root)
        target = self._staging_root / self._namespace
        created = False
        try:
            target.mkdir(mode=0o700, exist_ok=False)
            created = True
            _assert_safe_existing_directory(target)
            for binding in self._expected_source_manifest.files:
                source_path = source / binding.label
                data = _read_safe_file(
                    source_path,
                    expected_sha256=binding.sha256,
                    mismatch_prefix="source",
                )
                destination = target / binding.label
                with destination.open("xb") as handle:
                    handle.write(data)
                    handle.flush()
                    os.fsync(handle.fileno())
            readback = self.readback(staged_locator=target)
        except FileExistsError as exc:
            raise QualificationBoundaryError("staging_namespace_exists") from exc
        except QualificationBoundaryError:
            if created:
                shutil.rmtree(target, ignore_errors=True)
            raise
        except OSError as exc:
            if created:
                shutil.rmtree(target, ignore_errors=True)
            raise QualificationBoundaryError(
                f"immutable VASP staging filesystem failure: {exc}"
            ) from exc

        receipt_digest = sha256(
            (
                f"{checked_source_ref.ref_type}:{checked_source_ref.ref_id}:"
                f"{readback.content_sha256}"
            ).encode()
        ).hexdigest()
        receipt_id = f"immutable-vasp-staging.{receipt_digest}"
        return ImmutableVaspStagingReceipt(
            receipt_id=receipt_id,
            source_ref=checked_source_ref,
            staged_ref=DomainRef(
                ref_id=receipt_id,
                ref_type="immutable_vasp_staging",
            ),
            staged_locator=target,
            manifest=readback.manifest,
            readback=readback,
        )

    def readback(self, *, staged_locator: Path) -> TrustedSubmissionReadback:
        target = _absolute_without_resolving(staged_locator)
        expected_target = self._staging_root / self._namespace
        if target != expected_target:
            raise QualificationBoundaryError("staging_locator_mismatch")
        _assert_safe_existing_directory(target)
        manifest = _read_submission_manifest(
            target,
            expected=self._expected_staged_manifest,
            mismatch_prefix="staged",
        )
        return TrustedSubmissionReadback.issue(
            manifest=manifest,
            authorization_ref=self._authorization_ref,
            runner_profile_ref=self._runner_profile_ref,
            service_identity=self._service_identity,
            caller_identity=self._caller_identity,
            scheduler_identity=self._scheduler_identity,
            isolation_authority_ref=self._isolation_authority_ref,
            read_at=_utc_timestamp(self._clock()),
            content_addressed=True,
            immutable=True,
            path_safety_verified=True,
            overwrite_allowed=False,
            production_isolation_verified=False,
        )


class VaspFinalInputMaterializationAdmission(BaseModel):
    """Pure gate result; constructing it never touches the filesystem."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    admission_id: str
    materialization_id: str
    rendered_input_ref: str
    workdir: Path
    gates: list[GateResult] = Field(min_length=1)
    blockers: list[str] = Field(default_factory=list)
    next_actions: list[str] = Field(default_factory=list)
    materialization_permitted: bool = False
    filesystem_materialized: bool = False
    writes_files: bool = False
    creates_run_directory: bool = False
    final_input_approved: bool = False
    potcar_content_rendered: bool = False
    runner_dispatch_permitted: bool = False
    remote_mutation_permitted: bool = False
    qualification_ceiling: str = "authorized_local_materialization_candidate"
    side_effect_level: str = "P1"
    evidence_level: str = "authorization_preflight"

    _REQUIRED_GATE_IDS: ClassVar[frozenset[str]] = frozenset(
        {
            "vasp.input_materialization.final_input_approval",
            "vasp.input_materialization.potcar_policy",
            "vasp.input_materialization.authorization",
            "vasp.input_materialization.filesystem",
        }
    )

    @model_validator(mode="after")
    def validate_admission(self) -> VaspFinalInputMaterializationAdmission:
        if not self.admission_id.strip() or not self.materialization_id.strip():
            raise ValueError("admission_id and materialization_id are required")
        gate_ids = {gate.gate_id for gate in self.gates}
        if gate_ids != self._REQUIRED_GATE_IDS:
            raise QualificationBoundaryError(
                "VASP materialization admission must expose the four required gates"
            )
        expected_permitted = (
            all(gate.status == GateStatus.PASS for gate in self.gates) and not self.blockers
        )
        if self.materialization_permitted != expected_permitted:
            raise QualificationBoundaryError(
                "VASP materialization permission must mirror all gate results"
            )
        if self.materialization_permitted and self.blockers:
            raise QualificationBoundaryError(
                "a permitted VASP materialization admission cannot retain blockers"
            )
        if self.filesystem_materialized or self.writes_files or self.creates_run_directory:
            raise QualificationBoundaryError(
                "VASP materialization admission must remain side-effect free"
            )
        if self.final_input_approved or self.potcar_content_rendered:
            raise QualificationBoundaryError(
                "VASP materialization admission cannot claim final input or POTCAR completion"
            )
        if self.runner_dispatch_permitted or self.remote_mutation_permitted:
            raise QualificationBoundaryError(
                "VASP materialization admission cannot permit runner or remote mutation"
            )
        if self.side_effect_level != "P1":
            raise QualificationBoundaryError("VASP materialization admission must remain at P1")
        return self


class VaspFinalInputMaterializationReceipt(BaseModel):
    """Local write receipt with hashes, but without durable artifact authority."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    contract_version: str = VASP_FINAL_INPUT_MATERIALIZATION_CONTRACT_VERSION
    receipt_id: str
    materialization_id: str
    task_id: str
    workdir: Path
    rendered_input_ref: str
    final_input_approval_ref: DomainRef
    potcar_policy_ref: str
    potcar_content_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    potcar_byte_length: int = Field(gt=0)
    authorization_ref: DomainRef
    authorization_receipt_ref: DomainRef
    files: list[VaspMaterializedInputFile] = Field(min_length=1)
    materialized_input_bundle: MaterializedInputBundle
    final_input_gate: GateResult
    potcar_policy_gate: GateResult
    authorization_gate: GateResult
    filesystem_authorization_gate: GateResult
    authorized_at: datetime
    filesystem_materialized: bool = True
    writes_files: bool = True
    creates_run_directory: bool = True
    final_input_approved: bool = True
    potcar_content_rendered: bool = True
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
            "Local filesystem materialization only; no VASP executable was invoked.",
            "POTCAR bytes were copied only after ordered policy hash checks and verified by readback.",
            "The receipt is not a durable artifact or provenance-store record.",
            "No runner dispatch, remote mutation, scientific qualification, claim release, or promotion occurred.",
        ]
    )

    @model_validator(mode="after")
    def validate_receipt(self) -> VaspFinalInputMaterializationReceipt:
        if self.contract_version != VASP_FINAL_INPUT_MATERIALIZATION_CONTRACT_VERSION:
            raise ValueError("VASP materialization contract version mismatch")
        if not self.receipt_id.strip() or not self.materialization_id.strip():
            raise ValueError("receipt_id and materialization_id are required")
        if not self.workdir.is_absolute():
            raise ValueError("materialized workdir must be absolute")
        if self.final_input_approval_ref.ref_type != "final_input_approval":
            raise ValueError("final_input_approval_ref must be a final_input_approval ref")
        if self.authorization_ref.ref_type != "compute_authorization":
            raise ValueError("authorization_ref must be a compute_authorization ref")
        if self.authorization_receipt_ref.ref_type != "authorization_receipt":
            raise ValueError("authorization_receipt_ref must be an authorization_receipt ref")
        if {item.relative_path for item in self.files} != _FILE_SET:
            raise QualificationBoundaryError(
                "VASP materialization receipt must contain exactly the four rendered files and POTCAR"
            )
        if [item.relative_path for item in self.materialized_input_bundle.file_manifest] != list(
            _FILE_ORDER
        ):
            raise QualificationBoundaryError(
                "VASP rendered-file bundle manifest must use the canonical file order"
            )
        if self.materialized_input_bundle.workdir != self.workdir:
            raise ValueError("materialized bundle workdir must match receipt workdir")
        if self.materialized_input_bundle.artifact_refs:
            raise QualificationBoundaryError(
                "local materialization must not claim durable artifact refs"
            )
        for item in self.files:
            expected_path = self.workdir / item.relative_path
            if item.absolute_path != expected_path:
                raise ValueError("materialized file path does not match workdir")
        if self.final_input_gate.status != GateStatus.PASS:
            raise QualificationBoundaryError(
                "a materialization receipt requires a passing final-input gate"
            )
        if self.potcar_policy_gate.status != GateStatus.PASS:
            raise QualificationBoundaryError(
                "a materialization receipt requires a passing POTCAR policy gate"
            )
        if self.authorization_gate.status != GateStatus.PASS:
            raise QualificationBoundaryError(
                "a materialization receipt requires a passing authorization gate"
            )
        if self.filesystem_authorization_gate.status != GateStatus.PASS:
            raise QualificationBoundaryError(
                "a materialization receipt requires a passing filesystem gate"
            )
        if not self.filesystem_materialized or not self.writes_files:
            raise QualificationBoundaryError(
                "a materialization receipt must record the completed local write"
            )
        if not self.final_input_approved or not self.potcar_content_rendered:
            raise QualificationBoundaryError(
                "materialization receipt boundary flags are inconsistent"
            )
        if self.runner_dispatch_permitted or self.remote_mutation_permitted:
            raise QualificationBoundaryError(
                "materialization receipt cannot permit runner or remote mutation"
            )
        if (
            self.scientific_success
            or self.claim_release_performed
            or self.capability_promotion_performed
        ):
            raise QualificationBoundaryError(
                "materialization receipt cannot claim scientific or release outcomes"
            )
        if self.artifact_store_authoritative:
            raise QualificationBoundaryError(
                "materialization receipt cannot claim durable artifact authority"
            )
        return self


def build_vasp_final_input_materialization_admission(
    request: VaspFinalInputMaterializationRequest,
    *,
    now: datetime | None = None,
) -> VaspFinalInputMaterializationAdmission:
    """Evaluate every gate without creating a directory or writing a byte."""

    checked_request = VaspFinalInputMaterializationRequest.model_validate(
        request.model_dump(mode="python")
    )
    rendered = _checked_rendered_input(checked_request.rendered_input)
    final_input_gate = validate_vasp_final_input_approval(
        rendered,
        checked_request.final_input_approval,
    ).model_copy(update={"gate_id": "vasp.input_materialization.final_input_approval"})
    incar_text = next(
        item.content for item in rendered.rendered_files if item.relative_path == "INCAR"
    )
    if annotation_is_incomplete(incar_text):
        final_input_gate = final_input_gate.model_copy(
            update={
                "status": GateStatus.BLOCKED,
                "severity": Severity.HIGH,
                "message": "Every active INCAR value requires a task-specific Chinese reason.",
                "blockers": [*final_input_gate.blockers, "missing_incar_parameter_reasons"],
            }
        )
    authorization_gate = _authorization_gate(
        checked_request.authorization,
        rendered,
        now=now,
    )
    potcar_gate = _potcar_policy_gate(
        rendered,
        checked_request.potcar_policy_gate,
        checked_request.potcar_source_files,
        source_read_permitted=(
            final_input_gate.status == GateStatus.PASS
            and authorization_gate.status == GateStatus.PASS
            and checked_request.potcar_policy_gate.status == GateStatus.PASS
            and not checked_request.potcar_policy_gate.blockers
            and rendered.potcar_policy_ref in checked_request.potcar_policy_gate.evidence_refs
        ),
    )
    filesystem_gate = _filesystem_gate(checked_request, rendered)
    blockers = list(
        dict.fromkeys(
            [
                *final_input_gate.blockers,
                *potcar_gate.blockers,
                *authorization_gate.blockers,
                *filesystem_gate.blockers,
                *(
                    ["runner_dispatch_bypass_requested"]
                    if checked_request.runner_dispatch_requested
                    else []
                ),
            ]
        )
    )
    gates = [final_input_gate, potcar_gate, authorization_gate, filesystem_gate]
    permitted = all(gate.status == GateStatus.PASS for gate in gates) and not blockers
    next_actions = [
        "resolve_final_input_approval_and_reference_state_gates",
        "resolve_POTCAR_policy_and_license_evidence",
        "use_only_the_declared_authorized_workdir",
        "keep_runner_dispatch_on_the_shared_runner_port_after_a_separate_gate",
    ]
    if permitted:
        next_actions = [
            "write_the_approved_rendered_files_and_policy_bound_POTCAR",
            "verify_every_materialized_file_hash_before_returning_the_receipt",
            "route_any_future_execution_through_the_shared_runner_port",
        ]
    return VaspFinalInputMaterializationAdmission(
        admission_id=f"vasp-input-materialization-admission.{checked_request.materialization_id}",
        materialization_id=checked_request.materialization_id,
        rendered_input_ref=rendered.render_id,
        workdir=_resolved_workdir(checked_request.workdir),
        gates=gates,
        blockers=blockers,
        next_actions=next_actions,
        materialization_permitted=permitted,
    )


def materialize_vasp_final_inputs(
    request: VaspFinalInputMaterializationRequest,
    *,
    now: datetime | None = None,
) -> VaspFinalInputMaterializationReceipt:
    """Atomically materialize only approved, licensed-content-free VASP inputs."""

    checked_request = VaspFinalInputMaterializationRequest.model_validate(
        request.model_dump(mode="python")
    )
    admission = build_vasp_final_input_materialization_admission(
        checked_request,
        now=now,
    )
    if not admission.materialization_permitted:
        raise QualificationBoundaryError(
            "VASP final input materialization denied: " + ", ".join(admission.blockers)
        )

    rendered = _checked_rendered_input(checked_request.rendered_input)
    potcar_bytes = _read_ordered_potcar_sources(
        rendered,
        checked_request.potcar_source_files,
    )
    target = _resolved_workdir(checked_request.workdir)
    parent = target.parent
    staging: Path | None = None
    try:
        staging = Path(tempfile.mkdtemp(prefix=_STAGING_PREFIX, dir=str(parent)))
        for relative_path in _RENDERED_FILE_ORDER:
            rendered_file = next(
                item for item in rendered.rendered_files if item.relative_path == relative_path
            )
            destination = staging / relative_path
            destination.write_bytes(rendered_file.content.encode("utf-8"))
            _fsync_file(destination)
        potcar_destination = staging / "POTCAR"
        potcar_destination.write_bytes(potcar_bytes)
        _fsync_file(potcar_destination)
        if target.exists() or target.is_symlink():
            raise QualificationBoundaryError("materialization_target_exists")
        os.replace(staging, target)
        staging = None
    except QualificationBoundaryError:
        if staging is not None:
            shutil.rmtree(staging, ignore_errors=True)
        raise
    except OSError as exc:
        if staging is not None:
            shutil.rmtree(staging, ignore_errors=True)
        raise QualificationBoundaryError(
            f"VASP input materialization filesystem failure: {exc}"
        ) from exc

    materialized_files = _readback_files(rendered, target)
    bundle = _build_materialized_bundle(rendered, target)
    authorization_gate = next(
        gate
        for gate in admission.gates
        if gate.gate_id == "vasp.input_materialization.authorization"
    )
    filesystem_gate = next(
        gate for gate in admission.gates if gate.gate_id == "vasp.input_materialization.filesystem"
    )
    final_input_approval = checked_request.final_input_approval
    if final_input_approval is None:
        raise QualificationBoundaryError("final_input_approval_missing")
    authorized_at = _utc_timestamp(now)
    authorization_receipt = build_compute_authorization_evidence_receipt(
        checked_request.authorization,
        gate=authorization_gate,
        action=_MATERIALIZATION_ACTION,
        target_environment="local",
        authoritative_refs=[
            checked_request.materialization_id,
            rendered.render_id,
            final_input_approval.approval_id,
            checked_request.potcar_policy_gate.gate_id,
        ],
        command=_MATERIALIZATION_ACTION,
        requested_resources={"file_count": len(materialized_files)},
        now=authorized_at,
    )
    return VaspFinalInputMaterializationReceipt(
        receipt_id=f"vasp-final-input-materialization.{checked_request.materialization_id}",
        materialization_id=checked_request.materialization_id,
        task_id=rendered.render_id,
        workdir=target,
        rendered_input_ref=rendered.render_id,
        final_input_approval_ref=final_input_approval.ref(),
        potcar_policy_ref=rendered.potcar_policy_ref,
        potcar_content_sha256=rendered.potcar_content_sha256,
        potcar_byte_length=rendered.potcar_byte_length,
        authorization_ref=checked_request.authorization.ref(),
        authorization_receipt_ref=authorization_receipt.ref(),
        files=materialized_files,
        materialized_input_bundle=bundle,
        final_input_gate=next(
            gate
            for gate in admission.gates
            if gate.gate_id == "vasp.input_materialization.final_input_approval"
        ),
        potcar_policy_gate=next(
            gate
            for gate in admission.gates
            if gate.gate_id == "vasp.input_materialization.potcar_policy"
        ),
        authorization_gate=authorization_gate,
        filesystem_authorization_gate=filesystem_gate,
        authorized_at=authorized_at,
    )


def _checked_rendered_input(
    rendered: VaspInputRenderingReceipt,
) -> VaspInputRenderingReceipt:
    try:
        checked = VaspInputRenderingReceipt.model_validate(rendered.model_dump(mode="python"))
    except (AttributeError, TypeError, ValidationError, ValueError) as exc:
        raise QualificationBoundaryError("invalid_vasp_rendered_input_candidate") from exc
    paths = [item.relative_path for item in checked.rendered_files]
    if len(paths) != len(set(paths)) or set(paths) != frozenset(_RENDERED_FILE_ORDER):
        raise QualificationBoundaryError("rendered_input_file_set_invalid")
    for relative_path in paths:
        path = Path(relative_path)
        if (
            path.is_absolute()
            or len(path.parts) != 1
            or path.name != relative_path
            or relative_path in {".", ".."}
        ):
            raise QualificationBoundaryError(f"input_relative_path_escape:{relative_path}")
    manifest_file = next(
        item for item in checked.rendered_files if item.relative_path == "POTCAR.manifest.json"
    )
    try:
        manifest = json.loads(manifest_file.content)
    except json.JSONDecodeError as exc:
        raise QualificationBoundaryError("invalid_potcar_manifest_json") from exc
    if not isinstance(manifest, dict):
        raise QualificationBoundaryError("invalid_potcar_manifest_shape")
    if manifest.get("content_rendering") != _MANIFEST_CONTENT_MODE:
        raise QualificationBoundaryError("potcar_content_rendering_forbidden")
    try:
        policy = VaspPotcarPolicyManifest.model_validate(manifest)
    except (TypeError, ValidationError, ValueError) as exc:
        raise QualificationBoundaryError("invalid_potcar_policy_manifest") from exc
    if policy.policy_ref != checked.potcar_policy_ref:
        raise QualificationBoundaryError("potcar_manifest_policy_ref_mismatch")
    if (
        manifest.get("potcar_content_sha256") != checked.potcar_content_sha256
        or manifest.get("potcar_byte_length") != checked.potcar_byte_length
        or policy.content_hashes != manifest.get("content_hashes")
    ):
        raise QualificationBoundaryError("potcar_manifest_content_binding_mismatch")
    return checked


def _potcar_policy_gate(
    rendered: VaspInputRenderingReceipt,
    supplied_gate: GateResult,
    source_files: list[Path],
    *,
    source_read_permitted: bool,
) -> GateResult:
    blockers: list[str] = []
    if supplied_gate.status != GateStatus.PASS:
        blockers.append("potcar_policy_gate_not_passed")
    if supplied_gate.blockers:
        blockers.extend(supplied_gate.blockers)
    if rendered.potcar_policy_ref not in supplied_gate.evidence_refs:
        blockers.append("potcar_policy_gate_policy_ref_mismatch")
    if source_read_permitted:
        try:
            _read_ordered_potcar_sources(rendered, source_files)
        except QualificationBoundaryError as exc:
            blockers.append(str(exc))
    else:
        blockers.append("potcar_source_verification_requires_approval_gates")
    blockers = list(dict.fromkeys(blockers))
    return GateResult(
        gate_id="vasp.input_materialization.potcar_policy",
        status=GateStatus.PASS if not blockers else GateStatus.BLOCKED,
        severity=Severity.INFO if not blockers else Severity.HIGH,
        message=(
            "POTCAR policy authorization matches the rendered manifest."
            if not blockers
            else "POTCAR policy authorization is incomplete or mismatched."
        ),
        evidence_refs=list(
            dict.fromkeys([*supplied_gate.evidence_refs, rendered.potcar_policy_ref])
        ),
        blockers=blockers,
        recommendations=[] if not blockers else ["resolve_potcar_policy_gate"],
    )


def _read_ordered_potcar_sources(
    rendered: VaspInputRenderingReceipt,
    source_files: list[Path],
) -> bytes:
    policy = VaspPotcarPolicyManifest.model_validate(
        json.loads(
            next(
                item.content
                for item in rendered.rendered_files
                if item.relative_path == "POTCAR.manifest.json"
            )
        )
    )
    if len(source_files) != len(policy.content_hashes):
        raise QualificationBoundaryError("potcar_source_count_mismatch")
    contents: list[bytes] = []
    for path, expected in zip(source_files, policy.content_hashes, strict=True):
        candidate = Path(path).expanduser().absolute()
        if (
            not candidate.is_file()
            or _path_contains_symlink(candidate)
            or _path_is_link_or_reparse(candidate)
        ):
            raise QualificationBoundaryError("potcar_source_missing_or_unsafe")
        try:
            content = candidate.read_bytes()
        except OSError as exc:
            raise QualificationBoundaryError("potcar_source_read_failed") from exc
        if sha256(content).hexdigest() != expected.removeprefix("sha256:"):
            raise QualificationBoundaryError("potcar_source_hash_mismatch")
        contents.append(content)
    combined = b"".join(contents)
    if (
        len(combined) != rendered.potcar_byte_length
        or sha256(combined).hexdigest() != rendered.potcar_content_sha256
    ):
        raise QualificationBoundaryError("potcar_combined_hash_mismatch")
    return combined


def _authorization_gate(
    authorization: ComputeAuthorization,
    rendered: VaspInputRenderingReceipt,
    *,
    now: datetime | None,
) -> GateResult:
    blockers: list[str] = []
    ticket: AuthorizationTicketModel | None = None
    if authorization.authorization_ticket_ref is None:
        blockers.append("missing_authorization_ticket")
    elif authorization.authorization_ticket_ref != authorization.authorization_id:
        blockers.append("authorization_ticket_projection_mismatch")
    if authorization.approval_decision_ref is None:
        blockers.append("missing_approval_decision_ref")
    if _MATERIALIZATION_ACTION not in authorization.allowed_actions:
        blockers.append("action_not_authorized")
    if _MATERIALIZATION_ACTION not in authorization.allowed_commands:
        blockers.append("command_not_authorized")
    if _VASP_PLUGIN_ID not in authorization.allowed_plugins:
        blockers.append("plugin_not_authorized")
    if authorization.target_environment != "local":
        blockers.append("target_environment_not_authorized")
    if authorization.side_effect_level is None:
        blockers.append("missing_side_effect_level")
    else:
        try:
            level = SideEffectLevel(authorization.side_effect_level)
        except ValueError:
            blockers.append("invalid_side_effect_level")
        else:
            if _side_effect_level_rank(level) < _side_effect_level_rank(_MINIMUM_SIDE_EFFECT_LEVEL):
                blockers.append("authorization_side_effect_level_insufficient")
    if not authorization.stop_conditions:
        blockers.append("missing_stop_conditions")

    if not blockers:
        ticket_ref = authorization.authorization_ticket_ref
        approval_ref = authorization.approval_decision_ref
        side_effect_level = authorization.side_effect_level
        try:
            if ticket_ref is None or approval_ref is None or side_effect_level is None:
                raise ValueError("authorization_ticket_projection_incomplete")
            ticket = AuthorizationTicketModel(
                authorization_ticket_id=ticket_ref,
                approval_decision_ref=approval_ref,
                side_effect_level=SideEffectLevel(side_effect_level),
                allowed_actions=list(authorization.allowed_actions),
                runner_profile_refs=list(authorization.allowed_runner_profiles),
                allowed_commands=list(authorization.allowed_commands),
                resource_limits={
                    "plugins": list(authorization.allowed_plugins),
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
        except (TypeError, ValidationError, ValueError):
            blockers.append("invalid_authorization_ticket_projection")

    if ticket is not None:
        ticket_gate = validate_authorization_ticket_for_side_effect(
            ticket,
            action=_MATERIALIZATION_ACTION,
            target_environment="local",
            operator=authorization.operator,
            purpose=authorization.purpose,
            command=_MATERIALIZATION_ACTION,
            requested_resources={},
            now=now,
        )
        blockers.extend(
            "compute_authorization_expired"
            if blocker == "authorization_ticket_expired"
            else blocker
            for blocker in ticket_gate.blockers
        )
        evidence_refs = ticket_gate.evidence_refs
    else:
        evidence_refs = [authorization.authorization_id]
    blockers = list(dict.fromkeys(blockers))
    return GateResult(
        gate_id="vasp.input_materialization.authorization",
        status=GateStatus.PASS if not blockers else GateStatus.FAIL,
        severity=Severity.INFO if not blockers else Severity.HIGH,
        message=(
            "Ticket-backed local VASP materialization authorization passed."
            if not blockers
            else "Ticket-backed local VASP materialization authorization failed."
        ),
        evidence_refs=list(
            dict.fromkeys([*evidence_refs, authorization.authorization_id, rendered.render_id])
        ),
        blockers=blockers,
        recommendations=[] if not blockers else ["resolve_authorization_gate"],
    )


def _filesystem_gate(
    request: VaspFinalInputMaterializationRequest,
    rendered: VaspInputRenderingReceipt,
) -> GateResult:
    blockers: list[str] = []
    if not request.workdir.is_absolute() or not request.authorized_workdir.is_absolute():
        blockers.append("workdir_must_be_absolute")
    else:
        workdir = _resolved_workdir(request.workdir)
        authorized_workdir = _resolved_workdir(request.authorized_workdir)
        if workdir != authorized_workdir:
            blockers.append("workdir_not_authorized")
        if workdir.exists() or workdir.is_symlink():
            blockers.append("materialization_target_exists")
        if not workdir.parent.exists() or not workdir.parent.is_dir():
            blockers.append("authorized_workdir_parent_unavailable")
        if _path_contains_symlink(workdir.parent):
            blockers.append("authorized_workdir_parent_symlinked")
    try:
        _checked_rendered_input(rendered)
    except QualificationBoundaryError as exc:
        blockers.append(str(exc))
    blockers = list(dict.fromkeys(blockers))
    return GateResult(
        gate_id="vasp.input_materialization.filesystem",
        status=GateStatus.PASS if not blockers else GateStatus.BLOCKED,
        severity=Severity.INFO if not blockers else Severity.HIGH,
        message=(
            "The declared VASP workdir is bounded and available for one atomic write."
            if not blockers
            else "The VASP materialization workdir or file set is outside the authorized boundary."
        ),
        evidence_refs=[str(_resolved_workdir(request.authorized_workdir))],
        blockers=blockers,
        recommendations=[] if not blockers else ["use a fresh authorized local workdir"],
    )


def _required_text(value: str, *, field: str) -> str:
    checked = value.strip()
    if not checked:
        raise ValueError(f"{field} is required")
    return checked


def _immutable_staging_namespace(
    manifest: SubmissionInputManifest,
    *,
    authorization_ref: str,
    runner_profile_ref: str,
) -> str:
    payload = {
        "authorization_ref": authorization_ref,
        "manifest_sha256": manifest.content_sha256,
        "runner_profile_ref": runner_profile_ref,
    }
    return sha256(
        json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
        ).encode("utf-8")
    ).hexdigest()


def _validate_submission_manifest_labels(
    manifest: SubmissionInputManifest,
) -> None:
    for binding in manifest.files:
        path = Path(binding.label)
        if (
            path.is_absolute()
            or len(path.parts) != 1
            or path.name != binding.label
            or binding.label in {".", ".."}
        ):
            raise ValueError(f"unsafe submission manifest label: {binding.label}")


def _absolute_without_resolving(path: Path) -> Path:
    return Path(os.path.abspath(os.fspath(path.expanduser())))


def _prepare_safe_directory(path: Path) -> None:
    _assert_path_chain_safe(path)
    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise QualificationBoundaryError(f"staging_root_creation_failed:{path}") from exc
    _assert_safe_existing_directory(path)


def _assert_safe_existing_directory(path: Path) -> None:
    _assert_path_chain_safe(path)
    if not path.exists() or not path.is_dir():
        raise QualificationBoundaryError(f"staging_directory_unavailable:{path}")


def _assert_path_chain_safe(path: Path) -> None:
    absolute = _absolute_without_resolving(path)
    current = Path(absolute.anchor)
    parts = absolute.parts[1:] if absolute.anchor else absolute.parts
    if current.exists() and _path_is_link_or_reparse(current):
        raise QualificationBoundaryError(f"staging_path_link_or_reparse:{current}")
    for part in parts:
        current = current / part
        if not current.exists() and not current.is_symlink():
            break
        if _path_is_link_or_reparse(current):
            raise QualificationBoundaryError(f"staging_path_link_or_reparse:{current}")


def _path_is_link_or_reparse(path: Path) -> bool:
    try:
        if path.is_symlink():
            return True
        metadata = path.lstat()
    except FileNotFoundError:
        return False
    except OSError as exc:
        raise QualificationBoundaryError(f"staging_path_inspection_failed:{path}") from exc
    reparse_flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    attributes = getattr(metadata, "st_file_attributes", 0)
    return bool(attributes & reparse_flag)


def _read_safe_file(
    path: Path,
    *,
    expected_sha256: str,
    mismatch_prefix: str,
) -> bytes:
    _assert_path_chain_safe(path)
    if not path.is_file():
        raise QualificationBoundaryError(f"{mismatch_prefix}_file_unavailable:{path.name}")
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise QualificationBoundaryError(f"{mismatch_prefix}_file_read_failed:{path.name}") from exc
    if _path_is_link_or_reparse(path):
        raise QualificationBoundaryError(f"staging_path_link_or_reparse:{path}")
    if sha256(data).hexdigest() != expected_sha256:
        raise QualificationBoundaryError(f"{mismatch_prefix}_file_hash_mismatch:{path.name}")
    return data


def _read_submission_manifest(
    locator: Path,
    *,
    expected: SubmissionInputManifest,
    mismatch_prefix: str,
) -> SubmissionInputManifest:
    _assert_safe_existing_directory(locator)
    expected_labels = {binding.label for binding in expected.files}
    try:
        entries = list(locator.iterdir())
    except OSError as exc:
        raise QualificationBoundaryError(f"{mismatch_prefix}_directory_read_failed") from exc
    if {entry.name for entry in entries} != expected_labels:
        raise QualificationBoundaryError(f"{mismatch_prefix}_file_set_mismatch")
    actual_bindings: list[SubmissionHashBinding] = []
    for binding in expected.files:
        data = _read_safe_file(
            locator / binding.label,
            expected_sha256=binding.sha256,
            mismatch_prefix=mismatch_prefix,
        )
        actual_bindings.append(
            SubmissionHashBinding(
                label=binding.label,
                sha256=sha256(data).hexdigest(),
            )
        )
    return SubmissionInputManifest.issue(
        namespace=expected.namespace,
        files=tuple(actual_bindings),
        structure_sha256=expected.structure_sha256,
        script_sha256=expected.script_sha256,
        restart_sha256=expected.restart_sha256,
    )


def _resolved_workdir(workdir: Path) -> Path:
    return workdir.expanduser().resolve(strict=False)


def _path_contains_symlink(path: Path) -> bool:
    current = path
    while current != current.parent:
        if _path_is_link_or_reparse(current):
            return True
        current = current.parent
    return _path_is_link_or_reparse(current)


def _readback_files(
    rendered: VaspInputRenderingReceipt,
    workdir: Path,
) -> list[VaspMaterializedInputFile]:
    records: list[VaspMaterializedInputFile] = []
    for relative_path in _FILE_ORDER:
        path = workdir / relative_path
        if _path_is_link_or_reparse(path):
            raise QualificationBoundaryError(f"materialized_file_link_or_reparse:{relative_path}")
        data = path.read_bytes()
        digest = sha256(data).hexdigest()
        if relative_path == "POTCAR":
            expected_digest = rendered.potcar_content_sha256
            expected_size = rendered.potcar_byte_length
            role = "pseudopotential_input"
        else:
            rendered_file = next(
                item for item in rendered.rendered_files if item.relative_path == relative_path
            )
            expected_digest = sha256(rendered_file.content.encode("utf-8")).hexdigest()
            expected_size = len(rendered_file.content.encode("utf-8"))
            role = rendered_file.role
        if digest != expected_digest or len(data) != expected_size:
            raise QualificationBoundaryError(f"materialized_file_hash_mismatch:{relative_path}")
        records.append(
            VaspMaterializedInputFile(
                relative_path=relative_path,
                absolute_path=path,
                role=role,
                content_sha256=digest,
                byte_size=len(data),
            )
        )
    return records


def _build_materialized_bundle(
    rendered: VaspInputRenderingReceipt,
    workdir: Path,
) -> MaterializedInputBundle:
    rendered_by_path = {item.relative_path: item for item in rendered.rendered_files}
    return MaterializedInputBundle(
        task_id=rendered.render_id,
        workdir=workdir,
        artifact_refs=[],
        command_preview=[
            f"authorized-local-materialization: {rendered.render_id}",
            "POTCAR content: copied from ordered policy-bound sources and hash-verified",
            "runner dispatch: forbidden at this boundary",
        ],
        file_manifest=[
            MaterializedInputFile(
                relative_path=relative_path,
                role=(
                    rendered_by_path[relative_path].role
                    if relative_path in rendered_by_path
                    else "pseudopotential_input"
                ),
                description=(
                    "VASP input materialized under an explicit final-input approval "
                    "and ticket-backed local authorization."
                ),
                write_mode="authorized_materialized",
                would_write=True,
                evidence_level=EvidenceLevel.DRY_RUN,
                limitations=[
                    "Local materialization receipt only; durable artifact registration and execution remain separate gates.",
                ],
            )
            for relative_path in _FILE_ORDER
        ],
    )


def _side_effect_level_rank(level: SideEffectLevel) -> int:
    return list(SideEffectLevel).index(level)


def _utc_timestamp(value: datetime | None) -> datetime:
    timestamp = value or datetime.now(UTC)
    if timestamp.tzinfo is None:
        return timestamp.replace(tzinfo=UTC)
    return timestamp.astimezone(UTC)


def _fsync_file(path: Path) -> None:
    with path.open("r+b") as handle:
        os.fsync(handle.fileno())


__all__ = [
    "IMMUTABLE_VASP_STAGING_CONTRACT_VERSION",
    "VASP_FINAL_INPUT_MATERIALIZATION_CONTRACT_VERSION",
    "ImmutableVaspStagingReceipt",
    "ImmutableVaspStagingService",
    "VaspFinalInputMaterializationAdmission",
    "VaspFinalInputMaterializationReceipt",
    "VaspFinalInputMaterializationRequest",
    "VaspMaterializedInputFile",
    "build_vasp_final_input_materialization_admission",
    "materialize_vasp_final_inputs",
]
