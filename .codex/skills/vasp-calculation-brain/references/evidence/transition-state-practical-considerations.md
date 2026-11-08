---
title: Reviewed VASP transition-state practical considerations
source_type: official
status: official_guideline
workflow: neb dimer
versions: verify exact VASP version and method implementation
applicability: NEB, CI-NEB, dimer, IRC and saddle validation
url: https://vasp.at/wiki/Practical_considerations_for_transition_state_finding_calculations
---

The official transition-state guidance identifies several path failures that are easy to misinterpret. Intermediate NEB images lower than both endpoints can indicate that the endpoints are not the intended minima; relax the lower-energy structures and restart if the scientific question requires one elementary step. A floppy or oscillating band can reflect weak springs, insufficient force accuracy, or an unsuitable interpolation. A nonconvergent or chemically wrong path can result from atom-order mismatch or a poor initial interpolation.

Accept a saddle only with evidence beyond a maximum image energy: verify endpoint stability, path continuity, force convergence, and one negative mode when a Hessian/frequency check is appropriate. For IRC, use tighter transition-state forces and retain the direction/step settings. Record atom mapping, interpolation, image count, `SPRING`, `EDIFF`, `EDIFFG`, and exact method/build provenance.

Source: https://vasp.at/wiki/Practical_considerations_for_transition_state_finding_calculations
