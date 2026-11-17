"""Explicit restricted restoration for an already authorized ML worker.

Unlike archive inspection, calling restore_ml_random_forest deserializes a model
object. Only original trusted-source archives and pinned backends are supported.
An explicit versioned policy can trust sklearn's built-in Tree for locally
produced random forests; the default policy still trusts no additional types.
This is not a sandbox, execution authorization,
model inference, proof of training, or scientific qualification. The explicit
candidate worker may invoke it after authorization; ordinary reads never do.
"""

from __future__ import annotations

import io
import json
import math
import warnings
from dataclasses import dataclass
from hashlib import sha256
from importlib.metadata import version
from numbers import Integral
from typing import Any, Literal
from zipfile import ZIP_STORED, BadZipFile, ZipFile

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from chem_compute_core import ArtifactStore
from chem_compute_ml.prediction_evaluation import _unique_json_object
from chem_compute_ml.random_forest_archive import (
    MlRandomForestArchiveSpec,
    MlRecoveredRandomForestArchive,
)
from chem_compute_ml.random_forest_handoff import (
    MlRandomForestHandoffReceipt,
    _validated_handoff_context,
)
from chem_compute_ml.random_forest_training import MlRandomForestParameters, _load_random_forest
from chem_compute_ml.random_forest_validation import _canonical


class _RestorationModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class MlRandomForestRestorationRequest(_RestorationModel):
    contract_version: Literal["chem_compute_ml.random_forest_restoration.v1"]
    request_id: str = Field(min_length=1)
    handoff_receipt: MlRandomForestHandoffReceipt
    trust_policy: Literal["skops_defaults_only", "skops_trusted_local_random_forest_v1"]
    max_model_members: int = Field(strict=True, gt=0, le=100_000)
    max_model_payload_bytes: int = Field(strict=True, gt=0, le=32_000_000)
    max_schema_bytes: int = Field(strict=True, gt=0, le=8_000_000)
    max_schema_depth: int = Field(strict=True, gt=0, le=128)
    max_schema_nodes: int = Field(strict=True, gt=0, le=1_000_000)

    @model_validator(mode="after")
    def check_reference(self) -> MlRandomForestRestorationRequest:
        if self.request_id != self.request_id.strip():
            raise ValueError("restoration request reference must be trimmed")
        return self


class MlRandomForestRestorationReceipt(_RestorationModel):
    contract_version: Literal["chem_compute_ml.random_forest_restoration_receipt.v1"] = (
        "chem_compute_ml.random_forest_restoration_receipt.v1"
    )
    request: MlRandomForestRestorationRequest
    model_artifact_ref: str
    model_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    sklearn_version: str
    skops_version: str
    feature_count: int = Field(strict=True, gt=0)
    tree_count: int = Field(strict=True, gt=0)
    model_execution_verified: Literal[False] = False
    qualification_ceiling: Literal["engineering_validation_only"] = "engineering_validation_only"
    receipt_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

    @field_validator("model_execution_verified", mode="before")
    @classmethod
    def check_unverified(cls, value: Any) -> Any:
        if value is not False:
            raise ValueError("restoration cannot attest model execution")
        return value


@dataclass(frozen=True)
class MlRestoredRandomForest:
    """Live object only. An estimator is mutable; validate again before use.

    Persist the request/receipt JSON, never this object through pickle. Recovery
    is an explicit call to restore/replay, not ordinary archive or handoff reads.
    """

    estimator: Any
    receipt: MlRandomForestRestorationReceipt


@dataclass(frozen=True)
class _RestoreBackend:
    # Optional sklearn classes; typed as Any so identity checks do not narrow to object.
    forest_type: Any
    tree_type: Any
    tree_state_type: Any
    get_untrusted_types: Any
    loads: Any


def _load_restore_backend(spec: MlRandomForestArchiveSpec) -> _RestoreBackend:
    """Lazy existing optional dependencies; no deserialization on import."""
    if version("skops") != spec.expected_skops_version:
        raise ValueError("restoration skops version mismatch")
    forest_type = _load_random_forest(spec.training_request.expected_sklearn_version)
    from sklearn.tree import DecisionTreeRegressor
    from sklearn.tree._tree import Tree
    from skops.io import get_untrusted_types, loads

    return _RestoreBackend(forest_type, DecisionTreeRegressor, Tree, get_untrusted_types, loads)


def _reject_json_constant(value: str) -> None:
    raise ValueError("restoration schema requires finite JSON values")


def _check_model_container(
    content: bytes,
    request: MlRandomForestRestorationRequest,
    spec: MlRandomForestArchiveSpec,
) -> None:
    """Accepted-size guard for the original serializer's uncompressed ZIP.

    Never extract files or implement object reconstruction. These are accepted
    size/shape limits; ZipFile/JSON parsing and backend allocations are not hard
    process memory limits. The original worker must enforce its resource scope.
    """
    try:
        with ZipFile(io.BytesIO(content)) as archive:
            members = archive.infolist()
            names = [entry.filename for entry in members]
            if (
                not members
                or len(members) > request.max_model_members
                or len(set(names)) != len(names)
                or names.count("schema.json") != 1
                or sum(entry.file_size for entry in members) > request.max_model_payload_bytes
                or any(
                    entry.compress_type != ZIP_STORED
                    or entry.compress_size != entry.file_size
                    or entry.flag_bits & 1
                    or entry.is_dir()
                    or "\\" in entry.filename
                    or any(part in {"", ".", ".."} for part in entry.filename.split("/"))
                    for entry in members
                )
            ):
                raise ValueError("restoration invalid model container or member/payload budget")
            if archive.getinfo("schema.json").file_size > request.max_schema_bytes:
                raise ValueError("restoration schema byte budget exceeded")
            schema = json.loads(
                archive.read("schema.json"),
                object_pairs_hook=_unique_json_object,
                parse_constant=_reject_json_constant,
            )
    except (BadZipFile, RecursionError) as exc:
        raise ValueError("restoration invalid model container or schema") from exc
    if not isinstance(schema, dict) or schema.get("_skops_version") != spec.expected_skops_version:
        raise ValueError("restoration embedded serializer version mismatch")
    stack, count = [(schema, 1)], 0
    while stack:
        value, depth = stack.pop()
        count += 1
        if depth > request.max_schema_depth or count > request.max_schema_nodes:
            raise ValueError("restoration schema depth or node budget exceeded")
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError("restoration schema requires finite JSON values")
        children = (
            value.values() if isinstance(value, dict) else value if isinstance(value, list) else ()
        )
        stack.extend((child, depth + 1) for child in children)


def _require_integer(value: object, expected: int) -> None:
    if isinstance(value, bool) or not isinstance(value, Integral) or value != expected:
        raise ValueError("restoration fitted shape mismatch")


def _check_loaded_model(
    estimator: Any, backend: _RestoreBackend, recovered: MlRecoveredRandomForestArchive
) -> None:
    if type(estimator) is not backend.forest_type:
        raise ValueError("restoration requires exact supported random forest type")
    expected = MlRandomForestParameters.model_validate(
        recovered.document.spec.training_request.manifest.request.parameters
    )
    actual = MlRandomForestParameters.model_validate(estimator.get_params(deep=False))
    if actual != expected:
        raise ValueError("restoration model parameter drift")
    features = len(recovered.data.feature_columns)
    _require_integer(getattr(estimator, "n_features_in_", None), features)
    _require_integer(getattr(estimator, "n_outputs_", None), 1)
    trees = getattr(estimator, "estimators_", None)
    if (
        not isinstance(trees, list)
        or len(trees) != expected.n_estimators
        or len({id(tree) for tree in trees}) != len(trees)
    ):
        raise ValueError("restoration fitted tree count mismatch")
    for tree in trees:
        if (
            type(tree) is not backend.tree_type
            or type(getattr(tree, "tree_", None)) is not backend.tree_state_type
        ):
            raise ValueError("restoration requires exact fitted tree types")
        _require_integer(getattr(tree, "n_features_in_", None), features)
        _require_integer(getattr(tree, "n_outputs_", None), 1)
        _require_integer(tree.tree_.n_features, features)
        _require_integer(tree.tree_.n_outputs, 1)
        nodes = tree.tree_.node_count
        if isinstance(nodes, bool) or not isinstance(nodes, Integral) or nodes <= 0:
            raise ValueError("restoration invalid fitted tree nodes")


def restore_ml_random_forest(
    request: MlRandomForestRestorationRequest,
    *,
    artifact_store: ArtifactStore,
) -> MlRestoredRandomForest:
    """Explicitly deserialize verified model bytes; never fit, predict or write.

    This domain operation grants no execution permission and is not connected
    to a product entrypoint. Only an already authorized worker should call it.
    Default backend trust does not replace trusting the original source.
    """
    original = _canonical(request.model_dump(mode="json"))
    request = MlRandomForestRestorationRequest.model_validate(request.model_dump())
    if _canonical(request.model_dump(mode="json")) != original:
        raise ValueError("restoration request normalization drift")
    handoff, recovered = _validated_handoff_context(
        request.handoff_receipt, artifact_store=artifact_store
    )
    return _restore_verified_context(request, handoff, recovered)


def _restore_verified_context(
    request: MlRandomForestRestorationRequest,
    handoff: MlRandomForestHandoffReceipt,
    recovered: MlRecoveredRandomForestArchive,
) -> MlRestoredRandomForest:
    """Only call after normalizing request and replaying the original handoff."""
    spec = recovered.document.spec
    _check_model_container(recovered.model_bytes, request, spec)
    backend = _load_restore_backend(spec)
    untrusted = backend.get_untrusted_types(data=recovered.model_bytes)
    # skops 0.16 deliberately requires explicit trust for Tree: malformed node
    # indices can crash inference. This opt-in is only for original trusted
    # local training output, never an assertion that arbitrary model bytes are
    # safe. Keep the fixed type list independent of discovery and retain the
    # default policy and exact forest/tree/parameter checks below.
    trusted = (
        ["sklearn.tree._tree.Tree"]
        if request.trust_policy == "skops_trusted_local_random_forest_v1"
        else []
    )
    if not isinstance(untrusted, list) or any(name not in trusted for name in untrusted):
        raise ValueError("restoration rejects non-default trusted types")
    # A backend compatibility warning must not silently produce an accepted
    # model. This scope is local to the explicit worker operation.
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        estimator = backend.loads(recovered.model_bytes, trusted=trusted)
    _check_loaded_model(estimator, backend, recovered)
    return MlRestoredRandomForest(
        estimator=estimator, receipt=_restoration_receipt(request, handoff, recovered)
    )


def _restoration_receipt(
    request: MlRandomForestRestorationRequest,
    handoff: MlRandomForestHandoffReceipt,
    recovered: MlRecoveredRandomForestArchive,
) -> MlRandomForestRestorationReceipt:
    """Derive restoration identity without loading; callers must replay sources."""
    spec = recovered.document.spec
    model = handoff.request.validation_receipt.evaluation.request.model_artifact
    payload = {
        "contract_version": "chem_compute_ml.random_forest_restoration_receipt.v1",
        "request": request.model_dump(mode="json"),
        "model_artifact_ref": model.artifact_id,
        "model_sha256": model.sha256,
        "sklearn_version": spec.training_request.expected_sklearn_version,
        "skops_version": spec.expected_skops_version,
        "feature_count": len(recovered.data.feature_columns),
        "tree_count": spec.training_request.manifest.request.parameters["n_estimators"],
        "model_execution_verified": False,
        "qualification_ceiling": "engineering_validation_only",
    }
    receipt = MlRandomForestRestorationReceipt.model_validate(
        {**payload, "request": request, "receipt_sha256": sha256(_canonical(payload)).hexdigest()}
    )
    return receipt


def replay_ml_random_forest_restoration(
    receipt: MlRandomForestRestorationReceipt,
    *,
    artifact_store: ArtifactStore,
) -> MlRestoredRandomForest:
    """Explicitly load a fresh object and compare the original restoration receipt."""
    original = _canonical(receipt.model_dump(mode="json"))
    receipt = MlRandomForestRestorationReceipt.model_validate(receipt.model_dump())
    restored = restore_ml_random_forest(receipt.request, artifact_store=artifact_store)
    if _canonical(restored.receipt.model_dump(mode="json")) != original:
        raise ValueError("restoration receipt drift")
    return restored
