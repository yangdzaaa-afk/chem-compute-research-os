"""Append validated labels into a new dataset; never rewrite a frozen parent."""

from __future__ import annotations

import csv
import hashlib
import io
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Literal

from chem_compute_core.durable_state import durable_state_payload_sha256
from chem_compute_core.file_output import publish_new_bytes
from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_ml.dataset_ops import (
    DatasetFreezeRequest,
    DatasetSnapshot,
    _freeze_dataset_content,
    _read_csv_rows,
    validate_frozen_dataset_snapshot,
)
from chem_compute_ml.electrochemical_dataset import validate_electrochemical_rows


class MlDatasetUpdateReceipt(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: Literal["chem_compute_ml.dataset_update.v1"] = (
        "chem_compute_ml.dataset_update.v1"
    )
    base_snapshot: DatasetSnapshot
    updated_snapshot: DatasetSnapshot
    added_label_input_sha256: tuple[str, ...]
    update_sha256: str

    @model_validator(mode="after")
    def validate_update(self) -> MlDatasetUpdateReceipt:
        before, after = self.base_snapshot, self.updated_snapshot
        old = {p.input_sha256: p for p in before.label_provenance}
        new = {p.input_sha256: p for p in after.label_provenance}
        added = set(new) - set(old)
        if (
            not old
            or len(old) != before.row_count
            or len(new) != after.row_count
            or not added
            or added != set(self.added_label_input_sha256)
            or len(added) != len(self.added_label_input_sha256)
            or any(new.get(key) != value for key, value in old.items())
        ):
            raise ValueError("dataset update must preserve parent labels and add unique new labels")
        if before.dataset_id == after.dataset_id or before.content_hash == after.content_hash:
            raise ValueError("dataset update requires a new dataset identity and content")
        for name in (
            "feature_recipe",
            "split_strategy",
            "group_columns",
            "electrochemical_policy",
            "qualification_ceiling",
            "side_effect_level",
        ):
            if getattr(before, name) != getattr(after, name):
                raise ValueError(f"dataset update cannot change parent {name}")
        if not set(before.source_refs).issubset(after.source_refs):
            raise ValueError("dataset update must retain parent source refs")
        if self.update_sha256 != durable_state_payload_sha256(
            self.model_dump(mode="json", exclude={"update_sha256"})
        ):
            raise ValueError("dataset update hash mismatch")
        return self


def validate_ml_dataset_update_receipt(
    receipt: Mapping[str, Any] | BaseModel,
) -> MlDatasetUpdateReceipt:
    """Reconstruct the receipt and bind both full snapshots to their current CSVs.

    Hashes alone cannot establish that caller-supplied label metadata describes
    the file. Reuse the same freeze/provenance/group checks as input preparation.
    This is a read-only engineering check, not raw-energy or scientific authority.
    """
    payload = receipt.model_dump(mode="json") if isinstance(receipt, BaseModel) else dict(receipt)
    checked = MlDatasetUpdateReceipt.model_validate_json(json.dumps(payload, allow_nan=False))
    validate_frozen_dataset_snapshot(checked.base_snapshot)
    validate_frozen_dataset_snapshot(checked.updated_snapshot)
    return checked


def validate_ml_dataset_update_labels(
    receipt: Mapping[str, Any] | BaseModel,
    *,
    label_rows: tuple[Mapping[str, Any], ...],
) -> MlDatasetUpdateReceipt:
    """Match freshly derived label content to every added row, without engine imports.

    The application supplies independently rederived labels. This function
    checks their structural hashes and current CSV content, not their producer
    or formula. A self-consistent but changed target cannot pass this match.
    """
    checked = validate_ml_dataset_update_receipt(receipt)
    snapshot = checked.updated_snapshot
    if snapshot.electrochemical_policy is None:
        raise ValueError("derived label comparison requires an electrochemical dataset")
    expected: dict[str, str] = {}
    for row in label_rows:
        serialized = {
            key: json.dumps(value, allow_nan=False)
            if isinstance(value, (dict, list, tuple))
            else str(value)
            for key, value in row.items()
        }
        label = validate_electrochemical_rows(
            [serialized],
            policy=snapshot.electrochemical_policy,
            source_refs=snapshot.source_refs,
            group_columns=snapshot.group_columns,
            feature_columns=snapshot.feature_recipe.feature_columns,
        )[0]
        if label.input_sha256 in expected:
            raise ValueError("derived labels must have unique input identities")
        expected[label.input_sha256] = serialized["label_sha256"]
    if set(expected) != set(checked.added_label_input_sha256):
        raise ValueError("derived labels must cover exactly the added labels")
    content = Path(snapshot.source_hashes[0].source_path).read_bytes()
    if hashlib.sha256(content).hexdigest() != snapshot.content_hash:
        raise ValueError("updated dataset drift after label validation")
    rows, _ = _read_csv_rows(content)
    for row in rows:
        if row["input_sha256"] in expected and row["label_sha256"] != expected[row["input_sha256"]]:
            raise ValueError("updated dataset label differs from freshly derived content")
    return checked


def append_electrochemical_labels(
    base_snapshot: DatasetSnapshot,
    *,
    new_rows: tuple[Mapping[str, Any], ...],
    dataset_id: str,
    destination: Path,
    source_refs: tuple[str, ...],
) -> MlDatasetUpdateReceipt:
    destination = Path(destination)
    if not destination.is_absolute():
        raise ValueError("dataset update destination must be absolute")
    if destination.exists() or destination.is_symlink():
        raise FileExistsError("dataset update cannot overwrite an existing destination")
    request = MlDatasetUpdateRequest(
        base_snapshot=base_snapshot,
        new_rows=tuple(dict(row) for row in new_rows),
        dataset_id=dataset_id,
        destination=str(destination),
        source_refs=source_refs,
    )
    _, receipt, content = _derive_dataset_update(request)
    publish_new_bytes(destination, content)
    return receipt


class MlDatasetUpdateRequest(BaseModel):
    """Explicit inputs sufficient to rederive an incremental label dataset."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: Literal["chem_compute_ml.dataset_update_request.v1"] = (
        "chem_compute_ml.dataset_update_request.v1"
    )
    base_snapshot: DatasetSnapshot
    new_rows: tuple[dict[str, Any], ...] = Field(min_length=1)
    dataset_id: str = Field(min_length=1)
    destination: str = Field(min_length=1)
    source_refs: tuple[str, ...]


class MlDatasetUpdatePlan(BaseModel):
    """Replayable preparation; it grants no execution or scientific authority."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: Literal["chem_compute_ml.dataset_update_plan.v1"] = (
        "chem_compute_ml.dataset_update_plan.v1"
    )
    request: MlDatasetUpdateRequest
    receipt: MlDatasetUpdateReceipt
    plan_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def validate_hash(self) -> MlDatasetUpdatePlan:
        if self.plan_sha256 != durable_state_payload_sha256(
            self.model_dump(mode="json", exclude={"plan_sha256"})
        ):
            raise ValueError("dataset update plan hash mismatch")
        return self


def _derive_dataset_update(
    request: MlDatasetUpdateRequest,
) -> tuple[MlDatasetUpdateRequest, MlDatasetUpdateReceipt, bytes]:
    # Frozen models can still contain mutable rows or be copied without
    # validation. Reconstruct every nested value at the public boundary.
    checked = MlDatasetUpdateRequest.model_validate_json(
        json.dumps(request.model_dump(mode="json"), allow_nan=False)
    )
    base = validate_frozen_dataset_snapshot(checked.base_snapshot)
    if base.electrochemical_policy is None:
        raise ValueError("label update requires an electrochemical parent and non-empty new_rows")
    destination = Path(checked.destination)
    if not destination.is_absolute() or ".." in destination.parts:
        raise ValueError("dataset update destination must be absolute without parent traversal")
    source = Path(base.source_hashes[0].source_path)
    if destination.resolve() == source.resolve():
        raise ValueError("dataset update cannot target its frozen parent")
    parent_content = source.read_bytes()
    if hashlib.sha256(parent_content).hexdigest() != base.content_hash:
        raise ValueError("parent dataset content drift after validation")
    rows, fields = _read_csv_rows(parent_content)
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)
    for row in checked.new_rows:
        if set(row) != set(fields):
            raise ValueError("new label columns must exactly match the frozen parent schema")
        writer.writerow(
            {
                key: json.dumps(value, allow_nan=False)
                if isinstance(value, (dict, list, tuple))
                else value
                for key, value in row.items()
            }
        )
    content = stream.getvalue().encode("utf-8")
    freeze_request = DatasetFreezeRequest(
        dataset_id=checked.dataset_id,
        source_path=str(destination),
        source_refs=tuple(dict.fromkeys((*base.source_refs, *checked.source_refs))),
        split_strategy=base.split_strategy,
        feature_recipe=base.feature_recipe,
        row_identity_columns=base.group_columns,
        electrochemical_policy=base.electrochemical_policy,
    )
    updated = _freeze_dataset_content(freeze_request, content)
    previous = {record.input_sha256 for record in base.label_provenance}
    payload = {
        "contract_version": "chem_compute_ml.dataset_update.v1",
        "base_snapshot": base.model_dump(mode="json"),
        "updated_snapshot": updated.model_dump(mode="json"),
        "added_label_input_sha256": [
            p.input_sha256 for p in updated.label_provenance if p.input_sha256 not in previous
        ],
    }
    receipt = MlDatasetUpdateReceipt.model_validate_json(
        json.dumps(
            {
                **payload,
                "update_sha256": durable_state_payload_sha256(payload),
            }
        )
    )
    return checked, receipt, content


def prepare_ml_dataset_update(request: MlDatasetUpdateRequest) -> MlDatasetUpdatePlan:
    """Revalidate a parent and derive a complete update plan without writing."""
    checked, receipt, _ = _derive_dataset_update(request)
    payload = {
        "contract_version": "chem_compute_ml.dataset_update_plan.v1",
        "request": checked.model_dump(mode="json"),
        "receipt": receipt.model_dump(mode="json"),
    }
    return MlDatasetUpdatePlan.model_validate_json(
        json.dumps({**payload, "plan_sha256": durable_state_payload_sha256(payload)})
    )


def materialize_ml_dataset_update(
    plan: MlDatasetUpdatePlan | Mapping[str, Any], *, expected_plan_sha256: str
) -> MlDatasetUpdateReceipt:
    """Re-derive and exclusively publish, or verify the same complete result.

    The caller supplies the hash retained from preparation. Existing content is
    accepted only when byte-for-byte equal to the rederived CSV and the full
    receipt revalidates. Other existing files are never overwritten or removed.
    Callers own project scope and local write authorization. This is not a
    transaction with a queue, artifact service or scientific result.
    """
    payload = plan.model_dump(mode="json") if isinstance(plan, BaseModel) else dict(plan)
    checked = MlDatasetUpdatePlan.model_validate_json(json.dumps(payload, allow_nan=False))
    if checked.plan_sha256 != expected_plan_sha256:
        raise ValueError("expected dataset update plan hash mismatch")
    request, receipt, content = _derive_dataset_update(checked.request)
    if receipt != checked.receipt:
        raise ValueError("dataset update plan derived receipt drift")
    destination = Path(request.destination)

    def verify_existing() -> MlDatasetUpdateReceipt:
        if destination.is_symlink() or not destination.is_file():
            raise FileExistsError("dataset update destination must be a regular file")
        if destination.read_bytes() != content:
            raise FileExistsError("dataset update destination content drift")
        return validate_ml_dataset_update_receipt(receipt)

    if destination.exists() or destination.is_symlink():
        return verify_existing()
    try:
        publish_new_bytes(destination, content)
    except FileExistsError:
        # An identical concurrent attempt may have completed after the check.
        return verify_existing()
    return validate_ml_dataset_update_receipt(receipt)
