---
title: VASP Forum LaFeO3 DFT+U electronic oscillation case
source_type: community_case
status: reported_workaround_unconfirmed
workflow: magnetism convergence occupation_matrix_control
versions: exact VASP release/build not recovered from the forum snapshot
applicability: LaFeO3, DFT+U, magnetic order, electronic oscillation, POTCAR and local minima
source_id: forum-lafoo3-dftu-oscillation
url: https://vasp.at/forum/viewtopic.php?t=18165
retrieved_at: 2026-10-25
tags: LaFeO3 DFT+U oscillation magnetic order POTCAR occupation matrix local minimum
---

# Real case: a reported POTCAR change is not a confirmed DFT+U diagnosis

The LaFeO3 forum thread reports electronic oscillation in a DFT+U calculation. The developer response first asks for the magnetic model, local-minimum possibilities and the exact calculation context. A later user reports that changing the POTCAR helped. The thread does not establish whether the original problem was a potential mismatch, magnetic/occupation metastability, mixing, structure, or build-specific numerical issue.

The skill should therefore request `LDAUTYPE/LDAUL/LDAUU/LDAUJ`, `LMAXMIX`, `ISPIN`, `MAGMOM`, candidate magnetic orders, POTCAR `TITEL/LEXCH/ENMAX/ZVAL`, structure and restart provenance. A controlled multi-start magnetic/occupation test and a clean matched potential comparison are more informative than accepting one “fixed” run. Do not change POTCAR and U/J together, and do not call the lowest single converged magnetic state the global ground state without a documented search.

Evidence class: community case; reported workaround unconfirmed; `do_not_generalize=true`.
