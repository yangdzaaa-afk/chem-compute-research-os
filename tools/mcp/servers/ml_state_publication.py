"""Publish one queued fixed state through the existing daily input publisher."""

from __future__ import annotations

import hashlib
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

from chem_compute_campaign import MlCandidateStatePlan
from chem_compute_core import QueueTaskState, read_sqlite_queue_tasks
from servers.authorization import (
    AuthorizationTicketRootPolicyError,
    assert_no_reparse_path,
    resolve_project_root,
)
from servers.ml_queue_admission import _queue_path
from servers.ml_state_admission import _admitted_specs
from servers.ml_state_admission import _schema as admission_schema
from servers.vasp_daily_publication import _project_path, vasp_input_publish_daily

BINDING_NAME = "candidate-state-inputs.json"


def _binding(operation_id, plan_sha256, database, spec, admission, publication_request):
    """The same content commitment is used for publication and read-only recovery."""
    return {
        "schema_version": "chem.compute.ml.state-input-publication.v1",
        "operation_id": operation_id,
        "plan_sha256": plan_sha256,
        "queue_database_path": str(database),
        "task_spec": spec,
        "task_spec_sha256": sha(spec),
        "admission_request": admission,
        "publication_request": publication_request,
        "runner_dispatch_permitted": False,
        "execution_permitted": False,
        "qualification_ceiling": "engineering_validation",
    }


def _schema() -> JsonDict:
    admission = admission_schema(artifact_scope=True)
    definitions = admission.pop("$defs")
    admission["properties"].pop("project_root")
    admission["required"].remove("project_root")
    text = {"type": "string", "minLength": 1}
    digest = {"type": "string", "pattern": "^[0-9a-f]{64}$"}
    return {
        "type": "object",
        "properties": {
            "project_root": dict(text),
            "admission_request": admission,
            "task_id": dict(text),
            "task_spec_sha256": dict(digest),
            "workdir": dict(text),
            "potcar_component_paths": {
                "type": "array",
                "minItems": 1,
                "maxItems": 256,
                "items": dict(text),
            },
            "expected_binding_sha256": dict(digest),
        },
        "required": [
            "project_root",
            "admission_request",
            "task_id",
            "task_spec_sha256",
            "workdir",
            "potcar_component_paths",
        ],
        "additionalProperties": False,
        "$defs": definitions,
    }


def tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            name="ml_train_publish_vasp_state",
            description=(
                "Revalidate a pinned state admission_request (omit its inner project_root), original "
                "sources and every admitted task spec in the existing local queue. Select one "
                "undispatched task by task_id and complete task_spec_sha256. Publish exactly its "
                "prepared input receipt using ordered local POTCAR components and the existing "
                "daily publisher into an explicit project child workdir. Save candidate-state-inputs.json "
                "binding the fixed queue spec, full replay sources and publication request. Existing "
                "identical files are reused; conflicts are never overwritten. Replay rechecks all "
                "sources and resumes partial files. Does not mutate, claim or dispatch queue tasks, "
                "run models/training/science, or grant execution authority. Not a multi-file or "
                "cross-source transaction; failed attempts may leave files. Daily modes only."
                " Explicit nested preparation_request.artifact_read_root admits historical "
                "model/prediction files; CSV/pool/queue, POTCAR sources and outputs remain "
                "project-local. Normalize scope into the original operation, binding and replay. "
                "Recheck external sources before inputs, before binding and before success. "
                "Saved tasks/manifests grant no read scope, execution or scientific authority."
                " Recover the committed group without replaying first-time planning: parent "
                "and sibling progress is allowed, the selected task must remain undispatched. "
                "Revalidate project-local and external sources plus exact group specs before "
                "inputs, binding and success; preserve original binding identity and partial files."
            ),
            input_schema=_schema(),
            handler=ml_train_publish_vasp_state,
            annotations={
                "readOnlyHint": False,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": False,
            },
        )
    ]


def _observe(database: Path, expected, task_id: str):
    records = read_sqlite_queue_tasks(
        database_path=database, task_ids=[s.task_id for s in expected]
    )
    if [r.spec for r in records] != list(expected):
        raise ValueError("admitted state group differs from the revalidated fixed plan")
    task = next((r for r in records if r.spec.task_id == task_id), None)
    if task is None:
        raise ValueError("selected state task is absent from the admitted group")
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
        raise ValueError("state input publication requires an undispatched task")
    return task


def ml_train_publish_vasp_state(arguments: JsonDict) -> JsonDict:
    from servers.ml_state_collection import _revalidate_inputs
    from servers.vasp import _publish_vasp_compiled_inputs

    mode = active_execution_mode() or configured_execution_mode()
    write_attempted = False
    progress: JsonDict = {}

    def result(**values: object) -> JsonDict:
        return {
            "schema_version": "chem.compute.ml.state-input-publication-operation.v1",
            "status": "BLOCK",
            "execution_mode": mode.value,
            "side_effect_level": "P2_local_file_write",
            "write_attempted": write_attempted,
            "side_effects_executed": None if write_attempted else False,
            "side_effects_may_have_occurred": write_attempted,
            "filesystem_materialized": False,
            "queue_binding_verified": False,
            "queue_mutation_performed": False,
            "runner_dispatch_permitted": False,
            "execution_permitted": False,
            "final_input_approved": False,
            "training_executed": False,
            "model_execution_verified": False,
            "qualification_ceiling": "engineering_validation",
            **progress,
            **values,
        }

    if mode not in {ExecutionMode.ASSIST, ExecutionMode.REPRODUCIBLE}:
        return result(blockers=["ml_state_publication_daily_mode_required"])
    try:
        from servers.ml_queued_candidate_check import _admit_ranking_paths
        from servers.ml_train import _artifact_read_scope, _artifact_scope_result

        payload = json.loads(json.dumps(arguments, allow_nan=False))
        if not Draft202012Validator(_schema()).is_valid(payload):
            raise ValueError("queued state publication request schema is invalid")
        lexical_project = Path(payload["project_root"])
        if lexical_project.is_absolute():
            assert_no_reparse_path(Path(lexical_project.anchor), lexical_project)
        project = resolve_project_root(payload["project_root"])
        payload["project_root"] = str(project)
        workdir = _project_path(project, payload["workdir"])
        if workdir == project or (workdir.exists() and not workdir.is_dir()):
            raise ValueError("workdir must be a project child directory")
        binding_path = _project_path(project, str(workdir / BINDING_NAME))
        for value in payload["potcar_component_paths"]:
            _project_path(project, value)
        admission = {"project_root": str(project), **payload["admission_request"]}
        preparation = admission["plan_request"]["preparation_request"]
        scope = _artifact_read_scope(preparation)
        scope_result = _artifact_scope_result(scope)
        preparation.pop("artifact_read_root", None)
        preparation.update(scope_result)
        database = _queue_path(project, preparation["queue_database_path"])
        _admit_ranking_paths(project, preparation, artifact_read_root=scope)
        request = admission["plan_request"]
        plan = MlCandidateStatePlan.model_validate_json(
            json.dumps(request["expected_plan"])
        ).model_dump(mode="json")
        plan_sha256 = sha(plan)
        if plan != request["expected_plan"] or plan_sha256 != request["expected_plan_sha256"]:
            raise ValueError("historical plan content commitment mismatch")
        fixed_preparation = {"project_root": str(project), **preparation}
        # An admitted group already pins the historical parent observation.
        # Recover original inputs and exact stored specs, without requiring the
        # parent to still satisfy first-time planning's undispatched snapshot.
        _revalidate_inputs(project, fixed_preparation, plan, mode, artifact_scope=True)
        operation_id = "state-queue.operation." + sha(admission)
        expected = _admitted_specs(plan, operation_id)
        task = _observe(database, expected, payload["task_id"])

        def revalidate_fixed_inputs():
            _queue_path(project, str(database))
            _admit_ranking_paths(project, fixed_preparation, artifact_read_root=scope)
            _revalidate_inputs(project, fixed_preparation, plan, mode, artifact_scope=True)
            _observe(database, expected, payload["task_id"])

        spec = task.spec.model_dump(mode="json")
        if sha(spec) != payload["task_spec_sha256"]:
            raise ValueError("selected state task spec digest mismatch")
        prepared = spec["task_payload"]["prepared_input"]
        publication_request = {
            "project_root": str(project),
            "workdir": str(workdir),
            "receipt": prepared["render_receipt"],
            "receipt_sha256": prepared["receipt_sha256"],
            "potcar_component_paths": payload["potcar_component_paths"],
        }
        binding = _binding(
            operation_id, plan_sha256, database, spec, admission, publication_request
        )
        raw = (
            json.dumps(binding, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
        ).encode()
        digest = hashlib.sha256(raw).hexdigest()
        if payload.get("expected_binding_sha256", digest) != digest:
            raise ValueError("state publication binding differs from pinned digest")
        if binding_path.exists() and (
            not binding_path.is_file() or binding_path.read_bytes() != raw
        ):
            raise FileExistsError("state publication binding conflicts with existing path")
        progress.update(
            replay_request={**payload, "expected_binding_sha256": digest},
            binding_path=str(binding_path),
            binding_sha256=digest,
        )
        # The existing publisher admits all input/source paths and checks all
        # known input conflicts before its first write. The binding conflict
        # above is also checked before that call; later races remain partial.
        revalidate_fixed_inputs()
        write_attempted = True
        published = vasp_input_publish_daily(publication_request)
        write_attempted = published["write_attempted"]
        if published["status"] != "ok":
            return result(blockers=published["blockers"], publication=published)
        _project_path(project, str(binding_path))
        # A source change while publishing inputs must not gain a task binding.
        # Preserve the publisher's exact files for explicit repair and replay.
        revalidate_fixed_inputs()
        write_attempted = True
        saved = _publish_vasp_compiled_inputs(workdir, {BINDING_NAME: raw})
        # Binding publication is a later persistence boundary than the daily
        # publisher's readback. Verify its exact files again before reporting
        # the queue-to-input connection; this is still not an atomic snapshot.
        manifest_raw = (
            json.dumps(
                published["manifest"], sort_keys=True, separators=(",", ":"), allow_nan=False
            )
            + "\n"
        ).encode()
        files = [
            *published["manifest"]["files"],
            {
                "name": "daily-input-publication.json",
                "byte_length": len(manifest_raw),
                "sha256": published["manifest_sha256"],
            },
            {"name": BINDING_NAME, "byte_length": len(raw), "sha256": digest},
        ]
        for item in files:
            path = _project_path(project, str(workdir / item["name"]))
            length = item["byte_length"]
            if not path.is_file() or path.stat().st_size != length:
                raise ValueError("published state input file size changed before readback")
            with path.open("rb") as handle:
                content = handle.read(length + 1)
            if len(content) != length or hashlib.sha256(content).hexdigest() != item["sha256"]:
                raise ValueError("published state input content changed before readback")
        revalidate_fixed_inputs()
        changed = bool(published["side_effects_executed"] or saved["written_files"])
        return result(
            status="ok",
            **scope_result,
            filesystem_materialized=True,
            queue_binding_verified=True,
            side_effects_executed=changed,
            side_effects_may_have_occurred=changed,
            binding=binding,
            publication=published,
            binding_publication=saved,
            group_transaction_atomic=False,
        )
    except AuthorizationTicketRootPolicyError as exc:
        return result(blockers=[exc.code])
    except FileExistsError:
        return result(blockers=["local_output_exists"])
    except (OSError, KeyError, ValueError, TypeError, OverflowError) as exc:
        return result(
            blockers=["ml_state_input_publication_failed"],
            exception_type=type(exc).__name__,
            message=str(exc)[:500],
        )
