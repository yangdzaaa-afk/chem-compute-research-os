---
title: pyGWBSE staged convergence and provenance
source_type: method_paper
status: reported_guideline
workflow: gw bse bands response
versions: VASP workflow; exact tags and supported builds must be checked
applicability: high-throughput GW-BSE and Wannier-interpolated quasiparticle bands
source_id: pygwbse-paper
url: https://doi.org/10.1038/s41524-023-00976-y
---

The pyGWBSE paper describes an automated multi-step GW-BSE workflow with explicit convergence tests for parameters that control quasiparticle and excitonic properties, plus optional Wannier90 interpolation and metadata capture. The transferable lesson is the staged dependency graph: establish a reproducible DFT reference, converge the GW ingredients, then construct and validate BSE spectra; do not compare a spectrum while silently changing the reference mesh, empty-band count, dielectric-matrix settings, or frequency treatment.

Use the paper as workflow evidence, not as a universal parameter recipe. The exact VASP version, PAW data, functional, k mesh, `NBANDS`, response cutoffs, frequency grid, spin/SOC treatment, and Wannier disentanglement window must be recorded and independently converged for the target observable. Store intermediate provenance so a failed stage can be diagnosed without rerunning unrelated stages.

Source: https://www.nature.com/articles/s41524-023-00976-y ; https://github.com/cmdlab/pyGWBSE

Boundary: no pyGWBSE, Wannier90, VASP, scheduler, or workflow engine is bundled into this skill.
