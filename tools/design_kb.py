from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Iterable
from dataclasses import dataclass
from http.client import IncompleteRead
from pathlib import Path
from typing import Any, Protocol

import yaml

DEFAULT_DOCS_ROOT = Path(r"D:\SYSTEM\Desktop\ChemCompute_终态设计文档树")
DEFAULT_DB_PATH = Path(r"D:\SYSTEM\Desktop\ChemCompute_终态设计文档树\.kb\design_kb.sqlite")
DEFAULT_PROVIDER = "siliconflow"
DEFAULT_MODEL = "Qwen/Qwen3-VL-Embedding-8B"
DEFAULT_BASE_URL = "https://api.siliconflow.cn/v1"
RAW_TOOL_PREFIX = "07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/"
LARGE_RAW_PRIORITY = "P3_raw_large"
DEFAULT_INDEX_PRIORITIES = {"P0", "P1", "P2", "P2_raw"}
DOC_INDEX_FILENAME = "DOC_INDEX.yaml"
INDEXABLE_SUFFIXES = {".md", ".yaml", ".yml", ".json", ".txt"}
HIGH_PRIORITY_LAYERS = {
    "00_总览",
    "01_总系统",
    "02_控制与编排",
    "03_执行与数据",
    "04_共性子程序",
}
KEYWORD_CANDIDATES = (
    "VASP",
    "Gaussian",
    "MD",
    "ML",
    "OSS",
    "Codex",
    "fixture",
    "acceptance",
    "repair",
    "campaign",
    "state",
    "slice",
    "capability",
    "CLI",
    "evidence",
    "authorization",
    "artifact",
    "provenance",
    "source",
    "model",
    "queue",
    "prompt",
    "anchor",
    "ResearchDecisionPackage",
    "MissionDraft",
    "ResearchQuestion",
    "CandidateWorkflowSet",
    "MethodDecision",
    "ModelingDecision",
    "ParameterDecisionSet",
    "科研",
    "调研",
    "方案",
    "方法",
    "参数",
    "决策",
    "候选",
    "路线",
    "知识库",
    "向量",
)


@dataclass(frozen=True)
class DocumentRecord:
    doc_id: str
    path: str
    title: str
    layer: str
    owner: str
    capability_refs: tuple[str, ...]
    slice_refs: tuple[str, ...]
    keywords: tuple[str, ...]
    chunk_priority: str
    update_policy: str


@dataclass(frozen=True)
class ChunkRecord:
    chunk_id: str
    doc: DocumentRecord
    heading_path: str
    content: str
    content_sha256: str
    token_estimate: int


@dataclass(frozen=True)
class DocumentIndexState:
    path: str
    document_hash: str
    chunk_count: int


@dataclass(frozen=True)
class QueryResult:
    score: float
    chunk_id: str
    doc_id: str
    path: str
    title: str
    heading_path: str
    owner: str
    capability_refs: tuple[str, ...]
    slice_refs: tuple[str, ...]
    keywords: tuple[str, ...]
    chunk_priority: str
    text_preview: str


class EmbeddingProvider(Protocol):
    provider_name: str
    model: str

    def embed(self, texts: list[str]) -> list[list[float]]: ...


class OfflineHashEmbeddingProvider:
    provider_name = "offline"

    def __init__(self, model: str = "offline-hash-v1", dimensions: int = 128) -> None:
        self.model = model
        self.dimensions = dimensions

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_one(text) for text in texts]

    def _embed_one(self, text: str) -> list[float]:
        vector = [0.0] * self.dimensions
        tokens = re.findall(r"[\w\u4e00-\u9fff]+", text.lower())
        for token in tokens:
            digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
            bucket = int.from_bytes(digest[:4], "big") % self.dimensions
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vector[bucket] += sign
        return normalize_vector(vector)


class SiliconFlowEmbeddingProvider:
    provider_name = "siliconflow"

    def __init__(self, model: str, base_url: str, api_key: str) -> None:
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        payload = json.dumps({"model": self.model, "input": texts}, ensure_ascii=False).encode(
            "utf-8"
        )
        raw = self._post_with_retry(payload)
        data = json.loads(raw)
        rows = data.get("data")
        if not isinstance(rows, list):
            raise RuntimeError("SiliconFlow embeddings response missing data[]")
        rows = sorted(rows, key=lambda row: row.get("index", 0))
        vectors = []
        for row in rows:
            embedding = row.get("embedding")
            if not isinstance(embedding, list):
                raise RuntimeError("SiliconFlow embeddings response row missing embedding")
            vectors.append(normalize_vector([float(value) for value in embedding]))
        if len(vectors) != len(texts):
            raise RuntimeError(
                f"SiliconFlow embeddings returned {len(vectors)} vectors for {len(texts)} inputs"
            )
        return vectors

    def _post_with_retry(self, payload: bytes) -> str:
        transient_errors: tuple[type[BaseException], ...] = (
            TimeoutError,
            IncompleteRead,
            json.JSONDecodeError,
            urllib.error.URLError,
        )
        last_error: BaseException | None = None
        for attempt in range(1, 5):
            request = urllib.request.Request(
                f"{self.base_url}/embeddings",
                data=payload,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                method="POST",
            )
            try:
                with urllib.request.urlopen(request, timeout=120) as response:
                    raw = response.read().decode("utf-8")
                json.loads(raw)
                return raw
            except urllib.error.HTTPError as exc:
                detail = exc.read().decode("utf-8", errors="replace")
                if exc.code not in {408, 429, 500, 502, 503, 504}:
                    raise RuntimeError(f"SiliconFlow embeddings HTTP {exc.code}: {detail}") from exc
                last_error = RuntimeError(f"SiliconFlow embeddings HTTP {exc.code}: {detail}")
            except transient_errors as exc:
                last_error = exc
            if attempt < 4:
                time.sleep(min(2**attempt, 10))
        raise RuntimeError(
            f"SiliconFlow embeddings request failed after retries: {last_error}"
        ) from last_error


def get_embedding_provider(provider: str, model: str) -> EmbeddingProvider:
    provider = provider.lower()
    if provider == "offline":
        return OfflineHashEmbeddingProvider(model=model)
    if provider == "siliconflow":
        api_key = os.environ.get("SILICONFLOW_API_KEY")
        if not api_key:
            raise SystemExit("SILICONFLOW_API_KEY is required for provider=siliconflow")
        base_url = os.environ.get("SILICONFLOW_BASE_URL", DEFAULT_BASE_URL)
        return SiliconFlowEmbeddingProvider(model=model, base_url=base_url, api_key=api_key)
    raise SystemExit(f"Unknown embedding provider: {provider}")


def normalize_vector(vector: list[float]) -> list[float]:
    norm = math.sqrt(sum(value * value for value in vector))
    if norm == 0:
        return vector
    return [value / norm for value in vector]


def vector_to_json(vector: list[float]) -> str:
    return json.dumps(vector, separators=(",", ":"))


def vector_from_json(text: str) -> list[float]:
    data = json.loads(text)
    if not isinstance(data, list):
        raise ValueError("stored vector is not a JSON list")
    return [float(value) for value in data]


def document_hash_for_chunk_fingerprints(fingerprints: Iterable[tuple[str, str]]) -> str:
    digest = hashlib.sha256()
    for chunk_id, content_sha256 in sorted(fingerprints):
        digest.update(chunk_id.encode("utf-8"))
        digest.update(b"\0")
        digest.update(content_sha256.encode("utf-8"))
        digest.update(b"\0")
    return digest.hexdigest()


def document_hash_for_chunks(chunks: list[ChunkRecord]) -> str:
    return document_hash_for_chunk_fingerprints(
        (chunk.chunk_id, chunk.content_sha256) for chunk in chunks
    )


def cosine_similarity(left: list[float], right: list[float]) -> float:
    return sum(a * b for a, b in zip(left, right, strict=False))


def lexical_score(query: str, row: sqlite3.Row) -> float:
    terms = {
        term.lower()
        for term in re.findall(r"[\w\u4e00-\u9fff\.\-]+", query)
        if len(term.strip()) >= 2
    }
    if not terms:
        return 0.0
    haystack = " ".join(
        str(row[column]) for column in ("path", "title", "heading_path", "content") if row[column]
    ).lower()
    hits = sum(1 for term in terms if term in haystack)
    return min(hits / len(terms), 1.0)


def retrieval_priority_score(row: sqlite3.Row) -> float:
    priority = str(row["chunk_priority"])
    if priority == "P0":
        return 0.06
    if priority == "P1":
        return 0.04
    if priority == "P2":
        return 0.02
    if priority == "P2_raw":
        return -0.08
    if priority == LARGE_RAW_PRIORITY:
        return -0.12
    return 0.0


def doc_id_for_path(path: str) -> str:
    return f"doc.{hashlib.sha1(path.encode('utf-8')).hexdigest()[:12]}"


def iter_indexable_document_paths(docs_root: Path) -> list[str]:
    paths = []
    for path in docs_root.rglob("*"):
        if not path.is_file():
            continue
        if ".kb" in path.parts:
            continue
        if path.suffix.lower() not in INDEXABLE_SUFFIXES:
            continue
        paths.append(path.relative_to(docs_root).as_posix())
    return sorted(paths)


def load_doc_index(docs_root: Path) -> list[DocumentRecord]:
    index_path = docs_root / DOC_INDEX_FILENAME
    if not index_path.exists():
        raise SystemExit(f"Missing DOC_INDEX.yaml under {docs_root}")
    data = yaml.safe_load(index_path.read_text(encoding="utf-8"))
    rows = data.get("documents") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        raise SystemExit("DOC_INDEX.yaml must contain documents[]")
    records = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        path = str(row.get("path", ""))
        if not path:
            continue
        records.append(
            DocumentRecord(
                doc_id=str(row.get("doc_id", "")),
                path=path,
                title=str(row.get("title", "")),
                layer=str(row.get("layer", "")),
                owner=str(row.get("owner", "")),
                capability_refs=tuple(str(value) for value in row.get("capability_refs", []) or []),
                slice_refs=tuple(str(value) for value in row.get("slice_refs", []) or []),
                keywords=tuple(str(value) for value in row.get("keywords", []) or []),
                chunk_priority=str(row.get("chunk_priority", "")),
                update_policy=str(row.get("update_policy", "")),
            )
        )
    return records


def load_doc_index_data(docs_root: Path) -> dict[str, Any]:
    index_path = docs_root / DOC_INDEX_FILENAME
    if not index_path.exists():
        raise SystemExit(f"Missing DOC_INDEX.yaml under {docs_root}")
    data = yaml.safe_load(index_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise SystemExit("DOC_INDEX.yaml must contain a YAML object")
    rows = data.get("documents")
    if not isinstance(rows, list):
        raise SystemExit("DOC_INDEX.yaml must contain documents[]")
    return data


def find_unindexed_document_paths(docs_root: Path, records: Iterable[DocumentRecord]) -> list[str]:
    indexed_paths = {doc.path for doc in records}
    return [path for path in iter_indexable_document_paths(docs_root) if path not in indexed_paths]


def title_for_document_path(path: str) -> str:
    stem = Path(path).stem
    if stem == "DOC_INDEX":
        return "DOC_INDEX"
    return re.sub(r"^[0-9A-Z]+[_-]+", "", stem).replace("_", " ").strip() or stem


def infer_owner(path: str) -> str:
    lowered = path.lower()
    owner_terms = (
        ("vasp", "chem_compute_vasp"),
        ("gaussian", "chem_compute_gaussian"),
        ("分子动力学", "chem_compute_md"),
        ("machine_learning", "chem_compute_ml"),
        ("机器学习", "chem_compute_ml"),
        ("literature", "chem_compute_lit"),
        ("文献", "chem_compute_lit"),
        ("knowledge", "chem_compute_knowledge"),
        ("知识", "chem_compute_knowledge"),
        ("campaign", "chem_compute_campaign"),
        ("任务中枢", "chem_compute_campaign"),
        ("科研决策", "chem_compute_campaign"),
        ("控制与编排", "chem_compute_campaign"),
        ("ops", "chem_compute_ops"),
        ("修复", "chem_compute_ops"),
    )
    for term, owner in owner_terms:
        if term in lowered or term in path:
            return owner
    if re.search(r"(^|[/_\-])ml($|[/_.\-])", lowered):
        return "chem_compute_ml"
    if re.search(r"(^|[/_\-])md($|[/_.\-])", lowered):
        return "chem_compute_md"
    return "cross_package"


def infer_chunk_priority(path: str, layer: str) -> str:
    suffix = Path(path).suffix.lower()
    if path == DOC_INDEX_FILENAME or layer == "08_实施规格":
        return "P0"
    if layer in HIGH_PRIORITY_LAYERS:
        return "P0"
    if RAW_TOOL_PREFIX in path:
        if suffix == ".json" and "summary" not in path.lower() and "delta" not in path.lower():
            return LARGE_RAW_PRIORITY
        return "P1"
    if layer in {"05_领域子程序", "06_治理与参考"}:
        return "P1"
    return "P2"


def infer_keywords(path: str, title: str, owner: str, content_preview: str = "") -> list[str]:
    path_without_suffix = str(Path(path).with_suffix(""))
    haystack = f"{path_without_suffix} {title} {owner} {content_preview}"
    keywords = [keyword for keyword in KEYWORD_CANDIDATES if keyword.lower() in haystack.lower()]
    path_parts = [part for part in re.split(r"[/_.\-\s]+", path) if part]
    for part in path_parts[-4:]:
        if part not in keywords:
            keywords.append(part)
    return keywords[:24]


def infer_document_record(
    path: str,
    previous: dict[str, Any] | None = None,
    *,
    docs_root: Path | None = None,
) -> dict[str, Any]:
    parts = path.split("/")
    layer = parts[0] if len(parts) > 1 else "root"
    layer_id = layer.split("_", 1)[0] if layer != "root" else "root"
    title = title_for_document_path(path)
    owner = infer_owner(path)
    chunk_priority = infer_chunk_priority(path, layer)
    content_preview = ""
    if docs_root is not None:
        target = docs_root / path
        if target.exists() and target.suffix.lower() in {".md", ".txt"}:
            content_preview = target.read_text(encoding="utf-8", errors="replace")[:8000]
    record: dict[str, Any] = {
        "doc_id": doc_id_for_path(path),
        "path": path,
        "display_path": path,
        "title": title,
        "layer": layer,
        "layer_id": layer_id,
        "owner": owner,
        "capability_refs": [],
        "slice_refs": [],
        "keywords": infer_keywords(path, title, owner, content_preview),
        "chunk_priority": chunk_priority,
        "update_policy": "auto_refresh_when_document_tree_or_metadata_changes",
    }
    if previous:
        record.update(previous)
        record["path"] = path
        record["display_path"] = str(previous.get("display_path") or path)
        record.setdefault("doc_id", doc_id_for_path(path))
        record.setdefault("title", title)
        record.setdefault("layer", layer)
        record.setdefault("layer_id", layer_id)
        record.setdefault("owner", owner)
        record.setdefault("capability_refs", [])
        record.setdefault("slice_refs", [])
        record.setdefault("keywords", infer_keywords(path, title, owner, content_preview))
        record.setdefault("chunk_priority", chunk_priority)
        record.setdefault("update_policy", "auto_refresh_when_document_tree_or_metadata_changes")
    return record


def refresh_doc_index(docs_root: Path) -> dict[str, Any]:
    data = load_doc_index_data(docs_root)
    existing_rows = [row for row in data["documents"] if isinstance(row, dict) and row.get("path")]
    previous_by_path = {str(row["path"]): row for row in existing_rows}
    actual_paths = iter_indexable_document_paths(docs_root)
    refreshed_rows = [
        infer_document_record(path, previous_by_path.get(path), docs_root=docs_root)
        for path in actual_paths
    ]
    removed_paths = sorted(set(previous_by_path) - set(actual_paths))
    added_paths = sorted(set(actual_paths) - set(previous_by_path))
    old_last_refreshed = data.get("last_refreshed_at_unix")
    data["documents"] = refreshed_rows
    coverage = data.setdefault("coverage", {})
    if isinstance(coverage, dict):
        coverage["documents_indexed"] = len(refreshed_rows)
        coverage["slice_cards_indexed"] = sum(
            "08_实施规格/04_SLICE_CARDS/" in row["path"] for row in refreshed_rows
        )
        coverage["codex_slice_prompts_indexed"] = sum(
            "08_实施规格/09_CODEX_SLICE_PROMPTS/" in row["path"] for row in refreshed_rows
        )
        coverage["tool_audit_raw_files_indexed"] = sum(
            RAW_TOOL_PREFIX in row["path"] for row in refreshed_rows
        )
        coverage["archived_zip_files_indexed"] = sum(
            row["path"].lower().endswith(".zip") for row in refreshed_rows
        )
        coverage["embedding_backend_configs_indexed"] = sum(
            "知识库向量索引后端" in row["path"] for row in refreshed_rows
        )
    index_path = docs_root / DOC_INDEX_FILENAME
    should_write = bool(added_paths or removed_paths)
    if not should_write:
        old_rows_by_path = {str(row["path"]): row for row in existing_rows}
        should_write = any(old_rows_by_path.get(str(row["path"])) != row for row in refreshed_rows)
    if should_write:
        data["last_refreshed_at_unix"] = int(time.time())
    elif old_last_refreshed is not None:
        data["last_refreshed_at_unix"] = old_last_refreshed
    rendered = yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=120)
    previous_text = index_path.read_text(encoding="utf-8") if index_path.exists() else ""
    file_changed = previous_text != rendered
    if file_changed:
        index_path.write_text(rendered, encoding="utf-8")
    return {
        "doc_index_path": str(index_path),
        "documents": len(refreshed_rows),
        "added_paths": added_paths,
        "removed_paths": removed_paths,
        "file_changed": file_changed,
    }


def build_chunks(
    docs_root: Path,
    records: Iterable[DocumentRecord],
    *,
    include_large_raw: bool,
    include_priorities: set[str] | None = None,
) -> list[ChunkRecord]:
    chunks: list[ChunkRecord] = []
    for doc in records:
        if include_priorities is not None and doc.chunk_priority not in include_priorities:
            continue
        path = docs_root / doc.path
        if not path.exists():
            continue
        if doc.chunk_priority == LARGE_RAW_PRIORITY and not include_large_raw:
            continue
        suffix = path.suffix.lower()
        if suffix == ".md":
            doc_chunks = chunk_markdown(path, doc)
        elif suffix in {".yaml", ".yml"}:
            doc_chunks = chunk_yaml(path, doc)
        elif suffix == ".txt":
            doc_chunks = chunk_text(path, doc)
        elif suffix == ".json":
            doc_chunks = chunk_json(path, doc, include_large_raw=include_large_raw)
        else:
            doc_chunks = [chunk_from_text(doc, "file", f"{doc.title}\n{doc.path}")]
        chunks.extend(doc_chunks)
    return chunks


def find_missing_doc_paths(docs_root: Path, records: Iterable[DocumentRecord]) -> list[str]:
    return [doc.path for doc in records if not (docs_root / doc.path).exists()]


def chunk_markdown(path: Path, doc: DocumentRecord) -> list[ChunkRecord]:
    text = path.read_text(encoding="utf-8", errors="replace")
    heading_stack: list[str] = []
    current_heading = "document"
    current_lines: list[str] = []
    chunks: list[ChunkRecord] = []
    for line in text.splitlines():
        match = re.match(r"^(#{1,6})\s+(.+)$", line)
        if match:
            if current_lines:
                chunks.append(
                    chunk_from_text(
                        doc, " > ".join(heading_stack) or current_heading, "\n".join(current_lines)
                    )
                )
            level = len(match.group(1))
            title = match.group(2).strip()
            heading_stack = heading_stack[: level - 1]
            heading_stack.append(title)
            current_heading = " > ".join(heading_stack)
            current_lines = [line]
        else:
            current_lines.append(line)
    if current_lines:
        chunks.append(
            chunk_from_text(
                doc, " > ".join(heading_stack) or current_heading, "\n".join(current_lines)
            )
        )
    return split_large_chunks(chunks)


def chunk_yaml(path: Path, doc: DocumentRecord) -> list[ChunkRecord]:
    text = path.read_text(encoding="utf-8", errors="replace")
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError:
        return split_large_chunks([chunk_from_text(doc, "yaml", text)])
    if not isinstance(data, dict):
        return split_large_chunks([chunk_from_text(doc, "yaml", text)])
    chunks = []
    for key, value in data.items():
        rendered = yaml.safe_dump({key: value}, allow_unicode=True, sort_keys=False, width=120)
        chunks.append(chunk_from_text(doc, str(key), rendered))
    return split_large_chunks(chunks)


def chunk_text(path: Path, doc: DocumentRecord) -> list[ChunkRecord]:
    text = path.read_text(encoding="utf-8", errors="replace")
    blocks = [block.strip() for block in re.split(r"\n\s*\n", text) if block.strip()]
    if not blocks:
        return []
    chunks = [
        chunk_from_text(doc, f"text block {index + 1}", block) for index, block in enumerate(blocks)
    ]
    return split_large_chunks(chunks)


def chunk_json(path: Path, doc: DocumentRecord, *, include_large_raw: bool) -> list[ChunkRecord]:
    text = path.read_text(encoding="utf-8", errors="replace")
    if doc.chunk_priority == LARGE_RAW_PRIORITY and not include_large_raw:
        return []
    if doc.chunk_priority == LARGE_RAW_PRIORITY:
        summary = json_file_summary(path, text)
        return [chunk_from_text(doc, "large json metadata", summary)]
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return split_large_chunks([chunk_from_text(doc, "json", text)])
    if isinstance(data, dict):
        chunks = []
        for key, value in data.items():
            rendered = json.dumps({key: value}, ensure_ascii=False, indent=2)
            chunks.append(chunk_from_text(doc, str(key), rendered))
        return split_large_chunks(chunks)
    return split_large_chunks([chunk_from_text(doc, "json", text)])


def json_file_summary(path: Path, text: str) -> str:
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return f"large raw JSON file: {path.name}\nbytes: {len(text.encode('utf-8'))}"
    if isinstance(data, dict):
        keys = list(data.keys())[:50]
        return (
            f"large raw JSON file: {path.name}\n"
            f"bytes: {len(text.encode('utf-8'))}\n"
            f"top_level_type: object\n"
            f"top_level_keys: {', '.join(str(key) for key in keys)}"
        )
    if isinstance(data, list):
        return (
            f"large raw JSON file: {path.name}\n"
            f"bytes: {len(text.encode('utf-8'))}\n"
            f"top_level_type: array\n"
            f"items: {len(data)}"
        )
    return (
        f"large raw JSON file: {path.name}\n"
        f"bytes: {len(text.encode('utf-8'))}\n"
        f"top_level_type: {type(data).__name__}"
    )


def split_large_chunks(chunks: list[ChunkRecord], max_chars: int = 3500) -> list[ChunkRecord]:
    result: list[ChunkRecord] = []
    for chunk in chunks:
        if len(chunk.content) <= max_chars:
            result.append(chunk)
            continue
        parts = [
            chunk.content[index : index + max_chars]
            for index in range(0, len(chunk.content), max_chars)
        ]
        for index, part in enumerate(parts, start=1):
            result.append(chunk_from_text(chunk.doc, f"{chunk.heading_path} / part {index}", part))
    return result


def chunk_from_text(doc: DocumentRecord, heading_path: str, content: str) -> ChunkRecord:
    cleaned = content.strip()
    digest_input = f"{doc.path}\n{heading_path}\n{cleaned}".encode()
    chunk_id = hashlib.sha1(digest_input).hexdigest()[:16]
    content_sha256 = hashlib.sha256(cleaned.encode("utf-8")).hexdigest()
    token_estimate = max(1, len(cleaned) // 4)
    return ChunkRecord(
        chunk_id=chunk_id,
        doc=doc,
        heading_path=heading_path,
        content=cleaned,
        content_sha256=content_sha256,
        token_estimate=token_estimate,
    )


def init_db(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.executescript(
            """
            create table if not exists metadata (
              key text primary key,
              value text not null
            );
            create table if not exists chunks (
              chunk_id text primary key,
              doc_id text not null,
              path text not null,
              title text not null,
              heading_path text not null,
              layer text not null,
              owner text not null,
              capability_refs text not null,
              slice_refs text not null,
              keywords text not null,
              chunk_priority text not null,
              update_policy text not null,
              content text not null,
              content_sha256 text not null,
              token_estimate integer not null,
              embedding text not null
            );
            create table if not exists documents (
              path text primary key,
              doc_id text not null,
              document_hash text not null,
              chunk_count integer not null,
              owner text not null,
              chunk_priority text not null,
              updated_at_unix integer not null
            );
            create index if not exists idx_chunks_path on chunks(path);
            create index if not exists idx_chunks_owner on chunks(owner);
            create index if not exists idx_chunks_priority on chunks(chunk_priority);
            """
        )


def chunk_insert_row(chunk: ChunkRecord, embedding: list[float]) -> tuple[Any, ...]:
    return (
        chunk.chunk_id,
        chunk.doc.doc_id,
        chunk.doc.path,
        chunk.doc.title,
        chunk.heading_path,
        chunk.doc.layer,
        chunk.doc.owner,
        json.dumps(list(chunk.doc.capability_refs), ensure_ascii=False),
        json.dumps(list(chunk.doc.slice_refs), ensure_ascii=False),
        json.dumps(list(chunk.doc.keywords), ensure_ascii=False),
        chunk.doc.chunk_priority,
        chunk.doc.update_policy,
        chunk.content,
        chunk.content_sha256,
        chunk.token_estimate,
        vector_to_json(embedding),
    )


def insert_chunk_batch(
    conn: sqlite3.Connection,
    batch: list[ChunkRecord],
    embeddings: list[list[float]],
) -> None:
    conn.executemany(
        """
        insert into chunks (
          chunk_id, doc_id, path, title, heading_path, layer, owner,
          capability_refs, slice_refs, keywords, chunk_priority, update_policy,
          content, content_sha256, token_estimate, embedding
        ) values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            chunk_insert_row(chunk, embedding)
            for chunk, embedding in zip(batch, embeddings, strict=True)
        ],
    )


def upsert_document_state(
    conn: sqlite3.Connection,
    doc: DocumentRecord,
    *,
    document_hash: str,
    chunk_count: int,
    updated_at_unix: int,
) -> None:
    conn.execute(
        """
        insert into documents (
          path, doc_id, document_hash, chunk_count, owner, chunk_priority, updated_at_unix
        ) values (?, ?, ?, ?, ?, ?, ?)
        on conflict(path) do update set
          doc_id=excluded.doc_id,
          document_hash=excluded.document_hash,
          chunk_count=excluded.chunk_count,
          owner=excluded.owner,
          chunk_priority=excluded.chunk_priority,
          updated_at_unix=excluded.updated_at_unix
        """,
        (
            doc.path,
            doc.doc_id,
            document_hash,
            chunk_count,
            doc.owner,
            doc.chunk_priority,
            updated_at_unix,
        ),
    )


def write_index_metadata(
    conn: sqlite3.Connection,
    *,
    docs_root: Path,
    provider_name: str,
    model: str,
    records: list[DocumentRecord],
    chunk_count: int,
    include_large_raw: bool,
    include_priorities: set[str] | None,
    max_chunks: int | None,
    started: float,
    index_mode: str,
) -> None:
    conn.execute("delete from metadata")
    metadata = {
        "docs_root": str(docs_root),
        "provider": provider_name,
        "model": model,
        "chunk_count": str(chunk_count),
        "document_count": str(len(records)),
        "include_large_raw": str(include_large_raw).lower(),
        "include_priorities": ",".join(sorted(include_priorities)) if include_priorities else "all",
        "max_chunks": str(max_chunks) if max_chunks is not None else "all",
        "created_at_unix": str(int(started)),
        "index_mode": index_mode,
    }
    conn.executemany("insert into metadata (key, value) values (?, ?)", metadata.items())


def backfill_document_states_from_chunks(
    conn: sqlite3.Connection, records: list[DocumentRecord]
) -> None:
    docs_by_path = {doc.path: doc for doc in records}
    rows = conn.execute(
        """
        select path, chunk_id, content_sha256
        from chunks
        order by path, chunk_id
        """
    ).fetchall()
    fingerprints_by_path: dict[str, list[tuple[str, str]]] = {}
    for path, chunk_id, content_sha256 in rows:
        fingerprints_by_path.setdefault(str(path), []).append((str(chunk_id), str(content_sha256)))
    updated_at_unix = int(time.time())
    for path, fingerprints in fingerprints_by_path.items():
        doc = docs_by_path.get(path)
        if doc is None:
            continue
        upsert_document_state(
            conn,
            doc,
            document_hash=document_hash_for_chunk_fingerprints(fingerprints),
            chunk_count=len(fingerprints),
            updated_at_unix=updated_at_unix,
        )


def index_design_tree(
    *,
    docs_root: Path,
    db_path: Path,
    provider: str,
    model: str,
    include_large_raw: bool,
    include_priorities: set[str] | None = None,
    batch_size: int = 16,
    max_chunks: int | None = None,
    progress: bool = False,
) -> dict[str, Any]:
    records = load_doc_index(docs_root)
    missing_paths = find_missing_doc_paths(docs_root, records)
    if missing_paths:
        preview = ", ".join(missing_paths[:10])
        suffix = "" if len(missing_paths) <= 10 else f" ... (+{len(missing_paths) - 10} more)"
        raise SystemExit(f"DOC_INDEX.yaml contains missing paths: {preview}{suffix}")
    unindexed_paths = find_unindexed_document_paths(docs_root, records)
    if unindexed_paths:
        preview = ", ".join(unindexed_paths[:10])
        suffix = "" if len(unindexed_paths) <= 10 else f" ... (+{len(unindexed_paths) - 10} more)"
        raise SystemExit(f"DOC_INDEX.yaml is stale; unindexed documents: {preview}{suffix}")
    chunks = build_chunks(
        docs_root,
        records,
        include_large_raw=include_large_raw,
        include_priorities=include_priorities,
    )
    if max_chunks is not None:
        chunks = chunks[:max_chunks]
    embedder = get_embedding_provider(provider=provider, model=model)
    init_db(db_path)
    started = time.time()
    with sqlite3.connect(db_path) as conn:
        conn.execute("delete from chunks")
        conn.execute("delete from documents")
        batches = list(batched(chunks, batch_size))
        for batch_index, batch in enumerate(batches, start=1):
            if progress:
                print(
                    f"[design-kb] embedding batch {batch_index}/{len(batches)} chunks={len(batch)}",
                    file=sys.stderr,
                    flush=True,
                )
            embeddings = embedder.embed([chunk.content for chunk in batch])
            insert_chunk_batch(conn, batch, embeddings)
        chunks_by_path: dict[str, list[ChunkRecord]] = {}
        for chunk in chunks:
            chunks_by_path.setdefault(chunk.doc.path, []).append(chunk)
        updated_at_unix = int(time.time())
        for path_chunks in chunks_by_path.values():
            upsert_document_state(
                conn,
                path_chunks[0].doc,
                document_hash=document_hash_for_chunks(path_chunks),
                chunk_count=len(path_chunks),
                updated_at_unix=updated_at_unix,
            )
        write_index_metadata(
            conn,
            docs_root=docs_root,
            provider_name=embedder.provider_name,
            model=embedder.model,
            records=records,
            chunk_count=len(chunks),
            include_large_raw=include_large_raw,
            include_priorities=include_priorities,
            max_chunks=max_chunks,
            started=started,
            index_mode="full",
        )
    return {
        "db_path": str(db_path),
        "docs_root": str(docs_root),
        "provider": embedder.provider_name,
        "model": embedder.model,
        "documents": len(records),
        "chunks": len(chunks),
        "include_large_raw": include_large_raw,
        "include_priorities": sorted(include_priorities) if include_priorities else "all",
        "max_chunks": max_chunks if max_chunks is not None else "all",
    }


def incremental_index_design_tree(
    *,
    docs_root: Path,
    db_path: Path,
    provider: str,
    model: str,
    include_large_raw: bool,
    include_priorities: set[str] | None = None,
    batch_size: int = 16,
    max_chunks: int | None = None,
    progress: bool = False,
) -> dict[str, Any]:
    if max_chunks is not None:
        return index_design_tree(
            docs_root=docs_root,
            db_path=db_path,
            provider=provider,
            model=model,
            include_large_raw=include_large_raw,
            include_priorities=include_priorities,
            batch_size=batch_size,
            max_chunks=max_chunks,
            progress=progress,
        ) | {"index_mode": "full_due_to_max_chunks"}

    records = load_doc_index(docs_root)
    missing_paths = find_missing_doc_paths(docs_root, records)
    if missing_paths:
        preview = ", ".join(missing_paths[:10])
        suffix = "" if len(missing_paths) <= 10 else f" ... (+{len(missing_paths) - 10} more)"
        raise SystemExit(f"DOC_INDEX.yaml contains missing paths: {preview}{suffix}")
    unindexed_paths = find_unindexed_document_paths(docs_root, records)
    if unindexed_paths:
        preview = ", ".join(unindexed_paths[:10])
        suffix = "" if len(unindexed_paths) <= 10 else f" ... (+{len(unindexed_paths) - 10} more)"
        raise SystemExit(f"DOC_INDEX.yaml is stale; unindexed documents: {preview}{suffix}")
    chunks = build_chunks(
        docs_root,
        records,
        include_large_raw=include_large_raw,
        include_priorities=include_priorities,
    )
    chunks_by_path: dict[str, list[ChunkRecord]] = {}
    for chunk in chunks:
        chunks_by_path.setdefault(chunk.doc.path, []).append(chunk)
    target_states = {
        path: DocumentIndexState(
            path=path,
            document_hash=document_hash_for_chunks(path_chunks),
            chunk_count=len(path_chunks),
        )
        for path, path_chunks in chunks_by_path.items()
    }
    provider_name = provider.lower()
    init_db(db_path)
    started = time.time()
    with sqlite3.connect(db_path) as conn:
        metadata = {
            str(key): str(value) for key, value in conn.execute("select key, value from metadata")
        }
        if (
            metadata.get("provider") not in {None, "", provider_name}
            or metadata.get("model") not in {None, "", model}
            or metadata.get("docs_root") not in {None, "", str(docs_root)}
            or metadata.get("include_large_raw") not in {None, "", str(include_large_raw).lower()}
            or metadata.get("include_priorities")
            not in {
                None,
                "",
                ",".join(sorted(include_priorities)) if include_priorities else "all",
            }
        ):
            return index_design_tree(
                docs_root=docs_root,
                db_path=db_path,
                provider=provider,
                model=model,
                include_large_raw=include_large_raw,
                include_priorities=include_priorities,
                batch_size=batch_size,
                max_chunks=max_chunks,
                progress=progress,
            ) | {"index_mode": "full_due_to_metadata_mismatch"}

        stored_rows = conn.execute(
            "select path, document_hash, chunk_count from documents"
        ).fetchall()
        stored_states = {
            str(path): DocumentIndexState(
                path=str(path),
                document_hash=str(document_hash),
                chunk_count=int(chunk_count),
            )
            for path, document_hash, chunk_count in stored_rows
        }
        if not stored_states and int(conn.execute("select count(*) from chunks").fetchone()[0]) > 0:
            backfill_document_states_from_chunks(conn, records)
            stored_rows = conn.execute(
                "select path, document_hash, chunk_count from documents"
            ).fetchall()
            stored_states = {
                str(path): DocumentIndexState(
                    path=str(path),
                    document_hash=str(document_hash),
                    chunk_count=int(chunk_count),
                )
                for path, document_hash, chunk_count in stored_rows
            }

        removed_paths = sorted(set(stored_states) - set(target_states))
        changed_paths = sorted(
            path for path, state in target_states.items() if stored_states.get(path) != state
        )
        unchanged_paths = sorted(set(target_states) - set(changed_paths))
        for path in removed_paths:
            conn.execute("delete from chunks where path = ?", (path,))
            conn.execute("delete from documents where path = ?", (path,))

        changed_chunks = [chunk for path in changed_paths for chunk in chunks_by_path[path]]
        updated_at_unix = int(time.time())
        embedder = get_embedding_provider(provider=provider, model=model) if changed_paths else None
        for path in changed_paths:
            if embedder is None:
                raise RuntimeError("internal error: changed paths require an embedding provider")
            path_chunks = chunks_by_path[path]
            conn.execute("delete from chunks where path = ?", (path,))
            batches = list(batched(path_chunks, batch_size))
            for batch_index, batch in enumerate(batches, start=1):
                if progress:
                    print(
                        (
                            f"[design-kb] embedding changed path {path} "
                            f"batch {batch_index}/{len(batches)} chunks={len(batch)}"
                        ),
                        file=sys.stderr,
                        flush=True,
                    )
                embeddings = embedder.embed([chunk.content for chunk in batch])
                insert_chunk_batch(conn, batch, embeddings)
            upsert_document_state(
                conn,
                path_chunks[0].doc,
                document_hash=target_states[path].document_hash,
                chunk_count=len(path_chunks),
                updated_at_unix=updated_at_unix,
            )
        chunk_count = int(conn.execute("select count(*) from chunks").fetchone()[0])
        write_index_metadata(
            conn,
            docs_root=docs_root,
            provider_name=provider_name,
            model=model,
            records=records,
            chunk_count=chunk_count,
            include_large_raw=include_large_raw,
            include_priorities=include_priorities,
            max_chunks=max_chunks,
            started=started,
            index_mode="incremental",
        )
    return {
        "db_path": str(db_path),
        "docs_root": str(docs_root),
        "provider": provider_name,
        "model": model,
        "documents": len(records),
        "chunks": len(chunks),
        "db_chunks": chunk_count,
        "include_large_raw": include_large_raw,
        "include_priorities": sorted(include_priorities) if include_priorities else "all",
        "max_chunks": "all",
        "index_mode": "incremental",
        "changed_paths": changed_paths,
        "removed_paths": removed_paths,
        "unchanged_paths": len(unchanged_paths),
        "embedded_chunks": len(changed_chunks),
    }


def read_db_metadata(db_path: Path) -> dict[str, str]:
    if not db_path.exists():
        return {}
    with sqlite3.connect(db_path) as conn:
        rows = conn.execute("select key, value from metadata").fetchall()
    return {str(key): str(value) for key, value in rows}


def verify_design_kb(
    *,
    docs_root: Path,
    db_path: Path,
    expected_provider: str | None = None,
    expected_model: str | None = None,
) -> dict[str, Any]:
    records = load_doc_index(docs_root)
    missing_doc_paths = find_missing_doc_paths(docs_root, records)
    unindexed_doc_paths = find_unindexed_document_paths(docs_root, records)
    problems = []
    if missing_doc_paths:
        problems.append("doc_index_missing_paths")
    if unindexed_doc_paths:
        problems.append("doc_index_unindexed_paths")

    db_summary: dict[str, Any] = {
        "exists": db_path.exists(),
        "path": str(db_path),
        "metadata": {},
        "chunk_count": 0,
        "priority_counts": {},
        "missing_chunk_paths": [],
    }
    if not db_path.exists():
        problems.append("missing_vector_db")
    else:
        init_db(db_path)
        with sqlite3.connect(db_path) as conn:
            metadata_rows = conn.execute("select key, value from metadata").fetchall()
            metadata = {str(key): str(value) for key, value in metadata_rows}
            chunk_count = int(conn.execute("select count(*) from chunks").fetchone()[0])
            priority_counts = {
                str(priority): int(count)
                for priority, count in conn.execute(
                    "select chunk_priority, count(*) from chunks group by chunk_priority"
                ).fetchall()
            }
            chunk_paths = [
                str(row[0]) for row in conn.execute("select distinct path from chunks").fetchall()
            ]
            document_state_count = int(conn.execute("select count(*) from documents").fetchone()[0])
        missing_chunk_paths = [path for path in chunk_paths if not (docs_root / path).exists()]
        db_summary.update(
            {
                "metadata": metadata,
                "chunk_count": chunk_count,
                "document_state_count": document_state_count,
                "priority_counts": priority_counts,
                "missing_chunk_paths": missing_chunk_paths,
            }
        )
        if chunk_count <= 0:
            problems.append("empty_vector_db")
        if metadata.get("docs_root") != str(docs_root):
            problems.append("metadata_docs_root_mismatch")
        if metadata.get("document_count") != str(len(records)):
            problems.append("metadata_document_count_mismatch")
        metadata_chunk_count = metadata.get("chunk_count")
        try:
            metadata_chunk_count_value = int(metadata_chunk_count or "")
        except ValueError:
            metadata_chunk_count_value = -1
        if metadata_chunk_count_value != chunk_count:
            problems.append("metadata_chunk_count_mismatch")
        if document_state_count and document_state_count != len(chunk_paths):
            problems.append("document_state_count_mismatch")
        if missing_chunk_paths:
            problems.append("db_chunk_paths_missing_from_docs_root")
        if expected_provider and metadata.get("provider") != expected_provider.lower():
            problems.append("provider_mismatch")
        if expected_model and metadata.get("model") != expected_model:
            problems.append("model_mismatch")

    return {
        "status": "ready" if not problems else "not_ready",
        "docs_root": str(docs_root),
        "document_count": len(records),
        "missing_doc_paths": missing_doc_paths,
        "unindexed_doc_paths": unindexed_doc_paths,
        "db": db_summary,
        "problems": problems,
    }


def batched(items: list[ChunkRecord], batch_size: int) -> Iterable[list[ChunkRecord]]:
    for index in range(0, len(items), batch_size):
        yield items[index : index + batch_size]


def query_design_kb(
    *,
    db_path: Path,
    query: str,
    provider: str,
    model: str,
    top_k: int,
    owner: str | None = None,
    slice_id: str | None = None,
    capability_id: str | None = None,
    query_mode: str = "semantic",
) -> list[QueryResult]:
    if not db_path.exists():
        raise SystemExit(f"Missing design KB database: {db_path}")
    if query_mode not in {"semantic", "lexical"}:
        raise ValueError("query_mode must be one of: semantic, lexical")
    query_vector = None
    if query_mode == "semantic":
        embedder = get_embedding_provider(provider=provider, model=model)
        query_vector = embedder.embed([query])[0]
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute("select * from chunks").fetchall()
    scored = []
    for row in rows:
        if owner and row["owner"] != owner:
            continue
        slice_refs = tuple(json.loads(row["slice_refs"]))
        capability_refs = tuple(json.loads(row["capability_refs"]))
        if slice_id and slice_id not in slice_refs:
            continue
        if capability_id and capability_id not in capability_refs:
            continue
        keyword_score = lexical_score(query, row)
        if query_mode == "lexical":
            if keyword_score <= 0 and not (owner or slice_id or capability_id):
                continue
            score = keyword_score + retrieval_priority_score(row)
        else:
            if query_vector is None:
                raise RuntimeError("internal error: semantic query requires a query vector")
            semantic_score = cosine_similarity(query_vector, vector_from_json(row["embedding"]))
            score = semantic_score + keyword_score + retrieval_priority_score(row)
        scored.append((score, row, slice_refs, capability_refs))
    scored.sort(key=lambda item: item[0], reverse=True)
    return [
        QueryResult(
            score=score,
            chunk_id=row["chunk_id"],
            doc_id=row["doc_id"],
            path=row["path"],
            title=row["title"],
            heading_path=row["heading_path"],
            owner=row["owner"],
            capability_refs=capability_refs,
            slice_refs=slice_refs,
            keywords=tuple(json.loads(row["keywords"])),
            chunk_priority=row["chunk_priority"],
            text_preview=preview_text(row["content"]),
        )
        for score, row, slice_refs, capability_refs in scored[:top_k]
    ]


def preview_text(text: str, max_chars: int = 600) -> str:
    compact = re.sub(r"\s+", " ", text).strip()
    if len(compact) <= max_chars:
        return compact
    return compact[: max_chars - 3] + "..."


def build_slice_gate_report(
    *,
    db_path: Path,
    slice_id: str,
    provider: str,
    model: str,
    top_k: int,
    query_mode: str = "semantic",
) -> dict[str, Any]:
    slice_bound_documents = find_slice_bound_documents(db_path=db_path, slice_id=slice_id)
    if not slice_bound_documents:
        return {
            "slice_id": slice_id,
            "status": "retrieval_gate_blocked_unknown_slice",
            "slice_bound_documents": [],
            "must_read": [],
            "search_checks": {},
            "required_decision_order": [
                "register or correct the slice id before embedding-backed retrieval",
                "do not start implementation from an unregistered slice",
            ],
            "boundaries": {
                "not_capability_promotion": True,
                "not_scientific_success": True,
                "embedding_hit_requires_original_read": True,
                "real_compute_requires_current_repo_authorization": True,
            },
        }
    base_query = (
        f"{slice_id} implementation prompt slice card acceptance matrix target tests fixtures"
    )
    tooling_query = (
        f"{slice_id} local tools machine capabilities WSL Windows cluster module load OSS reuse"
    )
    oss_query = f"{slice_id} OSS open source mature library adapter reuse official documentation"
    legacy_query = f"{slice_id} legacy anchor old project reuse rewrite behavior reference"
    boundary_query = f"{slice_id} forbidden outputs final success capability promotion dry-run parser replay evidence boundary"
    checks = {
        "slice_query": query_design_kb(
            db_path=db_path,
            query=base_query,
            provider=provider,
            model=model,
            top_k=top_k,
            query_mode=query_mode,
        ),
        "tooling_query": query_design_kb(
            db_path=db_path,
            query=tooling_query,
            provider=provider,
            model=model,
            top_k=top_k,
            query_mode=query_mode,
        ),
        "oss_query": query_design_kb(
            db_path=db_path,
            query=oss_query,
            provider=provider,
            model=model,
            top_k=top_k,
            query_mode=query_mode,
        ),
        "legacy_query": query_design_kb(
            db_path=db_path,
            query=legacy_query,
            provider=provider,
            model=model,
            top_k=top_k,
            query_mode=query_mode,
        ),
        "boundary_query": query_design_kb(
            db_path=db_path,
            query=boundary_query,
            provider=provider,
            model=model,
            top_k=top_k,
            query_mode=query_mode,
        ),
    }
    must_read = dedupe_paths(
        result.path for results in checks.values() for result in results if result.score > 0
    )
    return {
        "slice_id": slice_id,
        "status": "retrieval_gate_ready" if must_read else "retrieval_gate_empty",
        "query_mode": query_mode,
        "slice_bound_documents": slice_bound_documents,
        "must_read": must_read,
        "search_checks": {
            name: {"results": [result_to_dict(r) for r in results]}
            for name, results in checks.items()
        },
        "required_decision_order": [
            "read slice prompt/card and acceptance matrix hits",
            "check local tool audit hits before new implementation",
            "check mature OSS/reference hits before hand-written code",
            "check legacy anchor hits before behavior rewrite",
            "state forbidden outputs and qualification boundary before editing",
        ],
        "boundaries": {
            "not_capability_promotion": True,
            "not_scientific_success": True,
            "embedding_hit_requires_original_read": True,
            "real_compute_requires_current_repo_authorization": True,
        },
    }


def find_slice_bound_documents(*, db_path: Path, slice_id: str) -> list[str]:
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute("select distinct path, title, slice_refs from chunks").fetchall()
    paths = []
    for row in rows:
        slice_refs = tuple(json.loads(row["slice_refs"]))
        if slice_id in slice_refs or slice_id in row["path"] or slice_id in row["title"]:
            paths.append(str(row["path"]))
    return dedupe_paths(paths)


def dedupe_paths(paths: Iterable[str]) -> list[str]:
    seen = set()
    result = []
    for path in paths:
        if path in seen:
            continue
        seen.add(path)
        result.append(path)
    return result


def result_to_dict(result: QueryResult) -> dict[str, Any]:
    return {
        "score": round(result.score, 6),
        "path": result.path,
        "heading_path": result.heading_path,
        "owner": result.owner,
        "capability_refs": list(result.capability_refs),
        "slice_refs": list(result.slice_refs),
        "chunk_priority": result.chunk_priority,
        "preview": result.text_preview,
    }


def print_results(results: list[QueryResult]) -> None:
    for index, result in enumerate(results, start=1):
        print(f"{index}. score={result.score:.4f} path={result.path}")
        print(f"   heading={result.heading_path}")
        print(f"   owner={result.owner} priority={result.chunk_priority}")
        print(f"   preview={result.text_preview}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build and query the ChemCompute design document KB."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    def add_common_embedding_args(command: argparse.ArgumentParser) -> None:
        command.add_argument("--db", type=Path, default=DEFAULT_DB_PATH)
        command.add_argument(
            "--provider", default=os.environ.get("CHEMCOMPUTE_DESIGN_KB_PROVIDER", DEFAULT_PROVIDER)
        )
        command.add_argument(
            "--model", default=os.environ.get("SILICONFLOW_EMBEDDING_MODEL", DEFAULT_MODEL)
        )

    index_parser = subparsers.add_parser("index", help="Build the local SQLite vector index.")
    add_common_embedding_args(index_parser)
    index_parser.add_argument("--docs-root", type=Path, default=DEFAULT_DOCS_ROOT)
    index_parser.add_argument("--include-large-raw", action="store_true")
    index_parser.add_argument("--max-chunks", type=int)
    index_parser.add_argument(
        "--include-priority",
        action="append",
        dest="include_priorities",
        help=(
            "Chunk priority to index. Repeat to include multiple priorities. "
            "Default: P0, P1, P2, P2_raw."
        ),
    )
    index_parser.add_argument("--batch-size", type=int, default=16)

    refresh_doc_index_parser = subparsers.add_parser(
        "refresh-doc-index",
        help="Regenerate DOC_INDEX.yaml from the current design document tree while preserving existing metadata.",
    )
    refresh_doc_index_parser.add_argument("--docs-root", type=Path, default=DEFAULT_DOCS_ROOT)

    refresh_parser = subparsers.add_parser(
        "refresh",
        help="Regenerate DOC_INDEX.yaml and rebuild the local SQLite vector index.",
    )
    add_common_embedding_args(refresh_parser)
    refresh_parser.add_argument("--docs-root", type=Path, default=DEFAULT_DOCS_ROOT)
    refresh_parser.add_argument("--include-large-raw", action="store_true")
    refresh_parser.add_argument("--max-chunks", type=int)
    refresh_parser.add_argument(
        "--include-priority",
        action="append",
        dest="include_priorities",
        help=(
            "Chunk priority to index. Repeat to include multiple priorities. "
            "Default: P0, P1, P2, P2_raw."
        ),
    )
    refresh_parser.add_argument("--batch-size", type=int, default=16)
    refresh_parser.add_argument("--full-rebuild", action="store_true")

    verify_parser = subparsers.add_parser(
        "verify", help="Verify DOC_INDEX paths and SQLite index health."
    )
    add_common_embedding_args(verify_parser)
    verify_parser.add_argument("--docs-root", type=Path, default=DEFAULT_DOCS_ROOT)
    verify_parser.add_argument("--json", action="store_true")

    query_parser = subparsers.add_parser("query", help="Query the local vector index.")
    add_common_embedding_args(query_parser)
    query_parser.add_argument("query")
    query_parser.add_argument("--top-k", type=int, default=8)
    query_parser.add_argument("--owner")
    query_parser.add_argument("--slice-id")
    query_parser.add_argument("--capability-id")
    query_parser.add_argument("--query-mode", choices=("semantic", "lexical"), default="semantic")
    query_parser.add_argument("--json", action="store_true")

    gate_parser = subparsers.add_parser(
        "slice-gate", help="Generate a pre-development retrieval gate report."
    )
    add_common_embedding_args(gate_parser)
    gate_parser.add_argument("slice_id")
    gate_parser.add_argument("--top-k", type=int, default=5)
    gate_parser.add_argument("--json", action="store_true")

    args = parser.parse_args(argv)
    if args.command == "index":
        summary = index_design_tree(
            docs_root=args.docs_root,
            db_path=args.db,
            provider=args.provider,
            model=args.model,
            include_large_raw=args.include_large_raw,
            include_priorities=set(args.include_priorities)
            if args.include_priorities
            else DEFAULT_INDEX_PRIORITIES,
            batch_size=args.batch_size,
            max_chunks=args.max_chunks,
            progress=True,
        )
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0
    if args.command == "refresh-doc-index":
        summary = refresh_doc_index(docs_root=args.docs_root)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0
    if args.command == "refresh":
        doc_index_summary = refresh_doc_index(docs_root=args.docs_root)
        indexer = index_design_tree if args.full_rebuild else incremental_index_design_tree
        index_summary = indexer(
            docs_root=args.docs_root,
            db_path=args.db,
            provider=args.provider,
            model=args.model,
            include_large_raw=args.include_large_raw,
            include_priorities=set(args.include_priorities)
            if args.include_priorities
            else DEFAULT_INDEX_PRIORITIES,
            batch_size=args.batch_size,
            max_chunks=args.max_chunks,
            progress=True,
        )
        print(
            json.dumps(
                {
                    "doc_index": doc_index_summary,
                    "vector_index": index_summary,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0
    if args.command == "query":
        results = query_design_kb(
            db_path=args.db,
            query=args.query,
            provider=args.provider,
            model=args.model,
            top_k=args.top_k,
            owner=args.owner,
            slice_id=args.slice_id,
            capability_id=args.capability_id,
            query_mode=args.query_mode,
        )
        if args.json:
            print(
                json.dumps(
                    [result_to_dict(result) for result in results], ensure_ascii=False, indent=2
                )
            )
        else:
            print_results(results)
        return 0
    if args.command == "verify":
        summary = verify_design_kb(
            docs_root=args.docs_root,
            db_path=args.db,
            expected_provider=args.provider,
            expected_model=args.model,
        )
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0 if summary["status"] == "ready" else 1
    if args.command == "slice-gate":
        report = build_slice_gate_report(
            db_path=args.db,
            slice_id=args.slice_id,
            provider=args.provider,
            model=args.model,
            top_k=args.top_k,
        )
        if args.json:
            print(json.dumps(report, ensure_ascii=False, indent=2))
        else:
            print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    raise SystemExit(f"Unhandled command: {args.command}")


if __name__ == "__main__":
    raise SystemExit(main())
