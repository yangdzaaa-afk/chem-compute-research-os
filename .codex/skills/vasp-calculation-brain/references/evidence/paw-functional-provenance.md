---
title: PAW/POTCAR functional provenance and metadata audit
source_type: official_guideline
status: official_guideline
workflow: input_audit electronic_settings relax_static hybrid dispersion_meta_gga response
versions: VASP 6.x; verify exact functional and PAW release
applicability: POTCAR/POSCAR pairing, PAW family consistency, ENMAX metadata, meta-GGA and hybrid setup
source_id: vasp-paw-functional-provenance
url: https://vasp.at/wiki/Preparing_a_POTCAR
tags: POTCAR PAW TITEL LEXCH ENMAX ENMIN ZVAL PBE PBE_54 meta-GGA LASPH hybrid _pv _sv functional provenance
---

## What to record

- `POTCAR` is an input dependency, not a cosmetic file. Read metadata from the user's licensed local installation: `TITEL`, element order, exchange-correlation label, valence count (`ZVAL`), `ENMAX/ENMIN`, PAW family, and any `_pv`, `_sv`, or similar suffix. This skill never copies or distributes POTCAR contents.
- `TITEL` identifies the PAW type, reference functional family, element, and potential variant. The element name alone does not identify the valence treatment or transferability domain.
- `LEXCH` records the functional used when the PAW dataset was generated. It does not by itself override the functional selected in `INCAR`; comparisons must record both the calculation functional and the PAW metadata.
- Keep the same ordered PAW family across structures whose energies, forces, adsorption energies, defect formation energies, or reaction barriers are compared. A silent change from a standard to a semicore (`_pv`/`_sv`) potential changes the reference and valence model.

## Method-specific gates

- Choose PAW datasets suitable for the target functional. Meta-GGA calculations require PAW data suited to meta-GGA when the functional depends on the kinetic-energy density; deorbitalized meta-GGAs have a different documented boundary. Check `METAGGA`, `LASPH`, and exact VASP version together.
- Hybrid, response, and spin/DFT+U calculations inherit the PAW family and valence-space choices. Do not compare a hybrid or U result against a PBE result with a different potential family and call the difference a method effect.
- `ENMAX` is a metadata-derived starting scale for cutoff tests, not a universal converged `ENCUT`. For variable-cell work, test stress and lattice quantities, not only total energy.
- Verify POSCAR species order against the concatenated POTCAR order and verify that every restart/child calculation retains the same functional, PAW family, valence model, and element ordering unless the change is an explicit method variable.

## Acceptance evidence

Return a metadata-only POTCAR ledger, POSCAR/POTCAR order check, functional and PAW-family identity, valence/suffix choices, `ENMAX`-based cutoff test plan, and any method-specific gate (`METAGGA/LASPH`, hybrid, U/J, response). Mark comparisons conditional when the producer and consumer PAW provenance is incomplete.

## Boundary

This card audits provenance and model compatibility. It does not choose a universal potential, distribute POTCAR files, or certify a calculation from `TITEL`/`ENMAX` alone.

Sources: https://vasp.at/wiki/Preparing_a_POTCAR ; https://vasp.at/wiki/POTCAR ; https://vasp.at/wiki/TITEL ; https://vasp.at/wiki/LEXCH ; https://vasp.at/wiki/METAGGA
