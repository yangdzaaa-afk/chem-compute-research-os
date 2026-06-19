# 10 Knowledge OS Contract

## Purpose

The knowledge layer turns calculations, literature, datasets, hypotheses, and claims into a queryable research memory.

## Components

```text
LiteratureSource
SourceProvider
SourceRegistry
DocumentArtifact
SourceQualityGate
TextChunk
EmbeddingRecord
EntityMention
NormalizedEntity
KnowledgeNode
KnowledgeEdge
Hypothesis
Claim
EvidenceRecord
EvidenceLedger
ClaimReleasePolicy
ClaimReleaseDecision
ReviewDecision
ReferenceState
MemorySnapshot
```

## Source quality policy

Primary evidence must come from:

- peer-reviewed research articles
- methods papers
- official documentation
- official standards
- original datasets
- preprints only when explicitly allowed and marked

The default source filter rejects:

- Editorial
- Comment
- News & Views
- magazine/news items
- topical introductions
- unsourced blog summaries
- review articles when original evidence is required

Reviews may be used for background, not as primary evidence for a numerical or mechanistic claim unless explicitly allowed.

## Literature ingestion

Every document ingestion must record:

- source ID
- provider
- provider registry entry
- secret reference used, if any, without secret value
- DOI/PMID/arXiv ID if available
- source type
- license/access note
- retrieval timestamp
- raw artifact ID
- extraction method
- chunking method
- embedding model
- source quality gate result

Provider metadata and authentication references are governed by `SourceProvider`, `SourceRegistry`, and `SecretRef`. Literature adapters must not embed credentials, hard-code legacy endpoints as authority, or bypass source registry records.

## Hypothesis lifecycle

```text
proposed
triaged
planned
under_evidence_collection
supported
contradicted
inconclusive
retired
```

A hypothesis may spawn campaign tasks. Campaign results must update hypothesis evidence.

## Claim lifecycle

Claims are versioned and evidence-bound. A claim cannot be `accepted` or `external_release` without an evidence packet, gate decision, and `ClaimReleasePolicy` decision.

Claim release states:

```text
draft
internal_review
accepted
external_release
rejected
superseded
needs_more_evidence
```

Evidence eligibility is explicit:

```text
background_only
engineering_validation
internal_review
accepted_claim
external_release
```

`literature_background`, `fixture`, `dry_run`, `parser_replay`, `remote_receipt`, and unvalidated `model_prediction` evidence cannot by themselves justify accepted or externally released scientific claims.

## Memory

Long-term memory is not free-form notes. It is composed of:

- structured facts in PostgreSQL
- evidence-bound claims
- evidence ledgers and claim release decisions
- vector-searchable chunks in Qdrant
- artifact-backed source documents
- provenance events linking memory updates to inputs

## Retrieval

Retrieval must return:

- answer candidates
- source IDs
- artifact IDs
- quality gates
- limitations
- whether the source is primary or background
