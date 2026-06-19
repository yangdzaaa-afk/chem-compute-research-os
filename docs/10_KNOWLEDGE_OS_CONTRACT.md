# 10 Knowledge OS Contract

## Purpose

The knowledge layer turns calculations, literature, datasets, hypotheses, and claims into a queryable research memory.

## Components

```text
LiteratureSource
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
ReviewDecision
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
- DOI/PMID/arXiv ID if available
- source type
- license/access note
- retrieval timestamp
- raw artifact ID
- extraction method
- chunking method
- embedding model
- source quality gate result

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

Claims are versioned and evidence-bound. A claim cannot be `accepted` without an evidence packet and gate decision.

## Memory

Long-term memory is not free-form notes. It is composed of:

- structured facts in PostgreSQL
- evidence-bound claims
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
