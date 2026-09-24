# 11 Scientific Workflow Contract

## Purpose

Scientific workflows may be redesigned systemically. This document defines how redesign is governed so that scientific choices remain explicit, testable, and reviewable.

## Method profiles

A method profile is a versioned scientific configuration. It must include:

- profile ID
- engine family
- task type
- intended use
- input assumptions
- software assumptions
- parameters
- convergence criteria
- validator gates
- known limitations
- recommended citations or documentation sources
- owner/reviewer

## Scientific decision admission

`chem_compute_campaign.scientific_decision.v1` is the campaign-owned contract between selected workflow scoring and ResearchDecisionPackage compilation.

- Callers must provide explicit `MethodDecisionModel`, `ModelingDecisionModel`, and `ParameterDecisionSetModel` objects.
- Selected and rejected method profiles must use numeric `.vN` versions.
- Decision admission must bind the selected workflow, method profile, model assumptions, parameter domain/values, and source records before creating the aggregate decision.
- The selector must not choose the first candidate method, hard-code parameter values, synthesize evidence, or create rule/default parameter-source records.
- Missing parameter authority, unresolved modeling choices, or explicit approval requirements block real execution and final-input compilation.
- Copied Pydantic objects must be reconstructed and revalidated at decision and package-compilation trust boundaries.

This contract is local decision-admission evidence only. It does not approve a final input, compile the evidence/recovery-complete executable TaskGraph mainline, authorize execution, validate science, release a claim, or promote a capability.

## Evidence-bound TaskGraph admission

Before executable planning, `ResearchDecisionPackageModel` must be bound to explicit source routes, captured decision sources, evidence packages and records, recovery refs, provenance refs, and a canonical evidence-binding digest. Only this evidence-bound form may enter `chem_compute_campaign.research_decision_task_graph.v2`, which retains each scientific decision's authority ref, version, and content digest.

An unbound package, copied or tampered package, raw `CampaignSpec`, or handwritten domain-node mapping must fail closed. The resulting typed TaskGraph retains complete decision, evidence, recovery, and provenance refs on every node, marks only the engine task plan executable, and remains neither final-input approval nor execution approval.

## Structure and molecule normalization

Before compute planning, structures must be normalized with explicit records for:

- atom identity
- coordinates
- cell/periodicity
- charge
- spin multiplicity
- conformer/protomer state
- atom mapping where applicable
- source artifact
- transformation history

## Calculation families

The Research OS must support these families through plugins:

```text
quantum_periodic      VASP and future periodic engines
quantum_molecular     Gaussian and future molecular quantum engines
molecular_dynamics    MD engines
machine_learning      training/inference/active-learning engines
literature            source ingestion and evidence extraction
knowledge             memory, claims, hypotheses, retrieval
```

## Cross-engine scientific flow

A campaign may compose engines, for example:

```text
hypothesis -> literature evidence -> candidate generation -> cheap screening
-> quantum calculation -> MD stability/sampling -> ML model update
-> uncertainty-driven next candidates -> claim review
```

This is an architecture pattern, not a fixed phase plan. The DAG planner decides the concrete workflow from the campaign spec and route policy.

## Scientific validation gates

Gates must be explicit for:

- input validity
- method applicability
- convergence
- numerical sanity
- physical sanity
- reproducibility
- source quality
- claim support

## Redesign control

A scientific redesign requires:

- updated method profile
- updated validation gates
- updated tests or benchmark fixture
- update to execution registry
- ADR if it changes cross-engine architecture or default campaign behavior
