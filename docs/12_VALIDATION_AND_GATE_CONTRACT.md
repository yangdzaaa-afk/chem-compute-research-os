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
| `core.structure.method_profile.v1` | Reject missing or implicit `auto/default/unspecified` settings and reject normalized content drift under the same `(profile_id, version)` while emitting canonical SHA-256 and reconstructed engine-family evidence. |

These gates validate existing records only. They do not infer or repair topology,
select charge/spin/protonation/conformation, create or calibrate a reference state,
choose a method profile, release claims, or promote a capability. Calibrated examples
remain owned by `PROM-T0019`.

## Final input approval v1

`chem_compute_core.final_input_approval.v1` aggregates the four structure gates only
after the caller supplies typed conversion, topology, unit, reference-state,
calibration, method-profile, and research-decision refs. Approval fails when a
required ref is missing, duplicated, has the wrong type, is not evidenced by its
corresponding structure gate, when the candidate content SHA-256 is missing or
invalid, when the declared method-profile engine differs from the candidate engine,
or when any required gate is absent or non-passing.

The consumer gate `core.final_input_approval.consume.v1` reconstructs copied
Pydantic requests and decisions before use and binds the decision to one engine and
one input-candidate ref plus its canonical content SHA-256. Engine adapters
reconstruct their preview models, recompute that digest, and additionally compare
the canonical-object, coordinate-set, method-profile, method-decision, and other
decision refs their preview contracts expose. MD hashes the system and protocol
previews together; ML retains its full frozen dataset snapshot. A copied decision
that changes approval content, a same-ID candidate whose content changed, a method
gate whose reconstructed engine differs, or any forbidden side-effect flag is
invalid. `FinalInputApprovalDecision.ref()` performs the same full reconstruction
before returning a ref, so nested list mutation cannot reuse a cached approval.

Final-input approval means only that the supplied candidate has a complete and
internally consistent evidence package at an `engineering_validation` ceiling. It
does not write or materialize input files, select missing scientific values, issue a
compute authorization, permit runner dispatch, prove scientific correctness or
success, release a claim, or promote a capability.
It also does not prove that later materialized VASP or Gaussian file bytes equal the
approved candidate; those byte/artifact bindings belong to the downstream engine
materialization tasks.


## MD trajectory summary qualification v2

`md.trajectory.sampling-qualification.v2` supersedes count-only sampling acceptance in the MD trajectory evidence builder. Positive strict integer counts, finite increasing time bounds and nonempty artifact references determine `data_integrity_status` only. The former universal 10/100/1000-frame and three-replicate minima are removed; no frame/replicate count proves statistical sufficiency.

The statistical gate is `not_applicable` for valid non-real summaries and `blocked` for authorized/reproduced real summaries while `statistical_qualification=not_evaluated`. Invalid summaries are blocked at every level. An evidence-bound, versioned, observable-specific scientific sampling evaluator is not implemented by this builder; conditional energy diagnostics or supplied reference strings do not substitute for it. Summary packages cannot request accepted/external scientific claim ceilings or serialize a passing real sampling gate, and record/gate statuses must agree.

This boundary applies to evidence qualification and claim promotion. Ordinary daily execution, analysis, curves and conditional uncertainty remain available through existing project operations. It neither changes physical simulation defaults nor authorizes new compute. Historical serialized count-only results require re-evaluation before scientific use; they are not silently rewritten or upgraded.
