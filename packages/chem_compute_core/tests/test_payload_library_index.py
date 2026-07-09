from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
INDEX_PATH = REPO_ROOT / "fixtures" / "payload_library_index.json"

FORBIDDEN_OUTPUTS = {
    "accepted_claim",
    "artifact_store_write",
    "capability_promoted",
    "claim_release",
    "database_write",
    "event_bus_publish",
    "external_release",
    "final_success",
    "object_store_write",
    "queue_publish",
    "remote_submit_receipt",
    "runner_dispatch",
    "scheduler_submission",
    "scientific_conclusion",
    "vector_store_write",
}

ALLOWED_CEILINGS = {
    "background_only",
    "draft_only",
    "dry_run",
    "engineering_validation_only",
}


def _load_index() -> dict[str, Any]:
    return json.loads(INDEX_PATH.read_text(encoding="utf-8"))


def test_payload_library_index_covers_all_root_fixtures() -> None:
    payload = _load_index()
    indexed_paths = {entry["path"] for entry in payload["entries"]}
    fixture_paths = {
        path.relative_to(REPO_ROOT).as_posix()
        for path in (REPO_ROOT / "fixtures").rglob("*")
        if path.is_file() and path != INDEX_PATH
    }

    assert payload["schema_version"] == "chem_compute.fixture_payload_library.v1"
    assert payload["batch_id"] == "PLAN-B015"
    assert fixture_paths == indexed_paths


def test_payload_library_entries_are_parseable_and_boundary_limited() -> None:
    payload = _load_index()
    entry_ids = [entry["entry_id"] for entry in payload["entries"]]

    assert len(entry_ids) == len(set(entry_ids))
    assert set(payload["global_boundaries"]["forbidden_outputs"]) == FORBIDDEN_OUTPUTS
    assert payload["global_boundaries"]["side_effect_level"] == "P0"

    for entry in payload["entries"]:
        path = REPO_ROOT / entry["path"]
        assert path.is_file()
        assert entry["side_effect_level"] == "P0"
        assert entry["qualification_ceiling"] in ALLOWED_CEILINGS
        assert entry["owner_package"].startswith("chem_compute_")
        assert entry["contract_refs"]
        assert entry["validation_command"].startswith(
            r"B:\Chem_Compute\.venv-main\Scripts\python.exe tools\run_focused_tests.py "
        )
        assert entry["authoritative_refs"]

        if entry["media_type"] == "application/json":
            parsed = json.loads(path.read_text(encoding="utf-8"))
            assert isinstance(parsed, dict)
            assert FORBIDDEN_OUTPUTS.isdisjoint(parsed)
        elif entry["media_type"] == "text/csv":
            with path.open(encoding="utf-8", newline="") as handle:
                rows = list(csv.DictReader(handle))
            assert rows
        else:
            msg = f"unsupported fixture media type: {entry['media_type']}"
            raise AssertionError(msg)


def test_payload_library_acceptance_pack_references_index_and_owner_tests() -> None:
    payload = _load_index()
    commands = payload["acceptance_pack"]["validation_commands"]
    entry_commands = {entry["validation_command"] for entry in payload["entries"]}

    assert commands[0].endswith(
        "packages\\chem_compute_core\\tests\\test_payload_library_index.py -q"
    )
    assert entry_commands.issubset(set(commands))
