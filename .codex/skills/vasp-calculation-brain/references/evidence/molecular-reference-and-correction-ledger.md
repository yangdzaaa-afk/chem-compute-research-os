---
title: Molecular reference basis, correction accounting and borrowed frequency provenance
source_id: molecular-reference-and-correction-ledger
source_type: maintainer_project_plus_inferred
status: conditional
workflow: free_energy surface
url: https://catmap.readthedocs.io/en/latest/tutorials/generating_an_input_file.html
applicability: gas references, mixed experimental/DFT thermochemistry and external kinetic inputs
---

# 分子参考、自由能项与频率来源

Reviewed CatMAP input and model tutorials (2026-10-18) distinguish generalized formation energies from elemental standard formation energies. They describe an electronic input convention where ZPE and thermal terms are added downstream. They also expose optional frequency borrowing/estimation and note that tabulations may list degenerate vibrational frequencies once. Treat these as explicit modeling choices, not evidence that missing frequencies are zero or universally transferable.

Before combining a gas/adsorbate/TS table, record energy level (electronic, ZPE-corrected or finite-T free energy), atomic reference basis, clean-slab subtraction, temperature/standard state and which corrections the receiving model will add. A “formation_energy” column name alone does not determine these. A full precomputed G must not receive the same ZPE/entropy corrections again; disable or replace downstream corrections only after verifying the actual model/version semantics.

Derived reference-basis check: an element-conserving reaction is invariant to consistent changes in atomic reference zeros because Σν_i n_ij=0. A correction to only CO2 or O2 is a species-specific model correction, not merely a harmless reference-zero shift. For such corrections record sign, units, functional, training reaction/temperature and reference standard; apply each correction once with stoichiometric coefficients and check balanced reaction cycles. Do not copy a universal O2/CO2 correction across functionals or confuse an electronic-energy error fit with a missing thermal/solvation term. A common thermodynamic cycle can combine experiment and theory when the bridge terms and uncertainties are explicit; mixed data are not automatically invalid.

For frequencies, record exact source state, units, degeneracy/multiplicity, isotope/mass convention, computed versus estimated provenance and transfer domain (site, substrate, coverage). A list of unique band positions is not necessarily a complete mode list. Averaging frequencies across surfaces/sites or taking dissociated-fragment estimates may support screening but must be labeled and tested for sensitivity before quantitative activation/adsorption free-energy claims. Do not treat a successful parser or an empty frequency list as validation of thermochemistry.

Minimum evidence: per-species energy/correction ledger, reference transformation, balanced cycles, correction fit provenance, complete multiplicities and frequency transfer assumptions. See [adsorption-thermochemistry-gates.md](adsorption-thermochemistry-gates.md) for gas/surface standard states and [kinetic-claims-and-barrier-references.md](kinetic-claims-and-barrier-references.md) for barrier identities.

Sources: https://catmap.readthedocs.io/en/latest/tutorials/generating_an_input_file.html ; https://catmap.readthedocs.io/en/latest/tutorials/creating_a_microkinetic_model.html .
