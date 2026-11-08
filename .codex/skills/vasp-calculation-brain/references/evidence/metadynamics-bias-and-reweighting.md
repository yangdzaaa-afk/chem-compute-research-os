---
title: Metadynamics bias provenance, restart and reweighting
source_id: metadynamics-bias-and-reweighting
source_type: official_and_maintainer_plus_inferred
status: conditional
workflow: advanced_md free_energy
url: https://vasp.at/wiki/Metadynamics_calculations
applicability: VASP native metadynamics versus external well-tempered estimators
---

# 元动力学：偏置历史、重加权和续算证据

Reviewed 2026-10-18: [VASP metadynamics calculations](https://vasp.at/wiki/Metadynamics_calculations) and [PLUMED masterclass 21.4, exercises 3–5](https://www.plumed.org/doc-v2.9/user-doc/html/masterclass-21-4.html). Their algorithms and file formats must not be treated as interchangeable.

The VASP page documents ICONST collective variables with STATUS=5, HILLS_H/HILLS_W/HILLS_BIN, CV trajectories in REPORT, evolving bias in HILLSPOT, and initial bias read from PENALTYPOT. Native bias continuation uses the preceding HILLSPOT as PENALTYPOT. Derived provenance gate: a structural/velocity restart alone does not establish bias continuity. Retain the CV definitions/order/units, hill parameters, all bias segments and matching trajectory timestamps. Check changed coordinates or duplicated/missing hills before combining segments. Verify the exact native/external implementation and build rather than importing a PLUMED HILLS-file recipe into native VASP.

The PLUMED exercise distinguishes reweighting with the bias at each trajectory time from a final-bias approach; it teaches the latter with a particular well-tempered trajectory. Derived boundary: do not infer that VASP's documented native metadynamics is well-tempered or use its bias factor relation without implementation evidence. State whether the reconstructed surface comes from bias inversion, a stationary/final-bias approximation or time-dependent reweighting. Bind the formula, temperature/energy units, offset normalization and selected production interval to the actual algorithm. A changing bias is not generally a single equilibrium umbrella: applying exp(beta*V) to an arbitrary transient without checking estimator assumptions is unsupported.

The masterclass uses block-size dependence and deliberately poor CV choices to examine uncertainty and sampling. Derived acceptance: inspect relevant basin transitions, hidden-coordinate mixing, estimates versus accumulated trajectory length, independent bias histories and correlated-block uncertainty with adequate blocks. A smooth FES, many deposited hills or repeated movement along one CV does not certify sampling of orthogonal slow states. Large reweighting factors concentrated on very few frames require an effective-sample-size/weight-degeneracy review; numerical convergence of the estimator alone cannot create unsampled states.

Ordinary biased transition times are not unbiased kinetic rates. Free-energy reconstruction and kinetic inference need separate validation; a specialized rate estimator would require its own bias protocol, assumptions and recrossing/statistical checks. Do not turn hill deposition intervals into residence times.

Minimum evidence: native/external method and version; CV definitions and hill units; continuous HILLSPOT/PENALTYPOT or external bias ledger; aligned production trajectory; estimator and normalization assumptions; block/weight diagnostics; independent-history and hidden-state checks; separate kinetic justification if rates are requested. PLUMED is a method source here, not a new runtime dependency.
