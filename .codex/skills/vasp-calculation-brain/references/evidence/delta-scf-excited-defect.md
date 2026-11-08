---
title: Reviewed Delta-SCF excited-defect state evidence
source_type: method_paper
status: conditional
workflow: excited_state_defect response
versions: paper and hybrid/Delta-SCF build scoped
applicability: excited defect states, constrained occupations, charge/spin changes
url: https://arxiv.org/html/2505.04748v1
---

Delta-SCF defect calculations can converge to the wrong electronic state or fail to converge, especially with hybrid functionals and localized excitations. The final energy alone does not establish that the intended excitation was maintained. Record the ground-state reference, target occupation, spin and charge, initial orbitals or occupations, symmetry constraints, VASP version, and state-identifying diagnostics such as projected occupations and spin density.

Compare several initial-state constructions when state identity is ambiguous and verify that the final state remains the intended state after any constraint is released. Treat a reported excitation energy as conditional until the electronic-state evidence and numerical sensitivity are documented.
