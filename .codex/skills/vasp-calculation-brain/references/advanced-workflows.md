# Advanced workflow extensions

These cards provide routing and acceptance gates for topics that are easy to
mishandle if treated as a single INCAR recipe. They are planning guidance; the
external executor owns the actual run.

## Free energy and thermochemistry

Use [free-energy-thermochemistry-route.md](evidence/free-energy-thermochemistry-route.md)
for QHA, entropy, zero-point, or thermodynamic-integration requests. Keep the
target potential (E, F, or G), reference state, temperature/pressure, volume or
coupling grid, and statistical uncertainty explicit. A 0 K total-energy ranking
is not a finite-temperature free-energy ranking.

## Solvation and electrochemistry

- Define whether the model is explicit solvent, implicit solvent, a slab with a
  counter charge, or a constant-potential approximation. These are different
  physical models.
- Converge the cell, vacuum, solvent parameters, charge treatment, dipole
  correction, and reference electrode convention against the target observable.
- Report charge, potential convention, dielectric/solvent model, and any
  correction separately from raw total energy.
- Do not compare solvated and vacuum total energies without a thermodynamic
  cycle and matched reference states.
- Check whether the local executable is stock VASP or a separately patched
  build. VASPsol/VASPsol++ are third-party source modifications, not a
  capability that can be inferred from a normal VASP version string; see the
  version and patch limits in
  [references/electrostatics-and-charged-systems.md](electrostatics-and-charged-systems.md).

## Polarization, Berry phase, and finite fields

- Establish an insulating ground state and a continuous structural path before
  interpreting a Berry-phase polarization difference.
- Preserve branch choices, polarization quantum, cell orientation, and ionic
  versus electronic contributions.
- For finite-field work, verify field direction, sign convention, field
  strength, and version-specific support before comparing energies or forces.
- The finite-field Berry-phase route requires an insulating state. Check the
  field against the gap and k-point string spacing; an overlarge field can
  remove minima from the electric-enthalpy functional. For older versions,
  check the VASP known issue on inversion symmetry and `EFIELD` before trusting
  a response; the current matrix records its fixed-version boundary.
- A polarization value from one branch is not by itself a spontaneous
  polarization; compare symmetry-related states or a documented path.

## Elastic, mechanical, and thermal properties

- Choose strain or stress perturbations that are small enough for the linear
  regime but large enough to exceed numerical noise.
- Converge `ENCUT`, k points, cell relaxation policy, Pulay stress, and the
  number and symmetry of strain states. Keep the same functional and PAW family
  for every perturbation.
- Report the full tensor, symmetry reduction, fitting residuals, and whether
  internal coordinates were relaxed at fixed strain.
- Thermal expansion or finite-temperature elastic properties require a separate
  statistical or vibrational method; a zero-temperature tensor is not a thermal
  result.

## Optical and dielectric response

- Start from a converged ground state and state whether the target is static
  dielectric response, frequency-dependent optics, loss function, or an
  excitonic spectrum.
- Converge empty states, frequency grid, broadening, k mesh, local-field terms,
  and SOC when the observable is sensitive to them.
- Keep independent-particle, RPA, GW, and BSE stages distinct. A DOS or a band
  gap is not an optical spectrum.

## Constrained states and occupation control

- Record the constraint, target moment/occupation, penalty or constraining
  method, and release protocol. A constrained state is deliberately selected
  and may be metastable.
- Use multiple initial states and verify that the constraint was satisfied in
  returned output. Do not infer a charge-transfer barrier from one constrained
  calculation.

## Dispersion and meta-GGA coupling

- Treat the dispersion correction, meta-GGA ingredients, pseudopotential family,
  and reference geometry as a coupled model choice.
- Re-run the required convergence axes after changing the functional or
  correction. A parameter converged for PBE is not automatically converged for
  a hybrid, meta-GGA, or nonlocal vdW functional.

For every advanced route, return the target observable, physical model, version,
reference convention, convergence axes, and evidence needed to accept or reject
the result. Unknown model choices that change the route are `blocking_unknown`.

## Advanced molecular-dynamics sampling and ICONST

For dynamical dividing surfaces use [committor validation](evidence/committor-dividing-surface-validation.md); distinguish per-configuration probability distributions from pooled outcomes. Specialized kinetic inference needs [infrequent-metadynamics validation](evidence/infrequent-metadynamics-rate-validation.md). Coupling-Hamiltonian calculations need [TI reference and endpoint review](evidence/hamiltonian-ti-reference-and-endpoints.md), separately from reaction-coordinate force integration.

For estimator-level review, read [Blue Moon gradients and activation references](evidence/blue-moon-estimator-and-barrier.md), [umbrella overlap and coordinate measures](evidence/umbrella-overlap-and-cv-validation.md), and [metadynamics bias provenance and reweighting](evidence/metadynamics-bias-and-reweighting.md). Retrieve these conditional cards before interpreting a dynamic barrier; a generic sampling warning is insufficient.

- Choose the sampling method from the observable. Constrained MD and blue-moon
  methods estimate a free-energy profile along a defined coordinate; umbrella
  sampling adds a bias potential around windows; metadynamics fills selected
  collective-variable basins with history-dependent hills; thermodynamic
  integration connects two Hamiltonians through a coupling parameter; interface
  pinning targets coexistence and a transition point. These methods are not
  interchangeable substitutes for an ordinary AIMD trajectory.
- Define the collective variable, window or hill schedule, thermostat, time
  step, equilibration and production lengths, statistical block size, and the
  acceptance criterion before execution. Report overlap between umbrella
  windows or hysteresis/reversibility evidence where applicable.
- `ICONST` coordinates are 1-based with respect to `POSCAR`. Primitive
  coordinates must be declared before complex coordinates; complex-coordinate
  status fields do not replace the primitive basis statuses. Keep the exact
  `ICONST`, `REPORT`, and coordinate convention with the trajectory evidence.
- A free-energy curve from one short window, one collective variable, or one
  bias history is not converged evidence. Check coordinate coverage,
  autocorrelation/statistical uncertainty, and sensitivity to the restraint or
  hill parameters.

## Wannier interpolation and cRPA

- Separate one-shot Wannierization (`LOCPROJ` or `LSCDM`) from a Wannier90
  spread minimization (`LWANNIER90`/`LWANNIER90_RUN`). Choose the route based on
  how much control is needed over the local basis and disentanglement.
- Require enough bands and a k mesh that represents the target subspace. Check
  `NUM_WANN <= NBANDS`, compare ab-initio and interpolated bands, and retain the
  projection/window choices. Agreement of only a few plotted points is not a
  sufficient interpolation test.
- For cRPA, define the target space and whether the band, disentangled,
  weighted, projector, or spectral construction is used. Entangled states make
  the target-space definition a physical modeling choice; report the selected
  bands/window, Wannier quality, q/k sampling, frequency treatment, and static
  limit convention. Do not compare U/J values from different target spaces as if
  they were a numerical convergence series.

## Electron-phonon routes

- Choose stochastic sampling when the target is a temperature-dependent
  observable such as band-gap renormalization and static displacements are
  acceptable; choose perturbative ELPH when transport, lifetimes, or a full
  dynamical self-energy is required. Stochastic sampling is not a transport
  calculation, while perturbative workflows require the build and output
  support documented by the installed VASP version.
- For Monte-Carlo/one-shot sampling, converge the supercell, temperature list,
  number of structures (`PHON_NSTRUCT`) and statistics. The one-shot ZG route
  is cheaper but remains an approximation whose accuracy must be checked for
  the target material.
- For perturbative ELPH, record the phonon q mesh, electronic k mesh, empty
  states, HDF5/build support, accumulator/self-energy settings and whether the
  system is magnetic or polar. Check exact-version known issues before using
  `ISPIN=2` self-energy output or interpreting long-range polar coupling.

## DFT-D4 and meta-GGA

- Treat the exchange-correlation functional, PAW family, dispersion model, and
  reference geometry as one model choice. With DFT-D4, `IVDW=13` is the entry
  point; `DFTD4_MODEL` and `DFTD4_XC` are version-scoped controls in VASP 6.6.0
  and later, and the external DFT-D4 API/build version must be recorded.
- For meta-GGA, verify that the PAW data are suitable, set `LASPH=.TRUE.`
  unless a documented exception applies, and re-test cutoff and k-point
  convergence. Libxc-backed choices require the installed Libxc/VASP build
  boundary. Do not carry a PBE cutoff, pseudopotential assumption, or optical
  result unchanged into a meta-GGA calculation.
- Keep the exact functional and dispersion provenance in every comparison;
  DFT-D4 parameter defaults can change with the linked library and periodic
  smooth-cutoff behavior.

## Evidence from LVTHW teaching notes

The locally archived LVASPTHW/LVTHW teaching notes are indexed as
`author_document` records from the project repository. They are useful as
conditional experience, especially for: checking the initial geometry before
tuning SCF parameters; distinguishing `EDIFF`/`NELM` from `EDIFFG`/`NSW`;
reading effective settings and final energies from `OUTCAR`; one-variable
`ENCUT`/k-point/cell-size tests; preserving slab vacuum and reference states;
searching multiple adsorption sites or defect starts; recognizing that small
imaginary modes and molecular translational/rotational modes need diagnosis;
and using a documented initial mode and negative-curvature evidence for an IDM
transition-state search. These notes contain historical versions, local cluster
commands, and author-specific scripts. Use the scientific observation only when
it agrees with current official documentation and the returned VASP version;
never import their scheduler commands, installation instructions, or old
parameter values as universal defaults.

## AIMD validation and finite-temperature evidence

- Define the ensemble, cell degrees of freedom, timestep, temperature protocol,
  equilibration length, production length, and sampling observable before
  execution. `POTIM`, `NSW`, `MDALGO`, `ISIF`, and `ISYM` are coupled to that
  choice and must be recorded with the returned trajectory.
- Use a short test trajectory to inspect temperature, energy, forces, stress,
  SCF convergence, and geometry before extending the run. Preserve velocities
  and restart provenance when continuing. A short trajectory is not evidence of
  thermodynamic sampling.

## MLFF training and validation

- Design the training set around the environments the target trajectory will
  visit. Bulk, surfaces, oxidation states, defects, and strained or liquid
  environments may require explicit coverage or separate treatment.
- Retain held-out energy/force/stress errors, uncertainty or extrapolation
  indicators, retraining events, and model/database hashes. Low training error
  alone does not establish transferability.
- A prediction-only MLFF trajectory requires the same physical checks as AIMD,
  plus a model-uncertainty or extrapolation acceptance rule.

## Transition-state path audit

- If intermediate NEB images are below both endpoints, check whether the
  endpoints are actually the intended local minima and restart from relaxed
  endpoints when the question requires one elementary step.
- A floppy band can arise from weak springs, insufficient force accuracy, added
  images, or poor interpolation. A wrong path can arise from atom-order mismatch
  or an unsuitable initial path; retain an image-by-image mapping audit.
- Verify endpoint stability, path continuity, force convergence and, when
  appropriate, one imaginary mode at the saddle. The maximum image energy alone
  is not a transition-state proof.

## Transport and mobility

- Treat transport as a separate observable from total energy or a band plot. A
  uniform k mesh that is adequate for total-energy convergence may be too coarse
  for mobility, scattering, or wavefunction-overlap quantities.
- Start from a tightly relaxed structure, then converge the dense uniform mesh,
  band-gap/model treatment, wavefunction output, deformation potentials,
  dielectric response, and polar-phonon inputs separately. Keep the alignment
  convention and strain amplitudes with the returned evidence.
- AMSET-specific requirements are conditional on the AMSET/VASP interface and
  do not become universal VASP defaults. The skill should request the target
  transport observable and an uncertainty before proposing a mesh.

## Excited defect states and Delta-SCF

- A Delta-SCF or constrained-occupation energy does not identify the intended
  excited state by itself. Retain the ground-state reference, target occupation,
  spin and charge, starting occupations/orbitals, projected occupations, and
  spin-density evidence.
- Hybrid excited-defect calculations can converge to a wrong state or fail to
  converge. Compare multiple plausible initial states and verify state identity
  after every restart or constraint-release step.
- Treat the method-paper evidence as conditional and build-specific. Do not
  infer that a stable final SCF energy is a physically correct excitation.

## Occupation-matrix and DFT+U metastability

- DFT+U systems with localized d/f states can have multiple self-consistent
  occupation and magnetic minima. Use chemically plausible multi-start magnetic
  orders, occupations, and symmetry-breaking structures under matched settings.
- Occupation-matrix-control repositories are useful method references, but their
  VASP patches are not present in every executable. Record the patch/build
  provenance before suggesting any OMC-only tag.
- Compare final projected occupations, local moments, structures, and energies;
  a single converged start is not evidence of a unique ground state.

## Bader grid and charge reference

- Bader values depend on the density grid and reference charge. Record grid
  dimensions, whether `CHGCAR` is valence-only or combined with an all-electron
  reference, the `ZVAL` convention, vacuum charge, and analysis-tool version.
- Repeat a finer-grid calculation when basin boundaries or total charge are
  sensitive. Interpret Bader partitioning qualitatively with chemistry and
  structure; do not label it an absolute oxidation state without an independent
  definition.
