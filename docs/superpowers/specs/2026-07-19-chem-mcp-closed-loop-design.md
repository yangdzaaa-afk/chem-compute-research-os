# Chem MCP Closed-Loop Remediation Design

## Design

TASK-0156 closes local MCP security gaps without changing scientific methods or invoking remote infrastructure. Remote reads are confined to the configured project root and rechecked with `readlink -f` on the remote host. Sensitive VASP artifacts (`POTCAR`, `WAVECAR`, `CHGCAR`, `AECCAR*`, `LOCPOT`) remain metadata-only; POTCAR exposes only selected header metadata.

Mutating VASP, Gaussian, and remote paths require a file-backed authorization ticket. Inline tokens are rejected. Ticket admission retains target, command, path, resource, artifact, expiry, and stop-condition checks. Slurm full-node admission accepts only `idle` with the exact A/I/O/T tuple `0/CPUS/0/CPUS`.

## Execution Checklist

- [x] TASK-0156: enforce remote-root and sensitive-content read policy.
- [x] TASK-0157: keep snapshot decoding from materializing sensitive bytes.
- [x] TASK-0158: expose safe POTCAR metadata only.
- [x] TASK-0159: reject inline authorization on mutating MCP domains.
- [x] TASK-0160: validate file-ticket command, target, path, resource, and stop-condition scope.
- [x] TASK-0161: require exact Slurm A/I/O/T full-idle semantics.
- [ ] TASK-0162: obtain separately authorized remote-read validation.
- [ ] TASK-0163: obtain separately authorized scheduler-write validation.
- [ ] TASK-0164: validate real VASP artifact collection under a fresh ticket.
- [ ] TASK-0165: validate real Gaussian submission under a fresh ticket.
- [ ] TASK-0166: review durable evidence and rollback behavior.
- [ ] TASK-0167: make an independent capability-promotion decision.

## Acceptance Record

TASK-0156 is a local current-source security/public-behavior slice. Acceptance is limited to focused fixture regressions, touched Ruff checks, repository contract verification, and diff hygiene. It performs no SSH, Slurm command, remote write, real calculation, scientific qualification, claim release, or capability promotion.
