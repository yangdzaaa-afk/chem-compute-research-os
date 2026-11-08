---
title: Umbrella overlap, hidden slow modes and population free energies
source_id: umbrella-overlap-and-cv-validation
source_type: maintainer_project_plus_inferred
status: conditional
workflow: advanced_md free_energy
url: https://www.plumed.org/doc-v2.9/user-doc/html/masterclass-21-3.html
applicability: umbrella sampling, WHAM and coordinate selection; statistical principles only
---

# 伞形采样：重叠、隐藏慢变量与态自由能

Reviewed 2026-10-24: [PLUMED statistical-errors masterclass](https://www.plumed.org/doc-v2.9/user-doc/html/masterclass-21-2.html) explains block averaging, correlated observations and weighted-data uncertainty; [umbrella masterclass, exercises 4–5](https://www.plumed.org/doc-v2.9/user-doc/html/masterclass-21-3.html) reconstructs profiles from overlapping windows and calculates state populations with weighted data and block bootstrap; [metadynamics masterclass, exercise 5](https://www.plumed.org/doc-v2.9/user-doc/html/masterclass-21-4.html) tests CV quality against known slow transitions. Transfer the statistical principles, not PLUMED or GROMACS commands, peptide parameters, units or a requirement to install PLUMED.

Derived audit: bind each window's coordinate definition, bias center, force constant, temperature and production frames to its bias function. WHAM/MBAR-style reconstruction requires consistent reduced potentials and normalizations, not just concatenating histograms or averaging their free energies. Check connected overlap across the relevant region after equilibration. A disconnected group of windows leaves its relative offset unsupported; an arbitrary stitch or additional plot smoothing supplies no missing information. Connected projected CV histograms are necessary diagnostics, not a guarantee of mixing in all other coordinates.

Inspect orthogonal slow variables relevant to the chemistry: solvent coordination, proton identity, adsorption site, spin/chemical state, surface reconstruction. Start selected windows from different basins or both pulling directions and compare conditional distributions and mean forces; metastability at the same CV value can hide behind apparently good one-dimensional overlap. Periodic CVs need consistent wrapping and boundary-connected windows. Inspect atomic identity and periodic images for reactive coordinates rather than assuming an atom-index distance tracks a transferred proton.

The tutorial defines state free-energy differences as -kBT log(P_B/P_A), using integrated basin populations. This differs from subtracting the minimum heights of a probability-density PMF. Derived coordinate audit: for monotonic y=f(x), p_y(y)=p_x(x)/|f'(x)| and F_y(y)=F_x(x)+kBT log|f'(x)| up to a constant. PMF shape and apparent heights depend on coordinate measure; correctly integrated physical basin probabilities do not. State a radial/volume, angular or other Jacobian convention before comparing profiles or adding corrections.

Block correlated frames within windows and recompute weights/offsets in resampling; an independent-frame bootstrap can underestimate uncertainty. Probe block-length dependence with enough remaining blocks, independent initializations, grid/bin sensitivity, discarded transient sensitivity and effective weight concentration. Small statistical error within an unvisited basin is not a bound on systematic missing-state error. No universal overlap percentage or ps duration certifies every system.

Minimum evidence: all window biases and units; equilibrated coordinate and orthogonal-state time series; overlap connectivity and weight provenance; basin definitions/measure; block and repeat uncertainty; window/grid sensitivity; unresolved hidden-state sampling. These are requests to the external calculation tool, not scheduler instructions.
