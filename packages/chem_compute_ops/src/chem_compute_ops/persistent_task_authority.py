from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal, TypeVar, cast

from chem_compute_core.contracts import ScientificDecisionBinding, ScientificDecisionConsumption
from chem_compute_core.durable_state import (
    DurableStateKey,
    DurableStateRecord,
    DurableStateStorePort,
    DurableStateWriteReceipt,
    DurableStateWriteRequest,
    DurableStateWriteStatus,
    durable_state_payload_sha256,
)
from chem_compute_core.execution_lifecycle import (
    EXECUTION_ATTEMPT_CONTRACT_VERSION,
    LEGACY_EXECUTION_ATTEMPT_CONTRACT_VERSION,
    ExecutionActionKind,
    ExecutionAttemptRecord,
    ExecutionLifecycleStage,
)
from chem_compute_core.state_center import (
    StateExplanationModel,
    StateTransitionRecordModel,
    StateTransitionRequest,
    build_state_explanation,
    record_state_transition,
)
from pydantic import BaseModel, ConfigDict, ValidationError

from chem_compute_ops.task_center import (
    TaskCenterAdmissionRecordModel,
    TaskCenterAdmissionRequest,
    admit_task_graph_to_task_center,
    build_task_center_admission_transition,
)

T = TypeVar("T", bound=BaseModel)

RESEARCH_DECISION_PACKAGE_SCOPE = "research_decision_package"
TASK_CENTER_SCOPE = "task_center_admission"
STATE_TRANSITION_SCOPE = "state_transition"
STATE_EXPLANATION_SCOPE = "state_explanation"

RESEARCH_DECISION_PACKAGE_SCHEMA = "chem_compute_campaign.research_decision_package.v1"
TASK_CENTER_ADMISSION_SCHEMA = "chem_compute_ops.task_center_admission.v1"
STATE_TRANSITION_SCHEMA = "chem_compute_core.state_transition.v1"
STATE_EXPLANATION_SCHEMA = "chem_compute_core.state_explanation.v1"
TASK_AUTHORITY_SNAPSHOT_SCOPE = "research_task_authority"
TASK_AUTHORITY_SNAPSHOT_SCHEMA = "chem_compute_ops.research_task_authority.v1"
EXECUTION_ATTEMPT_SCOPE = "execution_attempt"
EXECUTION_ATTEMPT_SCHEMA = EXECUTION_ATTEMPT_CONTRACT_VERSION
_EXECUTION_ATTEMPT_SCHEMAS = (
    LEGACY_EXECUTION_ATTEMPT_CONTRACT_VERSION,
    EXECUTION_ATTEMPT_CONTRACT_VERSION,
)
EXECUTION_JOB_BINDING_SCOPE = "execution_job_binding"
EXECUTION_JOB_BINDING_SCHEMA = "chem_compute_ops.execution_job_binding.v1"


def authority_snapshot_ref(admission_id: str, revision: int) -> str:
    """Return the stable external reference for a persisted authority snapshot."""

    if not admission_id or revision < 1:
        raise ValueError("authority snapshot reference requires an admission and revision")
    return f"{TASK_AUTHORITY_SNAPSHOT_SCOPE}:{admission_id}:r{revision}"


class PersistentTaskAuthorityIntegrityError(ValueError):
    """Raised when a persisted authority record cannot be trusted or restored."""


class PersistentTaskAuthoritySnapshot(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True, frozen=True)

    research_decision_package: BaseModel
    campaign_spec: BaseModel
    task_graph: BaseModel
    admission: TaskCenterAdmissionRecordModel
    transition: StateTransitionRecordModel
    explanation: StateExplanationModel
    revision: int
    payload_sha256: str


@dataclass(frozen=True)
class PersistentTaskAuthorityChainResult:
    """Result of the sequential local TaskCenter authority persistence chain."""

    admission: TaskCenterAdmissionRecordModel
    transition: StateTransitionRecordModel
    explanation: StateExplanationModel
    admission_receipt: DurableStateWriteReceipt
    transition_receipt: DurableStateWriteReceipt
    explanation_receipt: DurableStateWriteReceipt
    snapshot_receipt: DurableStateWriteReceipt


@dataclass(frozen=True)
class PersistentExecutionAuthorityModels:
    research_decision_package: type[BaseModel]
    method_decision: type[BaseModel]
    modeling_decision: type[BaseModel]
    parameter_decision_set: type[BaseModel]
    campaign_spec: type[BaseModel]
    task_graph: type[BaseModel]


class PersistentTaskAuthority:
    """Persist and reconstruct the local decision/readiness/state authority chain.

    This adapter is intentionally local and P0-only. It does not approve dispatch,
    materialize inputs, release claims, or emit scientific success.
    """

    def __init__(self, *, store: DurableStateStorePort) -> None:
        self.store = store

    def write_task_center_authority_chain(
        self,
        request: TaskCenterAdmissionRequest,
        *,
        expected_admission_revision: int = 0,
        expected_transition_revision: int = 0,
        expected_explanation_revision: int = 0,
        expected_snapshot_revision: int = 0,
        recorded_at: datetime | None = None,
        admission_entered_at: datetime | None = None,
    ) -> PersistentTaskAuthorityChainResult:
        """Persist and return the complete local TaskCenter authority chain.

        Writes are ordered and individually compare-and-set protected. The
        method does not provide a cross-record transaction or dispatch approval.
        """
        admission_receipt = self._chain_write(
            "TaskCenter admission",
            lambda: self.write_task_center_admission(
                request,
                expected_revision=expected_admission_revision,
                recorded_at=recorded_at,
                admission_entered_at=admission_entered_at,
            ),
        )
        admission = self.read_task_center_admission(request.admission_id)
        if admission is None:
            raise PersistentTaskAuthorityIntegrityError(
                "task center authority chain admission was not persisted"
            )
        transition = build_task_center_admission_transition(admission)
        transition_receipt = self._chain_write(
            "StateCenter transition",
            lambda: self.write_state_transition(
                transition,
                expected_revision=expected_transition_revision,
                recorded_at=recorded_at,
            ),
        )
        explanation = build_state_explanation(transition)
        explanation_receipt = self._chain_write(
            "StateCenter explanation",
            lambda: self.write_state_explanation(
                explanation,
                expected_revision=expected_explanation_revision,
                recorded_at=recorded_at,
            ),
        )
        snapshot_receipt = self._chain_write(
            "authority snapshot",
            lambda: self.write_authority_snapshot(
                research_decision_package=cast(BaseModel, request.research_decision_package),
                campaign_spec=cast(BaseModel, request.campaign_spec),
                task_graph=cast(BaseModel, request.task_graph),
                admission=admission,
                transition=transition,
                explanation=explanation,
                expected_revision=expected_snapshot_revision,
                recorded_at=recorded_at,
            ),
        )
        return PersistentTaskAuthorityChainResult(
            admission=admission,
            transition=transition,
            explanation=explanation,
            admission_receipt=admission_receipt,
            transition_receipt=transition_receipt,
            explanation_receipt=explanation_receipt,
            snapshot_receipt=snapshot_receipt,
        )

    @staticmethod
    def _chain_write(
        component: str,
        writer: Callable[[], DurableStateWriteReceipt],
    ) -> DurableStateWriteReceipt:
        try:
            receipt = writer()
        except PersistentTaskAuthorityIntegrityError:
            raise
        except Exception as exc:
            raise PersistentTaskAuthorityIntegrityError(
                f"task center authority chain {component} write failed"
            ) from exc
        if receipt.status == DurableStateWriteStatus.CONFLICT:
            raise PersistentTaskAuthorityIntegrityError(
                f"task center authority chain {component} write conflicted"
            )
        return receipt

    def write_authority_snapshot(
        self,
        *,
        research_decision_package: BaseModel,
        campaign_spec: BaseModel,
        task_graph: BaseModel,
        admission: TaskCenterAdmissionRecordModel,
        transition: StateTransitionRecordModel,
        explanation: StateExplanationModel,
        expected_revision: int = 0,
        recorded_at: datetime | None = None,
    ) -> DurableStateWriteReceipt:
        package_payload = _typed_payload(
            research_decision_package,
            expected_module="chem_compute_campaign.research_decision",
            expected_name="ResearchDecisionPackageModel",
        )
        package_id = _required_string(package_payload, "research_decision_package_id")
        persisted_package = self.read_research_decision_package(
            package_id,
            model_type=type(research_decision_package),
        )
        if persisted_package is None or persisted_package != research_decision_package:
            raise PersistentTaskAuthorityIntegrityError(
                "authority snapshot requires a persisted ResearchDecisionPackage"
            )
        campaign_payload = _typed_payload(
            campaign_spec,
            expected_module="chem_compute_campaign.research_decision",
            expected_name="CampaignSpecModel",
        )
        graph_payload = _typed_payload(
            task_graph,
            expected_module="chem_compute_campaign.task_graph",
            expected_name="ResearchDecisionTaskGraphModel",
        )
        _validate_snapshot_refs(
            package_payload=package_payload,
            campaign_payload=campaign_payload,
            graph_payload=graph_payload,
            admission=admission,
            transition=transition,
            explanation=explanation,
        )
        _revalidate_snapshot_chain(
            research_decision_package=research_decision_package,
            campaign_spec=campaign_spec,
            task_graph=task_graph,
            admission=admission,
            transition=transition,
            explanation=explanation,
        )
        component_revisions = self._require_persisted_snapshot_components(
            admission=admission,
            transition=transition,
            explanation=explanation,
        )
        payload = {
            "research_decision_package": package_payload,
            "campaign_spec": campaign_payload,
            "task_graph": graph_payload,
            "admission": admission.model_dump(mode="json"),
            "transition": transition.model_dump(mode="json"),
            "explanation": explanation.model_dump(mode="json"),
            "component_revisions": component_revisions,
        }
        return self._write(
            scope=TASK_AUTHORITY_SNAPSHOT_SCOPE,
            entity_id=admission.admission_id,
            schema_ref=TASK_AUTHORITY_SNAPSHOT_SCHEMA,
            object_type="PersistentTaskAuthoritySnapshot",
            payload=payload,
            expected_revision=expected_revision,
            recorded_at=recorded_at,
        )

    def read_authority_snapshot(
        self,
        admission_id: str,
        *,
        package_model_type: type[BaseModel],
        campaign_model_type: type[BaseModel],
        task_graph_model_type: type[BaseModel],
        snapshot_ref: str | None = None,
    ) -> PersistentTaskAuthoritySnapshot | None:
        requested_revision: int | None = None
        reference = snapshot_ref or admission_id
        if reference.startswith(f"{TASK_AUTHORITY_SNAPSHOT_SCOPE}:"):
            prefix, separator, revision_text = reference.rpartition(":r")
            if not separator or not prefix.startswith(f"{TASK_AUTHORITY_SNAPSHOT_SCOPE}:"):
                raise PersistentTaskAuthorityIntegrityError(
                    "persistent authority snapshot reference is malformed"
                )
            try:
                requested_revision = int(revision_text)
            except ValueError as exc:
                raise PersistentTaskAuthorityIntegrityError(
                    "persistent authority snapshot revision is malformed"
                ) from exc
            if requested_revision < 1:
                raise PersistentTaskAuthorityIntegrityError(
                    "persistent authority snapshot revision must be positive"
                )
            referenced_admission_id = prefix.split(":", 1)[1]
            if snapshot_ref is None:
                admission_id = referenced_admission_id
            elif referenced_admission_id != admission_id:
                raise PersistentTaskAuthorityIntegrityError(
                    "persistent authority snapshot admission reference mismatch"
                )
        record = self._read(
            scope=TASK_AUTHORITY_SNAPSHOT_SCOPE,
            entity_id=admission_id,
            schema_ref=TASK_AUTHORITY_SNAPSHOT_SCHEMA,
            object_type="PersistentTaskAuthoritySnapshot",
            revision=requested_revision,
        )
        if record is None:
            return None
        payload = record.payload["object"]
        package = _restore_payload(
            payload,
            "research_decision_package",
            package_model_type,
            "chem_compute_campaign.research_decision",
            "ResearchDecisionPackageModel",
        )
        campaign = _restore_payload(
            payload,
            "campaign_spec",
            campaign_model_type,
            "chem_compute_campaign.research_decision",
            "CampaignSpecModel",
        )
        graph = _restore_payload(
            payload,
            "task_graph",
            task_graph_model_type,
            "chem_compute_campaign.task_graph",
            "ResearchDecisionTaskGraphModel",
        )
        admission = _restore_payload(
            payload,
            "admission",
            TaskCenterAdmissionRecordModel,
            "chem_compute_ops.task_center",
            "TaskCenterAdmissionRecordModel",
        )
        transition = _restore_payload(
            payload,
            "transition",
            StateTransitionRecordModel,
            "chem_compute_core.state_center",
            "StateTransitionRecordModel",
        )
        explanation = _restore_payload(
            payload,
            "explanation",
            StateExplanationModel,
            "chem_compute_core.state_center",
            "StateExplanationModel",
        )
        component_revisions = payload.get("component_revisions")
        if (
            not isinstance(component_revisions, dict)
            or set(component_revisions)
            != {
                "admission",
                "transition",
                "explanation",
            }
            or not all(
                isinstance(value, int) and value >= 1 for value in component_revisions.values()
            )
        ):
            raise PersistentTaskAuthorityIntegrityError(
                "persistent authority component revisions are missing or malformed"
            )
        _validate_snapshot_refs(
            package_payload=package.model_dump(mode="json"),
            campaign_payload=campaign.model_dump(mode="json"),
            graph_payload=graph.model_dump(mode="json"),
            admission=admission,
            transition=transition,
            explanation=explanation,
        )
        _revalidate_snapshot_chain(
            research_decision_package=package,
            campaign_spec=campaign,
            task_graph=graph,
            admission=admission,
            transition=transition,
            explanation=explanation,
        )
        self._require_persisted_snapshot_components(
            admission=admission,
            transition=transition,
            explanation=explanation,
            component_revisions=component_revisions,
        )
        if admission.admission_id != admission_id:
            raise PersistentTaskAuthorityIntegrityError(
                "persistent authority admission identity mismatch"
            )
        if requested_revision is not None and record.revision != requested_revision:
            raise PersistentTaskAuthorityIntegrityError(
                "persistent authority snapshot revision mismatch"
            )
        return PersistentTaskAuthoritySnapshot(
            research_decision_package=package,
            campaign_spec=campaign,
            task_graph=graph,
            admission=admission,
            transition=transition,
            explanation=explanation,
            revision=record.revision,
            payload_sha256=record.payload_sha256,
        )

    def _require_persisted_snapshot_components(
        self,
        *,
        admission: TaskCenterAdmissionRecordModel,
        transition: StateTransitionRecordModel,
        explanation: StateExplanationModel,
        component_revisions: dict[str, int] | None = None,
    ) -> dict[str, int]:
        revisions = component_revisions or {}
        persisted_admission = self.read_task_center_admission(
            admission.admission_id, revision=revisions.get("admission")
        )
        if persisted_admission is None or _model_payload_without_fields(
            persisted_admission, {"entered_at"}
        ) != _model_payload_without_fields(admission, {"entered_at"}):
            raise PersistentTaskAuthorityIntegrityError(
                "authority snapshot TaskCenter admission is missing or divergent"
            )
        persisted_transition = self.read_state_transition(
            transition.transition_id, revision=revisions.get("transition")
        )
        if persisted_transition is None or persisted_transition != transition:
            raise PersistentTaskAuthorityIntegrityError(
                "authority snapshot StateCenter transition is missing or divergent"
            )
        explanation_id = _state_explanation_entity_id(explanation)
        persisted_explanation = self.read_state_explanation(
            explanation_id, revision=revisions.get("explanation")
        )
        if persisted_explanation is None or persisted_explanation != explanation:
            raise PersistentTaskAuthorityIntegrityError(
                "authority snapshot StateCenter explanation is missing or divergent"
            )
        return {
            "admission": self._read_component_revision(
                scope=TASK_CENTER_SCOPE,
                entity_id=admission.admission_id,
                revision=revisions.get("admission"),
            ),
            "transition": self._read_component_revision(
                scope=STATE_TRANSITION_SCOPE,
                entity_id=transition.transition_id,
                revision=revisions.get("transition"),
            ),
            "explanation": self._read_component_revision(
                scope=STATE_EXPLANATION_SCOPE,
                entity_id=explanation_id,
                revision=revisions.get("explanation"),
            ),
        }

    def _read_component_revision(self, *, scope: str, entity_id: str, revision: int | None) -> int:
        record = self._read(
            scope=scope,
            entity_id=entity_id,
            schema_ref={
                TASK_CENTER_SCOPE: TASK_CENTER_ADMISSION_SCHEMA,
                STATE_TRANSITION_SCOPE: STATE_TRANSITION_SCHEMA,
                STATE_EXPLANATION_SCOPE: STATE_EXPLANATION_SCHEMA,
            }[scope],
            object_type={
                TASK_CENTER_SCOPE: "TaskCenterAdmissionRecordModel",
                STATE_TRANSITION_SCOPE: "StateTransitionRecordModel",
                STATE_EXPLANATION_SCOPE: "StateExplanationModel",
            }[scope],
            revision=revision,
        )
        if record is None:
            raise PersistentTaskAuthorityIntegrityError(
                "persistent authority component revision is missing"
            )
        return record.revision

    def write_research_decision_package(
        self,
        package: BaseModel,
        *,
        expected_revision: int = 0,
        recorded_at: datetime | None = None,
    ) -> DurableStateWriteReceipt:
        payload = _typed_payload(
            package,
            expected_module="chem_compute_campaign.research_decision",
            expected_name="ResearchDecisionPackageModel",
        )
        package_id = _required_string(payload, "research_decision_package_id")
        return self._write(
            scope=RESEARCH_DECISION_PACKAGE_SCOPE,
            entity_id=package_id,
            schema_ref=RESEARCH_DECISION_PACKAGE_SCHEMA,
            object_type="ResearchDecisionPackageModel",
            payload=payload,
            expected_revision=expected_revision,
            recorded_at=recorded_at,
        )

    def read_research_decision_package(
        self,
        package_id: str,
        *,
        model_type: type[T],
    ) -> T | None:
        record = self._read(
            scope=RESEARCH_DECISION_PACKAGE_SCOPE,
            entity_id=package_id,
            schema_ref=RESEARCH_DECISION_PACKAGE_SCHEMA,
            object_type="ResearchDecisionPackageModel",
        )
        if record is None:
            return None
        return _restore_typed_model(
            record,
            model_type=model_type,
            expected_module="chem_compute_campaign.research_decision",
            expected_name="ResearchDecisionPackageModel",
            identity_field="research_decision_package_id",
            identity_value=package_id,
        )

    def write_task_center_admission(
        self,
        request: TaskCenterAdmissionRequest,
        *,
        expected_revision: int = 0,
        recorded_at: datetime | None = None,
        admission_entered_at: datetime | None = None,
    ) -> DurableStateWriteReceipt:
        package = _revalidate_model(
            request.research_decision_package,
            "chem_compute_campaign.research_decision",
            "ResearchDecisionPackageModel",
        )
        package_id = _required_string(
            package.model_dump(mode="json"), "research_decision_package_id"
        )
        persisted_package = self.read_research_decision_package(
            package_id, model_type=type(package)
        )
        if persisted_package is None or persisted_package != package:
            raise PersistentTaskAuthorityIntegrityError(
                "task center admission requires a persisted ResearchDecisionPackage"
            )
        admission = admit_task_graph_to_task_center(request)
        if admission_entered_at is not None:
            admission = admission.model_copy(update={"entered_at": admission_entered_at})
        payload = admission.model_dump(mode="json")
        return self._write(
            scope=TASK_CENTER_SCOPE,
            entity_id=admission.admission_id,
            schema_ref=TASK_CENTER_ADMISSION_SCHEMA,
            object_type="TaskCenterAdmissionRecordModel",
            payload=payload,
            expected_revision=expected_revision,
            recorded_at=recorded_at,
        )

    def read_task_center_admission(
        self,
        admission_id: str,
        *,
        revision: int | None = None,
    ) -> TaskCenterAdmissionRecordModel | None:
        record = self._read(
            scope=TASK_CENTER_SCOPE,
            entity_id=admission_id,
            schema_ref=TASK_CENTER_ADMISSION_SCHEMA,
            object_type="TaskCenterAdmissionRecordModel",
            revision=revision,
        )
        if record is None:
            return None
        return _restore_typed_model(
            record,
            model_type=TaskCenterAdmissionRecordModel,
            expected_module="chem_compute_ops.task_center",
            expected_name="TaskCenterAdmissionRecordModel",
            identity_field="admission_id",
            identity_value=admission_id,
        )

    def write_state_transition(
        self,
        transition: StateTransitionRecordModel,
        *,
        expected_revision: int = 0,
        recorded_at: datetime | None = None,
    ) -> DurableStateWriteReceipt:
        _revalidate_state_transition(transition)
        return self._write(
            scope=STATE_TRANSITION_SCOPE,
            entity_id=transition.transition_id,
            schema_ref=STATE_TRANSITION_SCHEMA,
            object_type="StateTransitionRecordModel",
            payload=transition.model_dump(mode="json"),
            expected_revision=expected_revision,
            recorded_at=recorded_at,
        )

    def read_state_transition(
        self, transition_id: str, *, revision: int | None = None
    ) -> StateTransitionRecordModel | None:
        record = self._read(
            scope=STATE_TRANSITION_SCOPE,
            entity_id=transition_id,
            schema_ref=STATE_TRANSITION_SCHEMA,
            object_type="StateTransitionRecordModel",
            revision=revision,
        )
        if record is None:
            return None
        return _restore_typed_model(
            record,
            model_type=StateTransitionRecordModel,
            expected_module="chem_compute_core.state_center",
            expected_name="StateTransitionRecordModel",
            identity_field="transition_id",
            identity_value=transition_id,
        )

    def write_state_explanation(
        self,
        explanation: StateExplanationModel,
        *,
        expected_revision: int = 0,
        recorded_at: datetime | None = None,
    ) -> DurableStateWriteReceipt:
        admission_id = explanation.metadata.get("admission_id")
        _revalidate_state_explanation(explanation)
        if admission_id is not None:
            admission = self.read_task_center_admission(str(admission_id))
            if admission is None:
                raise PersistentTaskAuthorityIntegrityError(
                    "state explanation requires a persisted TaskCenter admission"
                )
            if (
                explanation.authoritative_ref != admission.task_graph_ref
                or explanation.blockers != admission.blockers
                or explanation.next_actions != admission.next_actions
                or explanation.evidence_refs != admission.evidence_expectation_refs
            ):
                raise PersistentTaskAuthorityIntegrityError(
                    "state explanation does not match TaskCenter admission"
                )
        entity_id = _state_explanation_entity_id(explanation)
        return self._write(
            scope=STATE_EXPLANATION_SCOPE,
            entity_id=entity_id,
            schema_ref=STATE_EXPLANATION_SCHEMA,
            object_type="StateExplanationModel",
            payload=explanation.model_dump(mode="json"),
            expected_revision=expected_revision,
            recorded_at=recorded_at,
        )

    def read_state_explanation(
        self, entity_id: str, *, revision: int | None = None
    ) -> StateExplanationModel | None:
        record = self._read(
            scope=STATE_EXPLANATION_SCOPE,
            entity_id=entity_id,
            schema_ref=STATE_EXPLANATION_SCHEMA,
            object_type="StateExplanationModel",
            revision=revision,
        )
        if record is None:
            return None
        return _restore_typed_model(
            record,
            model_type=StateExplanationModel,
            expected_module="chem_compute_core.state_center",
            expected_name="StateExplanationModel",
            identity_field="authoritative_ref",
            identity_value=entity_id.rsplit(":", 1)[0],
        )

    def write_execution_attempt(
        self,
        attempt: ExecutionAttemptRecord,
        *,
        expected_revision: int = 0,
        recorded_at: datetime | None = None,
    ) -> DurableStateWriteReceipt:
        """Persist one action revision after checking its durable node authority."""

        attempt = ExecutionAttemptRecord.model_validate(attempt.model_dump(mode="python"))
        self._validate_execution_attempt_authority(attempt)
        current_record = self._read(
            scope=EXECUTION_ATTEMPT_SCOPE,
            entity_id=attempt.attempt_ref.ref_id,
            schema_ref=_EXECUTION_ATTEMPT_SCHEMAS,
            object_type="ExecutionAttemptRecord",
        )
        current = None if current_record is None else _execution_attempt_from_record(current_record)
        if current is not None and current != attempt:
            self._validate_execution_attempt_update(current, attempt)
        elif current is None and attempt.collected_artifacts:
            raise PersistentTaskAuthorityIntegrityError(
                "collected artifacts require a durable observed execution attempt"
            )
        self._reserve_scheduler_job(attempt)
        return self._write(
            scope=EXECUTION_ATTEMPT_SCOPE,
            entity_id=attempt.attempt_ref.ref_id,
            schema_ref=attempt.contract_version,
            object_type="ExecutionAttemptRecord",
            payload=attempt.model_dump(mode="json"),
            expected_revision=expected_revision,
            recorded_at=recorded_at,
        )

    def read_execution_attempt(
        self,
        attempt_id: str,
        *,
        revision: int | None = None,
    ) -> ExecutionAttemptRecord | None:
        record = self._read(
            scope=EXECUTION_ATTEMPT_SCOPE,
            entity_id=attempt_id,
            schema_ref=_EXECUTION_ATTEMPT_SCHEMAS,
            object_type="ExecutionAttemptRecord",
            revision=revision,
        )
        if record is None:
            return None
        attempt = _execution_attempt_from_record(record)
        self._validate_execution_attempt_authority(attempt)
        return attempt

    def read_execution_attempt_history(
        self,
        attempt_id: str,
    ) -> tuple[ExecutionAttemptRecord, ...]:
        latest = self._read(
            scope=EXECUTION_ATTEMPT_SCOPE,
            entity_id=attempt_id,
            schema_ref=_EXECUTION_ATTEMPT_SCHEMAS,
            object_type="ExecutionAttemptRecord",
        )
        if latest is None:
            return ()
        read_revision = getattr(self.store, "read_revision", None)
        if not callable(read_revision):
            raise PersistentTaskAuthorityIntegrityError(
                "persistent authority store cannot read execution attempt history"
            )
        history: list[ExecutionAttemptRecord] = []
        for revision in range(1, latest.revision + 1):
            record = self._read(
                scope=EXECUTION_ATTEMPT_SCOPE,
                entity_id=attempt_id,
                schema_ref=_EXECUTION_ATTEMPT_SCHEMAS,
                object_type="ExecutionAttemptRecord",
                revision=revision,
            )
            if record is None:
                raise PersistentTaskAuthorityIntegrityError(
                    "execution attempt history has a missing revision"
                )
            attempt = _execution_attempt_from_record(record)
            self._validate_execution_attempt_authority(attempt)
            history.append(attempt)
        return tuple(history)

    def _validate_execution_attempt_authority(self, attempt: ExecutionAttemptRecord) -> None:
        admission_id, revision = _parse_authority_snapshot_reference(attempt.authority_snapshot_ref)
        snapshot = self._read(
            scope=TASK_AUTHORITY_SNAPSHOT_SCOPE,
            entity_id=admission_id,
            schema_ref=TASK_AUTHORITY_SNAPSHOT_SCHEMA,
            object_type="PersistentTaskAuthoritySnapshot",
            revision=revision,
        )
        if snapshot is None:
            raise PersistentTaskAuthorityIntegrityError(
                "execution attempt authority snapshot is missing"
            )
        if attempt.authority_snapshot_sha256 != snapshot.payload_sha256:
            raise PersistentTaskAuthorityIntegrityError(
                "execution attempt authority snapshot hash mismatch"
            )
        payload = snapshot.payload.get("object")
        if not isinstance(payload, dict):
            raise PersistentTaskAuthorityIntegrityError(
                "execution attempt authority snapshot object is malformed"
            )
        graph = payload.get("task_graph")
        admission = payload.get("admission")
        package = payload.get("research_decision_package")
        if (
            not isinstance(graph, dict)
            or not isinstance(admission, dict)
            or not isinstance(package, dict)
        ):
            raise PersistentTaskAuthorityIntegrityError(
                "execution attempt authority snapshot components are malformed"
            )
        if graph.get("task_graph_id") != attempt.task_graph_ref.ref_id:
            raise PersistentTaskAuthorityIntegrityError(
                "execution attempt task graph reference mismatch"
            )
        if admission.get("admission_id") != admission_id:
            raise PersistentTaskAuthorityIntegrityError(
                "execution attempt admission reference mismatch"
            )
        if admission.get("admission_state") != "admitted":
            raise PersistentTaskAuthorityIntegrityError(
                "execution attempt requires an admitted TaskGraph"
            )
        if admission.get("task_graph_ref") != attempt.task_graph_ref.ref_id:
            raise PersistentTaskAuthorityIntegrityError(
                "execution attempt admission graph reference mismatch"
            )
        if attempt.task_node_ref.ref_id not in admission.get("task_node_refs", []):
            raise PersistentTaskAuthorityIntegrityError(
                "execution attempt node is not admitted by TaskCenter"
            )
        nodes = graph.get("nodes")
        if not isinstance(nodes, list):
            raise PersistentTaskAuthorityIntegrityError(
                "execution attempt TaskGraph nodes are missing"
            )
        matching_nodes = [
            node
            for node in nodes
            if isinstance(node, dict) and node.get("node_id") == attempt.task_node_ref.ref_id
        ]
        if len(matching_nodes) != 1:
            raise PersistentTaskAuthorityIntegrityError(
                "execution attempt TaskGraph node is missing or ambiguous"
            )
        node = matching_nodes[0]
        if node.get("is_executable") is not True:
            raise PersistentTaskAuthorityIntegrityError(
                "execution attempt TaskGraph node is not executable"
            )
        if node.get("task_ref_id") != attempt.task_ref.ref_id:
            raise PersistentTaskAuthorityIntegrityError(
                "execution attempt task reference does not match TaskGraph node"
            )
        if graph.get("research_decision_package_ref") != attempt.decision_package_ref.ref_id:
            raise PersistentTaskAuthorityIntegrityError(
                "execution attempt decision package does not match TaskGraph"
            )
        if package.get("research_decision_package_id") != attempt.decision_package_ref.ref_id:
            raise PersistentTaskAuthorityIntegrityError(
                "execution attempt decision package is not the persisted package"
            )
        authorization_refs = admission.get("authorization_ticket_refs", [])
        if authorization_refs and attempt.authorization_ref.ref_id not in authorization_refs:
            raise PersistentTaskAuthorityIntegrityError(
                "execution attempt authorization is not admitted by TaskCenter"
            )

    def _validate_execution_attempt_update(
        self,
        current: ExecutionAttemptRecord,
        updated: ExecutionAttemptRecord,
    ) -> None:
        if (
            current.contract_version == EXECUTION_ATTEMPT_CONTRACT_VERSION
            and updated.contract_version == LEGACY_EXECUTION_ATTEMPT_CONTRACT_VERSION
        ):
            raise PersistentTaskAuthorityIntegrityError(
                "execution attempt contract version cannot downgrade"
            )
        invariant_fields = (
            "attempt_ref",
            "attempt_number",
            "task_graph_ref",
            "task_node_ref",
            "task_ref",
            "decision_package_ref",
            "authority_snapshot_ref",
            "authority_snapshot_sha256",
            "authorization_ref",
            "input_refs",
            "input_sha256",
        )
        for field_name in invariant_fields:
            if getattr(current, field_name) != getattr(updated, field_name):
                raise PersistentTaskAuthorityIntegrityError(
                    f"execution attempt {field_name} cannot drift"
                )
        if updated.previous_stage != current.stage:
            raise PersistentTaskAuthorityIntegrityError(
                "execution attempt previous_stage does not match durable current stage"
            )
        if current.run_ref is not None and updated.run_ref != current.run_ref:
            raise PersistentTaskAuthorityIntegrityError("execution attempt run_ref cannot drift")
        if (
            current.scheduler_job_ref is not None
            and updated.scheduler_job_ref != current.scheduler_job_ref
        ):
            raise PersistentTaskAuthorityIntegrityError(
                "execution attempt scheduler job cannot drift"
            )
        if any(ref not in updated.artifact_refs for ref in current.artifact_refs):
            raise PersistentTaskAuthorityIntegrityError(
                "execution attempt artifact refs cannot be removed"
            )
        if current.collected_artifacts:
            if updated.collected_artifacts != current.collected_artifacts:
                raise PersistentTaskAuthorityIntegrityError(
                    "execution attempt collected artifacts cannot drift or be removed"
                )
        elif updated.collected_artifacts and not (
            current.stage is ExecutionLifecycleStage.OBSERVED
            and updated.previous_stage is ExecutionLifecycleStage.OBSERVED
            and updated.stage is ExecutionLifecycleStage.COLLECTED
            and updated.action_kind is ExecutionActionKind.COLLECT
        ):
            raise PersistentTaskAuthorityIntegrityError(
                "collected artifacts can only bind during the original collect transition"
            )
        if (
            current.parser_receipt_ref is not None
            and updated.parser_receipt_ref != current.parser_receipt_ref
        ):
            raise PersistentTaskAuthorityIntegrityError(
                "execution attempt parser receipt cannot drift"
            )
        if (
            current.qualification_result_ref is not None
            and updated.qualification_result_ref != current.qualification_result_ref
        ):
            raise PersistentTaskAuthorityIntegrityError(
                "execution attempt qualification result cannot drift"
            )
        if current.canonical_execution_chain is not None:
            updated_chain = updated.canonical_execution_chain
            if updated_chain is None:
                raise PersistentTaskAuthorityIntegrityError(
                    "execution attempt canonical execution chain cannot be removed"
                )
            current_chain = current.canonical_execution_chain
            stable_chain_fields = (
                "research_decision_package_ref",
                "task_graph_ref",
                "task_ref",
                "submission_request_ref",
                "run_ref",
            )
            if any(
                getattr(current_chain, field_name) != getattr(updated_chain, field_name)
                for field_name in stable_chain_fields
            ):
                raise PersistentTaskAuthorityIntegrityError(
                    "execution attempt canonical execution identity cannot drift"
                )
            try:
                expected_chain = current_chain.with_stage(
                    parser_receipt_ref=updated_chain.parser_receipt_ref,
                    qualification_result_ref=updated_chain.qualification_result_ref,
                )
            except ValueError as exc:
                raise PersistentTaskAuthorityIntegrityError(
                    "execution attempt canonical execution stages cannot drift"
                ) from exc
            if updated_chain != expected_chain:
                raise PersistentTaskAuthorityIntegrityError(
                    "execution attempt canonical execution stages cannot be removed"
                )
        if (
            current.stage
            in {
                ExecutionLifecycleStage.QUALIFIED,
                ExecutionLifecycleStage.FAILED,
                ExecutionLifecycleStage.CANCELLED,
                ExecutionLifecycleStage.BLOCKED,
            }
            and current != updated
        ):
            raise PersistentTaskAuthorityIntegrityError("terminal execution attempt cannot advance")

    def _reserve_scheduler_job(self, attempt: ExecutionAttemptRecord) -> None:
        if attempt.scheduler_job_ref is None:
            return
        payload = {
            "scheduler_job_ref": attempt.scheduler_job_ref.model_dump(mode="json"),
            "task_node_ref": attempt.task_node_ref.model_dump(mode="json"),
            "attempt_ref": attempt.attempt_ref.model_dump(mode="json"),
            "attempt_number": attempt.attempt_number,
        }
        existing = self._read(
            scope=EXECUTION_JOB_BINDING_SCOPE,
            entity_id=attempt.scheduler_job_ref.ref_id,
            schema_ref=EXECUTION_JOB_BINDING_SCHEMA,
            object_type="ExecutionJobBinding",
        )
        if existing is not None:
            if existing.payload.get("object") != payload:
                raise PersistentTaskAuthorityIntegrityError(
                    "scheduler job is already bound to another execution attempt"
                )
            return
        receipt = self._write(
            scope=EXECUTION_JOB_BINDING_SCOPE,
            entity_id=attempt.scheduler_job_ref.ref_id,
            schema_ref=EXECUTION_JOB_BINDING_SCHEMA,
            object_type="ExecutionJobBinding",
            payload=payload,
            expected_revision=0,
            recorded_at=None,
        )
        if receipt.status.value == "conflict":
            raise PersistentTaskAuthorityIntegrityError(
                "scheduler job binding was concurrently claimed"
            )

    def _write(
        self,
        *,
        scope: str,
        entity_id: str,
        schema_ref: str,
        object_type: str,
        payload: dict[str, Any],
        expected_revision: int,
        recorded_at: datetime | None,
    ) -> DurableStateWriteReceipt:
        envelope = {
            "contract_version": "chem_compute_ops.persistent_task_authority.v1",
            "object_type": object_type,
            "object": payload,
            "object_sha256": durable_state_payload_sha256(payload),
        }
        return self.store.compare_and_set(
            DurableStateWriteRequest(
                key=DurableStateKey(scope=scope, entity_id=entity_id),
                schema_ref=schema_ref,
                expected_revision=expected_revision,
                payload=envelope,
                recorded_at=recorded_at or datetime.now(UTC),
            )
        )

    def _read(
        self,
        *,
        scope: str,
        entity_id: str,
        schema_ref: str | tuple[str, ...],
        object_type: str,
        revision: int | None = None,
    ) -> DurableStateRecord | None:
        key = DurableStateKey(scope=scope, entity_id=entity_id)
        if revision is None:
            record = self.store.read(key)
        else:
            read_revision = getattr(self.store, "read_revision", None)
            if not callable(read_revision):
                raise PersistentTaskAuthorityIntegrityError(
                    "persistent authority store cannot read historical revisions"
                )
            record = read_revision(key, revision)
        if record is None:
            return None
        expected_schemas = (schema_ref,) if isinstance(schema_ref, str) else schema_ref
        if record.schema_ref not in expected_schemas:
            raise PersistentTaskAuthorityIntegrityError("persistent authority schema mismatch")
        envelope = record.payload
        if envelope.get("contract_version") != "chem_compute_ops.persistent_task_authority.v1":
            raise PersistentTaskAuthorityIntegrityError("persistent authority contract mismatch")
        if envelope.get("object_type") != object_type:
            raise PersistentTaskAuthorityIntegrityError("persistent authority object type mismatch")
        payload = envelope.get("object")
        if not isinstance(payload, dict):
            raise PersistentTaskAuthorityIntegrityError(
                "persistent authority object is not a mapping"
            )
        if envelope.get("object_sha256") != durable_state_payload_sha256(payload):
            raise PersistentTaskAuthorityIntegrityError("persistent authority object hash mismatch")
        return record


class PersistentExecutionAuthorityResolver:
    """Join decision, TaskCenter, and StateCenter authority from one CAS store.

    The resolver returns receipt metadata only. Typed records stay inside the
    authority boundary and are never passed through to execution handlers.
    """

    def __init__(
        self,
        *,
        decision_resolver: Any,
        task_authority: PersistentTaskAuthority,
        models: PersistentExecutionAuthorityModels,
    ) -> None:
        decision_store = getattr(decision_resolver, "store", None)
        if decision_store is not task_authority.store:
            raise ValueError("decision and task authority must use the same durable state store")
        self.decision_resolver = decision_resolver
        self.task_authority = task_authority
        self.models = models

    @property
    def store(self) -> DurableStateStorePort:
        return self.task_authority.store

    def resolve_execution_context(self, context: dict[str, Any]) -> dict[str, object]:
        models = self.models
        decisions = self.decision_resolver.resolve_decision_bundle(
            research_decision_package_ref=context["research_decision_package_ref"],
            research_decision_package_version=context["research_decision_package_version"],
            research_decision_package_sha256=context["research_decision_package_sha256"],
            method_decision_ref=context["method_decision_ref"],
            method_decision_version=context["method_decision_version"],
            method_decision_sha256=context["method_decision_sha256"],
            modeling_decision_ref=context["modeling_decision_ref"],
            modeling_decision_version=context["modeling_decision_version"],
            modeling_decision_sha256=context["modeling_decision_sha256"],
            parameter_decision_set_refs=context["parameter_decision_set_refs"],
            parameter_decision_set_versions=context["parameter_decision_set_versions"],
            parameter_decision_set_sha256=context["parameter_decision_set_sha256"],
            research_decision_package_model=models.research_decision_package,
            method_decision_model=models.method_decision,
            modeling_decision_model=models.modeling_decision,
            parameter_decision_set_model=models.parameter_decision_set,
        )
        snapshot = self.task_authority.read_authority_snapshot(
            context["task_center_admission_ref"],
            package_model_type=models.research_decision_package,
            campaign_model_type=models.campaign_spec,
            task_graph_model_type=models.task_graph,
            snapshot_ref=context["state_center_snapshot_ref"],
        )
        if snapshot is None:
            raise PersistentTaskAuthorityIntegrityError("task authority snapshot is missing")
        if snapshot.admission.admission_id != context["task_center_admission_ref"]:
            raise PersistentTaskAuthorityIntegrityError(
                "task authority admission reference mismatch"
            )
        graph_payload = snapshot.task_graph.model_dump(mode="json")
        graph_id = graph_payload.get("task_graph_id")
        if graph_id != context["task_graph_ref"]:
            raise PersistentTaskAuthorityIntegrityError(
                "task authority task graph reference mismatch"
            )
        task_node_ref = context["task_node_ref"]
        graph_nodes = graph_payload.get("nodes")
        if not isinstance(graph_nodes, list):
            raise PersistentTaskAuthorityIntegrityError(
                "task authority TaskGraph nodes are missing"
            )
        matching_nodes = [
            node
            for node in graph_nodes
            if isinstance(node, dict) and node.get("node_id") == task_node_ref
        ]
        if not matching_nodes:
            raise PersistentTaskAuthorityIntegrityError(
                "task node is missing from durable TaskGraph"
            )
        if len(matching_nodes) != 1:
            raise PersistentTaskAuthorityIntegrityError(
                "task node reference is ambiguous in durable TaskGraph"
            )
        task_node = matching_nodes[0]
        if task_node.get("is_executable") is not True:
            raise PersistentTaskAuthorityIntegrityError(
                "selected TaskGraph node must be executable"
            )
        if task_node_ref not in snapshot.admission.task_node_refs:
            raise PersistentTaskAuthorityIntegrityError(
                "selected TaskGraph node is not admitted by TaskCenter"
            )
        expected_node_bindings = {
            "research_decision_package_ref": context["research_decision_package_ref"],
            "method_decision_ref": context["method_decision_ref"],
            "modeling_decision_ref": context["modeling_decision_ref"],
            "parameter_decision_set_refs": context["parameter_decision_set_refs"],
        }
        if any(
            task_node.get(field_name) != expected_value
            for field_name, expected_value in expected_node_bindings.items()
        ):
            raise PersistentTaskAuthorityIntegrityError(
                "task node decision bindings do not match execution context"
            )
        graph_context_fields = {
            "decision_authority_source": "decision_authority_source",
            "research_decision_package_version": "research_decision_package_version",
            "research_decision_package_sha256": "research_decision_package_sha256",
            "method_decision_ref": "method_decision_ref",
            "method_decision_version": "method_decision_version",
            "method_decision_sha256": "method_decision_sha256",
            "modeling_decision_ref": "modeling_decision_ref",
            "modeling_decision_version": "modeling_decision_version",
            "modeling_decision_sha256": "modeling_decision_sha256",
            "parameter_decision_set_refs": "parameter_decision_set_refs",
            "parameter_decision_set_versions": "parameter_decision_set_versions",
            "parameter_decision_set_sha256": "parameter_decision_set_sha256",
        }
        for graph_field, context_field in graph_context_fields.items():
            if graph_field == "decision_authority_source":
                if graph_payload.get(graph_field) != "durable_authority":
                    raise PersistentTaskAuthorityIntegrityError(
                        "task authority graph decision bindings are fixture projections"
                    )
                continue
            if graph_payload.get(graph_field) != context[context_field]:
                raise PersistentTaskAuthorityIntegrityError(
                    f"task authority {graph_field} does not match execution context"
                )
        expected_ref = authority_snapshot_ref(snapshot.admission.admission_id, snapshot.revision)
        if context["state_center_snapshot_ref"] != expected_ref:
            raise PersistentTaskAuthorityIntegrityError(
                "state authority snapshot reference mismatch"
            )
        if context["state_center_snapshot_sha256"].lower() != snapshot.payload_sha256.lower():
            raise PersistentTaskAuthorityIntegrityError("state authority snapshot hash mismatch")
        if (
            snapshot.research_decision_package.model_dump(mode="json").get(
                "research_decision_package_id"
            )
            != context["research_decision_package_ref"]
        ):
            raise PersistentTaskAuthorityIntegrityError("task authority package reference mismatch")
        if (
            snapshot.admission.research_decision_package_ref
            != context["research_decision_package_ref"]
        ):
            raise PersistentTaskAuthorityIntegrityError("admission package reference mismatch")
        package_binding = decisions.get("research_decision_package")
        if not isinstance(package_binding, dict):
            raise PersistentTaskAuthorityIntegrityError(
                "decision authority package binding is missing"
            )
        package_record = package_binding.get("record")
        package_model = package_binding.get("model")
        if (
            getattr(package_record, "decision_ref", None)
            != context["research_decision_package_ref"]
            or getattr(package_record, "version", None)
            != context["research_decision_package_version"]
            or getattr(package_record, "content_sha256", None)
            != context["research_decision_package_sha256"]
        ):
            raise PersistentTaskAuthorityIntegrityError(
                "decision authority package binding does not match context"
            )
        package_dump = getattr(package_model, "model_dump", None)
        snapshot_dump = getattr(snapshot.research_decision_package, "model_dump", None)
        if (
            not callable(package_dump)
            or not callable(snapshot_dump)
            or package_dump(mode="json") != snapshot_dump(mode="json")
        ):
            raise PersistentTaskAuthorityIntegrityError(
                "decision authority package content does not match task snapshot"
            )
        try:
            decision_consumption = _decision_consumption_from_resolution(decisions)
        except (TypeError, ValueError, KeyError) as exc:
            raise PersistentTaskAuthorityIntegrityError(
                "decision authority consumption binding is malformed"
            ) from exc
        return {
            "decisions": decisions,
            "decision_consumption": decision_consumption.model_dump(mode="json"),
            "task_graph_ref": graph_id,
            "task_node_ref": task_node_ref,
            "task_ref_id": task_node.get("task_ref_id"),
            "task_ref_type": task_node.get("task_ref_type", "calculation_task"),
            "engine_family": task_node.get("engine_family"),
            "owner_package": task_node.get("owner_package"),
            "task_center_admission_ref": snapshot.admission.admission_id,
            "authorization_ticket_refs": list(snapshot.admission.authorization_ticket_refs),
            "state_center_snapshot_ref": expected_ref,
            "state_center_snapshot_sha256": snapshot.payload_sha256,
            "task_authority_revision": snapshot.revision,
        }


def _decision_consumption_from_resolution(
    decisions: dict[str, object],
) -> ScientificDecisionConsumption:
    def binding(
        kind: Literal[
            "research_decision_package",
            "method_decision",
            "modeling_decision",
            "parameter_decision_set",
        ],
        item: object,
    ) -> ScientificDecisionBinding:
        if not isinstance(item, dict):
            raise TypeError(f"missing {kind} decision binding")
        record = item["record"]
        return ScientificDecisionBinding(
            decision_kind=kind,
            decision_ref=record.decision_ref,
            version=record.version,
            content_sha256=record.content_sha256,
            payload=record.payload,
        )

    parameter_items = decisions.get("parameter_decision_sets")
    if not isinstance(parameter_items, list):
        raise TypeError("parameter decision bindings are missing")
    return ScientificDecisionConsumption.issue(
        research_decision_package=binding(
            "research_decision_package", decisions.get("research_decision_package")
        ),
        method_decision=binding("method_decision", decisions.get("method_decision")),
        modeling_decision=binding("modeling_decision", decisions.get("modeling_decision")),
        parameter_decision_sets=[
            binding("parameter_decision_set", item) for item in parameter_items
        ],
    )


def _typed_payload(
    model: BaseModel,
    *,
    expected_module: str,
    expected_name: str,
) -> dict[str, Any]:
    model_type = type(model)
    if model_type.__module__ != expected_module or model_type.__name__ != expected_name:
        raise PersistentTaskAuthorityIntegrityError("unexpected authority model type")
    try:
        model = model_type.model_validate(model.model_dump(mode="python"))
    except (ValidationError, TypeError, ValueError) as exc:
        raise PersistentTaskAuthorityIntegrityError(
            "authority model failed canonical revalidation"
        ) from exc
    payload = model.model_dump(mode="json")
    if not isinstance(payload, dict):
        raise PersistentTaskAuthorityIntegrityError("authority model payload must be a mapping")
    return payload


def _restore_typed_model(
    record: DurableStateRecord,
    *,
    model_type: type[T],
    expected_module: str,
    expected_name: str,
    identity_field: str,
    identity_value: str | None,
) -> T:
    if model_type.__module__ != expected_module or model_type.__name__ != expected_name:
        raise PersistentTaskAuthorityIntegrityError("unexpected authority restore type")
    payload = record.payload["object"]
    if payload.get(identity_field) != identity_value:
        raise PersistentTaskAuthorityIntegrityError("persistent authority identity mismatch")
    try:
        return model_type.model_validate(payload)
    except (ValidationError, TypeError, ValueError) as exc:
        raise PersistentTaskAuthorityIntegrityError(
            "persistent authority model validation failed"
        ) from exc


def _restore_payload(
    envelope: dict[str, Any],
    field_name: str,
    model_type: type[T],
    expected_module: str,
    expected_name: str,
) -> T:
    payload = envelope.get(field_name)
    if not isinstance(payload, dict):
        raise PersistentTaskAuthorityIntegrityError(f"persistent authority {field_name} is missing")
    if model_type.__module__ != expected_module or model_type.__name__ != expected_name:
        raise PersistentTaskAuthorityIntegrityError("unexpected authority restore type")
    try:
        return model_type.model_validate(payload)
    except (ValidationError, TypeError, ValueError) as exc:
        raise PersistentTaskAuthorityIntegrityError(
            f"persistent authority {field_name} validation failed"
        ) from exc


def _validate_snapshot_refs(
    *,
    package_payload: dict[str, Any],
    campaign_payload: dict[str, Any],
    graph_payload: dict[str, Any],
    admission: TaskCenterAdmissionRecordModel,
    transition: StateTransitionRecordModel,
    explanation: StateExplanationModel,
) -> None:
    package_id = _required_string(package_payload, "research_decision_package_id")
    campaign_id = _required_string(campaign_payload, "campaign_id")
    graph_id = _required_string(graph_payload, "task_graph_id")
    if admission.research_decision_package_ref != package_id:
        raise PersistentTaskAuthorityIntegrityError("snapshot package ref mismatch")
    if admission.campaign_ref != campaign_id or admission.task_graph_ref != graph_id:
        raise PersistentTaskAuthorityIntegrityError("snapshot campaign or graph ref mismatch")
    if campaign_payload.get("research_decision_package_ref") != package_id:
        raise PersistentTaskAuthorityIntegrityError("snapshot campaign package ref mismatch")
    if campaign_payload.get("task_graph_ref") != graph_id:
        raise PersistentTaskAuthorityIntegrityError("snapshot campaign graph ref mismatch")
    if graph_payload.get("research_decision_package_ref") != package_id:
        raise PersistentTaskAuthorityIntegrityError("snapshot graph package ref mismatch")
    if graph_payload.get("campaign_ref") != campaign_id:
        raise PersistentTaskAuthorityIntegrityError("snapshot graph campaign ref mismatch")
    if transition.authoritative_ref != graph_id:
        raise PersistentTaskAuthorityIntegrityError("snapshot transition ref mismatch")
    if transition.blockers != admission.blockers:
        raise PersistentTaskAuthorityIntegrityError("snapshot transition blockers mismatch")
    if transition.next_actions != admission.next_actions:
        raise PersistentTaskAuthorityIntegrityError("snapshot transition next_actions mismatch")
    if transition.evidence_refs != admission.evidence_expectation_refs:
        raise PersistentTaskAuthorityIntegrityError("snapshot transition evidence refs mismatch")
    if explanation.authoritative_ref != graph_id:
        raise PersistentTaskAuthorityIntegrityError("snapshot explanation ref mismatch")
    if explanation.metadata.get("admission_id") != admission.admission_id:
        raise PersistentTaskAuthorityIntegrityError("snapshot explanation admission ref mismatch")
    if explanation.blockers != admission.blockers:
        raise PersistentTaskAuthorityIntegrityError("snapshot explanation blockers mismatch")
    if explanation.next_actions != admission.next_actions:
        raise PersistentTaskAuthorityIntegrityError("snapshot explanation next_actions mismatch")
    if explanation.evidence_refs != admission.evidence_expectation_refs:
        raise PersistentTaskAuthorityIntegrityError("snapshot explanation evidence refs mismatch")


def _revalidate_snapshot_chain(
    *,
    research_decision_package: BaseModel,
    campaign_spec: BaseModel,
    task_graph: BaseModel,
    admission: TaskCenterAdmissionRecordModel,
    transition: StateTransitionRecordModel,
    explanation: StateExplanationModel,
) -> None:
    try:
        cast(Any, task_graph).validate_source_binding(research_decision_package, campaign_spec)
        request = TaskCenterAdmissionRequest(
            admission_id=admission.admission_id,
            research_decision_package=research_decision_package,
            campaign_spec=campaign_spec,
            task_graph=task_graph,
            research_decision_package_ref=admission.research_decision_package_ref,
            campaign_ref=admission.campaign_ref,
            task_graph_ref=admission.task_graph_ref,
            task_node_refs=admission.task_node_refs,
            node_payloads=list(cast(Any, campaign_spec).domain_nodes),
            authorization_ticket_refs=admission.authorization_ticket_refs,
            artifact_expectation_refs=admission.artifact_expectation_refs,
            provenance_expectation_refs=admission.provenance_expectation_refs,
            evidence_expectation_refs=admission.evidence_expectation_refs,
            requested_side_effect_level=admission.requested_side_effect_level,
            qualification_ceiling=admission.qualification_ceiling,
            operator=admission.operator,
        )
        expected_admission = admit_task_graph_to_task_center(request)
    except (AttributeError, TypeError, ValueError, ValidationError) as exc:
        raise PersistentTaskAuthorityIntegrityError(
            "authority snapshot chain failed canonical revalidation"
        ) from exc
    expected_payload = expected_admission.model_dump(mode="json")
    actual_payload = admission.model_dump(mode="json")
    expected_payload.pop("entered_at", None)
    actual_payload.pop("entered_at", None)
    if expected_payload != actual_payload:
        raise PersistentTaskAuthorityIntegrityError(
            "authority snapshot admission failed canonical revalidation"
        )
    try:
        _revalidate_state_transition(transition)
        _revalidate_state_explanation(explanation)
    except (TypeError, ValueError, ValidationError) as exc:
        raise PersistentTaskAuthorityIntegrityError(
            "authority snapshot state failed canonical revalidation"
        ) from exc


def _required_string(payload: dict[str, Any], field_name: str) -> str:
    value = payload.get(field_name)
    if not isinstance(value, str) or not value.strip():
        raise PersistentTaskAuthorityIntegrityError(f"{field_name} is required")
    return value


def _revalidate_model(model: object, expected_module: str, expected_name: str) -> BaseModel:
    model_type = cast(type[BaseModel], type(model))
    if model_type.__module__ != expected_module or model_type.__name__ != expected_name:
        raise PersistentTaskAuthorityIntegrityError("unexpected authority model type")
    try:
        return model_type.model_validate(cast(BaseModel, model).model_dump(mode="python"))
    except (AttributeError, ValidationError, TypeError, ValueError) as exc:
        raise PersistentTaskAuthorityIntegrityError(
            "authority model failed canonical revalidation"
        ) from exc


def _revalidate_state_transition(transition: StateTransitionRecordModel) -> None:
    payload = transition.model_dump(mode="python")
    payload.pop("entered_at", None)
    payload.pop("transition_state", None)
    payload.pop("forbidden_outputs", None)
    try:
        request = StateTransitionRequest.model_validate(payload)
        rebuilt = record_state_transition(request)
    except (ValidationError, TypeError, ValueError) as exc:
        raise PersistentTaskAuthorityIntegrityError(
            "state transition failed canonical revalidation"
        ) from exc
    if rebuilt.transition_state != transition.transition_state:
        raise PersistentTaskAuthorityIntegrityError("state transition status mismatch")


def _revalidate_state_explanation(explanation: StateExplanationModel) -> None:
    if explanation.current_state in {
        "accepted_claim",
        "capability_promoted",
        "external_release",
        "final_domain_input",
        "final_success",
        "scientific_conclusion",
    }:
        raise PersistentTaskAuthorityIntegrityError(
            "state explanation is outside the local authority boundary"
        )
    if explanation.current_state == "blocked" and not explanation.next_actions:
        raise PersistentTaskAuthorityIntegrityError("blocked state requires next_actions")


def _state_explanation_entity_id(explanation: StateExplanationModel) -> str:
    admission_id = explanation.metadata.get("admission_id")
    return f"{explanation.authoritative_ref}:{admission_id or 'unscoped'}"


def _model_payload_without_fields(model: BaseModel, fields: set[str]) -> dict[str, Any]:
    payload = model.model_dump(mode="json")
    for field in fields:
        payload.pop(field, None)
    return payload


def _parse_authority_snapshot_reference(reference: str) -> tuple[str, int]:
    prefix, separator, revision_text = reference.rpartition(":r")
    if (
        not separator
        or not prefix.startswith(f"{TASK_AUTHORITY_SNAPSHOT_SCOPE}:")
        or not revision_text.isdigit()
    ):
        raise PersistentTaskAuthorityIntegrityError(
            "execution attempt authority snapshot reference is malformed"
        )
    admission_id = prefix.split(":", 1)[1]
    revision = int(revision_text)
    if (
        not admission_id
        or revision < 1
        or reference != authority_snapshot_ref(admission_id, revision)
    ):
        raise PersistentTaskAuthorityIntegrityError(
            "execution attempt authority snapshot reference is malformed"
        )
    return admission_id, revision


def _execution_attempt_from_record(record: DurableStateRecord) -> ExecutionAttemptRecord:
    payload = record.payload.get("object")
    if not isinstance(payload, dict):
        raise PersistentTaskAuthorityIntegrityError(
            "persistent execution attempt object is not a mapping"
        )
    if record.schema_ref != payload.get("contract_version"):
        raise PersistentTaskAuthorityIntegrityError(
            "persistent execution attempt schema does not match payload contract version"
        )
    try:
        attempt = ExecutionAttemptRecord.model_validate(payload)
    except (ValidationError, TypeError, ValueError) as exc:
        raise PersistentTaskAuthorityIntegrityError(
            "persistent execution attempt failed canonical validation"
        ) from exc
    if attempt.attempt_ref.ref_id != record.key.entity_id:
        raise PersistentTaskAuthorityIntegrityError(
            "persistent execution attempt identity mismatch"
        )
    return attempt


__all__ = [
    "EXECUTION_ATTEMPT_SCHEMA",
    "EXECUTION_ATTEMPT_SCOPE",
    "EXECUTION_JOB_BINDING_SCHEMA",
    "EXECUTION_JOB_BINDING_SCOPE",
    "RESEARCH_DECISION_PACKAGE_SCOPE",
    "STATE_EXPLANATION_SCOPE",
    "STATE_TRANSITION_SCOPE",
    "TASK_AUTHORITY_SNAPSHOT_SCOPE",
    "TASK_CENTER_SCOPE",
    "PersistentTaskAuthority",
    "PersistentTaskAuthorityChainResult",
    "PersistentTaskAuthorityIntegrityError",
    "PersistentTaskAuthoritySnapshot",
]
