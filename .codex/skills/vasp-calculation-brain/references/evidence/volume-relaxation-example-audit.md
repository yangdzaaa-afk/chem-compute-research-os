---
title: ENCCS volume relaxation example audit and EOS cross-check
source_id: volume-relaxation-example-audit
source_type: author_document
status: conditional
workflow: relax_static convergence elastic
url: https://enccs.github.io/vasp-best-practices/cd_Si_vol_relax/
applicability: variable-cell relaxation, tutorial parameter screening and final static energy
---

# 变胞教程的可迁移经验与示例错误

Evidence: user-supplied transcription of ENCCS “cd Si volume relaxation”, supplied 2026-10-18. This is not an independently fetched full ENCCS site. Cross-check: official [ENCUT](https://www.vasp.at/wiki/index.php/ENCUT), locally archived revision oldid=26956; [Volume relaxation](https://www.vasp.at/wiki/index.php/Volume_relaxation). Also read [elastic-and-pulay-stress.md](elastic-and-pulay-stress.md) and [restart-state-provenance.md](restart-state-provenance.md).

The supplied example writes `ENMAX=240` in INCAR, while the official documentation specifies `ENCUT` as the plane-wave cutoff and describes ENMAX as the POTCAR recommendation. Flag this source-example ambiguity/error explicitly. Do not silently interpret that line as proof that ENCUT=240 eV was used. Inspect interpreted cutoff in returned output and actual POTCAR metadata; write an explicit converged ENCUT in a new proposed input. The numerical 240 eV, 11×11×11 mesh and a=5.4687 Å belong to the Si example and are not universal defaults or validation targets.

The transferable experiment compares an EOS minimum with direct ISIF=3 optimization, then checks changes after restarting from CONTCAR and increasing cutoff/precision. Energy convergence alone does not establish stress/lattice convergence. Approximately 1.3 times the largest POTCAR ENMAX is a possible starting test, not an acceptance threshold. Converge the target stress/lattice/relative energy with respect to cutoff, k sampling and smearing. Compare EOS and relaxation under consistent electronic, pressure and structural assumptions; disagreement is a diagnostic, not automatic proof that one algorithm is wrong.

NSW=15 limits ionic steps and does not establish convergence. EDIFFG<0 sets a force stopping criterion; cell/stress accuracy and desired external pressure still require explicit assessment. An unchanged second restart alone cannot rule out a persistent Pulay bias. Select basis refresh versus exact constant-basis continuation by purpose, rather than prescribing one ISTART for all restarts.

For final comparable energies/DOS, obtain a static calculation on the accepted relaxed geometry with settings appropriate to that observable. The tutorial's recommendation does not mean all intermediate relaxation energies are unusable: they remain diagnostic evidence, and any reuse for quantitative comparison requires an explicit consistency/accuracy justification. Do not infer static convergence merely because CONTCAR exists.

Minimum returned evidence: actual interpreted ENCUT, potential identities/recommendations, final forces/stress and stopping reason, cutoff/k-point sensitivity, restart/EOS comparison conditions and final static provenance. Cluster copy/submission commands, licensed POTCAR paths and GUI launches in the tutorial are not execution instructions for this skill.
