"""Daily original-archive materialization through the existing exclusive publisher."""

from __future__ import annotations

import json
import os
from contextlib import suppress
from hashlib import sha256

from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    configured_execution_mode,
)
from chem_compute_core.file_output import PinnedOutputDirectory
from chem_compute_ops.artifact_local_materialization import (
    ARTIFACT_MATERIALIZATION_PROFILE,
    ArtifactMaterializationError,
    ArtifactMaterializationPreparation,
    ArtifactMaterializationReceipt,
    ArtifactMaterializationReconciliation,
    ArtifactMaterializationRequest,
    artifact_materialization_command,
    materialize_archived_artifact,
    read_materialization_reconciliation,
    read_materialized_artifact,
    reconcile_materialized_artifact,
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
    _canonical,
    _evidence,
    _json,
    _path,
    _read,
    _Records,
)

RECEIPT_VERSION = "chem.compute.ml.state-artifact-materialization-receipt.v1"
PREPARATION_VERSION = "chem.compute.ml.state-artifact-materialization-preparation.v1"
RECONCILIATION_VERSION = "chem.compute.ml.state-artifact-materialization-reconciliation.v1"
RECORD_ACTION = "artifact.materialization.record"
RECONCILIATION_FILENAME = "materialization-reconciliation.json"


def _schema(*, inspect=False, reconcile=False, persist=False):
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
    if reconcile:
        schema["properties"].update(preparation_path=text, preparation_sha256=digest)
        schema["required"].extend(["preparation_path", "preparation_sha256"])
        if persist:
            schema["properties"].update(
                operation_dir=text,
                materialization_project_lease_path=text,
                operator=text,
                purpose=text,
                max_total_record_bytes={
                    "type": "integer",
                    "minimum": 0,
                    "maximum": MAX_RECORD_BYTES,
                },
                expected_reconciliation_sha256=digest,
            )
            schema["required"].extend(
                [
                    "operation_dir",
                    "materialization_project_lease_path",
                    "operator",
                    "purpose",
                    "max_total_record_bytes",
                ]
            )
    elif inspect:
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
                "receipt for read-only full replay. Before final publication, save the exact preparation under the same current "
                "write scope; retain its returned pin for explicit read-only reconciliation after a lost reply. "
                "No remote reads, archive writes, queue mutations, training or scientific approval. "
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
                "write permission are unnecessary. Also accepts a caller-retained complete reconciliation document, checking its "
                "original preparation and full first observation. No transport, ticket/record/object/file writes, repair, queue or scientific qualification."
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
        ToolSpec(
            name="ml_train_reconcile_vasp_state_materialization",
            description=(
                "Explicitly reconcile a lost local-publication reply from the original hash-pinned preparation_path/sha256. "
                "Restore original state/runtime/collection and complete archive, historical admission and the exact original "
                "staged file identity under the final name. Same bytes in a new inode, missing preparation or remaining hard "
                "links block. Return reconciliation_document containing the full preparation and receipt, and its canonical "
                "UTF-8 JSON byte SHA-256; caller retains/persists that complete document for the ordinary inspector and "
                "seven-file source tool. No record/file/object write, ticket, current lease, environment write permission, "
                "transport, retry, cleanup, queue change, training or scientific qualification. Daily modes only."
            ),
            input_schema=_schema(reconcile=True),
            handler=ml_train_reconcile_vasp_state_materialization,
            annotations={
                "readOnlyHint": True,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": False,
            },
        ),
        ToolSpec(
            name="ml_train_persist_vasp_state_materialization_reconciliation",
            description=(
                "Explicitly reconcile an original prepared publication and save the full verified reconciliation document "
                "without a manual JSON file write. Supply the original preparation/source/archive pins and strict max_bytes, "
                "fresh separate operation_dir, current materialization_project_lease_path covering local/materialize/vasp, "
                "ops.artifact_materialization.v1 and the original filename, operator/purpose, and strict max_total_record_bytes "
                "(0..128000000) for intent plus complete document. Existing issuer derives artifact.materialization.record "
                "with an exact directory/document/source/budget descriptor. Optional expected_reconciliation_sha256 binds "
                "a previous read-only observation; all write-time checks retain that first complete observation. Return a "
                "receipt pin accepted by the original inspector and seven-file source recovery. Current evidence environment "
                "required. No original payload write, transport, cleanup, retry, queue mutation, training or scientific review. "
                "A failed post-save check preserves the actual pin; uncertain saves retain attempts without adoption. "
                "Issuer/directory overhead is outside the two-record JSON budget. Daily modes only."
            ),
            input_schema=_schema(reconcile=True, persist=True),
            handler=ml_train_persist_vasp_state_materialization_reconciliation,
            annotations={
                "readOnlyHint": False,
                "destructiveHint": False,
                "idempotentHint": False,
                "openWorldHint": False,
            },
        ),
    ]


def _receipt_value(payload, receipt):
    return _record_value(payload, RECEIPT_VERSION, "receipt", receipt)


def _record_value(payload, version, field, value):
    return {
        "schema_version": version,
        "source_sha256": _source_key(payload),
        "archive_checkpoint_sha256": payload["checkpoint_sha256"],
        field: value.model_dump(mode="json"),
    }


def _record(payload, evidence, pinned, checkpoint, versions):
    value = _json(_read(_path([evidence], pinned["path"]), MAX_RECORD_BYTES, pinned["sha256"]))
    version = value.get("schema_version")
    if version not in versions:
        raise ValueError("materialization record version invalid")
    field, model = versions[version]
    if (
        set(value) != {"schema_version", "source_sha256", "archive_checkpoint_sha256", field}
        or value["source_sha256"] != _source_key(payload)
        or value["archive_checkpoint_sha256"] != payload["checkpoint_sha256"]
    ):
        raise ValueError("materialization record source binding mismatch")
    document = model.model_validate_json(json.dumps(value[field]))
    receipt = _ordinary_receipt(document)
    if sha(receipt.request.checkpoint.model_dump(mode="json")) != sha(
        checkpoint.model_dump(mode="json")
    ):
        raise ValueError("materialization receipt archive mismatch")
    if receipt.original_artifact.byte_size > payload["max_bytes"]:
        raise ValueError("materialization receipt exceeds caller budget")
    directory = _path([evidence], receipt.request.destination_directory)
    if not directory.is_dir() or directory == evidence:
        raise ValueError("materialization receipt directory outside dedicated scope")
    return document


def _receipt(payload, evidence, pinned, checkpoint):
    return _record(
        payload,
        evidence,
        pinned,
        checkpoint,
        {
            RECEIPT_VERSION: ("receipt", ArtifactMaterializationReceipt),
            RECONCILIATION_VERSION: ("reconciliation", ArtifactMaterializationReconciliation),
        },
    )


def _ordinary_receipt(document):
    return (
        document.receipt
        if isinstance(document, ArtifactMaterializationReconciliation)
        else document
    )


def _read_receipt(document, **kwargs):
    if isinstance(document, ArtifactMaterializationReconciliation):
        read_materialization_reconciliation(document, **kwargs)
    else:
        read_materialized_artifact(document, **kwargs)
    return _ordinary_receipt(document)


def _summary(receipt):
    return {
        "original_artifact": receipt.original_artifact.model_dump(mode="json"),
        "archived_artifact": receipt.archived_artifact.model_dump(mode="json"),
        "local_path": str(receipt.path),
        "collection_result_sha256": receipt.collection_result_sha256,
        "materialization_receipt_id": receipt.receipt_id,
    }


class _MaterializationOperation:
    """Own one request, its observed publication state and recovery records."""

    def __init__(self):
        self.mode = active_execution_mode() or configured_execution_mode()
        self.state = {
            "runtime_store_open_attempted": False,
            "internal_ticket_issue_attempted": False,
            "operation_directory_claimed": False,
            "materialization_call_attempted": False,
            "record_write_attempted": False,
        }
        self.records = self.observed = self.saved = self.prepared = None
        self.may_publish = False
        self.record_may_publish = False

    def result(self, **values):
        return {
            "schema_version": "chem.compute.ml.state-artifact-materialization-operation.v1",
            "status": "BLOCK",
            "execution_mode": self.mode.value,
            **self.state,
            "side_effects_executed": None if any(self.state.values()) else False,
            "publication_may_have_occurred": self.may_publish,
            "record_publication_may_have_occurred": self.record_may_publish,
            "local_file_verified": False,
            "artifact_read_attempted": False,
            "object_write_attempted": False,
            "queue_mutation_performed": False,
            "runner_submission_permitted": False,
            "training_executed": False,
            "qualification_ceiling": "engineering_validation_only",
            "records": self.records.saved if self.records else [],
            "record_attempts": self.records.attempts if self.records else [],
            "receipt": self.saved,
            "preparation": self.prepared,
            **values,
        }

    def run(self, arguments, *, inspect=False, reconcile=False, persist=False):
        if self.mode not in {ExecutionMode.ASSIST, ExecutionMode.REPRODUCIBLE}:
            return self.result(blockers=["state_materialization_daily_mode_required"])
        try:
            self.payload = json.loads(json.dumps(arguments, allow_nan=False))
            if (
                not Draft202012Validator(
                    _schema(inspect=inspect, reconcile=reconcile, persist=persist)
                ).is_valid(self.payload)
                or type(self.payload["max_bytes"]) is not int
            ):
                raise ValueError("materialization request schema invalid")
            if persist and (
                type(self.payload["max_total_record_bytes"]) is not int
                or not self.payload["operator"].strip()
                or not self.payload["purpose"].strip()
            ):
                raise ValueError("materialization record budget or operator invalid")
            self.runtime, self.source, self.evidence = _load(self.payload, self.mode, self.state)
            self.checkpoint = _checkpoint(
                self.payload,
                self.evidence,
                {"path": self.payload["checkpoint_path"], "sha256": self.payload["checkpoint_sha256"]},
            )
            if not self.checkpoint.complete:
                raise ValueError("materialization requires a confirmed complete archive")
            self.runner = _OriginalRunner(self.source, self.state)
            destination, self.store_root = _destination(
                self.checkpoint.request.destination.model_dump(mode="json"), self.evidence
            )
            self.store = _scoped_store(destination.profile, self.evidence)
            if reconcile:
                return self.reconcile(persist=persist)
            if inspect or self.payload.get("resume_from"):
                return self.inspect(inspect=inspect)
            return self.materialize()
        except Exception as error:
            return self.failure(error, persist=persist)

    def reconcile(self, *, persist):
        pinned = {
            "path": self.payload["preparation_path"],
            "sha256": self.payload["preparation_sha256"],
        }
        preparation = _record(
            self.payload,
            self.evidence,
            pinned,
            self.checkpoint,
            {PREPARATION_VERSION: ("preparation", ArtifactMaterializationPreparation)},
        )
        self.prepared = pinned
        reconciled = reconcile_materialized_artifact(
            preparation, runner=self.runner, artifact_store=self.store, collection_request=self.source[7]
        )
        self.source[9]()
        document = _record_value(self.payload, RECONCILIATION_VERSION, "reconciliation", reconciled)
        raw = _canonical(document)
        if len(raw) > MAX_RECORD_BYTES:
            raise ValueError("materialization reconciliation record budget exceeded")
        digest = sha256(raw).hexdigest()
        if persist:
            return self.persist_reconciliation(preparation, reconciled, document, raw, digest)
        return self.result(
            status="ok",
            blockers=[],
            side_effects_executed=False,
            publication_may_have_occurred=True,
            local_file_verified=True,
            reconciliation_document=document,
            reconciliation_sha256=digest,
            **_summary(reconciled.receipt),
        )

    def persist_reconciliation(self, preparation, reconciled, document, raw, digest):
        self.may_publish = True  # Historical payload is verified; it is never republished here.
        if self.payload.get("expected_reconciliation_sha256", digest) != digest:
            raise ValueError("reconciliation differs from the selected first observation")
        if len(raw) > self.payload["max_total_record_bytes"]:
            raise ValueError("reconciliation exceeds caller record budget")
        configured = _evidence(os.environ.get("CHEM_COMPUTE_EVIDENCE_ROOT"))
        with auth.project_authorization_scope(self.payload["project_root"], read_only=True):
            current_root = auth.configured_authorization_context(
                {**self.runtime.authorization_context, "evidence_root": str(configured)},
                create_directories=False,
            )["evidence_root"]
        if current_root != self.evidence:
            raise ValueError("record environment differs from original evidence scope")
        operation = _path([self.evidence], self.payload["operation_dir"])
        directory = _path([self.evidence], preparation.request.destination_directory)
        preparation_directory = _path([self.evidence], self.prepared["path"]).parent
        if (
            str(operation) != self.payload["operation_dir"]
            or operation == self.evidence
            or operation.exists()
            or not operation.parent.is_dir()
            or any(
                operation.is_relative_to(p) or p.is_relative_to(operation)
                for p in (directory, self.store_root, preparation_directory)
            )
        ):
            raise ValueError("reconciliation record requires a fresh separate attempt")
        command = _canonical(
            {
                "operation": RECORD_ACTION,
                "operation_dir": str(operation),
                "record_filename": RECONCILIATION_FILENAME,
                "source_sha256": _source_key(self.payload),
                "preparation": self.prepared,
                "preparation_id": preparation.preparation_id,
                "reconciliation_id": reconciled.reconciliation_id,
                "reconciliation_sha256": digest,
                "reconciliation_byte_size": len(raw),
                "original_artifact": preparation.original_artifact.model_dump(mode="json"),
                "destination_directory": str(directory),
                "max_total_record_bytes": self.payload["max_total_record_bytes"],
                "operator": self.payload["operator"],
                "purpose": self.payload["purpose"],
            }
        ).decode("ascii")
        self.source[9]()
        with auth.project_authorization_scope(self.payload["project_root"]):
            self.state["internal_ticket_issue_attempted"] = True
            issued = auth.issue_project_operation_ticket(
                {
                    **self.runtime.authorization_context,
                    "project_lease_path": self.payload["materialization_project_lease_path"],
                },
                action=RECORD_ACTION,
                operation="materialize",
                engine="vasp",
                target="local",
                remote_paths=[],
                expected_artifacts=[self.payload["filename"]],
                command_candidates=[command],
            )
        if issued.get("status") != "authorized" or not issued.get("ticket_path"):
            raise ValueError("current materialization record authority denied")

        def current_record_authority():
            return _local_authority(
                self.runtime.authorization_context,
                issued["ticket_path"],
                action=RECORD_ACTION,
                operation="materialize",
                profile_id=ARTIFACT_MATERIALIZATION_PROFILE,
                files=[self.payload["filename"]],
                command=command,
            )

        ticket, budget = current_record_authority()
        intent = {
            "schema_version": "chem.compute.ml.materialization-reconciliation-record-intent.v1",
            "source_sha256": _source_key(self.payload),
            "command": command,
            "authorization_ticket": ticket.model_dump(mode="json"),
            "authorization_ticket_path": issued["ticket_path"],
        }
        record_bytes = len(_canonical(intent)) + len(raw)
        if record_bytes > min(budget, self.payload["max_total_record_bytes"]):
            raise ValueError("total reconciliation records exceed storage budget")

        def revalidate_record(record_directory=None):
            if record_directory is not None:
                record_directory.verify()
            self.source[9]()
            _checkpoint(
                self.payload,
                self.evidence,
                {
                    "path": self.payload["checkpoint_path"],
                    "sha256": self.payload["checkpoint_sha256"],
                },
            )
            _record(
                self.payload,
                self.evidence,
                self.prepared,
                self.checkpoint,
                {PREPARATION_VERSION: ("preparation", ArtifactMaterializationPreparation)},
            )
            _path([self.evidence], str(operation))
            read_materialization_reconciliation(
                reconciled,
                runner=self.runner,
                artifact_store=self.store,
                collection_request=self.source[7],
            )
            if sha(current_record_authority()[0].model_dump(mode="json")) != sha(
                ticket.model_dump(mode="json")
            ):
                raise ValueError("record authority changed")

        revalidate_record()
        operation.mkdir(exist_ok=False)
        self.state["operation_directory_claimed"] = True
        with PinnedOutputDirectory(operation) as record_directory:
            self.records = _Records(
                operation,
                [self.evidence],
                _source_key(self.payload),
                pinned_directory=record_directory,
            )
            revalidate_record(record_directory)
            self.state["record_write_attempted"] = True
            self.records.save("reconciliation-intent.json", intent)
            revalidate_record(record_directory)
            self.record_may_publish = None
            self.saved = self.records.save(RECONCILIATION_FILENAME, document)
            self.record_may_publish = True
            revalidate_record(record_directory)
        return self.result(
            status="ok",
            blockers=[],
            side_effects_executed=True,
            local_file_verified=True,
            reconciliation_sha256=digest,
            record_bytes=record_bytes,
            authorization_ticket_path=issued["ticket_path"],
            **_summary(reconciled.receipt),
        )

    def inspect(self, *, inspect):
        pinned = (
            {"path": self.payload["receipt_path"], "sha256": self.payload["receipt_sha256"]}
            if inspect
            else self.payload["resume_from"]
        )
        document = _receipt(self.payload, self.evidence, pinned, self.checkpoint)
        receipt = _ordinary_receipt(document)
        if (
            not inspect
            and receipt.request.destination_directory != self.payload["destination_directory"]
        ):
            raise ValueError("materialization replay destination mismatch")
        _read_receipt(
            document, runner=self.runner, artifact_store=self.store, collection_request=self.source[7]
        )
        self.source[9]()
        return self.result(
            status="ok",
            blockers=[],
            side_effects_executed=False,
            local_file_verified=True,
            receipt=pinned,
            **_summary(receipt),
        )

    def materialize(self):
        configured = _evidence(os.environ.get("CHEM_COMPUTE_EVIDENCE_ROOT"))
        with auth.project_authorization_scope(self.payload["project_root"], read_only=True):
            current_root = auth.configured_authorization_context(
                {**self.runtime.authorization_context, "evidence_root": str(configured)},
                create_directories=False,
            )["evidence_root"]
        if current_root != self.evidence:
            raise ValueError("materialization environment evidence differs from accepted runtime")
        directory = _path([self.evidence], self.payload["destination_directory"])
        operation = _path([self.evidence], self.payload["operation_dir"])
        if (
            str(directory) != self.payload["destination_directory"]
            or not directory.is_dir()
            or directory == self.evidence
            or operation == self.evidence
            or operation.exists()
            or not operation.parent.is_dir()
            or any(
                a.is_relative_to(b) or b.is_relative_to(a)
                for a, b in (
                    (directory, self.store_root),
                    (directory, operation),
                    (operation, self.store_root),
                )
            )
            or os.path.lexists(directory / self.payload["filename"])
        ):
            raise ValueError(
                "materialization requires separate existing output/fresh attempt and no existing filename"
            )
        command = artifact_materialization_command(
            directory, self.source[8], filename=self.payload["filename"]
        )
        self.source[9]()
        with auth.project_authorization_scope(self.payload["project_root"]):
            self.state["internal_ticket_issue_attempted"] = True
            issued = auth.issue_project_operation_ticket(
                {
                    **self.runtime.authorization_context,
                    "project_lease_path": self.payload["materialization_project_lease_path"],
                },
                action="artifact.materialize",
                operation="materialize",
                engine="vasp",
                target="local",
                remote_paths=[],
                expected_artifacts=[self.payload["filename"]],
                command_candidates=[command],
            )
        if issued.get("status") != "authorized" or not issued.get("ticket_path"):
            raise ValueError("current materialization project authority denied")

        def current():
            return _local_authority(
                self.runtime.authorization_context,
                issued["ticket_path"],
                action="artifact.materialize",
                operation="materialize",
                profile_id=ARTIFACT_MATERIALIZATION_PROFILE,
                files=[self.payload["filename"]],
                command=command,
            )

        ticket, budget = current()
        if self.source[8].byte_size > budget:
            raise ValueError("materialization exceeds current storage budget")
        request = ArtifactMaterializationRequest(
            checkpoint=self.checkpoint,
            collection_request=self.source[7],
            destination_directory=str(directory),
            max_bytes=self.payload["max_bytes"],
            authorization_ticket=ticket,
            operator=self.payload["operator"],
            purpose=self.payload["purpose"],
        )

        def revalidate():
            self.source[9]()
            _checkpoint(
                self.payload,
                self.evidence,
                {"path": self.payload["checkpoint_path"], "sha256": self.payload["checkpoint_sha256"]},
            )
            _path([self.evidence], str(directory))
            if sha(current()[0].model_dump(mode="json")) != sha(ticket.model_dump(mode="json")):
                raise ValueError("materialization current authority changed")

        revalidate()
        self.records = _Records(operation, [self.evidence], _source_key(self.payload))
        operation.mkdir(exist_ok=False)
        self.state["operation_directory_claimed"] = True
        self.records.save("started.json", {"source_sha256": _source_key(self.payload), "request": self.payload})
        self.records.save(
            "materialization-intent.json",
            {"request": request.model_dump(mode="json"), "source_sha256": _source_key(self.payload)},
        )
        self.state["materialization_call_attempted"] = True
        self.may_publish = None  # An unexpected exception can occur after publication.

        def on_prepared(preparation):
            self.prepared = self.records.save(
                "materialization-prepared.json",
                _record_value(self.payload, PREPARATION_VERSION, "preparation", preparation),
            )

        self.observed = materialize_archived_artifact(
            request,
            runner=self.runner,
            artifact_store=self.store,
            revalidate=revalidate,
            on_prepared=on_prepared,
        )
        self.may_publish = True
        self.saved = self.records.save("materialization-observed.json", _receipt_value(self.payload, self.observed))
        read_materialized_artifact(
            self.observed, runner=self.runner, artifact_store=self.store, collection_request=self.source[7]
        )
        revalidate()
        self.saved = self.records.save("materialization-receipt.json", _receipt_value(self.payload, self.observed))
        return self.result(
            status="ok",
            blockers=[],
            side_effects_executed=True,
            local_file_verified=True,
            authorization_ticket_path=issued["ticket_path"],
            **_summary(self.observed),
        )

    def failure(self, error, *, persist):
        progress = {"exception_type": type(error).__name__}
        if isinstance(error, ArtifactMaterializationError):
            self.may_publish = error.publication_may_have_occurred
            progress.update(
                stage=error.stage,
                authorization_receipt=error.authorization_receipt.model_dump(mode="json"),
            )
        if self.observed is not None:
            progress["observed_materialization_receipt"] = self.observed.model_dump(mode="json")
        if self.records is not None and self.state["operation_directory_claimed"] and not persist:
            if self.observed is not None and self.saved is None:
                # Preserve the actual returned receipt if its first record failed.
                # This does not confirm the operation or reconstruct unknown writes;
                # the normal inspector must revalidate the original receipt/files.
                with suppress(OSError, ValueError):
                    self.saved = self.records.save(
                        "materialization-recovery-receipt.json", _receipt_value(self.payload, self.observed)
                    )
            with suppress(OSError, ValueError):
                self.records.save(
                    "failure.json", {**progress, "publication_may_have_occurred": self.may_publish}
                )
        return self.result(blockers=["state_materialization_failed"], **progress)


def _operation(arguments, *, inspect=False, reconcile=False, persist=False):
    return _MaterializationOperation().run(arguments, inspect=inspect, reconcile=reconcile, persist=persist)


def ml_train_materialize_vasp_state_artifact(arguments):
    return _operation(arguments)


def ml_train_inspect_vasp_state_materialization(arguments):
    return _operation(arguments, inspect=True)


def ml_train_reconcile_vasp_state_materialization(arguments):
    return _operation(arguments, reconcile=True)


def ml_train_persist_vasp_state_materialization_reconciliation(arguments):
    return _operation(arguments, reconcile=True, persist=True)
