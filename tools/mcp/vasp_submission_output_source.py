"""Verified VASP submission output source reconstruction."""
from __future__ import annotations

from datetime import UTC
from pathlib import Path, PurePosixPath

from chem_compute_core.durable_state import durable_state_payload_sha256
from chem_compute_vasp.submission_service import (
    VaspSubmissionEvidence,
    VaspSubmissionLocatorRequest,
    read_vasp_submission_result,
)

from chem_compute_core import SubmissionInputManifest
from chem_compute_ops import SqliteDurableStateStore, SshSlurmRunner

try:
    from .servers.authorization import (
        assert_no_reparse_path,
        assert_outside_runtime_roots,
        configured_authorization_context,
    )
except ImportError:  # Installed MCP imports from its runtime root.
    from servers.authorization import (
        assert_no_reparse_path,
        assert_outside_runtime_roots,
        configured_authorization_context,
    )
try:
    from tools.mcp.vasp_submission_output_models import (
        NoOutputTransport,
        VaspSubmissionBootstrapError,
        VaspSubmissionOutputSource,
    )
except ModuleNotFoundError:  # Standalone runtime directory without a package root.
    from vasp_submission_output_models import (
        NoOutputTransport,
        VaspSubmissionBootstrapError,
        VaspSubmissionOutputSource,
    )


def _build_vasp_submission_output_source(
    request: VaspSubmissionLocatorRequest,
    *,
    writable: bool = False,
    materialized_only: bool = False,
    load_runtime,
    resolve_authority,
    select_runtime,
    validate_history,
    executor_factory,
) -> VaspSubmissionOutputSource:
    """Recover original signed acceptance through explicit bootstrap ports.

    Every call owns its configuration, authority and runtime selection. No
    factory module or dependency is retained between calls.
    """
    if materialized_only and writable:
        raise VaspSubmissionBootstrapError("vasp_materialized_source_write_forbidden")
    request = VaspSubmissionLocatorRequest.model_validate_json(request.model_dump_json())
    document, review_settings, identity = load_runtime(materialized_only=materialized_only)
    settings = document.settings
    authority = resolve_authority(
        request, review_settings=review_settings, review_identity=identity
    )
    database = authority.project_root / ".chem-compute" / "vasp-submission" / "state.sqlite3"
    # Execution requires the configured external evidence scope even for bytes
    # that remain in memory. No recovery may redirect into source/install roots.
    output_context = configured_authorization_context(
        {"project_root": str(authority.project_root)}, create_directories=False
    )
    assert_outside_runtime_roots(database)
    assert_no_reparse_path(authority.project_root, database)
    readonly = SqliteDurableStateStore(database_path=database, read_only=True)
    submission = read_vasp_submission_result(
        state_store=readonly, request=request, resolved=authority.resolved
    )
    evidence_ref = authority.store.read_vasp_submission_evidence_ref(
        request_locator=submission.request.submission_locator,
        request_ref=submission.request.submission_ref,
        resolved_submission_ref=authority.resolved_ref,
    )
    if evidence_ref is None or evidence_ref.ref_id != submission.evidence_ref:
        raise VaspSubmissionBootstrapError("vasp_submission_original_evidence_missing")
    envelope = authority.store.resolve(
        evidence_ref, "vasp_submission_evidence", "1.0.0"
    )
    evidence = VaspSubmissionEvidence.model_validate(envelope.content.model_dump(mode="python"))
    if (
        evidence.request_ref != submission.request.submission_ref
        or evidence.gate != submission.gate
        or evidence.runner_result != submission.runner_result
        or evidence.scheduler_job_id != submission.scheduler_job_id
        or evidence.saga.campaign_id != submission.saga.campaign_id
        or evidence.saga.task_key != submission.saga.task_key
        or evidence.saga.state.value != "job_bound"
        or any(
            getattr(evidence.saga, name) != getattr(submission.saga, name)
            for name in (
                "gate_decision_sha256",
                "staged_manifest_sha256",
                "authorization_ref",
                "runner_profile_ref",
                "scheduler_job_id",
            )
        )
    ):
        raise VaspSubmissionBootstrapError("vasp_submission_original_evidence_mismatch")
    historical_time = None
    if materialized_only:
        # Only the original verified signed evidence may supply this clock.
        # Store read receipts and current project/evidence scope remain current.
        historical_time = evidence.recorded_at
        if historical_time.astimezone(UTC) < evidence.gate.request.requested_at.astimezone(UTC):
            raise VaspSubmissionBootstrapError("vasp_materialized_source_time_before_submission")
        validate_history(
            settings, review_settings=review_settings, recorded_at=historical_time
        )
    selection = dict(
        checked_request=submission.request,
        settings=settings,
        authority=authority,
        review_identity=identity,
        materialized_only=materialized_only,
    )
    if materialized_only:
        selection["now"] = historical_time
    select_runtime(**selection)
    runner = SshSlurmRunner(
        transport_profile=settings.transport_profile,
        executor=(
            NoOutputTransport(settings.transport_profile)
            if materialized_only
            else executor_factory(settings.transport_profile)
        ),
        state_store=readonly,
        state_namespace="vasp_submission",
    )
    native = submission.runner_result
    assert native is not None and native.run_handle is not None
    binding = native.run_handle.remote_execution_binding
    resolved = authority.resolved
    local = resolved.expected_local_manifest
    expected_staged = SubmissionInputManifest.issue(
        namespace=resolved.remote_namespace,
        files=local.files,
        structure_sha256=local.structure_sha256,
        script_sha256=local.script_sha256,
        restart_sha256=local.restart_sha256,
    )
    gate = submission.gate
    if (
        binding is None
        or gate is None
        or gate.request.expected_local_manifest != resolved.expected_local_manifest
        or gate.request.expected_staged_manifest != expected_staged
        or gate.request.authorization_ref != resolved.authorization.authorization_id
        or gate.request.runner_profile_ref != resolved.runner_profile_ref
        or binding.namespace != resolved.remote_namespace
        or binding.remote_workdir
        != str(PurePosixPath(settings.transport_profile.remote_root) / resolved.remote_namespace)
        or binding.staged_manifest_sha256 != expected_staged.content_sha256
        or binding.staged_ref != gate.request.expected_staged_ref
        or binding.staged_readback_receipt_id != gate.request.staged_readback.receipt_id
        or gate.request.final_input_approval != resolved.final_input_approval
    ):
        raise VaspSubmissionBootstrapError("vasp_submission_original_source_binding_mismatch")
    if runner.read_submission(native.run_handle) != native:
        raise VaspSubmissionBootstrapError("vasp_submission_original_runner_mismatch")
    source_sha256 = durable_state_payload_sha256(
        {
            "runtime": document.model_dump(mode="json"),
            "resolved_ref": authority.resolved_ref.model_dump(mode="json"),
            "resolved": authority.resolved.model_dump(mode="json"),
            "submission": submission.model_dump(mode="json"),
            "evidence_ref": evidence_ref.model_dump(mode="json"),
            "evidence": evidence.model_dump(mode="json"),
        }
    )
    if writable:
        # Only after every original source has been checked in read-only mode.
        runner = SshSlurmRunner(
            transport_profile=settings.transport_profile,
            executor=runner.executor,
            state_store=SqliteDurableStateStore(database_path=database, initialize=False),
            state_namespace="vasp_submission",
        )
        if runner.read_submission(native.run_handle) != native:
            raise VaspSubmissionBootstrapError("vasp_submission_original_runner_mismatch")
    return VaspSubmissionOutputSource(
        submission=submission,
        authorization=authority.resolved.authorization.model_copy(deep=True),
        runner=runner,
        source_sha256=source_sha256,
        project_root=authority.project_root,
        state_database=database,
        evidence_root=Path(output_context["evidence_root"]),
    )
