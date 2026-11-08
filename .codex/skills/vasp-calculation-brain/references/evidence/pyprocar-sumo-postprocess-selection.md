---
title: PyProcar and Sumo post-processing selection provenance
source_type: maintainer_project
source_id: pyprocar-sumo-postprocess-selection
status: reported_guideline
workflow: bands_dos response phonon output_assessment
versions: PyProcar 6.x and Sumo snapshot; VASP/Phonopy output and parser versions must be recorded
retrieved_at: 2026-10-25
url: https://github.com/romerogroup/pyprocar ; https://github.com/SMTG-Bham/sumo
applicability: projected bands/DOS, Fermi surfaces, unfolding, high-symmetry paths, optical plots and phonon plots
license: PyProcar GPL-3.0 linked knowledge only; Sumo MIT; no source code copied
---

PyProcar treats `PROCAR` as a projection of Kohn–Sham states over atoms and orbitals and supports spin, atom, orbital, Fermi-surface and unfolding views. Its current interface uses the calculation directory rather than assuming that a single file path is enough. Sumo separates path generation, band/DOS/optical plotting, phonon plotting from Phonopy outputs and effective-mass analysis.

The plot is not the evidence by itself. Before interpreting a band gap, spin texture, orbital character, Fermi surface or phonon curve, record the source directory and files, VASP/Phonopy version, k-path convention, energy zero, spin/SOC channel, atom/orbital selection, smearing and whether the output was generated from a compatible static calculation. A visually smooth plot can still use the wrong channel, path, reference energy or incomplete projection file.

For a result review, ask for the raw selection and reference metadata and compare the selected bands/DOS against the underlying `OUTCAR`, `vasprun.xml`, `PROCAR` or Phonopy data. Keep PyProcar GPL code out of the runtime skill; this card is scoped interpretation guidance only.

Source: https://github.com/romerogroup/pyprocar/tree/b28717fc49d9ceee2832da78122de84a55d76321 ; https://github.com/SMTG-Bham/sumo/tree/00b907454bb0df49049f4b21f6b6aed7cb8b70a5

Boundary: plotting-tool defaults, version-specific file parsers and example material settings are not universal VASP analysis rules.
