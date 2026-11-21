from __future__ import annotations

import json
import os
import subprocess
import sys
from copy import deepcopy
from hashlib import sha256

import pytest

from chem_compute_vasp import input_compile as renderer


def daily_payload() -> dict:
    return {
        "execution_mode": "assist",
        "render_id": "candidate.pt-ni-co.1",
        "source_refs": ["candidate:pt-ni-co.1", "ranking:synthetic.1"],
        "canonical_structure": {
            "canonical_object_id": "structure.1",
            "source_artifact_ref": {"ref_id": "artifact.1", "ref_type": "artifact"},
            "representation_kind": "periodic_structure",
            "element_symbols": ["Pt", "Ni", "C", "O"],
            "coordinate_ref": {"ref_id": "coordinates.1", "ref_type": "coordinate_set"},
            "coordinate_units": "fractional",
            "charge": 0,
            "spin_multiplicity": 1,
            "provenance_refs": [{"ref_id": "provenance.1", "ref_type": "provenance_event"}],
            "periodic_boundary_flags": [True, True, True],
        },
        "coordinate_set": {
            "coordinate_set_id": "coordinates.1",
            "coordinate_system": "direct",
            "unit": "fractional",
            "atom_labels": ["Pt", "Ni", "C", "O"],
            "coordinates": [[0, 0, 0], [0.5, 0.5, 0.1], [0.3, 0.3, 0.4], [0.3, 0.3, 0.5]],
            "source_ref": {"ref_id": "structure.1", "ref_type": "canonical_structure"},
        },
        "lattice_vectors_angstrom": [[2.8, 0, 0], [0, 2.8, 0], [0, 0, 18]],
        "coordinate_mode": "direct",
        "selective_dynamics_flags": [
            [False, False, False],
            [True, True, True],
            [True, True, True],
            [True, True, True],
        ],
        "method_profile": {
            "profile_id": "fixture.explicit",
            "version": "1",
            "engine_family": "vasp",
            "software_versions": ["fixture"],
            "parameters": {"basis": "caller supplied"},
            "convergence": {"basis": "caller supplied"},
            "validator_gate_ids": ["fixture"],
            "citation_refs": ["fixture"],
            "known_limitations": ["synthetic engineering fixture"],
        },
        "incar_tags": {"ENCUT": 400, "EDIFF": 1e-5, "ISMEAR": 0, "ISPIN": 2, "MAGMOM": "1 2 0 0"},
        "parameter_reasons": {
            "ENCUT": "合成样例固定为 400 eV 以验证发布时原样保留截断能。",
            "EDIFF": "合成样例沿用 1e-5 eV 来验证科学计数法的取值保真。",
            "ISMEAR": "候选统一用 0 对应的高斯展宽以保持占据设置一致。",
            "ISPIN": "样例在两个金属位点指定非零磁矩。2 启用共线自旋极化。",
            "MAGMOM": "按样例 Pt Ni C O 的原子顺序指定 1 2 0 0 以检查磁矩数组顺序。",
        },
        "kpoints": {"mode": "gamma", "mesh": [3, 3, 1], "shift": [0, 0, 0]},
        "potcar_policy": {
            "policy_ref": "policy.1",
            "element_order": ["Pt", "Ni", "C", "O"],
            "potential_refs": ["potential." + x for x in ["Pt", "Ni", "C", "O"]],
            "content_hashes": [
                "sha256:" + sha256(x.encode()).hexdigest() for x in ["Pt", "Ni", "C", "O"]
            ],
        },
        "potcar_content_sha256": "a" * 64,
        "potcar_byte_length": 100,
    }


def render(payload: dict | None = None):
    request = renderer.VaspDailyInputRenderingRequest.model_validate_json(
        json.dumps(daily_payload() if payload is None else payload, allow_nan=False)
    )
    return renderer.render_daily_vasp_input_bundle(request)


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
def test_daily_structure_renders_without_research_decisions(mode):
    payload = daily_payload()
    payload["execution_mode"] = mode
    receipt = render(payload)
    assert receipt.request.source_refs == payload["source_refs"]
    files = {item.relative_path: item.content for item in receipt.rendered_files}
    assert set(files) == {"POSCAR", "INCAR", "KPOINTS", "POTCAR.manifest.json"}
    assert "Pt Ni C O\n1 1 1 1\nSelective dynamics\nDirect" in files["POSCAR"]
    assert files["POSCAR"].splitlines()[9].endswith("F F F")
    assert "MAGMOM = 1 2 0 0" in files["INCAR"]
    assert "decision_bound_input_manifest" not in receipt.model_dump()
    assert not receipt.filesystem_materialized
    assert not receipt.execution_permitted
    assert not receipt.final_input_approved
    assert not receipt.potcar_content_rendered
    assert render(payload) == receipt


@pytest.mark.parametrize(
    "field",
    [
        "source_refs",
        "method_profile",
        "incar_tags",
        "kpoints",
        "selective_dynamics_flags",
        "execution_mode",
    ],
)
def test_daily_requires_explicit_inputs(field):
    payload = daily_payload()
    payload.pop(field)
    with pytest.raises(ValueError):
        render(payload)


def test_daily_receipt_recovers_and_rejects_content_drift():
    receipt = render()
    digest = renderer.vasp_daily_input_receipt_sha256(receipt)
    recovered = renderer.restore_daily_vasp_input_bundle(
        json.loads(receipt.model_dump_json()), expected_sha256=digest
    )
    assert recovered == receipt
    changed = receipt.model_dump(mode="json")
    changed["rendered_files"][0]["content"] += "\n0 0 0"
    changed["rendered_files"][0]["content_sha256"] = sha256(
        changed["rendered_files"][0]["content"].encode()
    ).hexdigest()
    with pytest.raises(ValueError):
        renderer.restore_daily_vasp_input_bundle(changed, expected_sha256=digest)


def test_annotated_receipt_binds_caller_reasons_and_reference_version():
    payload = daily_payload()
    payload["task_family"] = "relax"
    payload["parameter_reasons"] = {
        "ENCUT": "示例沿用前序相同赝势与截断能以便比较能量变化。",
        "LHFCALC": "本示例只做半局域优化。该阶段不计算精确交换。",
    }
    receipt = render(payload)
    incar = next(item.content for item in receipt.rendered_files if item.relative_path == "INCAR")
    lines = incar.splitlines()
    assert receipt.schema_version == "chem.compute.vasp.daily-input-rendering.v3"
    assert receipt.request.vasp_version == "6.6.1"
    assert any(
        line.startswith("ENCUT = 400 ") and payload["parameter_reasons"]["ENCUT"] in line
        for line in lines
    )
    assert any(
        line.startswith("# LHFCALC") and payload["parameter_reasons"]["LHFCALC"] in line
        for line in lines
    )
    assert not any(line.startswith("# ML_CX ") for line in lines)
    assert (
        renderer.restore_daily_vasp_input_bundle(
            receipt, expected_sha256=renderer.vasp_daily_input_receipt_sha256(receipt)
        )
        == receipt
    )


def test_v2_daily_input_replay_matches_historical_digest():
    request = renderer.VaspDailyInputRenderingRequest.model_validate_json(
        json.dumps(daily_payload())
    )
    receipt = renderer.replay_daily_vasp_input_bundle(
        request, schema_version="chem.compute.vasp.daily-input-rendering.v2"
    )
    incar = next(item for item in receipt.rendered_files if item.relative_path == "INCAR")
    assert (
        incar.content_sha256 == "f6553cebc3841c7eb451259c6d7f08794e2d899feef811ffc9b860b477329b07"
    )
    digest = "38352bdbed47ba5d99f591b2544e2c0e6312fe9c0652d25e2c67ccc31895ecb1"
    assert renderer.vasp_daily_input_receipt_sha256(receipt) == digest
    assert (
        renderer.restore_daily_vasp_input_bundle(
            receipt.model_dump(mode="json"), expected_sha256=digest
        )
        == receipt
    )


def test_legacy_receipt_restores_original_bytes_and_historical_digest():
    receipt = render().model_dump(mode="json")
    receipt["schema_version"] = "chem.compute.vasp.daily-input-rendering.v1"
    receipt["request"].pop("vasp_version")
    receipt["request"].pop("parameter_reasons")
    # Both hashes were captured from v1 before this change.
    receipt["request_sha256"] = "a8ee7286b99f0b71f96b8890d7f869245d63b16df95d97d9d1613299611ff771"
    legacy_incar = "EDIFF = 1e-05\nENCUT = 400\nISMEAR = 0\nISPIN = 2\nMAGMOM = 1 2 0 0"
    incar = next(item for item in receipt["rendered_files"] if item["relative_path"] == "INCAR")
    incar.update(content=legacy_incar, content_sha256=sha256(legacy_incar.encode()).hexdigest())
    digest = "4a9e9f9e2f7df0acbc1b3c88a78e4ef04fbbed5a1fe01ef72d1c78038cc660c1"
    restored = renderer.restore_daily_vasp_input_bundle(receipt, expected_sha256=digest)
    assert restored.model_dump(mode="json") == receipt
    assert renderer.vasp_daily_input_receipt_sha256(restored) == digest
    assert renderer.replay_legacy_daily_vasp_input_bundle(restored.request) == restored


def test_external_digest_rejects_coherent_rewrite():
    receipt = render()
    changed = daily_payload()
    changed["incar_tags"]["ENCUT"] = 520
    replacement = render(changed)
    with pytest.raises(ValueError, match="digest"):
        renderer.restore_daily_vasp_input_bundle(
            replacement, expected_sha256=renderer.vasp_daily_input_receipt_sha256(receipt)
        )


@pytest.mark.parametrize(
    "path,value",
    [
        (("execution_mode",), "controlled"),
        (("canonical_structure", "coordinate_ref", "ref_id"), "wrong"),
        (("coordinate_set", "source_ref", "ref_id"), "wrong"),
        (("coordinate_set", "unit"), "angstrom"),
        (("coordinate_set", "coordinates"), [[0, 0, 0]]),
        (("coordinate_set", "atom_labels"), ["Pt", "C", "Ni", "O"]),
        (("selective_dynamics_flags",), [[True, True, True]]),
        (("incar_tags",), {}),
        (("incar_tags", "MAGMOM"), "1 2\nENCUT = 2"),
        (("incar_tags", "MAGMOM"), "1 2; ENCUT = 2"),
        (("render_id",), "bad\n1.0"),
        (("potcar_policy", "content_hashes"), ["sha256:x"] * 4),
        (("potcar_policy", "element_order"), ["Ni", "Pt", "C", "O"]),
        (("kpoints", "mesh"), [True, 3, 1]),
        (("kpoints", "extra"), "ignored"),
        (("decision_context",), {}),
    ],
)
def test_invalid_daily_input_is_rejected(path, value):
    payload = daily_payload()
    target = payload
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    with pytest.raises(ValueError):
        render(payload)


def test_mutated_nested_model_is_revalidated_at_render_boundary():
    request = render().request.model_copy(deep=True)
    request.coordinate_set.coordinates[0] = (float("nan"), 0, 0)
    with pytest.raises(ValueError):
        renderer.render_daily_vasp_input_bundle(request)


def test_repeated_element_groups_are_rejected_without_reordering():
    payload = daily_payload()
    payload["canonical_structure"]["element_symbols"] = ["Pt", "Ni", "Pt", "O"]
    payload["coordinate_set"]["atom_labels"] = ["Pt", "Ni", "Pt", "O"]
    before = deepcopy(payload)
    with pytest.raises(ValueError, match="grouped"):
        render(payload)
    assert payload == before


@pytest.mark.parametrize(
    "change",
    [
        "request",
        "request_hash",
        "missing",
        "duplicate",
        "role",
        "materialized",
        "approved",
        "executed",
        "potcar",
        "ceiling",
    ],
)
def test_recovery_rejects_mutated_receipts(change):
    receipt = render()
    payload = receipt.model_dump(mode="json")
    if change == "request":
        payload["request"]["source_refs"].append("other candidate")
    elif change == "request_hash":
        payload["request_sha256"] = "0" * 64
    elif change == "missing":
        payload["rendered_files"].pop()
    elif change == "duplicate":
        payload["rendered_files"].append(payload["rendered_files"][0])
    elif change == "role":
        payload["rendered_files"][0]["role"] = "wrong"
    else:
        field = {
            "materialized": "filesystem_materialized",
            "approved": "final_input_approved",
            "executed": "execution_permitted",
            "potcar": "potcar_content_rendered",
            "ceiling": "qualification_ceiling",
        }[change]
        payload[field] = "scientific" if change == "ceiling" else True
    with pytest.raises(ValueError):
        renderer.restore_daily_vasp_input_bundle(
            payload, expected_sha256=renderer.vasp_daily_input_receipt_sha256(receipt)
        )


def test_daily_cartesian_coordinates_and_explicit_constraints_are_preserved():
    payload = daily_payload()
    payload["coordinate_mode"] = "cartesian"
    payload["coordinate_set"].update(coordinate_system="cartesian", unit="angstrom")
    payload["canonical_structure"]["coordinate_units"] = "angstrom"
    receipt = render(payload)
    assert "Cartesian" in receipt.rendered_files[0].content
    assert receipt.request.coordinate_set.coordinates == [
        tuple(row) for row in payload["coordinate_set"]["coordinates"]
    ]


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_nonfinite_geometry_and_parameters_cannot_be_rendered(value):
    original = render().request
    for field, update in (
        ("lattice_vectors_angstrom", [(value, 0, 0), (0, 2.8, 0), (0, 0, 18)]),
        ("incar_tags", {"ENCUT": value}),
        ("kpoints", original.kpoints.model_copy(update={"shift": (value, 0, 0)})),
    ):
        with pytest.raises(ValueError):
            renderer.render_daily_vasp_input_bundle(original.model_copy(update={field: update}))


def test_receipt_recovers_in_new_source_process(tmp_path):
    receipt = render()
    script = tmp_path / "restore.py"
    script.write_text(
        "import json,sys\n"
        "from chem_compute_vasp import restore_daily_vasp_input_bundle, vasp_daily_input_receipt_sha256\n"
        "payload=json.load(sys.stdin)\n"
        "receipt=restore_daily_vasp_input_bundle(payload['receipt'],expected_sha256=payload['digest'])\n"
        "print(vasp_daily_input_receipt_sha256(receipt))\n"
    )
    digest = renderer.vasp_daily_input_receipt_sha256(receipt)
    result = subprocess.run(
        [sys.executable, str(script)],
        input=json.dumps({"receipt": receipt.model_dump(mode="json"), "digest": digest}),
        capture_output=True,
        text=True,
        check=True,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )
    assert result.stdout.strip() == digest
