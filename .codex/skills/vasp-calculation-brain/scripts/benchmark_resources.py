#!/usr/bin/env python3
"""Measure local index latency and Python allocation without external services."""

from __future__ import annotations

import argparse
import json
import resource
import statistics
import sys
import time
import tracemalloc
from pathlib import Path

if str(Path(__file__).resolve().parents[1] / "src") not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from vasp_brain.intent import route_intent
from vasp_brain.retrieve import KnowledgeIndex

PACKAGE_ROOT = Path(__file__).resolve().parents[1] / "src"


def benchmark(db: Path, queries: list[str], repetitions: int) -> dict[str, object]:
    timings: list[float] = []
    result_counts: list[int] = []
    payload_sizes: list[int] = []
    tracemalloc.start()
    with KnowledgeIndex(db, readonly=True) as index:
        for _ in range(max(1, repetitions)):
            for query in queries:
                start = time.perf_counter()
                rows = index.query_routes(route_intent(query), limit=8)
                timings.append((time.perf_counter() - start) * 1000.0)
                result_counts.append(len(rows))
                payload_sizes.append(len(json.dumps(rows, ensure_ascii=False)))
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    ordered = sorted(timings)
    p95 = ordered[min(len(ordered) - 1, int(len(ordered) * 0.95))] if ordered else None
    return {
        "database": str(db.resolve()),
        "queries": queries,
        "repetitions": repetitions,
        "query_count": len(timings),
        "latency_ms": {"mean": statistics.mean(timings) if timings else None, "p50": statistics.median(timings) if timings else None, "p95": p95},
        "peak_tracemalloc_bytes": peak,
        "process_peak_rss_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (1 if sys.platform == "darwin" else 1024),
        "rss_scope": "whole process including Python and SQLite; process high-water mark",
        "first_query_ms": timings[0] if timings else None,
        "cache_scope": "fresh SQLite connection; OS disk cache is not flushed",
        "sqlite_cache_kib": 2048,
        "payload_characters": {"max": max(payload_sizes, default=0), "mean": statistics.mean(payload_sizes) if payload_sizes else 0},
        "returned_rows": {"min": min(result_counts) if result_counts else None, "max": max(result_counts) if result_counts else None},
        "scientific_status": "resource measurement only; not evidence of calculation convergence",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--query", action="append", dest="queries", default=["ENCUT convergence", "LMAXMIX DFT+U", "phonon imaginary mode"])
    parser.add_argument("--repetitions", type=int, default=3)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = benchmark(args.db, args.queries, max(1, args.repetitions))
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        args.output.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)


if __name__ == "__main__":
    main()
