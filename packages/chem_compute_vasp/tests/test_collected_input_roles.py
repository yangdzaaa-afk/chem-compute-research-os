"""Original collection input roles require the full prepared-input byte binding."""

import json
import runpy
from hashlib import sha256
from pathlib import Path

import pytest
from chem_compute_vasp.modeling import (
    VaspCollectedEnergyRequest,
    VaspCollectedEnergySource,
    bind_vasp_collected_energy_state,
    derive_collected_electrochemical_reaction_label,
    validate_vasp_collected_energy_receipt,
)

HELPERS = runpy.run_path(str(Path(__file__).with_name("test_collected_input_binding.py")))
INPUTS = ("POSCAR", "INCAR", "KPOINTS", "POTCAR")


def _original_roles(request, names=INPUTS):
    raw = request.model_dump(mode="json")
    ids = raw["input_binding"]["file_artifact_ids"]
    for artifact in raw["artifact_bundle"]["artifacts"]:
        if artifact["artifact_id"] in {ids[n] for n in names}:
            artifact["role"] = "input"
    return raw


@pytest.mark.parametrize("names", [(name,) for name in INPUTS] + [INPUTS])
def test_original_input_roles_bind_and_restore_without_relabelling(tmp_path, names):
    raw = _original_roles(HELPERS["bound_request"](tmp_path), names)
    request = HELPERS["reviewed"](raw)
    receipt = bind_vasp_collected_energy_state(request)
    assert receipt.request.artifact_bundle.model_dump(mode="json") == raw["artifact_bundle"]
    restored = validate_vasp_collected_energy_receipt(
        type(receipt).model_validate_json(receipt.model_dump_json())
    )
    assert restored.model_dump_json() == receipt.model_dump_json()


def test_unbound_input_poscar_cannot_claim_rendered_identity(tmp_path):
    raw = HELPERS["HELPERS"]["_request"](tmp_path).model_dump(mode="json")
    for artifact in raw["artifact_bundle"]["artifacts"]:
        if artifact["artifact_id"] == raw["file_artifact_ids"]["POSCAR"]:
            artifact["role"] = "input"
    raw.pop("convergence_gate")
    raw.pop("structure_identity_gate")
    with pytest.raises(ValueError, match="role mismatch"):
        VaspCollectedEnergySource.model_validate_json(json.dumps(raw))


@pytest.mark.parametrize("name", ["OUTCAR", "vasprun.xml", "CONTCAR"])
def test_bound_source_still_requires_raw_output_roles(tmp_path, name):
    raw = _original_roles(HELPERS["bound_request"](tmp_path))
    for artifact in raw["artifact_bundle"]["artifacts"]:
        if artifact["artifact_id"] == raw["file_artifact_ids"][name]:
            artifact["role"] = "input"
    with pytest.raises(ValueError, match="role mismatch"):
        HELPERS["reviewed"](raw)


@pytest.mark.parametrize("name", INPUTS)
@pytest.mark.parametrize("role", ["raw_output", "log"])
def test_input_binding_does_not_adopt_other_roles(tmp_path, name, role):
    raw = _original_roles(HELPERS["bound_request"](tmp_path))
    for artifact in raw["artifact_bundle"]["artifacts"]:
        if artifact["artifact_id"] == raw["input_binding"]["file_artifact_ids"][name]:
            artifact["role"] = role
    with pytest.raises(ValueError):
        HELPERS["reviewed"](raw)


@pytest.mark.parametrize("name", INPUTS)
def test_original_roles_still_recheck_local_input_bytes_on_recovery(tmp_path, name):
    request = HELPERS["reviewed"](_original_roles(HELPERS["bound_request"](tmp_path)))
    receipt = bind_vasp_collected_energy_state(request)
    path = Path(request.output_directory) / name
    path.write_bytes(b"x" * path.stat().st_size)
    with pytest.raises(ValueError):
        validate_vasp_collected_energy_receipt(receipt)


def test_rehashed_original_input_cannot_replace_prepared_recipe(tmp_path):
    raw = _original_roles(HELPERS["bound_request"](tmp_path))
    path = Path(raw["output_directory"]) / "INCAR"
    changed = b"x" * path.stat().st_size
    path.write_bytes(changed)
    for artifact in raw["artifact_bundle"]["artifacts"]:
        if artifact["artifact_id"] == raw["input_binding"]["file_artifact_ids"]["INCAR"]:
            artifact.update(sha256=sha256(changed).hexdigest(), byte_size=len(changed))
    with pytest.raises(ValueError, match="prepared receipt"):
        HELPERS["reviewed"](raw)


def test_role_change_does_not_reuse_original_review_context(tmp_path):
    raw = _original_roles(HELPERS["bound_request"](tmp_path))
    with pytest.raises(ValueError, match="review"):
        VaspCollectedEnergyRequest.model_validate_json(json.dumps(raw))


def test_original_input_roles_reach_existing_reaction_label(tmp_path):
    receipts = tuple(
        bind_vasp_collected_energy_state(
            HELPERS["reviewed"](_original_roles(HELPERS["bound_request"](tmp_path, state)))
        )
        for state in ("reactant", "product")
    )
    reaction = HELPERS["HELPERS"]["_reaction"](receipts)
    label = derive_collected_electrochemical_reaction_label(reaction, energy_receipts=receipts)
    assert {r.binding_id for r in receipts}.issubset(label.evidence_refs)
    assert all(
        artifact.role == "input"
        for receipt in receipts
        for artifact in receipt.request.artifact_bundle.artifacts
        if artifact.artifact_id in receipt.request.input_binding.file_artifact_ids.values()
    )


def test_existing_rendered_input_serialization_and_receipt_are_unchanged(tmp_path):
    original = HELPERS["bound_request"](tmp_path)
    before = original.model_dump_json()
    receipt = bind_vasp_collected_energy_state(original)
    assert receipt.request.model_dump_json() == before
    assert (
        validate_vasp_collected_energy_receipt(receipt).model_dump_json()
        == receipt.model_dump_json()
    )
