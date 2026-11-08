---
title: MLFF metadynamics extrapolation and failure boundaries
source_id: mlff-metadynamics-failure-boundaries
source_type: official_tutorial_plus_inferred
status: conditional
workflow: advanced_md mlff
versions: tutorial-specific; verify installed VASP build
url: https://vasp.at/wiki/Using_metadynamics_to_train_a_machine-learned_force_field
applicability: VASP native metadynamics used to explore and expand an MLFF training domain
tags: MLFF metadynamics SFF spilling factor ML_LOGFILE HILLSPOT PENALTYPOT extrapolation
---

# MLFF 元动力学：训练域外推与失效边界

Reviewed 2026-10-24 against the VASP Wiki tutorial [Using metadynamics to train a machine-learned force field](https://vasp.at/wiki/Using_metadynamics_to_train_a_machine-learned_force_field) and the [MLFF production guidance](https://vasp.at/wiki/Best_practices_for_machine-learned_force_fields). The tutorial's molecule, hill heights, thresholds and run lengths are examples, not universal VASP settings.

Use the spilling-factor (`SFF`) history in `ML_LOGFILE` together with energy/force errors and the actual structures to identify when a trajectory leaves its trained domain. In the documented tutorial, `sfmax` reaching 1 marks configurations outside the learned region and the resulting trajectory is no longer physically meaningful. Treat this as a tutorial-scoped failure indicator, not a universal threshold for every model/build. A high SFF is a warning to stop and investigate, not proof of a specific chemical event.

Structures collected before model failure may be candidates for reference calculations and retraining, especially near a newly explored state or transition region. They are not automatically valid training labels: verify geometry, SCF convergence, chemical identity, and reference settings first. Do not treat configurations generated after the model has lost physical validity as reliable samples. Likewise, bias hills deposited after that point must not silently be carried into a later run as a valid history. Align every retained bias segment with the valid trajectory interval and the model/database version that generated it.

The tutorial suggests reducing hill height for its particular MLFF exploration. Do not copy that numerical reduction as a general remedy. First check whether the collective variables represent the event, whether the model covers the environments being entered, and whether held-out reference tests support the intended domain. A smaller bias may delay extrapolation without repairing missing training coverage.

## Minimum returned evidence

- VASP version/build, MLFF mode, model/database hashes, reference method and training-domain description.
- Time-aligned `SFF`, energy/force error, structure and bias/hill histories.
- Exact point at which the model becomes unreliable and whether post-failure frames/hills were excluded.
- SCF-validated reference labels and held-out errors for any retraining set.
- A declared stop/retrain decision; a stable-looking trajectory or successful restart is not model validation.

