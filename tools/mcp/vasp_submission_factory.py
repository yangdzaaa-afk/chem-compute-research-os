from __future__ import annotations

import os
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

from chem_compute_core.durable_state import durable_state_payload_sha256  # noqa: F401
from chem_compute_ops.structure_review_store import (
    Ed25519SigningIdentity,
)
from chem_compute_vasp.submission_service import (
    read_vasp_submission_result,  # noqa: F401
)

try:
    from tools.mcp.vasp_neb_submission_factory import (
        _build_neb_continuation_resolved_submission as _build_neb_continuation_resolved_submission,
    )
    from tools.mcp.vasp_neb_submission_factory import (
        _resolve_neb_continuation_approval as _resolve_neb_continuation_approval,
    )
    from tools.mcp.vasp_neb_submission_factory import (
        _resolve_neb_continuation_authorization as _resolve_neb_continuation_authorization,
    )
    from tools.mcp.vasp_neb_submission_factory import (
        _ticket_max_remote_storage_gb as _ticket_max_remote_storage_gb,
    )
    from tools.mcp.vasp_neb_submission_factory import (
        _ticket_positive_int as _ticket_positive_int,
    )
    from tools.mcp.vasp_neb_submission_factory import (
        _ticket_remote_namespace as _ticket_remote_namespace,
    )
    from tools.mcp.vasp_neb_submission_factory import (
        _ticket_required_text as _ticket_required_text,
    )
    from tools.mcp.vasp_neb_submission_factory import (
        _ticket_stop_conditions as _ticket_stop_conditions,
    )
    from tools.mcp.vasp_neb_submission_factory import (
        _ticket_text_list as _ticket_text_list,
    )
    from tools.mcp.vasp_neb_submission_factory import (
        _ticket_timestamp as _ticket_timestamp,
    )
    from tools.mcp.vasp_neb_submission_factory import (
        _ticket_walltime_minutes as _ticket_walltime_minutes,
    )
    from tools.mcp.vasp_neb_submission_factory import (
        issue_vasp_neb_continuation_submission as issue_vasp_neb_continuation_submission,
    )
    from tools.mcp.vasp_neb_submission_factory import (
        prepare_vasp_neb_continuation_submission as prepare_vasp_neb_continuation_submission,
    )
    from tools.mcp.vasp_submission_runtime_bootstrap import (
        _catalog_authority_store as _catalog_authority_store,
    )
    from tools.mcp.vasp_submission_runtime_bootstrap import (
        _load_object_store_secret_resolver as _load_object_store_secret_resolver,
    )
    from tools.mcp.vasp_submission_runtime_bootstrap import (
        _load_production_identity as _load_production_identity,
    )
    from tools.mcp.vasp_submission_runtime_bootstrap import (
        _load_structure_review_runtime as _load_structure_review_runtime,
    )
    from tools.mcp.vasp_submission_runtime_bootstrap import (
        _load_structure_review_runtime_for_read as _load_structure_review_runtime_for_read,
    )
    from tools.mcp.vasp_submission_runtime_bootstrap import (
        _ProjectSubmissionAuthority as _ProjectSubmissionAuthority,
    )
    from tools.mcp.vasp_submission_runtime_bootstrap import (
        _request_object_store_namespace_policy as _request_object_store_namespace_policy,
    )
    from tools.mcp.vasp_submission_runtime_bootstrap import (
        _resolve_project_submission_authority as _resolve_project_submission_authority,
    )
    from tools.mcp.vasp_submission_runtime_bootstrap import (
        _SignedStoreVaspSubmissionEvidenceWriter as _SignedStoreVaspSubmissionEvidenceWriter,
    )
    from tools.mcp.vasp_submission_runtime_bootstrap import (
        _SignedStoreVaspSubmissionResolver as _SignedStoreVaspSubmissionResolver,
    )
    from tools.mcp.vasp_submission_runtime_bootstrap import (
        _staged_manifest as _staged_manifest,
    )
    from tools.mcp.vasp_submission_runtime_bootstrap import (
        _validate_installed_runtime as _validate_installed_runtime,
    )
    from tools.mcp.vasp_submission_runtime_bootstrap import (
        _validate_materialized_runtime as _validate_materialized_runtime,
    )
    from tools.mcp.vasp_submission_runtime_bootstrap import (
        _validate_submission_bindings as _validate_submission_bindings,
    )
    from tools.mcp.vasp_submission_runtime_config import (
        _RUNTIME_PROFILE_CATALOG_INITIALIZATION_LOCK as _RUNTIME_PROFILE_CATALOG_INITIALIZATION_LOCK,
    )
    from tools.mcp.vasp_submission_runtime_config import (
        _RUNTIME_PROFILE_CATALOG_LOCK_TIMEOUT_SECONDS as _RUNTIME_PROFILE_CATALOG_LOCK_TIMEOUT_SECONDS,
    )
    from tools.mcp.vasp_submission_runtime_config import (
        _advance_runtime_profile_catalog_authority as _advance_runtime_profile_catalog_authority,
    )
    from tools.mcp.vasp_submission_runtime_config import (
        _canonical_source_locator as _canonical_source_locator,
    )
    from tools.mcp.vasp_submission_runtime_config import (
        _ensure_runtime_profile_catalog_lock_file as _ensure_runtime_profile_catalog_lock_file,
    )
    from tools.mcp.vasp_submission_runtime_config import (
        _partition_head_matches as _partition_head_matches,
    )
    from tools.mcp.vasp_submission_runtime_config import (
        _runtime_profile_catalog_lock as _runtime_profile_catalog_lock,
    )
    from tools.mcp.vasp_submission_runtime_config import (
        _runtime_profile_catalog_partition_key as _runtime_profile_catalog_partition_key,
    )
    from tools.mcp.vasp_submission_runtime_config import (
        _runtime_profile_catalog_path as _runtime_profile_catalog_path,
    )
    from tools.mcp.vasp_submission_runtime_config import (
        _runtime_profile_index_path as _runtime_profile_index_path,
    )
    from tools.mcp.vasp_submission_runtime_config import (
        _verify_runtime_profile_catalog_authority as _verify_runtime_profile_catalog_authority,
    )
    from tools.mcp.vasp_submission_runtime_config import (
        _verify_runtime_profile_catalog_identity as _verify_runtime_profile_catalog_identity,
    )
    from tools.mcp.vasp_submission_runtime_config import (
        append_signed_runtime_profile as append_signed_runtime_profile,
    )
    from tools.mcp.vasp_submission_runtime_config import (
        issue_protected_s3_service_credentials as issue_protected_s3_service_credentials,
    )
    from tools.mcp.vasp_submission_runtime_config import (
        issue_signed_runtime_config as issue_signed_runtime_config,
    )
    from tools.mcp.vasp_submission_runtime_config import (
        issue_signed_runtime_profile_index as issue_signed_runtime_profile_index,
    )
    from tools.mcp.vasp_submission_runtime_config import (
        issue_signed_runtime_profile_record as issue_signed_runtime_profile_record,
    )
    from tools.mcp.vasp_submission_runtime_config import (
        load_protected_s3_service_credentials as load_protected_s3_service_credentials,
    )
    from tools.mcp.vasp_submission_runtime_config import (
        load_signed_runtime_config as load_signed_runtime_config,
    )
    from tools.mcp.vasp_submission_runtime_config import (
        load_signed_runtime_profile_catalog as load_signed_runtime_profile_catalog,
    )
    from tools.mcp.vasp_submission_runtime_config import (
        load_signed_runtime_profile_index as load_signed_runtime_profile_index,
    )
    from tools.mcp.vasp_submission_runtime_config import (
        select_vasp_submission_runtime_profile as select_vasp_submission_runtime_profile,
    )
    from tools.mcp.vasp_submission_runtime_config import (
        write_protected_s3_service_credentials as write_protected_s3_service_credentials,
    )
    from tools.mcp.vasp_submission_runtime_config import (
        write_signed_runtime_config as write_signed_runtime_config,
    )
    from tools.mcp.vasp_submission_runtime_config import (
        write_signed_runtime_profile_index as write_signed_runtime_profile_index,
    )
    from tools.mcp.vasp_submission_runtime_models import (
        _CATALOG_AUTHORITY_ID as _CATALOG_AUTHORITY_ID,
    )
    from tools.mcp.vasp_submission_runtime_models import (
        _CREDENTIAL_RECORD_VERSION as _CREDENTIAL_RECORD_VERSION,
    )
    from tools.mcp.vasp_submission_runtime_models import (
        _DEFAULT_INSTALLATION_ROOT as _DEFAULT_INSTALLATION_ROOT,
    )
    from tools.mcp.vasp_submission_runtime_models import (
        _EVIDENCE_SCHEMA_VERSION as _EVIDENCE_SCHEMA_VERSION,
    )
    from tools.mcp.vasp_submission_runtime_models import (
        _REAL_COMPUTE_AUTHORIZATION_SCHEMA_VERSION as _REAL_COMPUTE_AUTHORIZATION_SCHEMA_VERSION,
    )
    from tools.mcp.vasp_submission_runtime_models import (
        _RUNTIME_PROFILE_INDEX_VERSION as _RUNTIME_PROFILE_INDEX_VERSION,
    )
    from tools.mcp.vasp_submission_runtime_models import (
        _RUNTIME_PROFILE_RECORD_VERSION as _RUNTIME_PROFILE_RECORD_VERSION,
    )
    from tools.mcp.vasp_submission_runtime_models import (
        _RUNTIME_PROFILE_SUBMISSION_REF_TYPES as _RUNTIME_PROFILE_SUBMISSION_REF_TYPES,
    )
    from tools.mcp.vasp_submission_runtime_models import (
        _RUNTIME_PROFILE_VERSION as _RUNTIME_PROFILE_VERSION,
    )
    from tools.mcp.vasp_submission_runtime_models import (
        _S3_SERVICE_POLICY_ACTIONS as _S3_SERVICE_POLICY_ACTIONS,
    )
    from tools.mcp.vasp_submission_runtime_models import (
        _SETTINGS_VERSION as _SETTINGS_VERSION,
    )
    from tools.mcp.vasp_submission_runtime_models import (
        _SHA256_PATTERN as _SHA256_PATTERN,
    )
    from tools.mcp.vasp_submission_runtime_models import (
        _SIGNED_CONFIG_VERSION as _SIGNED_CONFIG_VERSION,
    )
    from tools.mcp.vasp_submission_runtime_models import (
        CONFIG_PATH_ENV as CONFIG_PATH_ENV,
    )
    from tools.mcp.vasp_submission_runtime_models import (
        DEFAULT_CONFIG_PATH as DEFAULT_CONFIG_PATH,
    )
    from tools.mcp.vasp_submission_runtime_models import (
        RUNTIME_PROFILE_CATALOG_FILENAME as RUNTIME_PROFILE_CATALOG_FILENAME,
    )
    from tools.mcp.vasp_submission_runtime_models import (
        RUNTIME_PROFILE_INDEX_FILENAME as RUNTIME_PROFILE_INDEX_FILENAME,
    )
    from tools.mcp.vasp_submission_runtime_models import (
        ProtectedS3ServiceCredentialRecord as ProtectedS3ServiceCredentialRecord,
    )
    from tools.mcp.vasp_submission_runtime_models import (
        SignedVaspSubmissionRuntimeConfig as SignedVaspSubmissionRuntimeConfig,
    )
    from tools.mcp.vasp_submission_runtime_models import (
        SignedVaspSubmissionRuntimeProfileCatalog as SignedVaspSubmissionRuntimeProfileCatalog,
    )
    from tools.mcp.vasp_submission_runtime_models import (
        SignedVaspSubmissionRuntimeProfileIndex as SignedVaspSubmissionRuntimeProfileIndex,
    )
    from tools.mcp.vasp_submission_runtime_models import (
        SignedVaspSubmissionRuntimeProfileRecord as SignedVaspSubmissionRuntimeProfileRecord,
    )
    from tools.mcp.vasp_submission_runtime_models import (
        VaspSubmissionRuntimeProfile as VaspSubmissionRuntimeProfile,
    )
    from tools.mcp.vasp_submission_runtime_models import (
        VaspSubmissionRuntimeSettings as VaspSubmissionRuntimeSettings,
    )
    from tools.mcp.vasp_submission_runtime_models import (
        _authorization_sha256 as _authorization_sha256,
    )
    from tools.mcp.vasp_submission_runtime_models import (
        _canonical_json_bytes as _canonical_json_bytes,
    )
    from tools.mcp.vasp_submission_runtime_models import (
        _decode_base64 as _decode_base64,
    )
    from tools.mcp.vasp_submission_runtime_models import (
        _json_safe as _json_safe,
    )
    from tools.mcp.vasp_submission_runtime_models import (
        _json_sha256 as _json_sha256,
    )
    from tools.mcp.vasp_submission_runtime_models import (
        _path_comparison_key as _path_comparison_key,
    )
    from tools.mcp.vasp_submission_runtime_models import (
        _reject_reparse_components as _reject_reparse_components,
    )
    from tools.mcp.vasp_submission_runtime_models import (
        _require_within as _require_within,
    )
    from tools.mcp.vasp_submission_runtime_models import (
        _settings_bytes as _settings_bytes,
    )
    from tools.mcp.vasp_submission_runtime_models import (
        _utc as _utc,
    )
    from tools.mcp.vasp_submission_runtime_models import (
        _validate_credential_record_bindings as _validate_credential_record_bindings,
    )
    from tools.mcp.vasp_submission_runtime_models import (
        _validate_profile_collection as _validate_profile_collection,
    )
    from tools.mcp.vasp_submission_runtime_models import (
        _validate_remote_namespace as _validate_remote_namespace,
    )
    from tools.mcp.vasp_submission_runtime_models import (
        _validate_runtime_authority as _validate_runtime_authority,
    )
    from tools.mcp.vasp_submission_runtime_models import (
        _validate_runtime_paths as _validate_runtime_paths,
    )
    from tools.mcp.vasp_submission_runtime_models import (
        _validate_runtime_profile_catalog_candidate as _validate_runtime_profile_catalog_candidate,
    )
    from tools.mcp.vasp_submission_runtime_models import (
        _validate_runtime_profile_catalog_path as _validate_runtime_profile_catalog_path,
    )
    from tools.mcp.vasp_submission_runtime_models import (
        _validate_runtime_profile_index_candidate as _validate_runtime_profile_index_candidate,
    )
    from tools.mcp.vasp_submission_runtime_models import (
        _validate_runtime_profile_index_path as _validate_runtime_profile_index_path,
    )
except ModuleNotFoundError:  # Portable runtime without a repository package root.
    from vasp_neb_submission_factory import (
        _build_neb_continuation_resolved_submission as _build_neb_continuation_resolved_submission,
    )
    from vasp_neb_submission_factory import (
        _resolve_neb_continuation_approval as _resolve_neb_continuation_approval,
    )
    from vasp_neb_submission_factory import (
        _resolve_neb_continuation_authorization as _resolve_neb_continuation_authorization,
    )
    from vasp_neb_submission_factory import (
        _ticket_max_remote_storage_gb as _ticket_max_remote_storage_gb,
    )
    from vasp_neb_submission_factory import (
        _ticket_positive_int as _ticket_positive_int,
    )
    from vasp_neb_submission_factory import (
        _ticket_remote_namespace as _ticket_remote_namespace,
    )
    from vasp_neb_submission_factory import (
        _ticket_required_text as _ticket_required_text,
    )
    from vasp_neb_submission_factory import (
        _ticket_stop_conditions as _ticket_stop_conditions,
    )
    from vasp_neb_submission_factory import (
        _ticket_text_list as _ticket_text_list,
    )
    from vasp_neb_submission_factory import (
        _ticket_timestamp as _ticket_timestamp,
    )
    from vasp_neb_submission_factory import (
        _ticket_walltime_minutes as _ticket_walltime_minutes,
    )
    from vasp_neb_submission_factory import (
        issue_vasp_neb_continuation_submission as issue_vasp_neb_continuation_submission,
    )
    from vasp_neb_submission_factory import (
        prepare_vasp_neb_continuation_submission as prepare_vasp_neb_continuation_submission,
    )
    from vasp_submission_runtime_bootstrap import (
        _catalog_authority_store as _catalog_authority_store,
    )
    from vasp_submission_runtime_bootstrap import (
        _load_object_store_secret_resolver as _load_object_store_secret_resolver,
    )
    from vasp_submission_runtime_bootstrap import (
        _load_production_identity as _load_production_identity,
    )
    from vasp_submission_runtime_bootstrap import (
        _load_structure_review_runtime as _load_structure_review_runtime,
    )
    from vasp_submission_runtime_bootstrap import (
        _load_structure_review_runtime_for_read as _load_structure_review_runtime_for_read,
    )
    from vasp_submission_runtime_bootstrap import (
        _ProjectSubmissionAuthority as _ProjectSubmissionAuthority,
    )
    from vasp_submission_runtime_bootstrap import (
        _request_object_store_namespace_policy as _request_object_store_namespace_policy,
    )
    from vasp_submission_runtime_bootstrap import (
        _resolve_project_submission_authority as _resolve_project_submission_authority,
    )
    from vasp_submission_runtime_bootstrap import (
        _SignedStoreVaspSubmissionEvidenceWriter as _SignedStoreVaspSubmissionEvidenceWriter,
    )
    from vasp_submission_runtime_bootstrap import (
        _SignedStoreVaspSubmissionResolver as _SignedStoreVaspSubmissionResolver,
    )
    from vasp_submission_runtime_bootstrap import (
        _staged_manifest as _staged_manifest,
    )
    from vasp_submission_runtime_bootstrap import (
        _validate_installed_runtime as _validate_installed_runtime,
    )
    from vasp_submission_runtime_bootstrap import (
        _validate_materialized_runtime as _validate_materialized_runtime,
    )
    from vasp_submission_runtime_bootstrap import (
        _validate_submission_bindings as _validate_submission_bindings,
    )
    from vasp_submission_runtime_config import (
        _RUNTIME_PROFILE_CATALOG_INITIALIZATION_LOCK as _RUNTIME_PROFILE_CATALOG_INITIALIZATION_LOCK,
    )
    from vasp_submission_runtime_config import (
        _RUNTIME_PROFILE_CATALOG_LOCK_TIMEOUT_SECONDS as _RUNTIME_PROFILE_CATALOG_LOCK_TIMEOUT_SECONDS,
    )
    from vasp_submission_runtime_config import (
        _advance_runtime_profile_catalog_authority as _advance_runtime_profile_catalog_authority,
    )
    from vasp_submission_runtime_config import (
        _canonical_source_locator as _canonical_source_locator,
    )
    from vasp_submission_runtime_config import (
        _ensure_runtime_profile_catalog_lock_file as _ensure_runtime_profile_catalog_lock_file,
    )
    from vasp_submission_runtime_config import (
        _partition_head_matches as _partition_head_matches,
    )
    from vasp_submission_runtime_config import (
        _runtime_profile_catalog_lock as _runtime_profile_catalog_lock,
    )
    from vasp_submission_runtime_config import (
        _runtime_profile_catalog_partition_key as _runtime_profile_catalog_partition_key,
    )
    from vasp_submission_runtime_config import (
        _runtime_profile_catalog_path as _runtime_profile_catalog_path,
    )
    from vasp_submission_runtime_config import (
        _runtime_profile_index_path as _runtime_profile_index_path,
    )
    from vasp_submission_runtime_config import (
        _verify_runtime_profile_catalog_authority as _verify_runtime_profile_catalog_authority,
    )
    from vasp_submission_runtime_config import (
        _verify_runtime_profile_catalog_identity as _verify_runtime_profile_catalog_identity,
    )
    from vasp_submission_runtime_config import (
        append_signed_runtime_profile as append_signed_runtime_profile,
    )
    from vasp_submission_runtime_config import (
        issue_protected_s3_service_credentials as issue_protected_s3_service_credentials,
    )
    from vasp_submission_runtime_config import (
        issue_signed_runtime_config as issue_signed_runtime_config,
    )
    from vasp_submission_runtime_config import (
        issue_signed_runtime_profile_index as issue_signed_runtime_profile_index,
    )
    from vasp_submission_runtime_config import (
        issue_signed_runtime_profile_record as issue_signed_runtime_profile_record,
    )
    from vasp_submission_runtime_config import (
        load_protected_s3_service_credentials as load_protected_s3_service_credentials,
    )
    from vasp_submission_runtime_config import (
        load_signed_runtime_config as load_signed_runtime_config,
    )
    from vasp_submission_runtime_config import (
        load_signed_runtime_profile_catalog as load_signed_runtime_profile_catalog,
    )
    from vasp_submission_runtime_config import (
        load_signed_runtime_profile_index as load_signed_runtime_profile_index,
    )
    from vasp_submission_runtime_config import (
        select_vasp_submission_runtime_profile as select_vasp_submission_runtime_profile,
    )
    from vasp_submission_runtime_config import (
        write_protected_s3_service_credentials as write_protected_s3_service_credentials,
    )
    from vasp_submission_runtime_config import (
        write_signed_runtime_config as write_signed_runtime_config,
    )
    from vasp_submission_runtime_config import (
        write_signed_runtime_profile_index as write_signed_runtime_profile_index,
    )
    from vasp_submission_runtime_models import (
        _CATALOG_AUTHORITY_ID as _CATALOG_AUTHORITY_ID,
    )
    from vasp_submission_runtime_models import (
        _CREDENTIAL_RECORD_VERSION as _CREDENTIAL_RECORD_VERSION,
    )
    from vasp_submission_runtime_models import (
        _DEFAULT_INSTALLATION_ROOT as _DEFAULT_INSTALLATION_ROOT,
    )
    from vasp_submission_runtime_models import (
        _EVIDENCE_SCHEMA_VERSION as _EVIDENCE_SCHEMA_VERSION,
    )
    from vasp_submission_runtime_models import (
        _REAL_COMPUTE_AUTHORIZATION_SCHEMA_VERSION as _REAL_COMPUTE_AUTHORIZATION_SCHEMA_VERSION,
    )
    from vasp_submission_runtime_models import (
        _RUNTIME_PROFILE_INDEX_VERSION as _RUNTIME_PROFILE_INDEX_VERSION,
    )
    from vasp_submission_runtime_models import (
        _RUNTIME_PROFILE_RECORD_VERSION as _RUNTIME_PROFILE_RECORD_VERSION,
    )
    from vasp_submission_runtime_models import (
        _RUNTIME_PROFILE_SUBMISSION_REF_TYPES as _RUNTIME_PROFILE_SUBMISSION_REF_TYPES,
    )
    from vasp_submission_runtime_models import (
        _RUNTIME_PROFILE_VERSION as _RUNTIME_PROFILE_VERSION,
    )
    from vasp_submission_runtime_models import (
        _S3_SERVICE_POLICY_ACTIONS as _S3_SERVICE_POLICY_ACTIONS,
    )
    from vasp_submission_runtime_models import (
        _SETTINGS_VERSION as _SETTINGS_VERSION,
    )
    from vasp_submission_runtime_models import (
        _SHA256_PATTERN as _SHA256_PATTERN,
    )
    from vasp_submission_runtime_models import (
        _SIGNED_CONFIG_VERSION as _SIGNED_CONFIG_VERSION,
    )
    from vasp_submission_runtime_models import (
        CONFIG_PATH_ENV as CONFIG_PATH_ENV,
    )
    from vasp_submission_runtime_models import (
        DEFAULT_CONFIG_PATH as DEFAULT_CONFIG_PATH,
    )
    from vasp_submission_runtime_models import (
        RUNTIME_PROFILE_CATALOG_FILENAME as RUNTIME_PROFILE_CATALOG_FILENAME,
    )
    from vasp_submission_runtime_models import (
        RUNTIME_PROFILE_INDEX_FILENAME as RUNTIME_PROFILE_INDEX_FILENAME,
    )
    from vasp_submission_runtime_models import (
        ProtectedS3ServiceCredentialRecord as ProtectedS3ServiceCredentialRecord,
    )
    from vasp_submission_runtime_models import (
        SignedVaspSubmissionRuntimeConfig as SignedVaspSubmissionRuntimeConfig,
    )
    from vasp_submission_runtime_models import (
        SignedVaspSubmissionRuntimeProfileCatalog as SignedVaspSubmissionRuntimeProfileCatalog,
    )
    from vasp_submission_runtime_models import (
        SignedVaspSubmissionRuntimeProfileIndex as SignedVaspSubmissionRuntimeProfileIndex,
    )
    from vasp_submission_runtime_models import (
        SignedVaspSubmissionRuntimeProfileRecord as SignedVaspSubmissionRuntimeProfileRecord,
    )
    from vasp_submission_runtime_models import (
        VaspSubmissionRuntimeProfile as VaspSubmissionRuntimeProfile,
    )
    from vasp_submission_runtime_models import (
        VaspSubmissionRuntimeSettings as VaspSubmissionRuntimeSettings,
    )
    from vasp_submission_runtime_models import (
        _authorization_sha256 as _authorization_sha256,
    )
    from vasp_submission_runtime_models import (
        _canonical_json_bytes as _canonical_json_bytes,
    )
    from vasp_submission_runtime_models import (
        _decode_base64 as _decode_base64,
    )
    from vasp_submission_runtime_models import (
        _json_safe as _json_safe,
    )
    from vasp_submission_runtime_models import (
        _json_sha256 as _json_sha256,
    )
    from vasp_submission_runtime_models import (
        _path_comparison_key as _path_comparison_key,
    )
    from vasp_submission_runtime_models import (
        _reject_reparse_components as _reject_reparse_components,
    )
    from vasp_submission_runtime_models import (
        _require_within as _require_within,
    )
    from vasp_submission_runtime_models import (
        _settings_bytes as _settings_bytes,
    )
    from vasp_submission_runtime_models import (
        _utc as _utc,
    )
    from vasp_submission_runtime_models import (
        _validate_credential_record_bindings as _validate_credential_record_bindings,
    )
    from vasp_submission_runtime_models import (
        _validate_profile_collection as _validate_profile_collection,
    )
    from vasp_submission_runtime_models import (
        _validate_remote_namespace as _validate_remote_namespace,
    )
    from vasp_submission_runtime_models import (
        _validate_runtime_authority as _validate_runtime_authority,
    )
    from vasp_submission_runtime_models import (
        _validate_runtime_paths as _validate_runtime_paths,
    )
    from vasp_submission_runtime_models import (
        _validate_runtime_profile_catalog_candidate as _validate_runtime_profile_catalog_candidate,
    )
    from vasp_submission_runtime_models import (
        _validate_runtime_profile_catalog_path as _validate_runtime_profile_catalog_path,
    )
    from vasp_submission_runtime_models import (
        _validate_runtime_profile_index_candidate as _validate_runtime_profile_index_candidate,
    )
    from vasp_submission_runtime_models import (
        _validate_runtime_profile_index_path as _validate_runtime_profile_index_path,
    )

from chem_compute_core import (
    MonotonicCheckpointStorePort,
    SubmissionInputManifest,
)
from chem_compute_ops import (
    Ed25519ProductionIsolationVerifier,
    MonotonicCheckpointAuthorityError,
    OpenSshRemoteCommandExecutor,
    OpenSshScpUploader,
    ProductionSubmissionStagingContextV1,
    ProductionSubmissionStagingSession,
    RemoteJobStartManifestVerifier,
    S3ArtifactStoreAdapter,
    S3RetainedSubmissionObjectStore,
    SqliteDurableStateStore,
    SshSlurmRunner,
)
from chem_compute_vasp import (
    VaspSubmissionLocatorRequest,
    VaspSubmissionService,
    build_production_vasp_submission_service,
)

try:
    from .servers.authorization import (
        assert_outside_runtime_roots,
        configured_authorization_context,
    )
except ImportError:  # Installed MCP imports this module from its runtime root.
    from servers.authorization import (  # type: ignore[no-redef]
        assert_outside_runtime_roots,  # noqa: F401
        configured_authorization_context,  # noqa: F401
    )
try:
    from tools.mcp.vasp_submission_output_models import (
        VaspSubmissionBootstrapError,
        VaspSubmissionOutputSource,
    )
except ModuleNotFoundError:  # Standalone runtime directory without a package root.
    from vasp_submission_output_models import (
        VaspSubmissionBootstrapError,
        VaspSubmissionOutputSource,
    )


def issue_vasp_submission_runtime_profile(
    request: VaspSubmissionLocatorRequest,
    *,
    now: datetime | None = None,
) -> SignedVaspSubmissionRuntimeProfileRecord:
    """Resolve one project submission and append its signed runtime profile."""

    checked_request = VaspSubmissionLocatorRequest.model_validate(request.model_dump(mode="python"))
    review_settings, review_identity = _load_structure_review_runtime()
    config_path = Path(os.environ.get(CONFIG_PATH_ENV, str(DEFAULT_CONFIG_PATH)))
    document = load_signed_runtime_config(config_path, review_identity)
    settings = document.settings
    _validate_installed_runtime(settings, review_settings=review_settings)
    catalog_authority = _catalog_authority_store(settings)
    authority = _resolve_project_submission_authority(
        checked_request,
        review_settings=review_settings,
        review_identity=review_identity,
    )
    resolved = authority.resolved
    staged_manifest = _staged_manifest(
        resolved.expected_local_manifest,
        namespace=resolved.remote_namespace,
    )
    production_identity = _load_production_identity(settings)
    _validate_submission_bindings(
        settings=settings,
        resolved=resolved,
        staged_manifest=staged_manifest,
        production_identity=production_identity,
    )
    try:
        issued_at = _utc(now or datetime.now(UTC))
    except ValueError as exc:
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_profile_time_invalid") from exc
    valid_until = min(_utc(settings.valid_until), _utc(resolved.authorization.expires_at))
    if issued_at < _utc(settings.issued_at):
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_profile_not_yet_valid")
    if issued_at >= valid_until:
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_profile_expired")
    catalog_path = _runtime_profile_catalog_path(authority.project_root)
    partition_key = _runtime_profile_catalog_partition_key(authority.project_root)
    try:
        existing_catalog = (
            load_signed_runtime_profile_catalog(catalog_path, review_identity)
            if catalog_path.exists()
            else None
        )
        partition_head = catalog_authority.read_latest_for_partition(
            _CATALOG_AUTHORITY_ID,
            partition_key,
        )
    except MonotonicCheckpointAuthorityError as exc:
        raise VaspSubmissionBootstrapError("vasp_submission_catalog_authority_unavailable") from exc
    if existing_catalog is None:
        if partition_head is not None:
            raise VaspSubmissionBootstrapError("vasp_submission_catalog_authority_mismatch")
    else:
        last_record = existing_catalog.records[-1]
        if (
            partition_head is None
            or partition_head.partition_sequence != last_record.sequence
            or partition_head.partition_record_sha256 != last_record.record_sha256
        ):
            expected_sequence = 0 if partition_head is None else partition_head.partition_sequence
            expected_sha256 = (
                None if partition_head is None else partition_head.partition_record_sha256
            )
            if (
                last_record.sequence != expected_sequence + 1
                or last_record.previous_record_sha256 != expected_sha256
            ):
                raise VaspSubmissionBootstrapError("vasp_submission_catalog_authority_mismatch")
            # A prior attempt may have durably appended the signed catalog
            # record but lost the response while advancing PostgreSQL. Finish
            # only that exact one-record continuation before issuing another.
            _advance_runtime_profile_catalog_authority(
                catalog_authority,
                partition_head=partition_head,
                partition_key=partition_key,
                record=last_record,
            )
            return last_record
    profile = VaspSubmissionRuntimeProfile.issue(
        project_root=authority.project_root,
        request_id=checked_request.request_id,
        request_locator=_canonical_source_locator(checked_request.submission_locator),
        submission_ref=checked_request.submission_ref,
        resolved_submission_ref=authority.resolved_ref,
        campaign_id=resolved.campaign_id,
        task_key=resolved.task_key,
        source_manifest_sha256=resolved.expected_local_manifest.content_sha256,
        staged_manifest_sha256=staged_manifest.content_sha256,
        remote_namespace=resolved.remote_namespace,
        object_namespace=_request_object_store_namespace_policy(settings, resolved).namespace_id,
        authorization_ref=resolved.authorization.ref(),
        authorization_sha256=_authorization_sha256(resolved.authorization),
        authorization_expires_at=resolved.authorization.expires_at,
        runner_profile_ref=resolved.runner_profile_ref,
        ticket_runner_profile_ref=resolved.ticket_runner_profile_ref,
        production_isolation_authority_ref=settings.production_isolation_authority_ref,
        production_isolation_verifier_ref=settings.production_isolation_verifier_ref,
        production_isolation_enforcement_profile_ref=(
            settings.production_isolation_trust_profile.enforcement_profile_ref
        ),
        runtime_config_id=settings.config_id,
        runtime_fingerprint_sha256=settings.runtime_fingerprint_sha256,
        source_commit=settings.source_commit,
        install_manifest_sha256=settings.install_manifest_sha256,
        issued_at=issued_at,
        valid_until=valid_until,
    )
    record = append_signed_runtime_profile(
        catalog_path,
        profile=profile,
        identity=review_identity,
    )
    if existing_catalog is not None and record == existing_catalog.records[-1]:
        return record
    _advance_runtime_profile_catalog_authority(
        catalog_authority,
        partition_head=partition_head,
        partition_key=partition_key,
        record=record,
    )
    return record


def _select_project_submission_runtime(
    *,
    checked_request: VaspSubmissionLocatorRequest,
    settings: VaspSubmissionRuntimeSettings,
    authority: _ProjectSubmissionAuthority,
    review_identity: Ed25519SigningIdentity,
    catalog_authority: MonotonicCheckpointStorePort | None,
    verify_catalog_authority: bool = True,
    now: datetime | None = None,
) -> SubmissionInputManifest:
    resolved = authority.resolved
    staged_manifest = _staged_manifest(
        resolved.expected_local_manifest,
        namespace=resolved.remote_namespace,
    )
    try:
        catalog_path = _runtime_profile_catalog_path(authority.project_root)
    except (OSError, RuntimeError, ValueError) as exc:
        raise VaspSubmissionBootstrapError(
            "vasp_submission_runtime_profile_catalog_path_invalid"
        ) from exc
    # Once the append-only catalog is the active source, its absence is a
    # configuration failure. Falling back to the legacy index could resurrect
    # a signed but superseded profile after the current catalog is removed.
    if catalog_path.is_symlink():
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_profile_catalog_path_invalid")
    if not catalog_path.exists():
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_profile_catalog_missing")
    runtime_profile_source = load_signed_runtime_profile_catalog(
        catalog_path,
        review_identity,
    )
    if verify_catalog_authority:
        if catalog_authority is None:
            raise VaspSubmissionBootstrapError("vasp_submission_catalog_authority_unavailable")
        _verify_runtime_profile_catalog_authority(
            runtime_profile_source,
            catalog_authority,
        )
    select_vasp_submission_runtime_profile(
        runtime_profile_source,
        identity=review_identity,
        request=checked_request,
        project_root=authority.project_root,
        resolved_submission_ref=authority.resolved_ref,
        source_manifest_sha256=resolved.expected_local_manifest.content_sha256,
        staged_manifest_sha256=staged_manifest.content_sha256,
        remote_namespace=resolved.remote_namespace,
        object_namespace=_request_object_store_namespace_policy(settings, resolved).namespace_id,
        authorization_ref=resolved.authorization.ref(),
        authorization_sha256=_authorization_sha256(resolved.authorization),
        runner_profile_ref=resolved.runner_profile_ref,
        ticket_runner_profile_ref=resolved.ticket_runner_profile_ref,
        campaign_id=resolved.campaign_id,
        task_key=resolved.task_key,
        authorization_expires_at=resolved.authorization.expires_at,
        production_isolation_authority_ref=settings.production_isolation_authority_ref,
        production_isolation_verifier_ref=settings.production_isolation_verifier_ref,
        production_isolation_enforcement_profile_ref=(
            settings.production_isolation_trust_profile.enforcement_profile_ref
        ),
        runtime_config_id=settings.config_id,
        runtime_fingerprint_sha256=settings.runtime_fingerprint_sha256,
        source_commit=settings.source_commit,
        install_manifest_sha256=settings.install_manifest_sha256,
        now=now,
    )
    return staged_manifest


def build_vasp_submission_service(
    request: VaspSubmissionLocatorRequest,
) -> VaspSubmissionService:
    checked_request = VaspSubmissionLocatorRequest.model_validate(request.model_dump(mode="python"))
    review_settings, review_identity = _load_structure_review_runtime()
    config_path = Path(os.environ.get(CONFIG_PATH_ENV, str(DEFAULT_CONFIG_PATH)))
    document = load_signed_runtime_config(config_path, review_identity)
    settings = document.settings
    _validate_installed_runtime(settings, review_settings=review_settings)
    authority = _resolve_project_submission_authority(
        checked_request,
        review_settings=review_settings,
        review_identity=review_identity,
    )
    resolved = authority.resolved
    catalog_authority = _catalog_authority_store(settings)
    staged_manifest = _select_project_submission_runtime(
        checked_request=checked_request,
        settings=settings,
        authority=authority,
        review_identity=review_identity,
        catalog_authority=catalog_authority,
    )
    production_identity = _load_production_identity(settings)
    secret_resolver = _load_object_store_secret_resolver(settings)
    _validate_submission_bindings(
        settings=settings,
        resolved=resolved,
        staged_manifest=staged_manifest,
        production_identity=production_identity,
    )

    executor = OpenSshRemoteCommandExecutor(settings.transport_profile)
    uploader = OpenSshScpUploader(
        transport_profile=settings.transport_profile,
        scp_executable=str(settings.scp_executable),
    )
    s3_adapter = S3ArtifactStoreAdapter(
        settings.object_store_profile,
        ticket=settings.object_store_authorization_ticket,
        operator=settings.operator,
        purpose=settings.purpose,
        secret_resolver=secret_resolver,
    )
    retained_store = S3RetainedSubmissionObjectStore(
        adapter=s3_adapter,
        namespace_policy=_request_object_store_namespace_policy(settings, resolved),
        ticket=settings.object_store_authorization_ticket,
        operator=settings.operator,
        purpose=settings.purpose,
        producer_ref=authority.resolved_ref.ref_id,
        producing_run_id=checked_request.request_id,
    )
    state_root = authority.project_root / ".chem-compute" / "vasp-submission"
    staging = ProductionSubmissionStagingSession(
        project_root=authority.project_root,
        descriptor_root=state_root / "staging",
        context=ProductionSubmissionStagingContextV1(
            request_id=checked_request.request_id,
            campaign_id=resolved.campaign_id,
            task_key=resolved.task_key,
            source_locator=resolved.source_locator,
            source_ref=resolved.source_ref,
            expected_local_manifest=resolved.expected_local_manifest,
            expected_staged_manifest=staged_manifest,
            authorization=resolved.authorization,
            runner_profile_ref=resolved.runner_profile_ref,
            production_isolation_requirement=resolved.production_isolation_requirement,
            job_start_verifier_ref=settings.job_start_verifier_ref,
            remote_workdir=str(
                PurePosixPath(settings.transport_profile.remote_root)
                / PurePosixPath(resolved.remote_namespace)
            ),
        ),
        retained_store=retained_store,
        transport_profile=settings.transport_profile,
        executor=executor,
        uploader=uploader,
        signing_identity=production_identity,
        retention_days=settings.retention_days,
        attestation_validity_seconds=settings.attestation_validity_seconds,
    )
    state_store = SqliteDurableStateStore(database_path=state_root / "state.sqlite3")
    runner = SshSlurmRunner(
        transport_profile=settings.transport_profile,
        executor=executor,
        state_store=state_store,
        state_namespace="vasp_submission",
    )
    isolation_verifier = Ed25519ProductionIsolationVerifier(
        verifier_ref=settings.production_isolation_verifier_ref,
        trust_profiles=(settings.production_isolation_trust_profile,),
    )
    job_start_verifier = RemoteJobStartManifestVerifier(
        verifier_ref=settings.job_start_verifier_ref,
        transport_profile=settings.transport_profile,
        executor=executor,
        authorization=resolved.authorization,
        manifest_resolver=staging,
    )
    evidence_writer = _SignedStoreVaspSubmissionEvidenceWriter(
        store=authority.store,
        request=checked_request,
        resolved_ref=authority.resolved_ref,
    )
    return build_production_vasp_submission_service(
        resolver=authority.resolver,
        staging=staging,
        runner=runner,
        evidence_writer=evidence_writer,
        production_isolation_verifier=isolation_verifier,
        state_store=state_store,
        job_start_verifier=job_start_verifier,
    )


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
    implementation = _load_vasp_submission_output_source_module()
    return implementation._build_vasp_submission_output_source(
        request,
        writable=writable,
        materialized_only=materialized_only,
        load_runtime=_load_output_source_runtime,
        resolve_authority=_resolve_project_submission_authority,
        select_runtime=_select_output_source_runtime,
        validate_history=_validate_materialized_runtime,
        executor_factory=OpenSshRemoteCommandExecutor,
    )


def _load_output_source_runtime(*, materialized_only: bool):
    review_settings, identity = (
        _load_structure_review_runtime_for_read()
        if materialized_only
        else _load_structure_review_runtime()
    )
    document = load_signed_runtime_config(
        Path(os.environ.get(CONFIG_PATH_ENV, str(DEFAULT_CONFIG_PATH))), identity
    )
    if not materialized_only:
        _validate_installed_runtime(document.settings, review_settings=review_settings)
    return document, review_settings, identity


def _select_output_source_runtime(*, materialized_only: bool, **selection):
    return _select_project_submission_runtime(
        **selection,
        catalog_authority=None
        if materialized_only
        else _catalog_authority_store(selection["settings"]),
        verify_catalog_authority=not materialized_only,
    )


def _load_vasp_submission_output_source_module():
    try:
        from tools.mcp import vasp_submission_output_source as implementation
    except ImportError:  # Installed MCP imports from its runtime root.
        import vasp_submission_output_source as implementation

    return implementation


__all__ = [
    "CONFIG_PATH_ENV",
    "DEFAULT_CONFIG_PATH",
    "RUNTIME_PROFILE_CATALOG_FILENAME",
    "RUNTIME_PROFILE_INDEX_FILENAME",
    "ProtectedS3ServiceCredentialRecord",
    "SignedVaspSubmissionRuntimeConfig",
    "SignedVaspSubmissionRuntimeProfileCatalog",
    "SignedVaspSubmissionRuntimeProfileIndex",
    "SignedVaspSubmissionRuntimeProfileRecord",
    "VaspSubmissionBootstrapError",
    "VaspSubmissionRuntimeProfile",
    "VaspSubmissionRuntimeSettings",
    "append_signed_runtime_profile",
    "build_vasp_submission_service",
    "issue_protected_s3_service_credentials",
    "issue_signed_runtime_config",
    "issue_signed_runtime_profile_index",
    "issue_signed_runtime_profile_record",
    "issue_vasp_submission_runtime_profile",
    "load_protected_s3_service_credentials",
    "load_signed_runtime_config",
    "load_signed_runtime_profile_catalog",
    "load_signed_runtime_profile_index",
    "select_vasp_submission_runtime_profile",
    "write_protected_s3_service_credentials",
    "write_signed_runtime_config",
    "write_signed_runtime_profile_index",
]
