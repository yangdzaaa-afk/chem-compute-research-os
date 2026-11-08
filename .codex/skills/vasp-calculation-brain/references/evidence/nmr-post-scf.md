---
title: Reviewed VASP NMR chemical-shielding and EFG prerequisites
source_type: official
status: official_guideline
workflow: nmr response soc
versions: verify exact VASP version and PAW/NMR support
applicability: chemical shielding, induced currents, electric-field gradients, SOC shifts
url: https://vasp.at/wiki/Calculating_the_chemical_shieldings
---

Chemical shielding is a post-SCF response calculation. The official guidance requires a well-converged SCF reference and warns that this orbital-response treatment assumes an insulator: metallic smearing can produce meaningless chemical shifts. Record the PAW data, functional, magnetic/SOC treatment, k mesh, cutoff, smearing, and structural geometry used for that reference state.

Choose the response route deliberately: `LCHIMAG` enables magnetic-response shieldings and `LNMRCAR` requests the NMR output described in its version-specific documentation. Check `LSOSHIFT` separately before requesting a spin-orbit contribution. An electric-field-gradient calculation is a separate observable and tag route; the shielding recipe does not establish its prerequisites. Test k-point density, cutoff, SCF tolerance and response settings with the requested tensor as the target quantity.

Report the reference convention and tensor orientation, and distinguish a calculated shielding from an experimentally referenced chemical shift. Do not infer an oxidation state or chemical shift directly from one unvalidated tensor.

Before comparing with experiment, require the reference compound/nucleus,
reference measurement conditions, isotropic/tensor convention, and calibration
procedure (including fitted slope/intercept, calibration set and uncertainty if
used). State whether susceptibility/macroscopic sample-shape corrections are
applicable and already included. Avoid silently treating absolute shielding as
chemical shift or assuming a universal reference offset across functionals,
PAW datasets, chemical classes or magnetic states. These are review gates;
specialized metallic/paramagnetic response needs its own primary method.

Source: https://vasp.at/wiki/Calculating_the_chemical_shieldings ; https://vasp.at/wiki/LCHIMAG ; https://vasp.at/wiki/LSOSHIFT
