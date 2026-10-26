from __future__ import annotations

import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from chem_compute_ops.structure_review_store import Ed25519SigningIdentity
from tools.mcp import structure_review_factory as factory

from chem_compute_core import AuthorizationTicketModel, DomainRef, SideEffectLevel
from chem_compute_vasp import (
    OVITO_INTEL_MAC_RENDER_PROFILE,
    OVITO_RENDER_PROFILE,
    VASP_NEB_STRUCTURE_REVIEW_PROFILE,
    VaspNebAdjacentStepMetric,
    VaspNebImageMetric,
    VaspNebPathEvidence,
    VaspNebProjectQualificationService,
)


class _Protector:
    prefix = b"factory-test-protector:"

    def protect(self, plaintext: bytes) -> bytes:
        return self.prefix + bytes(value ^ 0x6D for value in plaintext)

    def unprotect(self, protected: bytes) -> bytes:
        if not protected.startswith(self.prefix):
            raise ValueError("invalid test identity")
        return bytes(value ^ 0x6D for value in protected.removeprefix(self.prefix))


def test_signed_structure_review_runtime_config_round_trip_and_tamper(
    tmp_path: Path,
) -> None:
    now = datetime.now(UTC)
    protector = _Protector()
    identity = Ed25519SigningIdentity.create(
        tmp_path / "identity.json",
        protector=protector,
        clock=lambda: now,
    )
    settings = _settings(tmp_path, now)
    document = factory.issue_signed_runtime_config(settings, identity)
    config_path = tmp_path / "config.json"
    factory.write_signed_runtime_config(config_path, document)

    loaded = factory.load_signed_runtime_config(config_path, identity)

    assert loaded == document
    assert loaded.settings.runtime_fingerprint_sha256 == settings.runtime_fingerprint_sha256
    payload = json.loads(config_path.read_text(encoding="utf-8"))
    payload["settings"]["task_intent"] = "tampered runtime intent"
    config_path.write_text(
        json.dumps(payload, ensure_ascii=True, separators=(",", ":"), sort_keys=True) + "\n",
        encoding="utf-8",
    )

    with pytest.raises(
        factory.StructureReviewBootstrapError,
        match="structure_review_runtime_config_invalid",
    ):
        factory.load_signed_runtime_config(config_path, identity)


@pytest.mark.parametrize("ovito_profile", [OVITO_RENDER_PROFILE, OVITO_INTEL_MAC_RENDER_PROFILE])
def test_official_factory_defaults_to_codex_host_without_api_key(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ovito_profile,
) -> None:
    now = datetime.now(UTC)
    protector = _Protector()
    identity_path = tmp_path / "identity.json"
    identity = Ed25519SigningIdentity.create(
        identity_path,
        protector=protector,
        clock=lambda: now,
    )
    settings = _settings(tmp_path, now)
    project_root = tmp_path / "calculation-project"
    project_root.mkdir()
    config_path = tmp_path / "config.json"
    factory.write_signed_runtime_config(
        config_path,
        factory.issue_signed_runtime_config(settings, identity),
    )
    monkeypatch.setenv(factory.CONFIG_PATH_ENV, str(config_path))
    monkeypatch.setenv(factory.IDENTITY_PATH_ENV, str(identity_path))
    monkeypatch.delenv(factory.OPENAI_API_KEY_ENV, raising=False)
    monkeypatch.setattr(factory, "WindowsDpapiProtector", lambda: protector)
    monkeypatch.setattr(
        "chem_compute_vasp.render_ovito._probe_package_versions",
        lambda *_args: {"ovito": ovito_profile.parser_version},
    )
    monkeypatch.setattr(
        factory,
        "build_openai_client",
        lambda **_kwargs: pytest.fail("default Codex host runtime must not build an API client"),
    )

    runtime = factory.build_structure_review_service(project_root)
    project_paths = factory.resolve_structure_review_project_paths(project_root)

    assert runtime.provider_id == "codex.host"
    assert runtime._service._backend._ovito_profile == ovito_profile
    assert runtime.model_id == "gpt-5.6-sol"
    assert callable(runtime.prepare)
    assert callable(runtime.register_task_context)
    assert callable(runtime.candidate_ready)
    assert not hasattr(runtime, "prepare_candidate")
    assert callable(runtime.finalize)
    assert runtime._candidate_coordinator._lifecycle_service._review_preparer is runtime
    assert (
        runtime._candidate_coordinator._lifecycle_service._authority_context_writer
        is runtime._store
    )
    assert project_paths.object_store_root.is_dir()
    assert project_paths.metadata_database_path.is_file()
    assert not project_paths.render_work_root.exists()
    assert project_paths.state_root == (
        project_root.resolve() / ".chem-compute" / "structure-review"
    )


def test_official_factory_store_helper_persists_signed_acceptance_marker(
    tmp_path: Path,
) -> None:
    now = datetime.now(UTC)
    protector = _Protector()
    identity = Ed25519SigningIdentity.create(
        tmp_path / "identity.json",
        protector=protector,
        clock=lambda: now,
    )
    settings = _settings(tmp_path, now)
    project_root = tmp_path / "calculation-project"
    project_root.mkdir()

    store = factory.build_structure_review_store(
        settings,
        identity,
        project_root=project_root,
        clock=lambda: now,
    )
    store.initialize()
    marker_ref = store.write_artifact(
        content=b"TASK-0196 installed store acceptance\n",
        object_type="runtime_acceptance_marker",
        media_type="text/plain",
        retention_class="permanent",
        producer_ref="task-0196-installed-acceptance",
    )
    signed = store.inspect(marker_ref)

    assert signed.object_ref == marker_ref
    assert signed.retention_class == "permanent"
    assert signed.retain_until is None
    assert store.identity.verify(signed.signing_bytes(), signed.signature_b64)
    project_paths = factory.resolve_structure_review_project_paths(project_root)
    assert project_paths.metadata_database_path.is_file()
    assert project_paths.object_store_root.is_dir()


def test_official_factory_store_round_trips_neb_path_evidence(tmp_path: Path) -> None:
    now = datetime.now(UTC)
    identity = Ed25519SigningIdentity.create(
        tmp_path / "identity.json",
        protector=_Protector(),
        clock=lambda: now,
    )
    project_root = tmp_path / "calculation-project"
    project_root.mkdir()
    store = factory.build_structure_review_store(
        _settings(tmp_path, now),
        identity,
        project_root=project_root,
        clock=lambda: now,
    )
    store.initialize()
    evidence = VaspNebPathEvidence.issue(
        profile_ref=VASP_NEB_STRUCTURE_REVIEW_PROFILE.profile_ref,
        profile_version=VASP_NEB_STRUCTURE_REVIEW_PROFILE.version,
        sequence_semantic_sha256="a" * 64,
        image_ids=("00", "01", "02"),
        image_metrics=tuple(
            VaspNebImageMetric(image_id=image_id) for image_id in ("00", "01", "02")
        ),
        adjacent_steps=(
            VaspNebAdjacentStepMetric(from_image_id="00", to_image_id="01"),
            VaspNebAdjacentStepMetric(from_image_id="01", to_image_id="02"),
        ),
    )

    evidence_ref = store.write(
        content=evidence,
        object_type="vasp_neb_path_evidence",
        schema_id="schema.vasp_neb_path_evidence",
        schema_version="1.0.0",
        revision="1",
    )
    resolved = store.resolve(evidence_ref, "vasp_neb_path_evidence", "1.0.0")

    assert resolved.content == evidence


def test_official_factory_composes_neb_project_qualification_service(
    tmp_path: Path,
) -> None:
    now = datetime.now(UTC)
    identity = Ed25519SigningIdentity.create(
        tmp_path / "identity.json",
        protector=_Protector(),
        clock=lambda: now,
    )
    project_root = tmp_path / "calculation-project"
    project_root.mkdir()
    settings = _settings(tmp_path, now)

    store = factory.build_structure_review_store(
        settings,
        identity,
        project_root=project_root,
        clock=lambda: now,
    )
    service = factory.build_vasp_neb_project_qualification_service(
        settings,
        identity,
        project_root=project_root,
        clock=lambda: now,
    )

    assert isinstance(service, VaspNebProjectQualificationService)
    assert {
        "vasp_neb_execution_input_approval",
        "vasp_resolved_submission",
        "vasp_submission_evidence",
        "vasp_neb_qualification_task_context",
        "vasp_neb_input_qualification_evidence",
        "vasp_neb_observation",
        "vasp_neb_backend_analysis_evidence",
        "vasp_neb_structure_review_binding",
        "vasp_neb_path_quality_assessment",
        "vasp_neb_barrier_qualification_request",
        "vasp_neb_barrier_qualification",
        "vasp_neb_project_qualification_result",
    }.issubset(store.model_types)


def test_structure_review_paths_are_derived_from_each_calculation_project(
    tmp_path: Path,
) -> None:
    first_project = tmp_path / "first-project"
    second_project = tmp_path / "second-project"
    first_project.mkdir()
    second_project.mkdir()

    first = factory.resolve_structure_review_project_paths(first_project)
    second = factory.resolve_structure_review_project_paths(second_project)

    assert first.project_root == first_project.resolve()
    assert second.project_root == second_project.resolve()
    assert first.state_root == first.project_root / ".chem-compute" / "structure-review"
    assert second.state_root == second.project_root / ".chem-compute" / "structure-review"
    assert first.state_root != second.state_root
    for path in (
        first.object_store_root,
        first.metadata_database_path,
        first.render_work_root,
    ):
        assert path.is_relative_to(first.project_root)
    assert r"B:\Chem_Compute" not in str(first)


def test_structure_review_installation_config_contains_no_project_data_root(
    tmp_path: Path,
) -> None:
    settings = _settings(tmp_path, datetime.now(UTC))
    payload = settings.model_dump(mode="json")

    assert payload["installation_root"] == str((tmp_path / "installation").resolve())
    assert {
        "runtime_root",
        "object_store_root",
        "metadata_database_path",
        "render_work_root",
    }.isdisjoint(payload)
    assert r"B:\Chem_Compute" not in str(factory.DEFAULT_CONFIG_PATH)
    assert r"B:\Chem_Compute" not in str(factory.DEFAULT_IDENTITY_PATH)


def test_signed_runtime_state_survives_reconstruction_and_records_receipt(
    tmp_path: Path,
) -> None:
    from chem_compute_core import DomainRef
    from chem_compute_vasp import (
        VaspGeometryReviewProfile,
        VaspStructureReviewCandidateCoordinator,
        VaspStructureReviewDecision,
        VaspStructureReviewLifecycleState,
        VaspStructureReviewTaskContext,
        VaspTaskFamily,
    )

    now = datetime.now(UTC)
    protector = _Protector()
    identity = Ed25519SigningIdentity.create(
        tmp_path / "identity.json",
        protector=protector,
        clock=lambda: now,
    )
    settings = _settings(tmp_path, now)
    project_root = tmp_path / "calculation-project"
    project_root.mkdir()
    task_ref = DomainRef(
        ref_id="task.vasp.runtime-reconstruction.fixture",
        ref_type="calculation_task",
    )
    decision = VaspStructureReviewDecision(
        task_graph_ref=DomainRef(ref_id="task-graph.fixture", ref_type="task_graph"),
        modeling_decision_ref=DomainRef(
            ref_id="modeling-decision.fixture",
            ref_type="modeling_decision",
        ),
        task_family_decision_ref=DomainRef(
            ref_id="task-family-decision.fixture",
            ref_type="vasp_task_family_decision",
        ),
        computational_task_family=VaspTaskFamily.STATIC,
        system_model_type="periodic",
        geometry_review_profile=VaspGeometryReviewProfile.GENERIC,
        task_intent="review the trusted periodic candidate",
    )
    context = VaspStructureReviewTaskContext.issue(
        task_ref=task_ref,
        task_center_readiness_ref=DomainRef(
            ref_id="task-center-readiness.fixture",
            ref_type="task_center_readiness",
        ),
        task_center_readiness_sha256="c" * 64,
        decision=decision,
    )
    preparation_ref = DomainRef(
        ref_id="vasp-structure-review-preparation.reconstruction.fixture",
        ref_type="vasp_structure_review_preparation",
    )

    first_store = factory.build_structure_review_store(
        settings,
        identity,
        project_root=project_root,
        clock=lambda: now,
    )
    first_store.initialize()
    first_state_adapter = factory._SignedVaspStructureReviewProjectState(first_store)
    context_ref = first_state_adapter.register_task_context(context)
    state = VaspStructureReviewLifecycleState(
        task_ref=task_ref,
        task_context_ref=context_ref,
        candidate_ref=DomainRef(
            ref_id=f"vasp-input-candidate.{'d' * 64}",
            ref_type="vasp_input_candidate",
        ),
        candidate_sha256="d" * 64,
        request_id="vasp-structure-review.reconstruction.fixture",
        authority_context_ref=DomainRef(
            ref_id="structure-review-authority-context.reconstruction.fixture",
            ref_type="structure_review_authority_context",
        ),
        preparation_ref=preparation_ref,
    )
    state_ref = first_state_adapter.write_lifecycle_state(
        task_ref=task_ref,
        task_context_ref=context_ref,
        state=state,
        expected_state_ref=None,
    )

    rebuilt_store = factory.build_structure_review_store(
        settings,
        identity,
        project_root=project_root,
        clock=lambda: now,
    )
    rebuilt_store.initialize()
    rebuilt_adapter = factory._SignedVaspStructureReviewProjectState(rebuilt_store)
    resolved_context_ref, resolved_context = rebuilt_adapter.resolve_task_context(task_ref)
    binding = rebuilt_adapter.resolve_lifecycle_state_by_preparation_ref(preparation_ref)

    assert resolved_context_ref == context_ref
    assert resolved_context == context
    assert binding is not None
    assert binding.lifecycle_state_ref == state_ref
    assert binding.state == state

    coordinator = VaspStructureReviewCandidateCoordinator(
        project_state=rebuilt_adapter,
        lifecycle_service=object(),
    )
    receipt_ref = DomainRef(
        ref_id="structure-review-receipt.reconstruction.fixture",
        ref_type="structure_review_receipt",
    )
    completion = coordinator.record_review_receipt(
        preparation_ref=preparation_ref,
        review_receipt_ref=receipt_ref,
    )

    assert completion is not None
    assert completion.state.review_receipt_refs == (receipt_ref,)

    final_store = factory.build_structure_review_store(
        settings,
        identity,
        project_root=project_root,
        clock=lambda: now,
    )
    final_store.initialize()
    final_adapter = factory._SignedVaspStructureReviewProjectState(final_store)
    persisted = final_adapter.read_lifecycle_state(
        task_ref=task_ref,
        task_context_ref=context_ref,
    )
    assert persisted is not None
    assert persisted[1] == completion.state


def test_codex_host_finalize_records_receipt_and_rejects_stale_pre_submit() -> None:
    from types import SimpleNamespace

    from chem_compute_ops.codex_host_structure_reviewer import (
        CodexHostStructureReviewOutput,
    )
    from chem_compute_vasp.structure_review_service import (
        VaspStructureReviewPreparation,
    )

    from chem_compute_core import DomainRef, StructureReviewReplayDocument
    from chem_compute_vasp import VaspStructureReviewPacket

    replay_path = (
        Path(__file__).resolve().parents[3]
        / "fixtures"
        / "core"
        / "structure_review"
        / "complete_pass.json"
    )
    reduction = StructureReviewReplayDocument.model_validate_json(
        replay_path.read_bytes()
    ).reduction_request()
    preparation = VaspStructureReviewPreparation(
        packet=VaspStructureReviewPacket(
            resolved_request=reduction.resolved_request,
            render_backend_evidence=reduction.render_backend_evidence,
            deterministic_findings=reduction.deterministic_findings,
        )
    )
    preparation_ref = DomainRef(
        ref_id="vasp-structure-review-preparation.finalize.fixture",
        ref_type="vasp_structure_review_preparation",
    )
    receipt_ref = DomainRef(
        ref_id="structure-review-receipt.finalize.fixture",
        ref_type="structure_review_receipt",
    )

    class Store:
        def resolve(self, *_args: object) -> object:
            return SimpleNamespace(content=preparation)

    class Service:
        def finalize(self, *_args: object) -> object:
            return SimpleNamespace(review_receipt_ref=receipt_ref)

    class Assembler:
        def assemble(self, _packet: object, _outputs: object) -> dict[str, object]:
            return {}

    class LifecycleRecorder:
        def __init__(self, completion: object | None) -> None:
            self.calls: list[dict[str, object]] = []
            self.completion = completion

        def record_review_receipt(self, **kwargs: object) -> object | None:
            self.calls.append(kwargs)
            return self.completion

    runtime = factory.CodexHostStructureReviewRuntime(
        service=Service(),
        store=Store(),
        assembler=Assembler(),
        model_id="gpt-5.6-sol",
    )
    recorder = LifecycleRecorder(SimpleNamespace())
    runtime._candidate_coordinator = recorder
    output = CodexHostStructureReviewOutput(
        reviewer_role="visual_geometry_reviewer",
        outcome="pass",
        findings=(),
    )

    result = runtime.finalize(preparation_ref, (output,))

    assert result.review_receipt_ref == receipt_ref
    assert recorder.calls == [
        {
            "preparation_ref": preparation_ref,
            "review_receipt_ref": receipt_ref,
        }
    ]

    runtime._candidate_coordinator = LifecycleRecorder(None)
    with pytest.raises(
        factory.StructureReviewBootstrapError,
        match="structure_review_lifecycle_state_not_current",
    ):
        runtime.finalize(preparation_ref, (output,))


def test_codex_host_runtime_registers_and_qualifies_neb_project() -> None:
    task_ref = DomainRef(
        ref_id="task.vasp.neb.runtime-fixture",
        ref_type="calculation_task",
    )
    context = SimpleNamespace(task_ref=task_ref)
    context_ref = DomainRef(
        ref_id="vasp-neb-qualification-context.runtime-fixture",
        ref_type="vasp_neb_qualification_task_context",
    )
    result = SimpleNamespace(status="internal_review_candidate")

    class Authority:
        def __init__(self) -> None:
            self.contexts: list[object] = []

        def register_neb_qualification_context(self, value: object) -> DomainRef:
            self.contexts.append(value)
            return context_ref

    class QualificationService:
        def __init__(self) -> None:
            self.task_refs: list[DomainRef] = []

        def qualify(self, value: DomainRef) -> object:
            self.task_refs.append(value)
            return result

    authority = Authority()
    qualification_service = QualificationService()
    runtime = factory.CodexHostStructureReviewRuntime(
        service=SimpleNamespace(),
        store=SimpleNamespace(),
        assembler=SimpleNamespace(),
        model_id="gpt-5.6-sol",
        neb_qualification_authority=authority,
        neb_qualification_service=qualification_service,
    )

    registered = runtime.register_neb_qualification_context(context)
    qualified = runtime.qualify_neb_project(task_ref)

    assert registered == context_ref
    assert authority.contexts == [context]
    assert qualified is result
    assert qualification_service.task_refs == [task_ref]


def _settings(tmp_path: Path, now: datetime) -> factory.StructureReviewRuntimeSettings:
    installation_root = (tmp_path / "installation").resolve()
    installation_root.mkdir(exist_ok=True)
    install_manifest = installation_root / "install-manifest.json"
    install_manifest.write_text('{"fixture":true}\n', encoding="utf-8")
    from hashlib import sha256

    manifest_sha256 = sha256(install_manifest.read_bytes()).hexdigest()
    profile_id = "structure-review-artifacts.factory-test"
    ticket = AuthorizationTicketModel(
        authorization_ticket_id="authorization.task-0196.factory-test",
        approval_decision_ref="approval.task-0196.factory-test",
        side_effect_level=SideEffectLevel.P3,
        allowed_actions=["object_store.write"],
        runner_profile_refs=[profile_id],
        resource_limits={"storage_bytes": 100_000_000},
        target_environment="local",
        stop_conditions=["factory test paths only"],
        expires_at=now + timedelta(days=30),
    )
    return factory.StructureReviewRuntimeSettings.issue(
        source_commit="a" * 40,
        source_dirty_tree_sha256="b" * 64,
        installation_root=installation_root,
        install_manifest_path=install_manifest,
        install_manifest_sha256=manifest_sha256,
        main_python_executable=Path(sys.executable),
        ovito_python_executable=Path(sys.executable),
        render_python_executable=Path(sys.executable),
        object_store_profile_id=profile_id,
        metadata_profile_id="structure-review-metadata.factory-test",
        namespace_id="structure-review-factory-test",
        authorization_ticket=ticket,
        task_family="generic",
        task_intent="manual periodic structure engineering review",
        operator="Codex test",
        purpose="TASK-0196 no-side-effect factory preflight",
        issued_at=now - timedelta(minutes=1),
        valid_until=now + timedelta(days=20),
        reviewer_authority_valid_until=now + timedelta(days=30),
    )
