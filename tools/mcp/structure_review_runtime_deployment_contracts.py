from __future__ import annotations

import json
import re
from collections.abc import Callable
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pydantic_core import to_jsonable_python

_PLAN_SCHEMA_VERSION_V2 = "chem_compute_mcp.structure_review_deployment_plan.v2"
_PLAN_SCHEMA_VERSION = "chem_compute_mcp.structure_review_deployment_plan.v3"
_PREFLIGHT_SCHEMA_VERSION_V2 = "chem_compute_mcp.structure_review_preflight.v2"
_PREFLIGHT_SCHEMA_VERSION = "chem_compute_mcp.structure_review_preflight.v3"
_EMPTY_SHA256 = sha256(b"").hexdigest()


def canonical_json_bytes(payload: object) -> bytes:
    return json.dumps(
        to_jsonable_python(payload),
        ensure_ascii=True,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")


def _require_sha256(value: str) -> str:
    if len(value) != 64 or any(character not in "0123456789abcdef" for character in value):
        raise ValueError("value must be lowercase SHA-256")
    return value


def _require_task_id(value: str) -> str:
    if re.fullmatch(r"TASK-\d{4}", value) is None:
        raise ValueError("task ID must match TASK-####")
    return value


def _require_sorted_unique(values: tuple[str, ...], label: str) -> None:
    if tuple(sorted(values)) != values or len(values) != len(set(values)):
        raise ValueError(f"{label} must be sorted and unique")


def _require_sorted_version_pairs(
    values: tuple[tuple[str, str], ...],
    label: str,
) -> None:
    names = tuple(name for name, _ in values)
    _require_sorted_unique(names, label)


class DeploymentFileDigest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    relative_path: str = Field(min_length=1)
    sha256: str
    byte_size: int = Field(ge=0)

    @field_validator("sha256")
    @classmethod
    def validate_digest(cls, value: str) -> str:
        return _require_sha256(value)

    @field_validator("relative_path")
    @classmethod
    def validate_relative_path(cls, value: str) -> str:
        if "\\" in value:
            raise ValueError("deployment file paths must use forward slashes")
        candidate = Path(value)
        if candidate.is_absolute() or any(part in {"", ".", ".."} for part in candidate.parts):
            raise ValueError("deployment file path must be a normalized relative path")
        if any(part.casefold() == "potcar" for part in candidate.parts):
            raise ValueError("POTCAR-class files are forbidden in the deployment snapshot")
        return value


class PythonRuntimeObservation(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    runtime_id: Literal["main", "ovito"]
    executable: Path
    versions: tuple[tuple[str, str | None], ...]

    @model_validator(mode="after")
    def validate_versions(self) -> PythonRuntimeObservation:
        names = [name for name, _ in self.versions]
        if len(names) != len(set(names)):
            raise ValueError("runtime package observations must be unique")
        if tuple(sorted(self.versions)) != self.versions:
            raise ValueError("runtime package observations must be sorted")
        return self


class StructureReviewDeploymentPlan(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[_PLAN_SCHEMA_VERSION_V2, _PLAN_SCHEMA_VERSION] = _PLAN_SCHEMA_VERSION
    authorization_id: str = Field(min_length=1)
    task_id: str = "TASK-0196"
    source_root: Path
    installation_root: Path
    codex_mcp_root: Path
    codex_config_path: Path
    codex_config_preinstall_sha256: str
    acceptance_project_root: Path
    main_python_executable: Path
    ovito_python_executable: Path
    render_python_executable: Path
    package_names: tuple[str, ...] = Field(min_length=1)
    main_runtime_requirements: tuple[tuple[str, str], ...] = Field(min_length=1)
    ovito_runtime_requirements: tuple[tuple[str, str], ...] = Field(min_length=1)
    installable_main_requirements: tuple[str, ...] = ()
    model_id: Literal["gpt-5.6-sol"] = "gpt-5.6-sol"
    provider_id: Literal["codex.host"] = "codex.host"
    acceptance_scenario: Literal[
        "single_structure",
        "ordered_neb",
        "ordered_neb_qualification",
    ] = Field(
        default="single_structure",
        exclude_if=lambda value: value == "single_structure",
    )
    allow_legacy_bridge_migration: bool = False
    allow_independent_install_update: bool = Field(
        default=False,
        exclude_if=lambda value: not value,
    )
    allow_runtime_manifest_rebinding: bool = Field(
        default=False,
        exclude_if=lambda value: not value,
    )
    update_codex_config: bool = Field(
        default=True,
        exclude_if=lambda value: value,
    )
    existing_install_manifest_sha256: str | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
    existing_identity_record_sha256: str | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
    existing_runtime_config_sha256: str | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
    existing_runtime_manifest_binding_sha256: str | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
    retention_days: int = Field(default=365, ge=1)
    evidence_freshness_days: int = Field(default=30, ge=1)
    max_storage_mb: float = Field(default=2048.0, gt=0)
    operator: str = Field(min_length=1)
    purpose: str = Field(min_length=1)
    issued_at: datetime
    valid_until: datetime
    reviewer_authority_valid_until: datetime

    @model_validator(mode="after")
    def validate_plan(self) -> StructureReviewDeploymentPlan:
        paths = (
            self.source_root,
            self.installation_root,
            self.codex_mcp_root,
            self.codex_config_path,
            self.acceptance_project_root,
            self.main_python_executable,
            self.ovito_python_executable,
            self.render_python_executable,
        )
        if any(not path.is_absolute() for path in paths):
            raise ValueError("deployment plan paths must be absolute")
        installation_root = self.installation_root.resolve(strict=False)
        if self.source_root.resolve(strict=False) == installation_root:
            raise ValueError("installation root must be separate from source")
        expected_installation_root = (self.codex_mcp_root / "chem-compute-project-mcp").resolve(
            strict=False
        )
        if installation_root != expected_installation_root:
            raise ValueError("installation root must be the independent Codex MCP root")
        try:
            self.acceptance_project_root.resolve(strict=False).relative_to(installation_root)
        except ValueError:
            pass
        else:
            raise ValueError("acceptance project must be separate from the installation")
        _require_sorted_unique(self.package_names, "package names")
        _require_sorted_version_pairs(
            self.main_runtime_requirements,
            "main requirements",
        )
        _require_sorted_version_pairs(
            self.ovito_runtime_requirements,
            "ovito requirements",
        )
        _require_sorted_unique(
            self.installable_main_requirements,
            "installable main requirements",
        )
        main_names = {name for name, _ in self.main_runtime_requirements}
        if not set(self.installable_main_requirements).issubset(main_names):
            raise ValueError("installable requirements must be main runtime requirements")
        if self.valid_until <= self.issued_at:
            raise ValueError("deployment validity window is invalid")
        if self.reviewer_authority_valid_until < self.valid_until:
            raise ValueError("reviewer authority expires before deployment")
        existing_hashes = (
            self.existing_install_manifest_sha256,
            self.existing_identity_record_sha256,
            self.existing_runtime_config_sha256,
        )
        if self.schema_version == _PLAN_SCHEMA_VERSION_V2:
            if (
                self.allow_independent_install_update
                or self.allow_runtime_manifest_rebinding
                or not self.update_codex_config
            ):
                raise ValueError("deployment plan v2 does not support independent updates")
            if any(value is not None for value in existing_hashes) or (
                self.existing_runtime_manifest_binding_sha256 is not None
            ):
                raise ValueError("deployment plan v2 cannot bind an existing installation")
        if self.allow_legacy_bridge_migration and self.allow_independent_install_update:
            raise ValueError("legacy migration and independent update are mutually exclusive")
        if self.allow_independent_install_update:
            if self.update_codex_config:
                raise ValueError("independent install updates must preserve Codex config")
            if any(value is None for value in existing_hashes):
                raise ValueError("independent install update requires existing-state hashes")
        elif any(value is not None for value in existing_hashes):
            raise ValueError("existing-state hashes require independent install update")
        if self.allow_runtime_manifest_rebinding:
            if not self.allow_independent_install_update:
                raise ValueError("runtime manifest rebinding requires independent update")
            if self.existing_runtime_manifest_binding_sha256 is None:
                raise ValueError("runtime manifest rebinding requires the existing binding hash")
            if (
                self.existing_runtime_manifest_binding_sha256
                == self.existing_install_manifest_sha256
            ):
                raise ValueError("runtime manifest rebinding requires an existing mismatch")
        elif self.existing_runtime_manifest_binding_sha256 is not None:
            raise ValueError("existing runtime manifest binding requires explicit rebinding")
        return self

    @field_validator("codex_config_preinstall_sha256")
    @classmethod
    def validate_config_digest(cls, value: str) -> str:
        return _require_sha256(value)

    @field_validator("task_id")
    @classmethod
    def validate_task_id(cls, value: str) -> str:
        return _require_task_id(value)

    @field_validator(
        "existing_install_manifest_sha256",
        "existing_identity_record_sha256",
        "existing_runtime_config_sha256",
        "existing_runtime_manifest_binding_sha256",
    )
    @classmethod
    def validate_optional_digest(cls, value: str | None) -> str | None:
        return None if value is None else _require_sha256(value)

    @property
    def install_manifest_path(self) -> Path:
        return self.installation_root / "install-manifest.json"

    @property
    def plan_sha256(self) -> str:
        return sha256(canonical_json_bytes(self.model_dump(mode="json"))).hexdigest()


class StructureReviewPreflightProbe(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    source_commit: str = Field(min_length=40, max_length=40)
    source_dirty_tree_sha256: str
    source_files: tuple[DeploymentFileDigest, ...]
    python_runtimes: tuple[PythonRuntimeObservation, ...]
    installation_root_exists: bool
    legacy_bridge_detected: bool = False
    independent_install_detected: bool = Field(
        default=False,
        exclude_if=lambda value: not value,
    )
    existing_install_manifest_sha256: str | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
    existing_identity_record_sha256: str | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
    existing_runtime_config_sha256: str | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
    existing_runtime_manifest_binding_sha256: str | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
    codex_config_sha256: str = _EMPTY_SHA256
    api_credential_present: bool

    @field_validator("source_commit")
    @classmethod
    def validate_commit(cls, value: str) -> str:
        if any(character not in "0123456789abcdef" for character in value):
            raise ValueError("source commit must be lowercase hexadecimal")
        return value

    @field_validator("source_dirty_tree_sha256")
    @classmethod
    def validate_dirty_digest(cls, value: str) -> str:
        return _require_sha256(value)

    @field_validator("codex_config_sha256")
    @classmethod
    def validate_config_digest(cls, value: str) -> str:
        return _require_sha256(value)

    @field_validator(
        "existing_install_manifest_sha256",
        "existing_identity_record_sha256",
        "existing_runtime_config_sha256",
        "existing_runtime_manifest_binding_sha256",
    )
    @classmethod
    def validate_optional_digest(cls, value: str | None) -> str | None:
        return None if value is None else _require_sha256(value)

    @model_validator(mode="after")
    def validate_probe(self) -> StructureReviewPreflightProbe:
        file_paths = [item.relative_path for item in self.source_files]
        if tuple(sorted(file_paths)) != tuple(file_paths) or len(file_paths) != len(
            set(file_paths)
        ):
            raise ValueError("source file digests must be sorted and unique")
        runtime_ids = [runtime.runtime_id for runtime in self.python_runtimes]
        if len(runtime_ids) != len(set(runtime_ids)):
            raise ValueError("runtime observations must be unique")
        if tuple(sorted(runtime_ids)) != tuple(runtime_ids):
            raise ValueError("runtime observations must be sorted")
        if self.legacy_bridge_detected and not self.installation_root_exists:
            raise ValueError("legacy bridge detection requires an existing installation root")
        existing_hashes = (
            self.existing_install_manifest_sha256,
            self.existing_identity_record_sha256,
            self.existing_runtime_config_sha256,
            self.existing_runtime_manifest_binding_sha256,
        )
        if self.independent_install_detected:
            if not self.installation_root_exists or any(value is None for value in existing_hashes):
                raise ValueError("independent installation observation is incomplete")
        elif any(value is not None for value in existing_hashes):
            raise ValueError("existing-state hashes require independent installation")
        return self


class StructureReviewPreflightReport(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[
        _PREFLIGHT_SCHEMA_VERSION_V2,
        _PREFLIGHT_SCHEMA_VERSION,
    ] = _PREFLIGHT_SCHEMA_VERSION
    plan_sha256: str
    authorization_id: str
    task_id: str
    source_commit: str
    source_dirty_tree_sha256: str
    source_files: tuple[DeploymentFileDigest, ...]
    python_runtimes: tuple[PythonRuntimeObservation, ...]
    installation_root: Path
    codex_config_sha256: str
    package_names: tuple[str, ...]
    model_id: Literal["gpt-5.6-sol"]
    provider_id: Literal["codex.host"]
    acceptance_scenario: Literal[
        "single_structure",
        "ordered_neb",
        "ordered_neb_qualification",
    ] = Field(
        default="single_structure",
        exclude_if=lambda value: value == "single_structure",
    )
    installation_mode: Literal[
        "fresh_install",
        "legacy_bridge_migration",
        "independent_install_update",
        "blocked_existing_install",
    ]
    codex_config_update_enabled: bool = Field(
        default=True,
        exclude_if=lambda value: value,
    )
    existing_install_manifest_sha256: str | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
    existing_identity_record_sha256: str | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
    existing_runtime_config_sha256: str | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
    existing_runtime_manifest_binding_sha256: str | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
    runtime_manifest_rebinding_required: bool = Field(
        default=False,
        exclude_if=lambda value: not value,
    )
    retention_policy: tuple[tuple[str, str], ...]
    dependency_install_required: tuple[str, ...]
    live_model_acceptance_ready: bool
    status: Literal["ready", "blocked"]
    blockers: tuple[str, ...]

    @field_validator(
        "plan_sha256",
        "source_dirty_tree_sha256",
        "codex_config_sha256",
    )
    @classmethod
    def validate_digest(cls, value: str) -> str:
        return _require_sha256(value)

    @field_validator("task_id")
    @classmethod
    def validate_task_id(cls, value: str) -> str:
        return _require_task_id(value)

    @field_validator(
        "existing_install_manifest_sha256",
        "existing_identity_record_sha256",
        "existing_runtime_config_sha256",
        "existing_runtime_manifest_binding_sha256",
    )
    @classmethod
    def validate_optional_digest(cls, value: str | None) -> str | None:
        return None if value is None else _require_sha256(value)


class StructureReviewDeploymentAuthorization(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["chem_compute_mcp.structure_review_deployment_authorization.v2"] = (
        "chem_compute_mcp.structure_review_deployment_authorization.v2"
    )
    authorization_id: str = Field(min_length=1)
    task_id: str = "TASK-0196"
    status: Literal["authorized"] = "authorized"
    approval_decision_ref: str = Field(min_length=1)
    side_effect_level: Literal["P3"] = "P3"
    preflight_sha256: str
    plan_sha256: str
    source_commit: str = Field(min_length=40, max_length=40)
    source_dirty_tree_sha256: str
    operator: str = Field(min_length=1)
    purpose: str = Field(min_length=1)
    code_version: str = Field(min_length=40, max_length=40)
    runner_profile: str = Field(min_length=1)
    allowed_paths: tuple[Path, ...] = Field(min_length=1)
    allowed_actions: tuple[str, ...] = Field(min_length=1)
    allowed_commands: tuple[str, ...] = Field(min_length=1)
    resource_limits: dict[str, int | float]
    walltime_budget_minutes: int = Field(ge=1)
    expected_artifacts: tuple[str, ...] = Field(min_length=1)
    target_environment: Literal["local"] = "local"
    stop_conditions: tuple[str, ...] = Field(min_length=1)
    created_at: datetime
    expires_at: datetime

    @field_validator(
        "preflight_sha256",
        "plan_sha256",
        "source_dirty_tree_sha256",
    )
    @classmethod
    def validate_digest(cls, value: str) -> str:
        return _require_sha256(value)

    @field_validator("source_commit")
    @classmethod
    def validate_commit(cls, value: str) -> str:
        if any(character not in "0123456789abcdef" for character in value):
            raise ValueError("source commit must be lowercase hexadecimal")
        return value

    @field_validator("task_id")
    @classmethod
    def validate_task_id(cls, value: str) -> str:
        return _require_task_id(value)

    @model_validator(mode="after")
    def validate_authorization(self) -> StructureReviewDeploymentAuthorization:
        _require_sorted_unique(self.allowed_actions, "allowed actions")
        if len(self.allowed_paths) != len(set(self.allowed_paths)):
            raise ValueError("allowed paths must be unique")
        if len(self.allowed_commands) != len(set(self.allowed_commands)):
            raise ValueError("allowed commands must be unique")
        if len(self.expected_artifacts) != len(set(self.expected_artifacts)):
            raise ValueError("expected artifacts must be unique")
        if len(self.stop_conditions) != len(set(self.stop_conditions)):
            raise ValueError("stop conditions must be unique")
        if self.expires_at <= self.created_at:
            raise ValueError("authorization validity window is invalid")
        required_actions = {
            "local_runtime.write",
            "object_store.write",
        }
        if not required_actions.issubset(self.allowed_actions):
            raise ValueError("authorization is missing required local deployment actions")
        identity_actions = {
            "signing_identity.create",
            "signing_identity.reuse",
        }.intersection(self.allowed_actions)
        if len(identity_actions) != 1:
            raise ValueError("authorization must select one signing identity action")
        return self


class PrivateKeyProtector(Protocol):
    def protect(self, plaintext: bytes) -> bytes: ...

    def unprotect(self, protected: bytes) -> bytes: ...


GitStateProvider = Callable[
    [Path, tuple[DeploymentFileDigest, ...]],
    tuple[str, str],
]
RuntimeProbe = Callable[
    [str, Path, tuple[tuple[str, str], ...]],
    PythonRuntimeObservation,
]


__all__ = [
    "DeploymentFileDigest",
    "GitStateProvider",
    "PrivateKeyProtector",
    "PythonRuntimeObservation",
    "RuntimeProbe",
    "StructureReviewDeploymentAuthorization",
    "StructureReviewDeploymentPlan",
    "StructureReviewPreflightProbe",
    "StructureReviewPreflightReport",
    "canonical_json_bytes",
]
