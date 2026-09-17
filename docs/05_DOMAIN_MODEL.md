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
EvidenceLedger
GateResult
Claim
ClaimReleasePolicy
ClaimReleaseDecision
ReviewDecision
ScientificRuleKernel
ReferenceState
RepairAttempt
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
- evidence level
- claim eligibility

Evidence levels classify what the record is allowed to support:

```text
literature_background
fixture
dry_run
parser_replay
remote_receipt
model_prediction
primary_literature
curated_dataset
authorized_real_compute
reproduced_real_compute
```

The following evidence levels cannot be promoted to real scientific-result support by wording alone:

```text
literature_background
fixture
dry_run
parser_replay
remote_receipt
model_prediction
```

They may support background context, engineering validation, or internal review according to their eligibility ceiling, but not accepted or externally released scientific claims unless paired with eligible primary evidence.

## EvidenceLedger

An `EvidenceLedger` is the durable collection of evidence records for a claim, hypothesis, campaign, or reference state. It must record the active `ScientificRuleKernel` so future agents know which rule set classified evidence.

## Claim And Release Policy

A claim is never just text. It is a versioned proposition with evidence and decision state.

States:

```text
draft
internal_review
accepted
external_release
rejected
superseded
needs_more_evidence
```

`ClaimReleasePolicy` maps each claim state to the minimum evidence eligibility required. `ClaimReleaseDecision` applies that policy to concrete evidence records. `background_only_levels` and `engineering_only_levels` are enforced as policy-specific ceilings even if an input record declares a higher `claim_eligibility`; changing those sets changes release behavior and requires contract tests plus an interface-version record. Background-only or engineering-only evidence cannot support a stronger claim state than its effective ceiling.

## ScientificRuleKernel And ReferenceState

`ScientificRuleKernel` is a versioned binding of scientific rules, gate IDs, method profile references, and claim release policy. `ReferenceState` snapshots the kernel, evidence ledger, release policy, and method profiles used for a decision.

## RepairAttempt

Self-repair and capability promotion are scientific governance objects, not informal execution notes. A verified repair must record:

- diff record
- rollback plan
- post-repair validation level
- validation commands
- validation evidence refs
- capability promotion decision when applicable
