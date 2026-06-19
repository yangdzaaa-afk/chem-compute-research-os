# 12 Validation and Gate Contract

## GateResult

All gates return the core `GateResult` model.

Required fields:

- gate ID
- status: pass / warn / fail / blocked / not_applicable
- severity
- message
- evidence references
- blockers
- recommendations
- timestamp

## Gate categories

```text
schema_gate
source_quality_gate
input_gate
method_applicability_gate
compute_authorization_gate
resource_budget_gate
convergence_gate
parser_quality_gate
scientific_sanity_gate
claim_support_gate
release_gate
security_gate
```

## Blocking rules

A gate blocks release when:

- required source is missing
- real compute was not authorized
- artifact provenance is incomplete
- parser failed or was ambiguous
- convergence failed without accepted override
- scientific sanity threshold failed
- source quality gate rejected the source
- claim depends on background-only evidence

## Schema validation

JSON schema files under `schemas/` define external serialized contracts. Pydantic models in `chem_compute_core` define Python runtime contracts. The two must stay aligned.

## Validator registry

Validators are registered by ID. Do not create one-off validation scripts. CLI validation must route through `chem-compute validate`.
