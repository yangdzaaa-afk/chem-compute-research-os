from __future__ import annotations

import json
from collections.abc import Sequence
from enum import StrEnum
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

_SHA256_PATTERN = "^[0-9a-f]{64}$"
_SUCCESSFUL_EXECUTION_STATUSES = {
    "vasp": "completed_operator_smoke_accepted",
    "gaussian": "completed_operator_smoke",
    "md": "completed_operator_smoke",
    "ml": "completed_operator_smoke",
}


class RecordedSmokeValidationError(ValueError):
    """Raised when registered source evidence cannot support a backfill."""


class RecordedSmokeEngine(StrEnum):
    VASP = "vasp"
    GAUSSIAN = "gaussian"
    MD = "md"
    ML = "ml"


class RecordedSmokeSourceBinding(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    engine_family: RecordedSmokeEngine
    source_task_id: str = Field(min_length=1)
    source_run_id: str = Field(min_length=1)
    source_authorization_id: str = Field(min_length=1)
    source_manifest_path: Path
    manifest_sha256: str
    source_authorization_record_path: Path
    authorization_record_sha256: str
    source_execution_record_path: Path
    execution_record_sha256: str

    @field_validator(
        "manifest_sha256",
        "authorization_record_sha256",
        "execution_record_sha256",
    )
    @classmethod
    def validate_binding_digest(cls, value: str) -> str:
        return _validated_sha256(value)


class RecordedSmokeSourceRegistry(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    registry_id: str = Field(min_length=1)
    bindings: tuple[RecordedSmokeSourceBinding, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_unique_bindings(self) -> RecordedSmokeSourceRegistry:
        identities = [
            (
                binding.engine_family,
                binding.source_task_id,
                binding.source_run_id,
            )
            for binding in self.bindings
        ]
        if len(identities) != len(set(identities)):
            raise ValueError("recorded smoke source bindings must be unique")
        return self


def validate_source_authorization_record(
    binding: RecordedSmokeSourceBinding,
    authorization_record_bytes: bytes,
) -> None:
    try:
        payload = yaml.safe_load(authorization_record_bytes.decode("utf-8"))
    except (UnicodeDecodeError, yaml.YAMLError) as exc:
        raise RecordedSmokeValidationError(
            "trusted authorization record is invalid"
        ) from exc
    if not isinstance(payload, dict):
        raise RecordedSmokeValidationError(
            "trusted authorization record must be an object"
        )
    if payload.get("authorization_id") != binding.source_authorization_id:
        raise RecordedSmokeValidationError(
            "trusted authorization record identity mismatch"
        )


def validate_source_execution_record(
    *,
    binding: RecordedSmokeSourceBinding,
    authorization_record_path: Path,
    manifest_path: Path,
    execution_record_bytes: bytes,
) -> None:
    rows: list[dict[str, object]] = []
    try:
        for raw_line in execution_record_bytes.splitlines():
            if not raw_line.strip():
                continue
            row = json.loads(raw_line)
            if not isinstance(row, dict):
                raise ValueError("execution row must be an object")
            rows.append(row)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        raise RecordedSmokeValidationError(
            "trusted execution record is invalid"
        ) from exc
    run_rows = [row for row in rows if row.get("run_id") == binding.source_run_id]
    matches = [
        row
        for row in run_rows
        if row.get("status")
        == _SUCCESSFUL_EXECUTION_STATUSES[binding.engine_family.value]
        and (
            row.get("return_code") == 0
            or (
                binding.engine_family == RecordedSmokeEngine.ML
                and row.get("event") == "completed"
                and row.get("return_code") is None
            )
        )
    ]
    if len(matches) != 1:
        raise RecordedSmokeValidationError(
            "trusted execution record must contain one completed source run"
        )
    row = matches[0]
    task_id = row.get("task_id")
    if task_id is not None and task_id != binding.source_task_id:
        raise RecordedSmokeValidationError(
            "trusted execution task identity mismatch"
        )
    authorization_id = row.get("authorization_id")
    if authorization_id is not None:
        if authorization_id != binding.source_authorization_id:
            raise RecordedSmokeValidationError(
                "trusted execution authorization identity mismatch"
            )
    else:
        ticket_path = row.get("ticket_path")
        if not isinstance(ticket_path, str) or not ticket_path:
            raise RecordedSmokeValidationError(
                "trusted execution authorization identity is missing"
            )
        try:
            ticket_matches = (
                Path(ticket_path).resolve(strict=True) == authorization_record_path
            )
        except OSError:
            ticket_matches = False
        if not ticket_matches:
            raise RecordedSmokeValidationError(
                "trusted execution authorization identity mismatch"
            )
    if not (
        _contains_text(row, str(manifest_path))
        or _contains_text(row, binding.manifest_sha256)
    ):
        raise RecordedSmokeValidationError(
            "trusted execution record does not bind the source manifest"
        )


def validate_engine_boundary(
    *,
    engine_family: RecordedSmokeEngine,
    source_run_id: str,
    manifest: dict[str, object],
    artifact_roles_and_content: Sequence[tuple[str, bytes]],
) -> None:
    if _contains_forbidden_true(manifest):
        raise RecordedSmokeValidationError(
            "source manifest reports forbidden promotion state"
        )
    if engine_family == RecordedSmokeEngine.VASP:
        _validate_vasp(manifest)
        return
    if engine_family == RecordedSmokeEngine.GAUSSIAN:
        _validate_gaussian(manifest)
        return
    if engine_family == RecordedSmokeEngine.MD:
        _validate_md(manifest)
        return
    _validate_ml(
        source_run_id=source_run_id,
        manifest=manifest,
        artifact_roles_and_content=artifact_roles_and_content,
    )


def _validate_vasp(manifest: dict[str, object]) -> None:
    scheduler = _required_mapping(manifest, "scheduler")
    parser = _required_mapping(manifest, "parser")
    qualification = _required_mapping(manifest, "qualification")
    if (
        scheduler.get("state") != "COMPLETED"
        or scheduler.get("exit_code") != "0:0"
    ):
        raise RecordedSmokeValidationError("recorded VASP smoke is not completed")
    calculation_count = parser.get("vasprun_calculation_count")
    if (
        parser.get("oszicar_status") != "ok"
        or parser.get("outcar_completed") is not True
        or parser.get("required_accuracy") is not True
        or parser.get("vasprun_xml_root_seen") is not True
        or type(calculation_count) is not int
        or calculation_count < 1
    ):
        raise RecordedSmokeValidationError(
            "recorded VASP parser evidence is incomplete"
        )
    if (
        qualification.get("acceptance_check") != "accepted"
        or qualification.get("acceptance_by_family") != "rejected"
    ):
        raise RecordedSmokeValidationError(
            "recorded VASP production qualification must remain rejected"
        )
    if manifest.get("potcar_content_reported") is not False:
        raise RecordedSmokeValidationError(
            "recorded VASP POTCAR content boundary is missing"
        )


def _validate_gaussian(manifest: dict[str, object]) -> None:
    scheduler = _required_mapping(manifest, "scheduler")
    parser = _required_mapping(manifest, "parse")
    gate = _required_mapping(manifest, "gate")
    checkpoint = _required_mapping(manifest, "checkpoint")
    if (
        scheduler.get("JobState") != "COMPLETED"
        or scheduler.get("ExitCode") != "0:0"
    ):
        raise RecordedSmokeValidationError(
            "recorded Gaussian smoke is not completed"
        )
    energy_count = parser.get("scf_energy_count")
    if (
        parser.get("normal_termination") is not True
        or parser.get("error_termination") is not False
        or parser.get("failure_class") != "none"
        or type(energy_count) is not int
        or energy_count < 1
    ):
        raise RecordedSmokeValidationError(
            "recorded Gaussian parser evidence is incomplete"
        )
    if (
        gate.get("status") != "PASS"
        or gate.get("gaussian_normal_termination") is not True
        or gate.get("scientific_gate_status") != "PASS"
    ):
        raise RecordedSmokeValidationError(
            "recorded Gaussian gate evidence is incomplete"
        )
    checkpoint_chk = _required_mapping(checkpoint, "chk")
    checkpoint_log = _required_mapping(checkpoint, "log")
    if (
        checkpoint.get("status") != "ok"
        or checkpoint_chk.get("exists") is not True
        or checkpoint_log.get("exists") is not True
        or checkpoint_log.get("normal_termination") is not True
    ):
        raise RecordedSmokeValidationError(
            "recorded Gaussian checkpoint evidence is incomplete"
        )


def _validate_md(manifest: dict[str, object]) -> None:
    job_id = manifest.get("job_id")
    sacct_stdout = manifest.get("sacct_stdout")
    gromacs_log_tail = manifest.get("gromacs_log_tail")
    if (
        not isinstance(job_id, str)
        or not job_id
        or not isinstance(sacct_stdout, str)
        or f"{job_id}|COMPLETED|0:0|" not in sacct_stdout
        or not isinstance(gromacs_log_tail, str)
        or "Finished mdrun" not in gromacs_log_tail
    ):
        raise RecordedSmokeValidationError(
            "recorded MD scheduler evidence is incomplete"
        )
    boundary = manifest.get("qualification_boundary")
    if not isinstance(boundary, str) or not boundary:
        raise RecordedSmokeValidationError(
            "recorded MD qualification boundary is missing"
        )


def _validate_ml(
    *,
    source_run_id: str,
    manifest: dict[str, object],
    artifact_roles_and_content: Sequence[tuple[str, bytes]],
) -> None:
    if manifest.get("status") != "completed_operator_smoke":
        raise RecordedSmokeValidationError("recorded ML smoke is not completed")
    stop_condition = manifest.get("stop_condition_observed")
    if not isinstance(stop_condition, str) or not stop_condition:
        raise RecordedSmokeValidationError(
            "recorded ML stop-condition evidence is missing"
        )
    metrics = _json_artifact_by_role(
        artifact_roles_and_content,
        "metric_evidence",
    )
    analysis_gate = _json_artifact_by_role(
        artifact_roles_and_content,
        "claim_boundary_gate",
    )
    if _contains_forbidden_true(metrics) or _contains_forbidden_true(analysis_gate):
        raise RecordedSmokeValidationError(
            "recorded ML evidence reports forbidden promotion state"
        )
    metric_targets = metrics.get("metric_targets_met")
    summary = _required_mapping(analysis_gate, "summary")
    metric_evidence = summary.get("metric_evidence")
    gate_results = analysis_gate.get("gate_results")
    metric_rows_valid = (
        isinstance(metric_evidence, dict)
        and bool(metric_evidence)
        and all(
            isinstance(value, dict) and value.get("meets_target") is True
            for value in metric_evidence.values()
        )
    )
    gate_rows_valid = (
        isinstance(gate_results, list)
        and bool(gate_results)
        and all(
            isinstance(value, dict)
            and value.get("status") == "blocked"
            and isinstance(value.get("blockers"), list)
            and bool(value["blockers"])
            for value in gate_results
        )
    )
    if (
        metrics.get("run_id") != source_run_id
        or not isinstance(metric_targets, dict)
        or not metric_targets
        or not all(value is True for value in metric_targets.values())
        or metrics.get("evidence_level") != "model_prediction"
        or summary.get("training_package_ready") is not True
        or summary.get("metric_evidence_ready") is not True
        or summary.get("qualification_ceiling") != "fixture_validated_only"
        or not metric_rows_valid
        or not gate_rows_valid
    ):
        raise RecordedSmokeValidationError(
            "recorded ML metric evidence is incomplete"
        )


def _json_artifact_by_role(
    artifact_roles_and_content: Sequence[tuple[str, bytes]],
    role: str,
) -> dict[str, object]:
    matches = [content for item_role, content in artifact_roles_and_content if item_role == role]
    if len(matches) != 1:
        raise RecordedSmokeValidationError(
            f"recorded smoke requires one {role} artifact"
        )
    try:
        payload = json.loads(matches[0])
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RecordedSmokeValidationError(
            f"recorded smoke {role} artifact is invalid JSON"
        ) from exc
    if not isinstance(payload, dict):
        raise RecordedSmokeValidationError(
            f"recorded smoke {role} artifact must be an object"
        )
    return payload


def _required_mapping(
    manifest: dict[str, object],
    field_name: str,
) -> dict[str, object]:
    value = manifest.get(field_name)
    if not isinstance(value, dict):
        raise RecordedSmokeValidationError(
            f"source manifest {field_name} object is required"
        )
    return value


def _contains_text(value: object, expected: str) -> bool:
    if isinstance(value, str):
        return expected in value
    if isinstance(value, dict):
        return any(_contains_text(child, expected) for child in value.values())
    if isinstance(value, list):
        return any(_contains_text(child, expected) for child in value)
    return False


def _contains_forbidden_true(value: object) -> bool:
    forbidden_fields = {
        "publication_ready",
        "claim_release_performed",
        "capability_promoted",
        "capability_promotion_performed",
        "can_promote_to_success",
        "can_promote_to_claim_evidence",
    }
    if isinstance(value, dict):
        return any(
            (key in forbidden_fields and child is True)
            or _contains_forbidden_true(child)
            for key, child in value.items()
        )
    if isinstance(value, list):
        return any(_contains_forbidden_true(item) for item in value)
    return False


def _validated_sha256(value: str) -> str:
    lowered = value.lower()
    if len(lowered) != 64 or any(char not in "0123456789abcdef" for char in lowered):
        raise ValueError(f"value must match {_SHA256_PATTERN}")
    return lowered


__all__ = [
    "RecordedSmokeEngine",
    "RecordedSmokeSourceBinding",
    "RecordedSmokeSourceRegistry",
    "RecordedSmokeValidationError",
    "validate_engine_boundary",
    "validate_source_authorization_record",
    "validate_source_execution_record",
]
