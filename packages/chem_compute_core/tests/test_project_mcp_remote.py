from __future__ import annotations

import hashlib
import importlib
import io
import json
import os
import sys
import tarfile
import warnings
from pathlib import Path
from typing import Any

import pytest
from _mcp_router_helpers import load_mcp_module
from _mcp_test_helpers import (
    ROOT,
    call_mcp_tool,
    initialize_mcp,
    mcp_request,
    start_mcp_server,
    write_completed_vasp_task,
    write_minimal_vasp_input_set,
)


def write_remote_scope_ticket(
    path: Path,
    *,
    target: str = "yzw-cluster",
    allowed_commands: list[str] | None = None,
    remote_scope: str = "/home/gengzi/yzw/vasp/projects/semantic-auth/allowed",
    expected_artifacts: list[str] | None = None,
    expires_at: str = "2099-01-01T00:00:00Z",
) -> Path:
    commands = allowed_commands or [
        f"stage_vasp_input_bundle remote_workdir={remote_scope}*",
    ]
    artifacts = expected_artifacts or ["INCAR", "KPOINTS", "POSCAR", "POTCAR", "OUTCAR"]
    ticket_root = path.parent.resolve()
    policy_digest = hashlib.sha256(os.path.normcase(str(ticket_root)).encode("utf-8")).hexdigest()[
        :16
    ]
    os.environ["CHEM_COMPUTE_EVIDENCE_ROOT"] = str(ticket_root)
    os.environ["CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT"] = str(ticket_root)
    os.environ["CHEM_COMPUTE_PROJECT_ROOT"] = str(ticket_root)
    path.write_text(
        "\n".join(
            [
                "authorization_id: auth.test-semantic-scope",
                "purpose: fixture-only authorization semantic scope test",
                "operator: assistant",
                f"target: {target}",
                "resource_budget: max_nodes=1 max_ntasks=52 max_walltime=00:10:00",
                "walltime_budget: max_walltime=00:10:00",
                "allowed_commands:",
                *[f"- {command}" for command in commands],
                "expected_artifacts:",
                *[f"- {artifact}" for artifact in artifacts],
                f"stop_condition: stop if path outside {remote_scope}",
                "created_at: '2026-07-09T00:00:00Z'",
                f"expires_at: '{expires_at}'",
                f"ticket_root: {ticket_root}",
                f"ticket_root_policy_id: authorization-ticket-root.v1:{policy_digest}",
                "",
            ]
        ),
        encoding="utf-8",
    )
    return path


def assert_guarded_remote_probe_command(command: str, workdir: str) -> None:
    assert command.startswith("/bin/bash -lc ")
    assert 'resolved_root=$(readlink -f -- "$1")' in command
    assert 'resolved_workdir=$(readlink -f -- "$2")' in command
    assert 'case "$resolved_workdir" in' in command
    assert 'executable_candidate=$(command -v "$requested_executable"' in command
    assert 'resolved_executable=$(readlink -f -- "$executable_candidate")' in command
    assert "/usr/bin/*|/bin/*|/usr/sbin/*|/sbin/*" in command
    assert "__CHEM_REMOTE_PROBE_BLOCK__|%s" in command
    assert 'case "$requested_executable" in' in command
    assert "argument_policy_mismatch" in command
    assert 'cd -- "$resolved_workdir"' in command
    assert 'exec "$resolved_executable" "$@"' in command
    assert "'/home/gengzi/yzw'" in command
    assert f"'{workdir}'" in command
    assert command.endswith("'hostname'")


def test_vasp_remote_version_smoke_fails_closed_on_module_load() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from servers import vasp_runtime_profile as vasp

    calls: list[dict[str, Any]] = []

    def fake_run_remote_process(**kwargs: Any) -> dict[str, Any]:
        calls.append(kwargs)
        return {"status": "completed", "stdout": "", "stderr": "module missing", "exit_code": 1}

    original = vasp.run_remote_process
    vasp.run_remote_process = fake_run_remote_process
    try:
        payload = vasp.vasp_remote_version_smoke(
            {"target": "yzw-cluster", "module": "VASP/6.2.1", "executable": "vasp_std"}
        )
    finally:
        vasp.run_remote_process = original

    command = calls[0]["remote_command"]
    assert "module load" in command
    assert "VASP/6.2.1" in command
    assert "|| true" not in command
    assert "command -v" in command
    assert "vasp_std" in command
    assert payload["exit_code"] == 1


def test_remote_node_status_marks_fixture_idle_all_cpus_free_as_full_node_eligible() -> None:
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_node_status",
            {
                "fixture_stdout": (
                    "cn2|idle|52|0/52/0/52|none\n"
                    "cn7|idle|52|0/52/0/52|none\n"
                    "cn8|idle|64|0/64/0/64|none\n"
                    "cn9|idle|64|0/64/0/64|none\n"
                    "cn10|idle|104|0/104/0/104|none\n"
                    "master|idle|52|0/52/0/52|none\n"
                ),
                "dedupe": True,
                "full_node_only": True,
            },
            1,
        )
        assert [node["node"] for node in payload["nodes"]] == [
            "cn2",
            "cn7",
            "cn8",
            "cn9",
            "cn10",
            "master",
        ]
        assert all(node["eligible_for_full_node_submit"] is True for node in payload["nodes"])
    finally:
        process.kill()


def test_remote_cluster_mcp_returns_audited_profile_without_ssh(tmp_path: Path) -> None:
    design_root = tmp_path / "design"
    audit_root = design_root / "07_附录" / "08_本机_远端_Codex工具能力审计_2026-06-22"
    audit_root.mkdir(parents=True)
    (audit_root / "cluster-yzw-audit.txt").write_text(
        "sbatch\nVASPKIT/1.4.0\n",
        encoding="utf-8",
    )
    process = start_mcp_server(
        "remote-cluster",
        env_overrides={"CHEM_COMPUTE_DESIGN_ROOT": str(design_root)},
    )
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": "remote_cluster_profile", "arguments": {}},
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])

        assert payload["status"] == "ok"
        assert payload["profile_id"] == "yzw-cluster"
        assert "sbatch" in payload["scheduler_commands"]
        assert "VASPKIT/1.4.0" in payload["module_hints"]
        runner_profile = payload["runner_transport_profile"]
        assert runner_profile["contract_version"] == (
            "chem_compute_ops.ssh_slurm_transport_profile.v1"
        )
        assert runner_profile["profile_id"] == "yzw-cluster.slurm"
        assert runner_profile["ssh_target"] == "yzw-cluster"
        assert runner_profile["remote_root"] == "/home/gengzi/yzw"
        assert set(runner_profile["allowed_commands"]) == {
            "sbatch",
            "squeue",
            "sstat",
            "sacct",
            "tail",
            "sha256sum",
            "scancel",
        }
        assert Path(runner_profile["ssh_executable"]).stem.lower() == "ssh"
    finally:
        process.kill()


def test_remote_cluster_mcp_accepts_client_prefixed_profile_tool_name() -> None:
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(process, "mcp__chem_remote_cluster.remote_cluster_profile", {})

        assert payload["status"] == "ok"
        assert payload["profile_id"] == "yzw-cluster"
        assert payload["default_target"] == "yzw-cluster"
        assert "yzw-cluster" in payload["targets"]
        assert payload["target_aliases"]["default"] == "yzw-cluster"

        payload = call_mcp_tool(
            process,
            "mcp__chem_remote_clusterremote_cluster_profile",
            {},
            2,
        )

        assert payload["status"] == "ok"
        assert payload["profile_id"] == "yzw-cluster"
    finally:
        process.kill()


def test_remote_cluster_profile_accepts_explicit_target_and_root_without_global_defaults() -> None:
    process = start_mcp_server(
        "remote-cluster",
        env_overrides={
            "CHEM_REMOTE_SSH_TARGET": "",
            "CHEM_REMOTE_PROJECT_ROOT": "",
        },
    )
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_cluster_profile",
            {
                "target": "yzw-cluster",
                "remote_root": "/home/gengzi/yzw/zzh",
            },
        )
        assert payload["status"] == "ok"
        assert payload["default_target"] == "yzw-cluster"
        assert payload["remote_root"] == "/home/gengzi/yzw/zzh"
        assert payload["runner_transport_profile"]["ssh_target"] == "yzw-cluster"
        assert payload["runner_transport_profile"]["remote_root"] == "/home/gengzi/yzw/zzh"
    finally:
        process.kill()


def test_remote_project_roots_are_resolved_per_target_for_profiles_and_reads(
    monkeypatch: Any, tmp_path: Path,
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server
    import chem_mcp_shared

    roots = {
        "zwyang": "/home/yangz/projects",
        "yzw-cluster": "/home/gengzi/yzw",
    }
    monkeypatch.setenv("CHEM_REMOTE_PROJECT_ROOTS", json.dumps(roots))
    monkeypatch.setattr(
        chem_mcp_shared,
        "REMOTE_TARGET_ALIASES",
        {
            "default": "zwyang",
            "remote-cluster": "zwyang",
            "zwyang": "zwyang",
            "yzw-cluster": "yzw-cluster",
        },
    )
    monkeypatch.setattr(chem_mcp_shared, "REMOTE_DEFAULT_TARGET", "zwyang")
    monkeypatch.setattr(load_mcp_module("mcp_remote_profile"), "REMOTE_DEFAULT_TARGET", "zwyang")

    profile_a = chem_mcp_server.remote_cluster_profile({"target": "zwyang"})
    profile_b = chem_mcp_server.remote_cluster_profile({"target": "yzw-cluster"})
    layout_b = chem_mcp_server.remote_task_layout_profile(
        {"target": "yzw-cluster", "engine": "vasp"}
    )
    plan_b = chem_mcp_server.remote_task_path_plan(
        {"target": "yzw-cluster", "engine": "vasp", "logical_task_id": "task-a"}
    )

    assert profile_a["remote_root"] == roots["zwyang"]
    assert profile_b["remote_root"] == roots["yzw-cluster"]
    assert layout_b["remote_root"] == roots["yzw-cluster"]
    assert layout_b["shared_layout"]["remote_root"] == roots["yzw-cluster"]
    assert plan_b["remote_root"] == roots["yzw-cluster"]

    outside = chem_mcp_server.remote_tail_file(
        {
            "target": "yzw-cluster",
            "path": "/home/yangz/projects/vasp/run/OUTCAR",
            "lines": 10,
        }
    )
    assert outside["status"] == "BLOCK"
    assert outside["blockers"] == ["remote_path_outside_configured_root"]

    calls: list[dict[str, Any]] = []

    def fake_run_remote_process(**kwargs: Any) -> dict[str, Any]:
        calls.append(kwargs)
        return {
            "status": "completed",
            "failure_class": None,
            "stdout": "tail line\n",
            "stderr": remote_tail_probe_marker(
                status="observed",
                resolved_path="/home/gengzi/yzw/vasp/run/OUTCAR",
            ),
        }

    monkeypatch.setattr(load_mcp_module("mcp_execution_ports"), "run_remote_process", fake_run_remote_process)
    tail = chem_mcp_server.remote_tail_file(
        {
            "target": "yzw-cluster",
            "path": "/home/gengzi/yzw/vasp/run/OUTCAR",
            "lines": 10,
        }
    )

    assert tail["status"] == "completed"
    assert calls
    assert "'/home/gengzi/yzw'" in calls[0]["remote_command"]

    local_directory = tmp_path / "download"
    local_directory.mkdir()
    transfer_destination = local_directory / "OUTCAR"
    transfer_calls: list[dict[str, Any]] = []

    def resolve_transfer(_target: str, path: str, **kwargs: Any) -> dict[str, Any]:
        transfer_calls.append({"path": path, **kwargs})
        return {"status": "completed", "path": path}

    def transfer(**kwargs: Any) -> dict[str, Any]:
        Path(kwargs["expected_outputs"][0]).write_text("collected", encoding="utf-8")
        return {"status": "completed"}

    monkeypatch.setattr(__import__("mcp_transfer"), "resolve_remote_transfer_source", resolve_transfer)
    monkeypatch.setattr(load_mcp_module("mcp_transfer_ports"), "run_process", transfer)
    downloaded = chem_mcp_server.remote_transfer_get({
        "target": "yzw-cluster",
        "remote_path": "/home/gengzi/yzw/vasp/run/OUTCAR",
        "local_path": str(transfer_destination),
        "allowed_local_root": str(local_directory),
    })
    assert downloaded["status"] == "completed", downloaded
    assert transfer_calls[0]["remote_root"] == roots["yzw-cluster"]
    assert transfer_destination.read_text(encoding="utf-8") == "collected"


def test_remote_project_root_mapping_rejects_bad_configuration(monkeypatch: Any) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_shared

    monkeypatch.setattr(chem_mcp_shared, "REMOTE_PROJECT_ROOT", "")
    monkeypatch.setattr(
        chem_mcp_shared,
        "REMOTE_TARGET_ALIASES",
        {"default": "zwyang", "remote-cluster": "zwyang"},
    )
    monkeypatch.setenv("CHEM_REMOTE_PROJECT_ROOTS", '{"zwyang":"/tmp/../outside"}')

    root, error = chem_mcp_shared.remote_project_root_for_target("zwyang")

    assert root is None
    assert error == "remote_project_roots_invalid"


def test_remote_mutation_admission_uses_the_selected_targets_project_root(monkeypatch: Any) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    monkeypatch.setenv(
        "CHEM_REMOTE_PROJECT_ROOTS",
        json.dumps({"mapped-cluster": "/scratch/chem-project"}),
    )
    monkeypatch.setattr(chem_mcp_server, "REMOTE_PROJECT_ROOT", "")
    monkeypatch.setattr(
        __import__("mcp_remote_admission"),
        "validate_authorization_ticket_scope",
        lambda **_kwargs: {"status": "authorized", "mode": "fixture"},
    )

    blocked, authorization = chem_mcp_server.admit_remote_mutation(
        {"backend": "remote", "authorization_ticket_path": "/tmp/ticket.yaml"},
        action="remote_run_shell",
        command_candidate="remote_run_shell fixture",
        target="mapped-cluster",
        remote_paths=["/scratch/chem-project/relax-01"],
        timeout_seconds=60,
        side_effect_level="P3_remote_shell",
    )

    assert blocked is None
    assert authorization["status"] == "authorized"


def test_remote_read_probe_uses_the_selected_targets_project_root(
    monkeypatch: Any,
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    monkeypatch.setenv(
        "CHEM_REMOTE_PROJECT_ROOTS",
        json.dumps({"mapped-cluster": "/scratch/chem-project"}),
    )
    monkeypatch.setattr(load_mcp_module("mcp_remote_admission"), "REMOTE_PROJECT_ROOT", "")
    calls: list[dict[str, Any]] = []

    def run_remote(**kwargs: Any) -> dict[str, Any]:
        calls.append(kwargs)
        return {"status": "completed"}

    monkeypatch.setattr(load_mcp_module("mcp_remote_operations"), "run_remote_process", run_remote)
    result = chem_mcp_server.remote_run_command(
        {
            "target": "mapped-cluster",
            "executable": "hostname",
            "workdir": "/scratch/chem-project/relax-01",
        }
    )

    assert result["status"] == "completed"
    assert calls[0]["target"] == "mapped-cluster"
    assert "'/scratch/chem-project'" in calls[0]["remote_command"]


def test_local_command_path_falls_back_from_stale_windows_audit(
    monkeypatch: Any, tmp_path: Path
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_shared

    audit_root = tmp_path / "audit"
    audit_root.mkdir()
    (audit_root / "windows-commands.json").write_text(
        json.dumps(
            [
                {
                    "name": "ssh",
                    "found": True,
                    "source": r"C:\\Windows\\System32\\OpenSSH\\ssh.exe",
                }
            ]
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(chem_mcp_shared, "DEFAULT_AUDIT_ROOT", audit_root)
    monkeypatch.setattr(chem_mcp_shared.shutil, "which", lambda command: "/usr/bin/ssh")

    assert chem_mcp_shared.local_command_path("ssh") == "/usr/bin/ssh"


def test_local_command_path_ignores_even_existing_audited_executable(
    monkeypatch: Any, tmp_path: Path
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_shared

    audit_root = tmp_path / "audit"
    audit_root.mkdir()
    executable = audit_root / "ssh"
    executable.write_text("#!/bin/sh\n", encoding="utf-8")
    executable.chmod(0o755)
    (audit_root / "windows-commands.json").write_text(
        json.dumps([{"name": "ssh", "found": True, "source": str(executable)}]),
        encoding="utf-8",
    )
    monkeypatch.setattr(chem_mcp_shared, "DEFAULT_AUDIT_ROOT", audit_root)
    monkeypatch.setattr(chem_mcp_shared.shutil, "which", lambda _command: "/usr/bin/other-ssh")

    assert chem_mcp_shared.local_command_path("ssh") == "/usr/bin/other-ssh"


def test_remote_run_command_allows_bounded_readonly_probe_without_ticket_or_root(
    monkeypatch: Any,
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server
    import chem_mcp_shared

    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(
        load_mcp_module("mcp_remote_operations"),
        "run_remote_process",
        lambda **kwargs: calls.append(kwargs) or {"status": "completed"},
    )
    monkeypatch.setattr(load_mcp_module("mcp_remote_commands"), "REMOTE_PROJECT_ROOT", "")
    monkeypatch.setattr(chem_mcp_shared, "REMOTE_PROJECT_ROOT", "")
    monkeypatch.setattr(__import__("mcp_remote_commands"), "REMOTE_PROJECT_ROOT", "")
    monkeypatch.setattr(__import__("mcp_remote_admission"), "REMOTE_PROJECT_ROOT", "")
    monkeypatch.setattr(
        load_mcp_module("mcp_remote_admission"),
        "remote_read_path_blocker",
        lambda path: "remote_root_not_configured",
    )

    payload = chem_mcp_server.remote_run_command(
        {"target": "yzw-cluster", "executable": "hostname"}
    )
    assert payload["status"] == "completed"
    assert calls[-1]["remote_command"].startswith("/bin/bash -lc ")
    assert "PATH=/usr/bin:/bin:/usr/sbin:/sbin" in calls[-1]["remote_command"]
    assert 'command -v "$requested_executable"' in calls[-1]["remote_command"]
    assert 'readlink -f -- "$executable_candidate"' in calls[-1]["remote_command"]
    assert 'exec "$resolved_executable" "$@"' in calls[-1]["remote_command"]
    assert 'case "$resolved_executable" in' in calls[-1]["remote_command"]
    assert "shift 1" in calls[-1]["remote_command"]
    assert calls[-1]["remote_command"].endswith("-- 'hostname'")
    assert calls[-1]["target"] == "yzw-cluster"
    assert calls[-1]["side_effect_level"] == "P3_remote_probe"

    payload = chem_mcp_server.remote_run_command(
        {"target": "yzw-cluster", "executable": "printf", "args": ["%s", "a;whoami"]}
    )
    assert payload["status"] == "completed"
    assert "printf" in calls[-1]["remote_command"]
    assert "'%s' 'a;whoami'" in calls[-1]["remote_command"]

    payload = chem_mcp_server.remote_run_command(
        {"target": "yzw-cluster", "executable": "hostname", "workdir": "/home/yzw/test"}
    )
    assert payload["status"] == "BLOCK"
    assert "remote_root_not_configured" in payload["blockers"]
    assert "exact absolute remote_root" in payload["next_step"]

    for executable, args in [
        ("cat", ["/etc/passwd"]),
        ("sbatch", ["job.sh"]),
        ("hostname", ["changed-host"]),
        ("date", ["-s", "2026-01-01"]),
        ("nvidia-smi", ["--gpu-reset"]),
        ("/home/yzw/bin/echo", ["hello"]),
        ("./hostname", []),
    ]:
        payload = chem_mcp_server.remote_run_command(
            {
                "target": "yzw-cluster",
                "executable": executable,
                "args": args,
            }
        )
        assert payload["status"] == "BLOCK"
        assert payload["failure_class"] == "remote_command_policy"
        assert payload["blockers"] == ["dedicated_remote_tool_required"]
        assert "matching dedicated remote tool directly" in payload["next_step"]
    payload = chem_mcp_server.remote_run_command(
        {"target": "-oProxyCommand=touch /tmp/chem-probe-injection", "executable": "hostname"}
    )
    assert payload["status"] == "BLOCK"
    assert payload["failure_class"] == "remote_target_invalid"
    assert payload["blockers"] == ["remote_target_must_be_a_single_ssh_destination"]
    assert len(calls) == 2

    monkeypatch.setattr(chem_mcp_shared, "REMOTE_DEFAULT_TARGET", "")
    monkeypatch.setattr(
        chem_mcp_shared,
        "REMOTE_TARGET_ALIASES",
        {"default": "-oProxyCommand=evil"},
    )
    payload = chem_mcp_server.remote_run_command({"target": "default", "executable": "hostname"})
    assert payload["status"] == "BLOCK"
    assert payload["failure_class"] == "remote_target_invalid"
    assert len(calls) == 2


def test_remote_run_command_calls_transport_with_supported_arguments(
    monkeypatch: Any,
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    calls: list[dict[str, Any]] = []

    def fake_run_process(**kwargs: Any) -> dict[str, Any]:
        calls.append(kwargs)
        return {"status": "completed", "exit_code": 0, "stdout": "yzw-cluster\n"}

    monkeypatch.setattr(load_mcp_module("mcp_execution_ports"), "run_process", fake_run_process)
    payload = chem_mcp_server.remote_run_command(
        {"target": "yzw-cluster", "executable": "hostname"}
    )
    assert payload["status"] == "completed"
    assert len(calls) == 1
    assert calls[0]["command"][-1].startswith("/bin/bash -lc ")
    assert "PATH=/usr/bin:/bin:/usr/sbin:/sbin" in calls[0]["command"][-1]
    assert calls[0]["command"][-1].endswith("-- 'hostname'")
    assert calls[0]["expected_outputs"] == []
    assert calls[0]["side_effect_level"] == "P3_remote_probe"


def test_remote_targets_includes_concrete_ssh_config_aliases(
    monkeypatch: Any,
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_shared
    from servers import remote_cluster

    monkeypatch.setattr(chem_mcp_shared, "REMOTE_DEFAULT_TARGET", "")
    monkeypatch.setattr(remote_cluster, "REMOTE_DEFAULT_TARGET", "")
    monkeypatch.setattr(
        chem_mcp_shared,
        "REMOTE_TARGET_ALIASES",
        {"default": "", "remote-cluster": ""},
    )
    monkeypatch.setattr(chem_mcp_shared, "declared_ssh_hosts", lambda: {"yzw-cluster", "other"})
    payload = remote_cluster.remote_targets({})
    assert payload["status"] == "ok"
    assert payload["default_target"] is None
    assert payload["targets"] == ["other", "yzw-cluster"]
    assert payload["ssh_config_aliases"] == ["other", "yzw-cluster"]
    assert payload["target_aliases"]["yzw-cluster"] == "yzw-cluster"


def test_remote_short_smoke_requires_exact_file_ticket_before_remote_transport(
    monkeypatch: Any, tmp_path: Path
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    workdir = "/home/gengzi/yzw/smoke/run-1"
    canonical = (
        'remote_submit_short_smoke_job backend=remote command="hostname" '
        f"workdir={workdir} side_effect=P3_remote_probe"
    )
    ticket = write_remote_scope_ticket(
        tmp_path / "smoke.yaml",
        allowed_commands=[canonical],
        remote_scope=workdir,
    )
    wrong_ticket = write_remote_scope_ticket(
        tmp_path / "smoke-wrong.yaml",
        allowed_commands=[canonical.replace("hostname", "date")],
        remote_scope=workdir,
    )
    target_mismatch_ticket = write_remote_scope_ticket(
        tmp_path / "smoke-target-mismatch.yaml",
        target="other-cluster",
        allowed_commands=[canonical],
        remote_scope=workdir,
    )
    out_of_scope_ticket = write_remote_scope_ticket(
        tmp_path / "smoke-out-of-scope.yaml",
        allowed_commands=[canonical],
        remote_scope="/home/gengzi/yzw/smoke/other",
    )
    forbidden_ticket = write_remote_scope_ticket(
        tmp_path / "smoke-forbidden.yaml",
        allowed_commands=[
            f"remote_submit_short_smoke_job backend=remote command={json.dumps(command)} "
            f"workdir={workdir} side_effect=P3_remote_probe"
            for command in [
                "cat /etc/passwd",
                "cat POTCAR",
                "sbatch job.sh",
                "echo ok > result",
                "hostname changed-host",
                "date -s 2026-01-01",
                "nvidia-smi --gpu-reset",
            ]
        ],
        remote_scope=workdir,
    )
    outside_root_ticket = write_remote_scope_ticket(
        tmp_path / "smoke-outside-root.yaml",
        allowed_commands=[
            'remote_submit_short_smoke_job backend=remote command="hostname" '
            "workdir=/etc side_effect=P3_remote_probe"
        ],
        remote_scope="/etc",
    )
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(
        load_mcp_module("mcp_remote_operations"),
        "run_remote_process",
        lambda **kwargs: calls.append(kwargs) or {"status": "completed"},
    )
    base = {
        "backend": "remote",
        "target": "default",
        "workdir": workdir,
        "command": "hostname",
        "timeout_seconds": 60,
    }

    for arguments, blocker in [
        (base, "authorization_ticket_required"),
        ({**base, "authorization_ticket": "inline-secret"}, "authorization_ticket_path_required"),
        (
            {**base, "authorization_ticket_path": str(wrong_ticket)},
            "authorization_command_not_allowed",
        ),
        (
            {**base, "authorization_ticket_path": str(target_mismatch_ticket)},
            "authorization_target_mismatch",
        ),
        (
            {
                **base,
                "workdir": "/home/gengzi/yzw/smoke/other",
                "authorization_ticket_path": str(out_of_scope_ticket),
            },
            "authorization_command_not_allowed",
        ),
        (
            {
                **base,
                "resources": {"nodes": 2},
                "authorization_ticket_path": str(ticket),
            },
            "authorization_resource_budget_exceeded",
        ),
    ]:
        payload = chem_mcp_server.remote_submit_short_smoke_job(arguments)
        assert payload["status"] == "BLOCK"
        assert blocker in payload["blockers"]
    for command in [
        "cat /etc/passwd",
        "cat POTCAR",
        "sbatch job.sh",
        "echo ok > result",
        "hostname changed-host",
        "date -s 2026-01-01",
        "nvidia-smi --gpu-reset",
    ]:
        payload = chem_mcp_server.remote_submit_short_smoke_job(
            {
                **base,
                "command": command,
                "authorization_ticket_path": str(forbidden_ticket),
            }
        )
        assert payload["status"] == "BLOCK"
        assert payload["failure_class"] == "remote_command_policy"
        assert payload["blockers"] == ["short_smoke_probe_not_allowed"]
    payload = chem_mcp_server.remote_submit_short_smoke_job(
        {
            **base,
            "workdir": "/etc",
            "authorization_ticket_path": str(outside_root_ticket),
        }
    )
    assert payload["status"] == "BLOCK"
    assert payload["failure_class"] == "remote_command_policy"
    assert payload["blockers"] == ["remote_path_outside_configured_root"]
    assert calls == []

    payload = chem_mcp_server.remote_submit_short_smoke_job(
        {**base, "authorization_ticket_path": str(ticket)}
    )
    assert payload["status"] == "completed"
    assert len(calls) == 1
    assert calls[0]["target"] == "yzw-cluster"
    assert_guarded_remote_probe_command(calls[0]["remote_command"], workdir)


def test_remote_cluster_exposes_vasp_safety_chain_proxy_tools(tmp_path: Path) -> None:
    write_minimal_vasp_input_set(tmp_path)
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        listed = mcp_request(
            process,
            {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
        )
        names = {tool["name"] for tool in listed["result"]["tools"]}
        expected = {
            "classify_vasp_campaign",
            "classify_vasp_campaign_dag",
            "monitor_vasp_campaign_readonly",
            "preflight_vasp_submission_strategy",
            "submit_canonical_vasp_task",
            "remote_submit_canonical_vasp_task",
            "vasp_compute_task_audit",
            "vasp_task_family_check",
            "vasp_task_readiness_audit",
            "vasp_validate_input_set",
        }
        assert expected.issubset(names)

        payload = call_mcp_tool(
            process,
            "vasp_task_readiness_audit",
            {
                "backend": "local",
                "workdir": str(tmp_path),
                "task_family": "static",
                "stage": "preflight",
            },
            2,
        )

        assert payload["coverage"]["section_count"] == 26
        assert payload["workdir"] == str(tmp_path)
    finally:
        process.kill()


def test_remote_cluster_job_detail_splits_multiple_job_commands() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from servers import remote_cluster

    commands: list[str] = []

    def fake_remote_text_or_fixture(
        arguments: dict[str, Any],
        remote_command: str,
        *,
        tool_id: str,
        side_effect_level: str,
    ) -> tuple[str, dict[str, Any]]:
        commands.append(remote_command)
        job_id = "40655" if "40655" in remote_command else "40689"
        return (
            f"JobId={job_id} JobName=vasp JobState=RUNNING WorkDir=/remote/{job_id}\n",
            {"status": "completed", "tool_id": tool_id},
        )

    original = remote_cluster.remote_text_or_fixture
    remote_cluster.remote_text_or_fixture = fake_remote_text_or_fixture
    try:
        payload = remote_cluster.remote_job_detail(
            {"target": "default", "job_ids": ["40655", "40689"]}
        )
    finally:
        remote_cluster.remote_text_or_fixture = original

    assert commands == [
        "'scontrol' 'show' 'job' '40655' '-o'",
        "'scontrol' 'show' 'job' '40689' '-o'",
    ]
    assert payload["target"] == "yzw-cluster"
    assert [job["JobId"] for job in payload["jobs"]] == ["40655", "40689"]


def test_remote_run_shell_maps_default_target(monkeypatch: Any) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    calls: list[dict[str, Any]] = []

    def fake_run_process(**kwargs: Any) -> dict[str, Any]:
        calls.append(kwargs)
        return {
            "status": "completed",
            "env_id": "remote:yzw-cluster",
            "command_preview": kwargs["command"],
            "stdout": "ok\n",
            "stderr": "",
            "exit_code": 0,
        }

    monkeypatch.setattr(load_mcp_module("mcp_execution_ports"), "run_process", fake_run_process)
    monkeypatch.setattr(
        __import__("mcp_remote_commands"),
        "admit_remote_mutation",
        lambda *args, **kwargs: (None, {"status": "authorized"}),
    )

    payload = chem_mcp_server.remote_run_shell(
        {
            "target": "default",
            "command": "hostname",
            "workdir": "/home/gengzi/yzw/security/shell-map",
            "timeout_seconds": 5,
        }
    )

    assert calls[0]["command"][1:4] == ["-x", "-T", "yzw-cluster"]
    assert payload["command_preview"][1:4] == ["-x", "-T", "yzw-cluster"]
    assert "workdir" not in payload
    assert payload["execution_location"] == "remote_target"
    assert payload["transport"] == "ssh_command"
    assert payload["target"] == "yzw-cluster"
    assert payload["transport_receipt"]["status"] == "completed"


def test_remote_run_shell_blocks_scheduler_submit_before_authorization(
    monkeypatch: Any,
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    calls: list[dict[str, Any]] = []

    def fake_run_process(**kwargs: Any) -> dict[str, Any]:
        calls.append(kwargs)
        return {
            "status": "completed",
            "env_id": "remote:yzw-cluster",
            "command_preview": kwargs["command"],
            "stdout": "Submitted batch job 40870\n",
            "stderr": "",
            "exit_code": 0,
            "side_effect_level": kwargs["side_effect_level"],
        }

    monkeypatch.setattr(load_mcp_module("mcp_execution_ports"), "run_process", fake_run_process)
    monkeypatch.setattr(
        load_mcp_module("mcp_remote_commands"),
        "admit_remote_mutation",
        lambda *args, **kwargs: (None, {"status": "authorized"}),
    )
    workdir = "/home/gengzi/yzw/security/shell-sbatch"

    payload = chem_mcp_server.remote_run_shell(
        {
            "target": "yzw-cluster",
            "command": f"sbatch --chdir={workdir} --nodelist=cn10 submit.sbatch",
            "workdir": workdir,
            "timeout_seconds": 5,
        }
    )

    assert payload["status"] == "BLOCK"
    assert payload["failure_class"] == "engine_specific_submit_required"
    assert payload["blockers"] == ["engine_specific_submit_required"]
    assert calls == []


def test_remote_run_with_modules_blocks_scheduler_submit_before_authorization(
    monkeypatch: Any,
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    calls: list[dict[str, Any]] = []
    authorization_calls: list[dict[str, Any]] = []
    monkeypatch.setattr(
        load_mcp_module("mcp_remote_commands"),
        "admit_remote_mutation",
        lambda *args, **kwargs: (
            authorization_calls.append(kwargs) or (None, {"status": "authorized"})
        ),
    )
    monkeypatch.setattr(
        load_mcp_module("mcp_remote_operations"),
        "run_remote_process",
        lambda **kwargs: calls.append(kwargs) or {"status": "completed"},
    )

    payload = chem_mcp_server.remote_run_with_modules(
        {
            "target": "yzw-cluster",
            "modules": ["VASP/6.2.1"],
            "executable": "bash",
            "args": ["-lc", "sbatch --chdir=/home/gengzi/yzw/run submit.sbatch"],
            "workdir": "/home/gengzi/yzw/run",
            "authorization_ticket": "fixture-ok",
        }
    )

    assert payload["status"] == "BLOCK"
    assert payload["failure_class"] == "engine_specific_submit_required"
    assert payload["blockers"] == ["engine_specific_submit_required"]
    assert authorization_calls == []
    assert calls == []


@pytest.mark.parametrize(
    ("command_text", "scheduler_command"),
    [
        ('"sbatch" submit.sbatch', "sbatch"),
        ("'qsub' submit.pbs", "qsub"),
    ],
)
def test_generic_scheduler_submit_block_rejects_quoted_executable(
    command_text: str, scheduler_command: str
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    payload = chem_mcp_server.generic_scheduler_submit_block(command_text, entrypoint="fixture")

    assert payload is not None
    assert payload["status"] == "BLOCK"
    assert payload["scheduler_command"] == scheduler_command
    assert payload["remote_scheduler_mutation_executed"] is False


def test_remote_run_shell_blocks_unsafe_bare_sbatch(monkeypatch: Any) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    calls: list[dict[str, Any]] = []
    workdir = "/home/gengzi/yzw/vasp/projects/a4_c_br_coarse_neb"
    script = f"{workdir}/submit.sh"

    def fake_run_process(**kwargs: Any) -> dict[str, Any]:
        calls.append(kwargs)
        return {"status": "completed"}

    monkeypatch.setattr(load_mcp_module("mcp_execution_ports"), "run_process", fake_run_process)
    monkeypatch.setattr(load_mcp_module("mcp_remote_admission"), "remote_authorization_block", lambda *a, **k: None)

    payload = chem_mcp_server.remote_run_shell(
        {
            "target": "yzw-cluster",
            "command": f"sbatch {script}",
            "authorization_ticket": "fixture-ok",
            "timeout_seconds": 5,
        }
    )

    assert payload["status"] == "BLOCK"
    assert payload["failure_class"] == "engine_specific_submit_required"
    assert payload["blockers"] == ["engine_specific_submit_required"]
    assert calls == []


def test_remote_run_shell_blocks_sbatch_after_semicolon_cd(monkeypatch: Any) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    calls: list[dict[str, Any]] = []
    workdir = "/home/gengzi/yzw/vasp/projects/a4_c_br_coarse_neb"
    script = f"{workdir}/submit.sh"

    def fake_run_process(**kwargs: Any) -> dict[str, Any]:
        calls.append(kwargs)
        return {"status": "completed"}

    monkeypatch.setattr(load_mcp_module("mcp_execution_ports"), "run_process", fake_run_process)
    monkeypatch.setattr(load_mcp_module("mcp_remote_admission"), "remote_authorization_block", lambda *a, **k: None)

    payload = chem_mcp_server.remote_run_shell(
        {
            "target": "yzw-cluster",
            "command": f"cd {workdir}; sbatch {script}",
            "authorization_ticket": "fixture-ok",
            "timeout_seconds": 5,
        }
    )

    assert payload["status"] == "BLOCK"
    assert payload["failure_class"] == "engine_specific_submit_required"
    assert payload["blockers"] == ["engine_specific_submit_required"]
    assert calls == []


@pytest.mark.parametrize("scheduler_command", ["sbatch", "qsub"])
def test_remote_scheduler_requires_engine_specific_submit_for_new_jobs(
    monkeypatch: Any, scheduler_command: str
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(
        load_mcp_module("mcp_scheduler"),
        "admit_remote_mutation",
        lambda *args, **kwargs: (None, {"status": "authorized"}),
    )
    monkeypatch.setattr(
        load_mcp_module("mcp_execution_ports"),
        "run_remote_process",
        lambda **kwargs: calls.append(kwargs) or {"status": "completed"},
    )

    payload = chem_mcp_server.remote_scheduler(
        {
            "target": "yzw-cluster",
            "scheduler_command": scheduler_command,
            "args": ["submit.sh"],
            "workdir": "/home/gengzi/yzw/vasp/projects/unsafe-generic-submit",
            "authorization_ticket": "fixture-ok",
        }
    )

    assert payload["status"] == "BLOCK"
    assert payload["failure_class"] == "engine_specific_submit_required"
    assert payload["blockers"] == ["engine_specific_submit_required"]
    assert payload["scheduler_command"] == scheduler_command
    assert calls == []


def test_remote_scheduler_returns_structured_sstat_step_resource_metrics(
    monkeypatch: Any,
) -> None:
    import shlex

    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    calls: list[dict[str, Any]] = []

    def fake_run_remote_process(**kwargs: Any) -> dict[str, Any]:
        calls.append(kwargs)
        assert shlex.split(kwargs["remote_command"]) == [
            "sstat",
            "--noheader",
            "--parsable2",
            "--jobs=44681.0",
            "--format=JobID,AllocCPUS,MaxRSS,AveRSS,AveCPU",
        ]
        return {
            "status": "completed",
            "stdout": "44681.0|52|29568336K|29243984K|12-01:24:51\n",
            "stderr": "",
            "exit_code": 0,
        }

    monkeypatch.setattr(load_mcp_module("mcp_execution_ports"), "run_remote_process", fake_run_remote_process)
    result = chem_mcp_server.remote_scheduler(
        {
            "target": "yzw-cluster",
            "scheduler_command": "sstat",
            "args": ["-j", "44681.0", "-n", "-P", "--format=JobID,MaxRSS,AveRSS,AveCPU"],
        }
    )

    assert len(calls) == 1
    assert result["requested_job_id"] == "44681.0"
    assert result["statistics_source"] == "Slurm sstat"
    assert result["usage_status"] == "available"
    step = result["job_steps"][0]
    assert step["job_step_id"] == "44681.0"
    assert step["metrics"]["alloc_cpus"]["value"] == 52
    assert step["metrics"]["max_rss"] == {
        "raw_value": "29568336K",
        "value": 29568336.0,
        "unit": "K",
        "status": "available",
    }
    assert step["metrics"]["ave_cpu"]["raw_value"] == "12-01:24:51"
    assert result["observed_at"].endswith("Z")


def test_remote_scheduler_sstat_preserves_missing_and_empty_metrics(
    monkeypatch: Any,
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    outputs = iter(("44681.0||29568336K||\n", ""))
    monkeypatch.setattr(
        load_mcp_module("mcp_execution_ports"),
        "run_remote_process",
        lambda **kwargs: {"status": "completed", "stdout": next(outputs), "exit_code": 0},
    )
    partial = chem_mcp_server.remote_scheduler({"scheduler_command": "sstat", "args": ["44681.0"]})
    empty = chem_mcp_server.remote_scheduler({"scheduler_command": "sstat", "args": ["44682.0"]})

    assert partial["usage_status"] == "partial"
    metrics = partial["job_steps"][0]["metrics"]
    assert metrics["alloc_cpus"]["value"] is None
    assert metrics["max_rss"]["value"] == 29568336.0
    assert metrics["ave_rss"]["status"] == "missing"
    assert metrics["ave_cpu"]["value"] is None
    assert partial["missing_metrics"] == [
        "44681.0:alloc_cpus",
        "44681.0:ave_rss",
        "44681.0:ave_cpu",
    ]
    assert empty["usage_status"] == "no_statistics"
    assert empty["job_steps"] == []


def test_remote_scheduler_sstat_and_unknown_command_return_structured_blocks(
    monkeypatch: Any,
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(
        load_mcp_module("mcp_execution_ports"),
        "run_remote_process",
        lambda **kwargs: calls.append(kwargs) or {"status": "completed", "stdout": ""},
    )
    invalid = chem_mcp_server.remote_scheduler(
        {"scheduler_command": "sstat", "args": ["44681; touch /tmp/pwn"]}
    )
    unsupported = chem_mcp_server.remote_scheduler({"scheduler_command": "squeue; touch /tmp/pwn"})
    assert invalid["failure_class"] == "invalid_sstat_request"
    assert unsupported["failure_class"] == "unsupported_scheduler_command"
    assert invalid["remote_scheduler_mutation_executed"] is False
    assert unsupported["remote_scheduler_mutation_executed"] is False
    assert calls == []


def test_remote_scheduler_blocks_sbatch_before_authorization_or_transport(
    monkeypatch: Any,
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    calls: list[dict[str, Any]] = []
    authorization_calls: list[dict[str, Any]] = []
    workdir = "/home/gengzi/yzw/vasp/projects/a4_c_br_coarse_neb"
    script = f"{workdir}/submit.sh"

    def fake_run_remote_process(**kwargs: Any) -> dict[str, Any]:
        calls.append(kwargs)
        command = kwargs["remote_command"]
        if "'scontrol'" in command:
            return {
                "status": "completed",
                "command_preview": command,
                "stdout": (
                    "JobId=41243 JobState=PENDING "
                    f"WorkDir={workdir} Command={script} "
                    f"StdOut={workdir}/slurm-41243.out "
                    f"StdErr={workdir}/slurm-41243.err\n"
                ),
                "stderr": "",
                "exit_code": 0,
            }
        return {
            "status": "completed",
            "command_preview": command,
            "stdout": "Submitted batch job 41243\n",
            "stderr": "",
            "exit_code": 0,
        }

    def fake_admit_remote_mutation(
        arguments: dict[str, Any], **_kwargs: Any
    ) -> tuple[None, dict[str, str]]:
        authorization_calls.append(dict(arguments))
        return None, {"status": "authorized"}

    monkeypatch.setattr(
        load_mcp_module("mcp_scheduler"),
        "admit_remote_mutation",
        fake_admit_remote_mutation,
    )
    monkeypatch.setattr(load_mcp_module("mcp_execution_ports"), "run_remote_process", fake_run_remote_process)

    payload = chem_mcp_server.remote_scheduler(
        {
            "target": "yzw-cluster",
            "scheduler_command": "sbatch",
            "args": [script],
            "authorization_ticket": "fixture-ok",
            "timeout_seconds": 5,
        }
    )

    assert payload["status"] == "BLOCK"
    assert payload["failure_class"] == "engine_specific_submit_required"
    assert authorization_calls == []
    assert calls == []


def test_remote_scheduler_blocks_sbatch_with_explicit_workdir_before_transport(
    monkeypatch: Any,
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    calls: list[dict[str, Any]] = []
    workdir = "/home/gengzi/yzw/chem_compute_mcp_wrapper_smoke/20260709/gaussian"
    script = "submit.sh"
    command_path = f"{workdir}/{script}"

    def fake_run_remote_process(**kwargs: Any) -> dict[str, Any]:
        calls.append(kwargs)
        command = kwargs["remote_command"]
        if "'scontrol'" in command:
            return {
                "status": "completed",
                "command_preview": command,
                "stdout": (
                    "JobId=41255 JobState=PENDING "
                    f"WorkDir={workdir} Command={command_path} "
                    f"StdOut={workdir}/slurm-41255.out "
                    f"StdErr={workdir}/slurm-41255.err\n"
                ),
                "stderr": "",
                "exit_code": 0,
            }
        return {
            "status": "completed",
            "command_preview": command,
            "stdout": "Submitted batch job 41255\n",
            "stderr": "",
            "exit_code": 0,
        }

    monkeypatch.setattr(
        load_mcp_module("mcp_scheduler"),
        "admit_remote_mutation",
        lambda *args, **kwargs: (None, {"status": "authorized"}),
    )
    monkeypatch.setattr(load_mcp_module("mcp_execution_ports"), "run_remote_process", fake_run_remote_process)

    payload = chem_mcp_server.remote_scheduler(
        {
            "target": "yzw-cluster",
            "scheduler_command": "sbatch",
            "args": [script],
            "workdir": workdir,
            "authorization_ticket": "fixture-ok",
            "timeout_seconds": 5,
        }
    )

    assert payload["status"] == "BLOCK"
    assert payload["failure_class"] == "engine_specific_submit_required"
    assert calls == []


def test_remote_job_detail_marks_workdir_mismatch_as_submission_wrapper_failure() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from servers import remote_cluster

    workdir = "/home/gengzi/yzw/vasp/projects/a4_c_br_coarse_neb"
    script = f"{workdir}/submit.sh"

    def fake_remote_text_or_fixture(
        arguments: dict[str, Any],
        remote_command: str,
        *,
        tool_id: str,
        side_effect_level: str,
    ) -> tuple[str, dict[str, Any]]:
        return (
            "JobId=41243 JobState=FAILED WorkDir=/home/gengzi "
            f"Command={script} StdOut=/home/gengzi/slurm-41243.out "
            "StdErr=/home/gengzi/slurm-41243.err\n",
            {"status": "completed", "tool_id": tool_id},
        )

    original = remote_cluster.remote_text_or_fixture
    remote_cluster.remote_text_or_fixture = fake_remote_text_or_fixture
    try:
        payload = remote_cluster.remote_job_detail({"target": "default", "job_ids": ["41243"]})
    finally:
        remote_cluster.remote_text_or_fixture = original

    job = payload["jobs"][0]
    assert job["JobId"] == "41243"
    assert job["failure_class"] == "submission_wrapper_failure"
    assert "slurm_workdir_mismatch" in job["blockers"]
    assert job["expected_workdir_from_command"] == workdir


def test_remote_job_detail_accepts_role_layout_script_below_workdir() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from servers import remote_cluster

    workdir = "/home/gengzi/yzw/gaussian/projects/campaign/task/baseline/run_001"
    job = remote_cluster.enrich_job_detail_paths(
        [
            {
                "JobId": "41802",
                "JobState": "PENDING",
                "WorkDir": workdir,
                "Command": f"{workdir}/submit/chem_compute_gaussian_submit.sbatch",
                "StdOut": f"{workdir}/logs/gaussian.41802.out",
                "StdErr": f"{workdir}/logs/gaussian.41802.err",
            }
        ]
    )[0]

    assert "failure_class" not in job
    assert "blockers" not in job
    assert "expected_workdir_from_command" not in job


def test_remote_tail_file_rejects_paths_with_structured_error() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    payload = chem_mcp_server.remote_tail_file(
        {"target": "yzw-cluster", "paths": ["/tmp/a.err", "/tmp/b.err"], "lines": 10}
    )

    assert payload["status"] == "BLOCK"
    assert payload["failure_class"] == "schema_error"
    assert payload["blockers"] == ["remote_tail_file_requires_path_not_paths"]


def remote_tail_probe_marker(
    *, status: str, resolved_path: str | None = None, failure_class: str | None = None
) -> str:
    encoded_path = resolved_path.encode("utf-8").hex() if resolved_path is not None else ""
    return f"__CHEM_TRANSPORT_PATH_V1__|{status}|{encoded_path}|{failure_class or ''}\n"


def test_remote_tail_file_publishes_missing_policy_schema() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    spec = next(
        item for item in chem_mcp_server.remote_cluster_tools() if item.name == "remote_tail_file"
    )
    missing_policy = spec.input_schema["properties"]["missing_policy"]

    assert spec.input_schema["properties"]["remote_root"] == {"type": "string"}
    assert missing_policy == {
        "type": "string",
        "enum": ["required", "report", "not_applicable"],
        "default": "required",
    }


@pytest.mark.parametrize(
    ("path", "blocker"),
    [
        ("/home/gengzi/yzw/vasp/projects/run/POTCAR", "remote_sensitive_content_forbidden"),
        ("/home/gengzi/yzw/vasp/projects/run/wavecar", "remote_sensitive_content_forbidden"),
        ("/home/gengzi/yzw/vasp/projects/run/AECCAR2", "remote_sensitive_content_forbidden"),
        ("/home/gengzi/yzw/vasp/projects/run/LOCPOT", "remote_sensitive_content_forbidden"),
        ("/etc/passwd", "remote_path_outside_configured_root"),
        (
            "/home/gengzi/yzw/vasp/projects/run/../../../../etc/passwd",
            "remote_path_traversal_forbidden",
        ),
    ],
)
def test_remote_tail_file_rejects_sensitive_and_out_of_root_paths_before_transport(
    monkeypatch: Any, path: str, blocker: str
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(
        load_mcp_module("mcp_execution_ports"),
        "run_remote_process",
        lambda **kwargs: calls.append(kwargs) or {"status": "completed"},
    )

    payload = chem_mcp_server.remote_tail_file({"target": "yzw-cluster", "path": path, "lines": 10})

    assert payload["status"] == "BLOCK"
    assert payload["failure_class"] == "remote_read_policy"
    assert payload["blockers"] == [blocker]
    assert calls == []


def test_remote_tail_file_uses_fixed_readlink_root_guard(monkeypatch: Any) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    calls: list[dict[str, Any]] = []

    def fake_run_remote_process(**kwargs: Any) -> dict[str, Any]:
        calls.append(kwargs)
        return {
            "status": "completed",
            "failure_class": None,
            "stdout": "tail line\n",
            "stderr": remote_tail_probe_marker(status="observed", resolved_path=path),
        }

    monkeypatch.setattr(load_mcp_module("mcp_execution_ports"), "run_remote_process", fake_run_remote_process)

    path = "/home/gengzi/yzw/vasp/projects/run/OUTCAR"
    payload = chem_mcp_server.remote_tail_file({"target": "yzw-cluster", "path": path, "lines": 10})

    assert payload["status"] == "completed"
    assert payload["stdout"] == "tail line\n"
    assert payload["stderr"] == ""
    assert payload["path"] == path
    assert payload["resolved_path"] == path
    assert payload["exists"] is True
    assert payload["missing_policy"] == "required"
    receipt = payload["transport_receipt"]
    assert receipt["operation"] == "tail_read"
    assert receipt["execution_location"] == "remote_target"
    assert receipt["transport"] == "ssh_command"
    assert receipt["target"] == "yzw-cluster"
    assert receipt["status"] == "completed"
    assert receipt["observations"] == [
        {
            "logical_name": "remote_tail_file",
            "path_domain": "remote_posix",
            "requested_path": path,
            "resolved_path": path,
            "local_materialization_path": None,
            "missing_policy": "required",
            "status": "observed",
            "exists": True,
            "byte_size": None,
            "content_sha256": None,
            "error": None,
        }
    ]
    assert len(calls) == 1
    assert receipt["observed_at"]
    command = calls[0]["remote_command"]
    assert 'readlink -f -- "$1"' in command
    assert 'readlink -f -- "$2"' in command
    assert "remote_path_root_escape" in command
    assert "__CHEM_TRANSPORT_PATH_V1__" in command
    assert 'tail -n "$3" -- "$resolved_path"' in command
    assert "'/home/gengzi/yzw'" in command
    assert f"'{path}'" in command


@pytest.mark.parametrize(
    ("missing_policy", "expected_status", "expected_failure", "expected_receipt_status"),
    [
        ("required", "BLOCK", "remote_required_file_missing", "blocked"),
        ("report", "completed", None, "completed"),
    ],
)
def test_remote_tail_file_distinguishes_required_and_report_missing(
    monkeypatch: Any,
    missing_policy: str,
    expected_status: str,
    expected_failure: str | None,
    expected_receipt_status: str,
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    monkeypatch.setattr(
        load_mcp_module("mcp_execution_ports"),
        "run_remote_process",
        lambda **_kwargs: {
            "status": "completed",
            "failure_class": None,
            "exit_code": 0,
            "stdout": "",
            "stderr": remote_tail_probe_marker(
                status="missing", failure_class="remote_path_missing"
            ),
        },
    )

    path = "/home/gengzi/yzw/vasp/projects/run/neb.dat"
    payload = chem_mcp_server.remote_tail_file(
        {
            "target": "yzw-cluster",
            "path": path,
            "lines": 10,
            "missing_policy": missing_policy,
        }
    )

    assert payload["status"] == expected_status
    assert payload["failure_class"] == expected_failure
    assert payload["stdout"] == ""
    assert payload["stderr"] == ""
    assert payload["exists"] is False
    assert payload["resolved_path"] is None
    receipt = payload["transport_receipt"]
    assert receipt["status"] == expected_receipt_status
    assert receipt["observations"][0]["status"] == "missing"
    assert receipt["observations"][0]["missing_policy"] == missing_policy
    assert receipt["observations"][0]["error"] is None
    if missing_policy == "required":
        assert payload["blockers"] == ["remote_required_file_missing"]
    else:
        assert "blockers" not in payload


def test_remote_tail_file_not_applicable_does_not_start_transport(monkeypatch: Any) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(
        load_mcp_module("mcp_execution_ports"),
        "run_remote_process",
        lambda **kwargs: calls.append(kwargs) or {"status": "completed"},
    )

    payload = chem_mcp_server.remote_tail_file(
        {
            "target": "yzw-cluster",
            "path": "/home/gengzi/yzw/vasp/projects/run/OUTCAR",
            "missing_policy": "not_applicable",
        }
    )

    assert calls == []
    assert payload["status"] == "not_applicable"
    assert payload["exists"] is None
    assert payload["transport_receipt"]["status"] == "not_applicable"
    assert payload["transport_receipt"]["observations"][0]["status"] == "not_applicable"


def test_remote_tail_file_keeps_root_escape_distinct_from_missing(monkeypatch: Any) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    monkeypatch.setattr(
        load_mcp_module("mcp_execution_ports"),
        "run_remote_process",
        lambda **_kwargs: {
            "status": "failed",
            "failure_class": "nonzero_exit",
            "exit_code": 65,
            "stdout": "",
            "stderr": remote_tail_probe_marker(
                status="failed", failure_class="remote_path_root_escape"
            ),
        },
    )

    payload = chem_mcp_server.remote_tail_file(
        {
            "target": "yzw-cluster",
            "path": "/home/gengzi/yzw/vasp/projects/run/link/OUTCAR",
            "missing_policy": "report",
        }
    )

    assert payload["status"] == "BLOCK"
    assert payload["failure_class"] == "remote_read_policy"
    assert payload["blockers"] == ["remote_path_root_escape"]
    assert payload["exists"] is None
    assert payload["stderr"] == ""
    observation = payload["transport_receipt"]["observations"][0]
    assert observation["status"] == "failed"
    assert observation["error"]["failure_class"] == "remote_path_root_escape"


def test_remote_tail_file_keeps_transport_failure_distinct_from_missing(monkeypatch: Any) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    monkeypatch.setattr(
        load_mcp_module("mcp_execution_ports"),
        "run_remote_process",
        lambda **_kwargs: {
            "status": "failed",
            "failure_class": "timeout",
            "exit_code": None,
            "stdout": "",
            "stderr": "ssh transport timed out",
        },
    )

    payload = chem_mcp_server.remote_tail_file(
        {
            "target": "yzw-cluster",
            "path": "/home/gengzi/yzw/vasp/projects/run/OUTCAR",
            "missing_policy": "report",
        }
    )

    assert payload["status"] == "failed"
    assert payload["failure_class"] == "timeout"
    assert payload["exists"] is None
    observation = payload["transport_receipt"]["observations"][0]
    assert observation["status"] == "failed"
    assert observation["exists"] is None
    assert observation["error"]["failure_class"] == "timeout"


def test_remote_cluster_stable_interfaces_parse_fixture_outputs(tmp_path: Path) -> None:
    workdir = tmp_path / "campaign" / "static-h2"
    write_completed_vasp_task(workdir, task_family="static", logical_task_id="static h2")
    sibling = tmp_path / "campaign" / "relax-h2"
    sibling.mkdir(parents=True)
    (sibling / "OUTCAR").write_text("relax fixture\n", encoding="utf-8")

    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        queue = call_mcp_tool(
            process,
            "remote_slurm_queue",
            {
                "fixture_stdout": (
                    "123|debug|static-h2|yangz|RUNNING|00:02|1|node01|"
                    "/home/gengzi/yzw/projects/static-h2\n"
                    "124|debug|other|other|PENDING|00:00|1|(Priority)|/tmp/other\n"
                ),
                "project_filter": "static",
                "user": "yangz",
            },
            1,
        )
        assert queue["status"] == "ok"
        assert [job["job_id"] for job in queue["jobs"]] == ["123"]

        nodes = call_mcp_tool(
            process,
            "remote_node_status",
            {"fixture_stdout": "node01|idle|64|0/0/64|idle\nnode02|alloc|64|64/0/0|busy\n"},
            2,
        )
        assert nodes["status"] == "ok"
        assert nodes["nodes"][0]["node"] == "node01"
        assert nodes["nodes"][0]["state"] == "idle"

        detail = call_mcp_tool(
            process,
            "remote_job_detail",
            {
                "job_ids": ["123"],
                "fixture_stdout": (
                    "JobId=123 JobName=static-h2 UserId=yangz(1000) "
                    "JobState=RUNNING WorkDir=/home/gengzi/yzw/projects/static-h2\n"
                    "   RunTime=00:02:00 NumNodes=1\n"
                ),
            },
            3,
        )
        assert detail["status"] == "ok"
        assert detail["jobs"][0]["JobId"] == "123"
        assert detail["jobs"][0]["JobState"] == "RUNNING"

        tree = call_mcp_tool(
            process,
            "remote_project_tree",
            {
                "backend": "local",
                "project_root": str(tmp_path / "campaign"),
                "max_depth": 2,
                "max_entries": 20,
            },
            4,
        )
        assert tree["status"] == "ok"
        assert any(entry["path"].endswith("static-h2") for entry in tree["entries"])

        progress = call_mcp_tool(
            process,
            "remote_vasp_progress",
            {"backend": "local", "workdirs": [str(workdir)], "lines": 5},
            5,
        )
        assert progress["status"] == "ok"
        assert progress["tasks"][0]["files"]["OUTCAR"]["exists"] is True
        assert "TOTEN" in progress["tasks"][0]["outcar_tail"]

        missing = tmp_path / "campaign" / "missing-task"
        progress = call_mcp_tool(
            process,
            "remote_vasp_progress",
            {"backend": "local", "workdirs": [str(workdir), str(missing)], "lines": 5},
            6,
        )
        assert [task["workdir"] for task in progress["tasks"]] == [str(workdir), str(missing)]
        assert progress["tasks"][1]["status"] == "missing"
        assert progress["tasks"][1]["error"]["failure_class"] == "workdir_missing"
    finally:
        process.kill()


def test_remote_cluster_queue_filters_gaussian_campaign_and_nodes_are_deduped() -> None:
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        queue = call_mcp_tool(
            process,
            "remote_slurm_queue",
            {
                "fixture_stdout": (
                    "40752|52cores2|ni_zn_alpha|gengzi|RUNNING|00:02|1|cn7|"
                    "/home/gengzi/yzw/gaussian/projects/ni_zn/alpha/attempt_0001/run\n"
                    "40753|64cores|vasp-job|gengzi|RUNNING|00:02|1|cn8|"
                    "/home/gengzi/zzh/3-AgCu/site/static\n"
                    "40754|52cores2|other|gengzi|PENDING|00:00|1|(Priority)|"
                    "/home/gengzi/yzw/gaussian/projects/other\n"
                ),
                "engine": "gaussian",
                "project_filter": "/home/gengzi/yzw/gaussian/projects/ni_zn",
                "job_name_prefix": "ni_zn",
                "user": "gengzi",
            },
            1,
        )

        assert [job["job_id"] for job in queue["jobs"]] == ["40752"]
        assert queue["filters"]["engine"] == "gaussian"
        assert queue["filters"]["job_name_prefix"] == "ni_zn"

        nodes = call_mcp_tool(
            process,
            "remote_node_status",
            {
                "fixture_stdout": (
                    "cn7|idle|52|0/52/0/52|52cores2\n"
                    "cn7|idle|52|0/52/0/52|debug\n"
                    "master|mix|104|1/0/103/104|login\n"
                    "cn10|idle|104|0/104/0/104|104cores\n"
                ),
                "dedupe": True,
                "full_node_only": True,
            },
            2,
        )

        assert [node["node"] for node in nodes["nodes"]] == ["cn7", "cn10"]
        assert nodes["nodes"][0]["partitions"] == ["52cores2", "debug"]
        assert nodes["nodes"][0]["eligible_for_full_node_submit"] is True
        assert nodes["groups"]["52"][0]["node"] == "cn7"
        assert nodes["groups"]["104"][0]["node"] == "cn10"
    finally:
        process.kill()


def test_remote_slurm_queue_exposes_empty_and_mismatch_diagnostics() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_cluster = importlib.import_module("servers.remote_cluster")

    empty = remote_cluster.remote_slurm_queue({"fixture_stdout": ""})
    assert empty["status"] == "no_jobs"
    assert empty["query"]["raw_match_count"] == 0
    assert empty["query"]["parsed_job_count"] == 0

    malformed = remote_cluster.remote_slurm_queue({"fixture_stdout": "not-a-squeue-row"})
    assert malformed["status"] == "parse_empty"
    assert malformed["query"]["parse_failure_count"] == 1

    mixed = remote_cluster.remote_slurm_queue(
        {
            "fixture_stdout": (
                "40752|52cores2|vasp-job|gengzi|RUNNING|00:02|1|cn7|/home/gengzi/yzw/run\n"
                "not-a-squeue-row\n"
            )
        }
    )
    assert mixed["status"] == "parse_warning"
    assert mixed["query"]["parsed_job_count"] == 1
    assert mixed["query"]["parse_failure_count"] == 1
    assert mixed["parse_failures"]

    mismatch = remote_cluster.remote_slurm_queue(
        {
            "fixture_stdout": "",
            "scheduler_match_count": 1,
        }
    )
    assert mismatch["status"] == "scheduler_mismatch"
    assert mismatch["query"]["scheduler_match_count"] == 1


def test_remote_slurm_queue_applies_user_filter_on_remote_command(
    monkeypatch: Any,
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_cluster = importlib.import_module("servers.remote_cluster")
    calls: list[str] = []

    def fake_remote_text_or_fixture(
        arguments: dict[str, Any],
        remote_command: str,
        *,
        tool_id: str,
        side_effect_level: str,
        preserve_stdout: bool = False,
    ) -> tuple[str, dict[str, Any]]:
        del arguments, tool_id, side_effect_level, preserve_stdout
        calls.append(remote_command)
        return "", {"status": "completed"}

    monkeypatch.setattr(remote_cluster, "remote_text_or_fixture", fake_remote_text_or_fixture)
    payload = remote_cluster.remote_slurm_queue({"target": "zwyang", "user": "yangz"})

    assert payload["status"] == "no_jobs"
    assert payload["query"]["raw_match_count"] == 0
    assert calls == ["squeue -u 'yangz' -h -o '%i|%P|%j|%u|%T|%M|%D|%R|%Z'"]


def test_remote_slurm_queue_rejects_invalid_user_before_transport(monkeypatch: Any) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_cluster = importlib.import_module("servers.remote_cluster")
    calls: list[str] = []
    monkeypatch.setattr(
        remote_cluster,
        "remote_text_or_fixture",
        lambda *_args, **_kwargs: calls.append("called"),
    )

    payload = remote_cluster.remote_slurm_queue({"user": "yangz; cat /etc/passwd"})

    assert payload["status"] == "BLOCK"
    assert payload["failure_class"] == "slurm_user_filter_invalid"
    assert calls == []


@pytest.mark.parametrize("backend", ["typo", "REMOTE", ""])
def test_remote_backend_resolvers_fail_closed_without_remote_calls(
    monkeypatch: Any, backend: str
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_cluster = importlib.import_module("servers.remote_cluster")
    calls: list[str] = []
    monkeypatch.setattr(
        remote_cluster,
        "remote_text_or_fixture",
        lambda *_args, **_kwargs: calls.append("remote") or ("", {"status": "completed"}),
    )

    tree = remote_cluster.remote_project_tree({"backend": backend, "project_root": "/tmp/project"})
    progress = remote_cluster.remote_vasp_progress({"backend": backend, "workdirs": ["/tmp/run"]})

    assert tree["status"] == progress["status"] == "BLOCK"
    assert tree["failure_class"] == progress["failure_class"] == "backend_invalid"
    assert calls == []


def test_remote_cluster_backend_schema_is_enum_and_router_handler_fails_closed() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    specs = {spec.name: spec for spec in chem_mcp_server.remote_cluster_tools()}
    for name in ("remote_project_tree", "remote_vasp_progress", "remote_task_materialize_dirs"):
        assert specs[name].input_schema["properties"]["backend"]["enum"] == ["local", "remote"]
    payload = specs["remote_project_tree"].handler(
        {"backend": "typo", "project_root": "/tmp/project"}
    )
    assert payload["status"] == "BLOCK"
    assert payload["failure_class"] == "backend_invalid"
    assert payload["side_effects_executed"] is False


def test_remote_node_status_classifies_empty_malformed_filtered_warning_and_errors(
    monkeypatch: Any,
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_cluster = importlib.import_module("servers.remote_cluster")

    empty = remote_cluster.remote_node_status({"fixture_stdout": ""})
    malformed = remote_cluster.remote_node_status({"fixture_stdout": "MALFORMED"})
    mixed = remote_cluster.remote_node_status(
        {"fixture_stdout": "cn1|idle|52|0/52/0/52|none\nMALFORMED\n"}
    )
    filtered = remote_cluster.remote_node_status(
        {"fixture_stdout": "cn1|idle|52|0/52/0/52|none\n", "nodes": ["cn9"]}
    )
    warning = remote_cluster.remote_node_status(
        {"fixture_stdout": "cn1|idle|52|0/52/0/52|none\nWarning: cached scheduler data\n"}
    )

    assert empty["status"] == "parse_empty"
    assert empty["stage"] == "parse"
    assert malformed["status"] == "format_error"
    assert malformed["parse_status"] == "invalid"
    assert mixed["status"] == "parse_warning"
    assert mixed["query"]["parsed_node_count"] == 1
    assert filtered["status"] == "no_nodes"
    assert filtered["stage"] == "filter"
    assert warning["status"] == "warning"
    assert all(
        item["can_promote_to_success"] is False
        for item in (empty, malformed, mixed, filtered, warning)
    )

    def failed_execution(*_args: Any, **_kwargs: Any) -> tuple[str, dict[str, Any]]:
        return "", {"status": "failed", "failure_class": "timeout", "exit_code": None}

    monkeypatch.setattr(remote_cluster, "remote_text_or_fixture", failed_execution)
    transport_error = remote_cluster.remote_node_status({"fixture_stdout": ""})
    assert transport_error["status"] == "remote_unreachable"
    assert transport_error["execution_status"] == "transport_error"
    assert transport_error["stage"] == "execution"


@pytest.mark.parametrize("tool_id", ["sinfo", "squeue"])
@pytest.mark.parametrize("second_status", ["completed", "failed"])
def test_scheduler_read_retries_one_transient_ssh_close(monkeypatch, tool_id, second_status):
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_cluster = importlib.import_module("servers.remote_cluster")
    closed = {
        "status": "failed",
        "exit_code": 255,
        "stdout": "",
        "stderr": "Connection closed by 192.0.2.1 port 22",
    }
    next_receipt = (
        {"status": "completed", "stdout": "scheduler rows"}
        if (second_status == "completed")
        else closed
    )
    calls = []

    def run(**kwargs):
        calls.append(kwargs)
        return closed if len(calls) == 1 else next_receipt

    monkeypatch.setattr(remote_cluster, "run_remote_process", run)
    stdout, receipt = remote_cluster.remote_text_or_fixture(
        {"target": "yzw-cluster"},
        tool_id,
        tool_id=tool_id,
        side_effect_level="P3_remote_probe",
    )
    assert calls == [calls[0], calls[0]]
    assert receipt["status"] == second_status
    assert receipt["retried_after_ssh_disconnect"] is True
    assert stdout == next_receipt["stdout"]


def test_remote_node_status_marks_slurm_idle_all_cpus_free_as_full_node_eligible() -> None:
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_node_status",
            {
                "fixture_stdout": (
                    "cn2|idle|52|0/52/0/52|none\n"
                    "cn7|idle|52|0/52/0/52|none\n"
                    "cn8|idle|64|0/64/0/64|none\n"
                    "cn9|idle|64|0/64/0/64|none\n"
                    "cn10|idle|104|0/104/0/104|none\n"
                    "cn11|alloc|104|104/0/0/104|104cores\n"
                ),
                "nodes": ["cn2", "cn7", "cn8", "cn9", "cn10", "cn11"],
                "dedupe": True,
                "full_node_only": True,
            },
            1,
        )

        assert [node["node"] for node in payload["nodes"]] == [
            "cn2",
            "cn7",
            "cn8",
            "cn9",
            "cn10",
        ]
        assert all(node["eligible_for_full_node_submit"] is True for node in payload["nodes"])
        assert all(node["eligible_reason"] == "idle_all_cpus_free" for node in payload["nodes"])
        assert payload["nodes"][0]["node_class"] == 52
        assert payload["nodes"][0]["eligible_partitions"]
        assert payload["nodes"][0]["eligible_partitions"] != ["none"]
        assert payload["nodes"][-1]["node_class"] == 104
        assert payload["nodes"][-1]["eligible_partitions"] == ["104cores"]
        assert "52" in payload["groups"]
        assert "64" in payload["groups"]
        assert "104" in payload["groups"]
    finally:
        process.kill()


def test_remote_node_status_requires_exact_slurm_idle_cpu_tuple() -> None:
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_node_status",
            {
                "fixture_stdout": (
                    "cn2|idle|52|0/52/0/52|52cores1\ncn7|idle|52|0/0/52/52|52cores2\n"
                ),
                "dedupe": True,
                "full_node_only": False,
            },
            1,
        )

        by_node = {node["node"]: node for node in payload["nodes"]}
        assert by_node["cn2"]["eligible_for_full_node_submit"] is True
        assert by_node["cn2"]["eligible_reason"] == "idle_all_cpus_free"
        assert by_node["cn7"]["eligible_for_full_node_submit"] is False
        assert by_node["cn7"]["eligible_reason"] == "cpu_state_not_fully_free"
    finally:
        process.kill()


def test_remote_node_status_expands_compressed_sinfo_nodelists_before_filtering() -> None:
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_node_status",
            {
                "fixture_stdout": "cn[5-6,8-11]|idle|64|0/64/0/64|64cores\n",
                "nodes": ["cn5", "cn6", "cn8", "cn9", "cn10", "cn11"],
                "dedupe": True,
                "full_node_only": True,
            },
            1,
        )

        assert [node["node"] for node in payload["nodes"]] == [
            "cn5",
            "cn6",
            "cn8",
            "cn9",
            "cn10",
            "cn11",
        ]
        assert all(node["eligible_for_full_node_submit"] is True for node in payload["nodes"])
    finally:
        process.kill()


def test_remote_node_status_uses_partition_topology_for_eligible_partitions() -> None:
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_node_status",
            {
                "fixture_stdout": (
                    "master|idle|52|0/52/0/52|none\n"
                    "cn2|idle|52|0/52/0/52|none\n"
                    "cn7|idle|52|0/52/0/52|none\n"
                ),
                "fixture_partition_stdout": (
                    "PartitionName=52cores1 Nodes=master,cn1 State=UP\n"
                    "PartitionName=52cores2 Nodes=cn[2,7] State=UP\n"
                ),
                "nodes": ["master", "cn2", "cn7"],
                "dedupe": True,
            },
            1,
        )

        by_name = {node["node"]: node for node in payload["nodes"]}
        assert by_name["master"]["eligible_partitions"] == ["52cores1"]
        assert by_name["cn2"]["eligible_partitions"] == ["52cores2"]
        assert by_name["cn7"]["eligible_partitions"] == ["52cores2"]
    finally:
        process.kill()


def test_remote_job_detail_falls_back_to_sacct_and_allows_partial_success() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from servers import remote_cluster

    commands: list[str] = []

    def fake_remote_text_or_fixture(
        arguments: dict[str, Any],
        remote_command: str,
        *,
        tool_id: str,
        side_effect_level: str,
        preserve_stdout: bool = False,
    ) -> tuple[str, dict[str, Any]]:
        del arguments, side_effect_level, preserve_stdout
        commands.append(remote_command)
        if "scontrol" in remote_command and "40761" in remote_command:
            return ("", {"status": "failed", "tool_id": tool_id, "stderr": "Invalid job id"})
        if "scontrol" in remote_command:
            return (
                "JobId=40764 JobName=ni_zn JobState=RUNNING WorkDir=/remote/run "
                "StdOut=/remote/run/slurm.out StdErr=/remote/run/slurm.err\n",
                {"status": "completed", "tool_id": tool_id},
            )
        if "sacct" in remote_command:
            return (
                "JobID|JobName|State|ExitCode|NodeList|WorkDir\n"
                "40761|ni_zn_done|COMPLETED|0:0|cn7|/remote/done\n",
                {"status": "completed", "tool_id": tool_id},
            )
        raise AssertionError(remote_command)

    original = remote_cluster.remote_text_or_fixture
    remote_cluster.remote_text_or_fixture = fake_remote_text_or_fixture
    try:
        payload = remote_cluster.remote_job_detail(
            {"target": "default", "job_ids": ["40761", "40764"], "include_sacct": True}
        )
    finally:
        remote_cluster.remote_text_or_fixture = original

    assert payload["status"] == "partial_ok"
    assert payload["found_job_ids"] == ["40761", "40764"]
    assert payload["missing_job_ids"] == []
    assert payload["failed_by_job"]["40761"]["primary"]["status"] == "failed"
    assert payload["failed_by_job"]["40761"]["fallback"]["status"] == "completed"
    assert any("sacct" in command for command in commands)
    assert not any("SubmitLine" in command for command in commands)
    assert {job["JobId"] for job in payload["jobs"]} == {"40761", "40764"}
    completed = next(job for job in payload["jobs"] if job["JobId"] == "40761")
    assert completed["JobState"] == "COMPLETED"
    assert completed["WorkDir"] == "/remote/done"
    running = next(job for job in payload["jobs"] if job["JobId"] == "40764")
    assert running["stdout_path"] == "/remote/run/slurm.out"
    assert running["stderr_path"] == "/remote/run/slurm.err"


def test_remote_job_detail_reports_missing_jobs_without_batch_failure() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from servers import remote_cluster

    def fake_remote_text_or_fixture(
        arguments: dict[str, Any],
        remote_command: str,
        *,
        tool_id: str,
        side_effect_level: str,
        preserve_stdout: bool = False,
    ) -> tuple[str, dict[str, Any]]:
        del arguments, remote_command, side_effect_level, preserve_stdout
        return ("", {"status": "failed", "tool_id": tool_id, "stderr": "Invalid job id"})

    original = remote_cluster.remote_text_or_fixture
    remote_cluster.remote_text_or_fixture = fake_remote_text_or_fixture
    try:
        payload = remote_cluster.remote_job_detail(
            {"target": "default", "job_ids": ["40948", "40955"], "include_sacct": False}
        )
    finally:
        remote_cluster.remote_text_or_fixture = original

    assert payload["status"] == "partial_ok"
    assert payload["jobs"] == []
    assert payload["found_job_ids"] == []
    assert payload["missing_job_ids"] == ["40948", "40955"]
    assert set(payload["failed_by_job"]) == {"40948", "40955"}
    assert payload["execution"]["status"] == "partial_ok"


def monitor_snapshot_frame(
    *,
    source: str,
    key: str = "",
    status: str = "observed",
    payload: str = "",
    failure_class: str = "",
    started_at: str = "2026-07-20T06:00:00Z",
    completed_at: str = "2026-07-20T06:00:01Z",
) -> str:
    payload_size = len(payload.encode("utf-8"))
    fields = [
        "__CHEM_MONITOR_FRAME__",
        "v1",
        source,
        key.encode("utf-8").hex(),
        status,
        started_at.encode("utf-8").hex(),
        completed_at.encode("utf-8").hex(),
        failure_class.encode("utf-8").hex(),
        str(payload_size),
    ]
    return "|".join(fields) + "\n" + payload + "\n"


def monitor_snapshot_frame_bytes(
    *,
    source: str,
    key: str = "",
    payload: bytes = b"",
) -> bytes:
    fields = [
        "__CHEM_MONITOR_FRAME__",
        "v1",
        source,
        key.encode("utf-8").hex(),
        "observed",
        b"2026-07-20T06:00:00Z".hex(),
        b"2026-07-20T06:00:01Z".hex(),
        "",
        str(len(payload)),
    ]
    return "|".join(fields).encode("ascii") + b"\n" + payload + b"\n"


def monitor_parser_file_frame(
    *,
    source: str,
    requested_path: str,
    resolved_path: str,
    payload: str,
    full_size_bytes: int | None = None,
    truncated: bool = False,
    status: str = "observed",
) -> str:
    key = "|".join(
        [
            "v1",
            requested_path.encode("utf-8").hex(),
            resolved_path.encode("utf-8").hex(),
            str(full_size_bytes if full_size_bytes is not None else len(payload.encode("utf-8"))),
            "1" if truncated else "0",
        ]
    )
    return monitor_snapshot_frame(
        source=source,
        key=key,
        status=status,
        payload=payload + "__CHEM_MONITOR_FILE_END__" if status == "observed" else "",
    )


def test_remote_vasp_monitor_frame_decoder_keeps_marker_like_payload_opaque() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_cluster = importlib.import_module("servers.remote_cluster")

    marker_like_log = "before\n__CHEM_MONITOR_FRAME__|v1|queue||observed|||0\nafter"
    stdout = "".join(
        [
            monitor_snapshot_frame(
                source="queue",
                payload="41544|52cores|vasp-neb|gengzi|RUNNING|01:00|1|cn5|/remote/run",
            ),
            monitor_snapshot_frame(
                source="log",
                key="/remote/run:vasp.err",
                payload=marker_like_log,
            ),
        ]
    )

    frames = remote_cluster.parse_remote_vasp_monitor_frames(stdout)

    assert [frame["source"] for frame in frames] == ["queue", "log"]
    assert frames[1]["key"] == "/remote/run:vasp.err"
    assert frames[1]["payload"] == marker_like_log


def test_remote_vasp_monitor_snapshot_uses_raw_bytes_for_frame_offsets(
    monkeypatch: Any,
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_cluster = importlib.import_module("servers.remote_cluster")
    workdir = "/home/gengzi/yzw/vasp/projects/utf8-tail"
    raw_stdout = b"".join(
        [
            monitor_snapshot_frame_bytes(
                source="log",
                key=f"{workdir}/vasp.err",
                payload=b"\x95\x8cKMP: Warning #42: runtime setting ignored",
            ),
            monitor_snapshot_frame_bytes(
                source="queue",
                payload=(f"41544|52cores|vasp-neb|gengzi|RUNNING|01:00|1|cn5|{workdir}").encode(),
            ),
        ]
    )
    calls: list[dict[str, Any]] = []

    def fake_snapshot_process(**kwargs: Any) -> dict[str, Any]:
        calls.append(kwargs)
        return {
            "status": "completed",
            "stdout": raw_stdout.decode("utf-8", errors="replace"),
            "_stdout_bytes": raw_stdout,
            "stderr": "",
            "client_workdir": str(ROOT),
            "stdout_truncated": False,
            "stderr_truncated": False,
        }

    monkeypatch.setattr(remote_cluster, "run_remote_snapshot_process", fake_snapshot_process)

    payload = remote_cluster.remote_vasp_monitor_snapshot({"target": "default"})

    assert calls[0]["preserve_stdout_bytes"] is True
    assert payload["queue"]["jobs"][0]["job_id"] == "41544"
    assert "\ufffd" in payload["logs"][0]["tail"]
    assert all(source["source_id"] != "monitor_frame_decoder" for source in payload["sources"])


def test_remote_vasp_monitor_snapshot_keeps_observed_frames_when_batch_fails(
    monkeypatch: Any,
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_cluster = importlib.import_module("servers.remote_cluster")
    workdir = "/home/gengzi/yzw/vasp/projects/partial-batch"
    raw_stdout = monitor_snapshot_frame(
        source="queue",
        payload=(f"41544|52cores|vasp-neb|gengzi|RUNNING|01:00|1|cn5|{workdir}"),
    ).encode("utf-8")

    def failed_snapshot_process(**_kwargs: Any) -> dict[str, Any]:
        return {
            "status": "failed",
            "stdout": raw_stdout.decode("utf-8"),
            "_stdout_bytes": raw_stdout,
            "stderr": "sacct unavailable",
            "client_workdir": str(ROOT),
            "stdout_truncated": False,
            "stderr_truncated": False,
        }

    monkeypatch.setattr(remote_cluster, "run_remote_snapshot_process", failed_snapshot_process)

    payload = remote_cluster.remote_vasp_monitor_snapshot(
        {"job_ids": ["41544"], "workdirs": [workdir]}
    )

    assert payload["status"] == "partial"
    assert payload["transport_receipt"]["status"] == "partial"
    assert payload["queue"]["jobs"][0]["job_id"] == "41544"
    queue_source = next(source for source in payload["sources"] if source["source_id"] == "queue")
    assert queue_source["status"] == "observed"
    transport_source = next(
        source for source in payload["sources"] if source["source_id"] == "monitor_transport"
    )
    assert transport_source["status"] == "failed"
    assert transport_source["error"]["failure_class"] == "remote_monitor_transport_failed"
    assert any(
        source["status"] == "failed"
        and source["error"]["failure_class"] == "monitor_source_missing"
        for source in payload["sources"]
    )


def test_remote_vasp_monitor_snapshot_projects_malformed_nodes_as_partial() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_cluster = importlib.import_module("servers.remote_cluster")
    queue = monitor_snapshot_frame(
        source="queue",
        payload="41544|52cores|vasp-neb|gengzi|RUNNING|01:00|1|cn5|/remote/run",
    )
    malformed_nodes = monitor_snapshot_frame(
        source="nodes",
        payload="cn5|idle|52|malformed-cpu-state|",
    )

    payload = remote_cluster.remote_vasp_monitor_snapshot(
        {"fixture_stdout": queue + malformed_nodes}
    )

    assert payload["status"] == "partial"
    assert payload["queue"]["jobs"][0]["job_id"] == "41544"
    nodes = next(source for source in payload["sources"] if source["source_id"] == "nodes")
    assert nodes["status"] == "failed"
    assert nodes["error"]["failure_class"] == "monitor_nodes_projection_failed"


def test_remote_vasp_monitor_snapshot_filters_queue_by_project_prefix() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_cluster = importlib.import_module("servers.remote_cluster")
    project_root = "/home/gengzi/yzw/zzh/3-AgCu"
    queue = monitor_snapshot_frame(
        source="queue",
        payload="\n".join(
            [
                f"41544|52cores|vasp-neb|gengzi|RUNNING|01:00|1|cn5|{project_root}/run-a",
                "41545|52cores|vasp-neb|gengzi|PENDING|00:00|1|(Priority)|"
                "/home/gengzi/wrq/other/run",
                f"41544|52cores|vasp-neb|gengzi|RUNNING|01:00|1|cn5|{project_root}/run-a",
            ]
        ),
    )

    payload = remote_cluster.remote_vasp_monitor_snapshot(
        {
            "queue_workdir_prefix": project_root,
            "fixture_stdout": queue,
        }
    )

    assert [job["job_id"] for job in payload["queue"]["jobs"]] == ["41544"]
    assert payload["queue"]["query"] == {
        "raw_match_count": 2,
        "parsed_job_count": 2,
        "filtered_job_count": 1,
        "parse_failure_count": 0,
        "workdir_prefix": project_root,
    }


def test_remote_vasp_monitor_frame_decoder_rejects_truncated_payload() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_cluster = importlib.import_module("servers.remote_cluster")

    malformed = "__CHEM_MONITOR_FRAME__|v1|queue||observed||||20\nshort\n"

    with pytest.raises(ValueError, match="monitor frame"):
        remote_cluster.parse_remote_vasp_monitor_frames(malformed)


def test_remote_vasp_monitor_snapshot_reports_malformed_frame_and_keeps_closed_sources() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_cluster = importlib.import_module("servers.remote_cluster")
    valid_queue = monitor_snapshot_frame(
        source="queue",
        payload=(
            "41544|52cores|vasp-neb|gengzi|RUNNING|01:00|1|cn5|/home/gengzi/yzw/vasp/projects/run"
        ),
    )
    malformed = "__CHEM_MONITOR_FRAME__|v1|nodes||observed||||20\nshort\n"

    payload = remote_cluster.remote_vasp_monitor_snapshot(
        {"fixture_stdout": valid_queue + malformed}
    )

    assert payload["status"] == "partial"
    assert payload["queue"]["jobs"][0]["job_id"] == "41544"
    decoder = next(
        source for source in payload["sources"] if source["source_id"] == "monitor_frame_decoder"
    )
    assert decoder["status"] == "failed"
    assert decoder["error"]["failure_class"] == "monitor_frame_protocol_error"


def monitor_snapshot_fixture(
    *,
    workdir: str,
    scontrol_status: str = "observed",
    scontrol_failure_class: str = "",
    progress_path_status: str = "observed",
    include_missing_optional_log: bool = False,
    progress_tail: str | None = None,
    latest_outcar_loop: str | None = None,
    log_tail: str | None = None,
    scontrol_time_limit: str | None = None,
    scontrol_run_time: str | None = None,
    progress_resolved_workdir: str | None = None,
) -> str:
    vasp_err = workdir + "/vasp.err"
    progress_rows = [
        vasp_progress_meta_frame(
            requested=workdir,
            status=progress_path_status,
            resolved=(progress_resolved_workdir or workdir)
            if progress_path_status == "observed"
            else None,
            failure_class="workdir_missing" if progress_path_status == "missing" else "",
        )
    ]
    if progress_path_status == "observed":
        progress_rows.extend(
            [
                vasp_progress_file_frame(
                    name="OUTCAR",
                    status="observed",
                    size=200,
                    resolved=(progress_resolved_workdir or workdir) + "/OUTCAR",
                ),
                vasp_progress_file_frame(
                    name="OSZICAR",
                    status="observed",
                    size=100,
                    resolved=(progress_resolved_workdir or workdir) + "/OSZICAR",
                ),
                vasp_progress_file_frame(
                    name="vasp.err",
                    status="observed",
                    size=80,
                    resolved=(progress_resolved_workdir or workdir) + "/vasp.err",
                ),
                "__CHEM_TAIL__|OUTCAR",
                progress_tail
                or "reached required accuracy - stopping structural energy minimisation",
                "__CHEM_ENDTAIL__",
            ]
        )
    if latest_outcar_loop:
        progress_rows.append(f"__CHEM_LATEST_LOOP__|{latest_outcar_loop}")
    progress = "\n".join(progress_rows)
    scontrol_timing = " ".join(
        f"{name}={value}"
        for name, value in (
            ("TimeLimit", scontrol_time_limit),
            ("RunTime", scontrol_run_time),
        )
        if value is not None
    )
    scontrol_payload = (
        "JobId=41544 JobName=vasp-neb JobState=RUNNING WorkDir="
        f"{workdir} StdOut={workdir}/slurm.out StdErr={workdir}/slurm.err {scontrol_timing}"
        if scontrol_status == "observed"
        else "Invalid job id specified"
    )
    frames = [
        monitor_snapshot_frame(
            source="queue",
            payload=(f"41544|52cores1|vasp-neb|gengzi|RUNNING|01:00|1|cn5|{workdir}"),
        ),
        monitor_snapshot_frame(
            source="nodes",
            payload=("cn5|idle|52|0/52/0/52|52cores1\ncn5|idle|52|0/52/0/52|52cores2"),
        ),
        monitor_snapshot_frame(
            source="partitions",
            payload=(
                "PartitionName=52cores1 Nodes=cn5 State=UP\n"
                "PartitionName=52cores2 Nodes=cn5 State=UP"
            ),
        ),
        monitor_snapshot_frame(
            source="scontrol",
            key="41544",
            status=scontrol_status,
            payload=scontrol_payload,
            failure_class=scontrol_failure_class,
        ),
        monitor_snapshot_frame(
            source="sacct",
            key="41544",
            payload=(
                "JobID|JobName|State|ExitCode|NodeList|WorkDir\n"
                f"41544|vasp-neb|RUNNING|0:0|cn5|{workdir}"
            ),
        ),
        monitor_snapshot_frame(
            source="progress",
            key=workdir,
            payload=progress,
        ),
        monitor_snapshot_frame(
            source="log",
            key=vasp_err,
            payload=log_tail
            or (
                "OMP: Warning #181: OMP_STACKSIZE environment variable ignored\n"
                "OMP: Warning #181: OMP_STACKSIZE environment variable ignored\n"
                "OMP: Warning #181: OMP_STACKSIZE environment variable ignored\n"
                "ZBRENT: fatal error in bracketing"
            ),
        ),
        monitor_snapshot_frame(
            source="images",
            key=workdir,
            payload="00\n01\n02\n05",
        ),
    ]
    if include_missing_optional_log:
        frames.append(
            monitor_snapshot_frame(
                source="log",
                key=workdir + "/neb.dat",
                status="missing",
            )
        )
    return "".join(frames)


def test_remote_vasp_monitor_snapshot_decodes_one_complete_fixture_batch() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_cluster = importlib.import_module("servers.remote_cluster")
    workdir = "/home/gengzi/yzw/vasp/projects/neb-run"

    payload = remote_cluster.remote_vasp_monitor_snapshot(
        {
            "target": "default",
            "job_ids": ["41544"],
            "workdirs": [workdir],
            "lines": 80,
            "fixture_stdout": monitor_snapshot_fixture(workdir=workdir),
        }
    )

    assert payload["contract_version"] == "chem_compute_core.monitor_snapshot.v1"
    assert payload["status"] == "completed"
    assert payload["transport_receipt"]["status"] == "completed"
    assert payload["transport_receipt"]["observed_at"] == payload["observed_at"]
    assert payload["queue"]["jobs"][0]["job_id"] == "41544"
    assert "failed_by_job" not in payload
    assert payload["jobs"]["lookup_by_job"]["41544"]["JobId"] == "41544"
    assert payload["jobs"]["accounting_by_job"]["41544"]["JobState"] == "RUNNING"
    node = payload["nodes"][0]
    assert node["physical_node_id"] == "cn5"
    assert node["partitions"] == ["52cores1", "52cores2"]
    assert node["allocated_cpus"] == 0
    assert node["idle_cpus"] == 52
    assert node["other_cpus"] == 0
    assert node["total_cpus"] == 52
    assert node["is_full_node_idle"] is True
    assert payload["progress"][0]["workdir"] == workdir
    assert payload["logs"][0]["tail"].endswith("ZBRENT: fatal error in bracketing")
    assert payload["warning_classes"] == [
        {
            "warning_class": "OMP_STACKSIZE_OVERRIDDEN",
            "count": 3,
            "samples": ["OMP: Warning #181: OMP_STACKSIZE environment variable ignored"],
            "source_refs": [f"log:{workdir}/vasp.err"],
            "fatal": False,
        }
    ]
    assert payload["fatal_markers"][0]["marker"] == "zbrent_fatal_error"
    assert [image["image_id"] for image in payload["images"]] == ["00", "01", "02", "05"]
    assert [image["role"] for image in payload["images"]] == [
        "initial",
        "internal",
        "internal",
        "final",
    ]
    assert payload["can_promote_to_success"] is False


def test_remote_vasp_monitor_snapshot_reports_walltime_budget_risk() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_cluster = importlib.import_module("servers.remote_cluster")
    workdir = "/home/gengzi/yzw/vasp/projects/slow-run"

    payload = remote_cluster.remote_vasp_monitor_snapshot(
        {
            "target": "default",
            "job_ids": ["41544"],
            "workdirs": [workdir],
            "fixture_stdout": monitor_snapshot_fixture(
                workdir=workdir,
                progress_tail="DAV: 2",
                latest_outcar_loop="LOOP:  cpu time 8.0: real time 8.0",
                scontrol_time_limit="00:10:00",
                scontrol_run_time="00:09:00",
            ),
        }
    )

    warning = next(
        item
        for item in payload["warning_classes"]
        if item["warning_class"] == "WALLTIME_BUDGET_RISK"
    )
    assert warning["count"] == 1
    assert warning["samples"][0].startswith("[vasp.loop-walltime-budget@1.0.0]")
    assert "80.0s required" in warning["samples"][0]
    assert "60s remain" in warning["samples"][0]
    assert warning["source_refs"] == [
        "scontrol:41544",
        f"progress:{workdir}:latest_outcar_loop",
    ]
    assert payload["progress"][0]["outcar_tail"] == "DAV: 2"


def test_remote_vasp_monitor_snapshot_does_not_infer_risk_without_finite_time() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_cluster = importlib.import_module("servers.remote_cluster")
    workdir = "/home/gengzi/yzw/vasp/projects/slow-run"

    payload = remote_cluster.remote_vasp_monitor_snapshot(
        {
            "target": "default",
            "job_ids": ["41544"],
            "workdirs": [workdir],
            "fixture_stdout": monitor_snapshot_fixture(
                workdir=workdir,
                progress_tail="LOOP:  cpu time 8.0: real time 8.0",
                scontrol_time_limit="UNLIMITED",
                scontrol_run_time="00:09:00",
            ),
        }
    )

    assert not any(
        item["warning_class"] == "WALLTIME_BUDGET_RISK" for item in payload["warning_classes"]
    )


def test_remote_vasp_monitor_snapshot_does_not_misattribute_nested_output_to_job() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_cluster = importlib.import_module("servers.remote_cluster")
    workdir = "/home/gengzi/yzw/zzh/project/batch"

    payload = remote_cluster.remote_vasp_monitor_snapshot(
        {
            "target": "default",
            "job_ids": ["41544"],
            "workdirs": [workdir],
            "fixture_stdout": monitor_snapshot_fixture(
                workdir=workdir,
                progress_tail="LOOP: cpu time 8.0: real time 8.0",
                scontrol_time_limit="00:10:00",
                scontrol_run_time="00:09:00",
                progress_resolved_workdir=workdir + "/static/b-HNO3",
            ),
        }
    )

    assert not any(
        item["warning_class"] == "WALLTIME_BUDGET_RISK" for item in payload["warning_classes"]
    )


def test_remote_vasp_monitor_snapshot_attaches_opt_in_parser_files_to_images() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_cluster = importlib.import_module("servers.remote_cluster")
    workdir = "/home/gengzi/yzw/vasp/projects/example/neb"
    fixture = monitor_snapshot_fixture(workdir=workdir)
    fixture += monitor_parser_file_frame(
        source="parser_file",
        requested_path=f"{workdir}/INCAR",
        resolved_path=f"{workdir}/INCAR",
        payload="IMAGES = 2\nLCLIMB = .TRUE.\n",
    )
    fixture += monitor_parser_file_frame(
        source="image_file",
        requested_path=f"{workdir}/01/POSCAR",
        resolved_path=f"{workdir}/01/POSCAR",
        payload="image structure\n",
    )
    fixture += monitor_parser_file_frame(
        source="image_file",
        requested_path=f"{workdir}/01/OUTCAR",
        resolved_path=f"{workdir}/01/OUTCAR",
        payload="last bounded OUTCAR tail\n",
        full_size_bytes=500_000,
        truncated=True,
    )
    fixture += monitor_parser_file_frame(
        source="image_file",
        requested_path=f"{workdir}/99/OUTCAR",
        resolved_path=f"{workdir}/99/OUTCAR",
        payload="orphan parser frame\n",
    )

    payload = remote_cluster.remote_vasp_monitor_snapshot(
        {
            "target": "yzw-cluster",
            "workdirs": [workdir],
            "include_parser_files": True,
            "fixture_stdout": fixture,
        }
    )

    parser_log = next(item for item in payload["logs"] if item["logical_name"] == "INCAR")
    assert parser_log["source_ref"] == f"parser_file:{workdir}/INCAR"
    assert parser_log["path_observation"]["requested_path"] == f"{workdir}/INCAR"
    assert parser_log["path_observation"]["resolved_path"] == f"{workdir}/INCAR"
    image = next(item for item in payload["images"] if item["image_id"] == "01")
    image_logs = {item["logical_name"]: item for item in image["logs"]}
    assert set(image_logs) == {"OUTCAR", "POSCAR"}
    assert image_logs["OUTCAR"]["truncated"] is True
    assert image_logs["OUTCAR"]["path_observation"]["byte_size"] == 500_000
    assert any(
        item["requested_path"] == f"{workdir}/01/OUTCAR"
        for item in payload["transport_receipt"]["observations"]
    )
    assert any(
        item["requested_path"] == f"{workdir}/99/OUTCAR"
        for item in payload["transport_receipt"]["observations"]
    )


def test_background_science_snapshot_reads_only_stable_bounded_poscar_pair():
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_monitor = importlib.import_module("servers.remote_monitor_snapshot")
    workdir = "/home/gengzi/yzw/vasp/projects/example/relax"
    command = remote_monitor.build_remote_vasp_monitor_snapshot_script(
        ["41544"],
        [workdir],
        80,
        include_structure_files=True,
    )

    assert "POSCAR:65536" in command
    assert "CONTCAR:65536" in command
    assert "stat -c" in command and "%s:%y" in command
    assert 'head -c "$2"' in command
    assert '"$before" = "$after"' in command
    assert 'tail -c "$2"' not in command


def test_remote_vasp_monitor_snapshot_keeps_failed_parser_path_audit_evidence() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_monitor = importlib.import_module("servers.remote_monitor_snapshot")
    workdir = "/home/gengzi/yzw/vasp/projects/example/neb"
    failed = remote_monitor._path(
        f"{workdir}/01/OUTCAR",
        "OUTCAR",
        resolved_path=f"{workdir}/01/POTCAR",
        status=remote_monitor.TransportPathStatus.FAILED,
    )
    failed_without_resolved_path = remote_monitor._path(
        f"{workdir}/01/OSZICAR",
        "OSZICAR",
        status=remote_monitor.TransportPathStatus.FAILED,
    )
    missing = remote_monitor._path(
        f"{workdir}/01/POSCAR",
        "POSCAR",
        resolved_path=f"{workdir}/01/POSCAR",
        status=remote_monitor.TransportPathStatus.MISSING,
    )

    assert failed.status == remote_monitor.TransportPathStatus.FAILED
    assert failed.resolved_path == f"{workdir}/01/POTCAR"
    assert failed.error and failed.error.message == "monitor path observation failed"
    assert failed_without_resolved_path.resolved_path is None
    assert missing.resolved_path is None


def test_remote_vasp_monitor_snapshot_rejects_ambiguous_parser_file_metadata() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_cluster = importlib.import_module("servers.remote_cluster")
    malformed = monitor_snapshot_frame(
        source="image_file",
        key="not-a-parser-file-key",
        payload="OUTCAR tail",
    )

    payload = remote_cluster.remote_vasp_monitor_snapshot(
        {"target": "yzw-cluster", "fixture_stdout": malformed}
    )

    assert payload["status"] == "failed"
    assert any(
        source["error"] and source["error"]["failure_class"] == "monitor_frame_protocol_error"
        for source in payload["sources"]
    )


def test_remote_vasp_monitor_snapshot_keeps_partial_sources_and_sacct_fallback() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_cluster = importlib.import_module("servers.remote_cluster")
    workdir = "/home/gengzi/yzw/vasp/projects/neb-run"

    payload = remote_cluster.remote_vasp_monitor_snapshot(
        {
            "target": "default",
            "job_ids": ["41544"],
            "workdirs": [workdir],
            "fixture_stdout": monitor_snapshot_fixture(
                workdir=workdir,
                scontrol_status="failed",
                scontrol_failure_class="scheduler_job_not_found",
            ),
        }
    )

    assert payload["status"] == "partial"
    assert payload["queue"]["jobs"][0]["job_id"] == "41544"
    assert payload["jobs"]["lookup_by_job"]["41544"]["detail_source"] == "sacct"
    assert payload["jobs"]["errors_by_job"] == {}
    failed = next(
        source for source in payload["sources"] if source["source_id"] == "scontrol:41544"
    )
    assert failed["status"] == "failed"
    assert failed["error"]["failure_class"] == "scheduler_job_not_found"
    assert payload["progress"][0]["workdir"] == workdir


def test_remote_vasp_monitor_snapshot_accepts_exact_accounting_after_scontrol_eviction() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_cluster = importlib.import_module("servers.remote_cluster")
    workdir = "/home/gengzi/yzw/vasp/projects/neb-run"
    payload = remote_cluster.remote_vasp_monitor_snapshot({
        "target": "default", "job_ids": ["41544"], "workdirs": [workdir],
        "fixture_stdout": monitor_snapshot_fixture(workdir=workdir, scontrol_status="missing"),
    })
    assert payload["jobs"]["lookup_by_job"]["41544"]["detail_source"] == "sacct"
    assert payload["jobs"]["errors_by_job"] == {}
    source = next(item for item in payload["sources"] if item["source_id"] == "scontrol:41544")
    assert source["status"] == "missing"
    assert source["required"] is False
    assert "resolved_by_exact_sacct" in source["limitations"]
    assert payload["status"] == "completed"


def test_remote_vasp_monitor_snapshot_reports_optional_missing_log_without_degrading() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_cluster = importlib.import_module("servers.remote_cluster")
    workdir = "/home/gengzi/yzw/vasp/projects/neb-run"

    payload = remote_cluster.remote_vasp_monitor_snapshot(
        {
            "target": "default",
            "job_ids": ["41544"],
            "workdirs": [workdir],
            "fixture_stdout": monitor_snapshot_fixture(
                workdir=workdir,
                include_missing_optional_log=True,
            ),
        }
    )

    assert payload["status"] == "completed"
    missing = next(log for log in payload["logs"] if log["logical_name"] == "neb.dat")
    assert missing["path_observation"]["status"] == "missing"
    assert missing["path_observation"]["exists"] is False
    assert missing["path_observation"]["missing_policy"] == "report"


def test_remote_vasp_monitor_snapshot_marks_missing_required_workdir_partial() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_cluster = importlib.import_module("servers.remote_cluster")
    workdir = "/home/gengzi/yzw/vasp/projects/missing-neb-run"

    payload = remote_cluster.remote_vasp_monitor_snapshot(
        {
            "target": "default",
            "job_ids": ["41544"],
            "workdirs": [workdir],
            "fixture_stdout": monitor_snapshot_fixture(
                workdir=workdir,
                progress_path_status="missing",
            ),
        }
    )

    assert payload["status"] == "partial"
    observation = next(
        item
        for item in payload["transport_receipt"]["observations"]
        if item["logical_name"] == "vasp_workdir"
    )
    assert observation["requested_path"] == workdir
    assert observation["resolved_path"] is None
    assert observation["status"] == "missing"
    assert observation["exists"] is False
    assert observation["missing_policy"] == "required"


def test_remote_vasp_monitor_snapshot_bounds_long_log_and_progress_payloads() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_cluster = importlib.import_module("servers.remote_cluster")
    workdir = "/home/gengzi/yzw/vasp/projects/long-line-neb"
    long_line = "界" * 200_000

    payload = remote_cluster.remote_vasp_monitor_snapshot(
        {
            "target": "default",
            "job_ids": ["41544"],
            "workdirs": [workdir],
            "fixture_stdout": monitor_snapshot_fixture(
                workdir=workdir,
                progress_tail=long_line,
                log_tail=long_line,
            ),
        }
    )

    assert payload["status"] == "completed"
    assert payload["logs"][0]["truncated"] is True
    assert len(payload["logs"][0]["tail"].encode("utf-8")) <= 256 * 1024
    assert payload["progress"][0]["outcar_tail_truncated"] is True
    assert (
        len(json.dumps(payload["progress"][0], separators=(",", ":")).encode("utf-8")) <= 256 * 1024
    )


def test_remote_vasp_monitor_snapshot_classifies_repeated_runtime_markers() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_cluster = importlib.import_module("servers.remote_cluster")
    workdir = "/home/gengzi/yzw/vasp/projects/runtime-markers"
    omp_warning = "OMP: Warning #181: OMP_STACKSIZE environment variable ignored"
    kmp_warning = "KMP: Warning #42: runtime setting ignored"
    brmix_fatal = "BRMIX: very serious problems"

    payload = remote_cluster.remote_vasp_monitor_snapshot(
        {
            "target": "default",
            "job_ids": ["41544"],
            "workdirs": [workdir],
            "fixture_stdout": monitor_snapshot_fixture(
                workdir=workdir,
                log_tail="\n".join(
                    [
                        omp_warning,
                        omp_warning,
                        kmp_warning,
                        kmp_warning,
                        brmix_fatal,
                        brmix_fatal,
                    ]
                ),
            ),
        }
    )

    warnings = {item["warning_class"]: item for item in payload["warning_classes"]}
    assert warnings["OMP_STACKSIZE_OVERRIDDEN"]["count"] == 2
    assert warnings["OMP_STACKSIZE_OVERRIDDEN"]["samples"] == [omp_warning]
    assert warnings["KMP_RUNTIME_WARNING"]["count"] == 2
    assert warnings["KMP_RUNTIME_WARNING"]["samples"] == [kmp_warning]
    assert all(len(item["samples"]) <= 3 for item in warnings.values())

    fatals = {item["marker"]: item for item in payload["fatal_markers"]}
    assert fatals["brmix_serious"]["count"] == 2
    assert fatals["brmix_serious"]["samples"] == [brmix_fatal]
    assert all(len(item["samples"]) <= 3 for item in fatals.values())


def test_remote_vasp_monitor_reuses_custodian_fatal_signatures_read_only() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_cluster = importlib.import_module("servers.remote_cluster")
    workdir = "/home/gengzi/yzw/vasp/projects/custodian-signatures"
    samples = [
        "Tetrahedron method fails",
        "LAPACK: Routine ZPOTRF failed",
        "ERROR in subspace rotation PDSYEVX",
        "ERROR EDDIAG: Call to routine ZHEEV failed",
    ]

    payload = remote_cluster.remote_vasp_monitor_snapshot(
        {
            "target": "default",
            "job_ids": ["41544"],
            "workdirs": [workdir],
            "fixture_stdout": monitor_snapshot_fixture(
                workdir=workdir,
                log_tail="\n".join(samples),
            ),
        }
    )

    fatals = {item["marker"]: item for item in payload["fatal_markers"]}
    assert {
        "custodian_tet",
        "custodian_zpotrf",
        "custodian_pssyevx",
        "custodian_eddiag",
    } <= fatals.keys()
    assert fatals["custodian_tet"]["samples"] == [samples[0]]
    assert fatals["custodian_zpotrf"]["samples"] == [samples[1]]
    assert fatals["custodian_pssyevx"]["samples"] == [samples[2]]
    assert fatals["custodian_eddiag"]["samples"] == [samples[3]]
    assert payload["can_promote_to_success"] is False


def test_remote_vasp_monitor_snapshot_uses_one_guarded_bounded_remote_batch(
    monkeypatch: Any,
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_cluster = importlib.import_module("servers.remote_cluster")
    workdir = "/home/gengzi/yzw/vasp/projects/neb-run"
    calls: list[dict[str, Any]] = []

    def fake_snapshot_process(**kwargs: Any) -> dict[str, Any]:
        calls.append(kwargs)
        return {
            "status": "completed",
            "stdout": monitor_snapshot_fixture(workdir=workdir),
            "stderr": "",
            "client_workdir": str(ROOT),
            "stdout_truncated": False,
            "stderr_truncated": False,
        }

    monkeypatch.setattr(remote_cluster, "run_remote_snapshot_process", fake_snapshot_process)

    payload = remote_cluster.remote_vasp_monitor_snapshot(
        {
            "target": "default",
            "job_ids": ["41544"],
            "workdirs": [workdir],
            "lines": 80,
            "include_parser_files": True,
        }
    )

    assert len(calls) == 1
    command = calls[0]["remote_command"]
    for required in (
        "squeue -h -o",
        "sinfo -h -N -o",
        "scontrol show partition -o",
        "scontrol show job",
        "sacct -j",
        "readlink -f",
        "tail -n 80",
        "tail -c 65536",
        'tail -c "$2"',
        "OUTCAR:262144",
        "parser_file",
        "image_file",
        "runbook.md",
        "neb.dat",
        "remote_neb_image_limit_exceeded",
        "remote_vasp_parser_file_symlink_rejected",
        '-L "$candidate_file"',
        "__CHEM_MONITOR_FRAME__",
    ):
        assert required in command
    for forbidden in (
        "mktemp",
        "tee ",
        "mkdir ",
        "rm -",
        "cp ",
        "scp ",
        "POTCAR",
        "WAVECAR",
        "CHGCAR",
    ):
        assert forbidden not in command
    assert payload["transport_receipt"]["execution_location"] == "remote_target"
    assert payload["transport_receipt"]["transport"] == "ssh_command"


def test_remote_vasp_monitor_snapshot_defaults_to_short_log_tail(monkeypatch: Any) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_cluster = importlib.import_module("servers.remote_cluster")
    workdir = "/home/gengzi/yzw/vasp/projects/neb-run"
    calls: list[dict[str, Any]] = []

    def fake_snapshot_process(**kwargs: Any) -> dict[str, Any]:
        calls.append(kwargs)
        return {
            "status": "completed",
            "stdout": "",
            "stderr": "",
            "client_workdir": str(ROOT),
            "stdout_truncated": False,
            "stderr_truncated": False,
        }

    monkeypatch.setattr(remote_cluster, "run_remote_snapshot_process", fake_snapshot_process)

    remote_cluster.remote_vasp_monitor_snapshot({"workdirs": [workdir]})

    assert len(calls) == 1
    assert "tail -n 32" in calls[0]["remote_command"]


def test_remote_vasp_monitor_snapshot_splits_long_command_batches(
    monkeypatch: Any,
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_cluster = importlib.import_module("servers.remote_cluster")
    calls: list[dict[str, Any]] = []
    workdirs = [f"/home/gengzi/yzw/vasp/projects/{'x' * 400}/run-{index}" for index in range(16)]

    def fake_snapshot_process(**kwargs: Any) -> dict[str, Any]:
        calls.append(kwargs)
        index = len(calls)
        frame = monitor_snapshot_frame(
            source="queue",
            payload=f"{index}|52cores|test|yzw|RUNNING|00:01|1|cn5|{workdirs[0]}",
        )
        if index == 1:
            frame += "__CHEM_MONITOR_FRAME__|v1|nodes||observed||||20\nshort\n"
        return {
            "status": "completed",
            "_stdout_bytes": frame.encode(),
            "stderr": "",
            "client_workdir": str(ROOT),
            "stdout_truncated": False,
            "stderr_truncated": False,
        }

    monkeypatch.setattr(remote_cluster, "run_remote_snapshot_process", fake_snapshot_process)

    payload = remote_cluster.remote_vasp_monitor_snapshot(
        {
            "target": "default",
            "remote_root": "/home/gengzi/yzw/vasp",
            "workdirs": workdirs,
        }
    )

    assert len(calls) > 1
    assert payload["status"] == "partial"
    assert [job["job_id"] for job in payload["queue"]["jobs"]] == [
        str(index) for index in range(1, len(calls) + 1)
    ]
    assert [
        source["source_id"]
        for source in payload["sources"]
        if (source.get("error") or {}).get("failure_class") == "monitor_frame_protocol_error"
    ] == ["monitor_frame_decoder:1"]
    assert payload["transport_receipt"]["status"] == "completed"


def test_remote_vasp_monitor_snapshot_keeps_valid_workdirs_when_one_is_outside_root(
    monkeypatch: Any,
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_cluster = importlib.import_module("servers.remote_cluster")
    good_workdir = "/safe/project/good"
    blocked_workdir = "/etc/passwd"
    calls: list[dict[str, Any]] = []
    fixture = monitor_snapshot_fixture(workdir=good_workdir)
    for filename, content in (
        ("INCAR", "ENCUT=400\n"),
        ("POSCAR", "good POSCAR\n"),
        ("CONTCAR", "good CONTCAR\n"),
    ):
        fixture += monitor_parser_file_frame(
            source="parser_file",
            requested_path=f"{good_workdir}/{filename}",
            resolved_path=f"{good_workdir}/{filename}",
            payload=content,
        )

    def fake_snapshot_process(**kwargs: Any) -> dict[str, Any]:
        calls.append(kwargs)
        return {
            "status": "completed",
            "stdout": fixture,
            "stderr": "",
            "client_workdir": str(ROOT),
            "stdout_truncated": False,
            "stderr_truncated": False,
        }

    monkeypatch.setattr(remote_cluster, "run_remote_snapshot_process", fake_snapshot_process)

    payload = remote_cluster.remote_vasp_monitor_snapshot(
        {
            "target": "default",
            "remote_root": "/safe/project",
            "job_ids": ["41544"],
            "workdirs": [good_workdir, blocked_workdir],
            "include_parser_files": True,
            "include_structure_files": True,
        }
    )

    assert len(calls) == 1
    assert good_workdir in calls[0]["remote_command"]
    assert blocked_workdir not in calls[0]["remote_command"]
    assert payload["status"] == "partial"
    assert payload["transport_receipt"]["status"] == "completed"
    assert [job["job_id"] for job in payload["queue"]["jobs"]] == ["41544"]
    observation = next(
        item
        for item in payload["transport_receipt"]["observations"]
        if item["requested_path"] == blocked_workdir
    )
    assert observation["status"] == "failed"
    assert observation["error"]["failure_class"] == "remote_path_outside_configured_root"
    parser_guard = next(
        item
        for item in payload["sources"]
        if item["source_id"] == f"parser_guard:{blocked_workdir}"
    )
    assert parser_guard["status"] == "failed"
    assert parser_guard["error"]["failure_class"] == "remote_path_outside_configured_root"
    good_structure_paths = {
        item["path_observation"]["requested_path"]
        for item in payload["logs"]
        if item["source_ref"].startswith("parser_file:")
    }
    assert {f"{good_workdir}/POSCAR", f"{good_workdir}/CONTCAR"}.issubset(good_structure_paths)


def test_remote_cluster_publishes_strict_vasp_monitor_snapshot_contract() -> None:
    process = start_mcp_server("remote-cluster")
    workdir = "/home/gengzi/yzw/vasp/projects/neb-run"
    try:
        initialize_mcp(process)
        listed = mcp_request(
            process,
            {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
        )
        tool = next(
            item
            for item in listed["result"]["tools"]
            if item["name"] == "remote_vasp_monitor_snapshot"
        )

        assert tool["inputSchema"]["additionalProperties"] is False
        assert set(tool["inputSchema"]["properties"]) == {
            "target",
            "job_ids",
            "workdirs",
            "lines",
            "timeout_seconds",
            "fixture_stdout",
            "remote_root",
            "queue_workdir_prefix",
            "include_parser_files",
            "include_structure_files",
            "include_convergence_evidence",
            "walltime_minimum_loops",
        }
        assert tool["inputSchema"]["properties"]["job_ids"]["uniqueItems"] is True
        assert tool["inputSchema"]["properties"]["job_ids"]["items"]["minLength"] == 1
        assert tool["inputSchema"]["properties"]["job_ids"]["maxItems"] == 64
        assert tool["inputSchema"]["properties"]["workdirs"]["uniqueItems"] is True
        assert tool["inputSchema"]["properties"]["workdirs"]["items"]["minLength"] == 1
        assert tool["inputSchema"]["properties"]["workdirs"]["maxItems"] == 32
        assert tool["inputSchema"]["properties"]["lines"]["default"] == 32
        assert tool["outputSchema"]["properties"]["contract_version"]["default"] == (
            "chem_compute_core.monitor_snapshot.v1"
        )
        assert tool["annotations"]["readOnlyHint"] is True
        assert tool["annotations"]["destructiveHint"] is False
        assert tool["examples"][0]["target"] == "yzw-cluster"

        payload = call_mcp_tool(
            process,
            "remote_vasp_monitor_snapshot",
            {
                "target": "yzw-cluster",
                "job_ids": ["41544"],
                "workdirs": [workdir],
                "fixture_stdout": monitor_snapshot_fixture(workdir=workdir),
            },
            2,
        )
        assert payload["status"] == "completed"
        assert payload["transport_receipt"]["execution_location"] == "fixture"
    finally:
        process.kill()


def test_remote_vasp_monitor_snapshot_reads_parser_files_for_each_workdir() -> None:
    process = start_mcp_server("remote-cluster")
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_monitor = importlib.import_module("servers.remote_monitor_snapshot")
    workdirs = [f"/home/gengzi/yzw/vasp/projects/run-{index}" for index in range(7)]
    job_ids = [str(42332 + index) for index in range(7)]
    queue = monitor_snapshot_frame(
        source="queue",
        payload="\n".join(
            f"{job_id}|52cores1|vasp-neb|gengzi|RUNNING|01:00|1|cn5|{workdir}"
            for job_id, workdir in zip(job_ids, workdirs, strict=True)
        ),
    )
    fixture = queue + "".join(
        "".join(
            [
                monitor_parser_file_frame(
                    source="parser_file",
                    requested_path=f"{workdir}/INCAR",
                    resolved_path=f"{workdir}/INCAR",
                    payload=f"SYSTEM = run-{index}\n",
                ),
                monitor_parser_file_frame(
                    source="parser_file",
                    requested_path=f"{workdir}/POSCAR",
                    resolved_path=f"{workdir}/POSCAR",
                    payload=f"POSCAR run-{index}\n",
                ),
                monitor_parser_file_frame(
                    source="parser_file",
                    requested_path=f"{workdir}/CONTCAR",
                    resolved_path=f"{workdir}/CONTCAR",
                    payload=f"CONTCAR run-{index}\n",
                    status="missing" if index == 6 else "observed",
                ),
            ]
        )
        for index, workdir in enumerate(workdirs)
    )
    batches = remote_monitor._monitor_request_batches(
        [], workdirs, 32, include_parser_files=True, include_structure_files=True
    )

    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_vasp_monitor_snapshot",
            {
                "job_ids": job_ids,
                "workdirs": workdirs,
                "include_parser_files": True,
                "include_structure_files": True,
                "fixture_stdout": fixture,
            },
            2,
        )
    finally:
        process.kill()

    assert payload["status"] == "partial"
    assert payload["transport_receipt"]["status"] == "completed"
    assert [job["job_id"] for job in payload["queue"]["jobs"]] == job_ids
    assert len(batches) == 7
    assert all(len(batch_workdirs) == 1 for _, batch_workdirs in batches)
    assert not any(source["source_id"] == "parser_guard:scope" for source in payload["sources"])
    parser_logs = {
        item["path_observation"]["requested_path"]: item
        for item in payload["logs"]
        if item["source_ref"].startswith("parser_file:")
    }
    assert len(parser_logs) == 21
    assert all(
        parser_logs[f"{workdir}/INCAR"]["path_observation"]["status"] == "observed"
        for workdir in workdirs
    )
    assert all(
        parser_logs[f"{workdir}/POSCAR"]["path_observation"]["status"] == "observed"
        for workdir in workdirs
    )
    assert all(
        parser_logs[f"{workdir}/CONTCAR"]["path_observation"]["status"] == "observed"
        for workdir in workdirs[:-1]
    )
    assert parser_logs[f"{workdirs[-1]}/CONTCAR"]["path_observation"]["status"] == "missing"


def test_remote_vasp_monitor_snapshot_marks_parser_image_limit_partial() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_cluster = importlib.import_module("servers.remote_cluster")
    workdir = "/home/gengzi/yzw/vasp/projects/neb-run"
    fixture = monitor_snapshot_fixture(workdir=workdir) + monitor_snapshot_frame(
        source="parser_guard",
        key=workdir,
        status="failed",
        failure_class="remote_neb_image_limit_exceeded",
    )

    payload = remote_cluster.remote_vasp_monitor_snapshot(
        {
            "workdirs": [workdir],
            "include_parser_files": True,
            "fixture_stdout": fixture,
        }
    )

    assert payload["status"] == "partial"
    protocol_source = next(
        source for source in payload["sources"] if source["source_id"] == f"parser_guard:{workdir}"
    )
    assert protocol_source["error"]["failure_class"] == "remote_neb_image_limit_exceeded"


def test_remote_vasp_monitor_snapshot_preserves_observed_sources_when_others_are_missing() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_cluster = importlib.import_module("servers.remote_cluster")

    payload = remote_cluster.remote_vasp_monitor_snapshot(
        {
            "fixture_stdout": monitor_snapshot_frame(
                source="queue",
                payload="41544|52cores1|vasp-neb|gengzi|RUNNING|01:00|1|cn5|/remote/run",
            )
        }
    )

    assert payload["status"] == "partial"
    assert payload["queue"]["jobs"][0]["job_id"] == "41544"
    missing_sources = {
        source["source_id"]: source["error"]["failure_class"]
        for source in payload["sources"]
        if source["status"] == "failed"
    }
    assert missing_sources == {
        "nodes": "monitor_source_missing",
        "partitions": "monitor_source_missing",
    }


def test_remote_vasp_monitor_snapshot_empty_fixture_is_partial_with_missing_sources() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_cluster = importlib.import_module("servers.remote_cluster")

    payload = remote_cluster.remote_vasp_monitor_snapshot({"fixture_stdout": ""})

    assert payload["status"] == "partial"
    assert payload["queue"]["jobs"] == []
    assert payload["sources"]
    assert all(source["status"] == "failed" for source in payload["sources"])
    assert all(
        source["error"]["failure_class"] == "monitor_source_missing"
        for source in payload["sources"]
    )


@pytest.mark.parametrize(
    "arguments",
    [
        {"job_ids": ["41544", "41544"], "fixture_stdout": ""},
        {"job_ids": [""], "fixture_stdout": ""},
        {
            "workdirs": ["/home/gengzi/yzw/run", "/home/gengzi/yzw/run"],
            "fixture_stdout": "",
        },
        {"workdirs": [""], "fixture_stdout": ""},
    ],
)
def test_remote_vasp_monitor_snapshot_rejects_empty_or_duplicate_targets(
    arguments: dict[str, Any],
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_cluster = importlib.import_module("servers.remote_cluster")

    with pytest.raises(ValueError, match=r"job_ids|workdirs"):
        remote_cluster.remote_vasp_monitor_snapshot(arguments)


@pytest.mark.parametrize(
    ("field", "values"),
    [
        ("job_ids", [str(index) for index in range(65)]),
        (
            "workdirs",
            [f"/home/gengzi/yzw/vasp/projects/run-{index}" for index in range(33)],
        ),
    ],
)
def test_remote_vasp_monitor_snapshot_rejects_oversized_target_sets_before_transport(
    monkeypatch: Any,
    field: str,
    values: list[str],
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_cluster = importlib.import_module("servers.remote_cluster")
    calls: list[str] = []
    monkeypatch.setattr(
        remote_cluster,
        "run_remote_snapshot_process",
        lambda **_kwargs: calls.append("called") or {},
    )

    with pytest.raises(ValueError, match=rf"{field}.*at most"):
        remote_cluster.remote_vasp_monitor_snapshot({field: values})

    assert calls == []


def test_remote_vasp_progress_parser_treats_tail_as_opaque_text() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_cluster = importlib.import_module("servers.remote_cluster")

    first = "/remote/task-a"
    second = "/remote/task-b"
    stdout = "\n".join(
        [
            f"__CHEM_TASK__|{first}",
            f"__CHEM_FILE__|{first}/OUTCAR|10",
            "__CHEM_LATEST_ITERATION__|Iteration 1(59)",
            "__CHEM_NELM__|NELM = 60",
            "__CHEM_TAIL__|OUTCAR",
            "__CHEM_TASK__|not-a-real-task-boundary",
            "__CHEM_FILE__|also tail text",
            "__CHEM_NELM__|NELM = 1",
            "__CHEM_ENDTAIL__",
            f"__CHEM_TASK__|{second}",
            f"__CHEM_FILE_META__|OUTCAR|observed|20|{(second + '/OUTCAR').encode().hex()}||1770000000",
        ]
    )

    tasks = remote_cluster.ensure_vasp_progress_task_coverage(
        [first, second],
        remote_cluster.parse_remote_vasp_progress(stdout),
    )

    assert [task["workdir"] for task in tasks] == [first, second]
    assert [task["status"] for task in tasks] == ["ok", "ok"]
    assert "__CHEM_TASK__|not-a-real-task-boundary" in tasks[0]["outcar_tail"]
    assert tasks[0]["latest_outcar_iteration"] == "Iteration 1(59)"
    assert tasks[0]["outcar_nelm"] == "NELM = 60"
    assert tasks[0]["files"]["OUTCAR"]["size"] == 10
    assert tasks[1]["files"]["OUTCAR"]["size"] == 20
    assert tasks[1]["files"]["OUTCAR"]["mtime_epoch_seconds"] == 1770000000


def test_local_vasp_progress_attaches_report_only_task_and_file_receipts(tmp_path: Path) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_cluster = importlib.import_module("servers.remote_cluster")

    workdir = tmp_path / "local-progress"
    workdir.mkdir()
    (workdir / "OUTCAR").write_text("tail\n", encoding="utf-8")

    payload = remote_cluster.remote_vasp_progress(
        {"backend": "local", "workdirs": [str(workdir)], "lines": 5}
    )

    task = payload["tasks"][0]
    assert task["execution_location"] == "local_process"
    assert task["transport"] == "local_filesystem"
    assert task["resolved_workdir"] == str(workdir.resolve())
    assert task["transport_receipt"]["status"] == "completed"
    workdir_observation = task["transport_receipt"]["observations"][0]
    assert workdir_observation["requested_path"] == str(workdir)
    assert workdir_observation["resolved_path"] == str(workdir.resolve())
    assert workdir_observation["missing_policy"] == "report"
    outcar = task["files"]["OUTCAR"]
    assert outcar["requested_path"] == str(workdir / "OUTCAR")
    assert outcar["resolved_path"] == str((workdir / "OUTCAR").resolve())
    assert outcar["transport_receipt"]["observations"][0]["status"] == "observed"
    oszicar = task["files"]["OSZICAR"]
    assert oszicar["exists"] is False
    assert oszicar["missing_policy"] == "report"
    assert oszicar["transport_receipt"]["status"] == "completed"
    assert oszicar["transport_receipt"]["observations"][0]["status"] == "missing"


def vasp_progress_meta_frame(
    *, requested: str, status: str, resolved: str | None, failure_class: str = ""
) -> str:
    requested_hex = requested.encode("utf-8").hex()
    resolved_hex = resolved.encode("utf-8").hex() if resolved else ""
    return f"__CHEM_TASK_META__|{requested_hex}|{status}|{resolved_hex}|{failure_class}"


def vasp_progress_file_frame(
    *, name: str, status: str, size: int | None, resolved: str | None, failure_class: str = ""
) -> str:
    resolved_hex = resolved.encode("utf-8").hex() if resolved else ""
    rendered_size = "" if size is None else str(size)
    return f"__CHEM_FILE_META__|{name}|{status}|{rendered_size}|{resolved_hex}|{failure_class}"


@pytest.mark.parametrize(
    ("fixture", "expected_location", "expected_transport"),
    [
        (True, "fixture", "fixture"),
        (False, "remote_target", "ssh_command"),
    ],
)
def test_remote_vasp_progress_attaches_posix_task_and_file_receipts(
    monkeypatch: Any,
    fixture: bool,
    expected_location: str,
    expected_transport: str,
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_cluster = importlib.import_module("servers.remote_cluster")

    requested = "/home/gengzi/yzw/vasp/projects/run"
    resolved = "/home/gengzi/yzw/vasp/projects/run"
    outcar = resolved + "/OUTCAR"
    stdout = "\n".join(
        [
            vasp_progress_meta_frame(requested=requested, status="observed", resolved=resolved),
            vasp_progress_file_frame(name="OUTCAR", status="observed", size=12, resolved=outcar),
            vasp_progress_file_frame(name="OSZICAR", status="missing", size=None, resolved=None),
            "__CHEM_TAIL__|OUTCAR",
            "__CHEM_TASK_META__|opaque-tail-content",
            "__CHEM_ENDTAIL__",
        ]
    )
    arguments: dict[str, Any] = {
        "backend": "remote",
        "target": "default",
        "workdirs": [requested],
    }
    captured: list[str] = []
    if fixture:
        arguments["fixture_stdout"] = stdout
    else:

        def fake_remote_text_or_fixture(
            _arguments: dict[str, Any],
            remote_command: str,
            *,
            tool_id: str,
            side_effect_level: str,
            preserve_stdout: bool = False,
        ) -> tuple[str, dict[str, Any]]:
            del tool_id, side_effect_level, preserve_stdout
            captured.append(remote_command)
            return stdout, {
                "status": "completed",
                "client_workdir": str(ROOT),
            }

        monkeypatch.setattr(remote_cluster, "remote_text_or_fixture", fake_remote_text_or_fixture)

    payload = remote_cluster.remote_vasp_progress(arguments)

    task = payload["tasks"][0]
    assert task["workdir"] == requested
    assert task["resolved_workdir"] == resolved
    assert "\\" not in task["resolved_workdir"]
    assert task["execution_location"] == expected_location
    assert task["transport"] == expected_transport
    assert task["target"] == "yzw-cluster"
    assert task["transport_receipt"]["observations"][0]["path_domain"] == "remote_posix"
    assert task["outcar_tail"] == "__CHEM_TASK_META__|opaque-tail-content"
    assert task["files"]["OUTCAR"]["resolved_path"] == outcar
    assert task["files"]["OUTCAR"]["transport_receipt"]["status"] == "completed"
    missing = task["files"]["OSZICAR"]
    assert missing["missing_policy"] == "report"
    assert missing["transport_receipt"]["observations"][0]["status"] == "missing"
    if captured:
        assert 'readlink -f -- "$requested"' in captured[0]
        assert "remote_path_root_escape" in captured[0]
        assert "__CHEM_TASK_META__" in captured[0]


def test_remote_vasp_progress_uses_caller_remote_root_for_policy_and_probe(
    monkeypatch: Any,
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_cluster = importlib.import_module("servers.remote_cluster")
    workdir = "/home/gengzi/yzw/zzh/project/run"
    captured: list[str] = []

    def fake_remote_text_or_fixture(
        _arguments: dict[str, Any],
        remote_command: str,
        *,
        tool_id: str,
        side_effect_level: str,
        preserve_stdout: bool = False,
    ) -> tuple[str, dict[str, Any]]:
        del tool_id, side_effect_level, preserve_stdout
        captured.append(remote_command)
        stdout = "\n".join(
            [
                f"__CHEM_TASK_META__|{workdir.encode().hex()}|missing||remote_workdir_missing",
            ]
        )
        return stdout, {"status": "completed", "client_workdir": str(ROOT)}

    monkeypatch.setattr(remote_cluster, "remote_text_or_fixture", fake_remote_text_or_fixture)
    payload = remote_cluster.remote_vasp_progress(
        {
            "backend": "remote",
            "target": "default",
            "remote_root": "/home/gengzi/yzw",
            "workdirs": [workdir],
        }
    )

    assert payload["status"] == "ok"
    assert payload["tasks"][0]["status"] == "missing"
    assert captured
    assert "readlink -f --" in captured[0]
    assert "/home/gengzi/yzw" in captured[0]


def test_remote_vasp_progress_resolves_target_project_root_without_call_override(
    monkeypatch: Any,
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_shared

    remote_cluster = importlib.import_module("servers.remote_cluster")
    target = "cluster-b"
    remote_root = "/home/worker/project-b"
    workdir = f"{remote_root}/vasp/run"
    captured: list[str] = []
    monkeypatch.setenv("CHEM_REMOTE_PROJECT_ROOTS", json.dumps({target: remote_root}))
    monkeypatch.setattr(chem_mcp_shared, "REMOTE_TARGET_ALIASES", {target: target})
    monkeypatch.setattr(remote_cluster, "REMOTE_PROJECT_ROOT", "")

    def fake_remote_text_or_fixture(
        _arguments: dict[str, Any],
        remote_command: str,
        *,
        tool_id: str,
        side_effect_level: str,
        preserve_stdout: bool = False,
    ) -> tuple[str, dict[str, Any]]:
        del tool_id, side_effect_level, preserve_stdout
        captured.append(remote_command)
        return (
            vasp_progress_meta_frame(
                requested=workdir,
                status="missing",
                resolved=None,
                failure_class="remote_workdir_missing",
            ),
            {"status": "completed", "client_workdir": str(ROOT)},
        )

    monkeypatch.setattr(remote_cluster, "remote_text_or_fixture", fake_remote_text_or_fixture)
    payload = remote_cluster.remote_vasp_progress({"target": target, "workdirs": [workdir]})

    assert payload["status"] == "ok"
    assert payload["tasks"][0]["status"] == "missing"
    assert captured
    assert remote_root in captured[0]


def test_remote_vasp_monitor_snapshot_passes_remote_root_to_progress_probe(
    monkeypatch: Any,
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_cluster = importlib.import_module("servers.remote_cluster")
    workdir = "/home/gengzi/yzw/zzh/project/run"
    calls: list[str] = []

    def fake_snapshot_process(**kwargs: Any) -> dict[str, Any]:
        calls.append(str(kwargs["remote_command"]))
        return {
            "status": "completed",
            "stdout": "",
            "stderr": "",
            "client_workdir": str(ROOT),
            "stdout_truncated": False,
            "stderr_truncated": False,
        }

    monkeypatch.setattr(remote_cluster, "run_remote_snapshot_process", fake_snapshot_process)
    payload = remote_cluster.remote_vasp_monitor_snapshot(
        {
            "target": "default",
            "remote_root": "/home/gengzi/yzw",
            "workdirs": [workdir],
        }
    )

    assert payload["status"] == "partial"
    assert calls
    assert "readlink -f --" in calls[0]
    assert "/home/gengzi/yzw" in calls[0]


def test_remote_vasp_progress_marks_unexecuted_batch_members_failed(
    monkeypatch: Any,
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_cluster = importlib.import_module("servers.remote_cluster")

    calls: list[str] = []
    monkeypatch.setattr(
        remote_cluster,
        "remote_text_or_fixture",
        lambda *_args, **_kwargs: calls.append("called") or ("", {"status": "completed"}),
    )
    valid = "/home/gengzi/yzw/vasp/projects/run"
    invalid = "/etc/passwd"

    payload = remote_cluster.remote_vasp_progress(
        {
            "backend": "remote",
            "target": "default",
            "workdirs": [valid, invalid],
        }
    )

    assert payload["status"] == "BLOCK"
    assert calls == []
    assert [task["status"] for task in payload["tasks"]] == ["failed", "failed"]
    assert payload["tasks"][0]["error"]["failure_class"] == "remote_progress_not_executed"
    assert payload["tasks"][1]["error"]["failure_class"] == "remote_path_outside_configured_root"
    for task in payload["tasks"]:
        observation = task["transport_receipt"]["observations"][0]
        assert observation["status"] == "failed"
        assert observation["exists"] is None


def test_remote_vasp_progress_preserves_full_structured_stdout() -> None:
    workdirs = [f"/remote/task-{index}" for index in range(4)]
    chunks = []
    for index, workdir in enumerate(workdirs):
        chunks.extend(
            [
                f"__CHEM_TASK__|{workdir}",
                f"__CHEM_FILE__|{workdir}/OUTCAR|{index + 1}",
                "__CHEM_TAIL__|OUTCAR",
                "x" * 7000,
                "__CHEM_ENDTAIL__",
            ]
        )
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        progress = call_mcp_tool(
            process,
            "remote_vasp_progress",
            {
                "backend": "remote",
                "target": "default",
                "workdirs": workdirs,
                "fixture_stdout": "\n".join(chunks),
            },
            1,
        )
    finally:
        process.kill()

    assert [task["workdir"] for task in progress["tasks"]] == workdirs
    assert [task["status"] for task in progress["tasks"]] == ["ok", "ok", "ok", "ok"]
    assert progress["tasks"][0]["files"]["OUTCAR"]["size"] == 1


def test_remote_vasp_progress_does_not_hide_missing_rows_as_success() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_cluster = importlib.import_module("servers.remote_cluster")
    present = "/home/gengzi/yzw/vasp/projects/present"
    absent = "/home/gengzi/yzw/vasp/projects/absent"
    payload = remote_cluster.remote_vasp_progress(
        {
            "backend": "remote",
            "workdirs": [present, absent],
            "fixture_stdout": "\n".join(
                [
                    f"__CHEM_TASK__|{present}",
                    f"__CHEM_FILE__|{present}/OUTCAR|1",
                ]
            ),
        }
    )
    assert payload["status"] == "parse_empty"
    assert payload["tasks"][1]["error"]["failure_class"] == "remote_progress_missing_row"


def test_remote_vasp_progress_surfaces_ambiguous_nested_scope() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_cluster = importlib.import_module("servers.remote_cluster")
    workdir = "/home/gengzi/yzw/vasp/projects/recovery"
    payload = remote_cluster.remote_vasp_progress(
        {
            "backend": "remote",
            "remote_root": "/home/gengzi/yzw/vasp",
            "workdirs": [workdir],
            "fixture_stdout": (
                f"__CHEM_TASK_META__|{workdir.encode().hex()}|failed||progress_scope_ambiguous\n"
                f"__CHEM_CANDIDATE__|{(workdir + '/relax').encode().hex()}\n"
            ),
        }
    )
    assert payload["status"] == "progress_scope_ambiguous"
    assert payload["tasks"][0]["candidate_workdirs"] == [workdir + "/relax"]


def test_remote_vasp_progress_fixture_does_not_require_ssh_target(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_cluster = importlib.import_module("servers.remote_cluster")
    monkeypatch.setattr(remote_cluster, "REMOTE_DEFAULT_TARGET", "")
    workdir = "/home/gengzi/yzw/vasp/projects/recovery"
    payload = remote_cluster.remote_vasp_progress(
        {
            "backend": "remote",
            "workdirs": [workdir],
            "fixture_stdout": "\n".join(
                [
                    f"__CHEM_TASK__|{workdir}",
                    f"__CHEM_FILE__|{workdir}/OUTCAR|1",
                ]
            ),
        }
    )
    assert payload["status"] == "ok"
    assert payload["target"] == "fixture"


def test_remote_vasp_monitor_fixture_does_not_require_ssh_target(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_monitor = importlib.import_module("servers.remote_monitor_snapshot")
    monkeypatch.setattr(
        remote_monitor,
        "normalize_remote_target",
        lambda _target: (_ for _ in ()).throw(
            ValueError("remote_target_not_configured: fixture test")
        ),
    )
    monkeypatch.setattr(remote_monitor, "REMOTE_PROJECT_ROOT", "/home/gengzi/yzw/vasp")
    payload = remote_monitor.remote_vasp_monitor_snapshot(
        {
            "job_ids": [],
            "workdirs": [],
            "fixture_stdout": "",
        }
    )
    assert payload["target"] == "fixture"
    assert payload["transport_receipt"]["execution_location"] == "fixture"


def test_remote_collect_vasp_artifacts_requires_authorization_before_remote_write(
    monkeypatch: Any, tmp_path: Path
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    remote_calls: list[dict[str, Any]] = []

    def fake_run_remote_process(**kwargs: Any) -> dict[str, Any]:
        remote_calls.append({"tool": kwargs["tool_id"], "command": kwargs["remote_command"]})
        return {"status": "completed", "stdout": "OUTCAR\n", "stderr": "", "exit_code": 0}

    def fake_remote_transfer_get(arguments: dict[str, Any]) -> dict[str, Any]:
        remote_calls.append(
            {"tool": "remote_transfer_get", "remote_path": arguments["remote_path"]}
        )
        return {"status": "completed", "local_path": arguments["local_path"]}

    monkeypatch.setattr(load_mcp_module("mcp_vasp_archive_collection"), "run_remote_process", fake_run_remote_process)
    monkeypatch.setattr(load_mcp_module("mcp_vasp_archive_collection"), "remote_transfer_get", fake_remote_transfer_get)

    local_dir = tmp_path / "collected"
    payload = chem_mcp_server.remote_collect_vasp_artifacts(
        {
            "backend": "remote",
            "target": "default",
            "remote_workdir": "/home/gengzi/yzw/vasp/projects/mcp_real_smoke/output",
            "local_dir": str(local_dir),
            "artifact_names": ["OUTCAR", "OSZICAR"],
        }
    )

    assert payload["status"] == "BLOCK"
    assert "authorization_ticket_required" in payload["blockers"]
    assert payload["authorization"]["status"] == "missing"
    assert remote_calls == []
    assert not local_dir.exists()
    assert payload["can_promote_to_success"] is False


def test_remote_collect_vasp_artifacts_blocks_command_outside_ticket_scope(
    monkeypatch: Any, tmp_path: Path
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    ticket_path = write_remote_scope_ticket(
        tmp_path / "auth-stage-only.yaml",
        allowed_commands=[
            "stage_vasp_input_bundle remote_workdir=/home/gengzi/yzw/vasp/projects/semantic-auth/allowed*"
        ],
        remote_scope="/home/gengzi/yzw/vasp/projects/semantic-auth/allowed",
    )
    remote_calls: list[dict[str, Any]] = []

    def fake_run_remote_process(**kwargs: Any) -> dict[str, Any]:
        remote_calls.append({"tool": kwargs["tool_id"], "command": kwargs["remote_command"]})
        return {"status": "completed", "stdout": "OUTCAR\n", "stderr": "", "exit_code": 0}

    def fake_remote_transfer_get(arguments: dict[str, Any]) -> dict[str, Any]:
        remote_calls.append(
            {"tool": "remote_transfer_get", "remote_path": arguments["remote_path"]}
        )
        return {"status": "completed", "local_path": arguments["local_path"]}

    monkeypatch.setattr(load_mcp_module("mcp_vasp_archive_collection"), "run_remote_process", fake_run_remote_process)
    monkeypatch.setattr(load_mcp_module("mcp_vasp_archive_collection"), "remote_transfer_get", fake_remote_transfer_get)

    local_dir = tmp_path / "collected"
    payload = chem_mcp_server.remote_collect_vasp_artifacts(
        {
            "backend": "remote",
            "target": "default",
            "remote_workdir": "/home/gengzi/yzw/vasp/projects/semantic-auth/allowed/run-1",
            "local_dir": str(local_dir),
            "artifact_names": ["OUTCAR", "OSZICAR"],
            "authorization_ticket_path": str(ticket_path),
        }
    )

    assert payload["status"] == "BLOCK"
    assert "authorization_command_not_allowed" in payload["blockers"]
    assert payload["authorization"]["status"] == "denied"
    assert remote_calls == []
    assert not local_dir.exists()
    assert payload["can_promote_to_success"] is False


def test_remote_cluster_and_transfer_required_tools_run_locally(
    tmp_path: Path, monkeypatch: Any
) -> None:
    monkeypatch.setenv("CHEM_COMPUTE_EXECUTION_MODE", "controlled")
    remote_dir = tmp_path / "remote"
    collect_dir = tmp_path / "collected"
    (remote_dir / "logs").mkdir(parents=True)
    (remote_dir / "logs" / "slurm.out").write_text("job done\n", encoding="utf-8")
    for name in ["OUTCAR", "OSZICAR", "CONTCAR", "vasprun.xml"]:
        (remote_dir / name).write_text(f"{name} fixture\n", encoding="utf-8")

    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        smoke = call_mcp_tool(
            process,
            "remote_submit_short_smoke_job",
            {
                "backend": "local",
                "workdir": str(remote_dir),
                "command": "hostname",
                "timeout_seconds": 30,
            },
            1,
        )
        assert smoke["status"] == "completed", json.dumps(smoke)
        assert smoke["stdout"].strip()

        tailed = call_mcp_tool(
            process,
            "remote_tail_scheduler_logs",
            {"backend": "local", "log_path": str(remote_dir / "logs" / "slurm.out"), "lines": 5},
            2,
        )
        assert tailed["status"] == "ok"
        assert tailed["lines"] == ["job done"]
    finally:
        process.kill()

    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        dry_run = call_mcp_tool(
            process,
            "remote_collect_vasp_artifacts",
            {
                "backend": "remote",
                "target": "default",
                "remote_workdir": "/home/gengzi/yzw/vasp/projects/task",
                "local_dir": str(collect_dir),
                "artifact_names": ["OUTCAR", "OSZICAR"],
                "dry_run": True,
            },
            1,
        )
        assert dry_run["status"] == "dry_run"
        assert dry_run["remote_archive_strategy"] == "mktemp_cleanup"
        assert dry_run["would_cleanup_remote_archive"] is True
        assert dry_run["would_write_workdir_archive"] is True
        assert dry_run["remote_archive_template"].startswith(
            "/home/gengzi/yzw/vasp/projects/task/.chem_compute_vasp_artifacts."
        )
        assert (
            "/home/gengzi/yzw/vasp/projects/task/chem_compute_artifacts.tgz"
            not in dry_run["pack_command_preview"]
        )
        assert "list_result" not in dry_run
    finally:
        process.kill()

    process = start_mcp_server("remote-transfer")
    try:
        initialize_mcp(process)
        collected = call_mcp_tool(
            process,
            "remote_collect_vasp_artifacts",
            {
                "backend": "local",
                "remote_workdir": str(remote_dir),
                "local_dir": str(collect_dir),
                "artifact_names": ["OUTCAR", "OSZICAR", "CONTCAR", "vasprun.xml"],
            },
            1,
        )
        assert collected["status"] == "ok", collected
        assert all(item["exists"] for item in collected["artifacts"])

        hashed = call_mcp_tool(
            process,
            "transfer_collect_task_artifacts_with_hash",
            {
                "backend": "local",
                "source_dir": str(remote_dir),
                "local_dir": str(tmp_path / "hashed"),
                "artifact_names": ["OUTCAR", "OSZICAR"],
                "manifest_path": str(tmp_path / "artifact_manifest.json"),
            },
            2,
        )
        assert hashed["status"] == "ok"
        assert Path(hashed["manifest_path"]).exists()
        assert len(hashed["artifacts"]) == 2
        assert all(len(item["sha256"]) == 64 for item in hashed["artifacts"])
    finally:
        process.kill()


def test_remote_transfer_gaussian_collects_nested_attempt_outputs_and_stages_prepared_inputs(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    monkeypatch.setenv("CHEM_COMPUTE_EXECUTION_MODE", "controlled")
    campaign = tmp_path / "gaussian_campaign" / "ni_zn_task"
    nested = campaign / "attempt_0001" / "node_resume_20260630" / "input"
    nested.mkdir(parents=True)
    for name, text in {
        "ni_zn_task.log": "Normal termination of Gaussian 16\n",
        "ni_zn_task.out": "stdout\n",
        "ni_zn_task.err": "",
        "ni_zn_task.chk": "checkpoint bytes\n",
    }.items():
        (nested / name).write_text(text, encoding="utf-8")
    local_dir = tmp_path / "collected" / "deep" / "outputs"

    bundle = tmp_path / "bundle"
    prepared = bundle / "prepared_inputs"
    prepared.mkdir(parents=True)
    (prepared / "ni_zn_task.gjf").write_text(
        "#p b3lyp/6-31g(d) sp\n\nni zn\n\n0 1\nH 0 0 0\n\n",
        encoding="utf-8",
    )
    (bundle / "review.json").write_text("{}", encoding="utf-8")
    staged_dir = tmp_path / "staged" / "attempt_0001" / "run"

    process = start_mcp_server("remote-transfer")
    try:
        initialize_mcp(process)
        collected = call_mcp_tool(
            process,
            "remote_collect_gaussian_outputs",
            {
                "backend": "local",
                "remote_workdir": str(campaign),
                "local_dir": str(local_dir),
                "recursive": True,
            },
            1,
        )
        assert collected["status"] == "ok"
        assert local_dir.exists()
        assert {item["role"] for item in collected["artifacts"]} >= {
            "log",
            "stdout",
            "stderr",
            "checkpoint",
        }
        assert any(
            item["relative_source"].endswith("input/ni_zn_task.log")
            for item in collected["artifacts"]
        )
        manifest = json.loads(Path(collected["manifest_path"]).read_text(encoding="utf-8"))
        assert all(len(item["sha256"]) == 64 for item in manifest["artifacts"] if item["exists"])

        staged = call_mcp_tool(
            process,
            "remote_stage_gaussian_bundle",
            {
                "backend": "local",
                "local_bundle_dir": str(bundle),
                "remote_workdir": str(staged_dir),
                "manifest_path": str(tmp_path / "gaussian_stage_manifest.json"),
                "recursive": True,
            },
            2,
        )
        assert staged["status"] == "ok"
        assert (staged_dir / "prepared_inputs" / "ni_zn_task.gjf").exists()
        assert any(
            file["relative_path"] == "prepared_inputs/ni_zn_task.gjf" for file in staged["files"]
        )
    finally:
        process.kill()


def test_safe_extract_tar_is_warning_free_and_rejects_unsafe_links(
    tmp_path: Path,
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    safe_archive_path = tmp_path / "safe.tar"
    safe_content = b"safe payload"
    with tarfile.open(safe_archive_path, "w") as archive:
        member = tarfile.TarInfo("nested/payload.txt")
        member.size = len(safe_content)
        archive.addfile(member, io.BytesIO(safe_content))
    destination = tmp_path / "safe-output"
    with tarfile.open(safe_archive_path, "r") as archive, warnings.catch_warnings():
        warnings.simplefilter("error", DeprecationWarning)
        chem_mcp_server.safe_extract_tar(archive, destination)
    assert (destination / "nested" / "payload.txt").read_bytes() == safe_content

    unsafe_archive_path = tmp_path / "unsafe-link.tar"
    with tarfile.open(unsafe_archive_path, "w") as archive:
        member = tarfile.TarInfo("nested/outside-link")
        member.type = tarfile.SYMTYPE
        member.linkname = "../../outside.txt"
        archive.addfile(member)
    with tarfile.open(unsafe_archive_path, "r") as archive, pytest.raises(tarfile.FilterError):
        chem_mcp_server.safe_extract_tar(archive, tmp_path / "unsafe-output")
    assert not (tmp_path / "outside.txt").exists()


def test_remote_stage_gaussian_bundle_requires_authorization_before_remote_write(
    monkeypatch: Any, tmp_path: Path
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "h2.gjf").write_text(
        "%nprocshared=1\n%mem=1GB\n#p hf/sto-3g sp\n\nh2\n\n0 1\nH 0 0 0\nH 0 0 0.74\n\n",
        encoding="utf-8",
    )
    remote_calls: list[dict[str, Any]] = []

    def fake_resolve_remote_shell_path(
        target: str | None, path: str, *, timeout_seconds: int, **_kwargs: Any
    ) -> dict[str, Any]:
        remote_calls.append({"tool": "resolve_remote_shell_path", "path": path})
        return {"status": "completed", "path": path}

    def fake_run_remote_process(**kwargs: Any) -> dict[str, Any]:
        remote_calls.append({"tool": kwargs["tool_id"], "command": kwargs["remote_command"]})
        return {
            "status": "completed",
            "stdout": "",
            "stderr": "",
            "exit_code": 0,
            "tool_id": kwargs["tool_id"],
        }

    def fake_remote_transfer_put(arguments: dict[str, Any]) -> dict[str, Any]:
        remote_calls.append(
            {"tool": "remote_transfer_put", "remote_path": arguments["remote_path"]}
        )
        return {"status": "completed", "remote_path": arguments["remote_path"]}

    monkeypatch.setattr(
        load_mcp_module("mcp_execution_ports"), "resolve_remote_shell_path", fake_resolve_remote_shell_path
    )
    monkeypatch.setattr(load_mcp_module("mcp_gaussian_staging"), "run_remote_process", fake_run_remote_process)
    monkeypatch.setattr(load_mcp_module("mcp_transfer_ports"), "remote_transfer_put", fake_remote_transfer_put)

    payload = chem_mcp_server.remote_stage_gaussian_bundle(
        {
            "backend": "remote",
            "target": "default",
            "local_bundle_dir": str(bundle),
            "remote_workdir": "/home/gengzi/yzw/gaussian/projects/mcp_real_smoke/input",
            "manifest_path": str(tmp_path / "stage_manifest.json"),
        }
    )

    assert payload["status"] == "BLOCK"
    assert "authorization_ticket_required" in payload["blockers"]
    assert payload["authorization"]["status"] == "missing"
    assert remote_calls == []
    assert payload["can_promote_to_success"] is False


def test_local_stage_gaussian_bundle_records_byte_and_hash_readback(tmp_path: Path) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    bundle = tmp_path / "bundle"
    bundle.mkdir()
    input_path = bundle / "input.gjf"
    input_path.write_text("#p hf/sto-3g sp\n", encoding="utf-8")
    for name in ("candidate-source.json", "input.sha256", "review.txt", "helper.sh", "._old.chk"):
        (bundle / name).write_text("local record\n", encoding="utf-8")
    (bundle / ".chem-compute").mkdir()
    (bundle / ".chem-compute" / "old.gjf").write_text("old input\n")
    destination = tmp_path / "staged"

    payload = chem_mcp_server.remote_stage_gaussian_bundle(
        {
            "backend": "local",
            "local_bundle_dir": str(bundle),
            "remote_workdir": str(destination),
            "manifest_path": str(tmp_path / "stage-manifest.json"),
        }
    )

    assert payload["status"] == "ok"
    assert payload["readback_verified"] is True
    assert {path.name for path in destination.iterdir()} == {"input.gjf"}
    assert payload["transfer_summary"]["planned_files"] == 1
    assert {
        row["relative_path"] for row in chem_mcp_server.gaussian_bundle_stage_files(
            bundle, recursive=True, runtime_files=["review.txt"]
        )
    } == {"input.gjf", "review.txt"}
    record = next(item for item in payload["files"] if item["relative_path"] == "input.gjf")
    assert record["byte_size"] == input_path.stat().st_size
    assert record["expected_byte_size"] == input_path.stat().st_size
    assert record["sha256"] == chem_mcp_server.file_sha256(input_path)
    assert record["expected_sha256"] == record["sha256"]


def test_local_stage_gaussian_bundle_reuses_exact_inputs_and_excludes_old_checkpoints(
    tmp_path: Path,
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "input.gjf").write_text("%chk=input.chk\n#p hf/sto-3g sp\n", encoding="utf-8")
    (bundle / "input.chk").write_text("required checkpoint", encoding="utf-8")
    (bundle / "old.chk").write_text("unrelated checkpoint", encoding="utf-8")
    destination = tmp_path / "staged"

    first = chem_mcp_server.remote_stage_gaussian_bundle(
        {
            "backend": "local",
            "local_bundle_dir": str(bundle),
            "remote_workdir": str(destination),
        }
    )
    second = chem_mcp_server.remote_stage_gaussian_bundle(
        {
            "backend": "local",
            "local_bundle_dir": str(bundle),
            "remote_workdir": str(destination),
        }
    )

    assert first["status"] == "ok"
    assert second["status"] == "ok"
    assert second["transfer_summary"]["reused_files"] == 2
    assert second["transfer_summary"]["local_copied_files"] == 0
    assert {path.name for path in destination.iterdir()} == {"input.gjf", "input.chk"}


def test_local_stage_gaussian_bundle_does_not_overwrite_existing_directory(
    tmp_path: Path,
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "input.gjf").write_text("new\n", encoding="utf-8")
    destination = tmp_path / "staged"
    destination.mkdir()
    marker = destination / "keep.txt"
    marker.write_text("keep", encoding="utf-8")

    payload = chem_mcp_server.remote_stage_gaussian_bundle(
        {
            "backend": "local",
            "local_bundle_dir": str(bundle),
            "remote_workdir": str(destination),
        }
    )

    assert payload["status"] == "BLOCK"
    assert "remote_stage_destination_exists" in payload["blockers"]
    assert marker.read_text(encoding="utf-8") == "keep"
    assert not (destination / "input.gjf").exists()


@pytest.mark.parametrize("change", [None, "content", "output", "directory", "symlink"])
def test_gaussian_stage_directory_reuses_matching_tree_and_rejects_changes(
    tmp_path: Path, change: str | None,
) -> None:
    import subprocess

    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    destination = tmp_path / "staged"
    expected = [{"relative_path": "input/job.gjf", "sha256": hashlib.sha256(b"input").hexdigest()}]
    command = chem_mcp_server._build_gaussian_stage_directory_command(str(destination), expected)
    first = subprocess.run(["bash", "-c", command], capture_output=True, text=True)
    assert first.returncode == 0, first.stderr
    assert "__CHEM_INPUT_REUSED__ 0" in first.stdout
    (destination / "input").mkdir()
    (destination / "input/job.gjf").write_bytes(b"input")
    if change == "content":
        (destination / "input/job.gjf").write_bytes(b"other")
    elif change == "output":
        (destination / "job.log").write_text("existing output")
    elif change == "directory":
        (destination / "old").mkdir()
    elif change == "symlink":
        (destination / "input/job.gjf").unlink()
        (destination / "input/job.gjf").symlink_to(tmp_path / "source")
    before = {path: path.lstat().st_mtime_ns for path in destination.rglob("*")}

    retry = subprocess.run(["bash", "-c", command], capture_output=True, text=True)

    assert retry.returncode == (0 if change is None else 73), retry.stderr
    assert ("__CHEM_INPUT_REUSED__ 1" in retry.stdout) == (change is None)
    assert {path: path.lstat().st_mtime_ns for path in destination.rglob("*")} == before


def test_remote_stage_gaussian_bundle_skips_transfer_for_verified_existing_inputs(
    tmp_path: Path, monkeypatch: Any,
) -> None:
    import subprocess
    from types import SimpleNamespace

    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "input.gjf").write_text("#p hf/sto-3g sp\n", encoding="utf-8")
    destination = tmp_path / "remote"
    destination.mkdir()
    (destination / "input.gjf").write_bytes((bundle / "input.gjf").read_bytes())
    authorization = {"status": "authorized"}
    monkeypatch.setattr(load_mcp_module("mcp_gaussian_staging"), "validate_gaussian_authorization", lambda *a, **k: authorization)
    monkeypatch.setattr(
        load_mcp_module("mcp_gaussian_staging"), "_prepare_authorized_stage_transfer", lambda *a, **k: (
            None, SimpleNamespace(
                resolved_workdir=str(destination), authorization=authorization,
                transfer=SimpleNamespace(resolved_remote_path=str(destination / "gaussian_bundle.tgz")),
            ),
        ),
    )
    monkeypatch.setattr(
        __import__("mcp_transfer"), "_execute_remote_transfer_put", lambda *_: pytest.fail("matching inputs must not upload"),
    )
    calls = []

    def run(**arguments):
        calls.append(arguments["tool_id"])
        result = subprocess.run(["bash", "-c", arguments["remote_command"]], capture_output=True, text=True)
        return {
            "status": "completed" if result.returncode == 0 else "failed",
            "stdout": result.stdout, "stderr": result.stderr,
        }

    monkeypatch.setattr(load_mcp_module("mcp_gaussian_staging"), "run_remote_process", run)
    result = chem_mcp_server.remote_stage_gaussian_bundle({
        "local_bundle_dir": str(bundle), "remote_workdir": str(destination),
        "manifest_path": str(tmp_path / "manifest.json"),
    })

    assert result["status"] == "ok", result
    assert result["readback_verified"] is True
    assert result["transfer_summary"]["reused_files"] == 1
    assert result["transfer_summary"]["transferred_files"] == 0
    assert result["transfer_summary"]["transferred_bytes"] == 0
    assert "remote-gaussian-stage-unpack" not in calls
    assert {path.name for path in destination.iterdir()} == {"input.gjf"}


def test_gaussian_stage_readback_blocks_size_and_hash_mismatch(tmp_path: Path) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    expected = [
        {
            "relative_path": "input.gjf",
            "byte_size": 12,
            "sha256": "a" * 64,
        }
    ]
    files, blockers = chem_mcp_server._parse_gaussian_stage_readback(
        {
            "status": "completed",
            "stdout": "input.gjf\t13\t" + "b" * 64 + "\n",
        },
        expected,
    )

    assert files[0]["expected_byte_size"] == 12
    assert files[0]["expected_sha256"] == "a" * 64
    assert "remote_stage_byte_size_mismatch:input.gjf" in blockers
    assert "remote_stage_sha256_mismatch:input.gjf" in blockers


def test_remote_collect_gaussian_outputs_expands_default_remote_globs(
    monkeypatch: Any, tmp_path: Path
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import tarfile

    import chem_mcp_server

    remote_workdir = "/home/gengzi/yzw/gaussian/task"
    remote_artifacts = tmp_path / "remote_artifacts"
    remote_artifacts.mkdir()
    for name, text in {
        "job.log": "Normal termination of Gaussian 16\n",
        "job.chk": "checkpoint\n",
        "gaussian.40900.out": "",
        "gaussian.40900.err": "",
    }.items():
        (remote_artifacts / name).write_text(text, encoding="utf-8")
    list_commands: list[str] = []

    def fake_resolve_remote_shell_path(
        target: str | None, path: str, *, timeout_seconds: int
    ) -> dict[str, Any]:
        return {"status": "completed", "path": remote_workdir}

    def fake_run_remote_process(**kwargs: Any) -> dict[str, Any]:
        command = str(kwargs["remote_command"])
        list_commands.append(command)
        if "for p in " in command and "$pattern" not in command:
            stdout = ""
        else:
            stdout = "job.log\njob.chk\ngaussian.40900.out\ngaussian.40900.err\n"
        return {
            "status": "completed",
            "stdout": stdout,
            "stderr": "",
            "exit_code": 0,
            "tool_id": kwargs["tool_id"],
            "command_preview": kwargs["remote_command"],
        }

    def fake_remote_pack(arguments: dict[str, Any]) -> dict[str, Any]:
        return {"status": "ok", "paths": arguments["paths"]}

    def fake_remote_transfer_get(arguments: dict[str, Any]) -> dict[str, Any]:
        archive = Path(str(arguments["local_path"]))
        archive.parent.mkdir(parents=True, exist_ok=True)
        with tarfile.open(archive, "w:gz") as handle:
            for path in sorted(remote_artifacts.iterdir()):
                handle.add(path, arcname=path.name)
        return {"status": "completed", "local_path": str(archive)}

    monkeypatch.setattr(
        load_mcp_module("mcp_execution_ports"), "resolve_remote_shell_path", fake_resolve_remote_shell_path
    )
    monkeypatch.setattr(
        load_mcp_module("mcp_artifact_collection"), "resolve_remote_transfer_source", fake_resolve_remote_shell_path
    )
    monkeypatch.setattr(
        load_mcp_module("mcp_archive_collection"),
        "admit_remote_mutation",
        lambda *args, **kwargs: (None, {"status": "authorized"}),
    )
    monkeypatch.setattr(load_mcp_module("mcp_artifact_collection"), "run_remote_process", fake_run_remote_process)
    monkeypatch.setattr(load_mcp_module("mcp_artifact_collection"), "remote_pack", fake_remote_pack)
    monkeypatch.setattr(load_mcp_module("mcp_artifact_collection"), "remote_transfer_get", fake_remote_transfer_get)

    payload = chem_mcp_server.remote_collect_gaussian_outputs(
        {
            "target": "default",
            "remote_workdir": remote_workdir,
            "local_dir": str(tmp_path / "collected"),
            "recursive": False,
        }
    )

    assert payload["status"] == "ok"
    assert {artifact["name"] for artifact in payload["artifacts"]} >= {
        "job.log",
        "job.chk",
        "gaussian.40900.out",
        "gaussian.40900.err",
    }
    assert "for p in '*.log'" not in list_commands[0]


def test_remote_collect_gaussian_outputs_blocks_missing_local_source(tmp_path: Path) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    payload = chem_mcp_server.remote_collect_gaussian_outputs(
        {
            "backend": "local",
            "remote_workdir": str(tmp_path / "does_not_exist"),
            "local_dir": str(tmp_path / "collected"),
        }
    )

    assert payload["status"] == "BLOCK"
    assert "source_dir_missing" in payload["blockers"]
    assert payload["artifacts"] == []
    assert Path(payload["manifest_path"]).exists()
    assert payload["can_promote_to_success"] is False


def test_remote_transfer_get_can_create_local_parent_directory(
    monkeypatch: Any, tmp_path: Path
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    calls: list[dict[str, Any]] = []

    def fake_run_process(**kwargs: Any) -> dict[str, Any]:
        calls.append(kwargs)
        local_path = Path(kwargs["command"][-1])
        local_path.parent.mkdir(parents=True, exist_ok=True)
        local_path.write_text("downloaded\n", encoding="utf-8")
        return {
            "status": "completed",
            "stdout": "",
            "stderr": "",
            "exit_code": 0,
            "command_preview": kwargs["command"],
        }

    monkeypatch.setattr(load_mcp_module("mcp_transfer_ports"), "run_process", fake_run_process)
    safe_remote_path = "/home/gengzi/yzw/security/transfer/artifact.log"
    monkeypatch.setattr(
        __import__("mcp_transfer"),
        "resolve_remote_transfer_source",
        lambda _target, _path, *, timeout_seconds, **_kw: {
            "status": "completed",
            "path": safe_remote_path,
        },
    )
    target = tmp_path / "missing" / "parents" / "artifact.log"

    payload = chem_mcp_server.remote_transfer_get(
        {
            "target": "default",
            "remote_path": safe_remote_path,
            "local_path": str(target),
            "allowed_local_root": str(tmp_path),
            "create_parents": True,
        }
    )

    assert payload["status"] == "completed"
    assert target.exists()
    # Downloads land in a sibling staging dir, then publish without overwrite.
    staged = Path(calls[0]["command"][-1])
    assert staged.name == target.name
    assert staged.parent.parent == target.parent
    assert staged.parent.name.startswith(".chem-download-")


@pytest.mark.parametrize("structure_name", ["POSCAR", "CONTCAR"])
@pytest.mark.parametrize("native_runtime_name", [False, True])
def test_remote_transfer_get_saves_viewer_and_native_vasp_names(
    monkeypatch: Any, tmp_path: Path, structure_name: str, native_runtime_name: bool
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    remote_path = f"/home/gengzi/yzw/security/transfer/{structure_name}"
    target = tmp_path / (structure_name if native_runtime_name else "custom-download-name")
    staged_paths = []

    def fake_transfer(**kwargs: Any) -> dict[str, Any]:
        staged = Path(kwargs["command"][-1])
        staged.write_bytes(b"structure bytes\n")
        staged_paths.append(staged)
        return {"status": "completed", "exit_code": 0}

    monkeypatch.setattr(load_mcp_module("mcp_transfer_ports"), "run_process", fake_transfer)
    monkeypatch.setattr(
        __import__("mcp_transfer"),
        "resolve_remote_transfer_source",
        lambda *_args, **_kwargs: {"status": "completed", "path": remote_path},
    )

    result = chem_mcp_server.remote_transfer_get(
        {
            "target": "default",
            "remote_path": remote_path,
            "local_path": str(target),
            "allowed_local_root": str(tmp_path),
            **({"_preserve_vasp_runtime_name": True} if native_runtime_name else {}),
        }
    )

    destination = target if native_runtime_name else tmp_path / f"{structure_name}.vasp"
    assert result["status"] == "completed", result
    assert result["local_path"] == str(destination)
    assert destination.read_bytes() == b"structure bytes\n"
    if not native_runtime_name:
        assert not target.exists()
    assert staged_paths[0].name == destination.name


@pytest.mark.parametrize("structure_name", ["POSCAR", "CONTCAR"])
def test_remote_transfer_put_strips_vesta_extension_for_vasp(
    monkeypatch: Any, tmp_path: Path, structure_name: str
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    source = tmp_path / f"{structure_name}.vasp"
    source.write_bytes(b"structure bytes\n")
    resolved_paths = []
    receipts = []
    monkeypatch.setattr(__import__("mcp_transfer"), "REMOTE_PROJECT_ROOT", "/remote/project")
    monkeypatch.setattr(
        __import__("mcp_transfer"),
        "admit_remote_mutation",
        lambda *args, **kwargs: (None, {"status": "authorized"}),
    )

    def resolve(_target: str, path: str, **_kwargs: Any) -> dict[str, Any]:
        resolved_paths.append(path)
        return {"status": "completed", "path": path}

    def execute(receipt: Any, **_ports: Any) -> dict[str, Any]:
        receipts.append(receipt)
        return {"status": "completed", "resolved_remote_path": receipt.resolved_remote_path}

    monkeypatch.setattr(__import__("mcp_transfer"), "resolve_remote_transfer_destination", resolve)
    monkeypatch.setattr(__import__("mcp_transfer"), "_execute_remote_transfer_put", execute)

    result = chem_mcp_server.remote_transfer_put(
        {
            "target": "default",
            "local_path": str(source),
            "remote_path": f"/remote/project/run/{structure_name}.vasp",
        }
    )
    directory_result = chem_mcp_server.remote_transfer_put(
        {
            "target": "default",
            "local_path": str(source),
            "remote_path": "/remote/project/run/",
        }
    )

    expected_path = f"/remote/project/run/{structure_name}"
    assert result["status"] == "completed", result
    assert directory_result["status"] == "completed", directory_result
    assert resolved_paths == [expected_path, expected_path]
    assert receipts[0].resolved_remote_path == expected_path
    assert receipts[1].resolved_remote_path == expected_path


@pytest.mark.parametrize("cleanup_error", [FileNotFoundError, PermissionError])
def test_remote_transfer_get_handles_disappearing_staging_entry_only(
    monkeypatch: Any, tmp_path: Path, cleanup_error: type[OSError]
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    remote_path = "/home/gengzi/yzw/security/transfer/OUTCAR"
    destination = tmp_path / "OUTCAR"
    staged_paths = []

    def fake_transfer(**kwargs: Any) -> dict[str, Any]:
        staged = Path(kwargs["command"][-1])
        staged.write_bytes(b"real transfer payload\n")
        staged_paths.append(staged)
        return {"status": "completed", "exit_code": 0}

    monkeypatch.setattr(load_mcp_module("mcp_transfer_ports"), "run_process", fake_transfer)
    monkeypatch.setattr(
        __import__("mcp_transfer"),
        "resolve_remote_transfer_source",
        lambda *_args, **_kwargs: {"status": "completed", "path": remote_path},
    )
    real_unlink = os.unlink

    def unlink_stale_entry(path, *args, **kwargs):
        # ExFAT can remove a sidecar after rmtree has enumerated it. Reproduce
        # that exact cleanup failure after publication, without requiring ExFAT.
        if Path(path).name == "OUTCAR":
            if cleanup_error is FileNotFoundError:
                real_unlink(path, *args, **kwargs)
            raise cleanup_error("staging entry cleanup", str(path))
        return real_unlink(path, *args, **kwargs)

    monkeypatch.setattr(os, "unlink", unlink_stale_entry)
    arguments = {
        "target": "default",
        "remote_path": remote_path,
        "local_path": str(destination),
        "allowed_local_root": str(tmp_path),
    }
    if cleanup_error is PermissionError:
        with pytest.raises(PermissionError):
            chem_mcp_server.remote_transfer_get(arguments)
    else:
        result = chem_mcp_server.remote_transfer_get(arguments)
        assert result["status"] == "completed"
        assert result["artifacts"] == [{"path": str(destination), "exists": True, "size": 22}]
        assert not staged_paths[0].parent.exists()
    assert destination.read_bytes() == b"real transfer payload\n"
