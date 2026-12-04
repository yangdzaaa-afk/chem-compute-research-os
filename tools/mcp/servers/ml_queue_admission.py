"""Daily local queue insertion, with durable intent and enqueue-only authority."""

from __future__ import annotations

import inspect
import json
import math
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from chem_compute_core.authorization import (
    AuthorizationTicketModel,
    evaluate_authorization_ticket_for_side_effect,
)
from chem_compute_core.contracts import GateStatus
from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    configured_execution_mode,
)
from chem_compute_core.file_output import publish_new_bytes
from chem_compute_core.sqlite_queue_consumer import SqliteQueueIntegrityError
from chem_mcp_shared import JsonDict, ToolSpec
from jsonschema import Draft202012Validator

from chem_compute_campaign import bind_ml_campaign_proposal_to_queue
from chem_compute_core import (
    DomainRef,
    InMemoryQueueConsumer,
    SqliteQueueConsumer,
    read_sqlite_queue_tasks,
)
from servers.authorization import (
    AuthorizationTicketRootPolicyError,
    assert_no_reparse_path,
    configured_authorization_context,
    resolve_project_root,
)


def _schema() -> JsonDict:
    from servers.ml_train import _artifact_scope_schema, _ranking_schema

    ranking = _artifact_scope_schema(_ranking_schema(restore=False))
    definitions = ranking.pop("$defs")
    ranking["properties"].pop("project_root")
    ranking["required"].remove("project_root")
    text = {"type": "string", "minLength": 1, "maxLength": 512, "pattern": r"\S"}
    properties = {
        name: dict(text)
        for name in (
            "project_root",
            "queue_database_path",
            "proposal_id",
            "campaign_id",
            "graph_id",
            "runner_profile_ref",
        )
    }
    properties.update(
        ranking_request=ranking,
        snapshot_sha256={"type": "string", "pattern": "^[0-9a-f]{64}$"},
        engine_family={"type": "string", "enum": ["vasp", "gaussian", "md", "ml"]},
        resource_hints={
            "type": "object",
            "properties": {
                name: {
                    "type": "integer",
                    "minimum": 1 if name in {"max_cpus", "max_walltime_minutes"} else 0,
                }
                for name in ("max_cpus", "max_walltime_minutes", "max_nodes", "max_gpus")
            }
            | {"max_storage_gb": {"type": "number", "minimum": 0}},
            "required": ["max_cpus", "max_walltime_minutes"],
            "additionalProperties": False,
        },
    )
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
        "$defs": definitions,
    }


def tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            name="ml_train_enqueue_candidate",
            description=(
                "Revalidate the full ranking_request and its local data, require snapshot_sha256 "
                "to match, and enqueue exactly one proposal_id in a project-local SQLite queue. "
                "Automatically record intent, enqueue-only internal authority and readback under "
                "CHEM_COMPUTE_EVIDENCE_ROOT outside the source tree. Repeating replay_request "
                "recovers the same task; never overwrite or dispatch. Explicit local preparation "
                "does not require research decisions or a remote project lease. Does not grant "
                "queue.dispatch/runner.dispatch, train, infer or qualify science. Daily modes only. "
                "Errors after a write attempt may leave complete artifacts; retry the same request."
                " Optional ranking_request.artifact_read_root explicitly admits historical "
                "model/prediction files within the current evidence root; CSV, pool and queue "
                "remain project-local. The declaration binds operation/intent; external rankings "
                "are revalidated again after authorization evidence and before queue writes."
            ),
            input_schema=_schema(),
            handler=ml_train_enqueue_candidate,
            annotations={
                "readOnlyHint": False,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": False,
            },
        )
    ]


def _queue_path(project: Path, value: str) -> Path:
    path = Path(value)
    if (
        not path.is_absolute()
        or ".." in path.parts
        or not path.is_relative_to(project)
        or path.suffix not in {".sqlite", ".sqlite3", ".db"}
    ):
        raise AuthorizationTicketRootPolicyError("ml_queue_path_invalid")
    for suffix in ("", "-journal", "-wal", "-shm"):
        assert_no_reparse_path(project, Path(str(path) + suffix))
        if suffix and not path.exists() and Path(str(path) + suffix).exists():
            raise AuthorizationTicketRootPolicyError("ml_queue_orphan_sidecar")
    if path.exists() and not path.is_file():
        raise AuthorizationTicketRootPolicyError("ml_queue_path_invalid")
    return path


def _check_resources(resources: JsonDict) -> None:
    for name, value in resources.items():
        if type(value) not in (int, float) or (name != "max_storage_gb" and type(value) is not int):
            raise ValueError(f"invalid_resource_budget:{name}")
        if value < 0 or not math.isfinite(value):
            raise ValueError(f"invalid_resource_budget:{name}")


def _bind(payload: JsonDict, proposal: JsonDict, queue, operation_id: str):
    return bind_ml_campaign_proposal_to_queue(
        proposal=proposal,
        campaign_id=payload["campaign_id"],
        graph_id=payload["graph_id"],
        queue_consumer=queue,
        authorization_ref=DomainRef(ref_type="authorization", ref_id=f"auth.local.{operation_id}"),
        # This field is a generic DomainRef in the queue contract, not a research gate.
        decision_package_ref=DomainRef(ref_type="operation_request", ref_id=operation_id),
        engine_family=payload["engine_family"],
        runner_profile_ref=payload["runner_profile_ref"],
        resource_hints=payload["resource_hints"],
    )


def _existing_record(database: Path, expected):
    if not database.exists():
        return None
    for attempt in range(4):
        try:
            record = read_sqlite_queue_tasks(
                database_path=database, task_ids=[expected.spec.task_id]
            )[0]
            break
        except SqliteQueueIntegrityError:
            # Concurrent initialization may still be committing. Repeat only
            # bounded read-only probes; never initialize an unrecognized file,
            # remove it, or infer success after a timeout.
            if attempt == 3:
                raise
            time.sleep(0.05)
        except ValueError as exc:
            # Schema/digests are checked before an absent explicit task.
            if str(exc) == f"Task {expected.spec.task_id} not found":
                return None
            raise
    if record.spec.model_dump(exclude={"enqueued_at"}) != expected.spec.model_dump(
        exclude={"enqueued_at"}
    ):
        raise ValueError("ML proposal task identity or payload drift")
    return record


def _publish(root: Path, path: Path, payload: JsonDict) -> None:
    assert_no_reparse_path(root, path)
    raw = (
        json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
    ).encode()
    try:
        publish_new_bytes(path, raw)
    except FileExistsError:
        assert_no_reparse_path(root, path)
        if not path.is_file() or path.read_bytes() != raw:
            raise ValueError("queue evidence destination content conflict") from None


def _implementation_sha256() -> str:
    import hashlib

    return sha(
        {
            name: hashlib.sha256(Path(inspect.getfile(value)).read_bytes()).hexdigest()
            for name, value in {
                "adapter": ml_train_enqueue_candidate,
                "campaign": bind_ml_campaign_proposal_to_queue,
                "queue": SqliteQueueConsumer,
                "authorization": evaluate_authorization_ticket_for_side_effect,
            }.items()
        }
    )


def ml_train_enqueue_candidate(arguments: JsonDict) -> JsonDict:
    from servers.ml_train import ml_train_rank_candidates

    mode = active_execution_mode() or configured_execution_mode()
    persistence_attempted = False
    queue_write_attempted = False
    progress: JsonDict = {}

    def result(**values: object) -> JsonDict:
        return {
            "schema_version": "chem.compute.ml.queue-admission.v1",
            "status": "ok",
            "execution_mode": mode.value,
            "side_effect_level": "P1_local_queue_write",
            "side_effects_executed": None if persistence_attempted else False,
            "persistence_attempted": persistence_attempted,
            "queue_write_attempted": queue_write_attempted,
            "queue_record_verified": False,
            "runner_dispatch_permitted": False,
            "training_executed": False,
            "evaluation_executed": False,
            "qualification_ceiling": "engineering_validation",
            **progress,
            **values,
        }

    if mode not in {ExecutionMode.ASSIST, ExecutionMode.REPRODUCIBLE}:
        return result(status="BLOCK", blockers=["ml_queue_daily_mode_required"])
    try:
        payload = json.loads(json.dumps(arguments, allow_nan=False))
        if not Draft202012Validator(_schema()).is_valid(payload):
            raise ValueError("queue admission request schema is invalid")
        project = resolve_project_root(payload["project_root"])
        payload["project_root"] = str(project)
        database = _queue_path(project, payload["queue_database_path"])
        _check_resources(payload["resource_hints"])
        ranked = ml_train_rank_candidates(
            {"project_root": str(project), **payload["ranking_request"]}
        )
        if ranked["status"] != "ok":
            return result(status="BLOCK", blockers=ranked["blockers"])
        if ranked["snapshot_sha256"] != payload["snapshot_sha256"]:
            raise ValueError("saved ranking hash differs from revalidated ranking")
        # Null is the original project-only contract and must not change an
        # existing operation identity. Explicit roots bind their admitted form.
        if payload["ranking_request"].get("artifact_read_root") is None:
            payload["ranking_request"].pop("artifact_read_root", None)
        else:
            payload["ranking_request"]["artifact_read_root"] = ranked["artifact_read_root"]
        proposals = [
            p
            for p in ranked["snapshot"]["bridge"]["campaign_task_proposals"]
            if p["proposal_id"] == payload["proposal_id"]
        ]
        if len(proposals) != 1:
            raise ValueError("proposal_id must select exactly one ranked proposal")
        proposal = proposals[0]
        operation_id = f"queue.operation.{sha(payload)}"
        progress.update(operation_id=operation_id, replay_request=payload)
        intent = {
            "schema_version": "chem.compute.ml.queue-intent.v1",
            "operation_id": operation_id,
            "replay_request": payload,
            "proposal_sha256": sha(proposal),
        }
        now = datetime.now(UTC)
        ticket = AuthorizationTicketModel(
            authorization_ticket_id=f"auth.local.{operation_id}",
            approval_decision_ref=f"local-tool-call:{operation_id}",
            side_effect_level="P1",
            allowed_actions=["queue.enqueue"],
            runner_profile_refs=[payload["runner_profile_ref"]],
            resource_limits=payload["resource_hints"],
            target_environment="local",
            stop_conditions=[
                "Local enqueue only; no dispatch, command execution or remote effects."
            ],
            expires_at=now + timedelta(minutes=5),
        )

        def resolve(ref):
            return ticket if ref.ref_id == ticket.authorization_ticket_id else None

        options = {
            "skip_authorization": False,
            "authorization_ticket_resolver": resolve,
            "target_environment": "local",
        }
        expected = _bind(payload, proposal, InMemoryQueueConsumer(**options), operation_id)
        _existing_record(database, expected)
        evaluation = evaluate_authorization_ticket_for_side_effect(
            ticket,
            action="queue.enqueue",
            target_environment="local",
            operator="local_tool_call",
            purpose="Persist exactly one ranked local candidate; no execution permission.",
            authoritative_refs=[
                operation_id,
                str(project),
                sha(intent),
                payload["snapshot_sha256"],
            ],
            runner_profile_ref=payload["runner_profile_ref"],
            requested_resources=payload["resource_hints"],
            now=now,
        )
        if evaluation.gate.status != GateStatus.PASS:
            raise ValueError("local enqueue authorization denied")
        code_sha256 = _implementation_sha256()
        # Require the configured base before creating project evidence children.
        configured_authorization_context({"project_root": str(project)}, create_directories=False)
        # Existing context may create project evidence subdirectories. Mark the
        # attempt before calling its mutating form.
        persistence_attempted = True
        context = configured_authorization_context({"project_root": str(project)})
        evidence = Path(context["evidence_root"])
        directory = evidence / "queue-operations" / operation_id
        attempt_id = uuid4().hex
        intent_path = directory / "intent.json"
        auth_path = directory / f"{attempt_id}.authorized.json"
        outcome_path = directory / f"{attempt_id}.outcome.json"
        for path in (intent_path, auth_path, outcome_path):
            assert_no_reparse_path(evidence, path)
        _publish(evidence, intent_path, intent)
        authorization = {
            "schema_version": "chem.compute.ml.queue-authorization.v1",
            "operation_id": operation_id,
            "intent_sha256": sha(intent),
            "created_at": now.isoformat(),
            "implementation_sha256": code_sha256,
            "ticket": ticket.model_dump(mode="json"),
            "evaluation": evaluation.model_dump(mode="json"),
        }
        _publish(evidence, auth_path, authorization)
        progress.update(
            intent_path=str(intent_path),
            authorization_record_path=str(auth_path),
            authorization_record_sha256=sha(authorization),
        )
        _queue_path(project, str(database))
        _existing_record(database, expected)
        if payload["ranking_request"].get("artifact_read_root") is not None:
            # This is a second trust boundary: durable intent/authorization may
            # have taken time or failed previously. Never enqueue a stale external
            # ranking solely because its first read preceded evidence publication.
            current = ml_train_rank_candidates(
                {"project_root": str(project), **payload["ranking_request"]}
            )
            if current["status"] != "ok":
                return result(status="BLOCK", blockers=current["blockers"])
            if current["snapshot_sha256"] != payload["snapshot_sha256"]:
                raise ValueError("external ranking changed before queue write")
        queue_write_attempted = True
        queue = SqliteQueueConsumer(database_path=database, **options)
        task = _bind(payload, proposal, queue, operation_id)
        if queue.get_task(task.spec.task_id) != task:
            raise ValueError("queued task readback mismatch")
        exported = task.model_dump(mode="json")
        outcome = {
            "schema_version": "chem.compute.ml.queue-outcome.v1",
            "operation_id": operation_id,
            "authorization_record_sha256": sha(authorization),
            "task": exported,
            "task_sha256": sha(exported),
            "recorded_at": datetime.now(UTC).isoformat(),
        }
        _publish(evidence, outcome_path, outcome)
        return result(
            task=exported,
            task_sha256=sha(exported),
            queue_record_verified=True,
            outcome_record_path=str(outcome_path),
            outcome_record_sha256=sha(outcome),
            dataset_revalidated=True,
            uncertainty_calibrated=False,
            model_execution_verified=False,
        )
    except AuthorizationTicketRootPolicyError as exc:
        return result(status="BLOCK", blockers=[exc.code])
    except (OSError, KeyError, ValueError, TypeError, OverflowError) as exc:
        return result(
            status="BLOCK",
            blockers=["ml_queue_admission_failed"],
            exception_type=type(exc).__name__,
            message=str(exc)[:500],
        )
