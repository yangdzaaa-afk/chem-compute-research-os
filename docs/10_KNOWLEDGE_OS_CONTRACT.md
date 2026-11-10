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

### Metadata, evidence, and claim boundary

The `chem-literature-source` Crossref, OpenAlex, arXiv, and PubMed tools return bounded bibliographic metadata. Their `status="ok"` means the request returned and its response was parsed; it does not authenticate the publication, retrieve full text, create a `DocumentArtifact` or `EvidenceRecord`, or grant claim eligibility. The current handlers do not attach a raw response hash, retrieval timestamp, or full-text artifact. A provider name, DOI, or `primary_evidence_candidate` label is a discovery result, not source authentication or claim evidence.

Keep the existing stages separate:

1. Metadata retrieval records a provider response for discovery. A dry-run request or recorded fixture is connector/test evidence only.
2. A source-route package and its quality gate classify candidates and routing limits. `evidence_ceiling="background_only"` and `no_claim_boundary=true` remain in force; an accepted route candidate is not an `EvidenceRecord`.
3. Evidence ingestion binds an identified source artifact to its provenance, retrieval time, extraction, and source-quality result. The `EvidenceLevel` ceiling bounds `claim_eligibility`; `fixture` and `dry_run` remain engineering validation, while metadata-only/background material remains background evidence.
4. Claim eligibility is evaluated from bound evidence and required gates. Eligibility or a `release_eligible` result is not a release action.
5. Claim release requires the existing `ClaimReleasePolicy` and review decision. Provider metadata, candidate status, and metadata-only evidence cannot by themselves authorize an accepted or externally released claim.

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
