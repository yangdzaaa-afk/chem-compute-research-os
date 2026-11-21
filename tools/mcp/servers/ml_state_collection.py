"""Read-only recovery of a committed publication for completed-state collection.

This verifies historical content commitments against the current queue, not a
new plan admission. Mutable parent/child progress must not invalidate history.
No publisher, queue consumer, parser approval or execution is invoked here.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    configured_execution_mode,
)
from chem_compute_vasp.input_compile import replay_legacy_daily_vasp_input_bundle
from chem_compute_vasp.modeling import (
    VaspCollectedEnergySource,
    VaspCollectedInputBinding,
    vasp_collected_energy_review_ref,
)
from chem_mcp_shared import JsonDict, ToolSpec
from jsonschema import Draft202012Validator

from chem_compute_campaign import MlCandidateStatePlan
from chem_compute_core import QueueTaskSpec, QueueTaskState, read_sqlite_queue_tasks
from chem_compute_vasp import (
    VaspDailyInputRenderingRequest,
    render_daily_vasp_input_bundle,
    restore_daily_vasp_input_bundle,
)
from servers.authorization import (
    AuthorizationTicketRootPolicyError,
    assert_no_reparse_path,
    resolve_project_root,
)
from servers.ml_queue_admission import _queue_path
from servers.ml_state_admission import _admitted_specs
from servers.ml_state_admission import _schema as admission_schema
from servers.ml_state_publication import BINDING_NAME, _binding
from servers.vasp_daily_publication import MANIFEST_NAME, _manifest, _potcar_snapshot, _project_path
from servers.vasp_electrochemistry_tools import (
    _check_source_paths,
    _collected_read_scope,
    _collected_scope_result,
    _collected_scope_schema,
)

MAX_BINDING_BYTES = 32 * 1024 * 1024


def _bytes(value):
    return (
        json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
    ).encode()


def _schema() -> JsonDict:
    from servers.ml_train import _artifact_scope_schema

    source = VaspCollectedEnergySource.model_json_schema()
    definitions = source.pop("$defs")
    source["properties"].pop("input_binding")
    digest = {"type": "string", "pattern": "^[0-9a-f]{64}$"}
    return _collected_scope_schema(
        _artifact_scope_schema(
            {
                "type": "object",
                "properties": {
                    "project_root": {"type": "string", "minLength": 1},
                    "publication_binding_path": {"type": "string", "minLength": 1},
                    "publication_binding_sha256": dict(digest),
                    "source": source,
                    "input_file_artifact_ids": VaspCollectedInputBinding.model_json_schema()[
                        "properties"
                    ]["file_artifact_ids"],
                    "expected_source_sha256": dict(digest),
                },
                "required": [
                    "project_root",
                    "publication_binding_path",
                    "publication_binding_sha256",
                    "source",
                    "input_file_artifact_ids",
                ],
                "additionalProperties": False,
                "$defs": definitions,
            }
        )
    )


def tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            name="ml_train_prepare_published_state_collection",
            description=(
                "Read a pinned candidate-state-inputs.json, revalidate its committed admission, "
                "original ranking/data/model sources, exact current group specs, prepared inputs, "
                "ordered POTCAR sources and both publication manifests. Require the selected task "
                "completed with the supplied run and all seven collected artifact IDs. Derive the "
                "input binding from the queued receipt, retaining publication provenance in the "
                "returned source/review context. Caller explicitly supplies energy/reference choices "
                "and artifact identities; independent reviews are still required by bind_state. "
                "Read-only: never repairs files, mutates queue, approves reviews or runs science. "
                "Historical commitments are content integrity, not issuer/execution authentication; "
                "sources must remain available and observations are not atomic. Daily modes only."
                " Optional artifact_read_root is a current caller declaration for historical "
                "model/prediction reads. It must match the saved canonical preparation scope; "
                "a manifest never grants read scope. Optional collected_read_root admits only "
                "collected files inside the current evidence root. CSV/pool/queue/publication "
                "remain project-local. Redeclare scopes on replay; independent review is required."
            ),
            input_schema=_schema(),
            handler=ml_train_prepare_published_state_collection,
            annotations={
                "readOnlyHint": True,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": False,
            },
        )
    ]


def _verify_file(project, path, digest, size):
    path = _project_path(project, str(path))
    if not path.is_file() or path.stat().st_size != size:
        raise ValueError("published input file size mismatch")
    with path.open("rb") as handle:
        content = handle.read(size + 1)
    if len(content) != size or hashlib.sha256(content).hexdigest() != digest:
        raise ValueError("published input file content mismatch")


def _observe(project, database, expected, source):
    _queue_path(project, str(database))
    records = read_sqlite_queue_tasks(
        database_path=database, task_ids=[s.task_id for s in expected]
    )
    if [r.spec for r in records] != list(expected):
        raise ValueError("committed state group differs from current queue specs")
    task = next((r for r in records if r.spec.task_id == source.task_id), None)
    if task is None or task.state != QueueTaskState.COMPLETED or task.run_id != source.run_id:
        raise ValueError("collection requires the selected completed task and matching run")
    if not set(source.required_file_artifact_ids).issubset(task.produced_evidence_refs):
        raise ValueError("completed task does not cover all seven collected artifacts")
    payload = task.spec.task_payload
    if (
        source.state_ref != payload["state_ref"]
        or source.structure_identity_ref != payload["structure_identity_ref"]
    ):
        raise ValueError("collection state/structure differs from selected task")
    return task


def _revalidate_inputs(project, request, plan, mode, *, artifact_scope=False):
    """Recompute fixed input preparation from original ranking and explicit inputs.

    Queue progress is deliberately excluded: its historical observation hash is
    already committed by every admitted spec's operation ID and authorization.
    """
    from servers.ml_train import (
        _artifact_read_scope,
        _artifact_scope_result,
        ml_train_validate_ranking,
    )

    if not artifact_scope and request.get("artifact_read_root") is not None:
        raise ValueError("external input recovery requires explicit caller opt-in")
    scope_result = _artifact_scope_result(_artifact_read_scope(request)) if artifact_scope else {}

    ranked = ml_train_validate_ranking(
        {key: request[key] for key in ("project_root", "snapshot", "snapshot_sha256")}
        | scope_result
    )
    if ranked["status"] != "ok":
        raise ValueError("original ranking sources failed revalidation: " + str(ranked["blockers"]))
    payload = plan["task_specs"][0]["task_payload"]
    proposals = [
        p
        for p in ranked["snapshot"]["bridge"]["campaign_task_proposals"]
        if p["proposal_id"] == payload["proposal_id"]
    ]
    if len(proposals) != 1:
        raise ValueError("committed proposal is absent from original ranking")
    proposal = proposals[0]
    if (
        proposal["candidate_ref"] != payload["candidate_ref"]
        or proposal["prediction_provenance"] != payload["prediction_provenance"]
    ):
        raise ValueError("committed candidate lineage differs from ranking")
    imported = ranked["snapshot"]["request"]["candidate_predictions"]
    roles = imported["request"]["label_identity_spec"]
    identities = next(
        c["identity_refs"]
        for c in imported["candidate_scores"]
        if c["candidate_ref"] == proposal["candidate_ref"]
    )
    structures = [identities[col] for col in roles["structure_columns"]]
    if set(structures) != set(request["structure_requests"]) or len(set(structures)) != len(
        structures
    ):
        raise ValueError("committed structures differ from ranked identities")
    sources = [
        request["task_id"],
        proposal["proposal_id"],
        proposal["candidate_ref"],
        "ranking_snapshot_sha256:" + request["snapshot_sha256"],
        "queue_task_sha256:" + request["task_sha256"],
        *proposal["evidence_refs"],
    ]
    inputs = {}
    committed_inputs = {
        spec["task_payload"]["structure_identity_ref"]: spec["task_payload"]["prepared_input"]
        for spec in plan["task_specs"]
    }
    for identity in sorted(structures):
        raw = dict(request["structure_requests"][identity])
        if raw["canonical_structure"]["canonical_object_id"] != identity:
            raise ValueError("explicit structure identity mismatch")
        raw["execution_mode"] = mode.value
        raw["source_refs"] = list(dict.fromkeys([*raw["source_refs"], *sources]))
        request_model = VaspDailyInputRenderingRequest.model_validate_json(json.dumps(raw))
        committed_version = committed_inputs[identity]["render_receipt"]["schema_version"]
        if committed_version == "chem.compute.vasp.daily-input-rendering.v1":
            receipt = replay_legacy_daily_vasp_input_bundle(request_model)
        else:
            receipt = render_daily_vasp_input_bundle(request_model)
        rendered = receipt.model_dump(mode="json")
        inputs[identity] = {"render_receipt": rendered, "receipt_sha256": sha(rendered)}
    preparation = {
        "schema_version": "chem.compute.ml.vasp-candidate-preparation.v1",
        **scope_result,
        "execution_mode": mode.value,
        "task_id": request["task_id"],
        "task_sha256": request["task_sha256"],
        "snapshot_sha256": request["snapshot_sha256"],
        "candidate_ref": proposal["candidate_ref"],
        "proposal_id": proposal["proposal_id"],
        "reaction_edge_ref": identities[roles["reaction_column"]],
        "label_identity_spec": roles,
        "prediction_provenance": proposal["prediction_provenance"],
        "structure_inputs": inputs,
        "runner_dispatch_permitted": False,
        "filesystem_materialized": False,
        "qualification_ceiling": "engineering_validation",
    }
    if (
        sha(preparation) != request["expected_preparation_sha256"]
        or sha(preparation) != plan["preparation_sha256"]
    ):
        raise ValueError("historical input preparation differs from original sources")
    for spec in plan["task_specs"]:
        item = spec["task_payload"]
        if item["prepared_input"] != inputs[item["structure_identity_ref"]]:
            raise ValueError("committed state input differs from rederived preparation")


@dataclass(frozen=True)
class _PublishedStateInputs:
    project: Path
    scope_result: JsonDict
    database: Path
    preparation: JsonDict
    plan: JsonDict
    expected: tuple[QueueTaskSpec, ...]
    selected: QueueTaskSpec
    workdir: Path
    sources: tuple[Path, ...]
    raw: bytes


def _restore_published_state_inputs(payload, task_id):
    """Admit current paths/scope and reconstruct a pinned publication, read-only.

    Mutable task progress is intentionally checked by the operation's caller.
    Historical manifests never grant current read or execution scope.
    """
    from servers.ml_queued_candidate_check import _admit_ranking_paths
    from servers.ml_train import _artifact_read_scope, _artifact_scope_result

    lexical = Path(payload["project_root"])
    if lexical.is_absolute():
        assert_no_reparse_path(Path(lexical.anchor), lexical)
    project = resolve_project_root(payload["project_root"])
    payload["project_root"] = str(project)
    scope = _artifact_read_scope(payload)
    scope_result = _artifact_scope_result(scope)
    payload.pop("artifact_read_root", None)
    payload.update(scope_result)
    path = _project_path(project, payload["publication_binding_path"])
    if path.name != BINDING_NAME or not path.is_file() or path.stat().st_size > MAX_BINDING_BYTES:
        raise ValueError("publication binding must be a bounded existing standard manifest")
    with path.open("rb") as handle:
        raw = handle.read(MAX_BINDING_BYTES + 1)
    if (
        len(raw) > MAX_BINDING_BYTES
        or hashlib.sha256(raw).hexdigest() != payload["publication_binding_sha256"]
    ):
        raise ValueError("publication binding digest mismatch")
    binding = json.loads(raw)
    if _bytes(binding) != raw:
        raise ValueError("publication binding must preserve canonical saved bytes")
    admission = binding["admission_request"]
    if not Draft202012Validator(admission_schema(artifact_scope=True)).is_valid(
        admission
    ) or admission["project_root"] != str(project):
        raise ValueError("saved admission request schema or project mismatch")
    plan_request = admission["plan_request"]
    preparation = {"project_root": str(project), **plan_request["preparation_request"]}
    # Historical bytes commit scope; only this caller's current declaration
    # admits it. Never infer external permission from a saved manifest.
    if preparation.get("artifact_read_root") != scope_result.get("artifact_read_root"):
        raise ValueError("caller artifact scope differs from saved preparation")
    database = _queue_path(project, preparation["queue_database_path"])
    _admit_ranking_paths(project, preparation, artifact_read_root=scope)
    historical_publication = binding["publication_request"]
    historical_workdir = _project_path(project, historical_publication["workdir"])
    for value in historical_publication["potcar_component_paths"]:
        _project_path(project, value)
    for name in ("POSCAR", "INCAR", "KPOINTS", "POTCAR", "POTCAR.manifest.json", MANIFEST_NAME):
        _project_path(project, str(historical_workdir / name))
    plan = MlCandidateStatePlan.model_validate_json(
        json.dumps(plan_request["expected_plan"])
    ).model_dump(mode="json")
    if plan != plan_request["expected_plan"] or sha(plan) != plan_request["expected_plan_sha256"]:
        raise ValueError("historical plan content commitment mismatch")
    operation = "state-queue.operation." + sha(admission)
    expected = _admitted_specs(plan, operation)
    selected = next((s for s in expected if s.task_id == task_id), None)
    if selected is None:
        raise ValueError("collected task is absent from committed plan")
    prepared = selected.task_payload["prepared_input"]
    publication = binding["publication_request"]
    workdir = _project_path(project, publication["workdir"])
    if path != workdir / BINDING_NAME or workdir == project:
        raise ValueError("publication binding workdir mismatch")
    sources = [_project_path(project, p) for p in publication["potcar_component_paths"]]
    for name in ("POSCAR", "INCAR", "KPOINTS", "POTCAR", "POTCAR.manifest.json", MANIFEST_NAME):
        _project_path(project, str(workdir / name))
    expected_publication = {
        "project_root": str(project),
        "workdir": str(workdir),
        "receipt": prepared["render_receipt"],
        "receipt_sha256": prepared["receipt_sha256"],
        "potcar_component_paths": [str(p) for p in sources],
    }
    if binding != _binding(
        operation,
        sha(plan),
        database,
        selected.model_dump(mode="json"),
        admission,
        expected_publication,
    ):
        raise ValueError("publication binding differs from committed queue/input content")
    return _PublishedStateInputs(
        project,
        scope_result,
        database,
        preparation,
        plan,
        tuple(expected),
        selected,
        workdir,
        tuple(sources),
        raw,
    )


def _verify_published_state_inputs(context, mode):
    """Revalidate original scientific sources, then all exact published bytes."""
    project, preparation, plan = context.project, context.preparation, context.plan
    workdir, sources, raw = context.workdir, context.sources, context.raw
    _revalidate_inputs(project, preparation, plan, mode, artifact_scope=True)
    receipt = restore_daily_vasp_input_bundle(
        context.selected.task_payload["prepared_input"]["render_receipt"],
        expected_sha256=context.selected.task_payload["prepared_input"]["receipt_sha256"],
    )
    planned = {f.relative_path: f.content.encode() for f in receipt.rendered_files}
    planned["POTCAR"] = _potcar_snapshot(sources, receipt.request)
    manifest_raw = _bytes(
        _manifest(
            project,
            workdir,
            mode,
            receipt,
            context.selected.task_payload["prepared_input"]["receipt_sha256"],
            sources,
            planned,
        )
    )
    planned[MANIFEST_NAME] = manifest_raw
    planned[BINDING_NAME] = raw
    for name, content in planned.items():
        _verify_file(project, workdir / name, hashlib.sha256(content).hexdigest(), len(content))
    return {
        name: (hashlib.sha256(content).hexdigest(), len(content))
        for name, content in planned.items()
    }


def ml_train_prepare_published_state_collection(arguments: JsonDict) -> JsonDict:
    mode = active_execution_mode() or configured_execution_mode()

    def result(**values):
        return {
            "schema_version": "chem.compute.ml.published-state-collection.v1",
            "status": "BLOCK",
            "execution_mode": mode.value,
            "side_effect_level": "P0",
            "side_effects_executed": False,
            "queue_mutation_performed": False,
            "runner_dispatch_permitted": False,
            "execution_permitted": False,
            "review_gates_created": False,
            "training_executed": False,
            "model_execution_verified": False,
            "qualification_ceiling": "engineering_validation",
            **values,
        }

    if mode not in {ExecutionMode.ASSIST, ExecutionMode.REPRODUCIBLE}:
        return result(blockers=["ml_state_collection_daily_mode_required"])
    try:
        payload = json.loads(json.dumps(arguments, allow_nan=False))
        if not Draft202012Validator(_schema()).is_valid(payload):
            raise ValueError("published state collection request schema is invalid")
        lexical = Path(payload["project_root"])
        if lexical.is_absolute():
            assert_no_reparse_path(Path(lexical.anchor), lexical)
        project = resolve_project_root(payload["project_root"])
        collection_scope = _collected_read_scope(payload)
        collection_root = _check_source_paths(
            project,
            {**payload["source"], "input_binding": True},
            collected_read_root=collection_scope,
        )
        context = _restore_published_state_inputs(payload, payload["source"]["task_id"])
        project, scope_result = context.project, context.scope_result
        database, expected = context.database, context.expected
        prepared = context.selected.task_payload["prepared_input"]
        input_binding = VaspCollectedInputBinding.model_validate_json(
            json.dumps(
                {
                    "receipt": prepared["render_receipt"],
                    "receipt_sha256": prepared["receipt_sha256"],
                    "file_artifact_ids": payload["input_file_artifact_ids"],
                    "publication_binding_ref": "ml.state-input-publication."
                    + payload["publication_binding_sha256"],
                }
            )
        )
        source = VaspCollectedEnergySource.model_validate_json(
            json.dumps(
                {**payload["source"], "input_binding": input_binding.model_dump(mode="json")}
            )
        )
        _observe(project, database, expected, source)
        _verify_published_state_inputs(context, mode)
        # Collected inputs may be copied into a separate collection directory.
        for name, (digest, size) in input_binding.expected_files().items():
            _verify_file(collection_root, Path(source.output_directory) / name, digest, size)
        _check_source_paths(
            project, source.model_dump(mode="json"), collected_read_root=collection_scope
        )
        _observe(project, database, expected, source)
        value = source.model_dump(mode="json")
        digest = sha(value)
        if payload.get("expected_source_sha256", digest) != digest:
            raise ValueError("collection source differs from pinned replay")
        return result(
            status="ok",
            **scope_result,
            **_collected_scope_result(collection_scope),
            source=value,
            source_sha256=digest,
            review_context_ref=vasp_collected_energy_review_ref(source),
            required_review_evidence_refs=list(source.input_binding_evidence_refs),
            queue_binding_verified=True,
            published_inputs_verified=True,
            validation_scope="committed_publication_and_completed_queue; outputs_require_reviewed_bind_state",
            replay_request={
                **payload,
                **_collected_scope_result(collection_scope),
                "expected_source_sha256": digest,
            },
        )
    except AuthorizationTicketRootPolicyError as exc:
        return result(blockers=[exc.code])
    except (OSError, KeyError, ValueError, TypeError, OverflowError, StopIteration) as exc:
        return result(
            blockers=["ml_published_state_collection_failed"],
            exception_type=type(exc).__name__,
            message=str(exc)[:500],
        )
