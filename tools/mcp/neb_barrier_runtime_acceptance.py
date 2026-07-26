from __future__ import annotations

import argparse
import importlib
import importlib.metadata
import json
import os
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from typing import IO, Any

import anyio
from mcp.client.stdio import stdio_client

from mcp import ClientSession, StdioServerParameters

TOOL_NAME = "vasp_neb_qualify_barrier"
TASK_ID = "TASK-0201"
PROTOCOL_TIMEOUT = timedelta(seconds=120)
SESSION_TIMEOUT_SECONDS = 180
REQUIRED_SOURCE_FILES = (
    "packages/chem_compute_vasp/src/chem_compute_vasp/neb_barrier_qualification.py",
    "tools/mcp/chem_mcp_server.py",
    "tools/mcp/neb_barrier_runtime_acceptance.py",
    "tools/mcp/servers/vasp.py",
)


class NebBarrierAcceptanceError(RuntimeError):
    pass


@dataclass(frozen=True)
class RuntimePaths:
    source_root: Path
    installation_root: Path
    protocol_python: Path
    config_path: Path
    request_path: Path
    git_executable: Path = Path("git")


def _sha256_file(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def _canonical_json_bytes(payload: object) -> bytes:
    return (
        json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n"
    ).encode("utf-8")


def _write_json(path: Path, payload: object, *, exclusive: bool) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = "xb" if exclusive else "wb"
    with path.open(mode) as stream:
        stream.write(_canonical_json_bytes(payload))


def _git(
    source_root: Path,
    git_executable: Path,
    *arguments: str,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(git_executable), *arguments],
        cwd=source_root,
        check=check,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def _package_roots(root: Path) -> tuple[Path, ...]:
    package_root = root / "packages"
    roots = tuple(
        candidate / "src"
        for candidate in sorted(package_root.iterdir(), key=lambda path: path.name)
        if candidate.is_dir() and (candidate / "src").is_dir()
    )
    if not roots:
        raise NebBarrierAcceptanceError(f"package source roots are missing under {package_root}")
    return roots


def _prepend_package_roots(root: Path) -> tuple[Path, ...]:
    roots = _package_roots(root)
    for path in reversed((*roots, root)):
        value = str(path)
        if value not in sys.path:
            sys.path.insert(0, value)
    return roots


def _load_qualification_symbols(root: Path) -> dict[str, Any]:
    _prepend_package_roots(root)
    module = importlib.import_module("chem_compute_vasp.neb_barrier_qualification")
    module_path = Path(module.__file__ or "").resolve()
    if not module_path.is_relative_to(root.resolve()):
        raise NebBarrierAcceptanceError(
            f"qualification module resolved outside requested root: {module_path}"
        )
    return {
        "analysis_type": module.VaspNebBackendAnalysisEvidence,
        "request_type": module.VaspNebBarrierQualificationRequest,
        "qualify": module.qualify_vasp_neb_barrier,
    }


def _build_drift_request(request: Any, analysis_type: Any, request_type: Any) -> Any:
    payload = request.analysis_evidence.model_dump(
        mode="python", exclude={"analysis_id", "content_sha256"}
    )
    energies = list(payload["energies_ev"])
    if len(energies) < 3:
        raise NebBarrierAcceptanceError("NEB drift acceptance requires at least three energies")
    energies[1] = float(energies[1]) + 0.1
    payload["energies_ev"] = tuple(energies)
    drift_analysis = analysis_type.issue(**payload)
    request_payload = request.model_dump(mode="python")
    request_payload["analysis_evidence"] = drift_analysis
    return request_type.model_validate(request_payload)


def _load_request(paths: RuntimePaths, *, installed: bool) -> tuple[Any, Any, dict[str, Any]]:
    symbols = _load_qualification_symbols(
        paths.installation_root if installed else paths.source_root
    )
    raw_request = json.loads(paths.request_path.read_text(encoding="utf-8"))
    request = symbols["request_type"].model_validate(raw_request)
    drift_request = _build_drift_request(
        request,
        symbols["analysis_type"],
        symbols["request_type"],
    )
    return request, drift_request, symbols


def _source_file_hashes(source_root: Path) -> dict[str, str]:
    hashes: dict[str, str] = {}
    for relative_path in REQUIRED_SOURCE_FILES:
        path = source_root / relative_path
        if not path.is_file():
            raise NebBarrierAcceptanceError(f"required source file is missing: {relative_path}")
        hashes[relative_path] = _sha256_file(path)
    return hashes


def _assert_code_snapshot(paths: RuntimePaths, code_commit: str) -> None:
    _git(
        paths.source_root,
        paths.git_executable,
        "cat-file",
        "-e",
        f"{code_commit}^{{commit}}",
    )
    status = _git(paths.source_root, paths.git_executable, "status", "--porcelain").stdout
    if status:
        raise NebBarrierAcceptanceError("source worktree is dirty")
    diff = _git(
        paths.source_root,
        paths.git_executable,
        "diff",
        "--quiet",
        code_commit,
        "--",
        *REQUIRED_SOURCE_FILES,
        check=False,
    )
    if diff.returncode != 0:
        raise NebBarrierAcceptanceError(
            "required source files differ from the authorized code commit"
        )


def build_preflight(paths: RuntimePaths, *, code_commit: str) -> dict[str, Any]:
    blockers: list[str] = []
    source_hashes: dict[str, str] = {}
    request_sha256: str | None = None
    candidate_gate: str | None = None
    drift_gate: str | None = None
    drift_blockers: list[str] = []
    try:
        _assert_code_snapshot(paths, code_commit)
        source_hashes = _source_file_hashes(paths.source_root)
        request_sha256 = _sha256_file(paths.request_path)
        request, drift_request, symbols = _load_request(paths, installed=False)
        candidate = symbols["qualify"](request)
        drift = symbols["qualify"](drift_request)
        candidate_gate = candidate.gate.status.value
        drift_gate = drift.gate.status.value
        drift_blockers = list(drift.gate.blockers)
        if candidate_gate != "pass":
            blockers.append("source_candidate_gate_not_passing")
        if drift_gate != "blocked":
            blockers.append("source_drift_gate_not_blocked")
        if "analysis_energy_observation_mismatch" not in drift_blockers:
            blockers.append("source_drift_blocker_missing")
    except Exception as exc:
        blockers.append(f"source_preflight:{type(exc).__name__}:{exc}")

    config_sha256 = _sha256_file(paths.config_path) if paths.config_path.is_file() else None
    if config_sha256 is None:
        blockers.append("codex_config_missing")
    if not paths.protocol_python.is_file():
        blockers.append("protocol_python_missing")
    if Path(sys.executable).resolve() != paths.protocol_python.resolve():
        blockers.append("preflight_not_running_with_protocol_python")
    if not paths.installation_root.is_dir():
        blockers.append("installation_root_missing")
    manifest_path = paths.installation_root / "install-manifest.json"
    existing_manifest_sha256 = _sha256_file(manifest_path) if manifest_path.is_file() else None
    try:
        mcp_version = importlib.metadata.version("mcp")
    except importlib.metadata.PackageNotFoundError:
        mcp_version = None
        blockers.append("mcp_sdk_missing")

    return {
        "schema_version": "chem_compute_mcp.neb_barrier_preflight.v1",
        "task_id": TASK_ID,
        "status": "pass" if not blockers else "blocked",
        "code_commit": code_commit,
        "source_root": str(paths.source_root.resolve()),
        "installation_root": str(paths.installation_root.resolve()),
        "protocol_python": str(paths.protocol_python.resolve()),
        "protocol_python_sha256": (
            _sha256_file(paths.protocol_python) if paths.protocol_python.is_file() else None
        ),
        "mcp_version": mcp_version,
        "config_path": str(paths.config_path.resolve()),
        "config_sha256": config_sha256,
        "request_path": str(paths.request_path.resolve()),
        "request_sha256": request_sha256,
        "source_file_sha256": source_hashes,
        "existing_install_manifest_sha256": existing_manifest_sha256,
        "candidate_gate_status": candidate_gate,
        "drift_gate_status": drift_gate,
        "drift_blockers": drift_blockers,
        "allowed_operations": [
            "independent_mcp_source_snapshot_update",
            "fresh_compute_router_protocol_acceptance",
            "task_record_write",
        ],
        "prohibited_operations": [
            "codex_config_update",
            "model_api_call",
            "vasp_execution",
            "ssh",
            "slurm",
            "remote_write",
            "scheduler_submit",
            "scientific_success",
            "claim_release",
            "capability_promotion",
        ],
        "blockers": blockers,
    }


def _manifest_audit(paths: RuntimePaths) -> dict[str, Any]:
    manifest_path = paths.installation_root / "install-manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("schema_version") != "chem_compute_mcp.independent_install_manifest.v1":
        raise NebBarrierAcceptanceError("installed manifest schema mismatch")
    if manifest.get("layout") != "self_contained_source_snapshot":
        raise NebBarrierAcceptanceError("installed runtime is not self-contained")
    rows = {
        row["relative_path"]: row
        for row in manifest.get("files", [])
        if isinstance(row, dict) and isinstance(row.get("relative_path"), str)
    }
    audited: dict[str, dict[str, str]] = {}
    for relative_path in REQUIRED_SOURCE_FILES:
        installed_path = paths.installation_root / relative_path
        source_path = paths.source_root / relative_path
        row = rows.get(relative_path)
        if row is None or not installed_path.is_file():
            raise NebBarrierAcceptanceError(
                f"installed manifest is missing required file: {relative_path}"
            )
        installed_sha256 = _sha256_file(installed_path)
        source_sha256 = _sha256_file(source_path)
        if row.get("sha256") != installed_sha256 or installed_sha256 != source_sha256:
            raise NebBarrierAcceptanceError(
                f"installed/source/manifest hash mismatch: {relative_path}"
            )
        audited[relative_path] = {
            "source_sha256": source_sha256,
            "installed_sha256": installed_sha256,
        }
    return {
        "manifest_sha256": _sha256_file(manifest_path),
        "manifest_file_count": manifest.get("file_count"),
        "required_files": audited,
    }


def _installed_server_parameters(paths: RuntimePaths) -> StdioServerParameters:
    roots = _package_roots(paths.installation_root)
    return StdioServerParameters(
        command=str(paths.protocol_python),
        args=[
            str(paths.installation_root / "tools" / "mcp" / "chem_mcp_server.py"),
            "--server",
            "compute",
        ],
        env={
            "CHEM_COMPUTE_INSTALL_ROOT": str(paths.installation_root),
            "OPENBLAS_NUM_THREADS": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONPATH": os.pathsep.join(str(path) for path in (*roots, paths.installation_root)),
        },
        cwd=paths.installation_root,
    )


def _stderr_capture() -> IO[str]:
    return tempfile.TemporaryFile(mode="w+", encoding="utf-8")


def _decode_tool_result(result: Any, *, operation: str) -> dict[str, Any]:
    payload = result.model_dump(mode="json", by_alias=True, exclude_none=True)
    if payload.get("isError") is not False:
        raise NebBarrierAcceptanceError(f"{operation} returned an MCP error")
    content = payload.get("content")
    if not isinstance(content, list) or not content or not isinstance(content[0], dict):
        raise NebBarrierAcceptanceError(f"{operation} returned no text content")
    text = content[0].get("text")
    if not isinstance(text, str):
        raise NebBarrierAcceptanceError(f"{operation} returned invalid text content")
    try:
        decoded = json.loads(text)
    except json.JSONDecodeError as exc:
        raise NebBarrierAcceptanceError(f"{operation} returned invalid JSON") from exc
    if not isinstance(decoded, dict) or payload.get("structuredContent") != decoded:
        raise NebBarrierAcceptanceError(f"{operation} structured content mismatch")
    return decoded


def _validate_discovery(payload: dict[str, Any]) -> dict[str, Any]:
    tools = payload.get("tools")
    if payload.get("status") != "ok" or not isinstance(tools, list):
        raise NebBarrierAcceptanceError("installed VASP tool discovery failed")
    tool = next(
        (row for row in tools if isinstance(row, dict) and row.get("name") == TOOL_NAME),
        None,
    )
    if tool is None:
        raise NebBarrierAcceptanceError("installed NEB barrier tool is missing")
    schema = tool.get("inputSchema")
    if not isinstance(schema, dict) or schema.get("required") != ["request"]:
        raise NebBarrierAcceptanceError("installed NEB barrier tool schema mismatch")
    return {
        "status": "pass",
        "server": payload.get("server"),
        "tool_count": payload.get("tool_count"),
        "tool": TOOL_NAME,
        "required_arguments": schema.get("required"),
    }


def _validate_qualification(payload: dict[str, Any], *, expect_blocked: bool) -> dict[str, Any]:
    expected_status = "blocked" if expect_blocked else "ok"
    if payload.get("status") != expected_status:
        raise NebBarrierAcceptanceError("installed router status mismatch")
    if payload.get("call_status") != "ok" or payload.get("result_status") != expected_status:
        raise NebBarrierAcceptanceError("installed router result status mismatch")
    result = payload.get("result")
    if not isinstance(result, dict) or not isinstance(result.get("gate"), dict):
        raise NebBarrierAcceptanceError("installed qualification result is missing")
    gate = result["gate"]
    expected_gate = "blocked" if expect_blocked else "pass"
    expected_ceiling = "blocked" if expect_blocked else "internal_review_candidate"
    if gate.get("status") != expected_gate:
        raise NebBarrierAcceptanceError("installed qualification gate mismatch")
    if result.get("qualification_ceiling") != expected_ceiling:
        raise NebBarrierAcceptanceError("installed qualification ceiling mismatch")
    if result.get("scientific_success") is not False:
        raise NebBarrierAcceptanceError("installed qualification crossed scientific boundary")
    blockers = gate.get("blockers")
    if expect_blocked and (
        not isinstance(blockers, list) or "analysis_energy_observation_mismatch" not in blockers
    ):
        raise NebBarrierAcceptanceError("installed drift blocker is missing")
    return {
        "status": "pass",
        "router_status": payload.get("status"),
        "router_result_status": payload.get("result_status"),
        "gate_status": gate.get("status"),
        "qualification_ceiling": result.get("qualification_ceiling"),
        "blockers": blockers,
        "scientific_success": False,
        "claim_release_performed": result.get("claim_release_performed"),
        "capability_promotion_performed": result.get("capability_promotion_performed"),
    }


async def _run_protocol_session(
    paths: RuntimePaths, request: Any, drift_request: Any
) -> dict[str, Any]:
    stage = "transport_open"
    with _stderr_capture() as stderr:
        try:
            with anyio.fail_after(SESSION_TIMEOUT_SECONDS):
                async with stdio_client(
                    _installed_server_parameters(paths), errlog=stderr
                ) as streams:
                    async with ClientSession(
                        *streams, read_timeout_seconds=PROTOCOL_TIMEOUT
                    ) as session:
                        stage = "initialize"
                        await session.initialize()
                        stage = "discovery"
                        discovery = _decode_tool_result(
                            await session.call_tool("chem_compute_list_tools", {"server": "vasp"}),
                            operation=stage,
                        )
                        stage = "candidate"
                        candidate = _decode_tool_result(
                            await session.call_tool(
                                "chem_compute_call_tool",
                                {
                                    "server": "vasp",
                                    "tool": TOOL_NAME,
                                    "arguments": {"request": request.model_dump(mode="json")},
                                },
                            ),
                            operation=stage,
                        )
                        stage = "drift"
                        drift = _decode_tool_result(
                            await session.call_tool(
                                "chem_compute_call_tool",
                                {
                                    "server": "vasp",
                                    "tool": TOOL_NAME,
                                    "arguments": {"request": drift_request.model_dump(mode="json")},
                                },
                            ),
                            operation=stage,
                        )
        except Exception as exc:
            stderr.flush()
            stderr.seek(0)
            stderr_sha256 = sha256(stderr.read().encode("utf-8")).hexdigest()
            raise NebBarrierAcceptanceError(
                f"installed MCP protocol failed at {stage}: "
                f"{type(exc).__name__}: {exc}; stderr_sha256={stderr_sha256}"
            ) from exc
    return {
        "fresh_process_started": True,
        "discovery": _validate_discovery(discovery),
        "candidate": _validate_qualification(candidate, expect_blocked=False),
        "drift": _validate_qualification(drift, expect_blocked=True),
    }


def run_acceptance(
    paths: RuntimePaths,
    *,
    code_commit: str,
    authorization_id: str,
    preflight_path: Path,
    expected_preflight_sha256: str,
    expected_config_sha256: str,
    record_root: Path,
) -> dict[str, Any]:
    preflight_sha256 = _sha256_file(preflight_path)
    if preflight_sha256 != expected_preflight_sha256:
        raise NebBarrierAcceptanceError("preflight hash mismatch")
    preflight = json.loads(preflight_path.read_text(encoding="utf-8"))
    if preflight.get("status") != "pass" or preflight.get("code_commit") != code_commit:
        raise NebBarrierAcceptanceError("preflight is not passing for the requested code commit")
    _assert_code_snapshot(paths, code_commit)
    config_pre_sha256 = _sha256_file(paths.config_path)
    if config_pre_sha256 != expected_config_sha256:
        raise NebBarrierAcceptanceError("Codex config hash changed before acceptance")
    manifest_audit = _manifest_audit(paths)

    record_root.mkdir(parents=True, exist_ok=False)
    attempt_path = record_root / "attempt.json"
    _write_json(
        attempt_path,
        {
            "schema_version": "chem_compute_mcp.neb_barrier_acceptance_attempt.v1",
            "task_id": TASK_ID,
            "authorization_id": authorization_id,
            "code_commit": code_commit,
            "preflight_sha256": preflight_sha256,
            "started_at": datetime.now(UTC).isoformat(),
        },
        exclusive=True,
    )

    try:
        request, drift_request, _symbols = _load_request(paths, installed=True)
        protocol = anyio.run(_run_protocol_session, paths, request, drift_request)
        config_post_sha256 = _sha256_file(paths.config_path)
        if config_post_sha256 != config_pre_sha256:
            raise NebBarrierAcceptanceError("Codex config changed during acceptance")
        result = {
            "schema_version": "chem_compute_mcp.neb_barrier_installed_acceptance.v1",
            "task_id": TASK_ID,
            "authorization_id": authorization_id,
            "status": "pass",
            "code_commit": code_commit,
            "preflight_sha256": preflight_sha256,
            "request_sha256": _sha256_file(paths.request_path),
            "config_pre_sha256": config_pre_sha256,
            "config_post_sha256": config_post_sha256,
            "config_updated": False,
            "manifest_audit": manifest_audit,
            "protocol": protocol,
            "model_api_requests": 0,
            "vasp_executions": 0,
            "ssh_calls": 0,
            "slurm_calls": 0,
            "remote_writes": 0,
            "scheduler_submissions": 0,
            "scientific_success": False,
            "claim_release_performed": False,
            "capability_promotion_performed": False,
            "completed_at": datetime.now(UTC).isoformat(),
        }
    except Exception as exc:
        failure = {
            "schema_version": "chem_compute_mcp.neb_barrier_installed_acceptance.v1",
            "task_id": TASK_ID,
            "authorization_id": authorization_id,
            "status": "failed",
            "code_commit": code_commit,
            "preflight_sha256": preflight_sha256,
            "exception_type": type(exc).__name__,
            "error": str(exc),
            "completed_at": datetime.now(UTC).isoformat(),
        }
        _write_json(record_root / "acceptance.json", failure, exclusive=True)
        raise
    _write_json(record_root / "acceptance.json", result, exclusive=True)
    return result


def _runtime_paths(arguments: argparse.Namespace) -> RuntimePaths:
    return RuntimePaths(
        source_root=Path(arguments.source_root).resolve(),
        installation_root=Path(arguments.installation_root).resolve(),
        protocol_python=Path(arguments.protocol_python).resolve(),
        config_path=Path(arguments.config_path).resolve(),
        request_path=Path(arguments.request_json).resolve(),
        git_executable=Path(arguments.git_executable).resolve(),
    )


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command", required=True)
    for command in ("preflight", "accept"):
        child = subparsers.add_parser(command)
        child.add_argument("--source-root", required=True)
        child.add_argument("--installation-root", required=True)
        child.add_argument("--protocol-python", required=True)
        child.add_argument("--config-path", required=True)
        child.add_argument("--request-json", required=True)
        child.add_argument("--code-commit", required=True)
        child.add_argument("--git-executable", default="git")
    preflight = subparsers.choices["preflight"]
    preflight.add_argument("--output", required=True)
    accept = subparsers.choices["accept"]
    accept.add_argument("--authorization-id", required=True)
    accept.add_argument("--preflight", required=True)
    accept.add_argument("--expected-preflight-sha256", required=True)
    accept.add_argument("--expected-config-sha256", required=True)
    accept.add_argument("--record-root", required=True)
    return parser


def main() -> int:
    arguments = _build_parser().parse_args()
    paths = _runtime_paths(arguments)
    if arguments.command == "preflight":
        report = build_preflight(paths, code_commit=arguments.code_commit)
        _write_json(Path(arguments.output).resolve(), report, exclusive=False)
        print(_canonical_json_bytes(report).decode("utf-8"), end="")
        return 0 if report["status"] == "pass" else 1
    result = run_acceptance(
        paths,
        code_commit=arguments.code_commit,
        authorization_id=arguments.authorization_id,
        preflight_path=Path(arguments.preflight).resolve(),
        expected_preflight_sha256=arguments.expected_preflight_sha256,
        expected_config_sha256=arguments.expected_config_sha256,
        record_root=Path(arguments.record_root).resolve(),
    )
    print(_canonical_json_bytes(result).decode("utf-8"), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "NebBarrierAcceptanceError",
    "RuntimePaths",
    "_build_drift_request",
    "_validate_discovery",
    "_validate_qualification",
    "build_preflight",
    "run_acceptance",
]
