"""Recover original signed VASP history through the public parser in a fresh process."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from importlib import import_module
from pathlib import Path
from types import SimpleNamespace

import _vasp_submission_output_cases as output_cases
import _vasp_submission_parser_cases as parser_cases
import _vasp_submission_runtime_cases as runtime_cases
import pytest
import test_structure_review_factory as review_cases
import test_vasp_submission_local_parse as local_cases
import test_vasp_submission_offline_source as offline_cases
from chem_compute_core.execution_mode import execution_mode_scope
from chem_compute_ops.structure_review_store import Ed25519SigningIdentity
from tools.mcp import structure_review_factory as review_factory
from tools.mcp import vasp_submission_factory as factory

_CONFIG_LOADER = factory.load_signed_runtime_config
_AUTHORITY_RESOLVER = factory._resolve_project_submission_authority
_PROFILE_SELECTOR = factory._select_project_submission_runtime
_READ_RUNTIME_LOADER = factory._load_structure_review_runtime_for_read
_HISTORICAL_VALIDATOR = factory._validate_materialized_runtime

original_submission_case = output_cases.original_submission_case
raw_outputs_case = output_cases.outputs_case
local_materialization_hook = local_cases.local_materialization_hook


@pytest.fixture
def local_parse_case(parse_case, monkeypatch, local_materialization_hook):
    """Allow the signed positive case to finish its full evidence-chain checks."""
    auth = import_module("servers.authorization")
    issue = auth.authorization_create_project_lease

    def preparation_lease(arguments):
        signed_archive = arguments.get("lease_id") == "fixture.original-local-parse.archive"
        result = issue({**arguments, "ttl_seconds": 3600} if signed_archive else arguments)
        if signed_archive:
            lease = result["lease"]
            for key in (
                "target", "engines", "allowed_operations", "runner_profile_refs",
                "resource_limits", "expected_artifacts",
            ):
                assert lease[key] == arguments[key]
            assert lease["project_root"] == str(Path(arguments["project_root"]).resolve())
            assert datetime.fromisoformat(lease["expires_at"]) - datetime.fromisoformat(
                lease["created_at"]
            ) == timedelta(hours=1)
            checked = auth.authorization_check_project_lease({
                **arguments, "lease_path": result["lease_path"], "engine": "vasp",
                "operation": "archive",
            })
            assert checked["status"] == "authorized", checked
        return result

    with monkeypatch.context() as preparation:
        preparation.setattr(auth, "authorization_create_project_lease", preparation_lease)
        return local_cases.local_parse_case.__wrapped__(
            parse_case, monkeypatch, local_materialization_hook
        )


@pytest.fixture
def submission_case(request, monkeypatch, tmp_path):
    case = parser_cases.submission_case.__wrapped__(request, monkeypatch)
    resolved = case.service._resolver.resolve(case.request)
    resolved = resolved.model_copy(
        update={
            "remote_namespace": case.service._staging.expected_staged_manifest.namespace,
            "authorization": resolved.authorization.model_copy(
                update={
                    "allowed_actions": ["run.submit", "run.observe", "run.collect"],
                    "allowed_commands": ["sbatch submit.sh", "squeue *", "sacct *", "python3 *"],
                }
            ),
        }
    )
    case.service._resolver.resolved = resolved
    project = tmp_path.resolve()
    settings = runtime_cases._settings(tmp_path)
    transport_profile = case.runner.transport_profile.model_copy(
        update={"ssh_executable": str(settings.installation_root / "bin" / "ssh.exe")}
    )
    case.runner.transport_profile = transport_profile
    case.executor.transport_profile = transport_profile
    now = datetime.now(UTC)
    historical = case.service._clock()
    review = review_cases._settings(tmp_path, now)
    review = offline_cases._reissue(
        review, issued_at=historical - timedelta(minutes=1), valid_until=now + timedelta(days=1)
    )
    identity_path = tmp_path / "review-identity.json"
    identity = Ed25519SigningIdentity.create(
        identity_path, protector=runtime_cases._Protector(), clock=lambda: historical
    )
    review_factory.write_signed_runtime_config(
        settings.structure_review_runtime_config_path,
        review_factory.issue_signed_runtime_config(review, identity),
        replace=True,
    )
    settings = offline_cases._reissue(
        settings,
        transport_profile=transport_profile,
        issued_at=historical - timedelta(minutes=1),
        valid_until=now + timedelta(days=1),
        object_store_authorization_ticket=settings.object_store_authorization_ticket.model_copy(
            update={"expires_at": now + timedelta(days=2)}
        ),
        catalog_authority_ticket=settings.catalog_authority_ticket.model_copy(
            update={"expires_at": now + timedelta(days=2)}
        ),
        structure_review_runtime_config_sha256=sha256(
            settings.structure_review_runtime_config_path.read_bytes()
        ).hexdigest(),
    )
    config_path = tmp_path / "vasp-runtime.json"
    factory.write_signed_runtime_config(
        config_path, factory.issue_signed_runtime_config(settings, identity)
    )
    store = review_factory.build_structure_review_store(review, identity, project_root=project)
    store.initialize()
    resolved_ref = store.write(
        content=resolved,
        object_type="vasp_resolved_submission",
        schema_id="schema.vasp_resolved_submission",
        schema_version="1.0.0",
        revision="1",
    )
    store.bind_vasp_submission(
        request_locator=case.request.submission_locator,
        request_ref=case.request.submission_ref,
        resolved_submission_ref=resolved_ref,
    )
    case.service._evidence_writer = factory._SignedStoreVaspSubmissionEvidenceWriter(
        store=store, request=case.request, resolved_ref=resolved_ref
    )
    case.signed_history = SimpleNamespace(
        project=project,
        settings=settings,
        review=review,
        identity=identity,
        identity_path=identity_path,
        config_path=config_path,
        resolved_ref=resolved_ref,
    )
    return case


@pytest.fixture
def outputs_case(raw_outputs_case, monkeypatch):
    case = raw_outputs_case
    history = case.signed_history
    database = history.project / ".chem-compute" / "vasp-submission" / "state.sqlite3"
    database.parent.mkdir(parents=True)
    shutil.copyfile(case.output_database, database)
    case.project, case.output_database = history.project, database
    monkeypatch.setenv(factory.CONFIG_PATH_ENV, str(history.config_path))
    monkeypatch.setenv(
        review_factory.CONFIG_PATH_ENV, str(history.settings.structure_review_runtime_config_path)
    )
    monkeypatch.setenv(review_factory.IDENTITY_PATH_ENV, str(history.identity_path))
    runtime_bootstrap = sys.modules[_READ_RUNTIME_LOADER.__module__]
    monkeypatch.setattr(runtime_bootstrap, "WindowsDpapiProtector", runtime_cases._Protector)
    monkeypatch.setattr(factory, "load_signed_runtime_config", _CONFIG_LOADER)
    monkeypatch.setattr(factory, "_resolve_project_submission_authority", _AUTHORITY_RESOLVER)
    monkeypatch.setattr(factory, "_select_project_submission_runtime", _PROFILE_SELECTOR)
    checkpoint_store = runtime_cases._InMemoryCheckpointStore()
    monkeypatch.setattr(factory, "_catalog_authority_store", lambda _settings: checkpoint_store)
    monkeypatch.setattr(factory, "_load_structure_review_runtime_for_read", _READ_RUNTIME_LOADER)
    monkeypatch.setattr(factory, "_validate_materialized_runtime", _HISTORICAL_VALIDATOR)
    # Preparation uses the existing fake transport and installed-runtime boundary;
    # signed configuration, project authority and profile selection remain real.
    monkeypatch.setattr(factory, "_load_structure_review_runtime", _READ_RUNTIME_LOADER)
    case.project_authority = _AUTHORITY_RESOLVER(
        case.request, review_settings=history.review, review_identity=history.identity
    )
    resolved, settings = case.project_authority.resolved, history.settings
    staged = factory._staged_manifest(
        resolved.expected_local_manifest, namespace=resolved.remote_namespace
    )
    profile = factory.VaspSubmissionRuntimeProfile.issue(
        project_root=case.project_authority.project_root,
        request_id=case.request.request_id,
        request_locator=case.request.submission_locator,
        submission_ref=case.request.submission_ref,
        resolved_submission_ref=history.resolved_ref,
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
        issued_at=case.evidence.recorded_at - timedelta(minutes=1),
        valid_until=resolved.authorization.expires_at - timedelta(seconds=1),
    )
    # The append-only catalog is the only active profile source.
    record = factory.append_signed_runtime_profile(
        factory._runtime_profile_catalog_path(case.project_authority.project_root),
        profile=profile,
        identity=history.identity,
    )
    factory._advance_runtime_profile_catalog_authority(
        checkpoint_store,
        partition_head=None,
        partition_key=factory._runtime_profile_catalog_partition_key(
            case.project_authority.project_root
        ),
        record=record,
    )
    assert case.original.evidence_ref.startswith(
        "structure-review-evidence.vasp_submission_evidence."
    )
    return case


@pytest.fixture
def parse_case(outputs_case, monkeypatch):
    return parser_cases.parse_case.__wrapped__(outputs_case, monkeypatch)


def _restart(case, parsed, tmp_path):
    # The child receives only the public request. All authority and signed objects
    # must be discovered from retained files, never serialized fixture authorities.
    payload = tmp_path / "signed-restart-input.json"
    payload.write_text(json.dumps(parsed["replay_request"]), encoding="utf-8")
    script = tmp_path / "signed-restart.py"
    script.write_text(
        """import json,sys
from pathlib import Path
sys.path.insert(0,sys.argv[2])
import vasp_submission_factory as factory
from chem_compute_core.execution_mode import execution_mode_scope
from chem_compute_ops.local_artifact_store import LocalArtifactStoreAdapter
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore
from chem_compute_ops.structure_review_store import SignedStructureReviewStore
class Protector:
    prefix=b'vasp-submission-factory-test:'
    def unprotect(self,value):
        if not value.startswith(self.prefix):
            raise ValueError('invalid protected test identity')
        return bytes(item ^ 0x4D for item in value.removeprefix(self.prefix))
runtime_bootstrap=sys.modules[factory._load_structure_review_runtime_for_read.__module__]
runtime_bootstrap.WindowsDpapiProtector=Protector
def forbidden(*args,**kwargs):
    raise AssertionError('signed local recovery attempted transport or persistent write')
factory.OpenSshRemoteCommandExecutor=forbidden
factory._load_structure_review_runtime=forbidden
factory._validate_installed_runtime=forbidden
LocalArtifactStoreAdapter.write=forbidden
SqliteDurableStateStore.compare_and_set=forbidden
SignedStructureReviewStore.initialize=forbidden
SignedStructureReviewStore.write=forbidden
SignedStructureReviewStore.bind_vasp_submission=forbidden
SignedStructureReviewStore.record_vasp_submission_evidence_ref=forbidden
initialize=SqliteDurableStateStore.__init__
def readonly(self,*args,**kwargs):
    assert kwargs.get('read_only') is True
    return initialize(self,*args,**kwargs)
SqliteDurableStateStore.__init__=readonly
import chem_mcp_server as server
with execution_mode_scope('assist'):
    result=server.chem_compute_real_run_parse({'engine':'vasp','parser':'vasp_submission',
        'submission_output':json.loads(Path(sys.argv[1]).read_text()),'execute':True})
print(json.dumps(result))
""",
        encoding="utf-8",
    )
    before = parser_cases._files(case.project)
    run = subprocess.run(
        [sys.executable, str(script), str(payload), str(Path(factory.__file__).parent)],
        capture_output=True,
        text=True,
        env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
        timeout=120,
    )
    assert run.returncode == 0, run.stdout + run.stderr
    result = json.loads(run.stdout)
    assert result["status"] == "parsed", result
    for field in (
        "parser_receipt",
        "parse_sha256",
        "materialized_source_sha256",
        "materialization_refs",
    ):
        assert result[field] == parsed[field], field
    local_cases._readonly(result)
    assert result["temporary_snapshot_removed"]
    assert parser_cases._files(case.project) == before


def test_signed_original_history_reaches_actual_parser_and_public_new_process(
    local_parse_case, monkeypatch, tmp_path
):
    case = local_parse_case
    local_cases._forbid_persistent_and_remote(case, monkeypatch)
    before = parser_cases._files(case.project)
    with execution_mode_scope("assist"):
        parsed = case.server.chem_compute_real_run_parse(
            {
                "engine": "vasp",
                "parser": "vasp_submission",
                "submission_output": case.local_payload,
                "execute": True,
            }
        )
    assert parsed["status"] == "parsed", parsed
    assert parsed["parser_package"]["parsed_result"]["parser_id"] == "vasp.output.real_directory.v2"
    assert parsed["parser_package"]["parser_quality_gate"]["status"] == "pass"
    assert (
        parsed["parser_package"]["artifact_receipts"]
        == case.collected["collection"]["artifact_bundle"]["artifacts"]
    )
    local_cases._readonly(parsed)
    assert parser_cases._files(case.project) == before
    _restart(case, parsed, tmp_path)
