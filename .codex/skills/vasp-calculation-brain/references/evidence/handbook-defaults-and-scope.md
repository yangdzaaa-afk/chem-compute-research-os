---
title: Community VASP handbook defaults and scope control
source_type: author_document
status: reported_guideline_with_scope_warnings
workflow: convergence input_audit relax_static electronic_settings phonon aimd
versions: JKitchin skill snapshot c934e106 and skillz snapshot b28fcf4c; examples are release-scoped
applicability: teaching recipes, common parameter defaults, and error-triage heuristics
source_id: handbook-defaults-and-scope
url: https://github.com/jkitchin/skillz/tree/b28fcf4c/skills/programming/vasp
---

The JKitchin VASP teaching material is useful as a compact checklist: inspect
the geometry and POTCAR/POSCAR order, separate relaxation from static/band/DOS
stages, keep electronic convergence and force convergence distinct, and retain
all output files. It also demonstrates the kind of fixed defaults often copied
between projects (`ENCUT`, `KPOINTS`, `ISMEAR`, `SIGMA`, `POTIM`, `NCORE`, and
`EDIFFG`).

Those example values are teaching defaults, not a universal protocol. A
metallic surface, insulating bulk, hybrid calculation, charged slab, phonon
force set, and AIMD trajectory have different convergence observables and can
require different smearing, cutoffs, k meshes, symmetry, and time steps. The
review gate is therefore to identify the observable first, perform a controlled
sensitivity test, and record the exact effective inputs rather than quote a
number from a handbook.

For common error messages, use the material to form hypotheses, then inspect
the actual structure, electronic history, force history, executable/build,
parallel layout, and output termination. A suggested `ALGO`, `POTIM`, `NCORE`,
or mixing change is a reported troubleshooting branch until the minimal
discriminating test confirms its scope.

Source: JKitchin's open VASP teaching notes and troubleshooting material at the
pinned snapshots above. The card intentionally summarizes rather than copies
the project skill or its code.

Boundary: educational evidence only; no external skill is nested, and the
runtime does not ship or execute VASP/POTCAR or cluster commands.
