from __future__ import annotations

import contextlib
import json
import sqlite3
from pathlib import Path

import pytest
from chem_compute_core.service_backends import ProjectServices
from chem_compute_ops.service_backends import ServiceRuntime, service_action
from chem_compute_ops.service_files import file_action
from chem_compute_ops.service_migration import migration_action
from chem_compute_ops.service_search import search_action
from qdrant_client import QdrantClient


@pytest.fixture
def runtime(tmp_path, monkeypatch):
    project = tmp_path / "project"
    project.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(tmp_path / "evidence"))
    return ServiceRuntime(project, config_path=tmp_path / "config/services.json")


def connect(runtime, service):
    endpoint = {
        "minio": "http://localhost:9000",
        "qdrant": "http://localhost:6333",
        "redis": "redis://localhost:6379/0",
    }[service]
    return runtime.connect(service, {"endpoint": endpoint})


def test_default_local_needs_no_services_and_status_creates_nothing(runtime):
    report = runtime.status()
    assert report["settings"]["artifacts"] == "local"
    assert all(not row["configured"] for row in report["services"].values())
    assert not runtime.database.exists()
    assert not runtime.config_path.exists()


def test_qdrant_118_client_is_closed_without_requiring_native_context_protocol(runtime):
    connect(runtime, "qdrant")
    # qdrant-client 1.18 has close(), but lacks __enter__/__exit__.
    # Constructing it does not contact the service.
    with runtime.qdrant() as client:
        assert isinstance(client, QdrantClient)


def test_machine_connections_do_not_select_projects_and_choices_are_independent(runtime):
    connect(runtime, "minio")
    second = runtime.project.parent / "other"
    second.mkdir()
    other = ServiceRuntime(second, config_path=runtime.config_path)
    runtime.configure({"artifacts": "mirror"})
    assert runtime.settings().artifacts == "mirror"
    assert other.settings() == ProjectServices()
    assert other.status()["services"]["minio"]["selected_by_project"] is False
    if __import__("os").name != "nt":
        assert runtime.config_path.stat().st_mode & 0o077 == 0


def test_legacy_services_configuration_and_private_credentials(runtime):
    credentials = runtime.project.parent / "credentials.json"
    credentials.write_text(json.dumps({"minio_user": "name", "minio_password": "secret"}))
    credentials.chmod(0o600)
    runtime.config_path.parent.mkdir()
    runtime.config_path.write_text(
        json.dumps(
            {
                "schema_version": "chem_compute.local_services.v1",
                "credentials_file": str(credentials),
                "installation_root": "/some/runtime",
                "services": {"minio": {"endpoint": "http://localhost:9000"}},
            }
        )
    )
    restored = ServiceRuntime(runtime.project, config_path=runtime.config_path)
    assert restored.credentials(restored.connection("minio"))["minio_password"] == "secret"
    assert "secret" not in json.dumps(restored.status())


def test_local_file_roundtrip_and_no_overwrite(runtime):
    original = runtime.project / "原始.txt"
    original.write_bytes(b"scientific output\x00\xff")
    result = file_action(runtime, "put", {"source": original.name})
    artifact = result["receipt"]["artifact_id"]
    assert result["status"] == "ok"
    restored = file_action(runtime, "get", {"artifact_id": artifact, "destination": "copy.bin"})
    assert restored["status"] == "ok"
    assert (runtime.project / "copy.bin").read_bytes() == original.read_bytes()
    with pytest.raises(ValueError, match="already_exists"):
        file_action(runtime, "get", {"artifact_id": artifact, "destination": original.name})
    location = Path(result["receipt"]["locations"][0]["path"])
    location.write_bytes(b"corruption")
    failed = file_action(runtime, "get", {"artifact_id": artifact, "destination": "bad.bin"})
    assert failed["status"] == "error"
    assert not (runtime.project / "bad.bin").exists()


def test_mirror_partial_failure_reports_local_copy_and_preserves_source(runtime, monkeypatch):
    connect(runtime, "minio")
    runtime.configure({"artifacts": "mirror"})
    source = runtime.project / "output.txt"
    source.write_text("result")
    monkeypatch.setattr(runtime, "s3", lambda *_: (_ for _ in ()).throw(RuntimeError("offline")))
    result = file_action(runtime, "put", {"source": source.name})
    assert result["status"] == "partial"
    assert result["receipt"]["locations"][0]["backend"] == "local"
    assert result["failures"] == [{"backend": "minio", "error_type": "RuntimeError"}]
    assert source.read_text() == "result"


def test_file_migration_plan_resume_verify_activate_and_rollback(runtime):
    source = runtime.project / "outputs"
    source.mkdir()
    (source / "result.txt").write_text("preserve this")
    plan = migration_action(
        runtime, "plan", {"source": "outputs", "settings": {"cache_ttl_seconds": 120}}
    )
    assert plan["target_writes_performed"] is False
    assert not (runtime.directory / "objects").exists()
    args = {"migration_id": plan["migration_id"]}
    for action in ("apply", "apply", "verify", "activate"):
        assert migration_action(runtime, action, args)["status"] == "ok"
    assert runtime.settings().cache_ttl_seconds == 120
    result = migration_action(runtime, "rollback", args)
    assert result["target_copies_retained"] is True
    assert runtime.settings().cache_ttl_seconds == 60
    assert (source / "result.txt").read_text() == "preserve this"


def test_migration_detects_source_change_and_configuration_conflict(runtime):
    source = runtime.project / "file.txt"
    source.write_text("v1")
    plan = migration_action(runtime, "plan", {"source": source.name, "settings": {}})
    args = {"migration_id": plan["migration_id"]}
    source.write_text("v2")
    with pytest.raises(ValueError, match="source_changed"):
        migration_action(runtime, "apply", args)
    source.write_text("v1")
    migration_action(runtime, "apply", args)
    runtime.configure({"cache_ttl_seconds": 300})
    with pytest.raises(ValueError, match="changed_concurrently"):
        migration_action(runtime, "activate", args)
    assert runtime.settings().cache_ttl_seconds == 300


def test_document_local_search_without_embedding_provider(runtime):
    (runtime.project / "report.md").write_text("铜表面吸附计算\nCu adsorption result\n")
    imported = search_action(runtime, "import", {"source": "report.md", "activate": True})
    assert imported["activated"] is True
    result = search_action(runtime, "query", {"query": "adsorption"})
    assert result["results"][0]["source_ref"] == "report.md"
    assert result["backend"] == "local"
    assert result["cache_status"] == "disabled"


def write_vectors(runtime):
    source = runtime.project / "old.jsonl"
    rows = [
        {
            "vector_id": "alpha",
            "source_ref": "report-a.md",
            "embedding": [1.0, 0.0, 0.0],
            "metadata": {"text": "alpha copper adsorption"},
        },
        {
            "vector_id": "beta",
            "source_ref": "report-b.md",
            "embedding": [0.0, 1.0, 0.0],
            "metadata": {"text": "beta silver adsorption"},
        },
    ]
    source.write_text("\n".join(json.dumps(row) for row in rows))
    return source, {"provider": "existing", "model": "exact-v1", "dimension": 3}


def test_qdrant_migration_reuses_vectors_compares_and_rolls_back(runtime, monkeypatch):
    connect(runtime, "qdrant")
    source, embedding = write_vectors(runtime)
    client = QdrantClient(":memory:")
    monkeypatch.setattr(runtime, "qdrant", lambda *_: contextlib.nullcontext(client))
    original = source.read_bytes()
    plan = migration_action(
        runtime,
        "plan",
        {
            "kind": "search",
            "format": "jsonl",
            "source": source.name,
            "settings": {"retrieval": "compare", "embedding": embedding},
        },
    )
    assert client.get_collections().collections == []
    args = {"migration_id": plan["migration_id"]}
    migration_action(runtime, "apply", args)
    migration_action(runtime, "apply", args)
    assert runtime.settings().retrieval == "local"
    migration_action(runtime, "verify", args)
    migration_action(runtime, "activate", args)
    result = search_action(runtime, "query", {"vector": [1.0, 0.0, 0.0], "top_k": 1})
    assert result["backend"] == "compare"
    assert result["results"][0]["vector_id"] == "alpha"
    assert result["results"][0]["score"] == pytest.approx(1.0)
    assert result["overlap"] == 1
    with monkeypatch.context() as offline:
        offline.setattr(runtime, "qdrant", lambda *_: (_ for _ in ()).throw(ConnectionError()))
        fallback = search_action(runtime, "query", {"vector": [1.0, 0.0, 0.0], "top_k": 1})
        assert fallback["status"] == "partial"
        assert fallback["backend"] == "local"
        assert fallback["results"][0]["vector_id"] == "alpha"
        assert fallback["comparison_status"] == "qdrant_unavailable"
    migration_action(runtime, "rollback", args)
    assert runtime.settings().retrieval == "local"
    assert source.read_bytes() == original
    assert len(client.get_collections().collections) == 1
    client.close()


def test_redis_is_optional_retrieval_cache_and_failure_uses_uncached_result(runtime, monkeypatch):
    connect(runtime, "redis")
    (runtime.project / "file.md").write_text("adsorption")
    search_action(runtime, "import", {"source": "file.md", "activate": True})
    runtime.configure({"cache": "redis"})
    values = {}

    class Cache:
        def get(self, key):
            return values.get(key)

        def set(self, key, value, *, ex):
            assert ex == 60
            values[key] = value

    monkeypatch.setattr(runtime, "redis", lambda *_: contextlib.nullcontext(Cache()))
    assert search_action(runtime, "query", {"query": "adsorption"})["cache_status"] == "miss"
    assert search_action(runtime, "query", {"query": "adsorption"})["cache_status"] == "hit"
    assert all(runtime.project_id in key for key in values)
    monkeypatch.setattr(runtime, "redis", lambda *_: (_ for _ in ()).throw(ConnectionError()))
    result = search_action(runtime, "query", {"query": "adsorption"})
    assert result["status"] == "ok"
    assert result["cache_status"] == "unavailable_uncached"


def test_errors_do_not_echo_secret_urls_or_sdk_exceptions(runtime, monkeypatch):
    result = service_action(
        "connect",
        {
            "project_root": str(runtime.project),
            "config_path": str(runtime.config_path),
            "service": "minio",
            "connection": {"endpoint": "http://user:super-secret@host:9000"},
        },
    )
    assert result["status"] == "error"
    assert "super-secret" not in json.dumps(result)


def test_project_file_escape_is_rejected(runtime):
    result = service_action(
        "file-put", {"project_root": str(runtime.project), "source": "../outside"}
    )
    assert result["status"] == "error"


def test_sqlite_vector_migration_preserves_source_and_exact_model(runtime):
    source = runtime.project / "old.sqlite"
    with sqlite3.connect(source) as connection:
        connection.executescript(
            "create table metadata(key text, value text);"
            "create table chunks(chunk_id text,path text,content text,embedding text);"
        )
        connection.executemany(
            "insert into metadata values (?,?)", [("provider", "existing"), ("model", "v1")]
        )
        connection.execute(
            "insert into chunks values (?,?,?,?)", ("old-id", "old.md", "text", "[1,0,0]")
        )
    original = source.read_bytes()
    args = {
        "source": source.name,
        "format": "sqlite",
        "kind": "search",
        "settings": {"embedding": {"provider": "existing", "model": "v1", "dimension": 3}},
    }
    plan = migration_action(runtime, "plan", args)
    for action in ("apply", "verify", "activate"):
        migration_action(runtime, action, {"migration_id": plan["migration_id"]})
    result = search_action(runtime, "query", {"vector": [1.0, 0.0, 0.0]})
    assert result["results"][0]["vector_id"] == "old-id"
    assert source.read_bytes() == original


@pytest.mark.parametrize("operation,phase", [("activate", "active"), ("rollback", "rolled_back")])
def test_migration_resumes_if_interrupted_after_configuration_switch(
    runtime, monkeypatch, operation, phase
):
    (runtime.project / "file.txt").write_text("result")
    plan = migration_action(
        runtime, "plan", {"source": "file.txt", "settings": {"cache_ttl_seconds": 70}}
    )
    args = {"migration_id": plan["migration_id"]}
    migration_action(runtime, "apply", args)
    if operation == "rollback":
        migration_action(runtime, "activate", args)
    original_save = runtime.save

    def interrupted_save(scope, key, payload, **kwargs):
        if scope == "service_migration" and payload["phase"] == phase:
            raise RuntimeError("process interrupted after switching")
        return original_save(scope, key, payload, **kwargs)

    monkeypatch.setattr(runtime, "save", interrupted_save)
    with pytest.raises(RuntimeError, match="interrupted"):
        migration_action(runtime, operation, args)
    monkeypatch.setattr(runtime, "save", original_save)
    assert migration_action(runtime, operation, args)["phase"] == phase
