---
title: Generated input precedence and automatic recovery provenance
source_type: maintainer_project
source_id: generated-input-and-recovery-audit
status: conditional
workflow: input_audit output_assessment convergence
retrieved_at: 2026-10-18
url: https://materialsproject.github.io/atomate2/dev/input_sets.html
applicability: externally generated inputs, auto settings and recovered results
---

# 生成器与自动修复：检查实际写入和实际采用的参数

Cross-project comparability guidance does not prove that a user's recipe survived the generator. Atomate2 developer documentation describes layered updates and interactions between auto settings and user updates. Global VASP_INCAR_UPDATES can overwrite even user updates outside the InputGenerator logic. This order is project/version specific, not universal.

Require generator class/package version, previous-result inputs, relevant auto settings/global overrides, actual written INCAR and interpreted OUTCAR settings. Inspect configuration narrowly without collecting unrelated secrets. Compare intent → generated file → actual output and explain material differences. A Python object or YAML recipe is not proof of final input.

The developer page gives a conditional ALGO=ALL plus auto_ismear example: classification as insulating may select incompatible tetrahedron smearing. Diagnose actual resulting parameters; do not universally disable auto settings or ban a method. Existing database/local comparability checks remain necessary.

Source: https://materialsproject.github.io/atomate2/dev/input_sets.html .

## Recovery history / 自动修复溯源

Custodian handlers may modify inputs during recovery. Preserve their conditions and version: the retrieved IncorrectSmearingHandler documentation distinguishes non-static metallic runs from static runs; it is not a universal ban on tetrahedron static energies for metals. Fixed smearing/k-spacing values in a handler are project policies, not universal settings.

Inspect returned recovery actions and final output. An error disappearing establishes execution recovery, not preservation of the comparison model. Changes to spin, smearing, k sampling, symmetry, density initialization or cell treatment may require a final matched reference. Solver-only changes still require convergence review. Do not discard every recovered result automatically.

A positive-absolute-energy handler is an operational heuristic, not a theorem that all positive energies are invalid. Distinguish absolute DFT references, reaction-energy signs, transient electronic steps and divergence. Importing a handler without conditions can create false rules.

Source: https://materialsproject.github.io/custodian/custodian.vasp.handlers.html . This evidence card does not authorize installation, job mutation or retries. Any authorized recovery uses [execution-authorization.md](../execution-authorization.md), preserves each attempt and input diff, and stops at the finite retry/resource limit.
