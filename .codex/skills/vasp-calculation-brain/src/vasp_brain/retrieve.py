"""Low-memory SQLite FTS5 knowledge index."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote

DEFAULT_BODY_LIMIT = 1800
KNOWLEDGE_TIER_SQL = "CASE d.source_type WHEN 'official' THEN 'verified' WHEN 'official_guideline' THEN 'verified' WHEN 'official_tutorial' THEN 'verified' WHEN 'method_paper' THEN 'verified' WHEN 'maintainer_project' THEN 'verified' WHEN 'maintainer_project_plus_inferred' THEN 'verified' WHEN 'reviewed_guideline' THEN 'verified' WHEN 'implementation_evidence' THEN 'implementation' WHEN 'raw_context' THEN 'context' WHEN 'author_document' THEN 'context' WHEN 'author_observation' THEN 'context' WHEN 'research_group_note' THEN 'context' WHEN 'community_case' THEN 'context' WHEN 'forum' THEN 'context' ELSE 'reviewed' END"

# Retrieval is intentionally broader than scientific acceptance. These labels
# are surfaced with every hit so implementation details and field reports can
# be searched without being mistaken for verified VASP guidance.
KNOWLEDGE_TIER_BY_SOURCE = {
    "official": "verified",
    "official_guideline": "verified",
    "official_tutorial": "verified",
    "method_paper": "verified",
    "maintainer_project": "verified",
    "maintainer_project_plus_inferred": "verified",
    "reviewed_guideline": "verified",
    "author_document": "context",
    "author_observation": "context",
    "research_group_note": "context",
    "community_case": "context",
    "forum": "context",
    "raw_context": "context",
    "implementation_evidence": "implementation",
}


SYNONYMS = {
    "收敛": "convergence",
    "声子": "phonon",
    "表面": "surface slab",
    "缺陷": "defect",
    "自旋轨道": "SOC spin-orbit",
    "磁性": "magnetism spin",
    "能带": "band structure",
    "电子步": "electronic convergence NELM",
    "电子不收敛": "electronic convergence NELM oscillation",
    "自洽场振荡": "SCF oscillation mixing BRMIX",
    "虚频": "imaginary phonon soft mode",
    "过渡态": "transition state NEB saddle",
    "能垒": "barrier NEB",
    "带隙": "band gap bands DOS",
    "功函数": "work function surface slab",
    "电荷态": "charge state defect formation energy",
    "内存不足": "out of memory OOM resource diagnostic",
    "溶剂": "solvation electrochemical implicit solvent",
    "极化": "polarization Berry phase finite field",
    "弹性": "elastic constants mechanical",
    "元动力学": "metadynamics advanced molecular dynamics collective variable free energy",
    "伞形采样": "umbrella sampling biased molecular dynamics free energy",
    "电子声子": "electron phonon ELPH electron-phonon coupling",
    "瓦尼尔": "Wannier Wannier90 localized orbitals interpolation",
    "二聚体": "improved dimer transition state saddle IBRION",
    "色散修正": "DFT-D4 dispersion van der Waals IVDW",
    "元泛函": "meta-GGA METAGGA LASPH Libxc",
    "电荷分析": "Bader charge CHGCAR ACF.dat",
    "输运": "transport mobility scattering uniform k mesh deformation potential",
    "迁移率": "transport mobility scattering uniform k mesh",
    "激发态缺陷": "excited defect Delta-SCF occupation spin charge state identity",
    "占据矩阵": "occupation matrix DFT+U localization metastable magnetic state",
    "局域化态": "localization occupation matrix DFT+U metastable",
}


def default_index_path() -> Path:
    """Return the packaged index path without opening it."""

    return Path(__file__).resolve().parents[2] / "index" / "vasp_knowledge.sqlite3"


@dataclass(frozen=True)
class DocumentRecord:
    title: str
    body: str
    path: str
    url: str = ""
    source_type: str = "local_reviewed"
    source_id: str = ""
    tags: str = ""
    errors: str = ""
    workflow: str = ""
    versions: str = ""
    applicability: str = ""
    status: str = "confirmed"
    content_hash: str = ""
    license: str = ""
    retrieved_at: str = ""

    @property
    def knowledge_tier(self) -> str:
        return KNOWLEDGE_TIER_BY_SOURCE.get(self.source_type, "reviewed")


def schema_statements() -> tuple[str, ...]:
    return (
        "CREATE TABLE IF NOT EXISTS sources (source_id TEXT PRIMARY KEY, url TEXT, title TEXT, source_type TEXT, content_hash TEXT, license TEXT, retrieved_at TEXT)",
        "CREATE TABLE IF NOT EXISTS documents (doc_id INTEGER PRIMARY KEY, path TEXT UNIQUE, title TEXT, body TEXT, source_id TEXT, url TEXT, source_type TEXT, tags TEXT, errors TEXT, workflow TEXT, versions TEXT, applicability TEXT, status TEXT, content_hash TEXT)",
        "CREATE VIRTUAL TABLE IF NOT EXISTS documents_fts USING fts5(title, body, tags, errors, workflow, applicability, content='documents', content_rowid='doc_id', tokenize='unicode61')",
        "CREATE TABLE IF NOT EXISTS audit (path TEXT, action TEXT, reason TEXT)",
    )


def initialise_database(connection: sqlite3.Connection) -> None:
    connection.execute("PRAGMA journal_mode=OFF")
    connection.execute("PRAGMA synchronous=OFF")
    for statement in schema_statements():
        connection.execute(statement)


def _search_terms(query: str) -> list[str]:
    if not isinstance(query, str):
        raise TypeError("query must be a string")
    expanded = query
    for source, target in SYNONYMS.items():
        if source in expanded:
            expanded += " " + target
    # Keep enough discriminating terms for a routed evidence card to survive
    # the query, while still bounding SQLite/FTS work. The old 24-token cap
    # silently discarded reaction/free-energy, version, and observable terms
    # after generic workflow synonyms had been added.
    return list(dict.fromkeys(re.findall(r"[\w][\w+.-]*", expanded, flags=re.UNICODE)))[:48]


def fts_match(query: str, exact: bool = False) -> str:
    terms = _search_terms(query)
    if not terms:
        raise ValueError("query has no searchable terms")
    if exact:
        return " AND ".join('"' + term.replace('"', '""') + '"' for term in terms)
    return " OR ".join('"' + term.replace('"', '""') + '"' for term in terms)


_QUERY_STOPWORDS = {
    "why", "what", "does", "do", "should", "how", "is", "are", "the", "a", "an",
    "为什么", "为什", "为何", "怎么", "如何", "什么", "什么是", "是啥", "是什么", "要", "先",
    "不", "不能", "需要", "是否", "以及", "这个", "那个", "计算", "解释", "原因",
}


def _query_terms(query: str) -> list[str]:
    """Extract bounded English tokens and useful Chinese short phrases."""

    terms: list[str] = []
    for token in re.findall(r"[A-Za-z][A-Za-z0-9+_.-]{1,}", query):
        folded = token.casefold()
        if folded not in _QUERY_STOPWORDS:
            terms.append(folded)
    for run in re.findall(r"[\u4e00-\u9fff]+", query):
        folded = run.casefold()
        if folded not in _QUERY_STOPWORDS:
            terms.append(folded)
        # Chinese queries usually have no whitespace.  Add short n-grams so
        # a question such as “为什么频率要完整” can match “频率” and “完整”
        # in a heading without loading a tokenizer or embedding model.
        for width in (2, 3, 4):
            if len(run) < width:
                continue
            for index in range(len(run) - width + 1):
                part = run[index:index + width]
                if part not in _QUERY_STOPWORDS:
                    terms.append(part)
    folded_query = query.casefold()
    # Common Chinese teaching requests use “先优化结构” for the card whose
    # precise wording is “先确认结构,再算静态性质”.  Add the conceptual
    # aliases without changing the user's original query or the FTS route.
    if any(phrase in folded_query for phrase in ("先优化结构", "优化结构", "结构优化")):
        terms.extend(("确认结构", "静态性质"))
    return list(dict.fromkeys(terms))


def _section_excerpt(body: str, query: str, limit: int) -> tuple[str, str]:
    """Return the most relevant Markdown section instead of a fixed prefix.

    Routed teaching and glossary documents are intentionally long-form, but
    the caller still needs a bounded context window. Heading-aware selection
    keeps a question about NEB, imaginary modes, or free energy from receiving
    only the first section of the teaching file.
    """
    limit = max(256, min(int(limit), 50000))
    sections = list(re.finditer(r"(?m)^#{1,6}\s+.+$", body))
    if not sections:
        return body[:limit], ""
    terms = _query_terms(query)
    best_index, best_score = 0, -1
    for index, heading in enumerate(sections):
        start = heading.start()
        end = sections[index + 1].start() if index + 1 < len(sections) else len(body)
        section = body[start:end]
        heading_text = heading.group().casefold()
        score = sum(5 if term in heading_text else 1 for term in terms if term in section.casefold())
        if score > best_score:
            best_index, best_score = index, score
    selected = sections[best_index]
    start = selected.start()
    end = sections[best_index + 1].start() if best_index + 1 < len(sections) else len(body)
    section_body = body[start:end].strip()
    return section_body[:limit], selected.group().strip()


def _glossary_excerpt(body: str, query: str, limit: int) -> tuple[str, str]:
    """Return the matching terminology entry rather than the file prefix."""

    limit = max(256, min(int(limit), 50000))
    sections = list(re.finditer(r"(?m)^#{1,6}\s+.+$", body))
    entries = list(re.finditer(r"(?m)^-\s+\*\*[^\n]+", body))
    terms = _query_terms(query)
    best = None
    best_score = 0
    for entry in entries:
        start = entry.start()
        end = next((candidate.start() for candidate in entries if candidate.start() > start), len(body))
        text = body[start:end]
        folded = text.casefold()
        score = sum(12 if term in folded else 0 for term in terms)
        if score > best_score:
            best, best_score = (start, end), score
    if best is None:
        return _section_excerpt(body, query, limit)
    start, end = best
    section_heading = ""
    for heading in sections:
        if heading.start() <= start:
            section_heading = heading.group().strip()
        else:
            break
    entry = body[start:end].strip()
    selected = (section_heading + "\n\n" + entry).strip() if section_heading else entry
    return selected[:limit], section_heading


class KnowledgeIndex:
    def __init__(self, path: str | Path, *, readonly: bool = False):
        self.path = Path(path)
        uri = f"file:{quote(str(self.path.resolve()))}?mode=ro" if readonly else str(self.path)
        self.connection = sqlite3.connect(uri, uri=readonly)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA cache_size=-2048")
        if not readonly:
            initialise_database(self.connection)

    def close(self) -> None:
        self.connection.close()

    def __enter__(self) -> KnowledgeIndex:
        return self

    def __exit__(self, exc_type: Any, exc_value: Any, traceback: Any) -> None:
        self.close()

    def add(self, document: DocumentRecord) -> int:
        content_hash = document.content_hash or hashlib.sha256(document.body.encode("utf-8")).hexdigest()
        source_id = document.source_id or "src-" + hashlib.sha1((document.url or document.path).encode("utf-8")).hexdigest()[:16]
        self.connection.execute("INSERT OR IGNORE INTO sources(source_id, url, title, source_type, content_hash, license, retrieved_at) VALUES (?, ?, ?, ?, ?, ?, ?)", (source_id, document.url, document.title, document.source_type, content_hash, document.license, document.retrieved_at))
        cursor = self.connection.execute("INSERT INTO documents(path, title, body, source_id, url, source_type, tags, errors, workflow, versions, applicability, status, content_hash) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (document.path, document.title, document.body, source_id, document.url, document.source_type, document.tags, document.errors, document.workflow, document.versions, document.applicability, document.status, content_hash))
        doc_id = int(cursor.lastrowid)
        self.connection.execute("INSERT INTO documents_fts(rowid, title, body, tags, errors, workflow, applicability) VALUES (?, ?, ?, ?, ?, ?, ?)", (doc_id, document.title, document.body, document.tags, document.errors, document.workflow, document.applicability))
        return doc_id

    def commit(self) -> None:
        self.connection.commit()

    def query(
        self,
        query: str,
        *,
        limit: int = 8,
        exact: bool = False,
        source_type: str | None = None,
        workflow: str | None = None,
        version: str | None = None,
        status: str | None = None,
        body_limit: int = DEFAULT_BODY_LIMIT,
    ) -> list[dict[str, Any]]:
        body_limit = max(256, min(int(body_limit), 50000))
        clauses = ["documents_fts MATCH ?", "d.path NOT LIKE '%capability-matrix%'", "d.path NOT LIKE '%/workflows/catalog.json'", "d.path NOT LIKE '%/decision-rules/%'", "d.path NOT LIKE '%retrieval_regression%'", "d.path NOT LIKE '%adversarial-audit%'", "d.path NOT LIKE '%source-catalog%'", "d.title NOT IN ('evaluation', 'contracts', 'retrieval', 'source-and-license-policy')", "d.source_type != 'internal'"]
        # Return a bounded body preview.  The previous implementation loaded
        # every matching page body into Python before the CLI truncated it,
        # which defeated the low-memory contract for large Wiki pages.
        parameters: list[Any] = [body_limit, body_limit, body_limit, fts_match(query, exact=exact)]
        for field, value in (("d.source_type", source_type), ("d.status", status)):
            if value:
                clauses.append(f"{field} = ?")
                parameters.append(value)
        if workflow:
            # Workflow metadata is a space-separated set (for example
            # ``bands bse hybrid``), so exact equality would miss combined
            # source pages.
            clauses.append("(' ' || d.workflow || ' ') LIKE ? ESCAPE '\\'")
            parameters.append("% " + _escape_like(workflow) + " %")
        if version:
            clauses.append("(',' || replace(d.versions, ' ', ',') || ',') LIKE ? ESCAPE '\\'")
            parameters.append("%," + _escape_like(version) + ",%")
        parameters.append(max(1, min(limit, 50)))
        sql = "SELECT d.doc_id, d.path, d.title, CASE WHEN length(d.body) > ? THEN substr(snippet(documents_fts, 1, '[match]', '[/match]', ' ... ', 64), 1, ?) ELSE substr(d.body, 1, ?) END AS body, length(d.body) AS body_length, d.url, d.source_type, " + KNOWLEDGE_TIER_SQL + " AS knowledge_tier, d.source_id, d.tags, d.errors, d.workflow, d.versions, d.applicability, d.status, d.content_hash, s.license, s.retrieved_at, bm25(documents_fts) AS rank FROM documents_fts JOIN documents d ON d.doc_id = documents_fts.rowid LEFT JOIN sources s ON s.source_id=d.source_id WHERE " + " AND ".join(clauses) + " ORDER BY rank LIMIT ?"
        rows = self.connection.execute(sql, parameters).fetchall()
        return [dict(row) for row in rows]

    def query_routes(self, route: Any, *, limit: int = 8, **kwargs: Any) -> list[dict[str, Any]]:
        """Interleave independent evidence pools within a bounded result budget."""
        if route.intent_id == "unknown":
            return []
        limit = max(1, min(limit, 50))
        bundles = route.evidence_bundles or ({"workflow": route.workflow, "query": route.query},)
        pools = []
        # Do not silently drop objectives in a mixed request. The final result
        # budget is still bounded, but every routed bundle gets an evidence
        # pool and the interleaver gives each pool a first opportunity.
        for bundle in bundles:
            # A routed teaching card is an explicit evidence requirement, not
            # another bag of generic FTS tokens. Keep a small exact-path pool
            # so corpus growth cannot drown it out. Other source pages still
            # compete normally; internal/evaluation references are not seeded.
            selected = bundle.get("references", ())
            # A broad workflow starts with its general guidance; do not promote
            # every conditional known-issue card appended to that workflow.
            if selected and not selected[0].startswith("references/evidence/"):
                # Preserve an explicitly named current Known Issues record
                # even when the route's generic workflow references lead.
                named_issue_refs = tuple(
                    ref for ref in selected
                    if ref.endswith("vasp-known-issues-112-114.md")
                    and any(issue in str(bundle.get("query", "")) for issue in ("KnownIssue112", "KnownIssue113", "KnownIssue114"))
                )
                selected = tuple(dict.fromkeys((*selected[:2], *named_issue_refs)))
            references = list(dict.fromkeys(
                ref for ref in selected
                if ref.startswith("references/") and ref.endswith(".md")
                and ref.rsplit("/", 1)[-1] not in {"evaluation.md", "contracts.md", "retrieval.md", "source-and-license-policy.md", "planning-semantics.md", "adversarial-audit.md"}
            ))[:4]
            anchors = []
            if references:
                body_limit = max(256, min(int(kwargs.get("body_limit", DEFAULT_BODY_LIMIT)), 50000))
                clauses = ["d.path IN (" + ",".join("?" for _ in references) + ")", "d.source_type != 'internal'"]
                anchor_body_limit = 50000 if any(ref.endswith(("teaching-cards.md", "terminology.md")) for ref in references) else body_limit
                params: list[Any] = [anchor_body_limit, *references]
                for field, value in (("d.source_type", kwargs.get("source_type")), ("d.status", kwargs.get("status"))):
                    if value:
                        clauses.append(field + " = ?")
                        params.append(value)
                if kwargs.get("workflow"):
                    clauses.append("(' ' || d.workflow || ' ') LIKE ? ESCAPE '\\'")
                    params.append("% " + _escape_like(kwargs["workflow"]) + " %")
                if kwargs.get("version"):
                    clauses.append("(',' || replace(d.versions, ' ', ',') || ',') LIKE ? ESCAPE '\\'")
                    params.append("%," + _escape_like(kwargs["version"]) + ",%")
                sql = ("SELECT d.doc_id, d.path, d.title, substr(d.body,1,?) AS body, length(d.body) AS body_length, "
                       "d.url, d.source_type, " + KNOWLEDGE_TIER_SQL + " AS knowledge_tier, d.source_id, d.tags, d.errors, d.workflow, d.versions, d.applicability, "
                       "d.status, d.content_hash, s.license, s.retrieved_at, 0.0 AS rank FROM documents d "
                       "LEFT JOIN sources s ON s.source_id=d.source_id WHERE " + " AND ".join(clauses))
                by_path = {row["path"]: dict(row) for row in self.connection.execute(sql, params)}
                anchors = []
                section_query = str(bundle.get("objective") or bundle.get("query") or "")
                for ref in references:
                    if ref not in by_path:
                        continue
                    row = by_path[ref]
                    if ref.endswith("terminology.md"):
                        row["body"], row["section_heading"] = _glossary_excerpt(row["body"], section_query, body_limit)
                        row["retrieval_basis"] = "routed_reference_entry"
                    elif ref.endswith("teaching-cards.md"):
                        row["body"], row["section_heading"] = _section_excerpt(row["body"], section_query, body_limit)
                        row["retrieval_basis"] = "routed_reference_section"
                    else:
                        row["retrieval_basis"] = "routed_reference"
                    anchors.append(row)
            ranked = self.query(bundle["query"], limit=limit, **kwargs)
            # At most half of each pool is reserved for required references.
            # De-duplication below prevents them consuming multiple output slots.
            reserved = anchors[:max(1, limit // 2)]
            pools.append((bundle, reserved + [row for row in ranked if row["doc_id"] not in {a["doc_id"] for a in reserved}]))
        output: list[dict[str, Any]] = []
        seen: set[int] = set()
        coverage: dict[int, list[str]] = {}
        for bundle, rows in pools:
            for row in rows:
                coverage.setdefault(row["doc_id"], []).append(bundle["workflow"])
        for position in range(limit):
            for bundle, rows in pools:
                if position >= len(rows):
                    continue
                row = rows[position]
                if row["doc_id"] in seen:
                    continue
                seen.add(row["doc_id"])
                output.append({**row, "evidence_for": bundle["workflow"], "candidate_for_workflows": coverage[row["doc_id"]]})
                if len(output) >= limit:
                    return output
        return output

    def read_document(self, doc_id: int, *, offset: int = 0, limit: int = 4000) -> dict[str, Any] | None:
        """Read a bounded continuation without loading a full source page."""
        offset, limit = max(0, int(offset)), max(256, min(12000, int(limit)))
        row = self.connection.execute("SELECT doc_id, title, path, url, source_id, source_type, versions, applicability, status, content_hash, length(body) AS body_length, substr(body, ?, ?) AS body FROM documents WHERE doc_id=?", (offset + 1, limit, int(doc_id))).fetchone()
        return {**dict(row), "offset": offset, "next_offset": offset + len(row["body"])} if row else None



def _escape_like(value: str) -> str:
    """Escape user-supplied LIKE wildcards while retaining parameterization."""

    return str(value).replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def iter_text_documents(paths: Iterable[Path], *, max_bytes: int = 0) -> Iterator[tuple[Path, str, str]]:
    """Yield path, title, body without retaining the corpus.

    The expanded extractor admits source and notebook text as searchable
    evidence, while never executing it. Build-time classification decides
    whether a hit is implementation evidence or raw context.
    """
    from html.parser import HTMLParser

    class Parser(HTMLParser):
        def __init__(self) -> None:
            super().__init__(convert_charrefs=True)
            self.parts: list[str] = []
            self.title: list[str] = []
            self.skip = 0
            self.in_title = False

        def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
            if tag.lower() in {"script", "style", "noscript", "svg"}:
                self.skip += 1
            if tag.lower() == "title":
                self.in_title = True

        def handle_endtag(self, tag: str) -> None:
            if tag.lower() in {"script", "style", "noscript", "svg"} and self.skip:
                self.skip -= 1
            if tag.lower() == "title":
                self.in_title = False

        def handle_data(self, data: str) -> None:
            if not self.skip:
                value = " ".join(data.split())
                if value:
                    self.parts.append(value)
                    if self.in_title:
                        self.title.append(value)

    suffixes = {
        ".html", ".htm", ".md", ".markdown", ".txt", ".rst", ".org",
        ".yaml", ".yml", ".json", ".toml", ".ini", ".cfg", ".tex",
        ".py", ".pyi", ".ipynb", ".sh", ".bash", ".zsh", ".el", ".jl",
        ".f", ".f90", ".f95", ".c", ".cc", ".cpp", ".h", ".hpp",
    }
    forbidden = {"potcar", "potcar.spec", "vasp_std", "vasp_gam", "vasp_ncl"}
    excluded_dirs = {".git", ".hg", ".svn", "__pycache__", ".tox", ".venv", "venv", "node_modules", "dist", "build", "site"}
    for root in paths:
        candidates = [root] if root.is_file() else sorted(root.rglob("*"))
        for path in candidates:
            if (not path.is_file() or path.suffix.lower() not in suffixes
                    or path.name.upper() in {"LICENSE", "LICENSE.txt", "COPYING", "NOTICE"}
                    or any(part.lower() in forbidden for part in path.parts)
                    or any(part in excluded_dirs for part in path.parts)):
                continue
            try:
                size = path.stat().st_size
            except OSError:
                continue
            is_html = path.suffix.lower() in {".html", ".htm"}
            if max_bytes and size > max_bytes and not is_html:
                continue
            if path.suffix.lower() == ".ipynb":
                try:
                    notebook = json.loads(path.read_text(encoding="utf-8", errors="replace"))
                except (OSError, json.JSONDecodeError):
                    continue
                cells: list[str] = []
                for cell in notebook.get("cells", []):
                    if not isinstance(cell, dict):
                        continue
                    source = cell.get("source", "")
                    if isinstance(source, list):
                        source = "".join(str(item) for item in source)
                    if source:
                        cells.append(str(source).strip())
                title = path.stem
                body = "\n\n".join(cell for cell in cells if cell).strip()
            elif is_html:
                parser = Parser()
                try:
                    with path.open("r", encoding="utf-8", errors="replace") as handle:
                        for chunk in iter(lambda: handle.read(64 * 1024), ""):
                            parser.feed(chunk)
                    parser.close()
                except OSError:
                    continue
                title = " ".join(parser.title).strip() or path.stem
                body = "\n".join(parser.parts).strip()
            else:
                try:
                    raw = path.read_bytes()
                except OSError:
                    continue
                if b"\0" in raw:
                    continue
                decoded = raw.decode("utf-8", errors="replace")
                title, body = path.stem, decoded.strip()
            if body:
                yield path, title[:500], body
