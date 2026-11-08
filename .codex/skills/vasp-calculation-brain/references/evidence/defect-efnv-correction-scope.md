---

title: Charged-defect eFNV correction scope gate
source_type: maintainer_project
status: conditional
workflow: defect charged_system
versions: current pydefect and Spinney documentation; VASP version required
applicability: periodic bulk point defects and finite-size electrostatic corrections
source_id: defect-efnv-correction-scope
url: https://kumagai-group.github.io/pydefect/tutorial.html
tags: defect formation energy charge state eFNV FNV Kumagai Oba potential alignment dielectric finite size
---

## Evidence status

Before a correction, record the initial/final charge, electronic state and
geometry, which states were relaxed, and whether the target is a vertical
optical transition or an adiabatic/thermodynamic transition. Separate frozen-ion
electronic screening from lattice-relaxed static screening. Do not swap one
dielectric tensor into a ground-state correction formula and claim a validated
vertical-transition scheme. Require a primary derivation and correction-tool
version matching the exact state/geometry protocol; otherwise leave the
correction and transition energy conditional. The general bulk eFNV sources
below alone do not certify a vertical optical correction implementation.

pydefect and Spinney document eFNV/FNV implementations and required inputs.
They are maintained method tools, not VASP defaults. Their recommendations are
conditional on geometry, dielectric response, and charge localization.

## Transferable decision rules

- For a charged bulk point defect, define chemical-potential limits, Fermi-level
  reference, charge states, dielectric tensor, potential alignment, and the
  finite-size correction before drawing a formation-energy diagram.
- eFNV/Kumagai-Oba corrections require a compatible bulk reference and a
  well-defined far-field potential. Preserve the correction term separately
  from the raw supercell energy and record the code/version used to evaluate it.
- Test supercell size or correction sensitivity when the defect is shallow,
  delocalized, strongly relaxing, anisotropic, or close to a competing defect.
  A small correction value is not proof that the supercell is converged.
- Do not transfer a 3D bulk point-defect correction to a charged slab, molecule,
  or truncated-kernel model. These geometries have different electrostatic
  boundary conditions and need a separate model audit.
- Use multiple charge and magnetic/structural starts when state identity is
  uncertain. A corrected formation energy with an unverified relaxed state is
  still conditional.

## Required returned evidence

Return host/defect structures, supercell matrix, charge and spin, chemical
potentials, band-edge alignment, dielectric tensor, planar/site potential data,
raw and corrected energies, correction uncertainty, and tool/version hashes.

## Sources

- pydefect: https://kumagai-group.github.io/pydefect/tutorial.html
- Spinney: https://spinney.readthedocs.io/en/latest/tutorial/corrschemes.html

