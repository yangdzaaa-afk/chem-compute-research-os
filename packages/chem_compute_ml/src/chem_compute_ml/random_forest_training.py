"""Random-forest domain adapter for an already authorized execution worker.

Calling fit_ml_random_forest performs fit and validation inference. This module
does not dispatch, authorize, enforce memory/walltime, persist or load a model.
It is deliberately not connected to a CLI/MCP execution entrypoint. The original
runner must enforce execution scope and hard resource limits around this call.
"""

from __future__ import annotations

import inspect
import math
from collections.abc import Mapping
from dataclasses import dataclass
from importlib.metadata import version
from numbers import Real
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_ml.training_manifest import (
    MlPreparedTrainingData,
    MlPreparedTrainingManifest,
    load_ml_training_manifest,
)

_PositiveInt = Annotated[int, Field(strict=True, gt=0)]
_NonnegativeFloat = Annotated[float, Field(strict=True, ge=0, allow_inf_nan=False)]
_Fraction = Annotated[float, Field(strict=True, gt=0, le=1, allow_inf_nan=False)]


class _StrictModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)


class MlRandomForestParameters(_StrictModel):
    """Explicit supported constructor parameters; no scientific defaults.

    Fractional sample-count minima, Poisson loss, OOB scoring, warm starts and
    monotonic constraints are outside v1. Uniform sample weights are used.
    """

    n_estimators: _PositiveInt
    criterion: Literal["squared_error", "absolute_error", "friedman_mse"]
    max_depth: _PositiveInt | None
    min_samples_split: Annotated[int, Field(strict=True, ge=2)]
    min_samples_leaf: _PositiveInt
    min_weight_fraction_leaf: Annotated[float, Field(strict=True, ge=0, le=0.5)]
    max_features: _PositiveInt | _Fraction | Literal["sqrt", "log2"]
    max_leaf_nodes: Annotated[int, Field(strict=True, ge=2)] | None
    min_impurity_decrease: _NonnegativeFloat
    bootstrap: bool
    oob_score: Literal[False]
    n_jobs: _PositiveInt
    random_state: Annotated[int, Field(strict=True, ge=0, le=2**32 - 1)]
    verbose: Literal[0]
    warm_start: Literal[False]
    ccp_alpha: _NonnegativeFloat
    max_samples: _PositiveInt | _Fraction | None
    monotonic_cst: None

    @model_validator(mode="before")
    @classmethod
    def check_disabled_options(cls, value: Any) -> Any:
        # Literal comparison alone considers 0 == False and False == 0.
        if isinstance(value, dict):
            for name in ("oob_score", "warm_start"):
                if name in value and value[name] is not False:
                    raise ValueError(f"random forest v1 requires {name}=false")
            if "verbose" in value and type(value["verbose"]) is not int:
                raise ValueError("random forest verbose requires integer zero")
        return value

    @model_validator(mode="after")
    def check_sampling(self) -> MlRandomForestParameters:
        if not self.bootstrap and self.max_samples is not None:
            raise ValueError("random forest max_samples requires bootstrap")
        return self


class MlRandomForestTrainingRequest(_StrictModel):
    contract_version: Literal["chem_compute_ml.random_forest_training.v1"]
    manifest: MlPreparedTrainingManifest
    expected_sklearn_version: str = Field(pattern=r"^1\.9\.[0-9]+$")


@dataclass(frozen=True)
class MlRandomForestTrainingResult:
    """In-memory output only, without model artifact or execution attestation."""

    estimator: Any
    manifest: MlPreparedTrainingManifest
    data: MlPreparedTrainingData
    validation_predictions: tuple[float, ...]
    sklearn_version: str

    @property
    def validation_rows(self) -> tuple[dict[str, str | float], ...]:
        """Rows compatible with the original evaluator's predictions list.

        The surrounding artifact context is intentionally not invented here:
        it requires a genuinely stored model and original execution records.
        """
        return tuple(
            {"row_sha256": row_hash, "prediction": prediction}
            for row_hash, prediction in zip(
                self.data.validation.row_sha256, self.validation_predictions, strict=True
            )
        )


def _load_random_forest(expected_version: str) -> Any:
    """Lazy optional dependency; neither import nor inspection fits a model."""
    if version("scikit-learn") != expected_version:
        raise ValueError("random forest backend version mismatch")
    from sklearn.ensemble import RandomForestRegressor

    if set(inspect.signature(RandomForestRegressor).parameters) != set(
        MlRandomForestParameters.model_fields
    ):
        raise ValueError("random forest backend constructor changed")
    return RandomForestRegressor


def _validated_training_input(
    request: MlRandomForestTrainingRequest,
) -> tuple[MlRandomForestTrainingRequest, MlPreparedTrainingData, MlRandomForestParameters]:
    """Shared non-executing gate for training and archived training inputs."""
    # Preserve native values so NaN/bool and invalid copied models cannot be
    # normalized away through JSON serialization before validation.
    request = MlRandomForestTrainingRequest.model_validate(request.model_dump())
    manifest = request.manifest
    data = load_ml_training_manifest(manifest)
    preparation = manifest.request.training_preparation
    if preparation.model_family != "random_forest":
        raise ValueError("random forest adapter model family mismatch")
    if any(condition.kind != "walltime_limit" for condition in preparation.stop_conditions):
        raise ValueError("random forest adapter unsupported training stop condition")
    parameters = MlRandomForestParameters.model_validate(manifest.request.parameters)
    budget = preparation.resource_profile
    if parameters.random_state != budget.random_seed or parameters.n_jobs > budget.cpu_cores:
        raise ValueError("random forest seed or CPU budget mismatch")
    if isinstance(parameters.max_features, int) and parameters.max_features > len(
        data.feature_columns
    ):
        raise ValueError("random forest max_features exceeds feature count")
    if isinstance(parameters.max_samples, int) and parameters.max_samples > len(data.train.targets):
        raise ValueError("random forest max_samples exceeds training row count")
    # The official backend converts X to float32; reject overflow before fit.
    # Ordinary float32 rounding remains explicit backend behavior, not a new
    # feature recipe or a promise of bit-identical scientific results.
    if any(
        abs(number) > 3.4028234663852886e38
        for partition in (data.train, data.validation)
        for row in partition.features
        for number in row
    ):
        raise ValueError("random forest features exceed finite float32 range")
    return request, data, parameters


def fit_ml_random_forest(request: MlRandomForestTrainingRequest) -> MlRandomForestTrainingResult:
    """Fit once on fixed training rows, predict once on fixed validation rows.

    Sources and parameters are checked before backend import/construction.
    Exceptions propagate; there is no automatic retry or successful partial
    output. A caller must not interpret this function as execution permission.
    """
    request, data, parameters = _validated_training_input(request)
    manifest = request.manifest
    estimator_type = _load_random_forest(request.expected_sklearn_version)
    estimator = estimator_type(**parameters.model_dump())
    estimator.fit(data.train.features, data.train.targets, sample_weight=None)
    raw = estimator.predict(data.validation.features)
    if isinstance(raw, Mapping):
        raise ValueError("random forest requires finite one-dimensional numeric predictions")
    if len(raw) != len(data.validation.targets):
        raise ValueError("random forest validation prediction row count mismatch")
    predictions = []
    for value in raw:
        if isinstance(value, bool) or not isinstance(value, Real):
            raise ValueError("random forest requires finite one-dimensional numeric predictions")
        number = float(value)
        if not math.isfinite(number):
            raise ValueError("random forest requires finite one-dimensional numeric predictions")
        predictions.append(number)
    return MlRandomForestTrainingResult(
        estimator=estimator,
        manifest=manifest,
        data=data,
        validation_predictions=tuple(predictions),
        sklearn_version=request.expected_sklearn_version,
    )
