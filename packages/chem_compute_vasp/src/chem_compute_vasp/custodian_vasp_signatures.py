"""Read-only VASP failure signatures adapted from Custodian's VASP handler."""

from __future__ import annotations

import re

# Curated fatal-message subset from Custodian 2026.10.21,
# ``custodian/vasp/handlers.py::VaspErrorHandler.error_msgs``. Warning-only and
# recovery-action entries are intentionally excluded; this catalog diagnoses
# output but never changes calculation files or controls a VASP process.
CUSTODIAN_VASP_ERROR_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "custodian_tet",
        re.compile(r"Tetrahedron method fails|Routine TETIRR needs special values", re.I),
    ),
    (
        "custodian_ksymm",
        re.compile(r"Fatal error detecting k-mesh|Fatal error: unable to match k-point", re.I),
    ),
    (
        "custodian_real_optlay",
        re.compile(r"REAL_OPTLAY:\s*internal error|REAL_OPT:\s*internal ERROR", re.I),
    ),
    ("custodian_rspher", re.compile(r"ERROR RSPHER", re.I)),
    ("custodian_too_few_bands", re.compile(r"TOO FEW BANDS", re.I)),
    (
        "custodian_triple_product",
        re.compile(r"ERROR:\s*the triple product of the basis vectors", re.I),
    ),
    ("custodian_pricel", re.compile(r"internal error in subroutine PRICEL", re.I)),
    (
        "custodian_zpotrf",
        re.compile(r"LAPACK:\s*Routine ZPOTRF failed|Routine ZPOTRF ZTRTRI", re.I),
    ),
    (
        "custodian_zbrent_internal",
        re.compile(r"ZBRENT:\s*fatal internal in", re.I),
    ),
    (
        "custodian_pssyevx",
        re.compile(r"ERROR in subspace rotation P[SD]SYEVX", re.I),
    ),
    (
        "custodian_eddiag",
        re.compile(
            r"ERROR EDDIAG:\s*Call to routine ZHEEV failed|"
            r"ERROR in EDDIAG:\s*call to ZHEEV/ZHEEVX/DSYEV/DSYEVX failed",
            re.I,
        ),
    ),
    (
        "custodian_grad_not_orthogonal",
        re.compile(r"EDWAV:\s*internal error, the gradient is not orthogonal", re.I),
    ),
    (
        "custodian_spherical_bessel_nonconvergence",
        re.compile(r"ERROR:\s*SBESSELITER\s*:\s*nicht konvergent", re.I),
    ),
    (
        "custodian_set_core_wf",
        re.compile(r"internal error in SET_CORE_WF", re.I),
    ),
    (
        "custodian_input_read_error",
        re.compile(r"Error reading item|Error code was IERR=\s*5", re.I),
    ),
    (
        "custodian_hnform",
        re.compile(r"HNFORM:\s*k-point generating", re.I),
    ),
    (
        "custodian_spin_polarized_harris",
        re.compile(r"Spin polarized Harris functional dynamics is a good joke", re.I),
    ),
)
