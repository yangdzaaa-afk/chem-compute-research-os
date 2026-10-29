"""Recover ranking previews through the shared durable-state port.

No independent storage, training, model registration or artifact authority is
introduced here. The caller selects the store and its permitted local scope.
"""

from __future__ import annotations

import json
from datetime import datetime

from chem_compute_core.durable_state import (
    DurableStateKey,
    DurableStateRecord,
    DurableStateStorePort,
    DurableStateWriteRequest,
    DurableStateWriteStatus,
)
from pydantic import BaseModel, ConfigDict, model_validator

from chem_compute_ml.active_learning import (
    MlActiveLearningBridge,
    MlActiveLearningBridgeRequest,
    build_ml_active_learning_bridge,
)

RANKING_ARCHIVE_VERSION = "chem_compute_ml.ranking_archive.v1"
RANKING_ARCHIVE_SCOPE = "ml.active_learning_rankings"


class MlRankingSnapshot(BaseModel):
    """The existing archive payload, validated independently of its storage.

    Replay establishes internal consistency of caller-provided preview data.
    An attached prediction-evaluation receipt additionally rereads its dataset,
    opaque model bytes and predictions. No path performs model inference.
    Attached candidate imports also reverify their pool and prediction files.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    request: MlActiveLearningBridgeRequest
    bridge: MlActiveLearningBridge

    @model_validator(mode="after")
    def validate_derivation(self) -> MlRankingSnapshot:
        request = MlActiveLearningBridgeRequest.model_validate_json(self.request.model_dump_json())
        bridge = MlActiveLearningBridge.model_validate_json(self.bridge.model_dump_json())
        if bridge != build_ml_active_learning_bridge(request):
            raise ValueError("ranking archive derived content drift")
        return self


def build_ml_ranking_snapshot(request: MlActiveLearningBridgeRequest) -> MlRankingSnapshot:
    request = MlActiveLearningBridgeRequest.model_validate_json(request.model_dump_json())
    return MlRankingSnapshot(request=request, bridge=build_ml_active_learning_bridge(request))


def _decode(record: DurableStateRecord, key: DurableStateKey) -> MlActiveLearningBridge:
    record = DurableStateRecord.model_validate(record.model_dump())
    if record.key != key or record.schema_ref != RANKING_ARCHIVE_VERSION:
        raise ValueError("ranking archive identity or schema mismatch")
    snapshot = MlRankingSnapshot.model_validate_json(json.dumps(record.payload, allow_nan=False))
    if snapshot.request.request_id != key.entity_id:
        raise ValueError("ranking archive derived content drift")
    return snapshot.bridge


def read_ml_active_learning_bridge(
    request_id: str,
    *,
    state_store: DurableStateStorePort,
) -> MlActiveLearningBridge | None:
    """Replay rankings; attached imported evaluations also reverify local sources."""
    key = DurableStateKey(scope=RANKING_ARCHIVE_SCOPE, entity_id=request_id)
    record = state_store.read(key)
    return None if record is None else _decode(record, key)


def persist_ml_active_learning_bridge(
    request: MlActiveLearningBridgeRequest,
    *,
    state_store: DurableStateStorePort,
    recorded_at: datetime,
) -> MlActiveLearningBridge:
    """Create one immutable ranking identity; exact replay is safe after restart."""
    snapshot = build_ml_ranking_snapshot(request)
    key = DurableStateKey(scope=RANKING_ARCHIVE_SCOPE, entity_id=snapshot.request.request_id)
    payload = snapshot.model_dump(mode="json")
    existing = state_store.read(key)
    if existing is not None:
        restored = _decode(existing, key)
        if existing.payload != payload:
            raise ValueError("ranking archive identity or payload drift")
        return restored
    receipt = state_store.compare_and_set(
        DurableStateWriteRequest(
            key=key,
            schema_ref=RANKING_ARCHIVE_VERSION,
            expected_revision=0,
            payload=payload,
            recorded_at=recorded_at,
        )
    )
    record = receipt.record
    if receipt.status == DurableStateWriteStatus.CONFLICT:
        record = state_store.read(key)
    if record is None or record.payload != payload:
        raise ValueError("ranking archive write conflict or payload drift")
    return _decode(record, key)
