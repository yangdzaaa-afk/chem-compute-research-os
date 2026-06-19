# Risk Register

| Risk ID | Severity | Area | Risk | Mitigation | Owner | Status |
|---|---|---|---|---|---|---|
| RISK-0001 | high | real-compute | Codex may trigger expensive or destructive compute without context | ComputeAuthorization required for real compute; ledger update required | ops | open |
| RISK-0002 | high | architecture | Agent may recreate duplicate CAS/runner/validator systems | AGENTS.md duplication ban; component registry; interface registry | architecture | open |
| RISK-0003 | medium | science | Scientific defaults may change silently | method profiles and gate updates required | science | open |
| RISK-0004 | medium | data | Qdrant/Redis projections may diverge from source of truth | PostgreSQL/MinIO authoritative; rebuild policy | data | open |
| RISK-0005 | high | science-governance | Dry-runs, fixtures, parser replays, remote receipts, model predictions, or background literature may be mistaken for released scientific evidence | EvidenceLevel and ClaimEligibility ceilings; ClaimReleasePolicy; verifier checks for governance contract registration | science | mitigated |
| RISK-0006 | high | self-repair | Agent repairs may be promoted without diff, rollback, validation evidence, or clear capability level | RepairAttempt, DiffRecord, RollbackPlan, ValidationLevel, and CapabilityPromotion contracts | architecture | mitigated |
| RISK-0007 | medium | reuse-governance | Codex may copy legacy tools/configurations even when official APIs, mature OSS, current abstractions, or narrow new implementation are better | Best-option selection rule in AGENTS, execution protocol, legacy policy, OSS policy, prompts, and legacy reuse template | architecture | mitigated |
| RISK-0008 | high | secrets | Provider adapters may accidentally commit API keys, tokens, or old project credentials | `SecretRef` stores env var references only; `.env.example` placeholders are blank; source registry and verifier checks reject missing registry structure | security | mitigated |
| RISK-0009 | medium | source-governance | Literature/structure providers may be integrated with undocumented terms, rate limits, or selection rationale | `SourceProvider` requires license note and selected-option rationale; `SOURCE_REGISTRY.md` records candidate providers before adapters | knowledge | mitigated |
| RISK-0010 | medium | execution-system | Project growth may force agents to read too many documents, scatter task state, or slow implementation with oversized roadmap files | `ARCHITECTURE_MAP.md` route entry point; `TASK_REGISTRY.md` as single task state source; required reading packs; verifier checks for routing sections | architecture | mitigated |
