---
title: Thermodynamic uphill steps versus kinetic rate control and barrier references
source_id: kinetic-claims-and-barrier-references
source_type: maintainer_project_plus_inferred
status: conditional
workflow: free_energy neb surface
url: https://catmap.readthedocs.io/en/latest/tutorials/refining_a_microkinetic_model.html
applicability: rate-limiting claims, transition-state scaling, kinetic input handoff
---

# 自由能图、活化势垒和速控判断

Evidence reviewed 2026-10-18: CatMAP “Creating a Microkinetic Model” (thermodynamic modes and transition-state scaling) and “Refining a Microkinetic Model” (sensitivity/rate control). These document modeling choices; they do not make CatMAP a runtime dependency of this skill.

Distinguish a reaction free energy, electronic activation energy, activation free energy and overall observed rate. CatMAP sensitivity analysis explicitly perturbs species/transition-state free energies and evaluates rate response; its rate-control analysis requires a reaction network and conditions. Derived boundary: the largest uphill step in a CHE diagram establishes the chosen thermodynamic criterion, not an activation barrier or uniquely identified kinetic rate-determining step. Even the largest local barrier alone need not control a network with different populations, site blocking and competing channels.

For a common transition state on a consistent free-energy surface, define forward and reverse activation free energies from that same state and its endpoints: ΔG‡f=GTS−GIS, ΔG‡r=GTS−GFS, hence ΔG‡f−ΔG‡r=ΔGrxn. This is a thermodynamic bookkeeping identity, not proof of transition-state validity. Include any reservoir species consistently in both endpoints. A disagreement must trigger a reference/stoichiometry/correction audit rather than independent shifts of each barrier. TST rate ratios require compatible standard activities, site conventions and prefactors; do not compare dimensional rate constants naively for reactions of different molecularity.

CatMAP documents initial-state, final-state and BEP transition-state scaling. A fit predicts uncomputed states; it does not provide a VASP-validated saddle point. Its intercept depends on the reference set for initial/final-state scaling. Copying a published intercept onto different formation-energy zeros changes the model. The tutorial uses dissociative adsorption to show why scaling against a surface-independent gas initial state can erase catalyst-dependent barrier trends. Check fit domain, residuals, reference convention and uncertainty before requesting new VASP data or extrapolating.

For a kinetic handoff require network/element balance, sites, conditions and standard states, consistent endpoint/TS energies, explicit versus fitted barriers, thermochemical model/prefactor provenance, coverage assumptions and sensitivity to uncertain inputs. For an elementary saddle require eigenvector/path connectivity and the appropriate unstable-mode treatment via the NEB/phonon references. Do not invent rates or declare a rate-controlling step from an energy diagram alone. This skill guides required calculations and evidence; it does not launch a kinetic solver.

Sources: https://catmap.readthedocs.io/en/latest/tutorials/creating_a_microkinetic_model.html ; https://catmap.readthedocs.io/en/latest/tutorials/refining_a_microkinetic_model.html .
