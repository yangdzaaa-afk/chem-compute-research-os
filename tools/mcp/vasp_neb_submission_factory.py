"""NEB continuation preparation and issuance through existing reviewed submission ports."""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

try:
    from tools.mcp import structure_review_factory
    from tools.mcp.servers.authorization import resolve_bound_ticket
    from tools.mcp.vasp_submission_output_models import VaspSubmissionBootstrapError
    from tools.mcp.vasp_submission_runtime_bootstrap import (
        _load_structure_review_runtime,
        _validate_installed_runtime,
    )
    from tools.mcp.vasp_submission_runtime_config import (
        _canonical_source_locator,
        load_signed_runtime_config,
    )
    from tools.mcp.vasp_submission_runtime_models import (
        _EVIDENCE_SCHEMA_VERSION,
        _REAL_COMPUTE_AUTHORIZATION_SCHEMA_VERSION,
        CONFIG_PATH_ENV,
        DEFAULT_CONFIG_PATH,
        VaspSubmissionRuntimeSettings,
        _json_sha256,
        _require_within,
        _utc,
    )
except ModuleNotFoundError:  # Portable runtime without a repository package root.
    import structure_review_factory
    from servers.authorization import resolve_bound_ticket
    from vasp_submission_output_models import VaspSubmissionBootstrapError
    from vasp_submission_runtime_bootstrap import (
        _load_structure_review_runtime,
        _validate_installed_runtime,
    )
    from vasp_submission_runtime_config import _canonical_source_locator, load_signed_runtime_config
    from vasp_submission_runtime_models import (
        _EVIDENCE_SCHEMA_VERSION,
        _REAL_COMPUTE_AUTHORIZATION_SCHEMA_VERSION,
        CONFIG_PATH_ENV,
        DEFAULT_CONFIG_PATH,
        VaspSubmissionRuntimeSettings,
        _json_sha256,
        _require_within,
        _utc,
    )
from chem_compute_core.contracts import (
    ArtifactRole,
    ComputeAuthorization,
    ExecutionPackage,
    MaterializedInputBundle,
    MaterializedInputFile,
)
from chem_compute_core.production_isolation import ProductionIsolationRequirementV1
from chem_compute_vasp.neb_continuation_submission import (
    VaspNebContinuationPreparationReceipt,
    VaspNebContinuationSubmissionError,
    VaspNebContinuationSubmissionIssuer,
    VaspNebContinuationSubmissionPreparer,
    VaspNebContinuationSubmissionReceipt,
)
from chem_compute_vasp.neb_execution_input_approval import VaspNebExecutionInputApprovalV1

from chem_compute_core import (
    DomainRef,
    EvidenceInvalidError,
    EvidenceNotFoundError,
    EvidenceUntrustedError,
)
from chem_compute_vasp import VaspResolvedSubmission


def prepare_vasp_neb_continuation_submission(
    *,
    submission_locator: str,
    approval_ref: DomainRef,
    authorization_ticket_path: str,
    ticket_root: str | None,
) -> VaspNebContinuationPreparationReceipt:
    """Write one signed preparation from a root-bound authorization and NEB approval."""

    if approval_ref.ref_type != "vasp_neb_execution_input_approval":
        raise VaspSubmissionBootstrapError("vasp_neb_continuation_approval_ref_invalid")
    source = _canonical_source_locator(submission_locator)
    review_settings, review_identity = _load_structure_review_runtime()
    config_path = Path(os.environ.get(CONFIG_PATH_ENV, str(DEFAULT_CONFIG_PATH)))
    document = load_signed_runtime_config(config_path, review_identity)
    settings = document.settings
    _validate_installed_runtime(settings, review_settings=review_settings)
    candidates = tuple(
        candidate
        for candidate in (source, *source.parents)
        if (
            candidate / ".chem-compute" / "structure-review" / "metadata" / "authority.sqlite3"
        ).is_file()
    )
    if not candidates:
        raise VaspSubmissionBootstrapError("vasp_submission_project_authority_missing")

    matches: list[VaspNebContinuationPreparationReceipt] = []
    failures: list[str] = []
    for project_root in candidates:
        try:
            store = structure_review_factory.build_structure_review_store(
                review_settings,
                review_identity,
                project_root=project_root,
            )
            approval = _resolve_neb_continuation_approval(store, approval_ref)
            authorization, remote_namespace = _resolve_neb_continuation_authorization(
                authorization_ticket_path=authorization_ticket_path,
                ticket_root=ticket_root,
                settings=settings,
                project_root=project_root,
                approval=approval,
            )
            resolved = _build_neb_continuation_resolved_submission(
                source=source,
                approval=approval,
                authorization=authorization,
                remote_namespace=remote_namespace,
                settings=settings,
            )
            receipt = VaspNebContinuationSubmissionPreparer(store=store).prepare(
                approval_ref=approval_ref,
                resolved_submission=resolved,
            )
            issued_locator = _canonical_source_locator(receipt.submission_locator)
            _require_within(issued_locator, project_root, "VASP continuation submission locator")
            if issued_locator != source:
                raise VaspNebContinuationSubmissionError(
                    "continuation_submission_locator_binding_mismatch"
                )
            matches.append(receipt)
        except (VaspNebContinuationSubmissionError, VaspSubmissionBootstrapError) as exc:
            failures.append(str(exc))
        except (
            EvidenceInvalidError,
            EvidenceNotFoundError,
            EvidenceUntrustedError,
            OSError,
            ValueError,
        ):
            failures.append("continuation_submission_project_authority_invalid")
    if len(matches) > 1:
        raise VaspSubmissionBootstrapError("vasp_submission_project_authority_ambiguous")
    if matches:
        return matches[0]
    blocker = failures[0] if failures else "continuation_submission_project_authority_missing"
    raise VaspSubmissionBootstrapError(f"vasp_neb_continuation_preparation_blocked:{blocker}")


def issue_vasp_neb_continuation_submission(
    *,
    submission_locator: str,
    preparation_ref: DomainRef,
) -> VaspNebContinuationSubmissionReceipt:
    """Issue a local canonical-submit reference from one signed preparation."""

    if preparation_ref.ref_type != "vasp_neb_continuation_submission_preparation":
        raise VaspSubmissionBootstrapError("vasp_neb_continuation_preparation_ref_invalid")
    source = _canonical_source_locator(submission_locator)
    review_settings, review_identity = _load_structure_review_runtime()
    candidates = tuple(
        candidate
        for candidate in (source, *source.parents)
        if (
            candidate / ".chem-compute" / "structure-review" / "metadata" / "authority.sqlite3"
        ).is_file()
    )
    if not candidates:
        raise VaspSubmissionBootstrapError("vasp_submission_project_authority_missing")
    matches: list[VaspNebContinuationSubmissionReceipt] = []
    failures: list[str] = []
    for project_root in candidates:
        try:
            store = structure_review_factory.build_structure_review_store(
                review_settings,
                review_identity,
                project_root=project_root,
            )
            receipt = VaspNebContinuationSubmissionIssuer(store=store).issue(preparation_ref)
            issued_locator = _canonical_source_locator(receipt.submission_locator)
            _require_within(issued_locator, project_root, "VASP continuation submission locator")
            if issued_locator != source:
                raise VaspNebContinuationSubmissionError(
                    "continuation_submission_locator_binding_mismatch"
                )
            matches.append(receipt)
        except VaspNebContinuationSubmissionError as exc:
            failures.append(str(exc))
        except (
            EvidenceInvalidError,
            EvidenceNotFoundError,
            EvidenceUntrustedError,
            OSError,
            ValueError,
        ):
            failures.append("continuation_submission_project_authority_invalid")
    if len(matches) > 1:
        raise VaspSubmissionBootstrapError("vasp_submission_project_authority_ambiguous")
    if matches:
        return matches[0]
    blocker = failures[0] if failures else "continuation_submission_project_authority_missing"
    raise VaspSubmissionBootstrapError(f"vasp_neb_continuation_submission_blocked:{blocker}")


def _resolve_neb_continuation_approval(
    store: object,
    approval_ref: DomainRef,
) -> VaspNebExecutionInputApprovalV1:
    try:
        evidence = store.resolve(  # type: ignore[attr-defined]
            approval_ref,
            "vasp_neb_execution_input_approval",
            _EVIDENCE_SCHEMA_VERSION,
        )
        approval = VaspNebExecutionInputApprovalV1.model_validate(
            evidence.content.model_dump(mode="python")
        )
    except Exception as exc:
        raise VaspSubmissionBootstrapError("vasp_neb_continuation_approval_invalid") from exc
    if approval.ref() != approval_ref:
        raise VaspSubmissionBootstrapError("vasp_neb_continuation_approval_ref_mismatch")
    return approval


def _resolve_neb_continuation_authorization(
    *,
    authorization_ticket_path: str,
    ticket_root: str | None,
    settings: VaspSubmissionRuntimeSettings,
    project_root: Path,
    approval: VaspNebExecutionInputApprovalV1,
) -> tuple[ComputeAuthorization, str]:
    arguments: dict[str, object] = {"ticket_path": authorization_ticket_path}
    if ticket_root:
        arguments["ticket_root"] = ticket_root
    try:
        _ticket_path, _root, _policy_id, ticket = resolve_bound_ticket(arguments)
    except Exception as exc:
        raise VaspSubmissionBootstrapError("vasp_neb_continuation_ticket_root_invalid") from exc
    if not isinstance(ticket, Mapping):
        raise VaspSubmissionBootstrapError("vasp_neb_continuation_ticket_invalid")
    if ticket.get("schema_version") != _REAL_COMPUTE_AUTHORIZATION_SCHEMA_VERSION:
        raise VaspSubmissionBootstrapError("vasp_neb_continuation_ticket_schema_invalid")
    if str(ticket.get("status") or "") != "authorized":
        raise VaspSubmissionBootstrapError("vasp_neb_continuation_ticket_not_authorized")

    now = datetime.now(UTC)
    created_at = _ticket_timestamp(ticket, "created_at")
    expires_at = _ticket_timestamp(ticket, "expires_at")
    if created_at > now:
        raise VaspSubmissionBootstrapError("vasp_neb_continuation_ticket_not_yet_valid")
    if expires_at <= now:
        raise VaspSubmissionBootstrapError("vasp_neb_continuation_ticket_expired")
    if _ticket_required_text(ticket, "source_commit") != settings.source_commit:
        raise VaspSubmissionBootstrapError("vasp_neb_continuation_ticket_source_mismatch")
    if _ticket_required_text(ticket, "input_manifest_sha256").lower() != (
        approval.expected_manifest.content_sha256
    ):
        raise VaspSubmissionBootstrapError("vasp_neb_continuation_ticket_manifest_mismatch")
    try:
        ticket_project_root = Path(_ticket_required_text(ticket, "project_root")).resolve(
            strict=True
        )
    except (OSError, RuntimeError, ValueError) as exc:
        raise VaspSubmissionBootstrapError("vasp_neb_continuation_ticket_project_invalid") from exc
    if ticket_project_root != project_root.resolve(strict=True):
        raise VaspSubmissionBootstrapError("vasp_neb_continuation_ticket_project_mismatch")

    target = _ticket_required_text(ticket, "target")
    runner_profile = _ticket_required_text(ticket, "runner_profile")
    if target != settings.transport_profile.ssh_target:
        raise VaspSubmissionBootstrapError("vasp_neb_continuation_ticket_target_mismatch")
    if runner_profile != settings.transport_profile.profile_id:
        raise VaspSubmissionBootstrapError("vasp_neb_continuation_ticket_runner_mismatch")
    allowed_actions = _ticket_text_list(ticket, "allowed_actions")
    if not {"run.stage", "run.submit"}.issubset(allowed_actions):
        raise VaspSubmissionBootstrapError("vasp_neb_continuation_ticket_action_not_allowed")
    allowed_commands = _ticket_text_list(ticket, "allowed_commands")
    if "sbatch submit.sh" not in {" ".join(value.split()) for value in allowed_commands}:
        raise VaspSubmissionBootstrapError("vasp_neb_continuation_ticket_command_not_allowed")

    remote_namespace = _ticket_remote_namespace(
        _ticket_required_text(ticket, "remote_workdir"),
        settings.transport_profile.remote_root,
    )
    authorization_id = _ticket_required_text(ticket, "authorization_id")
    approval_decision_ref = _ticket_required_text(ticket, "approval_decision_ref")
    max_nodes = _ticket_positive_int(ticket, "max_nodes")
    max_cpus = _ticket_positive_int(ticket, "max_cpus")
    max_storage_gb = _ticket_max_remote_storage_gb(ticket)
    authorization = ComputeAuthorization(
        authorization_id=authorization_id,
        operator=_ticket_required_text(ticket, "operator"),
        purpose=_ticket_required_text(ticket, "purpose"),
        allowed_plugins=["vasp.default"],
        allowed_runner_profiles=[runner_profile],
        max_walltime_minutes=_ticket_walltime_minutes(ticket),
        expires_at=expires_at,
        allowed_commands=["sbatch submit.sh"],
        max_nodes=max_nodes,
        max_cpus=max_cpus,
        max_gpus=0,
        max_storage_gb=max_storage_gb,
        stop_conditions=_ticket_stop_conditions(ticket),
        authorization_ticket_ref=authorization_id,
        approval_decision_ref=approval_decision_ref,
        side_effect_level="P5",
        allowed_actions=sorted(allowed_actions),
        target_environment=target,
    )
    return authorization, remote_namespace


def _build_neb_continuation_resolved_submission(
    *,
    source: Path,
    approval: VaspNebExecutionInputApprovalV1,
    authorization: ComputeAuthorization,
    remote_namespace: str,
    settings: VaspSubmissionRuntimeSettings,
) -> VaspResolvedSubmission:
    manifest = approval.expected_manifest
    source_ref = approval.input_evidence.input_set_ref
    identity_seed = _json_sha256(
        {
            "approval_sha256": approval.content_sha256,
            "authorization_id": authorization.authorization_id,
            "remote_namespace": remote_namespace,
        }
    )
    task_key = f"neb-continuation.{identity_seed[:24]}"
    requirement = ProductionIsolationRequirementV1(
        verifier_ref=settings.production_isolation_verifier_ref,
        authority_ref=settings.production_isolation_authority_ref,
        enforcement_profile_ref=(
            settings.production_isolation_trust_profile.enforcement_profile_ref
        ),
        service_identity=(
            "vasp-submission-service:" + settings.production_isolation_trust_profile.key_id
        ),
        caller_identity="mcp-continuation-authority:" + authorization.authorization_id,
        scheduler_identity="slurm-runner:" + settings.transport_profile.profile_id,
    )
    execution_package = ExecutionPackage(
        execution_package_id="vasp-neb-continuation-execution." + identity_seed,
        mission_ref=DomainRef(
            ref_id="vasp-neb-continuation-mission." + identity_seed,
            ref_type="mission",
        ),
        task_graph_ref=DomainRef(
            ref_id="vasp-neb-continuation-task-graph." + identity_seed,
            ref_type="task_graph",
        ),
        node_ref=approval.task_ref,
        capability_ref=DomainRef(
            ref_id="capability.vasp.submission_control_v3",
            ref_type="capability",
        ),
        engine_or_provider_ref=DomainRef(
            ref_id="vasp.default",
            ref_type="engine_plugin",
        ),
        authorization_ticket_ref=authorization.ref(),
        materialized_input_refs=[source_ref],
        runner_profile_ref=settings.transport_profile.profile_id,
        command_or_submission_descriptor="sbatch submit.sh",
        expected_artifact_roles=[ArtifactRole.LOG],
        collect_policy="collect_vasp_neb_outputs",
        failure_policy="fail_closed",
    )
    input_bundle = MaterializedInputBundle(
        task_id=task_key,
        workdir=source,
        file_manifest=[
            MaterializedInputFile(
                relative_path=binding.label,
                role="vasp_neb_continuation_input",
                description="Signed NEB continuation input.",
                write_mode="already_materialized",
            )
            for binding in manifest.files
        ],
    )
    return VaspResolvedSubmission(
        request_locator=str(source),
        request_ref=source_ref,
        source_locator=source,
        source_ref=source_ref,
        campaign_id="neb-continuation." + identity_seed[:24],
        task_key=task_key,
        purpose=authorization.purpose,
        task_family="neb",
        neb_input_approval=approval,
        expected_local_manifest=manifest,
        authorization=authorization,
        runner_profile_ref=settings.transport_profile.profile_id,
        ticket_runner_profile_ref=settings.transport_profile.profile_id,
        remote_namespace=remote_namespace,
        fencing_token=1,
        highest_fencing_token=1,
        parent_ready=True,
        active_duplicate=False,
        requested_cpus=authorization.max_cpus,
        budget_cpus=authorization.max_cpus,
        authority_fresh=True,
        runtime_fresh=True,
        profile_fresh=True,
        production_isolation_requirement=requirement,
        execution_package=execution_package,
        input_bundle=input_bundle,
    )


def _ticket_required_text(ticket: Mapping[str, object], field: str) -> str:
    value = str(ticket.get(field) or "").strip()
    if not value:
        raise VaspSubmissionBootstrapError(f"vasp_neb_continuation_ticket_{field}_missing")
    return value


def _ticket_text_list(ticket: Mapping[str, object], field: str) -> set[str]:
    values = ticket.get(field)
    if not isinstance(values, list) or not values:
        raise VaspSubmissionBootstrapError(f"vasp_neb_continuation_ticket_{field}_missing")
    return {str(value).strip() for value in values if str(value).strip()}


def _ticket_timestamp(ticket: Mapping[str, object], field: str) -> datetime:
    value = _ticket_required_text(ticket, field)
    try:
        return _utc(datetime.fromisoformat(value.replace("Z", "+00:00")))
    except ValueError as exc:
        raise VaspSubmissionBootstrapError(f"vasp_neb_continuation_ticket_{field}_invalid") from exc


def _ticket_positive_int(ticket: Mapping[str, object], field: str) -> int:
    try:
        value = int(ticket.get(field))
    except (TypeError, ValueError) as exc:
        raise VaspSubmissionBootstrapError(f"vasp_neb_continuation_ticket_{field}_invalid") from exc
    if value < 1:
        raise VaspSubmissionBootstrapError(f"vasp_neb_continuation_ticket_{field}_invalid")
    return value


def _ticket_walltime_minutes(ticket: Mapping[str, object]) -> int:
    budget = _ticket_required_text(ticket, "walltime_budget")
    match = re.search(r"(?:^|\s)max_walltime=(\d{2}):(\d{2}):(\d{2})(?:;|\s|$)", budget)
    if match is None:
        raise VaspSubmissionBootstrapError("vasp_neb_continuation_ticket_walltime_invalid")
    hours, minutes, seconds = (int(value) for value in match.groups())
    total_seconds = hours * 3600 + minutes * 60 + seconds
    if total_seconds < 1:
        raise VaspSubmissionBootstrapError("vasp_neb_continuation_ticket_walltime_invalid")
    return max(1, (total_seconds + 59) // 60)


def _ticket_max_remote_storage_gb(ticket: Mapping[str, object]) -> float:
    budget = _ticket_required_text(ticket, "resource_budget")
    match = re.search(r"(?:^|\s)max_remote_storage=(\d+)(?:\s|$)", budget)
    if match is None or int(match.group(1)) < 1:
        raise VaspSubmissionBootstrapError("vasp_neb_continuation_ticket_storage_invalid")
    return int(match.group(1)) / (1024**3)


def _ticket_stop_conditions(ticket: Mapping[str, object]) -> list[str]:
    values = ticket.get("stop_conditions")
    if isinstance(values, list):
        result = [str(value).strip() for value in values if str(value).strip()]
        if result:
            return result
    return [_ticket_required_text(ticket, "stop_condition")]


def _ticket_remote_namespace(remote_workdir: str, remote_root: str) -> str:
    workdir = PurePosixPath(remote_workdir)
    root = PurePosixPath(remote_root)
    if (
        not workdir.is_absolute()
        or not root.is_absolute()
        or "\\" in remote_workdir
        or "\\" in remote_root
    ):
        raise VaspSubmissionBootstrapError("vasp_neb_continuation_ticket_remote_path_invalid")
    try:
        relative = workdir.relative_to(root)
    except ValueError as exc:
        raise VaspSubmissionBootstrapError(
            "vasp_neb_continuation_ticket_remote_path_mismatch"
        ) from exc
    if not relative.parts or any(part in {"", ".", ".."} for part in relative.parts):
        raise VaspSubmissionBootstrapError("vasp_neb_continuation_ticket_remote_path_invalid")
    return relative.as_posix()
