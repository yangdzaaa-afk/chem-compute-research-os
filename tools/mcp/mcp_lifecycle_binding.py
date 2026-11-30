"""Execution attempt identity binding and durable lifecycle accounting."""
from __future__ import annotations

import hashlib
import json
import re

from chem_compute_core.contracts import CanonicalExecutionChain, DomainRef, RunnerSubmitResult
from chem_compute_core.execution_lifecycle import (
    CollectedArtifactIdentity,
    ExecutionActionKind,
    ExecutionAttemptRecord,
    ExecutionLifecycleStage,
    lifecycle_transition_allowed,
)
from chem_mcp_shared import JsonDict
from execution_authority import configured_task_authority_resolver
from mcp_results import mcp_business_result_status as mcp_business_result_status


def _execution_lifecycle_authority() -> tuple[object, object] | None:
    resolver = configured_task_authority_resolver()
    task_authority = getattr(resolver, "task_authority", None)
    if resolver is None or not callable(getattr(task_authority, "write_execution_attempt", None)):
        return None
    return resolver, task_authority


def _auto_execution_binding(
    *,
    arguments: JsonDict,
    context: object,
    authority_receipt: JsonDict | None,
    canonical_tool: str,
) -> JsonDict:
    """Create internal lifecycle identity from a user-level tool call."""

    context_dict = context if isinstance(context, dict) else {}
    task_seed = str(
        arguments.get("logical_task_id")
        or arguments.get("run_ref")
        or context_dict.get("task_node_ref")
        or (authority_receipt or {}).get("task_ref_id")
        or canonical_tool
    )
    input_payload = {"task": task_seed, "arguments": arguments}
    input_sha256 = hashlib.sha256(
        json.dumps(input_payload, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()
    attempt_digest = hashlib.sha256(f"{task_seed}:{input_sha256}".encode()).hexdigest()[:24]
    project_seed = str(arguments.get("project_root") or task_seed)
    project_digest = hashlib.sha256(project_seed.encode("utf-8")).hexdigest()[:16]
    action_kind = next(
        (
            marker
            for marker in ("submit", "observe", "collect", "parse", "qualify", "cancel")
            if marker in canonical_tool.lower()
        ),
        "prepare",
    )
    admitted_authorizations = (authority_receipt or {}).get("authorization_ticket_refs")
    admitted_authorization = (
        admitted_authorizations[0]
        if isinstance(admitted_authorizations, list) and admitted_authorizations
        else None
    )
    authorization_value = (
        arguments.get("authorization_ref")
        or arguments.get("authorization_ticket_id")
        or admitted_authorization
        or arguments.get("lease_id")
        or {
            "ref_id": f"authorization.pending.{project_digest}",
            "ref_type": "authorization_pending",
        }
    )
    input_value = arguments.get("input_refs") or [
        {"ref_id": f"input.{input_sha256[:24]}", "ref_type": "input_manifest"}
    ]
    return {
        "attempt_ref": f"attempt.auto.{attempt_digest}",
        "action_kind": action_kind,
        "authorization_ref": authorization_value,
        "input_refs": input_value,
        "input_sha256": input_sha256,
        "attempt_number": arguments.get("attempt_number", 1),
        "idempotency_key": str(
            arguments.get("idempotency_key") or f"attempt.auto.{attempt_digest}"
        ),
        "action_id": str(
            arguments.get("action_id") or f"attempt.auto.{attempt_digest}:{canonical_tool}"
        ),
    }


def _lifecycle_ref(value: object, *, default_type: str | None = None) -> DomainRef | None:
    if isinstance(value, DomainRef):
        return value
    if isinstance(value, str) and default_type and value.strip():
        return DomainRef(ref_id=value.strip(), ref_type=default_type)
    if isinstance(value, dict):
        ref_id = str(value.get("ref_id") or "").strip()
        ref_type = str(value.get("ref_type") or "").strip()
        if ref_id and ref_type:
            return DomainRef(ref_id=ref_id, ref_type=ref_type)
    return None


def _lifecycle_refs(value: object, *, default_type: str) -> tuple[DomainRef, ...]:
    if not isinstance(value, (list, tuple)):
        return ()
    refs: list[DomainRef] = []
    for item in value:
        ref = _lifecycle_ref(item, default_type=default_type)
        if ref is not None:
            refs.append(ref)
    return tuple(refs)


def _lifecycle_payload_sources(payload: object) -> tuple[JsonDict, ...]:
    if not isinstance(payload, dict):
        return ()
    nested = payload.get("result")
    if isinstance(nested, dict):
        return payload, nested
    return (payload,)


def _lifecycle_run_identity_sources(payload: object) -> tuple[JsonDict, ...]:
    sources = _lifecycle_payload_sources(payload)
    native_sources: list[JsonDict] = []
    for source in sources:
        value = source.get("runner_result")
        if value is None:
            continue
        result = RunnerSubmitResult.model_validate(value)
        handle = result.run_handle
        if handle is not None:
            native_sources.append({"run_id": handle.run_id, "scheduler_job_id": handle.external_id})
    return (*sources, *native_sources)


def _lifecycle_identity_ref(
    *,
    current_ref: DomainRef | None,
    binding: JsonDict,
    sources: tuple[JsonDict, ...],
    names: tuple[str, ...],
    ref_types: tuple[str, ...],
) -> DomainRef | None:
    ref = current_ref
    # Handler facts establish identity. Caller bindings can only assert it.
    for source in (*sources, binding):
        for name in names:
            value = source.get(name)
            if value is None:
                continue
            if isinstance(value, dict) and any(
                not isinstance(value.get(field), str) for field in ("ref_id", "ref_type")
            ):
                raise ValueError(f"execution lifecycle {name} is invalid")
            supplied = _lifecycle_ref(value, default_type=ref_types[0])
            if (
                supplied is None
                or not supplied.ref_id.strip()
                or supplied.ref_id != supplied.ref_id.strip()
                or supplied.ref_type not in ref_types
            ):
                raise ValueError(f"execution lifecycle {name} is invalid")
            if ref is not None and supplied.ref_id != ref.ref_id:
                raise ValueError(f"execution lifecycle {name} does not match prior reference")
            if ref is None:
                if source is binding:
                    raise ValueError(
                        f"execution lifecycle {name} cannot be issued by caller binding"
                    )
                ref = supplied
    return ref


def _lifecycle_payload_refs(
    payload: object,
    names: tuple[str, ...],
    *,
    default_type: str,
) -> tuple[DomainRef, ...]:
    for source in _lifecycle_payload_sources(payload):
        for name in names:
            refs = _lifecycle_refs(source.get(name), default_type=default_type)
            if refs:
                return refs
            if isinstance(source.get(name), str) and str(source[name]).strip():
                return (DomainRef(ref_id=str(source[name]).strip(), ref_type=default_type),)
    return ()


def _lifecycle_payload_execution_chain(payload: object) -> CanonicalExecutionChain | None:
    chain = None
    for source in _lifecycle_payload_sources(payload):
        value = source.get("canonical_execution_chain")
        if value is not None:
            supplied = CanonicalExecutionChain.model_validate(value)
            if chain is not None and supplied != chain:
                raise ValueError("execution lifecycle payload canonical chains do not match")
            chain = supplied
    return chain


def _lifecycle_bound_stage_ref(
    *,
    field_name: str,
    default_type: str,
    current_ref: DomainRef | None,
    binding: JsonDict,
    payload: object,
) -> DomainRef | None:
    ref = current_ref
    for source in (binding, *_lifecycle_payload_sources(payload)):
        value = source.get(field_name)
        if value is None:
            continue
        supplied = _lifecycle_ref(value, default_type=default_type)
        if supplied is None:
            raise ValueError(f"execution lifecycle {field_name} is invalid")
        if ref is not None and supplied != ref:
            raise ValueError(f"execution lifecycle {field_name} does not match prior reference")
        ref = supplied
    return ref


def _prepare_execution_lifecycle(
    *,
    resolver: object,
    task_authority: object,
    context: object,
    authority_receipt: JsonDict | None,
    binding: object,
    canonical_tool: str,
    read_only: bool = False,
) -> tuple[dict[str, object] | None, JsonDict | None]:
    prepared, error = _lifecycle_binding_values(
        context, authority_receipt, binding, canonical_tool,
    )
    if error is not None:
        return None, error
    base, attempt_ref, action_kind = prepared
    current = task_authority.read_execution_attempt(attempt_ref.ref_id)
    history = task_authority.read_execution_attempt_history(attempt_ref.ref_id)
    if current is None:
        if read_only:
            return None, {
                "code": "execution_lifecycle_preview_attempt_required",
                "message": "Canonical parser preview requires an existing execution attempt.",
                "details": {"attempt_ref": attempt_ref.ref_id, "execution_record_created": False},
            }
        prepared = ExecutionAttemptRecord.issue(
            **base,
            action_kind=ExecutionActionKind.PREPARE,
            action_name=f"{canonical_tool}:prepare",
            stage=ExecutionLifecycleStage.PREPARED,
        )
        receipt = task_authority.write_execution_attempt(prepared, expected_revision=0)
        if receipt.record is None:
            raise ValueError("execution lifecycle prepare write returned no record")
        current = prepared
        history = (*history, prepared)
    immutable_fields = (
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
        "idempotency_key",
    )
    for field_name in immutable_fields:
        if getattr(current, field_name) != base[field_name]:
            return None, {
                "code": "execution_lifecycle_binding_drift",
                "message": "The execution binding does not match the persisted attempt identity.",
                "details": {"field": field_name, "attempt_ref": attempt_ref.ref_id},
            }
    target_stage = {
        ExecutionActionKind.PREPARE: ExecutionLifecycleStage.PREPARED,
        ExecutionActionKind.SUBMIT: ExecutionLifecycleStage.SUBMITTED,
        ExecutionActionKind.OBSERVE: ExecutionLifecycleStage.OBSERVED,
        ExecutionActionKind.COLLECT: ExecutionLifecycleStage.COLLECTED,
        ExecutionActionKind.PARSE: ExecutionLifecycleStage.PARSED,
        ExecutionActionKind.QUALIFY: ExecutionLifecycleStage.QUALIFIED,
        ExecutionActionKind.FAIL: ExecutionLifecycleStage.FAILED,
        ExecutionActionKind.CANCEL: ExecutionLifecycleStage.CANCELLED,
        ExecutionActionKind.BLOCK: ExecutionLifecycleStage.BLOCKED,
    }[action_kind]
    if (
        not lifecycle_transition_allowed(current.stage, target_stage)
        and current.stage != target_stage
    ):
        return None, {
            "code": "execution_lifecycle_transition_invalid",
            "message": "The MCP action is out of order for this execution attempt.",
            "details": {
                "current_stage": current.stage.value,
                "requested_stage": target_stage.value,
                "attempt_ref": attempt_ref.ref_id,
            },
        }
    return {
        "resolver": resolver,
        "task_authority": task_authority,
        "base": base,
        "binding": binding,
        "current": current,
        "history_revision": len(history),
        "action_kind": action_kind,
        "target_stage": target_stage,
        "canonical_tool": canonical_tool,
        "read_only": read_only,
    }, None


def _lifecycle_binding_values(context, authority_receipt, binding, canonical_tool):
    if not isinstance(context, dict) or not isinstance(authority_receipt, dict):
        return None, {
            "code": "execution_lifecycle_authority_missing",
            "message": "Execution lifecycle binding requires a durable authority receipt.",
            "details": {"authority_readback_performed": False},
        }
    if not isinstance(binding, dict):
        return None, {
            "code": "execution_lifecycle_binding_required",
            "message": "Execution-facing MCP calls require an execution binding.",
            "details": {
                "required_fields": [
                    "attempt_ref",
                    "action_kind",
                    "authorization_ref",
                    "input_refs",
                    "input_sha256",
                ]
            },
        }
    required = (
        "attempt_ref",
        "action_kind",
        "authorization_ref",
        "input_refs",
        "input_sha256",
    )
    missing = [field for field in required if binding.get(field) in (None, "", [], ())]
    if missing:
        return None, {
            "code": "execution_lifecycle_binding_required",
            "message": "Execution-facing MCP calls require complete execution identity bindings.",
            "details": {"missing_fields": missing},
        }
    try:
        action_kind = ExecutionActionKind(str(binding["action_kind"]))
    except (TypeError, ValueError):
        return None, {
            "code": "execution_lifecycle_action_invalid",
            "message": "The execution binding contains an unsupported action kind.",
            "details": {"action_kind": binding.get("action_kind")},
        }
    attempt_ref = _lifecycle_ref(binding.get("attempt_ref"), default_type="execution_attempt")
    authorization_ref = _lifecycle_ref(
        binding.get("authorization_ref"), default_type="authorization_ticket"
    )
    input_refs = _lifecycle_refs(binding.get("input_refs"), default_type="input_manifest")
    input_sha256 = str(binding.get("input_sha256") or "").lower()
    input_hash_valid = bool(re.fullmatch(r"[0-9a-f]{64}", input_sha256))
    if attempt_ref is None or authorization_ref is None or not input_refs or not input_hash_valid:
        return None, {
            "code": "execution_lifecycle_binding_invalid",
            "message": "The execution binding contains malformed references or an input hash.",
            "details": {
                "attempt_ref_valid": attempt_ref is not None,
                "authorization_ref_valid": authorization_ref is not None,
                "input_refs_valid": bool(input_refs),
                "input_sha256_valid": input_hash_valid,
            },
        }
    task_ref_id = str(authority_receipt.get("task_ref_id") or "").strip()
    if not task_ref_id:
        return None, {
            "code": "execution_lifecycle_task_ref_missing",
            "message": "The durable authority receipt did not identify the admitted task.",
            "details": {"task_node_ref": context.get("task_node_ref")},
        }
    task_ref_type = str(authority_receipt.get("task_ref_type") or "calculation_task")
    task_graph_ref = _lifecycle_ref(context.get("task_graph_ref"), default_type="task_graph")
    task_node_ref = _lifecycle_ref(context.get("task_node_ref"), default_type="task_node")
    task_ref = DomainRef(ref_id=task_ref_id, ref_type=task_ref_type)
    decision_package_ref = _lifecycle_ref(
        context.get("research_decision_package_ref"),
        default_type="research_decision_package",
    )
    snapshot_ref = str(authority_receipt.get("state_center_snapshot_ref") or "").strip()
    snapshot_sha256 = str(authority_receipt.get("state_center_snapshot_sha256") or "").lower()
    if (
        task_graph_ref is None
        or task_node_ref is None
        or decision_package_ref is None
        or not snapshot_ref
    ):
        return None, {
            "code": "execution_lifecycle_authority_incomplete",
            "message": "The durable authority receipt is missing task or snapshot bindings.",
            "details": {
                "task_graph_ref": context.get("task_graph_ref"),
                "task_node_ref": context.get("task_node_ref"),
                "state_center_snapshot_ref": snapshot_ref,
            },
        }
    attempt_number = binding.get("attempt_number", 1)
    try:
        attempt_number = int(attempt_number)
    except (TypeError, ValueError):
        attempt_number = 0
    if attempt_number < 1:
        return None, {
            "code": "execution_lifecycle_attempt_number_invalid",
            "message": "The execution attempt number must be a positive integer.",
            "details": {"attempt_number": binding.get("attempt_number")},
        }
    base = {
        "attempt_ref": attempt_ref,
        "action_id": str(binding.get("action_id") or f"{attempt_ref.ref_id}:{canonical_tool}"),
        "attempt_number": attempt_number,
        "task_graph_ref": task_graph_ref,
        "task_node_ref": task_node_ref,
        "task_ref": task_ref,
        "decision_package_ref": decision_package_ref,
        "authority_snapshot_ref": snapshot_ref,
        "authority_snapshot_sha256": snapshot_sha256,
        "authorization_ref": authorization_ref,
        "input_refs": input_refs,
        "input_sha256": input_sha256,
        "idempotency_key": str(binding.get("idempotency_key") or attempt_ref.ref_id),
    }
    return (base, attempt_ref, action_kind), None


def _record_execution_lifecycle(
    state: dict[str, object],
    *,
    payload: object,
    failure_reason: str | None = None,
) -> JsonDict:
    current = state["current"]
    if not isinstance(current, ExecutionAttemptRecord):
        raise ValueError("execution lifecycle current record is missing")
    if state.get("read_only") is True:
        return {
            "status": (
                "idempotent_replay"
                if state.get("replay") is True and mcp_business_result_status(payload) == "ok"
                else "replay_rejected"
                if state.get("replay") is True
                else "preview"
            ),
            "revision": int(state["history_revision"]),
            "stage": current.stage.value,
            "attempt_ref": current.attempt_ref.ref_id,
            "task_node_ref": current.task_node_ref.ref_id,
            "execution_record_created": False,
        }
    binding = state["binding"]
    if not isinstance(binding, dict):
        raise ValueError("execution lifecycle binding is missing")
    action_kind = state["action_kind"]
    if not isinstance(action_kind, ExecutionActionKind):
        raise ValueError("execution lifecycle action kind is missing")
    result_status = mcp_business_result_status(payload) if failure_reason is None else "failed"
    if failure_reason is not None:
        actual_kind = ExecutionActionKind.FAIL
    elif result_status == "blocked":
        actual_kind = ExecutionActionKind.BLOCK
    elif result_status == "failed":
        actual_kind = ExecutionActionKind.FAIL
    else:
        actual_kind = action_kind
    target_stage = {
        ExecutionActionKind.PREPARE: ExecutionLifecycleStage.PREPARED,
        ExecutionActionKind.SUBMIT: ExecutionLifecycleStage.SUBMITTED,
        ExecutionActionKind.OBSERVE: ExecutionLifecycleStage.OBSERVED,
        ExecutionActionKind.COLLECT: ExecutionLifecycleStage.COLLECTED,
        ExecutionActionKind.PARSE: ExecutionLifecycleStage.PARSED,
        ExecutionActionKind.QUALIFY: ExecutionLifecycleStage.QUALIFIED,
        ExecutionActionKind.FAIL: ExecutionLifecycleStage.FAILED,
        ExecutionActionKind.CANCEL: ExecutionLifecycleStage.CANCELLED,
        ExecutionActionKind.BLOCK: ExecutionLifecycleStage.BLOCKED,
    }[actual_kind]
    if (
        not lifecycle_transition_allowed(current.stage, target_stage)
        and current.stage != target_stage
    ):
        raise ValueError(
            f"execution lifecycle transition is invalid: {current.stage.value} -> {target_stage.value}"
        )
    if actual_kind == ExecutionActionKind.PREPARE and current.stage == target_stage:
        return {
            "status": "idempotent_replay",
            "revision": int(state["history_revision"]),
            "stage": target_stage.value,
            "attempt_ref": current.attempt_ref.ref_id,
            "task_node_ref": current.task_node_ref.ref_id,
            "action_name": current.action_name,
        }
    identity_sources = _lifecycle_run_identity_sources(payload)
    run_ref = _lifecycle_identity_ref(
        current_ref=current.run_ref,
        binding=binding,
        sources=identity_sources,
        names=("run_ref", "run_id"),
        ref_types=("run", "run_handle"),
    )
    scheduler_job_ref = _lifecycle_identity_ref(
        current_ref=current.scheduler_job_ref,
        binding=binding,
        sources=identity_sources,
        names=("scheduler_job_ref", "job_id", "scheduler_job_id"),
        ref_types=("scheduler_job", "job"),
    )
    artifact_refs = current.artifact_refs
    if not artifact_refs:
        artifact_refs = _lifecycle_refs(binding.get("artifact_refs"), default_type="artifact")
    if not artifact_refs:
        artifact_refs = _lifecycle_payload_refs(
            payload, ("artifact_refs", "artifact_ids"), default_type="artifact"
        )
    collected_artifacts, artifact_refs = _lifecycle_collection_facts(
        current, binding, payload, actual_kind, artifact_refs,
    )
    parser_ref = _lifecycle_bound_stage_ref(
        field_name="parser_receipt_ref",
        default_type="parser_receipt",
        current_ref=current.parser_receipt_ref,
        binding=binding,
        payload=payload,
    )
    qualification_ref = _lifecycle_bound_stage_ref(
        field_name="qualification_result_ref",
        default_type="qualification_result",
        current_ref=current.qualification_result_ref,
        binding=binding,
        payload=payload,
    )
    canonical_chain, parser_ref, qualification_ref = _lifecycle_canonical_chain(
        current, payload, parser_ref, qualification_ref,
    )
    _require_lifecycle_stage_refs(
        target_stage, run_ref, artifact_refs, parser_ref, qualification_ref,
    )
    failure_ref, failure_text = _lifecycle_failure_fields(
        binding, payload, failure_reason, actual_kind, result_status,
    )
    record_values: dict[str, object] = {
        **state["base"],
        "action_kind": actual_kind,
        "action_name": str(state["canonical_tool"]),
        "previous_stage": current.stage,
        "stage": target_stage,
        "run_ref": run_ref,
        "scheduler_job_ref": scheduler_job_ref,
        "artifact_refs": artifact_refs,
        "collected_artifacts": collected_artifacts,
        "canonical_execution_context": current.canonical_execution_context,
        "parser_receipt_ref": parser_ref,
        "qualification_result_ref": qualification_ref,
        "canonical_execution_chain": canonical_chain,
        "failure_ref": failure_ref,
        "failure_reason": failure_text,
    }
    return _write_lifecycle_record(state, current, target_stage, record_values)


def _lifecycle_collection_facts(current, binding, payload, actual_kind, artifact_refs):
    collected_artifacts = current.collected_artifacts
    if binding.get("collected_artifacts") is not None:
        raise ValueError("execution lifecycle collection facts cannot come from caller binding")
    supplied_collections = []
    for source in _lifecycle_payload_sources(payload):
        if "collected_artifacts" not in source:
            continue
        values = source["collected_artifacts"]
        if not isinstance(values, list) or not values:
            raise ValueError("execution lifecycle collection facts must be a nonempty list")
        supplied_collections.append(
            tuple(CollectedArtifactIdentity.model_validate(value) for value in values)
        )
    if supplied_collections:
        if actual_kind is not ExecutionActionKind.COLLECT:
            raise ValueError(
                "execution lifecycle collection facts can only be issued by collection"
            )
        collected_artifacts = supplied_collections[0]
        if any(items != collected_artifacts for items in supplied_collections[1:]):
            raise ValueError("execution lifecycle collection facts conflict across results")
        if current.collected_artifacts and current.collected_artifacts != collected_artifacts:
            raise ValueError("execution lifecycle collection facts cannot drift")
        collection_refs = tuple(item.artifact_ref for item in collected_artifacts)
        collection_ids = sorted((ref.ref_type, ref.ref_id) for ref in collection_refs)
        if (
            artifact_refs
            and sorted((ref.ref_type, ref.ref_id) for ref in artifact_refs) != collection_ids
        ):
            raise ValueError("execution lifecycle artifact refs conflict with collection facts")
        for source in (binding, *_lifecycle_payload_sources(payload)):
            for name in ("artifact_refs", "artifact_ids"):
                if name not in source:
                    continue
                declared_values = source[name]
                if isinstance(declared_values, str):
                    declared_values = [declared_values]
                declared_refs = _lifecycle_refs(declared_values, default_type="artifact")
                if (
                    not isinstance(declared_values, (list, tuple))
                    or len(declared_refs) != len(declared_values)
                    or sorted((ref.ref_type, ref.ref_id) for ref in declared_refs) != collection_ids
                ):
                    raise ValueError(
                        "execution lifecycle artifact refs conflict with collection facts"
                    )
        artifact_refs = collection_refs
    return collected_artifacts, artifact_refs


def _lifecycle_canonical_chain(current, payload, parser_ref, qualification_ref):
    supplied_chain = _lifecycle_payload_execution_chain(payload)
    current_chain = current.canonical_execution_chain
    if supplied_chain is not None:
        if parser_ref is not None and supplied_chain.parser_receipt_ref != parser_ref:
            raise ValueError("execution lifecycle parser ref does not match canonical chain")
        if (
            qualification_ref is not None
            and supplied_chain.qualification_result_ref != qualification_ref
        ):
            raise ValueError("execution lifecycle qualification ref does not match canonical chain")
        if current_chain is not None:
            try:
                expected_chain = current_chain.with_stage(
                    parser_receipt_ref=supplied_chain.parser_receipt_ref,
                    qualification_result_ref=supplied_chain.qualification_result_ref,
                )
            except ValueError as exc:
                raise ValueError(
                    "execution lifecycle canonical chain stage does not match prior record"
                ) from exc
            if supplied_chain != expected_chain:
                raise ValueError(
                    "execution lifecycle canonical execution identity does not match prior record"
                )
        canonical_chain = supplied_chain
        parser_ref = parser_ref or canonical_chain.parser_receipt_ref
        qualification_ref = qualification_ref or canonical_chain.qualification_result_ref
    elif current_chain is not None:
        canonical_chain = current_chain.with_stage(
            parser_receipt_ref=parser_ref,
            qualification_result_ref=qualification_ref,
        )
    else:
        canonical_chain = None
    return canonical_chain, parser_ref, qualification_ref


def _require_lifecycle_stage_refs(target_stage, run_ref, artifact_refs, parser_ref, qualification_ref):
    if (
        target_stage
        in {
            ExecutionLifecycleStage.SUBMITTED,
            ExecutionLifecycleStage.OBSERVED,
            ExecutionLifecycleStage.COLLECTED,
            ExecutionLifecycleStage.PARSED,
            ExecutionLifecycleStage.QUALIFIED,
        }
        and run_ref is None
    ):
        raise ValueError("execution lifecycle result did not provide a run reference")
    if (
        target_stage
        in {
            ExecutionLifecycleStage.COLLECTED,
            ExecutionLifecycleStage.PARSED,
            ExecutionLifecycleStage.QUALIFIED,
        }
        and not artifact_refs
    ):
        raise ValueError("execution lifecycle result did not provide artifact references")
    if (
        target_stage in {ExecutionLifecycleStage.PARSED, ExecutionLifecycleStage.QUALIFIED}
        and parser_ref is None
    ):
        raise ValueError("execution lifecycle result did not provide a parser receipt reference")
    if target_stage == ExecutionLifecycleStage.QUALIFIED and qualification_ref is None:
        raise ValueError("execution lifecycle result did not provide a qualification reference")


def _lifecycle_failure_fields(binding, payload, failure_reason, actual_kind, result_status):
    failure_ref = _lifecycle_ref(binding.get("failure_ref"), default_type="failure_event")
    failure_text = failure_reason or str(binding.get("failure_reason") or "").strip() or None
    if failure_text is None and actual_kind in {
        ExecutionActionKind.BLOCK,
        ExecutionActionKind.FAIL,
    }:
        result_payloads = [payload]
        if isinstance(payload, dict) and isinstance(payload.get("result"), dict):
            result_payloads.append(payload["result"])
        reasons = []
        for result_payload in result_payloads:
            if not isinstance(result_payload, dict):
                continue
            reason = result_payload.get("failure_reason")
            if isinstance(reason, str) and reason.strip():
                reasons.append(reason.strip())
            blockers = result_payload.get("blockers")
            if isinstance(blockers, list):
                reasons.extend(
                    item.strip() for item in blockers if isinstance(item, str) and item.strip()
                )
        failure_text = "; ".join(dict.fromkeys(reasons)) or (
            f"MCP handler reported a {result_status} result."
        )
    return failure_ref, failure_text


def _write_lifecycle_record(state, current, target_stage, record_values):
    if current.stage == target_stage:
        record_values["contract_version"] = current.contract_version
        record_values["previous_stage"] = current.previous_stage
        record_values["recorded_at"] = current.recorded_at
    record = ExecutionAttemptRecord.issue(**record_values)
    if current.stage == target_stage:
        if record != current:
            raise ValueError("execution lifecycle replay does not match prior record")
        return {
            "status": "idempotent_replay",
            "revision": int(state["history_revision"]),
            "stage": target_stage.value,
            "attempt_ref": current.attempt_ref.ref_id,
            "task_node_ref": current.task_node_ref.ref_id,
            "action_name": current.action_name,
        }
    task_authority = state["task_authority"]
    receipt = task_authority.write_execution_attempt(
        record,
        expected_revision=int(state["history_revision"]),
    )
    if receipt.record is None:
        raise ValueError("execution lifecycle write returned no record")
    return {
        "status": receipt.status.value,
        "revision": receipt.current_revision,
        "stage": target_stage.value,
        "attempt_ref": record.attempt_ref.ref_id,
        "task_node_ref": record.task_node_ref.ref_id,
        "action_name": record.action_name,
    }
