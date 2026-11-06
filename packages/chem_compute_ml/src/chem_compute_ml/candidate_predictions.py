"""Import transferred candidate results; never load a model or infer calibration."""

from __future__ import annotations

import hashlib
import json
from typing import Any, Literal

from chem_compute_core.contracts import ArtifactReceipt
from chem_compute_core.local_engine_files import local_reference_path, verify_artifact_file
from pydantic import Field, model_validator

from chem_compute_ml.dataset_ops import DatasetSnapshot, _read_csv_rows, _stable_hash
from chem_compute_ml.prediction_evaluation import (
    MlPredictionEvaluationReceipt,
    _bounded_read,
    _EvaluationModel,
    _unique_json_object,
    validate_ml_prediction_evaluation_receipt,
)


class MlCandidateLabelIdentitySpec(_EvaluationModel):
    """Explicit scalar columns identifying a label's reaction and complete structures."""

    contract_version: Literal["chem_compute_ml.candidate_label_identity.v1"] = (
        "chem_compute_ml.candidate_label_identity.v1"
    )
    reaction_column: str = Field(min_length=1)
    structure_columns: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_roles(self) -> MlCandidateLabelIdentitySpec:
        columns = (self.reaction_column, *self.structure_columns)
        if len(set(columns)) != len(columns) or any(
            not col.strip() or col != col.strip() for col in columns
        ):
            raise ValueError("candidate label identity roles require unique trimmed columns")
        return self

    def structures_for(self, identities: dict[str, str]) -> tuple[str, ...]:
        columns = (self.reaction_column, *self.structure_columns)
        if any(col not in identities for col in columns) or any(
            not identities[col].strip() or identities[col] != identities[col].strip()
            for col in columns
        ):
            raise ValueError("candidate label identity values must be present and trimmed")
        structures = tuple(identities[col] for col in self.structure_columns)
        if len(set(structures)) != len(structures):
            raise ValueError("candidate label structure identities must be distinct")
        return structures


class MlKnownLabelExclusionSpec(_EvaluationModel):
    """Opt-in exact text matching, with no structure/numeric equivalence inference."""

    method_profile_ref: Literal["method.ml.known-label-exclusion.v1"]
    strategy: Literal["exact_csv_key"]
    # Frozen dataset column -> candidate pool column. All pairs form one key.
    column_pairs: dict[str, str] = Field(min_length=1, max_length=32)
    max_match_references: int = Field(strict=True, gt=0, le=1_000_000)
    source_refs: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_keys(self) -> MlKnownLabelExclusionSpec:
        names = (*self.column_pairs, *self.column_pairs.values(), *self.source_refs)
        if any(not value.strip() or value != value.strip() for value in names):
            raise ValueError("known-label exclusion references and columns must be trimmed")
        if len(set(self.column_pairs.values())) != len(self.column_pairs) or len(
            set(self.source_refs)
        ) != len(self.source_refs):
            raise ValueError("known-label exclusion candidate columns and sources must be unique")
        return self


class MlCandidatePredictionRequest(_EvaluationModel):
    request_id: str = Field(min_length=1)
    evaluation_receipt: MlPredictionEvaluationReceipt
    candidate_pool_ref: str = Field(min_length=1)
    benchmark_id: str = Field(min_length=1)
    pool_artifact: ArtifactReceipt
    prediction_artifact: ArtifactReceipt
    inference_run_id: str = Field(min_length=1)
    inference_profile_ref: str = Field(min_length=1)
    uncertainty_profile_ref: str = Field(min_length=1)
    selection_profile_ref: str = Field(min_length=1)
    acquisition_function: str = Field(min_length=1)
    target_unit: str = Field(min_length=1)
    score_unit: str = Field(min_length=1)
    identity_columns: tuple[str, ...] = Field(min_length=1)
    label_identity_spec: MlCandidateLabelIdentitySpec | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    max_pool_bytes: int = Field(strict=True, gt=0, le=64_000_000)
    max_prediction_bytes: int = Field(strict=True, gt=0, le=64_000_000)
    max_candidates: int = Field(strict=True, gt=0, le=100_000)
    source_refs: tuple[str, ...] = Field(min_length=1)
    known_label_exclusion: MlKnownLabelExclusionSpec | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    @model_validator(mode="after")
    def validate_context(self) -> MlCandidatePredictionRequest:
        refs = (
            self.request_id,
            self.candidate_pool_ref,
            self.benchmark_id,
            self.inference_run_id,
            self.inference_profile_ref,
            self.uncertainty_profile_ref,
            self.selection_profile_ref,
            self.acquisition_function,
            self.target_unit,
            self.score_unit,
            *self.identity_columns,
            *self.source_refs,
        )
        if any(not item.strip() or item != item.strip() for item in refs):
            raise ValueError("candidate prediction references must be nonempty and trimmed")
        recipe = self.evaluation_receipt.request.dataset_snapshot.feature_recipe
        if len(set(self.identity_columns)) != len(self.identity_columns) or set(
            self.identity_columns
        ) & {"candidate_ref", recipe.target_column, *recipe.feature_columns}:
            raise ValueError(
                "candidate identity columns must be unique and separate from features/target"
            )
        if "candidate_ref" in recipe.feature_columns:
            raise ValueError("candidate_ref cannot be a model feature")
        if self.label_identity_spec is not None and not {
            self.label_identity_spec.reaction_column,
            *self.label_identity_spec.structure_columns,
        }.issubset(self.identity_columns):
            raise ValueError("candidate label roles must belong to declared identity columns")
        if self.evaluation_receipt.request.split_name != "validation":
            raise ValueError("candidate predictions require a validation evaluation receipt")
        for artifact, role in (
            (self.pool_artifact, "input"),
            (self.prediction_artifact, "raw_output"),
        ):
            if (
                artifact.role != role
                or not artifact.artifact_id.strip()
                or artifact.byte_size <= 0
                or len(artifact.sha256) != 64
                or any(c not in "0123456789abcdef" for c in artifact.sha256)
            ):
                raise ValueError("candidate artifact role, identity or digest mismatch")
        if (
            self.prediction_artifact.producing_run_id != self.inference_run_id
            or self.prediction_artifact.media_type != "application/json"
        ):
            raise ValueError("candidate predictions require JSON and matching inference run")
        identities = (
            self.pool_artifact.artifact_id,
            self.prediction_artifact.artifact_id,
            self.evaluation_receipt.request.model_artifact.artifact_id,
            self.evaluation_receipt.request.prediction_artifact.artifact_id,
        )
        if len(set(identities)) != len(identities):
            raise ValueError("candidate and evaluation artifact identities must be distinct")
        return self


class _CandidatePredictionRow(_EvaluationModel):
    candidate_ref: str = Field(min_length=1)
    candidate_row_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    prediction: float = Field(strict=True, allow_inf_nan=False)
    score: float = Field(strict=True, allow_inf_nan=False)
    uncertainty: float = Field(strict=True, allow_inf_nan=False, ge=0)


class MlCandidatePredictionRecord(_CandidatePredictionRow):
    identity_refs: dict[str, str] = Field(min_length=1)


class MlKnownLabelExclusion(_EvaluationModel):
    candidate_ref: str = Field(min_length=1)
    candidate_row_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    key_values: dict[str, str] = Field(min_length=1)
    matched_dataset_row_sha256: tuple[str, ...] = Field(min_length=1)
    reason: Literal["known_frozen_label_key"] = "known_frozen_label_key"


class MlCandidatePredictionReceipt(_EvaluationModel):
    """Construction validates shape; explicit validation rereads original sources."""

    contract_version: Literal[
        "chem_compute_ml.candidate_prediction_import.v1",
        "chem_compute_ml.candidate_prediction_import.v2",
    ] = "chem_compute_ml.candidate_prediction_import.v1"
    request: MlCandidatePredictionRequest
    candidate_scores: tuple[MlCandidatePredictionRecord, ...]
    source_refs: tuple[str, ...]
    receipt_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    model_execution_verified: Literal[False] = False
    uncertainty_calibrated: Literal[False] = False
    qualification_ceiling: Literal["engineering_validation_only"] = "engineering_validation_only"
    side_effect_level: Literal["P0"] = "P0"
    exclusions: tuple[MlKnownLabelExclusion, ...] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    @model_validator(mode="after")
    def validate_exclusion_version(self) -> MlCandidatePredictionReceipt:
        selected = self.request.known_label_exclusion is not None
        if (
            self.contract_version.endswith(".v2") != selected
            or (self.exclusions is not None) != selected
        ):
            raise ValueError("candidate receipt version and known-label exclusion mismatch")
        return self

    @property
    def eligible_candidate_scores(self) -> tuple[MlCandidatePredictionRecord, ...]:
        excluded = {item.candidate_ref for item in self.exclusions or ()}
        return tuple(item for item in self.candidate_scores if item.candidate_ref not in excluded)

    @property
    def benchmark_payload(self) -> dict[str, Any]:
        return {
            "benchmark_id": self.request.benchmark_id,
            "metrics": dict(self.request.evaluation_receipt.metric_results),
            "candidate_scores": [
                item.model_dump(mode="json") for item in self.eligible_candidate_scores
            ],
            "limitations": [
                "transferred candidate outputs; inference and acquisition computation unverified",
                "declared standard deviations; calibration and units not independently verified",
                *(
                    [
                        "known-label exclusion uses only the declared exact CSV keys; scientific equivalence unverified"
                    ]
                    if self.request.known_label_exclusion
                    else []
                ),
            ],
        }


class MlCandidatePredictionBinding(_EvaluationModel):
    contract_version: Literal["chem_compute_ml.candidate_prediction_binding.v1"] = (
        "chem_compute_ml.candidate_prediction_binding.v1"
    )
    receipt_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    pool_artifact_ref: str
    pool_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    prediction_artifact_ref: str
    prediction_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    evaluation_receipt_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    feature_recipe_ref: str = Field(min_length=1)
    feature_recipe_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    model_artifact_ref: str = Field(min_length=1)
    model_artifact_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    inference_run_id: str
    inference_profile_ref: str
    uncertainty_profile_ref: str
    selection_profile_ref: str
    acquisition_function: str
    target_unit: str
    score_unit: str
    uncertainty_kind: Literal["standard_deviation"] = "standard_deviation"
    candidate: MlCandidatePredictionRecord
    label_identity_spec: MlCandidateLabelIdentitySpec | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    model_execution_verified: Literal[False] = False
    uncertainty_calibrated: Literal[False] = False


def _artifact_bytes(artifact: ArtifactReceipt, limit: int) -> bytes:
    path = local_reference_path(artifact.uri)
    if artifact.byte_size > limit or path.stat().st_size > limit:
        raise ValueError("candidate artifact byte budget exceeded")
    verify_artifact_file(artifact)
    raw = _bounded_read(path, limit)
    if len(raw) != artifact.byte_size or hashlib.sha256(raw).hexdigest() != artifact.sha256:
        raise ValueError("candidate artifact changed before parsing")
    return raw


def _known_label_exclusions(
    request: MlCandidatePredictionRequest,
    snapshot: DatasetSnapshot,
    pool: dict[str, dict[str, str]],
    imported: dict[str, MlCandidatePredictionRecord],
) -> tuple[MlKnownLabelExclusion, ...]:
    policy = request.known_label_exclusion
    if policy is None:
        raise ValueError("known-label exclusion policy required")
    limits = request.evaluation_receipt.request
    path = local_reference_path(snapshot.source_hashes[0].source_path)
    raw = _bounded_read(path, limits.max_dataset_bytes)
    if hashlib.sha256(raw).hexdigest() != snapshot.content_hash:
        raise ValueError("known-label dataset changed before matching")
    rows, columns = _read_csv_rows(raw)
    if len(rows) > limits.max_rows:
        raise ValueError("known-label dataset row budget exceeded")
    pairs = sorted(policy.column_pairs.items())
    forbidden = {snapshot.feature_recipe.target_column, snapshot.split_strategy.split_column}
    if (
        set(policy.column_pairs) & forbidden
        or not set(policy.column_pairs).issubset(columns)
        or not set(policy.column_pairs.values()).issubset(
            {*request.identity_columns, *snapshot.feature_recipe.feature_columns}
        )
    ):
        raise ValueError("known-label keys must use available input columns, never target or split")

    def key(row: dict[str, str], names: list[str]) -> tuple[str, ...]:
        values = tuple(row[name] for name in names)
        if any(not value.strip() or value != value.strip() for value in values):
            raise ValueError("known-label keys require nonempty trimmed exact CSV text")
        return values

    index: dict[tuple[str, ...], set[str]] = {}
    for row in rows:
        index.setdefault(key(row, [left for left, _ in pairs]), set()).add(_stable_hash(row))
    exclusions = []
    references = 0
    for candidate in sorted(pool):
        values = key(pool[candidate], [right for _, right in pairs])
        matches = index.get(values)
        if matches:
            references += len(matches)
            if references > policy.max_match_references:
                raise ValueError("known-label match reference budget exceeded")
            exclusions.append(
                MlKnownLabelExclusion(
                    candidate_ref=candidate,
                    candidate_row_sha256=imported[candidate].candidate_row_sha256,
                    key_values={
                        left: value for (left, _), value in zip(pairs, values, strict=True)
                    },
                    matched_dataset_row_sha256=tuple(sorted(matches)),
                )
            )
    return tuple(exclusions)


def _candidate_pool(request: Any, snapshot: DatasetSnapshot) -> dict[str, dict[str, str]]:
    """Shared original pool checks, also used before explicit candidate inference."""
    recipe = snapshot.feature_recipe
    rows, columns = _read_csv_rows(_artifact_bytes(request.pool_artifact, request.max_pool_bytes))
    if len(rows) > request.max_candidates:
        raise ValueError("candidate pool row budget exceeded")
    required = {"candidate_ref", *request.identity_columns, *recipe.feature_columns}
    if not required.issubset(columns) or {
        recipe.target_column,
        snapshot.split_strategy.split_column,
    } & set(columns):
        raise ValueError(
            "candidate pool needs identity/features and must be unlabeled without split"
        )
    pool: dict[str, dict[str, str]] = {}
    for row in rows:
        candidate = row["candidate_ref"]
        if (
            not candidate.strip()
            or candidate != candidate.strip()
            or candidate in pool
            or any(not row[column].strip() for column in required)
        ):
            raise ValueError(
                "candidate pool requires unique nonempty candidates and identity/features"
            )
        pool[candidate] = row
    return pool


def _candidate_prediction_context(
    request: Any, evaluation: MlPredictionEvaluationReceipt
) -> dict[str, Any]:
    snapshot = evaluation.request.dataset_snapshot
    recipe = snapshot.feature_recipe
    expected: dict[str, Any] = {
        "contract_version": "chem_compute_ml.candidate_predictions.v1",
        "candidate_pool_ref": request.candidate_pool_ref,
        "benchmark_id": request.benchmark_id,
        "pool_artifact_ref": request.pool_artifact.artifact_id,
        "pool_sha256": request.pool_artifact.sha256,
        "evaluation_receipt_sha256": evaluation.receipt_sha256,
        "dataset_ref": snapshot.dataset_id,
        "dataset_content_hash": snapshot.content_hash,
        "dataset_validation_sha256": _stable_hash(snapshot.model_dump(mode="json")),
        "feature_recipe_ref": recipe.recipe_id,
        "feature_recipe_sha256": _stable_hash(recipe.model_dump(mode="json")),
        "target_column": recipe.target_column,
        "model_artifact_ref": evaluation.request.model_artifact.artifact_id,
        "model_sha256": evaluation.request.model_artifact.sha256,
        "training_run_id": evaluation.request.training_run_id,
        "training_profile_ref": evaluation.request.training_profile_ref,
        "inference_run_id": request.inference_run_id,
        "inference_profile_ref": request.inference_profile_ref,
        "uncertainty_profile_ref": request.uncertainty_profile_ref,
        "selection_profile_ref": request.selection_profile_ref,
        "acquisition_function": request.acquisition_function,
        "target_unit": request.target_unit,
        "score_unit": request.score_unit,
        "uncertainty_kind": "standard_deviation",
        "identity_columns": list(request.identity_columns),
    }
    if request.label_identity_spec is not None:
        expected["label_identity_spec"] = request.label_identity_spec.model_dump(mode="json")
    return expected


def import_ml_candidate_predictions(
    request: MlCandidatePredictionRequest,
) -> MlCandidatePredictionReceipt:
    request = MlCandidatePredictionRequest.model_validate_json(request.model_dump_json())
    evaluation = validate_ml_prediction_evaluation_receipt(request.evaluation_receipt)
    snapshot = evaluation.request.dataset_snapshot
    pool = _candidate_pool(request, snapshot)
    payload = json.loads(
        _artifact_bytes(request.prediction_artifact, request.max_prediction_bytes),
        object_pairs_hook=_unique_json_object,
    )
    expected = _candidate_prediction_context(request, evaluation)
    if (
        not isinstance(payload, dict)
        or set(payload) != {*expected, "predictions"}
        or any(payload[name] != value for name, value in expected.items())
    ):
        raise ValueError("candidate prediction context binding mismatch")
    predictions = payload["predictions"]
    if (
        not isinstance(predictions, list)
        or len(predictions) > request.max_candidates
        or len(predictions) != len(pool)
    ):
        raise ValueError("candidate predictions must cover complete pool within budget")
    imported = {}
    for raw in predictions:
        item = _CandidatePredictionRow.model_validate(raw)
        if item.candidate_ref not in pool or item.candidate_ref in imported:
            raise ValueError("candidate predictions must match unique pool candidates")
        row = pool[item.candidate_ref]
        if item.candidate_row_sha256 != _stable_hash(row):
            raise ValueError("candidate prediction input row hash mismatch")
        if request.label_identity_spec is not None:
            request.label_identity_spec.structures_for(row)
        imported[item.candidate_ref] = MlCandidatePredictionRecord(
            **item.model_dump(), identity_refs={key: row[key] for key in request.identity_columns}
        )
    exclusions = (
        _known_label_exclusions(request, snapshot, pool, imported)
        if request.known_label_exclusion
        else None
    )
    refs = tuple(
        dict.fromkeys(
            (
                *request.source_refs,
                *evaluation.source_refs,
                request.pool_artifact.artifact_id,
                request.prediction_artifact.artifact_id,
                request.inference_run_id,
                request.inference_profile_ref,
                request.uncertainty_profile_ref,
                request.selection_profile_ref,
                *(
                    [
                        request.known_label_exclusion.method_profile_ref,
                        *request.known_label_exclusion.source_refs,
                    ]
                    if request.known_label_exclusion
                    else []
                ),
            )
        )
    )
    content = {
        "contract_version": "chem_compute_ml.candidate_prediction_import.v2"
        if request.known_label_exclusion
        else "chem_compute_ml.candidate_prediction_import.v1",
        "request": request.model_dump(mode="json"),
        "candidate_scores": [imported[key].model_dump(mode="json") for key in sorted(imported)],
        "source_refs": refs,
        "model_execution_verified": False,
        "uncertainty_calibrated": False,
        "qualification_ceiling": "engineering_validation_only",
        "side_effect_level": "P0",
        **(
            {"exclusions": [item.model_dump(mode="json") for item in exclusions]}
            if exclusions is not None
            else {}
        ),
    }
    return MlCandidatePredictionReceipt.model_validate_json(
        json.dumps(
            {
                **content,
                "receipt_sha256": _stable_hash(content),
            },
            allow_nan=False,
        )
    )


def validate_ml_candidate_prediction_receipt(
    receipt: MlCandidatePredictionReceipt,
) -> MlCandidatePredictionReceipt:
    receipt = MlCandidatePredictionReceipt.model_validate_json(receipt.model_dump_json())
    current = import_ml_candidate_predictions(receipt.request)
    if receipt != current:
        raise ValueError("candidate prediction receipt derived content drift")
    return current


def _candidate_binding(
    receipt: MlCandidatePredictionReceipt,
    candidate: MlCandidatePredictionRecord,
) -> MlCandidatePredictionBinding:
    request = receipt.request
    return MlCandidatePredictionBinding(
        receipt_sha256=receipt.receipt_sha256,
        pool_artifact_ref=request.pool_artifact.artifact_id,
        pool_sha256=request.pool_artifact.sha256,
        prediction_artifact_ref=request.prediction_artifact.artifact_id,
        prediction_sha256=request.prediction_artifact.sha256,
        evaluation_receipt_sha256=request.evaluation_receipt.receipt_sha256,
        feature_recipe_ref=request.evaluation_receipt.request.dataset_snapshot.feature_recipe.recipe_id,
        feature_recipe_sha256=_stable_hash(
            request.evaluation_receipt.request.dataset_snapshot.feature_recipe.model_dump(
                mode="json"
            )
        ),
        model_artifact_ref=request.evaluation_receipt.request.model_artifact.artifact_id,
        model_artifact_sha256=request.evaluation_receipt.request.model_artifact.sha256,
        inference_run_id=request.inference_run_id,
        inference_profile_ref=request.inference_profile_ref,
        uncertainty_profile_ref=request.uncertainty_profile_ref,
        selection_profile_ref=request.selection_profile_ref,
        acquisition_function=request.acquisition_function,
        target_unit=request.target_unit,
        score_unit=request.score_unit,
        candidate=candidate,
        label_identity_spec=request.label_identity_spec,
    )
