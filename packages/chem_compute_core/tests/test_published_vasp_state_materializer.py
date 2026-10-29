"""Concrete application materialization; only synthetic files and fake runners."""

from __future__ import annotations

import copy
import hashlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from chem_compute_campaign.campaign_queue_orchestrator import _claimed_dispatch_request
from chem_compute_core.contracts import ArtifactBundle, ArtifactReceipt
from chem_compute_core.runner_dispatcher import RunnerSubmissionRejectedError
from chem_compute_core.submission_gate import SubmissionHashBinding, SubmissionInputManifest
from packages.chem_compute_campaign.tests.test_dispatch_claim_recovery import _ticket
from packages.chem_compute_campaign.tests.test_ssh_slurm_runner_adapter import (
    RecordingRunner,
    _authorization,
)
from test_daily_vasp_publication_mcp import publication_case as publication_case
from test_ml_candidate_predictions_mcp import _call
from test_ml_collected_feedback_mcp import _mutate_task
from test_ml_external_state_publication_mcp import (
    external_publication_case as external_publication_case,
)
from test_ml_external_vasp_preparation_mcp import (
    external_preparation_case as external_preparation_case,
)
from test_ml_state_publication_mcp import _queue
from test_ml_state_publication_mcp import queued_publication as queued_publication
from test_ml_vasp_preparation_mcp import preparation_case as preparation_case
from test_project_mcp_router import load_chem_mcp_server

from chem_compute_core import (
    DomainRef,
    RemoteExecutionBindingV1,
    SqliteQueueConsumer,
    runner_dispatch_request_sha256,
)


def configuration(project, publication, mode, task_id, authorization):
    load_chem_mcp_server()
    from servers.ml_state_dispatch import PublishedVaspStateRunConfiguration

    workdir = Path(publication["workdir"])
    script = workdir / "submit.sh"
    script.write_bytes(b"#!/bin/sh\n# synthetic engineering fixture; no VASP execution\nexit 0\n")
    files = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in workdir.iterdir()}
    manifest = SubmissionInputManifest.issue(
        namespace="synthetic/fixed-state",
        files=tuple(SubmissionHashBinding(label=n, sha256=d) for n, d in sorted(files.items())),
        structure_sha256=files["POSCAR"],
        script_sha256=files["submit.sh"],
    )
    binding = RemoteExecutionBindingV1.issue(
        runner_profile_ref=authorization.allowed_runner_profiles[0],
        transport_target="synthetic.invalid",
        namespace=manifest.namespace,
        remote_workdir="/synthetic/fixed-state",
        staged_ref=DomainRef(
            ref_type="immutable_vasp_staging", ref_id="synthetic.staged." + task_id
        ),
        staged_manifest_sha256=manifest.content_sha256,
        staged_readback_receipt_id="synthetic.readback.only",
        authorization_ref=authorization.authorization_id,
        service_identity="synthetic.service",
        scheduler_identity="synthetic.scheduler",
        job_start_verifier_ref=DomainRef(
            ref_type="job_start_manifest_verifier", ref_id="synthetic.verifier"
        ),
    )
    return PublishedVaspStateRunConfiguration(
        project_root=str(project),
        publication_binding_path=str(workdir / "candidate-state-inputs.json"),
        publication_binding_sha256=files["candidate-state-inputs.json"],
        execution_mode=mode,
        submission_script_path=str(script),
        submission_script_sha256=files["submit.sh"],
        partition="synthetic",
        staged_manifest=manifest,
        remote_execution_binding=binding,
        max_transfer_bytes=1024 * 1024,
    )


class BoundRecordingRunner(RecordingRunner):
    def submit(self, request):
        result = super().submit(request)
        return result.model_copy(
            update={
                "run_handle": result.run_handle.model_copy(
                    update={"remote_execution_binding": request.remote_execution_binding}
                )
            }
        )

    def collect_artifacts(self, request):
        result = super().collect_artifacts(request)
        return result.model_copy(
            update={
                "artifact_bundle": ArtifactBundle(
                    run_id=request.run_handle.run_id,
                    artifacts=[
                        ArtifactReceipt(
                            artifact_id="synthetic.collected." + name,
                            uri="ssh://synthetic.invalid/synthetic/fixed-state/" + name,
                            sha256=hashlib.sha256(name.encode()).hexdigest(),
                            byte_size=len(name),
                            media_type="text/plain",
                            role=request.collection_package.artifact_role_plan[name],
                            producing_run_id=request.run_handle.run_id,
                        )
                        for name in request.collection_package.expected_required_files
                    ],
                )
            }
        )


@pytest.fixture
def materialization_case(tmp_path, queued_publication):
    load_chem_mcp_server()
    from servers.ml_state_dispatch import PublishedVaspStateMaterializer

    publication = copy.deepcopy(queued_publication)
    preparation = publication["admission_request"]["plan_request"]["preparation_request"]
    mode = preparation["snapshot"]["request"]["training_preview"]["execution_mode"]
    result = _call(tmp_path, "ml_train_publish_vasp_state", publication, mode)
    assert result["result_status"] == "ok", result
    spec = result["result"]["binding"]["task_spec"]
    auth = _authorization().model_copy(
        update={
            "authorization_id": spec["authorization_ref"]["ref_id"],
            "authorization_ticket_ref": spec["authorization_ref"]["ref_id"],
            "allowed_runner_profiles": [spec["runner_profile_ref"]],
            "allowed_plugins": ["vasp.default", "ops.ssh_slurm"],
            "max_storage_gb": 1.0,
            "target_environment": "cluster:synthetic.invalid",
            "stop_conditions": ["stop on synthetic rejection"],
        }
    )
    ticket = _ticket(
        authorization_ticket_id=auth.authorization_id,
        runner_profile_refs=auth.allowed_runner_profiles,
    ).model_copy(update={"resource_limits": spec["resource_hints"]})
    queue = SqliteQueueConsumer(
        database_path=_queue(publication),
        skip_authorization=False,
        authorization_ticket_resolver=lambda ref: ticket,
    )
    claimed = queue.claim_ready_task(task_id=spec["task_id"], claim_id="synthetic.claim")
    config = configuration(tmp_path, publication, mode, spec["task_id"], auth)
    calls = []

    def resolve(ref):
        calls.append(ref)
        return auth

    materializer = PublishedVaspStateMaterializer(
        configurations={spec["task_id"]: config}, authorization_resolver=resolve
    )
    return SimpleNamespace(
        project=tmp_path,
        publication=publication,
        spec=claimed.spec,
        queue=queue,
        config=config,
        auth=auth,
        request=_claimed_dispatch_request(claimed, claimed.dispatch_claim_id),
        materializer=materializer,
        calls=calls,
        mode=mode,
    )


@pytest.mark.parametrize("preparation_case", ["assist", "reproducible"], indirect=True)
def test_concrete_materialization_binds_sources_runtime_and_complete_collection(
    materialization_case,
):
    c = materialization_case
    before = {
        p: (p.read_bytes(), p.stat().st_mtime_ns) for p in c.project.rglob("*") if p.is_file()
    }
    result = c.materializer.materialize_dispatch(c.request)
    assert result.dispatch_request_sha256 == runner_dispatch_request_sha256(c.request)
    submit = result.submit_request
    assert submit.input_bundle.task_id == c.spec.task_id
    assert submit.execution_package.task_graph_ref.ref_id == c.spec.graph_id
    assert submit.execution_package.node_ref.ref_id == c.spec.node_id
    assert submit.remote_execution_binding == c.config.remote_execution_binding
    assert submit.input_bundle.workdir == Path(c.config.remote_execution_binding.remote_workdir)
    assert submit.input_bundle.workdir != Path(c.publication["workdir"])
    assert set(result.collection_package.expected_required_files) == {
        "POSCAR",
        "INCAR",
        "KPOINTS",
        "POTCAR",
        "OUTCAR",
        "vasprun.xml",
        "CONTCAR",
    }
    assert result.collection_package.sensitive_scan_required
    assert (
        "--nodes=1" in submit.input_bundle.command_preview
        and "--time=2" in submit.input_bundle.command_preview
    )
    assert len(submit.input_bundle.file_manifest) == 8
    assert len(c.calls) == 1
    assert c.queue.get_task(c.spec.task_id).spec == c.spec
    assert before == {
        p: (p.read_bytes(), p.stat().st_mtime_ns) for p in c.project.rglob("*") if p.is_file()
    }


@pytest.mark.parametrize(
    "field",
    [
        "campaign_id",
        "engine_family",
        "runner_profile_ref",
        "authorization_ref",
        "decision_package_ref",
        "task_payload",
        "resource_hints",
        "evidence_refs",
        "dispatch_claim_id",
        "queue_task_spec_sha256",
    ],
)
def test_full_dispatch_drift_is_rejected_before_authority(materialization_case, field):
    c = materialization_case
    value = copy.deepcopy(getattr(c.request, field))
    if isinstance(value, DomainRef):
        value = value.model_copy(update={"ref_id": "changed"})
    elif isinstance(value, dict):
        value["unexpected"] = "changed"
    elif isinstance(value, tuple):
        value = (*value, "changed")
    else:
        value = "b" * 64 if field.endswith("sha256") else "changed"
    with pytest.raises(RunnerSubmissionRejectedError):
        c.materializer.materialize_dispatch(c.request.model_copy(update={field: value}))
    assert not c.calls


@pytest.mark.parametrize(
    "name",
    [
        "POSCAR",
        "INCAR",
        "KPOINTS",
        "POTCAR",
        "POTCAR.manifest.json",
        "daily-input-publication.json",
        "candidate-state-inputs.json",
        "submit.sh",
    ],
)
def test_every_published_and_script_byte_is_pinned(materialization_case, name):
    c = materialization_case
    (Path(c.publication["workdir"]) / name).write_bytes(b"changed")
    with pytest.raises(RunnerSubmissionRejectedError):
        c.materializer.materialize_dispatch(c.request)
    assert not c.calls


@pytest.mark.parametrize(
    "change", ["pool", "potential", "sibling", "claim", "queue_symlink", "script_symlink"]
)
def test_original_sources_group_claim_and_paths_are_checked(materialization_case, change):
    c = materialization_case
    if change == "pool":
        prep = c.publication["admission_request"]["plan_request"]["preparation_request"]
        Path(
            prep["snapshot"]["request"]["candidate_predictions"]["request"]["pool_artifact"]["uri"]
        ).write_bytes(b"changed")
    elif change == "potential":
        Path(c.publication["potcar_component_paths"][0]).write_bytes(b"changed")
    elif change == "sibling":
        from chem_compute_core import read_sqlite_queue_tasks

        sibling = next(
            r
            for r in read_sqlite_queue_tasks(
                database_path=_queue(c.publication),
                task_ids=[
                    s["task_id"]
                    for s in c.publication["admission_request"]["plan_request"]["expected_plan"][
                        "task_specs"
                    ]
                ],
            )
            if r.spec.task_id != c.spec.task_id
        )
        _mutate_task(
            _queue(c.publication),
            sibling.spec.task_id,
            lambda row: row["spec"]["resource_hints"].update(max_cpus=2),
        )
    elif change == "claim":
        c.queue.release_dispatch_claim(task_id=c.spec.task_id, claim_id=c.request.dispatch_claim_id)
    else:
        path = Path(
            _queue(c.publication) if change == "queue_symlink" else c.config.submission_script_path
        )
        target = c.project / "symlink-target"
        target.write_bytes(path.read_bytes())
        path.unlink()
        path.symlink_to(target)
    with pytest.raises(RunnerSubmissionRejectedError):
        c.materializer.materialize_dispatch(c.request)
    assert not c.calls


@pytest.mark.parametrize(
    "change",
    [
        "identity",
        "expired",
        "profile",
        "plugin",
        "action",
        "command",
        "max_nodes",
        "max_cpus",
        "max_walltime_minutes",
        "max_storage_gb",
        "type",
        "environment",
        "stop_conditions",
        "runner_plugin",
    ],
)
def test_current_execution_authority_and_all_budgets_are_required(materialization_case, change):
    c = materialization_case
    from servers.ml_state_dispatch import PublishedVaspStateMaterializer

    changes = {
        "environment": {"target_environment": "cluster:changed"},
        "stop_conditions": {"stop_conditions": []},
        "runner_plugin": {"allowed_plugins": ["vasp.default"]},
        "identity": {"authorization_id": "changed"},
        "expired": {"expires_at": datetime.now(UTC) - timedelta(seconds=1)},
        "profile": {"allowed_runner_profiles": []},
        "plugin": {"allowed_plugins": []},
        "action": {"allowed_actions": []},
        "command": {"allowed_commands": ["false"]},
    }
    changed = changes.get(change, {change: 0})
    auth = object() if change == "type" else c.auth.model_copy(update=changed)
    materializer = PublishedVaspStateMaterializer(
        configurations={c.spec.task_id: c.config}, authorization_resolver=lambda ref: auth
    )
    with pytest.raises(RunnerSubmissionRejectedError):
        materializer.materialize_dispatch(c.request)


@pytest.mark.parametrize(
    "change",
    [
        "manifest",
        "structure",
        "script",
        "remote_profile",
        "remote_auth",
        "remote_namespace",
        "remote_manifest",
        "missing_binding",
        "mode",
        "transfer",
        "transfer_too_small",
    ],
)
def test_runtime_configuration_cannot_silently_replace_inputs_or_authority(
    materialization_case, change
):
    c = materialization_case
    from servers.ml_state_dispatch import (
        PublishedVaspStateMaterializer,
        PublishedVaspStateRunConfiguration,
    )

    data = c.config.model_dump(mode="json")
    if change in {"manifest", "structure", "script"}:
        m = c.config.staged_manifest
        files = tuple(f for f in m.files if f.label != "INCAR") if change == "manifest" else m.files
        data["staged_manifest"] = SubmissionInputManifest.issue(
            namespace=m.namespace,
            files=files,
            structure_sha256=m.script_sha256 if change == "structure" else m.structure_sha256,
            script_sha256=m.structure_sha256 if change == "script" else m.script_sha256,
        ).model_dump(mode="json")
        values = c.config.remote_execution_binding.model_dump(
            mode="python", exclude={"binding_id", "contract_version"}
        )
        values["staged_manifest_sha256"] = data["staged_manifest"]["content_sha256"]
        values["staged_ref"] = c.config.remote_execution_binding.staged_ref
        values["job_start_verifier_ref"] = c.config.remote_execution_binding.job_start_verifier_ref
        data["remote_execution_binding"] = RemoteExecutionBindingV1.issue(**values).model_dump(
            mode="json"
        )
    elif change.startswith("remote_"):
        values = c.config.remote_execution_binding.model_dump(
            mode="python", exclude={"binding_id", "contract_version"}
        )
        values[
            {
                "remote_profile": "runner_profile_ref",
                "remote_auth": "authorization_ref",
                "remote_namespace": "namespace",
                "remote_manifest": "staged_manifest_sha256",
            }[change]
        ] = "b" * 64 if change == "remote_manifest" else "changed"
        if change == "remote_namespace":
            values["remote_workdir"] = "/synthetic/changed"
        values["staged_ref"] = c.config.remote_execution_binding.staged_ref
        values["job_start_verifier_ref"] = c.config.remote_execution_binding.job_start_verifier_ref
        data["remote_execution_binding"] = RemoteExecutionBindingV1.issue(**values).model_dump(
            mode="json"
        )
    elif change == "missing_binding":
        data.pop("remote_execution_binding")
    elif change == "mode":
        data["execution_mode"] = "controlled"
    elif change == "transfer_too_small":
        data["max_transfer_bytes"] = 1
    else:
        data["max_transfer_bytes"] = 2 * 1024**3
    with pytest.raises((ValueError, RunnerSubmissionRejectedError)):
        config = PublishedVaspStateRunConfiguration.model_validate_json(json.dumps(data))
        PublishedVaspStateMaterializer(
            configurations={c.spec.task_id: config}, authorization_resolver=lambda ref: c.auth
        ).materialize_dispatch(c.request)


@pytest.mark.parametrize("change", ["claim", "source", "input", "script", "database_link"])
def test_authority_callback_cannot_change_sources_before_return(materialization_case, change):
    c = materialization_case
    from servers.ml_state_dispatch import PublishedVaspStateMaterializer

    def resolver(ref):
        if change == "claim":
            c.queue.release_dispatch_claim(
                task_id=c.spec.task_id, claim_id=c.request.dispatch_claim_id
            )
        elif change == "source":
            Path(c.publication["potcar_component_paths"][0]).write_bytes(b"changed")
        elif change == "database_link":
            path = Path(_queue(c.publication))
            target = c.project / "db-target"
            target.write_bytes(path.read_bytes())
            path.unlink()
            path.symlink_to(target)
        else:
            (
                Path(c.publication["workdir"]) / ("INCAR" if change == "input" else "submit.sh")
            ).write_bytes(b"changed")
        return c.auth

    with pytest.raises(RunnerSubmissionRejectedError):
        PublishedVaspStateMaterializer(
            configurations={c.spec.task_id: c.config}, authorization_resolver=resolver
        ).materialize_dispatch(c.request)


def test_active_mode_conflict_never_resolves_authority(materialization_case):
    from chem_compute_core.execution_mode import execution_mode_scope

    c = materialization_case
    with execution_mode_scope("controlled"), pytest.raises(RunnerSubmissionRejectedError):
        c.materializer.materialize_dispatch(c.request)
    assert not c.calls


def test_current_authority_requires_finite_budget(materialization_case):
    from servers.ml_state_dispatch import PublishedVaspStateMaterializer

    c = materialization_case
    invalid = c.auth.model_copy(update={"max_storage_gb": float("nan")})
    with pytest.raises(RunnerSubmissionRejectedError):
        PublishedVaspStateMaterializer(
            configurations={c.spec.task_id: c.config}, authorization_resolver=lambda ref: invalid
        ).materialize_dispatch(c.request)


def test_config_is_copied_and_output_cannot_mutate_future_materialization(materialization_case):
    c = materialization_case
    c.config.remote_execution_binding.staged_ref.ref_id = "mutated original config"
    first = c.materializer.materialize_dispatch(c.request)
    first.submit_request.input_bundle.command_preview.append("mutated result")
    first.submit_request.remote_execution_binding.staged_ref.ref_id = "mutated output"
    second = c.materializer.materialize_dispatch(c.request)
    assert "mutated result" not in second.submit_request.input_bundle.command_preview
    assert second.submit_request.remote_execution_binding.staged_ref.ref_id.startswith(
        "synthetic.staged."
    )


def test_new_source_process_can_materialize_without_tool_registration(materialization_case):
    import os
    import subprocess
    import sys

    c = materialization_case
    source_root = Path(__file__).resolve().parents[3] / "tools/mcp"
    payload = c.project / "process-context.json"
    payload.write_text(
        json.dumps(
            {
                "request": c.request.model_dump(mode="json"),
                "config": c.config.model_dump(mode="json"),
                "authorization": c.auth.model_dump(mode="json"),
            }
        )
    )
    script = c.project / "new-process.py"
    script.write_text("""import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from chem_compute_core import RunnerDispatchRequest
from chem_compute_core.contracts import ComputeAuthorization
from servers.ml_state_dispatch import PublishedVaspStateMaterializer, PublishedVaspStateRunConfiguration
raw = json.loads(Path(sys.argv[2]).read_text())
request = RunnerDispatchRequest.model_validate_json(json.dumps(raw["request"]))
config = PublishedVaspStateRunConfiguration.model_validate_json(json.dumps(raw["config"]))
authority = ComputeAuthorization.model_validate_json(json.dumps(raw["authorization"]))
result = PublishedVaspStateMaterializer(configurations={request.task_id: config}, authorization_resolver=lambda ref: authority).materialize_dispatch(request)
print(json.dumps({"source": result.dispatch_request_sha256, "files": result.collection_package.expected_required_files}))
""")
    result = subprocess.run(
        [sys.executable, str(script), str(source_root), str(payload)],
        env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    value = json.loads(result.stdout)
    assert value["source"] == runner_dispatch_request_sha256(c.request)
    assert len(value["files"]) == 7
    assert c.queue.get_task(c.spec.task_id).dispatch_claim_id == c.request.dispatch_claim_id


@pytest.mark.parametrize(
    "external_preparation_case",
    [(m, f) for m in ("assist", "reproducible") for f in ("plain", "electrochemical")],
    indirect=True,
)
def test_external_artifact_scope_is_current_explicit_and_never_inferred(
    external_publication_case, monkeypatch
):
    c = external_publication_case
    project = c.worker.project_root
    publication = _call(project, "ml_train_publish_vasp_state", c.publication, c.mode)
    assert publication["result_status"] == "ok", publication
    raw = publication["result"]["binding"]["task_spec"]
    auth = _authorization().model_copy(
        update={
            "authorization_id": raw["authorization_ref"]["ref_id"],
            "authorization_ticket_ref": raw["authorization_ref"]["ref_id"],
            "allowed_runner_profiles": [raw["runner_profile_ref"]],
            "allowed_plugins": ["vasp.default", "ops.ssh_slurm"],
            "max_storage_gb": 1.0,
            "target_environment": "cluster:synthetic.invalid",
            "stop_conditions": ["stop on synthetic rejection"],
        }
    )
    ticket = _ticket(
        authorization_ticket_id=auth.authorization_id,
        runner_profile_refs=auth.allowed_runner_profiles,
    ).model_copy(update={"resource_limits": raw["resource_hints"]})
    queue = SqliteQueueConsumer(
        database_path=c.admission["queue_database_path"],
        skip_authorization=False,
        authorization_ticket_resolver=lambda ref: ticket,
    )
    claimed = queue.claim_ready_task(task_id=raw["task_id"], claim_id="external.synthetic.claim")
    request = _claimed_dispatch_request(claimed, claimed.dispatch_claim_id)
    config = configuration(project, c.publication, c.mode, raw["task_id"], auth)
    from servers.ml_state_dispatch import PublishedVaspStateMaterializer

    calls = []

    def resolve(ref):
        calls.append(ref)
        return auth

    def forbidden(*a, **kw):
        pytest.fail("materializer mutated queue or invoked remote/model execution")

    monkeypatch.setattr("chem_compute_core.SqliteQueueConsumer.__init__", forbidden)
    monkeypatch.setattr("chem_mcp_shared.run_remote_process", forbidden)
    monkeypatch.setattr("chem_mcp_shared.run_process", forbidden)
    with pytest.raises(RunnerSubmissionRejectedError, match="caller artifact scope"):
        PublishedVaspStateMaterializer(
            configurations={request.task_id: config}, authorization_resolver=resolve
        ).materialize_dispatch(request)
    assert not calls
    config = config.model_copy(update={"artifact_read_root": str(c.root)})
    before = (list(c.fake.calls), list(c.fake.predict_calls))
    result = PublishedVaspStateMaterializer(
        configurations={request.task_id: config}, authorization_resolver=resolve
    ).materialize_dispatch(request)
    assert result.dispatch_request_sha256 == runner_dispatch_request_sha256(request)
    assert len(calls) == 1
    assert before == (c.fake.calls, c.fake.predict_calls)
    config = config.model_copy(update={"artifact_read_root": str(project)})
    with pytest.raises(RunnerSubmissionRejectedError):
        PublishedVaspStateMaterializer(
            configurations={request.task_id: config}, authorization_resolver=resolve
        ).materialize_dispatch(request)
    assert len(calls) == 1


def test_generated_request_reaches_existing_ssh_runner_with_fake_executor(materialization_case):
    from chem_compute_ops.ssh_slurm_runner import (
        RemoteCommandResult,
        SshSlurmRunner,
        SshSlurmTransportProfile,
    )
    from packages.chem_compute_ops.tests.test_ssh_slurm_runner import RecordingRemoteExecutor

    c = materialization_case
    request = c.materializer.materialize_dispatch(c.request).submit_request
    profile = SshSlurmTransportProfile(
        profile_id=request.runner_profile_id,
        ssh_target="synthetic.invalid",
        remote_root="/synthetic",
        ssh_executable="/usr/bin/ssh",
        allowed_commands=("sbatch", "squeue", "sacct", "tail", "sha256sum", "scancel"),
        connect_timeout_seconds=1,
        command_timeout_seconds=1,
        source_profile_ref="synthetic.profile",
    )
    executor = RecordingRemoteExecutor(
        responses=[RemoteCommandResult(return_code=0, stdout="Submitted batch job 4242\n")],
        transport_profile=profile,
    )
    request.authorization.target_environment = "cluster:synthetic.invalid"
    runner = SshSlurmRunner(transport_profile=profile, executor=executor)
    result = runner.submit(request)
    assert result.failure is None, result.model_dump(mode="json")
    assert result.run_handle.external_id == "4242"
    assert result.run_handle.remote_execution_binding == c.config.remote_execution_binding
    assert request.canonical_execution_context is None
    assert executor.calls[0][0:2] == ("synthetic.invalid", "/synthetic/fixed-state")
    assert executor.calls[0][2] == request.input_bundle.command_preview
