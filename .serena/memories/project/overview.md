# chem_compute_codex_workspace Overview

This repository is a greenfield uv workspace monorepo for `chem-compute`, an automated computational chemistry Research OS. It intentionally replaces separated legacy VASP / MD / Gaussian / ML codebases and does not preserve legacy import paths or legacy CLIs.

Primary docs to read before substantial work:
- `AGENTS.md`
- `docs/00_PROJECT_CHARTER.md`
- `docs/01_TARGET_ARCHITECTURE.md`
- `docs/02_ARCHITECTURE_INVARIANTS.md`
- `docs/03_CODEX_EXECUTION_PROTOCOL.md`
- `docs/04_PACKAGE_BOUNDARIES.md`
- `docs/23_OPEN_SOURCE_REUSE_POLICY.md` before non-trivial implementation
- `docs/22_LEGACY_TOOL_REUSE_POLICY.md` before inspecting/reusing old code

The public CLI surface is only `chem-compute`. Real compute requires authorization records and ledger updates.
