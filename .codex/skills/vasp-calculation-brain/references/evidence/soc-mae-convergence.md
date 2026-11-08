---
title: SOC and magnetocrystalline-anisotropy convergence
source_type: official_guideline
status: official_guideline
workflow: magnetism spin_u_soc response
versions: VASP 5.x/6.x; check exact SOC behavior in the installed build
applicability: magnetic anisotropy and spin-orientation energy differences
source_id: vasp-soc-mae
url: https://vasp.at/wiki/Determining_the_Magnetic_Anisotropy
---

The official SOC/MAE route is a two-stage comparison: obtain an accurate collinear ground state, then evaluate several spin orientations with `LSORBIT` using the noncollinear executable and a fixed charge density when the non-self-consistent route is appropriate. The guide calls for `PREC=Accurate` and `LREAL=.FALSE.` in the reference calculation and notes that the band count must be doubled for the SOC step.

MAE can be only micro-eV per atom, so ordinary total-energy or force convergence is insufficient. Converge k points, cutoff, smearing, charge-density quality, spin orientation, and the energy-difference observable itself. Keep structure, PAW family, functional, U/J, symmetry choices, and magnetic initialization matched across orientations. Report the energy zero and the `SAXIS` directions explicitly.

Treat a single orientation pair as a screening result until symmetry-equivalent and chemically plausible directions are checked. A change in the lowest orientation after tightening the numerical settings is a convergence failure, not a physical spin reorientation.

Source: https://vasp.at/wiki/Determining_the_Magnetic_Anisotropy ; https://vasp.at/wiki/Including_the_Spin-Orbit_Coupling ; https://vasp.at/wiki/LSORBIT

Boundary: this card does not select magnetic order or distribute/run `vasp_ncl`.
