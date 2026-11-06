"""Input manifest shape and reported numeric metrics, without model promotion."""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any

from chem_compute_core.contracts import ArtifactBundle, ParsedResult
from chem_compute_core.local_engine_files import verify_artifact_file


def validate_training_manifest(path: Path) -> dict[str, Any]:
    if path.stat().st_size > 1_000_000:
        raise ValueError("training_manifest_size_limit")
    manifest = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(manifest, dict) and "contract_version" in manifest:
        from chem_compute_ml.training_manifest import (
            MlPreparedTrainingManifest,
            load_ml_training_manifest,
        )

        load_ml_training_manifest(
            MlPreparedTrainingManifest.model_validate_json(json.dumps(manifest, allow_nan=False))
        )
        return manifest
    if (
        not isinstance(manifest, dict)
        or any(
            not isinstance(manifest.get(key), str) or not manifest[key].strip()
            for key in ("dataset_ref", "model_name")
        )
        or not isinstance(manifest.get("parameters"), dict)
    ):
        raise ValueError("training_manifest_dataset_model_parameters_required")
    return manifest


def parse_metric_artifacts(bundle: ArtifactBundle) -> ParsedResult:
    files = []
    refs = []
    if len(bundle.artifacts) > 128:
        raise ValueError("artifact_count_exceeds_128")
    for artifact in bundle.artifacts:
        path = verify_artifact_file(artifact)
        if path.suffix.lower() != ".json":
            continue
        if path.stat().st_size > 10_000_000:
            raise ValueError("metrics_size_limit")
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != artifact.sha256.lower():
            raise ValueError("artifact_changed_before_parsing")
        payload = json.loads(raw)
        metrics = payload.get("metrics", payload) if isinstance(payload, dict) else None
        if (
            not isinstance(metrics, dict)
            or not metrics
            or any(
                isinstance(value, bool)
                or not isinstance(value, int | float)
                or not math.isfinite(value)
                for value in metrics.values()
            )
        ):
            raise ValueError("nonempty_finite_numeric_metrics_required")
        files.append({"name": path.name, "metrics": metrics, "source_sha256": artifact.sha256})
        refs.append(artifact.artifact_id)
    if not files:
        raise ValueError("supported_ml_metrics_artifacts_missing")
    return ParsedResult(
        task_id=bundle.artifacts[0].producer_ref or bundle.run_id,
        parser_id="ml.reported_metrics.v1",
        data={"files": files},
        artifact_refs=refs,
    )
