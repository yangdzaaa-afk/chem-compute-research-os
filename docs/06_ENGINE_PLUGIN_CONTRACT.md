# 06 Engine Plugin Contract

## Purpose

All compute backends implement one contract. Engine plugins may vary internally, but the campaign system must interact with all engines through a common protocol.

## Required plugin capabilities

Each engine plugin must provide:

```python
class CalculationEngine(Protocol):
    engine_id: str
    engine_family: EngineFamily

    def probe(self, context: RuntimeContext) -> ProbeResult: ...
    def validate_task(self, task: CalculationTask) -> GateResult: ...
    def render_inputs(self, task: CalculationTask, workdir: Path) -> MaterializedInputBundle: ...
    def submit(self, bundle: MaterializedInputBundle, runner: Runner, authorization: ComputeAuthorization) -> RunHandle: ...
    def observe(self, handle: RunHandle) -> RunObservation: ...
    def collect(self, handle: RunHandle, artifact_store: ArtifactStore) -> ArtifactBundle: ...
    def parse(self, artifacts: ArtifactBundle) -> ParsedResult: ...
    def analyze(self, parsed: ParsedResult) -> AnalysisResult: ...
    def recover(self, failure: FailureRecord) -> RecoveryPlan: ...
```

## Plugin manifest

Each plugin must ship a manifest matching `schemas/plugin_manifest.schema.json`.

Required manifest fields:

- plugin ID
- engine family
- package name
- version
- capabilities
- supported task types
- method profile IDs
- required binaries
- optional libraries
- artifact roles emitted
- real compute requirements

## Shared final input approval v1

`chem_compute_core.final_input_approval.v1` is the only contract that may state
that a VASP, Gaussian, MD, or ML input candidate has a complete structure-evidence
package. Engine packages may render and inspect no-side-effect previews, but they
must consume this core decision before any final-input materialization or runner
preflight can pass.

The request binds one engine, the input-candidate ref, and a canonical content
SHA-256 to all of the following:

- canonical structure or molecule and coordinate refs
- conversion receipt and unit transformation refs
- topology descriptor and topology review refs
- condition, reference-state, and consistency-check refs
- versioned method-profile ref, declared engine family, and canonical SHA-256 evidence
- calibrated reference-state evidence
- `ResearchDecisionPackage`, `MethodDecision`, `ModelingDecision`, and
  `ParameterDecisionSet` refs
- passing `core.structure.topology.v1`, `core.structure.units.v1`,
  `core.structure.reference_state.v1`, and
  `core.structure.method_profile.v1` results

The decision embeds and reconstructs the complete request, derives a deterministic
approval ID, and remains `P0` with execution, materialization, runner dispatch,
scientific success, claim release, and capability promotion set to false. VASP and
Gaussian submit preflights accept the complete decision rather than a caller-made
`final_input_approval` reference. MD and ML expose the same core-consumption gate at
their input-preview boundaries. Each adapter reconstructs the candidate and
recomputes its content SHA-256, so reusing the same candidate ID after changing its
content fails closed. Candidate ref/content, engine, method-profile engine,
decision, or evidence mismatches also fail closed.

Candidate DTOs must preserve the canonical-object, coordinate-set, method-profile,
and method-decision bindings used to produce them. The MD candidate digest covers
the ordered system-preview plus protocol-preview pair; the ML candidate preserves
the complete frozen `DatasetSnapshot`, including content and source hashes. The
method-profile gate emits the engine family from the reconstructed `MethodProfile`,
so a caller cannot relabel Gaussian method evidence as VASP, MD, or ML evidence.

This candidate-level decision is not a digest of later materialized files. VASP
POSCAR/INCAR/KPOINTS/POTCAR materialization and Gaussian GJF byte equality remain
separate downstream gates under `PROM-T0029` and `PROM-T0033`.

## Lifecycle

```text
created
validated
materialized
submitted
running
observed
collected
parsed
analyzed
gated
released | blocked | recoverable_failed | terminal_failed
```

The lifecycle state machine belongs to core. Plugins emit observations and proposed transitions; core decides whether the transition is valid.

## VASP plugin expectations

The VASP plugin must own:

- POSCAR/INCAR/KPOINTS/POTCAR rendering policies
- VASP method profiles
- VASP output parsing
- convergence validation
- custodian-inspired recovery handlers
- slab/adsorption/NEB/phonon/domain-specific analysis when implemented

## Gaussian plugin expectations

The Gaussian plugin must own:

- Gaussian input rendering
- route profiles
- charge/spin validation
- opt/freq/TS/IRC parsing and gates
- log error classification
- recovery and retry proposals

## MD plugin expectations

The MD package may host multiple engine plugins.

It must own:

- system building
- force-field profile validation
- ensemble profiles
- trajectory parsing
- stability, equilibration, and sampling validators
- restart/recovery policy

## ML plugin expectations

The ML package must own:

- dataset construction
- featurization profiles
- training profiles
- evaluation and uncertainty
- model artifacts
- active-learning scoring

MLflow or other external trackers may be adapters, but core artifact/provenance remains authoritative.
