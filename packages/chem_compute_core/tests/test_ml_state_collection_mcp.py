"""Published fixed inputs connect completed synthetic tasks to reviewed collection."""

import copy
import csv
import hashlib
import json
import os
from pathlib import Path

import pytest
from chem_compute_core.contracts import ArtifactBundle, ArtifactReceipt, GateResult
from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from test_collected_input_binding_mcp import HELPERS, synthetic_output_bytes
from test_collected_input_binding_mcp import bound_feedback as bound_feedback
from test_daily_vasp_publication_mcp import publication_case as publication_case
from test_ml_candidate_predictions_mcp import _call
from test_ml_collected_feedback_mcp import _mutate_task
from test_ml_collected_feedback_mcp import collected_feedback_case as collected_feedback_case
from test_ml_state_publication_mcp import (
    _queue,
    _records,
)
from test_ml_state_publication_mcp import (
    queued_publication as queued_publication,
)
from test_ml_vasp_preparation_mcp import preparation_case as preparation_case
from test_prepared_state_feedback_mcp import (
    _replace_sources,
)
from test_prepared_state_feedback_mcp import (
    prepared_feedback as prepared_feedback,
)
from test_project_mcp_router import load_chem_mcp_server

from chem_compute_vasp import modeling

TOOL = "ml_train_prepare_published_state_collection"


def _completed_collection(project, publication, mode="assist"):
    response = _call(project, "ml_train_publish_vasp_state", publication, mode)
    assert response["result_status"] == "ok", response
    result = response["result"]
    spec = result["binding"]["task_spec"]
    payload = spec["task_payload"]
    prepared = payload["prepared_input"]["render_receipt"]["request"]
    workdir = Path(publication["workdir"])
    original = HELPERS["HELPERS"]["_request"](project, state=payload["state_ref"])
    for name, content in synthetic_output_bytes(
        original, len(prepared["coordinate_set"]["atom_labels"])
    ).items():
        (workdir / name).write_bytes(content)
    (workdir / "CONTCAR").write_bytes((workdir / "POSCAR").read_bytes())
    run_id = original.run_id
    names = ["OUTCAR", "vasprun.xml", "CONTCAR", "POSCAR", "INCAR", "KPOINTS", "POTCAR"]
    artifacts = [
        ArtifactReceipt(
            artifact_id="collected." + payload["state_ref"] + "." + name,
            uri=(workdir / name).as_uri(),
            sha256=hashlib.sha256((workdir / name).read_bytes()).hexdigest(),
            byte_size=(workdir / name).stat().st_size,
            media_type="application/octet-stream",
            role="raw_output" if name in names[:3] else "rendered_input",
            producing_run_id=run_id,
        )
        for name in names
    ]
    ids = dict(zip(names, [a.artifact_id for a in artifacts], strict=True))
    source = modeling.VaspCollectedEnergySource(
        task_id=spec["task_id"],
        run_id=run_id,
        state_ref=payload["state_ref"],
        output_directory=str(workdir),
        artifact_bundle=ArtifactBundle(run_id=run_id, artifacts=artifacts),
        file_artifact_ids={k: ids[k] for k in names[:4]},
        collection_evidence_ref="synthetic.collection",
        execution_evidence_ref="synthetic.execution",
        expected_atom_count=len(prepared["coordinate_set"]["atom_labels"]),
        energy_kind="free_energy",
        structure_identity_ref=payload["structure_identity_ref"],
        method_profile_ref=prepared["method_profile"]["profile_id"],
        reference_state_refs=("reference.synthetic.v1",),
    )
    _mutate_task(
        _queue(publication),
        spec["task_id"],
        lambda row: row.update(
            state="completed",
            run_id=run_id,
            completed_at=row["spec"]["enqueued_at"],
            produced_evidence_refs=list(ids.values()),
        ),
    )
    return {
        "publication_binding_path": result["binding_path"],
        "publication_binding_sha256": result["binding_sha256"],
        "source": source.model_dump(mode="json"),
        "input_file_artifact_ids": {k: ids[k] for k in names[3:]},
    }, publication


@pytest.fixture
def published_collection(tmp_path, queued_publication):
    mode = queued_publication["admission_request"]["plan_request"]["preparation_request"][
        "snapshot"
    ]["request"]["training_preview"]["execution_mode"]
    return _completed_collection(tmp_path, queued_publication, mode)


def _review(source):
    source = modeling.VaspCollectedEnergySource.model_validate_json(json.dumps(source))
    refs = [
        source.task_id,
        source.run_id,
        source.collection_evidence_ref,
        source.execution_evidence_ref,
        source.method_profile_ref,
        *source.reference_state_refs,
        *source.required_file_artifact_ids,
        *source.input_binding_evidence_refs,
        modeling.vasp_collected_energy_review_ref(source),
    ]
    return modeling.VaspCollectedEnergyRequest(
        **source.model_dump(mode="python"),
        convergence_gate=GateResult(
            gate_id="synthetic.convergence." + source.state_ref,
            status="pass",
            message="synthetic fixture review",
            evidence_refs=refs,
        ),
        structure_identity_gate=GateResult(
            gate_id="synthetic.structure." + source.state_ref,
            status="pass",
            message="synthetic fixture review",
            evidence_refs=[*refs, source.structure_identity_ref],
        ),
    )


@pytest.mark.parametrize("preparation_case", ["assist", "reproducible"], indirect=True)
def test_completed_publication_restores_and_binds_original_parser(tmp_path, published_collection):
    arguments, publication = published_collection
    mode = publication["admission_request"]["plan_request"]["preparation_request"]["snapshot"][
        "request"
    ]["training_preview"]["execution_mode"]
    before = _records(publication)
    result = _call(tmp_path, TOOL, arguments, mode)
    assert result["result_status"] == "ok", result
    value = result["result"]
    assert value["published_inputs_verified"] and value["queue_binding_verified"]
    assert not value["side_effects_executed"] and not value["review_gates_created"]
    source = value["source"]
    ref = "ml.state-input-publication." + arguments["publication_binding_sha256"]
    assert source["input_binding"]["publication_binding_ref"] == ref
    request = _review(source)
    receipt = modeling.bind_vasp_collected_energy_state(request)
    assert ref in receipt.evidence_refs
    assert modeling.validate_vasp_collected_energy_receipt(receipt) == receipt
    assert modeling.vasp_collected_energy_review_ref(request) == value["review_context_ref"]
    replay = _call(tmp_path, TOOL, value["replay_request"], mode)
    assert replay["result_status"] == "ok", replay
    assert replay["result"]["source"] == source
    assert _records(publication) == before


@pytest.mark.parametrize(
    "change",
    [
        "pending",
        "failed",
        "run",
        "missing_artifact",
        "state_identity",
        "structure",
        "method",
        "atom_count",
        "input_id",
        "source_pin",
        "supplied_binding",
    ],
)
def test_completion_and_source_scope_are_required(tmp_path, published_collection, change):
    arguments, publication = published_collection
    arguments = copy.deepcopy(arguments)
    source = arguments["source"]
    if change in {"pending", "failed", "run", "missing_artifact"}:

        def mutate(row):
            if change in {"pending", "failed"}:
                row["state"] = change
                if change == "pending":
                    row["completed_at"] = None
            elif change == "run":
                row["run_id"] = "other.run"
            else:
                row["produced_evidence_refs"].remove(arguments["input_file_artifact_ids"]["POTCAR"])

        _mutate_task(_queue(publication), source["task_id"], mutate)
    elif change == "source_pin":
        arguments["expected_source_sha256"] = "0" * 64
    elif change == "supplied_binding":
        source["input_binding"] = {}
    elif change == "input_id":
        arguments["input_file_artifact_ids"]["POSCAR"] = "other.input"
    else:
        field = {
            "state_identity": "state_ref",
            "structure": "structure_identity_ref",
            "method": "method_profile_ref",
            "atom_count": "expected_atom_count",
        }[change]
        source[field] = 1 if change == "atom_count" else "other.identity"
    response = _call(tmp_path, TOOL, arguments)
    assert response["result_status"] != "ok", response
    if change == "supplied_binding":
        assert response["result"] is None  # Rejected by the router's input schema.
        return
    assert not response["result"]["side_effects_executed"]
    assert "source" not in response["result"]


@pytest.mark.parametrize(
    "name",
    [
        "POSCAR",
        "INCAR",
        "KPOINTS",
        "POTCAR",
        "POTCAR.manifest.json",
        "daily-input-publication.json",
        "candidate-state-inputs.json",
    ],
)
@pytest.mark.parametrize("kind", ["bytes", "missing", "link"])
def test_published_files_must_still_match_without_repair(
    tmp_path, published_collection, name, kind
):
    arguments, publication = published_collection
    path = Path(publication["workdir"]) / name
    if kind == "bytes":
        path.write_bytes(b"x" * path.stat().st_size)
    elif kind == "missing":
        path.unlink()
    else:
        target = tmp_path / "linked-input"
        target.write_bytes(path.read_bytes())
        path.unlink()
        path.symlink_to(target)
    before = {p.name: (p.is_symlink(), p.read_bytes()) for p in path.parent.iterdir()}
    response = _call(tmp_path, TOOL, arguments)
    assert response["result_status"] != "ok", response
    assert before == {p.name: (p.is_symlink(), p.read_bytes()) for p in path.parent.iterdir()}


@pytest.mark.parametrize(
    "change",
    ["admission", "plan", "publication", "spec", "unknown", "noncanonical", "duplicate", "hash"],
)
def test_rehashed_binding_cannot_replace_committed_history(tmp_path, published_collection, change):
    arguments, _ = published_collection
    path = Path(arguments["publication_binding_path"])
    binding = json.loads(path.read_bytes())
    if change == "admission":
        binding["admission_request"]["plan_request"]["resource_budget"]["max_cpus"] += 1
    elif change == "plan":
        request = binding["admission_request"]["plan_request"]
        request["expected_plan"]["reaction_edge_ref"] += ".different"
        request["expected_plan_sha256"] = sha(request["expected_plan"])
        binding["plan_sha256"] = request["expected_plan_sha256"]
    elif change == "publication":
        binding["publication_request"]["receipt_sha256"] = "0" * 64
    elif change == "spec":
        binding["task_spec"]["task_payload"]["state_ref"] += ".different"
        binding["task_spec_sha256"] = sha(binding["task_spec"])
    elif change == "unknown":
        binding["skip_validation"] = True
    raw = (json.dumps(binding, sort_keys=True, separators=(",", ":")) + "\n").encode()
    if change == "noncanonical":
        raw += b" "
    elif change == "duplicate":
        raw = raw.replace(
            b'{"admission_request":', b'{"execution_permitted":true,"admission_request":', 1
        )
    path.write_bytes(raw)
    arguments["publication_binding_sha256"] = (
        "0" * 64 if change == "hash" else hashlib.sha256(raw).hexdigest()
    )
    response = _call(tmp_path, TOOL, arguments)
    assert response["result_status"] != "ok", response


@pytest.mark.parametrize(
    "change",
    [
        "pool",
        "potential",
        "later_spec",
        "queue_link",
        "sidecar_link",
        "binding_outside",
        "output_link",
    ],
)
def test_original_sources_and_all_paths_are_revalidated(tmp_path, published_collection, change):
    arguments, publication = published_collection
    preparation = publication["admission_request"]["plan_request"]["preparation_request"]
    if change == "pool":
        pool = preparation["snapshot"]["request"]["candidate_predictions"]["request"][
            "pool_artifact"
        ]["uri"]
        Path(pool).write_bytes(b"changed ranking source")
    elif change == "potential":
        Path(publication["potcar_component_paths"][0]).write_bytes(b"changed original potential")
    elif change == "later_spec":
        task = next(
            r
            for r in _records(publication)
            if r["spec"]["task_id"] != arguments["source"]["task_id"]
        )
        _mutate_task(
            _queue(publication),
            task["spec"]["task_id"],
            lambda row: row["spec"]["resource_hints"].update(max_cpus=2),
        )
    elif change in {"queue_link", "sidecar_link"}:
        path = Path(_queue(publication) + ("-wal" if change == "sidecar_link" else ""))
        sentinel = tmp_path / "sqlite-sentinel"
        sentinel.write_bytes(path.read_bytes() if path.exists() else b"sentinel")
        if path.exists():
            path.unlink()
        path.symlink_to(sentinel)
    elif change == "binding_outside":
        arguments["publication_binding_path"] = str(tmp_path.parent / "candidate-state-inputs.json")
    else:
        root = Path(arguments["source"]["output_directory"])
        link = tmp_path / "output-alias"
        link.symlink_to(root, target_is_directory=True)
        arguments["source"]["output_directory"] = str(link)
    response = _call(tmp_path, TOOL, arguments)
    assert response["result_status"] != "ok", response


def test_collection_never_publishes_mutates_or_approves(
    tmp_path, published_collection, monkeypatch
):
    import subprocess

    from chem_compute_core.execution_mode import execution_mode_scope
    from servers import ml_state_collection as module
    from servers import ml_state_publication, vasp_daily_publication

    from chem_compute_core import SqliteQueueConsumer

    arguments, _ = published_collection

    def forbidden(*args, **kwargs):
        raise AssertionError("collection must remain read-only without execution or approvals")

    for name in ["enqueue_task", "claim_ready_task", "mark_dispatched", "mark_completed"]:
        monkeypatch.setattr(SqliteQueueConsumer, name, forbidden)
    monkeypatch.setattr(subprocess, "Popen", forbidden)
    monkeypatch.setattr(ml_state_publication, "ml_train_publish_vasp_state", forbidden)
    monkeypatch.setattr(vasp_daily_publication, "vasp_input_publish_daily", forbidden)
    monkeypatch.setattr(modeling, "bind_vasp_collected_energy_state", forbidden)
    before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in tmp_path.rglob("*") if p.is_file()}
    result = _call(tmp_path, TOOL, arguments)
    assert result["result_status"] == "ok", result
    assert before == {
        p: (p.read_bytes(), p.stat().st_mtime_ns) for p in tmp_path.rglob("*") if p.is_file()
    }
    monkeypatch.setattr(module, "resolve_project_root", forbidden)
    with execution_mode_scope("controlled"):
        assert module.ml_train_prepare_published_state_collection({})["status"] == "BLOCK"


def test_progress_change_during_collection_cannot_report_success(
    tmp_path, published_collection, monkeypatch
):
    from servers import ml_state_collection as module

    arguments, publication = published_collection
    original = module._revalidate_inputs

    def changed(*args):
        result = original(*args)
        _mutate_task(
            _queue(publication),
            arguments["source"]["task_id"],
            lambda row: row.update(state="failed"),
        )
        return result

    monkeypatch.setattr(module, "_revalidate_inputs", changed)
    result = _call(tmp_path, TOOL, arguments)
    assert result["result_status"] != "ok", result


def test_new_source_process_recovers_completed_publication(tmp_path, published_collection):
    from _mcp_test_helpers import call_mcp_tool, initialize_mcp, start_mcp_server

    arguments, _ = published_collection
    first = _call(tmp_path, TOOL, arguments)
    assert first["result_status"] == "ok", first
    process = start_mcp_server(
        "compute",
        env_overrides={
            "CHEM_COMPUTE_PROJECT_ROOT": str(tmp_path),
            "CHEM_COMPUTE_EXECUTION_MODE": "assist",
            "CHEM_COMPUTE_AUTHORITY_DB": "",
            "CHEM_COMPUTE_EVIDENCE_ROOT": os.environ["CHEM_COMPUTE_EVIDENCE_ROOT"],
            "TMPDIR": str(tmp_path),
            "PYTHONDONTWRITEBYTECODE": "1",
        },
    )
    try:
        initialize_mcp(process)
        restored = call_mcp_tool(
            process,
            "chem_compute_call_tool",
            {"server": "ml-train", "tool": TOOL, "arguments": first["result"]["replay_request"]},
        )
    finally:
        process.terminate()
        process.wait(timeout=15)
    assert restored["result_status"] == "ok", restored
    assert restored["result"]["source"] == first["result"]["source"]


def test_publication_reference_requires_explicit_review(tmp_path, published_collection):
    arguments, _ = published_collection
    result = _call(tmp_path, TOOL, arguments)
    assert result["result_status"] == "ok", result
    raw = _review(result["result"]["source"]).model_dump(mode="json")
    ref = raw["input_binding"]["publication_binding_ref"]
    raw["convergence_gate"]["evidence_refs"].remove(ref)
    with pytest.raises(ValueError, match="evidence binding incomplete"):
        modeling.VaspCollectedEnergyRequest.model_validate_json(json.dumps(raw))


def test_both_published_states_reach_reaction_label_and_frozen_dataset(
    tmp_path, queued_publication
):
    import chem_compute_ml as ml

    receipts = []
    publication_refs = set()
    specs = [r["spec"] for r in _records(queued_publication)]
    for index, spec in enumerate(specs):
        publication = {
            **queued_publication,
            "task_id": spec["task_id"],
            "task_spec_sha256": sha(spec),
            "workdir": str(tmp_path / ("published-" + str(index))),
        }
        arguments, _ = _completed_collection(tmp_path, publication)
        result = _call(tmp_path, TOOL, arguments)
        assert result["result_status"] == "ok", result
        receipt = modeling.bind_vasp_collected_energy_state(_review(result["result"]["source"]))
        receipts.append(receipt)
        publication_refs.add(receipt.request.input_binding.publication_binding_ref)
    request = modeling.ElectrochemicalReactionRequest(
        reservoir_convention={"potential_scale": "SHE", "potential_reference_scale": "SHE"},
        request_id="reaction.published",
        edge_ref="reaction.A",
        stoichiometry={
            r.state.state_ref: (-1.0 if i == 0 else 1.0) for i, r in enumerate(receipts)
        },
        states=tuple(r.state for r in receipts),
        method_profile_ref=receipts[0].state.method_profile_ref,
        reference_state_refs=receipts[0].state.reference_state_refs,
        potential_reference_ref="potential.synthetic",
        ph_reference_ref="ph.synthetic",
    )
    label = modeling.derive_collected_electrochemical_reaction_label(
        request, energy_receipts=tuple(receipts)
    )
    assert publication_refs.issubset(label.evidence_refs)
    row = {**label.as_dataset_row(), "split": "train"}
    path = tmp_path / "published-labels.csv"
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(row))
        writer.writeheader()
        writer.writerow(
            {k: json.dumps(v) if isinstance(v, (list, dict)) else v for k, v in row.items()}
        )
    snapshot = ml.freeze_dataset_snapshot(
        ml.DatasetFreezeRequest(
            dataset_id="dataset.published",
            source_path=str(path),
            source_refs=tuple(r.binding_id for r in receipts),
            split_strategy=ml.SplitStrategySpec(
                strategy_id="split.synthetic",
                strategy="fixed_column",
                split_column="split",
                group_columns=("reaction_edge_ref", "structure_identity_refs"),
                method_profile_ref="split.synthetic",
                source_refs=("source.synthetic",),
            ),
            feature_recipe=ml.FeatureRecipeSpec(
                recipe_id="features.synthetic",
                feature_columns=("potential_v", "ph"),
                target_column="reaction_free_energy_ev",
                method_profile_ref="features.synthetic",
                source_refs=("source.synthetic",),
            ),
            electrochemical_policy=ml.ElectrochemicalDatasetPolicy(
                reservoir_convention=request.reservoir_convention,
                method_profile_ref=request.method_profile_ref,
                reference_state_refs=request.reference_state_refs,
                potential_reference_ref=request.potential_reference_ref,
                ph_reference_ref=request.ph_reference_ref,
            ),
        )
    )
    assert publication_refs.issubset(snapshot.label_provenance[0].evidence_refs)


def test_publication_provenance_survives_existing_next_round_feedback(tmp_path, prepared_feedback):
    from test_ml_collected_feedback_mcp import _call as feedback

    arguments, receipts, _ = prepared_feedback
    changed = []
    refs = set()
    for index, receipt in enumerate(receipts):
        source = receipt.request.model_dump(
            mode="json", exclude={"convergence_gate", "structure_identity_gate"}
        )
        ref = "ml.state-input-publication." + str(index + 1) * 64
        source["input_binding"]["publication_binding_ref"] = ref
        refs.add(ref)
        changed.append(modeling.bind_vasp_collected_energy_state(_review(source)))
    _replace_sources(tmp_path, arguments, changed)
    result = feedback(tmp_path, arguments)
    assert result["result_status"] == "ok", result
    assert all(ref in json.dumps(result["result"]["plan"]) for ref in refs)


def test_parent_progress_does_not_rewrite_committed_history(tmp_path, published_collection):
    arguments, publication = published_collection
    parent = publication["admission_request"]["plan_request"]["preparation_request"]["task_id"]
    _mutate_task(
        _queue(publication),
        parent,
        lambda row: row.update(
            state="completed",
            run_id="synthetic.parent.progress",
            completed_at=row["spec"]["enqueued_at"],
        ),
    )
    result = _call(tmp_path, TOOL, arguments)
    assert result["result_status"] == "ok", result


def test_output_energy_bytes_are_checked_by_reviewed_parser(tmp_path, published_collection):
    arguments, _ = published_collection
    result = _call(tmp_path, TOOL, arguments)
    assert result["result_status"] == "ok", result
    (Path(arguments["source"]["output_directory"]) / "OUTCAR").write_bytes(
        b"changed collected energy"
    )
    with pytest.raises(ValueError):
        modeling.bind_vasp_collected_energy_state(_review(result["result"]["source"]))


def test_collection_copy_keeps_exact_input_binding(tmp_path, published_collection):
    arguments, _ = published_collection
    original = Path(arguments["source"]["output_directory"])
    copied = tmp_path / "collected-copy"
    copied.mkdir()
    for name in ["POSCAR", "INCAR", "KPOINTS", "POTCAR", "OUTCAR", "CONTCAR", "vasprun.xml"]:
        (copied / name).write_bytes((original / name).read_bytes())
    arguments["source"]["output_directory"] = str(copied)
    result = _call(tmp_path, TOOL, arguments)
    assert result["result_status"] == "ok", result
    receipt = modeling.bind_vasp_collected_energy_state(_review(result["result"]["source"]))
    assert receipt.request.output_directory == str(copied)
    (copied / "INCAR").write_bytes(b"changed copied input")
    assert _call(tmp_path, TOOL, arguments)["result_status"] != "ok"


def test_binding_size_bound_precedes_ranking_reads(tmp_path, published_collection, monkeypatch):
    from servers import ml_state_collection as module

    arguments, _ = published_collection
    path = Path(arguments["publication_binding_path"])
    monkeypatch.setattr(module, "MAX_BINDING_BYTES", path.stat().st_size - 1)
    monkeypatch.setattr(
        module, "_revalidate_inputs", lambda *a: pytest.fail("read after size rejection")
    )
    result = _call(tmp_path, TOOL, arguments)
    assert result["result_status"] != "ok", result


def test_published_state_collection_tool_is_read_only():
    load_chem_mcp_server()
    from servers.ml_train import tools

    selected = [t for t in tools() if t.name == "ml_train_prepare_published_state_collection"]
    assert len(selected) == 1
    assert selected[0].annotations["readOnlyHint"]
