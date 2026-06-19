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
