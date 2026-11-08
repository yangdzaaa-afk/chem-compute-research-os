---
title: VASP 2026 Known Issues: electron-phonon and transport
source_type: official_guideline
status: version_specific_official_issue_digest
workflow: electron_phonon transport phonon magnetism
versions: VASP 6.x; exact issue ranges listed below
applicability: ELPH self-energy, ELPH transport, magnetic matrix elements, MPI communication and interpolation
source_id: vasp-known-issues-2026-electron-phonon
url: https://vasp.at/wiki/Known_issues
---

## Evidence and gates

- **KnownIssue110 (Issue 110) (open, first noticed 6.2.0):** phonon interpolation from elongated or low-symmetry supercells can miss equally short atom-pair vectors away from commensurate q points. Cubic and hexagonal n×n×n supercells are explicitly outside the reported failure.
- **KnownIssue109 (Issue 109) (open, first noticed 6.5.0):** `ELPH_SELFEN_FAN=True` is wrong for `ISPIN=2` systems with moment-reversing symmetry, including many antiferromagnets. The listed workaround is `ISYM=0`, subject to exact-build validation.
- **KnownIssue104 (Issue 104) (open, first noticed 6.5.0):** restrictive `ELPH_SELFEN_BAND_START/STOP` (and `_KP` variants) can cause an out-of-bounds crash when relevant bands lie outside the selected range.
- **KnownIssue68 (Issue 68) (open, first noticed 6.5.0):** `ELPH_WF_COMM_OPT=0` with many k points can overflow `MPI_TAG_UB`; the page lists `ELPH_WF_COMM_OPT=1` and, if needed, `ELPH_WF_REDISTRIBUTE=.FALSE.` as alternatives.
- **KnownIssue56 (Issue 56) (fixed in 6.6.0):** `ELPH_TRANSPORT_DRIVER=1` reported wrong mobilities in older releases.
- **KnownIssue54 (Issue 54) (fixed in 6.6.0):** magnetic `ISPIN=2` electron-phonon matrix elements used only one spin component in older releases.

## Required evidence

Record the VASP version, magnetic symmetry/`ISYM`, ELPH band-window tags, `ELPH_WF_COMM_OPT`, `ELPH_WF_REDISTRIBUTE`, k/q meshes, MPI tag limit, transport driver, and whether interpolation is used outside commensurate q points. Keep a direct finite-displacement or alternate-mesh check for any quantity affected by interpolation or transport.

## Boundary

Do not treat `ISYM=0` or communication-tag changes as general fixes. They are issue-specific workarounds whose cost and physical symmetry implications must be reported.

Source: https://vasp.at/wiki/Known_issues
