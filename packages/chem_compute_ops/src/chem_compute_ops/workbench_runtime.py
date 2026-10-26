"""Loopback-only HTTP projection service for the local research workbench.

The service exposes a validated, read-only projection.  It never invokes an
engine and never writes task, authorization, artifact, or scientific state.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import mimetypes
import threading
import time
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from ipaddress import ip_address
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from .workbench_projection import ResearchWorkbenchProjection, figure_capability_registry


class ProjectionReadError(RuntimeError):
    """Raised when the projection is missing, unsafe, or fails schema validation."""


@dataclass(frozen=True)
class ProjectionSnapshot:
    projection: ResearchWorkbenchProjection
    fingerprint: str


class ProjectionFileStore:
    """Read and fingerprint one explicitly selected projection file."""

    def __init__(self, path: str | Path, *, max_bytes: int = 32_000_000) -> None:
        candidate = Path(path).expanduser()
        if not candidate.is_absolute():
            candidate = candidate.resolve()
        self.path = candidate
        self.max_bytes = max_bytes

    def fingerprint(self) -> str | None:
        if not self.path.exists() or self.path.is_symlink() or not self.path.is_file():
            return None
        stat = self.path.stat()
        if stat.st_size > self.max_bytes:
            raise ProjectionReadError("projection_file_too_large")
        digest = hashlib.sha256(self.path.read_bytes()).hexdigest()
        return f"{stat.st_mtime_ns}:{stat.st_size}:{digest}"

    def read(self) -> ProjectionSnapshot:
        if not self.path.exists():
            raise ProjectionReadError("projection_file_missing")
        if self.path.is_symlink() or not self.path.is_file():
            raise ProjectionReadError("projection_file_not_regular")
        try:
            before = self.path.stat()
            if before.st_size > self.max_bytes:
                raise ProjectionReadError("projection_file_too_large")
            data = self.path.read_bytes()
            if len(data) > self.max_bytes:
                raise ProjectionReadError("projection_file_too_large")
            after = self.path.stat()
            if (before.st_mtime_ns, before.st_size) != (after.st_mtime_ns, after.st_size):
                raise ProjectionReadError("projection_file_changed_during_read")
            payload = json.loads(data.decode("utf-8"))
            projection = ResearchWorkbenchProjection.model_validate(payload)
            fingerprint = f"{after.st_mtime_ns}:{len(data)}:{hashlib.sha256(data).hexdigest()}"
        except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
            if isinstance(exc, ProjectionReadError):
                raise
            raise ProjectionReadError("projection_file_invalid") from exc
        if fingerprint is None:
            raise ProjectionReadError("projection_file_missing")
        return ProjectionSnapshot(projection=projection, fingerprint=fingerprint)


class WorkbenchServer:
    """Serve one projection and optional workbench static files on loopback."""

    def __init__(
        self,
        projection_path: str | Path,
        *,
        static_root: str | Path | None = None,
        host: str = "127.0.0.1",
        port: int = 0,
        event_timeout_seconds: float = 30.0,
        poll_interval_seconds: float = 0.2,
    ) -> None:
        if not _is_loopback(host):
            raise ValueError("workbench server must bind to a loopback address")
        if event_timeout_seconds <= 0 or poll_interval_seconds <= 0:
            raise ValueError("event and poll intervals must be positive")
        self.store = ProjectionFileStore(projection_path)
        self.static_root = Path(static_root).expanduser().resolve() if static_root else None
        self.event_timeout_seconds = event_timeout_seconds
        self.poll_interval_seconds = poll_interval_seconds
        handler = _handler_factory(self)
        self.httpd = ThreadingHTTPServer((host, port), handler)
        self.httpd.daemon_threads = True
        self._thread: threading.Thread | None = None

    @property
    def address(self) -> tuple[str, int]:
        host, port = self.httpd.server_address[:2]
        return str(host), int(port)

    @property
    def url(self) -> str:
        host, port = self.address
        display_host = "[::1]" if host == "::1" else host
        return f"http://{display_host}:{port}/"

    def start(self) -> WorkbenchServer:
        if self._thread is not None:
            return self
        self._thread = threading.Thread(
            target=self.httpd.serve_forever,
            name="chem-compute-workbench",
            daemon=True,
        )
        self._thread.start()
        return self

    def close(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        if self._thread is not None:
            self._thread.join(timeout=2)
            self._thread = None

    def __enter__(self) -> WorkbenchServer:
        return self.start()

    def __exit__(self, *_: object) -> None:
        self.close()


def serve_workbench(
    projection_path: str | Path,
    *,
    static_root: str | Path | None = None,
    host: str = "127.0.0.1",
    port: int = 0,
) -> WorkbenchServer:
    """Start a loopback workbench server and return its lifecycle handle."""

    return WorkbenchServer(
        projection_path,
        static_root=static_root,
        host=host,
        port=port,
    ).start()


def _is_loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ip_address(host).is_loopback
    except ValueError:
        return False


def _handler_factory(server: WorkbenchServer) -> type[BaseHTTPRequestHandler]:
    class WorkbenchRequestHandler(BaseHTTPRequestHandler):
        server_version = "ChemComputeWorkbench/1"

        def handle(self) -> None:
            try:
                super().handle()
            except (BrokenPipeError, ConnectionResetError):
                return

        def do_GET(self) -> None:
            path = urlsplit(self.path).path
            if path == "/health":
                self._health()
            elif path == "/figure-capabilities":
                self._figure_capabilities()
            elif path == "/projection.json":
                self._projection()
            elif path == "/report.html":
                self._report()
            elif path == "/events":
                self._events()
            else:
                self._static(path)

        def _health(self) -> None:
            fingerprint = None
            projection_state = "unavailable"
            try:
                snapshot = server.store.read()
                fingerprint = snapshot.fingerprint
                projection_state = snapshot.projection.projection_state
            except ProjectionReadError:
                pass
            self._json(
                {
                    "status": "ok",
                    "service": "chem_compute.research_workbench.loopback.v1",
                    "projection_state": projection_state,
                    "projection_fingerprint": fingerprint,
                    "read_only": True,
                    "authoritative_state": False,
                }
            )

        def _projection(self) -> None:
            try:
                snapshot = server.store.read()
            except ProjectionReadError as exc:
                self._json({"status": "unavailable", "error": str(exc)}, status=404)
                return
            self._json(snapshot.projection.model_dump(mode="json"))

        def _figure_capabilities(self) -> None:
            self._json(figure_capability_registry())

        def _report(self) -> None:
            from .workbench_report import build_workbench_report

            if server.static_root is None:
                self._json(
                    {"status": "unavailable", "error": "static_root_not_configured"}, status=409
                )
                return
            try:
                data = build_workbench_report(server.store.read(), static_root=server.static_root)
            except (OSError, ValueError, ProjectionReadError) as exc:
                self._json({"status": "unavailable", "error": str(exc)}, status=409)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header(
                "Content-Disposition", 'attachment; filename="chem-compute-report.html"'
            )
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _events(self) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "close")
            self.end_headers()
            try:
                current = server.store.fingerprint()
            except ProjectionReadError:
                current = None
            try:
                self._send_event("projection.updated", {"fingerprint": current})
            except (BrokenPipeError, ConnectionResetError):
                return
            deadline = time.monotonic() + server.event_timeout_seconds
            while time.monotonic() < deadline:
                time.sleep(server.poll_interval_seconds)
                try:
                    next_fingerprint = server.store.fingerprint()
                except ProjectionReadError:
                    next_fingerprint = None
                if next_fingerprint != current:
                    current = next_fingerprint
                    try:
                        self._send_event("projection.updated", {"fingerprint": current})
                    except (BrokenPipeError, ConnectionResetError):
                        return
                try:
                    self.wfile.write(b": keepalive\n\n")
                    self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    return

        def _static(self, path: str) -> None:
            if server.static_root is None:
                self._json(
                    {"status": "not_found", "error": "static_root_not_configured"}, status=404
                )
                return
            relative = "index.html" if path in {"", "/"} else path.removeprefix("/")
            candidate = (server.static_root / relative).resolve()
            if not candidate.is_relative_to(server.static_root) or not candidate.is_file():
                self._json({"status": "not_found", "error": "static_file_not_found"}, status=404)
                return
            data = candidate.read_bytes()
            self.send_response(200)
            content_type = mimetypes.guess_type(candidate.name)[0] or "application/octet-stream"
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _json(self, payload: dict[str, Any], *, status: int = 200) -> None:
            data = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _send_event(self, name: str, payload: dict[str, Any]) -> None:
            data = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
            try:
                self.wfile.write(f"event: {name}\ndata: {data}\n\n".encode())
                self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                raise

        def log_message(self, *_: object) -> None:
            return

    return WorkbenchRequestHandler


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Serve a local Chem Compute workbench projection")
    parser.add_argument("--projection", required=True, help="path to projection.json")
    parser.add_argument("--static-root", help="optional research_workbench directory")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=4173)
    args = parser.parse_args(argv)
    server = WorkbenchServer(
        args.projection,
        static_root=args.static_root,
        host=args.host,
        port=args.port,
    )
    print(server.url, flush=True)
    try:
        server.httpd.serve_forever()
    except KeyboardInterrupt:
        server.httpd.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "ProjectionFileStore",
    "ProjectionReadError",
    "ProjectionSnapshot",
    "WorkbenchServer",
    "serve_workbench",
]
