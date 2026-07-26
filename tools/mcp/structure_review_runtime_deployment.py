from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

import yaml
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
)

if __package__:
    from . import structure_review_runtime_acceptance_protocol as _acceptance_protocol
    from .structure_review_runtime_deployment_contracts import (
        _EMPTY_SHA256,
        _PLAN_SCHEMA_VERSION,
        _PLAN_SCHEMA_VERSION_V2,
        _PREFLIGHT_SCHEMA_VERSION,
        _PREFLIGHT_SCHEMA_VERSION_V2,
        DeploymentFileDigest,
        GitStateProvider,
        PrivateKeyProtector,
        PythonRuntimeObservation,
        RuntimeProbe,
        StructureReviewDeploymentAuthorization,
        StructureReviewDeploymentPlan,
        StructureReviewPreflightProbe,
        StructureReviewPreflightReport,
        _require_sha256,
        canonical_json_bytes,
    )
    from .structure_review_runtime_installation_state import (
        InstallationStateError,
    )
    from .structure_review_runtime_installation_state import (
        inspect_independent_installation as _inspect_independent_installation,
    )
    from .structure_review_runtime_installation_state import (
        is_legacy_bridge_installation as _is_legacy_bridge_installation,
    )
    from .structure_review_runtime_installation_state import (
        verify_independent_installation_bindings as _validate_independent_installation_bindings,
    )
else:
    import structure_review_runtime_acceptance_protocol as _acceptance_protocol
    from structure_review_runtime_deployment_contracts import (
        _EMPTY_SHA256,
        _PLAN_SCHEMA_VERSION,
        _PLAN_SCHEMA_VERSION_V2,
        _PREFLIGHT_SCHEMA_VERSION,
        _PREFLIGHT_SCHEMA_VERSION_V2,
        DeploymentFileDigest,
        GitStateProvider,
        PrivateKeyProtector,
        PythonRuntimeObservation,
        RuntimeProbe,
        StructureReviewDeploymentAuthorization,
        StructureReviewDeploymentPlan,
        StructureReviewPreflightProbe,
        StructureReviewPreflightReport,
        _require_sha256,
        canonical_json_bytes,
    )
    from structure_review_runtime_installation_state import (
        InstallationStateError,
    )
    from structure_review_runtime_installation_state import (
        inspect_independent_installation as _inspect_independent_installation,
    )
    from structure_review_runtime_installation_state import (
        is_legacy_bridge_installation as _is_legacy_bridge_installation,
    )
    from structure_review_runtime_installation_state import (
        verify_independent_installation_bindings as _validate_independent_installation_bindings,
    )

INSTALLED_MCP_SESSION_TIMEOUT = _acceptance_protocol.INSTALLED_MCP_SESSION_TIMEOUT
INSTALLED_MCP_TOOL_TIMEOUT = _acceptance_protocol.INSTALLED_MCP_TOOL_TIMEOUT
StructureReviewDeploymentError = _acceptance_protocol.StructureReviewDeploymentError
_installed_mcp_failure = _acceptance_protocol._installed_mcp_failure
_installed_mcp_server_parameters = _acceptance_protocol._installed_mcp_server_parameters
_installed_mcp_stderr_capture = _acceptance_protocol._installed_mcp_stderr_capture
_installed_pythonpath = _acceptance_protocol._installed_pythonpath
_run_installed_mcp_prepare_acceptance = _acceptance_protocol._run_installed_mcp_prepare_acceptance
_validate_installed_mcp_finalize_response = (
    _acceptance_protocol._validate_installed_mcp_finalize_response
)
_validate_installed_mcp_prepare_response = (
    _acceptance_protocol._validate_installed_mcp_prepare_response
)
_validate_installed_neb_project_discovery_response = (
    _acceptance_protocol._validate_installed_neb_project_discovery_response
)
_validate_installed_neb_project_qualification_response = (
    _acceptance_protocol._validate_installed_neb_project_qualification_response
)


class StructureReviewMaterializationResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    installation_root: Path
    identity_path: Path
    install_manifest_path: Path
    install_manifest_sha256: str
    runtime_config_path: Path
    runtime_config_sha256: str
    preflight_sha256: str
    identity_reused: bool = Field(
        default=False,
        exclude_if=lambda value: not value,
    )
    previous_runtime_config_sha256: str | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
    previous_runtime_manifest_binding_sha256: str | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
    runtime_manifest_rebinding_performed: bool = Field(
        default=False,
        exclude_if=lambda value: not value,
    )

    @field_validator(
        "install_manifest_sha256",
        "runtime_config_sha256",
        "preflight_sha256",
        "previous_runtime_config_sha256",
        "previous_runtime_manifest_binding_sha256",
    )
    @classmethod
    def validate_digest(cls, value: str | None) -> str | None:
        return None if value is None else _require_sha256(value)


def assemble_preflight_report(
    plan: StructureReviewDeploymentPlan,
    probe: StructureReviewPreflightProbe,
) -> StructureReviewPreflightReport:
    blockers: list[str] = []
    install_required: list[str] = []
    runtime_manifest_rebinding_required = False
    if not probe.installation_root_exists:
        installation_mode = "fresh_install"
    elif plan.allow_legacy_bridge_migration and probe.legacy_bridge_detected:
        installation_mode = "legacy_bridge_migration"
    elif plan.allow_independent_install_update:
        installation_mode = "independent_install_update"
        if not probe.independent_install_detected:
            blockers.append("independent_installation_invalid")
        else:
            existing_bindings = (
                (
                    probe.existing_install_manifest_sha256,
                    plan.existing_install_manifest_sha256,
                    "install_manifest",
                ),
                (
                    probe.existing_identity_record_sha256,
                    plan.existing_identity_record_sha256,
                    "identity_record",
                ),
                (
                    probe.existing_runtime_config_sha256,
                    plan.existing_runtime_config_sha256,
                    "runtime_config",
                ),
            )
            for actual, expected, label in existing_bindings:
                if actual != expected:
                    blockers.append(f"existing_{label}_sha256_mismatch")
            actual_manifest_sha256 = probe.existing_install_manifest_sha256
            runtime_manifest_binding_sha256 = probe.existing_runtime_manifest_binding_sha256
            if (
                actual_manifest_sha256 is not None
                and runtime_manifest_binding_sha256 is not None
                and runtime_manifest_binding_sha256 != actual_manifest_sha256
            ):
                runtime_manifest_rebinding_required = True
                if not plan.allow_runtime_manifest_rebinding:
                    blockers.append("existing_runtime_manifest_binding_mismatch")
                elif runtime_manifest_binding_sha256 != (
                    plan.existing_runtime_manifest_binding_sha256
                ):
                    blockers.append("existing_runtime_manifest_binding_sha256_mismatch")
            elif plan.allow_runtime_manifest_rebinding:
                blockers.append("runtime_manifest_rebinding_not_required")
    else:
        installation_mode = "blocked_existing_install"
        blockers.append("installation_root_already_exists")
    if probe.codex_config_sha256 != plan.codex_config_preinstall_sha256:
        blockers.append("codex_config_preinstall_sha256_mismatch")

    runtime_by_id = {runtime.runtime_id: runtime for runtime in probe.python_runtimes}
    _evaluate_runtime(
        runtime_id="main",
        expected_executable=plan.main_python_executable,
        requirements=plan.main_runtime_requirements,
        installable=set(plan.installable_main_requirements),
        runtime=runtime_by_id.get("main"),
        blockers=blockers,
        install_required=install_required,
    )
    _evaluate_runtime(
        runtime_id="ovito",
        expected_executable=plan.ovito_python_executable,
        requirements=plan.ovito_runtime_requirements,
        installable=set(),
        runtime=runtime_by_id.get("ovito"),
        blockers=blockers,
        install_required=install_required,
    )
    if not probe.source_files:
        blockers.append("source_snapshot_empty")

    install_required = sorted(set(install_required))
    return StructureReviewPreflightReport(
        schema_version=(
            _PREFLIGHT_SCHEMA_VERSION_V2
            if plan.schema_version == _PLAN_SCHEMA_VERSION_V2
            else _PREFLIGHT_SCHEMA_VERSION
        ),
        plan_sha256=plan.plan_sha256,
        authorization_id=plan.authorization_id,
        task_id=plan.task_id,
        source_commit=probe.source_commit,
        source_dirty_tree_sha256=probe.source_dirty_tree_sha256,
        source_files=probe.source_files,
        python_runtimes=probe.python_runtimes,
        installation_root=plan.installation_root,
        codex_config_sha256=probe.codex_config_sha256,
        package_names=plan.package_names,
        model_id=plan.model_id,
        provider_id=plan.provider_id,
        acceptance_scenario=plan.acceptance_scenario,
        installation_mode=installation_mode,
        codex_config_update_enabled=plan.update_codex_config,
        existing_install_manifest_sha256=probe.existing_install_manifest_sha256,
        existing_identity_record_sha256=probe.existing_identity_record_sha256,
        existing_runtime_config_sha256=probe.existing_runtime_config_sha256,
        existing_runtime_manifest_binding_sha256=(probe.existing_runtime_manifest_binding_sha256),
        runtime_manifest_rebinding_required=runtime_manifest_rebinding_required,
        retention_policy=(
            ("raw_structure_and_images", f"{plan.retention_days}_days"),
            ("review_receipts_and_hashes", "permanent"),
        ),
        dependency_install_required=tuple(install_required),
        live_model_acceptance_ready=(
            not blockers
            and not install_required
            and (plan.provider_id == "codex.host" or probe.api_credential_present)
        ),
        status="blocked" if blockers else "ready",
        blockers=tuple(blockers),
    )


def collect_preflight_probe(
    plan: StructureReviewDeploymentPlan,
    *,
    git_state_provider: GitStateProvider | None = None,
    runtime_probe: RuntimeProbe | None = None,
    api_credential_present: bool | None = None,
) -> StructureReviewPreflightProbe:
    source_files = _collect_source_file_digests(plan)
    source_commit, dirty_tree_sha256 = (git_state_provider or _collect_git_state)(
        plan.source_root,
        source_files,
    )
    probe_runtime = runtime_probe or _probe_python_runtime
    python_runtimes = (
        probe_runtime(
            "main",
            plan.main_python_executable,
            plan.main_runtime_requirements,
        ),
        probe_runtime(
            "ovito",
            plan.ovito_python_executable,
            plan.ovito_runtime_requirements,
        ),
    )
    if api_credential_present is None:
        api_credential_present = bool(os.environ.get("CHEM_COMPUTE_OPENAI_API_KEY", "").strip())
    existing_installation = _inspect_independent_installation(plan.installation_root)
    return StructureReviewPreflightProbe(
        source_commit=source_commit,
        source_dirty_tree_sha256=dirty_tree_sha256,
        source_files=source_files,
        python_runtimes=python_runtimes,
        installation_root_exists=plan.installation_root.exists(),
        legacy_bridge_detected=_is_legacy_bridge_installation(plan.installation_root),
        independent_install_detected=existing_installation is not None,
        existing_install_manifest_sha256=(
            existing_installation["install_manifest_sha256"]
            if existing_installation is not None
            else None
        ),
        existing_identity_record_sha256=(
            existing_installation["identity_record_sha256"]
            if existing_installation is not None
            else None
        ),
        existing_runtime_config_sha256=(
            existing_installation["runtime_config_sha256"]
            if existing_installation is not None
            else None
        ),
        existing_runtime_manifest_binding_sha256=(
            existing_installation["runtime_manifest_binding_sha256"]
            if existing_installation is not None
            else None
        ),
        codex_config_sha256=(
            sha256(plan.codex_config_path.read_bytes()).hexdigest()
            if plan.codex_config_path.is_file()
            else _EMPTY_SHA256
        ),
        api_credential_present=api_credential_present,
    )


def materialize_runtime(
    *,
    plan: StructureReviewDeploymentPlan,
    report: StructureReviewPreflightReport,
    authorization: StructureReviewDeploymentAuthorization,
    expected_preflight_sha256: str,
    protector: PrivateKeyProtector,
    now: datetime,
    acl_restrictor: Callable[[Path], None],
) -> StructureReviewMaterializationResult:
    actual_preflight_sha256 = _validate_materialization_gate(
        plan=plan,
        report=report,
        authorization=authorization,
        expected_preflight_sha256=expected_preflight_sha256,
        now=now,
    )

    installation_root = plan.installation_root.resolve(strict=True)
    identity_path = installation_root / "identity" / "structure-review-ed25519.json"
    install_manifest_path = plan.install_manifest_path
    runtime_config_path = installation_root / "config" / "structure-review-runtime.json"
    identity_reused = report.installation_mode == "independent_install_update"
    previous_runtime_config_sha256: str | None = None
    previous_runtime_manifest_binding_sha256: str | None = None
    if identity_reused:
        if not plan.allow_independent_install_update:
            raise StructureReviewDeploymentError("identity reuse is not planned")
        if sha256(identity_path.read_bytes()).hexdigest() != (plan.existing_identity_record_sha256):
            raise StructureReviewDeploymentError("existing signing identity hash mismatch")
        previous_runtime_config_sha256 = sha256(runtime_config_path.read_bytes()).hexdigest()
        if previous_runtime_config_sha256 != plan.existing_runtime_config_sha256:
            raise StructureReviewDeploymentError("existing runtime config hash mismatch")
    else:
        for directory in (identity_path.parent, runtime_config_path.parent):
            directory.mkdir(parents=True, exist_ok=False)
    try:
        manifest = json.loads(install_manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise StructureReviewDeploymentError("independent MCP install manifest is invalid") from exc
    if manifest.get("schema_version") != ("chem_compute_mcp.independent_install_manifest.v1"):
        raise StructureReviewDeploymentError("independent MCP install manifest schema mismatch")

    from tools.mcp.structure_review_factory import (
        StructureReviewRuntimeSettings,
        issue_signed_runtime_config,
        load_signed_runtime_config,
        write_signed_runtime_config,
    )

    from chem_compute_core import AuthorizationTicketModel, SideEffectLevel
    from chem_compute_ops import Ed25519SigningIdentity

    if identity_reused:
        identity = Ed25519SigningIdentity.load(identity_path, protector=protector)
        prior_document = load_signed_runtime_config(runtime_config_path, identity)
        if prior_document.settings.installation_root != installation_root:
            raise StructureReviewDeploymentError("existing runtime installation root mismatch")
        previous_runtime_manifest_binding_sha256 = prior_document.settings.install_manifest_sha256
        expected_runtime_manifest_binding_sha256 = (
            plan.existing_runtime_manifest_binding_sha256
            if plan.allow_runtime_manifest_rebinding
            else plan.existing_install_manifest_sha256
        )
        if previous_runtime_manifest_binding_sha256 != (expected_runtime_manifest_binding_sha256):
            raise StructureReviewDeploymentError("existing runtime manifest binding mismatch")
    else:
        identity = Ed25519SigningIdentity.create(
            identity_path,
            protector=protector,
            clock=lambda: now,
        )
    acl_restrictor(identity_path)

    install_manifest_sha256 = sha256(install_manifest_path.read_bytes()).hexdigest()

    profile_suffix = authorization.authorization_id.replace("auth.", "", 1)
    object_store_profile_id = f"structure-review-artifacts.{profile_suffix}"
    ticket = AuthorizationTicketModel(
        authorization_ticket_id=authorization.authorization_id,
        approval_decision_ref=authorization.approval_decision_ref,
        side_effect_level=SideEffectLevel.P3,
        allowed_actions=list(authorization.allowed_actions),
        runner_profile_refs=[object_store_profile_id],
        resource_limits=dict(authorization.resource_limits),
        target_environment=authorization.target_environment,
        stop_conditions=list(authorization.stop_conditions),
        expires_at=authorization.expires_at,
    )
    settings = StructureReviewRuntimeSettings.issue(
        source_commit=report.source_commit,
        source_dirty_tree_sha256=report.source_dirty_tree_sha256,
        installation_root=installation_root,
        install_manifest_path=install_manifest_path,
        install_manifest_sha256=install_manifest_sha256,
        main_python_executable=plan.main_python_executable,
        ovito_python_executable=plan.ovito_python_executable,
        render_python_executable=plan.render_python_executable,
        object_store_profile_id=object_store_profile_id,
        metadata_profile_id=f"structure-review-metadata.{profile_suffix}",
        namespace_id=f"structure-review.{profile_suffix}",
        authorization_ticket=ticket,
        task_family="generic",
        task_intent="manual periodic structure engineering review",
        model_id=plan.model_id,
        provider_id=plan.provider_id,
        retention_days=plan.retention_days,
        evidence_freshness_days=plan.evidence_freshness_days,
        max_storage_mb=plan.max_storage_mb,
        operator=plan.operator,
        purpose=plan.purpose,
        issued_at=plan.issued_at,
        valid_until=plan.valid_until,
        reviewer_authority_valid_until=plan.reviewer_authority_valid_until,
    )
    write_signed_runtime_config(
        runtime_config_path,
        issue_signed_runtime_config(settings, identity),
        replace=identity_reused,
    )
    return StructureReviewMaterializationResult(
        installation_root=installation_root,
        identity_path=identity_path,
        install_manifest_path=install_manifest_path,
        install_manifest_sha256=install_manifest_sha256,
        runtime_config_path=runtime_config_path,
        runtime_config_sha256=sha256(runtime_config_path.read_bytes()).hexdigest(),
        preflight_sha256=actual_preflight_sha256,
        identity_reused=identity_reused,
        previous_runtime_config_sha256=previous_runtime_config_sha256,
        previous_runtime_manifest_binding_sha256=(previous_runtime_manifest_binding_sha256),
        runtime_manifest_rebinding_performed=(
            identity_reused and plan.allow_runtime_manifest_rebinding
        ),
    )


def validate_install_gate(
    *,
    plan: StructureReviewDeploymentPlan,
    report: StructureReviewPreflightReport,
    authorization: StructureReviewDeploymentAuthorization,
    expected_preflight_sha256: str,
    now: datetime,
) -> str:
    actual_preflight_sha256 = _validate_preflight_authorization(
        plan=plan,
        report=report,
        authorization=authorization,
        expected_preflight_sha256=expected_preflight_sha256,
        now=now,
    )
    if report.installation_mode == "fresh_install":
        if plan.installation_root.exists():
            raise StructureReviewDeploymentError("installation root already exists")
    elif report.installation_mode == "legacy_bridge_migration":
        if not (
            plan.allow_legacy_bridge_migration
            and _is_legacy_bridge_installation(plan.installation_root)
        ):
            raise StructureReviewDeploymentError("legacy bridge migration state mismatch")
    elif report.installation_mode == "independent_install_update":
        if not plan.allow_independent_install_update:
            raise StructureReviewDeploymentError("independent install update is not planned")
        _verify_existing_installation_bindings(plan)
    else:
        raise StructureReviewDeploymentError("installation mode is not authorized")
    _verify_source_snapshot(plan, report.source_files)
    return actual_preflight_sha256


def _validate_materialization_gate(
    *,
    plan: StructureReviewDeploymentPlan,
    report: StructureReviewPreflightReport,
    authorization: StructureReviewDeploymentAuthorization,
    expected_preflight_sha256: str,
    now: datetime,
) -> str:
    actual_preflight_sha256 = _validate_preflight_authorization(
        plan=plan,
        report=report,
        authorization=authorization,
        expected_preflight_sha256=expected_preflight_sha256,
        now=now,
    )
    if not plan.installation_root.is_dir():
        raise StructureReviewDeploymentError("independent MCP installation is missing")
    if not plan.install_manifest_path.is_file():
        raise StructureReviewDeploymentError("independent MCP install manifest is missing")
    return actual_preflight_sha256


def _validate_preflight_authorization(
    *,
    plan: StructureReviewDeploymentPlan,
    report: StructureReviewPreflightReport,
    authorization: StructureReviewDeploymentAuthorization,
    expected_preflight_sha256: str,
    now: datetime,
) -> str:
    _require_sha256(expected_preflight_sha256)
    preflight_bytes = canonical_json_bytes(report.model_dump(mode="json")) + b"\n"
    actual_preflight_sha256 = sha256(preflight_bytes).hexdigest()
    if (
        expected_preflight_sha256 != actual_preflight_sha256
        or authorization.preflight_sha256 != actual_preflight_sha256
    ):
        raise StructureReviewDeploymentError("preflight hash mismatch")
    if report.status != "ready" or report.blockers:
        raise StructureReviewDeploymentError("preflight report is not ready")
    _validate_authorization_bindings(plan, report, authorization, now)
    return actual_preflight_sha256


def load_deployment_plan(path: Path) -> StructureReviewDeploymentPlan:
    raw = path.read_bytes()
    try:
        plan = StructureReviewDeploymentPlan.model_validate_json(raw)
    except (ValidationError, ValueError) as exc:
        raise StructureReviewDeploymentError("deployment plan is invalid") from exc
    if raw != canonical_json_bytes(plan.model_dump(mode="json")) + b"\n":
        raise StructureReviewDeploymentError("deployment plan is not canonical JSON")
    return plan


def load_preflight_report(path: Path) -> StructureReviewPreflightReport:
    raw = path.read_bytes()
    try:
        report = StructureReviewPreflightReport.model_validate_json(raw)
    except (ValidationError, ValueError) as exc:
        raise StructureReviewDeploymentError("preflight report is invalid") from exc
    if raw != canonical_json_bytes(report.model_dump(mode="json")) + b"\n":
        raise StructureReviewDeploymentError("preflight report is not canonical JSON")
    return report


def load_deployment_authorization(
    path: Path,
) -> StructureReviewDeploymentAuthorization:
    try:
        payload = yaml.safe_load(path.read_text(encoding="utf-8"))
        return StructureReviewDeploymentAuthorization.model_validate(payload)
    except (OSError, ValidationError, ValueError, yaml.YAMLError) as exc:
        raise StructureReviewDeploymentError("deployment authorization is invalid") from exc


def perform_authorized_install(
    *,
    plan: StructureReviewDeploymentPlan,
    stored_report: StructureReviewPreflightReport,
    authorization: StructureReviewDeploymentAuthorization,
) -> dict[str, object]:
    _verify_powershell_harnesses(plan)
    live_report = assemble_preflight_report(plan, collect_preflight_probe(plan))
    stored_bytes = canonical_json_bytes(stored_report.model_dump(mode="json")) + b"\n"
    live_bytes = canonical_json_bytes(live_report.model_dump(mode="json")) + b"\n"
    if live_bytes != stored_bytes:
        raise StructureReviewDeploymentError("live preflight differs from authorized preflight")
    preflight_sha256 = sha256(stored_bytes).hexdigest()
    now = datetime.now(UTC)
    validate_install_gate(
        plan=plan,
        report=stored_report,
        authorization=authorization,
        expected_preflight_sha256=preflight_sha256,
        now=now,
    )

    prior_installation = None
    if stored_report.installation_mode == "independent_install_update":
        prior_installation = _archive_existing_installation(
            plan,
            authorization_id=authorization.authorization_id,
        )
    dependency_evidence = _install_dependencies(plan, stored_report, authorization)
    _probe_installed_runtimes(plan)
    installer_evidence = _install_codex_mcp(plan)
    installed_hashes = _verify_installed_mcp_hashes(plan, stored_report)
    _activate_installed_runtime_imports(plan)
    materialized = materialize_runtime(
        plan=plan,
        report=stored_report,
        authorization=authorization,
        expected_preflight_sha256=preflight_sha256,
        protector=_windows_dpapi_protector(),
        now=datetime.now(UTC),
        acl_restrictor=_restrict_identity_acl,
    )
    restart_evidence = _restart_installed_mcp(plan)
    store_acceptance = _run_installed_store_acceptance(plan, materialized)
    mcp_acceptance = _run_installed_mcp_prepare_acceptance(plan, materialized)
    final_codex_config_sha256 = _codex_config_sha256(plan.codex_config_path)
    if (
        not plan.update_codex_config
        and final_codex_config_sha256 != plan.codex_config_preinstall_sha256
    ):
        raise StructureReviewDeploymentError("Codex config changed during acceptance")
    acceptance = {
        "schema_version": "chem_compute_mcp.structure_review_install_acceptance.v2",
        "status": "installed_codex_host_ready",
        "authorization_id": authorization.authorization_id,
        "task_id": authorization.task_id,
        "preflight_sha256": preflight_sha256,
        "plan_sha256": plan.plan_sha256,
        "source_commit": stored_report.source_commit,
        "source_dirty_tree_sha256": stored_report.source_dirty_tree_sha256,
        "deployment": materialized.model_dump(mode="json"),
        "dependency_install": dependency_evidence,
        "mcp_installer": installer_evidence,
        "codex_config_update_performed": plan.update_codex_config,
        "codex_config_final_sha256": final_codex_config_sha256,
        "installation_action": (
            "update"
            if stored_report.installation_mode == "independent_install_update"
            else "install"
        ),
        "prior_installation": prior_installation,
        "installed_file_hashes": installed_hashes,
        "restart": restart_evidence,
        "store_acceptance": store_acceptance,
        "mcp_acceptance": mcp_acceptance,
        "live_model_call_performed": False,
        "live_model_call_blocker": None,
        "review_provider": "codex.host",
        "remote_side_effects_performed": False,
        "scheduler_submission_performed": False,
        "vasp_execution_performed": False,
        "capability_promotion_performed": False,
    }
    if plan.schema_version == _PLAN_SCHEMA_VERSION_V2:
        acceptance_path = (
            materialized.installation_root / "installation-records" / "acceptance-result.json"
        )
        acceptance_path.parent.mkdir(parents=True, exist_ok=False)
    else:
        acceptance_path = (
            materialized.installation_root
            / "installation-records"
            / authorization.authorization_id
            / "acceptance-result.json"
        )
        acceptance_path.parent.mkdir(
            parents=True,
            exist_ok=stored_report.installation_mode == "independent_install_update",
        )
    _write_new_file(
        acceptance_path,
        canonical_json_bytes(acceptance) + b"\n",
    )
    return {
        **acceptance,
        "acceptance_result_path": str(acceptance_path),
        "acceptance_result_sha256": sha256(acceptance_path.read_bytes()).hexdigest(),
    }


def _archive_existing_installation(
    plan: StructureReviewDeploymentPlan,
    *,
    authorization_id: str,
) -> dict[str, object]:
    if re.fullmatch(r"[A-Za-z0-9._-]+", authorization_id) is None:
        raise StructureReviewDeploymentError("authorization ID is unsafe for record storage")
    observation = _verify_existing_installation_bindings(plan)
    record_root = plan.installation_root / "installation-records" / authorization_id
    resolved_record_root = record_root.resolve(strict=False)
    try:
        resolved_record_root.relative_to(plan.installation_root.resolve(strict=True))
    except ValueError as exc:
        raise StructureReviewDeploymentError("installation record path escapes root") from exc
    record_root.mkdir(parents=True, exist_ok=False)
    manifest_path = plan.install_manifest_path
    runtime_config_path = plan.installation_root / "config" / "structure-review-runtime.json"
    _write_new_file(record_root / "prior-install-manifest.json", manifest_path.read_bytes())
    _write_new_file(record_root / "prior-runtime-config.json", runtime_config_path.read_bytes())
    record = {
        "schema_version": "chem_compute_mcp.structure_review_update_input.v1",
        "authorization_id": authorization_id,
        **observation,
        "codex_config_sha256": plan.codex_config_preinstall_sha256,
    }
    record_path = record_root / "update-input.json"
    _write_new_file(record_path, canonical_json_bytes(record) + b"\n")
    return {
        **record,
        "record_path": str(record_path),
        "record_sha256": sha256(record_path.read_bytes()).hexdigest(),
    }


def _codex_config_sha256(path: Path) -> str:
    if path.is_file():
        return sha256(path.read_bytes()).hexdigest()
    if path.exists():
        raise StructureReviewDeploymentError("Codex config path is not a file")
    return _EMPTY_SHA256


def _verify_powershell_harnesses(plan: StructureReviewDeploymentPlan) -> None:
    checker = plan.source_root / "tools" / "check_powershell_safety.py"
    scripts = (
        plan.source_root / "tools" / "mcp" / "install_local_codex_mcp.ps1",
        plan.source_root / "tools" / "mcp" / "restart_local_codex_mcp.ps1",
    )
    for script in scripts:
        subprocess.run(
            [str(plan.main_python_executable), str(checker), str(script)],
            cwd=plan.source_root,
            capture_output=True,
            check=True,
            timeout=60,
        )


def _install_dependencies(
    plan: StructureReviewDeploymentPlan,
    report: StructureReviewPreflightReport,
    authorization: StructureReviewDeploymentAuthorization,
) -> dict[str, object]:
    requirements = report.dependency_install_required
    if not requirements:
        return {"status": "already_satisfied", "requirements": []}
    if "local_dependency.install" not in authorization.allowed_actions:
        raise StructureReviewDeploymentError("dependency installation is not authorized")
    command = [
        str(plan.main_python_executable),
        "-m",
        "pip",
        "install",
        "--disable-pip-version-check",
        "--no-input",
        "--upgrade",
        "--force-reinstall",
        "--ignore-installed",
        *requirements,
    ]
    completed = subprocess.run(
        command,
        cwd=plan.source_root,
        text=True,
        capture_output=True,
        check=True,
        timeout=authorization.walltime_budget_minutes * 60,
    )
    return {
        "status": "installed",
        "requirements": list(requirements),
        "command": command,
        "stdout_sha256": sha256(completed.stdout.encode("utf-8")).hexdigest(),
        "stderr_sha256": sha256(completed.stderr.encode("utf-8")).hexdigest(),
        "return_code": completed.returncode,
    }


def _probe_installed_runtimes(
    plan: StructureReviewDeploymentPlan,
) -> tuple[PythonRuntimeObservation, ...]:
    runtimes = (
        _probe_python_runtime(
            "main",
            plan.main_python_executable,
            plan.main_runtime_requirements,
        ),
        _probe_python_runtime(
            "ovito",
            plan.ovito_python_executable,
            plan.ovito_runtime_requirements,
        ),
    )
    for runtime, requirements in zip(
        runtimes,
        (plan.main_runtime_requirements, plan.ovito_runtime_requirements),
        strict=True,
    ):
        actual = dict(runtime.versions)
        for package_name, expected in requirements:
            if actual.get(package_name) != expected:
                raise StructureReviewDeploymentError(
                    f"installed runtime version mismatch: {runtime.runtime_id}:{package_name}"
                )
    return runtimes


def _windows_dpapi_protector() -> PrivateKeyProtector:
    from chem_compute_ops import WindowsDpapiProtector

    return WindowsDpapiProtector()


def _restrict_identity_acl(identity_path: Path) -> None:
    completed = subprocess.run(
        ["whoami.exe", "/user", "/fo", "csv", "/nh"],
        text=True,
        capture_output=True,
        check=True,
        timeout=30,
    )
    match = re.search(r"S-\d+(?:-\d+)+", completed.stdout)
    if match is None:
        raise StructureReviewDeploymentError("current Windows user SID could not be resolved")
    user_sid = match.group(0)
    targets = (
        (identity_path.parent, f"*{user_sid}:(OI)(CI)(F)", "*S-1-5-18:(OI)(CI)(F)"),
        (identity_path, f"*{user_sid}:(F)", "*S-1-5-18:(F)"),
    )
    for target, user_grant, system_grant in targets:
        subprocess.run(
            [
                "icacls.exe",
                str(target),
                "/inheritance:r",
                "/grant:r",
                user_grant,
                system_grant,
            ],
            text=True,
            capture_output=True,
            check=True,
            timeout=30,
        )
        subprocess.run(
            ["icacls.exe", str(target), "/verify"],
            text=True,
            capture_output=True,
            check=True,
            timeout=30,
        )


def _install_codex_mcp(
    plan: StructureReviewDeploymentPlan,
) -> dict[str, object]:
    installer = plan.source_root / "tools" / "mcp" / "install_local_codex_mcp.ps1"
    command = [
        "powershell.exe",
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(installer),
        "-CodexMcpRoot",
        str(plan.codex_mcp_root),
        "-RepoRoot",
        str(plan.source_root),
        "-ConfigPath",
        str(plan.codex_config_path),
        "-ProtocolPython",
        str(plan.main_python_executable),
        "-ExpectedConfigSha256",
        plan.codex_config_preinstall_sha256,
        "-ConfigProfile",
        "router",
    ]
    if plan.update_codex_config:
        command.append("-UpdateConfig")
    completed = subprocess.run(
        command,
        cwd=plan.source_root,
        text=True,
        capture_output=True,
        check=True,
        timeout=180,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise StructureReviewDeploymentError("MCP installer returned invalid JSON") from exc
    if payload.get("config_preinstall_sha256") != plan.codex_config_preinstall_sha256:
        raise StructureReviewDeploymentError("MCP installer config pre-hash mismatch")
    if payload.get("config_updated") is not plan.update_codex_config:
        raise StructureReviewDeploymentError("MCP installer config action mismatch")
    config_postinstall_sha256 = payload.get("config_postinstall_sha256")
    if not isinstance(config_postinstall_sha256, str):
        raise StructureReviewDeploymentError("MCP installer config post-hash is missing")
    _require_sha256(config_postinstall_sha256)
    if (
        not plan.update_codex_config
        and config_postinstall_sha256 != plan.codex_config_preinstall_sha256
    ):
        raise StructureReviewDeploymentError("Codex config changed during MCP sync")
    return {
        "status": payload.get("status"),
        "runtime_root": payload.get("runtime_root"),
        "config_profile": payload.get("config_profile"),
        "configured_server_count": payload.get("configured_server_count"),
        "config_updated": payload.get("config_updated"),
        "config_preinstall_sha256": payload.get("config_preinstall_sha256"),
        "config_postinstall_sha256": payload.get("config_postinstall_sha256"),
        "stdout_sha256": sha256(completed.stdout.encode("utf-8")).hexdigest(),
        "stderr_sha256": sha256(completed.stderr.encode("utf-8")).hexdigest(),
    }


def _verify_installed_mcp_hashes(
    plan: StructureReviewDeploymentPlan,
    report: StructureReviewPreflightReport,
) -> list[dict[str, object]]:
    runtime_root = plan.installation_root
    verified: list[dict[str, object]] = []
    for item in report.source_files:
        installed_relative = item.relative_path
        if not (
            installed_relative.startswith("packages/")
            or installed_relative.startswith("tools/mcp/")
            or installed_relative == "tools/design_kb.py"
        ):
            continue
        installed_path = runtime_root / Path(installed_relative)
        content = installed_path.read_bytes()
        digest = sha256(content).hexdigest()
        if len(content) != item.byte_size or digest != item.sha256:
            raise StructureReviewDeploymentError(
                f"installed MCP file hash mismatch: {installed_relative}"
            )
        verified.append(
            {
                "relative_path": installed_relative.replace("\\", "/"),
                "sha256": digest,
                "byte_size": len(content),
            }
        )
    return verified


def _restart_installed_mcp(plan: StructureReviewDeploymentPlan) -> dict[str, object]:
    script = plan.source_root / "tools" / "mcp" / "restart_local_codex_mcp.ps1"
    runtime_root = plan.installation_root
    completed = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(script),
            "-RuntimeRoot",
            str(runtime_root),
        ],
        cwd=plan.source_root,
        text=True,
        capture_output=True,
        check=True,
        timeout=60,
    )
    try:
        return json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise StructureReviewDeploymentError("MCP restart returned invalid JSON") from exc


def _activate_installed_runtime_imports(plan: StructureReviewDeploymentPlan) -> None:
    paths = tuple(Path(value) for value in _installed_pythonpath(plan).split(os.pathsep))
    if any(not path.is_dir() for path in paths):
        raise StructureReviewDeploymentError("installed runtime import path is missing")
    for path in reversed(paths):
        value = str(path)
        while value in sys.path:
            sys.path.remove(value)
        sys.path.insert(0, value)


def _run_installed_store_acceptance(
    plan: StructureReviewDeploymentPlan,
    materialized: StructureReviewMaterializationResult,
) -> dict[str, object]:
    runtime_root = plan.installation_root
    acceptance_script = runtime_root / "tools" / "mcp" / "structure_review_runtime_acceptance.py"
    plan.acceptance_project_root.mkdir(parents=True, exist_ok=False)
    environment = os.environ.copy()
    environment["CHEM_COMPUTE_INSTALL_ROOT"] = str(runtime_root)
    environment["CHEM_COMPUTE_STRUCTURE_REVIEW_CONFIG"] = str(materialized.runtime_config_path)
    environment["CHEM_COMPUTE_STRUCTURE_REVIEW_IDENTITY"] = str(materialized.identity_path)
    environment["PYTHONPATH"] = _installed_pythonpath(plan)
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    completed = subprocess.run(
        [
            str(plan.main_python_executable),
            str(acceptance_script),
            "--config",
            str(materialized.runtime_config_path),
            "--identity",
            str(materialized.identity_path),
            "--project-root",
            str(plan.acceptance_project_root),
            "--task-id",
            plan.task_id,
            "--scenario",
            plan.acceptance_scenario,
        ],
        cwd=runtime_root,
        env=environment,
        text=True,
        capture_output=True,
        check=True,
        timeout=(
            900
            if plan.acceptance_scenario == "ordered_neb_qualification"
            else 360
            if plan.acceptance_scenario == "ordered_neb"
            else 180
        ),
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise StructureReviewDeploymentError(
            "installed store acceptance returned invalid JSON"
        ) from exc
    if payload.get("status") != "pass":
        raise StructureReviewDeploymentError("installed store acceptance failed")
    if (
        payload.get("task_id") != plan.task_id
        or payload.get("acceptance_scenario") != plan.acceptance_scenario
    ):
        raise StructureReviewDeploymentError("installed store acceptance scope mismatch")
    automatic_lifecycle = payload.get("automatic_lifecycle")
    if not isinstance(automatic_lifecycle, dict) or automatic_lifecycle.get("status") != "pass":
        raise StructureReviewDeploymentError("installed automatic lifecycle acceptance failed")
    qualification_scenario = plan.acceptance_scenario == "ordered_neb_qualification"
    expected_outcome = "pass" if qualification_scenario else "fail"
    if (
        automatic_lifecycle.get("reconstructed_from_project_store") is not True
        or automatic_lifecycle.get("idempotent_replay") is not True
        or automatic_lifecycle.get("review_receipt_count") != 1
        or automatic_lifecycle.get("final_outcome") != expected_outcome
        or automatic_lifecycle.get("model_api_requests") != 0
    ):
        raise StructureReviewDeploymentError(
            "installed automatic lifecycle acceptance evidence mismatch"
        )
    boundary_fields = (
        "execution_authorized",
        "scientific_success",
        "capability_promotion_performed",
    )
    if any(automatic_lifecycle.get(field) is not False for field in boundary_fields):
        raise StructureReviewDeploymentError(
            "installed automatic lifecycle crossed an authority boundary"
        )
    if plan.acceptance_scenario in {"ordered_neb", "ordered_neb_qualification"}:
        expected_neb_evidence = {
            "acceptance_scenario": plan.acceptance_scenario,
            "image_count": 3,
            "image_ids": ["00", "01", "02"],
            "image_roles": ["initial", "internal", "final"],
            "path_render_receipt_count": 2,
            "image_render_receipt_count": 6,
            "artifact_ref_count": 40,
            "path_evidence_binding_count": 1,
            "barrier_qualification_performed": False,
        }
        if any(
            automatic_lifecycle.get(field) != expected
            for field, expected in expected_neb_evidence.items()
        ):
            raise StructureReviewDeploymentError(
                "installed ordered NEB acceptance evidence mismatch"
            )
    if qualification_scenario:
        expected_qualification_evidence = {
            "qualification_performed": True,
            "qualification_status": "internal_review_candidate",
            "qualification_artifact_ref_count": 11,
            "full_artifact_readback_verified": True,
            "qualification_replay_identical": True,
        }
        if any(
            automatic_lifecycle.get(field) != expected
            for field, expected in expected_qualification_evidence.items()
        ):
            raise StructureReviewDeploymentError(
                "installed NEB project qualification evidence mismatch"
            )
    return payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command", required=True)
    preflight_parser = subparsers.add_parser("preflight")
    preflight_parser.add_argument("--plan", type=Path, required=True)
    preflight_parser.add_argument("--output", type=Path)
    install_parser = subparsers.add_parser("install")
    install_parser.add_argument("--plan", type=Path, required=True)
    install_parser.add_argument("--preflight", type=Path, required=True)
    install_parser.add_argument("--authorization", type=Path, required=True)
    arguments = parser.parse_args(argv)
    try:
        plan = load_deployment_plan(arguments.plan)
        if arguments.command == "preflight":
            _verify_powershell_harnesses(plan)
            report = assemble_preflight_report(plan, collect_preflight_probe(plan))
            content = canonical_json_bytes(report.model_dump(mode="json")) + b"\n"
            if arguments.output is not None:
                _write_new_file(arguments.output, content)
            else:
                sys.stdout.buffer.write(content)
            return 0 if report.status == "ready" else 2
        report = load_preflight_report(arguments.preflight)
        authorization = load_deployment_authorization(arguments.authorization)
        result = perform_authorized_install(
            plan=plan,
            stored_report=report,
            authorization=authorization,
        )
        sys.stdout.buffer.write(canonical_json_bytes(result) + b"\n")
        return 0
    except (OSError, subprocess.SubprocessError, StructureReviewDeploymentError) as exc:
        error = {
            "status": "blocked",
            "error": type(exc).__name__,
            "message": str(exc),
        }
        sys.stderr.buffer.write(canonical_json_bytes(error) + b"\n")
        return 1


def _validate_authorization_bindings(
    plan: StructureReviewDeploymentPlan,
    report: StructureReviewPreflightReport,
    authorization: StructureReviewDeploymentAuthorization,
    now: datetime,
) -> None:
    bindings = (
        (authorization.authorization_id, plan.authorization_id, "authorization ID"),
        (authorization.task_id, plan.task_id, "task ID"),
        (authorization.plan_sha256, plan.plan_sha256, "plan hash"),
        (authorization.source_commit, report.source_commit, "source commit"),
        (authorization.code_version, report.source_commit, "code version"),
        (
            authorization.source_dirty_tree_sha256,
            report.source_dirty_tree_sha256,
            "source tree hash",
        ),
        (authorization.operator, plan.operator, "operator"),
        (authorization.purpose, plan.purpose, "purpose"),
        (report.installation_root, plan.installation_root, "installation root"),
    )
    for actual, expected, label in bindings:
        if actual != expected:
            raise StructureReviewDeploymentError(f"authorization {label} mismatch")
    required_paths = {
        plan.installation_root.resolve(strict=False),
        plan.codex_mcp_root.resolve(strict=False),
        plan.codex_config_path.resolve(strict=False),
        plan.acceptance_project_root.resolve(strict=False),
    }
    allowed_paths = {path.resolve(strict=False) for path in authorization.allowed_paths}
    if not required_paths.issubset(allowed_paths):
        raise StructureReviewDeploymentError("authorization path scope mismatch")
    if plan.allow_independent_install_update:
        required_actions = {
            "codex_mcp.update",
            "runtime_config.replace",
            "signing_identity.reuse",
        }
        if plan.allow_runtime_manifest_rebinding:
            required_actions.add("runtime_manifest.rebind")
    else:
        required_actions = {
            "codex_mcp.install",
            "signing_identity.create",
        }
    if not required_actions.issubset(authorization.allowed_actions):
        raise StructureReviewDeploymentError("authorization deployment action mismatch")
    if (
        plan.schema_version == _PLAN_SCHEMA_VERSION
        and plan.update_codex_config
        and "codex_config.update" not in authorization.allowed_actions
    ):
        raise StructureReviewDeploymentError("Codex config update is not authorized")
    if not plan.update_codex_config and "codex_config.update" in authorization.allowed_actions:
        raise StructureReviewDeploymentError("Codex config update exceeds the deployment plan")
    if authorization.created_at > now:
        raise StructureReviewDeploymentError("authorization is newer than local preflight time")
    if now > authorization.expires_at:
        raise StructureReviewDeploymentError("authorization has expired")
    if authorization.expires_at < plan.valid_until:
        raise StructureReviewDeploymentError("authorization expires before runtime configuration")


def _verify_existing_installation_bindings(
    plan: StructureReviewDeploymentPlan,
) -> dict[str, str]:
    try:
        return _validate_independent_installation_bindings(plan)
    except InstallationStateError as exc:
        raise StructureReviewDeploymentError(str(exc)) from exc


def _collect_source_file_digests(
    plan: StructureReviewDeploymentPlan,
) -> tuple[DeploymentFileDigest, ...]:
    source_root = plan.source_root.resolve(strict=True)
    candidates: set[Path] = set()
    for package_name in plan.package_names:
        package_source = source_root / "packages" / package_name / "src"
        if not package_source.is_dir():
            raise StructureReviewDeploymentError(
                f"planned package source is missing: {package_name}"
            )
        candidates.update(_deployable_files(package_source))
    required_files = (
        source_root / "tools" / "design_kb.py",
        source_root / "tools" / "mcp" / "chem_mcp_server.py",
        source_root / "tools" / "mcp" / "chem_mcp_shared.py",
        source_root / "tools" / "mcp" / "install_local_codex_mcp.ps1",
        source_root / "tools" / "mcp" / "restart_local_codex_mcp.ps1",
        source_root / "tools" / "mcp" / "structure_review_factory.py",
        source_root / "tools" / "mcp" / "structure_review_runtime_acceptance.py",
        source_root / "tools" / "mcp" / "structure_review_runtime_acceptance_protocol.py",
        source_root / "tools" / "mcp" / "structure_review_runtime_deployment_contracts.py",
        source_root / "tools" / "mcp" / "structure_review_runtime_deployment.py",
        source_root / "tools" / "mcp" / "structure_review_runtime_installation_state.py",
        source_root / "tools" / "mcp" / "structure_review_runtime_probe.py",
    )
    for path in required_files:
        if not path.is_file():
            raise StructureReviewDeploymentError(
                f"required MCP deployment source is missing: {path.name}"
            )
        candidates.add(path)
    server_root = source_root / "tools" / "mcp" / "servers"
    if not server_root.is_dir():
        raise StructureReviewDeploymentError("MCP server source directory is missing")
    candidates.update(_deployable_files(server_root))

    digests = []
    for path in sorted(candidates, key=lambda item: item.relative_to(source_root).as_posix()):
        content = path.read_bytes()
        digests.append(
            DeploymentFileDigest(
                relative_path=path.relative_to(source_root).as_posix(),
                sha256=sha256(content).hexdigest(),
                byte_size=len(content),
            )
        )
    return tuple(digests)


def _deployable_files(root: Path) -> set[Path]:
    return {
        path
        for path in root.rglob("*")
        if path.is_file()
        and "__pycache__" not in path.parts
        and path.suffix.casefold() not in {".pyc", ".pyo"}
        and path.name.casefold() != "potcar"
    }


def _collect_git_state(
    source_root: Path,
    source_files: tuple[DeploymentFileDigest, ...],
) -> tuple[str, str]:
    git_executable = _resolve_git_executable()
    commit_result = subprocess.run(
        [str(git_executable), "rev-parse", "HEAD"],
        cwd=source_root,
        capture_output=True,
        check=True,
    )
    commit = commit_result.stdout.decode("ascii").strip()
    package_pathspecs = {
        "/".join(Path(item.relative_path).parts[:3])
        for item in source_files
        if len(Path(item.relative_path).parts) >= 4
        and Path(item.relative_path).parts[0] == "packages"
        and Path(item.relative_path).parts[2] == "src"
    }
    pathspecs = [*sorted(package_pathspecs), "tools/design_kb.py", "tools/mcp"]
    status_result = subprocess.run(
        [
            str(git_executable),
            "status",
            "--porcelain=v1",
            "--untracked-files=all",
            "--",
            *pathspecs,
        ],
        cwd=source_root,
        capture_output=True,
        check=True,
    )
    fingerprint_payload = canonical_json_bytes(
        [item.model_dump(mode="json") for item in source_files]
    )
    dirty_tree_sha256 = sha256(status_result.stdout + b"\0" + fingerprint_payload).hexdigest()
    return commit, dirty_tree_sha256


def _resolve_git_executable() -> Path:
    configured = os.environ.get("CHEM_COMPUTE_GIT_EXE", "").strip()
    candidates = (
        Path(configured) if configured else None,
        Path(found) if (found := shutil.which("git.exe")) else None,
    )
    for candidate in candidates:
        if candidate is not None and candidate.is_file():
            return candidate.resolve()
    raise StructureReviewDeploymentError("a real git.exe executable could not be resolved")


def _probe_python_runtime(
    runtime_id: str,
    executable: Path,
    requirements: tuple[tuple[str, str], ...],
) -> PythonRuntimeObservation:
    if not executable.is_file():
        return PythonRuntimeObservation(
            runtime_id=runtime_id,
            executable=executable,
            versions=tuple((name, None) for name, _ in requirements),
        )
    probe_script = Path(__file__).with_name("structure_review_runtime_probe.py")
    command = [str(executable), str(probe_script)]
    for package_name, _ in requirements:
        command.extend(("--package", package_name))
    environment = os.environ.copy()
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    environment["PYVISTA_OFF_SCREEN"] = "true"
    completed = subprocess.run(
        command,
        cwd=Path(__file__).resolve().parents[2],
        env=environment,
        text=True,
        capture_output=True,
        check=True,
        timeout=120,
    )
    try:
        payload = json.loads(completed.stdout)
        observed = payload["versions"]
        versions = tuple((name, observed.get(name)) for name, _ in requirements)
    except (KeyError, TypeError, json.JSONDecodeError) as exc:
        raise StructureReviewDeploymentError(
            f"runtime probe returned invalid output: {runtime_id}"
        ) from exc
    return PythonRuntimeObservation(
        runtime_id=runtime_id,
        executable=executable,
        versions=versions,
    )


def _verify_source_snapshot(
    plan: StructureReviewDeploymentPlan,
    source_files: tuple[DeploymentFileDigest, ...],
) -> None:
    source_root = plan.source_root.resolve(strict=True)
    package_file_count = 0
    for item in source_files:
        source_path = (source_root / Path(item.relative_path)).resolve(strict=True)
        try:
            source_path.relative_to(source_root)
        except ValueError as exc:
            raise StructureReviewDeploymentError(
                "source snapshot path escapes source root"
            ) from exc
        content = source_path.read_bytes()
        if len(content) != item.byte_size or sha256(content).hexdigest() != item.sha256:
            raise StructureReviewDeploymentError(f"source snapshot drift: {item.relative_path}")
        if _is_package_snapshot_path(item.relative_path, plan.package_names):
            package_file_count += 1
    if package_file_count == 0:
        raise StructureReviewDeploymentError("source snapshot contains no package files")


def _is_package_snapshot_path(relative_path: str, package_names: tuple[str, ...]) -> bool:
    parts = Path(relative_path).parts
    return (
        len(parts) >= 4
        and parts[0] == "packages"
        and parts[1] in package_names
        and parts[2] == "src"
    )


def _write_new_file(path: Path, content: bytes) -> None:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
    except Exception:
        path.unlink(missing_ok=True)
        raise


def _evaluate_runtime(
    *,
    runtime_id: str,
    expected_executable: Path,
    requirements: tuple[tuple[str, str], ...],
    installable: set[str],
    runtime: PythonRuntimeObservation | None,
    blockers: list[str],
    install_required: list[str],
) -> None:
    if runtime is None:
        blockers.append(f"runtime_missing:{runtime_id}")
        return
    if runtime.executable.resolve(strict=False) != expected_executable.resolve(strict=False):
        blockers.append(f"runtime_executable_mismatch:{runtime_id}")
    actual_versions = dict(runtime.versions)
    for package_name, expected_version in requirements:
        actual_version = actual_versions.get(package_name)
        if actual_version == expected_version:
            continue
        if runtime_id == "main" and package_name in installable:
            install_required.append(f"{package_name}=={expected_version}")
            continue
        actual_label = actual_version if actual_version is not None else "missing"
        blockers.append(
            "runtime_version_mismatch:"
            f"{runtime_id}:{package_name}:expected={expected_version}:actual={actual_label}"
        )


__all__ = [
    "DeploymentFileDigest",
    "PythonRuntimeObservation",
    "StructureReviewDeploymentAuthorization",
    "StructureReviewDeploymentError",
    "StructureReviewDeploymentPlan",
    "StructureReviewMaterializationResult",
    "StructureReviewPreflightProbe",
    "StructureReviewPreflightReport",
    "assemble_preflight_report",
    "canonical_json_bytes",
    "collect_preflight_probe",
    "load_deployment_authorization",
    "load_deployment_plan",
    "load_preflight_report",
    "materialize_runtime",
    "perform_authorized_install",
    "validate_install_gate",
]


if __name__ == "__main__":
    raise SystemExit(main())
