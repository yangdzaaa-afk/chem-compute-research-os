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
