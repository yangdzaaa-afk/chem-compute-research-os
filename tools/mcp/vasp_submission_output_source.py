"""Verified VASP submission output source reconstruction."""
# ruff: noqa: F821 -- runtime symbols are resolved from the loaded factory.
from __future__ import annotations

import os
from pathlib import Path, PurePosixPath

from chem_compute_core.durable_state import durable_state_payload_sha256
from chem_compute_vasp.submission_service import read_vasp_submission_result

try:
    import vasp_submission_factory as _implementation
except ImportError:  # Source-package tests import the factory through tools.mcp.
    from tools.mcp import vasp_submission_factory as _implementation
try:
    from servers.authorization import (
        assert_outside_runtime_roots,
        configured_authorization_context,
    )
except ImportError:  # Source-package tests import the server package through tools.mcp.
    from tools.mcp.servers.authorization import (
        assert_outside_runtime_roots,
        configured_authorization_context,
    )

_FACTORY_SYMBOLS = (
    "CONFIG_PATH_ENV",
    "DEFAULT_CONFIG_PATH",
    "OpenSshRemoteCommandExecutor",
    "Path",
    "PurePosixPath",
    "SqliteDurableStateStore",
    "SshSlurmRunner",
    "VaspSubmissionBootstrapError",
    "VaspSubmissionEvidence",
    "VaspSubmissionLocatorRequest",
    "VaspSubmissionOutputSource",
    "_EVIDENCE_SCHEMA_VERSION",
    "_NoOutputTransport",
    "_catalog_authority_store",
    "_load_structure_review_runtime",
    "_load_structure_review_runtime_for_read",
    "_resolve_project_submission_authority",
    "_select_project_submission_runtime",
    "_staged_manifest",
    "_utc",
    "_validate_installed_runtime",
    "_validate_materialized_runtime",
    "assert_no_reparse_path",
    "assert_outside_runtime_roots",
    "configured_authorization_context",
    "durable_state_payload_sha256",
    "load_signed_runtime_config",
    "read_vasp_submission_result",
)


def _bind_factory_namespace(factory_module):
    """Use the factory module that owns the active compatibility entry point.

    Source tests and the portable loader can import the factory under different
    module names. Binding at call time keeps monkeypatches and class identity in
    the selected factory namespace instead of copying one import-time snapshot.
    """

    global _implementation
    _implementation = factory_module
    for name in _FACTORY_SYMBOLS:
        if hasattr(factory_module, name):
            globals()[name] = getattr(factory_module, name)


_bind_factory_namespace(_implementation)

def build_vasp_submission_output_source(
    request: VaspSubmissionLocatorRequest, *, writable: bool = False
) -> VaspSubmissionOutputSource:
    """Recover signed original acceptance; never construct staging/S3 or submit.

    A writable store is only for an explicit first collection. Historical source
    recovery and byte reads use SQLite mode=ro, including their constructors.
    Current runtime/profile validity remains required; no authority is renewed.
    """
    return _build_vasp_submission_output_source(request, writable=writable)


def build_vasp_materialized_output_source(
    request: VaspSubmissionLocatorRequest,
) -> VaspSubmissionOutputSource:
    """Recover retained signed history for local parsing, with transport disabled.

    Original signed configuration and identity must still be available. This
    reader cannot renew execution authority or reconstruct a lost configuration.
    """
    return _build_vasp_submission_output_source(request, materialized_only=True)


def _build_vasp_submission_output_source(
    request: VaspSubmissionLocatorRequest,
    *,
    writable: bool = False,
    materialized_only: bool = False,
) -> VaspSubmissionOutputSource:
    if materialized_only and writable:
        raise VaspSubmissionBootstrapError("vasp_materialized_source_write_forbidden")
    request = VaspSubmissionLocatorRequest.model_validate_json(request.model_dump_json())
    review_settings, identity = (
        _load_structure_review_runtime_for_read()
        if materialized_only
        else _load_structure_review_runtime()
    )
    document = load_signed_runtime_config(
        Path(os.environ.get(CONFIG_PATH_ENV, str(DEFAULT_CONFIG_PATH))), identity
    )
    settings = document.settings
    if not materialized_only:
        _validate_installed_runtime(settings, review_settings=review_settings)
    authority = _resolve_project_submission_authority(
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
        evidence_ref, "vasp_submission_evidence", _EVIDENCE_SCHEMA_VERSION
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
        if _utc(historical_time) < _utc(evidence.gate.request.requested_at):
            raise VaspSubmissionBootstrapError("vasp_materialized_source_time_before_submission")
        _validate_materialized_runtime(
            settings, review_settings=review_settings, recorded_at=historical_time
        )
    selection = dict(
        checked_request=submission.request,
        settings=settings,
        authority=authority,
        review_identity=identity,
        catalog_authority=None if materialized_only else _catalog_authority_store(settings),
        verify_catalog_authority=not materialized_only,
    )
    if materialized_only:
        selection["now"] = historical_time
    _select_project_submission_runtime(**selection)
    runner = SshSlurmRunner(
        transport_profile=settings.transport_profile,
        executor=(
            _NoOutputTransport(settings.transport_profile)
            if materialized_only
            else OpenSshRemoteCommandExecutor(settings.transport_profile)
        ),
        state_store=readonly,
        state_namespace="vasp_submission",
    )
    native = submission.runner_result
    assert native is not None and native.run_handle is not None
    binding = native.run_handle.remote_execution_binding
    resolved = authority.resolved
    expected_staged = _staged_manifest(
        resolved.expected_local_manifest, namespace=resolved.remote_namespace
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

