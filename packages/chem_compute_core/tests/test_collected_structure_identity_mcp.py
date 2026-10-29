"""Wrong-alloy outputs must not reach a new ML round, even with self-consistent receipts."""

import json
import runpy
from pathlib import Path

import pytest
from test_ml_collected_feedback_mcp import (
    _call,
    collected_feedback_case,  # noqa: F401
)

import chem_compute_ml as ml
from chem_compute_vasp import modeling, parse


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
@pytest.mark.parametrize("change", ["species", "counts"])
def test_legacy_consistent_receipt_cannot_promote_wrong_structure_to_next_round(
    tmp_path,
    collected_feedback_case,  # noqa: F811
    monkeypatch,
    mode,
    change,
):
    arguments, receipts = collected_feedback_case
    request = receipts[0].request
    path = Path(request.output_directory) / "CONTCAR"
    old, new = ("Pt C O\n", "Ni C O\n") if change == "species" else ("1 1 1\n", "2 0 1\n")
    path.write_text(path.read_text().replace(old, new))
    helpers = runpy.run_path(
        str(
            Path(__file__).parents[2]
            / "chem_compute_vasp/tests/test_collected_structure_identity.py"
        )
    )
    helpers["_refresh_manifest"](request)
    with monkeypatch.context() as legacy:
        # Reproduce the prior missing comparison while building ALL downstream
        # hashes/labels consistently. Restore the real parser before the call.
        legacy.setattr(parse, "_structure_identity_blockers", lambda *_: [])
        receipts[0] = modeling.bind_vasp_collected_energy_state(request)
        raw = arguments["collected_reactions"][0]
        reaction = modeling.ElectrochemicalReactionRequest.model_validate_json(
            json.dumps(raw["request"])
        ).model_copy(update={"states": tuple(r.state for r in receipts)})
        label = modeling.derive_collected_electrochemical_reaction_label(
            reaction, energy_receipts=tuple(receipts)
        )
        base = ml.DatasetSnapshot.model_validate_json(
            json.dumps(arguments["dataset_update"]["base_snapshot"])
        )
        update = ml.append_electrochemical_labels(
            base,
            new_rows=({**label.as_dataset_row(), "split": "train"},),
            dataset_id="dataset.legacy.mismatched.structure",
            destination=tmp_path / "legacy-mismatched.csv",
            source_refs=tuple(r.binding_id for r in receipts),
        )
    arguments.update(
        dataset_update=update.model_dump(mode="json"),
        label_task_bindings={next(iter(arguments["label_task_bindings"])): label.input_sha256},
        collected_reactions=[
            {
                "request": reaction.model_dump(mode="json"),
                "energy_receipts": [r.model_dump(mode="json") for r in receipts],
            }
        ],
    )
    assert ml.validate_ml_dataset_update_receipt(update) == update
    result = _call(tmp_path, arguments, mode)
    assert result["result_status"] == "blocked", result
    assert "poscar_contcar_species" in result["result"]["message"]
    assert result["result"]["side_effects_executed"] is False
