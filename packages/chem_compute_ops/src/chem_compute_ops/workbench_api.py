"""Loopback HTTP adapter for the shared project application and file service."""

from __future__ import annotations

import asyncio
import json
import uuid
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response, StreamingResponse
from starlette.routing import Route

from .workbench_runtime import ProjectionFileStore, ProjectionReadError
from .workbench_service import WorkbenchService, sse_encode

_WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
_MAX_REQUEST_BYTES = 24 * 1024 * 1024


def create_workbench_app(service: WorkbenchService) -> Starlette:
    @asynccontextmanager
    async def lifespan(_app: Starlette) -> Any:
        await run_in_threadpool(service.start)
        try:
            yield
        finally:
            await run_in_threadpool(service.close)

    async def health(_request: Request) -> Response:
        return JSONResponse(service.health())

    async def projects(request: Request) -> Response:
        if request.method == "POST":
            payload = await _body(request)
            if set(payload) != {"path"}:
                raise ValueError("project_path_required")
            result = await run_in_threadpool(service.add_project, payload["path"])
            return JSONResponse(result, status_code=201 if result["status"] == "added" else 200)
        items = []
        from .workbench_projection import workbench_projection_path

        for row in service.project_summaries():
            item = {
                **row,
                "title": row["name"],
                "status": "unavailable",
                "empty": True,
                "running_tasks": None,
                "attention_tasks": None,
                "stale": True,
            }
            if row["availability"] != "available":
                items.append(item)
                continue
            try:
                project = service.project(row["project_id"])
                snapshot = await run_in_threadpool(
                    ProjectionFileStore(workbench_projection_path(project.root)).read
                )
                view = snapshot.projection
                item.update(
                    title=view.title,
                    status=view.projection_state,
                    stale=view.stale,
                    empty=not bool(view.tasks or view.raw_results or view.figures),
                    running_tasks=sum(
                        task.status in {"running", "submitted"} for task in view.tasks
                    ),
                    attention_tasks=sum(task.needs_attention for task in view.tasks),
                )
            except (ProjectionReadError, OSError, ValueError, KeyError):
                pass
            items.append(item)
        return JSONResponse(
            {
                "projects": items,
                "schema_version": "chem_compute.ops.workbench_projects.v1",
                "default_project": service.default_project_id(),
                "observed_at": datetime.now(UTC).isoformat(),
                "catalog_errors": list(service.catalog_errors),
            }
        )

    async def task_overview(_request: Request) -> Response:
        return JSONResponse(await run_in_threadpool(service.task_overview))

    async def configuration(request: Request) -> Response:
        from .workbench_configuration import configuration_snapshot, configure_project

        project = service.project(request.path_params["project_id"])
        if request.method == "GET":
            return JSONResponse(
                await run_in_threadpool(configuration_snapshot, project, service.evidence_root)
            )
        result = await run_in_threadpool(
            configure_project, service, project, request.path_params["action"], await _body(request)
        )
        return JSONResponse(result)

    async def contents(request: Request) -> Response:
        project = service.project(request.path_params["project_id"])
        path = request.path_params.get("path", "")
        store = project.files
        if request.method == "GET":
            if request.query_params.get("download") == "1":
                data, media_type, filename = await run_in_threadpool(store.download, path)
                from urllib.parse import quote

                return Response(
                    data,
                    media_type=media_type,
                    headers={
                        "Content-Disposition": "attachment; filename*=UTF-8''" + quote(filename),
                    },
                )
            result = await run_in_threadpool(
                store.get,
                path,
                content=request.query_params.get("content", "1") != "0",
                type=request.query_params.get("type"),
                format=request.query_params.get("format"),
            )
        elif request.method == "PUT":
            result = await run_in_threadpool(store.save, path, await _body(request))
        elif request.method == "PATCH":
            payload = await _body(request)
            result = await run_in_threadpool(
                store.rename, path, str(payload["path"]), base_sha256=payload.get("base_sha256")
            )
        elif request.method == "DELETE":
            result = await run_in_threadpool(
                store.delete, path, base_sha256=request.query_params.get("base_sha256")
            )
        else:
            payload = await _body(request)
            if payload.get("copy_from"):
                result = await run_in_threadpool(store.copy, str(payload["copy_from"]), path)
            else:
                result = await run_in_threadpool(
                    store.new_untitled,
                    path,
                    type=payload.get("type", "file"),
                    ext=payload.get("ext", ""),
                )
        if request.method != "GET":
            service.emit(
                "file.changed", {"project_id": project.id, "path": path, "hash": result.get("hash")}
            )
        return JSONResponse(result, status_code=201 if request.method == "POST" else 200)

    async def checkpoints(request: Request) -> Response:
        project = service.project(request.path_params["project_id"])
        path = request.path_params["path"]
        checkpoint_id = request.path_params.get("checkpoint_id")
        if checkpoint_id:
            if request.method == "DELETE":
                result = await run_in_threadpool(
                    project.files.delete_checkpoint, path, checkpoint_id
                )
            else:
                payload = await _body(request)
                result = await run_in_threadpool(
                    project.files.restore_checkpoint,
                    path,
                    checkpoint_id,
                    base_sha256=payload.get("base_sha256"),
                )
        elif request.method == "POST":
            result = await run_in_threadpool(project.files.create_checkpoint, path)
        else:
            result = await run_in_threadpool(project.files.list_checkpoints, path)
        return JSONResponse(
            result, status_code=201 if request.method == "POST" and not checkpoint_id else 200
        )

    async def scientific_file(request: Request) -> Response:
        project = service.project(request.path_params["project_id"])
        path = request.path_params["path"]
        engine = request.query_params.get("engine")
        kind = request.path_params["kind"]
        if kind not in {"structures", "parameters"}:
            raise KeyError("unknown_file_resource")
        suffix = "structure" if kind == "structures" else "parameters"
        method = getattr(project.files, ("get_" if request.method == "GET" else "save_") + suffix)
        if request.method == "GET":
            result = await run_in_threadpool(method, path, engine=engine)
        else:
            result = await run_in_threadpool(method, path, await _body(request), engine=engine)
            service.emit(
                "file.changed", {"project_id": project.id, "path": path, "hash": result.get("hash")}
            )
        return JSONResponse(result)

    async def structure_preview(request: Request) -> Response:
        if request.method != "POST":
            return JSONResponse({"error": "post_required"}, status_code=405)
        project = service.project(request.path_params["project_id"])
        method = (
            project.files.preview_conversion
            if request.url.path.endswith("/convert")
            else project.files.preview_structure
        )
        result = await run_in_threadpool(
            method, request.path_params["path"], await _body(request),
            engine=request.query_params.get("engine"),
        )
        return JSONResponse(result)

    async def field_data(request: Request) -> Response:
        if request.method != "POST":
            return JSONResponse({"error": "post_required"}, status_code=405)
        project = service.project(request.path_params["project_id"])
        if project.fields is None:
            return JSONResponse({"error": "project_field_adapter_unavailable"}, status_code=503)
        result = await run_in_threadpool(
            project.fields.read, request.path_params["path"], await _body(request)
        )
        return JSONResponse(result)

    async def tasks(request: Request) -> Response:
        project = service.project(request.path_params["project_id"])
        if request.method == "POST":
            payload = await _body(request)
            queued_task_id = str(payload.get("task_id") or "workbench-" + uuid.uuid4().hex[:16])
            queued_arguments = dict(payload.get("arguments") or {})
            if "engine" in payload:
                queued_arguments["engine"] = payload["engine"]
            result = service.enqueue(project, queued_task_id, payload.get("action", "prepare"), queued_arguments)
            return JSONResponse(result, status_code=202)
        task_id = request.path_params.get("task_id")
        history = request.url.path.endswith("/history")
        arguments: dict[str, Any] = {"view": "history" if history else "full", "limit": 1000}
        if task_id:
            arguments["task_id"] = task_id
        result = await run_in_threadpool(service.call, project, "tasks", arguments)
        from chem_compute_core.durable_state import DurableStateKey

        for task in result.get("tasks", []):
            if not isinstance(task, dict) or not task.get("task_id"):
                continue
            record = await run_in_threadpool(
                service.operations[project.id].store.read,
                DurableStateKey(
                    scope="workbench_monitor", entity_id=project.id + ":" + task["task_id"]
                ),
            )
            if record:
                task["monitor"] = record.payload
                scheduler = task.setdefault("scheduler", {})
                # Sampling freshness is independent of whether a historical
                # allocation's identity has been verified by the monitor.
                observed_at = scheduler.get("observed_at")
                try:
                    age = (
                        (datetime.now(UTC) - datetime.fromisoformat(observed_at)).total_seconds()
                        if observed_at else float("inf")
                    )
                except (TypeError, ValueError):
                    age = float("inf")
                scheduler.update(
                    {
                        "stale": age > max(90, service.monitor_seconds * 3),
                        "last_attempt_at": record.payload.get("last_attempt_at"),
                        "last_success_at": record.payload.get("last_success_at"),
                    }
                )
        return JSONResponse(result)

    async def task_action(request: Request) -> Response:
        project = service.project(request.path_params["project_id"])
        task_id = request.path_params["task_id"]
        action = request.path_params["action"]
        if request.method == "GET":
            if action not in {"status", "logs"}:
                return JSONResponse(
                    {"error": "explicit_post_required"}, status_code=405, headers={"Allow": "POST"}
                )
            result = await run_in_threadpool(service.call, project, action, {"task_id": task_id})
            return JSONResponse(result)
        payload = await _body(request)
        arguments = payload.get("arguments", payload)
        if not isinstance(arguments, dict):
            raise ValueError("arguments_must_be_object")
        result = service.enqueue(project, task_id, action, arguments)
        return JSONResponse(result, status_code=202)

    async def operations(request: Request) -> Response:
        operation_id = request.path_params["operation_id"]
        project_id = request.query_params.get("project_id") or request.query_params.get("project")
        if project_id is not None:
            service.project(project_id)
        stores = (store for store in service.operation_snapshot()
                  if project_id is None or store.project_id == project_id)
        for store in stores:
            operation = await run_in_threadpool(store.get, operation_id)
            if operation:
                return JSONResponse(operation)
        raise KeyError("unknown_operation")

    async def projection(request: Request) -> Response:
        project_id = request.path_params.get("project_id") or request.query_params.get("project")
        selected = project_id or service.default_project_id()
        if selected is None:
            raise KeyError("no_project_selected")
        project = service.project(selected)
        from .workbench_projection import workbench_projection_path

        snapshot = await run_in_threadpool(
            ProjectionFileStore(workbench_projection_path(project.root)).read
        )
        return JSONResponse(snapshot.projection.model_dump(mode="json"))

    async def report(request: Request) -> Response:
        from .workbench_projection import workbench_projection_path
        from .workbench_report import build_workbench_report

        selected = request.query_params.get("project") or service.default_project_id()
        if selected is None:
            raise KeyError("no_project_selected")
        project = service.project(selected)
        snapshot = await run_in_threadpool(
            ProjectionFileStore(workbench_projection_path(project.root)).read
        )
        data = await run_in_threadpool(
            build_workbench_report, snapshot, static_root=service.static_root
        )
        return Response(
            data,
            media_type="text/html",
            headers={
                "Content-Disposition": 'attachment; filename="chem-compute-report.html"',
                "Cache-Control": "no-store",
            },
        )

    async def figures(_request: Request) -> Response:
        from .workbench_projection import figure_capability_registry

        return JSONResponse(figure_capability_registry())

    async def events(request: Request) -> Response:
        async def stream() -> Any:
            cursor = request.headers.get("last-event-id") or request.query_params.get("cursor")
            while not service._stop.is_set():
                if await request.is_disconnected():
                    break
                for event in service.event_snapshot(cursor):
                    cursor = event["id"]
                    yield sse_encode(event)
                yield ": heartbeat\n\n"
                await asyncio.sleep(1)

        return StreamingResponse(
            stream(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache, no-transform",
                "X-Accel-Buffering": "no",
            },
        )

    async def static(request: Request) -> Response:
        path = request.path_params.get("path", "")
        if not path:
            path = "workbench.html"
        elif path.startswith("results/"):
            path = path.removeprefix("results/") or "index.html"
        relative = Path(path)
        candidate = service.static_root / relative
        if (
            relative.is_absolute()
            or ".." in relative.parts
            or candidate.is_symlink()
            or not candidate.resolve().is_relative_to(service.static_root)
            or not candidate.is_file()
        ):
            raise KeyError("static_asset_missing")
        return FileResponse(candidate, headers={"Cache-Control": "no-cache"})

    prefix = "/api/projects/{project_id}"
    routes = [
        Route("/health", health),
        Route("/api/health", health),
        Route("/api/projects", projects, methods=["GET", "POST"]),
        Route("/projects", projects, methods=["GET", "POST"]),
        Route("/api/tasks", task_overview),
        Route("/report.html", report),
        Route("/figure-capabilities", figures),
        Route("/events", events),
        Route("/api/events", events),
        Route("/projection.json", projection),
        Route(prefix + "/projection", projection),
        Route("/api/operations/{operation_id}", operations),
        Route(prefix + "/config", configuration),
        Route(prefix + "/config/", configuration),
        Route(prefix + "/config/{action}", configuration, methods=["POST"]),
        Route(prefix + "/tasks", tasks, methods=["GET", "POST"]),
        Route(prefix + "/tasks/", tasks, methods=["GET", "POST"]),
        Route(prefix + "/tasks/{task_id}/history", tasks, name="task_history"),
        Route(prefix + "/tasks/{task_id}", tasks),
        Route(prefix + "/tasks/{task_id}/{action}", task_action, methods=["GET", "POST"]),
        Route(
            prefix + "/contents/{path:path}/checkpoints/{checkpoint_id}",
            checkpoints,
            methods=["POST", "DELETE"],
        ),
        Route(prefix + "/contents/{path:path}/checkpoints", checkpoints, methods=["GET", "POST"]),
        Route(prefix + "/contents", contents, methods=["GET", "POST", "PUT"]),
        Route(
            prefix + "/contents/{path:path}",
            contents,
            methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        ),
        Route(prefix + "/fields/{path:path}", field_data, methods=["GET", "POST"]),
        Route(prefix + "/structures/{path:path}/preview", structure_preview, methods=["GET", "POST"]),
        Route(prefix + "/structures/{path:path}/convert", structure_preview, methods=["GET", "POST"]),
        Route(prefix + "/{kind}/{path:path}", scientific_file, methods=["GET", "PUT"]),
        Route("/{path:path}", static),
    ]
    app = Starlette(routes=routes, lifespan=lifespan)

    async def boundaries(request: Request, call_next: Any) -> Any:
        # Host prevents DNS rebinding; same-origin writes prevent cross-site form/fetch mutations.
        host = request.url.hostname
        if host not in {"127.0.0.1", "localhost", "::1"}:
            return JSONResponse({"error": "loopback_host_required"}, status_code=403)
        if request.method in _WRITE_METHODS:
            origin = request.headers.get("origin")
            if origin and _origin(origin) != _origin(str(request.base_url)):
                return JSONResponse({"error": "same_origin_required"}, status_code=403)
            fetch_site = request.headers.get("sec-fetch-site")
            if fetch_site and fetch_site not in {"same-origin", "none"}:
                return JSONResponse({"error": "same_origin_required"}, status_code=403)
            length = request.headers.get("content-length")
            if length and (not length.isdigit() or int(length) > _MAX_REQUEST_BYTES):
                return JSONResponse({"error": "request_too_large"}, status_code=413)
        try:
            response = await call_next(request)
        except Exception as exc:
            from .project_file_store import ProjectFileError

            if isinstance(exc, ProjectFileError):
                response = JSONResponse(
                    {"error": exc.code, "message": str(exc), "details": exc.details},
                    status_code=exc.status_code,
                )
            elif isinstance(exc, (KeyError, FileNotFoundError, ProjectionReadError)):
                response = JSONResponse({"error": str(exc).strip("'")}, status_code=404)
            elif isinstance(exc, (ValueError, TypeError)):
                response = JSONResponse({"error": str(exc)}, status_code=400)
            else:
                response = JSONResponse(
                    {"error": type(exc).__name__, "message": str(exc)[:500]}, status_code=500
                )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        return response

    app.add_middleware(BaseHTTPMiddleware, dispatch=boundaries)
    return app


def _origin(url: str) -> tuple[str, str | None, int | None]:
    parsed = urlsplit(url)
    return parsed.scheme, parsed.hostname, parsed.port or (443 if parsed.scheme == "https" else 80)


async def _body(request: Request) -> dict[str, Any]:
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > _MAX_REQUEST_BYTES:
            raise ValueError("request_too_large")
    value = json.loads(data) if data else {}
    if not isinstance(value, dict):
        raise ValueError("json_object_required")
    return value
