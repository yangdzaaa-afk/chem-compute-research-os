"""Synthetic engine export -> CSV -> frozen ML provenance, without execution."""

import csv
import hashlib
import json
from pathlib import Path

import pytest
from chem_compute_vasp.modeling import (
    ElectrochemicalReactionRequest,
    QualifiedEnergyState,
    derive_electrochemical_reaction_label,
)

from chem_compute_ml import (
    DatasetFreezeRequest,
    ElectrochemicalDatasetPolicy,
    FeatureRecipeSpec,
    SplitStrategySpec,
    append_electrochemical_labels,
    freeze_dataset_snapshot,
    validate_ml_dataset_update_receipt,
)


def _row(edge: str = "edge.1") -> dict[str, object]:
    states = tuple(
        QualifiedEnergyState(
            state_ref=f"{edge}.{role}",
            total_energy_ev=energy,
            structure_identity_ref=f"structure.{edge}.{role}",
            energy_source_ref=f"artifact.{edge}.{role}",
            method_profile_ref="method.surface.v1",
            convergence_gate_ref=f"gate.convergence.{edge}.{role}",
            convergence_gate_status="pass",
            structure_identity_gate_ref=f"gate.identity.{edge}.{role}",
            structure_identity_gate_status="pass",
            reference_state_refs=("reference.che.v1",),
        )
        for role, energy in (("reactant", -10.0), ("product", -8.0))
    )
    return {
        **derive_electrochemical_reaction_label(
            ElectrochemicalReactionRequest(
                reservoir_convention={"potential_scale": "RHE", "potential_reference_scale": "RHE"},
                request_id=f"request.{edge}",
                edge_ref=edge,
                stoichiometry={states[0].state_ref: -1.0, states[1].state_ref: 1.0},
                states=states,
                method_profile_ref="method.surface.v1",
                reference_state_refs=("reference.che.v1",),
                potential_reference_ref="reference.rhe.v1",
                ph_reference_ref="reference.ph.v1",
            )
        ).as_dataset_row(),
        "split": "train",
    }


def _request(tmp_path: Path, rows: list[dict[str, object]]) -> DatasetFreezeRequest:
    path = tmp_path / "labels.csv"
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(
            {
                key: json.dumps(value) if isinstance(value, (dict, list)) else value
                for key, value in row.items()
            }
            for row in rows
        )
    sources = tuple(
        f"artifact.{row['reaction_edge_ref']}.{role}"
        for row in rows
        for role in ("reactant", "product")
    )
    return DatasetFreezeRequest(
        dataset_id="dataset.electrochem.fixture",
        source_path=str(path),
        source_refs=sources,
        split_strategy=SplitStrategySpec(
            strategy_id="split.reactions.v1",
            strategy="fixed_column",
            split_column="split",
            method_profile_ref="method.split.v1",
            source_refs=("source.split",),
            group_columns=("reaction_edge_ref",),
        ),
        feature_recipe=FeatureRecipeSpec(
            recipe_id="features.conditions.v1",
            feature_columns=("potential_v", "ph"),
            target_column="reaction_free_energy_ev",
            method_profile_ref="method.features.v1",
            source_refs=("source.features",),
        ),
        electrochemical_policy=ElectrochemicalDatasetPolicy(
            reservoir_convention={"potential_scale": "RHE", "potential_reference_scale": "RHE"},
            method_profile_ref="method.surface.v1",
            reference_state_refs=("reference.che.v1",),
            potential_reference_ref="reference.rhe.v1",
            ph_reference_ref="reference.ph.v1",
        ),
    )


def _label_sha256(row: dict[str, object]) -> str:
    content = {
        name: json.loads(json.dumps(row[name]))
        for name in (
            "derivation_inputs",
            "state_refs",
            "structure_identity_refs",
            "reference_state_refs",
            "evidence_refs",
            "stoichiometry",
        )
    }
    content.update(
        {
            name: float(row[name])
            for name in (
                "potential_v",
                "potential_reference_v",
                "ph",
                "ph_reference",
                "temperature_k",
                "reaction_free_energy_ev",
            )
        }
    )
    content.update(
        {
            name: row[name]
            for name in (
                "dataset_row_contract_version",
                "reaction_edge_ref",
                "method_profile_ref",
                "potential_reference_ref",
                "ph_reference_ref",
                "input_sha256",
                "qualification_ceiling",
            )
        }
    )
    return hashlib.sha256(
        json.dumps(content, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def test_engine_label_rows_freeze_with_auditable_provenance(tmp_path: Path) -> None:
    first, second = _row(), _row("edge.2")
    second["split"] = "test"
    request = _request(tmp_path, [first, second])
    snapshot = freeze_dataset_snapshot(request)
    assert snapshot.row_count == 2
    assert snapshot.electrochemical_policy == request.electrochemical_policy
    assert len(snapshot.label_provenance) == 2
    binding = snapshot.label_provenance[0]
    assert binding.input_sha256 == first["input_sha256"]
    assert binding.reaction_edge_ref == "edge.1"
    assert binding.structure_identity_refs == (
        "structure.edge.1.product",
        "structure.edge.1.reactant",
    )
    assert binding.energy_source_refs == ("artifact.edge.1.product", "artifact.edge.1.reactant")
    assert "gate.identity.edge.1.product" in binding.evidence_refs
    assert snapshot.qualification_ceiling == "fixture_validated_only"
    assert snapshot.side_effect_level == "P0"


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("reference_state_refs", ["reference.other"], "reference"),
        ("method_profile_ref", "method.other", "method_profile"),
        ("evidence_refs", [], "evidence"),
        ("structure_identity_refs", ["structure.other"], "structure"),
        ("input_sha256", "0" * 64, "input_sha256"),
        ("reaction_edge_ref", "edge.other", "reaction_edge_ref"),
        ("potential_reference_ref", "reference.she.v1", "potential_reference"),
        ("reaction_free_energy_ev", float("nan"), "finite"),
        ("reaction_free_energy_ev", 99.0, "derivation inputs"),
        ("label_sha256", "0" * 64, "label_sha256"),
    ],
)
def test_freeze_rejects_label_drift(
    tmp_path: Path, field: str, value: object, message: str
) -> None:
    row = _row()
    row[field] = value
    with pytest.raises(ValueError, match=message):
        freeze_dataset_snapshot(_request(tmp_path, [row]))


def test_freeze_rejects_replaced_target_when_row_digest_is_recomputed(tmp_path: Path) -> None:
    row = _row()
    row["reaction_free_energy_ev"] = float(row["reaction_free_energy_ev"]) + 1.0
    row["label_sha256"] = _label_sha256(row)

    with pytest.raises(ValueError, match="reaction_free_energy_ev differs from derivation inputs"):
        freeze_dataset_snapshot(_request(tmp_path, [row]))


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("convergence_gate_status", "blocked", "passing"),
        ("structure_identity_gate_status", "fail", "passing"),
        ("structure_identity_ref", "", "structure"),
        ("energy_source_ref", "artifact.unbound", "source"),
        ("method_profile_ref", "method.other", "method_profile"),
        ("reference_state_refs", ["reference.other"], "reference"),
    ],
)
def test_freeze_rechecks_state_provenance_even_with_updated_input_hash(
    tmp_path: Path,
    field: str,
    value: object,
    message: str,
) -> None:
    row = _row()
    inputs = row["derivation_inputs"]
    inputs["states"][0][field] = value
    row["input_sha256"] = hashlib.sha256(
        json.dumps(inputs, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    with pytest.raises(ValueError, match=message):
        freeze_dataset_snapshot(_request(tmp_path, [row]))


def test_electrochemical_target_requires_policy_sources_and_reaction_group(tmp_path: Path) -> None:
    request = _request(tmp_path, [_row()])
    for updates, message in [
        ({"electrochemical_policy": None}, "policy"),
        ({"source_refs": ("source.unrelated",)}, "source"),
        (
            {"split_strategy": request.split_strategy.model_copy(update={"group_columns": ()})},
            "group",
        ),
    ]:
        with pytest.raises(ValueError, match=message):
            freeze_dataset_snapshot(request.model_copy(update=updates))


def test_label_metadata_cannot_be_used_as_features(tmp_path: Path) -> None:
    request = _request(tmp_path, [_row()])
    request = request.model_copy(
        update={
            "feature_recipe": request.feature_recipe.model_copy(
                update={"feature_columns": ("input_sha256",)}
            )
        }
    )
    with pytest.raises(ValueError, match="metadata"):
        freeze_dataset_snapshot(request)


def test_append_labels_preserves_base_and_rejects_invalid_or_existing_destination(
    tmp_path: Path,
) -> None:
    base = freeze_dataset_snapshot(_request(tmp_path, [_row()]))
    before = Path(base.source_hashes[0].source_path).read_bytes()
    new_path = tmp_path / "next.csv"
    update = append_electrochemical_labels(
        base,
        new_rows=(_row("edge.2"),),
        dataset_id="dataset.next",
        destination=new_path,
        source_refs=("artifact.edge.2.reactant", "artifact.edge.2.product"),
    )
    assert update.updated_snapshot.row_count == 2
    assert update.base_snapshot == base
    assert update.added_label_input_sha256 == (_row("edge.2")["input_sha256"],)
    assert Path(base.source_hashes[0].source_path).read_bytes() == before
    assert update.updated_snapshot.label_provenance[0] == base.label_provenance[0]
    with pytest.raises(FileExistsError):
        append_electrochemical_labels(
            base,
            new_rows=(_row("edge.2"),),
            dataset_id="dataset.next",
            destination=new_path,
            source_refs=("artifact.edge.2.reactant", "artifact.edge.2.product"),
        )
    bad = _row("edge.3")
    bad["evidence_refs"] = []
    invalid_path = tmp_path / "invalid.csv"
    with pytest.raises(ValueError, match="evidence"):
        append_electrochemical_labels(
            base,
            new_rows=(bad,),
            dataset_id="dataset.bad",
            destination=invalid_path,
            source_refs=(),
        )
    assert not invalid_path.exists()


@pytest.mark.parametrize(
    "failure",
    [
        "none",
        "incomplete",
        "evidence",
        "candidate",
        "lineage",
        "receipt",
        "coverage",
        "file",
        "metadata",
        "split_metadata",
        "source_ref_loss",
        "duplicate_added",
    ],
)
def test_completed_candidate_feedback_is_bound_and_fail_closed(
    tmp_path: Path, failure: str
) -> None:
    from chem_compute_core.durable_state import durable_state_payload_sha256

    from chem_compute_campaign import (
        bind_ml_campaign_proposal_to_queue,
        plan_ml_campaign_next_round,
    )
    from chem_compute_core import DomainRef, RunnerQueueState, SqliteQueueConsumer

    base = freeze_dataset_snapshot(_request(tmp_path, [_row()]))
    update = append_electrochemical_labels(
        base,
        new_rows=(_row("edge.2"),),
        dataset_id="dataset.next",
        destination=tmp_path / "next.csv",
        source_refs=("artifact.edge.2.reactant", "artifact.edge.2.product"),
    )
    provenance = {
        "contract_version": "chem_compute_ml.prediction_provenance.v1",
        "dataset_ref": base.dataset_id,
        "dataset_content_hash": base.content_hash,
        "feature_recipe_ref": base.feature_recipe.recipe_id,
        "dataset_validation_sha256": durable_state_payload_sha256(base.model_dump(mode="json")),
        "split_strategy_ref": base.split_strategy.strategy_id,
        "group_columns": list(base.group_columns),
        "model_artifact_ref": "artifact.fixture.model-preview",
        "model_family": "fixture-model",
        "model_output_contract_ref": "model.output.fixture",
        "training_profile_ref": "training.profile.fixture",
        "training_preview_ref": "training.preview",
        "training_determinism_key": "a" * 64,
        "training_evidence_ref": "evidence.training.fixture",
        "benchmark_id": "benchmark.fixture",
        "benchmark_payload_sha256": "b" * 64,
        "candidate_pool_ref": "pool.fixture",
        "source_refs": ["source.fixture"],
    }
    proposal = {
        "proposal_id": "proposal.1",
        "campaign_task_ref": "task.1",
        "candidate_ref": "edge.2",
        "rank": 1,
        "selection_score": 0.9,
        "uncertainty": 0.2,
        "selection_criterion_ref": "criterion.fixture",
        "selection_rationale": "synthetic fixture",
        "evidence_refs": ["evidence.prediction"],
        "prediction_provenance": provenance,
        "prediction_provenance_sha256": durable_state_payload_sha256(provenance),
    }
    if failure == "candidate":
        proposal["candidate_ref"] = "candidate.wrong"
    elif failure == "metadata":
        proposal["candidate_ref"] = "edge.forged"
    if failure == "lineage":
        provenance["dataset_ref"] = "dataset.wrong"
        proposal["prediction_provenance_sha256"] = durable_state_payload_sha256(provenance)
    queue_path = tmp_path / "feedback.sqlite"
    queue = SqliteQueueConsumer(database_path=queue_path, skip_authorization=True)
    task = bind_ml_campaign_proposal_to_queue(
        proposal=proposal,
        campaign_id="campaign.fixture",
        graph_id="graph.fixture",
        queue_consumer=queue,
        authorization_ref=DomainRef(ref_type="authorization", ref_id="auth.fixture"),
        decision_package_ref=DomainRef(ref_type="research_decision", ref_id="decision.fixture"),
        engine_family="vasp",
        runner_profile_ref="runner.fixture",
    )
    if failure != "incomplete":
        queue.mark_dispatched(
            task_id=task.spec.task_id, run_id="run.fixture", runner_profile_ref="runner.fixture"
        )
        queue.update_runner_state(task_id=task.spec.task_id, runner_state=RunnerQueueState.RUNNING)
        queue.mark_completed(
            task_id=task.spec.task_id,
            evidence_refs=(
                ("artifact.wrong",)
                if failure == "evidence"
                else ("artifact.edge.2.product", "artifact.edge.2.reactant")
            ),
        )
    from chem_compute_ml import MlDatasetUpdateReceipt

    restored = MlDatasetUpdateReceipt.model_validate_json(update.model_dump_json())
    bindings = {task.spec.task_id: update.added_label_input_sha256[0]}
    if failure == "receipt":
        restored = restored.model_copy(update={"update_sha256": "0" * 64})
    elif failure == "coverage":
        bindings = {}
    elif failure == "file":
        (tmp_path / "next.csv").write_text("corrupt data", encoding="utf-8")
    elif failure in {"metadata", "split_metadata", "source_ref_loss", "duplicate_added"}:
        payload = update.model_dump(mode="json")
        if failure == "metadata":
            payload["updated_snapshot"]["label_provenance"][1]["reaction_edge_ref"] = "edge.forged"
        elif failure == "split_metadata":
            payload["updated_snapshot"]["split_refs"][0]["row_count"] = 99
        elif failure == "source_ref_loss":
            payload["updated_snapshot"]["source_refs"] = [
                "artifact.edge.2.reactant",
                "artifact.edge.2.product",
            ]
        else:
            payload["added_label_input_sha256"] *= 2
        payload["update_sha256"] = durable_state_payload_sha256(
            {k: v for k, v in payload.items() if k != "update_sha256"}
        )
        restored = payload

    def plan() -> object:
        return plan_ml_campaign_next_round(
            round_id="round.2",
            campaign_id="campaign.fixture",
            graph_id="graph.fixture",
            queue_consumer=SqliteQueueConsumer(database_path=queue_path, skip_authorization=True),
            dataset_update=restored,
            label_task_bindings=bindings,
            dataset_update_validator=validate_ml_dataset_update_receipt,
        )

    if failure == "none":
        first = plan()
        assert first == plan()
        assert first.dataset_ref == update.updated_snapshot.dataset_id
        assert first.dataset_content_hash == update.updated_snapshot.content_hash
        assert first.result_bindings[0]["run_id"] == "run.fixture"
        assert first.result_bindings[0]["label_input_sha256"] == update.added_label_input_sha256[0]
        assert first.training_performed is False
        assert first.runner_dispatch_permitted is False
    else:
        with pytest.raises(
            ValueError,
            match=r"completed|evidence|candidate|lineage|hash|cover|drift|unique|source refs|CSV header",
        ):
            plan()


@pytest.mark.parametrize("representation", ["model", "json", "copied_drift"])
def test_dataset_update_revalidation_reads_both_actual_csvs_without_writes(
    tmp_path: Path, representation: str
) -> None:
    base = freeze_dataset_snapshot(_request(tmp_path, [_row()]))
    update = append_electrochemical_labels(
        base,
        new_rows=(_row("edge.2"),),
        dataset_id="dataset.next",
        destination=tmp_path / "next.csv",
        source_refs=("artifact.edge.2.reactant", "artifact.edge.2.product"),
    )
    before = {path.name: path.read_bytes() for path in tmp_path.iterdir()}
    value = update if representation == "model" else json.loads(update.model_dump_json())
    if representation == "copied_drift":
        changed = update.updated_snapshot.label_provenance[1].model_copy(
            update={"reaction_edge_ref": "edge.forged"}
        )
        altered = update.updated_snapshot.model_copy(
            update={"label_provenance": (update.updated_snapshot.label_provenance[0], changed)}
        )
        copied = update.model_copy(update={"updated_snapshot": altered})
        from chem_compute_core.durable_state import durable_state_payload_sha256

        value = copied.model_copy(
            update={
                "update_sha256": durable_state_payload_sha256(
                    copied.model_dump(mode="json", exclude={"update_sha256"})
                )
            }
        )
        with pytest.raises(ValueError, match="drift"):
            validate_ml_dataset_update_receipt(value)
    else:
        assert validate_ml_dataset_update_receipt(value) == update
    assert {path.name: path.read_bytes() for path in tmp_path.iterdir()} == before


@pytest.mark.parametrize("which", ["base_snapshot", "updated_snapshot"])
def test_dataset_update_revalidation_rejects_parent_or_child_file_drift(
    tmp_path: Path, which: str
) -> None:
    base = freeze_dataset_snapshot(_request(tmp_path, [_row()]))
    update = append_electrochemical_labels(
        base,
        new_rows=(_row("edge.2"),),
        dataset_id="dataset.next",
        destination=tmp_path / "next.csv",
        source_refs=("artifact.edge.2.reactant", "artifact.edge.2.product"),
    )
    source = Path(getattr(update, which).source_hashes[0].source_path)
    source.write_bytes(source.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="drift"):
        validate_ml_dataset_update_receipt(update)
