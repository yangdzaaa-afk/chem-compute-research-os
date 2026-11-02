from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from typing import Any

import pytest
from chem_compute_core.authorization import (
    AuthorizationEvidenceReceiptModel,
    AuthorizationTicketModel,
    SideEffectLevel,
    evaluate_authorization_ticket_for_side_effect,
)
from chem_compute_core.contracts import (
    DomainRef,
    FailureRecord,
    GateStatus,
    ScientificDecisionBinding,
    ScientificDecisionConsumption,
    ScientificDecisionContext,
    scientific_decision_content_sha256,
)
from chem_compute_core.file_output import PinnedOutputDirectory
from chem_compute_ml.input_objects import compiled_ml_input_bytes
from pydantic import ValidationError

import chem_compute_core as core
import chem_compute_ml as ml


def _resolved_decision_binding(**fields: Any) -> ScientificDecisionBinding:
    fields["content_sha256"] = scientific_decision_content_sha256(
        fields["decision_kind"],
        fields["decision_ref"],
        fields["version"],
        fields["payload"],
    )
    return ScientificDecisionBinding(**fields)


DATASET_FIXTURE_PATH = (
    Path(__file__).resolve().parents[3] / "fixtures" / "ml" / "minimal_dataset_snapshot.csv"
)
BENCHMARK_FIXTURE_PATH = Path(__file__).parent / "fixtures" / "ml_screening_metrics.json"
FINAL_INPUT_APPROVAL_FIXTURE_PATH = (
    Path(__file__).resolve().parents[3]
    / "fixtures"
    / "core"
    / "final_input_approval_complete_request.json"
)


def _benchmark_payload() -> dict[str, Any]:
    return json.loads(BENCHMARK_FIXTURE_PATH.read_text(encoding="utf-8"))


def _dataset_snapshot() -> ml.DatasetSnapshot:
    return ml.freeze_dataset_snapshot(
        ml.DatasetFreezeRequest(
            dataset_id="dataset.ml.screen.fixture",
            source_path=str(DATASET_FIXTURE_PATH),
            source_refs=("source.ml.fixture",),
            split_strategy=ml.SplitStrategySpec(
                strategy_id="split.ml.screen.fixture.fixed.v1",
                strategy="fixed_column",
                split_column="split",
                method_profile_ref="method.ml.split.fixed_column.fixture.v1",
                source_refs=("source.ml.fixture",),
            ),
            feature_recipe=ml.FeatureRecipeSpec(
                recipe_id="feature.ml.screen.fixture.scalar.v1",
                feature_columns=("feature",),
                target_column="target",
                method_profile_ref="method.ml.feature.scalar.fixture.v1",
                source_refs=("source.ml.fixture",),
            ),
        )
    )


def _grouped_input(tmp_path: Path) -> ml.MlInputObjectPreview:
    path = tmp_path / "grouped.csv"
    path.write_bytes(DATASET_FIXTURE_PATH.read_bytes())
    old = _dataset_snapshot()
    snapshot = ml.freeze_dataset_snapshot(
        ml.DatasetFreezeRequest(
            dataset_id=old.dataset_id,
            source_path=str(path),
            source_refs=old.source_refs,
            feature_recipe=old.feature_recipe,
            split_strategy=old.split_strategy.model_copy(update={"group_columns": ("sample_id",)}),
        )
    )
    return _decision_bound_input_preview(dataset_snapshot=snapshot)


def test_training_preview_consumes_groups_and_content_binding(tmp_path: Path) -> None:
    input_preview = _grouped_input(tmp_path)
    preview = _training_preview(input_preview)
    assert preview.group_columns == ("sample_id",)
    assert preview.dataset_content_hash == input_preview.dataset_snapshot.content_hash
    assert preview.feature_recipe_ref == input_preview.dataset_snapshot.feature_recipe.recipe_id
    assert preview.split_strategy_ref == input_preview.dataset_snapshot.split_strategy.strategy_id
    assert len(preview.dataset_validation_sha256) == 64
    assert preview.training_run_permitted is False
    assert preview.determinism_key == _training_preview(input_preview).determinism_key


@pytest.mark.parametrize("drift", ["file", "groups", "split", "recipe"])
def test_training_preview_rejects_post_freeze_drift(tmp_path: Path, drift: str) -> None:
    input_preview = _grouped_input(tmp_path)
    snapshot = input_preview.dataset_snapshot
    if drift == "file":
        path = Path(snapshot.source_hashes[0].source_path)
        path.write_text(path.read_text().replace("sample-003", "sample-001"))
    elif drift == "groups":
        input_preview = input_preview.model_copy(
            update={"dataset_snapshot": snapshot.model_copy(update={"group_columns": ()})}
        )
    elif drift == "split":
        spec = dict(input_preview.split_spec)
        spec.pop("group_columns")
        input_preview = input_preview.model_copy(update={"split_spec": spec})
    else:
        input_preview = input_preview.model_copy(
            update={
                "dataset_snapshot": snapshot.model_copy(
                    update={
                        "feature_recipe": snapshot.feature_recipe.model_copy(
                            update={"recipe_id": "recipe.other"}
                        )
                    }
                )
            }
        )
    with pytest.raises(ValueError, match=r"split_leakage|snapshot|split_spec"):
        _training_preview(input_preview)


def _bridge_request(**updates: Any) -> ml.MlActiveLearningBridgeRequest:
    values = dict(
        request_id="ml-active.bound.fixture",
        training_preview=_training_preview(),
        candidate_pool_ref="pool.fixture",
        benchmark_payload=_benchmark_payload(),
        acquisition_function="expected_improvement",
        selection_criteria=_selection_criteria(),
        top_k=2,
        source_refs=["source.fixture.predictions"],
    )
    values.update(updates)
    return ml.MlActiveLearningBridgeRequest(**values)


def test_ranking_uses_configured_score_column_and_preserves_lineage() -> None:
    payload = _benchmark_payload()
    for index, item in enumerate(payload["candidate_scores"]):
        item["acquisition_score"] = float(index)
    criterion = _selection_criteria()[0].model_copy(update={"score_field": "acquisition_score"})
    request = _bridge_request(benchmark_payload=payload, selection_criteria=(criterion,))
    bridge = ml.build_ml_active_learning_bridge(request)
    assert bridge.ranked_candidate_refs == ["candidate.cat-003", "candidate.cat-002"]
    provenance = bridge.campaign_task_proposals[0].prediction_provenance
    assert provenance.dataset_ref == request.training_preview.dataset_ref
    assert provenance.dataset_content_hash == request.training_preview.dataset_content_hash
    assert provenance.feature_recipe_ref == request.training_preview.feature_recipe_ref
    assert (
        provenance.model_artifact_ref
        == request.training_preview.model_output_contract.model_artifact_ref
    )
    assert provenance.training_determinism_key == request.training_preview.determinism_key
    assert len(provenance.benchmark_payload_sha256) == 64
    assert "source.fixture.predictions" in provenance.source_refs


def test_ranking_ties_are_stable_across_candidate_input_order() -> None:
    payload = _benchmark_payload()
    for item in payload["candidate_scores"]:
        item["score"] = 0.5
    first = ml.build_ml_active_learning_bridge(_bridge_request(benchmark_payload=payload))
    payload["candidate_scores"].reverse()
    second = ml.build_ml_active_learning_bridge(_bridge_request(benchmark_payload=payload))
    assert (
        first.ranked_candidate_refs
        == second.ranked_candidate_refs
        == ["candidate.cat-001", "candidate.cat-002"]
    )


def test_ranking_snapshot_reuses_archive_payload_and_json_round_trip() -> None:
    request = _bridge_request()
    snapshot = ml.build_ml_ranking_snapshot(request)
    assert set(snapshot.model_dump(mode="json")) == {"request", "bridge"}
    assert snapshot.bridge == ml.build_ml_active_learning_bridge(request)
    assert ml.MlRankingSnapshot.model_validate_json(snapshot.model_dump_json()) == snapshot


@pytest.mark.parametrize("corruption", ["rank", "provenance", "request"])
def test_ranking_snapshot_rederives_and_rejects_payload_drift(corruption: str) -> None:
    snapshot = ml.build_ml_ranking_snapshot(_bridge_request()).model_dump(mode="json")
    if corruption == "rank":
        snapshot["bridge"]["ranked_candidate_refs"].reverse()
    elif corruption == "provenance":
        snapshot["bridge"]["source_refs"] = ["source.wrong"]
    else:
        snapshot["request"]["candidate_pool_ref"] = "pool.wrong"
    with pytest.raises(ValueError, match="derived content drift"):
        ml.MlRankingSnapshot.model_validate_json(json.dumps(snapshot))


def test_ranking_archive_read_does_not_require_the_old_dataset_path(tmp_path: Path) -> None:
    from datetime import UTC, datetime

    from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore

    preview = _grouped_input(tmp_path)
    request = _bridge_request(training_preview=_training_preview(preview))
    path = tmp_path / "recover.sqlite"
    saved = ml.persist_ml_active_learning_bridge(
        request,
        state_store=SqliteDurableStateStore(database_path=path),
        recorded_at=datetime.now(UTC),
    )
    Path(preview.dataset_snapshot.source_hashes[0].source_path).unlink()
    assert (
        ml.read_ml_active_learning_bridge(
            request.request_id, state_store=SqliteDurableStateStore(database_path=path)
        )
        == saved
    )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("score", float("nan")),
        ("score", float("inf")),
        ("uncertainty", -1.0),
        ("uncertainty", float("nan")),
        ("candidate_ref", "candidate.cat-002"),
    ],
)
def test_ranking_rejects_ambiguous_or_invalid_candidate_values(field: str, value: Any) -> None:
    payload = _benchmark_payload()
    payload["candidate_scores"][0][field] = value
    with pytest.raises(ValueError, match="candidate"):
        ml.build_ml_active_learning_bridge(_bridge_request(benchmark_payload=payload))


def test_ranking_archive_recovers_without_refitting_and_preserves_queue_binding(
    tmp_path: Path,
) -> None:
    from datetime import UTC, datetime

    from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore

    from chem_compute_campaign import bind_ml_campaign_proposal_to_queue
    from chem_compute_core import SqliteQueueConsumer

    path = tmp_path / "rankings.sqlite"
    request = _bridge_request()
    bridge = ml.persist_ml_active_learning_bridge(
        request,
        state_store=SqliteDurableStateStore(database_path=path),
        recorded_at=datetime.now(UTC),
    )
    restarted = SqliteDurableStateStore(database_path=path)
    restored = ml.read_ml_active_learning_bridge(request.request_id, state_store=restarted)
    assert restored == bridge
    assert (
        ml.persist_ml_active_learning_bridge(
            request,
            state_store=restarted,
            recorded_at=datetime.now(UTC),
        )
        == bridge
    )
    proposal = restored.campaign_task_proposals[0]
    queued = bind_ml_campaign_proposal_to_queue(
        proposal=proposal,
        campaign_id="campaign.fixture",
        graph_id="graph.fixture",
        queue_consumer=SqliteQueueConsumer(
            database_path=tmp_path / "queue.sqlite", skip_authorization=True
        ),
        authorization_ref=DomainRef(ref_type="authorization", ref_id="auth.fixture"),
        decision_package_ref=DomainRef(ref_type="research_decision", ref_id="decision.fixture"),
        engine_family="vasp",
        runner_profile_ref="runner.fixture",
    )
    assert queued.spec.task_payload[
        "prediction_provenance"
    ] == proposal.prediction_provenance.model_dump(mode="json")
    assert (
        queued.spec.task_payload["prediction_provenance_sha256"]
        == proposal.prediction_provenance_sha256
    )
    assert (
        SqliteQueueConsumer(database_path=tmp_path / "queue.sqlite", skip_authorization=True)
        .get_task(queued.spec.task_id)
        .spec
        == queued.spec
    )
    assert restored.registry_promotion_permitted is False


@pytest.mark.parametrize("corruption", ["hash", "schema", "derived"])
def test_ranking_archive_rejects_same_id_drift_and_corruption(
    tmp_path: Path, corruption: str
) -> None:
    import sqlite3
    from datetime import UTC, datetime

    from chem_compute_core.durable_state import durable_state_payload_sha256
    from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore

    path = tmp_path / "rankings.sqlite"
    store = SqliteDurableStateStore(database_path=path)
    request = _bridge_request()
    ml.persist_ml_active_learning_bridge(request, state_store=store, recorded_at=datetime.now(UTC))
    with pytest.raises(ValueError, match="drift"):
        ml.persist_ml_active_learning_bridge(
            request.model_copy(update={"top_k": 1}),
            state_store=store,
            recorded_at=datetime.now(UTC),
        )
    with sqlite3.connect(path) as connection:
        if corruption == "hash":
            connection.execute("update durable_state_records set payload_json = '{}' ")
        elif corruption == "schema":
            connection.execute("update durable_state_records set schema_ref = 'schema.wrong' ")
        else:
            content = json.loads(
                connection.execute("select payload_json from durable_state_records").fetchone()[0]
            )
            content["bridge"]["ranked_candidate_refs"] = ["candidate.wrong"]
            connection.execute(
                "update durable_state_records set payload_json = ?, payload_sha256 = ?",
                (json.dumps(content), durable_state_payload_sha256(content)),
            )
    with pytest.raises(ValueError, match=r"hash|integrity|schema|drift"):
        ml.read_ml_active_learning_bridge(request.request_id, state_store=store)


def _input_preview() -> ml.MlInputObjectPreview:
    return _decision_bound_input_preview(request_id="ml-input.screen.fixture")


def _decision_bound_input_preview(
    *,
    request_id: str = "ml-input.manifest.fixture",
    benchmark_suite_ref: str = "benchmark-suite.ml.fixture",
    authoritative_benchmark_suite_ref: str = "benchmark-suite.ml.fixture",
    modeling_data_model: dict[str, object] | None = None,
    method_profile_ref: str = "ml.fixture.active-learning.v1@1.0.0",
    parameter_value_overrides: dict[str, object] | None = None,
    dataset_snapshot: ml.DatasetSnapshot | None = None,
) -> ml.MlInputObjectPreview:
    dataset_snapshot = dataset_snapshot or _dataset_snapshot()
    target_spec = {
        "column": "target",
        "unit": "eV",
        "optimization_direction": "minimize",
    }
    feature_spec = {"feature_family": "scalar_fixture", "columns": ["feature"]}
    split_spec = {
        "strategy": dataset_snapshot.split_strategy.strategy,
        "split_column": dataset_snapshot.split_strategy.split_column,
        "method_profile_ref": dataset_snapshot.split_strategy.method_profile_ref,
        "seed": dataset_snapshot.split_strategy.seed,
        "split_refs": dataset_snapshot.split_ref_map,
    }
    if dataset_snapshot.group_columns:
        split_spec["group_columns"] = list(dataset_snapshot.group_columns)
    parameter_values: dict[str, object] = {
        "parameter.ml.dataset": {
            "dataset_ref": dataset_snapshot.dataset_id,
            "content_hash": dataset_snapshot.content_hash,
        },
        "parameter.ml.features": {
            "target_spec": target_spec,
            "feature_spec": feature_spec,
        },
        "parameter.ml.split": {
            "split_strategy_ref": dataset_snapshot.split_strategy.strategy_id,
            **split_spec,
        },
        "ml.benchmark_suite_ref": authoritative_benchmark_suite_ref,
    }
    parameter_values.update(parameter_value_overrides or {})
    parameter_payload = {
        "parameter_decision_set_id": "parameter-decision-set.ml.screen.fixture",
        "selected_workflow_ref": "workflow.ml.screen.fixture",
        "domain": "ml",
        "parameter_values": parameter_values,
    }
    modeling_payload = {
        "modeling_decision_id": "modeling-decision.ml.screen.fixture",
        "selected_workflow_ref": "workflow.ml.screen.fixture",
        "ml_data_model": modeling_data_model
        or {
            "dataset_ref": dataset_snapshot.dataset_id,
            "feature_recipe_ref": dataset_snapshot.feature_recipe.recipe_id,
            "split_strategy_ref": dataset_snapshot.split_strategy.strategy_id,
        },
    }
    context = ScientificDecisionContext(
        research_decision_package_ref="rdp.ml.screen.fixture",
        research_decision_package_version=1,
        research_decision_package_sha256=scientific_decision_content_sha256(
            "research_decision_package",
            "rdp.ml.screen.fixture",
            1,
            {
                "research_decision_package_id": "rdp.ml.screen.fixture",
                "method_decision_ref": "method-decision.ml.screen.fixture",
                "modeling_decision_ref": "modeling-decision.ml.screen.fixture",
                "parameter_decision_set_refs": ["parameter-decision-set.ml.screen.fixture"],
            },
        ),
        method_decision_ref="method-decision.ml.screen.fixture",
        method_decision_version=1,
        method_decision_sha256=scientific_decision_content_sha256(
            "method_decision",
            "method-decision.ml.screen.fixture",
            1,
            {
                "method_decision_id": "method-decision.ml.screen.fixture",
                "selected_workflow_ref": "workflow.ml.screen.fixture",
                "method_profile_ref": "ml.fixture.active-learning.v1@1.0.0",
            },
        ),
        modeling_decision_ref="modeling-decision.ml.screen.fixture",
        modeling_decision_version=1,
        modeling_decision_sha256=scientific_decision_content_sha256(
            "modeling_decision",
            "modeling-decision.ml.screen.fixture",
            1,
            modeling_payload,
        ),
        parameter_decision_set_refs=("parameter-decision-set.ml.screen.fixture",),
        parameter_decision_set_versions=(1,),
        parameter_decision_set_sha256=(
            scientific_decision_content_sha256(
                "parameter_decision_set",
                "parameter-decision-set.ml.screen.fixture",
                1,
                parameter_payload,
            ),
        ),
        task_graph_ref="task-graph.ml.fixture",
        task_center_admission_ref="admission.ml.fixture",
        state_center_snapshot_ref="research_task_authority:admission.ml.fixture:r1",
        state_center_snapshot_sha256="e" * 64,
        decision_consumption=ScientificDecisionConsumption.issue(
            research_decision_package=_resolved_decision_binding(
                decision_kind="research_decision_package",
                decision_ref="rdp.ml.screen.fixture",
                version=1,
                content_sha256="a" * 64,
                payload={
                    "research_decision_package_id": "rdp.ml.screen.fixture",
                    "method_decision_ref": "method-decision.ml.screen.fixture",
                    "modeling_decision_ref": "modeling-decision.ml.screen.fixture",
                    "parameter_decision_set_refs": ["parameter-decision-set.ml.screen.fixture"],
                },
            ),
            method_decision=_resolved_decision_binding(
                decision_kind="method_decision",
                decision_ref="method-decision.ml.screen.fixture",
                version=1,
                content_sha256="b" * 64,
                payload={
                    "method_decision_id": "method-decision.ml.screen.fixture",
                    "selected_workflow_ref": "workflow.ml.screen.fixture",
                    "method_profile_ref": "ml.fixture.active-learning.v1@1.0.0",
                },
            ),
            modeling_decision=_resolved_decision_binding(
                decision_kind="modeling_decision",
                decision_ref="modeling-decision.ml.screen.fixture",
                version=1,
                content_sha256="c" * 64,
                payload=modeling_payload,
            ),
            parameter_decision_sets=(
                _resolved_decision_binding(
                    decision_kind="parameter_decision_set",
                    decision_ref="parameter-decision-set.ml.screen.fixture",
                    version=1,
                    content_sha256="d" * 64,
                    payload=parameter_payload,
                ),
            ),
        ),
    )
    return ml.prepare_ml_input_object_preview(
        ml.MlInputObjectPreviewRequest(
            request_id=request_id,
            research_decision_package_ref="rdp.ml.screen.fixture",
            research_question_ref="rq.ml.screen.fixture",
            task_graph_ref="task-graph.ml.fixture",
            task_family_decision="active_learning",
            canonical_object_ref=DomainRef(
                ref_id="canonical-structure.ml.screen.fixture",
                ref_type="canonical_structure",
            ),
            coordinate_set_ref=DomainRef(
                ref_id="coordinates.ml.screen.fixture",
                ref_type="coordinate_set",
            ),
            method_decision_ref="method-decision.ml.screen.fixture",
            modeling_decision_ref="modeling-decision.ml.screen.fixture",
            parameter_decision_set_refs=["parameter-decision-set.ml.screen.fixture"],
            method_profile_ref=method_profile_ref,
            method_profile_sha256="a" * 64,
            dataset_snapshot=dataset_snapshot,
            target_spec=target_spec,
            feature_spec=feature_spec,
            split_spec=split_spec,
            benchmark_suite_ref=benchmark_suite_ref,
            source_refs=["source.ml.fixture"],
            decision_context=context,
        )
    )


def _final_input_approval(
    preview: ml.MlInputObjectPreview,
) -> core.FinalInputApprovalDecision:
    payload = json.loads(FINAL_INPUT_APPROVAL_FIXTURE_PATH.read_text(encoding="utf-8"))
    payload["engine_family"] = "ml"
    payload["input_candidate_ref"] = {
        "ref_id": preview.preview_id,
        "ref_type": "ml_input_object_preview",
    }
    if preview.decision_bound_input_manifest is not None:
        payload["input_candidate_sha256"] = preview.decision_bound_input_manifest.candidate_sha256
        payload["compiled_input_manifest"] = preview.decision_bound_input_manifest.model_dump(
            mode="json"
        )
    else:
        payload["input_candidate_sha256"] = core.final_input_candidate_sha256(preview)
    old_canonical_ref = payload["canonical_object_ref"]["ref_id"]
    old_coordinate_ref = payload["coordinate_set_ref"]["ref_id"]
    payload["canonical_object_ref"] = preview.canonical_object_ref.model_dump(mode="json")
    payload["coordinate_set_ref"] = preview.coordinate_set_ref.model_dump(mode="json")
    payload["research_decision_package_ref"]["ref_id"] = preview.research_decision_package_ref
    payload["method_decision_ref"]["ref_id"] = preview.method_decision_ref
    payload["modeling_decision_ref"] = {
        "ref_id": preview.modeling_decision_ref,
        "ref_type": "modeling_decision",
    }
    payload["parameter_decision_set_refs"] = [
        {"ref_id": ref, "ref_type": "parameter_decision_set"}
        for ref in preview.parameter_decision_set_refs
    ]
    payload["method_profile_ref"]["ref_id"] = preview.method_profile_ref
    payload["method_profile_engine_family"] = preview.method_profile_engine_family.value
    payload["method_profile_sha256"] = preview.method_profile_sha256
    for gate in payload["structure_gates"]:
        gate["evidence_refs"] = [
            preview.canonical_object_ref.ref_id
            if ref == old_canonical_ref
            else preview.coordinate_set_ref.ref_id
            if ref == old_coordinate_ref
            else ref
            for ref in gate["evidence_refs"]
        ]
    payload["structure_gates"][-1]["evidence_refs"] = [
        f"method_profile:{preview.method_profile_ref}",
        f"method_profile_engine_family:{preview.method_profile_engine_family.value}",
        f"method_profile_sha256:{preview.method_profile_sha256}",
    ]
    request = core.FinalInputApprovalRequest.model_validate(payload)
    return core.evaluate_final_input_approval(request)


def _training_preview(
    input_preview: ml.MlInputObjectPreview | None = None,
    **training_updates: Any,
) -> ml.MlTrainingEvaluationPreview:
    return ml.compile_ml_training_evaluation_preview(
        ml.MlTrainingEvaluationPreviewRequest(
            request_id="ml-train.screen.fixture",
            input_preview=input_preview or _input_preview(),
            model_family="random_forest_baseline",
            training_profile_ref="training-profile.ml.fixture",
            metrics=["mae_ev", "r2"],
            metric_results={"mae_ev": 0.19, "r2": 0.81},
            metric_directions={
                "mae_ev": "lower_is_better",
                "r2": "higher_is_better",
            },
            benchmark_metric_targets={"mae_ev": 0.25},
            resource_profile=ml.MlTrainingResourceProfile(
                profile_id="resource.ml.fixture.local-small",
                runner_kind="local_small_run",
                cpu_cores=1,
                memory_gb=1.0,
                max_walltime_minutes=5,
                max_train_rows=2,
                max_validation_rows=1,
                random_seed=17,
            ),
            stop_conditions=(
                ml.MlTrainingStopCondition(
                    condition_id="stop.ml.fixture.walltime",
                    kind="walltime_limit",
                    max_walltime_minutes=5,
                    reason="fixture small-run must stay bounded",
                ),
                ml.MlTrainingStopCondition(
                    condition_id="stop.ml.fixture.mae",
                    kind="metric_threshold",
                    metric_name="mae_ev",
                    operator="<=",
                    threshold=0.25,
                    reason="fixture MAE target reached",
                ),
            ),
            model_output_contract=ml.MlModelOutputContract(
                contract_id="model-output.ml.fixture.random-forest",
                model_artifact_ref="artifact.ml.fixture.model-preview",
                prediction_schema={
                    "candidate_ref": "string",
                    "prediction": "float",
                    "uncertainty": "float",
                },
                target_column="target",
                feature_columns=("feature",),
                serialization_format="json",
            ),
            source_refs=["DESIGN-DOC-0076", "PLAN-B011"],
        ).model_copy(update=training_updates)
    )


def test_training_key_binds_model_family_and_training_profile() -> None:
    original = _training_preview().determinism_key
    assert _training_preview(model_family="another_model_family").determinism_key != original
    assert (
        _training_preview(training_profile_ref="training.profile.other").determinism_key != original
    )


def _selection_criteria() -> tuple[ml.MlActiveLearningSelectionCriterion, ...]:
    return (
        ml.MlActiveLearningSelectionCriterion(
            criterion_id="criterion.ml.fixture.expected-improvement",
            acquisition_function="expected_improvement",
            score_field="score",
            uncertainty_field="uncertainty",
            direction="descending",
            evidence_refs=(_training_preview().metric_evidence_record.evidence_id,),
            rationale="Select high-scoring candidates with explicit uncertainty evidence.",
        ),
    )


def test_ml_input_preview_keeps_dataset_local_and_not_modeling_success() -> None:
    preview = _input_preview()
    dumped = preview.model_dump(mode="json")

    assert isinstance(preview, ml.MlInputObjectPreview)
    assert preview.preview_id == "ml-input.screen.fixture.preview"
    assert preview.task_family == "active_learning"
    assert preview.dataset_ref == "dataset.ml.screen.fixture"
    assert preview.planned_input_roles == [
        "research_question",
        "dataset_snapshot",
        "target_spec",
        "feature_spec",
        "split_spec",
        "benchmark_suite",
    ]
    assert preview.dataset_validated is True
    assert preview.input_object_ready is True
    assert preview.modeling_success is False
    assert preview.training_or_evaluation_executed is False
    assert preview.registry_promotion_permitted is False
    assert preview.evidence_level == "dry_run"
    assert preview.qualification_ceiling == "fixture_validated_only"
    assert "run_handle" not in dumped
    assert "scientific_conclusion" not in dumped
    assert "accepted_claim" not in dumped


def test_ml_training_evaluation_preview_blocks_execution_and_registry_promotion() -> None:
    preview = _training_preview()
    dumped = preview.model_dump(mode="json")

    assert isinstance(preview, ml.MlTrainingEvaluationPreview)
    assert preview.preview_id == "ml-train.screen.fixture.preview"
    assert preview.feature_built is True
    assert preview.split_locked is True
    assert preview.training_profile_ready is True
    assert preview.training_package_ready is True
    assert preview.metric_evidence_ready is True
    assert preview.resource_profile.runner_kind == "local_small_run"
    assert preview.resource_profile.random_seed == 17
    assert [condition.kind for condition in preview.stop_conditions] == [
        "walltime_limit",
        "metric_threshold",
    ]
    assert preview.model_output_contract.prediction_schema == {
        "candidate_ref": "string",
        "prediction": "float",
        "uncertainty": "float",
    }
    assert preview.model_output_contract.registry_write_permitted is False
    assert [record.metric_name for record in preview.metric_evidence] == [
        "mae_ev",
        "r2",
    ]
    assert preview.metric_evidence[0].observed_value == 0.19
    assert preview.metric_evidence[0].target_value == 0.25
    assert preview.metric_evidence[0].meets_target is True
    assert preview.metric_evidence[1].meets_target is None
    assert preview.determinism_key == _training_preview().determinism_key
    assert preview.benchmark_completed is False
    assert preview.training_run_permitted is False
    assert preview.benchmark_execution_permitted is False
    assert preview.model_registry_write_permitted is False
    assert preview.expected_artifact_roles == [
        "dataset_snapshot",
        "feature_preview",
        "split_manifest",
        "training_profile",
        "model_output_contract",
        "metric_evidence",
        "benchmark_summary",
    ]
    assert preview.command_preview == [
        "blocked: ML training preview for ml-train.screen.fixture",
        "blocked: no training run without execution authorization",
        "blocked: no registry write without benchmark and review gates",
    ]
    assert "external_id" not in dumped
    assert "run_handle" not in dumped


def test_ml_training_package_analysis_reports_metric_evidence_without_claim_release() -> None:
    preview = _training_preview()
    analysis = ml.analyze_ml_training_evaluation_package(preview)

    assert analysis.summary["training_package_ready"] is True
    assert analysis.summary["metric_evidence_ready"] is True
    assert analysis.summary["resource_profile"]["runner_kind"] == "local_small_run"
    assert analysis.summary["metric_evidence"]["mae_ev"] == {
        "observed_value": 0.19,
        "target_value": 0.25,
        "direction": "lower_is_better",
        "meets_target": True,
    }
    assert analysis.summary["determinism_key"] == preview.determinism_key
    assert analysis.gate_results[0].status == GateStatus.BLOCKED
    assert "model_registry_review_required" in analysis.gate_results[0].blockers
    assert "accepted_claim_release_blocked" in analysis.gate_results[0].blockers


def test_ml_training_package_rejects_metric_targets_without_direction() -> None:
    with pytest.raises(ValidationError, match="metric targets require explicit"):
        ml.MlTrainingEvaluationPreviewRequest(
            request_id="ml-train.bad-metric-target.fixture",
            input_preview=_input_preview(),
            model_family="random_forest_baseline",
            training_profile_ref="training-profile.ml.fixture",
            metrics=["mae_ev"],
            metric_results={"mae_ev": 0.19},
            metric_directions={},
            benchmark_metric_targets={"mae_ev": 0.25},
            resource_profile=ml.MlTrainingResourceProfile(
                profile_id="resource.ml.fixture.local-small",
                runner_kind="local_small_run",
                cpu_cores=1,
                memory_gb=1.0,
                max_walltime_minutes=5,
                max_train_rows=2,
                max_validation_rows=1,
                random_seed=17,
            ),
            stop_conditions=(
                ml.MlTrainingStopCondition(
                    condition_id="stop.ml.fixture.mae",
                    kind="metric_threshold",
                    metric_name="mae_ev",
                    operator="<=",
                    threshold=0.25,
                    reason="fixture MAE target reached",
                ),
            ),
            model_output_contract=ml.MlModelOutputContract(
                contract_id="model-output.ml.fixture.random-forest",
                model_artifact_ref="artifact.ml.fixture.model-preview",
                prediction_schema={"prediction": "float"},
                target_column="target",
                feature_columns=("feature",),
                serialization_format="json",
            ),
        )


def test_ml_active_learning_analysis_and_recovery_stay_proposal_only() -> None:
    bridge = ml.build_ml_active_learning_bridge(
        ml.MlActiveLearningBridgeRequest(
            request_id="ml-active.screen.fixture",
            training_preview=_training_preview(),
            candidate_pool_ref="candidate-pool.ml.fixture",
            benchmark_payload=_benchmark_payload(),
            acquisition_function="expected_improvement",
            selection_criteria=_selection_criteria(),
            top_k=2,
            source_refs=["DESIGN-DOC-0077", "PLAN-B011"],
        )
    )
    analysis = ml.analyze_ml_benchmark_preview(bridge)
    recovery = ml.classify_ml_failure(
        FailureRecord(
            run_id="run.fixture.ml.screen",
            failure_type="benchmark_degraded",
            message="Fixture benchmark is not enough for model promotion.",
            evidence_refs=[bridge.bridge_quality_gate.gate_id],
        )
    )

    assert isinstance(bridge, ml.MlActiveLearningBridge)
    assert bridge.active_learning_rank_ready is True
    assert bridge.registry_candidate is True
    assert bridge.model_registry_candidate.registry_status == "registry_review_pending"
    assert bridge.model_registry_candidate.training_evidence_ref == (
        _training_preview().metric_evidence_record.evidence_id
    )
    assert bridge.model_registry_candidate.registry_write_performed is False
    assert bridge.model_registry_candidate.promotion_permitted is False
    assert bridge.selection_criteria[0].uncertainty_field == "uncertainty"
    assert bridge.campaign_task_proposals[0].proposal_kind == "campaign_task_candidate"
    assert bridge.campaign_task_proposals[0].candidate_ref == "candidate.cat-001"
    assert bridge.campaign_task_proposals[0].rank == 1
    assert bridge.campaign_task_proposals[0].selection_score == 0.91
    assert bridge.campaign_task_proposals[0].uncertainty == 0.22
    assert bridge.campaign_task_proposals[0].side_effect_performed is False
    assert bridge.campaign_task_proposals[0].evidence_refs == [
        bridge.evidence_record.evidence_id,
        _training_preview().metric_evidence_record.evidence_id,
    ]
    assert "criterion.ml.fixture.expected-improvement" in (
        bridge.campaign_task_proposals[0].selection_rationale
    )
    assert bridge.registry_promotion_permitted is False
    assert bridge.external_evaluation_request_preview_ready is True
    assert bridge.external_evaluation_requested is False
    assert bridge.external_evaluation_collected is False
    assert bridge.ranked_candidate_refs == ["candidate.cat-001", "candidate.cat-002"]
    assert bridge.evidence_record.level == "model_prediction"
    assert bridge.claim_eligibility_ceiling == "internal_review"
    assert bridge.rejected_scientific_claims == [
        "accepted_model_claim",
        "production_model_registration",
        "published_scientific_conclusion",
    ]

    assert analysis.summary["claim_eligibility_ceiling"] == "internal_review"
    assert analysis.summary["best_candidate_ref"] == "candidate.cat-001"
    assert analysis.gate_results[0].status == GateStatus.BLOCKED
    assert "external_evaluation_required" in analysis.gate_results[0].blockers
    assert "artifact_evidence_binding_required" in analysis.gate_results[0].blockers
    assert "accepted_claim_release_blocked" in analysis.gate_results[0].blockers

    assert recovery.recoverable is True
    assert recovery.strategy == "ml_benchmark_or_feature_review_required"
    assert recovery.gate_result is not None
    assert recovery.gate_result.status == GateStatus.BLOCKED
    assert "return_to_benchmark_or_feature_review" in recovery.actions


def test_ml_active_learning_blocks_campaign_tasks_without_uncertainty() -> None:
    payload = _benchmark_payload()
    payload["candidate_scores"] = [
        {key: value for key, value in candidate.items() if key != "uncertainty"}
        for candidate in payload["candidate_scores"]
    ]

    bridge = ml.build_ml_active_learning_bridge(
        ml.MlActiveLearningBridgeRequest(
            request_id="ml-active.missing-uncertainty.fixture",
            training_preview=_training_preview(),
            candidate_pool_ref="candidate-pool.ml.fixture",
            benchmark_payload=payload,
            acquisition_function="expected_improvement",
            selection_criteria=_selection_criteria(),
            top_k=2,
        )
    )

    assert bridge.active_learning_rank_ready is False
    assert bridge.registry_candidate is False
    assert bridge.campaign_task_proposals == ()
    assert "candidate_uncertainty_required" in bridge.bridge_quality_gate.blockers


def test_ml_final_input_approval_consumes_only_bound_core_decisions() -> None:
    preview = _decision_bound_input_preview()
    approval = _final_input_approval(preview)

    accepted = ml.validate_ml_final_input_approval(preview, approval)
    missing_decisions = core.evaluate_final_input_approval(
        approval.request.model_copy(update={"method_decision_ref": None})
    )
    blocked = ml.validate_ml_final_input_approval(preview, missing_decisions)
    mismatched = ml.validate_ml_final_input_approval(
        preview.model_copy(update={"preview_id": "ml-input-preview.other"}),
        approval,
    )
    changed_content = ml.validate_ml_final_input_approval(
        preview.model_copy(update={"target_spec": {"column": "other"}}),
        approval,
    )
    changed_dataset = ml.validate_ml_final_input_approval(
        preview.model_copy(
            update={
                "dataset_snapshot": preview.dataset_snapshot.model_copy(
                    update={"content_hash": "f" * 64}
                )
            }
        ),
        approval,
    )

    assert accepted.status == GateStatus.PASS
    assert blocked.status == GateStatus.BLOCKED
    assert "missing_method_decision_ref" in blocked.blockers
    assert mismatched.status == GateStatus.FAIL
    assert "invalid_ml_input_candidate" in mismatched.blockers
    assert changed_content.status == GateStatus.FAIL
    assert "ml_compiled_input_manifest_unrecomputable" in changed_content.blockers
    assert changed_dataset.status == GateStatus.FAIL
    assert "ml_compiled_input_manifest_unrecomputable" in changed_dataset.blockers

    unbound_preview = _input_preview()
    unbound = ml.validate_ml_final_input_approval(unbound_preview, None)
    assert unbound.status == GateStatus.BLOCKED
    assert "final_input_approval_required" in unbound.blockers


def test_ml_decision_bound_manifest_is_required_when_preview_is_decision_bound() -> None:
    preview = _decision_bound_input_preview()
    manifest = preview.decision_bound_input_manifest
    assert manifest is not None
    assert [item.relative_path for item in manifest.files] == ["ml-input-preview.json"]

    base_approval = _final_input_approval(preview)
    request = base_approval.request.model_copy(
        update={
            "input_candidate_sha256": manifest.candidate_sha256,
            "compiled_input_manifest": manifest,
            "modeling_decision_ref": DomainRef(
                ref_id=preview.modeling_decision_ref,
                ref_type="modeling_decision",
            ),
            "parameter_decision_set_refs": [
                DomainRef(ref_id=ref, ref_type="parameter_decision_set")
                for ref in preview.parameter_decision_set_refs
            ],
        }
    )
    approval = core.evaluate_final_input_approval(request)
    accepted = ml.validate_ml_final_input_approval(preview, approval)
    assert accepted.status == GateStatus.PASS, accepted.blockers

    without_manifest = core.evaluate_final_input_approval(
        approval.request.model_copy(update={"compiled_input_manifest": None})
    )
    blocked = ml.validate_ml_final_input_approval(preview, without_manifest)
    assert blocked.status == GateStatus.FAIL
    assert "ml_compiled_input_manifest_required" in blocked.blockers


def test_ml_input_consumes_authoritative_benchmark_parameter() -> None:
    with pytest.raises(ValidationError, match=r"ml\.benchmark_suite_ref parameter does not match"):
        _decision_bound_input_preview(benchmark_suite_ref="benchmark-suite.ml.other")


def test_ml_input_rejects_method_profile_drift_from_authoritative_decision() -> None:
    with pytest.raises(ValidationError, match="method_profile_ref does not match authoritative"):
        _decision_bound_input_preview(method_profile_ref="ml.fixture.other.v1@1.0.0")


def test_ml_input_requires_durable_scientific_decision_context() -> None:
    payload = _input_preview().model_dump(mode="python")
    payload["task_family_decision"] = payload.pop("task_family")

    with pytest.raises(ValidationError, match="decision_context"):
        ml.MlInputObjectPreviewRequest.model_validate(payload)


def test_ml_input_binds_modeling_dataset_feature_and_split_refs() -> None:
    with pytest.raises(ValidationError, match="ml_data_model does not match the frozen dataset"):
        _decision_bound_input_preview(
            modeling_data_model={
                "dataset_ref": "dataset.ml.other",
                "feature_recipe_ref": "feature.ml.screen.fixture.scalar.v1",
                "split_strategy_ref": "split.ml.screen.fixture.fixed.v1",
            }
        )


@pytest.mark.parametrize(
    ("parameter_key", "parameter_value", "error_text"),
    [
        (
            "parameter.ml.dataset",
            {"dataset_ref": "dataset.ml.screen.fixture", "content_hash": "0" * 64},
            "parameter.ml.dataset parameter does not match",
        ),
        (
            "parameter.ml.features",
            {
                "target_spec": {"column": "other"},
                "feature_spec": {"feature_family": "scalar_fixture", "columns": ["feature"]},
            },
            "parameter.ml.features parameter does not match",
        ),
        (
            "parameter.ml.split",
            {
                "split_strategy_ref": "split.ml.screen.fixture.fixed.v1",
                "strategy": "random",
                "split_column": "split",
                "method_profile_ref": "method.ml.split.fixed_column.fixture.v1",
                "seed": None,
                "split_refs": {"train": "split.ml.screen.fixture.train"},
            },
            "parameter.ml.split parameter does not match",
        ),
    ],
)
def test_ml_input_binds_dataset_feature_and_split_parameters(
    parameter_key: str,
    parameter_value: object,
    error_text: str,
) -> None:
    with pytest.raises(ValidationError, match=error_text):
        _decision_bound_input_preview(
            parameter_value_overrides={
                parameter_key: parameter_value,
            }
        )


def test_ml_compiled_input_bytes_bind_full_scientific_decision_consumption() -> None:
    original = _decision_bound_input_preview()
    changed_decision = _decision_bound_input_preview(
        benchmark_suite_ref="benchmark-suite.ml.changed",
        authoritative_benchmark_suite_ref="benchmark-suite.ml.changed",
    )

    original_manifest = original.decision_bound_input_manifest
    changed_manifest = changed_decision.decision_bound_input_manifest
    assert original_manifest is not None
    assert changed_manifest is not None
    assert original_manifest.files[0].content_sha256 != changed_manifest.files[0].content_sha256


_ML_MATERIALIZATION_NOW = datetime(2026, 11, 3, 12, 0, tzinfo=UTC)


def _ml_byte_materialization_request(tmp_path: Path) -> ml.MlInputByteMaterializationRequest:
    preview = _decision_bound_input_preview()
    content = compiled_ml_input_bytes(preview)
    workdir = tmp_path.resolve() / "approved-ml-input"
    workdir.mkdir()
    return ml.MlInputByteMaterializationRequest(
        materialization_id="ml-materialization.fixture",
        input_preview=preview,
        final_input_approval_decision=_final_input_approval(preview),
        authorization_ticket=AuthorizationTicketModel(
            authorization_ticket_id="TEST-AUTH-ML-INPUT-MATERIALIZATION",
            approval_decision_ref="approval.ml-materialization.fixture",
            side_effect_level=SideEffectLevel.P1,
            allowed_actions=["ml.input.materialize"],
            runner_profile_refs=["runner.ml.local.fixture"],
            allowed_commands=["ml.input.materialize"],
            resource_limits={"storage_bytes": len(content)},
            target_environment="local",
            stop_conditions=["temporary pytest directory only"],
            expires_at=_ML_MATERIALIZATION_NOW + timedelta(minutes=1),
        ),
        operator="fixture-operator",
        purpose="materialize one approved local ML input fixture",
        runner_profile_ref="runner.ml.local.fixture",
        workdir=workdir,
        authorized_workdir=workdir,
    )


def test_ml_input_bytes_materialize_and_read_back_exactly(tmp_path: Path) -> None:
    request = _ml_byte_materialization_request(tmp_path)
    expected = compiled_ml_input_bytes(request.input_preview)

    admission = ml.build_ml_input_byte_materialization_admission(
        request, now=_ML_MATERIALIZATION_NOW
    )
    assert admission.materialization_permitted is True
    assert not admission.blockers
    assert list(request.workdir.iterdir()) == []
    times = iter(_ML_MATERIALIZATION_NOW + timedelta(seconds=i) for i in range(3))
    receipt = ml.materialize_ml_input_bytes(request, clock=lambda: next(times))
    payload = (request.workdir / "ml-input-preview.json").read_bytes()

    assert payload == expected
    assert receipt.input_preview_ref == request.input_preview.preview_id
    assert receipt.relative_path == "ml-input-preview.json"
    assert receipt.workdir == request.workdir
    assert receipt.byte_size == len(payload)
    assert receipt.content_sha256 == sha256(payload).hexdigest()
    assert (
        receipt.manifest_sha256
        == request.input_preview.decision_bound_input_manifest.manifest_sha256
    )
    assert receipt.final_input_approval_ref == request.final_input_approval_decision.ref()
    assert receipt.authorized_at == _ML_MATERIALIZATION_NOW + timedelta(seconds=2)
    assert receipt.gates and all(gate.status == GateStatus.PASS for gate in receipt.gates)
    assert receipt.training_or_evaluation_executed is False
    assert receipt.registry_promotion_permitted is False
    assert receipt.runner_dispatch_permitted is False
    authorization = receipt.authorization_receipt
    assert isinstance(authorization, AuthorizationEvidenceReceiptModel)
    assert authorization.authorization_status == "approved"
    assert (
        authorization.authorization_ticket_ref
        == request.authorization_ticket.authorization_ticket_id
    )
    assert authorization.action == authorization.command == "ml.input.materialize"
    assert authorization.target_environment == "local"
    assert authorization.runner_profile_ref == request.runner_profile_ref
    assert authorization.operator == request.operator
    assert authorization.purpose == request.purpose
    assert authorization.requested_resources == {"storage_bytes": len(expected)}
    assert (
        AuthorizationEvidenceReceiptModel.model_validate_json(authorization.model_dump_json())
        == authorization
    )
    assert (
        ml.MlInputByteMaterializationReceipt.model_validate_json(receipt.model_dump_json())
        == receipt
    )


@pytest.mark.parametrize("missing", ["final_input_approval_decision", "authorization_ticket"])
def test_ml_input_bytes_require_approval_and_ticket_without_writing(
    tmp_path: Path, missing: str
) -> None:
    request = _ml_byte_materialization_request(tmp_path).model_copy(update={missing: None})

    admission = ml.build_ml_input_byte_materialization_admission(
        request, now=_ML_MATERIALIZATION_NOW
    )
    assert admission.materialization_permitted is False
    assert admission.blockers
    with pytest.raises(ValueError):
        ml.materialize_ml_input_bytes(request, clock=lambda: _ML_MATERIALIZATION_NOW)
    assert list(request.workdir.iterdir()) == []


def test_ml_input_bytes_reject_post_approval_preview_drift_without_writing(
    tmp_path: Path,
) -> None:
    request = _ml_byte_materialization_request(tmp_path)
    request = request.model_copy(
        update={
            "input_preview": request.input_preview.model_copy(
                update={"target_spec": {"column": "other"}}
            )
        }
    )

    admission = ml.build_ml_input_byte_materialization_admission(
        request, now=_ML_MATERIALIZATION_NOW
    )
    assert admission.materialization_permitted is False
    assert admission.blockers
    with pytest.raises(ValueError):
        ml.materialize_ml_input_bytes(request, clock=lambda: _ML_MATERIALIZATION_NOW)
    assert list(request.workdir.iterdir()) == []


@pytest.mark.parametrize(
    "scope",
    ["expired", "command", "action", "profile", "environment", "read-only", "budget"],
)
def test_ml_input_bytes_reject_out_of_scope_authorization_without_writing(
    tmp_path: Path, scope: str
) -> None:
    request = _ml_byte_materialization_request(tmp_path)
    updates = {
        "expired": {"expires_at": _ML_MATERIALIZATION_NOW},
        "command": {"allowed_commands": ["ml.input.preview"]},
        "action": {"allowed_actions": ["ml.input.preview"]},
        "profile": {"runner_profile_refs": ["runner.ml.other.fixture"]},
        "environment": {"target_environment": "remote"},
        "read-only": {"side_effect_level": SideEffectLevel.P0},
        "budget": {
            "resource_limits": {
                "storage_bytes": len(compiled_ml_input_bytes(request.input_preview)) - 1
            }
        },
    }
    request = request.model_copy(
        update={
            "authorization_ticket": request.authorization_ticket.model_copy(update=updates[scope])
        }
    )

    admission = ml.build_ml_input_byte_materialization_admission(
        request, now=_ML_MATERIALIZATION_NOW
    )
    assert admission.materialization_permitted is False
    assert admission.blockers
    with pytest.raises(ValueError):
        ml.materialize_ml_input_bytes(request, clock=lambda: _ML_MATERIALIZATION_NOW)
    assert list(request.workdir.iterdir()) == []


def test_ml_input_bytes_reject_directory_scope_mismatch_without_writing(tmp_path: Path) -> None:
    request = _ml_byte_materialization_request(tmp_path)
    other = tmp_path.resolve() / "other-authorized-directory"
    other.mkdir()
    request = request.model_copy(update={"authorized_workdir": other})

    admission = ml.build_ml_input_byte_materialization_admission(
        request, now=_ML_MATERIALIZATION_NOW
    )
    assert admission.materialization_permitted is False
    assert admission.blockers
    with pytest.raises(ValueError):
        ml.materialize_ml_input_bytes(request, clock=lambda: _ML_MATERIALIZATION_NOW)
    assert list(request.workdir.iterdir()) == list(other.iterdir()) == []


@pytest.mark.parametrize("directory_kind", ["missing", "symlink"])
def test_ml_input_bytes_require_existing_unlinked_directory(
    tmp_path: Path, directory_kind: str
) -> None:
    request = _ml_byte_materialization_request(tmp_path)
    directory = tmp_path.resolve() / "selected-directory"
    if directory_kind == "symlink":
        try:
            directory.symlink_to(request.workdir, target_is_directory=True)
        except (NotImplementedError, OSError) as error:
            pytest.skip(f"directory symlinks unavailable: {error}")
    request = request.model_copy(update={"workdir": directory, "authorized_workdir": directory})

    admission = ml.build_ml_input_byte_materialization_admission(
        request, now=_ML_MATERIALIZATION_NOW
    )
    assert admission.materialization_permitted is False
    assert admission.blockers
    with pytest.raises(ValueError):
        ml.materialize_ml_input_bytes(request, clock=lambda: _ML_MATERIALIZATION_NOW)
    assert not (directory / "ml-input-preview.json").exists()
    if directory_kind == "missing":
        assert not directory.exists()


def test_ml_input_bytes_never_overwrite_existing_file_or_repeat_publication(tmp_path: Path) -> None:
    request = _ml_byte_materialization_request(tmp_path)
    target = request.workdir / "ml-input-preview.json"
    ml.materialize_ml_input_bytes(request, clock=lambda: _ML_MATERIALIZATION_NOW)
    original = target.read_bytes()

    with pytest.raises(ValueError):
        ml.materialize_ml_input_bytes(request, clock=lambda: _ML_MATERIALIZATION_NOW)
    assert target.read_bytes() == original

    target.write_bytes(b"existing user input")
    with pytest.raises(ValueError):
        ml.materialize_ml_input_bytes(request, clock=lambda: _ML_MATERIALIZATION_NOW)
    assert target.read_bytes() == b"existing user input"


@pytest.mark.parametrize("clock_failure", ["expired", "backwards"])
def test_ml_input_bytes_recheck_authorization_before_publication(
    tmp_path: Path, clock_failure: str
) -> None:
    request = _ml_byte_materialization_request(tmp_path)
    calls: list[datetime] = []

    def clock() -> datetime:
        value = _ML_MATERIALIZATION_NOW
        if len(calls) >= 2:
            value += timedelta(minutes=2) if clock_failure == "expired" else -timedelta(seconds=1)
        calls.append(value)
        return value

    with pytest.raises(ValueError):
        ml.materialize_ml_input_bytes(request, clock=clock)
    assert len(calls) >= 3
    assert not (request.workdir / "ml-input-preview.json").exists()


def test_ml_input_bytes_reject_readback_drift_and_preserve_published_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    request = _ml_byte_materialization_request(tmp_path)
    expected = compiled_ml_input_bytes(request.input_preview)
    original_read = PinnedOutputDirectory.read_bytes

    def changed_read(self, filename: str, *, max_bytes: int):
        content, identity = original_read(self, filename, max_bytes=max_bytes)
        return b"X" + content[1:], identity

    monkeypatch.setattr(PinnedOutputDirectory, "read_bytes", changed_read)
    with pytest.raises(ValueError, match="readback"):
        ml.materialize_ml_input_bytes(request, clock=lambda: _ML_MATERIALIZATION_NOW)
    assert (request.workdir / "ml-input-preview.json").read_bytes() == expected


@pytest.mark.parametrize("storage_budget", [None, -1, float("nan"), float("inf"), 10**400])
def test_ml_input_bytes_reject_invalid_storage_budget_without_writing(
    tmp_path: Path, storage_budget: int | float | None
) -> None:
    request = _ml_byte_materialization_request(tmp_path)
    limits = {} if storage_budget is None else {"storage_bytes": storage_budget}
    request = request.model_copy(
        update={
            "authorization_ticket": request.authorization_ticket.model_copy(
                update={"resource_limits": limits}
            )
        }
    )

    admission = ml.build_ml_input_byte_materialization_admission(
        request, now=_ML_MATERIALIZATION_NOW
    )
    assert admission.materialization_permitted is False
    assert admission.blockers
    with pytest.raises(ValueError):
        ml.materialize_ml_input_bytes(request, clock=lambda: _ML_MATERIALIZATION_NOW)
    assert list(request.workdir.iterdir()) == []


@pytest.mark.parametrize("naive_sample", [0, 2])
def test_ml_input_bytes_require_aware_clock_before_writing(
    tmp_path: Path, naive_sample: int
) -> None:
    request = _ml_byte_materialization_request(tmp_path)
    calls = []

    def clock() -> datetime:
        value = _ML_MATERIALIZATION_NOW
        if len(calls) == naive_sample:
            value = value.replace(tzinfo=None)
        calls.append(value)
        return value

    with pytest.raises(ValueError, match="aware"):
        ml.materialize_ml_input_bytes(request, clock=clock)
    assert not (request.workdir / "ml-input-preview.json").exists()


def test_ml_input_bytes_reject_same_content_replacement_file_identity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    request = _ml_byte_materialization_request(tmp_path)
    expected = compiled_ml_input_bytes(request.input_preview)
    original_read = PinnedOutputDirectory.read_bytes
    retained = request.workdir / "retained-original.json"

    def replaced_read(self, filename: str, *, max_bytes: int):
        path = self.path / filename
        path.rename(retained)
        path.write_bytes(expected)
        assert path.stat().st_ino != retained.stat().st_ino
        return original_read(self, filename, max_bytes=max_bytes)

    monkeypatch.setattr(PinnedOutputDirectory, "read_bytes", replaced_read)
    with pytest.raises(ValueError, match="readback"):
        ml.materialize_ml_input_bytes(request, clock=lambda: _ML_MATERIALIZATION_NOW)
    assert (
        (request.workdir / "ml-input-preview.json").read_bytes()
        == retained.read_bytes()
        == expected
    )


def test_ml_input_bytes_reject_replaced_output_directory_before_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import chem_compute_ml.input_materialization as materialization

    request = _ml_byte_materialization_request(tmp_path)
    pinned_path = tmp_path.resolve() / "renamed-approved-directory"
    original_publish = materialization.publish_new_bytes

    def swapped_directory_publish(path, data, **kwargs):
        request.workdir.rename(pinned_path)
        request.workdir.mkdir()
        (request.workdir / "user-file.txt").write_text("preserve replacement directory")
        return original_publish(path, data, **kwargs)

    monkeypatch.setattr(materialization, "publish_new_bytes", swapped_directory_publish)
    with pytest.raises(ValueError, match="directory"):
        ml.materialize_ml_input_bytes(request, clock=lambda: _ML_MATERIALIZATION_NOW)
    assert not (request.workdir / "ml-input-preview.json").exists()
    assert not (pinned_path / "ml-input-preview.json").exists()
    assert (request.workdir / "user-file.txt").read_text() == "preserve replacement directory"


@pytest.mark.parametrize("identity", ["preview", "approval"])
def test_ml_input_bytes_preserve_core_authority_ref_deduplication(
    tmp_path: Path, identity: str
) -> None:
    request = _ml_byte_materialization_request(tmp_path)
    materialization_id = (
        request.input_preview.preview_id
        if identity == "preview"
        else request.final_input_approval_decision.approval_id
    )
    request = request.model_copy(update={"materialization_id": materialization_id})

    receipt = ml.materialize_ml_input_bytes(request, clock=lambda: _ML_MATERIALIZATION_NOW)

    assert receipt.authorization_receipt.authoritative_refs == list(
        dict.fromkeys(
            [
                materialization_id,
                request.input_preview.preview_id,
                request.final_input_approval_decision.approval_id,
            ]
        )
    )
    assert (request.workdir / receipt.relative_path).read_bytes() == compiled_ml_input_bytes(
        request.input_preview
    )


def test_ml_input_bytes_receipt_rejects_read_only_authorization_evidence(tmp_path: Path) -> None:
    request = _ml_byte_materialization_request(tmp_path)
    receipt = ml.materialize_ml_input_bytes(request, clock=lambda: _ML_MATERIALIZATION_NOW)
    read_only = evaluate_authorization_ticket_for_side_effect(
        request.authorization_ticket.model_copy(update={"side_effect_level": SideEffectLevel.P0}),
        action="ml.input.materialize",
        target_environment="local",
        operator=request.operator,
        purpose=request.purpose,
        authoritative_refs=receipt.authorization_receipt.authoritative_refs,
        runner_profile_ref=request.runner_profile_ref,
        command="ml.input.materialize",
        requested_resources={"storage_bytes": receipt.byte_size},
        now=receipt.authorized_at,
    )
    assert read_only.gate.status == GateStatus.PASS
    payload = receipt.model_dump(mode="json")
    payload["authorization_receipt"] = read_only.receipt.model_dump(mode="json")

    with pytest.raises(ValidationError, match="authorization binding"):
        ml.MlInputByteMaterializationReceipt.model_validate_json(json.dumps(payload))
