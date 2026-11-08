---
title: Custodian automatic recovery and protocol-drift gate
source_type: maintainer_project
status: maintainer_implementation_evidence
workflow: convergence diagnostics restart provenance input_audit response phonon
versions: custodian snapshot 312af5eb; handler behavior is release and VASP-build dependent
applicability: automated restart, error handlers, malformed or incomplete VASP runs, and recovery comparison
source_id: custodian-recovery-protocol-drift
url: https://github.com/materialsproject/custodian/blob/312af5eb4d7bc94d76b7cd731fe6b317ff6f28e0/src/custodian/vasp/handlers.py
---

Custodian handlers are not merely a retry loop. The pinned handler implementation
backs up files and can change `INCAR`, `KPOINTS`, `POSCAR`, `CONTCAR`, symmetry,
mixing, `ALGO`, `NELM`, `EDIFF`, `POTIM`, `NCORE`, `KPAR`, `LREAL`, `NBANDS`,
or the electronic smearing in response to an observed error. Some branches copy
`CONTCAR` to `POSCAR`; others alter the k-point generation or disable symmetry.
These actions may rescue a calculation but they define a new protocol.

Treat each recovery attempt as a new stage with its own input snapshot and
scientific acceptance gate. Preserve the original output, handler name and
error evidence, backup path, exact diff, restart structure identity, and the
first complete post-recovery electronic and ionic convergence record. A final
`reached required accuracy` message after a mutation does not make the
pre-mutation and post-mutation energies directly comparable.

When diagnosing a result, separate three questions: did the handler address the
reported numerical error, did the new stage converge under its new inputs, and
does the changed protocol still answer the original scientific question? The
third question is often unanswered in automatic pipelines and must remain
blocking for production comparisons until reviewed.

The handler branches are implementation evidence and reported recovery logic,
not universal prescriptions. Do not copy a particular `ALGO`, `NCORE`, `POTIM`,
or smearing change without checking the exact error, functional, magnetic state,
response method, and VASP version.

Source: custodian VASP handler implementation at the pinned commit above.

Boundary: this card supplies analysis and provenance, not execution permission.
Authorized input changes, restarts and submissions follow
[execution-authorization.md](../execution-authorization.md). Record each
attempt, preserve the original outputs and stop at the authorized recovery limit.
