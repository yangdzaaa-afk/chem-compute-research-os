"""Original service submissions are the only source of native output identity."""

from __future__ import annotations

import json
import sys
from hashlib import sha256
from types import SimpleNamespace

import _submission_lifecycle_cases as submission_fixtures
import pytest
from chem_compute_core.contracts import DomainRef
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore
from chem_compute_ops.ssh_slurm_runner import RemoteCommandResult, SshSlurmRunner
from chem_compute_vasp.submission_service import VaspSubmissionService
from tools.mcp import vasp_submission_factory as factory

original_submission_case = submission_fixtures.submission_case


@pytest.fixture
def submission_case(request):
    return request.getfixturevalue("original_submission_case")


@pytest.fixture
def outputs_case(submission_case, monkeypatch, tmp_path):
    case = submission_case
    case.outputs = case.server.load_server_module("vasp_submission_outputs")
    monkeypatch.setitem(sys.modules, "servers.vasp_submission_outputs", case.outputs)
    case.project = tmp_path / "original-project"
    case.output_database = case.project / ".chem-compute" / "vasp-submission" / "state.sqlite3"
    resolved = case.service._resolver.resolve(case.request)
    resolved = resolved.model_copy(
        update={"remote_namespace": case.service._staging.expected_staged_manifest.namespace}
    )
    resolved = resolved.model_copy(
        update={
            "authorization": resolved.authorization.model_copy(
                update={
                    "allowed_actions": ["run.submit", "run.observe", "run.collect"],
                    "allowed_commands": ["sbatch submit.sh", "squeue *", "sacct *", "python3 *"],
                }
            )
        }
    )
    case.service._resolver.resolved = resolved
    state = SqliteDurableStateStore(database_path=case.output_database)
    runner = SshSlurmRunner(
        transport_profile=case.runner.transport_profile,
        executor=case.executor,
        state_store=state,
        state_namespace="vasp_submission",
    )
    original_service = case.service
    case.service = VaspSubmissionService(
        resolver=original_service._resolver,
        staging=original_service._staging,
        runner=runner,
        evidence_writer=original_service._evidence_writer,
        production_isolation_verifier=original_service._production_isolation_verifier,
        state_store=state,
        job_start_verifier=original_service._job_start_verifier,
        clock=original_service._clock,
    )
    evidence_writer = case.service._evidence_writer.record
    captured = []

    def record(evidence):
        captured.append(evidence)
        return evidence_writer(evidence)

    monkeypatch.setattr(case.service._evidence_writer, "record", record)
    case.original = case.service.submit(case.request)
    assert case.original.runner_result.run_handle is not None
    case.evidence = captured[0]
    evidence_ref = DomainRef(ref_id=case.original.evidence_ref, ref_type="vasp_submission_evidence")
    case.signed_store = SimpleNamespace(
        read_vasp_submission_evidence_ref=lambda **kwargs: evidence_ref,
        resolve=lambda *args: SimpleNamespace(content=case.evidence),
    )
    case.project_authority = SimpleNamespace(
        project_root=case.project,
        resolved=resolved,
        resolved_ref=DomainRef(
            ref_id="signed.resolved.fixture", ref_type="vasp_resolved_submission"
        ),
        store=case.signed_store,
    )
    document = SimpleNamespace(
        settings=SimpleNamespace(transport_profile=runner.transport_profile),
        model_dump=lambda **kwargs: {"signed_config": "fixture"},
    )
    monkeypatch.setattr(factory, "_load_structure_review_runtime", lambda: (object(), object()))
    monkeypatch.setattr(
        factory, "_load_structure_review_runtime_for_read", lambda: (object(), object())
    )
    monkeypatch.setattr(factory, "load_signed_runtime_config", lambda *a: document)
    monkeypatch.setattr(factory, "_validate_installed_runtime", lambda *a, **kw: None)
    monkeypatch.setattr(factory, "_validate_materialized_runtime", lambda *a, **kw: None)
    monkeypatch.setattr(
        factory, "_resolve_project_submission_authority", lambda *a, **kw: case.project_authority
    )
    selected = []

    def select(**kwargs):
        selected.append(kwargs["checked_request"])
        assert kwargs["checked_request"] == case.request

    monkeypatch.setattr(factory, "_select_project_submission_runtime", select)
    monkeypatch.setattr(factory, "_catalog_authority_store", lambda _settings: object())
    monkeypatch.setattr(factory, "OpenSshRemoteCommandExecutor", lambda *a: case.executor)
    monkeypatch.setattr(
        case.outputs,
        "build_vasp_submission_output_source",
        factory.build_vasp_submission_output_source,
    )
    monkeypatch.setattr(
        case.outputs,
        "build_vasp_materialized_output_source",
        factory.build_vasp_materialized_output_source,
    )
    case.selected = selected
    case.payload = {
        "submission": case.request.model_dump(mode="json") | {"request_id": "read.outputs"},
        "artifact_names": ["OUTCAR"],
        "max_transfer_bytes": 4096,
        "execute": True,
    }
    case.content = b"original OUTCAR bytes\n"
    case.manifest = json.dumps(
        {
            "schema_version": "chem.compute.remote-artifact-manifest.v1",
            "artifacts": [
                {
                    "filename": "OUTCAR",
                    "sha256": sha256(case.content).hexdigest(),
                    "byte_size": len(case.content),
                }
            ],
        }
    )
    return case


def _collect(case):
    case.executor.responses = [
        RemoteCommandResult(0, "COMPLETED\n"),
        RemoteCommandResult(0, case.manifest),
    ]
    result = case.outputs.vasp_submission_outputs(case.payload)
    assert result["status"] == "collected", result
    assert result["collection_origin"] == "original_signed_submission"
    assert result["source_issuance_authenticated"] is True
    return result


def _read_payload(case, collected):
    return case.payload | {
        "operation": "read_bytes",
        "filename": "OUTCAR",
        "max_bytes": 4096,
        "expected_collection_sha256": collected["collection_sha256"],
    }
