"""Synthetic calibration summaries only; no calibration fit or model execution."""

import json
from pathlib import Path

import pytest
import yaml
from chem_compute_core.contracts import ArtifactReceipt, ArtifactRole, GateStatus, MethodProfile
from chem_compute_ml.external_evaluation import (
    ExternalCalibrationEvidence,
    ExternalEvaluationDatasetRecord,
    ExternalEvaluationMetricRecord,
    ExternalEvaluationPackage,
    build_calibration_gate,
    build_external_evaluation_package,
    parse_external_evaluation_package,
)


def _metric(**changes):
    fields = dict(
        metric_id="metric.synthetic",
        metric_name="mae",
        split_name="external_test",
        observed_value=0.2,
        evaluation_protocol_ref="protocol.synthetic",
        source_refs=("source.synthetic",),
    )
    fields.update(changes)
    return ExternalEvaluationMetricRecord(**fields)


def _evidence(kind="regression_interval_coverage", **changes):
    fields = dict(
        kind=kind,
        dataset_id="dataset.synthetic",
        split_name="external_test",
        sample_count=100,
        method_profile_ref="method.synthetic-calibration.v1",
        protocol_ref="protocol.synthetic-calibration.v1",
        artifact_ref="artifact.synthetic-calibration",
        source_refs=("source.synthetic-calibration",),
    )
    if kind == "classification_ece":
        fields.update(expected_calibration_error=0.05)
    else:
        fields.update(covered_count=90, nominal_coverage=0.9, max_absolute_coverage_error=0.05)
    fields.update(changes)
    return ExternalCalibrationEvidence(**fields)


def _calibrated_metric(kind="regression_interval_coverage", **changes):
    fields = dict(
        calibration_evidence=_evidence(kind),
        prediction_kind="regression"
        if kind == "regression_interval_coverage"
        else "classification_probability",
        baseline_comparison={"internal_validation_value": 0.2, "direction": "lower_is_better"},
    )
    fields.update(changes)
    return _metric(**fields)


def test_no_calibration_data_cannot_pass():
    assert build_calibration_gate([_metric()]).status == GateStatus.BLOCKED


def test_nan_calibration_data_cannot_pass():
    metric = _metric(uncertainty_quantification={"expected_calibration_error": float("nan")})
    assert build_calibration_gate([metric]).status == GateStatus.BLOCKED


def test_no_metrics_cannot_claim_calibration():
    assert build_calibration_gate([]).status == GateStatus.BLOCKED


@pytest.mark.parametrize("prediction_kind", [None, "regression", "classification_probability"])
def test_bare_ece_is_not_a_method_or_domain_evidence(prediction_kind):
    metric = _metric(
        prediction_kind=prediction_kind,
        uncertainty_quantification={"expected_calibration_error": 0.01},
    )
    assert build_calibration_gate([metric]).status == GateStatus.BLOCKED


@pytest.mark.parametrize(
    "error,status",
    [
        (0, GateStatus.PASS),
        (0.1, GateStatus.PASS),
        (0.11, GateStatus.BLOCKED),
        (1, GateStatus.BLOCKED),
    ],
)
def test_explicit_classification_ece_preserves_threshold_and_equality(error, status):
    metric = _calibrated_metric(
        "classification_ece",
        calibration_evidence=_evidence("classification_ece", expected_calibration_error=error),
    )
    gate = build_calibration_gate([metric])
    assert gate.status == status
    assert gate.metrics["calibration_error.metric.synthetic"].value == error
    assert gate.metrics["calibration_limit.metric.synthetic"].value == 0.1
    assert "artifact.synthetic-calibration" in gate.evidence_refs


@pytest.mark.parametrize(
    "covered,nominal,limit,status",
    [
        (50, 0.5, 0, GateStatus.PASS),
        (25, 0.5, 0.25, GateStatus.PASS),
        (24, 0.5, 0.25, GateStatus.BLOCKED),
        (75, 0.5, 0.25, GateStatus.PASS),
        (76, 0.5, 0.25, GateStatus.BLOCKED),
        (0, 0.5, 0.1, GateStatus.BLOCKED),
        (100, 0.5, 0.1, GateStatus.BLOCKED),
    ],
)
def test_regression_uses_counts_and_explicit_absolute_tolerance(covered, nominal, limit, status):
    evidence = _evidence(
        covered_count=covered, nominal_coverage=nominal, max_absolute_coverage_error=limit
    )
    gate = build_calibration_gate(
        [_calibrated_metric(calibration_evidence=evidence)], max_calibration_error=0
    )
    assert gate.status == status
    assert gate.metrics["empirical_coverage.metric.synthetic"].value == covered / 100
    assert gate.metrics["calibration_error.metric.synthetic"].value == abs(covered / 100 - nominal)
    assert gate.metrics["calibration_limit.metric.synthetic"].value == limit
    assert gate.metrics["sample_count.metric.synthetic"].value == 100
    assert "dataset.synthetic" in gate.evidence_refs


@pytest.mark.parametrize(
    "kind,prediction_kind",
    [
        ("classification_ece", "regression"),
        ("regression_interval_coverage", "classification_probability"),
        ("classification_ece", None),
        ("regression_interval_coverage", None),
    ],
)
def test_declared_prediction_domain_must_match_evidence(kind, prediction_kind):
    gate = build_calibration_gate([_calibrated_metric(kind, prediction_kind=prediction_kind)])
    assert gate.status == GateStatus.BLOCKED
    assert "applicability" in gate.blockers[0]


@pytest.mark.parametrize(
    "changes",
    [
        {"nominal_coverage": None},
        {"nominal_coverage": 0},
        {"nominal_coverage": 1},
        {"covered_count": None},
        {"covered_count": -1},
        {"covered_count": 101},
        {"covered_count": True},
        {"covered_count": "90"},
        {"covered_count": 90.0},
        {"sample_count": 0},
        {"sample_count": True},
        {"sample_count": 10**400},
        {"max_absolute_coverage_error": None},
        {"max_absolute_coverage_error": -0.1},
        {"max_absolute_coverage_error": "0.1"},
        {"max_absolute_coverage_error": float("nan")},
        {"nominal_coverage": float("inf")},
        {"expected_calibration_error": 0.05},
        {"source_refs": ()},
        {"source_refs": ("source", "source")},
        {"source_refs": (" ",)},
        {"protocol_ref": " protocol"},
        {"dataset_id": ""},
        {"artifact_ref": ""},
        {"method_profile_ref": " "},
        {"extra": True},
        {"contract_version": "future"},
    ],
)
def test_invalid_or_incomplete_regression_evidence_rejected(changes):
    with pytest.raises(ValueError):
        _evidence(**changes)


@pytest.mark.parametrize(
    "value", [None, True, "0.05", -0.1, 1.1, float("nan"), float("inf"), 10**400]
)
def test_invalid_classification_ece_rejected_before_coercion(value):
    with pytest.raises(ValueError):
        _evidence("classification_ece", expected_calibration_error=value)


@pytest.mark.parametrize(
    "changes",
    [{"covered_count": 0}, {"nominal_coverage": 0.9}, {"max_absolute_coverage_error": 0.1}],
)
def test_classification_does_not_accept_interval_fields(changes):
    with pytest.raises(ValueError):
        _evidence("classification_ece", **changes)


@pytest.mark.parametrize("limit", [-1, True, "0.1", 1.1, float("nan"), float("inf"), 10**400])
def test_invalid_classification_limit_rejected(limit):
    with pytest.raises(ValueError, match="finite numeric"):
        build_calibration_gate([_calibrated_metric()], max_calibration_error=limit)


@pytest.mark.parametrize("raw", [float("nan"), 0.2])
def test_conflicting_legacy_ece_cannot_be_ignored(raw):
    metric = _calibrated_metric(
        "classification_ece", uncertainty_quantification={"expected_calibration_error": raw}
    )
    gate = build_calibration_gate([metric])
    assert gate.status == GateStatus.BLOCKED
    assert "conflicting_legacy" in gate.blockers[0]


def test_matching_legacy_ece_and_explicit_threshold_are_preserved():
    metric = _calibrated_metric(
        "classification_ece", uncertainty_quantification={"expected_calibration_error": 0.05}
    )
    assert build_calibration_gate([metric], max_calibration_error=0.04).status == GateStatus.BLOCKED
    assert build_calibration_gate([metric], max_calibration_error=0.05).status == GateStatus.PASS


def test_duplicate_or_one_missing_comparison_blocks_combined_gate():
    metric = _calibrated_metric()
    assert build_calibration_gate([metric, metric]).status == GateStatus.BLOCKED
    missing = _metric(metric_id="metric.missing")
    assert build_calibration_gate([metric, missing]).status == GateStatus.BLOCKED
    other = _calibrated_metric("classification_ece", metric_id="metric.classification")
    assert build_calibration_gate([metric, other]).status == GateStatus.PASS


@pytest.mark.parametrize(
    "changes",
    [
        {"covered_count": True},
        {"nominal_coverage": float("nan")},
        {"kind": "auto"},
        {"sample_count": 0},
    ],
)
def test_copied_evidence_cannot_bypass_gate_validation(changes):
    evidence = _evidence().model_copy(update=changes)
    metric = _calibrated_metric().model_copy(update={"calibration_evidence": evidence})
    gate = build_calibration_gate([metric])
    assert gate.status == GateStatus.BLOCKED
    assert "invalid_calibration_evidence" in gate.blockers[0]


def test_nested_copied_boolean_count_is_rejected_before_serialization():
    evidence = _evidence().model_copy(update={"covered_count": True})
    with pytest.raises(ValueError):
        _calibrated_metric(calibration_evidence=evidence)


def _package(metric=None, **dataset_changes):
    fields = dict(
        dataset_id="dataset.synthetic",
        dataset_source_ref="source.synthetic",
        dataset_artifact_ref="artifact.external.synthetic",
        content_hash="a" * 64,
        row_count=100,
        feature_schema_hash="b" * 64,
        split_name="external_test",
        provenance_refs=("provenance.synthetic",),
        contamination_check_refs=("check.synthetic",),
        distribution_shift_metrics={"kl_divergence": 0.1},
    )
    fields.update(dataset_changes)
    return build_external_evaluation_package(
        model_registry_package_ref="model.registry.synthetic",
        evaluation_datasets=[ExternalEvaluationDatasetRecord(**fields)],
        evaluation_metrics=[metric if metric is not None else _calibrated_metric()],
    )


@pytest.mark.parametrize("kind", ["classification_ece", "regression_interval_coverage"])
def test_valid_package_restores_with_explicit_calibration_and_keeps_ceiling(kind):
    package = _package(_calibrated_metric(kind))
    assert package.external_evaluation_qualified is True
    assert package.calibration_gate.gate_id == "ml.external_evaluation.calibration.v2"
    assert package.can_support_external_release is False
    assert package.registry_promotion_permitted is False
    assert ExternalEvaluationPackage.model_validate_json(package.model_dump_json()) == package


def test_missing_evidence_never_qualifies_a_package():
    metric = _calibrated_metric(calibration_evidence=None)
    package = _package(metric)
    assert package.external_evaluation_qualified is False
    assert any("explicit_calibration_evidence_required" in blocker for blocker in package.blockers)


def test_saved_nondefault_classification_limit_is_recomputed():
    metric = _calibrated_metric("classification_ece")
    package = _package(metric)
    raw = json.loads(package.model_dump_json())
    gate = build_calibration_gate([metric], max_calibration_error=0.025)
    raw["calibration_gate"] = gate.model_dump(mode="json")
    raw["external_evaluation_qualified"] = False
    raw["blockers"] = gate.blockers
    restored = ExternalEvaluationPackage.model_validate_json(json.dumps(raw))
    assert restored.calibration_gate.metrics["max_calibration_error"].value == 0.025
    assert restored.external_evaluation_qualified is False
    assert ExternalEvaluationPackage.model_validate_json(restored.model_dump_json()) == restored


def test_ambiguous_duplicate_dataset_identity_is_rejected():
    raw = json.loads(_package().model_dump_json())
    raw["evaluation_datasets"].append(raw["evaluation_datasets"][0])
    with pytest.raises(ValueError, match="dataset identities must be distinct"):
        ExternalEvaluationPackage.model_validate_json(json.dumps(raw))


@pytest.mark.parametrize(
    "changes", [{"dataset_id": "unknown"}, {"split_name": "validation"}, {"sample_count": 99}]
)
def test_package_checks_exact_dataset_split_and_full_sample_count(changes):
    metric = _calibrated_metric(calibration_evidence=_evidence(**changes))
    with pytest.raises(ValueError, match="dataset, split or full sample count"):
        _package(metric)


@pytest.mark.parametrize(
    "change",
    [
        "count",
        "source",
        "domain",
        "status",
        "metric",
        "threshold",
        "legacy",
        "qualified",
        "blockers",
    ],
)
def test_package_recovery_recomputes_calibration_and_flags(change):
    package = _package(_calibrated_metric(calibration_evidence=_evidence(covered_count=20)))
    raw = json.loads(package.model_dump_json())
    if change == "count":
        raw["evaluation_metrics"][0]["calibration_evidence"]["covered_count"] = 90
    elif change == "source":
        raw["evaluation_metrics"][0]["calibration_evidence"]["source_refs"] = ["source.replaced"]
    elif change == "domain":
        raw["evaluation_metrics"][0]["prediction_kind"] = "classification_probability"
    elif change == "status":
        raw["calibration_gate"]["status"] = "pass"
    elif change == "metric":
        raw["calibration_gate"]["metrics"]["empirical_coverage.metric.synthetic"]["value"] = 0.9
    elif change == "threshold":
        raw["calibration_gate"]["metrics"]["max_calibration_error"]["value"] = -1
    elif change == "legacy":
        raw["calibration_gate"]["gate_id"] = "ml.external_evaluation.calibration"
    elif change == "qualified":
        raw["external_evaluation_qualified"] = True
    else:
        raw["blockers"] = []
    with pytest.raises(ValueError):
        ExternalEvaluationPackage.model_validate_json(json.dumps(raw))


def test_parser_rechecks_copied_calibration_gate():
    package = _package()
    forged = package.calibration_gate.model_copy(update={"evidence_refs": ["source.replaced"]})
    package = package.model_copy(update={"calibration_gate": forged})
    artifact = ArtifactReceipt(
        artifact_id="artifact.external.synthetic",
        uri="fixture://synthetic.json",
        sha256="a" * 64,
        byte_size=1,
        media_type="application/json",
        role=ArtifactRole.RAW_OUTPUT,
    )
    with pytest.raises(ValueError, match="calibration gate derived content drift"):
        parse_external_evaluation_package(
            task_id="task.synthetic", artifact=artifact, evaluation=package
        )


def test_parser_rejects_copied_boolean_before_integer_serialization():
    metric = _calibrated_metric(
        calibration_evidence=_evidence(
            covered_count=1, nominal_coverage=0.01, max_absolute_coverage_error=0
        )
    )
    package = _package(metric)
    assert package.external_evaluation_qualified is True
    copied_evidence = metric.calibration_evidence.model_copy(update={"covered_count": True})
    copied_metric = metric.model_copy(update={"calibration_evidence": copied_evidence})
    package = package.model_copy(update={"evaluation_metrics": (copied_metric,)})
    artifact = ArtifactReceipt(
        artifact_id="artifact.external.synthetic",
        uri="fixture://synthetic.json",
        sha256="a" * 64,
        byte_size=1,
        media_type="application/json",
        role=ArtifactRole.RAW_OUTPUT,
    )
    with pytest.raises(ValueError, match="covered_count"):
        parse_external_evaluation_package(
            task_id="task.synthetic", artifact=artifact, evaluation=package
        )


def test_versioned_calibration_profile_matches_gate():
    path = Path(__file__).parents[3] / "docs/method_profiles/ml_external_calibration_v2.yaml"
    profile = MethodProfile.model_validate(yaml.safe_load(path.read_text()))
    gate = build_calibration_gate([_calibrated_metric()])
    assert profile.validator_gate_ids == [gate.gate_id]
    assert f"{profile.profile_id}.v{profile.version}" in gate.evidence_refs
    assert (
        profile.parameters["classification_ece"]["legacy_api_threshold_default"]
        == gate.metrics["max_calibration_error"].value
    )
