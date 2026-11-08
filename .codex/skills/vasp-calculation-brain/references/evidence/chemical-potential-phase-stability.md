---
title: Chemical potential limits, competing phase completeness and host metastability
source_id: chemical-potential-phase-stability
source_type: maintainer_project_plus_inferred
status: conditional
workflow: defect surface free_energy
url: https://doped.readthedocs.io/en/latest/chemical_potentials_tutorial.html
applicability: defect formation energies, nonstoichiometric surfaces and chemical reservoir constraints
---

# 化学势范围与竞争相

Evidence: doped “Competing Phases” tutorial reviewed 2026-10-18, especially phase selection, consistent final calculations, extrinsic phases and polymorph pruning. Its default database tolerance (0.05 eV/atom in the reviewed page) screens possible competing phases under uncertain database energetics; it is not a universal convergence tolerance, uncertainty guarantee or material stability criterion. The package is an evidence source, not a required dependency.

Derived thermodynamic conditions: choose elemental references μ_i^0 and define Δμ_i=μ_i−μ_i^0. A stable host in equilibrium imposes Σ n_i Δμ_i=ΔG_f(host) per declared formula unit, elemental precipitation bounds Δμ_i≤0, and every considered competing phase imposes Σ m_i Δμ_i≤ΔG_f(phase). Use energies only when explicitly making a 0 K approximation. Absolute μ values are not bounded by zero in that reference-independent sense. Unit normalization must match: eV/atom and eV/formula unit cannot be substituted without conversion.

“O-rich” or “metal-rich” is a feasible boundary of this intersection, not an independent arbitrary assignment to every species. Dopants add extrinsic precipitation constraints; do not combine independently maximized dopant reservoirs into a nonexistent common equilibrium. If no region survives the constraints, diagnose host instability, inconsistent energies or missing/reference errors. Do not silently shift the host onto the convex hull and call the new window an unmodified prediction. A metastable growth-constrained model can be useful, but must declare which equilibrium constraints were relaxed and why.

The tutorial emphasizes that database ordering can change with the chosen functional, dispersion and conditions. Include plausible nearby/missing phases, then recompute relevant host, elemental and competing-phase energies consistently with the defect/surface study. Phase-specific meshes should achieve comparable accuracy; identical mesh dimensions across unlike cells are not required. The tutorial's known-polymorph shortcut is conditional: an experimentally observed phase may be a high-temperature average, a mislabeled entry or miss a lower-symmetry distortion. A database phase ID alone does not prove its ground-state status for the present method.

Minimum evidence: references and absolute/relative μ convention, host formula normalization, candidate phases and excluded-phase rationale, functional/PAW/spin consistency, calculated stability constraints and feasible region, temperature/pressure treatment and metastability assumptions. Defect charge corrections and Fermi-level dependence are additional terms, not substitutes for these reservoir constraints.
