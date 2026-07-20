# Remote VASP/NEB Parser Chain Implementation Plan

**Goal:** Make the current-source VASP NEB parser tools consume one bounded coherent snapshot for a remote POSIX workdir and emit typed per-image parser observations without claiming scientific convergence or success.

**Architecture:** `chem_compute_vasp` owns a frozen `chem_compute_vasp.neb_observation.v1` contract and pure text parsing. The existing `remote_vasp_monitor_snapshot` remains the only remote transport for this slice and gains an opt-in parser-file projection that uses its existing guards, frames, transport receipt, output cap, and `MonitorImageObservation.logs`. `tools/mcp/servers/vasp.py` converts local files or a validated monitor snapshot into the same VASP-owned request. A remote workdir is handled only as a `PurePosixPath`/transport value and is never passed to local `Path.resolve()`.

**Reuse decision:** Reuse the current monitor frame transport, path receipt, VASP OSZICAR/OUTCAR/structure parser patterns, and runtime-fatal vocabulary. Official VASP/VTST semantics and installed `pymatgen 2026.5.4`/ASE `3.29.0` were reviewed. Their full-file/directory parsers are unsuitable for bounded tails, so this slice adds no dependency and copies no external code; third-party parsers remain candidates for later complete-artifact validation.

## Design

- Contract version: `chem_compute_vasp.neb_observation.v1`.
- Canonical remote inputs: `target` plus absolute POSIX `remote_workdir`; local callers continue to use `workdir`. Supplying both, an invalid path domain, or a remote backend without `remote_workdir` fails before parsing or transport.
- Snapshot opt-in: `include_parser_files=true`, limited to one workdir and at most 32 numeric image directories under the existing 16 MiB stdout cap.
- Approved root parser files: `INCAR`, `runbook.md`, and optional `neb.dat`. Approved image files: `POSCAR`, `CONTCAR`, `OSZICAR`, and `OUTCAR`. No sensitive VASP file is exposed.
- Every parser-file frame records requested path, remotely resolved path, full byte size, exact truncation state, and bounded text. Missing optional files remain observations rather than invocation failures.
- Each image reports latest ionic step, latest free energy, final complete force-block maximum, required-accuracy marker state, runtime fatal markers, selected structure source, `cell_representation_sha256`, `species_order_sha256`, `structure_representation_sha256`, and the final complete `magnetization (x)` table when present. These are representation fingerprints only, not physical-equivalence canonical hashes, and they cannot satisfy a scientific gate.
- Missing or truncated evidence produces explicit parser blockers or `unknown`; it never becomes `false`, converged, qualified, or successful.
- Structure and local-moment outputs are observations only. Cross-image structure consistency, magnetic-state reasonableness, reaction topology, path quality, barrier validity, method qualification, submit admission, and claim release remain later work packages.
- `can_promote_to_success`, scientific qualification, claim release, and capability promotion are permanently false.

## Execution Checklist

### Task 1: Freeze the VASP observation contract and RED fixtures

- [x] Add pure contract/parser tests for complete, partial, malformed, and truncated per-image text.
- [x] Cover latest OSZICAR step/energy, last complete OUTCAR force block, required-accuracy tri-state, fatal markers, representation fingerprints, and complete/incomplete local-moment tables.
- [x] Assert immutable no-promotion and no-scientific-qualification boundaries.

### Task 2: Extend the coherent snapshot with bounded parser files

- [x] Add RED frame tests for root parser files and per-image file attachment to `MonitorImageObservation.logs`.
- [x] Add an opt-in guarded shell projection with one-workdir/32-image/file-byte limits and exact requested/resolved/size/truncation metadata.
- [x] Preserve default WP-04 output, existing warning classification, transport caps, optional-missing semantics, and one remote process call.

### Task 3: Route local and remote NEB tools through one parser

- [x] Replace direct local-path lambdas with explicit `vasp_parse_neb` and `vasp_neb_check` handlers.
- [x] Support canonical `target + remote_workdir` by delegating once to the snapshot with parser files enabled; validate the returned contract before parsing.
- [x] Keep local `workdir` parsing through bounded local file reads and a local transport receipt.
- [x] Add regressions proving remote POSIX input never reaches `Path.resolve`, parser incompleteness remains partial, and no live transport occurs in fixture mode.

### Task 4: Route remote INCAR profile validation safely

- [x] Extract pure INCAR/runbook text validation from the current local-path handler.
- [x] Use root parser-file observations for remote validation and preserve local behavior.
- [x] Publish strict schemas/examples for local versus remote inputs and reject ambiguous combinations before delegation.

### Task 5: Close WP-05 current-source evidence

- [x] Update README, full-closure design status, task/test/PR/OSS/capability/component/interface/risk/decision records once.
- [x] Run the focused VASP package and MCP matrix, touched Ruff/format, targeted Mypy/compile, repository contracts, and diff check.
- [x] Run specification review, then code-quality review; fix and re-review every blocker.
- [x] Commit one scoped `TASK-0171` slice without installed MCP sync, live SSH/Slurm, durable state, submission, science, claim release, or promotion.

## Acceptance Record

- Status: completed for current repository source; the scoped commit atomically records this acceptance state.
- Completion standard: current repository source exposes local and remote NEB parse/check plus INCAR-profile validation paths that accept the documented path domain, use one bounded snapshot for remote parser text, return validated per-image observations and exact transport evidence, and fail closed on missing/truncated/ambiguous inputs without scientific promotion.
- Verification method: pure parser fixtures, deterministic framed snapshots, mocked one-call transport, source-backed MCP discovery/call, and no-localization regressions. No installed or live evidence is claimed.
- Current evidence: `TEST-0725` records focused `74` (`13 + 22 + 34 + 5`), Ruff/format and compile success, focused Mypy success for the new parser/snapshot modules, the unchanged 24-error historical `vasp.py` owner baseline, and approved specification/code-quality re-reviews. No installed or live evidence is claimed.
