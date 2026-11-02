# 11 Scientific Workflow Contract

## Purpose

Scientific workflows may be redesigned systemically. This document defines how redesign is governed so that scientific choices remain explicit, testable, and reviewable.

## Method profiles

A method profile is a versioned scientific configuration. It must include:

- profile ID
- engine family
- task type
- intended use
- input assumptions
- software assumptions
- parameters
- convergence criteria
- validator gates
- known limitations
- recommended citations or documentation sources
- owner/reviewer

### Electrochemical reservoir convention v2

The versioned condition-shift profile is
`docs/method_profiles/electrochemical_ideal_reservoir_v2.yaml`, implemented by
`chem_compute_core.electrochemistry`. It is independent of element, species,
reaction network and engine. The electronic-state method profile remains a
separate authority: choosing a reservoir convention does not qualify energies.

With positive consumed counts and products-minus-reactants energies, reservoir
subtraction gives `+n_e delta_U_SHE + n_H kBT ln(10) delta_pH`. Both target and
baseline voltages must declare their scale independently. Convert each RHE
voltage using its own pH and the shared temperature:
`U_SHE = U_RHE - kBT ln(10) pH / e`. Equal H+/e- counts then have no explicit pH
dependence at fixed RHE voltage; unequal counts retain the residual. Zero counts
add no potential/pH dependence. References are opaque provenance IDs; their
names cannot supply a missing scale. State energies and correction terms must
already represent the declared baseline reservoirs and must count those terms
exactly once. This API does not construct an absolute electron/proton reference.

Condition-shift-only reaction labels and dataset rows use v2 with a hash-bound
`reservoir_convention`. ML policy must declare the exact same convention, so
raw potential features cannot silently mix reference scales. The old v1
`-n_e delta_U` formula is known to reverse the consumed-electron response. It is
retained solely for explicit historical reproduction using
`allow_legacy_v1_replay=True`; its original inputs, values and hashes remain
unchanged. Normal label derivation and default ML freezing refuse unversioned
legacy inputs/rows. Legacy policy and v2 convention cannot be selected together.

Historical label objects remain readable. A historical frozen dataset/model is
not v2 evidence: explicitly review the baseline reservoirs, derive new v2
labels, freeze a new dataset and revalidate downstream models/ranking before
scientific reuse. Never relabel a v1 row, overwrite old CSV/model artifacts or
silently reinterpret an old snapshot. Old snapshots without a convention can be
inspected, but re-freezing/consumption requires an explicit historical replay
policy or a new v2 dataset; changed policy invalidates old snapshot bindings.
This is arithmetic/reference consistency at an engineering ceiling, not project
scientific qualification or execution authorization.

### Explicit reaction bookkeeping and v3 labels

`docs/method_profiles/reaction_bookkeeping_v1.yaml` defines explicit element and
charge accounting in core. It preserves state identity and supplied signed
coefficients, checks each elemental residual and the total charge separately,
and never balances a reaction automatically. Canonical element symbols are
validated using the existing optional pymatgen dependency. Composition and
charge are reviewed declarations; file comments cannot establish these facts.

Selecting `ElectrochemicalReactionRequest.reaction_bookkeeping` produces v3.
Each state declaration must bind its structure identity and review gate.
Reservoir species carry signed coefficients, composition, charge, chemical
potential in eV per species, source and reference-state refs. Their references
must be covered by the reaction. Electron/proton roles require the physical
particle composition/charge and exact agreement with consumed counts.
All reservoir energies bind the exact baseline temperature, pH, voltage, scale
and reference refs. The caller must declare
`explicit_reservoirs_excluded_from_state_and_edge_energies`; v3 adds
`sum(nu_reservoir * mu_baseline)` separately, then the existing v2 condition
shifts. Fixed reservoirs retain their supplied chemical potentials.

The v3 result includes balance residuals, a gate and a separate baseline energy.
ML requires an explicit `reaction_bookkeeping_policy` matching the contract,
method and absolute balance tolerance (positive and at most 1e-8), reservoir
energy sources in dataset `source_refs`, and full evidence coverage. Freeze,
restore and append recompute these results and the target; a new digest alone
cannot legitimize inconsistent declarations. Bookkeeping outputs cannot be
training features. v1/v2 inputs omit the new fields from their derivation hash,
and their labels/rows retain original serialization and arithmetic. Mixed
versions are rejected under a bookkeeping policy; no stored data/model migrates.

This checks mathematical conservation and declaration consistency. It does not
authenticate the declared composition, charge or chemical potentials, discover
duplicate physics inside opaque corrections, propagate uncertainty, or grant
scientific qualification. Those remain independent acceptance requirements.

### Energy correction coverage and v4 labels

The explicit profile `docs/method_profiles/energy_correction_accounting_v1.yaml`
adds a physical coverage check before summation. Every supplied state total
energy and every state/edge correction must have one source-bound coverage
binding, including zero-valued contributions. Each binding names its input
kind, state/reaction ref, zero-based correction index (absent for state energy),
evidence source, review and all atomic physical components it contains.
Components are keyed by `(subject_ref, component_ref)` in a caller-reviewed
common vocabulary. Aggregate corrections must enumerate their constituent
components; names such as `thermal` cannot establish coverage automatically.

State contributions cover their own state. Edge corrections may cover a
supplied state differential or a reaction component. Repeated physical keys
are rejected across layers; matching component refs on distinct states are
allowed. The adapter reserves explicit baseline reservoir components and the
electron/proton condition shifts, including zero shifts/counts. Manual coverage
cannot reuse those automatic component refs under any subject. The checker
does not delete terms, rebalance a reaction or change the energy formula.

Selecting `ElectrochemicalReactionRequest.correction_accounting` requires
explicit reaction bookkeeping and produces v4. ML requires a matching
`correction_accounting_policy`, replays physical coverage and the result before
accepting the target, and requires review evidence coverage. CSV freeze,
snapshot restoration and append use the same checks; rehashing an inconsistent
row cannot bypass them. New fields are omitted for v1-v3, preserving their
complete label/row serialization and hashes. A v4 policy rejects older rows;
no existing data/model is silently upgraded.

The check establishes consistency of declared physical coverage. It cannot
discover hidden components, authenticate a review, or recognize two aliases
deliberately assigned to the same physics. These require independent method
and source review. Uncertainty propagation and real scientific validation
remain separate acceptance requirements.

### First-order uncertainty and v5 labels

The explicit profile `docs/method_profiles/linear_uncertainty_v1.yaml` carries
source-bound standard uncertainty into v5 reaction labels. Every supplied
state energy/correction, reaction correction, baseline reservoir energy and
target/reference potential, pH and temperature condition must be declared as
estimated, explicitly exact, or unknown, with exact source and unit. Unknown is
not zero: the engineering label has no numeric combined uncertainty and a
blocking gate; ML freeze/restore/append reject it.

Estimated inputs express signed response to named standardized latent sources.
The caller declares distinct source refs mutually uncorrelated with unit
variance; a shared ref represents shared uncertainty. The implementation first
sums each source's signed `dG/dx * loading` response across the reaction, then
combines source responses in quadrature. This preserves exact common-error
cancellation and reinforcement. It never assumes independence between two
inputs that share a ref and never infers a distribution from omission.

The supported Jacobian analytically differentiates the current CHE condition
shift with respect to potential, pH, and temperature, and uses reaction
coefficients for supplied state/correction and reservoir energy uncertainties.
It preserves the nominal reaction-energy arithmetic. Selecting `uncertainty`
requires the v4 coverage declaration and five explicit condition source refs;
it produces v5 with a matching ML `uncertainty_policy`. The uncertainty result
is provenance metadata, not a training feature. Older v1-v4 fields and hashes
remain unchanged when uncertainty is not selected.

This is first-order standard uncertainty only, not a calibrated confidence
interval. Source estimates, covariance basis, exact declarations and reviews
are not authenticated. The formula holds supplied state/thermal/reservoir mean
energies fixed against condition changes; it does not estimate DFT errors,
model temperature dependence of those energies, handle nonlinear distributions,
or validate a real scientific result. Cross-program free-energy/statistical
claims still require independent review.

## Scientific decision admission

`chem_compute_campaign.scientific_decision.v1` is the campaign-owned contract between selected workflow scoring and ResearchDecisionPackage compilation.

- Callers must provide explicit `MethodDecisionModel`, `ModelingDecisionModel`, and `ParameterDecisionSetModel` objects.
- Selected and rejected method profiles must use numeric `.vN` versions.
- Decision admission must bind the selected workflow, method profile, model assumptions, parameter domain/values, and source records before creating the aggregate decision.
- The selector must not choose the first candidate method, hard-code parameter values, synthesize evidence, or create rule/default parameter-source records.
- Missing parameter authority, unresolved modeling choices, or explicit approval requirements block real execution and final-input compilation.
- Copied Pydantic objects must be reconstructed and revalidated at decision and package-compilation trust boundaries.

This contract is local decision-admission evidence only. It does not approve a final input, compile the evidence/recovery-complete executable TaskGraph mainline, authorize execution, validate science, release a claim, or promote a capability.

## Evidence-bound TaskGraph admission

Before executable planning, `ResearchDecisionPackageModel` must be bound to explicit source routes, captured decision sources, evidence packages and records, recovery refs, provenance refs, and a canonical evidence-binding digest. Only this evidence-bound form may enter `chem_compute_campaign.research_decision_task_graph.v2`, which retains each scientific decision's authority ref, version, and content digest.

An unbound package, copied or tampered package, raw `CampaignSpec`, or handwritten domain-node mapping must fail closed. The resulting typed TaskGraph retains complete decision, evidence, recovery, and provenance refs on every node, marks only the engine task plan executable, and remains neither final-input approval nor execution approval.

## Structure and molecule normalization

Before compute planning, structures must be normalized with explicit records for:

- atom identity
- coordinates
- cell/periodicity
- charge
- spin multiplicity
- conformer/protomer state
- atom mapping where applicable
- source artifact
- transformation history

## Calculation families

The Research OS must support these families through plugins:

```text
quantum_periodic      VASP and future periodic engines
quantum_molecular     Gaussian and future molecular quantum engines
molecular_dynamics    MD engines
machine_learning      training/inference/active-learning engines
literature            source ingestion and evidence extraction
knowledge             memory, claims, hypotheses, retrieval
```

## Cross-engine scientific flow

A campaign may compose engines, for example:

```text
hypothesis -> literature evidence -> candidate generation -> cheap screening
-> quantum calculation -> MD stability/sampling -> ML model update
-> uncertainty-driven next candidates -> claim review
```

This is an architecture pattern, not a fixed phase plan. The DAG planner decides the concrete workflow from the campaign spec and route policy.

## Scientific validation gates

Gates must be explicit for:

- input validity
- method applicability
- convergence
- numerical sanity
- physical sanity
- reproducibility
- source quality
- claim support

## Redesign control

A scientific redesign requires:

- updated method profile
- updated validation gates
- updated tests or benchmark fixture
- update to execution registry
- ADR if it changes cross-engine architecture or default campaign behavior
