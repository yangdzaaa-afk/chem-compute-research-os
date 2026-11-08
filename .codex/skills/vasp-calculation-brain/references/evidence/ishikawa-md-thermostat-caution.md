---
title: Ishikawa MD teaching examples and thermostat caution
source_type: research_group_note
status: conditional
workflow: aimd
versions: check source snapshot and exact installed VASP/tool build
applicability: conditional guidance for the named workflow
source_id: ishikawa-md-teaching
url: https://github.com/ishikawa-group/vasp-tutorial/blob/main/markdown/english/molecular_dynamics.md
---

Source statements: The Ishikawa group MD lesson introduces NVE/NVT/NpT/NpH ensembles and explains IBRION=0, the MD timestep meaning of POTIM, NSW, TEBEG and TEEND. The teaching examples are short trajectories with illustrative parameter values.

Audit exclusion: its heading describes SMASS=-1 periodic velocity scaling as a Berendsen thermostat. Do not transfer that label or infer a correctly sampled canonical ensemble from it. Use the current VASP thermostat documentation for MDALGO/SMASS compatibility and ensemble meaning. The stated 0.5-2 fs timestep range and SMASS choices are teaching suggestions, not validation for light atoms, reactive dynamics or another temperature.

Derived review checks: record the intended ensemble, thermostat, cell constraints, timestep and equilibration test. Do not treat a 100-step example or reaching the target temperature as sufficient production statistics.

Observed file commit: 31de5256a2bd70f9d533b985e8b56ce8aca8f244. Official cross-check: https://vasp.at/wiki/SMASS and https://vasp.at/wiki/Molecular-dynamics_calculations

