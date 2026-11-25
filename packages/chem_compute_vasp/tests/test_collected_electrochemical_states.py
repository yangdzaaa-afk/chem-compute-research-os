"""Synthetic collected bytes -> checked energy receipt -> label -> ML freeze."""

from __future__ import annotations

import csv
import json
import re
import subprocess
import sys
from hashlib import sha256
from pathlib import Path

import pytest
from chem_compute_core.contracts import ArtifactBundle, ArtifactReceipt, GateResult, GateStatus

from chem_compute_vasp import modeling

FIXTURES = Path(__file__).with_name("fixtures")
FILES = ("OUTCAR", "vasprun.xml", "CONTCAR", "POSCAR")


def _api():
    names = (
        "VaspCollectedEnergyRequest",
        "VaspCollectedEnergyReceipt",
        "bind_vasp_collected_energy_state",
        "validate_vasp_collected_energy_receipt",
        "derive_collected_electrochemical_reaction_label",
    )
    assert all(hasattr(modeling, name) for name in names), "collected energy adapter is missing"
    return tuple(getattr(modeling, name) for name in names)


def _request(tmp_path, *, state="reactant", energy=-20.0, kind="free_energy"):
    request_type, *_ = _api()
    root = tmp_path / state
    root.mkdir()
    (root / "OUTCAR").write_text(
        (FIXTURES / "outcar_minimal_converged.txt").read_text().replace("-12.34560000", str(energy))
    )
    (root / "vasprun.xml").write_text(
        '<modeling><calculation><energy><i name="e_fr_energy">'
        f'{energy}</i><i name="e_0_energy">{energy + 0.1}</i>'
        f'<i name="e_wo_entrp">{energy + 0.2}</i></energy>'
        '<varray name="forces"><v>0.01 -0.02 0.03</v><v>0 0 0</v><v>0 0 0</v>'
        '</varray></calculation></modeling>'
    )
    for name in ("CONTCAR", "POSCAR"):
        (root / name).write_bytes((FIXTURES / "contcar_minimal_converged.txt").read_bytes())
    run = f"synthetic.run.{state}"
    artifacts = [
        ArtifactReceipt(
            artifact_id=f"artifact.{state}.{name}",
            uri=(root / name).as_uri(),
            sha256=sha256((root / name).read_bytes()).hexdigest(),
            byte_size=(root / name).stat().st_size,
            media_type="application/xml" if name == "vasprun.xml" else "text/plain",
            role="rendered_input" if name == "POSCAR" else "raw_output",
            producing_run_id=run,
        )
        for name in FILES
    ]
    refs = [
        f"task.{state}",
        run,
        f"synthetic.collection.{state}",
        f"synthetic.execution.{state}",
        "method.synthetic.v1",
        "reference.synthetic.v1",
        *(a.artifact_id for a in artifacts),
    ]
    source = modeling.VaspCollectedEnergySource(
        task_id=f"task.{state}",
        run_id=run,
        state_ref=state,
        output_directory=str(root),
        artifact_bundle=ArtifactBundle(run_id=run, artifacts=artifacts),
        file_artifact_ids={name: a.artifact_id for name, a in zip(FILES, artifacts, strict=True)},
        collection_evidence_ref=f"synthetic.collection.{state}",
        execution_evidence_ref=f"synthetic.execution.{state}",
        expected_atom_count=3,
        energy_kind=kind,
        method_profile_ref="method.synthetic.v1",
        structure_identity_ref=f"structure.{state}",
        reference_state_refs=("reference.synthetic.v1",),
    )
    refs.append(modeling.vasp_collected_energy_review_ref(source))
    return request_type(
        **source.model_dump(mode="python"),
        convergence_gate=GateResult(
            gate_id=f"review.convergence.{state}",
            status="pass",
            message="synthetic review",
            evidence_refs=refs,
        ),
        structure_identity_gate=GateResult(
            gate_id=f"review.structure.{state}",
            status="pass",
            message="synthetic review",
            evidence_refs=[*refs, f"structure.{state}"],
        ),
    )


def _review_changed_source(request):
    """A new synthetic review for tests that intentionally change source bytes."""
    review_ref = modeling.vasp_collected_energy_review_ref(request)
    for gate in (request.convergence_gate, request.structure_identity_gate):
        gate.evidence_refs = [
            r for r in gate.evidence_refs if not r.startswith("vasp.collected-energy-context.")
        ]
        gate.evidence_refs.append(review_ref)


def test_collected_energy_adapter_exists():
    _api()


@pytest.mark.parametrize(
    "kind,expected",
    [
        ("free_energy", -20.0),
        ("energy_sigma0", -19.9),
        ("energy_without_entropy", -19.8),
    ],
)
def test_explicit_energy_kind_and_readonly_recovery(tmp_path, kind, expected):
    _, receipt_type, bind, validate, _ = _api()
    request = _request(tmp_path, kind=kind)
    root = Path(request.output_directory)
    before = {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in root.iterdir()}
    receipt = bind(request)
    assert receipt.state.total_energy_ev == pytest.approx(expected)
    assert receipt.energy_kind == kind
    assert receipt.state.energy_source_ref == receipt.binding_id
    assert receipt.state.convergence_gate_ref == request.convergence_gate.gate_id
    assert receipt.qualification_ceiling == "engineering_validation"
    restored = receipt_type.model_validate_json(receipt.model_dump_json())
    assert validate(restored) == receipt == bind(request)
    assert {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in root.iterdir()} == before
    assert set(root.iterdir()) == {root / name for name in FILES}


@pytest.mark.parametrize("name", FILES)
@pytest.mark.parametrize("mutation", ["change", "missing", "symlink"])
def test_source_drift_and_links_rejected(tmp_path, name, mutation):
    _, _, bind, _, _ = _api()
    request = _request(tmp_path)
    source = Path(request.output_directory) / name
    if mutation == "change":
        source.write_bytes(source.read_bytes() + b"\n")
    elif mutation == "missing":
        source.unlink()
    else:
        target = tmp_path / "other"
        target.write_bytes(source.read_bytes())
        source.unlink()
        source.symlink_to(target)
    with pytest.raises((ValueError, FileNotFoundError)):
        bind(request)


@pytest.mark.parametrize(
    "field,value",
    [
        ("producing_run_id", "other.run"),
        ("sha256", "not-a-hash"),
        ("byte_size", -1),
        ("role", "log"),
        ("uri", ""),
        ("artifact_id", ""),
    ],
)
def test_collection_manifest_revalidated_before_read(tmp_path, monkeypatch, field, value):
    _, _, bind, _, _ = _api()
    request = _request(tmp_path)
    request.artifact_bundle.artifacts[0] = request.artifact_bundle.artifacts[0].model_copy(
        update={field: value}
    )
    monkeypatch.setattr(Path, "read_bytes", lambda _: pytest.fail("invalid manifest read files"))
    with pytest.raises(ValueError):
        bind(request)


@pytest.mark.parametrize(
    "change",
    [
        "bundle_run",
        "duplicate_id",
        "duplicate_mapping",
        "missing_mapping",
        "extra_mapping",
        "size",
        "hash",
        "atom_count",
        "method",
        "reference",
        "structure",
        "convergence_fail",
        "convergence_blocker",
        "structure_blocked",
        "evidence",
        "same_gate",
    ],
)
def test_identity_reviews_and_expected_content_are_bound(tmp_path, change):
    _, _, bind, _, _ = _api()
    request = _request(tmp_path)
    if change == "bundle_run":
        request.artifact_bundle.run_id = "other.run"
    elif change == "duplicate_id":
        request.artifact_bundle.artifacts.append(request.artifact_bundle.artifacts[0])
    elif change == "duplicate_mapping":
        request.file_artifact_ids["POSCAR"] = request.file_artifact_ids["OUTCAR"]
    elif change == "missing_mapping":
        del request.file_artifact_ids["CONTCAR"]
    elif change == "extra_mapping":
        request.file_artifact_ids["unknown"] = "extra"
    elif change == "size":
        request.artifact_bundle.artifacts[0].byte_size += 1
    elif change == "hash":
        request.artifact_bundle.artifacts[0].sha256 = "0" * 64
    elif change == "atom_count":
        request = request.model_copy(update={"expected_atom_count": 2})
    elif change == "method":
        request = request.model_copy(update={"method_profile_ref": "other.method"})
    elif change == "reference":
        request = request.model_copy(update={"reference_state_refs": ("other.ref",)})
    elif change == "structure":
        request = request.model_copy(update={"structure_identity_ref": "other.structure"})
    elif change == "convergence_fail":
        request.convergence_gate.status = GateStatus.FAIL
    elif change == "convergence_blocker":
        request.convergence_gate.blockers.append("not reviewed")
    elif change == "structure_blocked":
        request.structure_identity_gate.status = GateStatus.BLOCKED
    elif change == "evidence":
        request.convergence_gate.evidence_refs.pop()
    elif change == "same_gate":
        request.structure_identity_gate.gate_id = request.convergence_gate.gate_id
    with pytest.raises(ValueError):
        bind(request)


@pytest.mark.parametrize(
    "kind,key",
    [
        ("energy_sigma0", "e_0_energy"),
        ("energy_without_entropy", "e_wo_entrp"),
    ],
)
def test_missing_selected_kind_is_not_filled(tmp_path, kind, key):
    _, _, bind, _, _ = _api()
    request = _request(tmp_path, kind=kind)
    path = Path(request.output_directory) / "vasprun.xml"
    text = path.read_text()
    path.write_text(re.sub(f'<i name="{key}">[^<]+</i>', "", text))
    artifact = request.artifact_bundle.artifacts[1]
    artifact.sha256 = sha256(path.read_bytes()).hexdigest()
    artifact.byte_size = path.stat().st_size
    _review_changed_source(request)
    with pytest.raises(ValueError, match="selected energy"):
        bind(request)


@pytest.mark.parametrize("name", ["OUTCAR", "vasprun.xml"])
def test_new_manifest_cannot_reuse_review_for_old_bytes(tmp_path, name):
    _, _, bind, _, _ = _api()
    request = _request(tmp_path)
    path = Path(request.output_directory) / name
    path.write_bytes(path.read_bytes() + b"\n")
    artifact = next(
        a
        for a in request.artifact_bundle.artifacts
        if a.artifact_id == request.file_artifact_ids[name]
    )
    artifact.sha256 = sha256(path.read_bytes()).hexdigest()
    artifact.byte_size = path.stat().st_size
    with pytest.raises(ValueError, match="review evidence binding"):
        bind(request)


@pytest.mark.parametrize(
    "change,blocker",
    [
        ("nonconverged", "outcar_required_accuracy_missing"),
        ("energy_mismatch", "outcar_vasprun_free_energy_mismatch"),
    ],
)
def test_passing_reviews_cannot_override_failed_actual_parser(tmp_path, change, blocker):
    _, _, bind, _, _ = _api()
    request = _request(tmp_path)
    path = Path(request.output_directory) / "OUTCAR"
    text = path.read_text()
    if change == "nonconverged":
        text = text.replace("reached required accuracy", "not converged")
    else:
        text = text.replace("-20.0", "-21.0")
    path.write_text(text)
    artifact = request.artifact_bundle.artifacts[0]
    artifact.sha256 = sha256(path.read_bytes()).hexdigest()
    artifact.byte_size = path.stat().st_size
    _review_changed_source(request)
    with pytest.raises(ValueError, match=blocker):
        bind(request)


def test_explicit_kind_is_required_and_review_cannot_be_reused_for_another_kind(tmp_path):
    request_type, _, bind, _, _ = _api()
    request = _request(tmp_path)
    payload = request.model_dump(mode="python")
    del payload["energy_kind"]
    with pytest.raises(ValueError, match="energy_kind"):
        request_type.model_validate(payload)
    with pytest.raises(ValueError, match="review evidence binding"):
        bind(request.model_copy(update={"energy_kind": "energy_sigma0"}))


def test_receipt_replays_in_new_source_process(tmp_path):
    _, _, bind, _, _ = _api()
    receipt = bind(_request(tmp_path))
    script = tmp_path / "replay.py"
    script.write_text(
        "import sys\n"
        "from chem_compute_vasp.modeling import (VaspCollectedEnergyReceipt, "
        "validate_vasp_collected_energy_receipt)\n"
        "receipt = VaspCollectedEnergyReceipt.model_validate_json(sys.stdin.read())\n"
        "print(validate_vasp_collected_energy_receipt(receipt).model_dump_json())\n"
    )
    replay = subprocess.run(
        [sys.executable, str(script)],
        input=receipt.model_dump_json(),
        text=True,
        capture_output=True,
        check=True,
    )
    assert json.loads(replay.stdout) == receipt.model_dump(mode="json")
    path = Path(receipt.request.output_directory) / "OUTCAR"
    path.write_bytes(path.read_bytes() + b"\n")
    drifted = subprocess.run(
        [sys.executable, str(script)],
        input=receipt.model_dump_json(),
        text=True,
        capture_output=True,
    )
    assert drifted.returncode != 0
    assert "content hash/size mismatch" in drifted.stderr


@pytest.mark.parametrize("change", ["energy", "parser", "kind", "ceiling", "source"])
def test_recomputed_receipt_hash_cannot_hide_forged_derivation(tmp_path, change):
    _, receipt_type, bind, validate, _ = _api()
    receipt = bind(_request(tmp_path))
    payload = receipt.model_dump(mode="json")
    if change == "energy":
        payload["state"]["total_energy_ev"] = -999
    elif change == "parser":
        payload["parsed_result"]["data"]["energy_summary"]["outcar_toten_ev"] = -999
    elif change == "kind":
        payload["energy_kind"] = "energy_sigma0"
    elif change == "ceiling":
        payload["qualification_ceiling"] = "accepted_claim"
    elif change == "source":
        payload["state"]["energy_source_ref"] = "forged"
    payload["receipt_sha256"] = sha256(
        json.dumps(
            {k: v for k, v in payload.items() if k != "receipt_sha256"},
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode()
    ).hexdigest()
    with pytest.raises(ValueError):
        validate(receipt_type.model_validate(payload))


def _reaction(receipts):
    return modeling.ElectrochemicalReactionRequest(
        reservoir_convention={"potential_scale": "SHE", "potential_reference_scale": "SHE"},
        request_id="request.collected",
        edge_ref="edge.collected",
        stoichiometry={"reactant": -1.0, "product": 1.0},
        states=tuple(r.state for r in receipts),
        method_profile_ref="method.synthetic.v1",
        reference_state_refs=("reference.synthetic.v1",),
        potential_reference_ref="potential.synthetic",
        ph_reference_ref="ph.synthetic",
    )


def test_reparsed_states_produce_label_consumed_by_existing_dataset_freeze(tmp_path):
    from chem_compute_ml import (
        DatasetFreezeRequest,
        ElectrochemicalDatasetPolicy,
        FeatureRecipeSpec,
        MlDatasetUpdatePlan,
        MlDatasetUpdateRequest,
        SplitStrategySpec,
        freeze_dataset_snapshot,
        materialize_ml_dataset_update,
        prepare_ml_dataset_update,
        validate_ml_dataset_update_receipt,
    )

    _, _, bind, _, derive = _api()
    receipts = (bind(_request(tmp_path)), bind(_request(tmp_path, state="product", energy=-18)))
    label = derive(_reaction(receipts), energy_receipts=receipts)
    assert label.reaction_free_energy_ev == pytest.approx(2.0)
    row = {**label.as_dataset_row(), "split": "train"}
    path = tmp_path / "labels.csv"
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(row))
        writer.writeheader()
        writer.writerow(
            {k: json.dumps(v) if isinstance(v, (list, dict)) else v for k, v in row.items()}
        )
    snapshot = freeze_dataset_snapshot(
        DatasetFreezeRequest(
            dataset_id="dataset.synthetic.collected",
            source_path=str(path),
            source_refs=tuple(r.binding_id for r in receipts),
            split_strategy=SplitStrategySpec(
                strategy_id="split.synthetic",
                strategy="fixed_column",
                split_column="split",
                group_columns=("reaction_edge_ref",),
                method_profile_ref="method.split",
                source_refs=("source.split",),
            ),
            feature_recipe=FeatureRecipeSpec(
                recipe_id="features.synthetic",
                feature_columns=("potential_v", "ph"),
                target_column="reaction_free_energy_ev",
                method_profile_ref="method.features",
                source_refs=("source.features",),
            ),
            electrochemical_policy=ElectrochemicalDatasetPolicy(
                reservoir_convention={"potential_scale": "SHE", "potential_reference_scale": "SHE"},
                method_profile_ref="method.synthetic.v1",
                reference_state_refs=("reference.synthetic.v1",),
                potential_reference_ref="potential.synthetic",
                ph_reference_ref="ph.synthetic",
            ),
        )
    )
    assert snapshot.label_provenance[0].energy_source_refs == tuple(
        sorted(r.binding_id for r in receipts)
    )
    assert snapshot.label_provenance[0].input_sha256 == label.input_sha256
    parent_bytes, parent_mtime = path.read_bytes(), path.stat().st_mtime_ns
    next_request = _reaction(receipts).model_copy(
        update={
            "request_id": "request.collected.next",
            "edge_ref": "edge.collected.next",
            "potential_v": 0.5,
            "electrons_consumed": 1.0,
        }
    )
    next_label = derive(next_request, energy_receipts=receipts)
    destination = tmp_path / "next" / "labels.csv"
    plan = prepare_ml_dataset_update(
        MlDatasetUpdateRequest(
            base_snapshot=snapshot,
            new_rows=({**next_label.as_dataset_row(), "split": "train"},),
            dataset_id="dataset.synthetic.next",
            destination=str(destination),
            source_refs=tuple(r.binding_id for r in receipts),
        )
    )
    assert not destination.parent.exists()
    restored = MlDatasetUpdatePlan.model_validate_json(plan.model_dump_json())
    update = materialize_ml_dataset_update(restored, expected_plan_sha256=plan.plan_sha256)
    assert validate_ml_dataset_update_receipt(update) == update
    assert update.updated_snapshot.row_count == 2
    assert next_label.input_sha256 in update.added_label_input_sha256
    new_bytes, new_mtime = destination.read_bytes(), destination.stat().st_mtime_ns
    assert materialize_ml_dataset_update(restored, expected_plan_sha256=plan.plan_sha256) == update
    assert (destination.read_bytes(), destination.stat().st_mtime_ns) == (new_bytes, new_mtime)
    assert (path.read_bytes(), path.stat().st_mtime_ns) == (parent_bytes, parent_mtime)


@pytest.mark.parametrize(
    "change", ["mixed_kind", "state_energy", "missing", "duplicate", "file_drift"]
)
def test_collected_reaction_rejects_unbound_or_drifted_states(tmp_path, change):
    _, _, bind, _, derive = _api()
    receipts = (
        bind(_request(tmp_path)),
        bind(
            _request(
                tmp_path,
                state="product",
                energy=-18,
                kind="energy_sigma0" if change == "mixed_kind" else "free_energy",
            )
        ),
    )
    request = _reaction(receipts)
    if change == "state_energy":
        request = request.model_copy(
            update={
                "states": (
                    request.states[0].model_copy(update={"total_energy_ev": -999}),
                    request.states[1],
                )
            }
        )
    elif change == "missing":
        receipts = receipts[:1]
    elif change == "duplicate":
        receipts = (receipts[0], receipts[0])
    elif change == "file_drift":
        path = Path(receipts[0].request.output_directory) / "OUTCAR"
        path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(ValueError):
        derive(request, energy_receipts=receipts)
