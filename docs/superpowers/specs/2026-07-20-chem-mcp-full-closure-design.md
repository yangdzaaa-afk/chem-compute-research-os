# Chem MCP Full Closure Design

## Design

### Objective and evidence baseline

This design covers the complete 37-item MCP audit rather than treating the earlier remote-safety slice as the whole remediation. The current-source baseline is commit `8f0833a`.

### TASK-0188 adversarial correction

`TASK-0188` supersedes the affected acceptance claims below and in `TASK-0185` through `TASK-0187`. The numbered closure state is now authoritative only in `docs/execution/PRODUCTION_37_ITEM_CLOSURE_MATRIX.md` as corrected by `TASK-0188`.

- `TASK-0175`/`TEST-0729` did not prove strict single-winner Redis fencing or atomic history and warning-rate-limit updates. The repaired v2 contracts are current-source candidate evidence only until a fresh authorized Redis acceptance.
- `TASK-0183` is invalid as authorized-real evidence because remote side effects and `sbatch` preceded the authorization record's declared creation time. Job 41644 remains a historical observation, not an acceptance anchor.
- `TASK-0185`'s 202/202 parity check did not detect a source-retired alias that remained canonical in the installed catalog. Post-v2 installed sync and parity validation are pending.
- `TASK-0186`'s retained output records `external_release_performed=true`, contradicting the reported release-blocked conclusion. Pure caller-supplied qualification is non-authoritative; v2 delegates release refusal to the core `ClaimReleasePolicy`.
- `TASK-0187` performed remote discovery/directory actions before its in-memory ticket existed. Job 41653 remains a historical runner observation and does not supply valid authorization evidence.
- The repaired submission, Saga, installed-runtime, claim-authority, and VASP scientific-gate v2 paths have local regression evidence only. No 37-item overall closeout, scientific success, external publication, or live-composition acceptance follows from `TASK-0188`.

- `TASK-0156` closed the local current-source remote-read, sensitive-content, ticket-admission, process-reaping, and exact-idle safety slice.
- `TASK-0170` closes the current-source coherent monitor observation slice; installed/live parity and scientific image parsing remain separate.
- Issues 5, 11, and 18 have direct current-source closure evidence.
- Issue 1 remains partial because generic remote-path guards do not yet make the VASP/NEB parsers execute against a remote POSIX workdir.
- Issue 37 remains partial for the full objective: VASP product evidence already prevents automatic promotion, but a durable claim-release authority has not been implemented.
- Installed MCP copies, Codex automation state, live `yzw-cluster` transport, PostgreSQL authority, Redis leases, and real VASP end-to-end behavior are not proven by current-source fixture tests.

The historical plan in `2026-07-19-chem-mcp-closed-loop.md` remains evidence for the security slice only. It is not the completion plan for this design.

### Layer boundaries

The closure path is split into independently testable layers. A lower layer may provide evidence to a higher layer, but it may not promote the higher layer's state.

1. **MCP protocol contract** owns canonical discovery, schemas, aliases, invocation status, and sanitized errors.
2. **Transport observation contract** owns execution location, transport, requested/resolved paths, optional-file semantics, timestamps, and bounded receipts.
3. **Remote monitoring and engine parsing** owns atomic scheduler/VASP snapshots and structured VASP/NEB image observations.
4. **Durable campaign authority** owns PostgreSQL lineage/state transitions and Redis fenced ownership; MCP remains a projection and action surface, not the product state authority.
5. **Submission admission and saga** owns duplicate/resource/parent/auth checks, script/input hashes, submission receipts, compensation, and recovery.
6. **Scientific qualification** owns magnetic, topology, path-quality, static-profile, and system-quality gates under versioned method profiles.
7. **Claim release** owns qualification tiers and immutable promotion blockers; scheduler completion and parser success cannot release a scientific claim.
8. **Deployment and real validation** owns automation migration, installed-copy freshness, isolated PostgreSQL/Redis validation, authorized remote smoke, and minimal real VASP acceptance.

### Capability work packages

| Work package | Audit items | Action | Completion standard | Verification method | Status |
|---|---:|---|---|---|---|
| WP-01 / `TASK-0156` | 5, 11, 18 and security portions of 1, 2, 12, 16, 25, 26 | Keep remote reads and mutations fail-closed and bounded | Current-source security regressions remain green without claiming remote/scientific closure | Existing `TEST-0721` plus regression selectors touched by later work | completed |
| WP-02 / `TASK-0168` | 3, 4, 17 | Publish canonical MCP discovery and invocation-error contract; remove the duplicate `ToolSpec`; migrate all current-source callers | Direct `tools/list` exposes the real schema; router discovery uses canonical fields; invalid calls never execute handlers; direct/router errors share one versioned shape; every accepted alias is explicit deprecated metadata | Source-backed stdio and direct-function RED/GREEN tests, focused router/catalog suites, Ruff, compile, repository contracts | completed in current source; installed/live parity remains WP-11 |
| WP-03 / `TASK-0169` | 2, 10, 16 | Add one transport/path/file-probe receipt contract used by local, SSH, snapshot, tail, and parser adapters | Every observation states execution location, transport, requested/resolved path, target, and required/report/not-applicable missing policy without client-workdir ambiguity | Pure contract tests, local subprocess fixtures, mocked remote-read fixtures; no live SSH | completed in current source; installed/live parity remains WP-11 |
| WP-04 / `TASK-0170` | 5, 6, 7, 11, 12, 14, 15 | Build one atomic scheduler/VASP monitor snapshot with normalized job lookup/error fields, node resources, and warning classes | One `observed_at` binds queue, nodes, `lookup_by_job`/`errors_by_job`, job detail, stdout/stderr, progress, optional artifacts, and partial failures; repeated warnings are classified and counted | Deterministic snapshot fixtures and race/partial-failure tests | completed in current source; installed/live parity remains WP-11 and scientific image parsing remains WP-05 |
| WP-05 / `TASK-0171` | 1, 7, 8, 9, 28, 30 | Route remote VASP/NEB snapshots into safe parsers and emit per-image structured observations | A POSIX `remote_workdir` is never localized; each image exposes step, energy, force, required-accuracy marker state, fatal markers, representation fingerprints, and local moments where present. Representation fingerprints are not physical-equivalence hashes or scientific gates. | Local snapshot replay, mocked remote snapshot, NEB layout fixtures, parser regression suite | completed in current source; installed/live parity remains WP-11 and science remains WP-09/10 |
| WP-06 / `TASK-0172` + `TASK-0173` | 19, 21, 22, 29 | Make PostgreSQL the authoritative campaign ledger and enforce irreversible transition/lineage rules | Task key, job lineage, input/output hashes, authorization refs, state transitions, reasons, and allowed next actions survive restart and reject illegal replay | Contract tests, migration tests, isolated authorized PostgreSQL write/read/restart/rollback validation | current-source contract/adapter completed in TASK-0172; isolated authorized real PostgreSQL acceptance completed in TASK-0173/`TEST-0727`; shared-production and dependable-upstream promotion remain open, so items 19/21/22/29 stay partial for production |
| WP-07 / `TASK-0174` + `TASK-0175` + `TASK-0188` | 20, 23, 24 plus fenced ownership | Add Redis fenced leases, snapshot history, stall detection, warning notification, and dedupe | Only the highest fencing token may advance a campaign; warning fingerprints are rate-limited; trend decisions cite a bounded observation window | Contract tests, concurrent lease tests, isolated authorized Redis restart/expiry validation | repaired v2 current-source candidate evidence in `TASK-0188`/`TEST-0742`; prior TASK-0175 real acceptance and TASK-0184-002 promotion invalidated; fresh authorized Redis acceptance pending |
| WP-08 / `TASK-0176` + `TASK-0188` | 13, 25, 26, 29, 30 | Implement atomic submission gate and recoverable monitor/submit saga | Resource, duplicate, parent, structure, restart-hash, authorization, script-hash, budget, complete fencing, and request identity bind one decision; recovery is idempotent | Pure gate tests, fake scheduler saga tests, separately authorized minimal scheduler acceptance | repaired v2 current-source candidate evidence in `TASK-0188`/`TEST-0742`; TASK-0183/0185/0186/0187 live composition invalidated; real scheduler acceptance pending |
| WP-09 / `TASK-0177` + `TASK-0188` | 27, 28, 31, 32, 35, 36 | Add versioned VASP scientific gates for magnetism, topology, path quality, static settings, and system quality | Exactly one assessment of each required kind shares one method profile; state, blockers, and ceiling are derived from assessments | Curated fixtures, profile contract tests, parser/gate regression suite, methods-source evidence | repaired v2 current-source candidate evidence in `TASK-0188`/`TEST-0742`; no valid real-compute scientific qualification |
| WP-10 / `TASK-0178` + `TASK-0188` | 33, 34, 35, 36, 37 | Build endpoint-inclusive profiles, tiered qualification, and core-governed claim release | `screening`, `CI_NEB_converged`, `static_profile_ready`, and `claim_ready` are distinct; caller-supplied qualification cannot perform external release | Qualification and tamper tests, durable evidence integration, independent promotion review | repaired v2 current-source candidate evidence in `TASK-0188`/`TEST-0742`; TASK-0186 publication conclusion invalidated; persisted release authority and installed/live publication remain open |
| WP-11 / `TASK-0179` + `TASK-0188` | 3, 17, 19, 20 and all live boundaries | Migrate canonical aliases/callers, Codex automations, and installed MCP copies; execute authorized validation | Source-authoritative retired aliases are absent as installed canonical tools; automations resolve ledger tasks; authorized receipts are retained | Installed-wrapper smoke, automation inspection, isolated stores, minimal real validation, post-run audit | repaired v2 current-source alias detection in `TASK-0188`/`TEST-0742`; TASK-0185 parity conclusion invalidated; post-v2 installed sync/live parity pending |

### Audit-item coverage

| # | Current evidence | Owning work package | Required closure evidence |
|---:|---|---|---|
| 1 | closed parser/path engineering (TASK-0169/0171) | WP-03, WP-05, WP-11 | Remote POSIX path proven in current source; installed-v2 parity separate |
| 2 | closed transport engineering (TASK-0169) | WP-03, WP-11 | Transport/location receipts; installed-v2 parity separate |
| 3 | partial engineering (TASK-0168/0188) | WP-02, WP-11 | Real schemas discoverable; post-v2 installed sync/parity pending |
| 4 | closed engineering (TASK-0168) | WP-02, WP-11 | Versioned invocation/error contract |
| 5 | closed engineering (TASK-0170) | WP-01, WP-04 | scontrol/sacct in atomic snapshot |
| 6 | closed engineering (TASK-0170) | WP-04 | lookup_by_job/errors_by_job |
| 7 | closed engineering (TASK-0170/0171) | WP-04, WP-05 | NEB root + bounded recursive sample |
| 8 | closed engineering (TASK-0171) | WP-05 | Remote snapshot to parser chain |
| 9 | closed engineering parser; local science-gate engineering via TASK-0188 | WP-05, WP-09 | Parser fields + complete v2 gate bundle; not real qualification or claim release |
| 10 | closed engineering (TASK-0169) | WP-03, WP-04 | required/report/not_applicable/failed |
| 11 | closed engineering (TASK-0170) | WP-01, WP-04 | Node dedupe + partitions |
| 12 | closed engineering (TASK-0170/0181 live sinfo) | WP-04 | Named CPU/idle fields |
| 13 | partial engineering (TASK-0188; independent PROM-T0023 RunnerPort retained) | WP-08 | v2 gate proven locally; valid gate-to-sbatch composition pending |
| 14 | closed engineering (TASK-0170) | WP-04 | One timestamped monitor snapshot |
| 15 | closed engineering (TASK-0170) | WP-04 | OMP/KMP classification |
| 16 | closed engineering (TASK-0169/0180) | WP-03, WP-11 | Path domain separation |
| 17 | partial engineering (TASK-0168/0188 aliases) | WP-02, WP-11 | Source retirement discoverable; post-v2 installed sync pending |
| 18 | closed engineering (TASK-0156) | WP-01 | Sensitive VASP content blocked |
| 19 | closed engineering (TASK-0179/0180/0181) | WP-06, WP-11 | Heartbeats bound to ledger keys |
| 20 | partial engineering (TASK-0188) | WP-07, WP-11 | v2 owner/key/atomicity contracts; fresh real Redis acceptance pending |
| 21 | closed internal (TASK-0172/0173/0184-001) | WP-06 | Isolated PG; shared production denied |
| 22 | closed internal (same as 21) | WP-06 | Durable isolated authority only |
| 23 | partial engineering (TASK-0188) | WP-07 | Atomic bounded history proven locally; real Redis pending |
| 24 | partial engineering (TASK-0188) | WP-07 | Atomic warning rate limiting proven locally; real Redis pending |
| 25 | partial engineering (TASK-0188) | WP-08 | Profile/fencing refusal proven locally; valid live bind pending |
| 26 | partial engineering (TASK-0188; independent PROM-T0023 RunnerPort retained) | WP-08 | Saga request identity proven locally; TASK-0183/0185 composition invalid |
| 27 | closed local engineering + partial science (TASK-0188) | WP-09 | Complete magnetism bundle; no real qualification or claim release |
| 28 | closed parser engineering + partial science (TASK-0171/0188) | WP-05, WP-09 | Moments + complete gate bundle; no real qualification or claim release |
| 29 | closed internal ledger + partial submit composition (TASK-0172/0173/0188) | WP-06, WP-08 | PostgreSQL lineage retained; valid restart/submit live bind pending |
| 30 | closed engineering fingerprints (TASK-0171/0176) | WP-05, WP-08 | Structure hash bind; deep NEB science partial |
| 31 | closed engineering (TASK-0177) | WP-09 | Topology blockers |
| 32 | closed local engineering + partial science (TASK-0188) | WP-09 | Complete path-quality gate; no job 41644 science anchor |
| 33 | closed local engineering tiers + partial science (TASK-0188) | WP-10 | Caller qualification cannot publish; persisted authority missing |
| 34 | closed local engineering + partial science (TASK-0188) | WP-10 | Endpoint-inclusive hash contract; no valid job 41644 anchor |
| 35 | closed local engineering + partial science (TASK-0188) | WP-09, WP-10 | Complete static-settings gate; no real qualification |
| 36 | closed engineering system quality (TASK-0177) | WP-09, WP-10 | Vacuum/coverage/k/ref |
| 37 | partial engineering + partial science (TASK-0188) | WP-10 | Core-policy refusal proven locally; persisted release authority and publication remain blocked |

## Execution Checklist

- [x] Close WP-01 current-source remote safety in `TASK-0156`.
- [x] Complete WP-02 canonical MCP discovery and invocation contract in `TASK-0168`.
- [x] Complete WP-03 transport receipt in `TASK-0169` after WP-02 is stable.
- [x] Complete WP-04 atomic monitoring snapshot against the canonical transport contract in `TASK-0170`.
- [x] Complete WP-05 remote VASP/NEB parsing without localizing POSIX paths.
- [x] Complete WP-06 current-source contract/adapter and isolated authorized PostgreSQL acceptance under separate database authorizations; shared-production promotion remains open.
- [x] Repair WP-07 v2 owner/key/atomicity contracts in TASK-0188; TASK-0175 real acceptance and TASK-0184-002 promotion are invalidated pending fresh authorized Redis validation.
- [x] Complete WP-08 current-source submission gate and saga in TASK-0176; real scheduler acceptance remains separately authorized.
- [ ] Re-run a separately authorized WP-08 gate/Saga-to-scheduler acceptance; TASK-0183/0185/0186/0187 evidence cannot satisfy this checkpoint.
- [x] Complete WP-09 current-source versioned VASP scientific gates in TASK-0177; real-compute scientific qualification remains separately authorized.
- [x] Complete WP-10 current-source claim qualification and durable release authority in TASK-0178; installed/live publication remains WP-11.
- [x] Complete WP-11 current-source installed freshness and automation heartbeat contracts in TASK-0179.
- [ ] Re-sync and validate WP-11 installed-copy parity against v2 retired-alias semantics; TASK-0180 predates the repair and TASK-0185 parity is invalid.
- [x] Complete residual WP-11 yzw-cluster read-only smoke in TASK-0181.
- [x] Complete residual VASP composition re-qualification of authorized-real PROM-T0031 evidence through WP-08/09/10 in TASK-0182.
- [x] Re-audit every numbered item adversarially in TASK-0188 and downgrade unsupported claims in the corrected matrix.
- [ ] Obtain fresh valid authorization and separately gated real evidence for the invalidated Redis, installed-runtime, scheduler composition, scientific qualification, and publication boundaries.

## Acceptance Record

The full remediation is not accepted until all 37 rows have direct evidence at the scope they claim. Local fixture tests cannot prove installed-runtime freshness, SSH/Slurm behavior, durable PostgreSQL/Redis authority, scientific validity, claim release, or publication readiness. Scheduler completion, parser success, and a green monitoring snapshot remain observations only. Every real side effect requires a fresh authorization record and retained execution receipt, and every scientific or claim transition requires its own versioned gate and evidence.

`TASK-0170` completes WP-04 for current repository source with `TEST-0724` and `IF-0162`. It adds no scheduler transaction guarantee and does not close WP-05 remote VASP/NEB scientific parsing, WP-06/07 durable authority, WP-08 submission admission, WP-09/10 science/claims, WP-11 installed/live parity, or the overall 37-item remediation.

`TASK-0171` completes WP-05 for current repository source with `TEST-0725`, `IF-0163`, and `INIT-0323`. It closes parser routing and observation fields only. It does not qualify convergence, magnetism, topology/path quality, physical structure equivalence, barrier/claim readiness, durable state, submission admission, installed/live parity, or the overall 37-item remediation.

`TASK-0172` completes the current-source code/contract half of WP-06 with `TEST-0726`, `IF-0164`, and `INIT-0324`. It adds monotonic evidence-bound transitions, prior/parent lineage, append-only event/projection migrations, authorized transactional writes, replay/reconstruction, active-task discovery, and non-missing typed read failures.

`TASK-0173` completes the isolated authorized real-provider half of WP-06 with `TEST-0727` and `INIT-0325`. Final v3 proves migration, append-only trigger refusal, concurrent register/version conflict, transaction rollback, fresh-client rebuild, redaction, resource bounds, and exact cleanup on loopback-only PostgreSQL 18.4. It does not promote the capability, install shared PostgreSQL operations, Redis fencing, submission admission, science, claim release, installed heartbeat migration, or the overall 37-item remediation; those remain WP-07 to WP-11.

`TASK-0174`/`TEST-0728` is retained as the historical v1 current-source implementation. `TASK-0188` supersedes its owner-release and provider-atomicity semantics with the v2 contracts; only the repaired local candidate evidence is current.

`TASK-0175`/`TEST-0729` is retained as historical execution evidence but is invalid for WP-07 acceptance after `TASK-0188`: its race assertion permitted two winners and it did not validate the repaired v2 atomic provider semantics. The capability is candidate-only until a fresh authorized Redis run proves strict single-winner fencing, atomic history/rate limiting, restart, and cleanup.

`TASK-0176` completes the current-source half of WP-08 with `TEST-0730`, `IF-0166`, and `INIT-0328`. It adds one multi-condition submission gate and an idempotent profile-bound submit saga with compensation. Real scheduler mutation, science, claims, installed/live parity, and the overall 37-item remediation remain open.

`TASK-0177` completes the current-source half of WP-09 with `TEST-0731`, `IF-0167`, and `INIT-0329`. It adds versioned magnetism/topology/path/static/system scientific gates that permanently forbid scientific success and claim release. Real-compute scientific qualification remains separately authorized.

`TASK-0178` completes the current-source half of WP-10 with `TEST-0732`, `IF-0168`, and `INIT-0330`. It adds distinct claim tiers and durable package-bound release decisions that cannot be fabricated by MCP callers. Installed/live publication remains residual WP-11.

`TASK-0179` completes the current-source half of WP-11 with `TEST-0733`, `IF-0169`, and `INIT-0331`. It adds installed-catalog freshness comparison, alias retirement states, and ledger-aligned automation heartbeat receipts. Residual live installed-copy sync, yzw-cluster smoke, and minimal real VASP acceptance remain separately authorized and are not claimed complete.

## Residual blockers (intentionally open at production ceiling)

1. Shared multi-tenant PostgreSQL/Redis **production** HA/TLS/backup/ops remain denied. Exact-profile PostgreSQL remains internal; Redis is candidate-only after `TASK-0188` invalidated `TASK-0184-002`.
2. Caller-supplied `claim_ready` is non-authoritative; persisted qualification/release authority, scientific success, and external publication remain false (`TASK-0186` is invalidated).
3. Live Codex MCP process restart attestation and post-v2 installed parity remain operator-session owned; TASK-0185's 202/202 parity result is invalid.
4. Multi-engine product RunnerPort end-to-end beyond VASP/marker remains optional.

## TASK-0188 corrected closeout boundary

- `TASK-0183/0185/0186/0187` are blocked by append-only evidence corrections; jobs 41644 and 41653 remain observations only.
- Source v2 fail-closed contracts are locally verified; no post-v2 installed sync, real Redis, valid gate-to-scheduler composition, real scientific qualification, or external release validation was performed.
- The corrected matrix is `docs/execution/PRODUCTION_37_ITEM_CLOSURE_MATRIX.md`; it no longer supports an overall 37-item production closeout.

