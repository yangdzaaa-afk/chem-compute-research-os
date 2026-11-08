---
title: ShakeNBreak charge-state and rattling boundary
source_type: maintainer_project
source_id: shakenbreak-charge-state-rattle
status: conditional
workflow: defect structure_search convergence
versions: ShakeNBreak and VASP version/build scoped
retrieved_at: 2026-10-25
url: https://shakenbreak.readthedocs.io/en/latest/Tips.html
applicability: defect charge states, bond distortions, rattled starts, strongly correlated or magnetic hosts
---

The ShakeNBreak guidance links the number of trial bond distortions to the excess valence-electron count at the defect site. A fully ionised charge state can therefore generate only `Rattled` and `Unperturbed` trials because no chemically motivated bond distortion is selected; that is a workflow rule for the named structure-search method, not evidence that the charge state is physically trivial.

The same guidance reports that large rattling amplitudes can make hard, ionic, strongly correlated or magnetic materials produce uniformly high-energy trials. It suggests reducing the rattle scale only after confirming that the charge state and inputs are reasonable. If every distortion is high in energy, inspect charge-state plausibility and the potential-energy surface before pruning all candidates. A run that is ignored by `snb-run` because of positive energy or an error is an operational filter, not a proof that the structure is unphysical.

For a defensible defect search, record the host, charge state, local bonding motif, distortion/rattle parameters, final structures, energies, forces, magnetic state and exact VASP/ShakeNBreak versions. Compare starts under matched electronic settings and retain the reasons for any pruning.

Source: https://shakenbreak.readthedocs.io/en/latest/Tips.html ; https://doped.readthedocs.io/en/latest/Tips.html

Boundary: the reported percentages and energy heuristics are method and system dependent. Do not make a single rattle amplitude, charge-state range or pruning threshold a universal VASP rule.
