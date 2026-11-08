---
title: Reviewed DFT+U occupation-matrix metastability evidence
source_type: method_paper
status: conditional
workflow: occupation_matrix_control spin_u_soc constrained
versions: OMC patch and VASP build scoped
applicability: transition-metal oxides, localized d/f states, competing magnetic states
url: https://github.com/WatsonGroupTCD/Occupation-matrix-control-in-VASP
---

DFT+U calculations can have multiple self-consistent occupation and localization minima. The phrase **occupation matrix** refers to the local orbital population being tested; occupation-matrix control is a research technique for systematically probing initial localized orbital states, but the repository includes a patch for particular VASP versions and is not a capability of every VASP executable. These competing solutions are metastable states until matched restarts and energy comparisons establish their relative stability.

For ordinary VASP, the transferable lesson is to test chemically plausible magnetic orders, local moments, occupations, and symmetry-broken initial structures under matched settings. Keep the starting state and final projected occupations with each energy. Never copy a VASP source patch into this skill or infer that the lowest single-start solution is the unique ground state.
