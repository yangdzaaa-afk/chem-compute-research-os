---
title: Work-function and slab reference audit
source_type: official_guideline
status: official_guideline
workflow: surface adsorption response
versions: VASP 6.x; verify exact build
applicability: reduced-dimensionality slabs with a charge-density-free vacuum region
source_id: vasp-workfunction
url: https://vasp.at/wiki/Computing_the_Workfunction
---

The VASP work-function guide defines the observable as the vacuum potential minus the Fermi energy and explicitly limits it to surfaces or other reduced-dimensionality systems with a charge-density-free region. Treat it as a surface property, not a bulk property. For an asymmetric slab or a slab with a net dipole, inspect the potential profile and use the dipole correction with the surface-normal `IDIPOL`; the vacuum plateau must be identified on the actual side being reported.

Before comparing work functions or adsorption-induced shifts, keep slab termination, number of layers, frozen-layer protocol, vacuum thickness, lateral cell, k mesh, smearing, functional/dispersion, charge, and reference potential consistent. A single vacuum thickness is not evidence of convergence. Record both vacuum-side values when the two terminations are inequivalent and report which one enters the quoted work function.

Use `LVHAR`/`LVACPOTAV` according to the current official guidance when extracting the vacuum level. Do not infer a meaningful work function from a bulk calculation, from a sloping vacuum potential without diagnosing the dipole setup, or from an unverified Fermi-level reference in a finite-gap system.

Source: https://vasp.at/wiki/Computing_the_Workfunction ; https://vasp.at/wiki/Electrostatic_corrections

Boundary: method guidance only; no slab generation, VASP execution, or LOCPOT parser is supplied here.
