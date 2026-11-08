---
title: Blue Moon estimator, slow growth and activation reference
source_id: blue-moon-estimator-and-barrier
source_type: official_plus_inferred
status: conditional
workflow: advanced_md free_energy
url: https://vasp.at/wiki/Blue_moon_ensemble_calculations
applicability: constrained reaction coordinates, REPORT b_m records and dynamic barriers
---

# Blue Moon：约束力、自由能梯度和速率参考

Reviewed 2026-10-18 against the official [theory](https://vasp.at/wiki/Blue_moon_ensemble), [REPORT interpretation](https://vasp.at/wiki/Blue_moon_ensemble_calculations), [LBLUEOUT tag](https://vasp.at/wiki/LBLUEOUT), and [dynamic transition-state tutorial, exercises 11–12](https://vasp.at/tutorials/latest/transition_states/part3/). The theory includes a mass metric tensor Z and its derivative correction. A raw Lagrange multiplier is not generally the free-energy gradient. Establish whether metric and derivative terms simplify for the actual coordinate; never assume every distance combination has a constant metric.

With LBLUEOUT enabled, each b_m record has four numerical terms: lambda, w=|Z|^(-1/2), GkT, and n=w*(lambda+GkT). At fixed coordinate, the estimator is mean(n)/mean(w), a ratio of averages. It is generally neither mean(lambda) nor mean(n/w). Check actual format, coordinate identity, units and sign against that build's documentation. Multiple constraints produce one record per coordinate per step: do not concatenate all b_m records into a scalar estimator. Match the same MD frames and preserve the joint constraints. The official one-constraint extraction example cannot simply be applied to a multi-constraint stream. `LBLUEOUT` requires a VASP executable compiled with `-Dtbdyn`; first verify that the actual build supports it, then check whether the expected `>Blue_moon` records appear in `REPORT`. A tag in `INCAR` alone does not establish that output was produced.

Derived analysis gates: discard documented equilibration; estimate uncertainty for the ratio using time blocks of paired numerator/denominator data, preserving their covariance. Inspect time drift and independent initial configurations. Integrate equilibrium gradients over declared coordinate values with a sign convention, quadrature refinement and sampling uncertainty; a dense grid does not repair non-equilibrated windows. Do not append a generic Jacobian/Fixman correction on top of a metric-corrected estimator without deriving the target measure: this risks double counting.

The dynamic tutorial uses INCREM slow growth to inspect coordinate suitability and forward/reverse behavior, then separate fixed-coordinate production simulations for gradients. Derived acceptance rule: a single finite-speed pulling trajectory gives protocol-dependent work; observing a crossing or a smooth smoothed curve does not establish an equilibrium free-energy barrier. Check pulling-speed sensitivity, hysteresis, orthogonal relaxation and fixed-window estimates. Agreement of forward/reverse scans is useful evidence, not proof that every hidden process equilibrated.

The tutorial's activation free energy includes a reactant probability-density and coordinate-velocity factor in addition to integrated reversible work (equation 11.1). A PMF maximum minus its minimum is not automatically the Eyring activation free energy. Declare reactant basin normalization, dividing surface, coordinate measure, ensemble, rate units and any transmission/recrossing assumption before estimating rates; do not transplant the tutorial's numerical factor or its zeolite coordinate into another reaction.

Minimum evidence: exact ICONST and atom mapping; coordinate units/sign; joint constraints; versioned REPORT column mapping; paired production numerator/denominator series; equilibration/block analysis; gradient grid and integration errors; slow-growth speed/reversibility when used; reactant normalization and rate convention when claiming a kinetic rate. This card supplies scientific guidance; execution permission follows [execution-authorization.md](../execution-authorization.md).
