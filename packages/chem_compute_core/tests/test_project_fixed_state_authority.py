"""Current project authority on the original fixed-state path; no real execution."""

import copy
import hashlib
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import yaml
from chem_compute_core.authorization import build_compute_authorization_from_ticket
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore
from packages.chem_compute_campaign.tests.test_runner_adapter_restart import _durable
from test_bound_fixed_state_dispatch_mcp import bound_case as bound_case
from test_bound_fixed_state_dispatch_mcp import preparation_case as preparation_case
from test_bound_fixed_state_dispatch_mcp import publication_case as publication_case
from test_bound_fixed_state_dispatch_mcp import queued_publication as queued_publication
from test_project_mcp_router import load_chem_mcp_server

from chem_compute_campaign import CampaignQueueOrchestrator
from chem_compute_core import DomainRef, InMemoryRunnerDispatcher, SqliteQueueConsumer


@pytest.fixture
def lease_context(tmp_path, monkeypatch):
    load_chem_mcp_server()
    from servers import authorization

    evidence = tmp_path / "authority-evidence"
    evidence.mkdir()
    project = tmp_path / "authority-project"
    project.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence))
    monkeypatch.delenv("CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT", raising=False)
    monkeypatch.delenv("CHEM_COMPUTE_PROJECT_ROOT", raising=False)
    args = dict(
        project_root=str(project),
        evidence_root=str(evidence),
        target="synthetic.invalid",
        remote_root="/synthetic",
        engines=["vasp"],
        allowed_operations=["submit"],
        resource_budget="nodes<=2; cpus<=8",
        walltime_budget="01:00:00",
        resource_limits=dict(
            max_nodes=2, max_cpus=8, max_gpus=0, max_walltime_minutes=60, max_storage_gb=2.0
        ),
        runner_profile_refs=["synthetic.vasp"],
        expected_artifacts=["*"],
        stop_condition="stop on synthetic fixture failure",
        ttl_seconds=600,
    )
    return authorization, args


def test_lease_structured_limits_are_optional_and_round_trip(lease_context):
    authorization, args = lease_context
    server = load_chem_mcp_server()
    result = server.invoke_mcp_tool(
        "authorization",
        "authorization_create_project_lease",
        server.build_tools("authorization"),
        args,
        execution_mode="assist",
    )
    assert result["call_status"] == "ok", result
    created = result["payload"]
    assert created["lease"]["resource_limits"] == args["resource_limits"]
    assert created["lease"]["runner_profile_refs"] == args["runner_profile_refs"]
    old = {k: v for k, v in args.items() if k not in {"resource_limits", "runner_profile_refs"}}
    old["lease_id"] = "synthetic.legacy.lease"
    assert authorization.authorization_create_project_lease(old)["status"] == "ok"


@pytest.mark.parametrize(
    "field,value",
    [
        ("resource_limits", {"max_cpus": 1}),
        ("resource_limits", None),
        ("runner_profile_refs", []),
        ("runner_profile_refs", ["*"]),
        ("runner_profile_refs", [" profile "]),
        ("runner_profile_refs", "synthetic.vasp"),
    ]
    + [
        ("resource_limits", {"REPLACE": (name, value)})
        for name, value in [
            ("max_cpus", True),
            ("max_nodes", 1.5),
            ("max_gpus", -1),
            ("max_walltime_minutes", "60"),
            ("max_storage_gb", float("nan")),
            ("max_storage_gb", float("inf")),
            ("unknown", 2),
        ]
    ],
)
def test_invalid_explicit_scope_is_rejected(lease_context, field, value):
    authorization, args = lease_context
    if isinstance(value, dict) and "REPLACE" in value:
        name, number = value["REPLACE"]
        value = {**args["resource_limits"], name: number}
    args[field] = value
    with pytest.raises(ValueError):
        authorization.authorization_create_project_lease(args)


@pytest.fixture
def project_authority_case(tmp_path, monkeypatch, bound_case, lease_context):
    from servers.ml_state_authorization import ProjectLeaseFixedStateAuthorizationResolver
    from servers.ml_state_dispatch import _COLLECT_FILES, fixed_vasp_submission_command

    authorization, args = lease_context
    c = bound_case
    spec, config = c["spec"], c["config"]
    args.update(
        project_root=config.project_root,
        resource_limits={**spec.resource_hints, "max_storage_gb": 2.0},
        runner_profile_refs=[spec.runner_profile_ref],
    )
    created = authorization.authorization_create_project_lease(args)
    args["project_lease_path"] = created["lease_path"]
    command = " ".join(fixed_vasp_submission_command(spec.resource_hints, config))
    issued = authorization.issue_project_operation_ticket(
        args,
        action="submit_canonical_vasp_task",
        engine="vasp",
        operation="submit",
        target="synthetic.invalid",
        remote_paths=[config.remote_execution_binding.remote_workdir],
        expected_artifacts=list(_COLLECT_FILES),
        command_candidates=[command],
    )
    assert issued["status"] == "authorized", issued
    from chem_compute_core import RemoteExecutionBindingV1

    binding = RemoteExecutionBindingV1.issue(
        **config.remote_execution_binding.model_dump(
            exclude={
                "binding_id",
                "contract_version",
                "authorization_ref",
                "staged_ref",
                "job_start_verifier_ref",
            }
        ),
        authorization_ref=issued["ticket_id"],
        staged_ref=config.remote_execution_binding.staged_ref,
        job_start_verifier_ref=config.remote_execution_binding.job_start_verifier_ref,
    )
    config = config.model_copy(update={"remote_execution_binding": binding})
    options = dict(
        task_specs=(spec,),
        configurations={spec.task_id: config},
        authorization_context={k: args[k] for k in ("project_root", "evidence_root")},
        ticket_path=issued["ticket_path"],
    )
    resolver = ProjectLeaseFixedStateAuthorizationResolver(**options)
    current = resolver(spec.authorization_ref)
    auth = build_compute_authorization_from_ticket(
        current.ticket, operator="synthetic", purpose="fixture"
    )
    from servers.ml_state_dispatch import PublishedVaspStateMaterializer

    queue = SqliteQueueConsumer(
        database_path=c["request"]["admission_request"]["plan_request"]["preparation_request"][
            "queue_database_path"
        ],
        skip_authorization=False,
        authorization_ticket_resolver=resolver,
        target_environment=auth.target_environment,
    )
    provider = PublishedVaspStateMaterializer(
        configurations={spec.task_id: config}, authorization_resolver=resolver
    )
    adapter = _durable(
        tmp_path / "current-project-adapter",
        c["runner"],
        auth,
        supported_profiles=(spec.runner_profile_ref,),
        dispatch_materializer=provider,
    )
    store = SqliteDurableStateStore(database_path=tmp_path / "project-dispatch.sqlite3")

    def dispatcher(active_adapter):
        result = InMemoryRunnerDispatcher(
            skip_authorization=False,
            authorization_ticket_resolver=resolver,
            target_environment=auth.target_environment,
            state_store=store,
            state_namespace="synthetic.project.fixed-state",
        )
        result.register_runner("vasp", active_adapter)
        return result

    return dict(
        **{
            k: v
            for k, v in c.items()
            if k not in {"auth", "config", "queue", "provider", "adapter", "dispatcher"}
        },
        auth=auth,
        config=config,
        queue=queue,
        provider=provider,
        adapter=adapter,
        dispatcher=dispatcher,
        authorization=authorization,
        args=args,
        lease=Path(created["lease_path"]),
        ticket=Path(issued["ticket_path"]),
        options=options,
        resolver=resolver,
    )


def _tree(root):
    return {
        str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob("*") if p.is_file()
    }


def _change(path, **values):
    raw = yaml.safe_load(path.read_text())
    raw.update(values)
    path.write_text(yaml.safe_dump(raw))


@pytest.mark.parametrize("preparation_case", ["assist", "reproducible"], indirect=True)
def test_current_project_lease_dispatches_and_restores_accepted_state(
    tmp_path, project_authority_case
):
    c = project_authority_case
    spec = c["spec"]
    before = _tree(Path(c["args"]["evidence_root"]))
    assert c["resolver"](spec.authorization_ref).ticket.allowed_actions == [
        "queue.dispatch",
        "runner.dispatch",
        "run.submit",
    ]
    orchestrator = CampaignQueueOrchestrator(
        queue_consumer=c["queue"], runner_dispatcher=c["dispatcher"](c["adapter"])
    )
    (receipt,) = orchestrator.dispatch_ready_tasks(campaign_id=spec.campaign_id, limit=1)
    assert receipt.run_id == "run.cluster.adapter.001"
    assert len(c["runner"].submit_requests) == 1
    assert (
        c["runner"].submit_requests[0].authorization.authorization_id == c["auth"].authorization_id
    )
    restored = _durable(
        tmp_path / "current-project-adapter",
        c["runner"],
        c["auth"],
        supported_profiles=(spec.runner_profile_ref,),
    )
    entry = c["adapter"]._journal.read()[1].entries[spec.task_id]
    assert restored.recover_accepted_submission(entry.dispatch_request).run_id == receipt.run_id
    assert len(c["runner"].submit_requests) == 1
    assert c["queue"].get_task(spec.task_id).spec == spec
    assert _tree(Path(c["args"]["evidence_root"])) == before


@pytest.mark.parametrize(
    "fault",
    [
        "revoke",
        "expire",
        "parent_change",
        "ticket_expire",
        "future",
        "project",
        "target",
        "path",
        "profile",
        "missing_limits",
        "missing_profiles",
        "command",
        "artifacts",
        "stop",
        "ticket_id",
        "engine",
        "operation",
        "ticket_budget",
        "text_budget",
        "text_walltime",
        "gpu",
        "storage",
        "cpu",
        "node",
        "walltime",
    ],
)
def test_current_authority_refusals_prevent_submission(tmp_path, project_authority_case, fault):
    c = project_authority_case
    if fault == "revoke":
        c["authorization"].authorization_revoke_project_lease(
            {**c["args"], "lease_path": str(c["lease"]), "reason": "synthetic"}
        )
    elif fault in {
        "expire",
        "parent_change",
        "profile",
        "missing_limits",
        "missing_profiles",
        "text_budget",
        "text_walltime",
        "gpu",
        "storage",
        "cpu",
        "node",
        "walltime",
    }:
        raw = yaml.safe_load(c["lease"].read_text())
        if fault == "expire":
            raw["expires_at"] = datetime(2020, 1, 1, tzinfo=UTC).isoformat()
        elif fault == "parent_change":
            raw["purpose"] = "changed"
        elif fault == "profile":
            raw["runner_profile_refs"] = ["different"]
        elif fault.startswith("missing_"):
            raw.pop("resource_limits" if fault == "missing_limits" else "runner_profile_refs")
        elif fault == "text_budget":
            raw["resource_budget"] = "nodes<=1; cpus<=0"
        elif fault == "text_walltime":
            raw["walltime_budget"] = "00:00:01"
        else:
            key = {
                "gpu": "max_gpus",
                "storage": "max_storage_gb",
                "cpu": "max_cpus",
                "node": "max_nodes",
                "walltime": "max_walltime_minutes",
            }[fault]
            raw["resource_limits"][key] = -1 if fault == "gpu" else 0
        c["lease"].write_text(yaml.safe_dump(raw))
        # Rebind the existing synthetic ticket digest to exercise current scope,
        # rather than relying only on the saved parent hash check.
        if fault != "parent_change":
            _change(
                c["ticket"],
                project_lease_sha256=hashlib.sha256(c["lease"].read_bytes()).hexdigest(),
            )
    else:
        values = {
            "ticket_expire": {"expires_at": datetime(2020, 1, 1, tzinfo=UTC).isoformat()},
            "future": {"created_at": (datetime.now(UTC) + timedelta(days=1)).isoformat()},
            "project": {"project_root": str(tmp_path / "other")},
            "target": {"target": "different"},
            "path": {"remote_paths": ["/outside"]},
            "command": {"allowed_commands": ["sbatch"]},
            "artifacts": {"expected_artifacts": ["OUTCAR.bak"]},
            "stop": {"stop_condition": ""},
            "ticket_id": {"authorization_id": "other"},
            "engine": {"engine": "gaussian"},
            "operation": {"operation": "observe"},
            "ticket_budget": {"resource_budget": "nodes<=100; cpus<=100"},
        }[fault]
        _change(c["ticket"], **values)
    with pytest.raises((ValueError, OSError)):
        c["resolver"](c["spec"].authorization_ref)
    assert (
        CampaignQueueOrchestrator(
            queue_consumer=c["queue"], runner_dispatcher=c["dispatcher"](c["adapter"])
        ).dispatch_ready_tasks(campaign_id=c["spec"].campaign_id, limit=1)
        == ()
    )
    assert not c["runner"].submit_requests


def test_resolver_rejects_unknown_source_and_does_not_create_missing_roots(project_authority_case):
    c = project_authority_case
    with pytest.raises(ValueError):
        c["resolver"](DomainRef(ref_type="authorization", ref_id="unknown"))
    from servers.ml_state_authorization import ProjectLeaseFixedStateAuthorizationResolver

    options = copy.deepcopy(c["options"])
    evidence = Path(options["authorization_context"]["evidence_root"])
    missing_project = evidence.parent / "empty-project"
    missing_project.mkdir()
    options["authorization_context"]["project_root"] = str(missing_project)
    before = {str(p) for p in evidence.rglob("*")}
    with pytest.raises((ValueError, OSError)):
        ProjectLeaseFixedStateAuthorizationResolver(**options)(c["spec"].authorization_ref)
    assert {str(p) for p in evidence.rglob("*")} == before


@pytest.mark.parametrize(
    "name", ["max_cpus", "max_nodes", "max_gpus", "max_walltime_minutes", "max_storage_gb"]
)
def test_valid_resource_request_above_each_explicit_cap_is_denied(project_authority_case, name):
    c = project_authority_case
    from servers.ml_state_authorization import ProjectLeaseFixedStateAuthorizationResolver

    options = dict(c["options"])
    resources = dict(c["spec"].resource_hints)
    resources[name] = c["auth"].model_dump()[name] + 1
    if name == "max_nodes":
        resources["max_cpus"] = resources[name]
    options["task_specs"] = (c["spec"].model_copy(update={"resource_hints": resources}),)
    with pytest.raises(ValueError, match="explicit project resource limits"):
        ProjectLeaseFixedStateAuthorizationResolver(**options)(c["spec"].authorization_ref)


@pytest.mark.parametrize(
    "field,value,expected",
    [
        ("resource_budget", "nodes<=1; cpus<=0", "original project text budget"),
        ("walltime_budget", "00:00:01", "original project text budget"),
        ("expected_artifacts", ["OUTCAR.bak"], "exact commands, paths or artifacts"),
    ],
)
def test_current_parent_constraints_cannot_be_bypassed_by_internal_ticket(
    project_authority_case, field, value, expected
):
    c = project_authority_case
    _change(c["lease"], **{field: value})
    values = {"project_lease_sha256": hashlib.sha256(c["lease"].read_bytes()).hexdigest()}
    if field != "expected_artifacts":
        values[field] = value
    _change(c["ticket"], **values)
    with pytest.raises(ValueError, match=expected):
        c["resolver"](c["spec"].authorization_ref)


@pytest.mark.parametrize("changed", ["ticket", "lease"])
def test_read_callback_drift_is_denied(project_authority_case, monkeypatch, changed):
    c = project_authority_case
    original = c["authorization"].validate_project_lease_scope
    calls = []

    def check(*args, **kwargs):
        result = original(*args, **kwargs)
        calls.append(1)
        if len(calls) == 1:
            _change(c[changed], purpose="synthetic drift during current scope check")
        return result

    monkeypatch.setattr(c["authorization"], "validate_project_lease_scope", check)
    with pytest.raises(ValueError):
        c["resolver"](c["spec"].authorization_ref)
    assert calls
    assert not c["runner"].submit_requests


def test_explicit_evidence_context_and_return_value_isolation(
    project_authority_case, monkeypatch, tmp_path
):
    c = project_authority_case
    wrong = tmp_path / "different-evidence"
    wrong.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(wrong))
    first = c["resolver"](c["spec"].authorization_ref)
    original = first.model_dump(mode="json")
    first.ticket.allowed_actions.append("run.cancel")
    first.ticket.resource_limits["max_cpus"] = 9999
    first.task_specs[0].task_payload["untrusted"] = True
    assert c["resolver"](c["spec"].authorization_ref).model_dump(mode="json") == original
    assert not list(wrong.iterdir())


def test_complete_bound_group_cannot_multiply_the_project_budget(project_authority_case):
    c = project_authority_case
    from servers.ml_state_authorization import ProjectLeaseFixedStateAuthorizationResolver

    options = dict(c["options"])
    second = c["spec"].model_copy(update={"task_id": "synthetic.second.state"})
    options["task_specs"] = (c["spec"], second)
    options["configurations"] = {c["spec"].task_id: c["config"], second.task_id: c["config"]}
    with pytest.raises(ValueError, match="bound state group exceeds explicit"):
        ProjectLeaseFixedStateAuthorizationResolver(**options)(c["spec"].authorization_ref)


@pytest.mark.parametrize("metacharacter", ["*", "?", "["])
def test_exact_submit_projection_cannot_grant_a_path_pattern(project_authority_case, metacharacter):
    c = project_authority_case
    from servers.ml_state_authorization import ProjectLeaseFixedStateAuthorizationResolver

    from chem_compute_core import RemoteExecutionBindingV1

    old = c["config"].remote_execution_binding
    options = dict(c["options"])
    binding = RemoteExecutionBindingV1.issue(
        **{
            k: getattr(old, k)
            for k in type(old).model_fields
            if k not in {"binding_id", "contract_version", "remote_workdir"}
        },
        remote_workdir="/synthetic/" + metacharacter + "/" + old.namespace,
    )
    options["configurations"] = {
        c["spec"].task_id: c["config"].model_copy(update={"remote_execution_binding": binding})
    }
    with pytest.raises(ValueError, match="glob metacharacters"):
        ProjectLeaseFixedStateAuthorizationResolver(**options)(c["spec"].authorization_ref)
