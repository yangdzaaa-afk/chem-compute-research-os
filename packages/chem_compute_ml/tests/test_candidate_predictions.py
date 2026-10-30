"""Synthetic transferred candidate outputs, without model loading or inference."""

from __future__ import annotations

import csv
import io
import json
import runpy
import subprocess
import sys
from pathlib import Path

import pytest

import chem_compute_ml as ml

HELPERS = runpy.run_path(str(Path(__file__).with_name("test_prediction_evaluation.py")))


def candidate_case(tmp_path):
    evaluation_request, _, daily = HELPERS["_case"](tmp_path)
    evaluation = HELPERS["_evaluate"](evaluation_request)
    pool = tmp_path / "pool.csv"
    pool.write_text(
        "candidate_ref,structure_ref,reaction_ref,feature\n"
        "candidate.A,structure.A,reaction.A,1\n"
        "candidate.B,结构.B,reaction.B,2\n",
        encoding="utf-8",
    )
    request = {
        "request_id": "import.candidates.fixture",
        "evaluation_receipt": evaluation.model_dump(mode="json"),
        "candidate_pool_ref": "pool.fixture",
        "benchmark_id": "benchmark.candidates.fixture",
        "pool_artifact": HELPERS["_artifact"](
            pool, "pool.fixture.csv", "input", "run.pool.fixture"
        ),
        "inference_run_id": "run.inference.fixture",
        "inference_profile_ref": "inference.fixture.v1",
        "uncertainty_profile_ref": "uncertainty.fixture.v1",
        "selection_profile_ref": "selection.fixture.v1",
        "acquisition_function": "expected_improvement",
        "target_unit": "eV",
        "score_unit": "eV",
        "identity_columns": ["structure_ref", "reaction_ref"],
        "max_pool_bytes": 100_000,
        "max_prediction_bytes": 100_000,
        "max_candidates": 10,
        "source_refs": ["source.synthetic.candidates"],
    }
    snapshot = evaluation.request.dataset_snapshot
    context = {
        "contract_version": "chem_compute_ml.candidate_predictions.v1",
        "candidate_pool_ref": request["candidate_pool_ref"],
        "benchmark_id": request["benchmark_id"],
        "pool_artifact_ref": request["pool_artifact"]["artifact_id"],
        "pool_sha256": request["pool_artifact"]["sha256"],
        "evaluation_receipt_sha256": evaluation.receipt_sha256,
        "dataset_ref": snapshot.dataset_id,
        "dataset_content_hash": snapshot.content_hash,
        "dataset_validation_sha256": HELPERS["_sha"](snapshot.model_dump(mode="json")),
        "feature_recipe_ref": snapshot.feature_recipe.recipe_id,
        "feature_recipe_sha256": HELPERS["_sha"](snapshot.feature_recipe.model_dump(mode="json")),
        "target_column": snapshot.feature_recipe.target_column,
        "model_artifact_ref": evaluation.request.model_artifact.artifact_id,
        "model_sha256": evaluation.request.model_artifact.sha256,
        "training_run_id": evaluation.request.training_run_id,
        "training_profile_ref": evaluation.request.training_profile_ref,
        **{
            key: request[key]
            for key in (
                "inference_run_id",
                "inference_profile_ref",
                "uncertainty_profile_ref",
                "selection_profile_ref",
                "acquisition_function",
                "target_unit",
                "score_unit",
            )
        },
        "uncertainty_kind": "standard_deviation",
        "identity_columns": request["identity_columns"],
    }
    rows = list(csv.DictReader(io.StringIO(pool.read_text())))
    payload = {
        **context,
        "predictions": [
            {
                "candidate_ref": row["candidate_ref"],
                "candidate_row_sha256": HELPERS["_sha"](row),
                "prediction": -0.5 + i,
                "score": 0.9 - i * 0.1,
                "uncertainty": 0.2 + i * 0.1,
            }
            for i, row in enumerate(rows)
        ],
    }
    rewrite_candidates(request, payload, tmp_path)
    return request, payload, daily


def rewrite_candidates(request, payload, tmp_path):
    path = tmp_path / "candidate-predictions.json"
    path.write_text(json.dumps(payload))
    request["prediction_artifact"] = HELPERS["_artifact"](
        path, "predictions.candidates.fixture", "raw_output", "run.inference.fixture"
    )


def import_candidates(request):
    return ml.import_ml_candidate_predictions(
        ml.MlCandidatePredictionRequest.model_validate_json(json.dumps(request))
    )


def ranking_request(request, daily):
    receipt = import_candidates(request)
    training = HELPERS["HELPERS"]["training_payload"](HELPERS["HELPERS"]["prepare_daily"](daily))
    training["resource_profile"]["max_validation_rows"] = 4
    training.update(
        metrics=["mae", "rmse"],
        metric_results=receipt.request.evaluation_receipt.metric_results,
        metric_directions={},
        benchmark_metric_targets={},
        prediction_evaluation=receipt.request.evaluation_receipt.model_dump(mode="json"),
    )
    preview = HELPERS["HELPERS"]["compile_daily"](training)
    payload = {
        "request_id": "ranking.imported",
        "training_preview": preview.model_dump(mode="json"),
        "candidate_pool_ref": "pool.fixture",
        "benchmark_payload": receipt.benchmark_payload,
        "acquisition_function": "expected_improvement",
        "top_k": 2,
        "selection_criteria": [
            {
                "criterion_id": "criterion.fixture",
                "acquisition_function": "expected_improvement",
                "score_field": "score",
                "uncertainty_field": "uncertainty",
                "direction": "descending",
                "evidence_refs": [receipt.receipt_sha256],
                "rationale": "synthetic file scores",
            }
        ],
        "candidate_predictions": receipt.model_dump(mode="json"),
        "source_refs": ["source.synthetic"],
    }
    return payload, training


def test_candidate_prediction_import_is_available():
    assert callable(getattr(ml, "import_ml_candidate_predictions", None)), (
        "candidate file import is missing"
    )


def test_complete_pool_import_and_readonly_json_recovery(tmp_path):
    request, _, _ = candidate_case(tmp_path)
    before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in tmp_path.iterdir()}
    receipt = import_candidates(request)
    assert [row.candidate_ref for row in receipt.candidate_scores] == ["candidate.A", "candidate.B"]
    assert receipt.candidate_scores[1].identity_refs["structure_ref"] == "结构.B"
    assert receipt.model_execution_verified is False
    assert receipt.uncertainty_calibrated is False
    restored = ml.MlCandidatePredictionReceipt.model_validate_json(receipt.model_dump_json())
    assert ml.validate_ml_candidate_prediction_receipt(restored) == receipt
    assert before == {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in tmp_path.iterdir()}


@pytest.mark.parametrize(
    "field",
    [
        "candidate_pool_ref",
        "benchmark_id",
        "pool_artifact_ref",
        "pool_sha256",
        "evaluation_receipt_sha256",
        "dataset_ref",
        "dataset_content_hash",
        "dataset_validation_sha256",
        "feature_recipe_ref",
        "feature_recipe_sha256",
        "target_column",
        "model_artifact_ref",
        "model_sha256",
        "training_run_id",
        "training_profile_ref",
        "inference_run_id",
        "inference_profile_ref",
        "uncertainty_profile_ref",
        "selection_profile_ref",
        "acquisition_function",
        "target_unit",
        "score_unit",
        "uncertainty_kind",
        "identity_columns",
        "contract_version",
    ],
)
def test_context_mismatch_rejected_after_prediction_rehash(tmp_path, field):
    request, payload, _ = candidate_case(tmp_path)
    payload[field] = "wrong"
    rewrite_candidates(request, payload, tmp_path)
    with pytest.raises(ValueError):
        import_candidates(request)


@pytest.mark.parametrize("change", ["missing", "duplicate", "extra", "candidate", "row", "unknown"])
def test_exact_candidate_rows_required(tmp_path, change):
    request, payload, _ = candidate_case(tmp_path)
    if change == "missing":
        payload["predictions"].pop()
    elif change == "duplicate":
        payload["predictions"][1] = payload["predictions"][0]
    elif change == "extra":
        payload["predictions"].append(dict(payload["predictions"][0]))
    elif change == "candidate":
        payload["predictions"][0]["candidate_ref"] = "other"
    elif change == "row":
        payload["predictions"][0]["candidate_row_sha256"] = "a" * 64
    else:
        payload["predictions"][0]["ground_truth"] = 0
    rewrite_candidates(request, payload, tmp_path)
    with pytest.raises(ValueError):
        import_candidates(request)


@pytest.mark.parametrize("field", ["prediction", "score", "uncertainty"])
@pytest.mark.parametrize("value", [True, "0.1", None, float("nan"), float("inf")])
def test_nonfinite_or_coerced_predictions_rejected(tmp_path, field, value):
    request, payload, _ = candidate_case(tmp_path)
    payload["predictions"][0][field] = value
    rewrite_candidates(request, payload, tmp_path)
    with pytest.raises(ValueError):
        import_candidates(request)


def test_negative_uncertainty_rejected(tmp_path):
    request, payload, _ = candidate_case(tmp_path)
    payload["predictions"][0]["uncertainty"] = -0.1
    rewrite_candidates(request, payload, tmp_path)
    with pytest.raises(ValueError):
        import_candidates(request)


@pytest.mark.parametrize(
    "file", ["pool.csv", "candidate-predictions.json", "model.bin", "daily.csv", "predictions.json"]
)
def test_restore_rereads_every_original_source(tmp_path, file):
    request, _, _ = candidate_case(tmp_path)
    receipt = import_candidates(request)
    path = tmp_path / file
    path.write_bytes(path.read_bytes() + b"changed")
    with pytest.raises(ValueError):
        ml.validate_ml_candidate_prediction_receipt(receipt)


@pytest.mark.parametrize("field", ["max_pool_bytes", "max_prediction_bytes", "max_candidates"])
def test_resource_budgets(tmp_path, field):
    request, _, _ = candidate_case(tmp_path)
    request[field] = 1
    with pytest.raises(ValueError, match="budget"):
        import_candidates(request)


def test_ranking_consumes_file_rows_and_cannot_substitute_scores(tmp_path):
    request, _, daily = candidate_case(tmp_path)
    receipt = import_candidates(request)
    payload, _ = ranking_request(request, daily)
    ranking = ml.MlActiveLearningBridgeRequest.model_validate_json(json.dumps(payload))
    bridge = ml.build_ml_active_learning_bridge(ranking)
    assert bridge.ranked_candidate_refs == ["candidate.A", "candidate.B"]
    binding = bridge.campaign_task_proposals[0].prediction_provenance.candidate_prediction_binding
    assert binding.candidate.candidate_ref == "candidate.A"
    assert binding.candidate.identity_refs["structure_ref"] == "structure.A"
    assert (
        binding.feature_recipe_ref
        == receipt.request.evaluation_receipt.request.dataset_snapshot.feature_recipe.recipe_id
    )
    assert binding.feature_recipe_sha256 == HELPERS["_sha"](
        receipt.request.evaluation_receipt.request.dataset_snapshot.feature_recipe.model_dump(
            mode="json"
        )
    )
    assert (
        binding.model_artifact_ref
        == receipt.request.evaluation_receipt.request.model_artifact.artifact_id
    )
    assert (
        binding.model_artifact_sha256
        == receipt.request.evaluation_receipt.request.model_artifact.sha256
    )
    payload["benchmark_payload"]["candidate_scores"][0]["score"] = 0
    with pytest.raises(ValueError):
        ml.MlActiveLearningBridgeRequest.model_validate_json(json.dumps(payload))


@pytest.mark.parametrize(
    "change", ["duplicate", "empty_identity", "empty_feature", "target", "split", "missing_feature"]
)
def test_pool_schema_and_identity_rejected(tmp_path, change):
    request, payload, _ = candidate_case(tmp_path)
    path = tmp_path / "pool.csv"
    text = path.read_text()
    if change == "duplicate":
        text = text.replace("candidate.B", "candidate.A")
    elif change == "empty_identity":
        text = text.replace("structure.A", " ")
    elif change == "empty_feature":
        text = text.replace("reaction.A,1", "reaction.A,")
    elif change == "missing_feature":
        text = text.replace("feature", "wrong")
    else:
        rows = list(csv.DictReader(io.StringIO(text)))
        out = io.StringIO()
        writer = csv.DictWriter(out, fieldnames=[*rows[0], change])
        writer.writeheader()
        writer.writerows({**r, change: "0"} for r in rows)
        text = out.getvalue()
    path.write_text(text)
    request["pool_artifact"] = HELPERS["_artifact"](
        path, "pool.fixture.csv", "input", "run.pool.fixture"
    )
    payload["pool_sha256"] = request["pool_artifact"]["sha256"]
    rewrite_candidates(request, payload, tmp_path)
    with pytest.raises(ValueError):
        import_candidates(request)


@pytest.mark.parametrize(
    "field,value",
    [
        ("identity_columns", []),
        ("identity_columns", ["feature"]),
        ("identity_columns", ["structure_ref", "structure_ref"]),
        ("source_refs", [" "]),
        ("max_candidates", True),
        ("unknown", "value"),
    ],
)
def test_request_contract_rejected(tmp_path, field, value):
    request, _, _ = candidate_case(tmp_path)
    request[field] = value
    with pytest.raises(ValueError):
        import_candidates(request)


def test_recovery_rederives_content_not_only_receipt_hash(tmp_path):
    request, _, _ = candidate_case(tmp_path)
    receipt = import_candidates(request)
    raw = receipt.model_dump(mode="json")
    raw["candidate_scores"][0]["score"] = 0
    raw["receipt_sha256"] = HELPERS["_sha"]({k: v for k, v in raw.items() if k != "receipt_sha256"})
    copied = ml.MlCandidatePredictionReceipt.model_validate_json(json.dumps(raw))
    with pytest.raises(ValueError, match="drift"):
        ml.validate_ml_candidate_prediction_receipt(copied)


@pytest.mark.parametrize(
    "old,new", [("structure.A", "structure.changed"), ("reaction.A,1", "reaction.A,9")]
)
def test_rehashed_pool_identity_or_features_still_require_matching_prediction_rows(
    tmp_path, old, new
):
    request, payload, _ = candidate_case(tmp_path)
    path = tmp_path / "pool.csv"
    path.write_text(path.read_text().replace(old, new))
    request["pool_artifact"] = HELPERS["_artifact"](
        path, "pool.fixture.csv", "input", "run.pool.fixture"
    )
    payload["pool_sha256"] = request["pool_artifact"]["sha256"]
    rewrite_candidates(request, payload, tmp_path)
    with pytest.raises(ValueError, match="row hash"):
        import_candidates(request)


def test_read_race_after_core_verification_rejected(tmp_path, monkeypatch):
    import chem_compute_ml.candidate_predictions as importer

    request, _, _ = candidate_case(tmp_path)
    original = importer.verify_artifact_file

    def verify_then_change(artifact):
        path = original(artifact)
        if artifact.artifact_id == "predictions.candidates.fixture":
            path.write_bytes(path.read_bytes().replace(b"0.9", b"0.1"))
        return path

    monkeypatch.setattr(importer, "verify_artifact_file", verify_then_change)
    with pytest.raises(ValueError, match="changed"):
        import_candidates(request)


def test_test_set_metrics_cannot_be_used_for_candidate_selection(tmp_path):
    request, _, _ = candidate_case(tmp_path)
    request["evaluation_receipt"]["request"]["split_name"] = "test"
    with pytest.raises(ValueError, match="validation"):
        import_candidates(request)


@pytest.mark.parametrize(
    "change", ["pool", "evaluation", "metrics", "acquisition", "score_field", "binding"]
)
def test_ranking_binding_drift_rejected(tmp_path, change):
    request, _, daily = candidate_case(tmp_path)
    payload, _ = ranking_request(request, daily)
    if change == "pool":
        payload["candidate_pool_ref"] = "wrong"
    elif change == "evaluation":
        payload["training_preview"].pop("prediction_evaluation")
    elif change == "metrics":
        payload["benchmark_payload"]["metrics"]["mae"] = 0
    elif change == "acquisition":
        payload["candidate_predictions"]["request"]["acquisition_function"] = "wrong"
    elif change == "score_field":
        payload["selection_criteria"][0]["score_field"] = "prediction"
    else:
        payload["candidate_predictions"]["receipt_sha256"] = "a" * 64
    with pytest.raises(ValueError):
        ml.build_ml_active_learning_bridge(
            ml.MlActiveLearningBridgeRequest.model_validate_json(json.dumps(payload))
        )


def test_rank_archive_and_queue_preserve_candidate_input_binding(tmp_path):
    from datetime import UTC, datetime

    from chem_compute_campaign import bind_ml_campaign_proposal_to_queue
    from chem_compute_core import DomainRef, SqliteQueueConsumer
    from chem_compute_ops import SqliteDurableStateStore

    request, _, daily = candidate_case(tmp_path)
    payload, _ = ranking_request(request, daily)
    ranking = ml.MlActiveLearningBridgeRequest.model_validate_json(json.dumps(payload))
    database = tmp_path / "rankings.sqlite"
    bridge = ml.persist_ml_active_learning_bridge(
        ranking,
        state_store=SqliteDurableStateStore(database_path=database),
        recorded_at=datetime.now(UTC),
    )
    assert (
        ml.read_ml_active_learning_bridge(
            ranking.request_id, state_store=SqliteDurableStateStore(database_path=database)
        )
        == bridge
    )
    queue_path = tmp_path / "queue.sqlite"
    record = bind_ml_campaign_proposal_to_queue(
        proposal=bridge.campaign_task_proposals[0],
        campaign_id="campaign.fixture",
        graph_id="graph.fixture",
        queue_consumer=SqliteQueueConsumer(database_path=queue_path),
        authorization_ref=DomainRef(ref_type="authorization", ref_id="auth.fixture"),
        decision_package_ref=DomainRef(ref_type="research_decision", ref_id="decision.fixture"),
        engine_family="vasp",
        runner_profile_ref="runner.fixture",
    )
    restored = SqliteQueueConsumer(database_path=queue_path).get_task(record.spec.task_id)
    assert restored == record
    binding = restored.spec.task_payload["prediction_provenance"]["candidate_prediction_binding"]
    assert binding["candidate"]["identity_refs"]["structure_ref"] == "structure.A"
    assert binding["prediction_sha256"] == request["prediction_artifact"]["sha256"]
    assert (
        restored.spec.task_payload["prediction_provenance"]["evaluation_receipt_sha256"]
        == binding["evaluation_receipt_sha256"]
    )
    (tmp_path / "pool.csv").write_text("changed")
    with pytest.raises(ValueError):
        ml.read_ml_active_learning_bridge(
            ranking.request_id, state_store=SqliteDurableStateStore(database_path=database)
        )


@pytest.mark.parametrize("representation", ["mapping", "copied_model"])
@pytest.mark.parametrize(
    "field,value",
    [("candidate_ref", "candidate.other"), ("selection_score", 123.0), ("uncertainty", 456.0)],
)
def test_queue_rejects_candidate_summary_drift_before_access(
    tmp_path, representation, field, value
):
    from chem_compute_campaign import bind_ml_campaign_proposal_to_queue
    from chem_compute_core import DomainRef, InMemoryQueueConsumer

    request, _, daily = candidate_case(tmp_path)
    payload, _ = ranking_request(request, daily)
    bridge = ml.build_ml_active_learning_bridge(
        ml.MlActiveLearningBridgeRequest.model_validate_json(json.dumps(payload))
    )
    original = bridge.campaign_task_proposals[0]
    if representation == "mapping":
        proposal = original.model_dump(mode="json")
        proposal[field] = value
    else:
        proposal = original.model_copy(update={field: value})

    class ObservedQueue(InMemoryQueueConsumer):
        access_count = 0

        def get_task(self, task_id):
            self.access_count += 1
            return super().get_task(task_id)

        def enqueue_task(self, spec):
            self.access_count += 1
            return super().enqueue_task(spec)

    queue = ObservedQueue()
    with pytest.raises(ValueError, match="candidate prediction"):
        bind_ml_campaign_proposal_to_queue(
            proposal=proposal,
            campaign_id="campaign.fixture",
            graph_id="graph.fixture",
            queue_consumer=queue,
            authorization_ref=DomainRef(ref_type="authorization", ref_id="auth.fixture"),
            decision_package_ref=DomainRef(ref_type="research_decision", ref_id="decision.fixture"),
            engine_family="vasp",
            runner_profile_ref="runner.fixture",
        )
    assert queue.access_count == 0


def test_queue_rejects_evaluation_receipt_binding_drift_after_provenance_rehash(tmp_path):
    from chem_compute_core.durable_state import durable_state_payload_sha256

    from chem_compute_campaign import bind_ml_campaign_proposal_to_queue
    from chem_compute_core import DomainRef, InMemoryQueueConsumer

    request, _, daily = candidate_case(tmp_path)
    payload, _ = ranking_request(request, daily)
    bridge = ml.build_ml_active_learning_bridge(
        ml.MlActiveLearningBridgeRequest.model_validate_json(json.dumps(payload))
    )
    proposal = bridge.campaign_task_proposals[0].model_dump(mode="json")
    lineage = proposal["prediction_provenance"]
    lineage["candidate_prediction_binding"]["evaluation_receipt_sha256"] = "f" * 64
    proposal["prediction_provenance_sha256"] = durable_state_payload_sha256(lineage)

    queue = InMemoryQueueConsumer()
    with pytest.raises(ValueError, match="evaluation receipt"):
        bind_ml_campaign_proposal_to_queue(
            proposal=proposal,
            campaign_id="campaign.fixture",
            graph_id="graph.fixture",
            queue_consumer=queue,
            authorization_ref=DomainRef(ref_type="authorization", ref_id="auth.fixture"),
            decision_package_ref=DomainRef(ref_type="research_decision", ref_id="decision.fixture"),
            engine_family="vasp",
            runner_profile_ref="runner.fixture",
        )


def test_queue_rejects_model_reference_drift_after_provenance_rehash(tmp_path):
    from chem_compute_core.durable_state import durable_state_payload_sha256

    from chem_compute_campaign import bind_ml_campaign_proposal_to_queue
    from chem_compute_core import DomainRef, InMemoryQueueConsumer

    request, _, daily = candidate_case(tmp_path)
    payload, _ = ranking_request(request, daily)
    bridge = ml.build_ml_active_learning_bridge(
        ml.MlActiveLearningBridgeRequest.model_validate_json(json.dumps(payload))
    )
    proposal = bridge.campaign_task_proposals[0].model_dump(mode="json")
    lineage = proposal["prediction_provenance"]
    lineage["model_artifact_ref"] = "artifact.forged.model"
    proposal["prediction_provenance_sha256"] = durable_state_payload_sha256(lineage)

    with pytest.raises(ValueError, match="model"):
        bind_ml_campaign_proposal_to_queue(
            proposal=proposal,
            campaign_id="campaign.fixture",
            graph_id="graph.fixture",
            queue_consumer=InMemoryQueueConsumer(),
            authorization_ref=DomainRef(ref_type="authorization", ref_id="auth.fixture"),
            decision_package_ref=DomainRef(ref_type="research_decision", ref_id="decision.fixture"),
            engine_family="vasp",
            runner_profile_ref="runner.fixture",
        )


@pytest.mark.parametrize("location", ["provenance", "binding"])
@pytest.mark.parametrize("field", ["feature_recipe_sha256", "model_artifact_sha256"])
def test_queue_rejects_model_or_feature_digest_drift_after_provenance_rehash(
    tmp_path, location, field
):
    from chem_compute_core.durable_state import durable_state_payload_sha256

    from chem_compute_campaign import bind_ml_campaign_proposal_to_queue
    from chem_compute_core import DomainRef, InMemoryQueueConsumer

    request, _, daily = candidate_case(tmp_path)
    payload, _ = ranking_request(request, daily)
    bridge = ml.build_ml_active_learning_bridge(
        ml.MlActiveLearningBridgeRequest.model_validate_json(json.dumps(payload))
    )
    proposal = bridge.campaign_task_proposals[0].model_dump(mode="json")
    lineage = proposal["prediction_provenance"]
    target = lineage if location == "provenance" else lineage["candidate_prediction_binding"]
    target[field] = "f" * 64
    proposal["prediction_provenance_sha256"] = durable_state_payload_sha256(lineage)

    with pytest.raises(ValueError, match=r"model|feature"):
        bind_ml_campaign_proposal_to_queue(
            proposal=proposal,
            campaign_id="campaign.fixture",
            graph_id="graph.fixture",
            queue_consumer=InMemoryQueueConsumer(),
            authorization_ref=DomainRef(ref_type="authorization", ref_id="auth.fixture"),
            decision_package_ref=DomainRef(ref_type="research_decision", ref_id="decision.fixture"),
            engine_family="vasp",
            runner_profile_ref="runner.fixture",
        )


def test_prediction_provenance_recovery_rejects_evaluation_receipt_binding_drift(tmp_path):
    request, _, daily = candidate_case(tmp_path)
    payload, _ = ranking_request(request, daily)
    bridge = ml.build_ml_active_learning_bridge(
        ml.MlActiveLearningBridgeRequest.model_validate_json(json.dumps(payload))
    )
    provenance = bridge.campaign_task_proposals[0].prediction_provenance.model_dump(mode="json")
    provenance["candidate_prediction_binding"]["evaluation_receipt_sha256"] = "f" * 64

    with pytest.raises(ValueError, match="evaluation receipt"):
        ml.MlPredictionProvenance.model_validate_json(json.dumps(provenance))


def test_new_source_process_candidate_recovery(tmp_path):
    request, _, _ = candidate_case(tmp_path)
    receipt = import_candidates(request)
    path = tmp_path / "receipt.json"
    path.write_text(receipt.model_dump_json())
    script = tmp_path / "replay.py"
    source = "import sys\nfrom pathlib import Path\nimport chem_compute_ml as ml\nr=ml.MlCandidatePredictionReceipt.model_validate_json(Path(sys.argv[1]).read_text())\nprint(ml.validate_ml_candidate_prediction_receipt(r).receipt_sha256)\n"
    compile(source, str(script), "exec")
    script.write_text(source)
    result = subprocess.run(
        [sys.executable, str(script), str(path)], capture_output=True, text=True, timeout=30
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == receipt.receipt_sha256


def _label_identity_case(tmp_path):
    request, payload, daily = candidate_case(tmp_path)
    spec = {
        "contract_version": "chem_compute_ml.candidate_label_identity.v1",
        "reaction_column": "reaction_ref",
        "structure_columns": ["structure_ref"],
    }
    request["label_identity_spec"] = spec
    payload["label_identity_spec"] = dict(spec)
    rewrite_candidates(request, payload, tmp_path)
    return request, payload, daily


def test_label_identity_roles_recover_and_survive_ranking(tmp_path):
    request, _, daily = _label_identity_case(tmp_path)
    receipt = import_candidates(request)
    assert isinstance(receipt.request.label_identity_spec, ml.MlCandidateLabelIdentitySpec)
    restored = ml.MlCandidatePredictionReceipt.model_validate_json(receipt.model_dump_json())
    assert ml.validate_ml_candidate_prediction_receipt(restored) == receipt
    ranking, _ = ranking_request(request, daily)
    bridge = ml.build_ml_active_learning_bridge(
        ml.MlActiveLearningBridgeRequest.model_validate_json(json.dumps(ranking))
    )
    binding = bridge.campaign_task_proposals[0].prediction_provenance.candidate_prediction_binding
    assert binding.label_identity_spec == receipt.request.label_identity_spec


def test_candidate_provenance_recovery_rejects_erased_required_binding(tmp_path):
    request, _, daily = _label_identity_case(tmp_path)
    ranking, _ = ranking_request(request, daily)
    bridge = ml.build_ml_active_learning_bridge(
        ml.MlActiveLearningBridgeRequest.model_validate_json(json.dumps(ranking))
    )
    provenance = bridge.campaign_task_proposals[0].prediction_provenance.model_dump(mode="json")
    assert provenance["candidate_prediction_binding_required"] is True
    provenance.pop("candidate_prediction_binding")
    with pytest.raises(ValueError, match="requires its candidate prediction binding"):
        ml.MlPredictionProvenance.model_validate_json(json.dumps(provenance))


@pytest.mark.parametrize(
    "field,value",
    [
        ("contract_version", "unknown"),
        ("reaction_column", ""),
        ("reaction_column", " reaction_ref"),
        ("reaction_column", "feature"),
        ("reaction_column", "missing"),
        ("reaction_column", "structure_ref"),
        ("structure_columns", []),
        ("structure_columns", ["structure_ref", "structure_ref"]),
        ("structure_columns", ["reaction_ref"]),
        ("structure_columns", ["missing"]),
        ("structure_columns", ["structure_ref "]),
        ("structure_columns", "structure_ref"),
        ("structure_columns", [1]),
        ("unknown", "injected"),
    ],
)
def test_invalid_or_undeclared_label_roles_rejected(tmp_path, field, value):
    request, _, _ = _label_identity_case(tmp_path)
    request["label_identity_spec"][field] = value
    with pytest.raises(ValueError):
        import_candidates(request)


@pytest.mark.parametrize("change", ["missing", "different", "unexpected"])
def test_label_roles_must_be_bound_in_prediction_file(tmp_path, change):
    request, payload, _ = _label_identity_case(tmp_path)
    if change == "missing":
        payload.pop("label_identity_spec")
    elif change == "different":
        payload["label_identity_spec"] = {
            **payload["label_identity_spec"],
            "reaction_column": "other",
        }
    else:
        request.pop("label_identity_spec")
    rewrite_candidates(request, payload, tmp_path)
    with pytest.raises(ValueError, match="context binding"):
        import_candidates(request)


def test_role_changes_cannot_be_recovered_by_only_rehashing_receipt(tmp_path):
    request, _, _ = _label_identity_case(tmp_path)
    raw = import_candidates(request).model_dump(mode="json")
    raw["request"]["label_identity_spec"].update(
        reaction_column="structure_ref", structure_columns=["reaction_ref"]
    )
    raw["receipt_sha256"] = HELPERS["_sha"]({k: v for k, v in raw.items() if k != "receipt_sha256"})
    with pytest.raises(ValueError, match="context binding"):
        ml.validate_ml_candidate_prediction_receipt(
            ml.MlCandidatePredictionReceipt.model_validate_json(json.dumps(raw))
        )


@pytest.mark.parametrize("identity", ["reaction_ref", "structure_ref"])
def test_label_role_values_cannot_have_hidden_whitespace(tmp_path, identity):
    request, payload, _ = _label_identity_case(tmp_path)
    path = tmp_path / "pool.csv"
    rows = list(csv.DictReader(io.StringIO(path.read_text())))
    rows[0][identity] = " " + rows[0][identity]
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    path.write_text(stream.getvalue())
    request["pool_artifact"] = HELPERS["_artifact"](path, "pool.fixture.csv", "input", "run.pool")
    payload["pool_sha256"] = request["pool_artifact"]["sha256"]
    payload["predictions"][0]["candidate_row_sha256"] = HELPERS["_sha"](rows[0])
    rewrite_candidates(request, payload, tmp_path)
    with pytest.raises(ValueError, match="trimmed"):
        import_candidates(request)


def test_unattached_roles_preserve_original_request_and_binding_shape(tmp_path):
    request, _, daily = candidate_case(tmp_path)
    receipt = import_candidates(request)
    assert "label_identity_spec" not in receipt.request.model_dump(mode="json")
    payload, _ = ranking_request(request, daily)
    bridge = ml.build_ml_active_learning_bridge(
        ml.MlActiveLearningBridgeRequest.model_validate_json(json.dumps(payload))
    )
    binding = bridge.campaign_task_proposals[0].prediction_provenance.candidate_prediction_binding
    assert "label_identity_spec" not in binding.model_dump(mode="json")


def test_import_refuses_duplicate_structures_in_distinct_role_columns(tmp_path):
    request, payload, _ = _label_identity_case(tmp_path)
    path = tmp_path / "pool.csv"
    rows = list(csv.DictReader(io.StringIO(path.read_text())))
    for row in rows:
        row["other_structure"] = row["structure_ref"]
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    path.write_text(stream.getvalue())
    request["pool_artifact"] = HELPERS["_artifact"](path, "pool.fixture.csv", "input", "run.pool")
    request["identity_columns"].append("other_structure")
    request["label_identity_spec"]["structure_columns"].append("other_structure")
    payload["identity_columns"] = request["identity_columns"]
    payload["label_identity_spec"] = request["label_identity_spec"]
    payload["pool_sha256"] = request["pool_artifact"]["sha256"]
    for prediction, row in zip(payload["predictions"], rows, strict=True):
        prediction["candidate_row_sha256"] = HELPERS["_sha"](row)
    rewrite_candidates(request, payload, tmp_path)
    with pytest.raises(ValueError, match="distinct"):
        import_candidates(request)
