from __future__ import annotations

import json
import os
from collections.abc import Callable
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Literal

from chem_compute_ops.codex_host_structure_reviewer import (
    CODEX_HOST_OUTPUT_SCHEMA_VERSION,
    CODEX_HOST_PROVIDER_ID,
    CodexHostReviewBundle,
    CodexHostStructureReviewAssembler,
    CodexHostStructureReviewOutput,
)
from chem_compute_ops.openai_structure_reviewer import (
    OpenAIStructureReviewerError,
    ResolvedReviewImage,
    build_openai_client,
    build_openai_structure_reviewers,
)
from chem_compute_ops.structure_review_store import (
    Ed25519SigningIdentity,
    PersistentReviewerAuthorityResolver,
    PersistentStructureReviewRequirementResolver,
    ReviewerAuthorityPolicy,
    SignedStructureReviewStore,
    StructureReviewAuthorityPolicy,
    StructureReviewRetentionPolicy,
    WindowsDpapiProtector,
)
from chem_compute_vasp.neb_barrier_qualification import (
    VaspNebBackendAnalysisEvidence,
    VaspNebBarrierQualification,
    VaspNebBarrierQualificationRequest,
    VaspNebInputQualificationEvidence,
    VaspNebStructureReviewQualificationBinding,
)
from chem_compute_vasp.neb_continuation_submission import (
    VaspNebContinuationSubmissionPreparation,
)
from chem_compute_vasp.neb_execution_input_approval import VaspNebExecutionInputApprovalV1
from chem_compute_vasp.neb_observation import VaspNebObservation
from chem_compute_vasp.neb_project_qualification import (
    PymatgenNebAnalysisAdapter,
    SignedStoreVaspNebQualificationAuthority,
    VaspNebAnalysisBackend,
    VaspNebProjectQualificationResult,
    VaspNebProjectQualificationService,
    VaspNebQualificationTaskContext,
)
from chem_compute_vasp.neb_structure_review import VaspNebPathEvidence
from chem_compute_vasp.production_structure_review import (
    ProductionVaspStructureReviewRequestResolver,
    VaspDualRenderBackend,
)
from chem_compute_vasp.scientific_gates import VaspScientificGateAssessment
from chem_compute_vasp.structure_review_lifecycle import (
    VaspStructureReviewCandidateCoordinator,
    VaspStructureReviewLifecycleBinding,
    VaspStructureReviewLifecycleBlock,
    VaspStructureReviewLifecyclePreparation,
    VaspStructureReviewLifecycleService,
    VaspStructureReviewLifecycleState,
    VaspStructureReviewTaskContext,
)
from chem_compute_vasp.structure_review_profiles import (
    PYVISTA_RENDER_PROFILE,
    REQUIRED_VIEW_IDS,
)
from chem_compute_vasp.structure_review_service import (
    StructureReviewService,
    VaspStructureReviewPreparation,
)
from chem_compute_vasp.submission_service import (
    VaspResolvedSubmission,
    VaspSubmissionEvidence,
)
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator
from pydantic_core import to_jsonable_python

from chem_compute_core import (
    AgentReviewReceipt,
    AuthorizationTicketModel,
    DomainRef,
    ObjectStoreNamespacePolicy,
    RenderBackendReceipt,
    ReviewerAttestation,
    ReviewerAuthorityResolutionReceipt,
    ReviewerAuthoritySnapshot,
    SideEffectLevel,
    StructureReviewAuthorityContext,
    StructureReviewAuthorityResolutionReceipt,
    StructureReviewAuthoritySnapshot,
    StructureReviewInvocationKind,
    StructureReviewReceipt,
    StructureReviewRequest,
    StructureReviewRunResult,
    build_local_metadata_store_profile,
    build_local_object_store_profile,
)
from chem_compute_ops import LocalArtifactStoreAdapter

_CONFIG_SCHEMA_VERSION = "chem_compute_mcp.structure_review_runtime_config.v2"
_SIGNED_CONFIG_SCHEMA_VERSION = "chem_compute_mcp.signed_structure_review_runtime_config.v2"
_OPENAI_OUTPUT_SCHEMA_VERSION = "chem_compute_ops.openai_structure_review_output.v1"
_REVIEWER_ROLES = (
    "visual_geometry_reviewer",
    "vasp_task_family_reviewer",
    "adversarial_consistency_reviewer",
)
_DEFAULT_INSTALLATION_ROOT = Path(
    os.environ.get("CHEM_COMPUTE_INSTALL_ROOT") or Path(__file__).resolve().parents[2]
).resolve()
DEFAULT_CONFIG_PATH = _DEFAULT_INSTALLATION_ROOT / "config" / "structure-review-runtime.json"
DEFAULT_IDENTITY_PATH = _DEFAULT_INSTALLATION_ROOT / "identity" / "structure-review-ed25519.json"
CONFIG_PATH_ENV = "CHEM_COMPUTE_STRUCTURE_REVIEW_CONFIG"
IDENTITY_PATH_ENV = "CHEM_COMPUTE_STRUCTURE_REVIEW_IDENTITY"
OPENAI_API_KEY_ENV = "CHEM_COMPUTE_OPENAI_API_KEY"


class StructureReviewBootstrapError(RuntimeError):
    def __init__(self, blocker: str) -> None:
        super().__init__(blocker)
        self.blocker = blocker


class StructureReviewProjectPaths(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    project_root: Path
    state_root: Path
    object_store_root: Path
    metadata_database_path: Path
    render_work_root: Path

    @model_validator(mode="after")
    def validate_project_paths(self) -> StructureReviewProjectPaths:
        project_root = self.project_root.resolve(strict=True)
        if not project_root.is_dir():
            raise ValueError("structure-review project root must be a directory")
        if self.project_root != project_root:
            raise ValueError("structure-review project root must be canonical")
        state_root = self.state_root.resolve(strict=False)
        expected_state_root = project_root / ".chem-compute" / "structure-review"
        if state_root != expected_state_root:
            raise ValueError("structure-review state root is not project-derived")
        for path in (
            self.object_store_root,
            self.metadata_database_path,
            self.render_work_root,
        ):
            try:
                path.resolve(strict=False).relative_to(state_root)
            except ValueError as exc:
                raise ValueError("structure-review data path escapes the project") from exc
        return self


def resolve_structure_review_project_paths(
    project_root: str | Path,
) -> StructureReviewProjectPaths:
    try:
        resolved_project_root = Path(project_root).expanduser().resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise StructureReviewBootstrapError("structure_review_project_root_invalid") from exc
    if not resolved_project_root.is_dir():
        raise StructureReviewBootstrapError("structure_review_project_root_invalid")
    state_root = resolved_project_root / ".chem-compute" / "structure-review"
    return StructureReviewProjectPaths(
        project_root=resolved_project_root,
        state_root=state_root,
        object_store_root=state_root / "cas",
        metadata_database_path=state_root / "metadata" / "authority.sqlite3",
        render_work_root=state_root / "render-work",
    )


class StructureReviewRuntimeSettings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[_CONFIG_SCHEMA_VERSION] = _CONFIG_SCHEMA_VERSION
    config_id: str = Field(min_length=1)
    runtime_fingerprint_sha256: str
    source_commit: str = Field(min_length=40, max_length=40)
    source_dirty_tree_sha256: str
    installation_root: Path
    install_manifest_path: Path
    install_manifest_sha256: str
    main_python_executable: Path
    ovito_python_executable: Path
    render_python_executable: Path
    object_store_profile_id: str = Field(min_length=1)
    metadata_profile_id: str = Field(min_length=1)
    namespace_id: str = Field(min_length=1)
    authorization_ticket: AuthorizationTicketModel
    task_family: Literal["generic", "bulk", "slab", "adsorption", "defect", "neb"] = "generic"
    task_intent: str = Field(min_length=1)
    model_id: Literal["gpt-5.6-sol"] = "gpt-5.6-sol"
    provider_id: Literal["codex.host", "openai.responses"] = CODEX_HOST_PROVIDER_ID
    reasoning_effort: Literal["high"] = "high"
    openai_api_key_env: Literal[OPENAI_API_KEY_ENV] | None = None
    retention_days: int = Field(default=365, ge=1)
    evidence_freshness_days: int = Field(default=30, ge=1)
    max_object_bytes: int = Field(default=20_000_000, ge=1)
    max_storage_mb: float = Field(default=2048.0, gt=0)
    operator: str = Field(min_length=1)
    purpose: str = Field(min_length=1)
    issued_at: datetime
    valid_until: datetime
    reviewer_authority_valid_until: datetime

    @classmethod
    def issue(cls, **values: object) -> StructureReviewRuntimeSettings:
        provisional = cls.model_construct(
            config_id="pending",
            runtime_fingerprint_sha256="0" * 64,
            schema_version=_CONFIG_SCHEMA_VERSION,
            **values,
        )
        payload = provisional.model_dump(
            mode="json",
            exclude={"config_id", "runtime_fingerprint_sha256"},
        )
        fingerprint = _json_sha256(_fingerprint_payload(payload))
        return cls(
            **payload,
            config_id=f"structure-review-runtime.{fingerprint}",
            runtime_fingerprint_sha256=fingerprint,
        )

    @field_validator(
        "runtime_fingerprint_sha256",
        "source_dirty_tree_sha256",
        "install_manifest_sha256",
    )
    @classmethod
    def validate_digest(cls, value: str) -> str:
        return _require_sha256(value, "runtime configuration digest")

    @field_validator("source_commit")
    @classmethod
    def validate_source_commit(cls, value: str) -> str:
        if any(character not in "0123456789abcdef" for character in value):
            raise ValueError("source commit must be a lowercase full Git commit")
        return value

    @model_validator(mode="after")
    def validate_settings(self) -> StructureReviewRuntimeSettings:
        fingerprint = _json_sha256(
            _fingerprint_payload(
                self.model_dump(
                    mode="json",
                    exclude={"config_id", "runtime_fingerprint_sha256"},
                )
            )
        )
        if self.runtime_fingerprint_sha256 != fingerprint:
            raise ValueError("runtime configuration fingerprint mismatch")
        if self.config_id != f"structure-review-runtime.{fingerprint}":
            raise ValueError("runtime configuration ID mismatch")
        for path in (
            self.installation_root,
            self.install_manifest_path,
            self.main_python_executable,
            self.ovito_python_executable,
            self.render_python_executable,
        ):
            if not path.is_absolute():
                raise ValueError("runtime configuration paths must be absolute")
        try:
            self.install_manifest_path.resolve(strict=False).relative_to(
                self.installation_root.resolve(strict=False)
            )
        except ValueError as exc:
            raise ValueError("install manifest escapes the installation root") from exc
        if _utc(self.valid_until) <= _utc(self.issued_at):
            raise ValueError("runtime configuration validity window is invalid")
        if _utc(self.reviewer_authority_valid_until) < _utc(self.valid_until):
            raise ValueError("reviewer authority expires before runtime configuration")
        ticket = self.authorization_ticket
        if ticket.side_effect_level != SideEffectLevel.P3:
            raise ValueError("runtime configuration requires a P3 authorization ticket")
        if "object_store.write" not in ticket.allowed_actions:
            raise ValueError("runtime authorization does not allow object-store writes")
        if self.object_store_profile_id not in ticket.runner_profile_refs:
            raise ValueError("runtime authorization is not bound to the object-store profile")
        if ticket.target_environment != "local":
            raise ValueError("runtime authorization must target the local workstation")
        if self.provider_id == "openai.responses" and self.openai_api_key_env is None:
            raise ValueError("OpenAI provider requires an explicit API-key environment name")
        if self.provider_id == CODEX_HOST_PROVIDER_ID and self.openai_api_key_env is not None:
            raise ValueError("Codex host provider must not require an MCP API key")
        return self


class SignedStructureReviewRuntimeConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[_SIGNED_CONFIG_SCHEMA_VERSION] = _SIGNED_CONFIG_SCHEMA_VERSION
    settings: StructureReviewRuntimeSettings
    settings_sha256: str
    key_id: str = Field(min_length=1)
    issuer_authority_ref: DomainRef
    identity_record_sha256: str
    signature_b64: str = Field(min_length=1)

    @field_validator("settings_sha256", "identity_record_sha256")
    @classmethod
    def validate_digest(cls, value: str) -> str:
        return _require_sha256(value, "signed runtime configuration digest")

    @model_validator(mode="after")
    def validate_document(self) -> SignedStructureReviewRuntimeConfig:
        if self.settings_sha256 != sha256(_settings_bytes(self.settings)).hexdigest():
            raise ValueError("signed runtime settings hash mismatch")
        return self

    def signing_bytes(self) -> bytes:
        return _canonical_json_bytes(
            {
                "schema_version": self.schema_version,
                "settings": self.settings.model_dump(mode="json"),
                "settings_sha256": self.settings_sha256,
                "key_id": self.key_id,
                "issuer_authority_ref": self.issuer_authority_ref.model_dump(mode="json"),
                "identity_record_sha256": self.identity_record_sha256,
            }
        )


class _ReviewImageResolver:
    def __init__(self, store: SignedStructureReviewStore) -> None:
        self._store = store

    def resolve(self, artifact_ref: DomainRef):
        return self._store.resolve_image(artifact_ref)


class CodexHostPreparedReview(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    preparation: VaspStructureReviewPreparation
    preparation_ref: DomainRef
    review_bundle: CodexHostReviewBundle
    images: tuple[ResolvedReviewImage, ...] = Field(min_length=1)


class _SignedVaspStructureReviewProjectState:
    def __init__(self, store: SignedStructureReviewStore) -> None:
        self._store = store

    def register_task_context(
        self,
        context: VaspStructureReviewTaskContext,
    ) -> DomainRef:
        checked = VaspStructureReviewTaskContext.model_validate(context.model_dump(mode="python"))
        context_ref = self._store.write(
            content=checked,
            object_type="vasp_structure_review_task_context",
            schema_id="schema.vasp_structure_review_task_context",
            schema_version="1.0.0",
            revision="1",
        )
        self._store.bind_task_context(
            task_ref=checked.task_ref,
            task_context_ref=context_ref,
        )
        return context_ref

    def resolve_task_context(
        self,
        task_ref: DomainRef,
    ) -> tuple[DomainRef, VaspStructureReviewTaskContext]:
        context_ref = self._store.resolve_task_context_ref(task_ref)
        evidence = self._store.resolve(
            context_ref,
            "vasp_structure_review_task_context",
            "1.0.0",
        )
        context = VaspStructureReviewTaskContext.model_validate(
            evidence.content.model_dump(mode="python")
        )
        if context.task_ref != task_ref:
            raise StructureReviewBootstrapError("structure_review_task_context_mismatch")
        return context_ref, context

    def read_lifecycle_state(
        self,
        *,
        task_ref: DomainRef,
        task_context_ref: DomainRef,
    ) -> tuple[DomainRef, VaspStructureReviewLifecycleState] | None:
        state_ref = self._store.read_lifecycle_state_ref(
            task_ref=task_ref,
            task_context_ref=task_context_ref,
        )
        if state_ref is None:
            return None
        evidence = self._store.resolve(
            state_ref,
            "vasp_structure_review_lifecycle_state",
            "1.0.0",
        )
        state = VaspStructureReviewLifecycleState.model_validate(
            evidence.content.model_dump(mode="python")
        )
        if state.task_ref != task_ref or state.task_context_ref != task_context_ref:
            raise StructureReviewBootstrapError("structure_review_lifecycle_state_mismatch")
        return state_ref, state

    def write_lifecycle_state(
        self,
        *,
        task_ref: DomainRef,
        task_context_ref: DomainRef,
        state: VaspStructureReviewLifecycleState,
        expected_state_ref: DomainRef | None,
    ) -> DomainRef:
        checked = VaspStructureReviewLifecycleState.model_validate(state.model_dump(mode="python"))
        if checked.task_ref != task_ref or checked.task_context_ref != task_context_ref:
            raise StructureReviewBootstrapError("structure_review_lifecycle_state_mismatch")
        state_ref = self._store.write(
            content=checked,
            object_type="vasp_structure_review_lifecycle_state",
            schema_id="schema.vasp_structure_review_lifecycle_state",
            schema_version="1.0.0",
            revision="1",
        )
        self._store.compare_and_set_lifecycle_state_ref(
            task_ref=task_ref,
            task_context_ref=task_context_ref,
            expected_state_ref=expected_state_ref,
            new_state_ref=state_ref,
            preparation_ref=checked.preparation_ref,
        )
        return state_ref

    def resolve_lifecycle_state_by_preparation_ref(
        self,
        preparation_ref: DomainRef,
    ) -> VaspStructureReviewLifecycleBinding | None:
        raw_binding = self._store.read_lifecycle_state_binding(preparation_ref)
        if raw_binding is None:
            return None
        task_ref, task_context_ref, state_ref = raw_binding
        evidence = self._store.resolve(
            state_ref,
            "vasp_structure_review_lifecycle_state",
            "1.0.0",
        )
        state = VaspStructureReviewLifecycleState.model_validate(
            evidence.content.model_dump(mode="python")
        )
        return VaspStructureReviewLifecycleBinding(
            task_ref=task_ref,
            task_context_ref=task_context_ref,
            lifecycle_state_ref=state_ref,
            state=state,
        )


class CodexHostStructureReviewRuntime:
    def __init__(
        self,
        *,
        service: StructureReviewService,
        store: SignedStructureReviewStore,
        assembler: CodexHostStructureReviewAssembler,
        model_id: str,
        neb_qualification_authority: SignedStoreVaspNebQualificationAuthority | None = None,
        neb_qualification_service: VaspNebProjectQualificationService | None = None,
    ) -> None:
        self._service = service
        self._store = store
        self._assembler = assembler
        self.model_id = model_id
        self.provider_id = CODEX_HOST_PROVIDER_ID
        self._neb_qualification_authority = neb_qualification_authority
        self._neb_qualification_service = neb_qualification_service
        self._project_state = _SignedVaspStructureReviewProjectState(store)
        self._candidate_coordinator = VaspStructureReviewCandidateCoordinator(
            project_state=self._project_state,
            lifecycle_service=VaspStructureReviewLifecycleService(
                authority_context_writer=store,
                review_preparer=self,
            ),
        )

    def prepare(self, request: StructureReviewRequest) -> CodexHostPreparedReview:
        prepared = self._service.prepare(request)
        bundle = self._assembler.build_bundle(prepared.preparation.packet)
        images: list[ResolvedReviewImage] = []
        for binding in bundle.image_bindings:
            image = ResolvedReviewImage.model_validate(
                self._store.resolve_image(binding.artifact_ref).model_dump(mode="python")
            )
            if image.artifact_ref != binding.artifact_ref:
                raise StructureReviewBootstrapError("structure_review_image_ref_mismatch")
            if image.content_sha256 != binding.artifact_sha256:
                raise StructureReviewBootstrapError("structure_review_image_hash_mismatch")
            if sha256(image.content).hexdigest() != binding.artifact_sha256:
                raise StructureReviewBootstrapError("structure_review_image_content_mismatch")
            images.append(image)
        return CodexHostPreparedReview(
            preparation=prepared.preparation,
            preparation_ref=prepared.preparation_ref,
            review_bundle=bundle,
            images=tuple(images),
        )

    def register_task_context(
        self,
        context: VaspStructureReviewTaskContext,
    ) -> DomainRef:
        return self._project_state.register_task_context(context)

    def register_neb_qualification_context(
        self,
        context: VaspNebQualificationTaskContext,
    ) -> DomainRef:
        if self._neb_qualification_authority is None:
            raise StructureReviewBootstrapError("neb_qualification_authority_unavailable")
        return self._neb_qualification_authority.register_neb_qualification_context(context)

    def qualify_neb_project(
        self,
        task_ref: DomainRef,
    ) -> VaspNebProjectQualificationResult:
        if self._neb_qualification_service is None:
            raise StructureReviewBootstrapError("neb_qualification_service_unavailable")
        return self._neb_qualification_service.qualify(task_ref)

    def candidate_ready(
        self,
        *,
        task_ref: DomainRef,
        candidate_locator: str | Path,
    ) -> VaspStructureReviewLifecyclePreparation | VaspStructureReviewLifecycleBlock:
        return self._candidate_coordinator.candidate_ready(
            task_ref=task_ref,
            candidate_locator=candidate_locator,
        )

    def finalize(
        self,
        preparation_ref: DomainRef,
        outputs: tuple[object, ...],
    ) -> StructureReviewRunResult:
        evidence = self._store.resolve(
            preparation_ref,
            "vasp_structure_review_preparation",
            "1.0.0",
        )
        preparation = VaspStructureReviewPreparation.model_validate(
            evidence.content.model_dump(mode="python")
        )
        checked_outputs = tuple(
            CodexHostStructureReviewOutput.model_validate(
                output.model_dump(mode="python") if isinstance(output, BaseModel) else output
            )
            for output in outputs
        )
        reviews = self._assembler.assemble(preparation.packet, checked_outputs)
        result = self._service.finalize(preparation_ref, reviews)
        completion = self._candidate_coordinator.record_review_receipt(
            preparation_ref=preparation_ref,
            review_receipt_ref=result.review_receipt_ref,
        )
        if (
            preparation.packet.resolved_request.invocation_kind
            == StructureReviewInvocationKind.PRE_SUBMIT
            and completion is None
        ):
            raise StructureReviewBootstrapError("structure_review_lifecycle_state_not_current")
        return result


def issue_signed_runtime_config(
    settings: StructureReviewRuntimeSettings,
    identity: Ed25519SigningIdentity,
) -> SignedStructureReviewRuntimeConfig:
    settings_sha256 = sha256(_settings_bytes(settings)).hexdigest()
    values = {
        "settings": settings,
        "settings_sha256": settings_sha256,
        "key_id": identity.key_id,
        "issuer_authority_ref": identity.authority_ref,
        "identity_record_sha256": identity.identity_record_sha256,
    }
    unsigned = SignedStructureReviewRuntimeConfig(
        **values,
        signature_b64=base64_placeholder(),
    )
    return unsigned.model_copy(update={"signature_b64": identity.sign(unsigned.signing_bytes())})


def write_signed_runtime_config(
    path: Path,
    document: SignedStructureReviewRuntimeConfig,
    *,
    replace: bool = False,
) -> None:
    path = path.resolve(strict=False)
    data = _canonical_json_bytes(document.model_dump(mode="json")) + b"\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    if not replace:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        return
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    if temporary.exists():
        raise FileExistsError(f"temporary runtime config already exists: {temporary}")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def load_signed_runtime_config(
    path: Path,
    identity: Ed25519SigningIdentity,
) -> SignedStructureReviewRuntimeConfig:
    try:
        raw = path.read_bytes()
        document = SignedStructureReviewRuntimeConfig.model_validate_json(raw)
    except FileNotFoundError as exc:
        raise StructureReviewBootstrapError("structure_review_runtime_config_missing") from exc
    except (OSError, ValidationError, ValueError) as exc:
        raise StructureReviewBootstrapError("structure_review_runtime_config_invalid") from exc
    if (
        document.key_id != identity.key_id
        or document.issuer_authority_ref != identity.authority_ref
        or document.identity_record_sha256 != identity.identity_record_sha256
    ):
        raise StructureReviewBootstrapError("structure_review_runtime_identity_mismatch")
    if not identity.verify(document.signing_bytes(), document.signature_b64):
        raise StructureReviewBootstrapError("structure_review_runtime_signature_invalid")
    if _canonical_json_bytes(document.model_dump(mode="json")) + b"\n" != raw:
        raise StructureReviewBootstrapError("structure_review_runtime_config_noncanonical")
    return document


def build_structure_review_service(
    project_root: str | Path,
) -> StructureReviewService | CodexHostStructureReviewRuntime:
    project_paths = resolve_structure_review_project_paths(project_root)
    config_path = Path(os.environ.get(CONFIG_PATH_ENV, str(DEFAULT_CONFIG_PATH)))
    identity_path = Path(os.environ.get(IDENTITY_PATH_ENV, str(DEFAULT_IDENTITY_PATH)))
    if not config_path.is_file():
        raise StructureReviewBootstrapError("structure_review_runtime_config_missing")
    try:
        protector = WindowsDpapiProtector()
        identity = Ed25519SigningIdentity.load(identity_path, protector=protector)
    except Exception as exc:
        raise StructureReviewBootstrapError(
            "structure_review_signing_identity_unavailable"
        ) from exc
    document = load_signed_runtime_config(config_path, identity)
    settings = document.settings
    validate_installed_runtime(settings)
    if settings.provider_id == CODEX_HOST_PROVIDER_ID:
        return _compose_service(settings, identity, project_paths, client=None)
    if settings.openai_api_key_env is None:
        raise StructureReviewBootstrapError("structure_review_openai_api_key_env_missing")
    api_key = os.environ.get(settings.openai_api_key_env)
    if api_key is None or not api_key.strip():
        raise StructureReviewBootstrapError("structure_review_openai_api_key_missing")
    try:
        client = build_openai_client(api_key=api_key)
    except OpenAIStructureReviewerError as exc:
        raise StructureReviewBootstrapError("structure_review_openai_sdk_unavailable") from exc
    return _compose_service(settings, identity, project_paths, client)


def _compose_service(
    settings: StructureReviewRuntimeSettings,
    identity: Ed25519SigningIdentity,
    project_paths: StructureReviewProjectPaths,
    client: object | None,
) -> StructureReviewService | CodexHostStructureReviewRuntime:
    from chem_compute_vasp.render_ovito import probe_ovito_render_profile

    ovito_profile = probe_ovito_render_profile(settings.ovito_python_executable)

    def clock() -> datetime:
        return datetime.now(UTC)

    store = build_structure_review_store(
        settings,
        identity,
        project_root=project_paths.project_root,
        clock=clock,
    )
    store.initialize()
    render_profiles = (
        (
            ovito_profile.backend_id,
            DomainRef(
                ref_id=ovito_profile.profile_id,
                ref_type="render_profile",
            ),
        ),
        (
            PYVISTA_RENDER_PROFILE.backend_id,
            DomainRef(
                ref_id=PYVISTA_RENDER_PROFILE.profile_id,
                ref_type="render_profile",
            ),
        ),
    )
    profile_namespace = "codex-host" if settings.provider_id == CODEX_HOST_PROVIDER_ID else "openai"
    agent_profiles = tuple(
        (
            role,
            DomainRef(
                ref_id=f"{profile_namespace}.structure-review.{role}.v1",
                ref_type="agent_profile",
            ),
        )
        for role in _REVIEWER_ROLES
    )
    requirement_policy = StructureReviewAuthorityPolicy(
        policy_id=f"structure-review-policy.{settings.runtime_fingerprint_sha256}",
        issuer_authority_ref=identity.authority_ref,
        task_graph_ref=DomainRef(
            ref_id="structure-review.manual-local-task-graph.v1",
            ref_type="task_graph",
        ),
        modeling_decision_ref=DomainRef(
            ref_id=f"structure-review.manual-{settings.task_family}.v1",
            ref_type="modeling_decision",
        ),
        parent_registry_ref=DomainRef(
            ref_id="structure-review.parent-registry.local.v1",
            ref_type="parent_registry",
        ),
        profile_registry_ref=DomainRef(
            ref_id="structure-review.profile-registry.v1",
            ref_type="profile_registry",
        ),
        task_family=settings.task_family,
        task_intent=settings.task_intent,
        atom_roles=(),
        engine_rule_profile_ref=DomainRef(
            ref_id="vasp.structure-review.rules.v1",
            ref_type="engine_rule_profile",
        ),
        engine_rule_profile_by_review_profile=tuple(
            (
                profile,
                DomainRef(
                    ref_id=f"vasp.structure-review.rules.{profile}.v1",
                    ref_type="engine_rule_profile",
                ),
            )
            for profile in ("generic", "slab", "adsorption", "defect", "neb")
        ),
        render_profile_by_backend=render_profiles,
        review_policy_ref=DomainRef(
            ref_id="vasp.structure-review.review-policy.v1",
            ref_type="review_policy",
        ),
        agent_profile_by_role=agent_profiles,
        required_backend_ids=tuple(item[0] for item in render_profiles),
        required_view_ids=REQUIRED_VIEW_IDS,
        required_reviewer_roster=_REVIEWER_ROLES,
        expected_hashes=(
            ("install_manifest", settings.install_manifest_sha256),
            ("runtime_fingerprint", settings.runtime_fingerprint_sha256),
        ),
        allow_warnings=False,
        consumer_resolver_profile_ref=store.resolver_profile_ref,
        consumer_issuer_authority_ref=identity.authority_ref,
    )
    reviewer_policy = ReviewerAuthorityPolicy(
        policy_id=f"reviewer-authority-policy.{settings.runtime_fingerprint_sha256}",
        issuer_authority_ref=identity.authority_ref,
        agent_profile_by_role=agent_profiles,
        model_id=settings.model_id,
        provider_id=settings.provider_id,
        output_schema_version=(
            CODEX_HOST_OUTPUT_SCHEMA_VERSION
            if settings.provider_id == CODEX_HOST_PROVIDER_ID
            else _OPENAI_OUTPUT_SCHEMA_VERSION
        ),
        valid_from=settings.issued_at,
        valid_until=settings.reviewer_authority_valid_until,
        revoked_roles=(),
    )
    requirement_resolver = PersistentStructureReviewRequirementResolver(
        policy=requirement_policy,
        store=store,
        clock=clock,
    )
    authority_resolver = PersistentReviewerAuthorityResolver(
        policy=reviewer_policy,
        store=store,
        clock=clock,
    )
    reviewers = {}
    if settings.provider_id == "openai.responses":
        if client is None:
            raise StructureReviewBootstrapError("structure_review_openai_client_missing")
        reviewers = build_openai_structure_reviewers(
            client=client,
            model_id=settings.model_id,
            provider_id=settings.provider_id,
            agent_profile_by_role=dict(agent_profiles),
            issuer_authority_ref=identity.authority_ref,
            image_resolver=_ReviewImageResolver(store),
            clock=clock,
        )
    service = StructureReviewService(
        requirement_resolver=requirement_resolver,
        request_resolver=ProductionVaspStructureReviewRequestResolver(
            artifact_writer=store,
            runtime_fingerprint_sha256=settings.runtime_fingerprint_sha256,
        ),
        backend=VaspDualRenderBackend(
            ovito_profile=ovito_profile,
            artifact_writer=store,
            output_root=project_paths.render_work_root,
            main_python_executable=settings.main_python_executable,
            ovito_python_executable=settings.ovito_python_executable,
            render_python_executable=settings.render_python_executable,
        ),
        evidence_writer=store,
        evidence_resolver=store,
        reviewers=reviewers,
        authority_resolver=authority_resolver,
        clock=clock,
    )
    if settings.provider_id == CODEX_HOST_PROVIDER_ID:
        neb_authority = SignedStoreVaspNebQualificationAuthority(store)
        return CodexHostStructureReviewRuntime(
            service=service,
            store=store,
            assembler=CodexHostStructureReviewAssembler(
                model_id=settings.model_id,
                provider_id=settings.provider_id,
                agent_profile_by_role=dict(agent_profiles),
                issuer_authority_ref=identity.authority_ref,
                clock=clock,
            ),
            model_id=settings.model_id,
            neb_qualification_authority=neb_authority,
            neb_qualification_service=VaspNebProjectQualificationService(
                project_root=project_paths.project_root,
                authority=neb_authority,
                analyzer=PymatgenNebAnalysisAdapter(),
            ),
        )
    return service


def build_structure_review_store(
    settings: StructureReviewRuntimeSettings,
    identity: Ed25519SigningIdentity,
    *,
    project_root: str | Path,
    clock: Callable[[], datetime] | None = None,
) -> SignedStructureReviewStore:
    store_clock = clock or (lambda: datetime.now(UTC))
    project_paths = resolve_structure_review_project_paths(project_root)
    object_profile = build_local_object_store_profile(
        profile_id=settings.object_store_profile_id,
        base_path=str(project_paths.object_store_root),
        authorization_ref=settings.authorization_ticket.authorization_ticket_id,
        max_storage_mb=settings.max_storage_mb,
    )
    metadata_profile = build_local_metadata_store_profile(
        profile_id=settings.metadata_profile_id,
        database_path=str(project_paths.metadata_database_path),
        authorization_ref=settings.authorization_ticket.authorization_ticket_id,
        max_storage_mb=min(settings.max_storage_mb, 512.0),
    )
    namespace = ObjectStoreNamespacePolicy(
        namespace_id=settings.namespace_id,
        allowed_prefixes=("objects/", "signatures/"),
        max_object_bytes=settings.max_object_bytes,
    )
    model_types: dict[str, type[BaseModel]] = {
        "render_backend_receipt": RenderBackendReceipt,
        "reviewer_attestation": ReviewerAttestation,
        "agent_review_receipt": AgentReviewReceipt,
        "structure_review_receipt": StructureReviewReceipt,
        "structure_review_authority_policy": StructureReviewAuthorityPolicy,
        "structure_review_authority_context": StructureReviewAuthorityContext,
        "reviewer_authority_policy": ReviewerAuthorityPolicy,
        "structure_review_authority_snapshot": StructureReviewAuthoritySnapshot,
        "structure_review_authority_resolution_receipt": (
            StructureReviewAuthorityResolutionReceipt
        ),
        "reviewer_authority_snapshot": ReviewerAuthoritySnapshot,
        "reviewer_authority_resolution_receipt": ReviewerAuthorityResolutionReceipt,
        "vasp_neb_path_evidence": VaspNebPathEvidence,
        "vasp_neb_execution_input_approval": VaspNebExecutionInputApprovalV1,
        "vasp_neb_continuation_submission_preparation": (VaspNebContinuationSubmissionPreparation),
        "vasp_resolved_submission": VaspResolvedSubmission,
        "vasp_submission_evidence": VaspSubmissionEvidence,
        "vasp_structure_review_preparation": VaspStructureReviewPreparation,
        "vasp_structure_review_task_context": VaspStructureReviewTaskContext,
        "vasp_structure_review_lifecycle_state": VaspStructureReviewLifecycleState,
        "vasp_neb_qualification_task_context": VaspNebQualificationTaskContext,
        "vasp_neb_input_qualification_evidence": VaspNebInputQualificationEvidence,
        "vasp_neb_observation": VaspNebObservation,
        "vasp_neb_backend_analysis_evidence": VaspNebBackendAnalysisEvidence,
        "vasp_neb_structure_review_binding": VaspNebStructureReviewQualificationBinding,
        "vasp_neb_path_quality_assessment": VaspScientificGateAssessment,
        "vasp_neb_barrier_qualification_request": VaspNebBarrierQualificationRequest,
        "vasp_neb_barrier_qualification": VaspNebBarrierQualification,
        "vasp_neb_project_qualification_result": VaspNebProjectQualificationResult,
    }
    return SignedStructureReviewStore(
        artifact_store=LocalArtifactStoreAdapter(object_profile),
        object_store_profile=object_profile,
        namespace_policy=namespace,
        metadata_profile=metadata_profile,
        authorization_ticket=settings.authorization_ticket,
        identity=identity,
        model_types=model_types,
        clock=store_clock,
        operator=settings.operator,
        purpose=settings.purpose,
        retention_policy=StructureReviewRetentionPolicy(raw_and_image_days=settings.retention_days),
        freshness_days=settings.evidence_freshness_days,
    )


def build_vasp_neb_project_qualification_service(
    settings: StructureReviewRuntimeSettings,
    identity: Ed25519SigningIdentity,
    *,
    project_root: str | Path,
    analyzer: VaspNebAnalysisBackend | None = None,
    clock: Callable[[], datetime] | None = None,
) -> VaspNebProjectQualificationService:
    store = build_structure_review_store(
        settings,
        identity,
        project_root=project_root,
        clock=clock,
    )
    store.initialize()
    return VaspNebProjectQualificationService(
        project_root=project_root,
        authority=SignedStoreVaspNebQualificationAuthority(store),
        analyzer=analyzer or PymatgenNebAnalysisAdapter(),
    )


def validate_installed_runtime(settings: StructureReviewRuntimeSettings) -> None:
    now = datetime.now(UTC)
    if now < _utc(settings.issued_at) or now > _utc(settings.valid_until):
        raise StructureReviewBootstrapError("structure_review_runtime_config_stale")
    if now > _utc(settings.authorization_ticket.expires_at):
        raise StructureReviewBootstrapError("structure_review_authorization_expired")
    if not settings.installation_root.is_dir():
        raise StructureReviewBootstrapError("structure_review_installation_missing")
    required_files = (
        settings.install_manifest_path,
        settings.main_python_executable,
        settings.ovito_python_executable,
        settings.render_python_executable,
    )
    if any(not path.is_file() for path in required_files):
        raise StructureReviewBootstrapError("structure_review_runtime_dependency_missing")
    try:
        manifest_digest = sha256(settings.install_manifest_path.read_bytes()).hexdigest()
    except OSError as exc:
        raise StructureReviewBootstrapError("structure_review_install_manifest_unreadable") from exc
    if manifest_digest != settings.install_manifest_sha256:
        raise StructureReviewBootstrapError("structure_review_install_manifest_drift")


def _settings_bytes(settings: StructureReviewRuntimeSettings) -> bytes:
    return _canonical_json_bytes(settings.model_dump(mode="json"))


def _fingerprint_payload(payload: object) -> object:
    if isinstance(payload, dict):
        return {
            key: value
            for key, value in payload.items()
            if key not in {"config_id", "runtime_fingerprint_sha256"}
        }
    return payload


def _canonical_json_bytes(payload: object) -> bytes:
    return json.dumps(
        to_jsonable_python(payload),
        ensure_ascii=True,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")


def _json_sha256(payload: object) -> str:
    return sha256(_canonical_json_bytes(payload)).hexdigest()


def _require_sha256(value: str, label: str) -> str:
    if len(value) != 64 or any(character not in "0123456789abcdef" for character in value):
        raise ValueError(f"{label} must be lowercase SHA-256")
    return value


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise ValueError("runtime configuration timestamps must include a timezone")
    return value.astimezone(UTC)


def base64_placeholder() -> str:
    return "AA=="


__all__ = [
    "CONFIG_PATH_ENV",
    "DEFAULT_CONFIG_PATH",
    "DEFAULT_IDENTITY_PATH",
    "IDENTITY_PATH_ENV",
    "OPENAI_API_KEY_ENV",
    "CodexHostPreparedReview",
    "CodexHostStructureReviewRuntime",
    "SignedStructureReviewRuntimeConfig",
    "StructureReviewBootstrapError",
    "StructureReviewProjectPaths",
    "StructureReviewRuntimeSettings",
    "build_structure_review_service",
    "build_structure_review_store",
    "build_vasp_neb_project_qualification_service",
    "issue_signed_runtime_config",
    "load_signed_runtime_config",
    "resolve_structure_review_project_paths",
    "validate_installed_runtime",
    "write_signed_runtime_config",
]
