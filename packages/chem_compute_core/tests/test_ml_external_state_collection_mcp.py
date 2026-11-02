"""Explicit caller scope restores completed external states without granting review."""

from __future__ import annotations

import copy
import csv
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from test_daily_vasp_publication_mcp import publication_case as publication_case
from test_ml_artifact_uri_mcp import _call
from test_ml_collected_feedback_mcp import _mutate_task
from test_ml_external_queue_mcp import _files
from test_ml_external_state_admission_mcp import _source_path
from test_ml_external_state_publication_mcp import (
    external_publication_case as external_publication_case,
)
from test_ml_external_vasp_preparation_mcp import (
    external_preparation_case as external_preparation_case,
)
from test_ml_state_collection_mcp import TOOL, _completed_collection, _review
from test_ml_state_collection_mcp import published_collection as published_collection
from test_ml_state_publication_mcp import _queue
from test_ml_state_publication_mcp import queued_publication as queued_publication
from test_ml_vasp_preparation_mcp import preparation_case as preparation_case

import chem_compute_ml as ml
from chem_compute_vasp import modeling


@pytest.fixture
def external_collection_case(external_publication_case):
    case = external_publication_case
    arguments, _ = _completed_collection(case.worker.project_root, case.publication, case.mode)
    case.collection = {**arguments, "artifact_read_root": str(case.root)}
    return case


def _collect(case, arguments=None):
    return _call(
        case.worker.project_root,
        TOOL,
        case.collection if arguments is None else arguments,
        case.mode,
    )


def _forbid_writes_and_planning(case, monkeypatch):
    from servers import ml_state_admission, ml_state_publication, ml_vasp_preparation

    def forbidden(*a, **kw):
        pytest.fail("model, write, plan, admission, publication or runner during collection")

    monkeypatch.setattr("chem_compute_core.SqliteQueueConsumer.__init__", forbidden)
    monkeypatch.setattr(type(case.store), "write", forbidden)
    monkeypatch.setattr(ml_vasp_preparation, "ml_train_plan_vasp_states", forbidden)
    monkeypatch.setattr(ml_state_admission, "ml_train_enqueue_vasp_states", forbidden)
    monkeypatch.setattr(ml_state_publication, "ml_train_publish_vasp_state", forbidden)
    monkeypatch.setattr(sys.modules["chem_mcp_shared"], "run_process", forbidden)


@pytest.mark.parametrize(
    "external_preparation_case",
    [
        (mode, flavor)
        for mode in ("assist", "reproducible")
        for flavor in ("plain", "electrochemical")
    ],
    indirect=True,
)
def test_external_collection_restores_original_reviewed_state(
    external_collection_case, monkeypatch
):
    case = external_collection_case
    _forbid_writes_and_planning(case, monkeypatch)
    before = _files(case.root.parent)
    calls = (list(case.fake.calls), list(case.fake.predict_calls))
    first = _collect(case)
    assert first["result_status"] == "ok", first
    value = first["result"]
    assert value["artifact_read_root"] == str(case.root)
    assert value["queue_binding_verified"] and value["published_inputs_verified"]
    assert not value["side_effects_executed"] and not value["review_gates_created"]
    assert not value["queue_mutation_performed"] and not value["execution_permitted"]
    source = value["source"]
    ref = "ml.state-input-publication." + case.collection["publication_binding_sha256"]
    assert source["input_binding"]["publication_binding_ref"] == ref
    receipt = modeling.bind_vasp_collected_energy_state(_review(source))
    assert ref in receipt.evidence_refs
    assert modeling.validate_vasp_collected_energy_receipt(receipt) == receipt
    assert modeling.vasp_collected_energy_review_ref(receipt.request) == value["review_context_ref"]
    again = _collect(case, value["replay_request"])
    assert again["result_status"] == "ok", again
    assert again["result"] == value
    assert calls == (case.fake.calls, case.fake.predict_calls)
    assert before == _files(case.root.parent)


@pytest.mark.parametrize(
    "external_preparation_case",
    [
        (mode, flavor)
        for mode in ("assist", "reproducible")
        for flavor in ("plain", "electrochemical")
    ],
    indirect=True,
)
def test_external_publications_reach_reaction_label_and_grouped_freeze(external_collection_case):
    case = external_collection_case
    receipts = []
    arguments = [case.collection]
    other = case.admitted["tasks"][1]["spec"]
    second, _ = _completed_collection(
        case.worker.project_root,
        {
            **case.publication,
            "task_id": other["task_id"],
            "task_spec_sha256": sha(other),
            "workdir": str(case.worker.project_root / "published-second"),
        },
        case.mode,
    )
    arguments.append({**second, "artifact_read_root": str(case.root)})
    publication_refs = set()
    for raw in arguments:
        result = _collect(case, raw)
        assert result["result_status"] == "ok", result
        receipt = modeling.bind_vasp_collected_energy_state(_review(result["result"]["source"]))
        receipts.append(receipt)
        publication_refs.add(receipt.request.input_binding.publication_binding_ref)
    reaction = modeling.ElectrochemicalReactionRequest(
        reservoir_convention={"potential_scale": "SHE", "potential_reference_scale": "SHE"},
        request_id="reaction.external.published",
        edge_ref=case.state_admission["plan_request"]["expected_plan"]["reaction_edge_ref"],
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
        reaction, energy_receipts=tuple(receipts)
    )
    assert publication_refs.issubset(label.evidence_refs)
    row = {**label.as_dataset_row(), "split": "train"}
    path = case.worker.project_root / "external-published-labels.csv"
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(row))
        writer.writeheader()
        writer.writerow(
            {k: json.dumps(v) if isinstance(v, (list, dict)) else v for k, v in row.items()}
        )
    snapshot = ml.freeze_dataset_snapshot(
        ml.DatasetFreezeRequest(
            dataset_id="dataset.external.published",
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
                reservoir_convention=reaction.reservoir_convention,
                method_profile_ref=reaction.method_profile_ref,
                reference_state_refs=reaction.reference_state_refs,
                potential_reference_ref=reaction.potential_reference_ref,
                ph_reference_ref=reaction.ph_reference_ref,
            ),
        )
    )
    assert publication_refs.issubset(snapshot.label_provenance[0].evidence_refs)
    assert snapshot.group_columns == ("reaction_edge_ref", "structure_identity_refs")


def test_project_null_preserves_complete_original_collection(tmp_path, published_collection):
    arguments, _ = published_collection
    first = _call(tmp_path, TOOL, arguments)
    assert first["result_status"] == "ok", first
    raw = {**arguments, "artifact_read_root": None}
    second = _call(tmp_path, TOOL, raw)
    assert second["result_status"] == "ok", second
    assert second["result"] == first["result"]


def _forbid_domain(monkeypatch):
    from servers import ml_state_collection as module

    def fail(*a, **kw):
        pytest.fail("domain/queue/source reconstruction before path and scope admission")

    monkeypatch.setattr(module.MlCandidateStatePlan, "model_validate_json", fail)
    monkeypatch.setattr(module, "read_sqlite_queue_tasks", fail)
    monkeypatch.setattr(module, "_revalidate_inputs", fail)


def test_canonical_scope_and_different_valid_scope_keep_historical_binding(
    external_collection_case, monkeypatch
):
    case = external_collection_case
    first = _collect(case)
    assert first["result_status"] == "ok", first
    raw = copy.deepcopy(case.collection)
    raw["artifact_read_root"] += "/."
    assert _collect(case, raw)["result"] == first["result"]
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(case.root.parent))
    raw["artifact_read_root"] = str(case.root.parent)
    _forbid_domain(monkeypatch)
    before = _files(case.root.parent)
    rejected = _collect(case, raw)
    assert rejected["result_status"] == "blocked", rejected
    assert before == _files(case.root.parent)


@pytest.mark.parametrize(
    "kind", ["missing", "null", "relative", "parent", "symlink", "other", "file", "source-tree"]
)
def test_caller_scope_is_required_before_external_recovery(
    external_collection_case, monkeypatch, kind
):
    case = external_collection_case
    raw = copy.deepcopy(case.collection)
    if kind == "missing":
        raw.pop("artifact_read_root")
    elif kind == "null":
        raw["artifact_read_root"] = None
    elif kind == "relative":
        raw["artifact_read_root"] = "relative"
    elif kind == "parent":
        raw["artifact_read_root"] += "/../" + case.root.name
    elif kind == "source-tree":
        raw["artifact_read_root"] = str(Path(__file__).resolve().parents[3])
    else:
        other = case.root / "other"
        if kind == "symlink":
            other.symlink_to(case.root, target_is_directory=True)
        elif kind == "file":
            other.write_bytes(b"fixture")
        else:
            other.mkdir()
        raw["artifact_read_root"] = str(other)
    before = _files(case.root.parent)
    _forbid_domain(monkeypatch)
    opened = Path.open
    with monkeypatch.context() as context:
        if kind in {"relative", "parent", "symlink", "file", "source-tree"}:

            def guarded(path, *a, **kw):
                if path == Path(raw["publication_binding_path"]):
                    pytest.fail("invalid explicit scope reached binding bytes")
                return opened(path, *a, **kw)

            context.setattr(Path, "open", guarded)
        rejected = _collect(case, raw)
    assert rejected["result_status"] == "blocked", rejected
    assert before == _files(case.root.parent)


def _save_binding(raw, binding):
    content = (json.dumps(binding, sort_keys=True, separators=(",", ":")) + "\n").encode()
    Path(raw["publication_binding_path"]).write_bytes(content)
    raw["publication_binding_sha256"] = hashlib.sha256(content).hexdigest()


@pytest.mark.parametrize("kind", ["missing", "null", "other"])
def test_rehashed_history_does_not_grant_or_change_scope(
    external_collection_case, monkeypatch, kind
):
    case = external_collection_case
    raw = copy.deepcopy(case.collection)
    binding = json.loads(Path(raw["publication_binding_path"]).read_bytes())
    preparation = binding["admission_request"]["plan_request"]["preparation_request"]
    if kind == "missing":
        preparation.pop("artifact_read_root")
    elif kind == "null":
        preparation["artifact_read_root"] = None
    else:
        preparation["artifact_read_root"] = str(case.root.parent)
    _save_binding(raw, binding)
    _forbid_domain(monkeypatch)
    before = _files(case.root.parent)
    rejected = _collect(case, raw)
    assert rejected["result_status"] == "blocked", rejected
    assert before == _files(case.root.parent)


@pytest.mark.parametrize(
    "kind",
    ["source", "pool", "queue", "sidecar", "model", "prediction", "potcar", "workdir", "output"],
)
def test_all_historical_paths_precede_domain_and_queue_content(
    external_collection_case, monkeypatch, kind
):
    case = external_collection_case
    raw = copy.deepcopy(case.collection)
    binding = json.loads(Path(raw["publication_binding_path"]).read_bytes())
    preparation = binding["admission_request"]["plan_request"]["preparation_request"]
    candidate = preparation["snapshot"]["request"]["candidate_predictions"]["request"]
    if kind == "source":
        preparation["snapshot"]["request"]["training_preview"]["prediction_evaluation"]["request"][
            "dataset_snapshot"
        ]["source_hashes"][0]["source_path"] = str(case.root / "outside.csv")
    elif kind == "pool":
        candidate["pool_artifact"]["uri"] = str(case.root / "outside.csv")
    elif kind == "queue":
        preparation["queue_database_path"] = str(case.root / "outside.sqlite")
    elif kind == "sidecar":
        Path(preparation["queue_database_path"] + "-wal").symlink_to(case.root / "outside-wal")
    elif kind == "model":
        candidate["evaluation_receipt"]["request"]["model_artifact"]["uri"] = str(
            case.root.parent / "outside.bin"
        )
    elif kind == "prediction":
        candidate["prediction_artifact"]["uri"] = str(case.root.parent / "outside.json")
    elif kind == "potcar":
        binding["publication_request"]["potcar_component_paths"] = [
            str(case.root / "outside-potential")
        ]
    elif kind == "workdir":
        binding["publication_request"]["workdir"] = str(case.root / "outside-workdir")
    else:
        raw["source"]["output_directory"] = str(case.root / "outside-output")
    preparation["snapshot_sha256"] = sha(preparation["snapshot"])
    _save_binding(raw, binding)
    _forbid_domain(monkeypatch)
    before = _files(case.root.parent)
    rejected = _collect(case, raw)
    assert rejected["result_status"] == "blocked", rejected
    assert before == _files(case.root.parent)


@pytest.mark.parametrize(
    "kind", ["model", "validation", "candidate", "source", "pool", "environment"]
)
def test_replay_revalidates_external_sources_and_current_environment(
    external_collection_case, monkeypatch, kind
):
    case = external_collection_case
    first = _collect(case)
    assert first["result_status"] == "ok", first
    if kind == "environment":
        monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(case.worker.project_root))
    else:
        _source_path(case, kind).write_bytes(b"synthetic collection replay drift")
    from servers import ml_state_collection as module

    monkeypatch.setattr(
        module, "_verify_file", lambda *a: pytest.fail("input readback after source drift")
    )
    before = _files(case.root.parent)
    rejected = _collect(case, first["result"]["replay_request"])
    assert rejected["result_status"] == "blocked", rejected
    assert before == _files(case.root.parent)


@pytest.mark.parametrize(
    "kind",
    [
        "input",
        "potential",
        "published-manifest",
        "binding",
        "collected-copy",
        "queue-spec",
        "completed-run",
        "artifact-coverage",
    ],
)
def test_external_scope_preserves_original_collection_evidence_checks(
    external_collection_case, kind
):
    case = external_collection_case
    first = _collect(case)
    assert first["result_status"] == "ok", first
    raw = copy.deepcopy(first["result"]["replay_request"])
    target = Path(case.publication["workdir"])
    if kind in {"input", "published-manifest", "binding"}:
        name = {
            "input": "INCAR",
            "published-manifest": "daily-input-publication.json",
            "binding": "candidate-state-inputs.json",
        }[kind]
        (target / name).write_bytes(b"x" * (target / name).stat().st_size)
    elif kind == "potential":
        Path(case.publication["potcar_component_paths"][0]).write_bytes(
            b"changed synthetic potential"
        )
    elif kind == "collected-copy":
        copied = case.worker.project_root / "collected-copy"
        copied.mkdir()
        for name in ["POSCAR", "INCAR", "KPOINTS", "POTCAR", "OUTCAR", "CONTCAR", "vasprun.xml"]:
            (copied / name).write_bytes((target / name).read_bytes())
        raw["source"]["output_directory"] = str(copied)
        (copied / "POSCAR").write_bytes(b"changed input copy")
    else:

        def changed(row):
            if kind == "queue-spec":
                row["spec"]["task_payload"]["candidate_ref"] = "forged.candidate"
            elif kind == "completed-run":
                row["run_id"] = "other.run"
            else:
                row["produced_evidence_refs"].pop()

        _mutate_task(_queue(case.publication), case.publication["task_id"], changed)
    before = _files(case.root.parent)
    rejected = _collect(case, raw)
    assert rejected["result_status"] == "blocked", rejected
    assert not rejected["result"]["side_effects_executed"]
    assert "source" not in rejected["result"]
    assert before == _files(case.root.parent)


def test_parent_progress_and_review_requirements_keep_original_semantics(external_collection_case):
    case = external_collection_case
    parent = case.preparation["task_id"]
    _mutate_task(
        _queue(case.publication),
        parent,
        lambda row: row.update(
            state="completed",
            run_id="synthetic.parent.progress",
            completed_at=row["spec"]["enqueued_at"],
        ),
    )
    before = _files(case.root.parent)
    result = _collect(case)
    assert result["result_status"] == "ok", result
    raw = _review(result["result"]["source"]).model_dump(mode="json")
    ref = raw["input_binding"]["publication_binding_ref"]
    raw["convergence_gate"]["evidence_refs"].remove(ref)
    with pytest.raises(ValueError, match="evidence binding incomplete"):
        modeling.VaspCollectedEnergyRequest.model_validate_json(json.dumps(raw))
    assert before == _files(case.root.parent)


def test_output_energy_drift_remains_a_reviewed_parser_check(external_collection_case):
    case = external_collection_case
    result = _collect(case)
    assert result["result_status"] == "ok", result
    (Path(case.collection["source"]["output_directory"]) / "OUTCAR").write_bytes(
        b"changed collected energy"
    )
    with pytest.raises(ValueError):
        modeling.bind_vasp_collected_energy_state(_review(result["result"]["source"]))


def test_new_source_process_restores_collection_without_models_or_writes(external_collection_case):
    case = external_collection_case
    first = _collect(case)
    assert first["result_status"] == "ok", first
    saved = case.worker.project_root / "external-collection-replay.json"
    saved.write_text(json.dumps(first["result"]))
    script = case.worker.project_root / "external-collection-replay.py"
    script.write_text("""import importlib.abc,json,sys
from pathlib import Path
class NoModels(importlib.abc.MetaPathFinder):
    def find_spec(self,fullname,path=None,target=None):
        if fullname.split(".")[0] in {"sklearn","skops"}: raise AssertionError("model import")
sys.meta_path.insert(0,NoModels())
sys.path.insert(0,sys.argv[2])
from chem_compute_core import SqliteQueueConsumer
SqliteQueueConsumer.__init__=lambda *a,**kw: (_ for _ in ()).throw(AssertionError("mutable queue"))
from chem_compute_ops import LocalArtifactStoreAdapter
LocalArtifactStoreAdapter.write=lambda *a: (_ for _ in ()).throw(AssertionError("artifact write"))
from test_project_mcp_router import load_chem_mcp_server
server=load_chem_mcp_server()
from servers import ml_state_admission,ml_state_publication,ml_vasp_preparation
def fail(*a,**kw): raise AssertionError("plan/enqueue/publication/runner")
ml_state_admission.ml_train_enqueue_vasp_states=fail
ml_state_publication.ml_train_publish_vasp_state=fail
ml_vasp_preparation.ml_train_plan_vasp_states=fail
import chem_mcp_shared
chem_mcp_shared.run_process=fail
old=json.loads(Path(sys.argv[1]).read_bytes())
response=server.chem_compute_call_tool({"server":"ml-train","tool":"ml_train_prepare_published_state_collection","execution_mode":"assist","arguments":old["replay_request"]})
assert response["result_status"]=="ok",response
assert response["result"]==old
print(json.dumps(response["result"]))
""")
    before = _files(case.root.parent)
    process = subprocess.run(
        [sys.executable, str(script), str(saved), str(Path(__file__).parent)],
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert process.returncode == 0, process.stderr
    assert json.loads(process.stdout) == first["result"]
    assert before == _files(case.root.parent)


def test_collection_opt_in_does_not_expand_shared_admission_schema(external_collection_case):
    from servers import ml_state_admission, ml_state_collection

    schema = ml_state_admission._schema()
    assert (
        "artifact_read_root"
        not in schema["properties"]["plan_request"]["properties"]["preparation_request"][
            "properties"
        ]
    )
    assert "artifact_read_root" in ml_state_collection.tools()[0].input_schema["properties"]
    assert ml_state_collection.tools()[0].annotations["readOnlyHint"]
