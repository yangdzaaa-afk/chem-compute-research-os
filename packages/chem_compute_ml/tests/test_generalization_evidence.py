"""Only synthetic scalar evidence; no model is trained or executed."""

import json
from pathlib import Path

import pytest
import yaml
from chem_compute_core.contracts import (
    ArtifactReceipt,
    ArtifactRole,
    GateStatus,
    MethodProfile,
)
from chem_compute_ml.external_evaluation import (
    ExternalCalibrationEvidence,
    ExternalEvaluationDatasetRecord,
    ExternalEvaluationMetricRecord,
    ExternalEvaluationPackage,
    build_external_evaluation_package,
    build_generalization_gate,
    parse_external_evaluation_package,
)


def _metric(observed=0.5, internal=0.2, direction="lower_is_better", name="mae"):
    return ExternalEvaluationMetricRecord(
        metric_id=f"metric.{name}",
        metric_name=name,
        split_name="external_test",
        observed_value=observed,
        baseline_comparison={"internal_validation_value": internal, "direction": direction},
        evaluation_protocol_ref="protocol.synthetic.v1",
        source_refs=("source.synthetic",),
    )


def test_worsened_regression_error_cannot_pass_generalization():
    gate = build_generalization_gate([_metric()], max_performance_drop=0.15)
    assert gate.status == GateStatus.BLOCKED
    assert "generalization_gap_exceeds_threshold" in gate.blockers[0]


def test_missing_baseline_cannot_claim_generalization():
    metric = _metric().model_copy(update={"baseline_comparison": None})
    gate = build_generalization_gate([metric])
    assert gate.status == GateStatus.BLOCKED
    assert "missing_baseline" in gate.blockers[0]


@pytest.mark.parametrize(
    "direction,internal,external,status,drop",
    [
        ("lower_is_better", 100, 105, GateStatus.PASS, 0.05),
        ("lower_is_better", 100, 112, GateStatus.WARN, 0.12),
        ("lower_is_better", 100, 115, GateStatus.WARN, 0.15),
        ("lower_is_better", 100, 116, GateStatus.BLOCKED, 0.16),
        ("lower_is_better", 100, 50, GateStatus.PASS, -0.5),
        ("higher_is_better", 100, 95, GateStatus.PASS, 0.05),
        ("higher_is_better", 100, 88, GateStatus.WARN, 0.12),
        ("higher_is_better", 100, 85, GateStatus.WARN, 0.15),
        ("higher_is_better", 100, 84, GateStatus.BLOCKED, 0.16),
        ("higher_is_better", 100, 150, GateStatus.PASS, -0.5),
        ("higher_is_better", -100, -120, GateStatus.BLOCKED, 0.2),
        ("higher_is_better", -100, -90, GateStatus.PASS, -0.1),
        ("lower_is_better", -100, -80, GateStatus.BLOCKED, 0.2),
        ("lower_is_better", -100, -110, GateStatus.PASS, -0.1),
    ],
)
def test_direction_signed_baseline_improvement_and_threshold_boundaries(
    direction, internal, external, status, drop
):
    gate = build_generalization_gate([_metric(external, internal, direction)])
    assert gate.status == status
    assert gate.metrics["relative_drop.metric.mae"].value == pytest.approx(drop)
    assert gate.metrics["max_performance_drop"].value == 0.15
    assert gate.metrics["warning_fraction"].value == 0.7


@pytest.mark.parametrize("direction", [None, "auto", "lower", " lower_is_better", [], {}])
def test_metric_names_cannot_substitute_for_explicit_direction(direction):
    gate = build_generalization_gate([_metric(direction=direction, name="accuracy")])
    assert gate.status == GateStatus.BLOCKED
    assert "explicit_metric_direction_required" in gate.blockers[0]


@pytest.mark.parametrize(
    "value", [None, "0.2", True, False, [], {}, float("nan"), float("inf"), -float("inf"), 10**400]
)
def test_invalid_internal_baselines_never_pass(value):
    gate = build_generalization_gate([_metric(internal=value)])
    assert gate.status == GateStatus.BLOCKED
    assert "finite_numeric_comparison_required" in gate.blockers[0]


@pytest.mark.parametrize("value", [True, "0.5", float("nan"), float("inf"), -float("inf"), 10**400])
def test_invalid_observations_are_rejected_before_coercion(value):
    with pytest.raises(ValueError, match="finite numeric"):
        _metric(observed=value)


@pytest.mark.parametrize("value", [True, "0.5", float("nan"), float("inf"), -float("inf")])
def test_copied_invalid_observation_cannot_bypass_gate(value):
    metric = _metric().model_copy(update={"observed_value": value})
    assert build_generalization_gate([metric]).status == GateStatus.BLOCKED


@pytest.mark.parametrize("value", [0, -0.0])
def test_zero_baseline_requires_a_separate_absolute_policy(value):
    for external in (0, 1, -1):
        gate = build_generalization_gate([_metric(internal=value, observed=external)])
        assert gate.status == GateStatus.BLOCKED
        assert "zero_baseline" in gate.blockers[0]


@pytest.mark.parametrize("value", [-1, True, "0.15", float("nan"), float("inf"), 10**400])
def test_invalid_threshold_is_a_configuration_error(value):
    with pytest.raises(ValueError, match="finite nonnegative"):
        build_generalization_gate([_metric()], max_performance_drop=value)


@pytest.mark.parametrize("internal,external", [(-1e308, 1e308), (5e-324, 1e308)])
def test_relative_degradation_overflow_never_becomes_a_pass(internal, external):
    gate = build_generalization_gate([_metric(external, internal)])
    assert gate.status == GateStatus.BLOCKED
    assert "nonfinite_relative_drop" in gate.blockers[0]


def test_explicit_nondefault_threshold_and_zero_limit():
    metric = _metric(observed=120, internal=100)
    assert build_generalization_gate([metric], max_performance_drop=0.3).status == GateStatus.PASS
    assert build_generalization_gate([metric], max_performance_drop=0).status == GateStatus.BLOCKED
    equal = _metric(observed=100, internal=100)
    assert build_generalization_gate([equal], max_performance_drop=0).status == GateStatus.PASS


def test_missing_or_duplicate_comparisons_cannot_establish_generalization():
    assert build_generalization_gate([]).status == GateStatus.BLOCKED
    metric = _metric()
    gate = build_generalization_gate([metric, metric])
    assert gate.status == GateStatus.BLOCKED
    assert any("duplicate_metric_identity" in blocker for blocker in gate.blockers)
    missing = metric.model_copy(update={"baseline_comparison": {"direction": "lower_is_better"}})
    assert "missing_baseline" in build_generalization_gate([missing]).blockers[0]


def _package(metric):
    dataset = ExternalEvaluationDatasetRecord(
        dataset_id="external.synthetic",
        dataset_source_ref="source.synthetic",
        dataset_artifact_ref="artifact.external.synthetic",
        content_hash="a" * 64,
        row_count=2,
        feature_schema_hash="b" * 64,
        split_name="external_test",
        distribution_shift_metrics={"kl_divergence": 0.1},
        contamination_check_refs=("check.synthetic",),
        provenance_refs=("provenance.synthetic",),
    )
    # Explicit synthetic interval counts isolate the generalization check;
    # neither the counts nor their protocol have independent scientific evidence.
    metric = metric.model_copy(
        update={
            "uncertainty_quantification": {},
            "prediction_kind": "regression",
            "calibration_evidence": ExternalCalibrationEvidence(
                kind="regression_interval_coverage",
                dataset_id="external.synthetic",
                split_name="external_test",
                sample_count=2,
                covered_count=1,
                nominal_coverage=0.5,
                max_absolute_coverage_error=0,
                method_profile_ref="method.synthetic-interval.v1",
                protocol_ref="protocol.synthetic-interval.v1",
                artifact_ref="artifact.synthetic-interval",
                source_refs=("source.synthetic-interval",),
            ),
        }
    )
    return build_external_evaluation_package(
        model_registry_package_ref="model.registry.synthetic",
        evaluation_datasets=[dataset],
        evaluation_metrics=[metric],
    )


def test_worsened_loss_blocks_package_and_preserves_qualification_ceiling():
    package = _package(_metric())
    assert package.generalization_gate.status == GateStatus.BLOCKED
    assert package.external_evaluation_qualified is False
    assert "address_external_evaluation_blockers" in package.next_actions
    assert package.can_support_external_release is False
    assert package.registry_promotion_permitted is False
    restored = ExternalEvaluationPackage.model_validate_json(package.model_dump_json())
    assert restored == package


def test_good_directed_comparison_retains_existing_package_route():
    package = _package(_metric(observed=0.21))
    assert package.external_evaluation_qualified is True
    assert not package.blockers
    assert package.generalization_gate.gate_id == "ml.external_evaluation.generalization.v2"
    assert "method.ml.external-generalization.v2" in package.generalization_gate.evidence_refs


@pytest.mark.parametrize(
    "change",
    [
        "direction",
        "observed",
        "gate_status",
        "gate_value",
        "threshold",
        "legacy",
        "qualified",
        "blockers",
    ],
)
def test_saved_package_rechecks_derived_gate_and_aggregate_flags(change):
    package = _package(_metric())
    raw = json.loads(package.model_dump_json())
    if change == "direction":
        raw["evaluation_metrics"][0]["baseline_comparison"]["direction"] = "higher_is_better"
    elif change == "observed":
        raw["evaluation_metrics"][0]["observed_value"] = 0.21
    elif change == "gate_status":
        raw["generalization_gate"]["status"] = "pass"
    elif change == "gate_value":
        raw["generalization_gate"]["metrics"]["relative_drop.metric.mae"]["value"] = 0.0
    elif change == "threshold":
        raw["generalization_gate"]["metrics"]["max_performance_drop"]["value"] = 2.0
    elif change == "legacy":
        raw["generalization_gate"]["gate_id"] = "ml.external_evaluation.generalization"
    elif change == "qualified":
        raw["external_evaluation_qualified"] = True
    else:
        raw["blockers"] = []
    with pytest.raises(ValueError):
        ExternalEvaluationPackage.model_validate_json(json.dumps(raw))


def test_parser_rejects_copied_forged_qualification_before_context_resolution():
    package = _package(_metric()).model_copy(update={"external_evaluation_qualified": True})
    artifact = ArtifactReceipt(
        artifact_id="artifact.external.synthetic",
        uri="fixture://synthetic.json",
        sha256="a" * 64,
        byte_size=1,
        media_type="application/json",
        role=ArtifactRole.RAW_OUTPUT,
    )
    with pytest.raises(ValueError, match="qualification does not match"):
        parse_external_evaluation_package(
            task_id="task.synthetic", artifact=artifact, evaluation=package
        )


def test_versioned_method_profile_matches_recorded_policy():
    path = Path(__file__).parents[3] / "docs/method_profiles/ml_external_generalization_v2.yaml"
    profile = MethodProfile.model_validate(yaml.safe_load(path.read_text()))
    gate = build_generalization_gate([_metric(observed=0.21)])
    assert profile.validator_gate_ids == [gate.gate_id]
    assert f"{profile.profile_id}.v{profile.version}" in gate.evidence_refs
    assert (
        profile.parameters["legacy_api_threshold_default"]
        == gate.metrics["max_performance_drop"].value
    )
    assert profile.parameters["warning_fraction"] == gate.metrics["warning_fraction"].value
