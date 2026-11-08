---
title: Density difference reference integrity and electrode ensemble boundary
source_type: inferred
source_id: density-difference-and-electrode-ensemble
status: conditional
workflow: output_assessment bader_charge solvation surface_adsorption
retrieved_at: 2026-10-18
url: https://www.vasp.at/wiki/index.php/CHGCAR
applicability: charge redistribution plots, charged adsorption and constant-potential claims
---

# 差分电荷密度与电极系综

## Density difference / 差分电荷密度

The official forum administrator requires identical cell and FFT grid for pointwise subtraction. Also bind grid origin, atom mapping, density channel/type and normalization. For interaction-induced Δn=n_AB−n_A−n_B, retain fragment coordinates from the combined geometry when that is the defined reference. Independently relaxed fragments define a different question and mix deformation into the difference; this is a derived method check, not a ban on other explicit conventions.

Declare electron count/spin for each fragment. The integrated difference should match the declared electron-count difference, usually zero for a neutral charge-conserving decomposition. A mismatch triggers diagnosis, not arbitrary renormalization. Remeshing/interpolation must be explicit and validated. Do not subtract magnetization as total charge or treat augmentation data as a regular grid block.

CHGCAR raw values have documented normalization: apply its NELECT sum-rule and the reader's units, avoiding double volume division. Distinguish CHG visualization data from CHGCAR restart information. A signed isosurface alone does not quantify charge transfer or prove oxidation state; declare sign convention and use an appropriate partition/integral for such claims.

Sources: https://vasp.at/forum/viewtopic.php?t=586 (administrator, 2005; grid requirement checked against current file documentation); https://www.vasp.at/wiki/index.php/CHGCAR .

## Charged slabs / 带电表面

Official electrostatic guidance warns that net-charged slab total energies do not converge merely by increasing vacuum. Holding vacuum fixed may make some relative energies useful but does not establish a constant-potential adsorption model. Review compensating charge/boundaries, geometry and energy reference, not just NELECT/LDIPOL.

IDIPOL energy correction differs from LDIPOL potential/force treatment; cell geometry and correction direction matter. Formal species oxidation states do not by themselves specify net periodic-cell charge.

Sources: https://www.vasp.at/wiki/index.php/Electrostatic_corrections ; https://www.vasp.at/forum/viewtopic.php?t=20026 (scoped discussion, not validation of the questioner's binding energies).

## Constant charge versus constant potential / 恒电荷与恒电位

UT Austin's CP-VASP project describes a specialized patch that adjusts electron number toward target electrode potential with a compensating electrolyte model. Stock VASP plus fixed NELECT does not demonstrate that ensemble. A CHE potential correction does not establish self-consistent constant-potential interface sampling.

Require exact implementation/build, supported solvent/electrolyte model, potential/reference convention, electron-number control, appropriate thermodynamic potential and returned convergence evidence. Equal NELECT across adsorbates need not mean equal electrode potential. Compare charge/potential ensembles only within an explicit conversion or model; do not invent a correction from an isolated work function.

Source: https://sites.utexas.edu/yuanyue-liu/codes/cp-vasp/ (maintainer-project evidence; not a universal prescription). Restricted patch access is not needed for this card; no patch or licensed VASP source is redistributed.
