---
title: Infrequent metadynamics kinetics and first-passage validation
source_id: infrequent-metadynamics-rate-validation
source_type: method_paper_plus_maintainer_plus_inferred
status: conditional
workflow: advanced_md free_energy
url: https://arxiv.org/html/2401.14237v2
applicability: specialized rate inference from biased trajectories, not ordinary metadynamics FES analysis
---

# Infrequent metadynamics：速率推断与首次通过时间

Reviewed 2026-10-20: [Blumer, Reuveni and Hirshberg, Short-Time Infrequent Metadynamics, arXiv v2](https://arxiv.org/html/2401.14237v2) describes standard iMetaD assumptions and shows failure under rapid bias deposition or poor CVs in its examples. Its proposed short-time fitting method is a distinct research estimator, not permission to select favorable parts of any trajectory. The preprint version is the reviewed artifact; a later publication/version is not claimed reviewed. [PLUMED 2.9 METAD](https://www.plumed.org/doc-v2.9/user-doc/html/_m_e_t_a_d.html) documents ACCELERATION with well-tempered metadynamics and ACCELERATION_RFILE for continuation; these are PLUMED features, not native VASP tags.

Standard iMetaD rescaling assumes rare escape with suitable basin preparation, approximately Poisson first-passage kinetics and negligible bias in the transition-state region. Slow hill deposition is relative to the transition-path duration and CV performance, not a transferable fixed number of MD steps. An apparently large PACE or a low hill height is not evidence that the transition region was unbiased. Assess alternative pathways, recrossings and hidden-state relaxation; validate sensitivity to deposition settings and coordinate choice.

For each independent first-passage trial, preserve its starting basin preparation, stopping criterion, bias history and elapsed time. Under the stated zero-transition-bias convention the rescaled duration has the form t_unbiased = integral exp(beta*V(s(t),t)) dt, with alpha=t_unbiased/t_biased. Verify the actual method's bias-zero/transition-reference convention. Adding an arbitrary constant to V changes that exponential factor; the freedom to shift a plotted FES is not freedom to shift a kinetic time-rescaling bias. Do not multiply the mean trial duration by an unrelated mean acceleration, use a final FES in place of the time-dependent bias, or concatenate independent trials as one first-passage event. For continuation retain accumulated acceleration/time state as well as hills; restoring only the bias does not restore the estimator ledger.

Examine the rescaled first-passage CDF/survival function, uncertainty in rates and sensitivity to basin definition and initial-state preparation. Independence and adequate event counts matter. A KS p-value above a conventional cutoff means the chosen null was not rejected; it does not prove unperturbed dynamics or correct CVs. If the exponential parameter is estimated from the same data, use a calibration appropriate to that fitted null, such as parametric bootstrap, rather than assuming the fully specified-distribution KS table applies. Account for right-censored runs in a justified survival analysis; dropping trials that never escaped preferentially removes slow events. Do not replace an escape distribution by a count of arbitrary recrossings.

If proposing short-time iMetaD, explicitly declare its assumptions, fitting interval selection, selection sensitivity and uncertainty. Do not rescue a failed standard-iMetaD test by deleting long events and reporting the remaining fit as standard iMetaD. A single-temperature rate is not an Arrhenius activation energy; a free-energy barrier, activation free energy and temperature derivative of a rate are distinct quantities.

Minimum evidence: actual engine/plugin implementation and version; CV and basin definitions; independent preparation and complete event/censoring ledger; time-dependent bias, reference and cumulative rescaling; transition-region/deposition checks; fitted survival model and calibrated uncertainty; estimator/interval declaration. Nothing here requires installing PLUMED or executing VASP in this skill.
