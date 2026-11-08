---
title: DFPT dielectric, Born-charge, and piezoelectric response
source_type: official_guideline
status: official_guideline
workflow: response phonon elastic polarization
versions: VASP 6.x; verify exact build and backend, especially LCALCEPS
applicability: static dielectric tensor, Born effective charges, ionic response, and piezoelectric tensors
source_id: vasp-dfpt-dielectric-born-piezo
url: https://vasp.at/wiki/Electric_field_response_from_density-functional-perturbation_theory
tags: LEPSILON LCALCEPS LPEAD Born effective charges piezoelectric dielectric tensor ionic contribution electronic contribution OUTCAR
---

## Workflow boundary

VASP's electric-field DFPT route computes linear response quantities around a declared ground state. `LEPSILON=.TRUE.` selects the Sternheimer response route; `LCALCEPS=.TRUE.` is a separate finite-difference/electric-field route and must not be treated as an interchangeable cosmetic switch. Record the exact route and build.

The ion-clamped dielectric tensor, Born effective charges, and ion-clamped piezoelectric tensor are distinct outputs. Ionic contributions require the documented force-constant/internal-strain route (for example the appropriate `IBRION` settings) and must be added and reported separately from the electronic contribution.

## Acceptance checks

- Start from a converged insulating ground state and state the k mesh, functional, PAW family, cutoff, smearing, symmetry, and structural constraints. A response tensor is not validated by a successful SCF exit alone.
- Inspect the named `OUTCAR` blocks for the macroscopic dielectric tensor, cumulative Born effective charges, piezoelectric tensor, and ionic contributions. Preserve tensor units, axes, and whether local-field effects are included.
- Check tensor symmetry, acoustic-sum-rule behavior, charge neutrality, and convergence with respect to k points, cutoff, electronic tolerance, and any finite-difference field or displacement amplitude.
- For phonons, LO–TO splitting, or non-analytic corrections, retain the dielectric/Born provenance and the q-point convention. Do not substitute a neutral-cell acoustic-sum-rule assertion for a charged-cell validation; charged systems have a separate known-issue boundary.
- If a GPU/OpenACC or older executable is used, check the version-specific Born-charge issue and compare the affected observable against a fixed CPU or known-good backend when the exact build is uncertain.

## Boundary

This card guides response selection and evidence review. It does not infer dielectric accuracy from a single tensor or provide a universal cutoff/k-point recipe.

Sources: https://vasp.at/wiki/Electric_field_response_from_density-functional_perturbation_theory ; https://vasp.at/wiki/LEPSILON ; https://vasp.at/wiki/LCALCEPS

