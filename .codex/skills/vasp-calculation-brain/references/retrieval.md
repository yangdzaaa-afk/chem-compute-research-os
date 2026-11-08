# Low-memory evidence retrieval

Runtime uses one standard-library Python process and SQLite FTS5 with a 2 MiB
connection page-cache target. No server or embedding model is started. Runtime
opens index/vasp_knowledge.sqlite3; its companion manifest is authoritative for
the current document count and hash. Disk size is not resident memory.

## Offline rebuilding

The package includes assets/corpus.jsonl.gz and its checksum/count manifest.
This normalized snapshot preserves previously downloaded evidence and source
metadata; it does not certify completeness of the entire upstream Internet.
The compressed corpus is used only for rebuilding, never loaded by queries.
From the skill directory:

```bash
python3 scripts/build_index.py --output /tmp/vasp_knowledge.sqlite3
```

With no explicit inputs the builder streams the packaged corpus, adds current
references (including evidence cards), removes identical text duplicates and
excludes internal catalogs/rules/test definitions. Indexed paths are portable
corpus IDs or relative reference paths. Legacy development-machine paths are
not needed. The packaged corpus now includes a bounded searchable supplement
from the downloaded research workspace: implementation files, parser
docstrings, tests, examples and notebooks are admitted as
`implementation_evidence`; reports, notes and unreviewed examples are admitted
as `raw_context`. They are never treated as scientific acceptance evidence by
their source class alone. Full raw archives and binary files remain outside the
runtime index. Explicit --input-root and --manifest options remain available
for updates; --corpus can be combined with them.

The extractor accepts rendered documentation plus selected source/notebook
suffixes (`.py`, `.ipynb`, `.sh`, `.org`, `.el`, Fortran/C/C++ sources and
configuration files) without executing them. It skips VASP binaries, POTCAR
paths, Git/build caches, license files and acquisition bookkeeping. Search
results expose `knowledge_tier`: `verified`, `implementation`, `context`, or
`reviewed`. A lower tier can reveal a parser contract or a useful field report,
but it cannot by itself certify convergence, physical adequacy, or a universal
parameter choice.

## Retrieval contracts

```bash
python3 scripts/query_index.py --task "LO-TO phonon HSE DOS oxygen vacancy eFNV" --limit 8 --json
python3 scripts/query_index.py --query FERWE --limit 4 --json
```

Natural-language routing produces multiple evidence_bundles. query_routes()
retrieves them independently and interleaves results within the total limit.
Within each pool, up to half the result budget can be reserved for exact-path
references explicitly selected by the router (at most four candidates per pool).
Broad workflows seed their first two general references; specialized evidence
routes seed their selected evidence cards. Anchors carry
`retrieval_basis=routed_reference` and still obey source/status/workflow/version
filters and preview bounds. This reservation prevents corpus growth from
drowning out required guidance; it is not a scientific confidence score.
Internal policy/evaluation references cannot seed scientific evidence.
At most eight pools are queried per call; a larger decomposition is explicitly
reported as an unknown requiring further retrieval. Unknown objectives return
no generic fallback evidence. Read relevant linked cards in full when preparing
a scientific plan; a compact snippet is evidence discovery, not acceptance.

The default result body is bounded to 1,800 characters. Long pages use SQLite
FTS match-centered snippets rather than the first 12,000 characters; exact tag
queries are useful for late-page known-issue entries. Results carry source ID,
relative path, URL, content hash, scope, version metadata, status, license,
retrieval date and knowledge tier. Missing license/date remains explicitly unknown; no fabricated
review date is assigned to legacy sources. BM25 is relevance, not confidence.
For the historical download batch, previously unknown acquisition dates are
recorded as 2026-10-12 at the user's direction. references/acquisition-manifest.json
lists the affected source IDs and identifies this as a user-assigned batch date,
not an exact crawler timestamp or scientific review date. Known dates are
preserved, and this assignment is not a default for future downloads. Missing
license metadata is informational and does not block local scientific guidance.
Strict version filters select explicit metadata tokens and can omit relevant
unversioned pages; retrieve those separately and verify exact build behavior.

Do not cite the capability matrix, workflow catalog, tests or rule definitions
as scientific evidence. Registered corpus-anchor tests check source recall;
separate adversarial tests check visible contexts, negative inputs, mixed
objectives and observe-to-assess behavior. None proves scientific completeness.

## Resource measurement

scripts/benchmark_resources.py measures routed queries, first-query and warm
latency, whole-process peak RSS, Python tracemalloc, SQLite cache target and
serialized result size. A fresh connection is not a cold OS filesystem cache.
Prompt payload is bounded separately from process memory. Use the measured
report rather than treating Python allocations as total resident memory.
