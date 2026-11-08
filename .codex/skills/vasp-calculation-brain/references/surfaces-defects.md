# Surfaces, adsorption, and defects

## Surfaces and adsorption

- Converge slab thickness, vacuum, in-plane k sampling, fixed-layer policy, and dipole correction against the target energy or work function.
- Keep the vacuum direction fixed; avoid using volume relaxation to shrink or distort the vacuum. State `ISIF` and selective dynamics explicitly.
- For a net slab dipole, check `IDIPOL`, `LDIPOL`, and `DIPOL` direction/center against the cell convention and cite the official electrostatic-correction guidance.
- Define adsorption energy references with the same functional, PAW family, spin/U/SOC, cell treatment, and numerical settings. Isolate relaxation energy from final static energy when needed.
- Return slab/vacuum convergence, dipole settings, fixed layers, reference structures, and the evidence used to compare energies.

## Point defects

- Declare supercell, defect geometry, charge states, chemical-potential limits, magnetic starts, and the bulk/reference calculations before making a formation-energy claim.
- Search more than one initial geometry or use a documented structure-search method when symmetry breaking or large relaxations are plausible. A single relaxed geometry is not an exhaustive search.
- Use compatible bulk and defect settings; record potential alignment and finite-size charge corrections and their estimated uncertainty.
- Treat high correction uncertainty, shallow levels, delocalized charge, or inconsistent dielectric assumptions as warnings/unknowns, not as a silently accepted number.
- For a charged defect, follow [references/electrostatics-and-charged-systems.md](electrostatics-and-charged-systems.md): distinguish a 3D bulk point-defect correction from a charged slab or isolated molecule. Do not apply one geometry's correction model to another by analogy.
- Use defect tooling or papers as method guidance and provenance. Do not import a whole workflow framework or claim that a random perturbation proves the lowest-energy structure.

## Evidence

For each surface or defect result return structure IDs/hashes, reference energies, charge and spin state, correction inputs, convergence axes, and any alternative minima found.
