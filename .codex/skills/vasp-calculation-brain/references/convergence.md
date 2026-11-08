# Convergence design

For a nonmonotonic maximum force or stalled relaxation, use [ionic force history diagnosis](evidence/ionic-force-history-diagnosis.md) before interpreting a single snapshot or changing accuracy. Separate trial/corrector stages, maximum-force atom changes, electronic noise and actual chemical transformation; generic parameter-convergence recipes are not the first diagnostic answer.

Convergence is a statement about a declared target quantity and tolerance. It is not a universal number and it is not interchangeable between total energy, forces, stresses, frequencies, barriers, and response functions.

## Design

1. Name the target quantity and the comparison (for example, energy difference between structures, maximum force, stress, band gap, or frequency).
2. Select a baseline and vary one numerical control at a time unless an interaction study is justified.
3. Hold functional, PAW family/order, structure, charge, spin/U/SOC, smearing, cell constraints, and all unrelated tags fixed.
4. Use the same post-processing and reference convention for every point.
5. Report the raw values, differences from the highest-cost point, non-monotonic behavior, and the chosen tolerance.

## Common axes

- `ENCUT`: test the target quantity and, for variable-cell work, stress/Pulay sensitivity. Keep the same POTCAR family and do not mix `ENMAX` metadata.
- k points or `KSPACING`: test the quantity relevant to the final observable. Band paths are not integration meshes.
- smearing: choose with metallicity and the reported energy definition. Do not compare free energies from one setting with extrapolated energies from another without saying so.
- `EDIFF`, `NELM`, mixing: electronic convergence must be tighter than the force/energy resolution being claimed. Reaching `NELM` is a warning, not convergence.
- `EDIFFG`, `NSW`, `IBRION`, and cell constraints: ionic stopping criteria must match the observable. MD does not use `EDIFFG` as a structural stopping rule.
- supercell, slab thickness, vacuum, displacement, image count, or trajectory length: these are physical/model convergence axes, not merely numerical settings.

## Acceptance record

Each test point returns the input snapshot/hash, VASP version, interpreted settings from `OUTCAR`, target value, error relative to reference, and parse warnings. A chosen setting is `validated_here` only after the evidence meets the declared tolerance; otherwise it remains `proposed`.

## Practical cases

- Use a cheaper pre-relaxation only when its purpose and handoff to the final method are explicit. Do not report the pre-relax energy as the final comparable energy.
- Variable-cell calculations need a stress-aware cutoff/k-point check. Slabs normally keep the vacuum direction fixed.
- A non-monotonic curve is a result to diagnose, not a reason to select the first acceptable point. Check smearing, symmetry, magnetism, Pulay stress, and structural changes.
- A force-converged structure can still be in a metastable magnetic or defect basin. Use starts/perturbations appropriate to the scientific question.
