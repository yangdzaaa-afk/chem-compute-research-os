---
title: AIMD output sampling and equilibration case report
source_type: community_case
status: reported_guideline
workflow: aimd diagnostics
versions: VASP 6.x forum report; verify current tags
applicability: choosing output cadence and identifying an equilibrated production window
source_id: vasp-forum-md-18455
url: https://vasp.at/forum/viewtopic.php?t=18455
---

A VASP forum discussion of molecular dynamics emphasizes that the early trajectory should be inspected for equilibration, for example by tracking structural observables such as pair-correlation functions over time. It distinguishes equilibration from collecting statistics from a production segment. This is community guidance, not a universal equilibration test: use an observable relevant to the material and scientific question.

Ask for time-resolved temperature, energy, volume/pressure where applicable, and one or more target structural/dynamical observables; state the equilibration discard and production window. Sampling frequency and trajectory length should support the property being estimated. A stable temperature trace alone does not establish equilibrated structural or transport statistics.

Source: https://vasp.at/forum/viewtopic.php?t=18455

Boundary: no VASP execution, trajectory parsing, or scheduler activity is part of this case.
