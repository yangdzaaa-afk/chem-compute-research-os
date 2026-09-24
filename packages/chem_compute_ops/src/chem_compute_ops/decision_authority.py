from __future__ import annotations

import json
from datetime import UTC, datetime
from hashlib import sha256
from typing import Literal

from chem_compute_core.durable_state import (
    DurableStateKey,
    DurableStateStorePort,
    DurableStateWriteReceipt,
    DurableStateWriteRequest,
    durable_state_payload_sha256,
)
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

DecisionKind = Literal[
    "research_decision_package",
    "method_decision",
    "modeling_decision",
    "parameter_decision_set",
]
DecisionStatus = Literal["active", "revoked"]
DECISION_AUTHORITY_SCHEMA = "chem_compute_ops.decision_authority.v1"
DECISION_ID_FIELDS: dict[str, str] = {
    "research_decision_package": "research_decision_package_id",
    "method_decision": "method_decision_id",
    "modeling_decision": "modeling_decision_id",
    "parameter_decision_set": "parameter_decision_set_id",
}


class DecisionAuthorityError(ValueError):
    """A decision authority record is absent, revoked, malformed, or misbound."""


class DecisionAuthorityRecord(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: Literal["chem_compute_ops.decision_authority.v1"] = (
        "chem_compute_ops.decision_authority.v1"
    )
    decision_kind: DecisionKind
    decision_ref: str = Field(min_length=1)
    version: int = Field(ge=1)
    status: DecisionStatus = "active"
    payload: dict[str, object]
    content_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    issuer_ref: str = Field(min_length=1)
    source_refs: list[str] = Field(min_length=1)
    supersedes_ref: str | None = None
    issued_at: datetime
    revoked_at: datetime | None = None
    revocation_reason: str | None = None

    @model_validator(mode="after")
    def validate_record(self) -> DecisionAuthorityRecord:
        if self.decision_ref != self.decision_ref.strip():
            raise ValueError("decision_ref must be normalized")
        if self.issuer_ref != self.issuer_ref.strip():
            raise ValueError("issuer_ref must be normalized")
        if not self.source_refs or any(not ref.strip() for ref in self.source_refs):
            raise ValueError("source_refs must be non-empty strings")
        if len(self.source_refs) != len(set(self.source_refs)):
            raise ValueError("source_refs must not contain duplicates")
        if self.issued_at.tzinfo is None or self.issued_at.utcoffset() is None:
            raise ValueError("issued_at must be timezone-aware")
        expected_id = self.payload.get(DECISION_ID_FIELDS[self.decision_kind])
        if expected_id != self.decision_ref:
            raise ValueError("decision payload identity mismatch")
        if self.content_sha256 != decision_content_sha256(
            self.decision_kind, self.decision_ref, self.version, self.payload
        ):
            raise ValueError("decision content hash mismatch")
        if self.status == "active":
            if self.revoked_at is not None or self.revocation_reason is not None:
                raise ValueError("active decision cannot carry revocation metadata")
        elif (
            self.revoked_at is None
            or self.revoked_at.tzinfo is None
            or self.revoked_at.utcoffset() is None
            or not self.revocation_reason
            or not self.revocation_reason.strip()
        ):
            raise ValueError("revoked decision requires timestamp and reason")
        return self


class DecisionAuthorityResolver:
    """Versioned, revocable decision records stored through the shared CAS port."""

    def __init__(self, *, store: DurableStateStorePort) -> None:
        self.store = store

    @property
    def store_identity(self) -> int:
        """Process-local identity used to reject split authority stores."""
        return id(self.store)

    def write_decision(
        self,
        *,
        decision_kind: DecisionKind,
        decision: BaseModel,
        version: int,
        issuer_ref: str,
        source_refs: list[str],
        expected_store_revision: int = 0,
        supersedes_ref: str | None = None,
        issued_at: datetime | None = None,
    ) -> DurableStateWriteReceipt:
        payload = _canonical_model_payload(decision)
        decision_ref = payload.get(DECISION_ID_FIELDS[decision_kind])
        if not isinstance(decision_ref, str) or not decision_ref.strip():
            raise DecisionAuthorityError("decision identity is missing")
        record = DecisionAuthorityRecord(
            decision_kind=decision_kind,
            decision_ref=decision_ref,
            version=version,
            payload=payload,
            content_sha256=decision_content_sha256(
                decision_kind, decision_ref, version, payload
            ),
            issuer_ref=issuer_ref,
            source_refs=source_refs,
            supersedes_ref=supersedes_ref,
            issued_at=issued_at or datetime.now(UTC),
        )
        return self.store.compare_and_set(
            DurableStateWriteRequest(
                key=_decision_key(decision_kind, decision_ref, version),
                schema_ref=DECISION_AUTHORITY_SCHEMA,
                expected_revision=expected_store_revision,
                payload={
                    "object_type": "DecisionAuthorityRecord",
                    "object": record.model_dump(mode="json"),
                    "object_sha256": durable_state_payload_sha256(record.model_dump(mode="json")),
                },
                recorded_at=issued_at or datetime.now(UTC),
            )
        )

    def resolve(
        self,
        *,
        decision_kind: DecisionKind,
        decision_ref: str,
        version: int,
        expected_content_sha256: str,
        model_type: type[BaseModel],
    ) -> tuple[DecisionAuthorityRecord, BaseModel, int]:
        state = self.store.read(_decision_key(decision_kind, decision_ref, version))
        if state is None:
            raise DecisionAuthorityError("decision authority record is missing")
        if state.schema_ref != DECISION_AUTHORITY_SCHEMA:
            raise DecisionAuthorityError("decision authority schema mismatch")
        envelope = state.payload
        payload = envelope.get("object")
        if envelope.get("object_type") != "DecisionAuthorityRecord" or not isinstance(
            payload, dict
        ):
            raise DecisionAuthorityError("decision authority envelope is malformed")
        if envelope.get("object_sha256") != durable_state_payload_sha256(payload):
            raise DecisionAuthorityError("decision authority envelope hash mismatch")
        try:
            record = DecisionAuthorityRecord.model_validate(payload)
        except (ValidationError, TypeError, ValueError) as exc:
            raise DecisionAuthorityError("decision authority record is invalid") from exc
        if (
            record.decision_kind != decision_kind
            or record.decision_ref != decision_ref
            or record.version != version
            or record.content_sha256 != expected_content_sha256
        ):
            raise DecisionAuthorityError("decision authority binding mismatch")
        if record.status != "active":
            raise DecisionAuthorityError("decision authority record is revoked")
        if model_type.__name__ != _expected_model_name(decision_kind):
            raise DecisionAuthorityError("decision model type mismatch")
        try:
            model = model_type.model_validate(record.payload)
        except (ValidationError, TypeError, ValueError) as exc:
            raise DecisionAuthorityError("decision model validation failed") from exc
        return record, model, state.revision

    def resolve_decision_bundle(
        self,
        *,
        research_decision_package_ref: str,
        research_decision_package_version: int,
        research_decision_package_sha256: str,
        method_decision_ref: str,
        method_decision_version: int,
        method_decision_sha256: str,
        modeling_decision_ref: str,
        modeling_decision_version: int,
        modeling_decision_sha256: str,
        parameter_decision_set_refs: list[str],
        parameter_decision_set_versions: list[int],
        parameter_decision_set_sha256: list[str],
        research_decision_package_model: type[BaseModel],
        method_decision_model: type[BaseModel],
        modeling_decision_model: type[BaseModel],
        parameter_decision_set_model: type[BaseModel],
    ) -> dict[str, object]:
        """Resolve and cross-bind the four decisions used by an execution.

        The resolver owns the cross-reference invariant so routers and domain
        handlers cannot silently accept four independently valid but unrelated
        decision records.
        """
        if len(parameter_decision_set_refs) != len(parameter_decision_set_versions):
            raise DecisionAuthorityError("parameter decision version count mismatch")
        if len(parameter_decision_set_refs) != len(parameter_decision_set_sha256):
            raise DecisionAuthorityError("parameter decision hash count mismatch")
        package_record, package, package_revision = self.resolve(
            decision_kind="research_decision_package",
            decision_ref=research_decision_package_ref,
            version=research_decision_package_version,
            expected_content_sha256=research_decision_package_sha256,
            model_type=research_decision_package_model,
        )
        method_record, method, method_revision = self.resolve(
            decision_kind="method_decision",
            decision_ref=method_decision_ref,
            version=method_decision_version,
            expected_content_sha256=method_decision_sha256,
            model_type=method_decision_model,
        )
        modeling_record, modeling, modeling_revision = self.resolve(
            decision_kind="modeling_decision",
            decision_ref=modeling_decision_ref,
            version=modeling_decision_version,
            expected_content_sha256=modeling_decision_sha256,
            model_type=modeling_decision_model,
        )
        parameter_items: list[dict[str, object]] = []
        for ref, version, digest in zip(
            parameter_decision_set_refs,
            parameter_decision_set_versions,
            parameter_decision_set_sha256,
            strict=True,
        ):
            record, model, revision = self.resolve(
                decision_kind="parameter_decision_set",
                decision_ref=ref,
                version=version,
                expected_content_sha256=digest,
                model_type=parameter_decision_set_model,
            )
            parameter_items.append(
                {"record": record, "model": model, "revision": revision}
            )

        expected_method = getattr(package, "method_decision_ref", None)
        expected_modeling = getattr(package, "modeling_decision_ref", None)
        expected_parameters = getattr(package, "parameter_decision_set_refs", None)
        if expected_method != method_decision_ref:
            raise DecisionAuthorityError("research decision package method ref mismatch")
        if expected_modeling != modeling_decision_ref:
            raise DecisionAuthorityError("research decision package modeling ref mismatch")
        if list(expected_parameters or []) != parameter_decision_set_refs:
            raise DecisionAuthorityError(
                "research decision package parameter refs mismatch"
            )
        expected_workflow_ref = getattr(package, "selected_workflow_ref", None)
        expected_workflow_type = getattr(package, "selected_workflow_type", None)
        if not isinstance(expected_workflow_ref, str) or not expected_workflow_ref:
            raise DecisionAuthorityError(
                "research decision package selected workflow ref is missing"
            )
        if not isinstance(expected_workflow_type, str) or not expected_workflow_type:
            raise DecisionAuthorityError(
                "research decision package selected workflow type is missing"
            )
        decision_bindings = [
            ("method decision", method),
            ("modeling decision", modeling),
            *[
                ("parameter decision set", item["model"])
                for item in parameter_items
            ],
        ]
        for label, decision_model in decision_bindings:
            if (
                getattr(decision_model, "selected_workflow_ref", None)
                != expected_workflow_ref
            ):
                raise DecisionAuthorityError(
                    f"{label} selected workflow ref mismatch"
                )
            if (
                getattr(decision_model, "selected_workflow_type", None)
                != expected_workflow_type
            ):
                raise DecisionAuthorityError(
                    f"{label} selected workflow type mismatch"
                )
        return {
            "research_decision_package": {
                "record": package_record,
                "model": package,
                "revision": package_revision,
            },
            "method_decision": {
                "record": method_record,
                "model": method,
                "revision": method_revision,
            },
            "modeling_decision": {
                "record": modeling_record,
                "model": modeling,
                "revision": modeling_revision,
            },
            "parameter_decision_sets": parameter_items,
        }

    def revoke(
        self,
        *,
        decision_kind: DecisionKind,
        decision_ref: str,
        version: int,
        reason: str,
        expected_store_revision: int,
        revoked_at: datetime | None = None,
    ) -> DurableStateWriteReceipt:
        current = self.store.read(_decision_key(decision_kind, decision_ref, version))
        if current is None or current.schema_ref != DECISION_AUTHORITY_SCHEMA:
            raise DecisionAuthorityError("decision authority record is missing")
        payload = current.payload.get("object")
        if not isinstance(payload, dict):
            raise DecisionAuthorityError("decision authority envelope is malformed")
        if current.payload.get("object_sha256") != durable_state_payload_sha256(payload):
            raise DecisionAuthorityError("decision authority envelope hash mismatch")
        record = DecisionAuthorityRecord.model_validate(payload)
        if record.status == "revoked":
            raise DecisionAuthorityError("decision authority record is already revoked")
        revoked = record.model_copy(
            update={
                "status": "revoked",
                "revoked_at": revoked_at or datetime.now(UTC),
                "revocation_reason": reason,
            }
        )
        revoked = DecisionAuthorityRecord.model_validate(revoked.model_dump(mode="python"))
        revoked_payload = revoked.model_dump(mode="json")
        return self.store.compare_and_set(
            DurableStateWriteRequest(
                key=current.key,
                schema_ref=DECISION_AUTHORITY_SCHEMA,
                expected_revision=expected_store_revision,
                payload={
                    "object_type": "DecisionAuthorityRecord",
                    "object": revoked_payload,
                    "object_sha256": durable_state_payload_sha256(revoked_payload),
                },
                recorded_at=revoked_at or datetime.now(UTC),
            )
        )


def decision_content_sha256(
    decision_kind: DecisionKind,
    decision_ref: str,
    version: int,
    payload: dict[str, object],
) -> str:
    canonical = json.dumps(
        {
            "decision_kind": decision_kind,
            "decision_ref": decision_ref,
            "version": version,
            "payload": payload,
        },
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    ).encode("utf-8")
    return sha256(canonical).hexdigest()


def _decision_key(decision_kind: DecisionKind, decision_ref: str, version: int) -> DurableStateKey:
    return DurableStateKey(
        scope=f"decision_authority:{decision_kind}",
        entity_id=f"{decision_ref}@v{version}",
    )


def _canonical_model_payload(model: BaseModel) -> dict[str, object]:
    try:
        checked = type(model).model_validate(model.model_dump(mode="python"))
    except (AttributeError, ValidationError, TypeError, ValueError) as exc:
        raise DecisionAuthorityError("decision model failed canonical revalidation") from exc
    payload = checked.model_dump(mode="json")
    if not isinstance(payload, dict):
        raise DecisionAuthorityError("decision model payload must be an object")
    return payload


def _expected_model_name(decision_kind: DecisionKind) -> str:
    return {
        "research_decision_package": "ResearchDecisionPackageModel",
        "method_decision": "MethodDecisionModel",
        "modeling_decision": "ModelingDecisionModel",
        "parameter_decision_set": "ParameterDecisionSetModel",
    }[decision_kind]


__all__ = [
    "DECISION_AUTHORITY_SCHEMA",
    "DecisionAuthorityError",
    "DecisionAuthorityRecord",
    "DecisionAuthorityResolver",
    "DecisionKind",
    "decision_content_sha256",
]
