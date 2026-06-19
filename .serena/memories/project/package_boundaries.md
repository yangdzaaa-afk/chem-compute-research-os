# Package Boundaries

`chem_compute_core` owns shared runtime abstractions: domain models, workflow primitives, artifact/provenance contracts, validation gates, policy, compute authorization, remote execution ports, schema/plugin registries, and error taxonomy.

Engine packages (`chem_compute_vasp`, `chem_compute_gaussian`, `chem_compute_md`, `chem_compute_ml`) own only domain-specific rendering, parsing, recovery handlers, scientific validators, method profiles, analysis, and capability probes. They must not duplicate artifact stores, provenance, validators, approval systems, runners, queues, CLI frameworks, or knowledge stores.

`chem_compute_campaign` owns cross-engine DAG planning, campaigns, active learning loops, hypothesis routing, and multi-engine decision policies.

`chem_compute_knowledge` owns claims, hypotheses, evidence graph, memory, retrieval policy, and literature evidence binding. `chem_compute_lit` owns literature ingestion adapters.

`chem_compute_ops` owns deployment, health, runner profile administration, and operational workflows. Production packages must not import `tools`, `scripts`, tests, examples, docs, deployment folders, or legacy packages.
