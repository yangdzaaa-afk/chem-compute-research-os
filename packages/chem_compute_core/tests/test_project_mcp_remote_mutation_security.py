from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest
from _mcp_test_helpers import ROOT


def import_mcp_server() -> Any:
    mcp_path = str(ROOT / "tools" / "mcp")
    if mcp_path not in sys.path:
        sys.path.insert(0, mcp_path)
    import chem_mcp_server

    return chem_mcp_server


def mutation_tool_specs(server: Any) -> dict[str, Any]:
    specs = [*server.remote_cluster_tools(), *server.remote_transfer_tools()]
    return {spec.name: spec for spec in specs}


def write_ticket(
    path: Path,
    *,
    command: str,
    scope: str,
    target: str = "yzw-cluster",
    expected_artifacts: list[str] | None = None,
    expires_at: str = "2099-01-01T00:00:00Z",
) -> Path:
    path.write_text(
        "\n".join(
            [
                "authorization_id: auth.remote-mutation-test",
                "purpose: fixture-only remote mutation admission test",
                "operator: assistant",
                f"target: {target}",
                "resource_budget: max_nodes=1 max_ntasks=8 max_walltime=00:10:00",
                "walltime_budget: max_walltime=00:10:00",
                "allowed_commands:",
                f"- {json.dumps(command)}",
                "expected_artifacts:",
                *[f"- {artifact}" for artifact in expected_artifacts or []],
                f"stop_condition: stop if path outside {scope}",
                "created_at: '2026-07-19T00:00:00Z'",
                f"expires_at: '{expires_at}'",
                "",
            ]
        ),
        encoding="utf-8",
    )
    return path


@pytest.mark.parametrize(
    ("tool_name", "required_fields"),
    [
        (
            "remote_run_command",
            {"authorization_ticket", "authorization_ticket_path", "resources", "workdir"},
        ),
        (
            "remote_submit_short_smoke_job",
            {"authorization_ticket", "authorization_ticket_path", "resources", "workdir"},
        ),
        (
            "remote_run_shell",
            {"authorization_ticket", "authorization_ticket_path", "resources", "workdir"},
        ),
        (
            "remote_run_with_modules",
            {"authorization_ticket", "authorization_ticket_path", "resources", "workdir"},
        ),
        (
            "remote_scheduler",
            {"authorization_ticket", "authorization_ticket_path", "resources", "workdir"},
        ),
        (
            "remote_task_materialize_dirs",
            {"authorization_ticket", "authorization_ticket_path", "resources", "remote_root"},
        ),
        (
            "remote_transfer_put",
            {"authorization_ticket", "authorization_ticket_path", "resources", "remote_path"},
        ),
        (
            "remote_rsync",
            {
                "authorization_ticket",
                "authorization_ticket_path",
                "resources",
                "source",
                "destination",
            },
        ),
        (
            "remote_sftp_batch",
            {"authorization_ticket", "authorization_ticket_path", "resources", "batch_lines"},
        ),
        (
            "remote_rclone",
            {
                "authorization_ticket",
                "authorization_ticket_path",
                "resources",
                "source",
                "destination",
            },
        ),
        (
            "remote_pack",
            {
                "authorization_ticket",
                "authorization_ticket_path",
                "resources",
                "archive_path",
                "paths",
            },
        ),
        (
            "remote_cancel_own_gaussian_job",
            {"authorization_ticket", "authorization_ticket_path", "resources", "job_id"},
        ),
        (
            "remote_collect_gaussian_outputs",
            {
                "authorization_ticket",
                "authorization_ticket_path",
                "resources",
                "remote_workdir",
                "artifact_names",
            },
        ),
        (
            "remote_gaussian_hash_check",
            {"authorization_ticket", "authorization_ticket_path", "resources", "path"},
        ),
    ],
)
def test_public_remote_mutation_schemas_expose_exact_ticket_scope(
    tool_name: str, required_fields: set[str]
) -> None:
    specs = mutation_tool_specs(import_mcp_server())

    assert required_fields.issubset(specs[tool_name].input_schema["properties"])


@pytest.mark.parametrize(
    ("handler_name", "base_arguments"),
    [
        (
            "remote_run_command",
            {
                "target": "default",
                "executable": "hostname",
                "args": [],
                "workdir": "/home/gengzi/yzw/security/run-command",
            },
        ),
        (
            "remote_submit_short_smoke_job",
            {
                "backend": "remote",
                "target": "default",
                "command": "hostname",
                "workdir": "/home/gengzi/yzw/security/smoke",
            },
        ),
        (
            "remote_run_shell",
            {
                "target": "default",
                "command": "printf payload > result.txt",
                "workdir": "/home/gengzi/yzw/security/shell",
            },
        ),
        (
            "remote_run_with_modules",
            {
                "target": "default",
                "modules": ["Gaussian/16.A03"],
                "executable": "g16",
                "args": ["input.gjf"],
                "workdir": "/home/gengzi/yzw/security/modules",
            },
        ),
    ],
)
def test_generic_remote_mutations_require_file_ticket_before_transport(
    monkeypatch: Any, handler_name: str, base_arguments: dict[str, Any]
) -> None:
    server = import_mcp_server()
    calls: list[dict[str, Any]] = []

    def fake_transport(**kwargs: Any) -> dict[str, str]:
        calls.append(kwargs)
        return {"status": "completed"}

    monkeypatch.setattr(server, "run_remote_process", fake_transport)
    monkeypatch.setattr(server, "run_process", fake_transport)
    handler = getattr(server, handler_name)

    missing = handler(dict(base_arguments))
    inline = handler({**base_arguments, "authorization_ticket": "inline-secret"})

    assert missing["status"] == "BLOCK"
    assert "authorization_ticket_required" in missing["blockers"]
    assert inline["status"] == "BLOCK"
    assert "authorization_ticket_path_required" in inline["blockers"]
    assert calls == []


def test_scheduler_mutation_ticket_binds_job_args_and_resources(
    monkeypatch: Any, tmp_path: Path
) -> None:
    server = import_mcp_server()
    resources = {"nodes": 1, "ntasks": 4}
    workdir = "/home/gengzi/yzw/security/scheduler/run-a"
    candidate = server.canonical_remote_mutation_command(
        "remote_scheduler",
        scheduler_command="scancel",
        args=["41546"],
        workdir=workdir,
        timeout_seconds=60,
        resources=resources,
        expected_artifacts=[],
    )
    ticket = write_ticket(
        tmp_path / "scheduler.yaml",
        command=candidate,
        scope="/home/gengzi/yzw",
    )
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(
        server,
        "run_remote_process",
        lambda **kwargs: calls.append(kwargs) or {"status": "completed"},
    )
    base = {
        "target": "default",
        "scheduler_command": "scancel",
        "args": ["41546"],
        "workdir": workdir,
        "timeout_seconds": 60,
        "resources": resources,
        "authorization_ticket_path": str(ticket),
    }

    missing = server.remote_scheduler(
        {key: value for key, value in base.items() if key != "authorization_ticket_path"}
    )
    inline = server.remote_scheduler(
        {
            **{key: value for key, value in base.items() if key != "authorization_ticket_path"},
            "authorization_ticket": "inline-secret",
        }
    )
    wrong_job = server.remote_scheduler({**base, "args": ["99999"]})
    wrong_workdir = server.remote_scheduler(
        {**base, "workdir": "/home/gengzi/yzw/security/scheduler/run-b"}
    )
    wrong_resources = server.remote_scheduler({**base, "resources": {"nodes": 2}})

    assert missing["status"] == "BLOCK"
    assert "authorization_ticket_required" in missing["blockers"]
    assert inline["status"] == "BLOCK"
    assert "authorization_ticket_path_required" in inline["blockers"]
    assert wrong_job["status"] == "BLOCK"
    assert "authorization_command_not_allowed" in wrong_job["blockers"]
    assert wrong_workdir["status"] == "BLOCK"
    assert "authorization_command_not_allowed" in wrong_workdir["blockers"]
    assert wrong_resources["status"] == "BLOCK"
    assert "authorization_resource_budget_exceeded" in wrong_resources["blockers"]
    assert calls == []

    allowed = server.remote_scheduler(base)

    assert allowed["status"] == "completed"
    assert len(calls) == 1


def test_materialize_ticket_covers_every_derived_remote_path(
    monkeypatch: Any, tmp_path: Path
) -> None:
    server = import_mcp_server()
    base = {
        "backend": "remote",
        "target": "default",
        "engine": "gaussian",
        "remote_root": "/home/gengzi/yzw/security/layout",
        "project_id": "project-a",
        "campaign_id": "campaign-a",
        "logical_task_id": "task-a",
        "stage_id": "stage-a",
        "run_id": "run-a",
        "timeout_seconds": 60,
        "resources": {"nodes": 1},
    }
    plan = server.remote_task_path_plan(base)["plan"]
    directories = [str(path) for path in plan["directories"].values()]
    manifest_path = f"{str(plan['directories']['provenance']).rstrip('/')}/layout_policy.json"
    candidate = server.canonical_remote_mutation_command(
        "remote_task_materialize_dirs",
        backend="remote",
        target="yzw-cluster",
        engine="gaussian",
        directories=directories,
        manifest_path=manifest_path,
        timeout_seconds=60,
        resources={"nodes": 1},
        expected_artifacts=["layout_policy.json"],
    )
    ticket = write_ticket(
        tmp_path / "materialize.yaml",
        command=candidate,
        scope=base["remote_root"],
        expected_artifacts=["layout_policy.json"],
    )
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(
        server,
        "run_remote_process",
        lambda **kwargs: calls.append(kwargs) or {"status": "completed"},
    )

    missing = server.remote_task_materialize_dirs(base)
    inline = server.remote_task_materialize_dirs({**base, "authorization_ticket": "inline-secret"})
    wrong_path = server.remote_task_materialize_dirs(
        {
            **base,
            "remote_root": "/home/gengzi/yzw/security/other-layout",
            "authorization_ticket_path": str(ticket),
        }
    )

    assert missing["status"] == "BLOCK"
    assert "authorization_ticket_required" in missing["blockers"]
    assert inline["status"] == "BLOCK"
    assert "authorization_ticket_path_required" in inline["blockers"]
    assert wrong_path["status"] == "BLOCK"
    assert "authorization_command_not_allowed" in wrong_path["blockers"]
    assert "authorization_remote_path_out_of_scope" in wrong_path["blockers"]
    assert calls == []

    payload = server.remote_task_materialize_dirs(
        {**base, "authorization_ticket_path": str(ticket)}
    )

    assert payload["status"] == "ok"
    assert len(calls) == 1
    assert set(payload["authorization"]["requested_paths"]) == {
        *directories,
        manifest_path,
    }
    command = calls[0]["remote_command"]
    assert command.startswith("bash -lc ")
    assert 'resolved_configured_root=$(readlink -f -- "$1")' in command
    assert 'resolved_workdir=$(readlink -f -- "$2")' in command
    assert '[ "$resolved_workdir" = "$expected_workdir" ]' in command
    assert 'cd -- "$resolved_workdir"' in command
    assert '[ "$(pwd -P)" = "$expected_workdir" ]' in command


def test_transfer_put_requires_exact_file_ticket_before_transport(
    monkeypatch: Any, tmp_path: Path
) -> None:
    server = import_mcp_server()
    source = tmp_path / "input.dat"
    source.write_text("payload", encoding="utf-8")
    other_source = tmp_path / "other.dat"
    other_source.write_text("other", encoding="utf-8")
    remote_path = "/home/gengzi/yzw/security/transfer/input.dat"
    resources = {"nodes": 1}
    expected_artifacts = ["input.dat"]
    candidate = server.canonical_remote_mutation_command(
        "remote_transfer_put",
        target="yzw-cluster",
        method="scp",
        local_path=str(source.resolve()),
        remote_path=remote_path,
        timeout_seconds=60,
        resources=resources,
        expected_artifacts=expected_artifacts,
    )
    ticket = write_ticket(
        tmp_path / "put.yaml",
        command=candidate,
        scope="/home/gengzi/yzw/security/transfer",
        expected_artifacts=expected_artifacts,
    )
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(
        server,
        "run_process",
        lambda **kwargs: calls.append(kwargs) or {"status": "completed"},
    )
    base = {
        "target": "default",
        "local_path": str(source),
        "remote_path": remote_path,
        "method": "scp",
        "timeout_seconds": 60,
        "resources": resources,
        "expected_outputs": expected_artifacts,
    }

    missing = server.remote_transfer_put(base)
    inline = server.remote_transfer_put({**base, "authorization_ticket": "inline-secret"})
    wrong_source = server.remote_transfer_put(
        {**base, "local_path": str(other_source), "authorization_ticket_path": str(ticket)}
    )
    wrong_destination = server.remote_transfer_put(
        {
            **base,
            "remote_path": "/home/gengzi/yzw/security/transfer/other.dat",
            "authorization_ticket_path": str(ticket),
        }
    )
    wrong_target = server.remote_transfer_put(
        {**base, "target": "other-cluster", "authorization_ticket_path": str(ticket)}
    )

    assert missing["status"] == "BLOCK"
    assert "authorization_ticket_required" in missing["blockers"]
    assert inline["status"] == "BLOCK"
    assert "authorization_ticket_path_required" in inline["blockers"]
    for payload in [wrong_source, wrong_destination, wrong_target]:
        assert payload["status"] == "BLOCK"
    assert "authorization_command_not_allowed" in wrong_source["blockers"]
    assert "authorization_command_not_allowed" in wrong_destination["blockers"]
    assert "authorization_target_mismatch" in wrong_target["blockers"]
    assert calls == []

    allowed = server.remote_transfer_put({**base, "authorization_ticket_path": str(ticket)})

    assert allowed["status"] == "completed"
    assert len(calls) == 1


def test_transfer_get_confines_remote_content_and_local_destination(
    monkeypatch: Any, tmp_path: Path
) -> None:
    server = import_mcp_server()
    allowed_root = tmp_path / "collection"
    allowed_root.mkdir()
    destination = allowed_root / "result.log"
    safe_remote_path = "/home/gengzi/yzw/security/transfer/result.log"
    transport_calls: list[dict[str, Any]] = []
    resolved_path = {"value": safe_remote_path}

    def fake_resolve(_target: str | None, _path: str, *, timeout_seconds: int) -> dict[str, Any]:
        return {"status": "completed", "path": resolved_path["value"]}

    guard_command = server.build_guarded_remote_transfer_source_command(safe_remote_path)
    assert guard_command.startswith("bash -lc ")
    assert 'resolved_root=$(readlink -f -- "$1")' in guard_command
    assert 'resolved_source=$(readlink -f -- "$2")' in guard_command
    assert 'case "$resolved_source" in' in guard_command
    assert '"$resolved_root"|"$resolved_root"/*' in guard_command
    monkeypatch.setattr(server, "resolve_remote_transfer_source", fake_resolve)
    monkeypatch.setattr(
        server,
        "run_process",
        lambda **kwargs: transport_calls.append(kwargs) or {"status": "completed"},
    )
    base = {
        "target": "default",
        "remote_path": safe_remote_path,
        "local_path": str(destination),
        "allowed_local_root": str(allowed_root),
        "method": "scp",
        "timeout_seconds": 60,
    }

    outside_remote = server.remote_transfer_get({**base, "remote_path": "/etc/passwd"})
    sensitive = server.remote_transfer_get(
        {**base, "remote_path": "/home/gengzi/yzw/security/transfer/PoTcAr"}
    )
    local_escape = server.remote_transfer_get(
        {**base, "local_path": str(allowed_root / ".." / "outside.log")}
    )
    missing_local_root = server.remote_transfer_get(
        {key: value for key, value in base.items() if key != "allowed_local_root"}
    )
    resolved_path["value"] = "/etc/passwd"
    canonical_escape = server.remote_transfer_get(base)

    assert outside_remote["status"] == "BLOCK"
    assert "remote_path_outside_configured_root" in outside_remote["blockers"]
    assert sensitive["status"] == "BLOCK"
    assert "remote_sensitive_content_forbidden" in sensitive["blockers"]
    assert local_escape["status"] == "BLOCK"
    assert "local_destination_outside_allowed_root" in local_escape["blockers"]
    assert missing_local_root["status"] == "BLOCK"
    assert "allowed_local_root_required" in missing_local_root["blockers"]
    assert canonical_escape["status"] == "BLOCK"
    assert "remote_path_outside_configured_root" in canonical_escape["blockers"]
    assert transport_calls == []

    resolved_path["value"] = safe_remote_path
    allowed = server.remote_transfer_get(base)

    assert allowed["status"] == "completed"
    assert allowed["requested_remote_path"] == safe_remote_path
    assert allowed["resolved_remote_path"] == safe_remote_path
    assert allowed["local_path"] == str(destination.resolve())
    assert allowed["allowed_local_root"] == str(allowed_root.resolve())
    assert len(transport_calls) == 1
