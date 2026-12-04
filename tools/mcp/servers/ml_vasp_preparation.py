"""Read-only composition of ranking, current queue and explicit VASP inputs."""

from __future__ import annotations

import json
from copy import deepcopy
from functools import lru_cache

from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    configured_execution_mode,
)
from chem_compute_vasp.input_compile import (
    HISTORICAL_DAILY_VASP_RENDERING_VERSIONS,
    replay_daily_vasp_input_bundle,
)
from chem_mcp_shared import JsonDict, ToolSpec
from jsonschema import Draft202012Validator

from chem_compute_campaign import (
    MlCandidateStateAssignment,
    MlStateResources,
    bind_ml_campaign_proposal_to_queue,
    compile_ml_candidate_state_plan,
)
from chem_compute_core import InMemoryQueueConsumer, QueueTaskState, read_sqlite_queue_tasks
from chem_compute_vasp import (
    VaspDailyInputRenderingRequest,
    render_daily_vasp_input_bundle,
    vasp_daily_input_receipt_sha256,
)
from servers.authorization import AuthorizationTicketRootPolicyError, resolve_project_root
from servers.ml_queue_admission import _queue_path
from servers.vasp_modeling_tools import _daily_render_schema


def _schema(*, artifact_scope: bool = False) -> JsonDict:
    return deepcopy(_schema_template(artifact_scope=artifact_scope))


@lru_cache(maxsize=2)
def _schema_template(*, artifact_scope: bool = False) -> JsonDict:
    from servers.ml_train import _artifact_scope_schema, _ranking_schema

    schema = _ranking_schema(restore=True)
    render = _daily_render_schema(restore=False)
    schema["$defs"].update(render["$defs"])
    digest = {"type": "string", "pattern": "^[0-9a-f]{64}$"}
    schema["properties"].update(
        queue_database_path={"type": "string", "minLength": 1},
        task_id={"type": "string", "minLength": 1},
        task_sha256=dict(digest),
        structure_requests={
            "type": "object",
            "minProperties": 1,
            "maxProperties": 256,
            "additionalProperties": render["properties"]["request"],
        },
        expected_preparation_sha256=dict(digest),
    )
    schema["required"].extend(
        ["queue_database_path", "task_id", "task_sha256", "structure_requests"]
    )
    # Embedded mutating callers retain the original project-only contract.
    return _artifact_scope_schema(schema) if artifact_scope else schema


def tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            name="ml_train_prepare_vasp_candidate",
            description=(
                "Revalidate a saved imported-candidate ranking snapshot and current project-local "
                "queue record against their pinned digests. Require explicit structure_requests "
                "keyed by every canonical structure identity in the selected candidate's label roles. "
                "Reconstruct its campaign proposal spec, then render every supplied structure in "
                "memory using the existing daily VASP renderer. Return a deterministic preparation "
                "and replay_request with expected_preparation_sha256; replay rereads original "
                "sources and queue. No geometry inference, file materialization, training, dispatch "
                "or qualification. Daily modes only; no model is loaded. WAL readers may coordinate "
                "queue sidecars. References/geometry remain caller declarations."
                " Optional artifact_read_root admits historical model/prediction files within "
                "the current evidence root. CSV, pool and queue remain project-local; normalized "
                "scope binds preparation and replay, without granting any execution permission."
            ),
            input_schema=_schema(artifact_scope=True),
            handler=ml_train_prepare_vasp_candidate,
            annotations={
                "readOnlyHint": True,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": False,
            },
        ),
        ToolSpec(
            name="ml_train_plan_vasp_states",
            description=(
                "Revalidate a pinned candidate preparation from original ranking files and "
                "current queue. Explicitly map one state_ref to each prepared structure, with "
                "complete per-state resource caps and an explicit aggregate budget. Compile "
                "stable core QueueTaskSpec objects retaining candidate/model lineage and exact "
                "input receipts. Saved replay_request rederives and compares the complete plan. "
                "Does not enqueue, materialize, dispatch or grant authorization; inherited "
                "authority references are provenance only. Aggregate budget fields are sums "
                "across all states, not per-state defaults or scheduler enforcement. Daily modes "
                "only; no training, geometry inference, model or scientific qualification."
                " Its preparation_request may explicitly redeclare artifact_read_root; shared "
                "schemas used by later enqueue/publication do not opt in automatically."
            ),
            input_schema=_state_plan_schema(artifact_scope=True),
            handler=ml_train_plan_vasp_states,
            annotations={
                "readOnlyHint": True,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": False,
            },
        ),
    ]


def _state_plan_schema(*, artifact_scope: bool = False) -> JsonDict:
    return deepcopy(_state_plan_schema_template(artifact_scope=artifact_scope))


@lru_cache(maxsize=2)
def _state_plan_schema_template(*, artifact_scope: bool = False) -> JsonDict:
    preparation = _schema(artifact_scope=artifact_scope)
    definitions = preparation.pop("$defs")
    preparation["properties"].pop("project_root")
    preparation["required"].remove("project_root")
    preparation["required"].append("expected_preparation_sha256")
    assignment = MlCandidateStateAssignment.model_json_schema()
    definitions.update(assignment.pop("$defs", {}))
    return {
        "type": "object",
        "properties": {
            "project_root": {"type": "string", "minLength": 1},
            "preparation_request": preparation,
            "state_assignments": {
                "type": "object",
                "minProperties": 1,
                "maxProperties": 256,
                "additionalProperties": assignment,
            },
            "resource_budget": MlStateResources.model_json_schema(),
            "expected_plan": {"type": "object"},
            "expected_plan_sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
        },
        "required": ["project_root", "preparation_request", "state_assignments", "resource_budget"],
        "dependentRequired": {
            "expected_plan": ["expected_plan_sha256"],
            "expected_plan_sha256": ["expected_plan"],
        },
        "additionalProperties": False,
        "$defs": definitions,
    }


def ml_train_plan_vasp_states(arguments: JsonDict) -> JsonDict:
    mode = active_execution_mode() or configured_execution_mode()
    read_attempted = False

    def result(**values: object) -> JsonDict:
        return {
            "schema_version": "chem.compute.ml.vasp-state-plan-operation.v1",
            "status": "ok",
            "execution_mode": mode.value,
            "side_effect_level": "P0",
            "side_effects_executed": False,
            "source_read_attempted": read_attempted,
            "queue_mutation_performed": False,
            "runner_dispatch_permitted": False,
            "training_executed": False,
            "model_execution_verified": False,
            "uncertainty_calibrated": False,
            "qualification_ceiling": "engineering_validation",
            **values,
        }

    if mode is ExecutionMode.CONTROLLED:
        return result(status="BLOCK", blockers=["ml_vasp_state_plan_daily_mode_required"])
    try:
        payload = json.loads(json.dumps(arguments, allow_nan=False))
        if not Draft202012Validator(_state_plan_schema(artifact_scope=True)).is_valid(payload):
            raise ValueError("candidate state plan request schema is invalid")
        project = resolve_project_root(payload["project_root"])
        payload["project_root"] = str(project)
        request = {"project_root": str(project), **payload["preparation_request"]}
        # Original preparation owns all path admission and domain/ranking reads.
        # Reusing it also pins its current queue observation before compilation.
        read_attempted = True
        prepared = ml_train_prepare_vasp_candidate(request)
        if prepared["status"] != "ok":
            return result(status="BLOCK", blockers=prepared["blockers"])
        payload["preparation_request"] = {
            key: value for key, value in prepared["replay_request"].items() if key != "project_root"
        }
        scope_result = {key: prepared[key] for key in ("artifact_read_root",) if key in prepared}
        database = _queue_path(project, request["queue_database_path"])
        parent = read_sqlite_queue_tasks(database_path=database, task_ids=[request["task_id"]])[0]
        plan = compile_ml_candidate_state_plan(
            parent_task=parent,
            preparation=prepared["preparation"],
            state_assignments=payload["state_assignments"],
            resource_budget=payload["resource_budget"],
            # Trusted rederivation above; this callback cannot be selected or
            # supplied by JSON. Compiler compares this entire validated value.
            preparation_validator=lambda _: prepared["preparation"],
        ).model_dump(mode="json")
        digest = sha(plan)
        if "expected_plan" in payload and (
            sha(payload["expected_plan"]) != payload["expected_plan_sha256"]
            or digest != payload["expected_plan_sha256"]
            or payload["expected_plan"] != plan
        ):
            raise ValueError("saved state plan differs from current rederived plan")
        return result(
            **scope_result,
            plan=plan,
            plan_sha256=digest,
            replay_request={**payload, "expected_plan": plan, "expected_plan_sha256": digest},
            queue_record_verified=True,
            candidate_inputs_revalidated=True,
            warnings=[
                "Task specs are planning only; no child task was enqueued or dispatched.",
                "Parent authority refs do not grant state-task execution authorization.",
                "Explicit aggregate caps do not enforce scheduler concurrency or resource usage.",
                "No source authentication, model execution, scientific or production qualification.",
            ],
        )
    except AuthorizationTicketRootPolicyError as exc:
        return result(status="BLOCK", blockers=[exc.code])
    except (KeyError, ValueError, TypeError, OverflowError) as exc:
        return result(
            status="BLOCK", blockers=["ml_vasp_state_plan_failed"], message=str(exc)[:500]
        )
    except OSError as exc:
        return result(
            status="BLOCK",
            blockers=["ml_vasp_state_plan_source_read_failed"],
            exception_type=type(exc).__name__,
        )


def _match_queued_proposal(task, proposal: JsonDict) -> None:
    spec = task.spec
    if spec.engine_family != "vasp":
        raise ValueError("candidate input preparation requires a VASP queue task")
    if task.state not in {
        QueueTaskState.PENDING,
        QueueTaskState.READY,
        QueueTaskState.BLOCKED,
    } or any(
        getattr(task, name) is not None
        for name in (
            "run_id",
            "runner_state",
            "dispatched_at",
            "started_at",
            "completed_at",
            "dispatch_claim_id",
            "dispatch_claimed_at",
        )
    ):
        raise ValueError("candidate input preparation requires an undispatched queue task")
    # Reuse campaign's binding contract to reconstruct an expected spec in
    # memory. This never writes to the observed queue or grants dispatch rights.
    expected = bind_ml_campaign_proposal_to_queue(
        proposal=proposal,
        campaign_id=spec.campaign_id,
        graph_id=spec.graph_id,
        queue_consumer=InMemoryQueueConsumer(),
        authorization_ref=spec.authorization_ref,
        decision_package_ref=spec.decision_package_ref,
        engine_family=spec.engine_family,
        runner_profile_ref=spec.runner_profile_ref,
        priority=spec.priority,
        depends_on_task_ids=spec.depends_on_task_ids,
        resource_hints=spec.resource_hints,
    )
    if expected.spec.model_dump(exclude={"enqueued_at"}) != spec.model_dump(
        exclude={"enqueued_at"}
    ):
        raise ValueError("queued proposal differs from the revalidated ranking")


def ml_train_prepare_vasp_candidate(arguments: JsonDict) -> JsonDict:
    from servers.ml_train import (
        _artifact_read_scope,
        _artifact_scope_result,
        ml_train_validate_ranking,
    )

    mode = active_execution_mode() or configured_execution_mode()
    queue_read_attempted = False
    ranking_read_attempted = False

    def result(**values: object) -> JsonDict:
        return {
            "schema_version": "chem.compute.ml.vasp-candidate-preparation-operation.v1",
            "status": "ok",
            "execution_mode": mode.value,
            "side_effect_level": "P0",
            "side_effects_executed": False,
            "queue_read_attempted": queue_read_attempted,
            "ranking_read_attempted": ranking_read_attempted,
            "runner_dispatch_permitted": False,
            "training_executed": False,
            "model_execution_verified": False,
            "uncertainty_calibrated": False,
            "qualification_ceiling": "engineering_validation",
            **values,
        }

    if mode is ExecutionMode.CONTROLLED:
        return result(status="BLOCK", blockers=["ml_vasp_preparation_daily_mode_required"])
    try:
        payload = json.loads(json.dumps(arguments, allow_nan=False))
        if not Draft202012Validator(_schema(artifact_scope=True)).is_valid(payload):
            raise ValueError("candidate VASP preparation request schema is invalid")
        project = resolve_project_root(payload["project_root"])
        payload["project_root"] = str(project)
        scope_result = _artifact_scope_result(_artifact_read_scope(payload))
        payload.pop("artifact_read_root", None)
        payload.update(scope_result)
        # No new file sources occur in structure_requests. Admit queue and ALL
        # sidecars before the ranking adapter admits and reads its own sources.
        database = _queue_path(project, payload["queue_database_path"])
        if not database.is_file():
            raise ValueError("candidate queue database must already exist")
        ranking_read_attempted = True
        ranked = ml_train_validate_ranking(
            {key: payload[key] for key in ("project_root", "snapshot", "snapshot_sha256")}
            | scope_result
        )
        if ranked["status"] != "ok":
            return result(status="BLOCK", blockers=ranked["blockers"])
        snapshot = ranked["snapshot"]
        imported = snapshot["request"].get("candidate_predictions")
        if imported is None or imported["request"].get("label_identity_spec") is None:
            raise ValueError(
                "candidate preparation requires imported explicit label identity roles"
            )
        queue_read_attempted = True
        task = read_sqlite_queue_tasks(database_path=database, task_ids=[payload["task_id"]])[0]
        if sha(task.model_dump(mode="json")) != payload["task_sha256"]:
            raise ValueError("current queue record digest differs from pinned task")
        proposals = [
            p
            for p in snapshot["bridge"]["campaign_task_proposals"]
            if p["proposal_id"] == task.spec.task_payload.get("proposal_id")
        ]
        if len(proposals) != 1:
            raise ValueError("queued task must select exactly one saved ranking proposal")
        proposal = proposals[0]
        _match_queued_proposal(task, proposal)
        candidates = [
            c
            for c in imported["candidate_scores"]
            if c["candidate_ref"] == proposal["candidate_ref"]
        ]
        if len(candidates) != 1:
            raise ValueError("queued candidate must select exactly one imported prediction")
        identities = candidates[0]["identity_refs"]
        roles = imported["request"]["label_identity_spec"]
        structures = [identities[col] for col in roles["structure_columns"]]
        if set(structures) != set(payload["structure_requests"]) or len(set(structures)) != len(
            structures
        ):
            raise ValueError(
                "explicit inputs must cover exactly every candidate structure identity"
            )
        prepared = {}
        render_requests = {}
        render_ids = set()
        sources = [
            task.spec.task_id,
            proposal["proposal_id"],
            proposal["candidate_ref"],
            f"ranking_snapshot_sha256:{payload['snapshot_sha256']}",
            f"queue_task_sha256:{payload['task_sha256']}",
            *proposal["evidence_refs"],
        ]
        for identity in sorted(structures):
            raw = dict(payload["structure_requests"][identity])
            if raw["canonical_structure"]["canonical_object_id"] != identity:
                raise ValueError("canonical structure identity differs from candidate role")
            raw["execution_mode"] = mode.value
            raw["source_refs"] = list(dict.fromkeys([*raw["source_refs"], *sources]))
            request = VaspDailyInputRenderingRequest.model_validate_json(
                json.dumps(raw, allow_nan=False)
            )
            if request.render_id in render_ids:
                raise ValueError("candidate structures require distinct render identities")
            render_ids.add(request.render_id)
            render_requests[identity] = request
            rendered = render_daily_vasp_input_bundle(request)
            prepared[identity] = {
                "render_receipt": rendered.model_dump(mode="json"),
                "receipt_sha256": vasp_daily_input_receipt_sha256(rendered),
            }
        preparation = {
            "schema_version": "chem.compute.ml.vasp-candidate-preparation.v1",
            **scope_result,
            "execution_mode": mode.value,
            "task_id": task.spec.task_id,
            "task_sha256": payload["task_sha256"],
            "snapshot_sha256": payload["snapshot_sha256"],
            "candidate_ref": proposal["candidate_ref"],
            "proposal_id": proposal["proposal_id"],
            "reaction_edge_ref": identities[roles["reaction_column"]],
            "label_identity_spec": roles,
            "prediction_provenance": proposal["prediction_provenance"],
            "structure_inputs": prepared,
            "runner_dispatch_permitted": False,
            "filesystem_materialized": False,
            "qualification_ceiling": "engineering_validation",
        }
        digest = sha(preparation)
        expected_digest = payload.get("expected_preparation_sha256", digest)
        if expected_digest != digest:
            # Historical requests pin the digest of a whole preparation.
            # Only recover an older representation when that digest matches.
            for version in HISTORICAL_DAILY_VASP_RENDERING_VERSIONS:
                try:
                    legacy_receipts = {
                        identity: replay_daily_vasp_input_bundle(request, schema_version=version)
                        for identity, request in render_requests.items()
                    }
                except ValueError:
                    continue
                legacy_preparation = {
                    **preparation,
                    "structure_inputs": {
                        identity: {
                            "render_receipt": receipt.model_dump(mode="json"),
                            "receipt_sha256": vasp_daily_input_receipt_sha256(receipt),
                        }
                        for identity, receipt in legacy_receipts.items()
                    },
                }
                if sha(legacy_preparation) == expected_digest:
                    preparation, digest = legacy_preparation, expected_digest
                    break
            else:
                raise ValueError("candidate preparation digest differs from pinned preparation")
        return result(
            **scope_result,
            preparation=preparation,
            preparation_sha256=digest,
            replay_request={**payload, "expected_preparation_sha256": digest},
            queue_record_verified=True,
            candidate_inputs_revalidated=True,
            warnings=[
                "Explicit geometry and source identities are caller declarations, not authenticated evidence.",
                "No geometry/method defaults, file materialization, queue changes or execution.",
                "No model execution, uncertainty calibration, scientific or production qualification.",
            ],
        )
    except AuthorizationTicketRootPolicyError as exc:
        return result(status="BLOCK", blockers=[exc.code])
    except (KeyError, ValueError, TypeError, OverflowError) as exc:
        return result(
            status="BLOCK", blockers=["ml_vasp_preparation_failed"], message=str(exc)[:500]
        )
    except OSError as exc:
        return result(
            status="BLOCK",
            blockers=["ml_vasp_preparation_source_read_failed"],
            exception_type=type(exc).__name__,
        )
