"""Parse original service output bytes without a persistent local materialization."""

from __future__ import annotations

import base64
import json
from hashlib import sha256
from importlib import import_module
from pathlib import Path
from types import SimpleNamespace

import _vasp_submission_output_cases as output_cases
import pytest
import test_structure_review as review_cases
from _mcp_router_helpers import load_chem_mcp_server
from chem_compute_ops.ssh_slurm_runner import RemoteCommandResult
from packages.chem_compute_vasp.tests import _submission_service_helpers as service_cases

import chem_compute_core as core

original_submission_case = output_cases.original_submission_case
outputs_case = output_cases.outputs_case
FILES = ("OUTCAR", "vasprun.xml", "CONTCAR", "POSCAR")
FIXTURES = Path(__file__).resolve().parents[2] / "chem_compute_vasp" / "tests" / "fixtures"
POSCAR = (FIXTURES / "contcar_minimal_converged.txt").read_bytes()


def _real_input_approval(monkeypatch):
    """Build the approval before submission, using a real original POSCAR hash."""
    digest = sha256(POSCAR).hexdigest()
    original_resolved = review_cases._resolved_request
    original_backend = review_cases._backend

    def resolved_request():
        resolved = original_resolved()
        return resolved.model_copy(
            update={
                "raw_source_bindings": (
                    resolved.raw_source_bindings[0].model_copy(
                        update={"sha256": digest, "byte_size": len(POSCAR)}
                    ),
                )
            }
        )

    monkeypatch.setattr(review_cases, "_resolved_request", resolved_request)
    monkeypatch.setattr(
        review_cases,
        "_backend",
        lambda backend_id, **kwargs: original_backend(backend_id, raw_hash=digest),
    )
    receipt = core.reduce_structure_review(review_cases._reduction())
    assert receipt.outcome.value == "pass", receipt
    current = review_cases._envelope(
        review_cases._current_evidence(receipt),
        object_type="structure_review_current_evidence",
        object_ref="current-evidence.real-poscar",
    )
    replay = SimpleNamespace(resolved_request=receipt.resolved_request)
    bindings = tuple(
        receipt.resolved_request.raw_source_bindings[0]
        if binding.logical_path == "POSCAR"
        else binding
        for binding in service_cases._approval_v2().expected_input_bindings
    )
    approval = core.evaluate_final_input_approval_v2(
        core.FinalInputApprovalV2Request(
            request_id="approval.real-parser-input",
            base_approval=service_cases._approved_vasp_base(replay),
            structure_review_receipt=receipt,
            structure_review_consumption_request=core.StructureReviewConsumptionRequest(
                current_evidence_ref=current.object_ref, checked_at=review_cases.NOW
            ),
        ),
        structure_review_resolver=SimpleNamespace(resolve=lambda *args: current),
        input_candidate_resolver=SimpleNamespace(resolve=lambda *args: bindings),
    )
    assert approval.approved, approval.blockers
    return approval


@pytest.fixture
def submission_case(request, monkeypatch):
    approval = _real_input_approval(monkeypatch)
    original_manifest = service_cases._manifest

    def manifest(namespace):
        original = original_manifest(namespace)
        return core.SubmissionInputManifest.issue(
            namespace=namespace,
            files=tuple(
                item.model_copy(update={"sha256": sha256(POSCAR).hexdigest()})
                if item.label == "POSCAR"
                else item
                for item in original.files
            ),
            structure_sha256=sha256(POSCAR).hexdigest(),
            script_sha256=original.script_sha256,
            restart_sha256=original.restart_sha256,
        )

    monkeypatch.setattr(service_cases, "_approval_v2", lambda **kwargs: approval)
    monkeypatch.setattr(service_cases, "_manifest", manifest)
    return request.getfixturevalue("original_submission_case")


@pytest.fixture
def parse_case(outputs_case, monkeypatch):
    case = outputs_case
    # The router imports the domain server by package name rather than the
    # source-loader alias used by outputs_case. Keep both on the same trusted
    # fixture factory while retaining the router's real parser implementation.
    router_outputs = import_module("servers.vasp_submission_outputs")
    monkeypatch.setattr(
        router_outputs,
        "build_vasp_submission_output_source",
        case.outputs.build_vasp_submission_output_source,
    )
    case.parser_bytes = {
        "OUTCAR": (FIXTURES / "outcar_minimal_converged.txt").read_bytes(),
        "vasprun.xml": (FIXTURES / "vasprun_minimal_converged.xml").read_bytes(),
        "CONTCAR": POSCAR,
        "POSCAR": POSCAR,
    }
    case.payload = case.payload | {"artifact_names": list(FILES), "max_transfer_bytes": 32768}
    return case


@pytest.fixture
def parser_schema_case():
    return SimpleNamespace(
        outputs=load_chem_mcp_server().load_server_module("vasp_submission_outputs"),
        payload={
            "submission": {
                "request_id": "preview.original-submission",
                "submission_locator": "/not-opened/original-input",
                "submission_ref": {
                    "ref_id": "input.preview",
                    "ref_type": "materialized_input_bundle",
                },
            },
            "operation": "parse",
            "artifact_names": list(FILES),
            "max_transfer_bytes": 32768,
            "expected_source_sha256": "a" * 64,
            "expected_collection_sha256": "b" * 64,
            "max_bytes": 8192,
            "max_total_parser_bytes": 32768,
            "execute": True,
        },
    )


def _collect(case):
    case.manifest = json.dumps(
        {
            "schema_version": "chem.compute.remote-artifact-manifest.v1",
            "artifacts": [
                {"filename": name, "sha256": sha256(content).hexdigest(), "byte_size": len(content)}
                for name in case.payload["artifact_names"]
                for content in [case.parser_bytes[name]]
            ],
        }
    )
    collected = output_cases._collect(case)
    case.parse_payload = case.payload | {
        "operation": "parse",
        "expected_source_sha256": collected["source_sha256"],
        "expected_collection_sha256": collected["collection_sha256"],
        "max_bytes": 8192,
        "max_total_parser_bytes": 32768,
    }
    return collected


def _byte_response(name, content):
    return RemoteCommandResult(
        0,
        json.dumps(
            {
                "schema_version": "chem.compute.remote-artifact-bytes.v1",
                "filename": name,
                "sha256": sha256(content).hexdigest(),
                "byte_size": len(content),
                "content_base64": base64.b64encode(content).decode("ascii"),
            }
        ),
    )


def _respond(case):
    case.executor.responses = [_byte_response(name, case.parser_bytes[name]) for name in FILES]


def _files(directory):
    return {
        str(path.relative_to(directory)): path.read_bytes()
        for path in directory.rglob("*")
        if path.is_file()
    }


def _assert_no_parse(result):
    assert result["status"] == "BLOCK", result
    for field in ("parser_package", "parser_receipt", "parser_receipt_ref", "parse_sha256"):
        assert not result.get(field), (field, result)
    assert not result.get("collection_write_attempted", False)
    assert not result.get("collection_write_confirmed", False)
    assert not result.get("local_files_materialized", False)
