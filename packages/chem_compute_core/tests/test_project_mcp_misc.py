from __future__ import annotations

import hashlib
import json
import os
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
