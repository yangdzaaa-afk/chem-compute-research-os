# Chem MCP Full Closure Design

## Design

### Objective and evidence baseline

This design covers the complete 37-item MCP audit rather than treating the earlier remote-safety slice as the whole remediation. The current-source baseline is commit `8f0833a`.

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
| WP-07 / `TASK-0174` + `TASK-0175` | 20, 23, 24 plus fenced ownership | Add Redis fenced leases, snapshot history, stall detection, warning notification, and dedupe | Only the highest fencing token may advance a campaign; warning fingerprints are rate-limited; trend decisions cite a bounded observation window | Contract tests, concurrent lease tests, isolated authorized Redis restart/expiry validation | current-source completed in TASK-0174/`TEST-0728`; isolated authorized Redis acceptance completed in TASK-0175/`TEST-0729`; shared-production promotion remains open |
| WP-08 / `TASK-0176` | 13, 25, 26, 29, 30 | Implement atomic submission gate and recoverable monitor/submit saga | Resource, duplicate, parent, structure, restart-hash, authorization, script-hash, and budget checks bind one decision; submit/evidence recovery is idempotent | Pure gate tests, fake scheduler saga tests, separately authorized minimal scheduler acceptance | current-source gate+saga completed in TASK-0176/`TEST-0730`; real scheduler acceptance remains a later authorized hard gate |
| WP-09 / `TASK-0177` | 27, 28, 31, 32, 35, 36 | Add versioned VASP scientific gates for magnetism, topology, path quality, static settings, and system quality | Each gate returns evidence, blockers, profile version, and qualification ceiling; no hidden scientific default is introduced | Curated fixtures, profile contract tests, parser/gate regression suite, methods-source evidence | current-source scientific gate contracts completed in TASK-0177/`TEST-0731`; real-compute scientific qualification remains separately authorized |
| WP-10 / `TASK-0178` | 33, 34, 35, 36, 37 | Build endpoint-inclusive profiles, tiered qualification, and durable claim release | `screening`, `CI_NEB_converged`, `static_profile_ready`, and `claim_ready` are distinct; claim release requires durable evidence and cannot be fabricated by an MCP caller | Qualification and tamper tests, durable evidence integration, independent promotion review | current-source claim authority completed in TASK-0178/`TEST-0732`; installed/live publication remains WP-11 |
| WP-11 / `TASK-0179` | 3, 17, 19, 20 and all live boundaries | Migrate canonical aliases/callers, Codex automations, and installed MCP copies; execute authorized validation | Source, installed, and live schemas match; automations resolve current jobs from the ledger; old aliases have an explicit retirement state; authorized validation receipts are retained | Installed-wrapper smoke, automation inspection, isolated stores, `TASK-0162` to `TASK-0165`, minimal real VASP run, post-run audit | current-source freshness/heartbeat contracts completed in TASK-0179/`TEST-0733`; residual live installed-copy sync, yzw-cluster smoke, and minimal real VASP remain separately authorized |

### Audit-item coverage

| # | Current evidence | Owning work package | Required closure evidence |
|---:|---|---|---|
| 1 | closed engineering (TASK-0169/0171/0180/0185) | WP-03, WP-05, WP-11 | Remote POSIX path + installed/source parity for primary tools |
| 2 | closed engineering (TASK-0169/0185) | WP-03, WP-11 | Transport/location receipts; installed parity |
| 3 | closed engineering (TASK-0168/0185 202-tool match) | WP-02, WP-11 | Real schemas discoverable; source==installed tool set |
| 4 | closed engineering (TASK-0168) | WP-02, WP-11 | Versioned invocation/error contract |
| 5 | closed engineering (TASK-0170) | WP-01, WP-04 | scontrol/sacct in atomic snapshot |
| 6 | closed engineering (TASK-0170) | WP-04 | lookup_by_job/errors_by_job |
| 7 | closed engineering (TASK-0170/0171) | WP-04, WP-05 | NEB root + bounded recursive sample |
| 8 | closed engineering (TASK-0171) | WP-05 | Remote snapshot to parser chain |
| 9 | closed engineering parser; science engineering via TASK-0177/0185 | WP-05, WP-09 | Parser fields + gates; not claim release |
| 10 | closed engineering (TASK-0169) | WP-03, WP-04 | required/report/not_applicable/failed |
| 11 | closed engineering (TASK-0170) | WP-01, WP-04 | Node dedupe + partitions |
| 12 | closed engineering (TASK-0170/0181 live sinfo) | WP-04 | Named CPU/idle fields |
| 13 | closed engineering (TASK-0176/0183/0185) | WP-08 | Atomic gate + real sbatch smoke bind |
| 14 | closed engineering (TASK-0170) | WP-04 | One timestamped monitor snapshot |
| 15 | closed engineering (TASK-0170) | WP-04 | OMP/KMP classification |
| 16 | closed engineering (TASK-0169/0180) | WP-03, WP-11 | Path domain separation |
| 17 | closed engineering (TASK-0168/0185 aliases) | WP-02, WP-11 | Alias retirement discoverable |
| 18 | closed engineering (TASK-0156) | WP-01 | Sensitive VASP content blocked |
| 19 | closed engineering (TASK-0179/0180/0181) | WP-06, WP-11 | Heartbeats bound to ledger keys |
| 20 | closed internal (TASK-0174/0175/0184-002) | WP-07, WP-11 | Isolated Redis; shared production denied |
| 21 | closed internal (TASK-0172/0173/0184-001) | WP-06 | Isolated PG; shared production denied |
| 22 | closed internal (same as 21) | WP-06 | Durable isolated authority only |
| 23 | closed internal (TASK-0174/0175) | WP-07 | Stall over bounded history |
| 24 | closed internal (TASK-0174/0175) | WP-07 | Warning fingerprint dedupe |
| 25 | closed engineering (TASK-0176/0183) | WP-08 | Profile-bound path; no bypass |
| 26 | closed engineering (TASK-0176/0183/0185 job 41644) | WP-08 | Idempotent saga + real job bind |
| 27 | closed engineering science gates (TASK-0177/0185) | WP-09 | Magnetism gate; claim blocked |
| 28 | closed engineering (TASK-0171/0177/0185) | WP-05, WP-09 | Moments + intended state; claim blocked |
| 29 | closed engineering (TASK-0172/0173/0176/0185) | WP-06, WP-08 | Parent/lineage + restart/submit bind |
| 30 | closed engineering fingerprints (TASK-0171/0176) | WP-05, WP-08 | Structure hash bind; deep NEB science partial |
| 31 | closed engineering (TASK-0177) | WP-09 | Topology blockers |
| 32 | closed engineering (TASK-0177/0185 max_force=0) | WP-09 | Path-quality metrics |
| 33 | closed engineering tiers; external claim blocked | WP-10 | Screening/CI_NEB/static/claim_ready |
| 34 | closed engineering endpoint hashes (TASK-0178/0185) | WP-10 | Endpoint-inclusive energies |
| 35 | closed engineering static settings (TASK-0177/0185) | WP-09, WP-10 | PREC/ISMEAR/SIGMA/LREAL |
| 36 | closed engineering system quality (TASK-0177) | WP-09, WP-10 | Vacuum/coverage/k/ref |
| 37 | authority implemented; publication blocked | WP-10 | Durable claim authority; release_performed=false in smokes |

## Execution Checklist

- [x] Close WP-01 current-source remote safety in `TASK-0156`.
- [x] Complete WP-02 canonical MCP discovery and invocation contract in `TASK-0168`.
- [x] Complete WP-03 transport receipt in `TASK-0169` after WP-02 is stable.
- [x] Complete WP-04 atomic monitoring snapshot against the canonical transport contract in `TASK-0170`.
- [x] Complete WP-05 remote VASP/NEB parsing without localizing POSIX paths.
- [x] Complete WP-06 current-source contract/adapter and isolated authorized PostgreSQL acceptance under separate database authorizations; shared-production promotion remains open.
- [x] Complete WP-07 current-source fencing/trend/notification contracts in TASK-0174; isolated authorized Redis acceptance in TASK-0175; shared-production promotion remains open.
- [x] Complete WP-08 current-source submission gate and saga in TASK-0176; real scheduler acceptance remains separately authorized.
- [x] Complete WP-08 real-scheduler engineering smoke via TASK-0183 job 41644 bound through TASK-0185 saga; product RunnerPort multi-engine optional residual.
- [x] Complete WP-09 current-source versioned VASP scientific gates in TASK-0177; real-compute scientific qualification remains separately authorized.
- [x] Complete WP-10 current-source claim qualification and durable release authority in TASK-0178; installed/live publication remains WP-11.
- [x] Complete WP-11 current-source installed freshness and automation heartbeat contracts in TASK-0179.
- [x] Complete residual WP-11 installed-copy sync/smoke in TASK-0180.
- [x] Complete residual WP-11 yzw-cluster read-only smoke in TASK-0181.
- [x] Complete residual VASP composition re-qualification of authorized-real PROM-T0031 evidence through WP-08/09/10 in TASK-0182.
- [x] Re-audit every numbered item against current-source, isolated real stores, installed sync, and cluster read-only evidence.
- [x] TASK-0183 fresh VASP job 41644 completed; TASK-0184 shared-production promotion denied with internal-only approval; TASK-0185 production matrix + MCP 202-tool parity + job41644 science/claim bind.

## Acceptance Record

The full remediation is not accepted until all 37 rows have direct evidence at the scope they claim. Local fixture tests cannot prove installed-runtime freshness, SSH/Slurm behavior, durable PostgreSQL/Redis authority, scientific validity, claim release, or publication readiness. Scheduler completion, parser success, and a green monitoring snapshot remain observations only. Every real side effect requires a fresh authorization record and retained execution receipt, and every scientific or claim transition requires its own versioned gate and evidence.

`TASK-0170` completes WP-04 for current repository source with `TEST-0724` and `IF-0162`. It adds no scheduler transaction guarantee and does not close WP-05 remote VASP/NEB scientific parsing, WP-06/07 durable authority, WP-08 submission admission, WP-09/10 science/claims, WP-11 installed/live parity, or the overall 37-item remediation.

`TASK-0171` completes WP-05 for current repository source with `TEST-0725`, `IF-0163`, and `INIT-0323`. It closes parser routing and observation fields only. It does not qualify convergence, magnetism, topology/path quality, physical structure equivalence, barrier/claim readiness, durable state, submission admission, installed/live parity, or the overall 37-item remediation.

`TASK-0172` completes the current-source code/contract half of WP-06 with `TEST-0726`, `IF-0164`, and `INIT-0324`. It adds monotonic evidence-bound transitions, prior/parent lineage, append-only event/projection migrations, authorized transactional writes, replay/reconstruction, active-task discovery, and non-missing typed read failures.

`TASK-0173` completes the isolated authorized real-provider half of WP-06 with `TEST-0727` and `INIT-0325`. Final v3 proves migration, append-only trigger refusal, concurrent register/version conflict, transaction rollback, fresh-client rebuild, redaction, resource bounds, and exact cleanup on loopback-only PostgreSQL 18.4. It does not promote the capability, install shared PostgreSQL operations, Redis fencing, submission admission, science, claim release, installed heartbeat migration, or the overall 37-item remediation; those remain WP-07 to WP-11.

`TASK-0174` completes the current-source half of WP-07 with `TEST-0728`, `IF-0165`, and `INIT-0326`. It adds fencing-token ordered leases, bounded snapshot history, stall thresholds, and warning fingerprint rate limits over an in-memory store.

`TASK-0175` completes the isolated authorized real-provider half of WP-07 with `TEST-0729` and `INIT-0327`. Final v1 proves Redis ping, acquire/renew, other-owner block, concurrent fencing, fresh-client history/stall, warning dedupe, namespace cleanup, and exact container cleanup on loopback-only Redis 7. Shared production Redis, scheduler, science, claims, installed/live parity, and the overall 37-item remediation remain open.

`TASK-0176` completes the current-source half of WP-08 with `TEST-0730`, `IF-0166`, and `INIT-0328`. It adds one multi-condition submission gate and an idempotent profile-bound submit saga with compensation. Real scheduler mutation, science, claims, installed/live parity, and the overall 37-item remediation remain open.

`TASK-0177` completes the current-source half of WP-09 with `TEST-0731`, `IF-0167`, and `INIT-0329`. It adds versioned magnetism/topology/path/static/system scientific gates that permanently forbid scientific success and claim release. Real-compute scientific qualification remains separately authorized.

`TASK-0178` completes the current-source half of WP-10 with `TEST-0732`, `IF-0168`, and `INIT-0330`. It adds distinct claim tiers and durable package-bound release decisions that cannot be fabricated by MCP callers. Installed/live publication remains residual WP-11.

`TASK-0179` completes the current-source half of WP-11 with `TEST-0733`, `IF-0169`, and `INIT-0331`. It adds installed-catalog freshness comparison, alias retirement states, and ledger-aligned automation heartbeat receipts. Residual live installed-copy sync, yzw-cluster smoke, and minimal real VASP acceptance remain separately authorized and are not claimed complete.

## Residual blockers (intentionally open at production ceiling)

1. Shared multi-tenant PostgreSQL/Redis **production** HA/TLS/backup/ops remain denied (TASK-0184); only exact-profile promoted_internal is approved.
2. Scientific success / external scientific publication remains false even when engineering claim_ready is reachable (TASK-0186).
3. Live Codex MCP process restart attestation is operator-session owned (catalog parity is proven offline).
4. Multi-engine product RunnerPort end-to-end beyond VASP/marker remains optional.

## TASK-0185/0186/0187 production closeout

- MCP source/installed tool parity: **202/202** tools, no schema/alias drift, key files match.
- Job **41644** durable package + claim_ready engineering path (TASK-0186); scientific_success=false.
- Product SshSlurmRunner marker job **41653** completed on idle cn4 (TASK-0187).
- Matrix: docs/execution/PRODUCTION_37_ITEM_CLOSURE_MATRIX.md.

