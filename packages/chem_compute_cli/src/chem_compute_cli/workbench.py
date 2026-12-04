"""Composition and process management for the independent local workbench."""

from __future__ import annotations

import hashlib
import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid
import webbrowser
from pathlib import Path
from typing import Annotated, Any, cast

import typer

app = typer.Typer(help="Independent local project workbench; no model or MCP connection.")
_RUNTIME_ROOT = Path(__file__).resolve().parents[4]
_CHILD = """import sys
from pathlib import Path
root=Path(sys.argv[1])
sys.path[:0]=[str(p) for p in sorted((root/'packages').glob('*/src'))]
from chem_compute_cli.workbench import serve_config
serve_config(Path(sys.argv[2]))
"""


def _runtime_identity() -> str:
    manifest = _RUNTIME_ROOT / "install-manifest.json"
    if manifest.is_file() and not manifest.is_symlink():
        return hashlib.sha256(manifest.read_bytes()).hexdigest()
    digest = hashlib.sha256()
    paths = [
        _RUNTIME_ROOT / "apps/research_workbench/workbench-assets/asset-manifest.json",
        *(_RUNTIME_ROOT / "packages").glob("*/src/**/*.py"),
    ]
    for path in sorted(paths):
        if path.is_file() and not path.name.startswith("._"):
            digest.update(str(path.relative_to(_RUNTIME_ROOT)).encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()


def _evidence_root(value: Path | None, *, inherit_host_profile: bool = True) -> Path:
    configured = value or os.environ.get("CHEM_COMPUTE_EVIDENCE_ROOT")
    if not configured and inherit_host_profile:
        from chem_compute_cli.workbench_profile import resolve_runtime_environment

        configured = resolve_runtime_environment({}).get("CHEM_COMPUTE_EVIDENCE_ROOT")
    if not configured:
        raise ValueError("CHEM_COMPUTE_EVIDENCE_ROOT_not_configured")
    root = Path(configured).expanduser().absolute()
    if root.is_relative_to(_RUNTIME_ROOT) or root.is_symlink():
        raise ValueError("evidence_root_must_be_outside_source_repository")
    root.mkdir(parents=True, exist_ok=True)
    return root.resolve()


def _state_path(evidence_root: Path) -> Path:
    directory = evidence_root / "workbench"
    directory.mkdir(parents=True, exist_ok=True)
    return directory / "service.json"


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise ValueError("workbench_state_symlink")
    with tempfile.NamedTemporaryFile(
        mode="w", dir=path.parent, prefix=".workbench-", encoding="utf-8", delete=False
    ) as handle:
        temporary = Path(handle.name)
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.flush()
        os.fsync(handle.fileno())
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _read_state(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 1024 * 1024:
        raise ValueError("workbench_state_invalid")
    result = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(result, dict):
        raise ValueError("workbench_state_invalid")
    return result


def service_health(state: dict[str, Any] | None) -> dict[str, Any] | None:
    if not state or not state.get("url"):
        return None
    from urllib.parse import urlsplit

    parsed = urlsplit(state["url"])
    if parsed.scheme != "http" or parsed.hostname != "127.0.0.1":
        raise ValueError("workbench_state_url_invalid")
    try:
        # Proxies are unnecessary for a local process identity check.
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(state["url"] + "api/health", timeout=2) as response:
            payload = json.load(response)
        if (
            payload.get("service") != "chem-compute-workbench"
            or payload.get("instance_id") != state.get("instance_id")
            or payload.get("pid") != state.get("pid")
            or (
                state.get("runtime_identity")
                and payload.get("runtime_identity") != state["runtime_identity"]
            )
        ):
            return None
        return cast(dict[str, Any], payload)
    except (OSError, ValueError, urllib.error.URLError):
        return None


def _process_alive(pid: Any) -> bool:
    if type(pid) is not int or pid < 1:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _add_running_project(state: dict[str, Any], root: str) -> dict[str, Any]:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    request = urllib.request.Request(state["url"] + "api/projects",
        data=json.dumps({"path": root}).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
    try:
        with opener.open(request, timeout=30) as response:
            return cast(dict[str, Any], json.load(response))
    except urllib.error.HTTPError as exc:
        try:
            detail = json.load(exc).get("error", "workbench_project_add_failed")
        except (OSError, ValueError):
            detail = "workbench_project_add_failed"
        raise ValueError(str(detail)) from exc


def build_project(root: Path, *, configuration: dict[str, Any], catalog_entry: dict[str, Any] | None = None) -> Any:
    """Compose a project independently, preserving its original authority root."""
    from chem_compute_campaign.project_fields import build_project_field_registry
    from chem_compute_campaign.project_scientific import build_scientific_adapters
    from chem_compute_campaign.project_workbench import build_project_engines
    from chem_compute_ops.project_application import ProjectApplication
    from chem_compute_ops.project_execution import ProjectExecutionRuntime
    from chem_compute_ops.project_field_store import ProjectFieldStore
    from chem_compute_ops.project_file_store import ProjectFileStore
    from chem_compute_ops.workbench_service import (
        TASK_ACTIONS,
        WorkbenchProject,
        _authority_task_entries,
    )

    root = root.expanduser().resolve(strict=True)
    profile = configuration.get("profile", {})
    explicit = {
        **profile.get("defaults", {key: value for key, value in profile.items()
                                  if key not in {"projects", "environment"}}),
        **profile.get("projects", {}).get(str(root), {}),
    }
    explicit.pop("projects", None)
    defaults = {**explicit, "evidence_root": str((catalog_entry or {}).get("evidence_root") or configuration["evidence_root"])}
    if (catalog_entry or {}).get("evidence_root"):
        # Historical authorities may use an explicitly scoped flat evidence
        # directory. Supplying its ticket root prevents re-scoping that exact
        # recorded pointer, and ignores an unrelated machine-wide ticket root.
        defaults["ticket_root"] = str(Path(defaults["evidence_root"]) / "authorization_tickets")
    runtime = cast(Any, ProjectExecutionRuntime)()
    application = ProjectApplication(root, configuration={key: value for key, value in defaults.items()
        if key in {"evidence_root", "ticket_root", "execution_mode"}}, engines=build_project_engines(runtime, defaults))
    # Recover only this project's own last recorded backend defaults. A seed's
    # selected directory never becomes a source of defaults for another root.
    prefix = hashlib.sha256(str(root).encode()).hexdigest() + ":"
    latest, defaults_warning = None, None
    try:
        for record in _authority_task_entries(application.durable_store, prefix, 10000):
            if latest is None or record.recorded_at > latest.recorded_at:
                latest = record
    except ValueError as exc:
        if not str(exc).startswith("project_task_overview_truncated_at_"):
            raise
        latest, defaults_warning = None, "project_defaults_history_exceeds_10000_use_explicit_profile"
    if latest is not None:
        context = (latest.payload.get("record") or {}).get("context") or {}
        defaults = {**{key: context[key] for key in ("engine", "backend", "target", "remote_root", "resources") if key in context}, **defaults}
        application.engines = build_project_engines(runtime, defaults)
    files = ProjectFileStore(root, Path(application.authority_context["evidence_root"]),
        durable_store=application.durable_store, is_protected=application.is_protected,
        protection_snapshot=application.protection_snapshot,
        adapters=build_scientific_adapters())
    return WorkbenchProject(root, files, application, defaults=defaults,
        capabilities={"execution_modes": ["assist", "reproducible"], "engines": list(application.engines),
            "engine_adapters": {name: getattr(port, "capabilities", {}) for name, port in application.engines.items()},
            "remote_availability": "configured_not_probed" if defaults.get("target") else "not_configured",
            "authority_backend": "postgresql" if getattr(application.durable_store, "dsn", None) else "sqlite",
            "default_profile_warning": defaults_warning,
            "task_actions": sorted(TASK_ACTIONS - {"adopt"})},
        fields=ProjectFieldStore(files, build_project_field_registry()))


def build_service(configuration: dict[str, Any]) -> Any:
    from chem_compute_ops.workbench_catalog import discover_projects
    from chem_compute_ops.workbench_service import WorkbenchService

    evidence = Path(configuration["evidence_root"])
    os.environ["CHEM_COMPUTE_EVIDENCE_ROOT"] = str(evidence)
    diagnostics: list[dict[str, Any]] = []

    def discover_catalog() -> Any:
        diagnostics.clear()
        return discover_projects(evidence, errors=diagnostics)

    service = WorkbenchService(
        [],
        stores={},
        evidence_root=evidence,
        static_root=Path(configuration["static_root"]),
        instance_id=configuration["instance_id"],
        monitor_seconds=configuration.get("monitor_seconds", 30),
        runtime_identity=configuration.get("runtime_identity", _runtime_identity()),
        project_factory=lambda row: build_project(Path(row.get("root") or row["project_root"]),
            configuration=configuration, catalog_entry=row),
        project_discovery=discover_catalog,
        project_discovery_errors=diagnostics,
    )
    service.discover_projects()
    for root in configuration.get("projects", []):
        # A previously seeded missing directory remains a catalog row. It
        # cannot prevent the hub from serving other projects after a restart.
        known = next((row for row in service.project_summaries() if row["root"] == root), None)
        if known is not None and known["availability"] != "available":
            continue
        service.add_project(root)
    return service


def serve_config(config_path: Path) -> None:
    configuration = _read_state(config_path)
    if configuration is None:
        raise ValueError("workbench_configuration_missing")
    from chem_compute_cli.workbench_profile import apply_runtime_environment

    apply_runtime_environment(configuration.get("runtime_environment", {}))
    import uvicorn
    from chem_compute_ops.workbench_api import create_workbench_app

    service = build_service(configuration)
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("127.0.0.1", int(configuration.get("port", 0))))
        host, port = sock.getsockname()
        state = {
            **configuration,
            "pid": os.getpid(),
            "status": "starting",
            "url": f"http://{host}:{port}/",
            "port": port,
        }
        _write_json(config_path, state)
        typer.echo(
            json.dumps(
                {"status": "starting", "url": state["url"], "pid": state["pid"]}, ensure_ascii=False
            )
        )
        class WorkbenchServer(uvicorn.Server):
            def handle_exit(self, sig: Any, frame: Any) -> Any:
                super().handle_exit(sig, frame)
                # Uvicorn re-raises captured signals after graceful shutdown.
                # The launcher owns the process lifecycle and must reach its
                # finally block to persist the stopped state instead.
                self._captured_signals.clear()

        server = WorkbenchServer(
            uvicorn.Config(
                create_workbench_app(service),
                host="127.0.0.1",
                port=port,
                access_log=False,
                log_level="warning",
                # SSE connections otherwise keep shutdown ahead of the app's
                # lifespan cleanup forever. Accepted actions still finish in
                # service.close() after browser requests have drained.
                timeout_graceful_shutdown=5,
            )
        )
        server.run(sockets=[sock])
    finally:
        sock.close()
        final_state = _read_state(config_path)
        if final_state and final_state.get("instance_id") == service.instance_id:
            _write_json(config_path, {**final_state, "status": "stopped"})


def start_service(
    projects: list[Path],
    *,
    evidence_root: Path,
    profile: dict[str, Any] | None = None,
    port: int = 0,
    detach: bool = False,
    monitor_seconds: float = 30,
    static_root: Path | None = None,
    runtime_environment: dict[str, str] | None = None,
) -> dict[str, Any]:
    from chem_compute_ops._file_lock import project_file_lock

    if any(path.expanduser().is_symlink() or not path.expanduser().is_dir() for path in projects):
        raise ValueError("project_path_requires_existing_local_directory")
    roots = [str(path.expanduser().resolve(strict=True)) for path in projects]
    if len(set(roots)) != len(roots):
        raise ValueError("unique_project_directories_required")
    state_path = _state_path(evidence_root)
    with project_file_lock(state_path):
        previous = _read_state(state_path)
        health = service_health(previous)
        if health and previous is not None:
            if previous.get("runtime_identity") != _runtime_identity():
                raise ValueError("workbench_runtime_changed_stop_and_restart_required")
            if (
                previous.get("profile", {}) == (profile or {})
                and previous.get("runtime_environment", {}) == (runtime_environment or {})
            ):
                for root in roots:
                    _add_running_project(previous, root)
                return {"status": "already_running", "url": previous["url"], "pid": previous["pid"],
                        "project_seeds": roots}
            raise ValueError("workbench_running_with_different_profile_or_runtime_environment")
        if (
            previous
            and previous.get("status") != "stopped"
            and (
                _process_alive(previous.get("pid")) or _process_alive(previous.get("launcher_pid"))
            )
        ):
            raise ValueError("workbench_process_identity_unconfirmed_or_still_starting")
        saved_port = previous.get("port", 0) if previous else 0
        if not port and type(saved_port) is int and 0 < saved_port < 65536:
            port = saved_port
        configuration: dict[str, Any] = {
            "projects": roots,
            "evidence_root": str(evidence_root),
            "profile": profile or {},
            "instance_id": uuid.uuid4().hex,
            "port": port,
            "monitor_seconds": monitor_seconds,
            "static_root": str(static_root or _RUNTIME_ROOT / "apps" / "research_workbench"),
            "status": "configured",
            "runtime_root": str(_RUNTIME_ROOT),
            "launcher_pid": os.getpid(),
            "runtime_identity": _runtime_identity(),
            "runtime_environment": runtime_environment or {},
        }
        _write_json(state_path, configuration)
        if not detach:
            child = None
        else:
            log_path = state_path.parent / (configuration["instance_id"] + ".log")
            with log_path.open("xb") as log:
                child = subprocess.Popen(
                    [sys.executable, "-I", "-c", _CHILD, str(_RUNTIME_ROOT), str(state_path)],
                    stdin=subprocess.DEVNULL,
                    stdout=log,
                    stderr=log,
                    start_new_session=True,
                    cwd=evidence_root,
                    env={
                        **os.environ,
                        **(runtime_environment or {}),
                        "CHEM_COMPUTE_EVIDENCE_ROOT": str(evidence_root),
                    },
                )
    if child is None:
        serve_config(state_path)
        return {"status": "stopped"}
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        state = _read_state(state_path)
        health = service_health(state)
        if health and state is not None:
            return {
                "status": "running",
                "url": state["url"],
                "pid": child.pid,
                "state_path": str(state_path),
                "log_path": str(log_path),
            }
        if child.poll() is not None:
            raise RuntimeError("workbench_start_failed:" + str(log_path))
        time.sleep(0.2)
    child.terminate()
    child.wait(timeout=10)
    raise RuntimeError("workbench_start_timeout:" + str(log_path))


def stop_service(evidence_root: Path) -> dict[str, Any]:
    path = _state_path(evidence_root)
    state = _read_state(path)
    if state is None or not service_health(state):
        return {"status": "not_running", "signal_sent": False}
    os.kill(int(state["pid"]), signal.SIGTERM)
    return {"status": "stop_requested", "pid": state["pid"], "signal_sent": True}


def _emit(result: dict[str, Any]) -> None:
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))


@app.command("start")
def start(
    project: Annotated[list[Path] | None, typer.Option("--project", help="Optional project directory seed")] = None,
    evidence_root: Annotated[Path | None, typer.Option()] = None,
    profile: Annotated[
        Path | None, typer.Option(help="Existing project backend/lease configuration JSON")
    ] = None,
    port: Annotated[int, typer.Option(min=0, max=65535)] = 0,
    detach: Annotated[bool, typer.Option(help="Keep running after the terminal closes")] = False,
    monitor_seconds: Annotated[float, typer.Option(min=15, max=300)] = 30,
    no_host_profile: Annotated[
        bool, typer.Option(help="Use only explicit profile/environment settings")
    ] = False,
) -> None:
    try:
        configuration = json.loads(profile.read_text(encoding="utf-8")) if profile else {}
        if not isinstance(configuration, dict):
            raise ValueError("profile_must_be_json_object")
        from chem_compute_cli.workbench_profile import resolve_runtime_environment

        runtime_environment = resolve_runtime_environment(
            configuration, inherit_host_profile=not no_host_profile
        )
        selected_evidence = evidence_root or runtime_environment.get("CHEM_COMPUTE_EVIDENCE_ROOT")
        resolved_evidence = _evidence_root(
            Path(selected_evidence) if selected_evidence else None,
            inherit_host_profile=not no_host_profile,
        )
        runtime_environment["CHEM_COMPUTE_EVIDENCE_ROOT"] = str(resolved_evidence)
        _emit(
            start_service(
                project or [],
                evidence_root=resolved_evidence,
                profile=configuration,
                port=port,
                detach=detach,
                monitor_seconds=monitor_seconds,
                runtime_environment=runtime_environment,
            )
        )
    except (ValueError, OSError, RuntimeError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc


@app.command("status")
def status(evidence_root: Annotated[Path | None, typer.Option()] = None) -> None:
    state = _read_state(_state_path(_evidence_root(evidence_root)))
    health = service_health(state)
    _emit(
        {
            "status": "running" if health else "not_running",
            "health": health,
            "url": state.get("url") if state else None,
        }
    )


@app.command("stop")
def stop(evidence_root: Annotated[Path | None, typer.Option()] = None) -> None:
    _emit(stop_service(_evidence_root(evidence_root)))


@app.command("open")
def open_workbench(evidence_root: Annotated[Path | None, typer.Option()] = None) -> None:
    evidence = _evidence_root(evidence_root)
    state = _read_state(_state_path(evidence))
    if not service_health(state):
        from chem_compute_cli.workbench_profile import resolve_runtime_environment

        profile = (state or {}).get("profile", {})
        environment = resolve_runtime_environment(profile)
        environment["CHEM_COMPUTE_EVIDENCE_ROOT"] = str(evidence)
        start_service([], evidence_root=evidence, profile=profile, detach=True, runtime_environment=environment)
        state = _read_state(_state_path(evidence))
    if state is None:
        raise ValueError("workbench_state_missing_after_start")
    webbrowser.open(state["url"])
    _emit({"status": "opened", "url": state["url"]})
