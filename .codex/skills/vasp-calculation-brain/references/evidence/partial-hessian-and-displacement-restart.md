---
title: Partial Hessian active degrees of freedom and finite-displacement restart
source_id: partial-hessian-and-displacement-restart
source_type: official_plus_maintainer_forum
status: conditional
workflow: phonon free_energy
url: https://vasp.at/wiki/Phonons_from_finite_differences
applicability: adsorbate-only frequencies, frozen substrates, Cartesian masks and checkpoint completeness
---

# 局部频率、部分 Hessian 与位移续算

Reviewed 2026-10-18: official finite-differences page (oldid=36045), IBRION page, and moderator replies in [forum topic 20595](https://vasp.at/forum/viewtopic.php?t=20595). The forum's user question is not implementation evidence; the moderator's dated replies are.

## Active subspace is part of the model

The finite-differences documentation supports Selective Dynamics for IBRION=5 and explicitly says the mask selects Cartesian Hessian components, unlike the ionic-relaxation convention. IBRION=6 reconstructs symmetry-equivalent displacements; do not assume a relaxation mask also limits that calculation. The general IBRION page recommends 6 over deprecated 5, but that general recommendation does not resolve a partial-Hessian capability requirement. Verify actual release support and displacement output before switching methods.

Derived acceptance guidance: record active atom IDs and Cartesian directions, frozen environment, atom mapping and whether the task asks for a full-system or local spectrum. A partial Hessian describes a restricted environment response; it cannot establish full-slab dynamical stability. Inspect the calculated block and mode provenance: padded/frozen zero components are not additional physical modes. Do not require an unqualified 3N spectrum or delete the lowest three/six modes as free translations/rotations for a surface-bound restricted subsystem. Conversely, missing modes in a full-system calculation remain a completeness issue. Use [imaginary-phonon-diagnosis.md](imaginary-phonon-diagnosis.md) for mode interpretation.

For adsorption/activation thermochemistry, keep a consistent local-subspace approximation across compared states, or explicitly quantify changes. Expand the active region to test substrate coupling and the sensitivity of the correction; cancellation of all frozen-substrate contributions is an assumption, not an output fact. A fixed-environment stationary point does not certify stationarity in omitted directions.

## Electronic restart is not displacement checkpoint restart

Use [role-map and displacement evidence](role-mapping-and-displacement-evidence.md) to distinguish count screens from expected/observed atom-direction-sign-amplitude coverage. A normal end, 3N_active modes and enough SCF cycles do not alone exclude duplicated or missing displacements. The optional manifest checker reports those declared ledger gaps without claiming to reconstruct the physical Hessian.

Moderator replies dated 2026-03-13 and 2026-07-30 distinguish finite-difference checkpoint support in IBRION=6 from unsupported IBRION=5 checkpointing in VASP 6.6/6.6.1. The July reply explicitly says 6.6.1 was a bug-fix release and did not add this feature; a planned next release is not proof it shipped. Older 2022 posts saying neither method supports restart must not override these version-scoped statements. For later builds check current release evidence.

WAVECAR/CHGCAR reuse may initialize electronic states; it does not by itself record which displaced force jobs are complete. A genuine finite-difference restart must preserve the reference geometry and ordered displacement/force mapping. For independently generated external displacements, require a ledger with atom/direction/sign/amplitude, reference hash, effective settings and converged force snapshots before assembling force constants. Such a workflow is a separate method to validate, not an officially verified workaround inferred from the forum. The external executor owns job splitting and scheduling.

Minimum evidence: exact build, IBRION, active-mask coordinate convention, displacement list, force/SCF completion per displacement, reference mapping, checkpoint provenance, local/full interpretation and active-region sensitivity. No universal displacement size or runtime workaround is prescribed.
