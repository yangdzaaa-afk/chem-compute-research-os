"""Read-only overlap checks against a caller-pinned, explicit queue history.

This is an advisory selection projection, not queue admission or a reservation.
It never scans the queue or claims exhaustive/atomic duplicate prevention.
"""

from __future__ import annotations

import json
from pathlib import Path

from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    configured_execution_mode,
)
from chem_mcp_shared import JsonDict, ToolSpec
from jsonschema import Draft202012Validator

from chem_compute_campaign import bind_ml_campaign_proposal_to_queue
from chem_compute_core import InMemoryQueueConsumer, QueueTaskState, read_sqlite_queue_tasks
from servers.authorization import (
    AuthorizationTicketRootPolicyError,
    assert_no_reparse_path,
    resolve_project_root,
)
from servers.ml_queue_admission import _queue_path


def _schema() -> JsonDict:
    from servers.ml_train import _artifact_scope_schema, _ranking_schema

    ranking = _ranking_schema(restore=True)
    definitions = ranking.pop("$defs")
    text = {"type": "string", "minLength": 1, "maxLength": 512, "pattern": r"\S"}
    digest = {"type": "string", "pattern": "^[0-9a-f]{64}$"}
    snapshot = ranking["properties"]["snapshot"]
    history = {
        "type": "object",
        "properties": {
            "task_id": text,
            "spec_sha256": digest,
            "snapshot": snapshot,
            "snapshot_sha256": digest,
        },
        "required": ["task_id", "spec_sha256", "snapshot", "snapshot_sha256"],
        "additionalProperties": False,
    }
    policy = {
        "type": "object",
        "properties": {
            "method_profile_ref": {"const": "method.ml.queued-identity-check.v1"},
            "identity_columns": {
                "type": "array",
                "items": text,
                "minItems": 1,
                "maxItems": 32,
                "uniqueItems": True,
            },
            "excluded_states": {
                "type": "array",
                "items": {"enum": [state.value for state in QueueTaskState]},
                "minItems": 1,
                "uniqueItems": True,
            },
            "source_refs": {
                "type": "array",
                "items": text,
                "minItems": 1,
                "maxItems": 128,
                "uniqueItems": True,
            },
        },
        "required": ["method_profile_ref", "identity_columns", "excluded_states", "source_refs"],
        "additionalProperties": False,
    }
    properties = {name: text for name in ("queue_database_path", "campaign_id", "graph_id")} | {
        "engine_family": {"enum": ["vasp", "gaussian", "md", "ml"]},
        "snapshot": snapshot,
        "snapshot_sha256": digest,
        "queued_rankings": {"type": "array", "items": history, "minItems": 1, "maxItems": 64},
        "match_policy": policy,
    }
    return _artifact_scope_schema(
        {
            "type": "object",
            "properties": {
                "project_root": text,
                "request": {
                    "type": "object",
                    "properties": properties,
                    "required": list(properties),
                    "additionalProperties": False,
                },
                "request_sha256": digest,
            },
            "required": ["project_root", "request", "request_sha256"],
            "additionalProperties": False,
            "$defs": definitions,
        }
    )


def tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            name="ml_train_check_queued_candidates",
            description=(
                "Compare a pinned current imported-candidate ranking with explicit historical "
                "queued_rankings in one project/campaign/graph/engine scope. Pin each historical "
                "snapshot and full immutable QueueTaskSpec SHA-256 (including enqueued_at). "
                "Revalidate all original sources and reconstruct each queued proposal, then read "
                "the exact task set in one queue snapshot. match_policy must name every declared "
                "identity column and explicitly select excluded_states; matching is exact text. "
                "Return original retained proposals and per-match evidence without reranking or "
                "replenishing top_k. Save replay_request to observe normal task progress again. "
                "Advisory and read-only: no queue scan, exhaustive scope, reservation, admission "
                "enforcement, enqueue, retry, dispatch or scientific equivalence. Original sources "
                "must remain; file/queue observations are not atomic. WAL readers may coordinate "
                "sidecars. Daily modes only, no model loading, training or inference."
                " Optional artifact_read_root explicitly admits historical model/prediction "
                "files for all supplied rankings within the current evidence root; CSV, pool "
                "and queue remain project-local. Redeclare on replay; the admitted scope binds "
                "the observation digest, never permission inferred from a snapshot or task."
            ),
            input_schema=_schema(),
            handler=ml_train_check_queued_candidates,
            annotations={
                "readOnlyHint": True,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": False,
            },
        )
    ]


def _admit_ranking_paths(project, item, *, artifact_read_root=None):
    from servers.ml_train import (
        _check_candidate_prediction_paths,
        _check_prediction_evaluation_paths,
    )

    raw = item["snapshot"]
    if sha(raw) != item["snapshot_sha256"]:
        raise ValueError("pinned ranking snapshot hash mismatch")
    predictions = raw["request"].get("candidate_predictions")
    if predictions is None:
        raise ValueError("queue identity checks require imported candidate predictions")
    evaluation = raw["request"]["training_preview"].get("prediction_evaluation")
    if evaluation is None:
        raise ValueError("queue identity checks require a source-bound evaluation")
    _check_prediction_evaluation_paths(
        project, evaluation["request"], artifact_read_root=artifact_read_root
    )
    # This checks pool, prediction, evaluation, model and frozen dataset paths.
    # Admit every history item before restoring any ranking or reading the queue.
    _check_candidate_prediction_paths(
        project, predictions["request"], artifact_read_root=artifact_read_root
    )


def _restore(project, item, columns, *, artifact_read_root=None):
    from servers.ml_train import ml_train_validate_ranking

    restored = ml_train_validate_ranking(
        {
            "project_root": str(project),
            "snapshot": item["snapshot"],
            "snapshot_sha256": item["snapshot_sha256"],
            **(
                {}
                if artifact_read_root is None
                else {"artifact_read_root": str(artifact_read_root)}
            ),
        }
    )
    if restored["status"] != "ok":
        raise ValueError("original ranking revalidation failed: " + str(restored["blockers"]))
    snapshot = restored["snapshot"]
    receipt = snapshot["request"]["candidate_predictions"]
    if set(receipt["request"]["identity_columns"]) != set(columns):
        raise ValueError("match policy must select all declared candidate identity columns")
    return snapshot


def _match_spec(record, snapshot):
    spec = record.spec
    proposals = [
        p
        for p in snapshot["bridge"]["campaign_task_proposals"]
        if p["proposal_id"] == spec.task_payload.get("proposal_id")
    ]
    if len(proposals) != 1:
        raise ValueError("queued task must select exactly one original ranked proposal")
    proposal = proposals[0]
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
        raise ValueError("queued proposal differs from revalidated original ranking")
    return proposal


def _identity(proposal, columns):
    binding = proposal["prediction_provenance"]["candidate_prediction_binding"]
    values = binding["candidate"]["identity_refs"]
    if set(values) != set(columns) or any(not v.strip() or v != v.strip() for v in values.values()):
        raise ValueError("candidate identity values must be complete nonempty trimmed text")
    # Unit equality prevents silently mixing declared prediction targets; it is
    # not a unit conversion or proof that these identities are scientifically adequate.
    return (binding["target_unit"], *(values[name] for name in columns))


def ml_train_check_queued_candidates(arguments: JsonDict) -> JsonDict:
    mode = active_execution_mode() or configured_execution_mode()
    attempted = False

    def result(**values):
        return {
            "schema_version": "chem.compute.ml.queued-candidate-check.v1",
            "status": "BLOCK",
            "execution_mode": mode.value,
            "side_effect_level": "P0",
            "side_effects_executed": False,
            "queue_read_attempted": attempted,
            "queue_records_verified": False,
            "queue_mutation_performed": False,
            "queue_scope_complete": False,
            "enqueue_permitted": False,
            "execution_permitted": False,
            "runner_dispatch_permitted": False,
            "training_executed": False,
            "model_execution_verified": False,
            "uncertainty_calibrated": False,
            "scientific_qualification_verified": False,
            "qualification_ceiling": "engineering_validation",
            **values,
        }

    if mode not in {ExecutionMode.ASSIST, ExecutionMode.REPRODUCIBLE}:
        return result(blockers=["ml_queued_candidate_check_daily_mode_required"])
    try:
        from servers.ml_train import _artifact_read_scope, _artifact_scope_result

        payload = json.loads(json.dumps(arguments, allow_nan=False))
        if not Draft202012Validator(_schema()).is_valid(payload):
            raise ValueError("queued candidate check request schema is invalid")
        request = payload["request"]
        if sha(request) != payload["request_sha256"]:
            raise ValueError("pinned check request hash mismatch")
        lexical = Path(payload["project_root"])
        if lexical.is_absolute():
            assert_no_reparse_path(Path(lexical.anchor), lexical)
        project = resolve_project_root(payload["project_root"])
        payload["project_root"] = str(project)
        scope = _artifact_read_scope(payload)
        scope_result = _artifact_scope_result(scope)
        payload.pop("artifact_read_root", None)
        payload.update(scope_result)
        database = _queue_path(project, request["queue_database_path"])
        policy = request["match_policy"]
        columns = policy["identity_columns"]
        names = [*columns, *policy["source_refs"], request["campaign_id"], request["graph_id"]]
        if any(not n.strip() or n != n.strip() for n in names):
            raise ValueError("queue check scope and policy references must be trimmed")
        history = request["queued_rankings"]
        task_ids = [h["task_id"] for h in history]
        if len(set(task_ids)) != len(task_ids):
            raise ValueError("historical queued task IDs must be unique")
        for item in [request, *history]:
            _admit_ranking_paths(project, item, artifact_read_root=scope)
        current = _restore(project, request, columns, artifact_read_root=scope)
        snapshots = [_restore(project, h, columns, artifact_read_root=scope) for h in history]
        # One core transaction observes this explicit task set. No missing task
        # is interpreted as absent work, and no mutable consumer is opened.
        attempted = True
        records = read_sqlite_queue_tasks(database_path=database, task_ids=task_ids)
        indexed = {}
        observations = []
        for item, snapshot, record in zip(history, snapshots, records, strict=True):
            spec = record.spec
            if sha(spec.model_dump(mode="json")) != item["spec_sha256"] or any(
                getattr(spec, name) != request[name]
                for name in ("campaign_id", "graph_id", "engine_family")
            ):
                raise ValueError("historical queued task spec hash or scope mismatch")
            proposal = _match_spec(record, snapshot)
            observation = {
                "record": record.model_dump(mode="json"),
                "spec_sha256": item["spec_sha256"],
                "snapshot_sha256": item["snapshot_sha256"],
                "proposal": proposal,
                "excluded_by_state_policy": record.state.value in policy["excluded_states"],
            }
            indexed.setdefault(_identity(proposal, columns), []).append(observation)
            observations.append(observation)
        matches, retained, excluded = [], [], []
        for proposal in current["bridge"]["campaign_task_proposals"]:
            overlapping = indexed.get(_identity(proposal, columns), [])
            excluded_ids = [
                o["record"]["spec"]["task_id"] for o in overlapping if o["excluded_by_state_policy"]
            ]
            matches.append(
                {
                    "proposal_id": proposal["proposal_id"],
                    "candidate_ref": proposal["candidate_ref"],
                    "identity_values": dict(
                        zip(columns, _identity(proposal, columns)[1:], strict=True)
                    ),
                    "matching_task_ids": [o["record"]["spec"]["task_id"] for o in overlapping],
                    "excluding_task_ids": excluded_ids,
                }
            )
            (excluded if excluded_ids else retained).append(proposal)
        observation = {
            "request_sha256": payload["request_sha256"],
            **scope_result,
            "queued_observations": observations,
            "proposal_matches": matches,
            "retained_proposals": retained,
            "excluded_proposal_ids": [p["proposal_id"] for p in excluded],
        }
        return result(
            status="ok",
            **scope_result,
            blockers=[],
            queue_records_verified=True,
            observation=observation,
            observation_sha256=sha(observation),
            retained_proposals=retained,
            retained_candidate_refs=[p["candidate_ref"] for p in retained],
            excluded_proposal_ids=observation["excluded_proposal_ids"],
            replay_request=payload,
            limitations=[
                "Only the supplied history is checked; no exhaustive queue scan or reservation.",
                "Advisory: original enqueue policy is unchanged; concurrent duplicates remain possible.",
                "All declared identity columns use exact text; scientific equivalence is unverified.",
                "Choose method/condition identities and states explicitly; completed is not scientific success.",
                "Original ranks/top_k are retained without replenishment or recomputed acquisition scores.",
                "Keep original sources; files/queue are not atomic and WAL readers may coordinate sidecars.",
                "No authentication of source issuers, model execution, scientific or production qualification.",
            ],
        )
    except AuthorizationTicketRootPolicyError as exc:
        return result(blockers=[exc.code])
    except (OSError, KeyError, ValueError, TypeError, OverflowError) as exc:
        return result(
            blockers=["ml_queued_candidate_check_failed"],
            exception_type=type(exc).__name__,
            message=str(exc)[:500],
        )
