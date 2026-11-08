---
title: Reviewed hybrid-functional band-path restart evidence
source_type: official
status: official_guideline
workflow: hybrid bands response
versions: VASP 6 KPOINTS_OPT/HFRCUT behavior; verify exact version and known issues
applicability: HSE/PBE0 band structures, regular meshes plus zero-weight paths
url: https://vasp.at/wiki/Band-structure_calculation_using_hybrid_functionals
---

Hybrid band structures require a converged regular k-point calculation and a separate path specification. The official workflow uses the regular mesh in `KPOINTS` and the high-symmetry path in `KPOINTS_OPT` (or zero-weight path points under the documented conditions), with a compatible `WAVECAR`/restart strategy. Do not treat a plain PBE band-path calculation as an HSE result.

Record the exchange functional, screening/range separation, k mesh, path generator, `HFRCUT`, restart files, and VASP version. The VASP known-issues page records version-scoped Coulomb-divergence and symmetry caveats for hybrid band paths; for older builds, recalculate path quantities with the recommended symmetry/restart procedure and audit the exact build before reusing results.

Converge the band gap and relevant band extrema against the regular mesh, empty states and exact-exchange settings. A path that plots successfully is not evidence that the self-consistent hybrid reference or Coulomb singularity treatment is correct.

Source: https://vasp.at/wiki/Band-structure_calculation_using_hybrid_functionals ; https://vasp.at/wiki/Known_issues
