from __future__ import annotations

import json
from hashlib import sha256

import pytest
from chem_compute_core.contracts import ArtifactReceipt, ArtifactRole, DomainRef
from chem_compute_core.execution_lifecycle import (
    EXECUTION_ATTEMPT_CONTRACT_VERSION,
    LEGACY_EXECUTION_ATTEMPT_CONTRACT_VERSION,
    CollectedArtifactIdentity,
    ExecutionActionKind,
    ExecutionAttemptRecord,
    ExecutionLifecycleStage,
)
from pydantic import ValidationError

# Produced independently by the unmodified execution_lifecycle.py at
# 261d39d9807b9683b12d4a19487bcd93f7e3a6dd; do not regenerate with current issue().
_LEGACY_JSON = """{
  "contract_version": "chem_compute_core.execution_attempt.v1",
  "attempt_ref": {"ref_id": "attempt.legacy", "ref_type": "execution_attempt"},
  "action_id": "action.collect",
  "action_kind": "collect",
  "action_name": "vasp_run_collect",
  "attempt_number": 1,
  "task_graph_ref": {"ref_id": "graph.test", "ref_type": "task_graph"},
  "task_node_ref": {"ref_id": "node.test", "ref_type": "task_node"},
  "task_ref": {"ref_id": "task.test", "ref_type": "calculation_task"},
  "decision_package_ref": {
    "ref_id": "decision.test", "ref_type": "research_decision_package"
  },
  "authority_snapshot_ref": "authority.test:1",
  "authority_snapshot_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "authorization_ref": {"ref_id": "authorization.test", "ref_type": "authorization_ticket"},
  "input_refs": [{"ref_id": "input.test", "ref_type": "artifact"}],
  "input_sha256": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  "previous_stage": "observed",
  "stage": "collected",
  "run_ref": {"ref_id": "run.test", "ref_type": "run"},
  "scheduler_job_ref": null,
  "artifact_refs": [{"ref_id": "output.test", "ref_type": "artifact"}],
  "parser_receipt_ref": null,
  "qualification_result_ref": null,
  "failure_ref": null,
  "failure_reason": null,
  "canonical_execution_context": null,
  "canonical_execution_chain": null,
  "idempotency_key": "idempotency.test",
  "recorded_at": "2026-11-03T10:00:00Z",
  "payload_sha256": "6f093db2db4a6a421329dba1687baafa053c54918659072ecb6210c745f2d030"
}"""


def _ref(identity: str, kind: str) -> DomainRef:
    return DomainRef(ref_id=identity, ref_type=kind)


def _artifact(**updates: object) -> ArtifactReceipt:
    artifact = ArtifactReceipt(
        artifact_id="output.test",
        uri="file:///collected/output.log",
        sha256=sha256(b"").hexdigest(),
        byte_size=0,
        media_type="text/plain",
        role=ArtifactRole.RAW_OUTPUT,
        producing_run_id="run.test",
    )
    return artifact.model_copy(update=updates)


def _identity(**updates: object) -> CollectedArtifactIdentity:
    values = {
        "artifact_ref": _ref("output.test", "artifact"),
        "run_ref": _ref("run.test", "run"),
        "sha256": sha256(b"").hexdigest(),
        "byte_size": 0,
        "role": ArtifactRole.RAW_OUTPUT,
        **updates,
    }
    return CollectedArtifactIdentity(**values)


def _attempt(**updates: object) -> ExecutionAttemptRecord:
    legacy = ExecutionAttemptRecord.model_validate_json(_LEGACY_JSON)
    values = {
        field: getattr(legacy, field)
        for field in ExecutionAttemptRecord.model_fields
        if field not in {"contract_version", "payload_sha256"}
    }
    return ExecutionAttemptRecord.issue(**{**values, **updates})


def test_legacy_fixed_json_preserves_full_wire_shape_and_original_hash() -> None:
    payload = json.loads(_LEGACY_JSON)
    original_hash = payload.pop("payload_sha256")
    assert (
        sha256(
            json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
        ).hexdigest()
        == original_hash
    )
    record = ExecutionAttemptRecord.model_validate_json(_LEGACY_JSON)
    assert record.contract_version == LEGACY_EXECUTION_ATTEMPT_CONTRACT_VERSION
    assert record.collected_artifacts == ()
    assert record.model_dump(mode="json") == json.loads(_LEGACY_JSON)
    assert "collected_artifacts" not in record.model_dump(mode="python")
    assert json.loads(record.model_dump_json()) == json.loads(_LEGACY_JSON)
    assert ExecutionAttemptRecord.model_validate(record.model_dump(mode="python")) == record


def test_new_attempt_uses_v2_and_hashes_collected_identity() -> None:
    empty = _attempt()
    bound = _attempt(collected_artifacts=(_identity(),))
    assert empty.contract_version == EXECUTION_ATTEMPT_CONTRACT_VERSION
    assert empty.contract_version == "chem_compute_core.execution_attempt.v2"
    assert empty.model_dump(mode="json")["collected_artifacts"] == []
    assert bound.payload_sha256 != empty.payload_sha256
    assert ExecutionAttemptRecord.model_validate_json(bound.model_dump_json()) == bound
    payload = bound.model_dump(mode="json")
    payload["collected_artifacts"][0]["sha256"] = "c" * 64
    with pytest.raises(ValidationError, match="payload hash mismatch"):
        ExecutionAttemptRecord.model_validate(payload)


def test_legacy_attempt_cannot_claim_new_collection_facts() -> None:
    with pytest.raises(ValidationError, match=r"legacy.*collected"):
        _attempt(
            contract_version=LEGACY_EXECUTION_ATTEMPT_CONTRACT_VERSION,
            collected_artifacts=(_identity(),),
        )


def test_collected_identity_accepts_zero_bytes_and_copies_source_refs() -> None:
    run_ref = _ref("run.test", "run")
    artifact = _artifact()
    identity = CollectedArtifactIdentity.from_artifact(artifact, run_ref=run_ref)
    assert identity == _identity()
    assert identity.byte_size == 0
    run_ref.ref_id = "mutated-run"
    artifact.artifact_id = "mutated-artifact"
    assert identity.run_ref.ref_id == "run.test"
    assert identity.artifact_ref.ref_id == "output.test"
    with pytest.raises(ValidationError, match="frozen"):
        identity.byte_size = 1


@pytest.mark.parametrize("byte_size", [True, False, 0.0, 1.5, "0", -1])
def test_collected_identity_rejects_non_strict_or_negative_sizes(byte_size: object) -> None:
    with pytest.raises(ValidationError):
        _identity(byte_size=byte_size)
    with pytest.raises(ValidationError):
        CollectedArtifactIdentity.from_artifact(
            _artifact(byte_size=byte_size), run_ref=_ref("run.test", "run")
        )


@pytest.mark.parametrize("digest", ["A" * 64, "a" * 63, "g" * 64, "a" * 64 + "\n", b"a" * 64])
def test_collected_identity_rejects_noncanonical_digest(digest: object) -> None:
    with pytest.raises(ValidationError):
        _identity(sha256=digest)
    with pytest.raises(ValidationError):
        CollectedArtifactIdentity.from_artifact(
            _artifact(sha256=digest), run_ref=_ref("run.test", "run")
        )


@pytest.mark.parametrize(
    ("field_name", "value"),
    [
        ("artifact_ref", _ref("output.test", "run")),
        ("artifact_ref", _ref("", "artifact")),
        ("run_ref", _ref("run.test", "artifact")),
        ("run_ref", _ref("", "run")),
        ("role", "not-a-role"),
    ],
)
def test_collected_identity_rejects_invalid_refs_and_roles(field_name: str, value: object) -> None:
    with pytest.raises(ValidationError):
        _identity(**{field_name: value})


def test_collected_identity_factory_rejects_wrong_run_and_invalid_copied_role() -> None:
    with pytest.raises(ValueError, match="run"):
        CollectedArtifactIdentity.from_artifact(
            _artifact(producing_run_id="another.run"), run_ref=_ref("run.test", "run")
        )
    with pytest.raises(ValidationError):
        CollectedArtifactIdentity.from_artifact(
            _artifact(role="not-a-role"), run_ref=_ref("run.test", "run")
        )


def test_collected_identity_snapshots_and_strictly_revalidates_domain_refs() -> None:
    artifact_ref, run_ref = _ref("output.test", "artifact"), _ref("run.test", "run")
    identity = _identity(artifact_ref=artifact_ref, run_ref=run_ref)
    artifact_ref.ref_id = "mutated-artifact"
    run_ref.ref_id = "mutated-run"
    assert identity.artifact_ref.ref_id == "output.test"
    assert identity.run_ref.ref_id == "run.test"
    with pytest.raises(ValidationError):
        CollectedArtifactIdentity.from_artifact(
            _artifact(artifact_id=b"output.test"), run_ref=_ref("run.test", "run")
        )
    with pytest.raises(ValidationError):
        _identity(run_ref=_ref("run.test", "run").model_copy(update={"ref_id": b"run.test"}))


def test_collected_attempt_requires_unique_exact_refs_and_matching_run() -> None:
    identity = _identity()
    invalid = (
        {"collected_artifacts": (identity, identity)},
        {"artifact_refs": (identity.artifact_ref, identity.artifact_ref)},
        {"artifact_refs": (_ref("other.output", "artifact"),)},
        {"artifact_refs": (identity.artifact_ref, _ref("extra.output", "artifact"))},
        {"collected_artifacts": (_identity(run_ref=_ref("other.run", "run")),)},
    )
    for updates in invalid:
        with pytest.raises(ValidationError):
            _attempt(**{"collected_artifacts": (identity,), **updates})


@pytest.mark.parametrize(
    ("previous_stage", "stage", "action_kind", "allowed"),
    [
        (None, ExecutionLifecycleStage.PREPARED, ExecutionActionKind.PREPARE, False),
        (
            ExecutionLifecycleStage.PREPARED,
            ExecutionLifecycleStage.SUBMITTED,
            ExecutionActionKind.SUBMIT,
            False,
        ),
        (
            ExecutionLifecycleStage.SUBMITTED,
            ExecutionLifecycleStage.OBSERVED,
            ExecutionActionKind.OBSERVE,
            False,
        ),
        (
            ExecutionLifecycleStage.OBSERVED,
            ExecutionLifecycleStage.COLLECTED,
            ExecutionActionKind.COLLECT,
            True,
        ),
        (
            ExecutionLifecycleStage.COLLECTED,
            ExecutionLifecycleStage.PARSED,
            ExecutionActionKind.PARSE,
            True,
        ),
        (
            ExecutionLifecycleStage.PARSED,
            ExecutionLifecycleStage.QUALIFIED,
            ExecutionActionKind.QUALIFY,
            True,
        ),
        (
            ExecutionLifecycleStage.OBSERVED,
            ExecutionLifecycleStage.FAILED,
            ExecutionActionKind.FAIL,
            False,
        ),
        (
            ExecutionLifecycleStage.COLLECTED,
            ExecutionLifecycleStage.FAILED,
            ExecutionActionKind.FAIL,
            True,
        ),
        (
            ExecutionLifecycleStage.PARSED,
            ExecutionLifecycleStage.BLOCKED,
            ExecutionActionKind.BLOCK,
            True,
        ),
        (
            ExecutionLifecycleStage.PREPARED,
            ExecutionLifecycleStage.CANCELLED,
            ExecutionActionKind.CANCEL,
            False,
        ),
    ],
)
def test_collected_identity_stage_boundary(
    previous_stage: ExecutionLifecycleStage | None,
    stage: ExecutionLifecycleStage,
    action_kind: ExecutionActionKind,
    allowed: bool,
) -> None:
    values: dict[str, object] = {
        "previous_stage": previous_stage,
        "stage": stage,
        "action_kind": action_kind,
        "collected_artifacts": (_identity(),),
        "failure_reason": "test failure"
        if stage in {ExecutionLifecycleStage.FAILED, ExecutionLifecycleStage.BLOCKED}
        else None,
    }
    if stage in {ExecutionLifecycleStage.PARSED, ExecutionLifecycleStage.QUALIFIED}:
        values["parser_receipt_ref"] = _ref("parser.test", "parser_receipt")
    if stage is ExecutionLifecycleStage.QUALIFIED:
        values["qualification_result_ref"] = _ref("qualification.test", "qualification_result")
    if allowed:
        assert _attempt(**values).collected_artifacts == (_identity(),)
    else:
        with pytest.raises(ValidationError, match=r"collected.*stage"):
            _attempt(**values)


def test_invalid_copied_collected_identity_is_revalidated_by_attempt() -> None:
    copied = _identity().model_copy(update={"byte_size": True})
    with pytest.raises(ValidationError):
        _attempt(collected_artifacts=(copied,))
