from __future__ import annotations

import hashlib
import subprocess
import sys
import tarfile
from pathlib import Path
from typing import Any

import pytest
from _mcp_router_helpers import load_mcp_module
from _mcp_test_helpers import ROOT
from _remote_mutation_cases import (
    import_mcp_server as import_mcp_server,
)
from _remote_mutation_cases import (
    mutation_tool_specs as mutation_tool_specs,
)
from _remote_mutation_cases import (
    write_ticket as write_ticket,
)


@pytest.fixture(autouse=True)
def scoped_mutation_project(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("CHEM_COMPUTE_PROJECT_ROOT", str(tmp_path))
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(tmp_path))
    monkeypatch.setenv("CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT", str(tmp_path))








@pytest.mark.parametrize("engine", ["gaussian"])
def test_remote_stage_uses_outer_wildcard_ticket_without_low_level_put_authorization(
    monkeypatch: Any, tmp_path: Path, engine: str
) -> None:
    server = import_mcp_server()
    bundle = tmp_path / f"{engine}-bundle"
    bundle.mkdir()
    if engine == "vasp":
        for name in ["INCAR", "KPOINTS", "POSCAR", "POTCAR"]:
            (bundle / name).write_text(f"{name}\n", encoding="utf-8")
        action = "stage_vasp_input_bundle"
        handler = server.remote_stage_vasp_input_bundle
        expected_artifacts = ["INCAR", "KPOINTS", "POSCAR", "POTCAR"]
    else:
        (bundle / "h2.gjf").write_text(
            "%nprocshared=1\n%mem=1GB\n#p hf/sto-3g sp\n\nh2\n\n0 1\nH 0 0 0\nH 0 0 0.74\n\n",
            encoding="utf-8",
        )
        action = "stage_gaussian_bundle"
        handler = server.remote_stage_gaussian_bundle
        expected_artifacts = []
    remote_workdir = f"/home/gengzi/yzw/security/{engine}-stage"
    ticket = write_ticket(
        tmp_path / f"{engine}-stage.yaml",
        command=(
            f"{action} remote_workdir={remote_workdir}*" if engine == "vasp" else f"{action}*"
        ),
        scope=remote_workdir,
        expected_artifacts=expected_artifacts,
    )
    remote_calls: list[dict[str, Any]] = []
    transfer_calls: list[dict[str, Any]] = []
    authorization_calls: list[tuple[str, str]] = []
    validator_name = (
        "validate_remote_authorization" if engine == "vasp" else "validate_gaussian_authorization"
    )
    original_validator = getattr(server, validator_name)

    def recording_validator(arguments: dict[str, Any], *, action: str) -> dict[str, Any]:
        authorization_calls.append((action, str(arguments["remote_workdir"])))
        return original_validator(arguments, action=action)

    monkeypatch.setattr(load_mcp_module("mcp_gaussian_staging"), validator_name, recording_validator)

    monkeypatch.setattr(
        load_mcp_module("mcp_execution_ports"),
        "resolve_remote_shell_path",
        lambda _target, path, *, timeout_seconds, **_kwargs: {"status": "completed", "path": path},
    )
    monkeypatch.setattr(
        __import__("mcp_transfer_paths"),
        "resolve_remote_transfer_destination",
        lambda _target, path, *, timeout_seconds, **_kwargs: {"status": "completed", "path": path},
    )

    def fake_remote_process(**kwargs: Any) -> dict[str, Any]:
        remote_calls.append(kwargs)
        if kwargs["tool_id"] == "remote-gaussian-stage-readback":
            path = bundle / "h2.gjf"
            stdout = f"h2.gjf\t{path.stat().st_size}\t{server.file_sha256(path)}\n"
        else:
            stdout = ""
        return {"status": "completed", "stdout": stdout, "stderr": "", "exit_code": 0}

    monkeypatch.setattr(load_mcp_module("mcp_gaussian_staging"), "run_remote_process", fake_remote_process)
    monkeypatch.setattr(
        load_mcp_module("mcp_transfer_ports"),
        "run_process",
        lambda **kwargs: (
            transfer_calls.append(kwargs)
            or {"status": "completed", "stdout": "", "stderr": "", "exit_code": 0}
        ),
    )

    payload = handler(
        {
            "backend": "remote",
            "target": "default",
            "local_bundle_dir": str(bundle),
            "remote_workdir": remote_workdir,
            "manifest_path": str(tmp_path / f"{engine}-stage-manifest.json"),
            "authorization_ticket_path": str(ticket),
            "timeout_seconds": 60,
        }
    )

    assert payload["status"] == "ok"
    assert authorization_calls == [(action, remote_workdir)]
    assert len(transfer_calls) == 1
    assert [call["tool_id"] for call in remote_calls] == [
        f"remote-{'gaussian-' if engine == 'gaussian' else ''}stage-mkdir",
        f"remote-{'gaussian-' if engine == 'gaussian' else ''}stage-"
        + ("unpack" if engine == "gaussian" else "vasp-input-bundle"),
        "remote-gaussian-stage-readback",
    ]
    if engine == "gaussian":
        assert "set -euo pipefail" in remote_calls[1]["remote_command"]
        assert "rm -f --" in remote_calls[1]["remote_command"]
        assert "sha256sum" in remote_calls[2]["remote_command"]


@pytest.mark.parametrize("engine", ["gaussian"])
def test_remote_stage_transfer_preflight_failure_has_zero_remote_mutation(
    monkeypatch: Any, tmp_path: Path, engine: str
) -> None:
    server = import_mcp_server()
    bundle = tmp_path / f"{engine}-bundle"
    bundle.mkdir()
    if engine == "vasp":
        for name in ["INCAR", "KPOINTS", "POSCAR", "POTCAR"]:
            (bundle / name).write_text(f"{name}\n", encoding="utf-8")
        action = "stage_vasp_input_bundle"
        handler = server.remote_stage_vasp_input_bundle
        expected_artifacts = ["INCAR", "KPOINTS", "POSCAR", "POTCAR"]
    else:
        (bundle / "h2.gjf").write_text(
            "%nprocshared=1\n%mem=1GB\n#p hf/sto-3g sp\n\nh2\n\n0 1\nH 0 0 0\nH 0 0 0.74\n\n",
            encoding="utf-8",
        )
        action = "stage_gaussian_bundle"
        handler = server.remote_stage_gaussian_bundle
        expected_artifacts = []
    remote_workdir = f"/home/gengzi/yzw/security/{engine}-stage-preflight"
    ticket = write_ticket(
        tmp_path / f"{engine}-stage-preflight.yaml",
        command=(
            f"{action} remote_workdir={remote_workdir}*" if engine == "vasp" else f"{action}*"
        ),
        scope=remote_workdir,
        expected_artifacts=expected_artifacts,
    )
    remote_calls: list[dict[str, Any]] = []
    transfer_calls: list[dict[str, Any]] = []

    monkeypatch.setattr(
        load_mcp_module("mcp_execution_ports"),
        "resolve_remote_shell_path",
        lambda _target, path, *, timeout_seconds, **_kwargs: {"status": "completed", "path": path},
    )
    monkeypatch.setattr(
        __import__("mcp_transfer_paths"),
        "resolve_remote_transfer_destination",
        lambda _target, _path, *, timeout_seconds, **_kwargs: {
            "status": "failed",
            "stderr": "remote_transfer_write_block|destination_unresolved\n",
        },
    )
    monkeypatch.setattr(
        load_mcp_module("mcp_gaussian_staging"),
        "run_remote_process",
        lambda **kwargs: remote_calls.append(kwargs) or {"status": "completed"},
    )
    monkeypatch.setattr(
        load_mcp_module("mcp_transfer_ports"),
        "run_process",
        lambda **kwargs: transfer_calls.append(kwargs) or {"status": "completed"},
    )

    payload = handler(
        {
            "backend": "remote",
            "target": "default",
            "local_bundle_dir": str(bundle),
            "remote_workdir": remote_workdir,
            "manifest_path": str(tmp_path / f"{engine}-stage-preflight-manifest.json"),
            "authorization_ticket_path": str(ticket),
            "timeout_seconds": 60,
        }
    )

    assert payload["status"] == "BLOCK"
    assert "remote_destination_resolution_failed" in payload["blockers"]
    assert remote_calls == []
    assert transfer_calls == []


@pytest.mark.parametrize(
    ("tool_name", "required_fields"),
    [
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
                "target",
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
                "target",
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
                "expected_outputs",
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
            "transfer_collect_task_artifacts_with_hash",
            {
                "authorization_ticket",
                "authorization_ticket_path",
                "resources",
                "source_dir",
                "local_dir",
            },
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

    monkeypatch.setattr(load_mcp_module("mcp_transfer_ports"), "run_remote_process", fake_transport)
    monkeypatch.setattr(load_mcp_module("mcp_execution_ports"), "run_remote_process", fake_transport)
    monkeypatch.setattr(load_mcp_module("mcp_transfer_ports"), "run_process", fake_transport)
    monkeypatch.setattr(load_mcp_module("mcp_execution_ports"), "run_process", fake_transport)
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
        load_mcp_module("mcp_execution_ports"),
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
    directories = [*map(str, plan["directories"].values()), str(plan["workdir"])]
    candidate = server.canonical_remote_mutation_command(
        "remote_task_materialize_dirs",
        backend="remote",
        target="yzw-cluster",
        engine="gaussian",
        directories=directories,
        timeout_seconds=60,
        resources={"nodes": 1},
        expected_artifacts=[],
    )
    ticket = write_ticket(
        tmp_path / "materialize.yaml",
        command=candidate,
        scope=base["remote_root"],
        expected_artifacts=[],
    )
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(
        load_mcp_module("mcp_remote_operations"),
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
    }
    command = calls[0]["remote_command"]
    assert command.startswith("bash -lc ")
    assert 'resolved_configured_root=$(readlink -f -- "$1")' in command
    assert 'resolved_workdir=$(readlink -f -- "$2")' in command
    assert '[ "$resolved_workdir" = "$expected_workdir" ]' in command
    assert 'cd -- "$resolved_workdir"' in command
    assert '[ "$(pwd -P)" = "$expected_workdir" ]' in command
    assert 'mkdir -p -- "$canonical_dir"' in command
    assert 'cat >' not in command
    assert not calls[0].get("stdin_text")


def test_remote_writes_without_explicit_root_or_namespace_stop_before_transport(
    monkeypatch: Any,
) -> None:
    server = import_mcp_server()
    monkeypatch.delenv("CHEM_REMOTE_PROJECT_ROOTS", raising=False)
    monkeypatch.setattr(load_mcp_module('mcp_remote_admission'), "REMOTE_PROJECT_ROOT", "")
    monkeypatch.setattr(load_mcp_module('mcp_remote_layout'), "REMOTE_PROJECT_ROOT", "")
    monkeypatch.setattr(__import__("mcp_remote_admission"), "REMOTE_PROJECT_ROOT", "")
    monkeypatch.setattr(__import__("mcp_remote_layout"), "REMOTE_PROJECT_ROOT", "")
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(
        load_mcp_module("mcp_execution_ports"),
        "run_remote_process",
        lambda **kwargs: calls.append(kwargs) or {"status": "completed"},
    )
    monkeypatch.setattr(
        load_mcp_module("mcp_execution_ports"),
        "run_process",
        lambda **kwargs: calls.append(kwargs) or {"status": "completed"},
    )

    missing_root = server.remote_task_materialize_dirs(
        {
            "backend": "remote",
            "target": "yzw-cluster",
            "engine": "vasp",
            "logical_task_id": "tp02-missing-root",
        }
    )
    missing_namespace = server.remote_scheduler(
        {
            "target": "yzw-cluster",
            "scheduler_command": "scancel",
            "args": ["12345"],
            "authorization_ticket_path": "/tmp/nonexistent-ticket.yaml",
        }
    )

    assert missing_root["status"] == "BLOCK"
    assert "remote_root_required_for_remote_materialization" in missing_root["blockers"]
    assert missing_namespace["status"] == "BLOCK"
    assert "authorization_remote_namespace_required" in missing_namespace["blockers"]
    assert missing_root["side_effects_executed"] is False
    assert calls == []


def test_gaussian_mutation_ticket_requires_namespace_even_when_path_is_missing(
    tmp_path: Path,
) -> None:
    server = import_mcp_server()
    ticket = write_ticket(
        tmp_path / "missing-namespace.yaml",
        command="submit_slurm",
        scope="/home/gengzi/yzw/security",
    )

    authorization = server.validate_gaussian_authorization(
        {"authorization_ticket_path": str(ticket)},
        action="submit_slurm",
    )

    assert authorization["status"] == "denied"
    assert "authorization_remote_namespace_required" in authorization["blockers"]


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
    resolved_destination = {"value": remote_path}

    def fake_resolve_destination(
        _target: str | None, _path: str, *, timeout_seconds: int, **_kwargs: Any
    ) -> dict[str, Any]:
        return {"status": "completed", "path": resolved_destination["value"]}

    monkeypatch.setattr(
        __import__("mcp_transfer"),
        "resolve_remote_transfer_destination",
        fake_resolve_destination,
        raising=False,
    )
    monkeypatch.setattr(
        load_mcp_module("mcp_transfer_ports"),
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

    resolved_destination["value"] = "/etc/input.dat"
    canonical_escape = server.remote_transfer_put(
        {**base, "authorization_ticket_path": str(ticket)}
    )

    assert canonical_escape["status"] == "BLOCK"
    assert "remote_path_outside_configured_root" in canonical_escape["blockers"]
    assert calls == []

    resolved_destination["value"] = remote_path
    allowed = server.remote_transfer_put({**base, "authorization_ticket_path": str(ticket)})

    assert allowed["status"] == "completed"
    assert allowed["resolved_remote_path"] == remote_path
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

    def fake_resolve(
        _target: str | None, _path: str, *, timeout_seconds: int, **_kwargs: Any
    ) -> dict[str, Any]:
        return {"status": "completed", "path": resolved_path["value"]}

    guard_command = server.build_guarded_remote_transfer_source_command(safe_remote_path)
    assert guard_command.startswith("bash -lc ")
    assert 'resolved_root=$(readlink -f -- "$1")' in guard_command
    assert 'resolved_source=$(readlink -f -- "$2")' in guard_command
    assert 'case "$resolved_source" in' in guard_command
    assert '"$resolved_root"|"$resolved_root"/*' in guard_command
    monkeypatch.setattr(__import__("mcp_transfer"), "resolve_remote_transfer_source", fake_resolve)

    def fake_download(**kwargs):
        transport_calls.append(kwargs)
        Path(kwargs["expected_outputs"][0]).write_text("downloaded")
        return {"status": "completed"}

    monkeypatch.setattr(
        load_mcp_module("mcp_transfer_ports"),
        "run_process",
        fake_download,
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


@pytest.mark.parametrize("xml_times_out", [False, True])
def test_vasp_source_collection_compresses_xml_and_preserves_partial_receipt(
    monkeypatch: Any, tmp_path: Path, xml_times_out: bool
) -> None:
    _server = import_mcp_server()
    remote_workdir = "/home/gengzi/yzw/security/vasp-results"
    hashes = {name: hashlib.sha256(name.encode()).hexdigest() for name in ("OUTCAR", "vasprun.xml")}
    monkeypatch.setattr(
        load_mcp_module('mcp_project_analysis_ports'),
        "resolve_remote_transfer_source",
        lambda _target, path, **_kwargs: {"status": "completed", "path": path},
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_transfer'),
        "resolve_remote_transfer_source",
        lambda _target, path, **_kwargs: {"status": "completed", "path": path},
    )
    monkeypatch.setattr(
        __import__("mcp_transfer"),
        "resolve_remote_transfer_source",
        lambda _target, path, **_kwargs: {"status": "completed", "path": path},
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_analysis_ports'),
        "remote_checksum",
        lambda args: {"status": "completed", "stdout": hashes[Path(args["path"]).name]},
    )

    def fetch(**kwargs: Any) -> dict[str, Any]:
        command = kwargs["command"]
        staged_path = Path(command[-1])
        assert ("-C" in command) == (staged_path.name == "vasprun.xml")
        assert kwargs["timeout_seconds"] == 35
        if xml_times_out and staged_path.name == "vasprun.xml":
            staged_path.write_bytes(b"incomplete")
            raise subprocess.TimeoutExpired(command, 35)
        staged_path.write_bytes(staged_path.name.encode())
        return {"status": "completed"}

    monkeypatch.setattr(load_mcp_module("mcp_transfer_ports"), "run_process", fetch)
    local_dir = tmp_path / "collected"
    result = load_mcp_module('mcp_project_analysis_ports')._project_facade_collect_vasp_read_only_outputs(
        arguments={"target": "default", "timeout_seconds": 35},
        project_root=tmp_path,
        local_dir=local_dir,
        remote_workdir=remote_workdir,
        expected_artifacts=list(hashes),
    )["result"]

    verified = {entry["name"]: entry["local_sha256"] for entry in result["artifacts"]}
    if xml_times_out:
        assert result["status"] == "blocked"
        assert result["blockers"] == ["vasp_artifact_transfer_timeout:vasprun.xml"]
        assert verified == {"OUTCAR": hashes["OUTCAR"]}
        xml_transfer = result["transfers"][1]
        assert xml_transfer["status"] == "timeout"
        assert xml_transfer["timeout_seconds"] == 35
        assert xml_transfer["artifacts"] == []
        assert not (local_dir / "vasprun.xml").exists()
    else:
        assert result["status"] == "collected"
        assert verified == hashes


def test_remote_rsync_requires_exact_file_ticket_before_transport(
    monkeypatch: Any, tmp_path: Path
) -> None:
    server = import_mcp_server()
    source = tmp_path / "input.dat"
    source.write_text("payload", encoding="utf-8")
    destination = "yzw-cluster:/home/gengzi/yzw/security/rsync/input.dat"
    resources = {"nodes": 1}
    expected_artifacts = ["input.dat"]
    candidate = server.canonical_remote_mutation_command(
        "remote_rsync",
        target="yzw-cluster",
        source=str(source.resolve()),
        destination=destination,
        args=["-avz"],
        workdir=str(tmp_path.resolve()),
        timeout_seconds=60,
        resources=resources,
        expected_artifacts=expected_artifacts,
    )
    ticket = write_ticket(
        tmp_path / "rsync.yaml",
        command=candidate,
        scope="/home/gengzi/yzw/security/rsync",
        expected_artifacts=expected_artifacts,
    )
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(
        load_mcp_module("mcp_transfer_ports"),
        "run_process",
        lambda **kwargs: calls.append(kwargs) or {"status": "completed"},
    )
    base = {
        "target": "default",
        "source": str(source),
        "destination": destination,
        "args": ["-avz"],
        "workdir": str(tmp_path),
        "timeout_seconds": 60,
        "resources": resources,
        "expected_outputs": expected_artifacts,
    }

    missing = server.remote_rsync(base)
    inline = server.remote_rsync({**base, "authorization_ticket": "inline-secret"})
    wrong_args = server.remote_rsync(
        {**base, "args": ["-az"], "authorization_ticket_path": str(ticket)}
    )
    wrong_destination = server.remote_rsync(
        {
            **base,
            "destination": "yzw-cluster:/home/gengzi/yzw/security/rsync/other.dat",
            "authorization_ticket_path": str(ticket),
        }
    )

    for payload in [missing, inline, wrong_args, wrong_destination]:
        assert payload["status"] == "BLOCK"
    assert "authorization_ticket_required" in missing["blockers"]
    assert "authorization_ticket_path_required" in inline["blockers"]
    assert "authorization_command_not_allowed" in wrong_args["blockers"]
    assert "authorization_command_not_allowed" in wrong_destination["blockers"]
    assert calls == []

    sensitive_source = "yzw-cluster:/home/gengzi/yzw/security/rsync/WAVECAR"
    sensitive_candidate = server.canonical_remote_mutation_command(
        "remote_rsync",
        target="yzw-cluster",
        source=sensitive_source,
        destination=str((tmp_path / "WAVECAR").resolve()),
        args=["-avz"],
        workdir=str(tmp_path.resolve()),
        timeout_seconds=60,
        resources=resources,
        expected_artifacts=expected_artifacts,
    )
    sensitive_ticket = write_ticket(
        tmp_path / "rsync-sensitive.yaml",
        command=sensitive_candidate,
        scope="/home/gengzi/yzw/security/rsync",
        expected_artifacts=expected_artifacts,
    )
    sensitive = server.remote_rsync(
        {
            **base,
            "source": sensitive_source,
            "destination": str(tmp_path / "WAVECAR"),
            "authorization_ticket_path": str(sensitive_ticket),
        }
    )

    assert sensitive["status"] == "BLOCK"
    assert "remote_sensitive_content_forbidden" in sensitive["blockers"]
    assert calls == []

    allowed = server.remote_rsync({**base, "authorization_ticket_path": str(ticket)})

    assert allowed["status"] == "completed"
    assert len(calls) == 1


@pytest.mark.parametrize(
    ("handler_name", "arguments", "command_bindings"),
    [
        (
            "remote_rsync",
            {
                "source": "yzw-cluster:/home/gengzi/yzw/security/generic-read/OUTCAR",
                "destination": "downloaded-OUTCAR",
                "args": ["-avz"],
            },
            {"args": ["-avz"]},
        ),
        (
            "remote_rclone",
            {
                "subcommand": "copy",
                "source": "yzw-cluster:/home/gengzi/yzw/security/generic-read/OUTCAR",
                "destination": "downloaded-OUTCAR",
                "args": [],
            },
            {"subcommand": "copy", "args": []},
        ),
    ],
)
def test_generic_transfer_remote_read_requires_guarded_transfer_get(
    monkeypatch: Any,
    tmp_path: Path,
    handler_name: str,
    arguments: dict[str, Any],
    command_bindings: dict[str, Any],
) -> None:
    server = import_mcp_server()
    resources = {"nodes": 1}
    expected_artifacts = ["OUTCAR"]
    source = str(arguments["source"])
    destination = str((tmp_path / str(arguments["destination"])).resolve())
    candidate = server.canonical_remote_mutation_command(
        handler_name,
        target="yzw-cluster",
        source=source,
        destination=destination,
        workdir=str(tmp_path.resolve()),
        timeout_seconds=60,
        resources=resources,
        expected_artifacts=expected_artifacts,
        **command_bindings,
    )
    ticket = write_ticket(
        tmp_path / f"{handler_name}-remote-read.yaml",
        command=candidate,
        scope="/home/gengzi/yzw/security/generic-read",
        expected_artifacts=expected_artifacts,
    )
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(
        load_mcp_module("mcp_transfer_ports"),
        "run_process",
        lambda **kwargs: calls.append(kwargs) or {"status": "completed"},
    )

    payload = getattr(server, handler_name)(
        {
            "target": "default",
            **arguments,
            "destination": destination,
            "workdir": str(tmp_path),
            "timeout_seconds": 60,
            "resources": resources,
            "expected_outputs": expected_artifacts,
            "authorization_ticket_path": str(ticket),
        }
    )

    assert payload["status"] == "BLOCK"
    assert "generic_remote_read_requires_remote_transfer_get" in payload["blockers"]
    assert calls == []


def test_sftp_get_requires_guarded_transfer_get_before_transport(
    monkeypatch: Any, tmp_path: Path
) -> None:
    server = import_mcp_server()
    batch_lines = [f"get /home/gengzi/yzw/security/generic-read/OUTCAR {tmp_path / 'OUTCAR'}"]
    candidate = server.canonical_remote_mutation_command(
        "remote_sftp_batch",
        target="yzw-cluster",
        batch_lines=batch_lines,
        timeout_seconds=60,
        resources={"nodes": 1},
        expected_artifacts=["OUTCAR"],
    )
    ticket = write_ticket(
        tmp_path / "sftp-remote-read.yaml",
        command=candidate,
        scope="/home/gengzi/yzw/security/generic-read",
        expected_artifacts=["OUTCAR"],
    )
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(
        load_mcp_module("mcp_transfer_ports"),
        "run_process",
        lambda **kwargs: calls.append(kwargs) or {"status": "completed"},
    )

    payload = server.remote_sftp_batch(
        {
            "target": "default",
            "batch_lines": batch_lines,
            "timeout_seconds": 60,
            "resources": {"nodes": 1},
            "expected_outputs": ["OUTCAR"],
            "authorization_ticket_path": str(ticket),
        }
    )

    assert payload["status"] == "BLOCK"
    assert "generic_remote_read_requires_remote_transfer_get" in payload["blockers"]
    assert calls == []


def test_remote_sftp_batch_requires_exact_ticket_and_known_remote_paths(
    monkeypatch: Any, tmp_path: Path
) -> None:
    server = import_mcp_server()
    batch_lines = ["put /tmp/input.dat /home/gengzi/yzw/security/sftp/input.dat"]
    resources = {"nodes": 1}
    expected_artifacts = ["input.dat"]
    candidate = server.canonical_remote_mutation_command(
        "remote_sftp_batch",
        target="yzw-cluster",
        batch_lines=batch_lines,
        timeout_seconds=60,
        resources=resources,
        expected_artifacts=expected_artifacts,
    )
    ticket = write_ticket(
        tmp_path / "sftp.yaml",
        command=candidate,
        scope="/home/gengzi/yzw/security/sftp",
        expected_artifacts=expected_artifacts,
    )
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(
        load_mcp_module("mcp_transfer_ports"),
        "run_process",
        lambda **kwargs: calls.append(kwargs) or {"status": "completed"},
    )
    base = {
        "target": "default",
        "batch_lines": batch_lines,
        "timeout_seconds": 60,
        "resources": resources,
        "expected_outputs": expected_artifacts,
    }

    missing = server.remote_sftp_batch(base)
    inline = server.remote_sftp_batch({**base, "authorization_ticket": "inline-secret"})
    wrong_path = server.remote_sftp_batch(
        {
            **base,
            "batch_lines": ["put /tmp/input.dat /home/gengzi/yzw/security/sftp/other.dat"],
            "authorization_ticket_path": str(ticket),
        }
    )

    assert missing["status"] == "BLOCK"
    assert inline["status"] == "BLOCK"
    assert wrong_path["status"] == "BLOCK"
    assert "authorization_ticket_required" in missing["blockers"]
    assert "authorization_ticket_path_required" in inline["blockers"]
    assert "authorization_command_not_allowed" in wrong_path["blockers"]
    assert calls == []

    forbidden_lines = ["!rm -rf /home/gengzi/yzw/security/sftp"]
    forbidden_candidate = server.canonical_remote_mutation_command(
        "remote_sftp_batch",
        target="yzw-cluster",
        batch_lines=forbidden_lines,
        timeout_seconds=60,
        resources=resources,
        expected_artifacts=expected_artifacts,
    )
    forbidden_ticket = write_ticket(
        tmp_path / "sftp-forbidden.yaml",
        command=forbidden_candidate,
        scope="/home/gengzi/yzw/security/sftp",
        expected_artifacts=expected_artifacts,
    )
    forbidden = server.remote_sftp_batch(
        {
            **base,
            "batch_lines": forbidden_lines,
            "authorization_ticket_path": str(forbidden_ticket),
        }
    )

    assert forbidden["status"] == "BLOCK"
    assert "sftp_batch_command_forbidden" in forbidden["blockers"]
    assert calls == []

    sensitive_lines = ["get /home/gengzi/yzw/security/sftp/WAVECAR /tmp/WAVECAR"]
    sensitive_candidate = server.canonical_remote_mutation_command(
        "remote_sftp_batch",
        target="yzw-cluster",
        batch_lines=sensitive_lines,
        timeout_seconds=60,
        resources=resources,
        expected_artifacts=expected_artifacts,
    )
    sensitive_ticket = write_ticket(
        tmp_path / "sftp-sensitive.yaml",
        command=sensitive_candidate,
        scope="/home/gengzi/yzw/security/sftp",
        expected_artifacts=expected_artifacts,
    )
    sensitive = server.remote_sftp_batch(
        {
            **base,
            "batch_lines": sensitive_lines,
            "authorization_ticket_path": str(sensitive_ticket),
        }
    )

    assert sensitive["status"] == "BLOCK"
    assert "remote_sensitive_content_forbidden" in sensitive["blockers"]
    assert calls == []

    allowed = server.remote_sftp_batch({**base, "authorization_ticket_path": str(ticket)})

    assert allowed["status"] == "completed"
    assert len(calls) == 1


def test_remote_rclone_requires_exact_file_ticket_before_transport(
    monkeypatch: Any, tmp_path: Path
) -> None:
    server = import_mcp_server()
    source = tmp_path / "input.dat"
    source.write_text("payload", encoding="utf-8")
    destination = "yzw-cluster:/home/gengzi/yzw/security/rclone/input.dat"
    resources = {"nodes": 1}
    expected_artifacts = ["input.dat"]
    candidate = server.canonical_remote_mutation_command(
        "remote_rclone",
        target="yzw-cluster",
        subcommand="copy",
        source=str(source.resolve()),
        destination=destination,
        args=["--checksum"],
        workdir=str(tmp_path.resolve()),
        timeout_seconds=60,
        resources=resources,
        expected_artifacts=expected_artifacts,
    )
    ticket = write_ticket(
        tmp_path / "rclone.yaml",
        command=candidate,
        scope="/home/gengzi/yzw/security/rclone",
        expected_artifacts=expected_artifacts,
    )
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(
        load_mcp_module("mcp_transfer_ports"),
        "run_process",
        lambda **kwargs: calls.append(kwargs) or {"status": "completed"},
    )
    base = {
        "target": "default",
        "subcommand": "copy",
        "source": str(source),
        "destination": destination,
        "args": ["--checksum"],
        "workdir": str(tmp_path),
        "timeout_seconds": 60,
        "resources": resources,
        "expected_outputs": expected_artifacts,
    }

    missing = server.remote_rclone(base)
    inline = server.remote_rclone({**base, "authorization_ticket": "inline-secret"})
    wrong_subcommand = server.remote_rclone(
        {**base, "subcommand": "move", "authorization_ticket_path": str(ticket)}
    )

    assert missing["status"] == "BLOCK"
    assert inline["status"] == "BLOCK"
    assert wrong_subcommand["status"] == "BLOCK"
    assert "authorization_ticket_required" in missing["blockers"]
    assert "authorization_ticket_path_required" in inline["blockers"]
    assert "authorization_command_not_allowed" in wrong_subcommand["blockers"]
    assert calls == []

    sensitive_source = "yzw-cluster:/home/gengzi/yzw/security/rclone/WAVECAR"
    sensitive_candidate = server.canonical_remote_mutation_command(
        "remote_rclone",
        target="yzw-cluster",
        subcommand="copy",
        source=sensitive_source,
        destination=str((tmp_path / "WAVECAR").resolve()),
        args=["--checksum"],
        workdir=str(tmp_path.resolve()),
        timeout_seconds=60,
        resources=resources,
        expected_artifacts=expected_artifacts,
    )
    sensitive_ticket = write_ticket(
        tmp_path / "rclone-sensitive.yaml",
        command=sensitive_candidate,
        scope="/home/gengzi/yzw/security/rclone",
        expected_artifacts=expected_artifacts,
    )
    sensitive = server.remote_rclone(
        {
            **base,
            "source": sensitive_source,
            "destination": str(tmp_path / "WAVECAR"),
            "authorization_ticket_path": str(sensitive_ticket),
        }
    )

    assert sensitive["status"] == "BLOCK"
    assert "remote_sensitive_content_forbidden" in sensitive["blockers"]
    assert calls == []

    allowed = server.remote_rclone({**base, "authorization_ticket_path": str(ticket)})

    assert allowed["status"] == "completed"
    assert len(calls) == 1


def test_remote_pack_requires_exact_ticket_and_canonical_remote_destination(
    monkeypatch: Any, tmp_path: Path
) -> None:
    server = import_mcp_server()
    workdir = "/home/gengzi/yzw/security/pack"
    archive_path = f"{workdir}/bundle.tgz"
    paths = ["OUTCAR", "OSZICAR"]
    resources = {"nodes": 1}
    expected_artifacts = ["bundle.tgz"]
    candidate = server.canonical_remote_mutation_command(
        "remote_pack",
        target="yzw-cluster",
        archive_path=archive_path,
        paths=paths,
        workdir=workdir,
        timeout_seconds=60,
        resources=resources,
        expected_artifacts=expected_artifacts,
    )
    ticket = write_ticket(
        tmp_path / "pack.yaml",
        command=candidate,
        scope=workdir,
        expected_artifacts=expected_artifacts,
    )
    calls: list[dict[str, Any]] = []
    source_resolutions: list[tuple[str, bool]] = []
    resolved_archive = {"value": archive_path}

    def fake_resolve_destination(
        _target: str | None, _path: str, *, timeout_seconds: int, **_kwargs: Any
    ) -> dict[str, Any]:
        return {"status": "completed", "path": resolved_archive["value"]}

    def fake_resolve_source(
        _target: str | None,
        path: str,
        *,
        timeout_seconds: int,
        scan_descendants: bool = True,
        **_kwargs: Any,
    ) -> dict[str, Any]:
        source_resolutions.append((path, scan_descendants))
        return {"status": "completed", "path": path}

    monkeypatch.setattr(
        __import__("mcp_transfer"),
        "resolve_remote_transfer_destination",
        fake_resolve_destination,
        raising=False,
    )
    monkeypatch.setattr(__import__("mcp_transfer"), "resolve_remote_transfer_source", fake_resolve_source)
    monkeypatch.setattr(
        load_mcp_module("mcp_transfer_ports"),
        "run_remote_process",
        lambda **kwargs: calls.append(kwargs) or {"status": "completed"},
    )
    base = {
        "target": "default",
        "archive_path": archive_path,
        "paths": paths,
        "workdir": workdir,
        "timeout_seconds": 60,
        "resources": resources,
        "expected_outputs": expected_artifacts,
    }

    missing = server.remote_pack(base)
    inline = server.remote_pack({**base, "authorization_ticket": "inline-secret"})
    wrong_paths = server.remote_pack(
        {**base, "paths": ["OUTCAR"], "authorization_ticket_path": str(ticket)}
    )

    assert missing["status"] == "BLOCK"
    assert inline["status"] == "BLOCK"
    assert wrong_paths["status"] == "BLOCK"
    assert "authorization_ticket_required" in missing["blockers"]
    assert "authorization_ticket_path_required" in inline["blockers"]
    assert "authorization_command_not_allowed" in wrong_paths["blockers"]
    assert calls == []

    sensitive_candidate = server.canonical_remote_mutation_command(
        "remote_pack",
        target="yzw-cluster",
        archive_path=archive_path,
        paths=["WAVECAR"],
        workdir=workdir,
        timeout_seconds=60,
        resources=resources,
        expected_artifacts=expected_artifacts,
    )
    sensitive_ticket = write_ticket(
        tmp_path / "pack-sensitive.yaml",
        command=sensitive_candidate,
        scope=workdir,
        expected_artifacts=expected_artifacts,
    )
    sensitive = server.remote_pack(
        {
            **base,
            "paths": ["WAVECAR"],
            "authorization_ticket_path": str(sensitive_ticket),
        }
    )

    assert sensitive["status"] == "BLOCK"
    assert "remote_sensitive_content_forbidden" in sensitive["blockers"]
    assert calls == []

    resolved_archive["value"] = "/etc/bundle.tgz"
    canonical_escape = server.remote_pack({**base, "authorization_ticket_path": str(ticket)})

    assert canonical_escape["status"] == "BLOCK"
    assert "remote_path_outside_configured_root" in canonical_escape["blockers"]
    assert calls == []

    resolved_archive["value"] = archive_path
    source_resolutions.clear()
    allowed = server.remote_pack({**base, "authorization_ticket_path": str(ticket)})

    assert allowed["status"] == "completed"
    assert allowed["resolved_archive_path"] == archive_path
    assert source_resolutions == [
        (workdir, False),
        (f"{workdir}/OUTCAR", True),
        (f"{workdir}/OSZICAR", True),
    ]
    assert len(calls) == 1


def test_remote_collect_gaussian_outputs_gates_and_forwards_file_ticket(
    monkeypatch: Any, tmp_path: Path
) -> None:
    server = import_mcp_server()
    remote_workdir = "/home/gengzi/yzw/security/gaussian-collect"
    local_dir = tmp_path / "collected"
    artifact_names = ["*.log"]
    resources = {"nodes": 1}
    candidate = server.canonical_remote_mutation_command(
        "remote_collect_gaussian_outputs",
        backend="remote",
        target="yzw-cluster",
        remote_workdir=remote_workdir,
        local_dir=str(local_dir.resolve()),
        artifact_names=artifact_names,
        recursive=False,
        timeout_seconds=60,
        resources=resources,
        expected_artifacts=artifact_names,
    )
    remote_archive = f"{remote_workdir}/chem_compute_gaussian_artifacts.tgz"
    pack_candidate = server.canonical_remote_mutation_command(
        "remote_pack",
        target="yzw-cluster",
        archive_path=remote_archive,
        paths=["job.log"],
        workdir=remote_workdir,
        timeout_seconds=60,
        resources=resources,
        expected_artifacts=["chem_compute_gaussian_artifacts.tgz"],
    )
    ticket = write_ticket(
        tmp_path / "gaussian-collect.yaml",
        command=[candidate, pack_candidate],
        scope=remote_workdir,
        expected_artifacts=[*artifact_names, "chem_compute_gaussian_artifacts.tgz"],
    )
    execution_calls: list[dict[str, Any]] = []
    get_calls: list[dict[str, Any]] = []

    def fake_resolve(
        _target: str | None,
        path: str,
        *,
        timeout_seconds: int,
        scan_descendants: bool = True,
        **_kwargs: Any,
    ) -> dict[str, Any]:
        return {"status": "completed", "path": path}

    def fake_remote_process(**kwargs: Any) -> dict[str, Any]:
        execution_calls.append(kwargs)
        stdout = "job.log\n" if kwargs["tool_id"] == "remote-list-gaussian-artifacts" else ""
        return {"status": "completed", "stdout": stdout}

    def fake_transfer_get(arguments: dict[str, Any]) -> dict[str, Any]:
        get_calls.append(arguments)
        artifact = tmp_path / "job.log"
        artifact.write_text("Normal termination of Gaussian 16\n", encoding="utf-8")
        with tarfile.open(arguments["local_path"], "w:gz") as archive:
            archive.add(artifact, arcname=artifact.name)
        return {"status": "completed"}

    monkeypatch.setattr(load_mcp_module("mcp_execution_ports"), "resolve_remote_shell_path", fake_resolve)
    monkeypatch.setattr(load_mcp_module("mcp_artifact_collection"), "resolve_remote_transfer_source", fake_resolve)
    monkeypatch.setattr(__import__("mcp_transfer"), "resolve_remote_transfer_source", fake_resolve)
    monkeypatch.setattr(load_mcp_module("mcp_transfer_ports"), "resolve_remote_transfer_destination", fake_resolve)
    monkeypatch.setattr(__import__("mcp_transfer"), "resolve_remote_transfer_destination", fake_resolve)
    monkeypatch.setattr(load_mcp_module("mcp_artifact_collection"), "run_remote_process", fake_remote_process)
    monkeypatch.setattr(load_mcp_module("mcp_transfer_ports"), "run_remote_process", fake_remote_process)
    monkeypatch.setattr(load_mcp_module("mcp_artifact_collection"), "remote_transfer_get", fake_transfer_get)
    base = {
        "backend": "remote",
        "target": "default",
        "remote_workdir": remote_workdir,
        "local_dir": str(local_dir),
        "artifact_names": artifact_names,
        "recursive": False,
        "timeout_seconds": 60,
        "resources": resources,
    }

    missing = server.remote_collect_gaussian_outputs(base)
    inline = server.remote_collect_gaussian_outputs(
        {**base, "authorization_ticket": "inline-secret"}
    )

    assert missing["status"] == "BLOCK"
    assert inline["status"] == "BLOCK"
    assert "authorization_ticket_required" in missing["blockers"]
    assert "authorization_ticket_path_required" in inline["blockers"]
    assert execution_calls == []
    assert get_calls == []

    allowed = server.remote_collect_gaussian_outputs(
        {**base, "authorization_ticket_path": str(ticket)}
    )

    assert allowed["status"] == "ok"
    assert [call["tool_id"] for call in execution_calls] == [
        "remote-list-gaussian-artifacts",
        "tar",
    ]
    assert len(get_calls) == 1
    assert get_calls[0]["allowed_local_root"] == str(local_dir.resolve())


def test_remote_cancel_gaussian_job_binds_exact_scheduler_job(
    monkeypatch: Any, tmp_path: Path
) -> None:
    server = import_mcp_server()
    resources = {"nodes": 1}
    remote_workdir = "/home/gengzi/yzw/security/cancel/run-41546"
    candidate = server.canonical_remote_mutation_command(
        "remote_scheduler",
        scheduler_command="scancel",
        args=["41546"],
        workdir=remote_workdir,
        timeout_seconds=60,
        resources=resources,
        expected_artifacts=[],
    )
    ticket = write_ticket(
        tmp_path / "cancel.yaml",
        command=candidate,
        scope=remote_workdir,
    )
    scheduler_calls: list[dict[str, Any]] = []
    monkeypatch.setattr(
        load_mcp_module("mcp_execution_ports"),
        "run_remote_process",
        lambda **kwargs: scheduler_calls.append(kwargs) or {"status": "completed"},
    )
    base = {
        "target": "default",
        "scheduler": "slurm",
        "job_id": "41546",
        "remote_workdir": remote_workdir,
        "timeout_seconds": 60,
        "resources": resources,
    }

    missing = server.remote_cancel_own_gaussian_job(base)
    inline = server.remote_cancel_own_gaussian_job(
        {**base, "authorization_ticket": "inline-secret"}
    )
    wrong_job = server.remote_cancel_own_gaussian_job(
        {**base, "job_id": "99999", "authorization_ticket_path": str(ticket)}
    )

    assert missing["status"] == "BLOCK"
    assert inline["status"] == "BLOCK"
    assert wrong_job["status"] == "BLOCK"
    assert "authorization_ticket_required" in missing["blockers"]
    assert "authorization_ticket_path_required" in inline["blockers"]
    assert "authorization_command_not_allowed" in wrong_job["blockers"]
    assert scheduler_calls == []

    allowed = server.remote_cancel_own_gaussian_job(
        {**base, "authorization_ticket_path": str(ticket)}
    )

    assert allowed["status"] == "cancelled"
    assert len(scheduler_calls) == 1
    assert scheduler_calls[0]["remote_command"] == "'scancel' '41546'"


def test_remote_gaussian_scratch_check_is_read_only(monkeypatch: Any) -> None:
    server = import_mcp_server()
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(
        load_mcp_module("mcp_gaussian_observation"),
        "run_remote_process",
        lambda **kwargs: calls.append(kwargs) or {"status": "completed"},
    )

    payload = server.remote_gaussian_scratch_check(
        {
            "target": "default",
            "scratch_path": "/home/gengzi/yzw/security/scratch",
            "timeout_seconds": 60,
        }
    )

    assert payload["status"] == "ok"
    assert len(calls) == 1
    command = calls[0]["remote_command"]
    assert "mkdir -p" not in command
    assert "set -euo pipefail" in command
    assert 'test -d "$scratch"' in command
    assert 'test -w "$scratch"' in command


def test_remote_checksum_confines_remote_hashes_to_safe_configured_paths(
    monkeypatch: Any,
) -> None:
    server = import_mcp_server()
    safe_path = "/home/gengzi/yzw/security/hash/result.log"
    resolved = {"value": safe_path}
    guard_calls: list[str] = []
    checksum_calls: list[dict[str, Any]] = []

    def fake_resolve(
        _target: str | None, path: str, *, timeout_seconds: int, **_kwargs: Any
    ) -> dict[str, Any]:
        guard_calls.append(path)
        return {"status": "completed", "path": resolved["value"]}

    monkeypatch.setattr(__import__("mcp_transfer"), "resolve_remote_transfer_source", fake_resolve)
    monkeypatch.setattr(
        load_mcp_module("mcp_transfer_ports"),
        "run_remote_process",
        lambda **kwargs: (
            checksum_calls.append(kwargs)
            or {"status": "completed", "stdout": "abc123  result.log\n"}
        ),
    )
    base = {
        "target": "default",
        "location": "remote",
        "path": safe_path,
        "algorithm": "sha256",
        "timeout_seconds": 60,
    }

    outside = server.remote_checksum({**base, "path": "/etc/passwd"})
    sensitive = server.remote_checksum({**base, "path": "/home/gengzi/yzw/security/hash/PoTcAr"})

    assert outside["status"] == "BLOCK"
    assert "remote_path_outside_configured_root" in outside["blockers"]
    assert sensitive["status"] == "BLOCK"
    assert "remote_sensitive_content_forbidden" in sensitive["blockers"]
    assert guard_calls == []
    assert checksum_calls == []

    resolved["value"] = "/etc/passwd"
    canonical_escape = server.remote_checksum(base)

    assert canonical_escape["status"] == "BLOCK"
    assert "remote_path_outside_configured_root" in canonical_escape["blockers"]
    assert guard_calls == [safe_path]
    assert checksum_calls == []

    resolved["value"] = safe_path
    allowed = server.remote_checksum(base)

    assert allowed["status"] == "completed"
    assert allowed["requested_remote_path"] == safe_path
    assert allowed["resolved_remote_path"] == safe_path
    assert (
        checksum_calls[0]["remote_command"]
        == "'sha256sum' '/home/gengzi/yzw/security/hash/result.log'"
    )


def test_remote_gaussian_hash_check_reuses_safe_remote_checksum_policy(
    monkeypatch: Any,
) -> None:
    server = import_mcp_server()
    checksum_calls: list[dict[str, Any]] = []

    def fake_checksum(arguments: dict[str, Any]) -> dict[str, Any]:
        checksum_calls.append(arguments)
        return {
            "status": "BLOCK",
            "blockers": ["remote_sensitive_content_forbidden"],
        }

    monkeypatch.setattr(
        load_mcp_module("mcp_execution_ports"),
        "resolve_remote_shell_path",
        lambda _target, path, *, timeout_seconds, **_kwargs: {"status": "completed", "path": path},
    )
    monkeypatch.setattr(load_mcp_module("mcp_transfer_ports"), "remote_checksum", fake_checksum)

    payload = server.remote_gaussian_hash_check(
        {
            "backend": "remote",
            "target": "default",
            "path": "/home/gengzi/yzw/security/hash/POTCAR",
            "algorithm": "sha256",
            "timeout_seconds": 60,
        }
    )

    assert payload["status"] == "BLOCK"
    assert payload["blockers"] == ["remote_sensitive_content_forbidden"]
    assert len(checksum_calls) == 1
    assert checksum_calls[0]["path"] == "/home/gengzi/yzw/security/hash/POTCAR"


def test_hash_collection_wrapper_gates_and_forwards_remote_archive_authorization(
    monkeypatch: Any, tmp_path: Path
) -> None:
    server = import_mcp_server()
    source_dir = "/home/gengzi/yzw/security/hash-collect"
    local_dir = tmp_path / "collected"
    manifest_path = local_dir / "artifact_manifest.json"
    artifact_names = ["OUTCAR"]
    resources = {"nodes": 1}
    candidate = server.canonical_remote_mutation_command(
        "transfer_collect_task_artifacts_with_hash",
        backend="remote",
        target="yzw-cluster",
        source_dir=source_dir,
        local_dir=str(local_dir.resolve()),
        artifact_names=artifact_names,
        manifest_path=str(manifest_path.resolve()),
        timeout_seconds=60,
        resources=resources,
        expected_artifacts=artifact_names,
    )
    ticket = write_ticket(
        tmp_path / "hash-collect.yaml",
        command=candidate,
        scope=source_dir,
        expected_artifacts=artifact_names,
    )
    local_artifact = local_dir / "OUTCAR"
    local_artifact.parent.mkdir(parents=True)
    local_artifact.write_text("OUTCAR bytes\n", encoding="utf-8")
    collect_calls: list[dict[str, Any]] = []
    monkeypatch.setattr(
        load_mcp_module("mcp_vasp_archive_collection"),
        "_remote_collect_vasp_artifacts_impl",
        lambda arguments: (
            collect_calls.append(arguments)
            or {
                "status": "ok",
                "remote_workdir": source_dir,
                "artifacts": [{"name": "OUTCAR", "path": str(local_artifact)}],
            }
        ),
    )
    monkeypatch.setattr(
        load_mcp_module("mcp_artifact_collection"),
        "remote_checksum",
        lambda arguments: {
            "status": "completed",
            "stdout": f"{server.file_sha256(local_artifact)}  {source_dir}/OUTCAR\n",
        },
    )
    base = {
        "backend": "remote",
        "target": "default",
        "source_dir": source_dir,
        "local_dir": str(local_dir),
        "manifest_path": str(manifest_path),
        "artifact_names": artifact_names,
        "timeout_seconds": 60,
        "resources": resources,
    }

    missing = server.transfer_collect_task_artifacts_with_hash(base)
    inline = server.transfer_collect_task_artifacts_with_hash(
        {**base, "authorization_ticket": "inline-secret"}
    )

    assert missing["status"] == "BLOCK"
    assert inline["status"] == "BLOCK"
    assert "authorization_ticket_required" in missing["blockers"]
    assert "authorization_ticket_path_required" in inline["blockers"]
    assert collect_calls == []

    allowed = server.transfer_collect_task_artifacts_with_hash(
        {**base, "authorization_ticket_path": str(ticket)}
    )

    assert allowed["status"] == "ok"
    assert len(collect_calls) == 1
    assert collect_calls[0]["authorization_ticket_path"] == str(ticket)
    assert collect_calls[0]["resources"] == resources


def test_hash_collection_wrapper_uses_one_ticket_through_real_collector(
    monkeypatch: Any, tmp_path: Path
) -> None:
    server = import_mcp_server()
    source_dir = "/home/gengzi/yzw/security/hash-collect-real"
    local_dir = tmp_path / "collected-real"
    manifest_path = local_dir / "artifact_manifest.json"
    artifact_names = ["OUTCAR"]
    resources = {"nodes": 1}
    candidate = server.canonical_remote_mutation_command(
        "transfer_collect_task_artifacts_with_hash",
        backend="remote",
        target="yzw-cluster",
        source_dir=source_dir,
        local_dir=str(local_dir.resolve()),
        artifact_names=artifact_names,
        manifest_path=str(manifest_path.resolve()),
        timeout_seconds=60,
        resources=resources,
        expected_artifacts=artifact_names,
    )
    ticket = write_ticket(
        tmp_path / "hash-collect-real.yaml",
        command=candidate,
        scope=source_dir,
        expected_artifacts=artifact_names,
    )
    remote_calls: list[dict[str, Any]] = []
    transfer_calls: list[dict[str, Any]] = []

    def fake_remote_process(**kwargs: Any) -> dict[str, Any]:
        remote_calls.append(kwargs)
        if kwargs["tool_id"] == "remote-list-vasp-artifacts":
            return {"status": "completed", "stdout": "OUTCAR\n"}
        if kwargs["tool_id"] == "remote-pack-vasp-artifacts":
            return {
                "status": "completed",
                "stdout": f"{source_dir}/.chem_compute_vasp_artifacts.ABC123\n",
            }
        if kwargs["tool_id"] == "sha256sum":
            return {
                "status": "completed",
                "stdout": f"{server.file_sha256(tmp_path / 'OUTCAR')}  {source_dir}/OUTCAR\n",
            }
        return {"status": "completed", "stdout": ""}

    def fake_transfer_get(arguments: dict[str, Any]) -> dict[str, Any]:
        transfer_calls.append(arguments)
        archive = Path(str(arguments["local_path"]))
        archive.parent.mkdir(parents=True, exist_ok=True)
        artifact = tmp_path / "OUTCAR"
        artifact.write_text("vasp output\n", encoding="utf-8")
        with tarfile.open(archive, "w:gz") as handle:
            handle.add(artifact, arcname="OUTCAR")
        return {"status": "completed"}

    monkeypatch.setattr(load_mcp_module("mcp_vasp_archive_collection"), "run_remote_process", fake_remote_process)
    monkeypatch.setattr(load_mcp_module("mcp_transfer_ports"), "run_remote_process", fake_remote_process)
    monkeypatch.setattr(
        load_mcp_module("mcp_artifact_collection"),
        "admit_remote_mutation",
        lambda *args, **kwargs: (
            None,
            {
                "status": "authorized",
                "target": "yzw-cluster",
                "requested_paths": [source_dir],
                "path_scopes": [source_dir],
                "artifact_request": artifact_names,
            },
        ),
    )
    monkeypatch.setattr(
        load_mcp_module("mcp_vasp_archive_collection"),
        "admit_remote_mutation",
        lambda *args, **kwargs: (
            None,
            {
                "status": "authorized",
                "target": "yzw-cluster",
                "requested_paths": [source_dir],
                "path_scopes": [source_dir],
                "artifact_request": artifact_names,
            },
        ),
    )
    monkeypatch.setattr(
        load_mcp_module("mcp_vasp_archive_collection"),
        "resolve_remote_transfer_source",
        lambda _target, path, *, timeout_seconds, scan_descendants=True, **_kwargs: {
            "status": "completed",
            "path": path,
        },
    )
    monkeypatch.setattr(
        __import__("mcp_transfer"),
        "resolve_remote_transfer_source",
        lambda _target, path, *, timeout_seconds, scan_descendants=True, **_kwargs: {
            "status": "completed",
            "path": path,
        },
    )
    monkeypatch.setattr(load_mcp_module("mcp_vasp_archive_collection"), "remote_transfer_get", fake_transfer_get)

    payload = server.transfer_collect_task_artifacts_with_hash(
        {
            "backend": "remote",
            "target": "default",
            "source_dir": source_dir,
            "local_dir": str(local_dir),
            "manifest_path": str(manifest_path),
            "artifact_names": artifact_names,
            "timeout_seconds": 60,
            "resources": resources,
            "authorization_ticket_path": str(ticket),
        }
    )
    assert payload["status"] == "ok"
    assert manifest_path.exists()
    assert payload["artifacts"][0]["name"] == "OUTCAR"
    assert payload["artifacts"][0]["sha256"] == server.file_sha256(local_dir / "OUTCAR")
    assert [call["tool_id"] for call in remote_calls] == [
        "remote-list-vasp-artifacts",
        "remote-pack-vasp-artifacts",
        "remote-cleanup-vasp-artifact-archive",
        "sha256sum",
    ]
    assert len(transfer_calls) == 1
    assert transfer_calls[0]["remote_path"].startswith(source_dir + "/")


def test_hash_collection_blocks_remote_hash_mismatch(monkeypatch: Any, tmp_path: Path) -> None:
    server = import_mcp_server()
    source_dir = "/home/gengzi/yzw/security/hash-mismatch"
    local_dir = tmp_path / "collected-mismatch"
    artifact = local_dir / "OUTCAR"
    artifact.parent.mkdir(parents=True)
    artifact.write_text("local bytes\n", encoding="utf-8")
    manifest_path = local_dir / "artifact_manifest.json"

    monkeypatch.setattr(
        load_mcp_module("mcp_artifact_collection"),
        "admit_remote_mutation",
        lambda *args, **kwargs: (
            None,
            {
                "status": "authorized",
                "target": "yzw-cluster",
                "requested_paths": [source_dir],
                "path_scopes": [source_dir],
                "artifact_request": ["OUTCAR"],
            },
        ),
    )
    monkeypatch.setattr(
        load_mcp_module("mcp_vasp_archive_collection"),
        "_remote_collect_vasp_artifacts_impl",
        lambda arguments: {
            "status": "ok",
            "remote_workdir": source_dir,
            "artifacts": [{"name": "OUTCAR", "path": str(artifact)}],
        },
    )
    monkeypatch.setattr(
        load_mcp_module("mcp_artifact_collection"),
        "remote_checksum",
        lambda arguments: {
            "status": "completed",
            "stdout": f"{'0' * 64}  {source_dir}/OUTCAR\n",
        },
    )

    payload = server.transfer_collect_task_artifacts_with_hash(
        {
            "backend": "remote",
            "target": "default",
            "source_dir": source_dir,
            "local_dir": str(local_dir),
            "manifest_path": str(manifest_path),
            "artifact_names": ["OUTCAR"],
            "timeout_seconds": 60,
            "resources": {"nodes": 1},
            "authorization_ticket_path": str(tmp_path / "authorized.yaml"),
        }
    )

    assert payload["status"] == "BLOCK"
    assert "remote_hash_mismatch:OUTCAR" in payload["blockers"]
    assert not manifest_path.exists()


def test_vasp_collection_keeps_remote_archive_inside_authorized_workdir(
    monkeypatch: Any, tmp_path: Path
) -> None:
    server = import_mcp_server()
    remote_workdir = "/home/gengzi/yzw/security/vasp-collect"
    local_dir = tmp_path / "collected"
    ticket = write_ticket(
        tmp_path / "vasp-collect.yaml",
        command=f"collect_vasp_artifacts remote_workdir={remote_workdir} artifacts=OUTCAR",
        scope=remote_workdir,
        expected_artifacts=["OUTCAR"],
    )
    transfer_calls: list[dict[str, Any]] = []
    remote_calls: list[dict[str, Any]] = []

    def fake_remote_process(**kwargs: Any) -> dict[str, Any]:
        remote_calls.append(kwargs)
        if kwargs["tool_id"] == "remote-list-vasp-artifacts":
            return {"status": "completed", "stdout": "OUTCAR\n"}
        if kwargs["tool_id"] == "remote-pack-vasp-artifacts":
            return {
                "status": "completed",
                "stdout": f"{remote_workdir}/.chem_compute_vasp_artifacts.ABC123\n",
            }
        return {"status": "completed", "stdout": ""}

    def fake_transfer_get(arguments: dict[str, Any]) -> dict[str, Any]:
        transfer_calls.append(arguments)
        artifact = tmp_path / "OUTCAR"
        artifact.write_text("vasp output\n", encoding="utf-8")
        with tarfile.open(arguments["local_path"], "w:gz") as archive:
            archive.add(artifact, arcname=artifact.name)
        return {"status": "completed"}

    monkeypatch.setattr(load_mcp_module("mcp_vasp_archive_collection"), "run_remote_process", fake_remote_process)
    monkeypatch.setattr(
        load_mcp_module("mcp_vasp_archive_collection"),
        "resolve_remote_transfer_source",
        lambda _target, path, *, timeout_seconds, scan_descendants=True, **_kwargs: {
            "status": "completed",
            "path": path,
        },
    )
    monkeypatch.setattr(
        __import__("mcp_transfer"),
        "resolve_remote_transfer_source",
        lambda _target, path, *, timeout_seconds, scan_descendants=True, **_kwargs: {
            "status": "completed",
            "path": path,
        },
    )
    monkeypatch.setattr(load_mcp_module("mcp_vasp_archive_collection"), "remote_transfer_get", fake_transfer_get)

    sensitive_ticket = write_ticket(
        tmp_path / "vasp-collect-sensitive.yaml",
        command=f"collect_vasp_artifacts remote_workdir={remote_workdir} artifacts=WAVECAR",
        scope=remote_workdir,
        expected_artifacts=["WAVECAR"],
    )
    sensitive = server.remote_collect_vasp_artifacts(
        {
            "backend": "remote",
            "target": "default",
            "remote_workdir": remote_workdir,
            "local_dir": str(local_dir),
            "artifact_names": ["WAVECAR"],
            "authorization_ticket_path": str(sensitive_ticket),
            "timeout_seconds": 60,
        }
    )

    assert sensitive["status"] == "BLOCK"
    assert "remote_sensitive_content_forbidden" in sensitive["blockers"]
    assert remote_calls == []
    assert transfer_calls == []

    payload = server.remote_collect_vasp_artifacts(
        {
            "backend": "remote",
            "target": "default",
            "remote_workdir": remote_workdir,
            "local_dir": str(local_dir),
            "artifact_names": ["OUTCAR"],
            "authorization_ticket_path": str(ticket),
            "timeout_seconds": 60,
        }
    )

    assert payload["status"] == "ok"
    assert len(transfer_calls) == 1
    assert transfer_calls[0]["remote_path"].startswith(remote_workdir + "/")
    assert transfer_calls[0]["allowed_local_root"] == str(local_dir.resolve())
    pack_command = next(
        call["remote_command"]
        for call in remote_calls
        if call["tool_id"] == "remote-pack-vasp-artifacts"
    )
    assert "/tmp/chem_compute_vasp_artifacts" not in pack_command
    assert f"{remote_workdir}/.chem_compute_vasp_artifacts" in pack_command


@pytest.mark.parametrize("artifact_name", ["../sibling/OUTCAR", r"\etc\passwd"])
def test_vasp_collection_rejects_artifact_path_traversal_before_transport(
    monkeypatch: Any, tmp_path: Path, artifact_name: str
) -> None:
    server = import_mcp_server()
    remote_workdir = "/home/gengzi/yzw/security/vasp-collect-traversal"
    ticket = write_ticket(
        tmp_path / "vasp-collect-traversal.yaml",
        command=(
            f"collect_vasp_artifacts remote_workdir={remote_workdir} artifacts={artifact_name}"
        ),
        scope=remote_workdir,
        expected_artifacts=[artifact_name],
    )
    remote_calls: list[dict[str, Any]] = []
    transfer_calls: list[dict[str, Any]] = []
    monkeypatch.setattr(
        load_mcp_module("mcp_vasp_archive_collection"),
        "run_remote_process",
        lambda **kwargs: remote_calls.append(kwargs) or {"status": "completed"},
    )
    monkeypatch.setattr(
        load_mcp_module("mcp_vasp_archive_collection"),
        "remote_transfer_get",
        lambda arguments: transfer_calls.append(arguments) or {"status": "completed"},
    )

    payload = server.remote_collect_vasp_artifacts(
        {
            "backend": "remote",
            "target": "default",
            "remote_workdir": remote_workdir,
            "local_dir": str(tmp_path / "collected-traversal"),
            "artifact_names": [artifact_name],
            "authorization_ticket_path": str(ticket),
            "timeout_seconds": 60,
        }
    )

    assert payload["status"] == "BLOCK"
    assert "invalid_artifact_pattern" in payload["blockers"]
    assert remote_calls == []
    assert transfer_calls == []


def test_vasp_collection_rejects_archive_path_escape_before_transfer_or_cleanup(
    monkeypatch: Any, tmp_path: Path
) -> None:
    server = import_mcp_server()
    remote_workdir = "/home/gengzi/yzw/security/vasp-collect-archive"
    escaped_archive = "/home/gengzi/yzw/security/sibling/.chem_compute_vasp_artifacts.BAD123"
    ticket = write_ticket(
        tmp_path / "vasp-collect-archive.yaml",
        command=f"collect_vasp_artifacts remote_workdir={remote_workdir} artifacts=OUTCAR",
        scope=remote_workdir,
        expected_artifacts=["OUTCAR"],
    )
    remote_calls: list[dict[str, Any]] = []
    transfer_calls: list[dict[str, Any]] = []

    def fake_remote_process(**kwargs: Any) -> dict[str, Any]:
        remote_calls.append(kwargs)
        if kwargs["tool_id"] == "remote-list-vasp-artifacts":
            return {"status": "completed", "stdout": "OUTCAR\n"}
        if kwargs["tool_id"] == "remote-pack-vasp-artifacts":
            return {"status": "completed", "stdout": escaped_archive + "\n"}
        return {"status": "completed", "stdout": ""}

    monkeypatch.setattr(load_mcp_module("mcp_vasp_archive_collection"), "run_remote_process", fake_remote_process)
    monkeypatch.setattr(
        load_mcp_module("mcp_vasp_archive_collection"),
        "resolve_remote_transfer_source",
        lambda _target, path, *, timeout_seconds, scan_descendants=True, **_kwargs: {
            "status": "completed",
            "path": path,
        },
    )
    monkeypatch.setattr(
        __import__("mcp_transfer"),
        "resolve_remote_transfer_source",
        lambda _target, path, *, timeout_seconds, scan_descendants=True, **_kwargs: {
            "status": "completed",
            "path": path,
        },
    )
    monkeypatch.setattr(
        load_mcp_module("mcp_vasp_archive_collection"),
        "remote_transfer_get",
        lambda arguments: transfer_calls.append(arguments) or {"status": "completed"},
    )

    payload = server.remote_collect_vasp_artifacts(
        {
            "backend": "remote",
            "target": "default",
            "remote_workdir": remote_workdir,
            "local_dir": str(tmp_path / "collected-archive"),
            "artifact_names": ["OUTCAR"],
            "authorization_ticket_path": str(ticket),
            "timeout_seconds": 60,
        }
    )

    assert payload["status"] == "BLOCK"
    assert "remote_archive_path_outside_workdir" in payload["blockers"]
    assert [call["tool_id"] for call in remote_calls] == [
        "remote-list-vasp-artifacts",
        "remote-pack-vasp-artifacts",
    ]
    assert transfer_calls == []


def test_vasp_collection_rejects_remote_temp_dir_override_before_transport(
    monkeypatch: Any, tmp_path: Path
) -> None:
    server = import_mcp_server()
    remote_workdir = "/home/gengzi/yzw/security/vasp-collect-temp"
    ticket = write_ticket(
        tmp_path / "vasp-collect-temp.yaml",
        command=f"collect_vasp_artifacts remote_workdir={remote_workdir} artifacts=OUTCAR",
        scope=remote_workdir,
        expected_artifacts=["OUTCAR"],
    )
    remote_calls: list[dict[str, Any]] = []
    transfer_calls: list[dict[str, Any]] = []
    monkeypatch.setattr(
        load_mcp_module("mcp_vasp_archive_collection"),
        "run_remote_process",
        lambda **kwargs: remote_calls.append(kwargs) or {"status": "completed", "stdout": ""},
    )
    monkeypatch.setattr(
        load_mcp_module("mcp_vasp_archive_collection"),
        "remote_transfer_get",
        lambda arguments: transfer_calls.append(arguments) or {"status": "completed"},
    )

    payload = server.remote_collect_vasp_artifacts(
        {
            "backend": "remote",
            "target": "default",
            "remote_workdir": remote_workdir,
            "remote_temp_dir": f"{remote_workdir}/override",
            "local_dir": str(tmp_path / "collected-temp"),
            "artifact_names": ["OUTCAR"],
            "authorization_ticket_path": str(ticket),
            "timeout_seconds": 60,
        }
    )

    assert payload["status"] == "BLOCK"
    assert "remote_temp_dir_override_forbidden" in payload["blockers"]
    assert remote_calls == []
    assert transfer_calls == []


def test_remote_transfer_source_guard_scans_sensitive_descendants_and_symlinks() -> None:
    server = import_mcp_server()

    command = server.build_guarded_remote_transfer_source_command(
        "/home/gengzi/yzw/security/source-tree"
    )

    assert "remote_sensitive_content_forbidden" in command
    assert "remote_source_symlink_forbidden" in command
    assert "POTCAR" in command
    assert "WAVECAR" in command
    assert "CHGCAR" in command
    assert "LOCPOT" in command
    assert "AECCAR*" in command
    assert '[ ! -L "$2" ] || transfer_read_block remote_source_symlink_forbidden' in command
    assert 'find "$resolved_source" -mindepth 1 -type l -print -quit' in command
    assert (
        'find "$resolved_source" -mindepth 1 \\( -iname POTCAR -o -iname WAVECAR '
        '-o -iname CHGCAR -o -iname LOCPOT -o -iname "AECCAR*" \\) -print -quit' in command
    )

    container_only = server.build_guarded_remote_transfer_source_command(
        "/home/gengzi/yzw/security/source-tree",
        scan_descendants=False,
    )

    assert 'resolved_source=$(readlink -f -- "$2")' in container_only
    assert 'find "$resolved_source"' not in container_only


@pytest.mark.parametrize(
    ("exit_code", "stderr", "recover", "expected_calls"),
    [
        (255, "Connection closed by 192.0.2.10 port 22\n", True, 2),
        (255, "Connection closed by 192.0.2.10 port 22\n", False, 2),
        (255, "Permission denied (publickey).\n", False, 1),
        (65, "remote_transfer_read_block|remote_source_symlink_forbidden\n", False, 1),
    ],
)
def test_remote_transfer_source_guard_retries_ssh_disconnect_only(
    monkeypatch: Any, exit_code: int, stderr: str, recover: bool, expected_calls: int
) -> None:
    server = import_mcp_server()
    source = "/home/gengzi/yzw/security/OUTCAR"
    calls: list[dict[str, Any]] = []
    failure = {"status": "failed", "exit_code": exit_code, "stdout": "", "stderr": stderr}

    def remote_process(**kwargs: Any) -> dict[str, Any]:
        calls.append(kwargs)
        if recover and len(calls) == 2:
            return {"status": "completed", "exit_code": 0, "stdout": f"{source}\n"}
        return failure

    monkeypatch.setattr(load_mcp_module("mcp_transfer_ports"), "run_remote_process", remote_process)
    result = server.resolve_remote_transfer_source("default", source)

    assert len(calls) == expected_calls
    if recover:
        assert result["status"] == "completed"
        assert result["path"] == source
        assert calls[0]["remote_command"] == calls[1]["remote_command"]
        assert calls[1]["side_effect_level"] == "P0_readonly"
    else:
        assert result == {**failure, "path": None}


def test_posix_process_tree_termination_targets_process_group(monkeypatch: Any) -> None:
    mcp_path = str(ROOT / "tools" / "mcp")
    if mcp_path not in sys.path:
        sys.path.insert(0, mcp_path)
    import chem_mcp_shared as shared

    calls: list[tuple[int, int]] = []
    monkeypatch.setattr(shared.os, "name", "posix")
    monkeypatch.setattr(shared.os, "getpgid", lambda pid: pid + 100, raising=False)
    monkeypatch.setattr(
        shared.os,
        "killpg",
        lambda pgid, sig: calls.append((pgid, sig)),
        raising=False,
    )

    shared._kill_process_tree(42)

    assert calls == [(142, 9)]


def test_posix_run_process_starts_isolated_process_session(
    monkeypatch: Any,
) -> None:
    mcp_path = str(ROOT / "tools" / "mcp")
    if mcp_path not in sys.path:
        sys.path.insert(0, mcp_path)
    import chem_mcp_shared as shared

    popen_kwargs: dict[str, Any] = {}
    killed: list[int] = []

    class FakeProcess:
        pid = 42
        returncode = -9

        def __init__(self) -> None:
            self.communicate_calls = 0

        def communicate(
            self, input: bytes | None = None, timeout: int | None = None
        ) -> tuple[bytes, bytes]:
            self.communicate_calls += 1
            if self.communicate_calls == 1:
                raise shared.subprocess.TimeoutExpired(cmd=["fake"], timeout=timeout or 1)
            return b"", b""

    def fake_popen(command: list[str], **kwargs: Any) -> FakeProcess:
        popen_kwargs.update(kwargs)
        return FakeProcess()

    monkeypatch.setattr(shared.os, "name", "posix")
    monkeypatch.setattr(shared.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(shared, "_kill_process_tree", lambda pid: killed.append(pid))

    payload = shared.run_process(
        command=["fake"],
        workdir="/tmp",
        timeout_seconds=1,
        expected_outputs=[],
        tool_id="fake",
        env_id="test",
        side_effect_level="P0_readonly",
    )

    assert payload["failure_class"] == "timeout"
    assert payload["execution_location"] == "local_process"
    assert payload["transport"] == "local_subprocess"
    assert payload["target"] is None
    assert payload["client_workdir"] == "/tmp"
    assert payload["transport_receipt"]["status"] == "failed"
    assert payload["transport_receipt"]["observations"] == []
    assert popen_kwargs["start_new_session"] is True
    assert killed == [42]


def test_run_process_rejects_implicit_workdir() -> None:
    mcp_path = str(ROOT / "tools" / "mcp")
    if mcp_path not in sys.path:
        sys.path.insert(0, mcp_path)
    import chem_mcp_shared as shared

    with pytest.raises(ValueError, match="workdir is required"):
        shared.run_process(
            command=["fake"],
            tool_id="fake",
            env_id="test",
            side_effect_level="P0_readonly",
        )


def test_remote_process_replaces_client_workdir_with_remote_transport_receipt(
    monkeypatch: Any,
) -> None:
    mcp_path = str(ROOT / "tools" / "mcp")
    if mcp_path not in sys.path:
        sys.path.insert(0, mcp_path)
    import chem_mcp_shared as shared

    client_workdir = str(ROOT)

    def fake_run_process(**kwargs: Any) -> dict[str, Any]:
        assert kwargs["workdir"] == client_workdir
        return {
            "status": "completed",
            "failure_class": None,
            "tool_id": kwargs["tool_id"],
            "env_id": kwargs["env_id"],
            "workdir": client_workdir,
            "command_preview": kwargs["command"],
            "side_effect_level": kwargs["side_effect_level"],
            "exit_code": 0,
            "stdout": "ok\n",
            "stderr": "",
            "duration_seconds": 0.1,
            "artifacts": [],
            "qualification_boundary": kwargs["qualification_boundary"],
            "can_promote_to_success": False,
        }

    monkeypatch.setattr(shared, "run_process", fake_run_process)

    payload = shared.run_remote_process(
        target="default",
        remote_command="pwd",
        timeout_seconds=5,
        tool_id="remote-test",
        side_effect_level="P3_remote_read",
    )

    assert "workdir" not in payload
    assert payload["execution_location"] == "remote_target"
    assert payload["transport"] == "ssh_command"
    assert payload["target"] == "yzw-cluster"
    assert payload["client_workdir"] == client_workdir
    assert payload["transport_receipt"]["execution_location"] == "remote_target"
    assert payload["transport_receipt"]["target"] == "yzw-cluster"


def remote_snapshot_path_marker(
    *, status: str, resolved_path: str | None = None, failure_class: str | None = None
) -> str:
    encoded_path = resolved_path.encode("utf-8").hex() if resolved_path else ""
    return f"__CHEM_TRANSPORT_PATH_V1__|{status}|{encoded_path}|{failure_class or ''}\n"


def test_generic_remote_snapshot_success_binds_local_materialization(
    tmp_path: Path, monkeypatch: Any
) -> None:
    mcp_path = str(ROOT / "tools" / "mcp")
    if mcp_path not in sys.path:
        sys.path.insert(0, mcp_path)
    import chem_mcp_shared as shared

    source = "/home/gengzi/yzw/vasp/projects/run"
    destination = tmp_path / "snapshot"
    monkeypatch.setattr(
        shared,
        "run_remote_snapshot_process",
        lambda **_kwargs: {
            "status": "completed",
            "failure_class": None,
            "stdout": "",
            "stderr": remote_snapshot_path_marker(status="observed", resolved_path=source),
            "client_workdir": str(ROOT),
        },
    )

    payload = shared.fetch_remote_file_snapshot(
        source_workdir=source,
        filenames=["OUTCAR"],
        target="default",
        destination=destination,
        max_file_bytes=1024,
    )

    assert payload["status"] == "completed"
    assert payload["stderr"] == ""
    assert payload["transport_receipt"]["status"] == "completed"
    observation = payload["transport_receipt"]["observations"][0]
    assert observation["requested_path"] == source
    assert observation["resolved_path"] == source
    assert observation["local_materialization_path"] == str(destination.resolve())


def test_generic_remote_snapshot_failure_strips_path_marker(
    tmp_path: Path, monkeypatch: Any
) -> None:
    mcp_path = str(ROOT / "tools" / "mcp")
    if mcp_path not in sys.path:
        sys.path.insert(0, mcp_path)
    import chem_mcp_shared as shared

    source = "/home/gengzi/yzw/vasp/projects/run"
    marker = remote_snapshot_path_marker(
        status="failed", failure_class="remote_root_resolution_failed"
    )
    monkeypatch.setattr(
        shared,
        "run_remote_snapshot_process",
        lambda **_kwargs: {
            "status": "failed",
            "failure_class": "nonzero_exit",
            "exit_code": 64,
            "stdout": "",
            "stderr": marker + "ssh diagnostic\n",
            "client_workdir": str(ROOT),
        },
    )

    payload = shared.fetch_remote_file_snapshot(
        source_workdir=source,
        filenames=["OUTCAR"],
        target="default",
        destination=tmp_path / "snapshot",
        max_file_bytes=1024,
    )

    assert payload["status"] == "failed"
    assert payload["stderr"] == "ssh diagnostic\n"
    assert "__CHEM_TRANSPORT_PATH_V1__" not in payload["stderr"]
    observation = payload["transport_receipt"]["observations"][0]
    assert observation["status"] == "failed"
    assert observation["error"]["failure_class"] == "remote_root_resolution_failed"


def test_generic_remote_snapshot_required_missing_is_blocked(
    tmp_path: Path, monkeypatch: Any
) -> None:
    mcp_path = str(ROOT / "tools" / "mcp")
    if mcp_path not in sys.path:
        sys.path.insert(0, mcp_path)
    import chem_mcp_shared as shared

    source = "/home/gengzi/yzw/vasp/projects/missing"
    monkeypatch.setattr(
        shared,
        "run_remote_snapshot_process",
        lambda **_kwargs: {
            "status": "failed",
            "failure_class": "nonzero_exit",
            "exit_code": 66,
            "stdout": "",
            "stderr": remote_snapshot_path_marker(
                status="missing", failure_class="remote_workdir_missing"
            ),
        },
    )

    payload = shared.fetch_remote_file_snapshot(
        source_workdir=source,
        filenames=["OUTCAR"],
        target="default",
        destination=tmp_path / "snapshot",
        max_file_bytes=1024,
    )

    assert payload["status"] == "BLOCK"
    assert payload["failure_class"] == "remote_required_workdir_missing"
    assert payload["blockers"] == ["remote_required_workdir_missing"]
    assert payload["transport_receipt"]["observations"][0]["status"] == "missing"


def test_generic_remote_snapshot_decode_failure_keeps_observed_source(
    tmp_path: Path, monkeypatch: Any
) -> None:
    mcp_path = str(ROOT / "tools" / "mcp")
    if mcp_path not in sys.path:
        sys.path.insert(0, mcp_path)
    import chem_mcp_shared as shared

    source = "/home/gengzi/yzw/vasp/projects/run"
    monkeypatch.setattr(
        shared,
        "run_remote_snapshot_process",
        lambda **_kwargs: {
            "status": "completed",
            "failure_class": None,
            "stdout": "__CHEM_FILE__|../OUTCAR|1\nQQ==\n__CHEM_ENDFILE__",
            "stderr": remote_snapshot_path_marker(status="observed", resolved_path=source),
        },
    )

    payload = shared.fetch_remote_file_snapshot(
        source_workdir=source,
        filenames=["OUTCAR"],
        target="default",
        destination=tmp_path / "snapshot",
        max_file_bytes=1024,
    )

    assert payload["status"] == "BLOCK"
    assert payload["failure_class"] == "remote_snapshot_protocol"
    observation = payload["transport_receipt"]["observations"][0]
    assert observation["status"] == "observed"
    assert observation["resolved_path"] == source
    assert observation["local_materialization_path"] is None


def test_generic_remote_snapshot_preflight_blocks_have_receipts(tmp_path: Path) -> None:
    mcp_path = str(ROOT / "tools" / "mcp")
    if mcp_path not in sys.path:
        sys.path.insert(0, mcp_path)
    import chem_mcp_shared as shared

    payloads = [
        shared.fetch_remote_file_snapshot(
            source_workdir="/etc",
            filenames=["OUTCAR"],
            target="default",
            destination=tmp_path / "outside",
            max_file_bytes=1024,
        ),
        shared.fetch_remote_file_snapshot(
            source_workdir="/home/gengzi/yzw/vasp/projects/run",
            filenames=["../OUTCAR"],
            target="default",
            destination=tmp_path / "filename",
            max_file_bytes=1024,
        ),
    ]

    assert [payload["status"] for payload in payloads] == ["BLOCK", "BLOCK"]
    for payload in payloads:
        assert payload["transport_receipt"]["status"] == "blocked"
        assert payload["transport_receipt"]["observations"][0]["status"] == "failed"


@pytest.mark.parametrize("scheduler_command", ["sbatch", "qsub"])
def test_generic_scheduler_submit_is_reserved_for_engine_services(
    monkeypatch: Any, scheduler_command: str
) -> None:
    server = import_mcp_server()
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(
        load_mcp_module("mcp_remote_operations"),
        "run_remote_process",
        lambda **kwargs: calls.append(kwargs) or {"status": "completed"},
    )

    payload = server.remote_scheduler(
        {
            "scheduler_command": scheduler_command,
            "args": ["run.sbatch" if scheduler_command == "sbatch" else "run.pbs"],
            "workdir": "/home/gengzi/yzw/security/submit",
        }
    )

    assert payload["status"] == "BLOCK"
    assert payload["blockers"] == ["engine_specific_submit_required"]
    assert payload["submission_performed"] is False
    assert calls == []


@pytest.mark.parametrize(
    "command",
    [
        "cd /home/gengzi/yzw/security/submit && sbatch run.sbatch",
        "/usr/bin/sbatch /home/gengzi/yzw/security/submit/run.sbatch",
        'bash -lc "sbatch /home/gengzi/yzw/security/submit/run.sbatch"',
        "bash -lc 'qsub /home/gengzi/yzw/security/submit/run.pbs'",
        "x=sbatch; $x /home/gengzi/yzw/security/submit/run.sbatch",
        "qsub /home/gengzi/yzw/security/submit/run.pbs",
    ],
)
def test_generic_remote_shell_cannot_submit_scheduler_jobs(monkeypatch: Any, command: str) -> None:
    server = import_mcp_server()
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(
        load_mcp_module("mcp_remote_operations"),
        "run_remote_process",
        lambda **kwargs: calls.append(kwargs) or {"status": "completed"},
    )

    payload = server.remote_run_shell(
        {
            "command": command,
            "workdir": "/home/gengzi/yzw/security/submit",
        }
    )

    assert payload["status"] == "BLOCK"
    assert payload["blockers"] == ["engine_specific_submit_required"]
    assert payload["submission_performed"] is False
    assert calls == []


@pytest.mark.parametrize("executable", ["sbatch", "qsub"])
def test_generic_module_runner_cannot_submit_scheduler_jobs(
    monkeypatch: Any, executable: str
) -> None:
    server = import_mcp_server()
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(
        load_mcp_module("mcp_remote_operations"),
        "run_remote_process",
        lambda **kwargs: calls.append(kwargs) or {"status": "completed"},
    )

    payload = server.remote_run_with_modules(
        {
            "modules": ["VASP/6.2.1"],
            "executable": executable,
            "args": ["run.sbatch"],
            "workdir": "/home/gengzi/yzw/security/submit",
        }
    )

    assert payload["status"] == "BLOCK"
    assert payload["blockers"] == ["engine_specific_submit_required"]
    assert payload["submission_performed"] is False
    assert calls == []


def test_generic_module_runner_cannot_hide_scheduler_submit_in_shell_args(
    monkeypatch: Any,
) -> None:
    server = import_mcp_server()
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(
        load_mcp_module('mcp_remote_operations'),
        "run_remote_process",
        lambda **kwargs: calls.append(kwargs) or {"status": "completed"},
    )

    payload = server.remote_run_with_modules(
        {
            "modules": ["VASP/6.2.1"],
            "executable": "bash",
            "args": ["-lc", "sbatch run.sbatch"],
            "workdir": "/home/gengzi/yzw/security/submit",
        }
    )

    assert payload["status"] == "BLOCK"
    assert payload["blockers"] == ["engine_specific_submit_required"]
    assert payload["submission_performed"] is False
    assert calls == []


def test_legacy_vasp_staging_is_disabled_before_local_write(tmp_path: Path) -> None:
    server = import_mcp_server()
    source = tmp_path / "source"
    source.mkdir()
    for name in ["INCAR", "KPOINTS", "POSCAR", "POTCAR"]:
        (source / name).write_text(f"{name}\n", encoding="utf-8")
    destination = tmp_path / "destination"
    manifest = tmp_path / "manifest.json"

    payload = server.remote_stage_vasp_input_bundle(
        {
            "backend": "local",
            "local_bundle_dir": str(source),
            "remote_workdir": str(destination),
            "manifest_path": str(manifest),
        }
    )

    assert payload["status"] == "BLOCK"
    assert payload["blockers"] == ["immutable_vasp_staging_service_required"]
    assert payload["submission_performed"] is False
    assert destination.exists() is False
    assert manifest.exists() is False


def test_vasp_materialize_input_bundle_requires_authorization_before_remote_action(
    tmp_path: Path,
) -> None:
    server = import_mcp_server()
    bundle = tmp_path / "vasp-bundle"
    bundle.mkdir()
    for name in ["INCAR", "KPOINTS", "POSCAR", "POTCAR"]:
        (bundle / name).write_text(f"{name}\n", encoding="utf-8")

    payload = server.materialize_vasp_input_bundle(
        {
            "backend": "remote",
            "target": "yzw-cluster",
            "local_bundle_dir": str(bundle),
            "remote_workdir": "/home/gengzi/yzw/security/vasp-stage",
            "manifest_path": str(tmp_path / "manifest.json"),
            "input_bundle_ref": "bundle:vasp-1",
            "input_bundle_manifest_ref": "manifest:vasp-1",
            "input_bundle_gate_ref": "gate:vasp-1",
            "input_bundle_gate_status": "PASS",
        }
    )

    assert payload["status"] == "BLOCK"
    assert payload["blockers"] == ["project_lease_required"]
    assert payload["side_effect_level"] == "P4_remote_file_write"


def test_local_vasp_materialization_readback_binds_all_input_hashes(tmp_path: Path) -> None:
    server = import_mcp_server()
    bundle = tmp_path / "vasp-bundle"
    bundle.mkdir()
    for name in ["INCAR", "KPOINTS", "POSCAR", "POTCAR"]:
        (bundle / name).write_text(f"{name}\n", encoding="utf-8")
    destination = tmp_path / "staged"

    payload = server.materialize_vasp_input_bundle(
        {
            "backend": "local",
            "local_bundle_dir": str(bundle),
            "remote_workdir": str(destination),
            "manifest_path": str(tmp_path / "manifest.json"),
            "input_bundle_ref": "bundle:vasp-1",
            "input_bundle_manifest_ref": "manifest:vasp-1",
            "input_bundle_gate_ref": "gate:vasp-1",
            "input_bundle_gate_status": "PASS",
        }
    )

    assert payload["status"] == "ok"
    assert payload["readback_verified"] is True
    assert payload["materialization_performed"] is True
    assert {item["relative_path"] for item in payload["files"]} == {
        "INCAR",
        "KPOINTS",
        "POSCAR",
        "POTCAR",
    }
    assert all(item["sha256"] == item["expected_sha256"] for item in payload["files"])


def test_local_vasp_materialization_generates_bundle_refs(tmp_path: Path) -> None:
    server = import_mcp_server()
    bundle = tmp_path / "vasp-bundle"
    bundle.mkdir()
    for name in ["INCAR", "KPOINTS", "POSCAR", "POTCAR"]:
        (bundle / name).write_text(f"{name}\n", encoding="utf-8")

    payload = server.materialize_vasp_input_bundle(
        {
            "backend": "local",
            "local_bundle_dir": str(bundle),
            "remote_workdir": str(tmp_path / "staged"),
            "manifest_path": str(tmp_path / "manifest.json"),
        }
    )

    assert payload["status"] == "ok"
    assert payload["readback_verified"] is True
    assert set(payload["input_bundle_refs"]) == {
        "input_bundle_ref",
        "input_bundle_manifest_ref",
        "input_bundle_gate_ref",
    }
    assert all(payload["input_bundle_refs"].values())


def test_local_vasp_materialization_refuses_existing_directory(tmp_path: Path) -> None:
    server = import_mcp_server()
    bundle = tmp_path / "vasp-bundle"
    bundle.mkdir()
    for name in ["INCAR", "KPOINTS", "POSCAR", "POTCAR"]:
        (bundle / name).write_text(f"{name}\n", encoding="utf-8")
    destination = tmp_path / "staged"
    destination.mkdir()
    (destination / "keep.txt").write_text("keep", encoding="utf-8")

    payload = server.materialize_vasp_input_bundle(
        {
            "backend": "local",
            "local_bundle_dir": str(bundle),
            "remote_workdir": str(destination),
            "manifest_path": str(tmp_path / "manifest.json"),
            "input_bundle_ref": "bundle:vasp-1",
            "input_bundle_manifest_ref": "manifest:vasp-1",
            "input_bundle_gate_ref": "gate:vasp-1",
            "input_bundle_gate_status": "PASS",
        }
    )

    assert payload["status"] == "BLOCK"
    assert payload["blockers"] == ["vasp_materialization_existing_content_conflict"]
    assert (destination / "keep.txt").read_text(encoding="utf-8") == "keep"


def test_short_smoke_schema_and_handler_use_fixed_probe_allowlist(
    monkeypatch: Any, tmp_path: Path
) -> None:
    server = import_mcp_server()
    specs = mutation_tool_specs(server)
    command_schema = specs["remote_submit_short_smoke_job"].input_schema["properties"]["command"]
    assert command_schema["enum"] == ["hostname", "whoami"]

    local_calls: list[dict[str, Any]] = []
    remote_calls: list[dict[str, Any]] = []
    monkeypatch.setattr(
        load_mcp_module("mcp_remote_operations"),
        "run_process",
        lambda **kwargs: local_calls.append(kwargs) or {"status": "completed"},
    )
    monkeypatch.setattr(
        load_mcp_module("mcp_remote_operations"),
        "run_remote_process",
        lambda **kwargs: remote_calls.append(kwargs) or {"status": "completed"},
    )

    local_block = server.remote_submit_short_smoke_job(
        {
            "backend": "local",
            "workdir": str(tmp_path),
            "command": "Write-Output arbitrary",
        }
    )
    remote_block = server.remote_submit_short_smoke_job(
        {
            "backend": "remote",
            "workdir": "/home/gengzi/yzw/security/smoke",
            "command": "echo arbitrary",
        }
    )

    assert local_block["blockers"] == ["short_smoke_probe_not_allowed"]
    assert remote_block["blockers"] == ["short_smoke_probe_not_allowed"]
    assert local_calls == []
    assert remote_calls == []


def test_local_short_smoke_runs_fixed_probe_without_powershell(
    monkeypatch: Any, tmp_path: Path
) -> None:
    server = import_mcp_server()
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(
        load_mcp_module("mcp_remote_operations"),
        "run_process",
        lambda **kwargs: calls.append(kwargs) or {"status": "completed"},
    )

    payload = server.remote_submit_short_smoke_job(
        {"backend": "local", "workdir": str(tmp_path), "command": "hostname"}
    )

    assert payload["status"] == "completed"
    assert calls[0]["command"] == ["hostname"]
