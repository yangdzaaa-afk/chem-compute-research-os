---
title: Community convergence-testing and relaxation-order advice
source_type: community_case
status: conditional
workflow: convergence relax_static elastic
versions: check source snapshot and exact installed VASP/tool build
applicability: conditional guidance for the named workflow
source_id: mm-convergence-relaxation-order
url: https://mattermodeling.stackexchange.com/questions/1896/k-points-and-encut-convergence-tests-before-or-after-relaxation
---

Source statements: Andrew Rosen and Kevin J. May discuss using a reasonable starting geometry for initial convergence tests, checking again when cell dimensions change materially, and re-relaxing at the final production settings. The discussion emphasizes stress convergence when optimizing cell parameters and convergence of energy differences for relative observables.

Derived review checks: document the initial geometry and target observable, screen numerical settings, then re-relax and verify the final geometry under the selected protocol. When forces, stress, magnetic state or cell dimensions change significantly, perform a representative recheck instead of assuming the original test transfers.

The answers include personal cutoffs, k-point densities and tolerances, and one displayed force-criterion line uses EDIFF where EDIFFG is intended. Those numbers and the typo are not copied as rules. A fixed cutoff such as 520 eV, or a universal stress threshold, must not replace system-specific tests. Author advice is corroborative evidence, not a required universal sequence.

Authors: Andrew Rosen, Kevin J. May; 2020 discussion, CC BY-SA 4.0 as displayed. Source above; official cross-check: https://vasp.at/wiki/Volume_relaxation

