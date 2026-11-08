---
title: AMSET DFPT and hybrid-functional response boundary
source_type: maintainer_project
source_id: amset-dfpt-hybrid-boundary
status: conditional
workflow: transport response phonon elastic
versions: AMSET/VASP interface and exact VASP build scoped
retrieved_at: 2026-10-25
url: https://hackingmaterials.lbl.gov/amset/inputs/
applicability: dielectric constants, polar phonons, deformation potentials and transport inputs
---

AMSET's input guidance requires a tight relaxed structure and separates the calculations for elastic constants, deformation potentials, dielectric response and polar phonon inputs. It states that standard DFPT cannot be used with hybrid exchange-correlation functionals in this workflow; `LCALCEPS` with the appropriate finite-difference route is the documented alternative for the named interface.

For polar transport, Born effective charges, the high-frequency dielectric tensor and the non-analytical correction must be tied to the same structure, functional and coordinate convention. For deformation potentials, use both contraction and expansion around the reference cell and preserve the core-level alignment convention. A converged total energy or a single dielectric tensor is not enough to establish converged mobility or scattering rates.

Record the target transport observable, functional, exact VASP/AMSET versions, response route, strain amplitudes, k mesh, wavefunction provenance and polar-phonon inputs. If the installed executable does not support the requested route, leave a blocking compatibility unknown rather than silently substituting a different response model.

Source: https://hackingmaterials.lbl.gov/amset/inputs/ ; https://www.vasp.at/wiki/index.php/LCALCEPS

Boundary: AMSET's command and parameter examples are interface-specific and do not override the current VASP version documentation.
