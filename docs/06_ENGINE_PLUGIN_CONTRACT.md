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
