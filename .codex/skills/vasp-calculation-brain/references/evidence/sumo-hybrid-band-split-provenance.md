---
title: Sumo hybrid-band k-point splitting and provenance boundary
source_type: maintainer_project
status: maintainer_implementation_evidence
workflow: bands_dos hybrid output_assessment
versions: Sumo snapshot 00b90745; hybrid band workflow is VASP/build dependent
applicability: hybrid-functional band paths, IBZKPT augmentation, split k-point folders, and plot provenance
source_id: sumo-hybrid-band-split-provenance
url: https://github.com/SMTG-Bham/sumo/blob/00b90745/sumo/io/vasp.py
---

The Sumo VASP I/O implementation distinguishes an ordinary non-self-consistent
band path from a hybrid-functional path. For a hybrid calculation it appends
the path points to `IBZKPT` with zero weights, while ordinary non-SCF path
points receive unit weights. It can split a long path into multiple folders
and copies the required input files; the resulting folders are separate
calculations whose ordering and parent charge-density provenance must be kept.

Before accepting a hybrid band plot, verify the parent self-consistent state,
the `IBZKPT` source, zero-weight path points, split-folder mapping, k-point
labels, energy zero, spin/SOC channel, and the exact functional and VASP build.
An attractive plot from a folder with the wrong weights or an unrelated
`CHGCAR` is not evidence of a valid hybrid band structure.

The source code documents file-generation semantics, not a universal choice of
k path or convergence threshold. Do not transfer its split-folder behavior to
an unrelated response calculation without checking the target method.

Boundary: this skill records the audit logic only; it does not generate
KPOINTS, run Sumo/VASP, or distribute hybrid-functionality inputs.
