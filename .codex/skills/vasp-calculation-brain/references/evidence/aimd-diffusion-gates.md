---
title: AIMD self diffusion MSD statistics and finite size scope
source_type: maintainer_project
status: conditional
workflow: aimd transport
url: https://github.com/materialsvirtuallab/pymatgen-analysis-diffusion/blob/master/src/pymatgen/analysis/diffusion/analyzer.py
source_id: aimd-diffusion-gates
applicability: equilibrium self diffusion from atomic trajectories
---

## Minimum evidence

Require continuous atom identities, species, timestep and saved-frame interval,
trajectory segments/restarts, periodic lattice history, temperature/ensemble,
equilibration exclusion, and unwrapped displacements. Wrapped coordinates
cannot directly provide long-time MSD. If displacements between saved frames
cannot be unambiguously unwrapped, request denser saved data or image counters.
For variable cells specify the displacement convention and distinguish box
deformation from particle motion.

Use MSD(tau)=<|r_i(t+tau)-r_i(t)|^2> over documented particles and time origins.
In isotropic equilibrium d-dimensional diffusion, D is the long-time slope
divided by 2d; report units. In anisotropic systems retain the displacement
covariance tensor and D_ab=(1/2)d<Delta r_a Delta r_b>/dt. Self diffusion and
collective/charge diffusion are different observables; conductivity requires
the appropriate correlation assumptions.

Verify a diffusive fitting interval after ballistic/caged transients, inspect
MSD and interval sensitivity, and give uncertainty using independent replicas
or blocks longer than the relevant correlation time. Overlapping time origins
are correlated; a small least-squares regression error is not automatically a
statistical confidence interval. A short trajectory with no hopping cannot
establish a precise zero diffusivity or an Arrhenius activation energy.

Declare drift removal. Framework drift subtraction can be appropriate for a
solid with a stationary framework; liquid lithium has no such framework.
Report whole-system center-of-mass constraints and their implications instead
of subtracting the tagged species' motion without justification.

## Finite-size boundary

MD hydrodynamic size effects are not charged-defect FNV/eFNV corrections.
Do not apply a numeric hydrodynamic correction from temperature and box size
alone. Require the correction's derivation, viscosity, cell geometry, boundary
conditions and applicability to the phase/dynamics; otherwise compare multiple
sizes and report remaining size uncertainty. No universal correction for slab,
confined, anisotropic or solid-state transport is assumed here.

## Sources and confidence

Maintainer analyzer source retrieved 2026-10-16; inspected MSD fitting, drift,
standard deviation and time-origin documentation. URL above is a moving branch,
so its content hash belongs in the source manifest. The statistical acceptance
requirements and finite-size exclusions are conservative scientific review
criteria, not a claim that the upstream implementation enforces every gate.
