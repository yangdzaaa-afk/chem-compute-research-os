---
title: AiiDA-VASP parser exit-state and partial-output evidence
source_type: maintainer_project
source_id: aiida-vasp-exit-state
status: maintainer_test_fixture
workflow: output_assessment provenance convergence
versions: aiida-vasp snapshot ead52f5; parser and VASP build specific
retrieved_at: 2026-10-25
url: https://github.com/aiida-vasp/aiida-vasp/tree/ead52f5ed230678a6704d90a1a917a4f97b5b77d/tests/test_data/exit_codes
applicability: parser status, interrupted jobs, converged-with-error, unfinished or truncated outputs
license: upstream repository terms unresolved; documentation and test-fixture evidence only
---

The aiida-vasp repository keeps separate parser fixtures for `converged`, `converged-with-error`, `ionic-unconverged`, `unfinished` and truncated relaxation outputs. This is a useful negative case: a parser may recover a final-looking energy, `CONTCAR` or partial `vasprun.xml` while the workflow status still reports an error or incomplete stage.

When assessing a returned calculation, bind the parsed status to the raw `vasp_output`, `OUTCAR`, `vasprun.xml`, scheduler diagnostics and the requested stopping criteria. A successfully parsed field is evidence that a parser found a value; it is not evidence that the electronic and ionic stages converged, that the final structure is chemically intended, or that downstream response data are complete.

Require the external execution layer to preserve the exit code, termination reason, last complete ionic/electronic step, input snapshot and parser version. If the output is partial, label every recovered value as provisional and block energy comparison, frequency assembly or free-energy use until the missing stage is resolved.

Source: https://github.com/aiida-vasp/aiida-vasp/tree/ead52f5ed230678a6704d90a1a917a4f97b5b77d/tests/test_data/exit_codes ; https://github.com/aiida-vasp/aiida-vasp/tree/ead52f5ed230678a6704d90a1a917a4f97b5b77d/docs/source/concepts/parsing.md

Boundary: the fixture names and exit-code semantics belong to this aiida-vasp snapshot. Do not infer that another parser or VASP version uses identical codes.
