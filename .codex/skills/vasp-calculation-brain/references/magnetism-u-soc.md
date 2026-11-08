# Magnetism, DFT+U, SOC, and noncollinear work

## Before running

Declare likely oxidation states, magnetic sublattices, order hypotheses, charge, functional, U/J source, PAW family, SOC need, and whether the result is an energy comparison or a moment/anisotropy observable. Use several physically distinct `MAGMOM` starts when the magnetic basin is uncertain.

## DFT+U

- Record the exact `LDAU`, `LDAUTYPE`, `LDAUL`, `LDAUU`, `LDAUJ`, and orbital mapping. A U value from a paper is evidence for that method/system, not a universal constant.
- Keep U/J and POTCAR family fixed when comparing structures or spin states unless the purpose is a method comparison.
- For d/f projections and fixed-density band paths, check `LMAXMIX` and CHGCAR provenance. A fixed charge density is not a self-consistent U result.
- Compare multiple magnetic starts before declaring a lowest-energy state. Report final local moments, total moment, symmetry changes, and whether any start failed to converge.

## SOC and noncollinear

- `LSORBIT`, `LNONCOLLINEAR`, spin quantization, magnetization direction, k-point symmetry, and executable choice form one coupled setup.
- Use version-sensitive official syntax. For VASP 6.5.0, the old simultaneous `ISPIN=2` and `MAGMOM` combination in noncollinear mode is rejected; do not silently apply older tutorials.
- For magnetic anisotropy, use matched structures and identical numerical settings for each direction; energy differences need tighter numerical convergence than absolute energies.

## Failure interpretation

For oscillating SCF in a magnetic/U system, first check initialization, charge/spin model, mixing, smearing, and local minima. A forum report that changing a POTCAR flavor helped is a system-specific, unconfirmed workaround until controlled comparisons support a causal claim.
