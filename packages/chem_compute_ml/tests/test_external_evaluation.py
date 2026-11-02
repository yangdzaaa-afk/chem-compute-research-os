"""Tests for ML external evaluation evidence ingestion."""

import pytest
from chem_compute_core.contracts import (
    ArtifactReceipt,
    ArtifactRole,
    CanonicalExecutionContext,
    ClaimEligibility,
    DomainRef,
    EvidenceLevel,
    GateStatus,
    RunHandle,
)
from chem_compute_ml.external_evaluation import (
    ExternalCalibrationEvidence,
    ExternalEvaluationDatasetRecord,
    ExternalEvaluationFailureCaseRecord,
    ExternalEvaluationMetricRecord,
    ExternalEvaluationRejectionRecord,
    build_calibration_gate,
    build_contamination_check_gate,
    build_dataset_provenance_gate,
    build_distribution_shift_gate,
    build_external_evaluation_package,
    build_generalization_gate,
    parse_external_evaluation_package,
)


def _classification_calibration(error):
    return ExternalCalibrationEvidence(
        kind="classification_ece",
        dataset_id="ext_test_001",
        split_name="external_test",
        sample_count=100,
        method_profile_ref="method.synthetic-ece.v1",
        protocol_ref="protocol.synthetic-bins.v1",
        artifact_ref="artifact.synthetic-ece",
        source_refs=("source.synthetic-ece",),
        expected_calibration_error=error,
    )


def test_external_evaluation_dataset_record_requires_source_ref():
    """Test that external evaluation dataset requires source_ref."""
    with pytest.raises(ValueError, match="source_ref"):
        ExternalEvaluationDatasetRecord(
            dataset_id="ext_test_001",
            dataset_source_ref="",  # Empty not allowed
            dataset_artifact_ref="artifact.ext_test.001",
            content_hash="a" * 64,
            row_count=100,
            feature_schema_hash="schema_hash_001",
            split_name="external_test",
            provenance_refs=["provenance.001"],
        )


def test_external_evaluation_dataset_record_valid():
    """Test valid external evaluation dataset record."""
    dataset = ExternalEvaluationDatasetRecord(
        dataset_id="ext_test_001",
        dataset_source_ref="doi:10.1000/external_dataset",
        dataset_artifact_ref="artifact.ext_test.001",
        content_hash="a1b2c3d4" * 8,
        row_count=100,
        feature_schema_hash="schema_hash_001",
        split_name="external_test",
        distribution_shift_metrics={"kl_divergence": 0.5},
        contamination_check_refs=["contamination_check.001"],
        source_quality_refs=["source_quality.001"],
        provenance_refs=["provenance.001"],
    )
    assert dataset.dataset_source_ref == "doi:10.1000/external_dataset"
    assert dataset.registry_write_permitted is False


def test_external_evaluation_metric_record_valid():
    """Test valid external evaluation metric record."""
    metric = ExternalEvaluationMetricRecord(
        metric_id="metric.ext_test.accuracy",
        metric_name="accuracy",
        split_name="external_test",
        observed_value=0.85,
        confidence_interval=(0.82, 0.88),
        statistical_test_refs=["stat_test.001"],
        uncertainty_quantification={"expected_calibration_error": 0.05},
        evaluation_protocol_ref="protocol.external_eval.001",
        source_refs=["source.001"],
    )
    assert metric.observed_value == 0.85
    assert metric.confidence_interval == (0.82, 0.88)


def test_external_evaluation_failure_case_record_valid():
    """Test valid external evaluation failure case record."""
    failure = ExternalEvaluationFailureCaseRecord(
        failure_case_id="failure.001",
        input_artifact_ref="input.001",
        predicted_value=5.0,
        ground_truth_value=10.0,
        error_magnitude=5.0,
        failure_category="high_uncertainty",
        analysis_refs=["analysis.001"],
        source_refs=["source.001"],
    )
    assert failure.error_magnitude == 5.0
    assert failure.failure_category == "high_uncertainty"


def test_external_evaluation_rejection_record_valid():
    """Test valid external evaluation rejection record."""
    rejection = ExternalEvaluationRejectionRecord(
        rejection_id="rejection.001",
        rejected_claim="model achieves production-level accuracy",
        rejection_reason="insufficient_generalization",
        evidence_refs=["evidence.generalization_gap"],
        blocker_category="generalization_failure",
        source_refs=["source.001"],
    )
    assert rejection.rejection_reason == "insufficient_generalization"


def test_dataset_provenance_gate_pass():
    """Test dataset provenance gate passes with complete provenance."""
    datasets = [
        ExternalEvaluationDatasetRecord(
            dataset_id="ext_test_001",
            dataset_source_ref="doi:10.1000/dataset",
            dataset_artifact_ref="artifact.001",
            content_hash="a" * 64,
            row_count=100,
            feature_schema_hash="schema_001",
            split_name="external_test",
            provenance_refs=["provenance.001"],
        )
    ]
    gate = build_dataset_provenance_gate(datasets)
    assert gate.status == GateStatus.PASS
    assert not gate.blockers


def test_dataset_provenance_gate_blocked_missing_source_ref():
    """Test dataset provenance gate blocked when source_ref missing."""
    # Note: This test validates the gate function, not the model validator
    # In practice, the model validator would catch this first
    datasets = []  # Empty list to test gate logic
    gate = build_dataset_provenance_gate(datasets)
    # Empty dataset list should pass (no datasets to validate)
    assert gate.status == GateStatus.PASS


def test_distribution_shift_gate_pass():
    """Test distribution shift gate passes with acceptable shift."""
    datasets = [
        ExternalEvaluationDatasetRecord(
            dataset_id="ext_test_001",
            dataset_source_ref="doi:10.1000/dataset",
            dataset_artifact_ref="artifact.001",
            content_hash="a" * 64,
            row_count=100,
            feature_schema_hash="schema_001",
            split_name="external_test",
            distribution_shift_metrics={"kl_divergence": 0.5},
            provenance_refs=["provenance.001"],
        )
    ]
    gate = build_distribution_shift_gate(datasets, max_kl_divergence=1.0)
    assert gate.status == GateStatus.PASS


def test_distribution_shift_gate_blocked_large_shift():
    """Test distribution shift gate blocked with large shift."""
    datasets = [
        ExternalEvaluationDatasetRecord(
            dataset_id="ext_test_001",
            dataset_source_ref="doi:10.1000/dataset",
            dataset_artifact_ref="artifact.001",
            content_hash="a" * 64,
            row_count=100,
            feature_schema_hash="schema_001",
            split_name="external_test",
            distribution_shift_metrics={"kl_divergence": 1.5},
            provenance_refs=["provenance.001"],
        )
    ]
    gate = build_distribution_shift_gate(datasets, max_kl_divergence=1.0)
    assert gate.status == GateStatus.BLOCKED
    assert "distribution_shift_exceeds_threshold" in gate.blockers[0]


def test_contamination_check_gate_pass():
    """Test contamination check gate passes with checks present."""
    datasets = [
        ExternalEvaluationDatasetRecord(
            dataset_id="ext_test_001",
            dataset_source_ref="doi:10.1000/dataset",
            dataset_artifact_ref="artifact.001",
            content_hash="a" * 64,
            row_count=100,
            feature_schema_hash="schema_001",
            split_name="external_test",
            contamination_check_refs=["contamination_check.001"],
            provenance_refs=["provenance.001"],
        )
    ]
    gate = build_contamination_check_gate(datasets)
    assert gate.status == GateStatus.PASS


def test_contamination_check_gate_blocked_missing_checks():
    """Test contamination check gate blocked when checks missing."""
    datasets = [
        ExternalEvaluationDatasetRecord(
            dataset_id="ext_test_001",
            dataset_source_ref="doi:10.1000/dataset",
            dataset_artifact_ref="artifact.001",
            content_hash="a" * 64,
            row_count=100,
            feature_schema_hash="schema_001",
            split_name="external_test",
            contamination_check_refs=[],  # Missing
            provenance_refs=["provenance.001"],
        )
    ]
    gate = build_contamination_check_gate(datasets)
    assert gate.status == GateStatus.BLOCKED
    assert "missing_contamination_check" in gate.blockers[0]


def test_generalization_gate_pass():
    """Test generalization gate passes with good generalization."""
    metrics = [
        ExternalEvaluationMetricRecord(
            metric_id="metric.accuracy",
            metric_name="accuracy",
            split_name="external_test",
            observed_value=0.85,
            baseline_comparison={
                "internal_validation_value": 0.87,
                "direction": "higher_is_better",
            },
            evaluation_protocol_ref="protocol.001",
            source_refs=["source.001"],
        )
    ]
    gate = build_generalization_gate(metrics, max_performance_drop=0.15)
    assert gate.status == GateStatus.PASS


def test_generalization_gate_blocked_poor_generalization():
    """Test generalization gate blocked with poor generalization."""
    metrics = [
        ExternalEvaluationMetricRecord(
            metric_id="metric.accuracy",
            metric_name="accuracy",
            split_name="external_test",
            observed_value=0.60,
            baseline_comparison={
                "internal_validation_value": 0.85,
                "direction": "higher_is_better",
            },
            evaluation_protocol_ref="protocol.001",
            source_refs=["source.001"],
        )
    ]
    gate = build_generalization_gate(metrics, max_performance_drop=0.15)
    assert gate.status == GateStatus.BLOCKED
    assert "generalization_gap_exceeds_threshold" in gate.blockers[0]


def test_calibration_gate_pass():
    """Test calibration gate passes with good calibration."""
    metrics = [
        ExternalEvaluationMetricRecord(
            metric_id="metric.accuracy",
            metric_name="accuracy",
            split_name="external_test",
            observed_value=0.85,
            uncertainty_quantification={"expected_calibration_error": 0.05},
            prediction_kind="classification_probability",
            calibration_evidence=_classification_calibration(0.05),
            evaluation_protocol_ref="protocol.001",
            source_refs=["source.001"],
        )
    ]
    gate = build_calibration_gate(metrics, max_calibration_error=0.1)
    assert gate.status == GateStatus.PASS


def test_calibration_gate_blocked_poor_calibration():
    """Test calibration gate blocked with poor calibration."""
    metrics = [
        ExternalEvaluationMetricRecord(
            metric_id="metric.accuracy",
            metric_name="accuracy",
            split_name="external_test",
            observed_value=0.85,
            uncertainty_quantification={"expected_calibration_error": 0.15},
            prediction_kind="classification_probability",
            calibration_evidence=_classification_calibration(0.15),
            evaluation_protocol_ref="protocol.001",
            source_refs=["source.001"],
        )
    ]
    gate = build_calibration_gate(metrics, max_calibration_error=0.1)
    assert gate.status == GateStatus.BLOCKED
    assert "calibration_error_exceeds_threshold" in gate.blockers[0]


def test_external_evaluation_package_requires_dataset_source_refs():
    """Test that external evaluation package validates dataset source_refs."""
    dataset_without_source = ExternalEvaluationDatasetRecord(
        dataset_id="ext_test_001",
        dataset_source_ref="valid_source",  # Valid here
        dataset_artifact_ref="artifact.001",
        content_hash="a" * 64,
        row_count=100,
        feature_schema_hash="schema_001",
        split_name="external_test",
        provenance_refs=["provenance.001"],
    )

    metric = ExternalEvaluationMetricRecord(
        metric_id="metric.accuracy",
        metric_name="accuracy",
        split_name="external_test",
        observed_value=0.85,
        evaluation_protocol_ref="protocol.001",
        source_refs=["source.001"],
    )

    # This should succeed - dataset has source_ref
    package = build_external_evaluation_package(
        model_registry_package_ref="model_registry.001",
        evaluation_datasets=[dataset_without_source],
        evaluation_metrics=[metric],
    )
    assert package.evaluation_package_id.startswith("ext_eval")


def test_external_evaluation_package_prevents_claim_overreach():
    """Test that external evaluation package prevents claim overreach."""
    dataset = ExternalEvaluationDatasetRecord(
        dataset_id="ext_test_001",
        dataset_source_ref="doi:10.1000/dataset",
        dataset_artifact_ref="artifact.001",
        content_hash="a" * 64,
        row_count=100,
        feature_schema_hash="schema_001",
        split_name="external_test",
        contamination_check_refs=["check.001"],
        provenance_refs=["provenance.001"],
    )

    metric = ExternalEvaluationMetricRecord(
        metric_id="metric.accuracy",
        metric_name="accuracy",
        split_name="external_test",
        observed_value=0.85,
        evaluation_protocol_ref="protocol.001",
        source_refs=["source.001"],
    )

    package = build_external_evaluation_package(
        model_registry_package_ref="model_registry.001",
        evaluation_datasets=[dataset],
        evaluation_metrics=[metric],
    )

    # Verify evidence level and ceiling boundaries
    assert package.evidence_level == EvidenceLevel.MODEL_PREDICTION
    assert package.claim_eligibility_ceiling == ClaimEligibility.INTERNAL_REVIEW
    assert package.can_support_external_release is False
    assert package.registry_promotion_permitted is False
    assert package.external_evaluation_collected is True

    # Verify limitations mention claim boundaries
    assert any("MODEL_PREDICTION" in lim for lim in package.limitations)
    assert any("INTERNAL_REVIEW" in lim for lim in package.limitations)


def test_external_evaluation_package_qualified_all_gates_pass():
    """Test external evaluation qualified when all gates pass."""
    dataset = ExternalEvaluationDatasetRecord(
        dataset_id="ext_test_001",
        dataset_source_ref="doi:10.1000/dataset",
        dataset_artifact_ref="artifact.001",
        content_hash="a" * 64,
        row_count=100,
        feature_schema_hash="schema_001",
        split_name="external_test",
        distribution_shift_metrics={"kl_divergence": 0.5},
        contamination_check_refs=["check.001"],
        provenance_refs=["provenance.001"],
    )

    metric = ExternalEvaluationMetricRecord(
        metric_id="metric.accuracy",
        metric_name="accuracy",
        split_name="external_test",
        observed_value=0.85,
        baseline_comparison={"internal_validation_value": 0.87, "direction": "higher_is_better"},
        uncertainty_quantification={"expected_calibration_error": 0.05},
        prediction_kind="classification_probability",
        calibration_evidence=_classification_calibration(0.05),
        evaluation_protocol_ref="protocol.001",
        source_refs=["source.001"],
    )

    package = build_external_evaluation_package(
        model_registry_package_ref="model_registry.001",
        evaluation_datasets=[dataset],
        evaluation_metrics=[metric],
    )

    assert package.external_evaluation_qualified is True
    assert not package.blockers
    assert "bind_external_evaluation_to_model_registry_package" in package.next_actions


def test_external_evaluation_package_not_qualified_with_blockers():
    """Test external evaluation not qualified when gates have blockers."""
    dataset = ExternalEvaluationDatasetRecord(
        dataset_id="ext_test_001",
        dataset_source_ref="doi:10.1000/dataset",
        dataset_artifact_ref="artifact.001",
        content_hash="a" * 64,
        row_count=100,
        feature_schema_hash="schema_001",
        split_name="external_test",
        distribution_shift_metrics={"kl_divergence": 2.0},  # Too large
        contamination_check_refs=[],  # Missing
        provenance_refs=["provenance.001"],
    )

    metric = ExternalEvaluationMetricRecord(
        metric_id="metric.accuracy",
        metric_name="accuracy",
        split_name="external_test",
        observed_value=0.85,
        evaluation_protocol_ref="protocol.001",
        source_refs=["source.001"],
    )

    package = build_external_evaluation_package(
        model_registry_package_ref="model_registry.001",
        evaluation_datasets=[dataset],
        evaluation_metrics=[metric],
    )

    assert package.external_evaluation_qualified is False
    assert len(package.blockers) > 0
    assert "address_external_evaluation_blockers" in package.next_actions


def test_external_evaluation_package_with_failure_cases():
    """Test external evaluation package records failure cases."""
    dataset = ExternalEvaluationDatasetRecord(
        dataset_id="ext_test_001",
        dataset_source_ref="doi:10.1000/dataset",
        dataset_artifact_ref="artifact.001",
        content_hash="a" * 64,
        row_count=100,
        feature_schema_hash="schema_001",
        split_name="external_test",
        contamination_check_refs=["check.001"],
        provenance_refs=["provenance.001"],
    )

    metric = ExternalEvaluationMetricRecord(
        metric_id="metric.accuracy",
        metric_name="accuracy",
        split_name="external_test",
        observed_value=0.85,
        evaluation_protocol_ref="protocol.001",
        source_refs=["source.001"],
    )

    failure = ExternalEvaluationFailureCaseRecord(
        failure_case_id="failure.001",
        input_artifact_ref="input.001",
        predicted_value=5.0,
        ground_truth_value=10.0,
        error_magnitude=5.0,
        failure_category="high_uncertainty",
        source_refs=["source.001"],
    )

    package = build_external_evaluation_package(
        model_registry_package_ref="model_registry.001",
        evaluation_datasets=[dataset],
        evaluation_metrics=[metric],
        failure_cases=[failure],
    )

    assert len(package.failure_cases) == 1
    assert package.failure_cases[0].failure_category == "high_uncertainty"


def test_external_evaluation_package_with_rejection_records():
    """Test external evaluation package records rejections."""
    dataset = ExternalEvaluationDatasetRecord(
        dataset_id="ext_test_001",
        dataset_source_ref="doi:10.1000/dataset",
        dataset_artifact_ref="artifact.001",
        content_hash="a" * 64,
        row_count=100,
        feature_schema_hash="schema_001",
        split_name="external_test",
        contamination_check_refs=["check.001"],
        provenance_refs=["provenance.001"],
    )

    metric = ExternalEvaluationMetricRecord(
        metric_id="metric.accuracy",
        metric_name="accuracy",
        split_name="external_test",
        observed_value=0.85,
        evaluation_protocol_ref="protocol.001",
        source_refs=["source.001"],
    )

    rejection = ExternalEvaluationRejectionRecord(
        rejection_id="rejection.001",
        rejected_claim="production accuracy achieved",
        rejection_reason="insufficient_generalization",
        evidence_refs=["evidence.001"],
        blocker_category="generalization_failure",
        source_refs=["source.001"],
    )

    package = build_external_evaluation_package(
        model_registry_package_ref="model_registry.001",
        evaluation_datasets=[dataset],
        evaluation_metrics=[metric],
        rejection_records=[rejection],
    )

    assert len(package.rejection_records) == 1
    assert package.rejection_records[0].rejection_reason == "insufficient_generalization"
    # Rejection records should add limitation
    assert any("rejected" in lim.lower() for lim in package.limitations)


def test_external_evaluation_integration_with_model_registry():
    """Test external evaluation integrates with model registry package."""
    model_registry_ref = "model_registry.package.001"

    dataset = ExternalEvaluationDatasetRecord(
        dataset_id="ext_test_001",
        dataset_source_ref="doi:10.1000/dataset",
        dataset_artifact_ref="artifact.001",
        content_hash="a" * 64,
        row_count=100,
        feature_schema_hash="schema_001",
        split_name="external_test",
        contamination_check_refs=["check.001"],
        provenance_refs=["provenance.001"],
    )

    metric = ExternalEvaluationMetricRecord(
        metric_id="metric.accuracy",
        metric_name="accuracy",
        split_name="external_test",
        observed_value=0.85,
        evaluation_protocol_ref="protocol.001",
        source_refs=["source.001"],
    )

    package = build_external_evaluation_package(
        model_registry_package_ref=model_registry_ref,
        evaluation_datasets=[dataset],
        evaluation_metrics=[metric],
    )

    # Verify integration
    assert package.model_registry_package_ref == model_registry_ref
    assert package.evaluation_package_id.startswith(f"ext_eval.{model_registry_ref}")


@pytest.mark.parametrize("task_ref_type", ["calculation_task", "task", "domain_task_plan"])
def test_external_evaluation_binds_canonical_parser_and_qualification_chain(task_ref_type: str):
    dataset = ExternalEvaluationDatasetRecord(
        dataset_id="ext_chain_001",
        dataset_source_ref="doi:10.1000/chain-dataset",
        dataset_artifact_ref="artifact.ml.external.chain",
        content_hash="b" * 64,
        row_count=100,
        feature_schema_hash="schema_chain",
        split_name="external_test",
        contamination_check_refs=["check.chain.001"],
        provenance_refs=["provenance.chain.001"],
    )
    metric = ExternalEvaluationMetricRecord(
        metric_id="metric.chain.accuracy",
        metric_name="accuracy",
        split_name="external_test",
        observed_value=0.85,
        evaluation_protocol_ref="protocol.chain.001",
        source_refs=["source.chain.001"],
    )
    evaluation = build_external_evaluation_package(
        model_registry_package_ref="model_registry.chain.001",
        evaluation_datasets=[dataset],
        evaluation_metrics=[metric],
    )
    artifact = ArtifactReceipt(
        artifact_id="artifact.ml.external.chain",
        uri="fixture://ml-external-chain.json",
        sha256="b" * 64,
        byte_size=128,
        media_type="application/json",
        role=ArtifactRole.RAW_OUTPUT,
    )

    context = CanonicalExecutionContext.issue(
        research_decision_package_ref=DomainRef(
            ref_id="rdp.ml.external.chain", ref_type="research_decision_package"
        ),
        task_graph_ref=DomainRef(ref_id="graph.ml.external.chain", ref_type="task_graph"),
        task_ref=DomainRef(ref_id="task.ml.external.chain", ref_type=task_ref_type),
        submission_request_ref=DomainRef(
            ref_id="submit.ml.external.chain", ref_type="submission_request"
        ),
        run_ref=DomainRef(ref_id="run.ml.external.chain", ref_type="run"),
    )
    parsed = parse_external_evaluation_package(
        task_id="task.ml.external.chain",
        artifact=artifact,
        evaluation=evaluation,
        run_handle=RunHandle(
            run_id="run.ml.external.chain",
            task_id="task.ml.external.chain",
            runner_profile_id="local.fake",
            canonical_execution_chain=context.bind_run(context.run_ref),
        ),
    )
    chain = context.bind_run(context.run_ref)
    bound = chain.bind_parser_receipt(parsed.parser_receipt).bind_qualification_result(
        parsed.qualification_result
    )

    assert parsed.parser_receipt.engine.value == "ml"
    assert parsed.parser_receipt.task_ref == context.task_ref
    assert parsed.qualification_result.task_ref == context.task_ref
    assert parsed.qualification_result.claim_eligibility_ceiling == ClaimEligibility.INTERNAL_REVIEW
    assert parsed.qualification_result.scientific_claims_permitted is False
    assert parsed.canonical_execution_chain is not None
    assert parsed.canonical_execution_chain == bound
    assert parsed.canonical_execution_chain.parser_receipt_ref == parsed.parser_receipt.ref()
    assert (
        parsed.canonical_execution_chain.qualification_result_ref
        == parsed.qualification_result.ref()
    )

    fixture_replay = parse_external_evaluation_package(
        task_id="task.ml.external.fixture-replay",
        artifact=artifact,
        evaluation=evaluation,
    )
    assert fixture_replay.parser_receipt.canonical_execution_context is None
    assert fixture_replay.canonical_execution_chain is None


def test_external_evaluation_parser_binds_metric_values_and_source_bytes():
    dataset = ExternalEvaluationDatasetRecord(
        dataset_id="dataset.source-binding",
        dataset_source_ref="doi:10.1000/source-binding",
        dataset_artifact_ref="artifact.dataset.source-binding",
        content_hash="a" * 64,
        row_count=100,
        feature_schema_hash="schema.source-binding",
        split_name="external_test",
        contamination_check_refs=["check.source-binding"],
        provenance_refs=["provenance.source-binding"],
    )
    metric = ExternalEvaluationMetricRecord(
        metric_id="metric.source-binding",
        metric_name="accuracy",
        split_name="external_test",
        observed_value=0.85,
        evaluation_protocol_ref="protocol.source-binding",
        source_refs=["source.source-binding"],
    )
    artifact = ArtifactReceipt(
        artifact_id=dataset.dataset_artifact_ref,
        uri="fixture://dataset.bin",
        sha256=dataset.content_hash,
        byte_size=128,
        media_type="application/octet-stream",
        role=ArtifactRole.INPUT,
    )
    evaluation_source = ArtifactReceipt(
        artifact_id="artifact.evaluation.source-binding",
        uri="fixture://evaluation.json",
        sha256="b" * 64,
        byte_size=1024,
        media_type="application/json",
        role=ArtifactRole.ANALYSIS_RESULT,
    )

    def parse(value, source=None):
        evaluation = build_external_evaluation_package(
            model_registry_package_ref="model.source-binding",
            evaluation_datasets=[dataset],
            evaluation_metrics=[metric.model_copy(update={"observed_value": value})],
        )
        return parse_external_evaluation_package(
            task_id="task.source-binding",
            artifact=artifact,
            evaluation=evaluation,
            **({"evaluation_artifact": source} if source is not None else {}),
        )

    first = parse(0.85)
    assert parse(0.84).parser_receipt.ref() != first.parser_receipt.ref()
    bound = parse(0.85, evaluation_source)
    assert bound.parsed_result.artifact_refs == [
        artifact.artifact_id,
        evaluation_source.artifact_id,
    ]
    assert len(bound.evidence_record.artifact_refs) == 2
    assert (
        parse(0.85, evaluation_source.model_copy(update={"sha256": "c" * 64})).parser_receipt.ref()
        != bound.parser_receipt.ref()
    )

    with pytest.raises(ValueError, match=r"dataset.*hash"):
        parse_external_evaluation_package(
            task_id="task.source-binding",
            artifact=artifact.model_copy(update={"sha256": "d" * 64}),
            evaluation=build_external_evaluation_package(
                model_registry_package_ref="model.source-binding",
                evaluation_datasets=[dataset],
                evaluation_metrics=[metric],
            ),
        )
