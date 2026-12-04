"""Project read permissions on accepted fixed states; fake transport only."""

import hashlib
import json
from datetime import UTC, datetime
from fnmatch import fnmatchcase
from pathlib import Path

import pytest
import yaml
from _mcp_router_helpers import load_chem_mcp_server
from chem_compute_ops.remote_artifact_manifest import artifact_manifest_command
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore
from chem_compute_ops.ssh_slurm_runner import (
    RemoteCommandResult,
    SshSlurmRunner,
    SshSlurmTransportProfile,
)
from packages.chem_compute_campaign.tests.test_runner_adapter_restart import _durable
from packages.chem_compute_ops.tests.test_ssh_slurm_runner import RecordingRemoteExecutor
from test_project_fixed_state_authority import bound_case as bound_case
from test_project_fixed_state_authority import lease_context as lease_context
from test_project_fixed_state_authority import preparation_case as preparation_case
from test_project_fixed_state_authority import project_authority_case as project_authority_case
from test_project_fixed_state_authority import publication_case as publication_case
from test_project_fixed_state_authority import queued_publication as queued_publication

from chem_compute_campaign import CampaignDagNodeSpec, CampaignQueueOrchestrator
from chem_compute_core import QueueTaskState


def test_lifecycle_resolver_requires_complete_trusted_configuration():
    load_chem_mcp_server()
    from servers.ml_state_lifecycle import ProjectLeaseFixedStateLifecycleAuthorizationResolver

    with pytest.raises(ValueError):
        ProjectLeaseFixedStateLifecycleAuthorizationResolver(
            task_specs=(),
            configurations={},
            accepted_context_reader=None,
            authorization_context={},
            ticket_paths={},
        )


@pytest.fixture
def accepted_case(tmp_path, project_authority_case):
    from servers.ml_state_dispatch import _COLLECT_FILES
    from servers.ml_state_lifecycle import ProjectLeaseFixedStateLifecycleAuthorizationResolver

    c = project_authority_case
    spec, config = c["spec"], c["config"]
    profile = SshSlurmTransportProfile(
        profile_id=spec.runner_profile_ref,
        ssh_target="synthetic.invalid",
        remote_root="/synthetic",
        ssh_executable="/usr/bin/ssh",
        connect_timeout_seconds=1,
        command_timeout_seconds=1,
        allowed_commands=("sbatch", "squeue", "sacct", "tail", "sha256sum", "scancel", "python3"),
        source_profile_ref="synthetic.profile",
    )
    lower_path = tmp_path / "accepted-bottom.sqlite3"
    executor = RecordingRemoteExecutor(
        [RemoteCommandResult(0, "Submitted batch job 4242\n")], profile
    )
    bottom = SshSlurmRunner(
        transport_profile=profile,
        executor=executor,
        state_store=SqliteDurableStateStore(database_path=lower_path),
        state_namespace="synthetic.fixed",
    )
    adapter_path = tmp_path / "accepted-adapter"
    adapter = _durable(
        adapter_path,
        bottom,
        c["auth"],
        supported_profiles=(spec.runner_profile_ref,),
        dispatch_materializer=c["provider"],
    )
    orchestrator = CampaignQueueOrchestrator(
        queue_consumer=c["queue"], runner_dispatcher=c["dispatcher"](adapter)
    )
    (receipt,) = orchestrator.dispatch_ready_tasks(campaign_id=spec.campaign_id, limit=1)
    assert receipt.run_id
    entry = adapter._journal.read()[1].entries[spec.task_id]
    handle = entry.result.run_handle
    args = {
        **c["args"],
        "lease_id": "synthetic.lifecycle",
        "allowed_operations": ["observe", "collect"],
    }
    created = c["authorization"].authorization_create_project_lease(args)
    args["project_lease_path"] = created["lease_path"]
    commands = {
        "run.observe": ["squeue -h -j 4242 -o %T", "sacct -n -X -j 4242 --format=State"],
        "run.collect": [
            " ".join(artifact_manifest_command(list(_COLLECT_FILES), config.max_transfer_bytes))
        ],
    }
    paths = {}
    for action, values in commands.items():
        issued = c["authorization"].issue_project_operation_ticket(
            args,
            action=action,
            engine="vasp",
            operation=action.split(".")[1],
            target=profile.ssh_target,
            remote_paths=[handle.remote_execution_binding.remote_workdir],
            expected_artifacts=list(_COLLECT_FILES) if action == "run.collect" else [],
            command_candidates=values,
        )
        assert issued["status"] == "authorized", issued
        paths[action] = issued["ticket_path"]
    read_calls, overrides = [], {}

    def read(active_handle):
        read_calls.append(active_handle.model_copy(deep=True))
        return overrides.get("entry", adapter._journal.read()[1].entries[spec.task_id])

    options = dict(
        task_specs=(spec,),
        configurations={spec.task_id: config},
        accepted_context_reader=read,
        authorization_context=c["options"]["authorization_context"],
        ticket_paths=paths,
    )
    resolver = ProjectLeaseFixedStateLifecycleAuthorizationResolver(**options)

    def restart(responses):
        fake = RecordingRemoteExecutor(responses, profile)
        lower = SshSlurmRunner(
            transport_profile=profile,
            executor=fake,
            state_store=SqliteDurableStateStore(database_path=lower_path),
            state_namespace="synthetic.fixed",
        )
        active = _durable(
            adapter_path,
            lower,
            c["auth"],
            supported_profiles=(spec.runner_profile_ref,),
            resolver=resolver,
        )
        return active, fake

    return dict(
        base=c,
        spec=spec,
        config=config,
        entry=entry,
        handle=handle,
        receipt=receipt,
        resolver=resolver,
        options=options,
        paths=paths,
        commands=commands,
        lease=Path(created["lease_path"]),
        args=args,
        reader_calls=read_calls,
        overrides=overrides,
        restart=restart,
        submit_executor=executor,
    )


def _manifest(c):
    return json.dumps(
        {
            "schema_version": "chem.compute.remote-artifact-manifest.v1",
            "artifacts": [
                {
                    "filename": name,
                    "sha256": hashlib.sha256(name.encode()).hexdigest(),
                    "byte_size": len(name),
                }
                for name in c["entry"].collection_package.expected_required_files
            ],
        }
    )


@pytest.mark.parametrize("preparation_case", ["assist", "reproducible"], indirect=True)
@pytest.mark.parametrize("old_submit_status", ["revoked", "expired"])
def test_current_project_permissions_complete_original_queue_after_both_restarts(
    accepted_case, old_submit_status
):
    c = accepted_case
    original = c["spec"].model_dump(mode="json")
    current, fake = c["restart"](
        [
            RemoteCommandResult(0, "COMPLETED\n"),
            RemoteCommandResult(0, "COMPLETED\n"),
            RemoteCommandResult(0, _manifest(c)),
        ]
    )
    # Old submission scope no longer grants anything, but accepted history remains.
    if old_submit_status == "revoked":
        c["base"]["authorization"].authorization_revoke_project_lease(
            {
                **c["base"]["args"],
                "lease_path": str(c["base"]["lease"]),
                "reason": "synthetic old scope ended",
            }
        )
    else:
        _change(c["base"]["lease"], expires_at=datetime(2020, 1, 1, tzinfo=UTC).isoformat())
    spec = c["spec"]
    node = CampaignDagNodeSpec(
        node_id=spec.node_id,
        engine_family="vasp",
        owner_package="chem_compute_vasp",
        node_type="compute_task",
        task_ref_id=spec.task_id,
        task_ref_type="local_test_task",
    )
    orchestrator = CampaignQueueOrchestrator(
        queue_consumer=c["base"]["queue"], runner_dispatcher=c["base"]["dispatcher"](current)
    )
    (report,) = orchestrator.reconcile_active_tasks(
        campaign_id=spec.campaign_id, graph_id=spec.graph_id, nodes=(node,)
    )
    assert report.disposition == "reconciled_completed", report
    task = c["base"]["queue"].get_task(spec.task_id)
    assert task.state == QueueTaskState.COMPLETED
    assert task.spec.model_dump(mode="json") == original
    assert len(task.produced_evidence_refs) == 7
    assert len(c["submit_executor"].calls) == 1
    assert [call[2][0] for call in fake.calls] == ["squeue", "squeue", "python3"]
    assert all(call[:2] == c["submit_executor"].calls[0][:2] for call in fake.calls)


@pytest.mark.parametrize("action", ["run.observe", "run.collect"])
def test_single_current_action_is_read_only_and_does_not_reuse_submit_permission(
    accepted_case, action
):
    c = accepted_case
    before = {
        str(p): p.read_bytes() for p in Path(c["args"]["evidence_root"]).rglob("*") if p.is_file()
    }
    authority = c["resolver"](c["handle"], action)
    assert authority.allowed_actions == [action]
    assert authority.authorization_id != c["entry"].request.authorization.authorization_id
    assert authority.target_environment == "cluster:synthetic.invalid"
    assert len(c["reader_calls"]) >= 2
    assert before == {
        str(p): p.read_bytes() for p in Path(c["args"]["evidence_root"]).rglob("*") if p.is_file()
    }


def _change(path, **values):
    raw = yaml.safe_load(Path(path).read_text())
    raw.update(values)
    Path(path).write_text(yaml.safe_dump(raw))


@pytest.mark.parametrize("action", ["run.observe", "run.collect"])
@pytest.mark.parametrize(
    "fault",
    [
        "revoked",
        "expired",
        "ticket_expired",
        "ticket_command",
        "ticket_path",
        "ticket_action",
        "ticket_engine",
        "ticket_artifact",
        "parent_changed",
    ],
)
def test_current_authority_denial_happens_before_transport(accepted_case, action, fault):
    c = accepted_case
    if fault == "revoked":
        c["base"]["authorization"].authorization_revoke_project_lease(
            {**c["args"], "lease_path": str(c["lease"]), "reason": "synthetic"}
        )
    elif fault in {"expired", "parent_changed"}:
        _change(
            c["lease"],
            **(
                {"expires_at": datetime(2020, 1, 1, tzinfo=UTC).isoformat()}
                if fault == "expired"
                else {"purpose": "changed"}
            ),
        )
    else:
        changes = {
            "ticket_expired": {"expires_at": datetime(2020, 1, 1, tzinfo=UTC).isoformat()},
            "ticket_command": {"allowed_commands": ["squeue *", "python3 *"]},
            "ticket_path": {"remote_paths": ["/outside"]},
            "ticket_action": {"allowed_actions": ["run.submit", "submit"]},
            "ticket_engine": {"engine": "gaussian"},
            "ticket_artifact": {"expected_artifacts": ["OUTCAR.bak"]},
        }[fault]
        _change(c["paths"][action], **changes)
    current, fake = c["restart"]([RemoteCommandResult(0, "COMPLETED\n")])
    with pytest.raises(ValueError):
        c["resolver"](c["handle"], action)
    with pytest.raises(ValueError):
        if action == "run.observe":
            current.get_status(c["handle"].run_id)
        else:
            current.collect_artifacts(c["handle"].run_id)
    assert not any(call[2][0] == "python3" for call in fake.calls)
    assert action == "run.collect" or not fake.calls


@pytest.mark.parametrize(
    "fault",
    [
        "handle",
        "job",
        "binding",
        "pending",
        "source",
        "collection",
        "type",
        "collection_id",
        "collection_attempt",
        "collection_location",
        "collection_role",
        "collection_scan",
        "collection_budget",
        "collection_policy",
    ],
)
def test_accepted_source_and_full_collection_identity_are_required(accepted_case, fault):
    c = accepted_case
    handle, entry = c["handle"].model_copy(deep=True), c["entry"].model_copy(deep=True)
    if fault == "handle":
        handle.run_id = "other"
    elif fault == "job":
        handle.external_id = "9999"
    elif fault == "binding":
        handle.remote_execution_binding = None
    elif fault == "pending":
        entry = entry.model_copy(update={"result": None})
    elif fault == "source":
        entry.dispatch_request.task_payload["changed"] = True
    elif fault == "collection":
        entry.collection_package.expected_required_files.pop()
    elif fault == "collection_id":
        entry.collection_package.collection_package_id = "other.plan"
    elif fault == "collection_attempt":
        entry.collection_package.execution_attempt_ref.ref_type = "other_type"
    elif fault == "collection_location":
        entry.collection_package.source_locations = ["ssh://other.invalid/outside"]
    elif fault == "collection_role":
        entry.collection_package.artifact_role_plan["POTCAR"] = "raw_output"
    elif fault == "collection_scan":
        entry.collection_package.sensitive_scan_required = False
    elif fault == "collection_budget":
        entry.collection_package.max_transfer_bytes += 1
    elif fault == "collection_policy":
        entry.collection_package.missing_file_policy = "allow_missing"
    elif fault == "type":
        entry = entry.model_dump(mode="json")
    c["overrides"]["entry"] = entry
    with pytest.raises(ValueError):
        c["resolver"](handle, "run.collect")


@pytest.mark.parametrize(
    "action", ["run.submit", "run.cancel", "run.logs", "queue.dispatch", "collect"]
)
def test_unrequested_actions_cannot_gain_lifecycle_permission(accepted_case, action):
    c = accepted_case
    with pytest.raises(ValueError):
        c["resolver"](c["handle"], action)
    assert not c["reader_calls"]


def test_current_authority_reader_drift_and_returned_objects_are_isolated(
    accepted_case, monkeypatch
):
    c = accepted_case
    first = c["resolver"](c["handle"], "run.collect")
    expected = first.model_dump(mode="json")
    first.allowed_actions.append("run.cancel")
    first.allowed_commands.append("*")
    assert c["resolver"](c["handle"], "run.collect").model_dump(mode="json") == expected
    original = c["base"]["authorization"].validate_project_lease_scope

    def drift(*args, **kwargs):
        result = original(*args, **kwargs)
        _change(c["lease"], purpose="drift during callback")
        return result

    monkeypatch.setattr(c["base"]["authorization"], "validate_project_lease_scope", drift)
    with pytest.raises(ValueError):
        c["resolver"](c["handle"], "run.collect")


def test_final_source_reader_cannot_revoke_current_authority_after_last_check(accepted_case):
    from servers.ml_state_lifecycle import ProjectLeaseFixedStateLifecycleAuthorizationResolver

    c = accepted_case
    original = c["options"]["accepted_context_reader"]
    calls = []

    def reader(handle):
        entry = original(handle)
        calls.append(1)
        if len(calls) == 2:
            c["base"]["authorization"].authorization_revoke_project_lease(
                {
                    **c["args"],
                    "lease_path": str(c["lease"]),
                    "reason": "source callback drift",
                }
            )
        return entry

    options = {**c["options"], "accepted_context_reader": reader}
    with pytest.raises(ValueError):
        ProjectLeaseFixedStateLifecycleAuthorizationResolver(**options)(c["handle"], "run.collect")


@pytest.mark.parametrize(
    "fault", ["storage", "profile", "artifacts", "artifact_glob", "malformed_artifacts"]
)
def test_reissued_current_ticket_cannot_bypass_parent_collection_limits(accepted_case, fault):
    from servers.ml_state_dispatch import _COLLECT_FILES
    from servers.ml_state_lifecycle import ProjectLeaseFixedStateLifecycleAuthorizationResolver

    c = accepted_case
    changes = {
        "storage": {
            "resource_limits": {**c["args"]["resource_limits"], "max_storage_gb": 1 / 1024**3}
        },
        "profile": {"runner_profile_refs": ["other.profile"]},
        "artifacts": {"expected_artifacts": ["OUTCAR"]},
        "artifact_glob": {"expected_artifacts": ["*.xml"]},
        "malformed_artifacts": {"expected_artifacts": ["*", {"invalid": "type"}]},
    }[fault]
    _change(c["lease"], **changes)
    # Reissue from the actual current parent: do not mistake a stale parent hash
    # or stale issuer ID denial for validation of the specific parent limit.
    issued = c["base"]["authorization"].issue_project_operation_ticket(
        {
            **c["args"],
            **({"expected_artifacts": ["OUTCAR"]} if fault == "artifacts" else {}),
        },
        action="run.collect",
        engine="vasp",
        operation="collect",
        target="synthetic.invalid",
        remote_paths=[c["handle"].remote_execution_binding.remote_workdir],
        expected_artifacts=["OUTCAR"] if fault == "artifacts" else list(_COLLECT_FILES),
        command_candidates=c["commands"]["run.collect"],
    )
    assert issued["status"] == "authorized", issued
    resolver = ProjectLeaseFixedStateLifecycleAuthorizationResolver(
        **{
            **c["options"],
            "ticket_paths": {**c["paths"], "run.collect": issued["ticket_path"]},
        }
    )
    expected = {"storage": "storage limit", "profile": "profile not authorized"}.get(
        fault, "artifacts not authorized"
    )
    with pytest.raises(ValueError, match=expected):
        resolver(c["handle"], "run.collect")


def test_second_source_observation_must_preserve_complete_accepted_context(accepted_case):
    from servers.ml_state_lifecycle import ProjectLeaseFixedStateLifecycleAuthorizationResolver

    c = accepted_case
    original = c["options"]["accepted_context_reader"]
    calls = []

    def reader(handle):
        entry = original(handle).model_copy(deep=True)
        calls.append(1)
        if len(calls) == 2:
            entry.request.authorization.purpose = "changed accepted context"
            # Preserve the internally validated projection while changing a
            # non-permission source field between the two reads.
        return entry

    with pytest.raises(ValueError, match="accepted source changed"):
        ProjectLeaseFixedStateLifecycleAuthorizationResolver(
            **{
                **c["options"],
                "accepted_context_reader": reader,
            }
        )(c["handle"], "run.observe")


def test_current_observe_accounting_fallback_and_literal_manifest_scope(accepted_case):
    c = accepted_case
    current, fake = c["restart"](
        [
            RemoteCommandResult(0, ""),
            RemoteCommandResult(0, "COMPLETED\n"),
        ]
    )
    assert current.get_status(c["handle"].run_id).state == "completed"
    assert [call[2][0] for call in fake.calls] == ["squeue", "sacct"]
    authority = c["resolver"](c["handle"], "run.collect")
    exact = c["commands"]["run.collect"][0]
    assert any(fnmatchcase(exact, p) for p in authority.allowed_commands)
    for widened in [exact.replace("OUTCAR", "OTHER"), exact + " extra", "python3 arbitrary"]:
        assert not any(fnmatchcase(widened, p) for p in authority.allowed_commands)
