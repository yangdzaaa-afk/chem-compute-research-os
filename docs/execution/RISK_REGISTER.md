# Risk Register

| Risk ID | Severity | Area | Risk | Mitigation | Owner | Status |
|---|---|---|---|---|---|---|
| RISK-0001 | high | real-compute | Codex may trigger expensive or destructive compute without context | ComputeAuthorization required for real compute; ledger update required | ops | open |
| RISK-0002 | high | architecture | Agent may recreate duplicate CAS/runner/validator systems | AGENTS.md duplication ban; component registry; interface registry | architecture | open |
| RISK-0003 | medium | science | Scientific defaults may change silently | method profiles and gate updates required | science | open |
| RISK-0004 | medium | data | Qdrant/Redis projections may diverge from source of truth | PostgreSQL/MinIO authoritative; rebuild policy | data | open |
