---
title: quacc VASP result snapshot and recovery provenance
source_type: maintainer_project
source_id: quacc-result-snapshot-provenance
status: maintainer_test_fixture
workflow: provenance relax_static output_assessment
versions: quacc snapshot 5352bfe; recipe, schema and VASP build specific
retrieved_at: 2026-10-25
url: https://github.com/Quantum-Accelerators/quacc/tree/5352bfe7e2221c3018db4f476f4f63d3ac2331c9/tests/core/recipes/vasp_recipes
applicability: generated inputs, recovered files, result schemas and reproducibility of multi-step VASP recipes
license: BSD-3-Clause
---

The quacc VASP recipe and schema fixtures retain more than a final energy: they include combinations of `INCAR`, `POSCAR`, `CONTCAR`, `OUTCAR`, `vasprun.xml`, `custodian.json`, original input files and, in a negative fixture, malformed potential metadata. The transferable lesson is that a final directory or a parsed result object is not a sufficient provenance record for a multi-step calculation.

For each stage, preserve the generated input, the user override layer, the exact output files, recovery history, parser/schema version, parent result and the identity of the structure passed to the next stage. Compare the actual written `INCAR` and `POSCAR` with the intended recipe before interpreting energy, force, band or thermochemistry fields. A schema that serialises successfully can still represent a run with missing or altered inputs.

Use these records to diagnose lineage and input drift; do not import quacc, ASE, or a workflow service into the calculation-brain runtime. The execution owner remains responsible for launching and recovering the calculation.

Source: https://github.com/Quantum-Accelerators/quacc/tree/5352bfe7e2221c3018db4f476f4f63d3ac2331c9/tests/core/recipes/vasp_recipes ; https://github.com/Quantum-Accelerators/quacc/tree/5352bfe7e2221c3018db4f476f4f63d3ac2331c9/tests/core/schemas

Boundary: the fixture layout is a quacc implementation example, not a universal file naming contract. Verify the external workflow and installed VASP build.
