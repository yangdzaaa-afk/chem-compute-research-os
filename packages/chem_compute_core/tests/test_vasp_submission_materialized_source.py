"""Pinned original materialization records provide local parser bytes read-only."""

from __future__ import annotations

from datetime import UTC, datetime
from importlib import import_module
from types import SimpleNamespace

import pytest
import test_vasp_submission_output_parse as parser_cases
from chem_compute_core.durable_state import (
    DurableStateWriteRequest,
)
from chem_compute_core.durable_state import (
    durable_state_payload_sha256 as digest,
)
from chem_compute_ops.artifact_local_materialization import (
    ARTIFACT_MATERIALIZATION_PROFILE,
    ArtifactMaterializationRequest,
    artifact_materialization_command,
)
from chem_compute_ops.durable_artifact_archive import DurableArtifactArchiver
from chem_compute_ops.durable_artifact_materialization import DurableArtifactMaterializer
from chem_compute_ops.local_artifact_store import LocalArtifactStoreAdapter
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore
from chem_compute_ops.ssh_slurm_artifact_archive import (
    SshSlurmArtifactArchiveDestination,
    SshSlurmArtifactArchiveRequest,
)
from packages.chem_compute_ops.tests.test_local_artifact_store import _ticket

import chem_compute_core as core

original_submission_case = parser_cases.original_submission_case
submission_case = parser_cases.submission_case
outputs_case = parser_cases.outputs_case
parse_case = parser_cases.parse_case


@pytest.fixture
def local_source_case(parse_case, monkeypatch):
    case = parse_case
    case.collected = parser_cases._collect(case)
    request = SimpleNamespace(**case.parse_payload)
    source = case.outputs.build_vasp_submission_output_source(
        case.outputs.SubmissionOutputsRequest.model_validate(case.parse_payload).submission
    )
    collection = case.outputs._collection(source, request)
    saved = source.runner.read_artifact_collection(collection)
    journal = SqliteDurableStateStore(database_path=source.state_database, initialize=False)
    profile = core.build_local_object_store_profile(
        profile_id="materialized.parser.fixture",
        base_path=str(source.evidence_root / "archives"),
        authorization_ref="fixture",
        max_storage_mb=1,
    )
    policy = core.ObjectStoreNamespacePolicy(
        namespace_id="parser",
        allowed_prefixes=("raw/",),
        max_object_bytes=128 * 1024,
    )
    store = LocalArtifactStoreAdapter(profile)
    directory = source.evidence_root / "local-parser"
    directory.mkdir(parents=True)
    archiver = DurableArtifactArchiver(store=journal)
    materializer = DurableArtifactMaterializer(store=journal)
    references, records, archive_records = {}, {}, {}
    for name in parser_cases.FILES:
        case.executor.responses = [parser_cases._byte_response(name, case.parser_bytes[name])]
        archived = archiver.execute(
            SshSlurmArtifactArchiveRequest(
                collection_request=collection,
                filename=name,
                max_bytes=8192,
                destination=SshSlurmArtifactArchiveDestination(
                    profile=profile,
                    namespace_policy=policy,
                    object_key="raw/" + name,
                    idempotency_key="parser." + name,
                    operator="fixture",
                    purpose="fixture",
                    authorization_ticket=_ticket(profile.profile_id, storage_bytes=256 * 1024),
                ),
            ),
            runner=source.runner,
            artifact_store=store,
            source_sha256=source.source_sha256,
            expected_collection_sha256=request.expected_collection_sha256,
            guard=lambda: None,
        )
        original = archived.readback.original_artifact
        ticket = _ticket(ARTIFACT_MATERIALIZATION_PROFILE, storage_bytes=8192)
        ticket.allowed_actions = ["artifact.materialize"]
        ticket.allowed_commands = [
            artifact_materialization_command(directory, original, filename=name)
        ]
        materialized = materializer.execute(
            ArtifactMaterializationRequest(
                checkpoint=archived.readback.checkpoint,
                collection_request=collection,
                destination_directory=str(directory),
                max_bytes=8192,
                authorization_ticket=ticket,
                operator="fixture",
                purpose="fixture",
            ),
            runner=source.runner,
            artifact_store=store,
            source_sha256=source.source_sha256,
            expected_collection_sha256=request.expected_collection_sha256,
            guard=lambda: None,
        )
        records[name], archive_records[name] = materialized.record, archived.record
        references[name] = {
            "materialization_id": materialized.record.key.entity_id,
            "expected_record_sha256": digest(materialized.record.model_dump(mode="json")),
        }
    request.materializations = references
    case.local_source = source
    case.local_request = request
    case.local_collection, case.local_saved = collection, saved
    case.local_records, case.local_archives = records, archive_records
    case.local_directory = directory
    case.local_artifacts = dict(
        zip(parser_cases.FILES, saved.artifact_bundle.artifacts, strict=True)
    )
    case.local_module = import_module("servers.vasp_submission_materialized_source")
    monkeypatch.setattr(
        case.local_module, "build_vasp_materialized_output_source", lambda _: source
    )
    return case


def _load(case):
    return case.local_module.load_materialized_parser_source(
        case.local_source,
        case.local_request,
        case.local_collection,
        case.local_saved,
        case.local_artifacts,
    )


def _change_record(case, record, **updates):
    return (
        SqliteDurableStateStore(database_path=case.output_database, initialize=False)
        .compare_and_set(
            DurableStateWriteRequest(
                key=record.key,
                schema_ref=record.schema_ref,
                expected_revision=record.revision,
                payload=record.payload | updates,
                recorded_at=datetime.now(UTC),
            )
        )
        .record
    )


def test_helper_uses_exact_original_local_bytes_and_latest_pins_without_writes(
    local_source_case, monkeypatch
):
    case = local_source_case
    before, calls = case.output_database.read_bytes(), len(case.executor.calls)

    def forbidden(*args, **kwargs):
        pytest.fail("local parser source attempted a write or remote transport")

    monkeypatch.setattr(SqliteDurableStateStore, "compare_and_set", forbidden)
    monkeypatch.setattr(LocalArtifactStoreAdapter, "write", forbidden)
    monkeypatch.setattr(case.executor, "run", forbidden)
    initialize = SqliteDurableStateStore.__init__

    def readonly(store, *args, **kwargs):
        assert kwargs.get("read_only") is True
        return initialize(store, *args, **kwargs)

    monkeypatch.setattr(SqliteDurableStateStore, "__init__", readonly)
    loaded = _load(case)
    assert loaded.contents == case.parser_bytes
    assert loaded.metadata["parser_input_source"] == "materialized"
    assert set(loaded.metadata["materialization_refs"]) == set(parser_cases.FILES)
    assert len(loaded.metadata["materialized_source_sha256"]) == 64
    assert loaded.metadata["observation_limitations"]
    assert loaded.metadata["materialized_source_sha256"]
    loaded.revalidate()
    assert case.output_database.read_bytes() == before
    assert len(case.executor.calls) == calls


@pytest.mark.parametrize(
    "fault",
    ["pin", "missing", "archive_active", "materialization_active", "source", "budget", "total"],
)
def test_helper_refuses_unpinned_or_changed_latest_before_return(
    local_source_case, fault, monkeypatch
):
    case = local_source_case
    if fault == "pin":
        case.local_request.materializations["OUTCAR"]["expected_record_sha256"] = "b" * 64
    elif fault == "missing":
        case.local_request.materializations.pop("POSCAR")
    elif fault == "archive_active":
        _change_record(case, case.local_archives["OUTCAR"], active=True)
    elif fault == "materialization_active":
        _change_record(case, case.local_records["OUTCAR"], owner_id="b" * 32)
    elif fault == "source":
        monkeypatch.setattr(
            case.local_module,
            "build_vasp_materialized_output_source",
            lambda _: SimpleNamespace(source_sha256="b" * 64),
        )
    elif fault == "budget":
        case.local_request.max_bytes = 1
    else:
        case.local_request.max_total_parser_bytes = 1
    with pytest.raises(ValueError):
        _load(case)


@pytest.mark.parametrize("fault", ["materialization", "archive", "file", "directory"])
def test_returned_revalidation_refuses_later_changes(local_source_case, fault):
    case = local_source_case
    loaded = _load(case)
    if fault == "materialization":
        _change_record(case, case.local_records["OUTCAR"], owner_id="b" * 32)
    elif fault == "archive":
        _change_record(case, case.local_archives["OUTCAR"], owner_id="b" * 32)
    elif fault == "file":
        (case.local_directory / "OUTCAR").write_bytes(b"changed")
    else:
        case.local_directory.rename(case.local_directory.with_name("retained-original"))
        case.local_directory.mkdir()
    with pytest.raises((ValueError, OSError)):
        loaded.revalidate()
