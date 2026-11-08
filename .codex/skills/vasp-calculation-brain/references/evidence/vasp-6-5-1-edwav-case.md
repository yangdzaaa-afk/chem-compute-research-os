---
title: VASP 6.5.1 DFT+U EDWAV orthogonality case
source_type: community_case
status: version_specific_developer_confirmed_issue
workflow: convergence diagnostics spin_u_soc relax_static
versions: VASP 6.5.1 issue; developer states first-iteration fix is planned for next release
applicability: recurrent rot.F EDWAV gradient-not-orthogonal error in large magnetic DFT+U cells
source_id: vasp-forum-edwav-20734
url: https://vasp.at/forum/viewtopic.php?t=20734
---

A VASP 6.5.1 forum report describes intermittent `rot.F`/`EDWAV` gradient-not-orthogonal failures during large magnetic DFT+U supercell relaxations, sometimes accompanied by a last-SCF electron count differing slightly from `NELECT`. The developer confirmed the EDWAV failure as a recurring issue, added it to Known Issues 111, and stated that a first-iteration orthonormalization fix had been merged for the next VASP release. The developer also cautioned that bypassing the crash can conceal a separate problem such as bad atomic positions or later convergence failure.

Treat this as an exact-build-specific defect. Confirm VASP version and Known Issues status, preserve the failing inputs and output, inspect geometry and electronic convergence, and ask the licensed VASP support channel about the fixed release or vendor patch. Do not copy or distribute the forum source patch in this skill, and do not present restarting, changing `ALGO`, or modifying `NCORE` as a verified general fix for this particular report.

The user later reported a patched build passing 8 previously failing relaxations over 404 ionic steps with matching outcomes, but that is one controlled campaign and does not prove every EDWAV report shares the same cause.

Source: https://vasp.at/forum/viewtopic.php?t=20734 ; https://vasp.at/wiki/Known_issues#KnownIssue111

Boundary: diagnostic and evidence checklist only; no source patch, binary, or execution is included.
