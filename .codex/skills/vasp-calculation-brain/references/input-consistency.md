# Input consistency and version gates

Use this reference before proposing edits. `scripts/check_inputs.py` performs conservative checks; a clean report does not establish scientific adequacy.

## File-level checks

- `INCAR`, `POSCAR`, `KPOINTS`, and `POTCAR` must be present for an executable plan. `CONTCAR`, `CHGCAR`, and `WAVECAR` are provenance-dependent, not universally required.
- Record hashes or immutable snapshots for every input used in a comparison.
- Compare the declared method/manifest with the parsed actual inputs before submission, and later with interpreted `OUTCAR` settings. Hash equality proves byte identity to a snapshot, not agreement with a separate method record. `compare_input_metadata(manifest["method"], check_input_directory(...))` compares registered fields including `LDIPOL`, `IDIPOL`, and `DIPOL`; missing fields remain unknown. `check_inputs.py` alone does not read an arbitrary manifest. Inspect stage-specific fields outside the comparator's registry separately.
- Parse species and counts from `POSCAR`; compare them with `POTCAR` `TITEL` metadata and order. Never copy or distribute POTCAR content.
- Record `ENMAX`/`ENMIN` only as metadata read from the user's local POTCAR; do not infer a family from an element name.
- Preserve selective dynamics, coordinate mode, cell volume, and constraints when creating a proposed draft.
- For any generated or transformed POSCAR (displacement, rotation, adsorbate placement, coordinate conversion), run `scripts/check_geometry.py child/POSCAR --parent parent/CONTCAR --expected-max-displacement <A> --substrate-atoms <1-N>`. It measures per-atom minimum-image displacement, per-component frozen motion, collapsed coordinates, overlaps and close contacts. A clean `check_inputs.py` report does not cover geometry.
- For `KPOINTS`, record generation mode, mesh or explicit path, shifts, and whether the path is for bands or integration.

## INCAR semantics that require coupling

- `ENCUT` must be declared for comparable work. Energy, forces, stresses, and phonons can require different convergence tests; a value copied from an example is only a proposed starting point.
- `EDIFFG>0` is an energy-difference stopping condition; `EDIFFG<0` is a force condition. It does not prove the final structure is a minimum.
- `ISMEAR`, `SIGMA`, k density, and the target (metallic free energy, insulating total energy, DOS, or phonon forces) must be selected together.
- `ISIF` changes the degrees of freedom. Do not relax a slab volume to remove vacuum, and state which layers/cell vectors are fixed.
- `ICHARG=11` means a fixed charge-density non-SCF calculation. It is not self-consistent and must carry the charge-density provenance.
- DFT+U band calculations need appropriate `LMAXMIX` and a CHGCAR generated with compatible U/spin settings.
- `LHFCALC`, hybrid parameters, and band paths need the official hybrid workflow; do not transfer ordinary-DFT `ICHARG=11` recipes blindly.
- `LREAL`, `LASPH`, dispersion, and `PREC` can affect forces and energies. Record them in comparisons rather than treating them as cosmetic.
- For a slab with dipole correction, record how the actual `DIPOL` reference follows from the geometry and check the periodic cut against the vacuum. The checker does not derive a mass center, inspect charge density at the cut, or certify electrostatic adequacy. Use [electrostatics-and-charged-systems.md](electrostatics-and-charged-systems.md).

## Spin, SOC, and restart gates

- Collinear spin calculations require a declared `ISPIN` and physically motivated `MAGMOM` starts. A single start does not establish the ground state.
- For noncollinear calculations, use the externally selected `vasp_ncl` and verify the exact VASP version syntax. VASP 6.5.0 rejects the old combination of `ISPIN=2` and `MAGMOM` when `LNONCOLLINEAR=.TRUE.`; older tutorials may be stale.
- `LSORBIT` implies noncollinear treatment and couples to k-point symmetry, spin quantization, and magnetization direction. Confirm the version-specific prerequisites.
- When restarting magnetism, retain the `MAGMOM` information needed for the intended symmetry. Deleting it can change symmetry and the magnetic basin.
- A `WAVECAR` or `CHGCAR` is usable only when its functional, spin, U, SOC, cell, k mesh, and species provenance are compatible. Otherwise mark the restart unknown.

## Version evidence

Record the VASP version returned by the external tool and cite the version-sensitive source. If it is missing, keep the recommendation conditional and request the version before relying on a gate.
