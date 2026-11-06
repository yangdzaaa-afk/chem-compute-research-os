"""Bind collected candidate evidence to a new dataset and next-round preparation.

The campaign consumes structural dataset receipts, never an engine import. This
does not derive labels, qualify science, train models or enqueue new computation.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Mapping
from typing import Any, Literal

from chem_compute_core.durable_state import durable_state_payload_sha256
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SerializerFunctionWrapHandler,
    model_serializer,
    model_validator,
)

from chem_compute_campaign.campaign_queue_orchestrator import (
    _validate_ml_candidate_prediction_summary,
    _validate_ml_prediction_provenance,
)
from chem_compute_core import QueueTaskReaderPort, QueueTaskRecord, QueueTaskState


class MlCampaignNextRoundPlan(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: Literal["chem_compute_campaign.ml_next_round.v1"] = (
        "chem_compute_campaign.ml_next_round.v1"
    )
    plan_id: str
    round_id: str
    campaign_id: str
    graph_id: str
    dataset_update_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    dataset_ref: str
    dataset_content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    dataset_snapshot_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    result_bindings: tuple[dict[str, Any], ...]
    required_next_actions: tuple[str, ...] = (
        "prepare_ml_input_objects_for_updated_snapshot",
        "review_training_resource_budget",
        "compile_ml_training_evaluation_preview",
    )
    training_performed: Literal[False] = False
    runner_dispatch_permitted: Literal[False] = False
    scientific_qualification_performed: Literal[False] = False
    qualification_ceiling: Literal["engineering_validation"] = "engineering_validation"


class _CollectedSourceEvidence(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    energy_source_ref: str
    state_ref: str
    structure_identity_ref: str
    task_id: str
    run_id: str
    artifact_refs: tuple[str, ...] = Field(min_length=4, max_length=7)
    receipt_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    # A trusted adapter supplies this only after domain readback. Exclude the
    # internal comparison value so historical result JSON and hashes stay fixed.
    input_receipt_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$", exclude=True)
    publication_binding_ref: str | None = Field(
        default=None, pattern=r"^ml\.state-input-publication\.[0-9a-f]{64}$"
    )

    @model_serializer(mode="wrap")
    def serialize_optional_publication(
        self, handler: SerializerFunctionWrapHandler
    ) -> dict[str, Any]:
        value: dict[str, Any] = handler(self)
        if self.publication_binding_ref is None:
            value.pop("publication_binding_ref", None)
        return value

    @model_validator(mode="after")
    def validate_refs(self) -> _CollectedSourceEvidence:
        refs = (
            self.energy_source_ref,
            self.state_ref,
            self.structure_identity_ref,
            self.task_id,
            self.run_id,
            *self.artifact_refs,
        )
        if (
            any(not ref.strip() or ref != ref.strip() for ref in refs)
            or len(self.artifact_refs) not in {4, 7}
            or len(set(self.artifact_refs)) != len(self.artifact_refs)
        ):
            raise ValueError("collected source references must be nonempty, trimmed and distinct")
        return self


class _CollectedLabelEvidence(BaseModel):
    """Trusted application projection; campaign never reparses engine outputs."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    contract_version: Literal["chem_compute_campaign.collected_label_evidence.v1"]
    label_input_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    label_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    reaction_edge_ref: str
    structure_identity_refs: tuple[str, ...] = Field(min_length=1)
    sources: tuple[_CollectedSourceEvidence, ...] = Field(min_length=2, max_length=256)
    source_payload_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def validate_coverage(self) -> _CollectedLabelEvidence:
        refs = (self.reaction_edge_ref, *self.structure_identity_refs)
        if any(not ref.strip() or ref != ref.strip() for ref in refs):
            raise ValueError("collected label references must be nonempty and trimmed")
        if (
            len({s.energy_source_ref for s in self.sources}) != len(self.sources)
            or len({s.state_ref for s in self.sources}) != len(self.sources)
            or len(set(self.structure_identity_refs)) != len(self.structure_identity_refs)
            or {s.structure_identity_ref for s in self.sources} != set(self.structure_identity_refs)
        ):
            raise ValueError("collected label source coverage mismatch")
        return self


def _labels(snapshot: dict[str, Any]) -> dict[str, dict[str, Any]]:
    records = snapshot.get("label_provenance")
    if (
        not isinstance(records, list)
        or not records
        or any(not isinstance(r, dict) for r in records)
    ):
        raise ValueError("dataset feedback requires label provenance")
    required = {
        "input_sha256",
        "row_sha256",
        "reaction_edge_ref",
        "structure_identity_refs",
        "energy_source_refs",
        "evidence_refs",
    }
    if any(not required.issubset(record) for record in records):
        raise ValueError("dataset feedback label provenance fields missing")
    labels = {r["input_sha256"]: r for r in records}
    if len(labels) != len(records) or len(labels) != snapshot.get("row_count"):
        raise ValueError("dataset feedback requires unique labels for every row")
    return labels


def _match_candidate_label_identity(
    task_payload: dict[str, Any], lineage: dict[str, Any], label: dict[str, Any]
) -> dict[str, Any] | None:
    """Consume explicit roles from durable provenance, without an engine import.

    Imported bindings never fall back to the historical candidate-ID match. No
    files are read here; the persisted queue observation is the source binding.
    """
    candidate = task_payload.get("candidate_ref")
    if "candidate_prediction_binding" not in lineage:
        if candidate not in {label["reaction_edge_ref"], *label["structure_identity_refs"]}:
            raise ValueError("completed candidate does not match label structure/reaction identity")
        return None
    binding = lineage["candidate_prediction_binding"]
    if not isinstance(binding, dict) or binding.get("contract_version") != (
        "chem_compute_ml.candidate_prediction_binding.v1"
    ):
        raise ValueError("candidate prediction binding contract mismatch")
    spec = binding.get("label_identity_spec")
    if (
        not isinstance(spec, dict)
        or set(spec) != {"contract_version", "reaction_column", "structure_columns"}
        or spec.get("contract_version") != "chem_compute_ml.candidate_label_identity.v1"
    ):
        raise ValueError("imported candidate feedback requires explicit label identity roles")
    reaction, structures = spec["reaction_column"], spec["structure_columns"]
    if not isinstance(reaction, str) or not isinstance(structures, (list, tuple)) or not structures:
        raise ValueError("candidate label identity roles invalid")
    columns = (reaction, *structures)
    if any(not isinstance(col, str) or not col.strip() or col != col.strip() for col in columns):
        raise ValueError("candidate label identity role columns invalid")
    if len(set(columns)) != len(columns):
        raise ValueError("candidate label identity role columns must be distinct")
    record = _validate_ml_candidate_prediction_summary(task_payload, binding)
    identities = record.get("identity_refs")
    if not isinstance(identities, dict) or any(
        not isinstance(identities.get(col), str)
        or not identities[col].strip()
        or identities[col] != identities[col].strip()
        for col in columns
    ):
        raise ValueError("candidate label identity role values missing or invalid")
    expected_structures = [identities[col] for col in structures]
    if (
        identities[reaction] != label["reaction_edge_ref"]
        or len(set(expected_structures)) != len(expected_structures)
        or set(expected_structures) != set(label["structure_identity_refs"])
    ):
        raise ValueError("completed candidate label reaction/structure identity mismatch")
    return {
        "contract_version": "chem_compute_campaign.candidate_label_match.v1",
        "spec": {
            "contract_version": spec["contract_version"],
            "reaction_column": reaction,
            "structure_columns": list(structures),
        },
        "reaction_edge_ref": identities[reaction],
        "structure_identity_refs": sorted(expected_structures),
        "candidate_row_sha256": record["candidate_row_sha256"],
        "candidate_prediction_receipt_sha256": binding["receipt_sha256"],
    }


def _is_prepared_state_task(task: QueueTaskRecord) -> bool:
    payload = task.spec.task_payload
    marked = (
        payload.get("task_kind") == "prepared_candidate_state"
        or any(
            key in payload
            for key in (
                "parent_task_id",
                "candidate_state_plan_id",
                "preparation_sha256",
                "prepared_input",
            )
        )
        or re.search(r"\.state\.[0-9a-f]{64}$", task.spec.task_id) is not None
        or any(ref.startswith("ml-state-plan.") for ref in task.spec.evidence_refs)
    )
    if marked and payload.get("task_kind") != "prepared_candidate_state":
        raise ValueError("prepared state task kind missing or inconsistent")
    return marked


def _bind_prepared_state_source(
    task: QueueTaskRecord, source: _CollectedSourceEvidence
) -> dict[str, Any] | None:
    """Compare an opaque planned receipt to the trusted domain readback digest.

    Campaign does not parse engine receipts or authenticate the queue issuer.
    The adapter revalidates the complete collected input; exact digest equality
    then binds those verified bytes and identities to this task's fixed input.
    """
    if not _is_prepared_state_task(task):
        return None
    payload = task.spec.task_payload
    parent, plan, preparation = (
        payload.get("parent_task_id"),
        payload.get("candidate_state_plan_id"),
        payload.get("preparation_sha256"),
    )
    if (
        not isinstance(parent, str)
        or not parent.strip()
        or parent != parent.strip()
        or not isinstance(plan, str)
        or re.fullmatch(r"ml-state-plan\.[0-9a-f]{64}", plan) is None
        or not isinstance(preparation, str)
        or re.fullmatch(r"[0-9a-f]{64}", preparation) is None
        or payload.get("state_ref") != source.state_ref
        or payload.get("structure_identity_ref") != source.structure_identity_ref
        or task.spec.task_id
        != parent + ".state." + durable_state_payload_sha256({"state_ref": source.state_ref})
    ):
        raise ValueError("prepared state task identity or preparation mismatch")
    prepared = payload.get("prepared_input")
    if (
        not isinstance(prepared, dict)
        or set(prepared) != {"render_receipt", "receipt_sha256"}
        or not isinstance(prepared.get("render_receipt"), dict)
        or len(source.artifact_refs) != 7
        or source.input_receipt_sha256 is None
        or prepared.get("receipt_sha256") != source.input_receipt_sha256
        or durable_state_payload_sha256(prepared["render_receipt"]) != source.input_receipt_sha256
    ):
        raise ValueError("collected input does not match fixed prepared state receipt")
    if not {parent, plan, "vasp.daily-input-receipt." + source.input_receipt_sha256}.issubset(
        task.spec.evidence_refs
    ):
        raise ValueError("prepared state task preparation evidence missing")
    return {
        "contract_version": "chem_compute_campaign.prepared_state_feedback.v1",
        "task_id": task.spec.task_id,
        "run_id": source.run_id,
        "parent_task_id": parent,
        "candidate_state_plan_id": plan,
        "preparation_sha256": preparation,
        "state_ref": source.state_ref,
        "structure_identity_ref": source.structure_identity_ref,
        "input_receipt_sha256": source.input_receipt_sha256,
        "task_spec_sha256": durable_state_payload_sha256(task.spec.model_dump(mode="json")),
    }


def plan_ml_campaign_next_round(
    *,
    round_id: str,
    campaign_id: str,
    graph_id: str,
    queue_consumer: QueueTaskReaderPort,
    dataset_update: Mapping[str, Any] | BaseModel,
    label_task_bindings: Mapping[str, str],
    dataset_update_validator: Callable[[Mapping[str, Any]], Mapping[str, Any] | BaseModel]
    | None = None,
    collected_reactions: tuple[Mapping[str, Any] | BaseModel, ...] | None = None,
    collected_reaction_validator: Callable[
        [Mapping[str, Any], tuple[dict[str, Any], ...]], tuple[Mapping[str, Any], ...]
    ]
    | None = None,
) -> MlCampaignNextRoundPlan:
    """Plan from completed evidence and an explicitly injected domain validator.

    The trusted application adapter supplies the ML validator; it is never a
    JSON-controlled flag. Campaign owns queue/evidence binding, while ML owns
    CSV, provenance and split validation. Missing validation fails before reads.
    """
    if not callable(dataset_update_validator):
        raise ValueError("dataset feedback requires an explicit dataset_update_validator")
    if collected_reactions is not None and (
        not collected_reactions or not callable(collected_reaction_validator)
    ):
        raise ValueError("collected feedback requires nonempty reactions and an explicit validator")
    if collected_reactions is None and collected_reaction_validator is not None:
        raise ValueError("collected feedback validator requires reaction sources")
    for value in (round_id, campaign_id, graph_id):
        if not isinstance(value, str) or not value.strip():
            raise ValueError("next round requires explicit round/campaign/graph identities")
    payload = (
        dataset_update.model_dump(mode="json")
        if isinstance(dataset_update, BaseModel)
        else dict(dataset_update)
    )
    payload = json.loads(json.dumps(payload, allow_nan=False))
    if set(payload) != {
        "contract_version",
        "base_snapshot",
        "updated_snapshot",
        "added_label_input_sha256",
        "update_sha256",
    }:
        raise ValueError("dataset update receipt fields missing or unknown")
    digest = payload.get("update_sha256")
    if payload.get(
        "contract_version"
    ) != "chem_compute_ml.dataset_update.v1" or digest != durable_state_payload_sha256(
        {k: v for k, v in payload.items() if k != "update_sha256"}
    ):
        raise ValueError("dataset update contract or hash mismatch")
    # Validate a separate JSON copy, then require the exact supplied receipt.
    # A validator may reject drift but must never silently repair caller input.
    expected_payload_sha256 = durable_state_payload_sha256(payload)
    checked = dataset_update_validator(json.loads(json.dumps(payload, allow_nan=False)))
    if isinstance(checked, BaseModel):
        checked = checked.model_dump(mode="json")
    if (
        not isinstance(checked, Mapping)
        or durable_state_payload_sha256(dict(checked)) != expected_payload_sha256
    ):
        raise ValueError("dataset update validator returned content drift")
    before, after = payload["base_snapshot"], payload["updated_snapshot"]
    required = {
        "dataset_id",
        "content_hash",
        "feature_recipe",
        "row_count",
        "source_refs",
        "source_hashes",
        "split_strategy",
        "group_columns",
        "electrochemical_policy",
        "qualification_ceiling",
        "side_effect_level",
        "label_provenance",
    }
    if any(
        not isinstance(snapshot, dict) or not required.issubset(snapshot)
        for snapshot in (before, after)
    ):
        raise ValueError("dataset feedback snapshot fields missing")
    old, new = _labels(before), _labels(after)
    added = set(new) - set(old)
    if (
        not added
        or added != set(payload["added_label_input_sha256"])
        or any(new.get(key) != value for key, value in old.items())
        or before["dataset_id"] == after["dataset_id"]
        or before["content_hash"] == after["content_hash"]
    ):
        raise ValueError("dataset update must preserve old labels and bind new labels")
    for name in (
        "feature_recipe",
        "split_strategy",
        "group_columns",
        "electrochemical_policy",
        "qualification_ceiling",
        "side_effect_level",
    ):
        if before.get(name) != after.get(name):
            raise ValueError(f"dataset feedback cannot change {name}")
    if (
        after.get("qualification_ceiling") != "fixture_validated_only"
        or after.get("side_effect_level") != "P0"
        or after.get("electrochemical_policy") is None
    ):
        raise ValueError("dataset feedback requires the validated local electrochemical boundary")
    if len(label_task_bindings) != len(added) or set(label_task_bindings.values()) != added:
        raise ValueError("completed task bindings must cover each added label exactly once")
    collected: dict[str, _CollectedLabelEvidence] = {}
    if collected_reactions is not None:
        raw = tuple(
            item.model_dump(mode="json") if isinstance(item, BaseModel) else dict(item)
            for item in collected_reactions
        )
        raw = tuple(json.loads(json.dumps(raw, allow_nan=False)))
        expected_hashes = tuple(durable_state_payload_sha256(item) for item in raw)
        validation_update = json.loads(json.dumps(payload, allow_nan=False))
        if collected_reaction_validator is None:
            # Unreachable: the entry guard already requires a callable validator here.
            raise ValueError(
                "collected feedback requires nonempty reactions and an explicit validator"
            )
        projections = collected_reaction_validator(validation_update, raw)
        if (
            durable_state_payload_sha256(validation_update) != expected_payload_sha256
            or tuple(durable_state_payload_sha256(item) for item in raw) != expected_hashes
            or not isinstance(projections, (tuple, list))
            or len(projections) != len(raw)
        ):
            raise ValueError("collected reaction validator returned content drift")
        for projection, source_hash in zip(projections, expected_hashes, strict=True):
            evidence = _CollectedLabelEvidence.model_validate_json(
                json.dumps(projection, allow_nan=False)
            )
            if (
                evidence.source_payload_sha256 != source_hash
                or evidence.label_input_sha256 in collected
            ):
                raise ValueError("collected reaction source hash or duplicate label mismatch")
            collected[evidence.label_input_sha256] = evidence
        if set(collected) != added:
            raise ValueError("collected reactions must cover exactly the added labels")
    bindings: list[dict[str, Any]] = []
    for task_id, label_hash in sorted(label_task_bindings.items()):
        task = queue_consumer.get_task(task_id)
        if task is None or task.state != QueueTaskState.COMPLETED or not task.run_id:
            raise ValueError("label feedback requires a completed task with a run identity")
        if task.spec.campaign_id != campaign_id or task.spec.graph_id != graph_id:
            raise ValueError("completed task campaign/graph mismatch")
        label = new[label_hash]
        candidate = task.spec.task_payload.get("candidate_ref")
        collected_evidence = collected.get(label_hash)
        prepared_task = _is_prepared_state_task(task)
        if prepared_task and collected_evidence is None:
            raise ValueError("prepared state feedback requires validated collected reactions")
        prepared_bindings = []
        if collected_evidence is not None:
            if (
                collected_evidence.reaction_edge_ref != label["reaction_edge_ref"]
                or set(collected_evidence.structure_identity_refs)
                != set(label["structure_identity_refs"])
                or {s.energy_source_ref for s in collected_evidence.sources}
                != set(label["energy_source_refs"])
                or task_id not in {s.task_id for s in collected_evidence.sources}
            ):
                raise ValueError("collected reaction label or candidate task coverage mismatch")
            for source in collected_evidence.sources:
                source_task = queue_consumer.get_task(source.task_id)
                if (
                    source_task is None
                    or source_task.state != QueueTaskState.COMPLETED
                    or source_task.run_id != source.run_id
                    or source_task.spec.engine_family != "vasp"
                    or source_task.spec.campaign_id != campaign_id
                    or source_task.spec.graph_id != graph_id
                    or not set(source.artifact_refs).issubset(source_task.produced_evidence_refs)
                ):
                    raise ValueError(
                        "collected state task/run/engine/scope/artifact evidence mismatch"
                    )
                prepared_binding = _bind_prepared_state_source(source_task, source)
                if prepared_binding is not None:
                    if not prepared_task or any(
                        source_task.spec.task_payload.get(key) != task.spec.task_payload.get(key)
                        for key in (
                            "parent_task_id",
                            "candidate_state_plan_id",
                            "preparation_sha256",
                            "candidate_ref",
                            "proposal_id",
                            "selection_score",
                            "uncertainty",
                            "prediction_provenance",
                            "prediction_provenance_sha256",
                        )
                    ):
                        raise ValueError("collected prepared states must share one candidate plan")
                    prepared_bindings.append(prepared_binding)
            if prepared_task and len(prepared_bindings) != len(collected_evidence.sources):
                raise ValueError("prepared state reaction cannot mix unprepared source tasks")
            if prepared_task and len(
                {b["structure_identity_ref"] for b in prepared_bindings}
            ) != len(prepared_bindings):
                raise ValueError(
                    "prepared state reaction requires one state per prepared structure"
                )
        elif not label["energy_source_refs"] or not set(label["energy_source_refs"]).issubset(
            task.produced_evidence_refs
        ):
            raise ValueError("label energy sources are not bound by collected task evidence")
        lineage = task.spec.task_payload.get("prediction_provenance")
        if isinstance(lineage, dict):
            _validate_ml_prediction_provenance(lineage)
        if (
            not isinstance(lineage, dict)
            or task.spec.task_payload.get("prediction_provenance_sha256")
            != durable_state_payload_sha256(lineage)
            or lineage.get("dataset_ref") != before["dataset_id"]
            or lineage.get("dataset_content_hash") != before["content_hash"]
            or lineage.get("dataset_validation_sha256") != durable_state_payload_sha256(before)
            or lineage.get("group_columns") != before["group_columns"]
            or lineage.get("split_strategy_ref") != before["split_strategy"]["strategy_id"]
            or lineage.get("feature_recipe_ref") != before["feature_recipe"]["recipe_id"]
        ):
            raise ValueError("completed proposal dataset lineage mismatch")
        label_identity = _match_candidate_label_identity(task.spec.task_payload, lineage, label)
        bindings.append(
            {
                "task_id": task_id,
                "run_id": task.run_id,
                "candidate_ref": candidate,
                "label_input_sha256": label_hash,
                "produced_evidence_refs": list(task.produced_evidence_refs),
                "prediction_provenance_sha256": task.spec.task_payload[
                    "prediction_provenance_sha256"
                ],
                **(
                    {"candidate_label_identity": label_identity}
                    if label_identity is not None
                    else {}
                ),
                **(
                    {"collected_label_evidence": collected_evidence.model_dump(mode="json")}
                    if collected_evidence is not None
                    else {}
                ),
                **(
                    {
                        "prepared_state_task_bindings": sorted(
                            prepared_bindings, key=lambda b: b["task_id"]
                        )
                    }
                    if prepared_bindings
                    else {}
                ),
            }
        )
    identity = {
        "round_id": round_id,
        "campaign_id": campaign_id,
        "graph_id": graph_id,
        "dataset_update_sha256": digest,
        "result_bindings": bindings,
    }
    return MlCampaignNextRoundPlan(
        plan_id=f"ml-next-round.{durable_state_payload_sha256(identity)}",
        round_id=round_id,
        campaign_id=campaign_id,
        graph_id=graph_id,
        dataset_update_sha256=digest,
        dataset_ref=after["dataset_id"],
        dataset_content_hash=after["content_hash"],
        dataset_snapshot_sha256=durable_state_payload_sha256(after),
        result_bindings=tuple(bindings),
    )
