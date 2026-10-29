"""Daily current-source publication feeds the original CLI with synthetic models."""

import json
import runpy
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import pytest
from chem_compute_core.engine_worker import WorkerExecutionRequest
from test_project_mcp_router import load_chem_mcp_server

import chem_compute_ml as ml
from chem_compute_ops import LocalArtifactStoreAdapter

HELPERS = runpy.run_path(
    str(Path(__file__).parents[2] / "chem_compute_cli/tests/test_ml_worker_external_artifacts.py")
)


@pytest.mark.parametrize("flavor", ["plain", "electrochemical"])
def test_daily_published_handoff_reaches_scoped_candidate_command(tmp_path, monkeypatch, flavor):
    case = HELPERS["external_case"].__wrapped__(
        tmp_path, monkeypatch, SimpleNamespace(param=flavor)
    )
    payload = case.publication.request.model_dump(mode="json")
    content = case.publication.request.archive_write_request.content
    payload["archive_write_request"].pop("content")
    case.scope = case.root / "daily-store"
    payload["archive_write_request"]["profile"]["base_uri"] = "file://" + str(case.scope)
    source = case.worker.project_root / "archive.json"
    source.write_bytes(content)
    operation = case.root / "daily-publication"
    response = load_chem_mcp_server().chem_compute_call_tool(
        {
            "server": "ml-train",
            "tool": "ml_train_publish_training_archive",
            "execution_mode": "assist",
            "arguments": {
                "project_root": str(case.worker.project_root),
                "archive_path": str(source),
                "archive_sha256": sha256(content).hexdigest(),
                "operation_dir": str(operation),
                "request": payload,
            },
        }
    )
    assert response["result_status"] == "ok", response
    case.publication = ml.MlRandomForestPublicationReceipt.model_validate_json(
        (operation / "publication.json").read_bytes()
    )
    case.store = LocalArtifactStoreAdapter(case.publication.request.archive_write_request.profile)
    inference = case.worker.model_dump(mode="json")
    inference["payload"]["inference_request"]["restoration_request"]["handoff_receipt"] = (
        case.publication.handoff.model_dump(mode="json")
    )
    case.worker = WorkerExecutionRequest.model_validate_json(json.dumps(inference))
    HELPERS["_run_and_rank"](case)
