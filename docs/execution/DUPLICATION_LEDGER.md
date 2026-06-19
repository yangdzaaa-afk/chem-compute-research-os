# Duplication Ledger

Record any detected or intentionally removed duplication here.

| Entry ID | Date | Area | Duplicate found | Canonical owner | Action | Status |
|---|---|---|---|---|---|---|
| DUP-0001 | 2026-06-19 | architecture | Old systems duplicated CAS/artifact/provenance/remote/validator frameworks | chem_compute_core | Greenfield architecture forbids duplicate implementations | accepted |
| DUP-0002 | 2026-06-20 | core-contracts | Future engine-local task, method profile, system, workflow, artifact role, run status, provenance, or CLI models would duplicate shared foundation contracts | chem_compute_core for contracts; chem_compute_cli for public CLI | Added core foundation contracts and repository verifier checks before deep engine implementation | accepted |
| DUP-0003 | 2026-06-20 | science-governance | Future package-local evidence level, claim release, reference state, repair attempt, rollback, validation level, or capability promotion models would duplicate shared governance contracts | chem_compute_core | Added governance contracts, schemas, registries, and verifier checks before implementation packages emit evidence or claims | accepted |
| DUP-0004 | 2026-06-20 | engine-plugin | Legacy VASP automation exposed old artifact store, scheduler, remote runtime, workflow, state-machine, and CLI surfaces around VASP plugin behavior | chem_compute_core for artifact/runner/workflow contracts; chem_compute_cli for public commands; chem_compute_vasp only for engine-specific behavior | Rejected legacy infrastructure and implemented a narrow no-real-compute VASP skeleton on existing core contracts | accepted |
| DUP-0005 | 2026-06-20 | runner | Legacy VASP/MD/Gaussian/ML repositories contain multiple SSH, SLURM, remote runtime, scheduler, readiness, and authorization frameworks | chem_compute_core for runner/authorization/provenance contracts; chem_compute_ops for future runner profile administration | Rejected legacy runner frameworks and added only a core local no-op runner contract flow with no external execution | accepted |
