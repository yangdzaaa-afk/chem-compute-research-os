from __future__ import annotations

import json
from pathlib import Path

from _mcp_test_helpers import (
    initialize_mcp,
    mcp_request,
    start_mcp_server,
)


def test_authorization_mcp_can_create_and_check_ticket(tmp_path: Path) -> None:
    process = start_mcp_server("authorization")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "authorization_create_ticket",
                    "arguments": {
                        "ticket_id": "TEST-AUTH-0001",
                        "ticket_root": str(tmp_path),
                        "purpose": "pytest smoke",
                        "operator": "pytest",
                        "target": "local",
                        "resource_budget": "no external compute",
                        "walltime_budget": "PT5M",
                        "allowed_commands": ["hostname", "whoami", "squeue -h"],
                        "expected_artifacts": [],
                        "stop_condition": "stop after smoke",
                        "ttl_seconds": 600,
                    },
                },
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])
        assert payload["status"] == "ok"
        ticket_path = payload["ticket_path"]

        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {
                    "name": "authorization_check_ticket",
                    "arguments": {"ticket_path": ticket_path, "command": "hostname"},
                },
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])
        assert payload["status"] == "authorized"
    finally:
        process.kill()


def test_repair_verify_mcp_classifies_pytest_failure() -> None:
    process = start_mcp_server("repair-verify")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "classify_failure",
                    "arguments": {
                        "output": "FAILED tests/test_example.py::test_x - AssertionError"
                    },
                },
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])
        assert payload["status"] == "ok"
        assert payload["failure_class"] == "pytest"
    finally:
        process.kill()
