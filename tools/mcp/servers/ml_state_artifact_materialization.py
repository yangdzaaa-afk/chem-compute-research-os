"""Daily original-archive materialization through the existing exclusive publisher."""

from __future__ import annotations

import json
import os
from contextlib import suppress

from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    configured_execution_mode,
)
from chem_compute_ops.artifact_local_materialization import (
    ARTIFACT_MATERIALIZATION_PROFILE,
    ArtifactMaterializationError,
    ArtifactMaterializationReceipt,
    ArtifactMaterializationRequest,
    artifact_materialization_command,
    materialize_archived_artifact,
    read_materialized_artifact,
)
from chem_mcp_shared import ToolSpec
from jsonschema import Draft202012Validator

from servers import authorization as auth
from servers.ml_state_artifact_archive import (
    _checkpoint,
    _destination,
    _load,
    _local_authority,
    _OriginalRunner,
    _scoped_store,
    _source_key,
)
from servers.ml_state_artifact_archive import (
    _schema as archive_schema,
)
from servers.ml_training_publication import (
    MAX_RECORD_BYTES,
    _evidence,
    _json,
    _path,
    _read,
    _Records,
)

RECEIPT_VERSION = "chem.compute.ml.state-artifact-materialization-receipt.v1"


def _schema(*, inspect=False):
    schema = archive_schema(inspect=True)
    schema["properties"].pop("project_lease_path")
    text = {"type": "string", "minLength": 1}
    digest = {"type": "string", "pattern": "^[0-9a-f]{64}$"}
    pinned = {
        "type": "object",
        "properties": {"path": text, "sha256": digest},
        "required": ["path", "sha256"],
        "additionalProperties": False,
    }
    if inspect:
        schema["properties"].update(receipt_path=text, receipt_sha256=digest)
        schema["required"].extend(["receipt_path", "receipt_sha256"])
    else:
        schema["properties"].update(
            destination_directory=text,
            operation_dir=text,
            materialization_project_lease_path=text,
            operator=text,
            purpose=text,
            resume_from=pinned,
        )
        schema["required"].extend(
            [
                "destination_directory",
                "operation_dir",
                "materialization_project_lease_path",
                "operator",
                "purpose",
            ]
        )
    return schema


def tools():
    return [
        ToolSpec(
            name="ml_train_materialize_vasp_state_artifact",
            description=(
                "Materialize one original filename from a complete hash-pinned archive into an explicit existing external "
                "destination_directory, with no overwrite or adoption. Supply original inspection/runtime/collection digests, "
                "filename/max_bytes (strict integer 0..128 MiB), checkpoint_path/sha256, fresh separate operation_dir, "
                "operator/purpose and an independent current materialization_project_lease_path covering local/materialize/vasp, "
                "ops.artifact_materialization.v1 and the filename. Existing issuer derives the exact directory/file/artifact ticket. "
                "Pinned-directory publisher rechecks current sources and authority immediately before/after publication. "
                "Save intents, observed replies and receipts; unknown publication never retries/adopts. resume_from pins a saved "
                "receipt for read-only full replay. No remote reads, archive writes, queue mutations, training or scientific approval. "
                "Daily modes only; explicit environment evidence scope required for writes; payload cap excludes record overhead."
            ),
            input_schema=_schema(),
            handler=ml_train_materialize_vasp_state_artifact,
            annotations={
                "readOnlyHint": False,
                "destructiveHint": False,
                "idempotentHint": False,
                "openWorldHint": False,
            },
        ),
        ToolSpec(
            name="ml_train_inspect_vasp_state_materialization",
            description=(
                "Read a pinned materialization receipt and original archive checkpoint, revalidate original completed sources, "
                "historical admission, archive objects and unchanged local directory/file identity. Supply original state/runtime/collection "
                "fields and digests, filename/max_bytes, checkpoint_path/sha256 and receipt_path/sha256. Current leases or environment "
                "write permission are unnecessary. No transport, ticket/record/object/file writes, repair, queue or scientific qualification."
            ),
            input_schema=_schema(inspect=True),
            handler=ml_train_inspect_vasp_state_materialization,
            annotations={
                "readOnlyHint": True,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": False,
            },
        ),
    ]


def _receipt_value(payload, receipt):
    return {
        "schema_version": RECEIPT_VERSION,
        "source_sha256": _source_key(payload),
        "archive_checkpoint_sha256": payload["checkpoint_sha256"],
        "receipt": receipt.model_dump(mode="json"),
    }


def _receipt(payload, evidence, pinned, checkpoint):
    value = _json(_read(_path([evidence], pinned["path"]), MAX_RECORD_BYTES, pinned["sha256"]))
    if (
        set(value) != {"schema_version", "source_sha256", "archive_checkpoint_sha256", "receipt"}
        or value["schema_version"] != RECEIPT_VERSION
        or value["source_sha256"] != _source_key(payload)
        or value["archive_checkpoint_sha256"] != payload["checkpoint_sha256"]
    ):
        raise ValueError("materialization receipt source binding mismatch")
    receipt = ArtifactMaterializationReceipt.model_validate_json(json.dumps(value["receipt"]))
    if sha(receipt.request.checkpoint.model_dump(mode="json")) != sha(
        checkpoint.model_dump(mode="json")
    ):
        raise ValueError("materialization receipt archive mismatch")
    if receipt.original_artifact.byte_size > payload["max_bytes"]:
        raise ValueError("materialization receipt exceeds caller budget")
    directory = _path([evidence], receipt.request.destination_directory)
    if not directory.is_dir() or directory == evidence:
        raise ValueError("materialization receipt directory outside dedicated scope")
    return receipt


def _summary(receipt):
    return {
        "original_artifact": receipt.original_artifact.model_dump(mode="json"),
        "archived_artifact": receipt.archived_artifact.model_dump(mode="json"),
        "local_path": str(receipt.path),
        "collection_result_sha256": receipt.collection_result_sha256,
        "materialization_receipt_id": receipt.receipt_id,
    }


def _operation(arguments, *, inspect=False):
    mode = active_execution_mode() or configured_execution_mode()
    state = {
        "runtime_store_open_attempted": False,
        "internal_ticket_issue_attempted": False,
        "operation_directory_claimed": False,
        "materialization_call_attempted": False,
    }
    records = observed = saved = None
    may_publish = False

    def result(**values):
        return {
            "schema_version": "chem.compute.ml.state-artifact-materialization-operation.v1",
            "status": "BLOCK",
            "execution_mode": mode.value,
            **state,
            "side_effects_executed": None if any(state.values()) else False,
            "publication_may_have_occurred": may_publish,
            "local_file_verified": False,
            "artifact_read_attempted": False,
            "object_write_attempted": False,
            "queue_mutation_performed": False,
            "runner_submission_permitted": False,
            "training_executed": False,
            "qualification_ceiling": "engineering_validation_only",
            "records": records.saved if records else [],
            "record_attempts": records.attempts if records else [],
            "receipt": saved,
            **values,
        }

    if mode not in {ExecutionMode.ASSIST, ExecutionMode.REPRODUCIBLE}:
        return result(blockers=["state_materialization_daily_mode_required"])
    try:
        payload = json.loads(json.dumps(arguments, allow_nan=False))
        if (
            not Draft202012Validator(_schema(inspect=inspect)).is_valid(payload)
            or type(payload["max_bytes"]) is not int
        ):
            raise ValueError("materialization request schema invalid")
        runtime, source, evidence = _load(payload, mode, state)
        checkpoint = _checkpoint(
            payload,
            evidence,
            {"path": payload["checkpoint_path"], "sha256": payload["checkpoint_sha256"]},
        )
        if not checkpoint.complete:
            raise ValueError("materialization requires a confirmed complete archive")
        runner = _OriginalRunner(source, state)
        destination, store_root = _destination(
            checkpoint.request.destination.model_dump(mode="json"), evidence
        )
        store = _scoped_store(destination.profile, evidence)
        if inspect or payload.get("resume_from"):
            pinned = (
                {"path": payload["receipt_path"], "sha256": payload["receipt_sha256"]}
                if inspect
                else payload["resume_from"]
            )
            receipt = _receipt(payload, evidence, pinned, checkpoint)
            if (
                not inspect
                and receipt.request.destination_directory != payload["destination_directory"]
            ):
                raise ValueError("materialization replay destination mismatch")
            read_materialized_artifact(
                receipt, runner=runner, artifact_store=store, collection_request=source[7]
            )
            source[9]()
            return result(
                status="ok",
                blockers=[],
                side_effects_executed=False,
                local_file_verified=True,
                receipt=pinned,
                **_summary(receipt),
            )

        configured = _evidence(os.environ.get("CHEM_COMPUTE_EVIDENCE_ROOT"))
        with auth.project_authorization_scope(payload["project_root"], read_only=True):
            current_root = auth.configured_authorization_context(
                {**runtime.authorization_context, "evidence_root": str(configured)},
                create_directories=False,
            )["evidence_root"]
        if current_root != evidence:
            raise ValueError("materialization environment evidence differs from accepted runtime")
        directory = _path([evidence], payload["destination_directory"])
        operation = _path([evidence], payload["operation_dir"])
        if (
            str(directory) != payload["destination_directory"]
            or not directory.is_dir()
            or directory == evidence
            or operation == evidence
            or operation.exists()
            or not operation.parent.is_dir()
            or any(
                a.is_relative_to(b) or b.is_relative_to(a)
                for a, b in (
                    (directory, store_root),
                    (directory, operation),
                    (operation, store_root),
                )
            )
            or os.path.lexists(directory / payload["filename"])
        ):
            raise ValueError(
                "materialization requires separate existing output/fresh attempt and no existing filename"
            )
        command = artifact_materialization_command(
            directory, source[8], filename=payload["filename"]
        )
        source[9]()
        with auth.project_authorization_scope(payload["project_root"]):
            state["internal_ticket_issue_attempted"] = True
            issued = auth.issue_project_operation_ticket(
                {
                    **runtime.authorization_context,
                    "project_lease_path": payload["materialization_project_lease_path"],
                },
                action="artifact.materialize",
                operation="materialize",
                engine="vasp",
                target="local",
                remote_paths=[],
                expected_artifacts=[payload["filename"]],
                command_candidates=[command],
            )
        if issued.get("status") != "authorized" or not issued.get("ticket_path"):
            raise ValueError("current materialization project authority denied")

        def current():
            return _local_authority(
                runtime.authorization_context,
                issued["ticket_path"],
                action="artifact.materialize",
                operation="materialize",
                profile_id=ARTIFACT_MATERIALIZATION_PROFILE,
                files=[payload["filename"]],
                command=command,
            )

        ticket, budget = current()
        if source[8].byte_size > budget:
            raise ValueError("materialization exceeds current storage budget")
        request = ArtifactMaterializationRequest(
            checkpoint=checkpoint,
            collection_request=source[7],
            destination_directory=str(directory),
            max_bytes=payload["max_bytes"],
            authorization_ticket=ticket,
            operator=payload["operator"],
            purpose=payload["purpose"],
        )

        def revalidate():
            source[9]()
            _checkpoint(
                payload,
                evidence,
                {"path": payload["checkpoint_path"], "sha256": payload["checkpoint_sha256"]},
            )
            _path([evidence], str(directory))
            if sha(current()[0].model_dump(mode="json")) != sha(ticket.model_dump(mode="json")):
                raise ValueError("materialization current authority changed")

        revalidate()
        records = _Records(operation, [evidence], _source_key(payload))
        operation.mkdir(exist_ok=False)
        state["operation_directory_claimed"] = True
        records.save("started.json", {"source_sha256": _source_key(payload), "request": payload})
        records.save(
            "materialization-intent.json",
            {"request": request.model_dump(mode="json"), "source_sha256": _source_key(payload)},
        )
        state["materialization_call_attempted"] = True
        may_publish = None  # An unexpected exception can occur after publication.
        observed = materialize_archived_artifact(
            request, runner=runner, artifact_store=store, revalidate=revalidate
        )
        may_publish = True
        saved = records.save("materialization-observed.json", _receipt_value(payload, observed))
        read_materialized_artifact(
            observed, runner=runner, artifact_store=store, collection_request=source[7]
        )
        revalidate()
        saved = records.save("materialization-receipt.json", _receipt_value(payload, observed))
        return result(
            status="ok",
            blockers=[],
            side_effects_executed=True,
            local_file_verified=True,
            authorization_ticket_path=issued["ticket_path"],
            **_summary(observed),
        )
    except Exception as error:
        progress = {"exception_type": type(error).__name__}
        if isinstance(error, ArtifactMaterializationError):
            may_publish = error.publication_may_have_occurred
            progress.update(
                stage=error.stage,
                authorization_receipt=error.authorization_receipt.model_dump(mode="json"),
            )
        if observed is not None:
            progress["observed_materialization_receipt"] = observed.model_dump(mode="json")
        if records is not None and state["operation_directory_claimed"]:
            if observed is not None and saved is None:
                # Preserve the actual returned receipt if its first record failed.
                # This does not confirm the operation or reconstruct unknown writes;
                # the normal inspector must revalidate the original receipt/files.
                with suppress(OSError, ValueError):
                    saved = records.save(
                        "materialization-recovery-receipt.json", _receipt_value(payload, observed)
                    )
            with suppress(OSError, ValueError):
                records.save(
                    "failure.json", {**progress, "publication_may_have_occurred": may_publish}
                )
        return result(blockers=["state_materialization_failed"], **progress)


def ml_train_materialize_vasp_state_artifact(arguments):
    return _operation(arguments)


def ml_train_inspect_vasp_state_materialization(arguments):
    return _operation(arguments, inspect=True)
