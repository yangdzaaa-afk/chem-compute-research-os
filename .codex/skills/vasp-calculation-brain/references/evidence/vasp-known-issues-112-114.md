---
title: VASP Known Issues 112-114: cRPA, metallic low-scaling GW/RPA, and GPU/OpenMP linear response
source_type: official_guideline
status: version_specific_official_issue_digest
workflow: response gw rpa crpa phonon dielectric gpu
versions: Issue 112 first noticed 6.1.0; Issue 113 first noticed 6.1.0; Issue 114 first noticed 6.2.0; fixes are not listed in the checked revision
applicability: exact executable flavor, hardware backend, spin treatment, MPI rank count and OpenMP thread count
source_id: vasp-known-issues-112-114
url: https://www.vasp.at/wiki/Known_issues?oldid=38249
license: official upstream terms unverified
upstream_revision: 38249
retrieved_at: 2026-10-24
---

## Evidence and version gates

- **KnownIssue112 (Issue 112; first noticed 6.1.0; open in revision 38249):** constrained-RPA with `ALGO=CRPA`, `CRPAR`, or `2E4W` can produce incorrect screened `U`/`J` values or a segmentation fault when run with the Gamma-only executable. The standard and noncollinear executables are not affected by the listed issue. The official workaround is to run the cRPA step with the standard executable. Confirm the exact executable flavor and preserve the response files before accepting parameters.
- **KnownIssue113 (Issue 113; first noticed 6.1.0; open in revision 38249):** low-scaling metallic GW/RPA (`ALGO=G0W0R`, `ACFDTR`, or `RPAR`) can have an incorrect long-wavelength head of the polarizability, producing wrong quasiparticle and correlation energies. At zero temperature, the error can depend on MPI rank count; with `LFINITE_TEMPERATURE`, the Drude term was not added. Insulators and constrained-RPA algorithms are explicitly outside this issue. The page lists no workaround. Do not transfer this finding to ordinary GW or insulating systems without checking scope.
- **KnownIssue114 (Issue 114; first noticed 6.2.0; open in revision 38249):** noncollinear GPU linear-response calculations (`LEPSILON`, `IBRION=7`, or `IBRION=8`) can be wrong because a race condition loses part of the first-order spinor potential. `LEPSILON` on CPUs with multiple OpenMP threads is also affected. The listed workaround is CPU execution with `OMP_NUM_THREADS=1`. Broken symmetry and unconverged response are warning signs, not a complete test for correctness.

## Required returned evidence

Return exact VASP release and executable flavor (Gamma, standard, or noncollinear), CPU/GPU backend, MPI ranks, OpenMP threads, spin/noncollinear settings, requested response algorithm, and the affected output/observable. For issue 113, establish whether the material is metallic and whether low-scaling GW/RPA is used. For issue 112, distinguish the cRPA executable from other stages. A workaround only addresses the stated affected path; it does not validate convergence or the physical model.

This snapshot records the official Known Issues page at revision `38249`, checked 2026-10-24. It is a local digest and can become stale. Use `scripts/audit_version_sources.py --check-online` during maintenance, and independently check the current official page for a version-sensitive recommendation. An exact local VASP build remains necessary.
