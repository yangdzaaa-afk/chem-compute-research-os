"""Reparsed synthetic VASP states from multiple completed tasks feed a new round."""

from __future__ import annotations

import json
import runpy
from pathlib import Path
from types import SimpleNamespace

import pytest
from _mcp_test_helpers import call_mcp_tool, initialize_mcp, start_mcp_server
from chem_compute_core.contracts import GateResult
from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from test_ml_candidate_feedback_mcp import candidate_feedback_case as _candidate_feedback_fixture
from test_ml_feedback_mcp import _files
from test_project_mcp_router import load_chem_mcp_server

import chem_compute_ml as ml
from chem_compute_core import QueueTaskSpec, RunnerQueueState, SqliteQueueConsumer
from chem_compute_vasp import modeling


@pytest.fixture
def collected_feedback_case(tmp_path):
    arguments, imported, _ = _candidate_feedback_fixture.__wrapped__(tmp_path)
    helpers = runpy.run_path(
        str(
            Path(__file__).parents[2]
            / "chem_compute_vasp/tests/test_collected_electrochemical_states.py"
        )
    )
    database = arguments["queue_database_path"]
    queue = SqliteQueueConsumer(database_path=database)
    candidate_task_id = next(iter(arguments["label_task_bindings"]))
    candidate_task = queue.get_task(candidate_task_id)
    receipts = []
    for index, role in enumerate(("reactant", "product")):
        state_ref = "edge.next." + role
        original = helpers["_request"](tmp_path, state=state_ref, energy=-10.0 + index * 2)
        source_data = original.model_dump(
            mode="python", exclude={"convergence_gate", "structure_identity_gate"}
        )
        source_data.update(
            task_id=candidate_task_id if index == 0 else "task.reference.product",
            run_id="run.fixture" if index == 0 else original.run_id,
            method_profile_ref="method.surface.v1",
            reference_state_refs=("reference.che.v1",),
        )
        source_data["artifact_bundle"]["run_id"] = source_data["run_id"]
        for artifact in source_data["artifact_bundle"]["artifacts"]:
            artifact["producing_run_id"] = source_data["run_id"]
        source = modeling.VaspCollectedEnergySource(**source_data)
        refs = [
            source.task_id,
            source.run_id,
            source.collection_evidence_ref,
            source.execution_evidence_ref,
            source.method_profile_ref,
            *source.reference_state_refs,
            *source.file_artifact_ids.values(),
            modeling.vasp_collected_energy_review_ref(source),
        ]
        request = modeling.VaspCollectedEnergyRequest(
            **source.model_dump(mode="python"),
            convergence_gate=GateResult(
                gate_id=f"gate.convergence.{state_ref}",
                status="pass",
                message="synthetic review",
                evidence_refs=refs,
            ),
            structure_identity_gate=GateResult(
                gate_id=f"gate.structure.{state_ref}",
                status="pass",
                message="synthetic review",
                evidence_refs=[*refs, source.structure_identity_ref],
            ),
        )
        receipt = modeling.bind_vasp_collected_energy_state(request)
        receipts.append(receipt)
        if index:
            spec = candidate_task.spec.model_dump(mode="python")
            spec.update(task_id=source.task_id, node_id="reference.product", task_payload={})
            queue.enqueue_task(QueueTaskSpec(**spec))
            queue.mark_dispatched(
                task_id=source.task_id, run_id=source.run_id, runner_profile_ref="runner.fixture"
            )
            queue.update_runner_state(task_id=source.task_id, runner_state=RunnerQueueState.RUNNING)
            queue.mark_completed(
                task_id=source.task_id, evidence_refs=tuple(source.file_artifact_ids.values())
            )
        else:
            artifact_refs = tuple(source.file_artifact_ids.values())
            _mutate_task(
                database,
                source.task_id,
                lambda p, refs=artifact_refs: p.update(produced_evidence_refs=list(refs)),
            )
    reaction = modeling.ElectrochemicalReactionRequest(
        reservoir_convention={"potential_scale": "RHE", "potential_reference_scale": "RHE"},
        request_id="request.edge.next.collected",
        edge_ref="edge.next",
        stoichiometry={receipts[0].state.state_ref: -1.0, receipts[1].state.state_ref: 1.0},
        states=tuple(r.state for r in receipts),
        method_profile_ref="method.surface.v1",
        reference_state_refs=("reference.che.v1",),
        potential_reference_ref="reference.rhe.v1",
        ph_reference_ref="reference.ph.v1",
    )
    label = modeling.derive_collected_electrochemical_reaction_label(
        reaction, energy_receipts=tuple(receipts)
    )
    update = ml.append_electrochemical_labels(
        imported.request.evaluation_receipt.request.dataset_snapshot,
        new_rows=({**label.as_dataset_row(), "split": "train"},),
        dataset_id="dataset.collected.next",
        destination=tmp_path / "collected-next.csv",
        source_refs=tuple(r.binding_id for r in receipts),
    )
    arguments.update(
        dataset_update=update.model_dump(mode="json"),
        label_task_bindings={candidate_task_id: label.input_sha256},
        collected_reactions=[
            {
                "request": reaction.model_dump(mode="json"),
                "energy_receipts": [r.model_dump(mode="json") for r in receipts],
            }
        ],
    )
    return arguments, receipts


def _mutate_task(database, task_id, mutation):
    import hashlib
    import sqlite3

    with sqlite3.connect(database) as conn:
        payload = json.loads(
            conn.execute(
                "SELECT record_json FROM queue_tasks WHERE task_id=?", (task_id,)
            ).fetchone()[0]
        )
        mutation(payload)
        serialized = json.dumps(payload)
        conn.execute(
            "UPDATE queue_tasks SET record_json=?, record_sha256=? WHERE task_id=?",
            (serialized, hashlib.sha256(serialized.encode()).hexdigest(), task_id),
        )


def _call(project, arguments, mode="assist"):
    return load_chem_mcp_server().chem_compute_call_tool(
        {
            "server": "ml-train",
            "tool": "ml_train_plan_collected_next_round",
            "execution_mode": mode,
            "arguments": {"project_root": str(project), **arguments},
        }
    )


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
def test_multiple_collected_tasks_feed_actual_label_update(tmp_path, collected_feedback_case, mode):
    arguments, receipts = collected_feedback_case
    before = _files(tmp_path)
    result = _call(tmp_path, arguments, mode)
    assert result["result_status"] == "ok", result
    binding = result["result"]["plan"]["result_bindings"][0]
    sources = binding["collected_label_evidence"]["sources"]
    assert {s["task_id"] for s in sources} == {r.request.task_id for r in receipts}
    assert {s["energy_source_ref"] for s in sources} == {r.binding_id for r in receipts}
    assert binding["candidate_label_identity"]["reaction_edge_ref"] == "edge.next"
    assert len(result["result"]["queue_observation"]["record_sha256"]) == 2
    assert _call(tmp_path, arguments, mode)["result"] == result["result"]
    assert _files(tmp_path) == before


@pytest.mark.parametrize(
    "failure",
    [
        "incomplete",
        "run",
        "missing_raw",
        "derived_only",
        "campaign",
        "graph",
        "engine",
        "missing_task",
    ],
)
def test_each_collected_state_requires_its_actual_completed_queue_evidence(
    tmp_path, collected_feedback_case, failure
):
    arguments, receipts = collected_feedback_case
    source = receipts[1]
    database = arguments["queue_database_path"]

    def mutate(record):
        if failure == "incomplete":
            record.update(state="running", completed_at=None)
        elif failure == "run":
            record["run_id"] = "wrong.run"
        elif failure == "missing_raw":
            record["produced_evidence_refs"].pop()
        elif failure == "derived_only":
            record["produced_evidence_refs"] = [source.binding_id]
        elif failure in {"campaign", "graph"}:
            record["spec"][failure + "_id"] = "wrong"
        elif failure == "engine":
            record["spec"]["engine_family"] = "ml"
        else:
            # A valid queue record exists, but the requested source task does not.
            record["spec"]["task_id"] = "different.task"

    _mutate_task(database, source.request.task_id, mutate)
    before = _files(tmp_path)
    response = _call(tmp_path, arguments)
    assert response["result_status"] == "blocked", response
    assert "plan" not in response["result"]
    assert response["result"]["side_effects_executed"] is False
    assert _files(tmp_path) == before


@pytest.mark.parametrize(
    "change", ["missing", "duplicate", "extra_label", "state_value", "receipt_hash", "file_bytes"]
)
def test_collected_feedback_rederives_sources_and_exact_label_coverage(
    tmp_path, collected_feedback_case, change
):
    arguments, receipts = collected_feedback_case
    reaction = arguments["collected_reactions"][0]
    if change == "missing":
        reaction["energy_receipts"].pop()
    elif change == "duplicate":
        reaction["energy_receipts"][1] = reaction["energy_receipts"][0]
    elif change == "extra_label":
        arguments["collected_reactions"].append(reaction)
    elif change == "state_value":
        receipt = reaction["energy_receipts"][0]
        receipt["state"]["total_energy_ev"] = -999.0
        receipt["receipt_sha256"] = sha({k: v for k, v in receipt.items() if k != "receipt_sha256"})
    elif change == "receipt_hash":
        reaction["energy_receipts"][0]["receipt_sha256"] = "0" * 64
    else:
        path = Path(receipts[1].request.output_directory) / "OUTCAR"
        path.write_bytes(path.read_bytes() + b"changed")
    before = _files(tmp_path)
    response = _call(tmp_path, arguments)
    if change == "missing":
        assert response["call_status"] == "error", response
        assert response["error"]["code"] == "schema_validation_failed"
        assert _files(tmp_path) == before
        return
    assert response["result_status"] == "blocked", response
    assert "plan" not in response["result"]
    assert _files(tmp_path) == before


def test_collected_feedback_label_update_rejects_self_consistent_target_substitution(
    tmp_path, collected_feedback_case
):
    arguments, receipts = collected_feedback_case
    raw = arguments["collected_reactions"][0]
    label = modeling.derive_collected_electrochemical_reaction_label(
        modeling.ElectrochemicalReactionRequest.model_validate_json(json.dumps(raw["request"])),
        energy_receipts=tuple(receipts),
    )
    row = label.as_dataset_row()
    row["reaction_free_energy_ev"] = 99.0
    row["label_sha256"] = sha({k: v for k, v in row.items() if k != "label_sha256"})
    base = ml.DatasetSnapshot.model_validate_json(
        json.dumps(arguments["dataset_update"]["base_snapshot"])
    )
    destination = tmp_path / "changed-target.csv"
    with pytest.raises(ValueError, match="reaction_free_energy_ev differs from derivation inputs"):
        ml.append_electrochemical_labels(
            base,
            new_rows=({**row, "split": "train"},),
            dataset_id="dataset.forged.target",
            destination=destination,
            source_refs=tuple(r.binding_id for r in receipts),
        )
    assert not destination.exists()


@pytest.mark.parametrize(
    "target", ["first_source", "second_source", "base_csv", "updated_csv", "queue"]
)
@pytest.mark.parametrize("kind", ["outside", "relative", "parent", "symlink", "missing"])
def test_all_source_paths_are_checked_before_any_domain_reader(
    tmp_path, collected_feedback_case, monkeypatch, target, kind
):
    arguments, _ = collected_feedback_case
    load_chem_mcp_server()
    from servers import ml_collected_feedback

    bad = {
        "outside": tmp_path.parent / "outside",
        "relative": Path("relative"),
        "parent": tmp_path / ".." / tmp_path.name,
        "symlink": tmp_path / "alias",
        "missing": tmp_path / "missing",
    }[kind]
    if target.endswith("source"):
        source = arguments["collected_reactions"][0]["energy_receipts"][target == "second_source"][
            "request"
        ]
        if kind == "symlink":
            bad.symlink_to(source["output_directory"], target_is_directory=True)
        source["output_directory"] = str(bad)
    elif target in {"base_csv", "updated_csv"}:
        snapshot = arguments["dataset_update"][
            "base_snapshot" if target == "base_csv" else "updated_snapshot"
        ]
        if kind == "symlink":
            bad.symlink_to(snapshot["source_hashes"][0]["source_path"])
        for record in snapshot["source_hashes"]:
            record["source_path"] = str(bad)
    else:
        if kind == "symlink":
            bad.symlink_to(arguments["queue_database_path"])
        arguments["queue_database_path"] = str(bad)
    monkeypatch.setattr(
        ml_collected_feedback,
        "validate_ml_dataset_update_receipt",
        lambda *a: pytest.fail("dataset read before all paths admitted"),
    )
    monkeypatch.setattr(
        ml_collected_feedback,
        "_validate_collected_reactions",
        lambda *a: pytest.fail("collected file read before all paths admitted"),
    )
    result = _call(tmp_path, arguments)
    assert result["result_status"] == "blocked", result
    assert result["result"]["readback_attempted"] is False


def test_collected_feedback_requires_candidate_participation(tmp_path, collected_feedback_case):
    arguments, _ = collected_feedback_case
    queue = SqliteQueueConsumer(database_path=arguments["queue_database_path"])
    original_id = next(iter(arguments["label_task_bindings"]))
    spec = queue.get_task(original_id).spec.model_dump(mode="python")
    spec.update(task_id="unrelated.candidate", node_id="unrelated.candidate")
    queue.enqueue_task(QueueTaskSpec(**spec))
    queue.mark_dispatched(
        task_id=spec["task_id"], run_id="run.unrelated", runner_profile_ref="runner.fixture"
    )
    queue.update_runner_state(task_id=spec["task_id"], runner_state=RunnerQueueState.RUNNING)
    queue.mark_completed(task_id=spec["task_id"], evidence_refs=("unrelated.output",))
    arguments["label_task_bindings"] = {
        spec["task_id"]: arguments["label_task_bindings"][original_id]
    }
    result = _call(tmp_path, arguments)
    assert result["result_status"] == "blocked", result
    assert "candidate task coverage" in result["result"]["message"]


@pytest.mark.parametrize(
    "outcome", ["missing", "none", "source_hash", "rewrite_source", "rewrite_update"]
)
def test_campaign_requires_trusted_collected_validation_before_queue_read(
    tmp_path, collected_feedback_case, outcome
):
    from chem_compute_campaign import plan_ml_campaign_next_round

    load_chem_mcp_server()
    from servers.ml_collected_feedback import _validate_collected_reactions

    arguments, _ = collected_feedback_case
    kwargs = {k: v for k, v in arguments.items() if k != "queue_database_path"}
    kwargs["collected_reactions"] = tuple(kwargs["collected_reactions"])
    original_hash = sha(arguments)

    def validate(update, sources):
        checked = _validate_collected_reactions(update, sources)
        if outcome == "none":
            return None
        if outcome == "source_hash":
            checked[0]["source_payload_sha256"] = "0" * 64
        elif outcome == "rewrite_source":
            sources[0]["request"]["edge_ref"] = "rewritten"
        elif outcome == "rewrite_update":
            update["updated_snapshot"]["dataset_id"] = "rewritten"
        return checked

    with pytest.raises(ValueError):
        plan_ml_campaign_next_round(
            **kwargs,
            queue_consumer=SimpleNamespace(
                get_task=lambda _: pytest.fail("queue read before valid collected sources")
            ),
            dataset_update_validator=ml.validate_ml_dataset_update_receipt,
            collected_reaction_validator=None if outcome == "missing" else validate,
        )
    assert sha(arguments) == original_hash


def test_source_stdio_discovers_and_recovers_collected_feedback(tmp_path, collected_feedback_case):
    arguments, _ = collected_feedback_case
    process = start_mcp_server(
        "compute",
        env_overrides={
            "CHEM_COMPUTE_PROJECT_ROOT": str(tmp_path),
            "CHEM_COMPUTE_EXECUTION_MODE": "assist",
            "CHEM_COMPUTE_AUTHORITY_DB": "",
            "CHEM_COMPUTE_EVIDENCE_ROOT": "",
            "PYTHONDONTWRITEBYTECODE": "1",
            "TMPDIR": str(tmp_path),
        },
    )
    try:
        initialize_mcp(process)
        listing = call_mcp_tool(process, "chem_compute_list_tools", {"server": "ml-train"}, 2)
        tool = next(
            t for t in listing["tools"] if t["name"] == "ml_train_plan_collected_next_round"
        )
        assert tool["annotations"]["readOnlyHint"] is True
        assert "collected_reactions" in tool["inputSchema"]["required"]
        result = call_mcp_tool(
            process,
            "chem_compute_call_tool",
            {
                "server": "ml-train",
                "tool": tool["name"],
                "arguments": {"project_root": str(tmp_path), **arguments},
            },
            3,
        )
    finally:
        process.terminate()
        process.wait(timeout=15)
    assert result["result_status"] == "ok", result
    assert result["result"]["plan"] == _call(tmp_path, arguments)["result"]["plan"]


def test_direct_controlled_collected_feedback_stops_before_handling(monkeypatch):
    from chem_compute_core.execution_mode import execution_mode_scope

    load_chem_mcp_server()
    from servers import ml_collected_feedback

    monkeypatch.setattr(
        ml_collected_feedback, "resolve_project_root", lambda *a: pytest.fail("request handled")
    )
    with execution_mode_scope("controlled"):
        result = ml_collected_feedback.ml_train_plan_collected_next_round({})
    assert result["blockers"] == ["ml_collected_feedback_daily_mode_required"]


def test_shared_completed_states_can_support_multiple_added_labels(
    tmp_path, collected_feedback_case
):
    arguments, receipts = collected_feedback_case
    first = arguments["collected_reactions"][0]
    request = modeling.ElectrochemicalReactionRequest.model_validate_json(
        json.dumps(first["request"])
    )
    second_request = request.model_copy(
        update={"request_id": "reaction.second", "edge_ref": "edge.second", "ph": 1.0}
    )
    labels = [
        modeling.derive_collected_electrochemical_reaction_label(r, energy_receipts=tuple(receipts))
        for r in (request, second_request)
    ]
    base = ml.DatasetSnapshot.model_validate_json(
        json.dumps(arguments["dataset_update"]["base_snapshot"])
    )
    update = ml.append_electrochemical_labels(
        base,
        new_rows=tuple({**label.as_dataset_row(), "split": "train"} for label in labels),
        dataset_id="dataset.two.labels",
        destination=tmp_path / "two-labels.csv",
        source_refs=tuple(r.binding_id for r in receipts),
    )
    queue = SqliteQueueConsumer(database_path=arguments["queue_database_path"])
    original_task = queue.get_task(receipts[0].request.task_id)

    def make_second_candidate(record):
        payload = original_task.spec.model_dump(mode="json")["task_payload"]
        payload["candidate_ref"] = labels[1].edge_ref
        # Model the pre-marker historical queue shape explicitly. Keeping the
        # new binding-required marker while erasing its binding must be rejected.
        payload["prediction_provenance"].pop("candidate_prediction_binding_required")
        payload["prediction_provenance"].pop("candidate_prediction_binding")
        payload["prediction_provenance_sha256"] = sha(payload["prediction_provenance"])
        record["spec"]["task_payload"] = payload

    _mutate_task(
        arguments["queue_database_path"], receipts[1].request.task_id, make_second_candidate
    )
    arguments.update(
        dataset_update=update.model_dump(mode="json"),
        label_task_bindings={
            r.request.task_id: label.input_sha256 for r, label in zip(receipts, labels, strict=True)
        },
        collected_reactions=[
            first,
            {
                "request": second_request.model_dump(mode="json"),
                "energy_receipts": first["energy_receipts"],
            },
        ],
    )
    response = _call(tmp_path, arguments)
    assert response["result_status"] == "ok", response
    assert len(response["result"]["plan"]["result_bindings"]) == 2
    assert len(response["result"]["queue_observation"]["record_sha256"]) == 2


@pytest.mark.parametrize("suffix", ["-journal", "-wal", "-shm"])
def test_collected_feedback_checks_queue_sidecars_before_readers(
    tmp_path, collected_feedback_case, monkeypatch, suffix
):
    arguments, _ = collected_feedback_case
    Path(arguments["queue_database_path"] + suffix).symlink_to(tmp_path / "external.target")
    load_chem_mcp_server()
    from servers import ml_collected_feedback

    monkeypatch.setattr(
        ml_collected_feedback,
        "validate_ml_dataset_update_receipt",
        lambda *a: pytest.fail("reader called"),
    )
    result = _call(tmp_path, arguments)
    assert result["result_status"] == "blocked", result
    assert result["result"]["readback_attempted"] is False


@pytest.mark.parametrize("name", ["OUTCAR", "vasprun.xml", "CONTCAR", "POSCAR"])
def test_second_state_file_links_rejected_before_first_state_read(
    tmp_path, collected_feedback_case, monkeypatch, name
):
    arguments, receipts = collected_feedback_case
    source = Path(receipts[1].request.output_directory) / name
    # Move only this test-owned fixture, never a workspace or user file.
    saved = source.with_name(name + ".original")
    source.rename(saved)
    source.symlink_to(saved)
    load_chem_mcp_server()
    from servers import ml_collected_feedback

    monkeypatch.setattr(
        ml_collected_feedback,
        "validate_ml_dataset_update_receipt",
        lambda *a: pytest.fail("reader called"),
    )
    result = _call(tmp_path, arguments)
    assert result["result_status"] == "blocked", result
    assert result["result"]["readback_attempted"] is False


def test_collected_artifact_ids_cannot_have_conflicting_origins(tmp_path, collected_feedback_case):
    arguments, receipts = collected_feedback_case
    request = receipts[1].request.model_copy(deep=True)
    artifact = request.artifact_bundle.artifacts[0]
    old_id = artifact.artifact_id
    shared_id = receipts[0].request.file_artifact_ids["OUTCAR"]
    artifact.artifact_id = shared_id
    request.file_artifact_ids["OUTCAR"] = shared_id
    for gate in (request.convergence_gate, request.structure_identity_gate):
        gate.evidence_refs = [
            r
            for r in gate.evidence_refs
            if r != old_id and not r.startswith("vasp.collected-energy-context.")
        ]
        gate.evidence_refs.extend([shared_id, modeling.vasp_collected_energy_review_ref(request)])
    replacement = modeling.bind_vasp_collected_energy_state(request)
    receipts[1] = replacement
    raw = arguments["collected_reactions"][0]
    reaction = modeling.ElectrochemicalReactionRequest.model_validate_json(
        json.dumps(raw["request"])
    )
    reaction = reaction.model_copy(update={"states": tuple(r.state for r in receipts)})
    label = modeling.derive_collected_electrochemical_reaction_label(
        reaction, energy_receipts=tuple(receipts)
    )
    base = ml.DatasetSnapshot.model_validate_json(
        json.dumps(arguments["dataset_update"]["base_snapshot"])
    )
    update = ml.append_electrochemical_labels(
        base,
        new_rows=({**label.as_dataset_row(), "split": "train"},),
        dataset_id="dataset.conflicting.artifacts",
        destination=tmp_path / "conflicting.csv",
        source_refs=tuple(r.binding_id for r in receipts),
    )
    arguments.update(
        dataset_update=update.model_dump(mode="json"),
        label_task_bindings={receipts[0].request.task_id: label.input_sha256},
        collected_reactions=[
            {
                "request": reaction.model_dump(mode="json"),
                "energy_receipts": [r.model_dump(mode="json") for r in receipts],
            }
        ],
    )
    _mutate_task(
        arguments["queue_database_path"],
        replacement.request.task_id,
        lambda p: p.update(
            produced_evidence_refs=list(replacement.request.file_artifact_ids.values())
        ),
    )
    response = _call(tmp_path, arguments)
    assert response["result_status"] == "blocked", response
    assert "conflicting content or origin" in response["result"]["message"]
