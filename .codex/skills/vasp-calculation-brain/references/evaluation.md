# Static evaluation and resource budget

The test suite runs without VASP, licensed files, a scheduler, network access, or external Python packages. It verifies contract round trips, unknown preservation, unsupported INCAR syntax, POSCAR/KPOINTS metadata, version gates, bounded output observations, retrieval filters, source exclusion, and three-layer assessments.

The resource benchmark measures cold and warm SQLite query latency, peak Python allocations with `tracemalloc`, and returned excerpt size. `scripts/validate_release.py` checks the required skill paths, machine-readable rules/workflows, source manifest, and restricted-file policy. These reports are environment-specific and never scientific convergence evidence.

The retrieval regression suite covers bilingual intent routing, representative
workflow/error phrases, advanced workflow cards, LVASPTHW author documents,
downloaded experience/forum cases, and version-sensitive queries against the
packaged index. The exact document count is read from
`index/vasp_knowledge.manifest.json` because the reviewed corpus can grow.

The release checks run without scheduler/VASP invocation or POTCAR content:
`quick_validate.py`, unit tests, source audit, complete manifest indexing where
available, and a bounded retrieval result. This test isolation does not prohibit
user-authorized execution through separate tools. A missing full corpus or
missing VASP version is reported as an operational prerequisite, not a failed
scientific calculation.

Operational policy is reviewed separately using the behavioral cases in
[execution-authorization.md](execution-authorization.md). The capability audit
checks scientific routing and evidence anchors; it does not enforce permissions,
cancel real jobs or validate a live cluster execution.
