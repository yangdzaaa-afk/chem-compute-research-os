---
title: Kitchin Cu surface-energy reference example
source_type: research_group_note
status: conditional
workflow: surface convergence
versions: check source snapshot and exact installed VASP/tool build
applicability: conditional guidance for the named workflow
source_id: kitchin-surface-reference
url: https://kitchingroup.cheme.cmu.edu/vasp/tutorials/08_surfaces.html
---

Source statements: The Kitchin VASP-ASE tutorial computes a Cu bulk energy per atom and a slab energy, and uses the symmetric two-surface expression (E_slab - N E_bulk_atom)/(2 A). It also demonstrates frozen layers and a dipole-correction example.

Derived review checks: first establish whether two equivalent surfaces exist and whether the slab is stoichiometric. For inequivalent terminations, nonstoichiometry or charged slabs, the 2A formula does not individually identify either surface energy. Retain bulk/slab functional, PAW, cutoff, lattice and k-sampling comparability; converge slab thickness and vacuum.

The tutorial 4-layer Cu slab, cutoff, k mesh and vacuum are teaching choices rather than universal convergence results. Source example code and execution wrappers are research material only; this skill stores the reasoning, not an embedded VASP-ASE dependency.

