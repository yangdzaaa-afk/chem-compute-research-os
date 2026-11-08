---
title: Reviewed VASP machine-learned force-field training evidence
source_type: official
status: official_guideline
workflow: mlff aimd
versions: VASP MLFF build and exact version scoped
applicability: on-the-fly training, active learning, prediction validation
url: https://vasp.at/wiki/Best_practices_for_machine-learned_force_fields
---

The official MLFF guidance emphasizes that training, retraining, testing, and application need explicit monitoring. Training data should cover the environments that will be sampled; surfaces, bulk, oxidation states, and other chemically distinct environments may need separate treatment or species labels. A force field should be assessed with held-out configurations and monitored Bayesian/error indicators before long prediction-only trajectories.

Do not interpret a low training error as transferability. Preserve the training database provenance, phase/structure coverage, held-out errors for energy/forces/stress, extrapolation indicators, retraining events, and the exact MLFF/VASP version. For MLFF MD, the trajectory acceptance criteria include physical geometry, temperature/energy behavior, and model uncertainty, not only successful execution.

Source: https://vasp.at/wiki/Best_practices_for_machine-learned_force_fields
