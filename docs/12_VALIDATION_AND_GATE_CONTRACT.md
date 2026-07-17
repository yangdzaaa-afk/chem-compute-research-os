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
- claim release target state is not allowed by `ClaimReleasePolicy`
- evidence level exceeds its claim eligibility ceiling

## Schema validation

JSON schema files under `schemas/` define external serialized contracts. Pydantic models in `chem_compute_core` define Python runtime contracts. The two must stay aligned.

## Claim release gates

Release gates must treat evidence class as a blocking input. The following evidence levels are not accepted scientific-result evidence by themselves:

```text
literature_background
fixture
dry_run
parser_replay
remote_receipt
model_prediction
```

They may validate infrastructure, parsers, connectors, or internal hypotheses, but they cannot be silently upgraded to `accepted` or `external_release` claims.

## Validator registry

Validators are registered by ID. Do not create one-off validation scripts. CLI validation must route through `chem-compute validate`.

## Structure scientific validation v1

`chem_compute_core.structure_scientific_validation.v1` defines four fail-closed,
no-side-effect gates over caller-supplied shared contracts:

| Gate ID | Required behavior |
|---|---|
| `core.structure.topology.v1` | Revalidate canonical structure, coordinates, topology descriptor, and review packet; reject ref, atom-count, bond-count, missing-topology, failed review, or human-review-required inputs. |
| `core.structure.units.v1` | Require explicit coordinate units and, when labels differ, one source-bound length conversion whose scale and dimensionality match Pint. |
| `core.structure.reference_state.v1` | Require a source-bound reference value, compatible unit system, explicit condition set and summary, consistency policy, and exact method-profile ref. |
| `core.structure.method_profile.v1` | Reject missing or implicit `auto/default/unspecified` settings and reject normalized content drift under the same `(profile_id, version)` while emitting canonical SHA-256 evidence. |

These gates validate existing records only. They do not infer or repair topology,
select charge/spin/protonation/conformation, create or calibrate a reference state,
choose a method profile, approve final domain inputs, release claims, or promote a
capability. Calibrated examples remain owned by `PROM-T0019`; final-input admission
remains owned by `PROM-T0020`.
