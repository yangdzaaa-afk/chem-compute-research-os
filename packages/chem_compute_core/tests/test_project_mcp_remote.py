from __future__ import annotations

import importlib
import io
import json
import sys
import tarfile
import warnings
from pathlib import Path
from typing import Any

import pytest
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


def test_remote_cluster_mcp_returns_audited_profile_without_ssh() -> None:
    process = start_mcp_server("remote-cluster")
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


def test_remote_run_command_requires_exact_file_ticket_before_transport(
    monkeypatch: Any, tmp_path: Path
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    workdir = "/home/gengzi/yzw/generic/run-1"
    canonical = (
        "remote_run_command executable=hostname args=[] "
        f"workdir={workdir} side_effect=P3_remote_probe"
    )
    ticket = write_remote_scope_ticket(
        tmp_path / "generic.yaml",
        allowed_commands=[canonical],
        remote_scope=workdir,
    )
    wildcard_ticket = write_remote_scope_ticket(
        tmp_path / "generic-wildcard.yaml",
        allowed_commands=["remote_run_command*"],
        remote_scope=workdir,
    )
    expired_ticket = write_remote_scope_ticket(
        tmp_path / "generic-expired.yaml",
        allowed_commands=[canonical],
        remote_scope=workdir,
        expires_at="2020-01-01T00:00:00Z",
    )
    target_mismatch_ticket = write_remote_scope_ticket(
        tmp_path / "generic-target-mismatch.yaml",
        target="other-cluster",
        allowed_commands=[canonical],
        remote_scope=workdir,
    )
    out_of_scope_ticket = write_remote_scope_ticket(
        tmp_path / "generic-out-of-scope.yaml",
        allowed_commands=[canonical],
        remote_scope="/home/gengzi/yzw/generic/other",
    )
    whitespace_ticket = write_remote_scope_ticket(
        tmp_path / "generic-whitespace.yaml",
        allowed_commands=[
            'remote_run_command executable=echo args=["hello world"] '
            f"workdir={workdir} side_effect=P3_remote_probe"
        ],
        remote_scope=workdir,
    )
    forbidden_ticket = write_remote_scope_ticket(
        tmp_path / "generic-forbidden.yaml",
        allowed_commands=[
            f'remote_run_command executable=cat args=["{path}"] '
            f"workdir={workdir} side_effect=P3_remote_probe"
            for path in ["/etc/passwd", "POTCAR"]
        ]
        + [
            'remote_run_command executable=sbatch args=["job.sh"] '
            f"workdir={workdir} side_effect=P3_remote_probe",
            'remote_run_command executable=hostname args=["changed-host"] '
            f"workdir={workdir} side_effect=P3_remote_probe",
            'remote_run_command executable=date args=["-s","2026-01-01"] '
            f"workdir={workdir} side_effect=P3_remote_probe",
            'remote_run_command executable=nvidia-smi args=["--gpu-reset"] '
            f"workdir={workdir} side_effect=P3_remote_probe",
            'remote_run_command executable=/home/gengzi/yzw/bin/echo args=["hello"] '
            f"workdir={workdir} side_effect=P3_remote_probe",
            "remote_run_command executable=./hostname args=[] "
            f"workdir={workdir} side_effect=P3_remote_probe",
        ],
        remote_scope=workdir,
    )
    outside_root_ticket = write_remote_scope_ticket(
        tmp_path / "generic-outside-root.yaml",
        allowed_commands=[
            "remote_run_command executable=hostname args=[] "
            "workdir=/etc side_effect=P3_remote_probe"
        ],
        remote_scope="/etc",
    )
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(
        chem_mcp_server,
        "run_remote_process",
        lambda **kwargs: calls.append(kwargs) or {"status": "completed"},
    )
    base = {
        "target": "default",
        "executable": "hostname",
        "args": [],
        "workdir": workdir,
        "timeout_seconds": 60,
    }

    for arguments, blocker in [
        (base, "authorization_ticket_required"),
        ({**base, "authorization_ticket": "inline-secret"}, "authorization_ticket_path_required"),
        (
            {**base, "authorization_ticket_path": str(wildcard_ticket)},
            "authorization_command_not_allowed",
        ),
        (
            {**base, "authorization_ticket_path": str(expired_ticket)},
            "authorization_ticket_expired",
        ),
        (
            {**base, "authorization_ticket_path": str(target_mismatch_ticket)},
            "authorization_target_mismatch",
        ),
        (
            {
                **base,
                "workdir": "/home/gengzi/yzw/generic/other",
                "authorization_ticket_path": str(out_of_scope_ticket),
            },
            "authorization_command_not_allowed",
        ),
        (
            {
                **base,
                "executable": "echo",
                "args": ["hello  world"],
                "authorization_ticket_path": str(whitespace_ticket),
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
        (
            {
                **base,
                "timeout_seconds": 601,
                "resources": {"walltime": "00:00:01"},
                "authorization_ticket_path": str(ticket),
            },
            "authorization_walltime_budget_exceeded",
        ),
    ]:
        payload = chem_mcp_server.remote_run_command(arguments)
        assert payload["status"] == "BLOCK"
        assert blocker in payload["blockers"]
    for executable, args in [
        ("cat", ["/etc/passwd"]),
        ("cat", ["POTCAR"]),
        ("sbatch", ["job.sh"]),
        ("hostname", ["changed-host"]),
        ("date", ["-s", "2026-01-01"]),
        ("nvidia-smi", ["--gpu-reset"]),
        ("/home/gengzi/yzw/bin/echo", ["hello"]),
        ("./hostname", []),
    ]:
        payload = chem_mcp_server.remote_run_command(
            {
                **base,
                "executable": executable,
                "args": args,
                "authorization_ticket_path": str(forbidden_ticket),
            }
        )
        assert payload["status"] == "BLOCK"
        assert payload["failure_class"] == "remote_command_policy"
        assert payload["blockers"] == ["dedicated_remote_tool_required"]
    payload = chem_mcp_server.remote_run_command(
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

    payload = chem_mcp_server.remote_run_command({**base, "authorization_ticket_path": str(ticket)})
    assert payload["status"] == "completed"
    assert len(calls) == 1
    assert calls[0]["target"] == "yzw-cluster"
    assert_guarded_remote_probe_command(calls[0]["remote_command"], workdir)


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
        chem_mcp_server,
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
        assert payload["blockers"] == ["dedicated_remote_tool_required"]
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

    monkeypatch.setattr(chem_mcp_server, "run_process", fake_run_process)
    monkeypatch.setattr(
        chem_mcp_server,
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

    assert calls[0]["command"][1] == "yzw-cluster"
    assert payload["command_preview"][1] == "yzw-cluster"
    assert "workdir" not in payload
    assert payload["execution_location"] == "remote_target"
    assert payload["transport"] == "ssh_command"
    assert payload["target"] == "yzw-cluster"
    assert payload["transport_receipt"]["status"] == "completed"


def test_remote_run_shell_escalates_scheduler_write_side_effect(monkeypatch: Any) -> None:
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

    monkeypatch.setattr(chem_mcp_server, "run_process", fake_run_process)
    monkeypatch.setattr(
        chem_mcp_server,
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

    assert calls[0]["side_effect_level"] == "P5_remote_scheduler_write"
    assert payload["side_effect_level"] == "P5_remote_scheduler_write"


def test_remote_run_shell_blocks_unsafe_bare_sbatch(monkeypatch: Any) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    calls: list[dict[str, Any]] = []
    workdir = "/home/gengzi/yzw/vasp/projects/a4_c_br_coarse_neb"
    script = f"{workdir}/submit.sh"

    def fake_run_process(**kwargs: Any) -> dict[str, Any]:
        calls.append(kwargs)
        return {"status": "completed"}

    monkeypatch.setattr(chem_mcp_server, "run_process", fake_run_process)
    monkeypatch.setattr(chem_mcp_server, "remote_authorization_block", lambda *a, **k: None)

    payload = chem_mcp_server.remote_run_shell(
        {
            "target": "yzw-cluster",
            "command": f"sbatch {script}",
            "authorization_ticket": "fixture-ok",
            "timeout_seconds": 5,
        }
    )

    assert payload["status"] == "BLOCK"
    assert payload["failure_class"] == "submission_wrapper_failure"
    assert payload["blockers"] == ["sbatch_workdir_required"]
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

    monkeypatch.setattr(chem_mcp_server, "run_process", fake_run_process)
    monkeypatch.setattr(chem_mcp_server, "remote_authorization_block", lambda *a, **k: None)

    payload = chem_mcp_server.remote_run_shell(
        {
            "target": "yzw-cluster",
            "command": f"cd {workdir}; sbatch {script}",
            "authorization_ticket": "fixture-ok",
            "timeout_seconds": 5,
        }
    )

    assert payload["status"] == "BLOCK"
    assert payload["failure_class"] == "submission_wrapper_failure"
    assert payload["blockers"] == ["sbatch_workdir_required"]
    assert calls == []


def test_remote_scheduler_sbatch_infers_workdir_and_verifies_scontrol(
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
        chem_mcp_server,
        "admit_remote_mutation",
        fake_admit_remote_mutation,
    )
    monkeypatch.setattr(chem_mcp_server, "run_remote_process", fake_run_remote_process)

    payload = chem_mcp_server.remote_scheduler(
        {
            "target": "yzw-cluster",
            "scheduler_command": "sbatch",
            "args": [script],
            "authorization_ticket": "fixture-ok",
            "timeout_seconds": 5,
        }
    )

    assert calls[0]["remote_command"] == chem_mcp_server.quote_linux_args(
        ["sbatch", f"--chdir={workdir}", script]
    )
    assert authorization_calls[0]["workdir"] == workdir
    assert calls[1]["remote_command"] == chem_mcp_server.quote_linux_args(
        ["scontrol", "show", "job", "41243", "-o"]
    )
    assert payload["job_id"] == "41243"
    assert payload["workdir"] == workdir
    assert payload["submission_wrapper"] == {
        "strategy": "sbatch_chdir",
        "workdir": workdir,
        "script_path": script,
        "expected_command_path": script,
    }
    verification = payload["scheduler_workdir_verification"]
    assert verification["status"] == "PASS"
    assert verification["job_id"] == "41243"
    assert verification["expected"]["WorkDir"] == workdir
    assert verification["expected"]["Command"] == script
    assert verification["actual"]["WorkDir"] == workdir
    assert verification["command_under_workdir"] is True
    assert verification["stdio_under_workdir"] is True


def test_remote_scheduler_sbatch_explicit_workdir_accepts_relative_script(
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
        chem_mcp_server,
        "admit_remote_mutation",
        lambda *args, **kwargs: (None, {"status": "authorized"}),
    )
    monkeypatch.setattr(chem_mcp_server, "run_remote_process", fake_run_remote_process)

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

    assert calls[0]["remote_command"] == chem_mcp_server.quote_linux_args(
        ["sbatch", f"--chdir={workdir}", script]
    )
    assert payload["submission_wrapper"] == {
        "strategy": "sbatch_chdir",
        "workdir": workdir,
        "script_path": script,
        "expected_command_path": command_path,
    }
    verification = payload["scheduler_workdir_verification"]
    assert verification["status"] == "PASS"
    assert verification["expected"]["Command"] == command_path
    assert verification["actual"]["Command"] == command_path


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
        chem_mcp_server,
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

    monkeypatch.setattr(chem_mcp_server, "run_remote_process", fake_run_remote_process)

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
        chem_mcp_server,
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
        chem_mcp_server,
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
        chem_mcp_server,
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
        chem_mcp_server,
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


def test_remote_vasp_progress_parser_treats_tail_as_opaque_text() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_cluster = importlib.import_module("servers.remote_cluster")

    first = "/remote/task-a"
    second = "/remote/task-b"
    stdout = "\n".join(
        [
            f"__CHEM_TASK__|{first}",
            f"__CHEM_FILE__|{first}/OUTCAR|10",
            "__CHEM_TAIL__|OUTCAR",
            "__CHEM_TASK__|not-a-real-task-boundary",
            "__CHEM_FILE__|also tail text",
            "__CHEM_ENDTAIL__",
            f"__CHEM_TASK__|{second}",
            f"__CHEM_FILE__|{second}/OUTCAR|20",
        ]
    )

    tasks = remote_cluster.ensure_vasp_progress_task_coverage(
        [first, second],
        remote_cluster.parse_remote_vasp_progress(stdout),
    )

    assert [task["workdir"] for task in tasks] == [first, second]
    assert [task["status"] for task in tasks] == ["ok", "ok"]
    assert "__CHEM_TASK__|not-a-real-task-boundary" in tasks[0]["outcar_tail"]
    assert tasks[0]["files"]["OUTCAR"]["size"] == 10
    assert tasks[1]["files"]["OUTCAR"]["size"] == 20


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


def test_remote_stage_vasp_input_bundle_requires_authorization_before_remote_write(
    monkeypatch: Any, tmp_path: Path
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    input_dir = tmp_path / "input"
    write_minimal_vasp_input_set(input_dir)
    remote_calls: list[dict[str, Any]] = []

    def fake_run_remote_process(**kwargs: Any) -> dict[str, Any]:
        remote_calls.append({"tool": kwargs["tool_id"], "command": kwargs["remote_command"]})
        return {"status": "completed", "stdout": "", "stderr": "", "exit_code": 0}

    def fake_remote_transfer_put(arguments: dict[str, Any]) -> dict[str, Any]:
        remote_calls.append(
            {"tool": "remote_transfer_put", "remote_path": arguments["remote_path"]}
        )
        return {"status": "completed", "remote_path": arguments["remote_path"]}

    monkeypatch.setattr(chem_mcp_server, "run_remote_process", fake_run_remote_process)
    monkeypatch.setattr(chem_mcp_server, "remote_transfer_put", fake_remote_transfer_put)

    payload = chem_mcp_server.remote_stage_vasp_input_bundle(
        {
            "backend": "remote",
            "target": "default",
            "local_bundle_dir": str(input_dir),
            "remote_workdir": "/home/gengzi/yzw/vasp/projects/mcp_real_smoke/input",
            "manifest_path": str(tmp_path / "stage_manifest.json"),
        }
    )

    assert payload["status"] == "BLOCK"
    assert "authorization_ticket_required" in payload["blockers"]
    assert payload["authorization"]["status"] == "missing"
    assert remote_calls == []
    assert payload["can_promote_to_success"] is False


def test_remote_stage_vasp_input_bundle_blocks_ticket_target_mismatch(
    monkeypatch: Any, tmp_path: Path
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    input_dir = tmp_path / "input"
    write_minimal_vasp_input_set(input_dir)
    ticket_path = write_remote_scope_ticket(
        tmp_path / "auth-target-mismatch.yaml",
        target="other-cluster",
        remote_scope="/home/gengzi/yzw/vasp/projects/semantic-auth/allowed",
    )
    remote_calls: list[dict[str, Any]] = []

    def fake_run_remote_process(**kwargs: Any) -> dict[str, Any]:
        remote_calls.append({"tool": kwargs["tool_id"], "command": kwargs["remote_command"]})
        return {"status": "completed", "stdout": "", "stderr": "", "exit_code": 0}

    def fake_remote_transfer_put(arguments: dict[str, Any]) -> dict[str, Any]:
        remote_calls.append(
            {"tool": "remote_transfer_put", "remote_path": arguments["remote_path"]}
        )
        return {"status": "completed", "remote_path": arguments["remote_path"]}

    monkeypatch.setattr(chem_mcp_server, "run_remote_process", fake_run_remote_process)
    monkeypatch.setattr(chem_mcp_server, "remote_transfer_put", fake_remote_transfer_put)

    payload = chem_mcp_server.remote_stage_vasp_input_bundle(
        {
            "backend": "remote",
            "target": "default",
            "local_bundle_dir": str(input_dir),
            "remote_workdir": "/home/gengzi/yzw/vasp/projects/semantic-auth/allowed/run-1",
            "manifest_path": str(tmp_path / "stage_manifest.json"),
            "authorization_ticket_path": str(ticket_path),
        }
    )

    assert payload["status"] == "BLOCK"
    assert "authorization_target_mismatch" in payload["blockers"]
    assert payload["authorization"]["status"] == "denied"
    assert remote_calls == []
    assert payload["can_promote_to_success"] is False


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

    monkeypatch.setattr(chem_mcp_server, "run_remote_process", fake_run_remote_process)
    monkeypatch.setattr(chem_mcp_server, "remote_transfer_get", fake_remote_transfer_get)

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

    monkeypatch.setattr(chem_mcp_server, "run_remote_process", fake_run_remote_process)
    monkeypatch.setattr(chem_mcp_server, "remote_transfer_get", fake_remote_transfer_get)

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


def test_remote_cluster_and_transfer_required_tools_run_locally(tmp_path: Path) -> None:
    input_dir = tmp_path / "input"
    write_minimal_vasp_input_set(input_dir)
    (input_dir / "runbook.md").write_text("task_family: static\n", encoding="utf-8")
    remote_dir = tmp_path / "remote"
    collect_dir = tmp_path / "collected"
    (remote_dir / "logs").mkdir(parents=True)
    (remote_dir / "logs" / "slurm.out").write_text("job done\n", encoding="utf-8")
    for name in ["OUTCAR", "OSZICAR", "CONTCAR", "vasprun.xml"]:
        (remote_dir / name).write_text(f"{name} fixture\n", encoding="utf-8")

    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        staged = call_mcp_tool(
            process,
            "remote_stage_vasp_input_bundle",
            {
                "backend": "local",
                "local_bundle_dir": str(input_dir),
                "remote_workdir": str(remote_dir / "stage"),
                "manifest_path": str(tmp_path / "stage_manifest.json"),
            },
            1,
        )
        assert staged["status"] == "ok"
        assert Path(staged["manifest_path"]).exists()
        assert (remote_dir / "stage" / "INCAR").exists()

        smoke = call_mcp_tool(
            process,
            "remote_submit_short_smoke_job",
            {
                "backend": "local",
                "workdir": str(remote_dir),
                "command": "echo smoke",
                "timeout_seconds": 30,
            },
            2,
        )
        assert smoke["status"] == "completed"
        assert "smoke" in smoke["stdout"]

        tailed = call_mcp_tool(
            process,
            "remote_tail_scheduler_logs",
            {"backend": "local", "log_path": str(remote_dir / "logs" / "slurm.out"), "lines": 5},
            3,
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
        assert collected["status"] == "ok"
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
) -> None:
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
        target: str | None, path: str, *, timeout_seconds: int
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
        chem_mcp_server, "resolve_remote_shell_path", fake_resolve_remote_shell_path
    )
    monkeypatch.setattr(chem_mcp_server, "run_remote_process", fake_run_remote_process)
    monkeypatch.setattr(chem_mcp_server, "remote_transfer_put", fake_remote_transfer_put)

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
        chem_mcp_server, "resolve_remote_shell_path", fake_resolve_remote_shell_path
    )
    monkeypatch.setattr(
        chem_mcp_server, "resolve_remote_transfer_source", fake_resolve_remote_shell_path
    )
    monkeypatch.setattr(
        chem_mcp_server,
        "admit_remote_mutation",
        lambda *args, **kwargs: (None, {"status": "authorized"}),
    )
    monkeypatch.setattr(chem_mcp_server, "run_remote_process", fake_run_remote_process)
    monkeypatch.setattr(chem_mcp_server, "remote_pack", fake_remote_pack)
    monkeypatch.setattr(chem_mcp_server, "remote_transfer_get", fake_remote_transfer_get)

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

    monkeypatch.setattr(chem_mcp_server, "run_process", fake_run_process)
    safe_remote_path = "/home/gengzi/yzw/security/transfer/artifact.log"
    monkeypatch.setattr(
        chem_mcp_server,
        "resolve_remote_transfer_source",
        lambda _target, _path, *, timeout_seconds: {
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
    assert calls[0]["command"][-1] == str(target)
