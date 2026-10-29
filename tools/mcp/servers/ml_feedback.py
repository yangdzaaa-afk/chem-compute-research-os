"""Read-only daily adapter for validated labels and existing queue observations."""

from __future__ import annotations

import json
from pathlib import Path

from chem_compute_core.durable_state import durable_state_payload_sha256
from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    configured_execution_mode,
)
from chem_mcp_shared import JsonDict, ToolSpec
from pydantic import ValidationError

from chem_compute_campaign import plan_ml_campaign_next_round
from chem_compute_core import QueueTaskRecord, read_sqlite_queue_tasks
from chem_compute_ml import MlDatasetUpdateReceipt, validate_ml_dataset_update_receipt
from servers.authorization import (
    AuthorizationTicketRootPolicyError,
    assert_no_reparse_path,
    resolve_project_root,
)
from servers.ml_data import _check_dataset_paths, _dataset_schema


def tools() -> list[ToolSpec]:
    schema = _dataset_schema("dataset_update", MlDatasetUpdateReceipt)
    schema["properties"].update(
        {
            "queue_database_path": {"type": "string", "minLength": 1},
            "round_id": {"type": "string", "minLength": 1},
            "campaign_id": {"type": "string", "minLength": 1},
            "graph_id": {"type": "string", "minLength": 1},
            "label_task_bindings": {
                "type": "object",
                "minProperties": 1,
                "maxProperties": 1000,
                "propertyNames": {"minLength": 1},
                "additionalProperties": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
            },
        }
    )
    schema["required"].extend(
        ["queue_database_path", "round_id", "campaign_id", "graph_id", "label_task_bindings"]
    )
    return [
        ToolSpec(
            name="ml_train_plan_next_round",
            description=(
                "Revalidate both project-local CSV snapshots in an existing label-update "
                "receipt, then read an explicit task set from an existing local SQLite queue "
                "in one transaction. Bind completed candidate/run/evidence/dataset lineage "
                "and, for imported candidates, their pre-bound explicit reaction/structure roles "
                "and return a deterministic next-round preparation plan. Does not append "
                "labels, save plans, train, dispatch or qualify science. Daily modes only. "
                "SQLite WAL readers may coordinate local auxiliary files."
            ),
            input_schema=schema,
            handler=ml_train_plan_next_round,
            annotations={
                "readOnlyHint": True,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": False,
            },
        )
    ]


def _check_feedback_paths(project: Path, arguments: JsonDict) -> Path:
    receipt = arguments["dataset_update"]
    if not isinstance(receipt, dict):
        raise ValueError("dataset_update must be an object")
    for key in ("base_snapshot", "updated_snapshot"):
        snapshot = receipt.get(key)
        sources = snapshot.get("source_hashes") if isinstance(snapshot, dict) else None
        if not isinstance(sources, list) or not sources:
            raise ValueError("each feedback snapshot must bind exactly one CSV source path")
        paths = set()
        for record in sources:
            source = record.get("source_path") if isinstance(record, dict) else None
            if not isinstance(source, str) or not source:
                raise ValueError("feedback snapshot source_path must be a nonempty string")
            paths.add(source)
        _check_dataset_paths(project, paths)
    value = arguments["queue_database_path"]
    if not isinstance(value, str) or not value:
        raise AuthorizationTicketRootPolicyError("ml_feedback_queue_path_invalid")
    path = Path(value)
    if not path.is_absolute() or ".." in path.parts or not path.is_relative_to(project):
        raise AuthorizationTicketRootPolicyError("ml_feedback_queue_path_invalid")
    try:
        assert_no_reparse_path(project, path)
        # SQLite can inspect journal/WAL/shared-memory siblings. Admit these
        # paths too before any CSV validator or database connection is invoked.
        for suffix in ("-journal", "-wal", "-shm"):
            assert_no_reparse_path(project, Path(str(path) + suffix))
    except AuthorizationTicketRootPolicyError as exc:
        raise AuthorizationTicketRootPolicyError("ml_feedback_queue_path_invalid") from exc
    if not path.is_file() or not path.resolve().is_relative_to(project):
        raise AuthorizationTicketRootPolicyError("ml_feedback_queue_path_invalid")
    return path


class _ObservedTasks:
    """Lookup over one lazily loaded observation; no queue mutation interface."""

    def __init__(self, database_path: Path, task_ids: tuple[str, ...]) -> None:
        self.database_path = database_path
        self.task_ids = task_ids
        self.records: tuple[QueueTaskRecord, ...] = ()
        self._by_id: dict[str, QueueTaskRecord] | None = None

    def get_task(self, task_id: str) -> QueueTaskRecord | None:
        # Campaign validates the receipt before its first queue lookup. Loading
        # all requested records here preserves that order and one transaction.
        if self._by_id is None:
            self.records = read_sqlite_queue_tasks(
                database_path=self.database_path, task_ids=self.task_ids
            )
            self._by_id = {record.spec.task_id: record for record in self.records}
        return self._by_id.get(task_id)


def ml_train_plan_next_round(arguments: JsonDict) -> JsonDict:
    mode = active_execution_mode() or configured_execution_mode()

    def result(**values: object) -> JsonDict:
        return {
            "schema_version": "chem.compute.ml.feedback-operation.v1",
            "execution_mode": mode.value,
            "status": "ok",
            "side_effects_executed": False,
            "side_effect_level": "P0",
            "training_executed": False,
            "evaluation_executed": False,
            "qualification_ceiling": "fixture_validated_only",
            **values,
        }

    if mode not in {ExecutionMode.ASSIST, ExecutionMode.REPRODUCIBLE}:
        return result(status="BLOCK", blockers=["ml_feedback_daily_mode_required"])
    try:
        if set(arguments) != {
            "project_root",
            "queue_database_path",
            "round_id",
            "campaign_id",
            "graph_id",
            "dataset_update",
            "label_task_bindings",
        }:
            raise ValueError("feedback request fields missing or unknown")
        project = resolve_project_root(arguments["project_root"])
        # Copy JSON before any model validator, which may re-read the CSVs.
        payload = json.loads(json.dumps(arguments, allow_nan=False))
        database = _check_feedback_paths(project, payload)
        bindings = payload["label_task_bindings"]
        if (
            not isinstance(bindings, dict)
            or not 1 <= len(bindings) <= 1000
            or any(not isinstance(key, str) or not key.strip() for key in bindings)
            or any(not isinstance(value, str) for value in bindings.values())
        ):
            raise ValueError("feedback requires 1..1000 explicit task-to-label bindings")
        observed = _ObservedTasks(database, tuple(sorted(bindings)))
        plan = plan_ml_campaign_next_round(
            round_id=payload["round_id"],
            campaign_id=payload["campaign_id"],
            graph_id=payload["graph_id"],
            queue_consumer=observed,
            dataset_update=payload["dataset_update"],
            label_task_bindings=bindings,
            dataset_update_validator=validate_ml_dataset_update_receipt,
        )
        serialized = plan.model_dump(mode="json")
        records = [record.model_dump(mode="json") for record in observed.records]
        return result(
            plan=serialized,
            plan_sha256=durable_state_payload_sha256(serialized),
            dataset_revalidated=True,
            queue_origin="existing_local_sqlite_observation",
            queue_observation={
                "database_path": str(database),
                "record_sha256": {
                    record["spec"]["task_id"]: durable_state_payload_sha256(record)
                    for record in records
                },
                "snapshot_sha256": durable_state_payload_sha256(records),
            },
        )
    except AuthorizationTicketRootPolicyError as exc:
        return result(status="BLOCK", blockers=[exc.code])
    except ValidationError as exc:
        return result(
            status="BLOCK",
            blockers=["ml_feedback_validation_failed"],
            validation_errors=exc.errors(
                include_input=False, include_context=False, include_url=False
            ),
        )
    except (KeyError, ValueError, TypeError, OverflowError) as exc:
        return result(
            status="BLOCK", blockers=["ml_feedback_validation_failed"], message=str(exc)[:500]
        )
    except OSError as exc:
        return result(
            status="BLOCK",
            blockers=["ml_feedback_source_read_failed"],
            exception_type=type(exc).__name__,
        )
