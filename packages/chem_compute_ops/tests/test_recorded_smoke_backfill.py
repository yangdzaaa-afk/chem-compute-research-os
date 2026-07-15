from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path

import pytest
from chem_compute_core.contracts import (
    ClaimEligibility,
    EvidenceLevel,
    GateStatus,
)
from chem_compute_ops.local_artifact_store import LocalArtifactStoreAdapter
from chem_compute_ops.recorded_smoke_backfill import (
    RecordedSmokeBackfillDeniedError,
    RecordedSmokeBackfillIntegrityError,
    RecordedSmokeBackfillRequest,
    RecordedSmokeBackfillService,
    RecordedSmokeEngine,
    recorded_smoke_evidence_policy,
)

from chem_compute_core import (
    ArtifactStore,
    AuthorizationTicketModel,
    ObjectStoreNamespacePolicy,
    ObjectStoreWriteStatus,
    SideEffectLevel,
    build_local_object_store_profile,
)


@pytest.mark.parametrize(
    ("engine_family", "evidence_level"),
    [
        (RecordedSmokeEngine.VASP, EvidenceLevel.AUTHORIZED_REAL_COMPUTE),
        (RecordedSmokeEngine.GAUSSIAN, EvidenceLevel.AUTHORIZED_REAL_COMPUTE),
        (RecordedSmokeEngine.MD, EvidenceLevel.AUTHORIZED_REAL_COMPUTE),
        (RecordedSmokeEngine.ML, EvidenceLevel.MODEL_PREDICTION),
    ],
)
def test_recorded_smoke_policy_preserves_engineering_only_ceiling(
    engine_family: RecordedSmokeEngine,
    evidence_level: EvidenceLevel,
) -> None:
    policy = recorded_smoke_evidence_policy(engine_family)

    assert policy.evidence_level == evidence_level
    assert policy.claim_eligibility_ceiling == ClaimEligibility.ENGINEERING_VALIDATION
    assert policy.validation_statuses == (GateStatus.PASS, GateStatus.BLOCKED)
    assert policy.claim_release_performed is False
    assert policy.capability_promotion_performed is False
    assert policy.limitations


def test_recorded_smoke_backfill_persists_verified_unique_artifacts_and_evidence(
    tmp_path: Path,
) -> None:
    context = _context(tmp_path)

    receipt = context.service.backfill(context.request)

    assert receipt.engine_family == RecordedSmokeEngine.VASP
    assert receipt.source_task_id == "SYS-T0079"
    assert receipt.source_run_id == "run.sys-t0079.test"
    assert receipt.source_manifest_ref.ref_id.startswith("artifact.sha256.")
    assert receipt.source_registry_ref.ref_id.startswith("artifact.sha256.")
    assert receipt.source_authorization_ref.ref_id.startswith("artifact.sha256.")
    assert receipt.source_execution_ref.ref_id.startswith("artifact.sha256.")
    assert len(receipt.artifact_store_receipts) == 7
    assert len(receipt.artifact_store_read_receipts) == 7
    assert all(
        item.status == ObjectStoreWriteStatus.STORED
        for item in receipt.artifact_store_receipts
    )
    assert all(
        item.integrity_verified is True
        and item.shared_infrastructure_touched is False
        for item in receipt.artifact_store_read_receipts
    )
    assert {(item.name, item.reason) for item in receipt.skipped_artifacts} == {
        ("duplicate.dat", "duplicate_sha256"),
        ("empty.out", "empty_artifact"),
    }
    assert receipt.provenance_write_receipt.status == ObjectStoreWriteStatus.STORED
    assert receipt.evidence_write_receipt.status == ObjectStoreWriteStatus.STORED
    assert receipt.evidence_read_receipt.integrity_verified is True
    projection = receipt.evidence_read_receipt.projection
    assert projection.evidence_level == EvidenceLevel.AUTHORIZED_REAL_COMPUTE
    assert projection.claim_eligibility_ceiling == (
        ClaimEligibility.ENGINEERING_VALIDATION
    )
    assert projection.validation_statuses == (GateStatus.PASS, GateStatus.BLOCKED)
    assert len(projection.artifact_refs) == 1
    assert len(projection.log_refs) == 2
    assert projection.read_only is True
    assert projection.side_effects == ()
    assert projection.claim_release_performed is False
    assert receipt.claim_release_performed is False
    assert receipt.capability_promotion_performed is False
    assert receipt.shared_infrastructure_touched is False


def test_recorded_smoke_backfill_denies_before_any_write(tmp_path: Path) -> None:
    context = _context(tmp_path)
    denied_request = context.request.model_copy(update={"authorization_ticket": None})

    with pytest.raises(
        RecordedSmokeBackfillDeniedError,
        match="missing_authorization_ticket",
    ):
        context.service.backfill(denied_request)

    assert not context.store_root.exists()


@pytest.mark.parametrize(
    ("field_name", "forged_value", "message"),
    [
        ("profile_id", "artifact.local.forged", "profile integrity"),
        ("namespace_id", "forged-namespace", "namespace integrity"),
        ("object_key", "backfill-artifacts/forged.blob", "object key integrity"),
        ("content_sha256", "f" * 64, "content hash integrity"),
        ("byte_size", 999999, "byte-size integrity"),
        ("manifest_sha256", None, "manifest hash integrity"),
        ("shared_infrastructure_touched", True, "shared infrastructure"),
    ],
)
def test_recorded_smoke_backfill_rejects_misbound_artifact_receipt(
    tmp_path: Path,
    field_name: str,
    forged_value: object,
    message: str,
) -> None:
    context = _context(tmp_path)
    mutating_store = _WriteReceiptMutatingArtifactStore(
        context.service.artifact_store,
        field_name=field_name,
        forged_value=forged_value,
    )
    service = RecordedSmokeBackfillService(
        artifact_store=mutating_store,
        profile=context.service.profile,
        namespace_policy=context.service.namespace_policy,
        allowed_source_roots=context.service.allowed_source_roots,
        source_registry_path=context.source_registry_path,
        expected_source_registry_sha256=context.source_registry_sha256,
    )

    with pytest.raises(RecordedSmokeBackfillIntegrityError, match=message):
        service.backfill(context.request)

    written_paths = (
        tuple(context.store_root.rglob("*")) if context.store_root.exists() else ()
    )
    assert not any(
        part in {"provenance", "evidence"}
        for path in written_paths
        for part in path.parts
    )


def test_recorded_smoke_backfill_reads_back_each_artifact_before_provenance(
    tmp_path: Path,
) -> None:
    context = _context(tmp_path)
    mutating_store = _ReadReceiptMutatingArtifactStore(
        context.service.artifact_store
    )
    service = RecordedSmokeBackfillService(
        artifact_store=mutating_store,
        profile=context.service.profile,
        namespace_policy=context.service.namespace_policy,
        allowed_source_roots=context.service.allowed_source_roots,
        source_registry_path=context.source_registry_path,
        expected_source_registry_sha256=context.source_registry_sha256,
    )

    with pytest.raises(
        RecordedSmokeBackfillIntegrityError,
        match="artifact readback content integrity",
    ):
        service.backfill(context.request)

    written_paths = tuple(context.store_root.rglob("*"))
    assert not any(
        part in {"provenance", "evidence"}
        for path in written_paths
        for part in path.parts
    )


def test_recorded_smoke_backfill_stops_before_evidence_on_shared_provenance(
    tmp_path: Path,
) -> None:
    context = _context(tmp_path)
    context.service.provenance_store = _ProvenanceWriteReceiptMutatingStore(
        context.service.provenance_store
    )

    with pytest.raises(
        RecordedSmokeBackfillIntegrityError,
        match="provenance write touched shared infrastructure",
    ):
        context.service.backfill(context.request)

    written_paths = tuple(context.store_root.rglob("*"))
    assert not any("evidence" in path.parts for path in written_paths)


def test_recorded_smoke_backfill_stops_before_evidence_on_shared_provenance_read(
    tmp_path: Path,
) -> None:
    context = _context(tmp_path)
    context.service.provenance_store = _ProvenanceReadReceiptMutatingStore(
        context.service.provenance_store
    )

    with pytest.raises(
        RecordedSmokeBackfillIntegrityError,
        match="provenance readback touched shared infrastructure",
    ):
        context.service.backfill(context.request)

    written_paths = tuple(context.store_root.rglob("*"))
    assert not any("evidence" in path.parts for path in written_paths)


def test_recorded_smoke_backfill_rejects_shared_evidence_write_receipt(
    tmp_path: Path,
) -> None:
    context = _context(tmp_path)
    context.service.evidence_store = _EvidenceWriteReceiptMutatingStore(
        context.service.evidence_store
    )

    with pytest.raises(
        RecordedSmokeBackfillIntegrityError,
        match="evidence write touched shared infrastructure",
    ):
        context.service.backfill(context.request)


def test_recorded_smoke_backfill_rejects_shared_evidence_read_receipt(
    tmp_path: Path,
) -> None:
    context = _context(tmp_path)
    context.service.evidence_store = _EvidenceReadReceiptMutatingStore(
        context.service.evidence_store
    )

    with pytest.raises(
        RecordedSmokeBackfillIntegrityError,
        match="evidence readback touched shared infrastructure",
    ):
        context.service.backfill(context.request)


@pytest.mark.parametrize(
    ("engine_family", "outcome_mutation", "message"),
    [
        (
            RecordedSmokeEngine.VASP,
            "vasp_parser_failed",
            "recorded VASP parser evidence is incomplete",
        ),
        (
            RecordedSmokeEngine.GAUSSIAN,
            "gaussian_parser_failed",
            "recorded Gaussian parser evidence is incomplete",
        ),
        (
            RecordedSmokeEngine.MD,
            "md_final_job_failed",
            "recorded MD scheduler evidence is incomplete",
        ),
        (
            RecordedSmokeEngine.ML,
            "ml_metric_failed",
            "recorded ML metric evidence is incomplete",
        ),
    ],
)
def test_recorded_smoke_backfill_rejects_failed_engine_evidence_before_writes(
    tmp_path: Path,
    engine_family: RecordedSmokeEngine,
    outcome_mutation: str,
    message: str,
) -> None:
    context = _context(
        tmp_path,
        engine_family=engine_family,
        outcome_mutation=outcome_mutation,
    )

    with pytest.raises(RecordedSmokeBackfillIntegrityError, match=message):
        context.service.backfill(context.request)

    assert not context.store_root.exists()


def test_recorded_smoke_backfill_rejects_request_outside_trusted_binding(
    tmp_path: Path,
) -> None:
    context = _context(tmp_path)
    request = context.request.model_copy(
        update={"source_authorization_id": "auth.untrusted"}
    )

    with pytest.raises(
        RecordedSmokeBackfillIntegrityError,
        match="trusted source authorization binding mismatch",
    ):
        context.service.backfill(request)

    assert not context.store_root.exists()


def test_recorded_smoke_backfill_rejects_tampered_execution_record(
    tmp_path: Path,
) -> None:
    context = _context(tmp_path)
    context.source_execution_path.write_bytes(
        context.source_execution_path.read_bytes() + b"{}\n"
    )

    with pytest.raises(
        RecordedSmokeBackfillIntegrityError,
        match="trusted execution record hash mismatch",
    ):
        context.service.backfill(context.request)

    assert not context.store_root.exists()


def test_recorded_smoke_backfill_enforces_planned_object_count_before_writes(
    tmp_path: Path,
) -> None:
    context = _context(tmp_path)
    ticket = context.request.authorization_ticket
    assert ticket is not None
    request = context.request.model_copy(
        update={
            "authorization_ticket": ticket.model_copy(
                update={
                    "resource_limits": {
                        "source_read_bytes": 8 * 1024 * 1024,
                        "storage_bytes": 8 * 1024 * 1024,
                        "object_count": 1,
                    }
                }
            )
        }
    )

    with pytest.raises(
        RecordedSmokeBackfillDeniedError,
        match="resource_budget_exceeded:object_count",
    ):
        context.service.backfill(request)

    assert not context.store_root.exists()


def test_recorded_smoke_backfill_enforces_source_read_budget_before_writes(
    tmp_path: Path,
) -> None:
    context = _context(tmp_path)
    ticket = context.request.authorization_ticket
    assert ticket is not None
    request = context.request.model_copy(
        update={
            "authorization_ticket": ticket.model_copy(
                update={
                    "resource_limits": {
                        "source_read_bytes": 1,
                        "storage_bytes": 8 * 1024 * 1024,
                        "object_count": 100,
                    }
                }
            )
        }
    )

    with pytest.raises(
        RecordedSmokeBackfillDeniedError,
        match="resource_budget_exceeded:source_read_bytes",
    ):
        context.service.backfill(request)

    assert not context.store_root.exists()

    invalid_request = context.request.model_copy(
        update={
            "authorization_ticket": ticket.model_copy(
                update={
                    "resource_limits": {
                        "source_read_bytes": float(8 * 1024 * 1024),
                        "storage_bytes": 8 * 1024 * 1024,
                        "object_count": 100,
                    }
                }
            )
        }
    )
    with pytest.raises(
        RecordedSmokeBackfillDeniedError,
        match="invalid_resource_budget:source_read_bytes",
    ):
        context.service.backfill(invalid_request)

    assert not context.store_root.exists()


def test_recorded_smoke_backfill_bounds_source_growth_after_admission(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    context = _context(tmp_path)
    output_path = context.source_execution_path.parent / "output.dat"
    original_plan = context.service._planned_source_read_bytes

    def mutate_after_plan(*args, **kwargs):
        planned = original_plan(*args, **kwargs)
        output_path.write_bytes(b"x" * (9 * 1024 * 1024))
        return planned

    monkeypatch.setattr(
        context.service,
        "_planned_source_read_bytes",
        mutate_after_plan,
    )

    with pytest.raises(
        RecordedSmokeBackfillIntegrityError,
        match=r"source read budget exceeded before reading output\.dat",
    ):
        context.service.backfill(context.request)

    assert not context.store_root.exists()


@pytest.mark.parametrize(
    ("mutation", "message"),
    [
        ("artifact_hash", "artifact hash mismatch"),
        ("artifact_size", "artifact size mismatch"),
        ("manifest_hash", "source manifest hash mismatch"),
        ("task_id", "source task ID mismatch"),
        ("run_id", "source run ID mismatch"),
        ("authorization_id", "source authorization ID mismatch"),
        ("path_escape", "outside authorized source roots"),
        ("incomplete_run", "recorded VASP smoke is not completed"),
        ("promotion_flag", "source manifest reports forbidden promotion state"),
        (
            "forged_source_authorization_binding",
            "trusted authorization record identity mismatch",
        ),
    ],
)
def test_recorded_smoke_backfill_rejects_untrusted_source_before_writes(
    tmp_path: Path,
    mutation: str,
    message: str,
) -> None:
    context = _context(tmp_path, mutation=mutation)

    with pytest.raises(RecordedSmokeBackfillIntegrityError, match=message):
        context.service.backfill(context.request)

    assert not context.store_root.exists()


class _Context:
    def __init__(
        self,
        *,
        service: RecordedSmokeBackfillService,
        request: RecordedSmokeBackfillRequest,
        store_root: Path,
        source_registry_path: Path,
        source_registry_sha256: str,
        source_execution_path: Path,
    ) -> None:
        self.service = service
        self.request = request
        self.store_root = store_root
        self.source_registry_path = source_registry_path
        self.source_registry_sha256 = source_registry_sha256
        self.source_execution_path = source_execution_path


class _WriteReceiptMutatingArtifactStore:
    def __init__(
        self,
        delegate: ArtifactStore,
        *,
        field_name: str,
        forged_value: object,
    ) -> None:
        self._delegate = delegate
        self._field_name = field_name
        self._forged_value = forged_value
        self.profile_id = delegate.profile_id
        self.contract_version = delegate.contract_version
        self._mutated = False

    def write(self, request):
        receipt = self._delegate.write(request)
        if not self._mutated and request.object_key.startswith("backfill-artifacts/"):
            self._mutated = True
            return receipt.model_copy(
                update={self._field_name: self._forged_value}
            )
        return receipt

    def read(self, request):
        return self._delegate.read(request)


class _ReadReceiptMutatingArtifactStore:
    def __init__(self, delegate: ArtifactStore) -> None:
        self._delegate = delegate
        self.profile_id = delegate.profile_id
        self.contract_version = delegate.contract_version
        self._mutated = False

    def write(self, request):
        return self._delegate.write(request)

    def read(self, request):
        receipt = self._delegate.read(request)
        if not self._mutated and request.object_key.startswith("backfill-artifacts/"):
            self._mutated = True
            return receipt.model_copy(update={"content": b"forged"})
        return receipt


class _ProvenanceWriteReceiptMutatingStore:
    def __init__(self, delegate) -> None:
        self._delegate = delegate
        self.profile_id = delegate.profile_id
        self.contract_version = delegate.contract_version

    def write(self, request):
        receipt = self._delegate.write(request)
        artifact_receipt = receipt.artifact_store_receipt.model_copy(
            update={"shared_infrastructure_touched": True}
        )
        return receipt.model_copy(update={"artifact_store_receipt": artifact_receipt})

    def read(self, request):
        return self._delegate.read(request)


class _ProvenanceReadReceiptMutatingStore:
    def __init__(self, delegate) -> None:
        self._delegate = delegate
        self.profile_id = delegate.profile_id
        self.contract_version = delegate.contract_version

    def write(self, request):
        return self._delegate.write(request)

    def read(self, request):
        receipt = self._delegate.read(request)
        artifact_receipt = receipt.artifact_store_receipt.model_copy(
            update={"shared_infrastructure_touched": True}
        )
        return receipt.model_copy(update={"artifact_store_receipt": artifact_receipt})


class _EvidenceWriteReceiptMutatingStore:
    def __init__(self, delegate) -> None:
        self._delegate = delegate
        self.profile_id = delegate.profile_id
        self.contract_version = delegate.contract_version

    def write(self, request):
        receipt = self._delegate.write(request)
        artifact_receipt = receipt.artifact_store_receipt.model_copy(
            update={"shared_infrastructure_touched": True}
        )
        return receipt.model_copy(update={"artifact_store_receipt": artifact_receipt})

    def read(self, request):
        return self._delegate.read(request)


class _EvidenceReadReceiptMutatingStore:
    def __init__(self, delegate) -> None:
        self._delegate = delegate
        self.profile_id = delegate.profile_id
        self.contract_version = delegate.contract_version

    def write(self, request):
        return self._delegate.write(request)

    def read(self, request):
        receipt = self._delegate.read(request)
        artifact_receipt = receipt.artifact_store_receipt.model_copy(
            update={"shared_infrastructure_touched": True}
        )
        return receipt.model_copy(update={"artifact_store_receipt": artifact_receipt})


def _context(
    tmp_path: Path,
    *,
    mutation: str | None = None,
    engine_family: RecordedSmokeEngine = RecordedSmokeEngine.VASP,
    outcome_mutation: str | None = None,
) -> _Context:
    source_root = tmp_path / "source"
    source_root.mkdir()
    identities = {
        RecordedSmokeEngine.VASP: (
            "SYS-T0079",
            "run.sys-t0079.test",
            "auth.sys-t0079.test",
        ),
        RecordedSmokeEngine.GAUSSIAN: (
            "SYS-T0080",
            "run.sys-t0080.test",
            "auth.sys-t0080.test",
        ),
        RecordedSmokeEngine.MD: (
            "SYS-T0081",
            "run.sys-t0081.test",
            "auth.sys-t0081.test",
        ),
        RecordedSmokeEngine.ML: (
            "SYS-T0082",
            "run.sys-t0082.test",
            "auth.sys-t0082.test",
        ),
    }
    task_id, run_id, source_authorization_id = identities[engine_family]
    bound_source_authorization_id = (
        "auth.forged"
        if mutation == "forged_source_authorization_binding"
        else source_authorization_id
    )
    input_path = source_root / "input.dat"
    output_path = source_root / "output.dat"
    duplicate_path = source_root / "duplicate.dat"
    log_path = source_root / "run.log"
    empty_path = source_root / "empty.out"
    input_path.write_bytes(b"recorded input\n")
    output_path.write_bytes(b"recorded output\n")
    duplicate_path.write_bytes(output_path.read_bytes())
    log_path.write_bytes(b"recorded log\n")
    empty_path.write_bytes(b"")

    artifact_rows = [
        _artifact_row(input_path, "input_file"),
        _artifact_row(output_path, "result_file"),
        _artifact_row(duplicate_path, "duplicate_result_file"),
        _artifact_row(log_path, "execution_log"),
        _artifact_row(empty_path, "empty_scheduler_log"),
    ]
    if engine_family == RecordedSmokeEngine.ML:
        metric_targets_met = outcome_mutation != "ml_metric_failed"
        metrics_path = source_root / "metrics.json"
        metrics_path.write_bytes(
            _json_bytes(
                {
                    "run_id": run_id,
                    "metric_targets_met": {
                        "validation_mae": metric_targets_met,
                        "test_mae": metric_targets_met,
                        "test_r2": metric_targets_met,
                    },
                    "evidence_level": "model_prediction",
                    "claim_eligibility_ceiling": "internal_review",
                }
            )
        )
        analysis_gate_path = source_root / "analysis_gate.json"
        analysis_gate_path.write_bytes(
            _json_bytes(
                {
                    "summary": {
                        "training_package_ready": True,
                        "metric_evidence_ready": metric_targets_met,
                        "metric_evidence": {
                            "validation_mae": {
                                "meets_target": metric_targets_met,
                            }
                        },
                        "claim_eligibility_ceiling": "internal_review",
                        "qualification_ceiling": "fixture_validated_only",
                    },
                    "gate_results": [
                        {
                            "status": "blocked",
                            "blockers": ["external_evaluation_required"],
                        }
                    ],
                }
            )
        )
        artifact_rows.extend(
            [
                _artifact_row(metrics_path, "metric_evidence"),
                _artifact_row(analysis_gate_path, "claim_boundary_gate"),
            ]
        )

    if engine_family == RecordedSmokeEngine.VASP:
        manifest_payload = {
            "task_id": task_id,
            "run_id": run_id,
            "authorization_id": source_authorization_id,
            "scheduler": {"state": "COMPLETED", "exit_code": "0:0"},
            "parser": {
                "oszicar_status": "ok",
                "outcar_completed": True,
                "required_accuracy": True,
                "vasprun_xml_root_seen": True,
                "vasprun_calculation_count": 1,
            },
            "qualification": {
                "acceptance_check": "accepted",
                "acceptance_by_family": "rejected",
                "publication_ready": False,
                "claim_release_performed": False,
                "capability_promoted": False,
            },
            "potcar_content_reported": False,
            "artifacts": artifact_rows,
        }
        if outcome_mutation == "vasp_parser_failed":
            manifest_payload["parser"]["required_accuracy"] = False
    elif engine_family == RecordedSmokeEngine.GAUSSIAN:
        manifest_payload = {
            "task_id": task_id,
            "run_id": run_id,
            "authorization_id": source_authorization_id,
            "scheduler": {"JobState": "COMPLETED", "ExitCode": "0:0"},
            "parse": {
                "normal_termination": True,
                "error_termination": False,
                "failure_class": "none",
                "scf_energy_count": 1,
            },
            "gate": {
                "status": "PASS",
                "gaussian_normal_termination": True,
                "scientific_gate_status": "PASS",
                "publication_ready": False,
                "can_promote_to_success": False,
                "can_promote_to_claim_evidence": False,
            },
            "checkpoint": {
                "status": "ok",
                "chk": {"exists": True},
                "log": {"exists": True, "normal_termination": True},
            },
            "publication_ready": False,
            "claim_release_performed": False,
            "capability_promotion_performed": False,
            "artifacts": artifact_rows,
        }
        if outcome_mutation == "gaussian_parser_failed":
            manifest_payload["parse"]["normal_termination"] = False
    elif engine_family == RecordedSmokeEngine.MD:
        manifest_payload = {
            "task_id": task_id,
            "run_id": run_id,
            "authorization_id": source_authorization_id,
            "job_id": "41305",
            "sacct_stdout": "41305|COMPLETED|0:0|00:00:06|cn7|52|1||52cores2\n",
            "gromacs_log_tail": "Finished mdrun on rank 0",
            "qualification_boundary": "operator MD backend scheduler smoke only",
            "artifacts": artifact_rows,
        }
        if outcome_mutation == "md_final_job_failed":
            manifest_payload["sacct_stdout"] = (
                "41305|FAILED|1:0|00:00:06|cn7|52|1||52cores2\n"
            )
    else:
        manifest_payload = {
            "task_id": task_id,
            "run_id": run_id,
            "authorization_id": source_authorization_id,
            "status": "completed_operator_smoke",
            "stop_condition_observed": "metric thresholds met; no registry write",
            "artifacts": artifact_rows,
        }

    if mutation == "artifact_hash":
        manifest_payload["artifacts"][1]["sha256"] = "f" * 64
    elif mutation == "artifact_size":
        manifest_payload["artifacts"][1]["size"] += 1
    elif mutation == "task_id":
        manifest_payload["task_id"] = "SYS-T9999"
    elif mutation == "run_id":
        manifest_payload["run_id"] = "run.other"
    elif mutation == "authorization_id":
        manifest_payload["authorization_id"] = "auth.other"
    elif mutation == "path_escape":
        escaped_path = tmp_path / "outside.dat"
        escaped_path.write_bytes(b"outside\n")
        manifest_payload["artifacts"][1] = _artifact_row(
            escaped_path,
            "escaped_result_file",
        )
    elif mutation == "incomplete_run":
        manifest_payload["scheduler"]["state"] = "FAILED"
    elif mutation == "promotion_flag":
        manifest_payload["capability_promotion_performed"] = True
    elif mutation == "forged_source_authorization_binding":
        manifest_payload.pop("authorization_id", None)

    manifest_path = source_root / "artifact_manifest.json"
    manifest_bytes = _json_bytes(manifest_payload)
    manifest_path.write_bytes(manifest_bytes)
    actual_manifest_sha256 = sha256(manifest_bytes).hexdigest()
    manifest_sha256 = actual_manifest_sha256
    if mutation == "manifest_hash":
        manifest_sha256 = "e" * 64

    source_authorization_path = source_root / "source_authorization.json"
    source_authorization_bytes = _json_bytes(
        {"authorization_id": source_authorization_id}
    )
    source_authorization_path.write_bytes(source_authorization_bytes)
    source_execution_path = source_root / "source_execution.jsonl"
    completed_execution = {
        "run_id": run_id,
        "task_id": task_id,
        "authorization_id": source_authorization_id,
        "event": "completed",
        "status": (
            "completed_operator_smoke_accepted"
            if engine_family == RecordedSmokeEngine.VASP
            else "completed_operator_smoke"
        ),
        "artifact_manifest": str(manifest_path),
        "artifact_manifest_sha256": actual_manifest_sha256,
    }
    if engine_family != RecordedSmokeEngine.ML:
        completed_execution["return_code"] = 0
    if mutation == "forged_source_authorization_binding":
        completed_execution.pop("authorization_id")
        completed_execution["ticket_path"] = str(source_authorization_path)
    source_execution_bytes = _json_bytes(
        {
            "run_id": run_id,
            "task_id": task_id,
            "authorization_id": source_authorization_id,
            "event": "started",
        }
    ) + _json_bytes(completed_execution)
    source_execution_path.write_bytes(source_execution_bytes)
    source_registry_path = source_root / "recorded_smoke_sources.json"
    source_registry_bytes = _json_bytes(
        {
            "registry_id": "recorded-smoke-source-registry.prom-t0008.test.v1",
            "bindings": [
                {
                    "engine_family": engine_family.value,
                    "source_task_id": task_id,
                    "source_run_id": run_id,
                    "source_authorization_id": bound_source_authorization_id,
                    "source_manifest_path": str(manifest_path),
                    "manifest_sha256": actual_manifest_sha256,
                    "source_authorization_record_path": str(
                        source_authorization_path
                    ),
                    "authorization_record_sha256": sha256(
                        source_authorization_bytes
                    ).hexdigest(),
                    "source_execution_record_path": str(source_execution_path),
                    "execution_record_sha256": sha256(
                        source_execution_bytes
                    ).hexdigest(),
                }
            ],
        }
    )
    source_registry_path.write_bytes(source_registry_bytes)
    source_registry_sha256 = sha256(source_registry_bytes).hexdigest()

    store_root = tmp_path / "backfill-store"
    profile = build_local_object_store_profile(
        profile_id="artifact.local.prom-t0008.test",
        base_path=str(store_root),
        authorization_ref="auth.prom-t0008.test",
        max_storage_mb=2,
    )
    namespace_policy = ObjectStoreNamespacePolicy(
        namespace_id=f"prom-t0008-{engine_family.value}-test",
        allowed_prefixes=("backfill-artifacts/", "provenance/", "evidence/"),
        max_object_bytes=1024 * 1024,
    )
    artifact_store = LocalArtifactStoreAdapter(profile)
    service = RecordedSmokeBackfillService(
        artifact_store=artifact_store,
        profile=profile,
        namespace_policy=namespace_policy,
        allowed_source_roots=(source_root,),
        source_registry_path=source_registry_path,
        expected_source_registry_sha256=source_registry_sha256,
    )
    request = RecordedSmokeBackfillRequest(
        engine_family=engine_family,
        source_task_id=task_id,
        source_run_id=run_id,
        source_authorization_id=bound_source_authorization_id,
        source_manifest_path=manifest_path,
        expected_manifest_sha256=manifest_sha256,
        input_artifact_names=("input.dat",),
        log_artifact_names=("run.log", "empty.out"),
        authorization_ticket=_ticket(profile.profile_id),
        operator="codex",
        purpose="PROM-T0008 recorded smoke backfill test",
        backfill_run_id="run.prom-t0008.test",
    )
    return _Context(
        service=service,
        request=request,
        store_root=store_root,
        source_registry_path=source_registry_path,
        source_registry_sha256=source_registry_sha256,
        source_execution_path=source_execution_path,
    )


def _artifact_row(path: Path, role: str) -> dict[str, object]:
    content = path.read_bytes()
    return {
        "name": path.name,
        "path": str(path),
        "size": len(content),
        "sha256": sha256(content).hexdigest(),
        "role": role,
    }


def _json_bytes(payload: object) -> bytes:
    return (
        json.dumps(
            payload,
            ensure_ascii=True,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode()


def _ticket(profile_id: str) -> AuthorizationTicketModel:
    return AuthorizationTicketModel(
        authorization_ticket_id="ticket.prom-t0008.test",
        approval_decision_ref="approval.prom-t0008.test",
        side_effect_level=SideEffectLevel.P3,
        allowed_actions=["recorded_smoke.backfill", "object_store.write"],
        runner_profile_refs=[profile_id],
        resource_limits={
            "source_read_bytes": 8 * 1024 * 1024,
            "storage_bytes": 8 * 1024 * 1024,
            "object_count": 100,
        },
        target_environment="local",
        stop_conditions=["test source and store roots only"],
        expires_at=datetime.now(UTC) + timedelta(hours=1),
    )
