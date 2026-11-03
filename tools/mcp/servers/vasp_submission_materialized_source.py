"""Read four original materializations from pinned latest fixed-database records."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

from chem_compute_core.durable_state import durable_state_payload_sha256 as digest
from chem_compute_core.file_output import PinnedOutputDirectory
from chem_compute_ops.artifact_local_materialization import (
    ArtifactMaterializationReceipt,
    ArtifactMaterializationRequest,
    read_materialized_artifact,
)
from chem_compute_ops.durable_artifact_archive import DurableArtifactArchiver
from chem_compute_ops.durable_artifact_materialization import DurableArtifactMaterializer
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore
from vasp_submission_factory import build_vasp_materialized_output_source

from servers import authorization as auth
from servers.local_artifact_authority import archive_destination
from servers.vasp_submission_archive import _OriginalRunner, _ScopedStore
from servers.vasp_submission_materialization import _directory

_FILES = ("OUTCAR", "vasprun.xml", "CONTCAR", "POSCAR")
MATERIALIZED_PARSER_SOURCE_VERSION = "chem.compute.vasp-submission-materialized-source.v1"


@dataclass(frozen=True)
class MaterializedParserSource:
    contents: dict[str, bytes]
    metadata: dict
    revalidate: Callable[[], None]


def _collection_binding(value):
    return digest(value.model_dump(mode="json", exclude={"authorization"}))


def _pins(value):
    if not isinstance(value, dict) or set(value) != set(_FILES):
        raise ValueError("local parser requires exactly four original materialization pins")
    result = {}
    for name in _FILES:
        pin = value[name]
        if hasattr(pin, "model_dump"):
            pin = pin.model_dump(mode="json")
        if (
            type(pin) is not dict
            or set(pin) != {"materialization_id", "expected_record_sha256"}
            or type(pin["materialization_id"]) is not str
            or re.fullmatch(r"artifact-materialization\.[0-9a-f]{64}", pin["materialization_id"])
            is None
            or type(pin["expected_record_sha256"]) is not str
            or re.fullmatch(r"[0-9a-f]{64}", pin["expected_record_sha256"]) is None
        ):
            raise ValueError("local parser materialization pin is invalid")
        result[name] = dict(pin)
    return result


def load_materialized_parser_source(source, request, collection, saved, artifacts):
    """Load original bytes without accepting paths, caller receipts or old history."""
    pins = _pins(request.materializations)
    if (
        set(artifacts) != set(_FILES)
        or type(request.max_bytes) is not int
        or request.max_bytes < 0
        or type(request.max_total_parser_bytes) is not int
        or request.max_total_parser_bytes < 0
        or any(artifact.byte_size > request.max_bytes for artifact in artifacts.values())
        or sum(artifact.byte_size for artifact in artifacts.values())
        > request.max_total_parser_bytes
        or source.source_sha256 != request.expected_source_sha256
        or digest(saved.model_dump(mode="json")) != request.expected_collection_sha256
    ):
        raise ValueError("local parser source, collection or byte budget mismatch")
    if any(
        value is None
        for value in (source.project_root, source.state_database, source.evidence_root)
    ):
        raise ValueError("local parser trusted fixed source scope missing")
    project, database, evidence = source.project_root, source.state_database, source.evidence_root
    if database != project / ".chem-compute" / "vasp-submission" / "state.sqlite3":
        raise ValueError("local parser requires the original fixed submission database")
    auth.assert_no_reparse_path(Path(database.anchor), database)
    auth.assert_outside_runtime_roots(database)
    journal = SqliteDurableStateStore(database_path=database, read_only=True)
    materializer = DurableArtifactMaterializer(store=journal, state_namespace="vasp_submission")
    archiver = DurableArtifactArchiver(store=journal, state_namespace="vasp_submission")
    records, archives, receipts, stores, directories = {}, {}, {}, {}, {}
    directory_identity = directory_path = None
    readonly_state = {"artifact_read_attempted": False, "object_write_attempted": False}
    runner = _OriginalRunner(source.runner, lambda: None, readonly_state)

    for name in _FILES:
        record = materializer.read(pins[name]["materialization_id"])
        if (
            record is None
            or digest(record.model_dump(mode="json")) != pins[name]["expected_record_sha256"]
            or record.payload["active"]
            or record.payload["publication_pending"]
            or record.payload["receipt"] is None
            or record.payload["source_sha256"] != source.source_sha256
            or record.payload["collection_sha256"] != request.expected_collection_sha256
        ):
            raise ValueError(
                "local parser latest materialization is missing, changed or incomplete"
            )
        retained = ArtifactMaterializationRequest.model_validate_json(
            json.dumps(record.payload["request"]), strict=True
        )
        receipt = ArtifactMaterializationReceipt.model_validate_json(
            json.dumps(record.payload["receipt"]), strict=True
        )
        checkpoint = retained.checkpoint
        if (
            checkpoint.request.filename != name
            or _collection_binding(retained.collection_request) != _collection_binding(collection)
            or _collection_binding(checkpoint.request.collection_request)
            != _collection_binding(collection)
            or receipt.original_artifact != artifacts[name]
            or receipt.original_artifact.byte_size > request.max_bytes
        ):
            raise ValueError("local parser retained materialization original source mismatch")
        archive_id = archiver.archive_id_for(checkpoint.request)
        archive = archiver.read(archive_id)
        if (
            archive is None
            or archive.payload["active"]
            or archive.payload["source_sha256"] != source.source_sha256
            or archive.payload["collection_sha256"] != request.expected_collection_sha256
            or archive.payload["checkpoint"] != checkpoint.model_dump(mode="json")
            or not checkpoint.complete
            or checkpoint.pending_write is not None
        ):
            raise ValueError("local parser original archive latest state mismatch")
        _, store_root = archive_destination(checkpoint.request.destination, evidence)
        directory = _directory(retained.destination_directory, evidence, store_root)
        if directory_path is None:
            directory_path, directory_identity = directory, receipt.directory_identity
        elif directory != directory_path or receipt.directory_identity != directory_identity:
            raise ValueError("local parser materializations must share one original directory")
        records[name], archives[name], receipts[name] = record, archive, receipt
        directories[name] = directory
        stores[name] = _ScopedStore(
            checkpoint.request.destination.profile, evidence, lambda: None, readonly_state
        )

    def check_source():
        current = build_vasp_materialized_output_source(request.submission)
        if (
            current.source_sha256 != source.source_sha256
            or current.project_root != project
            or current.state_database != database
            or current.evidence_root != evidence
            or current.runner.read_artifact_collection(collection) != saved
        ):
            raise ValueError("local parser original source, scope or collection changed")

    def check_records():
        for name in _FILES:
            if (
                materializer.read(records[name].key.entity_id) != records[name]
                or archiver.read(archives[name].key.entity_id) != archives[name]
            ):
                raise ValueError("local parser latest materialization or archive changed")

    def revalidate():
        check_source()
        check_records()
        for name in _FILES:
            receipt = receipts[name]
            _, root = archive_destination(receipt.request.checkpoint.request.destination, evidence)
            _directory(receipt.request.destination_directory, evidence, root)
            read_materialized_artifact(
                receipt, runner=runner, artifact_store=stores[name], collection_request=collection
            )
        check_records()
        check_source()

    revalidate()
    contents = {}
    with PinnedOutputDirectory(directory_path) as directory:
        if directory.identity != directory_identity:
            raise ValueError("local parser original directory identity changed")
        for name in _FILES:
            content, identity = directory.read_bytes(name, max_bytes=request.max_bytes)
            artifact = artifacts[name]
            if (
                identity != receipts[name].file_identity
                or len(content) != artifact.byte_size
                or sha256(content).hexdigest() != artifact.sha256
            ):
                raise ValueError("local parser materialized bytes or identity changed")
            contents[name] = content
    if sum(map(len, contents.values())) > request.max_total_parser_bytes:
        raise ValueError("local parser contents exceed total byte budget")
    revalidate()
    references = {
        name: {
            "materialization_id": records[name].key.entity_id,
            "record_sha256": pins[name]["expected_record_sha256"],
            "archive_id": archives[name].key.entity_id,
            "archive_record_sha256": digest(archives[name].model_dump(mode="json")),
            "archive_checkpoint_sha256": receipts[name].archive_checkpoint_sha256,
            "directory_identity": list(receipts[name].directory_identity),
            "file_identity": list(receipts[name].file_identity),
            "sha256": receipts[name].original_artifact.sha256,
            "byte_size": receipts[name].original_artifact.byte_size,
        }
        for name in _FILES
    }
    identity = {
        "version": MATERIALIZED_PARSER_SOURCE_VERSION,
        "source_sha256": source.source_sha256,
        "collection_sha256": request.expected_collection_sha256,
        "materializations": pins,
        "references": references,
        "directory_identity": list(directory_identity),
    }
    return MaterializedParserSource(
        contents=contents,
        metadata={
            "parser_input_source": "materialized",
            "materialized_source_sha256": digest(identity),
            "materialization_refs": references,
            "observation_limitations": [
                "Local original files are observed sequentially, not as a group transaction.",
                "Parsing uses a verified temporary snapshot and rechecks original history and files.",
            ],
            "database_write_attempted": False,
            "object_write_attempted": False,
            "internal_ticket_issue_attempted": False,
            "artifact_read_attempted": False,
            "persistent_writes_performed": False,
        },
        revalidate=revalidate,
    )
