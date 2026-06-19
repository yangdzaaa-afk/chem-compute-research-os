# 05 Domain Model

## Core entities

```text
ResearchQuestion
Hypothesis
Campaign
TaskGraph
CalculationTask
EnginePlugin
RunnerProfile
ComputeAuthorization
ComputeRun
Artifact
ArtifactReceipt
ProvenanceEvent
EvidenceRecord
GateResult
Claim
ReviewDecision
KnowledgeNode
KnowledgeEdge
MethodProfile
Dataset
ModelArtifact
```

## Identity rules

Every durable entity receives a stable ID:

```text
rq_*
hyp_*
camp_*
task_*
run_*
art_*
evt_*
evd_*
gate_*
claim_*
method_*
dataset_*
model_*
```

IDs are not file paths. File paths are mutable local implementation details. Durable references must use entity IDs and artifact IDs.

## CalculationTask

A `CalculationTask` defines desired scientific work, not how a particular machine runs it.

Required fields:

- task ID
- engine family
- method profile ID
- input structure or dataset references
- requested properties
- expected outputs
- validation gates
- resource class
- priority
- campaign/hypothesis links

## ComputeRun

A `ComputeRun` is one execution attempt of a task.

Required fields:

- run ID
- task ID
- plugin ID
- runner profile ID
- compute authorization ID
- command or submission descriptor
- environment fingerprint
- start/end timestamps
- status
- produced artifact IDs
- failure record if any

## ArtifactReceipt

An artifact receipt proves what was stored.

Required fields:

- artifact ID
- URI
- content hash
- byte size
- media type
- logical role
- producing run/event
- parser/analyzer version if derived

## EvidenceRecord

Evidence binds artifacts, parsed results, gates, and source quality to a scientific claim.

Required fields:

- evidence ID
- claim ID or hypothesis ID
- source artifact IDs
- extraction method
- gate results
- confidence statement
- limitations

## Claim

A claim is never just text. It is a versioned proposition with evidence and decision state.

States:

```text
draft
under_review
accepted
rejected
superseded
needs_more_evidence
```
