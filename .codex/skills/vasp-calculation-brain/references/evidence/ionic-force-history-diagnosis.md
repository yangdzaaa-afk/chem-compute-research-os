---
title: Ionic force oscillations and nonmonotonic relaxation diagnosis
source_id: ionic-force-history-diagnosis
source_type: official_plus_inferred
status: conditional
workflow: convergence relax_static output_assessment
url: https://vasp.at/wiki/Structure_optimization
applicability: structural optimization force histories, not AIMD equilibration or finite-displacement residual forces
---

# 最大力跳升、非单调优化与诊断

Reviewed 2026-10-20: [Structure optimization](https://vasp.at/wiki/Structure_optimization) describes conjugate-gradient trial/corrector steps and algorithm-dependent POTIM sensitivity; [EDIFFG](https://vasp.at/wiki/EDIFFG) distinguishes positive energy-change and negative force stopping criteria and excludes MD. These sources do not promise a monotonically decreasing maximum force. Derived explanation: descending energy does not mathematically require a decreasing maximum gradient norm; the atom carrying the largest force can change between steps.

First confirm this is ionic relaxation, its actual IBRION/POTIM/EDIFFG/NSW and effective electronic settings, cell freedom and active-coordinate projection. Read only complete force blocks and bind their ionic-step identifiers and geometry; partial live output or displaced phonon force blocks are not equilibrium residuals. Separate optimizer termination, last electronic convergence, residual force and target chemical identity. With constraints, do not confuse forces on frozen atoms with the residual forces driving active motion. Use the documented Cartesian force-context observer from reaction-state-audit.md when applicable.

Derived diagnostic sequence: examine a bounded history of energy, active maximum force, its atom/direction/role, electronic iterations and step displacements. Compare consistent accepted/trial/corrector stages where identifiable. A single larger value is not a reason to restart or tighten all settings; a single smaller value does not establish a convergence trend or remaining runtime. Persistent large oscillations or stagnation warrant checking step/line-search behavior, poor starting contacts, slow substrate reconstruction, spin/occupation switches and force noise. POTIM is an optimizer scale here, not an MD timestep. Use documented trialstep information in context; no universal POTIM or fixed number of steps guarantees a cure.

Track target bonds, proton destinations, adsorption site and frozen coordinates alongside force history. A stretching target bond with force concentrated on those atoms needs structural diagnosis, not merely an algorithm explanation. Dissociation may be a legitimate competing state, but it cannot retain an intact-species label automatically. Full-substrate relaxation can take longer because more coordinates move; this does not prove collapse or justify silently freezing the substrate. Changing constraints changes the model and its comparability.

Check SCF convergence across the relevant completed steps, not just the final tail. Reaching EDIFF weakens a simple SCF-failure explanation but does not independently establish sufficiently accurate forces. Where noise is plausible, compare forces at the same fixed geometry with controlled electronic/numerical changes before expensive trajectory restarts. A version-specific EDWAV or magnetic-U workaround is evidence only when build, method and observed error match; force oscillation alone is not that diagnosis. Preserve existing valid candidates and stop criteria rather than reflexively rebuilding a whole path.

Minimum evidence: version/build and optimizer; complete step-linked energies/forces; active Cartesian projection and role mapping; maximum-force atom history; SCF records; bond/proton/site history; explicit symptom hypothesis and cheapest distinguishing check. Give trend uncertainty and no fabricated completion percentage. This card provides diagnosis and handoff, not scheduler actions. `scripts/review_runtime.py forces --target <eV/A> f1 f2 ...` gives a bounded classification (oscillation without progress, persistent vs single spike, stall, slow-but-monotone with projected steps); it is a trigger for this diagnosis, not a replacement.
