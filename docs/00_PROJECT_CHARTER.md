# 00 Project Charter

## Purpose

`chem-compute` is first a practical Codex calculation tool, built as a greenfield monorepo with optional Research OS capabilities. Its purpose is to integrate VASP, Gaussian, molecular dynamics, machine learning, literature evidence, hypothesis management, campaign planning, provenance, and long-term knowledge into one coherent research system.

This repository is not a compatibility layer around the old code. It is the target architecture that replaces the separated systems.

## Scope

The system covers:

- computational chemistry task definition
- structure and molecular identity normalization
- multi-engine workflow planning
- VASP calculations
- Gaussian calculations
- molecular dynamics calculations
- machine learning training, inference, uncertainty, and active learning
- artifact capture and content addressing
- provenance and lineage
- evidence binding and claim governance
- literature ingestion with primary-source filtering
- hypothesis and campaign orchestration
- real compute authorization and audit trails
- one unified CLI: `chem-compute`

## Operating principle

The project must optimize for long-running agentic development. This means architecture, decisions, interfaces, and execution history must be recorded in files that Codex can repeatedly read without relying on transient context.

## Out of scope

- Preserving old import paths.
- Preserving old CLIs.
- Copying old duplicated CAS, remote execution, validator, or workflow frameworks.
- Hiding scientific choices in implicit defaults.
- Running unmanaged real compute without authorization and evidence logging.

## Success definition

Daily-tool acceptance has first priority: explicit project inputs and budgets can be prepared, checked, executed through a supported backend, observed, collected and interpreted with truthful limitations, reusable operation authorization and no unsafe overwrite. Ordinary `assist` and `reproducible` work does not depend on research-decision packages, TaskCenter/StateCenter, platform deployment or scientific capability promotion.

Optional controlled-research acceptance is assessed separately. The system is successful when a research campaign can be expressed as a versioned specification, planned into a reproducible DAG, executed across multiple engines, captured into artifact/provenance stores, reviewed by scientific gates, connected to literature/hypotheses, and queried later through a unified knowledge layer.
