"""Synthetic prepared inputs remain bound through collected-state recovery."""

from __future__ import annotations

import json
import runpy
from hashlib import sha256
from pathlib import Path

import pytest
from chem_compute_core.contracts import ArtifactReceipt
from chem_compute_vasp.modeling import (
    VaspCollectedEnergyRequest,
    VaspCollectedEnergySource,
    bind_vasp_collected_energy_state,
    validate_vasp_collected_energy_receipt,
    vasp_collected_energy_review_ref,
)

from chem_compute_vasp import (
    VaspDailyInputRenderingRequest,
    render_daily_vasp_input_bundle,
    vasp_daily_input_receipt_sha256,
)

HERE = Path(__file__).parent
HELPERS = runpy.run_path(str(HERE / "test_collected_electrochemical_states.py"))
DAILY = runpy.run_path(str(HERE / "test_daily_input_rendering.py"))


def bound_request(tmp_path, state="reactant"):
    original = HELPERS["_request"](tmp_path, state=state)
    return with_inputs(original)


def with_inputs(original):
    state = original.state_ref
    root = Path(original.output_directory)
    payload = DAILY["daily_payload"]()
    payload["canonical_structure"]["canonical_object_id"] = original.structure_identity_ref
    payload["coordinate_set"]["source_ref"]["ref_id"] = original.structure_identity_ref
    payload["method_profile"]["profile_id"] = original.method_profile_ref
    # Keep the collected fixture's three atoms, but provide all geometry explicitly.
    payload["canonical_structure"]["element_symbols"] = ["Pt", "Pt", "H"]
    payload["coordinate_set"]["atom_labels"] = ["Pt", "Pt", "H"]
    payload["coordinate_set"]["coordinates"] = [[0, 0, 0], [0.5, 0.5, 0.1], [0.25, 0.25, 0.4]]
    payload["selective_dynamics_flags"] = [
        [False, False, False],
        [True, True, True],
        [True, True, True],
    ]
    parts = [b"synthetic Pt potential\n", b"synthetic H potential\n"]
    payload["potcar_policy"].update(
        element_order=["Pt", "H"],
        potential_refs=["potential.Pt", "potential.H"],
        content_hashes=["sha256:" + sha256(p).hexdigest() for p in parts],
    )
    payload["potcar_content_sha256"] = sha256(b"".join(parts)).hexdigest()
    payload["potcar_byte_length"] = sum(map(len, parts))
    receipt = render_daily_vasp_input_bundle(
        VaspDailyInputRenderingRequest.model_validate_json(json.dumps(payload))
    )
    files = {f.relative_path: f.content.encode() for f in receipt.rendered_files}
    files["POTCAR"] = b"".join(parts)
    for name, raw in files.items():
        (root / name).write_bytes(raw)
    (root / "CONTCAR").write_bytes(files["POSCAR"])
    raw = original.model_dump(mode="json")
    for artifact in raw["artifact_bundle"]["artifacts"]:
        name = artifact["artifact_id"].rsplit(".", 1)[-1]
        if name in {"POSCAR", "CONTCAR"}:
            data = (root / name).read_bytes()
            artifact.update(sha256=sha256(data).hexdigest(), byte_size=len(data))
    input_ids = {"POSCAR": raw["file_artifact_ids"]["POSCAR"]}
    for name in ("INCAR", "KPOINTS", "POTCAR"):
        artifact = ArtifactReceipt(
            artifact_id=f"artifact.{state}.{name}",
            uri=(root / name).as_uri(),
            sha256=sha256(files[name]).hexdigest(),
            byte_size=len(files[name]),
            media_type="application/octet-stream",
            role="rendered_input",
            producing_run_id=original.run_id,
        )
        raw["artifact_bundle"]["artifacts"].append(artifact.model_dump(mode="json"))
        input_ids[name] = artifact.artifact_id
    raw["input_binding"] = {
        "receipt": receipt.model_dump(mode="json"),
        "receipt_sha256": vasp_daily_input_receipt_sha256(receipt),
        "file_artifact_ids": input_ids,
    }
    return reviewed(raw)


def reviewed(raw):
    raw = json.loads(json.dumps(raw))
    source = VaspCollectedEnergySource.model_validate_json(
        json.dumps(
            {
                k: v
                for k, v in raw.items()
                if k not in {"convergence_gate", "structure_identity_gate"}
            }
        )
    )
    refs = [
        source.task_id,
        source.run_id,
        source.collection_evidence_ref,
        source.execution_evidence_ref,
        source.method_profile_ref,
        *source.reference_state_refs,
        *source.file_artifact_ids.values(),
        *source.input_binding.file_artifact_ids.values(),
        vasp_collected_energy_review_ref(source),
        "vasp.daily-input-receipt." + source.input_binding.receipt_sha256,
    ]
    for name in ("convergence_gate", "structure_identity_gate"):
        raw[name]["evidence_refs"] = [*refs, source.structure_identity_ref]
    return VaspCollectedEnergyRequest.model_validate_json(json.dumps(raw))


def test_prepared_input_binding_survives_collection_and_recovery(tmp_path):
    request = bound_request(tmp_path)
    receipt = bind_vasp_collected_energy_state(request)
    assert (
        receipt.state.structure_identity_ref
        == request.input_binding.receipt.request.canonical_structure.canonical_object_id
    )
    assert set(request.input_binding.file_artifact_ids.values()).issubset(receipt.evidence_refs)
    assert (
        validate_vasp_collected_energy_receipt(
            type(receipt).model_validate_json(receipt.model_dump_json())
        )
        == receipt
    )


@pytest.mark.parametrize(
    "change",
    [
        "structure",
        "method",
        "count",
        "receipt_hash",
        "receipt_content",
        "missing_input",
        "duplicate_input",
        "poscar_id",
        "input_hash",
        "input_role",
        "input_run",
        "input_size",
        "review",
    ],
)
def test_input_identity_and_collection_context_cannot_disagree(tmp_path, change):
    request = bound_request(tmp_path)
    raw = request.model_dump(mode="json")
    if change in {"structure", "method", "count"}:
        field = {
            "structure": "structure_identity_ref",
            "method": "method_profile_ref",
            "count": "expected_atom_count",
        }[change]
        raw[field] = 2 if change == "count" else "different.identity"
    elif change == "receipt_hash":
        raw["input_binding"]["receipt_sha256"] = "0" * 64
    elif change == "receipt_content":
        raw["input_binding"]["receipt"]["request"]["incar_tags"]["ENCUT"] += 50
    elif change in {"missing_input", "duplicate_input", "poscar_id"}:
        mapping = raw["input_binding"]["file_artifact_ids"]
        if change == "missing_input":
            mapping.pop("POTCAR")
        elif change == "duplicate_input":
            mapping["INCAR"] = mapping["POTCAR"]
        else:
            mapping["POSCAR"] = "another.poscar"
    elif change == "review":
        raw["convergence_gate"]["evidence_refs"].remove(
            raw["input_binding"]["file_artifact_ids"]["INCAR"]
        )
    else:
        artifact = next(
            a
            for a in raw["artifact_bundle"]["artifacts"]
            if a["artifact_id"] == raw["input_binding"]["file_artifact_ids"]["INCAR"]
        )
        field, value = {
            "input_hash": ("sha256", "0" * 64),
            "input_size": ("byte_size", 1),
            "input_role": ("role", "raw_output"),
            "input_run": ("producing_run_id", "different.run"),
        }[change]
        artifact[field] = value
    with pytest.raises(ValueError):
        bind_vasp_collected_energy_state(
            VaspCollectedEnergyRequest.model_validate_json(json.dumps(raw))
        )


@pytest.mark.parametrize("name", ["POSCAR", "INCAR", "KPOINTS", "POTCAR"])
@pytest.mark.parametrize("change", ["bytes", "missing", "link"])
def test_input_source_drift_blocks_saved_receipt_recovery(tmp_path, name, change):
    request = bound_request(tmp_path)
    receipt = bind_vasp_collected_energy_state(request)
    path = Path(request.output_directory) / name
    if change == "bytes":
        path.write_bytes(b"x" * path.stat().st_size)
    elif change == "missing":
        path.unlink()
    else:
        target = tmp_path / "sentinel"
        target.write_bytes(path.read_bytes())
        path.unlink()
        path.symlink_to(target)
    with pytest.raises(ValueError):
        validate_vasp_collected_energy_receipt(receipt)


def test_rehashed_collection_and_reviews_cannot_relabel_other_input(tmp_path):
    request = bound_request(tmp_path)
    path = Path(request.output_directory) / "POSCAR"
    changed = path.read_bytes().replace(b"0.5 0.5 0.1", b"0.4 0.5 0.1")
    assert changed != path.read_bytes()
    path.write_bytes(changed)
    raw = request.model_dump(mode="json")
    artifact = next(
        a
        for a in raw["artifact_bundle"]["artifacts"]
        if a["artifact_id"] == raw["file_artifact_ids"]["POSCAR"]
    )
    artifact.update(sha256=sha256(changed).hexdigest(), byte_size=len(changed))
    with pytest.raises(ValueError, match="prepared receipt"):
        reviewed(raw)


def test_bound_states_derive_label_and_recheck_inputs(tmp_path):
    from chem_compute_vasp.modeling import derive_collected_electrochemical_reaction_label

    receipts = tuple(
        bind_vasp_collected_energy_state(bound_request(tmp_path, state))
        for state in ("reactant", "product")
    )
    request = HELPERS["_reaction"](receipts)
    label = derive_collected_electrochemical_reaction_label(request, energy_receipts=receipts)
    assert {r.binding_id for r in receipts}.issubset(label.evidence_refs)
    (Path(receipts[1].request.output_directory) / "INCAR").write_bytes(b"changed parameters")
    with pytest.raises(ValueError):
        derive_collected_electrochemical_reaction_label(request, energy_receipts=receipts)
