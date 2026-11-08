---
title: Coverage, average versus incremental adsorption energies and interaction model screening
source_id: coverage-and-adsorption-energy-definitions
source_type: maintainer_project_plus_inferred
status: conditional
workflow: surface free_energy
url: https://catmap.readthedocs.io/en/latest/topics/including_adsorbate_adsorbate_interactions.html
applicability: coadsorption, site occupation, differential energies and coverage-dependent barriers
---

# 覆盖度、平均与增量吸附能

CatMAP's interaction tutorial, reviewed 2026-10-18, warns that its interface is evolving, several examples are lightly tested, and the old first-order interaction instructions are deprecated. Its later warning recommends a second-order model and careful inspection of integral/differential fits, with possible fitting instabilities. Do not copy an earlier tutorial formula/API as an endorsed current production model or repeat its broad claims about uniqueness of ideal-model steady states as a general theorem.

Derived energy bookkeeping for one adsorbate reservoir with chemical potential μ: average adsorption free energy at n is [G(n)−G(0)−nμ]/n; incremental adsorption free energy is G(n)−G(n−1)−μ. Electronic-energy analogues have the same structure with the declared electronic reference. These differ when lateral interactions, reconstruction or ordering matter. A finite DFT difference approximates an insertion/change between specified configurations; it is not automatically a continuum derivative or a thermal chemical potential. Enumerate alternative arrangements at a given coverage and distinguish relaxed ground-state envelopes from configurationally averaged free energies.

Declare coverage denominator: adsorbates per area, per surface atom, per primitive cell or occupied sites. Multi-dentate species can occupy multiple sites, and software may normalize its plotted coverage differently; do not infer molecule count or physical monolayers from a reported number alone. Record cell area, adsorbate count, site inventory and coadsorbates. Changing lateral cell size changes both image separation and coverage unless the construction keeps coverage fixed. Distinguish a dilute-coverage convergence experiment from a finite-coverage physical question.

For mixtures, compute/justify cross interactions and competing arrangements, not just isolated single-species trends. If using an interaction free-energy model, check that chemical potentials derive consistently from a common free energy and that fits reproduce both integral and incremental data where available. A low residual in one energy definition does not validate the other. Do not transfer a barrier correction independently of endpoint and TS interaction assumptions; inspect forward/reverse consistency. CatMAP's model warning supports careful source screening, not a demand to install CatMAP or impose its particular model universally.

Minimum evidence: coverage/site convention, structures/orderings and counts, identical electronic/reference conventions, explicit average/incremental definition, cross-species data, fit uncertainty and finite-size versus physical-coverage separation. Keep configurational entropy and lateral interaction energies distinct from already included terms.
