Implement or extend an engine plugin.

Required reading:

- AGENTS.md
- docs/ARCHITECTURE_MAP.md
- docs/execution/TASK_REGISTRY.md
- docs/03_CODEX_EXECUTION_PROTOCOL.md
- docs/06_ENGINE_PLUGIN_CONTRACT.md
- docs/04_PACKAGE_BOUNDARIES.md
- docs/12_VALIDATION_AND_GATE_CONTRACT.md
- target package AGENTS.md

Rules:

- Implement only engine-specific rendering/parsing/recovery/analysis.
- Use core models and protocols.
- Do not create artifact/provenance/runner/CLI systems inside the engine package.
- If real compute is needed, create a ComputeAuthorization record first.
- Update plugin manifest and Interface Registry if the interface changes.
