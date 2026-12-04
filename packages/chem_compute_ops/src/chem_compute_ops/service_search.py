"""Versioned local/Qdrant retrieval, source-preserving import and optional Redis cache."""

from __future__ import annotations

import json
import math
import os
import re
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from chem_compute_core.authorization import SideEffectLevel
from chem_compute_core.contracts import SecretRef
from chem_compute_core.service_backends import (
    EmbeddingSettings,
    ProjectServices,
    SearchRecord,
    SearchSnapshot,
)

from chem_compute_core import (
    AuthorizationTicketModel,
    VectorIndexDistance,
    VectorIndexRebuildRequest,
    VectorIndexRecord,
    build_qdrant_vector_index_profile,
)
from chem_compute_ops.qdrant_vector_index import QdrantVectorIndexAdapter
from chem_compute_ops.service_backends import ServiceRuntime, digest, file_digest
from chem_compute_ops.service_files import project_path

TEXT_SUFFIXES = {".txt", ".md", ".json", ".jsonl", ".yaml", ".yml", ".log"}


def embed(texts: list[str], settings: EmbeddingSettings) -> list[list[float]]:
    if settings.provider != "openai":
        raise ValueError("imported_embedding_provider_requires_explicit_query_vector")
    from openai import OpenAI

    key = os.environ.get(settings.api_key_env)
    if not key:
        raise ValueError("embedding_api_key_environment_not_set")
    with OpenAI(base_url=settings.base_url, api_key=key, timeout=60, max_retries=1) as client:
        result = client.embeddings.create(model=settings.model, input=texts)
    rows = sorted(result.data, key=lambda row: row.index)
    if [row.index for row in rows] != list(range(len(texts))):
        raise ValueError("embedding_response_count_mismatch")
    vectors = [row.embedding for row in rows]
    if any(len(vector) != settings.dimension for vector in vectors):
        raise ValueError("embedding_response_dimension_mismatch")
    return vectors


def source_snapshot(
    runtime: ServiceRuntime, source: Path, kind: str, embedding: dict[str, Any] | None = None
) -> SearchSnapshot:
    settings = EmbeddingSettings.model_validate(embedding) if embedding else None
    records = []
    if kind == "sqlite":
        with sqlite3.connect(source.as_uri() + "?mode=ro", uri=True) as connection:
            connection.row_factory = sqlite3.Row
            metadata = dict(connection.execute("select key, value from metadata").fetchall())
            if settings is None:
                raise ValueError("migration_requires_explicit_embedding_identity")
            if any(
                metadata.get(key) not in (None, "", getattr(settings, key))
                for key in ("provider", "model")
            ):
                raise ValueError("source_embedding_identity_mismatch")
            for row in connection.execute("select * from chunks order by chunk_id"):
                item = dict(row)
                vector = json.loads(item.pop("embedding"))
                records.append(
                    SearchRecord(
                        vector_id=item["chunk_id"],
                        source_ref=item["path"],
                        text=item.get("content", ""),
                        embedding=vector,
                        metadata=item,
                    )
                )
    elif kind == "jsonl":
        for line in source.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            item = json.loads(line)
            # Accept the existing VectorIndexRecord format without losing its metadata.
            metadata = item.get("metadata", {})
            if "artifact_receipt_refs" in item:
                metadata = {**metadata, "artifact_receipt_refs": item["artifact_receipt_refs"]}
            records.append(
                SearchRecord(
                    vector_id=item["vector_id"],
                    source_ref=item["source_ref"],
                    text=item.get("text", metadata.get("text", "")),
                    embedding=item.get("embedding", []),
                    metadata=metadata,
                )
            )
    elif kind == "documents":
        paths = sorted(source.rglob("*")) if source.is_dir() else [source]
        for candidate in paths:
            if (
                candidate.is_symlink()
                or not candidate.is_file()
                or candidate.suffix.lower() not in TEXT_SUFFIXES
            ):
                continue
            if any(part in {".git", ".venv", "node_modules"} for part in candidate.parts):
                continue
            if candidate.stat().st_size > 10 * 1024 * 1024:
                raise ValueError("document_exceeds_text_import_limit")
            content = candidate.read_text(encoding="utf-8")
            source_ref = candidate.relative_to(runtime.project).as_posix()
            sha = file_digest(candidate)
            # Explicit, versioned character chunking; no inference about scientific content.
            for start in range(0, len(content), 3000):
                text = content[start : start + 3000]
                records.append(
                    SearchRecord(
                        vector_id=digest([source_ref, sha, start]),
                        source_ref=source_ref,
                        text=text,
                        metadata={
                            "source_sha256": sha,
                            "start_character": start,
                            "chunking": "characters-3000-v1",
                        },
                    )
                )
        if settings:
            for start in range(0, len(records), 32):
                batch = records[start : start + 32]
                vectors = embed([record.text for record in batch], settings)
                records[start : start + 32] = [
                    record.model_copy(update={"embedding": vector})
                    for record, vector in zip(batch, vectors, strict=True)
                ]
    else:
        raise ValueError("unsupported_search_source_format")
    return SearchSnapshot(records=records, embedding=settings)


def install_snapshot(runtime: ServiceRuntime, snapshot: SearchSnapshot, settings: ProjectServices) -> dict[str, Any]:
    payload = snapshot.model_dump(mode="json")
    index_id = "index." + digest(payload)
    record = runtime.read("service_index", index_id)
    state: dict[str, Any] = (
        record.payload if record else {"index_id": index_id, "snapshot": payload, "qdrant": None}
    )
    # The local projection is retained for comparison, reconstruction and rollback.
    runtime.save("service_index", index_id, state)
    if settings.retrieval in {"qdrant", "compare"}:
        if snapshot.embedding is None or any(not row.embedding for row in snapshot.records):
            raise ValueError("qdrant_requires_complete_embeddings")
        connection = runtime.connection("qdrant", settings.qdrant_profile)
        alias = "cc_p" + runtime.project_id[:24] + "_i" + index_id[6:30]
        authorization_id = "services." + runtime.project_id[:24] + "." + index_id[6:30]
        api_key = runtime.credentials(connection).get("qdrant_api_key")
        profile = build_qdrant_vector_index_profile(
            profile_id=alias,
            index_uri=connection.endpoint,
            collection_name=alias,
            dimension=snapshot.embedding.dimension,
            distance=VectorIndexDistance.COSINE,
            provider_id=snapshot.embedding.provider + ":" + snapshot.embedding.model,
            authorization_ref=authorization_id,
            target_environment="project-services:" + runtime.project_id,
            shared_infrastructure_allowed=not url_is_loopback(connection.endpoint),
            api_key_secret_ref=_api_key_ref() if api_key else None,
            max_vectors=len(snapshot.records),
        )
        # A bounded internal execution record for the user's explicit import request.
        # No extra approval layer; never authorizes scheduler or scientific operations.
        ticket = AuthorizationTicketModel(
            authorization_ticket_id=authorization_id,
            approval_decision_ref=profile.authorization_ref,
            side_effect_level=SideEffectLevel.P4,
            allowed_actions=["vector_index.rebuild"],
            runner_profile_refs=[alias],
            allowed_commands=[f"vector_index.rebuild:{alias}:{index_id}"],
            resource_limits={"vector_count": len(snapshot.records)},
            target_environment=profile.target_environment,
            stop_conditions=["import failure"],
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        )
        request = VectorIndexRebuildRequest(
            profile=profile,
            records=tuple(
                VectorIndexRecord(
                    vector_id=row.vector_id,
                    source_ref=row.source_ref,
                    embedding=tuple(row.embedding),
                    metadata={"record": row.model_dump_json()},
                    artifact_receipt_refs=(index_id,),
                )
                for row in snapshot.records
            ),
            authorization_ticket=ticket,
            operator="project-services",
            purpose="explicit source-preserving index import",
            idempotency_key=index_id,
            authoritative_source_ref=index_id,
        )
        with runtime.qdrant(settings.qdrant_profile) as client:
            adapter = QdrantVectorIndexAdapter(
                profile,
                ticket=ticket,
                operator="project-services",
                purpose="daily retrieval",
                client_factory=lambda *_: client,
                secret_resolver=lambda _ref: api_key,
            )
            receipt = adapter.rebuild(request)
        if receipt.status.value not in {"rebuilt", "unchanged"}:
            raise ValueError("qdrant_index_verification_failed")
        state["qdrant"] = {
            "profile": settings.qdrant_profile,
            "endpoint": connection.endpoint,
            "collection": receipt.active_collection_name,
            "receipt": receipt.model_dump(mode="json"),
        }
        runtime.save("service_index", index_id, state)
        runtime.verified_use(
            "qdrant", settings.qdrant_profile, "index_rebuild_vector_readback", index_id
        )
    return {
        "status": "ok",
        "index_id": index_id,
        "records": len(snapshot.records),
        "local_verified": True,
        "qdrant_verified": state["qdrant"] is not None,
        "sources_preserved": True,
        "activated": False,
    }


def url_is_loopback(url: str) -> bool:
    from urllib.parse import urlsplit

    return urlsplit(url).hostname in {"127.0.0.1", "localhost", "::1"}


def verify_qdrant_snapshot(runtime: ServiceRuntime, state: dict[str, Any]) -> None:
    selected = state.get("qdrant")
    if not selected:
        raise ValueError("selected_index_not_migrated_to_qdrant")
    if runtime.connection("qdrant", selected["profile"]).endpoint != selected["endpoint"]:
        raise ValueError("stored_service_endpoint_changed")
    snapshot = SearchSnapshot.model_validate(state["snapshot"])
    expected = {record.vector_id: record for record in snapshot.records}
    observed = set()
    with runtime.qdrant(selected["profile"]) as client:
        offset = None
        while True:
            points, offset = client.scroll(
                collection_name=selected["collection"],
                limit=256,
                offset=offset,
                with_payload=True,
                with_vectors=True,
            )
            for point in points:
                payload = point.payload or {}
                vector_id = payload.get("vector_id")
                row = expected.get(vector_id) if isinstance(vector_id, str) else None
                if row is None or payload.get("authoritative_source_ref") != state["index_id"]:
                    raise ValueError("qdrant_source_reference_mismatch")
                if payload.get("metadata", {}).get("record") != row.model_dump_json():
                    raise ValueError("qdrant_record_readback_mismatch")
                norm = math.sqrt(sum(value * value for value in row.embedding))
                vector = point.vector
                if (
                    not isinstance(vector, list)
                    or len(vector) != len(row.embedding)
                    or any(
                        not math.isclose(actual, value / norm, rel_tol=1e-6, abs_tol=1e-7)
                        for actual, value in zip(vector, row.embedding, strict=True)
                    )
                ):
                    raise ValueError("qdrant_vector_readback_mismatch")
                observed.add(row.vector_id)
            if offset is None:
                break
    if observed != set(expected):
        raise ValueError("qdrant_record_count_mismatch")


def _api_key_ref() -> SecretRef:
    from chem_compute_core.contracts import SecretScope

    return SecretRef(
        secret_id="services.qdrant.api-key",
        env_var="CHEM_COMPUTE_QDRANT_API_KEY",
        scope=SecretScope.STAGING,
    )


def query_snapshot(runtime: ServiceRuntime, arguments: dict[str, Any]) -> dict[str, Any]:
    settings = runtime.settings()
    index_id = arguments.get("index_id") or settings.index_id
    index = runtime.read("service_index", index_id) if index_id else None
    if index is None:
        raise ValueError("search_index_not_selected")
    snapshot = SearchSnapshot.model_validate(index.payload["snapshot"])
    query = str(arguments.get("query", ""))
    vector = arguments.get("vector")
    top_k = int(arguments.get("top_k", 10))
    if not 1 <= top_k <= 100:
        raise ValueError("search_limit_must_be_between_1_and_100")
    mode = arguments.get("mode", "semantic" if vector is not None else "lexical")
    if mode not in {"semantic", "lexical"}:
        raise ValueError("unsupported_search_mode")
    if mode == "semantic":
        if vector is None:
            if snapshot.embedding is None:
                raise ValueError("semantic_query_requires_embedding_model")
            vector = embed([query], snapshot.embedding)[0]
        vector = SearchRecord(vector_id="query", source_ref="query", embedding=vector).embedding
        if not vector or snapshot.embedding is None or len(vector) != snapshot.embedding.dimension:
            raise ValueError("query_embedding_dimension_mismatch")
    key = digest([settings.model_dump(mode="json"), index_id, query, vector, mode, top_k])
    cached, cache_status = _cache(runtime, settings, key)
    if cached is not None:
        return {**cached, "cache_status": "hit"}
    local: list[dict[str, Any]] = []
    for row in snapshot.records:
        if mode == "semantic":
            if not row.embedding:
                continue
            assert vector is not None
            denominator = math.sqrt(sum(x * x for x in vector) * sum(x * x for x in row.embedding))
            score = sum(x * y for x, y in zip(vector, row.embedding, strict=True)) / denominator
        else:
            terms = re.findall(r"\w+", query.casefold())
            content = (row.text + " " + row.source_ref).casefold()
            score = float(sum(content.count(term) for term in terms))
            if not score:
                continue
        local.append({"score": score, **row.model_dump(exclude={"embedding"}, mode="json")})
    local.sort(key=lambda row: (-row["score"], row["vector_id"]))
    result: dict[str, Any] = {
        "status": "ok",
        "index_id": index_id,
        "mode": mode,
        "backend": "local",
        "results": local[:top_k],
        "cache_status": cache_status,
    }
    if settings.retrieval != "local" and mode == "semantic":
        selected = index.payload.get("qdrant")
        if not selected:
            raise ValueError("selected_index_not_migrated_to_qdrant")
        if runtime.connection("qdrant", selected["profile"]).endpoint != selected["endpoint"]:
            raise ValueError("stored_service_endpoint_changed")
        try:
            with runtime.qdrant(selected["profile"]) as client:
                response = client.query_points(
                    collection_name=selected["collection"],
                    query=vector,
                    limit=top_k,
                    with_payload=True,
                )
        except Exception as exc:
            if settings.retrieval != "compare":
                raise
            return {
                **result,
                "status": "partial",
                "comparison_status": "qdrant_unavailable",
                "comparison_error_type": type(exc).__name__,
                "fallback": "preserved_local_index",
            }
        rows = [
            {
                "score": point.score,
                **SearchRecord.model_validate_json(point.payload["metadata"]["record"]).model_dump(
                    exclude={"embedding"}, mode="json"
                ),
            }
            for point in response.points
        ]
        result.update(backend="qdrant", results=rows)
        if settings.retrieval == "compare":
            result.update(
                backend="compare",
                local_results=local[:top_k],
                overlap=len(
                    {x["vector_id"] for x in rows} & {x["vector_id"] for x in local[:top_k]}
                ),
            )
    elif settings.retrieval != "local":
        result["backend_reason"] = "lexical_queries_use_preserved_local_text"
    _cache(runtime, settings, key, result)
    return result


def _cache(runtime: ServiceRuntime, settings: ProjectServices, key: str, value: dict[str, Any] | None = None) -> tuple[dict[str, Any] | None, str]:
    if settings.cache == "off":
        return None, "disabled"
    try:
        connection = runtime.connection("redis", settings.redis_profile)
        name = f"{connection.key_prefix}:p:{runtime.project_id}:search:{key}"
        with runtime.redis(settings.redis_profile) as client:
            if value is None:
                raw = client.get(name)
                return json.loads(raw) if raw else None, "miss"
            client.set(name, json.dumps(value, allow_nan=False), ex=settings.cache_ttl_seconds)
            runtime.verified_use("redis", settings.redis_profile, "search_cache_set", key)
        return None, "stored"
    except Exception:
        return None, "unavailable_uncached"


def search_action(runtime: ServiceRuntime, action: str, arguments: dict[str, Any]) -> dict[str, Any]:
    if action == "query":
        return query_snapshot(runtime, arguments)
    if action == "import":
        source = project_path(runtime, arguments["source"])
        snapshot = source_snapshot(
            runtime,
            source,
            arguments.get("format", "documents"),
            arguments.get("embedding") or runtime.settings().model_dump()["embedding"],
        )
        result = install_snapshot(runtime, snapshot, runtime.settings())
        if arguments.get("activate", False):
            runtime.configure({"index_id": result["index_id"]})
            result["activated"] = True
        return result
    raise ValueError("unknown_search_action")
