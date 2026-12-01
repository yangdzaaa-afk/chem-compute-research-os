from __future__ import annotations

import hashlib
import json
import os
import shlex
import sys
from pathlib import Path

import pytest
import yaml
from _mcp_test_helpers import (
    initialize_mcp,
    mcp_request,
    start_mcp_server,
)


def call_tool(
    process: object,
    *,
    request_id: int,
    name: str,
    arguments: dict[str, object],
) -> dict[str, object]:
    response = mcp_request(
        process,
        {
            "jsonrpc": "2.0",
            "id": request_id,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        },
    )
    return json.loads(response["result"]["content"][0]["text"])


def ticket_arguments(ticket_root: Path, *, ticket_id: str) -> dict[str, object]:
    return {
        "ticket_id": ticket_id,
        "ticket_root": str(ticket_root),
        "purpose": "pytest smoke",
        "operator": "pytest",
        "target": "local",
        "resource_budget": "no external compute",
        "walltime_budget": "PT5M",
        "allowed_commands": ["hostname", "whoami", "squeue -h"],
        "expected_artifacts": [],
        "stop_condition": "stop after smoke",
        "ttl_seconds": 600,
    }


def test_authorization_mcp_can_create_and_check_ticket(tmp_path: Path) -> None:
    approved_root = tmp_path / "approved"
    approved_root.mkdir()
    ticket_root = approved_root / "project" / "workfiles"
    process = start_mcp_server(
        "authorization",
        env_overrides={"CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT": str(approved_root)},
    )
    try:
        initialize_mcp(process)
        payload = call_tool(
            process,
            request_id=1,
            name="authorization_create_ticket",
            arguments=ticket_arguments(ticket_root, ticket_id="TEST-AUTH-0001"),
        )
        assert payload["status"] == "ok", json.dumps(payload)
        assert str(payload["ticket_root_policy_id"]).startswith("authorization-ticket-root.v1:")
        ticket_root_policy_id = payload["ticket_root_policy_id"]
        ticket_path = payload["ticket_path"]

        payload = call_tool(
            process,
            request_id=2,
            name="authorization_check_ticket",
            arguments={
                "ticket_path": ticket_path,
                "ticket_root": str(ticket_root),
                "command": "hostname",
            },
        )
        assert payload["status"] == "authorized"
        assert payload["ticket_root_policy_id"] == ticket_root_policy_id

        payload = call_tool(
            process,
            request_id=3,
            name="authorization_record_execution",
            arguments={
                "ticket_path": ticket_path,
                "run_id": "pytest-run-1",
                "command": "hostname",
                "status": "completed",
            },
        )
        assert payload["status"] == "ok"
        assert payload["ticket_root_policy_id"] == ticket_root_policy_id
        assert payload["record"]["ticket_root_policy_id"] == ticket_root_policy_id
        assert Path(str(payload["record_path"])).is_relative_to(approved_root)
    finally:
        process.kill()


@pytest.mark.parametrize(
    "tamper_kind",
    ["ticket_root", "ticket_root_policy_id", "missing_binding"],
)
@pytest.mark.parametrize(
    "tool_name",
    ["authorization_check_ticket", "authorization_record_execution"],
)
def test_authorization_mcp_rejects_tampered_ticket_root_binding(
    tmp_path: Path,
    tamper_kind: str,
    tool_name: str,
) -> None:
    approved_root = tmp_path / "approved"
    approved_root.mkdir()
    ticket_root = approved_root / "project" / "workfiles"
    mismatched_root = approved_root / "other" / "workfiles"
    mismatched_root.mkdir(parents=True)
    process = start_mcp_server(
        "authorization",
        env_overrides={"CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT": str(approved_root)},
    )
    try:
        initialize_mcp(process)
        created = call_tool(
            process,
            request_id=1,
            name="authorization_create_ticket",
            arguments=ticket_arguments(ticket_root, ticket_id="TEST-AUTH-TAMPERED"),
        )
        assert created["status"] == "ok"
        ticket_path = Path(str(created["ticket_path"]))
        ticket = yaml.safe_load(ticket_path.read_text(encoding="utf-8"))
        if tamper_kind == "ticket_root":
            ticket["ticket_root"] = str(mismatched_root)
        elif tamper_kind == "ticket_root_policy_id":
            ticket["ticket_root_policy_id"] = "authorization-ticket-root.v1:forged"
        else:
            ticket.pop("ticket_root")
            ticket.pop("ticket_root_policy_id")
        ticket_path.write_text(
            yaml.safe_dump(ticket, allow_unicode=True, sort_keys=False),
            encoding="utf-8",
        )
        arguments: dict[str, object] = {
            "ticket_path": str(ticket_path),
            "command": "hostname",
        }
        if tool_name == "authorization_record_execution":
            arguments.update(run_id="tampered-run", status="completed")

        payload = call_tool(
            process,
            request_id=2,
            name=tool_name,
            arguments=arguments,
        )
        assert payload["status"] == "error"
        assert payload["error"]["details"]["exception_type"] == (
            "AuthorizationTicketRootPolicyError"
        )
        assert not ticket_path.with_suffix(".execution.jsonl").exists()
    finally:
        process.kill()


def test_authorization_mcp_rejects_unconfigured_installed_default_root(tmp_path: Path) -> None:
    runtime_root = tmp_path / "codex-runtime"
    process = start_mcp_server(
        "authorization",
        env_overrides={
            "CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT": "",
            "CHEM_COMPUTE_PROJECT_ROOT": "",
            "CHEM_COMPUTE_INSTALL_ROOT": str(runtime_root),
        },
    )
    try:
        initialize_mcp(process)
        payload = call_tool(
            process,
            request_id=1,
            name="authorization_create_ticket",
            arguments={
                key: value
                for key, value in ticket_arguments(
                    runtime_root, ticket_id="TEST-AUTH-DEFAULT"
                ).items()
                if key != "ticket_root"
            },
        )
        assert payload["status"] == "error"
        assert payload["error"]["details"]["exception_type"] == (
            "AuthorizationTicketRootPolicyError"
        )
        assert not runtime_root.exists()
    finally:
        process.kill()


@pytest.mark.parametrize("escape_kind", ["sibling", "parent"])
def test_authorization_mcp_rejects_ticket_root_escape_before_write(
    tmp_path: Path,
    escape_kind: str,
) -> None:
    approved_root = tmp_path / "approved"
    approved_root.mkdir()
    requested_root = (
        tmp_path / "sibling"
        if escape_kind == "sibling"
        else approved_root / "project" / ".." / "escaped"
    )
    process = start_mcp_server(
        "authorization",
        env_overrides={"CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT": str(approved_root)},
    )
    try:
        initialize_mcp(process)
        payload = call_tool(
            process,
            request_id=1,
            name="authorization_create_ticket",
            arguments=ticket_arguments(requested_root, ticket_id=f"TEST-AUTH-{escape_kind}"),
        )
        assert payload["status"] == "error"
        assert payload["error"]["details"]["exception_type"] == (
            "AuthorizationTicketRootPolicyError"
        )
        assert not requested_root.exists()
    finally:
        process.kill()


def test_authorization_mcp_rejects_symlinked_ticket_root(tmp_path: Path) -> None:
    approved_root = tmp_path / "approved"
    approved_root.mkdir()
    outside_root = tmp_path / "outside"
    outside_root.mkdir()
    linked_root = approved_root / "linked"
    try:
        linked_root.symlink_to(outside_root, target_is_directory=True)
    except OSError as exc:
        pytest.skip(f"directory symlinks unavailable: {exc}")

    process = start_mcp_server(
        "authorization",
        env_overrides={"CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT": str(approved_root)},
    )
    try:
        initialize_mcp(process)
        payload = call_tool(
            process,
            request_id=1,
            name="authorization_create_ticket",
            arguments=ticket_arguments(linked_root, ticket_id="TEST-AUTH-SYMLINK"),
        )
        assert payload["status"] == "error"
        assert payload["error"]["details"]["exception_type"] == (
            "AuthorizationTicketRootPolicyError"
        )
        assert not (outside_root / "TEST-AUTH-SYMLINK.yaml").exists()
    finally:
        process.kill()


@pytest.mark.parametrize(
    "tool_name", ["authorization_check_ticket", "authorization_record_execution"]
)
def test_authorization_mcp_rejects_forged_ticket_path_before_access(
    tmp_path: Path,
    tool_name: str,
) -> None:
    approved_root = tmp_path / "approved"
    approved_root.mkdir()
    outside_root = tmp_path / "outside"
    outside_root.mkdir()
    ticket_path = outside_root / "forged.yaml"
    ticket_path.write_text(
        "authorization_id: forged\nallowed_commands:\n  - hostname\n",
        encoding="utf-8",
    )
    arguments: dict[str, object] = {
        "ticket_path": str(ticket_path),
        "ticket_root": str(approved_root),
        "command": "hostname",
    }
    if tool_name == "authorization_record_execution":
        arguments.update(run_id="forged-run", status="completed")

    process = start_mcp_server(
        "authorization",
        env_overrides={"CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT": str(approved_root)},
    )
    try:
        initialize_mcp(process)
        payload = call_tool(
            process,
            request_id=1,
            name=tool_name,
            arguments=arguments,
        )
        assert payload["status"] == "error"
        assert payload["error"]["details"]["exception_type"] == (
            "AuthorizationTicketRootPolicyError"
        )
        assert not ticket_path.with_suffix(".execution.jsonl").exists()
    finally:
        process.kill()


def test_authorization_mcp_rejects_ticket_path_outside_requested_subroot(tmp_path: Path) -> None:
    approved_root = tmp_path / "approved"
    first_root = approved_root / "first"
    second_root = approved_root / "second"
    first_root.mkdir(parents=True)
    second_root.mkdir()
    ticket_path = first_root / "ticket.yaml"
    ticket_path.write_text(
        "authorization_id: ticket\nallowed_commands:\n  - hostname\n",
        encoding="utf-8",
    )
    process = start_mcp_server(
        "authorization",
        env_overrides={"CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT": str(approved_root)},
    )
    try:
        initialize_mcp(process)
        payload = call_tool(
            process,
            request_id=1,
            name="authorization_check_ticket",
            arguments={
                "ticket_path": str(ticket_path),
                "ticket_root": str(second_root),
                "command": "hostname",
            },
        )
        assert payload["status"] == "error"
        assert payload["error"]["details"]["exception_type"] == (
            "AuthorizationTicketRootPolicyError"
        )
    finally:
        process.kill()


def test_authorization_profile_returns_structured_missing_root_error(tmp_path: Path) -> None:
    process = start_mcp_server(
        "authorization",
        env_overrides={
            "CHEM_COMPUTE_EVIDENCE_ROOT": "",
            "CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT": "",
        },
    )
    try:
        initialize_mcp(process)
        payload = call_tool(
            process,
            request_id=1,
            name="authorization_profile",
            arguments={},
        )
        assert payload["status"] == "blocked"
        assert payload["blockers"] == ["evidence_root_not_configured"]
        assert payload["error"]["code"] == "evidence_root_not_configured"
        assert payload["error"]["retryable"] is False
        assert payload["error"]["details"]["policy_loaded"] is False
    finally:
        process.kill()


def test_authorization_default_ticket_root_is_initialized_under_evidence_root(
    tmp_path: Path,
) -> None:
    evidence_root = tmp_path / "evidence"
    evidence_root.mkdir()
    project_root = tmp_path / "project"
    project_root.mkdir()
    process = start_mcp_server(
        "authorization",
        env_overrides={
            "CHEM_COMPUTE_EVIDENCE_ROOT": str(evidence_root),
            "CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT": "",
            "CHEM_COMPUTE_PROJECT_ROOT": str(project_root),
        },
    )
    try:
        initialize_mcp(process)
        profile = call_tool(
            process,
            request_id=1,
            name="authorization_profile",
            arguments={"project_root": str(project_root)},
        )
        project_id = hashlib.sha256(
            os.path.normcase(str(project_root.resolve())).encode("utf-8")
        ).hexdigest()[:16]
        ticket_root = evidence_root / "projects" / project_id / "authorization_tickets"
        assert profile["status"] == "ok"
        assert Path(str(profile["ticket_root"])) == ticket_root
        assert ticket_root.is_dir()
        created = call_tool(
            process,
            request_id=2,
            name="authorization_create_ticket",
            arguments=ticket_arguments(ticket_root, ticket_id="TEST-AUTH-DEFAULT-ROOT"),
        )
        assert created["status"] == "ok"
    finally:
        process.kill()


def test_authorization_implicit_roots_are_isolated_by_project_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tools.mcp.servers import authorization

    project_a = tmp_path / "project-a"
    project_b = tmp_path / "project-b"
    project_a.mkdir()
    project_b.mkdir()
    evidence_root = tmp_path / "evidence"
    evidence_root.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence_root))
    monkeypatch.delenv("CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT", raising=False)
    monkeypatch.setenv("CHEM_COMPUTE_PROJECT_ROOT", str(project_a))

    root_a, policy_a = authorization.configured_approved_ticket_root()
    project_a_id = hashlib.sha256(
        os.path.normcase(str(project_a.resolve())).encode("utf-8")
    ).hexdigest()[:16]
    assert root_a == evidence_root / "projects" / project_a_id / "authorization_tickets"
    assert policy_a
    created = authorization.authorization_create_ticket(
        ticket_arguments(root_a, ticket_id="PROJECT-A-TICKET")
    )
    ticket_path = Path(str(created["ticket_path"]))

    monkeypatch.setenv("CHEM_COMPUTE_PROJECT_ROOT", str(project_b))
    root_b, policy_b = authorization.configured_approved_ticket_root()
    project_b_id = hashlib.sha256(
        os.path.normcase(str(project_b.resolve())).encode("utf-8")
    ).hexdigest()[:16]
    assert root_b == evidence_root / "projects" / project_b_id / "authorization_tickets"
    assert policy_b != policy_a
    checked = authorization.authorization_check_ticket(
        {"ticket_path": str(ticket_path), "command": "hostname"}
    )
    assert checked["status"] == "authorized"
    assert Path(str(checked["ticket_path"])) == ticket_path
    recorded = authorization.authorization_record_execution(
        {
            "ticket_path": str(ticket_path),
            "run_id": "project-a-lifecycle",
            "command": "hostname",
            "status": "completed",
        }
    )
    assert recorded["status"] == "ok"
    assert Path(str(recorded["record_path"])).is_file()


def test_authorization_discovers_project_lease_in_custom_scoped_subdirectory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tools.mcp.servers import authorization

    project_root = tmp_path / "project"
    project_root.mkdir()
    evidence_root = tmp_path / "evidence"
    evidence_root.mkdir()
    monkeypatch.delenv("CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT", raising=False)
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence_root))
    approved_root, _policy_id = authorization.configured_approved_ticket_root(
        {"project_root": str(project_root), "evidence_root": str(evidence_root)}
    )
    ticket_root = approved_root / "custom"
    ticket_root.mkdir(parents=True)

    created = authorization.authorization_create_project_lease(
        {
            "project_root": str(project_root),
            "evidence_root": str(evidence_root),
            "ticket_root": str(ticket_root),
            "target": "yzw-cluster",
            "remote_root": "/scratch/project",
            "engines": ["vasp"],
            "allowed_operations": ["submit"],
            "resource_budget": "max_nodes=1 max_ntasks=1",
            "walltime_budget": "max_walltime=00:10:00",
            "ttl_seconds": 600,
        }
    )

    lease_path = Path(str(created["lease_path"]))
    assert lease_path.parent == ticket_root
    lease_context = {"project_root": str(project_root), "evidence_root": str(evidence_root)}
    assert authorization._discover_project_lease_path(lease_context) == lease_path
    assert authorization._discover_project_lease_path(
        {**lease_context, "ticket_root": str(ticket_root)}
    ) == lease_path
    checked = authorization.validate_project_lease_scope(
        lease_context,
        target="yzw-cluster",
        engine="vasp",
        operation="submit",
        remote_paths=["/scratch/project/run"],
    )
    assert checked["status"] == "authorized"
    assert checked["lease_path"] == str(lease_path)


def test_authorization_record_execution_reuses_ticket_project_context(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tools.mcp.servers import authorization

    project_a = tmp_path / "project-a"
    project_b = tmp_path / "project-b"
    project_a.mkdir()
    project_b.mkdir()
    evidence_root = tmp_path / "evidence"
    evidence_root.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence_root))
    monkeypatch.delenv("CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT", raising=False)
    monkeypatch.setenv("CHEM_COMPUTE_PROJECT_ROOT", str(project_a))

    root_a, _policy_a = authorization.configured_approved_ticket_root()
    created = authorization.authorization_create_ticket(
        ticket_arguments(
            root_a,
            ticket_id="PROJECT-A-RECORD",
        )
    )
    ticket_path = Path(str(created["ticket_path"]))

    monkeypatch.setenv("CHEM_COMPUTE_PROJECT_ROOT", str(project_b))
    recorded = authorization.authorization_record_execution(
        {
            "ticket_path": str(ticket_path),
            "run_id": "project-a-record",
            "command": "hostname",
            "status": "completed",
        }
    )
    assert recorded["status"] == "ok"
    assert Path(str(recorded["record_path"])).is_file()


def test_authorization_project_lease_is_user_facing_and_project_scoped(tmp_path: Path) -> None:
    project_root = tmp_path / "exploration-project"
    project_root.mkdir()
    evidence_root = tmp_path / "evidence"
    evidence_root.mkdir()
    process = start_mcp_server(
        "authorization",
        env_overrides={
            "CHEM_COMPUTE_PROJECT_ROOT": str(project_root),
            "CHEM_COMPUTE_EVIDENCE_ROOT": str(evidence_root),
        },
    )
    try:
        initialize_mcp(process)
        created = call_tool(
            process,
            request_id=1,
            name="authorization_create_project_lease",
            arguments={
                "project_root": str(project_root),
                "target": "yzw-cluster",
                "remote_root": "/home/gengzi/yzw/project-a",
                "engines": ["vasp", "gaussian", "md", "ml"],
                "resource_budget": "8 CPUs, 32 GB RAM",
                "walltime_budget": "24h",
                "ttl_seconds": 60 * 24 * 60 * 60,
            },
        )
        assert created["status"] == "ok"
        lease = created["lease"]
        assert lease["project_root"] == str(project_root.resolve())
        assert lease["target"] == "yzw-cluster"
        assert lease["ttl_seconds"] == 60 * 24 * 60 * 60
        assert lease["allowed_operations"] == [
            "prepare",
            "submit",
            "observe",
            "collect",
            "analyze",
            "rerun",
            "cancel",
        ]
        lease_path = Path(str(created["lease_path"]))
        assert lease_path.is_file()
        project_id = hashlib.sha256(
            os.path.normcase(str(project_root.resolve())).encode("utf-8")
        ).hexdigest()[:16]
        assert lease_path.is_relative_to(
            evidence_root / "projects" / project_id / "authorization_tickets"
        )

        tools_mcp_root = Path(__file__).resolve().parents[3] / "tools" / "mcp"
        sys.path.insert(0, str(tools_mcp_root))
        from servers.authorization import issue_project_operation_ticket

        internal = issue_project_operation_ticket(
            {
                "project_root": str(project_root),
                "project_lease_path": str(lease_path),
                "target": "yzw-cluster",
                "evidence_root": str(evidence_root),
            },
            action="submit_gaussian",
            engine="gaussian",
            operation="submit",
            target="yzw-cluster",
            remote_paths=["/home/gengzi/yzw/project-a"],
        )
        assert internal["status"] == "authorized"
        assert internal["mode"] == "project_lease_internal_ticket"
        internal_path = Path(str(internal["ticket_path"]))
        assert internal_path.is_file()
        internal_payload = yaml.safe_load(internal_path.read_text(encoding="utf-8"))
        assert internal_payload["project_lease_id"] == created["lease_id"]
        assert "sbatch" in internal_payload["allowed_commands"]

        checked = call_tool(
            process,
            request_id=2,
            name="authorization_check_project_lease",
            arguments={
                "lease_path": str(lease_path),
                "project_root": str(project_root),
                "target": "yzw-cluster",
                "engine": "vasp",
                "operation": "prepare",
            },
        )
        assert checked["status"] == "authorized"
        assert checked["lease_id"] == created["lease_id"]

        revoked = call_tool(
            process,
            request_id=3,
            name="authorization_revoke_project_lease",
            arguments={
                "lease_path": str(lease_path),
                "project_root": str(project_root),
                "reason": "end of bounded smoke",
            },
        )
        assert revoked["status"] == "ok"
        denied = call_tool(
            process,
            request_id=4,
            name="authorization_check_project_lease",
            arguments={
                "lease_path": str(lease_path),
                "project_root": str(project_root),
                "target": "yzw-cluster",
                "engine": "vasp",
                "operation": "prepare",
            },
        )
        assert denied["status"] == "denied"
        assert "project_lease_revoked" in denied["blockers"]
    finally:
        process.kill()


def test_structured_vasp_resources_need_matching_memory_and_exclusions():
    tools_mcp_root = Path(__file__).resolve().parents[3] / "tools" / "mcp"
    sys.path.insert(0, str(tools_mcp_root))
    from servers.authorization import evaluate_resource_scope

    request = {"nodes": 1, "ntasks": 60, "walltime": "00:10:00", "mem": "64G", "exclude_nodes": ["cn5"]}
    no_memory = evaluate_resource_scope({"resource_budget": "one node, up to 60 CPUs, exclude cn5"}, request)
    assert "authorization_memory_scope_missing" in no_memory["blockers"]
    missing_exclusion = evaluate_resource_scope({"resource_budget": "max_mem=64G, exclude cn5"}, request | {"exclude_nodes": []})
    assert "authorization_resource_exclusion_mismatch" in missing_exclusion["blockers"]


def _build_vasp_lease_ticket(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    project_root = tmp_path / "project"
    project_root.mkdir()
    evidence_root = tmp_path / "evidence"
    project_id = hashlib.sha256(os.path.normcase(str(project_root.resolve())).encode()).hexdigest()[:16]
    ticket_root = evidence_root / "projects" / project_id / "authorization_tickets"
    ticket_root.mkdir(parents=True)
    monkeypatch.setenv("CHEM_COMPUTE_PROJECT_ROOT", str(project_root))
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence_root))
    tools_mcp_root = Path(__file__).resolve().parents[3] / "tools" / "mcp"
    sys.path.insert(0, str(tools_mcp_root))
    from servers import authorization

    lease_result = authorization.authorization_create_project_lease(
        {
            "project_root": str(project_root),
            "evidence_root": str(evidence_root),
            "ticket_root": str(ticket_root),
            "lease_id": "ssh-fallback-test",
            "target": "yzw-cluster",
            "remote_root": "/scratch/project",
            "engines": ["vasp"],
            "allowed_operations": ["submit"],
            "resource_budget": "one node, up to 60 CPUs, memory <=64G, exclude cn5",
            "walltime_budget": "max_walltime 10 minutes",
            "resource_limits": {
                "max_nodes": 1,
                "max_cpus": 60,
                "max_gpus": 0,
                "max_walltime_minutes": 10,
                "max_storage_gb": 0,
            },
            "expected_artifacts": ["OUTCAR"],
            "stop_condition": "stop after one authorized VASP submission",
            "ttl_seconds": 86400,
        }
    )
    assert lease_result["status"] == "ok", lease_result
    workdir = "/scratch/project/task-1"
    legacy_id = authorization.project_operation_ticket_id(
        lease_id=lease_result["lease_id"],
        lease_sha256=hashlib.sha256(Path(lease_result["lease_path"]).read_bytes()).hexdigest(),
        action="submit_vasp_task",
        operation="submit",
        target="yzw-cluster",
        remote_paths=[workdir],
        expected_artifacts=["OUTCAR"],
        command_candidates=["sbatch"],
    )
    legacy_path = ticket_root / f"{legacy_id}.yaml"
    legacy_path.write_text("authorization_id: historical-ticket\n", encoding="utf-8")
    ticket_result = authorization.issue_project_operation_ticket(
        {
            "project_root": str(project_root),
            "evidence_root": str(evidence_root),
            "ticket_root": str(ticket_root),
            "project_lease_path": lease_result["lease_path"],
            "target": "yzw-cluster",
        },
        action="submit_vasp_task",
        engine="vasp",
        operation="submit",
        target="yzw-cluster",
        remote_paths=[workdir],
        expected_artifacts=["OUTCAR"],
        command_candidates=["sbatch"],
    )
    assert ticket_result["status"] == "authorized", ticket_result
    ticket_path = Path(ticket_result["ticket_path"])
    ticket = yaml.safe_load(ticket_path.read_text(encoding="utf-8"))
    assert ticket["resource_limits"]["max_nodes"] == 1
    assert authorization.evaluate_resource_scope(
        ticket,
        {"nodes": 1, "ntasks": 60, "walltime": "00:10:00", "mem": "64G", "exclude_nodes": ["cn5"]},
    )["blockers"] == []
    resources = {
        "nodes": 1,
        "ntasks": 60,
        "walltime": "00:10:00",
        "mem": "64G",
        "partition": "compute",
        "exclude_nodes": ["cn5"],
    }
    command = (
        "ssh yzw-cluster "
        + shlex.quote(
            f"cd {workdir} && sbatch --nodes=1 --ntasks=60 --time=00:10:00 "
            "--mem=64G --partition=compute --exclude=cn5 --parsable vasp.slurm"
        )
    )
    record = {
        "ticket_path": str(ticket_path),
        "ticket_root": str(ticket_root),
        "project_root": str(project_root),
        "evidence_root": str(evidence_root),
        "run_id": "ssh-fallback-run-1",
        "command": command,
        "command_sha256": hashlib.sha256(command.encode("utf-8")).hexdigest(),
        "execution_source": "ssh_fallback",
        "status": "completed",
        "target": "yzw-cluster",
        "remote_workdir": workdir,
        "resources": resources,
        "dry_run": False,
        "job_id": "44723",
        "return_code": 0,
        "job_receipt": {
            "status": "completed",
            "return_code": 0,
            "job_id": "44723",
            "target": "yzw-cluster",
            "workdir": workdir,
            "resources": resources,
        },
    }
    assert legacy_path.read_text(encoding="utf-8") == "authorization_id: historical-ticket\n"
    return authorization, ticket_result, ticket, record


def test_authorization_records_bounded_ssh_fallback_against_project_lease(tmp_path, monkeypatch):
    authorization, _ticket_result, ticket, record = _build_vasp_lease_ticket(tmp_path, monkeypatch)
    legacy_id = authorization.project_operation_ticket_id(
        lease_id=ticket["project_lease_id"],
        lease_sha256=ticket["project_lease_sha256"],
        action="submit_vasp_task",
        operation="submit",
        target=ticket["target"],
        remote_paths=ticket["remote_paths"],
        expected_artifacts=ticket["expected_artifacts"],
        command_candidates=["sbatch"],
    )
    assert ticket["authorization_id"] != legacy_id
    result = authorization.authorization_record_execution(record)
    assert result["status"] == "ok", result
    saved = result["record"]
    assert saved["execution_source"] == "ssh_fallback"
    assert saved["command_sha256"] == record["command_sha256"]
    assert saved["target"] == "yzw-cluster"
    assert saved["remote_workdir"] == record["remote_workdir"]
    assert saved["resources"] == record["resources"]
    assert saved["dry_run"] is False
    assert saved["job_id"] == "44723"
    assert saved["return_code"] == 0
    assert saved["authorization"]["resource_scope"]["limits"]["nodes"] == 1
    lines = Path(result["record_path"]).read_text(encoding="utf-8").splitlines()
    assert json.loads(lines[-1]) == saved


@pytest.mark.parametrize(
    ("direct_lease", "scheduler_state", "expected_stage", "expected_action"),
    [
        (False, "RUNNING", "running", "monitor"),
        (True, "COMPLETED", "completed", "collect"),
        (True, "FAILED", "failed", "review"),
        (True, "CANCELLED", "cancelled", "review"),
        (True, "TIMEOUT", "timeout", "review"),
    ],
)
def test_project_record_attaches_verified_ssh_fallback_to_prepared_task(
    tmp_path, monkeypatch, direct_lease, scheduler_state, expected_stage, expected_action
):
    _, _, ticket, receipt = _build_vasp_lease_ticket(tmp_path, monkeypatch)
    import mcp_lifecycle_record
    import project_tasks
    from project_tasks import latest_task, save_task_event
    from tools.mcp import chem_mcp_server as server

    identity = {"POSCAR": {"sha256": "a" * 64, "bytes": 100}}
    task = {
        "engine": "vasp", "backend": "remote", "task_id": "task-1",
        "project_root": receipt["project_root"], "target": receipt["target"],
        "remote_root": "/scratch/project", "remote_workdir": receipt["remote_workdir"],
        "scheduler_workdir": "/scratch/project/control",
    }
    save_task_event(task, action="prepare", result={"status": "prepared", "input_identity": identity})

    owner = "other-user"
    digest = identity["POSCAR"]["sha256"]
    scheduler_path = task["scheduler_workdir"]
    job_scheduler_path = scheduler_path
    scheduler_source = "sacct" if direct_lease else "squeue"
    scheduler_status = (
        f"{scheduler_state}|0:0" if scheduler_source == "sacct" else scheduler_state
    )
    calls = []

    def observe_job(**kwargs):
        calls.append(kwargs)
        path = receipt["remote_workdir"]
        return {
            "status": "completed",
            "stdout": (
                f"OWNER=runner\nWORKDIR={path}\nSCHEDULER_WORKDIR={scheduler_path}\n"
                f"SOURCE={scheduler_source}\n"
                f"44723|{owner}|{job_scheduler_path}|{scheduler_status}\nINPUT|POSCAR|{digest}\n"
            ),
        }

    monkeypatch.setattr(server, "run_remote_process", observe_job)
    monkeypatch.setattr(mcp_lifecycle_record, "run_remote_process", observe_job)
    tools = server.build_tools("compute")
    args = {
        key: value for key, value in receipt.items() if key not in {"ticket_root", "evidence_root"}
    } | {"engine": "vasp", "task_id": "task-1", "execute": True}
    if direct_lease:
        args.pop("ticket_path")
        args["project_lease_path"] = ticket["project_lease_path"]
    args["append_registry"] = True

    artifacts = Path(task["project_root"]).resolve() / "retrieved"
    artifacts.mkdir()
    output = artifacts / "OUTCAR"
    content = b"SCP-retrieved fixture bytes\n"
    output.write_bytes(content)
    scp_digest = hashlib.sha256(content).hexdigest()
    args["scp_artifacts"] = [{"name": "OUTCAR", "local_path": str(output), "sha256": scp_digest}]

    def record_fallback(**overrides):
        result = server.invoke_mcp_tool(
            "compute", "chem_compute_real_run_record", tools, args | overrides
        )
        assert result["call_status"] == "ok", result
        return result["payload"]

    wrong_artifact_hash = record_fallback(
        scp_artifacts=[{**args["scp_artifacts"][0], "sha256": "0" * 64}]
    )
    assert wrong_artifact_hash["blockers"] == ["output_manifest_hash_mismatch"]
    escaped = tmp_path / "OUTCAR"
    escaped.write_bytes(content)
    unsafe_artifact = record_fallback(
        scp_artifacts=[{**args["scp_artifacts"][0], "local_path": str(escaped)}]
    )
    assert unsafe_artifact["blockers"] == ["scp_artifact_path_outside_project"]
    linked = artifacts / "linked"
    linked.symlink_to(artifacts, target_is_directory=True)
    linked_artifact = record_fallback(
        scp_artifacts=[{**args["scp_artifacts"][0], "local_path": str(linked / "OUTCAR")}]
    )
    assert linked_artifact["blockers"] == ["output_missing_or_symlink"]
    assert not calls

    wrong_owner = record_fallback()
    assert wrong_owner["blockers"] == ["job_owner_or_workdir_not_verified"]
    assert latest_task(task)["job_ids"] == []

    owner, digest = "runner", "b" * 64
    changed_input = record_fallback()
    assert changed_input["blockers"] == ["ssh_fallback_remote_input_identity_mismatch"]
    assert latest_task(task)["job_ids"] == []

    digest = identity["POSCAR"]["sha256"]
    job_scheduler_path = "/scratch/project/unexpected-control"
    wrong_scheduler_workdir = record_fallback()
    assert wrong_scheduler_workdir["blockers"] == ["job_owner_or_workdir_not_verified"]
    assert latest_task(task)["job_ids"] == []
    job_scheduler_path = scheduler_path
    if direct_lease:
        def attach_concurrently(*args, **kwargs):
            save_task_event(*args, **kwargs)
            raise ValueError("task_context_changed_during_operation")

        monkeypatch.setattr(project_tasks, "save_task_event", attach_concurrently)
    result = record_fallback()
    assert result["status"] == "ok" and result["task_record_attached"] is True, result
    assert result["record_is_claim_evidence"] is False
    saved = latest_task(task)
    assert saved["job_ids"] == ["44723"]
    assert saved["input_identity"] == identity
    from project_tasks import task_recovery_card

    recovery = task_recovery_card(saved)
    assert saved["scheduler_terminal_confirmed"] is direct_lease
    assert recovery["stage"] == expected_stage
    assert recovery["next_action"] == expected_action
    evidence = saved["ssh_fallback_execution"]
    assert evidence["execution_source"] == "ssh_fallback"
    assert evidence["job_identity"]["owner"] == "runner"
    assert evidence["job_identity"]["source"] == scheduler_source
    assert evidence["job_identity"]["scheduler_workdir"] == task["scheduler_workdir"]
    if direct_lease:
        assert evidence["scheduler_exit_code"] == "0:0"
        assert result["task_record_reused"] is True
    assert evidence["input_hashes"] == {"POSCAR": digest}
    assert evidence["command_sha256"] == receipt["command_sha256"]
    assert evidence["return_code"] == 0
    assert evidence["scp_artifacts"] == [
        {"name": "OUTCAR", "local_path": "retrieved/OUTCAR", "sha256": scp_digest, "bytes": len(content)}
    ]
    assert saved["output_identity"] == {}
    assert all(call["side_effect_level"] == "P3_remote_probe" for call in calls)
    repeated = record_fallback()
    assert repeated["task_record_attached"] is True
    assert repeated["record_side_effect_executed"] is False
    assert latest_task(task)["event_id"] == saved["event_id"]
    auth_records = Path(evidence["authorization_record_path"]).read_text(encoding="utf-8").splitlines()
    assert len(auth_records) == 1
    authorization_record = json.loads(auth_records[0])
    assert authorization_record["task_id"] == "task-1"
    assert authorization_record["scp_artifacts"] == evidence["scp_artifacts"]
    registry = Path(authorization_record["ticket_root"]).parent / "COMPUTE_RUN_REGISTRY.md"
    registry_lines = registry.read_text(encoding="utf-8").splitlines()
    assert len(registry_lines) == 1 and "SSH fallback execution" in registry_lines[0]
    if direct_lease:
        assert authorization_record["event"] == "observed"
        assert authorization_record["project_lease_path"] == ticket["project_lease_path"]
        assert "ticket_path" not in authorization_record
    if not direct_lease:
        supplemental = record_fallback(run_id="ssh-fallback-with-retrieval")
        assert supplemental["task_record_attached"] is True
        supplement_event = latest_task(task)
        old_receipt = record_fallback()
        assert old_receipt["task_record_superseded"] is True
        assert old_receipt["record_side_effect_executed"] is False
        assert latest_task(task)["event_id"] == supplement_event["event_id"]


@pytest.mark.parametrize(
    "change,blocker",
    [
        ({"command_sha256": "0" * 64}, "ssh_fallback_command_sha256_mismatch"),
        ({"target": "other-cluster"}, "authorization_target_mismatch"),
        ({"resources": {"nodes": 2, "ntasks": 60, "walltime": "00:10:00", "mem": "64G"}}, "authorization_resource_budget_exceeded"),
        ({"resources": {"nodes": 1, "ntasks": 61, "walltime": "00:10:00", "mem": "64G"}}, "authorization_resource_budget_exceeded"),
        ({"resources": {"nodes": 1, "ntasks": 60, "walltime": "00:11:00", "mem": "64G"}}, "authorization_walltime_budget_exceeded"),
        ({"resources": {"nodes": 1, "ntasks": 60, "walltime": "00:10:00", "mem": "65G"}}, "authorization_memory_budget_exceeded"),
        ({"remote_workdir": "/scratch/project/other"}, "authorization_remote_path_out_of_scope"),
    ],
)
def test_authorization_rejects_ssh_fallback_hash_scope_and_resource_mismatches(
    tmp_path, monkeypatch, change, blocker
):
    authorization, _, _, record = _build_vasp_lease_ticket(tmp_path, monkeypatch)
    result = authorization.authorization_record_execution(record | change)
    assert result["status"] == "denied", result
    assert blocker in result["blockers"]
    assert not Path(record["ticket_path"]).with_suffix(".execution.jsonl").exists()


def test_real_run_record_reports_which_successful_submit_receipt_fields_are_missing(tmp_path):
    from tools.mcp import chem_mcp_server

    lease = tmp_path / "lease.yaml"
    lease.write_text("fixture: lease\n", encoding="utf-8")
    result = chem_mcp_server.chem_compute_real_run_record(
        {
            "engine": "vasp",
            "project_root": str(tmp_path),
            "task_id": "task-1",
            "project_lease_path": str(lease),
            "run_id": "ssh-fallback-1",
            "command": "ssh cluster sbatch job.sbatch",
            "command_sha256": "a" * 64,
            "status": "submitted",
            "execution_source": "ssh_fallback",
            "target": "cluster",
            "remote_workdir": "/scratch/project/task-1",
            "resources": {"nodes": 1, "ntasks": 4, "walltime": "00:10:00"},
            "dry_run": False,
            "job_receipt": {"status": "submitted", "return_code": 0},
            "execute": True,
        }
    )

    assert result["status"] == "BLOCK"
    assert result["blockers"] == ["record_required_evidence_missing"]
    assert result["missing_fields"] == ["job_receipt.job_id_or_job_ids"]
    assert result["record_side_effect_executed"] is False


def test_authorization_rejects_ssh_fallback_command_and_receipt_drift(tmp_path, monkeypatch):
    authorization, _, _, record = _build_vasp_lease_ticket(tmp_path, monkeypatch)
    changed_command = record["command"].replace("sbatch", "rm")
    changed = record | {
        "command": changed_command,
        "command_sha256": hashlib.sha256(changed_command.encode()).hexdigest(),
    }
    denied = authorization.authorization_record_execution(changed)
    assert denied["status"] == "denied"
    assert "authorization_command_not_allowed" in denied["blockers"]
    missing_workdir = record["command"].replace(
        f"cd {record['remote_workdir']} && ", ""
    ).replace(f"--chdir={record['remote_workdir']} ", "")
    missing_workdir_result = authorization.authorization_record_execution(
        record
        | {
            "command": missing_workdir,
            "command_sha256": hashlib.sha256(missing_workdir.encode()).hexdigest(),
        }
    )
    assert missing_workdir_result["status"] == "denied"
    assert "ssh_fallback_command_invalid" in missing_workdir_result["blockers"]
    bad_receipt = record | {"job_receipt": {**record["job_receipt"], "job_id": "999"}}
    mismatch = authorization.authorization_record_execution(bad_receipt)
    assert mismatch["status"] == "denied"
    assert "ssh_fallback_job_receipt_mismatch" in mismatch["blockers"]
    bad_status = record | {
        "job_receipt": {**record["job_receipt"], "status": "failed"}
    }
    status_mismatch = authorization.authorization_record_execution(bad_status)
    assert status_mismatch["status"] == "denied"
    assert "ssh_fallback_job_receipt_required" in status_mismatch["blockers"]
    assert not Path(record["ticket_path"]).with_suffix(".execution.jsonl").exists()


def test_authorization_enforces_lease_required_node_exclusions(tmp_path, monkeypatch):
    authorization, _, _, record = _build_vasp_lease_ticket(tmp_path, monkeypatch)
    command = record["command"].replace("--exclude=cn5", "--exclude=cn6")
    resources = {**record["resources"], "exclude_nodes": ["cn6"]}
    changed = record | {
        "command": command,
        "command_sha256": hashlib.sha256(command.encode()).hexdigest(),
        "resources": resources,
        "job_receipt": {**record["job_receipt"], "resources": resources},
    }
    result = authorization.authorization_record_execution(changed)
    assert result["status"] == "denied", result
    assert "authorization_resource_exclusion_mismatch" in result["blockers"]
    assert not Path(record["ticket_path"]).with_suffix(".execution.jsonl").exists()


def test_authorization_project_lease_rejects_expiry_beyond_safety_maximum(tmp_path: Path) -> None:
    project_root = tmp_path / "project"
    project_root.mkdir()
    evidence_root = tmp_path / "evidence"
    evidence_root.mkdir()
    process = start_mcp_server(
        "authorization",
        env_overrides={
            "CHEM_COMPUTE_PROJECT_ROOT": str(project_root),
            "CHEM_COMPUTE_EVIDENCE_ROOT": str(evidence_root),
        },
    )
    try:
        initialize_mcp(process)
        payload = call_tool(
            process,
            request_id=1,
            name="authorization_create_project_lease",
            arguments={
                "project_root": str(project_root),
                "target": "yzw-cluster",
                "resource_budget": "8 CPUs",
                "walltime_budget": "24h",
                "ttl_seconds": 366 * 24 * 60 * 60,
            },
        )
        assert payload["status"] == "error"
        assert payload["error"]["code"] == "schema_validation_failed"
    finally:
        process.kill()


def test_authorization_request_context_overrides_stale_process_roots(tmp_path: Path) -> None:
    stale_evidence = tmp_path / "stale" / "evidence"
    stale_ticket_root = stale_evidence / "authorizations"
    stale_ticket_root.mkdir(parents=True)
    project_root = tmp_path / "zzh"
    project_root.mkdir()
    project_id = hashlib.sha256(
        os.path.normcase(str(project_root.resolve())).encode("utf-8")
    ).hexdigest()[:16]
    project_ticket_root = stale_evidence / "projects" / project_id / "authorization_tickets"
    process = start_mcp_server(
        "authorization",
        env_overrides={
            "CHEM_COMPUTE_EVIDENCE_ROOT": str(stale_evidence),
            "CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT": str(stale_ticket_root),
        },
    )
    try:
        initialize_mcp(process)
        context = {"project_root": str(project_root)}
        profile = call_tool(
            process,
            request_id=1,
            name="authorization_profile",
            arguments=context,
        )
        assert profile["status"] == "ok"
        assert Path(str(profile["ticket_root"])) == project_ticket_root
        assert profile["configuration_source"] == "request"
        assert Path(str(profile["ticket_root"])) != stale_ticket_root
        created = call_tool(
            process,
            request_id=2,
            name="authorization_create_ticket",
            arguments={
                **context,
                **ticket_arguments(project_ticket_root, ticket_id="ZZH-CONTEXT-0001"),
            },
        )
        assert created["status"] == "ok"
        checked = call_tool(
            process,
            request_id=3,
            name="authorization_check_ticket",
            arguments={
                **context,
                "ticket_path": created["ticket_path"],
                "command": "hostname",
            },
        )
        assert checked["status"] == "authorized"
    finally:
        process.kill()


def test_authorization_record_execution_rejects_expired_ticket(tmp_path: Path) -> None:
    approved_root = tmp_path / "approved"
    evidence_root = tmp_path / "evidence"
    evidence_root.mkdir()
    approved_root = evidence_root / "approved"
    approved_root.mkdir()
    process = start_mcp_server(
        "authorization",
        env_overrides={
            "CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT": str(approved_root),
            "CHEM_COMPUTE_EVIDENCE_ROOT": str(evidence_root),
        },
    )
    try:
        initialize_mcp(process)
        created = call_tool(
            process,
            request_id=1,
            name="authorization_create_ticket",
            arguments=ticket_arguments(approved_root, ticket_id="TEST-AUTH-EXPIRED"),
        )
        ticket_path = Path(str(created["ticket_path"]))
        ticket = yaml.safe_load(ticket_path.read_text(encoding="utf-8"))
        ticket["expires_at"] = "2000-01-01T00:00:00Z"
        ticket_path.write_text(yaml.safe_dump(ticket, sort_keys=False), encoding="utf-8")
        payload = call_tool(
            process,
            request_id=2,
            name="authorization_record_execution",
            arguments={
                "ticket_path": str(ticket_path),
                "run_id": "expired-run",
                "command": "hostname",
                "status": "completed",
            },
        )
        assert payload["status"] == "denied"
        assert "authorization_ticket_expired" in payload["blockers"]
        assert not ticket_path.with_suffix(".execution.jsonl").exists()
    finally:
        process.kill()


def test_repair_verify_mcp_classifies_pytest_failure() -> None:
    process = start_mcp_server("repair-verify")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "classify_failure",
                    "arguments": {
                        "output": "FAILED tests/test_example.py::test_x - AssertionError"
                    },
                },
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])
        assert payload["status"] == "ok"
        assert payload["failure_class"] == "pytest"
    finally:
        process.kill()
