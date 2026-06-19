# 04 Package Boundaries

## chem_compute_core

Owns common abstractions and contracts.

Allowed:

- Pydantic domain models
- Protocol interfaces
- plugin registry
- artifact/provenance model
- gate/policy/authorization model
- runner ports
- workflow DAG primitives
- error taxonomy

Forbidden:

- VASP-specific INCAR/KPOINTS/POTCAR generation
- Gaussian route generation
- MD-specific thermostat/barostat defaults
- ML model architecture choices
- literature provider API specifics
- campaign-specific planning policies

## chem_compute_vasp

Owns VASP plugin implementation.

Allowed:

- VASP method profiles
- input bundle rendering
- output parsing
- VASP recovery handlers
- VASP convergence/scientific gates
- VASP analysis

Forbidden:

- artifact store implementation
- new runner system
- new CLI framework
- cross-engine campaign planning
- database schema ownership outside VASP-specific extension tables

## chem_compute_gaussian

Owns Gaussian plugin implementation.

Allowed:

- route profiles
- input rendering
- log parsing
- opt/freq/TS/IRC validators
- recovery handlers
- post-processing

Forbidden: same common-infrastructure duplication as VASP.

## chem_compute_md

Owns MD plugins and trajectory analysis.

Allowed:

- engine adapters for OpenMM, GROMACS, LAMMPS, etc.
- force-field profiles
- ensemble profiles
- trajectory validators
- stability and sampling analysis

Forbidden: common infrastructure duplication.

## chem_compute_ml

Owns ML workflows.

Allowed:

- dataset builders
- featurization profiles
- training profiles
- evaluation profiles
- uncertainty estimation
- active-learning scoring models
- model registry adapters through core artifacts

Forbidden:

- independent artifact stores
- independent experiment tracking stores that bypass provenance
- unregistered model artifacts

## chem_compute_campaign

Owns cross-engine orchestration.

Allowed:

- research campaign specs
- DAG planning
- active-learning loop orchestration
- route policies
- compute budget allocation
- hypothesis-to-task translation

Forbidden:

- engine-specific parsers
- direct VASP/Gaussian/MD/ML command construction
- artifact store implementation

## chem_compute_knowledge

Owns knowledge and memory.

Allowed:

- literature entity model
- claim/evidence graph
- long-term memory
- vector retrieval policy
- citation/source quality gates
- hypothesis memory

Forbidden:

- direct engine execution
- direct calculation parsing
- bypassing artifact/provenance records

## chem_compute_lit

Owns literature ingestion adapters.

Allowed:

- Crossref/PubMed/Semantic Scholar/arXiv adapters if approved
- PDF/text extraction adapters if approved
- metadata normalization
- source-type classifier

Forbidden:

- accepting Editorial/Comment/News & Views as primary evidence
- storing raw files outside artifact store

## chem_compute_ops

Owns deployment and operational workflows.

Allowed:

- health checks
- service readiness
- database migrations
- runner profile administration
- secrets integration interfaces
- deployment manifests

Forbidden:

- scientific workflow logic
- engine-specific method defaults
