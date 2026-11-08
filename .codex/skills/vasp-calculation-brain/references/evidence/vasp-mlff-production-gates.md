---
title: VASP MLFF production and extrapolation gates
source_type: official_guideline
status: official_guideline
workflow: mlff aimd
versions: VASP 6.x
applicability: native MLFF training, refit, selection, and prediction-only runs
source_id: vasp-mlff-production-gates
url: https://vasp.at/wiki/Best_practices_for_machine-learned_force_fields
tags: MLFF ML_MODE ML_CTIFOR ML_ICRITERIA ML_LOGFILE extrapolation spilling held-out validation
---

## Evidence status

This is a condensed audit of the official VASP MLFF best-practices page. The
page itself cautions that coverage and monitoring remain system-dependent.

## Transferable decision rules

- Keep the reference functional, PAW family, cutoff, k-point strategy, and
  electronic convergence fixed between training, continuation, refit, and
  production. A changed reference potential is a new model, not a continuation.
- Do not use `MAXMIX > 0` by default during on-the-fly MLFF training. VASP notes
  that long MLFF segments can make a stale charge-mixing history unreliable.
  Treat any local workaround as version/build dependent.
- Define the deployment domain before training: phases, volumes, strains,
  surfaces, oxidation states, defects, temperatures, and magnetic states. A
  low training error does not establish transferability outside that domain.
- Use held-out structures and inspect both prediction errors and the spilling or
  Bayesian error indicators. A high spilling factor is an extrapolation warning;
  it is not a proof of a particular physical failure.
- For `ML_MODE=run`, require a prior applicability check and model/database
  hashes. Prediction-only mode does not collect missing reference structures.
  For refitting or reselection, retain the selected-configuration count and
  the `ML_LOGFILE` error history.
- For variable-cell training, account for the fixed PAW basis and Pulay stress;
  for surfaces or isolated molecules, do not train stress as if vacuum carried
  a physical bulk stress.

## Required returned evidence

### Fast prediction error semantics

Official ML_LFAST documentation checked 2026-10-16:
https://vasp.at/wiki/ML_LFAST . Fast descriptors require a corresponding refit;
ML_MODE=refit normally sets ML_LFAST, and ML_MODE=run uses the resulting fast
model. In the fast version **no Bayesian error estimation is available**.
Record the actual model/refit and fast-mode state. Spilling or other diagnostics
must retain their own definition; do not label them Bayesian uncertainty.
For prediction-only fast runs, require held-out reference tests and a declared
deployment domain; absence of a Bayesian warning cannot establish reliability.

Return VASP version/build, reference settings, `ML_MODE` and model hash,
training/validation/test split, energy/force/stress errors, uncertainty or
spilling history, retraining events, and the structures/conditions actually
sampled. Stop or retrain when the trajectory leaves the declared domain.

## Source

- VASP Wiki: https://vasp.at/wiki/Best_practices_for_machine-learned_force_fields

