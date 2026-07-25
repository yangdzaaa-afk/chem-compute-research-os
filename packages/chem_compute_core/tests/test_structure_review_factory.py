from __future__ import annotations

import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from chem_compute_ops.structure_review_store import Ed25519SigningIdentity
from tools.mcp import structure_review_factory as factory

from chem_compute_core import AuthorizationTicketModel, SideEffectLevel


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


def test_official_factory_defaults_to_codex_host_without_api_key(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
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
        factory,
        "build_openai_client",
        lambda **_kwargs: pytest.fail("default Codex host runtime must not build an API client"),
    )

    runtime = factory.build_structure_review_service(project_root)
    project_paths = factory.resolve_structure_review_project_paths(project_root)

    assert runtime.provider_id == "codex.host"
    assert runtime.model_id == "gpt-5.6-sol"
    assert callable(runtime.prepare)
    assert callable(runtime.finalize)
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
