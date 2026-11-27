from __future__ import annotations

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

from chem_compute_cli.workbench import _read_state, _write_json, service_health, stop_service


def test_process_identity_prevents_stopping_unrelated_listener(tmp_path, monkeypatch):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            body = json.dumps(
                {"service": "chem-compute-workbench", "instance_id": "other", "pid": os.getpid()}
            ).encode()
            self.send_response(200)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        evidence = tmp_path / "evidence"
        state_path = evidence / "workbench/service.json"
        state = {
            "instance_id": "expected",
            "pid": os.getpid(),
            "url": f"http://127.0.0.1:{server.server_port}/",
        }
        _write_json(state_path, state)
        monkeypatch.setattr(
            os, "kill", lambda *_args: (_ for _ in ()).throw(AssertionError("signal"))
        )
        assert service_health(state) is None
        assert stop_service(evidence) == {"status": "not_running", "signal_sent": False}
        assert _read_state(state_path) == state
    finally:
        server.shutdown()
        server.server_close()
        thread.join(2)


def test_state_writes_preserve_complete_json_and_refuse_symlinks(tmp_path):
    import pytest

    path = tmp_path / "service.json"
    _write_json(path, {"instance_id": "one"})
    _write_json(path, {"instance_id": "two", "projects": ["目录"]})
    assert _read_state(path)["projects"] == ["目录"]
    link = tmp_path / "link.json"
    link.symlink_to(path)
    with pytest.raises(ValueError, match="symlink"):
        _write_json(link, {})
    assert _read_state(path)["instance_id"] == "two"


def test_running_hub_accepts_new_project_seeds_over_http_without_restart(tmp_path, monkeypatch):
    from chem_compute_cli import workbench

    added = []
    state = {"service": "chem-compute-workbench", "instance_id": "shared-hub",
             "pid": os.getpid(), "runtime_identity": "fixture-runtime", "profile": {},
             "runtime_environment": {}, "projects": []}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps(state).encode())

        def do_POST(self):
            assert self.path == "/api/projects"
            added.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(201)
            self.end_headers()
            self.wfile.write(b'{"status":"added"}')

        def log_message(self, *_args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        state["url"] = f"http://127.0.0.1:{server.server_port}/"
        evidence = tmp_path / "evidence"
        workbench._write_json(evidence / "workbench/service.json", state)
        monkeypatch.setattr(workbench, "_runtime_identity", lambda: "fixture-runtime")
        monkeypatch.setattr(workbench.subprocess, "Popen", lambda *a, **k: (_ for _ in ()).throw(AssertionError("restart")))
        for name in ("project-a", "project-b"):
            root = tmp_path / name
            root.mkdir()
            result = workbench.start_service([root], evidence_root=evidence, detach=True)
            assert result["status"] == "already_running" and result["pid"] == os.getpid()
        assert added == [{"path": str(tmp_path / name)} for name in ("project-a", "project-b")]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(2)


def test_cli_start_accepts_empty_hub_and_open_can_start_it(tmp_path, monkeypatch):
    from typer.testing import CliRunner

    from chem_compute_cli import workbench

    calls = []
    evidence = tmp_path / "evidence"
    evidence.mkdir()

    def start(projects, **kwargs):
        calls.append((projects, kwargs))
        workbench._write_json(evidence / "workbench/service.json", {"url": "http://127.0.0.1:4173/"})
        return {"status": "running", "url": "http://127.0.0.1:4173/"}

    monkeypatch.setattr(workbench, "start_service", start)
    monkeypatch.setattr(workbench, "service_health", lambda _: None)
    monkeypatch.setattr(workbench.webbrowser, "open", lambda _: True)
    result = CliRunner().invoke(workbench.app, ["start", "--detach", "--no-host-profile", "--evidence-root", str(evidence)])
    assert result.exit_code == 0, result.output
    assert calls[0][0] == [] and calls[0][1]["detach"] is True
    result = CliRunner().invoke(workbench.app, ["open", "--evidence-root", str(evidence)])
    assert result.exit_code == 0, result.output
    assert calls[-1][0] == [] and calls[-1][1]["detach"] is True


def test_server_restarts_on_saved_port_after_an_active_connection(tmp_path, monkeypatch):
    import socket
    from types import SimpleNamespace

    import uvicorn

    from chem_compute_cli import workbench
    from chem_compute_ops import workbench_api

    ports = []

    class Server:
        def __init__(self, _configuration):
            pass

        def run(self, *, sockets):
            listener = sockets[0]
            assert listener.getsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR) != 0
            ports.append(listener.getsockname()[1])
            listener.listen(1)
            with socket.socket() as client:
                client.settimeout(2)
                client.connect(listener.getsockname())
                connection, _ = listener.accept()
                connection.sendall(b"closed by server")
                connection.close()
                assert client.recv(100) == b"closed by server"
                assert client.recv(100) == b""

    monkeypatch.setattr(workbench, "build_service", lambda _: SimpleNamespace(instance_id="restart-test"))
    monkeypatch.setattr(workbench_api, "create_workbench_app", lambda _: None)
    monkeypatch.setattr(uvicorn, "Config", lambda *a, **k: None)
    monkeypatch.setattr(uvicorn, "Server", Server)
    path = tmp_path / "service.json"
    workbench._write_json(path, {"instance_id": "restart-test", "port": 0})
    workbench.serve_config(path)
    assert workbench._read_state(path)["port"] == ports[0]
    workbench.serve_config(path)
    assert ports == [ports[0], ports[0]]


def test_stop_exits_with_a_browser_event_stream_still_connected(tmp_path):
    import signal
    import subprocess
    import sys
    import time
    import urllib.request
    from textwrap import dedent

    import pytest

    evidence = tmp_path / "evidence"
    state_path = evidence / "workbench/service.json"
    _write_json(state_path, {
        "instance_id": "event-stream-shutdown",
        "port": 0,
        "evidence_root": str(evidence),
        "static_root": str(tmp_path),
    })
    # Keep the real HTTP app, lifespan and SSE handler without discovering or
    # monitoring any machine-wide project or remote calculation.
    script = dedent("""\
        import sys
        from pathlib import Path
        from chem_compute_cli import workbench
        from chem_compute_ops.workbench_service import WorkbenchService

        workbench.build_service = lambda config: WorkbenchService(
            [], stores={}, evidence_root=Path(config["evidence_root"]),
            static_root=Path(config["static_root"]), instance_id=config["instance_id"],
        )
        workbench.serve_config(Path(sys.argv[1]))
        """)
    log_path = tmp_path / "server.log"
    with log_path.open("w", encoding="utf-8") as log:
        process = subprocess.Popen(
            [sys.executable, "-u", "-c", script, str(state_path)],
            cwd=tmp_path,
            env={**os.environ, "CHEM_COMPUTE_EVIDENCE_ROOT": str(evidence)},
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        try:
            deadline = time.monotonic() + 15
            while not service_health(state := _read_state(state_path)):
                if process.poll() is not None or time.monotonic() >= deadline:
                    pytest.fail("server did not start: " + log_path.read_text(encoding="utf-8"))
                time.sleep(0.05)
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with opener.open(state["url"] + "api/events", timeout=3) as stream:
                assert stream.headers.get_content_type() == "text/event-stream"
                assert stream.readline()
                assert stop_service(evidence) == {
                    "status": "stop_requested", "pid": process.pid, "signal_sent": True,
                }
                try:
                    process.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    pytest.fail("server waited indefinitely for the browser event stream")
                assert process.returncode in {0, -signal.SIGTERM}
                assert _read_state(state_path)["status"] == "stopped"
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=5)
