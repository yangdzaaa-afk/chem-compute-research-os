"""Opt-in acceptance through the installed CLI and a fresh installed MCP session."""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

import pytest
from chem_compute_ops.service_backends import ServiceRuntime
from mcp.client.stdio import stdio_client

from mcp import ClientSession, StdioServerParameters


@pytest.mark.skipif(
    not os.environ.get("CHEM_COMPUTE_SERVICES_ACCEPTANCE_LAUNCHER"),
    reason="installed service acceptance not requested",
)
def test_installed_mcp_cli_with_real_minio_qdrant_redis():
    launcher = Path(os.environ["CHEM_COMPUTE_SERVICES_ACCEPTANCE_LAUNCHER"])
    evidence = Path(os.environ["CHEM_COMPUTE_EVIDENCE_ROOT"])
    evidence.mkdir(parents=True, exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix="service-acceptance-", dir=evidence))
    project = root / "project"
    project.mkdir()
    catalog = json.loads((Path.home() / ".config/chem-compute/services.json").read_text())
    token = uuid.uuid4().hex
    catalog["services"]["minio"]["bucket"] = "cc-service-test-" + token
    catalog["services"]["redis"]["key_prefix"] = "cc-service-test-" + token
    config = root / "services.json"
    config.write_text(json.dumps(catalog))
    config.chmod(0o600)
    environment = dict(
        os.environ,
        CHEM_COMPUTE_SERVICES_CONFIG=str(config),
        CHEM_COMPUTE_EXECUTION_MODE="assist",
        CHEM_COMPUTE_TOOL_PROFILE="daily",
    )
    runtime = ServiceRuntime(project, config_path=config)
    evidence_results = {"launcher": str(launcher), "project": str(project), "operations": []}

    def cli(action, request=None, probe=False):
        argv = [
            sys.executable,
            "-I",
            str(launcher),
            "--cli",
            "services",
            action,
            "--project",
            str(project),
            "--config",
            str(config),
            "--request",
            json.dumps(request or {}),
        ]
        if probe:
            argv.append("--probe")
        completed = subprocess.run(
            argv, capture_output=True, text=True, env=environment, timeout=120
        )
        assert completed.returncode == 0, (completed.stdout, completed.stderr[-1000:])
        result = json.loads(completed.stdout)
        assert result["status"] == "ok", result
        evidence_results["operations"].append(
            {"entry": "installed-cli", "action": action, "status": "ok"}
        )
        return result

    async def exercise():
        parameters = StdioServerParameters(
            command=sys.executable,
            args=["-I", str(launcher), "--server", "compute"],
            env=environment,
        )
        async with stdio_client(parameters) as streams, ClientSession(*streams) as session:
            initialized = await session.initialize()
            evidence_results["server_version"] = initialized.serverInfo.version
            available = await session.call_tool("chem_compute_list_tools", {"server": "services"})
            assert not available.isError

            async def call(action, arguments=None):
                response = await session.call_tool(
                    "chem_compute_call_tool",
                    {
                        "server": "services",
                        "tool": "services_" + action.replace("-", "_"),
                        "arguments": {
                            "project_root": str(project),
                            "config_path": str(config),
                            **(arguments or {}),
                        },
                    },
                )
                assert not response.isError, response
                envelope = response.structuredContent
                if envelope is None:
                    envelope = json.loads(response.content[0].text)
                result = envelope["result"]
                assert result["status"] == "ok", envelope
                evidence_results["operations"].append(
                    {"entry": "installed-mcp", "action": action, "status": "ok"}
                )
                return result

            status = cli("status", probe=True)
            assert all(item["authenticated"] for item in status["services"].values()), status
            source = project / "result.txt"
            content = b"verified installed services workflow\x00\xff"
            source.write_bytes(content)
            cli("file-put", {"source": source.name})
            cli("configure", {"settings": {"artifacts": "mirror"}})
            copied = await call("file-put", {"source": source.name})
            assert len(copied["receipt"]["locations"]) == 2
            plan = await call(
                "migration-plan", {"source": source.name, "settings": {"artifacts": "minio"}}
            )
            args = {"migration_id": plan["migration_id"]}
            cli("migration-apply", args)
            await call("migration-verify", args)
            await call("migration-activate", args)
            (project / "remote-only.txt").write_text("read this through MinIO")
            remote = await call("file-put", {"source": "remote-only.txt"})
            downloaded = cli(
                "file-get",
                {"artifact_id": remote["receipt"]["artifact_id"], "destination": "download.txt"},
            )
            assert downloaded["backend"] == "minio"
            assert (project / "download.txt").read_text() == "read this through MinIO"
            await call("migration-rollback", args)
            records = [
                {
                    "vector_id": "a",
                    "source_ref": "report-a.md",
                    "embedding": [1.0, 0.0, 0.0],
                    "metadata": {"text": "copper adsorption"},
                },
                {
                    "vector_id": "b",
                    "source_ref": "report-b.md",
                    "embedding": [0.0, 1.0, 0.0],
                    "metadata": {"text": "silver adsorption"},
                },
            ]
            vectors = project / "old.jsonl"
            vectors.write_text("\n".join(json.dumps(row) for row in records))
            vector_sha = hashlib.sha256(vectors.read_bytes()).hexdigest()
            plan = await call(
                "migration-plan",
                {
                    "kind": "search",
                    "source": vectors.name,
                    "format": "jsonl",
                    "settings": {
                        "retrieval": "compare",
                        "cache": "redis",
                        "embedding": {
                            "provider": "existing",
                            "model": "acceptance-v1",
                            "dimension": 3,
                        },
                    },
                },
            )
            args = {"migration_id": plan["migration_id"]}
            await call("migration-apply", args)
            await call("migration-verify", args)
            cli("migration-activate", args)
            first = await call("search-query", {"vector": [1.0, 0.0, 0.0], "top_k": 1})
            assert first["results"][0]["vector_id"] == "a", first
            assert first["results"][0]["score"] == pytest.approx(1.0)
            assert first["backend"] == "compare" and first["overlap"] == 1
            repeated = cli("search-query", {"vector": [1.0, 0.0, 0.0], "top_k": 1})
            assert repeated["cache_status"] == "hit", repeated
            status = await call("status", {"probe": True})
            assert all(item["feature_verified"] for item in status["services"].values()), status
            evidence_results.update(
                status=status,
                vector_id="a",
                vector_score=first["results"][0]["score"],
                cache_reused_across_mcp_cli=True,
                original_vectors_sha256=vector_sha,
                artifact_sha256=hashlib.sha256(content).hexdigest(),
            )
            await call("migration-rollback", args)
            assert (
                vectors.read_bytes()
                and hashlib.sha256(vectors.read_bytes()).hexdigest() == vector_sha
            )
            assert source.read_bytes() == content

    cleanup = {}
    try:
        asyncio.run(exercise())
        evidence_results["status"] = "ok"
    finally:
        # Unique bucket, project collections and cache prefix belong to this acceptance only.
        with runtime.qdrant() as client:
            names = [
                row.name
                for row in client.get_collections().collections
                if row.name.startswith("cc_p" + runtime.project_id[:24] + "_i")
            ]
            for name in names:
                client.delete_collection(name)
            cleanup["qdrant_collections_removed"] = len(names)
            cleanup["qdrant_remaining"] = [
                row.name for row in client.get_collections().collections if row.name in names
            ]
        client = runtime.s3()
        bucket = catalog["services"]["minio"]["bucket"]
        try:
            objects = client.list_objects_v2(Bucket=bucket).get("Contents", [])
            for item in objects:
                client.delete_object(Bucket=bucket, Key=item["Key"])
            client.delete_bucket(Bucket=bucket)
            cleanup["minio_test_bucket_removed"] = bucket not in [
                row["Name"] for row in client.list_buckets()["Buckets"]
            ]
        finally:
            client.close()
        with runtime.redis() as client:
            keys = list(client.scan_iter(match=catalog["services"]["redis"]["key_prefix"] + ":*"))
            if keys:
                client.delete(*keys)
            cleanup["redis_test_keys_removed"] = len(keys)
            cleanup["redis_remaining"] = list(
                client.scan_iter(match=catalog["services"]["redis"]["key_prefix"] + ":*")
            )
        evidence_results["cleanup"] = cleanup
        (root / "acceptance.json").write_text(
            json.dumps(evidence_results, ensure_ascii=False, indent=2)
        )
    assert (
        cleanup["minio_test_bucket_removed"]
        and not cleanup["qdrant_remaining"]
        and not cleanup["redis_remaining"]
    )
