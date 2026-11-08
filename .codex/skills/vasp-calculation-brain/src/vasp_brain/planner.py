"""Artifact-aware planning skeletons; produces advice, never execution requests."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .conflicts import compatibility_review
from .graph import dependency_layers
from .intent import IntentRoute, route_intent
from .versioning import validate_build_identity


ALIASES = {"bands": "bands_dos", "magnetism": "spin_u_soc", "surface": "surface_adsorption",
           "bader": "bader_charge", "bse_optics": "optical", "dispersion_meta_gga": "electronic_settings",
           "defect_charge_correction": "defect", "nmr": "response", "work_function": "surface_adsorption"}


def build_workflow_plan(task: str | IntentRoute, *, settings: dict | None = None,
                        evidence: dict | None = None, choices: dict | None = None,
                        scientific_context: dict | None = None,
                        vasp_version: str = "unknown",
                        vasp_build_identity: dict | None = None) -> dict[str, Any]:
    """Build conditional dependencies, with explicit existing-evidence gates.

    ``choices`` binds method decisions, e.g. free_energy_method=harmonic|qha|ti.
    ``evidence`` maps an artifact to a record with status/provenance/evidence_ids;
    validated_external is an explicit external assertion, never inferred here.
    Version-sensitive plans also require a traceable ``vasp_build_identity``;
    a release number alone does not identify the executable that ran.
    """
    effective_version = vasp_version
    if (not effective_version or effective_version == "unknown") and isinstance(vasp_build_identity, dict):
        effective_version = str(vasp_build_identity.get("version") or "unknown")
    task_text = task if isinstance(task, str) else task.objective
    if not effective_version or effective_version == "unknown":
        version_match = re.search(r"\bVASP\s*(?:version|版本)?\s*(\d+\.\d+(?:\.\d+)?)\b", task_text, re.IGNORECASE)
        if version_match:
            effective_version = version_match.group(1)
    route = route_intent(task, vasp_version=effective_version) if isinstance(task, str) else task
    evidence, choices = evidence or {}, choices or {}
    semantics = route.task_semantics
    excluded = set(semantics.get("excluded_targets", []))
    deferred = set(semantics.get("deferred_targets", []))
    existing = set(semantics.get("existing_evidence_targets", []))
    catalog_path = Path(__file__).resolve().parents[2] / "references/workflows/catalog.json"
    catalog = {row["workflow_id"]: row for row in json.loads(catalog_path.read_text())["workflows"]}
    nodes: dict[str, dict] = {}
    terminals: dict[str, str] = {}
    decisions = []
    blockers = list(route.unknowns)
    compatibility = compatibility_review(route.objective, semantics, settings, context=scientific_context)
    conflicts = compatibility["findings"]
    context_blockers = [gap["field"] + ": " + gap["reason"] for gap in compatibility["context_gaps"]]
    context_blockers.extend("specialized method evidence required: " + tag for tag in compatibility["specialized_selectors_requiring_review"])
    blockers.extend(context_blockers)
    active_text = semantics.get("routing_text", route.objective).casefold()

    build_check = (validate_build_identity(vasp_build_identity, declared_version=effective_version)
                   if route.version_sensitive else {"valid": None, "status": "not_required", "errors": [], "required_fields": []})

    def node(key: str, title: str, dependencies: list[str], *, workflow: str,
             kind: str = "scientific_stage", produces: tuple[str, ...] = (),
             acceptance: tuple[str, ...] = (), references: tuple[str, ...] = (),
             branch: str | None = None) -> str:
        if key not in nodes:
            nodes[key] = {"id": key, "title": title, "workflow": workflow,
                          "kind": kind, "depends_on": list(dict.fromkeys(dependencies)),
                          "produces": list(produces), "acceptance": list(acceptance),
                          "references": list(references), "status": "planned",
                          "branch": branch, "execution_owner": "external_tool"}
        return key

    def artifact(name: str, *, producer: str | None = None, workflow: str = "shared") -> str:
        key = "artifact:" + name
        record = evidence.get(name, {})
        if not isinstance(record, dict):
            record = {}
        validated = record.get("status") == "validated_external" and bool(record.get("provenance")) and bool(record.get("evidence_ids"))
        dependencies = [producer] if producer and not validated else []
        node(key, "Validate artifact: " + name, dependencies, workflow=workflow,
             kind="artifact_gate", produces=(name,),
             acceptance=("source calculation identity, settings/structure hashes and method-specific acceptance evidence",))
        nodes[key]["status"] = "satisfied_external" if validated else "awaiting_evidence"
        nodes[key]["evidence"] = record
        return key

    provenance = artifact("input_model_provenance")
    if route.version_sensitive:
        blockers = [item for item in blockers if item != "VASP exact version/build"]
        version_gate = node(
            "decision:vasp_build_identity",
            "Bind the exact VASP executable build used or targeted",
            [], workflow="shared", kind="method_decision",
            acceptance=tuple(build_check["required_fields"]),
            references=("references/vasp-version-matrix.json", "references/version-source-state.json"),
        )
        nodes[version_gate]["status"] = "bound" if build_check["valid"] else "unresolved"
        nodes[version_gate]["build_identity_check"] = build_check
        nodes[version_gate]["version_snapshot_policy"] = "local snapshot only; current official page status requires explicit online audit"
        nodes[version_gate]["resolution_request"] = [
            "VASP release/revision tied to this calculation",
            "executable flavor and CPU/GPU/backend",
            "site build identifier or binary SHA-256",
            "provenance showing where the identity was observed and which run produced the returned output",
        ]
        nodes[version_gate]["verification_limit"] = "a complete declaration is not authenticated by this skill; request cluster-side metadata from the external execution owner"
        nodes[provenance]["depends_on"].append(version_gate)
        if not build_check["valid"]:
            blockers.append("VASP exact version/build: " + "; ".join(build_check["errors"]))
    if context_blockers:
        context_gate = node("decision:compatibility_context", "Establish method-specific physical context and uncovered-method evidence", [], workflow="shared", kind="method_decision", acceptance=tuple(context_blockers))
        nodes[context_gate]["status"] = "unresolved"
        nodes[provenance]["depends_on"].append(context_gate)
    hard_conflicts = [c for c in conflicts if c["status"] == "requires_resolution"]
    if hard_conflicts:
        conflict_gate = node("decision:method_conflicts", "Resolve incompatible combined settings before reference acquisition", [], workflow="shared", kind="method_decision",
                             acceptance=tuple(c["resolution"] for c in hard_conflicts), references=tuple(dict.fromkeys(ref for c in hard_conflicts for ref in c["references"])))
        nodes[conflict_gate]["status"] = "unresolved"
        nodes[conflict_gate]["blocked_by_conflicts"] = [c["id"] for c in hard_conflicts]
        nodes[provenance]["depends_on"].append(conflict_gate)
    if semantics.get("ambiguities"):
        scope_gate = node("decision:task_scope", "Bind ambiguous, contradictory or stage-specific task constraints", [], workflow="shared", kind="method_decision",
                          acceptance=("map each exclusion/setting to the intended stage; preserve user constraints",))
        nodes[scope_gate]["status"] = "unresolved"
        nodes[provenance]["depends_on"].append(scope_gate)
    scf = node("reference:scf", "Converge the declared electronic reference", [provenance],
               workflow="shared", produces=("converged_electronic_reference",),
               acceptance=("final electronic cycle converged", "target-observable cutoff/k-mesh/smearing convergence"),
               references=("references/convergence.md",))
    electronic = artifact("converged_electronic_reference", producer=scf)

    def acquisition(workflow: str, name: str, title: str, dependencies: list[str], refs: tuple[str, ...]) -> str:
        if workflow in excluded or workflow in deferred or workflow in existing:
            gate = artifact(name, workflow=workflow)
            nodes[gate]["acquisition_policy"] = "excluded" if workflow in excluded else ("deferred" if workflow in deferred else "existing_only")
            if nodes[gate]["status"] != "satisfied_external":
                blockers.append(f"{name}: new {workflow} calculation is excluded/deferred or existing-only; return validated existing evidence or change the method")
            return gate
        stage = node("prepare:" + name, title, dependencies, workflow=workflow,
                     produces=(name,), acceptance=("method-specific convergence and provenance",), references=refs)
        return artifact(name, producer=stage, workflow=workflow)

    def phonons() -> str:
        stationary = artifact("stationary_geometry_for_force_response", workflow="phonon")
        return acquisition("phonon", "validated_force_constants_and_modes",
                           "Validate force response and mode character at the accepted geometry", [electronic, stationary],
                           ("references/phonons-md-mlff.md", "references/evidence/imaginary-phonon-diagnosis.md"))

    for bundle in route.evidence_bundles:
        workflow = bundle["workflow"]
        if workflow in terminals:
            continue
        refs = tuple(bundle.get("references", ()))
        if workflow == "phonon":
            terminals[workflow] = phonons()
        elif workflow == "free_energy":
            method = choices.get("free_energy_method")
            allowed = {"harmonic", "qha", "ti", "reaction_cycle", "electronic"}
            if method not in allowed:
                method = None
            decision = node("decision:free_energy_method", "Choose thermodynamic potential, reference cycle and statistical model", [provenance],
                            workflow=workflow, kind="method_decision", acceptance=("target, temperature, standard state and physical approximation explicitly bound",), references=refs)
            nodes[decision]["status"] = "bound" if method else "unresolved"
            decisions.append({"id": decision, "selected": method, "alternatives": sorted(allowed), "status": nodes[decision]["status"]})
            if method is None:
                blockers.append("choose free_energy_method; harmonic/QHA/TI/electronic/reaction-cycle are alternatives, not cumulative mandatory calculations")
            dependencies = [decision, electronic]
            if method == "harmonic":
                dependencies.append(phonons())
            elif method == "qha":
                volume = acquisition("phonon", "volume_resolved_energies_and_modes", "Converge volume-resolved energies, spectra and state identity", [electronic], refs)
                dependencies.append(volume)
            elif method == "ti":
                sampling = acquisition("aimd", "reversible_lambda_sampling", "Choose reference Hamiltonian, equilibrate lambda windows and quantify overlap/uncertainty", [electronic], refs)
                dependencies.append(sampling)
            elif method == "reaction_cycle":
                dependencies.append(artifact("species_chemical_potentials_and_corrections", workflow=workflow))
            if method == "reaction_cycle" or re.search(r"diagram|reaction path|reaction profile|自由能图|反应路径|整条路径", active_text):
                ledger_gate = artifact("selected_state_identity_constraints_and_reaction_ledger", workflow=workflow)
                nodes[ledger_gate]["acceptance"] = ["Actual selected candidate lineage, chemical identity/isomer/proton review and separate relax/static/frequency constraints for every included state", "Signed balanced reaction edges, energy/correction provenance and component decomposition; unchanged historical states retain their evidence gaps", "Calling-model inspection of ledger findings and causal hypotheses; bookkeeping success is not scientific acceptance"]
                nodes[ledger_gate]["references"] = ["references/reaction-state-audit.md"]
                dependencies.append(ledger_gate)
                refs = tuple(dict.fromkeys((*refs, "references/reaction-state-audit.md")))
            if re.search(r"rate[- ]?determining|rate[- ]?control|kinetic claim|动力学|速控|速率", active_text, re.IGNORECASE):
                kinetic = artifact("kinetic_claim_basis", workflow=workflow)
                nodes[kinetic]["acceptance"] = ["forward/reverse barriers and common reference state", "conditions and prefactor/kinetic model", "uncertainty and sensitivity"]
                dependencies.append(kinetic)
                blockers.append("kinetic_claim_basis: a NEB barrier alone does not establish a reaction rate or rate-determining step")
            terminals[workflow] = node("result:free_energy", "Assemble the selected free-energy model and uncertainty", dependencies,
                                       workflow=workflow, acceptance=tuple(bundle["required_evidence"]), references=refs, branch=method)
        elif workflow == "bands":
            refs = tuple(dict.fromkeys((*refs, "references/input-consistency.md")))
            dependencies = [electronic]
            if any(b["workflow"] == "hybrid" for b in route.evidence_bundles):
                dependencies.append(artifact("converged_hybrid_regular_mesh", producer="stage:hybrid_reference", workflow="hybrid"))
                node("stage:hybrid_reference", "Converge the hybrid regular mesh and restart provenance", [electronic], workflow="hybrid", references=("references/evidence/hybrid-band-restart.md",))
            branch_results = []
            for name, title in (("path", "Compute band-path eigenvalues; preserve reference/restart identity"), ("dos", "Integrate DOS on a converged uniform mesh; establish energy reference")):
                explicit_dos = re.search(r"\bdos\b|density of states|态密度", active_text)
                explicit_bands = re.search(r"\bbands?\b|band structure|能带|带隙", active_text)
                if name == "path" and explicit_dos and not explicit_bands:
                    continue
                if name == "dos" and explicit_bands and not explicit_dos:
                    continue
                if (name == "dos" and "dos" in excluded) or (name == "path" and "bands" in excluded):
                    continue
                branch_results.append(node("bands:" + name, title, dependencies, workflow=workflow,
                                           acceptance=("observable-specific k sampling", "functional and state provenance"), references=refs,
                                           branch="requested observable only"))
            terminals[workflow] = node("result:bands", "Validate requested band/DOS observables", branch_results,
                                       workflow=workflow, references=refs)
        elif workflow == "hybrid":
            terminals[workflow] = node("stage:hybrid_reference", "Converge the hybrid regular mesh and restart provenance", [electronic],
                                       workflow=workflow, references=refs, acceptance=tuple(bundle["required_evidence"]))
        elif workflow in {"neb", "dimer"}:
            if workflow == "neb":
                endpoints = acquisition("relax_static", "mapped_stable_endpoints", "Validate both endpoints, constraints and atom mapping", [electronic], refs)
                search = node("search:neb", "Construct and converge the path", [endpoints], workflow=workflow, references=refs,
                              acceptance=("image ordering, endpoint and projected force evidence",))
            else:
                direction = artifact("trial_mode_with_mass_convention", workflow=workflow)
                search = node("search:dimer", "Search using a justified initial geometry and direction", [electronic, direction], workflow=workflow,
                              references=refs, acceptance=("negative curvature and converged projected force",))
            saddle = acquisition("phonon", "saddle_modes_and_connectivity:" + workflow,
                                 "Validate saddle vibrational subspace and downhill endpoint connectivity", [search], refs)
            terminals[workflow] = node("result:" + workflow, "Assess saddle mode and downhill endpoint connectivity", [search, saddle], workflow=workflow,
                                       references=refs, acceptance=("one relevant unstable direction in the defined unconstrained subspace", "connectivity to intended states"))
        elif workflow in {"aimd", "advanced_md"}:
            md_dependencies = [electronic]
            if any(item.get("workflow") == "mlff" for item in route.evidence_bundles):
                mlff_validation = acquisition("mlff", "validated_mlff_model", "Validate MLFF held-out error, extrapolation indicators and production domain", [electronic], refs)
                nodes[mlff_validation]["acceptance"] = ["held-out force/energy error", "extrapolation or spilling-factor control", "production domain is covered"]
                md_dependencies.append(mlff_validation)
                blockers.append("validated_mlff_model: MLFF validation is a prerequisite for treating the production trajectory as evidence")
            equilibrated = acquisition("aimd", "equilibrated_trajectory", "Validate ensemble, timestep and equilibration", md_dependencies, refs)
            production = node("sampling:" + workflow, "Collect production evidence and correlated-sampling uncertainty", [equilibrated], workflow=workflow,
                              references=refs, acceptance=tuple(bundle["required_evidence"]))
            terminals[workflow] = node("result:" + workflow, "Assess sampling/observable and finite-size sensitivity", [production], workflow=workflow, references=refs)
        elif workflow == "defect_charge_correction":
            states = artifact("host_defect_state_geometry_and_potentials", workflow=workflow)
            screening = artifact("screening_tensor_and_correction_scope", workflow=workflow)
            terminals[workflow] = node("result:defect_charge_correction", "Evaluate correction after state/geometry and screening audit", [electronic, states, screening],
                                       workflow=workflow, references=refs, acceptance=tuple(bundle["required_evidence"]))
        elif workflow == "solvation":
            dependencies = [electronic]
            if re.search(r"she|rhe|pzc|电极|参考电势|参考电极", active_text, re.IGNORECASE):
                scale = artifact("validated_electrochemical_reference_scale", workflow=workflow)
                nodes[scale]["acceptance"] = ["SHE/RHE convention and reference potential", "pH/ionic-strength convention", "PZC or charge-potential evidence where applicable"]
                dependencies.append(scale)
                blockers.append("validated_electrochemical_reference_scale: bind SHE/RHE/PZC convention before interpreting potentials")
            if re.search(r"constant\s*potential|恒电位|cp-vasp|cpvasp", active_text, re.IGNORECASE):
                ensemble = artifact("validated_electrode_ensemble", workflow=workflow)
                implementation = artifact("validated_constant_potential_implementation", workflow=workflow)
                nodes[ensemble]["acceptance"] = ["constant-charge versus constant-potential ensemble explicitly distinguished", "charge-potential relation and thermodynamic potential stated"]
                nodes[implementation]["acceptance"] = ["implementation/patch/build identified", "exact-version behavior checked"]
                dependencies.extend((ensemble, implementation))
                blockers.extend(["validated_electrode_ensemble: constant-charge results cannot be presented as constant-potential behavior", "validated_constant_potential_implementation: exact implementation/build is required"])
            terminals[workflow] = node("result:solvation", "Assess solvation and electrochemical reference/ensemble evidence", dependencies, workflow=workflow, references=refs, acceptance=tuple(bundle["required_evidence"]))
        elif workflow == "response" and re.search(r"\bgw\b|\bg0w0\b|\bbse\b", active_text) and "xas" not in active_text:
            quasiparticles = artifact("validated_quasiparticles_and_screening", workflow=workflow)
            if re.search(r"\bgw\b|\bg0w0\b", active_text):
                gw = node("response:gw", "Converge quasiparticle energies and screening", [electronic], workflow=workflow, references=refs,
                          acceptance=("empty-state, dielectric cutoff and k-mesh convergence", "reference and frequency-method provenance"))
                quasiparticles = artifact("validated_quasiparticles_and_screening", producer=gw, workflow=workflow)
                # An existing unproduced gate may have been created above.
                if nodes[quasiparticles]["status"] != "satisfied_external":
                    nodes[quasiparticles]["depends_on"] = [gw]
            if re.search(r"\bbse\b", active_text):
                decision = node("decision:bse_reference", "Choose quasiparticle/scissor reference and electron-hole kernel", [electronic], workflow=workflow,
                                kind="method_decision", references=refs)
                bound = choices.get("bse_reference")
                nodes[decision]["status"] = "bound" if bound in {"gw", "validated_external", "justified_scissor"} else "unresolved"
                if nodes[decision]["status"] == "unresolved":
                    blockers.append("choose bse_reference and provide its screening/quasiparticle evidence; BSE does not universally mandate a new GW run")
                decisions.append({"id": decision, "selected": bound, "alternatives": ["gw", "validated_external", "justified_scissor"], "status": nodes[decision]["status"]})
                terminals[workflow] = node("response:bse", "Converge the selected electron-hole spectrum", [decision, quasiparticles], workflow=workflow, references=refs,
                                           acceptance=("electron-hole basis, screening, polarization and broadening convergence",))
            else:
                terminals[workflow] = quasiparticles
        else:
            entry = catalog.get(ALIASES.get(workflow, workflow))
            previous = provenance if workflow in {"input_audit", "structure_geometry", "version_diagnostics"} else electronic
            for number, title in enumerate(entry["steps"] if entry else ["Bind the requested method and its evidence requirements"], 1):
                previous = node(f"workflow:{workflow}:{number}", title, [previous], workflow=workflow,
                                references=refs, acceptance=tuple(entry["acceptance"] if entry else bundle["required_evidence"]))
            terminals[workflow] = previous

    # Only couple scientifically related targets; independent observables retain parallel branches.
    # A multi-route answer must preserve the shared spin/SOC state assumption when
    # response and charged-defect observables are compared. Routing to both cards
    # is not enough: require explicit evidence that their Hamiltonians and state
    # identities are consistent with the requested SOC treatment.
    soc_requested = bool(re.search(r"\bsoc\b|lsorbit|spin[- ]orbit|自旋轨道", active_text, re.IGNORECASE))
    if soc_requested and "magnetism" not in excluded and "response" in terminals:
        soc_model = artifact("validated_spin_soc_reference_model", workflow="magnetism")
        nodes[soc_model]["acceptance"] = [
            "state identity and collinear/noncollinear reference declared",
            "SOC treatment and spin direction bound for each compared response/defect stage",
            "restart provenance and exact executable/build recorded",
        ]
        nodes[soc_model]["references"] = ["references/magnetism-u-soc.md", "references/gw-bse-nmr-xas.md", "references/input-consistency.md"]
        for target in ("response", "defect_charge_correction"):
            if target in terminals and terminals[target] in nodes:
                nodes[terminals[target]]["depends_on"].append(soc_model)
        blockers.append("validated_spin_soc_reference_model: establish whether and how SOC enters each response/defect stage; shared retrieval does not prove a consistent reference model")

    # MLFF + metadynamics has a coupled provenance risk: after model extrapolation
    # or a spilling-factor failure, trajectory frames and the accumulated bias
    # history must be time-aligned before any post-failure sampling is interpreted.
    metadynamics_requested = bool(re.search(r"metadynamics|metadyn|元动力学", active_text, re.IGNORECASE))
    mlff_requested = any(bundle.get("workflow") == "mlff" for bundle in route.evidence_bundles)
    if metadynamics_requested and mlff_requested and "mlff" not in excluded:
        bias_audit = artifact("validated_mlff_bias_time_alignment", workflow="advanced_md")
        for prerequisite in ("artifact:validated_mlff_model", "artifact:equilibrated_trajectory"):
            if prerequisite in nodes:
                nodes[bias_audit]["depends_on"].append(prerequisite)
        nodes[bias_audit]["acceptance"] = [
            "model extrapolation/failure timestamps aligned with trajectory structures and bias history",
            "only frames within a validated MLFF domain retained as sampling evidence",
            "candidate retraining structures validated with reference calculations; lost bias history is not reconstructed by assumption",
        ]
        nodes[bias_audit]["references"] = ["references/evidence/mlff-metadynamics-failure-boundaries.md", "references/evidence/vasp-mlff-production-gates.md"]
        for target in ("advanced_md", "aimd"):
            if target in terminals and terminals[target] in nodes:
                nodes[terminals[target]]["depends_on"].append(bias_audit)
        blockers.append("validated_mlff_bias_time_alignment: align model validity, trajectory frames, and accumulated bias before interpreting a combined MLFF/metadynamics run")

    if "free_energy" in terminals and any(w in terminals for w in ("neb", "dimer")):
        if re.search(r"rate|prefactor|速率|振动熵|transition.state|过渡态|能垒", active_text):
            nodes[terminals["free_energy"]]["depends_on"].extend(terminals[w] for w in ("neb", "dimer") if w in terminals)
    for order in semantics.get("ordering_constraints", []):
        for before in order["before"]:
            for after in order["after"]:
                before = "bands" if before == "dos" else before
                after = "bands" if after == "dos" else after
                if before in terminals and after in terminals and before != after:
                    nodes[terminals[after]]["depends_on"].append(terminals[before])
                    for item in nodes.values():
                        if item["workflow"] == after and item["id"] != terminals[before] and item["kind"] != "artifact_gate":
                            if not any(nodes.get(dep, {}).get("workflow") == after for dep in item["depends_on"]):
                                item["depends_on"].append(terminals[before])
    # Alternatives are named branches, never a request to execute all candidate methods.
    alternatives = []
    for number, group in enumerate(semantics.get("alternatives", []), 1):
        members = [terminals[target] for target in group["targets"] if target in terminals]
        if members:
            selected = choices.get(f"alternative_{number}")
            decision = node(f"decision:alternative_{number}", "Bind the compared method branches before a combined calculation plan", [provenance],
                            workflow="shared", kind="method_decision", acceptance=("select a requested branch or explicitly retain separate comparisons",))
            nodes[decision]["status"] = "bound" if selected in group["targets"] else "unresolved"
            decisions.append({"id": decision, "selected": selected, "alternatives": group["targets"], "status": nodes[decision]["status"]})
            alternatives.append({**group, "terminal_steps": members, "selection_required_before_execution": True, "decision": decision, "selected": selected})
            if nodes[decision]["status"] == "unresolved":
                blockers.append(f"alternative_{number}: retain separate comparison branches or bind the selected method")
            for key in members:
                nodes[key]["branch"] = "alternative_not_jointly_required"
                nodes[key]["depends_on"].append(decision)
            for item in list(nodes.values()):
                if item["workflow"] in group["targets"]:
                    item["depends_on"].append(decision)
                    if selected in group["targets"] and item["workflow"] != selected:
                        item["status"] = "inactive_alternative"

    if route.intent_id == "unknown":
        nodes = {}
    scope_bindings = choices.get("scope_bindings", {})
    resolved_scopes = []
    for number, ambiguity in enumerate(semantics.get("ambiguities", [])):
        binding = scope_bindings.get(str(number), {}) if isinstance(scope_bindings, dict) else {}
        stage_ids = binding.get("node_ids", []) if isinstance(binding, dict) else []
        if stage_ids and isinstance(stage_ids, list) and all(key in nodes for key in stage_ids) and binding.get("resolution") and isinstance(binding.get("settings", {}), dict):
            for key in stage_ids:
                nodes[key].setdefault("scope_bindings", []).append({"ambiguity": ambiguity, **binding})
                nodes[key].setdefault("stage_settings", {}).update(binding.get("settings", {}))
            resolved_scopes.append(number)
    if semantics.get("ambiguities") and len(resolved_scopes) == len(semantics["ambiguities"]):
        if "decision:task_scope" in nodes:
            nodes["decision:task_scope"]["status"] = "bound"
        resolved_codes = {a["code"] for a in semantics["ambiguities"]}
        blockers = [item for item in blockers if item not in resolved_codes]

    # Explicit workflow routing creates candidate branches, not a validated
    # cross-workflow scientific method. Even known regression combinations
    # remain subject to a model review of their current interfaces and evidence.
    active_workflows = sorted(set(terminals))
    composition_review = None
    if len(active_workflows) > 1:
        registry_path = Path(__file__).resolve().parents[2] / "references/workflows/composition-review-registry.json"
        registry_data = json.loads(registry_path.read_text(encoding="utf-8")) if registry_path.exists() else {"entries": []}
        matched_entry = next((entry for entry in registry_data.get("entries", [])
                              if sorted(entry.get("workflow_ids", [])) == active_workflows), None)
        composition_status = "regression_case_only" if matched_entry else "unregistered_requires_model_review"
        composition_review = {
            "status": composition_status,
            "workflow_ids": active_workflows,
            "case_id": matched_entry.get("case_id") if matched_entry else None,
            "registry_scope": "A registered entry demonstrates only named regression assertions; it is not a completeness or scientific acceptance proof.",
            "required_review": [
                "check shared geometry, chemical/state identity, charge and reference conventions",
                "check cross-workflow dependencies, stage ordering, exclusions and method compatibility",
                "check uncertainty propagation and provenance at every interface",
                "decide which branches are coupled, independent, alternatives or out of scope",
            ],
        }
        composition_gate = node(
            "decision:workflow_composition_review",
            "Review scientific interfaces across the requested workflows",
            ["artifact:input_model_provenance"], workflow="shared", kind="method_decision",
            acceptance=tuple(composition_review["required_review"]),
            references=("references/workflows/composition-review-registry.json", "references/capability-matrix.json"),
        )
        nodes[composition_gate]["status"] = "unresolved"
        nodes[composition_gate]["composition_review"] = composition_review
        for terminal in terminals.values():
            if composition_gate not in nodes[terminal]["depends_on"]:
                nodes[terminal]["depends_on"].append(composition_gate)
        blockers.append(
            "workflow composition requires model review: "
            + ("registered regression case is not scientific completeness proof" if matched_entry else "this workflow combination has no registered regression case")
        )
    # Remove shared acquisition stages unused by requested targets (e.g. input-only checks).
    retained = set()
    def retain(key: str) -> None:
        if key in retained or key not in nodes:
            return
        retained.add(key)
        for dependency in nodes[key]["depends_on"]:
            retain(dependency)
    for terminal in terminals.values():
        retain(terminal)
    nodes = {key: item for key, item in nodes.items() if key in retained}
    # Excluded prerequisites remain unsatisfied evidence gates, never hidden reintroduced calculations.
    for conflict in conflicts:
        if conflict["status"] == "requires_resolution":
            blockers.append(conflict["id"] + ": resolve method/configuration scope before combining stages")
            for item in nodes.values():
                if item["workflow"] in conflict["affected"]:
                    item.setdefault("blocked_by_conflicts", []).append(conflict["id"])
    layers, errors = dependency_layers(list(nodes.values()))
    blockers.extend(errors)
    return {"schema_version": "1", "objective": route.objective, "task_semantics": semantics,
            "nodes": list(nodes.values()), "dependency_layers": layers, "terminal_steps": terminals,
            "method_decisions": decisions, "method_conflicts": conflicts,
            "compatibility_review": compatibility,
            "vasp_build_identity_check": build_check,
            "composition_review": composition_review,
            "alternative_branches": alternatives,
            "resolved_scope_indices": resolved_scopes,
            "blocking_unknowns": list(dict.fromkeys(blockers)), "graph_errors": errors,
            "status": "conditional" if blockers or conflicts or any(n["status"] == "awaiting_evidence" for n in nodes.values()) else "draft",
            "scope": "scientific planning skeleton; no calculations authorized or evidence acceptance inferred from text"}


def assess_plan_readiness(plan: dict, completed: dict | None = None) -> dict:
    """Check dependencies without treating an upstream planned stage as finished."""
    completed = completed or {}
    nodes = plan.get("nodes", [])
    layers, errors = dependency_layers(nodes)
    errors.extend("completion evidence for unknown step: " + key for key in completed if key not in {n["id"] for n in nodes})
    states = {}
    by_id = {node["id"]: node for node in nodes}
    for layer in layers:
        for key in layer:
            item = by_id[key]
            record = completed.get(key, {})
            claimed = isinstance(record, dict) and record.get("status") == "validated_external" and record.get("evidence_ids") and record.get("provenance")
            dependencies_ok = all(states[dep] == "satisfied" for dep in item["depends_on"])
            if claimed and not dependencies_ok:
                errors.append(key + ": completion claim has unsatisfied prerequisites")
            if item["status"] == "inactive_alternative":
                state = "inactive_alternative"
            elif item.get("blocked_by_conflicts"):
                state = "blocked_conflict"
            elif item["kind"] == "method_decision" and item["status"] == "unresolved":
                state = "needs_method_choice"
            elif item["kind"] == "method_decision" and item["status"] == "bound" and dependencies_ok:
                state = "satisfied"
            elif (item["status"] == "satisfied_external" or claimed) and dependencies_ok:
                state = "satisfied"
            elif not dependencies_ok:
                state = "waiting_dependencies"
            elif item["kind"] == "artifact_gate":
                state = "awaiting_evidence"
            else:
                state = "ready_for_external_evidence_or_planning"
            states[key] = state
    return {"states": states, "errors": errors, "dependency_layers": layers,
            "scope": "readiness only; validated_external is an explicit external assertion"}
