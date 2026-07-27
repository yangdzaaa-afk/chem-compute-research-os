from __future__ import annotations

import base64
import json
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import pytest
from _mcp_test_helpers import ROOT
from tools.mcp import structure_review_factory
from tools.mcp import structure_review_runtime_deployment as deployment_module
from tools.mcp.structure_review_runtime_deployment import (
    DeploymentFileDigest,
    PythonRuntimeObservation,
    StructureReviewDeploymentAuthorization,
    StructureReviewDeploymentError,
    StructureReviewDeploymentPlan,
    StructureReviewPreflightProbe,
    assemble_preflight_report,
    canonical_json_bytes,
    collect_preflight_probe,
    materialize_runtime,
)

from chem_compute_ops import Ed25519SigningIdentity

_NOW = datetime(2026, 7, 25, 12, 0, tzinfo=UTC)


def test_v2_deployment_plan_remains_canonical_after_update_contract_added() -> None:
    path = (
        ROOT
        / "examples"
        / "compute_authorizations"
        / "task-0196-structure-review-deployment-plan-v13-staging.json"
    )

    plan = deployment_module.load_deployment_plan(path)

    assert plan.schema_version == "chem_compute_mcp.structure_review_deployment_plan.v2"
    assert plan.allow_independent_install_update is False
    assert plan.update_codex_config is True
    assert plan.plan_sha256 == "e036f41d024530fdb591129e42bcb6acf294b2a04a501df2a5341bf2ca43848e"


def test_deployment_plan_supports_task_scoped_ordered_neb_acceptance(
    tmp_path: Path,
) -> None:
    values = _plan(tmp_path).model_dump(mode="python")
    values.update(
        {
            "authorization_id": "auth.task-0199.installed-neb-test",
            "task_id": "TASK-0199",
            "acceptance_scenario": "ordered_neb",
            "purpose": "TASK-0199 installed ordered NEB acceptance",
        }
    )

    plan = StructureReviewDeploymentPlan.model_validate(values)

    assert plan.task_id == "TASK-0199"
    assert plan.acceptance_scenario == "ordered_neb"
    assert plan.model_dump(mode="json")["acceptance_scenario"] == "ordered_neb"
    with pytest.raises(ValueError, match="task ID"):
        StructureReviewDeploymentPlan.model_validate({**values, "task_id": "task-0199"})


def test_deployment_plan_supports_installed_neb_project_qualification(
    tmp_path: Path,
) -> None:
    values = _plan(tmp_path).model_dump(mode="python")
    values.update(
        {
            "authorization_id": "auth.task-0203.installed-neb-project-test",
            "task_id": "TASK-0203",
            "acceptance_scenario": "ordered_neb_qualification",
            "purpose": "TASK-0203 installed task-ref NEB qualification acceptance",
        }
    )

    plan = StructureReviewDeploymentPlan.model_validate(values)

    assert plan.task_id == "TASK-0203"
    assert plan.acceptance_scenario == "ordered_neb_qualification"
    assert plan.model_dump(mode="json")["acceptance_scenario"] == ("ordered_neb_qualification")


def test_structure_review_preflight_report_is_byte_deterministic(tmp_path: Path) -> None:
    plan = _plan(tmp_path)
    probe = StructureReviewPreflightProbe(
        source_commit="a" * 40,
        source_dirty_tree_sha256="b" * 64,
        source_files=(
            DeploymentFileDigest(
                relative_path="packages/chem_compute_core/src/chem_compute_core/__init__.py",
                sha256="c" * 64,
                byte_size=42,
            ),
        ),
        python_runtimes=(
            PythonRuntimeObservation(
                runtime_id="main",
                executable=plan.main_python_executable,
                versions=(
                    ("ase", "3.29.0"),
                    ("cryptography", "46.0.5"),
                    ("openai", None),
                    ("pyvista", "0.48.4"),
                    ("vtk", "9.6.2"),
                ),
            ),
            PythonRuntimeObservation(
                runtime_id="ovito",
                executable=plan.ovito_python_executable,
                versions=(("ovito", "3.15.5"),),
            ),
        ),
        installation_root_exists=False,
        api_credential_present=False,
    )

    first = assemble_preflight_report(plan, probe)
    second = assemble_preflight_report(plan, probe)
    first_bytes = canonical_json_bytes(first.model_dump(mode="json")) + b"\n"
    second_bytes = canonical_json_bytes(second.model_dump(mode="json")) + b"\n"

    assert first.status == "ready"
    assert first.blockers == ()
    assert first.dependency_install_required == (
        "cryptography==49.0.0",
        "openai==2.48.0",
    )
    assert first.live_model_acceptance_ready is False
    assert first_bytes == second_bytes
    assert sha256(first_bytes).hexdigest() == sha256(second_bytes).hexdigest()
    assert b"api" not in first_bytes.lower()


def test_structure_review_preflight_uses_empty_hash_for_missing_isolated_config(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plan = _plan(tmp_path)
    source_files = (
        DeploymentFileDigest(
            relative_path="packages/chem_compute_core/src/chem_compute_core/__init__.py",
            sha256="c" * 64,
            byte_size=42,
        ),
    )
    monkeypatch.setattr(
        deployment_module,
        "_collect_source_file_digests",
        lambda _plan: source_files,
    )

    probe = collect_preflight_probe(
        plan,
        git_state_provider=lambda _root, _files: ("a" * 40, "b" * 64),
        runtime_probe=lambda runtime_id, executable, requirements: PythonRuntimeObservation(
            runtime_id=runtime_id,
            executable=executable,
            versions=requirements,
        ),
        api_credential_present=False,
    )

    assert not plan.codex_config_path.exists()
    assert probe.codex_config_sha256 == sha256(b"").hexdigest()


def test_structure_review_preflight_blocks_unplanned_runtime_drift(tmp_path: Path) -> None:
    plan = _plan(tmp_path)
    probe = StructureReviewPreflightProbe(
        source_commit="a" * 40,
        source_dirty_tree_sha256="b" * 64,
        source_files=(),
        python_runtimes=(
            PythonRuntimeObservation(
                runtime_id="main",
                executable=plan.main_python_executable,
                versions=(
                    ("ase", "3.29.0"),
                    ("cryptography", "49.0.0"),
                    ("openai", "2.48.0"),
                    ("pyvista", "0.47.0"),
                    ("vtk", "9.6.2"),
                ),
            ),
            PythonRuntimeObservation(
                runtime_id="ovito",
                executable=plan.ovito_python_executable,
                versions=(("ovito", "3.15.5"),),
            ),
        ),
        installation_root_exists=True,
        api_credential_present=True,
    )

    report = assemble_preflight_report(plan, probe)

    assert report.status == "blocked"
    assert report.blockers == (
        "installation_root_already_exists",
        "runtime_version_mismatch:main:pyvista:expected=0.48.4:actual=0.47.0",
        "source_snapshot_empty",
    )


def test_structure_review_preflight_allows_explicit_legacy_bridge_migration(
    tmp_path: Path,
) -> None:
    plan = _plan(tmp_path).model_copy(update={"allow_legacy_bridge_migration": True})
    probe = StructureReviewPreflightProbe(
        source_commit="a" * 40,
        source_dirty_tree_sha256="b" * 64,
        source_files=(
            DeploymentFileDigest(
                relative_path="packages/chem_compute_core/src/chem_compute_core/__init__.py",
                sha256="c" * 64,
                byte_size=42,
            ),
        ),
        python_runtimes=(
            PythonRuntimeObservation(
                runtime_id="main",
                executable=plan.main_python_executable,
                versions=plan.main_runtime_requirements,
            ),
            PythonRuntimeObservation(
                runtime_id="ovito",
                executable=plan.ovito_python_executable,
                versions=plan.ovito_runtime_requirements,
            ),
        ),
        installation_root_exists=True,
        legacy_bridge_detected=True,
        api_credential_present=False,
    )

    report = assemble_preflight_report(plan, probe)

    assert report.status == "ready"
    assert report.blockers == ()
    assert report.installation_mode == "legacy_bridge_migration"
    assert report.provider_id == "codex.host"
    assert report.live_model_acceptance_ready is True


def test_structure_review_preflight_allows_bound_independent_install_update(
    tmp_path: Path,
) -> None:
    base_plan = _plan(tmp_path)
    base_plan.installation_root.mkdir(parents=True)
    (base_plan.installation_root / "packages").mkdir()
    (base_plan.installation_root / "tools").mkdir()
    manifest_path = base_plan.installation_root / "install-manifest.json"
    identity_path = base_plan.installation_root / "identity" / "structure-review-ed25519.json"
    runtime_config_path = base_plan.installation_root / "config" / "structure-review-runtime.json"
    manifest_path.write_bytes(
        b'{"schema_version":"chem_compute_mcp.independent_install_manifest.v1"}\n'
    )
    identity_path.parent.mkdir()
    identity_path.write_bytes(b"identity\n")
    runtime_config_path.parent.mkdir()
    runtime_config_path.write_bytes(b"runtime-config\n")
    existing_hashes = {
        "existing_install_manifest_sha256": sha256(manifest_path.read_bytes()).hexdigest(),
        "existing_identity_record_sha256": sha256(identity_path.read_bytes()).hexdigest(),
        "existing_runtime_config_sha256": sha256(runtime_config_path.read_bytes()).hexdigest(),
    }
    plan = StructureReviewDeploymentPlan.model_validate(
        {
            **base_plan.model_dump(mode="python"),
            "allow_independent_install_update": True,
            "update_codex_config": False,
            **existing_hashes,
        }
    )
    probe = StructureReviewPreflightProbe(
        source_commit="a" * 40,
        source_dirty_tree_sha256="b" * 64,
        source_files=(
            DeploymentFileDigest(
                relative_path="packages/chem_compute_core/src/chem_compute_core/__init__.py",
                sha256="c" * 64,
                byte_size=42,
            ),
        ),
        python_runtimes=(
            PythonRuntimeObservation(
                runtime_id="main",
                executable=plan.main_python_executable,
                versions=plan.main_runtime_requirements,
            ),
            PythonRuntimeObservation(
                runtime_id="ovito",
                executable=plan.ovito_python_executable,
                versions=plan.ovito_runtime_requirements,
            ),
        ),
        installation_root_exists=True,
        independent_install_detected=True,
        existing_runtime_manifest_binding_sha256=(
            existing_hashes["existing_install_manifest_sha256"]
        ),
        api_credential_present=False,
        **existing_hashes,
    )

    report = assemble_preflight_report(plan, probe)

    assert report.status == "ready"
    assert report.blockers == ()
    assert report.installation_mode == "independent_install_update"
    assert report.codex_config_update_enabled is False
    assert (
        report.existing_identity_record_sha256
        == (existing_hashes["existing_identity_record_sha256"])
    )


def test_install_gate_allows_verified_legacy_bridge_migration(tmp_path: Path) -> None:
    plan, report, authorization = _materialization_inputs(
        tmp_path,
        allow_legacy_bridge_migration=True,
        legacy_bridge_detected=True,
    )

    actual_preflight_sha256 = deployment_module.validate_install_gate(
        plan=plan,
        report=report,
        authorization=authorization,
        expected_preflight_sha256=authorization.preflight_sha256,
        now=_NOW + timedelta(minutes=2),
    )

    assert report.installation_mode == "legacy_bridge_migration"
    assert actual_preflight_sha256 == authorization.preflight_sha256


def test_runtime_imports_prefer_independent_install_package_roots(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plan = _plan(tmp_path)
    expected_roots = [
        plan.installation_root / "packages" / package_name / "src"
        for package_name in plan.package_names
    ] + [plan.installation_root]
    for path in expected_roots:
        path.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(deployment_module.sys, "path", ["source-sentinel"])

    deployment_module._activate_installed_runtime_imports(plan)

    assert deployment_module.sys.path[: len(expected_roots)] == [
        str(path) for path in expected_roots
    ]
    assert deployment_module.sys.path[-1] == "source-sentinel"


def test_installed_mcp_client_matches_direct_codex_command(tmp_path: Path) -> None:
    plan = _plan(tmp_path)

    parameters = deployment_module._installed_mcp_server_parameters(plan)

    assert parameters.command == str(plan.main_python_executable)
    assert parameters.args == [
        str(plan.installation_root / "tools" / "mcp" / "chem_mcp_server.py"),
        "--server",
        "compute",
    ]
    assert parameters.cwd == plan.installation_root
    assert parameters.env == {
        "CHEM_COMPUTE_INSTALL_ROOT": str(plan.installation_root),
        "OPENBLAS_NUM_THREADS": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONPATH": deployment_module._installed_pythonpath(plan),
    }


def test_installed_mcp_stderr_capture_has_subprocess_handle() -> None:
    with deployment_module._installed_mcp_stderr_capture() as stream:
        assert stream.fileno() >= 0


def test_installed_mcp_acceptance_budget_covers_windows_cold_start() -> None:
    assert timedelta(seconds=300) == deployment_module.INSTALLED_MCP_TOOL_TIMEOUT
    assert deployment_module.INSTALLED_MCP_SESSION_TIMEOUT == 360


def test_dependency_repair_force_reinstalls_preflight_mismatches(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    observed_command: list[str] = []

    def run(command: list[str], **_kwargs: object) -> SimpleNamespace:
        observed_command.extend(command)
        return SimpleNamespace(stdout="repaired", stderr="", returncode=0)

    monkeypatch.setattr(deployment_module.subprocess, "run", run)

    result = deployment_module._install_dependencies(
        SimpleNamespace(
            main_python_executable=tmp_path / "python.exe",
            source_root=tmp_path,
        ),
        SimpleNamespace(dependency_install_required=("cryptography==49.0.0",)),
        SimpleNamespace(
            allowed_actions=("local_dependency.install",),
            walltime_budget_minutes=5,
        ),
    )

    assert "--force-reinstall" in observed_command
    assert "--ignore-installed" in observed_command
    assert result["status"] == "installed"
    assert result["requirements"] == ["cryptography==49.0.0"]


def test_installed_store_acceptance_requires_automatic_lifecycle_reconstruction(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plan = _plan(tmp_path)
    plan.installation_root.mkdir(parents=True)
    materialized = SimpleNamespace(
        runtime_config_path=plan.installation_root / "config.json",
        identity_path=plan.installation_root / "identity.json",
    )
    run_kwargs: dict[str, object] = {}

    def run(*_args: object, **kwargs: object) -> SimpleNamespace:
        run_kwargs.update(kwargs)
        return SimpleNamespace(
            stdout=json.dumps(
                {
                    "status": "pass",
                    "task_id": plan.task_id,
                    "acceptance_scenario": plan.acceptance_scenario,
                }
            )
        )

    monkeypatch.setattr(deployment_module.subprocess, "run", run)

    with pytest.raises(
        StructureReviewDeploymentError,
        match="automatic lifecycle acceptance",
    ):
        deployment_module._run_installed_store_acceptance(plan, materialized)

    environment = run_kwargs["env"]
    assert isinstance(environment, dict)
    assert environment["CHEM_COMPUTE_INSTALL_ROOT"] == str(plan.installation_root)
    assert environment["CHEM_COMPUTE_STRUCTURE_REVIEW_CONFIG"] == str(
        materialized.runtime_config_path
    )
    assert environment["CHEM_COMPUTE_STRUCTURE_REVIEW_IDENTITY"] == str(materialized.identity_path)
    assert run_kwargs["timeout"] == 360


def test_installed_store_acceptance_runs_task_scoped_ordered_neb_scenario(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    values = _plan(tmp_path).model_dump(mode="python")
    values.update(
        {
            "authorization_id": "auth.task-0199.installed-neb-test",
            "task_id": "TASK-0199",
            "acceptance_scenario": "ordered_neb",
            "purpose": "TASK-0199 installed ordered NEB acceptance",
        }
    )
    plan = StructureReviewDeploymentPlan.model_validate(values)
    plan.installation_root.mkdir(parents=True)
    materialized = SimpleNamespace(
        runtime_config_path=plan.installation_root / "config.json",
        identity_path=plan.installation_root / "identity.json",
    )
    observed_command: list[str] = []
    run_kwargs: dict[str, object] = {}
    payload = {
        "status": "pass",
        "task_id": "TASK-0199",
        "acceptance_scenario": "ordered_neb",
        "automatic_lifecycle": {
            "status": "pass",
            "acceptance_scenario": "ordered_neb",
            "reconstructed_from_project_store": True,
            "idempotent_replay": True,
            "review_receipt_count": 1,
            "final_outcome": "fail",
            "model_api_requests": 0,
            "image_count": 3,
            "image_ids": ["00", "01", "02"],
            "image_roles": ["initial", "internal", "final"],
            "path_render_receipt_count": 2,
            "image_render_receipt_count": 6,
            "artifact_ref_count": 40,
            "path_evidence_binding_count": 1,
            "barrier_qualification_performed": False,
            "execution_authorized": False,
            "scientific_success": False,
            "capability_promotion_performed": False,
        },
    }

    def run(command: list[str], **kwargs: object) -> SimpleNamespace:
        observed_command.extend(command)
        run_kwargs.update(kwargs)
        return SimpleNamespace(stdout=json.dumps(payload))

    monkeypatch.setattr(deployment_module.subprocess, "run", run)

    result = deployment_module._run_installed_store_acceptance(plan, materialized)

    assert result == payload
    assert observed_command[-4:] == [
        "--task-id",
        "TASK-0199",
        "--scenario",
        "ordered_neb",
    ]
    assert run_kwargs["timeout"] == 360


def test_installed_store_acceptance_validates_neb_project_qualification(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    values = _plan(tmp_path).model_dump(mode="python")
    values.update(
        {
            "authorization_id": "auth.task-0203.installed-neb-project-test",
            "task_id": "TASK-0203",
            "acceptance_scenario": "ordered_neb_qualification",
            "purpose": "TASK-0203 installed task-ref NEB qualification acceptance",
        }
    )
    plan = StructureReviewDeploymentPlan.model_validate(values)
    plan.installation_root.mkdir(parents=True)
    materialized = SimpleNamespace(
        runtime_config_path=plan.installation_root / "config.json",
        identity_path=plan.installation_root / "identity.json",
    )
    payload = {
        "status": "pass",
        "task_id": "TASK-0203",
        "acceptance_scenario": "ordered_neb_qualification",
        "automatic_lifecycle": {
            "status": "pass",
            "acceptance_scenario": "ordered_neb_qualification",
            "reconstructed_from_project_store": True,
            "idempotent_replay": True,
            "review_receipt_count": 1,
            "final_outcome": "pass",
            "model_api_requests": 0,
            "image_count": 3,
            "image_ids": ["00", "01", "02"],
            "image_roles": ["initial", "internal", "final"],
            "path_render_receipt_count": 2,
            "image_render_receipt_count": 6,
            "artifact_ref_count": 40,
            "path_evidence_binding_count": 1,
            "barrier_qualification_performed": False,
            "qualification_performed": True,
            "qualification_status": "internal_review_candidate",
            "qualification_artifact_ref_count": 11,
            "full_artifact_readback_verified": True,
            "qualification_replay_identical": True,
            "execution_authorized": False,
            "scientific_success": False,
            "capability_promotion_performed": False,
        },
    }

    run_kwargs: dict[str, object] = {}

    def run(*_args: object, **kwargs: object) -> SimpleNamespace:
        run_kwargs.update(kwargs)
        return SimpleNamespace(stdout=json.dumps(payload))

    monkeypatch.setattr(deployment_module.subprocess, "run", run)

    result = deployment_module._run_installed_store_acceptance(plan, materialized)

    assert result == payload
    assert run_kwargs["timeout"] == 900


def test_installed_mcp_acceptance_protocol_is_loaded_before_script_entrypoint() -> None:
    source = Path(deployment_module.__file__).read_text(encoding="utf-8")

    assert source.index(
        "structure_review_runtime_acceptance_protocol as _acceptance_protocol"
    ) < source.index('if __name__ == "__main__":')


def test_installed_mcp_failure_evidence_names_stage_without_raw_error_text() -> None:
    error = deployment_module._installed_mcp_failure(
        stage="finalize_call",
        exc=ValueError(r"sensitive C:\Users\person\project path"),
        stderr_text="",
    )

    message = str(error)
    assert "stage=finalize_call" in message
    assert "exception_type=ValueError" in message
    assert "exception_sha256=" in message
    assert "stderr_sha256=" in message
    assert "sensitive" not in message
    assert r"C:\Users\person" not in message


def test_installed_mcp_failure_preserves_nested_safe_deployment_detail() -> None:
    error = deployment_module._installed_mcp_failure(
        stage="prepare_validate",
        exc=ExceptionGroup(
            "MCP task group failed",
            [
                RuntimeError(r"sensitive C:\Users\person\project path"),
                ExceptionGroup(
                    "nested",
                    [
                        StructureReviewDeploymentError(
                            "installed MCP prepare blocked: "
                            "['backend_source_manifest_mismatch:ovito-tachyon']"
                        )
                    ],
                ),
            ],
        ),
        stderr_text="",
    )

    message = str(error)
    assert (
        "detail=installed MCP prepare blocked: "
        "['backend_source_manifest_mismatch:ovito-tachyon']" in message
    )
    assert "sensitive" not in message
    assert r"C:\Users\person" not in message


def test_materialize_runtime_rejects_preflight_drift_before_writes(tmp_path: Path) -> None:
    plan, report, authorization = _materialization_inputs(tmp_path)

    with pytest.raises(StructureReviewDeploymentError, match="preflight hash mismatch"):
        materialize_runtime(
            plan=plan,
            report=report,
            authorization=authorization,
            expected_preflight_sha256="0" * 64,
            protector=_Protector(),
            now=_NOW + timedelta(minutes=2),
            acl_restrictor=lambda _path: None,
        )

    assert not (plan.installation_root / "identity").exists()
    assert not (plan.installation_root / "config").exists()
    assert (plan.installation_root / "install-manifest.json").is_file()


def test_materialize_runtime_writes_signed_versioned_runtime(tmp_path: Path) -> None:
    plan, report, authorization = _materialization_inputs(tmp_path)
    preflight_bytes = canonical_json_bytes(report.model_dump(mode="json")) + b"\n"
    preflight_sha256 = sha256(preflight_bytes).hexdigest()
    restricted_paths: list[Path] = []

    result = materialize_runtime(
        plan=plan,
        report=report,
        authorization=authorization,
        expected_preflight_sha256=preflight_sha256,
        protector=_Protector(),
        now=_NOW + timedelta(minutes=2),
        acl_restrictor=restricted_paths.append,
    )

    assert result.installation_root == plan.installation_root
    assert result.preflight_sha256 == preflight_sha256
    assert result.identity_path in restricted_paths
    assert result.identity_path.is_file()
    assert result.runtime_config_path.is_file()
    assert result.install_manifest_path.is_file()
    assert not (plan.installation_root / "cas").exists()
    assert not (plan.installation_root / "metadata" / "authority.sqlite3").exists()
    assert not (plan.installation_root / "render-work").exists()
    assert not plan.acceptance_project_root.exists()

    identity = Ed25519SigningIdentity.load(
        result.identity_path,
        protector=_Protector(),
    )
    document = structure_review_factory.load_signed_runtime_config(
        result.runtime_config_path,
        identity,
    )
    assert document.settings.model_id == "gpt-5.6-sol"
    assert document.settings.retention_days == 365
    assert document.settings.installation_root == plan.installation_root
    assert document.settings.authorization_ticket.authorization_ticket_id == (
        authorization.authorization_id
    )
    manifest = json.loads(result.install_manifest_path.read_text(encoding="utf-8"))
    assert manifest["schema_version"] == ("chem_compute_mcp.independent_install_manifest.v1")
    assert (
        result.install_manifest_sha256
        == sha256(result.install_manifest_path.read_bytes()).hexdigest()
    )


def test_materialize_runtime_update_reuses_identity_and_replaces_signed_config(
    tmp_path: Path,
) -> None:
    initial_plan, initial_report, initial_authorization = _materialization_inputs(tmp_path)
    initial_result = materialize_runtime(
        plan=initial_plan,
        report=initial_report,
        authorization=initial_authorization,
        expected_preflight_sha256=initial_authorization.preflight_sha256,
        protector=_Protector(),
        now=_NOW + timedelta(minutes=2),
        acl_restrictor=lambda _path: None,
    )
    identity_bytes = initial_result.identity_path.read_bytes()
    prior_config_bytes = initial_result.runtime_config_path.read_bytes()
    existing_hashes = {
        "existing_install_manifest_sha256": sha256(
            initial_result.install_manifest_path.read_bytes()
        ).hexdigest(),
        "existing_identity_record_sha256": sha256(identity_bytes).hexdigest(),
        "existing_runtime_config_sha256": sha256(prior_config_bytes).hexdigest(),
    }
    update_values = initial_plan.model_dump(mode="python")
    update_values.update(
        {
            "authorization_id": "auth.task-0196.test-update",
            "acceptance_project_root": tmp_path / "calculation-project-update",
            "allow_independent_install_update": True,
            "update_codex_config": False,
            "purpose": "TASK-0196 independent installed runtime update",
            **existing_hashes,
        }
    )
    update_plan = StructureReviewDeploymentPlan.model_validate(update_values)
    update_probe = StructureReviewPreflightProbe(
        source_commit=initial_report.source_commit,
        source_dirty_tree_sha256=initial_report.source_dirty_tree_sha256,
        source_files=initial_report.source_files,
        python_runtimes=initial_report.python_runtimes,
        installation_root_exists=True,
        independent_install_detected=True,
        existing_runtime_manifest_binding_sha256=(
            existing_hashes["existing_install_manifest_sha256"]
        ),
        codex_config_sha256=update_plan.codex_config_preinstall_sha256,
        api_credential_present=False,
        **existing_hashes,
    )
    update_report = assemble_preflight_report(update_plan, update_probe)
    preflight_bytes = canonical_json_bytes(update_report.model_dump(mode="json")) + b"\n"
    authorization_values = initial_authorization.model_dump(mode="python")
    authorization_values.update(
        {
            "authorization_id": update_plan.authorization_id,
            "preflight_sha256": sha256(preflight_bytes).hexdigest(),
            "plan_sha256": update_plan.plan_sha256,
            "purpose": update_plan.purpose,
            "runner_profile": "local.structure-review.task-0196.test-update",
            "allowed_paths": (
                update_plan.installation_root,
                update_plan.codex_mcp_root,
                update_plan.codex_config_path,
                update_plan.acceptance_project_root,
            ),
            "allowed_actions": (
                "codex_mcp.restart",
                "codex_mcp.update",
                "local_runtime.write",
                "metadata_store.migrate",
                "object_store.write",
                "runtime_config.replace",
                "signing_identity.reuse",
            ),
        }
    )
    update_authorization = StructureReviewDeploymentAuthorization.model_validate(
        authorization_values
    )
    initial_result.install_manifest_path.write_text(
        json.dumps(
            {
                "schema_version": "chem_compute_mcp.independent_install_manifest.v1",
                "layout": "self_contained_source_snapshot",
                "file_count": 1,
                "files": [
                    {
                        "relative_path": "tools/mcp/updated.py",
                        "sha256": "d" * 64,
                        "byte_size": 1,
                    }
                ],
            },
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )

    update_result = materialize_runtime(
        plan=update_plan,
        report=update_report,
        authorization=update_authorization,
        expected_preflight_sha256=update_authorization.preflight_sha256,
        protector=_Protector(),
        now=_NOW + timedelta(minutes=3),
        acl_restrictor=lambda _path: None,
    )

    assert update_result.identity_reused is True
    assert update_result.previous_runtime_config_sha256 == sha256(prior_config_bytes).hexdigest()
    assert update_result.identity_path.read_bytes() == identity_bytes
    assert update_result.runtime_config_path.read_bytes() != prior_config_bytes
    identity = Ed25519SigningIdentity.load(
        update_result.identity_path,
        protector=_Protector(),
    )
    document = structure_review_factory.load_signed_runtime_config(
        update_result.runtime_config_path,
        identity,
    )
    assert document.settings.authorization_ticket.authorization_ticket_id == (
        update_authorization.authorization_id
    )
    assert document.settings.install_manifest_sha256 == (update_result.install_manifest_sha256)


def test_preflight_blocks_unplanned_runtime_manifest_binding_mismatch(
    tmp_path: Path,
) -> None:
    _plan_value, report, _authorization, _prior_binding = _runtime_rebinding_inputs(
        tmp_path,
        allow_rebinding=False,
        authorize_rebinding=False,
    )

    assert report.status == "blocked"
    assert report.blockers == ("existing_runtime_manifest_binding_mismatch",)
    assert report.runtime_manifest_rebinding_required is True


def test_runtime_manifest_rebinding_requires_authorized_action(tmp_path: Path) -> None:
    plan, report, authorization, _prior_binding = _runtime_rebinding_inputs(
        tmp_path,
        allow_rebinding=True,
        authorize_rebinding=False,
    )

    assert report.status == "ready"
    with pytest.raises(
        StructureReviewDeploymentError,
        match="authorization deployment action mismatch",
    ):
        materialize_runtime(
            plan=plan,
            report=report,
            authorization=authorization,
            expected_preflight_sha256=authorization.preflight_sha256,
            protector=_Protector(),
            now=_NOW + timedelta(minutes=4),
            acl_restrictor=lambda _path: None,
        )


def test_materialize_runtime_repairs_explicit_manifest_binding_mismatch(
    tmp_path: Path,
) -> None:
    plan, report, authorization, prior_binding = _runtime_rebinding_inputs(
        tmp_path,
        allow_rebinding=True,
        authorize_rebinding=True,
    )

    result = materialize_runtime(
        plan=plan,
        report=report,
        authorization=authorization,
        expected_preflight_sha256=authorization.preflight_sha256,
        protector=_Protector(),
        now=_NOW + timedelta(minutes=4),
        acl_restrictor=lambda _path: None,
    )

    identity = Ed25519SigningIdentity.load(
        result.identity_path,
        protector=_Protector(),
    )
    document = structure_review_factory.load_signed_runtime_config(
        result.runtime_config_path,
        identity,
    )
    assert result.runtime_manifest_rebinding_performed is True
    assert result.previous_runtime_manifest_binding_sha256 == prior_binding
    assert prior_binding != result.install_manifest_sha256
    assert document.settings.install_manifest_sha256 == result.install_manifest_sha256


def test_independent_update_archives_prior_manifest_and_signed_config(
    tmp_path: Path,
) -> None:
    base_plan = _plan(tmp_path)
    base_plan.installation_root.mkdir(parents=True)
    (base_plan.installation_root / "packages").mkdir()
    (base_plan.installation_root / "tools").mkdir()
    manifest_path = base_plan.installation_root / "install-manifest.json"
    identity_path = base_plan.installation_root / "identity" / "structure-review-ed25519.json"
    runtime_config_path = base_plan.installation_root / "config" / "structure-review-runtime.json"
    manifest_bytes = b'{"schema_version":"chem_compute_mcp.independent_install_manifest.v1"}\n'
    identity_bytes = b"protected-identity-record\n"
    runtime_config_bytes = (
        json.dumps(
            {
                "settings": {
                    "install_manifest_sha256": sha256(manifest_bytes).hexdigest(),
                }
            },
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
        + b"\n"
    )
    manifest_path.write_bytes(manifest_bytes)
    identity_path.parent.mkdir()
    identity_path.write_bytes(identity_bytes)
    runtime_config_path.parent.mkdir()
    runtime_config_path.write_bytes(runtime_config_bytes)
    update_values = base_plan.model_dump(mode="python")
    update_values.update(
        {
            "authorization_id": "auth.task-0196.archive-test",
            "allow_independent_install_update": True,
            "update_codex_config": False,
            "existing_install_manifest_sha256": sha256(manifest_bytes).hexdigest(),
            "existing_identity_record_sha256": sha256(identity_bytes).hexdigest(),
            "existing_runtime_config_sha256": sha256(runtime_config_bytes).hexdigest(),
        }
    )
    plan = StructureReviewDeploymentPlan.model_validate(update_values)

    evidence = deployment_module._archive_existing_installation(
        plan,
        authorization_id=plan.authorization_id,
    )

    record_root = plan.installation_root / "installation-records" / plan.authorization_id
    assert (record_root / "prior-install-manifest.json").read_bytes() == manifest_bytes
    assert (record_root / "prior-runtime-config.json").read_bytes() == (runtime_config_bytes)
    assert not (record_root / "prior-identity.json").exists()
    assert evidence["identity_record_sha256"] == sha256(identity_bytes).hexdigest()
    assert evidence["record_path"] == str(record_root / "update-input.json")


def test_collect_preflight_probe_binds_packages_and_official_mcp_entry(
    tmp_path: Path,
) -> None:
    plan = _plan(tmp_path).model_copy(update={"source_root": ROOT})

    def runtime_probe(
        runtime_id: str,
        executable: Path,
        requirements: tuple[tuple[str, str], ...],
    ) -> PythonRuntimeObservation:
        return PythonRuntimeObservation(
            runtime_id=runtime_id,
            executable=executable,
            versions=requirements,
        )

    probe = collect_preflight_probe(
        plan,
        git_state_provider=lambda _root, _files: ("a" * 40, "b" * 64),
        runtime_probe=runtime_probe,
        api_credential_present=False,
    )
    relative_paths = tuple(item.relative_path for item in probe.source_files)

    assert relative_paths == tuple(sorted(relative_paths))
    assert "tools/mcp/chem_mcp_server.py" in relative_paths
    assert "tools/mcp/structure_review_factory.py" in relative_paths
    assert "tools/mcp/structure_review_runtime_acceptance_protocol.py" in relative_paths
    assert "tools/mcp/structure_review_runtime_deployment_contracts.py" in relative_paths
    assert "tools/mcp/structure_review_runtime_deployment.py" in relative_paths
    for package_name in plan.package_names:
        assert any(path.startswith(f"packages/{package_name}/src/") for path in relative_paths)
    assert probe.api_credential_present is False
    assert probe.installation_root_exists is False


def test_git_state_pathspecs_cover_every_snapshotted_package(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    commands: list[list[str]] = []

    def run(command: list[str], **_kwargs: object) -> SimpleNamespace:
        commands.append(command)
        stdout = b"a" * 40 + b"\n" if command[1:3] == ["rev-parse", "HEAD"] else b""
        return SimpleNamespace(stdout=stdout)

    monkeypatch.setattr(
        deployment_module,
        "_resolve_git_executable",
        lambda: tmp_path / "git.exe",
    )
    monkeypatch.setattr(deployment_module.subprocess, "run", run)
    source_files = (
        DeploymentFileDigest(
            relative_path=("packages/chem_compute_campaign/src/chem_compute_campaign/lifecycle.py"),
            sha256="b" * 64,
            byte_size=42,
        ),
        DeploymentFileDigest(
            relative_path="packages/chem_compute_core/src/chem_compute_core/models.py",
            sha256="c" * 64,
            byte_size=43,
        ),
    )

    deployment_module._collect_git_state(tmp_path, source_files)

    status_command = commands[1]
    assert "packages/chem_compute_campaign/src" in status_command
    assert "packages/chem_compute_core/src" in status_command


def test_git_executable_resolution_uses_real_managed_executable(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    git_executable = tmp_path / "git.exe"
    git_executable.write_bytes(b"fixture")
    monkeypatch.setenv("CHEM_COMPUTE_GIT_EXE", str(git_executable))

    resolved = deployment_module._resolve_git_executable()

    assert resolved == git_executable.resolve()


def test_deployment_source_has_no_workstation_specific_tool_root() -> None:
    source = Path(deployment_module.__file__).read_text(encoding="utf-8")

    assert r"B:\Chem_Compute" not in source
    assert r"C:\Users\yangz" not in source


def test_deployment_source_modules_stay_below_new_file_line_limit() -> None:
    module_root = ROOT / "tools" / "mcp"

    for module_name in (
        "structure_review_runtime_deployment.py",
        "structure_review_runtime_deployment_contracts.py",
    ):
        line_count = len((module_root / module_name).read_text(encoding="utf-8").splitlines())
        assert line_count < 1500, f"{module_name} has {line_count} lines"


def test_installed_mcp_prepare_response_requires_bound_png_content() -> None:
    response = _installed_prepare_response()

    result = deployment_module._validate_installed_mcp_prepare_response(response)

    assert result["status"] == "pass"
    assert result["image_count"] == 8
    assert result["reviewer_roles"] == [
        "visual_geometry_reviewer",
        "vasp_task_family_reviewer",
        "adversarial_consistency_reviewer",
    ]
    assert result["preparation_ref"]["ref_type"] == ("vasp_structure_review_preparation")
    assert result["pixels_outside_structured_content"] is True


def test_installed_mcp_prepare_response_rejects_missing_png_content() -> None:
    response = _installed_prepare_response()
    response["result"]["content"] = response["result"]["content"][:-1]

    with pytest.raises(StructureReviewDeploymentError, match="image content count"):
        deployment_module._validate_installed_mcp_prepare_response(response)


def test_installed_mcp_block_reviews_reduce_to_non_authorizing_fail_receipt() -> None:
    receipt_ref = {
        "ref_id": "structure-review-receipt.acceptance",
        "ref_type": "structure_review_receipt",
    }
    domain_result = {
        "status": "ok",
        "outcome": "fail",
        "blockers": ["agent_outcome:block:visual_geometry_reviewer"],
        "review_receipt_ref": receipt_ref,
        "execution_authorized": False,
        "materialization_permitted": False,
        "runner_dispatch_permitted": False,
        "scientific_success": False,
        "claim_release_performed": False,
        "capability_promotion_performed": False,
    }
    router_payload = {
        "contract_version": "chem.mcp.invocation.v1",
        "status": "ok",
        "call_status": "ok",
        "result_status": "ok",
        "result": domain_result,
    }
    response = {
        "result": {
            "content": [
                {
                    "type": "text",
                    "text": json.dumps(router_payload, sort_keys=True),
                }
            ],
            "structuredContent": router_payload,
            "isError": False,
        }
    }

    result = deployment_module._validate_installed_mcp_finalize_response(response)

    assert result == {
        "status": "pass",
        "outcome": "fail",
        "review_receipt_ref": receipt_ref,
        "execution_authorized": False,
        "scientific_success": False,
        "capability_promotion_performed": False,
    }


def test_installed_mcp_neb_project_discovery_requires_task_ref_schema() -> None:
    response = _installed_mcp_response(
        {
            "contract_version": "chem.mcp.discovery.v1",
            "status": "ok",
            "server": "vasp",
            "tool_count": 1,
            "tools": [
                {
                    "name": "vasp_neb_qualify_project",
                    "inputSchema": {
                        "type": "object",
                        "properties": {
                            "project_root": {"type": "string"},
                            "task_ref": {"type": "object"},
                        },
                        "required": ["project_root", "task_ref"],
                    },
                }
            ],
        }
    )

    result = deployment_module._validate_installed_neb_project_discovery_response(response)

    assert result["status"] == "pass"
    assert result["required_arguments"] == ["project_root", "task_ref"]


def test_installed_mcp_neb_project_candidate_and_drift_are_bounded() -> None:
    candidate = _installed_router_response(
        {
            "status": "internal_review_candidate",
            "blockers": [],
            "full_artifact_readback_verified": True,
            "scientific_success": False,
            "claim_release_performed": False,
            "capability_promotion_performed": False,
            "qualification": {
                "qualification_ceiling": "internal_review_candidate",
                "scientific_success": False,
            },
        }
    )
    drift = _installed_router_response(
        {
            "status": "blocked",
            "blockers": ["neb_file_hash_mismatch"],
            "full_artifact_readback_verified": False,
            "scientific_success": False,
            "claim_release_performed": False,
            "capability_promotion_performed": False,
        },
        router_status="blocked",
        result_status="blocked",
    )

    accepted = deployment_module._validate_installed_neb_project_qualification_response(
        candidate,
        expect_blocked=False,
    )
    blocked = deployment_module._validate_installed_neb_project_qualification_response(
        drift,
        expect_blocked=True,
    )

    assert accepted["qualification_status"] == "internal_review_candidate"
    assert accepted["full_artifact_readback_verified"] is True
    assert blocked["qualification_status"] == "blocked"
    assert blocked["blockers"] == ["neb_file_hash_mismatch"]


class _Protector:
    prefix = b"deployment-test:"

    def protect(self, plaintext: bytes) -> bytes:
        return self.prefix + bytes(value ^ 0x45 for value in plaintext)

    def unprotect(self, protected: bytes) -> bytes:
        if not protected.startswith(self.prefix):
            raise ValueError("invalid protected content")
        return bytes(value ^ 0x45 for value in protected.removeprefix(self.prefix))


def _materialization_inputs(
    tmp_path: Path,
    *,
    allow_legacy_bridge_migration: bool = False,
    legacy_bridge_detected: bool = False,
) -> tuple[
    StructureReviewDeploymentPlan,
    object,
    StructureReviewDeploymentAuthorization,
]:
    plan = _plan(tmp_path).model_copy(
        update={"allow_legacy_bridge_migration": allow_legacy_bridge_migration}
    )
    source_files = []
    for package_name in plan.package_names:
        relative_path = f"packages/{package_name}/src/{package_name}/marker.py"
        source_path = plan.source_root / Path(relative_path)
        source_path.parent.mkdir(parents=True)
        source_path.write_text(f'PACKAGE = "{package_name}"\n', encoding="utf-8")
        content = source_path.read_bytes()
        source_files.append(
            DeploymentFileDigest(
                relative_path=relative_path,
                sha256=sha256(content).hexdigest(),
                byte_size=len(content),
            )
        )
    runtimes = (
        PythonRuntimeObservation(
            runtime_id="main",
            executable=plan.main_python_executable,
            versions=plan.main_runtime_requirements,
        ),
        PythonRuntimeObservation(
            runtime_id="ovito",
            executable=plan.ovito_python_executable,
            versions=plan.ovito_runtime_requirements,
        ),
    )
    probe = StructureReviewPreflightProbe(
        source_commit="a" * 40,
        source_dirty_tree_sha256="b" * 64,
        source_files=tuple(source_files),
        python_runtimes=runtimes,
        installation_root_exists=legacy_bridge_detected,
        legacy_bridge_detected=legacy_bridge_detected,
        api_credential_present=False,
    )
    report = assemble_preflight_report(plan, probe)
    preflight_bytes = canonical_json_bytes(report.model_dump(mode="json")) + b"\n"
    authorization = StructureReviewDeploymentAuthorization(
        authorization_id=plan.authorization_id,
        task_id=plan.task_id,
        status="authorized",
        approval_decision_ref="approval.task-0196.user-20260725",
        preflight_sha256=sha256(preflight_bytes).hexdigest(),
        plan_sha256=plan.plan_sha256,
        source_commit=probe.source_commit,
        source_dirty_tree_sha256=probe.source_dirty_tree_sha256,
        operator=plan.operator,
        purpose=plan.purpose,
        code_version=probe.source_commit,
        runner_profile="local.structure-review.task-0196.test",
        allowed_paths=(
            plan.installation_root,
            plan.codex_mcp_root,
            plan.codex_config_path,
            plan.acceptance_project_root,
        ),
        allowed_actions=(
            "codex_config.update",
            "codex_mcp.install",
            "codex_mcp.restart",
            "local_dependency.install",
            "local_runtime.write",
            "metadata_store.migrate",
            "object_store.write",
            "signing_identity.create",
        ),
        allowed_commands=(
            "install pinned local Python dependencies",
            "install and restart local Chem MCP",
            "write and read local signed structure-review evidence",
        ),
        resource_limits={"storage_bytes": 2_147_483_648, "openai_requests": 1},
        walltime_budget_minutes=30,
        expected_artifacts=(
            "dedicated DPAPI-protected Ed25519 identity",
            "signed runtime configuration and install manifest",
            "SQLite/CAS acceptance marker and installed MCP receipt",
        ),
        stop_conditions=("no remote, scheduler, or VASP execution",),
        created_at=_NOW + timedelta(minutes=1),
        expires_at=_NOW + timedelta(days=366),
    )
    plan.installation_root.mkdir(parents=True)
    if legacy_bridge_detected:
        (plan.installation_root / "chem_mcp_server.py").write_text(
            "# legacy bridge\n", encoding="utf-8"
        )
        (plan.installation_root / "chem_mcp_shared.py").write_text(
            "# legacy bridge\n", encoding="utf-8"
        )
        (plan.installation_root / "servers").mkdir()
        return plan, report, authorization
    plan.install_manifest_path.write_text(
        json.dumps(
            {
                "schema_version": "chem_compute_mcp.independent_install_manifest.v1",
                "layout": "self_contained_source_snapshot",
                "file_count": 0,
                "files": [],
            },
            ensure_ascii=True,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    return plan, report, authorization


def _runtime_rebinding_inputs(
    tmp_path: Path,
    *,
    allow_rebinding: bool,
    authorize_rebinding: bool,
) -> tuple[
    StructureReviewDeploymentPlan,
    object,
    StructureReviewDeploymentAuthorization,
    str,
]:
    initial_plan, initial_report, initial_authorization = _materialization_inputs(tmp_path)
    initial_result = materialize_runtime(
        plan=initial_plan,
        report=initial_report,
        authorization=initial_authorization,
        expected_preflight_sha256=initial_authorization.preflight_sha256,
        protector=_Protector(),
        now=_NOW + timedelta(minutes=2),
        acl_restrictor=lambda _path: None,
    )
    prior_binding = initial_result.install_manifest_sha256
    identity_bytes = initial_result.identity_path.read_bytes()
    prior_config_bytes = initial_result.runtime_config_path.read_bytes()
    initial_result.install_manifest_path.write_text(
        json.dumps(
            {
                "schema_version": "chem_compute_mcp.independent_install_manifest.v1",
                "layout": "self_contained_source_snapshot",
                "file_count": 1,
                "files": [
                    {
                        "relative_path": "tools/mcp/synchronized.py",
                        "sha256": "d" * 64,
                        "byte_size": 1,
                    }
                ],
            },
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    existing_hashes = {
        "existing_install_manifest_sha256": sha256(
            initial_result.install_manifest_path.read_bytes()
        ).hexdigest(),
        "existing_identity_record_sha256": sha256(identity_bytes).hexdigest(),
        "existing_runtime_config_sha256": sha256(prior_config_bytes).hexdigest(),
    }
    update_values = initial_plan.model_dump(mode="python")
    update_values.update(
        {
            "authorization_id": "auth.task-0203.runtime-manifest-rebinding-test",
            "task_id": "TASK-0203",
            "acceptance_project_root": tmp_path / "calculation-project-rebinding",
            "allow_independent_install_update": True,
            "update_codex_config": False,
            "purpose": "TASK-0203 repair an explicit installed runtime manifest binding",
            **existing_hashes,
        }
    )
    if allow_rebinding:
        update_values.update(
            {
                "allow_runtime_manifest_rebinding": True,
                "existing_runtime_manifest_binding_sha256": prior_binding,
            }
        )
    plan = StructureReviewDeploymentPlan.model_validate(update_values)
    probe = StructureReviewPreflightProbe(
        source_commit=initial_report.source_commit,
        source_dirty_tree_sha256=initial_report.source_dirty_tree_sha256,
        source_files=initial_report.source_files,
        python_runtimes=initial_report.python_runtimes,
        installation_root_exists=True,
        independent_install_detected=True,
        existing_runtime_manifest_binding_sha256=prior_binding,
        codex_config_sha256=plan.codex_config_preinstall_sha256,
        api_credential_present=False,
        **existing_hashes,
    )
    report = assemble_preflight_report(plan, probe)
    preflight_bytes = canonical_json_bytes(report.model_dump(mode="json")) + b"\n"
    authorization_values = initial_authorization.model_dump(mode="python")
    allowed_actions = [
        "codex_mcp.restart",
        "codex_mcp.update",
        "local_runtime.write",
        "metadata_store.migrate",
        "object_store.write",
        "runtime_config.replace",
        "signing_identity.reuse",
    ]
    if authorize_rebinding:
        allowed_actions.append("runtime_manifest.rebind")
    authorization_values.update(
        {
            "authorization_id": plan.authorization_id,
            "task_id": plan.task_id,
            "preflight_sha256": sha256(preflight_bytes).hexdigest(),
            "plan_sha256": plan.plan_sha256,
            "purpose": plan.purpose,
            "runner_profile": "local.structure-review.task-0203.runtime-rebinding-test",
            "allowed_paths": (
                plan.installation_root,
                plan.codex_mcp_root,
                plan.codex_config_path,
                plan.acceptance_project_root,
            ),
            "allowed_actions": tuple(sorted(allowed_actions)),
        }
    )
    authorization = StructureReviewDeploymentAuthorization.model_validate(authorization_values)
    return plan, report, authorization, prior_binding


def _plan(tmp_path: Path) -> StructureReviewDeploymentPlan:
    source_root = tmp_path / "repo"
    codex_mcp_root = tmp_path / "codex" / "mcp"
    installation_root = codex_mcp_root / "chem-compute-project-mcp"
    return StructureReviewDeploymentPlan(
        authorization_id="auth.task-0196.test",
        task_id="TASK-0196",
        source_root=source_root,
        installation_root=installation_root,
        codex_mcp_root=codex_mcp_root,
        codex_config_path=tmp_path / "codex" / "config.toml",
        codex_config_preinstall_sha256=sha256(b"").hexdigest(),
        acceptance_project_root=tmp_path / "calculation-project",
        main_python_executable=tmp_path / "main" / "python.exe",
        ovito_python_executable=tmp_path / "ovito" / "python.exe",
        render_python_executable=tmp_path / "main" / "python.exe",
        package_names=(
            "chem_compute_core",
            "chem_compute_ops",
            "chem_compute_vasp",
        ),
        main_runtime_requirements=(
            ("ase", "3.29.0"),
            ("cryptography", "49.0.0"),
            ("openai", "2.48.0"),
            ("pyvista", "0.48.4"),
            ("vtk", "9.6.2"),
        ),
        ovito_runtime_requirements=(("ovito", "3.15.5"),),
        installable_main_requirements=("cryptography", "openai"),
        operator="yangz / Codex",
        purpose="TASK-0196 local structure-review runtime acceptance",
        issued_at=_NOW,
        valid_until=_NOW + timedelta(days=365),
        reviewer_authority_valid_until=_NOW + timedelta(days=395),
    )


def _installed_prepare_response() -> dict[str, object]:
    roles = (
        "visual_geometry_reviewer",
        "vasp_task_family_reviewer",
        "adversarial_consistency_reviewer",
    )
    image_rows = []
    content = []
    for backend_id in ("ovito-tachyon", "ase-pyvista-vtk"):
        for view_id in ("TOP", "SIDE-U", "SIDE-V", "OBLIQUE"):
            image_bytes = f"\x89PNG\r\n\x1a\n{backend_id}:{view_id}".encode("latin-1")
            image_sha256 = sha256(image_bytes).hexdigest()
            metadata = {
                "backend_id": backend_id,
                "view_id": view_id,
                "artifact_ref": {
                    "ref_id": f"artifact.{backend_id}.{view_id}",
                    "ref_type": "rendered_view_manifest",
                },
                "artifact_sha256": image_sha256,
                "media_type": "image/png",
            }
            image_rows.append(metadata)
            content.extend(
                (
                    {
                        "type": "text",
                        "text": f"backend={backend_id} view={view_id}",
                        "_meta": metadata,
                    },
                    {
                        "type": "image",
                        "data": base64.b64encode(image_bytes).decode("ascii"),
                        "mimeType": "image/png",
                        "_meta": metadata,
                    },
                )
            )
    domain_result = {
        "status": "prepared_for_codex_review",
        "preparation_ref": {
            "ref_id": "vasp-structure-review-preparation.acceptance",
            "ref_type": "vasp_structure_review_preparation",
        },
        "review_packet_sha256": "a" * 64,
        "reviewer_prompts": [{"reviewer_role": role} for role in roles],
        "output_schema": {"type": "object"},
        "images": image_rows,
    }
    router_payload = {
        "contract_version": "chem.mcp.invocation.v1",
        "status": "ok",
        "call_status": "ok",
        "result_status": "ok",
        "result": domain_result,
    }
    return {
        "result": {
            "content": [
                {
                    "type": "text",
                    "text": json.dumps(router_payload, sort_keys=True),
                },
                *content,
            ],
            "structuredContent": router_payload,
            "isError": False,
        }
    }


def _installed_mcp_response(payload: dict[str, object]) -> dict[str, object]:
    return {
        "result": {
            "content": [
                {
                    "type": "text",
                    "text": json.dumps(payload, sort_keys=True),
                }
            ],
            "structuredContent": payload,
            "isError": False,
        }
    }


def _installed_router_response(
    domain_result: dict[str, object],
    *,
    router_status: str = "ok",
    result_status: str = "ok",
) -> dict[str, object]:
    router_payload = {
        "contract_version": "chem.mcp.invocation.v1",
        "status": router_status,
        "call_status": "ok",
        "result_status": result_status,
        "result": domain_result,
    }
    return _installed_mcp_response(router_payload)
