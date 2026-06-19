# 07 Workflow DAG Contract

## DAG requirements

A workflow DAG must be:

- deterministic from a versioned campaign spec
- serializable
- resumable
- inspectable before execution
- linked to hypotheses and expected evidence
- bounded by compute authorization and resource budgets

## Node types

```text
normalize_structure
literature_ingest
hypothesis_refine
screen_candidate
render_engine_inputs
compute_run
collect_artifacts
parse_outputs
analyze_results
validate_science
update_knowledge
active_learning_select
claim_review
```

## Edges

Edges represent data and decision dependencies. An edge must define:

- producer node
- consumer node
- artifact/evidence role
- readiness condition
- invalidation condition

## Idempotency

A node may be retried only if:

- its inputs are content-addressed
- previous side effects are known
- artifact writes are idempotent or versioned
- compute authorization still permits retry

## Dynamic workflows

Dynamic expansion is allowed, but the expansion event must be recorded as a provenance event with the policy and data that caused it.

## Campaign planner

`chem_compute_campaign` converts a `CampaignSpec` into a `TaskGraph`. The planner may ask plugins for capabilities, but must not call engine-specific renderers directly. It creates tasks; plugins materialize tasks.
