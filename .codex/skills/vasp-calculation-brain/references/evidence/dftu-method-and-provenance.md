---
title: DFT+U method choice, U/J provenance, and state comparison
source_type: official_guideline
status: official_guideline
workflow: spin_u_soc occupation_matrix_control defect response relax_static
versions: VASP 6.x; verify exact implementation and restart behavior
applicability: localized d/f electrons, magnetic order, defect states, and DFT+U comparisons
source_id: vasp-dftu-method-provenance
url: https://vasp.at/wiki/Category:DFT%2BU
tags: DFT+U LDAU LDAUTYPE LDAUL LDAUU LDAUJ LMAXMIX occupation matrix MAGMOM magnetism U J double counting
---

## Method choice

DFT+U is a model correction for localized d/f states, not a universal post-processing switch. `LDAUTYPE` changes the functional form and double-counting treatment; in Dudarev's commonly used variant the physically relevant parameter is `U-J`, whereas other variants use U and J differently. State the chosen flavor explicitly.

The values of `LDAUU` and `LDAUJ` must have a declared provenance: linear-response calculation, literature protocol for the same chemical environment, or a calibrated model. A value copied from a different functional, PAW family, oxidation state, or magnetic state is not automatically transferable.

## State-search and restart gates

- Record `LDAU`, `LDAUTYPE`, `LDAUL`, `LDAUU`, `LDAUJ`, `LMAXMIX`, spin initialization, magnetic order, symmetry, and the final local moments/occupations.
- Treat magnetic order and occupation/localization as a multi-start state-search problem when competing minima are plausible. Compare matched structures and numerical settings; a single converged state is not proof of the ground state.
- For d/f systems and fixed-density band paths, verify that the producer `CHGCAR` retained the needed on-site occupancies (`LMAXMIX`); changing the consumer setting cannot reconstruct information omitted by the producer.
- Preserve the parent structure and restart files. Changing `MAGMOM`, `ICHARG`, `ISTART`, or symmetry can change the state identity even when the total energy looks smooth.
- Version-specific EDWAV/orthogonality, `LRPAFORCE`, constrained-occupation, and GPU issues require the exact executable identity and a scoped alternate check.

## Acceptance evidence

Return the U/J source and units, method flavor, final occupations and local moments, energy differences between tested states, structural differences, convergence evidence, and any build-specific workaround. Label the result conditional if U/J transferability or state identity remains unresolved.

Sources: https://vasp.at/wiki/Category:DFT%2BU ; https://vasp.at/wiki/LDAUTYPE ; https://vasp.at/wiki/LDAUU ; https://vasp.at/wiki/LDAUJ

