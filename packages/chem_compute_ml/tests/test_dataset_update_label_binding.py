"""Fresh label content must match every added CSV row, beyond input hashes."""

from __future__ import annotations

import json
import runpy
from pathlib import Path

import pytest
from chem_compute_core.durable_state import durable_state_payload_sha256

import chem_compute_ml as ml

HELPERS = runpy.run_path(str(Path(__file__).with_name("test_electrochemical_dataset.py")))


def _case(tmp_path, *, changed_target=False):
    base = ml.freeze_dataset_snapshot(HELPERS["_request"](tmp_path, [HELPERS["_row"]()]))
    expected = HELPERS["_row"]("edge.2")
    row = dict(expected)
    if changed_target:
        row["reaction_free_energy_ev"] = 99.0
        row["label_sha256"] = durable_state_payload_sha256(
            {key: value for key, value in row.items() if key not in {"label_sha256", "split"}}
        )
    update = ml.append_electrochemical_labels(
        base,
        new_rows=(row,),
        dataset_id="dataset.next",
        destination=tmp_path / "next.csv",
        source_refs=("artifact.edge.2.reactant", "artifact.edge.2.product"),
    )
    return update, expected


def test_fresh_label_content_matches_readonly_and_after_json_recovery(tmp_path):
    update, row = _case(tmp_path)
    before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in tmp_path.iterdir()}
    assert (
        ml.validate_ml_dataset_update_labels(
            json.loads(update.model_dump_json()), label_rows=(row,)
        )
        == update
    )
    assert {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in tmp_path.iterdir()} == before


def test_self_consistent_changed_target_is_rejected_against_fresh_label(tmp_path):
    update, row = _case(tmp_path, changed_target=True)
    assert ml.validate_ml_dataset_update_receipt(update) == update
    with pytest.raises(ValueError, match="freshly derived"):
        ml.validate_ml_dataset_update_labels(update, label_rows=(row,))


@pytest.mark.parametrize("change", ["missing", "duplicate", "extra", "old", "label_hash", "inputs"])
def test_label_content_requires_exact_added_coverage_and_valid_hashes(tmp_path, change):
    update, row = _case(tmp_path)
    rows = (row,)
    if change == "missing":
        rows = ()
    elif change == "duplicate":
        rows = (row, row)
    elif change == "extra":
        rows = (row, HELPERS["_row"]("edge.3"))
    elif change == "old":
        rows = (HELPERS["_row"](),)
    elif change == "label_hash":
        row["label_sha256"] = "0" * 64
    else:
        row["input_sha256"] = "0" * 64
    with pytest.raises(ValueError):
        ml.validate_ml_dataset_update_labels(update, label_rows=rows)


@pytest.mark.parametrize("which", ["base_snapshot", "updated_snapshot"])
def test_label_content_revalidates_both_actual_sources(tmp_path, which):
    update, row = _case(tmp_path)
    source = Path(getattr(update, which).source_hashes[0].source_path)
    source.write_bytes(source.read_bytes() + b"changed")
    with pytest.raises(ValueError):
        ml.validate_ml_dataset_update_labels(update, label_rows=(row,))
