"""Historical reads retain signed trust without installed execution dependencies."""

from __future__ import annotations

import json
import shutil
from datetime import UTC, datetime, timedelta
from hashlib import sha256

import _vasp_submission_output_cases as output_fixtures
import _vasp_submission_runtime_cases as runtime_fixtures
import pytest
import test_structure_review_factory as review_fixtures
from chem_compute_ops.structure_review_store import Ed25519SigningIdentity
from tools.mcp import structure_review_factory as review_factory
from tools.mcp import vasp_submission_factory as factory

_CONFIG_LOADER = factory.load_signed_runtime_config
_RUNTIME_VALIDATOR = factory._validate_materialized_runtime
_PROFILE_SELECTOR = factory._select_project_submission_runtime
_INSTALLED_VALIDATOR = factory._validate_installed_runtime

original_submission_case = output_fixtures.original_submission_case
outputs_case = output_fixtures.outputs_case


@pytest.fixture
def submission_case(request, tmp_path):
    case = request.getfixturevalue("original_submission_case")
    profile = case.runner.transport_profile.model_copy(
        update={"ssh_executable": str(tmp_path / "installation" / "bin" / "ssh.exe")}
    )
    case.runner.transport_profile = profile
    case.executor.transport_profile = profile
    return case


def _reissue(settings, **updates):
    values = {
        name: getattr(settings, name)
        for name in type(settings).model_fields
        if name not in {"schema_version", "config_id", "runtime_fingerprint_sha256"}
    }
    return type(settings).issue(**(values | updates))


@pytest.fixture
def offline_configs(tmp_path, monkeypatch):
    recorded_at = runtime_fixtures._NOW
    settings = runtime_fixtures._settings(tmp_path)
    review = review_fixtures._settings(tmp_path, recorded_at)
    review = _reissue(
        review,
        main_python_executable=tmp_path / "removed-python",
        ovito_python_executable=tmp_path / "removed-ovito",
        render_python_executable=tmp_path / "removed-renderer",
    )
    identity = Ed25519SigningIdentity.create(
        tmp_path / "review-identity.json",
        protector=runtime_fixtures._Protector(),
        clock=lambda: recorded_at,
    )
    review_path = settings.structure_review_runtime_config_path
    review_factory.write_signed_runtime_config(
        review_path, review_factory.issue_signed_runtime_config(review, identity), replace=True
    )
    settings = _reissue(
        settings,
        structure_review_runtime_config_sha256=sha256(review_path.read_bytes()).hexdigest(),
        main_python_executable=tmp_path / "removed-python",
    )
    config_path = tmp_path / "vasp-runtime.json"
    factory.write_signed_runtime_config(
        config_path, factory.issue_signed_runtime_config(settings, identity)
    )
    monkeypatch.setenv(review_factory.CONFIG_PATH_ENV, str(review_path))
    for path in (
        settings.install_manifest_path,
        settings.production_identity_path,
        settings.object_store_credentials_path,
        settings.scp_executable,
        settings.installation_root / "bin" / "ssh.exe",
    ):
        path.unlink()
    return settings, review, identity, config_path, recorded_at


def test_historical_signed_configs_survive_removed_execution_dependencies(offline_configs):
    settings, review, identity, config_path, recorded_at = offline_configs
    assert factory.load_signed_runtime_config(config_path, identity).settings == settings
    assert (
        review_factory.load_signed_runtime_config(
            settings.structure_review_runtime_config_path, identity
        ).settings
        == review
    )
    with pytest.raises(factory.VaspSubmissionBootstrapError):
        factory._validate_installed_runtime(settings, review_settings=review)
    factory._validate_materialized_runtime(
        settings, review_settings=review, recorded_at=recorded_at
    )


@pytest.mark.parametrize("kind", ["signature", "content"])
def test_offline_config_loader_still_rejects_tampering(offline_configs, kind):
    _, _, identity, config_path, _ = offline_configs
    payload = json.loads(config_path.read_text())
    if kind == "signature":
        signature = payload["signature_b64"]
        payload["signature_b64"] = ("A" if signature[0] != "A" else "B") + signature[1:]
    else:
        payload["settings"]["purpose"] = "substituted offline configuration"
    config_path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(factory.VaspSubmissionBootstrapError):
        factory.load_signed_runtime_config(config_path, identity)


@pytest.mark.parametrize("kind", ["review_hash", "review_path", "installation_root"])
def test_offline_validation_preserves_original_runtime_binding(
    offline_configs, tmp_path, monkeypatch, kind
):
    settings, review, _, _, recorded_at = offline_configs
    if kind == "review_hash":
        settings.structure_review_runtime_config_path.write_text("{}", encoding="utf-8")
    elif kind == "review_path":
        copied = tmp_path / "substituted-review.json"
        copied.write_bytes(settings.structure_review_runtime_config_path.read_bytes())
        monkeypatch.setenv(review_factory.CONFIG_PATH_ENV, str(copied))
    else:
        review = _reissue(
            review,
            installation_root=tmp_path / "other-installation",
            install_manifest_path=tmp_path / "other-installation" / "manifest.json",
        )
    with pytest.raises(factory.VaspSubmissionBootstrapError):
        factory._validate_materialized_runtime(
            settings, review_settings=review, recorded_at=recorded_at
        )


@pytest.mark.parametrize("offset", [timedelta(minutes=-2), timedelta(days=2)])
def test_offline_validation_rejects_execution_outside_original_validity(offline_configs, offset):
    settings, review, _, _, recorded_at = offline_configs
    with pytest.raises(factory.VaspSubmissionBootstrapError):
        factory._validate_materialized_runtime(
            settings, review_settings=review, recorded_at=recorded_at + offset
        )


@pytest.mark.parametrize("kind", ["naive", "future", "expired_review_ticket"])
def test_offline_validation_rejects_invalid_history_anchor(offline_configs, kind):
    settings, review, _, _, recorded_at = offline_configs
    if kind == "naive":
        recorded_at = recorded_at.replace(tzinfo=None)
    elif kind == "future":
        recorded_at = datetime.now(UTC) + timedelta(days=1)
    else:
        review = review.model_copy(
            update={
                "authorization_ticket": review.authorization_ticket.model_copy(
                    update={"expires_at": recorded_at - timedelta(seconds=1)}
                )
            }
        )
    with pytest.raises((factory.VaspSubmissionBootstrapError, ValueError)):
        factory._validate_materialized_runtime(
            settings, review_settings=review, recorded_at=recorded_at
        )


def test_historical_profile_selection_checks_signature_time_and_binding(tmp_path):
    identity, project, source, profile = runtime_fixtures._runtime_profile_fixture(tmp_path)
    signed = factory.issue_signed_runtime_profile_index(
        project_root=project, profiles=(profile,), identity=identity
    )
    path = project / factory.RUNTIME_PROFILE_INDEX_FILENAME
    factory.write_signed_runtime_profile_index(path, signed)
    loaded = factory.load_signed_runtime_profile_index(path, identity)
    request = factory.VaspSubmissionLocatorRequest(
        request_id=profile.request_id,
        submission_locator=str(source),
        submission_ref=profile.submission_ref,
    )
    bindings = runtime_fixtures._selector_bindings(
        profile, project_root=project, now=profile.issued_at + timedelta(seconds=1)
    )
    assert (
        factory.select_vasp_submission_runtime_profile(
            loaded, identity=identity, request=request, **bindings
        )
        == profile
    )
    for drift in (
        {"now": profile.valid_until},
        {"now": profile.issued_at - timedelta(seconds=1)},
        {"runner_profile_ref": "substituted-runner"},
        {"source_manifest_sha256": "f" * 64},
    ):
        with pytest.raises(factory.VaspSubmissionBootstrapError):
            factory.select_vasp_submission_runtime_profile(
                loaded, identity=identity, request=request, **(bindings | drift)
            )


def test_materialized_builder_reads_original_state_without_transport(
    outputs_case, offline_configs, tmp_path, monkeypatch
):
    case = outputs_case
    settings, review, identity, config_path, _ = offline_configs
    recorded_at = case.evidence.recorded_at
    review = _reissue(
        review,
        issued_at=recorded_at - timedelta(minutes=1),
        valid_until=recorded_at + timedelta(days=1),
    )
    review_factory.write_signed_runtime_config(
        settings.structure_review_runtime_config_path,
        review_factory.issue_signed_runtime_config(review, identity),
        replace=True,
    )
    settings = _reissue(
        settings,
        transport_profile=case.runner.transport_profile,
        issued_at=recorded_at - timedelta(minutes=1),
        valid_until=recorded_at + timedelta(days=1),
        structure_review_runtime_config_sha256=sha256(
            settings.structure_review_runtime_config_path.read_bytes()
        ).hexdigest(),
    )
    factory.write_signed_runtime_config(
        config_path, factory.issue_signed_runtime_config(settings, identity), replace=True
    )
    monkeypatch.setenv(factory.CONFIG_PATH_ENV, str(config_path))
    monkeypatch.setattr(factory, "load_signed_runtime_config", _CONFIG_LOADER)
    monkeypatch.setattr(factory, "_validate_materialized_runtime", _RUNTIME_VALIDATOR)
    monkeypatch.setattr(factory, "_select_project_submission_runtime", _PROFILE_SELECTOR)
    monkeypatch.setattr(
        factory, "_load_structure_review_runtime_for_read", lambda: (review, identity)
    )

    # The synthetic authority resolver remains mocked; config and profile trust do not.
    project = tmp_path.resolve()
    database = project / ".chem-compute" / "vasp-submission" / "state.sqlite3"
    database.parent.mkdir(parents=True)
    shutil.copyfile(case.output_database, database)
    case.project_authority.project_root = project
    resolved = case.project_authority.resolved
    staged = factory._staged_manifest(
        resolved.expected_local_manifest, namespace=resolved.remote_namespace
    )
    profile = factory.VaspSubmissionRuntimeProfile.issue(
        project_root=project,
        request_id=case.request.request_id,
        request_locator=case.request.submission_locator,
        submission_ref=case.request.submission_ref,
        resolved_submission_ref=case.project_authority.resolved_ref,
        campaign_id=resolved.campaign_id,
        task_key=resolved.task_key,
        source_manifest_sha256=resolved.expected_local_manifest.content_sha256,
        staged_manifest_sha256=staged.content_sha256,
        remote_namespace=resolved.remote_namespace,
        object_namespace=f"vasp-{resolved.expected_local_manifest.content_sha256}",
        authorization_ref=resolved.authorization.ref(),
        authorization_sha256=factory._authorization_sha256(resolved.authorization),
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
        issued_at=recorded_at - timedelta(minutes=1),
        valid_until=recorded_at + timedelta(minutes=1),
    )
    # The append-only catalog is the only active profile source; the legacy
    # index is intentionally no longer read.
    factory.append_signed_runtime_profile(
        factory._runtime_profile_catalog_path(project),
        profile=profile,
        identity=identity,
    )

    # Reading historical results must outlive all original execution windows.
    after_expiry = max(
        settings.valid_until,
        review.valid_until,
        profile.valid_until,
        resolved.authorization.expires_at,
    ) + timedelta(days=1)

    class AfterExpiry(datetime):
        @classmethod
        def now(cls, tz=None):
            return after_expiry.astimezone(tz)

    monkeypatch.setattr(factory, "datetime", AfterExpiry)
    with pytest.raises(factory.VaspSubmissionBootstrapError, match="runtime_config_stale"):
        _INSTALLED_VALIDATOR(settings, review_settings=review)

    def forbidden_transport(*args, **kwargs):
        pytest.fail("offline source constructed a remote transport")

    monkeypatch.setattr(factory, "OpenSshRemoteCommandExecutor", forbidden_transport)
    before = database.read_bytes()
    source = factory.build_vasp_materialized_output_source(case.request)
    assert source.submission == case.original
    assert source.state_database == database
    assert database.read_bytes() == before
    with pytest.raises(factory.VaspSubmissionBootstrapError, match="transport_forbidden"):
        source.runner.executor.run("squeue")
