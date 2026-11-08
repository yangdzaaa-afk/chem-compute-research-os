---
title: Reviewed Henkelman Bader grid and charge-reference evidence
source_type: research_group_note
status: reported_guideline
workflow: bader
versions: Bader 1.05 and VASP charge-density format; verify tool version
applicability: Bader partitioning, CHGCAR, AECCAR, charge-density analysis
url: https://theory.cm.utexas.edu/henkelman/code/bader/
---

Bader analysis partitions a charge density using zero-flux surfaces. The Henkelman documentation emphasizes that VASP `CHGCAR` contains valence charge density and that the interpretation depends on the reference charge and pseudopotential valence metadata. Grid resolution and charge conservation must be checked; a Bader value is a partitioning result, not an absolute oxidation state.

For reproducible analysis, record whether `CHGCAR` is valence-only or combined with an all-electron reference such as `AECCAR0+AECCAR2`, the grid dimensions, `ZVAL`/reference convention, vacuum charge, and the Bader program version. Repeat with a finer grid when basin boundaries or charge totals are sensitive. Report qualitative trends with structural and chemical context.

Source: https://theory.cm.utexas.edu/henkelman/code/bader/ ; https://docs.quantumatk.com/manual/Types/BaderCharges/BaderCharges.html

Boundary: the Bader executable and binaries are outside this skill.
