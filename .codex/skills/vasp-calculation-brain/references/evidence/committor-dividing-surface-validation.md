---
title: Committor validation of a finite-temperature dividing surface
source_id: committor-dividing-surface-validation
source_type: method_paper_plus_maintainer_plus_inferred
status: conditional
workflow: advanced_md neb free_energy
url: https://pmc.ncbi.nlm.nih.gov/articles/PMC3981481/
applicability: finite-temperature reaction coordinates and transition-state ensembles; not a mandatory test for every static saddle
---

# Committor：分界面与反应坐标的验证

Reviewed 2026-10-20: [SOMA string-method paper, section 3.1.2](https://pmc.ncbi.nlm.nih.gov/articles/PMC3981481/) defines the committor as the probability of reaching one metastable basin before the other, and tests multiple configurations at candidate surfaces using independent unbiased trajectories with randomized Maxwell-Boltzmann velocities. Its transition-state ensemble has a per-configuration committor distribution concentrated near 0.5. Its peptide timescales, temperature, trajectory counts and force field are examples, not VASP prescriptions. [PLUMED COMMITTOR](https://www.plumed.org/doc-v2.9/user-doc/html/_c_o_m_m_i_t_t_o_r.html) documents a basin monitor that can stop a trajectory at a basin; that action alone does not estimate the probability distribution.

Derived scope: distinguish a static potential-energy saddle (stationary point and relevant unstable mode), a maximum of a projected PMF, and a finite-temperature dynamical dividing surface. A converged NEB/dimer saddle does not by itself validate a liquid/interface reaction coordinate at finite T. Conversely, do not require expensive committor shooting to accept every ordinary static saddle calculation. Use it when the requested claim concerns reaction-coordinate adequacy, transition-state ensembles or dynamical pathways and the missing evidence matters.

Specify nonoverlapping reactant A and product B basins, their chemical/structural definitions and first-hitting criterion. For a configurational committor q_B(x), state the distribution of momenta and any thermostat/randomness being averaged over. Fully deterministic phase-space evolution from one fixed (x,p) has one outcome, not a probability estimate from repeated identical launches. Remove sampling restraints and history-dependent bias for unbiased shooting while preserving the physical Hamiltonian, temperature convention and legitimate holonomic constraints. Do not confuse removing an artificial bias with changing the intended physical ensemble.

For each independently sampled configuration on the candidate surface, launch an ensemble of independent trials under the declared dynamical model. Retain outcomes A/B/unresolved and first-hitting times, including timeouts. Report per-configuration hit counts and binomial uncertainty, then inspect the distribution across configurations. A pooled 50:50 outcome can be produced by half the configurations having q_B near zero and half near one; it does not establish a surface near q_B=0.5. Finite trials broaden even a good surface's estimated distribution; no universal trajectory count or width threshold applies. Treat timeouts as unresolved, not automatically reactant outcomes or discarded failures; investigate longer observation and basin sensitivity before computing an uncensored estimate.

Inspect hidden solvent/proton/site states when a proposed CV surface has broad or multimodal committor values. Basin-monitor stride must resolve first entry; sparse sampling can miss a brief visit. Where several products compete, define competing first-hit outcomes rather than silently reducing the problem to an exhaustive two-state model. A successful committor test does not supply an absolute kinetic prefactor or establish a globally unique pathway.

Minimum evidence: physical claim and dynamical model; basin/CV definitions and monitoring stride; sampled surface configurations with provenance; velocity/random-seed protocol; bias removal and remaining constraints; per-configuration A/B/unresolved counts and uncertainty; observation-time and basin sensitivity. Execution belongs to external tools; this card defines the scientific handoff.
