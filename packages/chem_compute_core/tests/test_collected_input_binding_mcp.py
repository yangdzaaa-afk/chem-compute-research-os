"""Published input identity reaches collected labels and queue feedback."""

from __future__ import annotations

import importlib
import json
import runpy
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from test_ml_collected_feedback_mcp import (
    _call as feedback,
)
from test_ml_collected_feedback_mcp import (
    _mutate_task,
)
from test_ml_collected_feedback_mcp import (
    collected_feedback_case as collected_feedback_case,
)
from test_vasp_electrochemistry_mcp import _call

import chem_compute_ml as ml
from chem_compute_vasp import modeling

HELPERS = runpy.run_path(
    str(Path(__file__).parents[2] / "chem_compute_vasp/tests/test_collected_input_binding.py")
)


def synthetic_output_bytes(source, atom_count):
    """Keep synthetic forces consistent with the prepared structure's atom count."""
    root = Path(source.output_directory)
    xml = ET.fromstring((root / "vasprun.xml").read_bytes())
    forces = xml.find(".//varray[@name='forces']")
    assert forces is not None and atom_count > 0
    rows = [row.text for row in forces.findall("v")]
    assert rows
    forces.clear()
    forces.set("name", "forces")
    for index in range(atom_count):
        ET.SubElement(forces, "v").text = rows[min(index, len(rows) - 1)]
    return {"OUTCAR": (root / "OUTCAR").read_bytes(), "vasprun.xml": ET.tostring(xml)}


@pytest.fixture
def bound_feedback(tmp_path, collected_feedback_case):
    arguments, original = collected_feedback_case
    receipts = [
        modeling.bind_vasp_collected_energy_state(HELPERS["with_inputs"](r.request))
        for r in original
    ]
    reaction = modeling.ElectrochemicalReactionRequest.model_validate_json(
        json.dumps(
            {
                **arguments["collected_reactions"][0]["request"],
                "states": [r.state.model_dump(mode="json") for r in receipts],
            }
        )
    )
    label = modeling.derive_collected_electrochemical_reaction_label(
        reaction, energy_receipts=tuple(receipts)
    )
    # The existing receipt names the original frozen snapshot explicitly.
    previous = ml.MlDatasetUpdateReceipt.model_validate_json(
        json.dumps(arguments["dataset_update"])
    )
    update = ml.append_electrochemical_labels(
        previous.base_snapshot,
        new_rows=({**label.as_dataset_row(), "split": "train"},),
        dataset_id="dataset.bound-input.next",
        destination=tmp_path / "bound-input-next.csv",
        source_refs=tuple(r.binding_id for r in receipts),
    )
    candidate = next(iter(arguments["label_task_bindings"]))
    arguments.update(
        dataset_update=update.model_dump(mode="json"),
        label_task_bindings={candidate: label.input_sha256},
        collected_reactions=[
            {
                "request": reaction.model_dump(mode="json"),
                "energy_receipts": [r.model_dump(mode="json") for r in receipts],
            }
        ],
    )
    for receipt in receipts:
        _mutate_task(
            arguments["queue_database_path"],
            receipt.request.task_id,
            lambda raw, refs=receipt.request.required_file_artifact_ids: raw.update(
                produced_evidence_refs=list(refs)
            ),
        )
    return arguments, receipts


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
def test_bound_collected_inputs_reach_next_round(tmp_path, bound_feedback, mode):
    arguments, receipts = bound_feedback
    result = feedback(tmp_path, arguments, mode)
    assert result["result_status"] == "ok", result
    plan = result["result"]["plan"]
    serialized = json.dumps(plan)
    for receipt in receipts:
        assert all(ref in serialized for ref in receipt.request.required_file_artifact_ids)
    assert not plan["runner_dispatch_permitted"]


@pytest.mark.parametrize("name", ["INCAR", "KPOINTS", "POTCAR"])
def test_feedback_requires_each_bound_input_on_completed_task(tmp_path, bound_feedback, name):
    arguments, receipts = bound_feedback
    source = receipts[1].request
    missing = source.input_binding.file_artifact_ids[name]
    _mutate_task(
        arguments["queue_database_path"],
        source.task_id,
        lambda raw: raw["produced_evidence_refs"].remove(missing),
    )
    result = feedback(tmp_path, arguments)
    assert result["result_status"] != "ok", result
    assert "plan" not in result["result"]


@pytest.mark.parametrize("operation", ["bind_state", "restore_state", "derive_label", "feedback"])
def test_new_source_paths_are_checked_before_domain_reads(
    tmp_path, bound_feedback, monkeypatch, operation
):
    arguments, receipts = bound_feedback
    source = receipts[1].request
    path = Path(source.output_directory) / "POTCAR"
    sentinel = tmp_path.parent / (tmp_path.name + "-potential")
    sentinel.write_bytes(path.read_bytes())
    path.unlink()
    path.symlink_to(sentinel)
    module = importlib.import_module("servers.vasp_electrochemistry_tools")
    for name in (
        "bind_vasp_collected_energy_state",
        "validate_vasp_collected_energy_receipt",
        "derive_collected_electrochemical_reaction_label",
    ):
        monkeypatch.setattr(
            module, name, lambda *a, **kw: pytest.fail("domain read before path admission")
        )
    if operation == "feedback":
        adapter = importlib.import_module("servers.ml_collected_feedback")
        monkeypatch.setattr(
            adapter, "_validate_collected_reactions", lambda *a: pytest.fail("feedback domain read")
        )
        result = feedback(tmp_path, arguments)
    else:
        payload = {
            "bind_state": {"request": source.model_dump(mode="json")},
            "restore_state": {"receipt": receipts[1].model_dump(mode="json")},
            "derive_label": arguments["collected_reactions"][0],
        }[operation]
        result = _call(tmp_path, operation, payload)
    assert result["result_status"] != "ok", result
    assert result["result"]["side_effects_executed"] is False


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
def test_published_inputs_bind_and_restore_in_new_source_process(tmp_path, mode):
    from _mcp_test_helpers import call_mcp_tool, initialize_mcp, start_mcp_server
    from test_daily_vasp_publication_mcp import call as publish

    request = HELPERS["bound_request"](tmp_path)
    inputs = request.input_binding
    paths = []
    for element in ("Pt", "H"):
        path = tmp_path / f"source-{element}"
        path.write_bytes(f"synthetic {element} potential\n".encode())
        paths.append(str(path))
    published = publish(
        {
            "project_root": str(tmp_path),
            "workdir": request.output_directory,
            "receipt": inputs.receipt.model_dump(mode="json"),
            "receipt_sha256": inputs.receipt_sha256,
            "potcar_component_paths": paths,
        }
    )
    assert published["result_status"] == "ok", published
    source = request.model_dump(
        mode="json", exclude={"convergence_gate", "structure_identity_gate"}
    )
    context = _call(tmp_path, "source_context", {"source": source}, mode)
    assert context["result_status"] == "ok", context
    bound = _call(tmp_path, "bind_state", {"request": request.model_dump(mode="json")}, mode)
    assert bound["result_status"] == "ok", bound
    receipt = bound["result"]["receipt"]
    process = start_mcp_server(
        "compute",
        env_overrides={
            "CHEM_COMPUTE_PROJECT_ROOT": str(tmp_path),
            "CHEM_COMPUTE_EXECUTION_MODE": mode,
            "CHEM_COMPUTE_AUTHORITY_DB": "",
            "CHEM_COMPUTE_EVIDENCE_ROOT": "",
            "PYTHONDONTWRITEBYTECODE": "1",
            "TMPDIR": str(tmp_path),
        },
    )
    try:
        initialize_mcp(process)
        restored = call_mcp_tool(
            process,
            "chem_compute_call_tool",
            {
                "server": "vasp",
                "tool": "vasp_electrochemistry_restore_state",
                "execution_mode": mode,
                "arguments": {"project_root": str(tmp_path), "receipt": receipt},
            },
            2,
        )
        assert restored["result_status"] == "ok", restored
        assert restored["result"]["receipt"] == receipt
    finally:
        process.terminate()
        process.wait(timeout=15)
