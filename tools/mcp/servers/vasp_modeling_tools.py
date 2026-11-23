"""MCP adapters for the local VASP modeling package.

This module is deliberately only a tool adapter.  The MCP server, router,
authority gate, and local installation remain the existing ``chem-vasp``
implementation.  The handlers do not submit jobs or materialize files.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import subprocess
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TypeVar

from chem_compute_core.contracts import MethodProfile, ScientificDecisionContext
from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    configured_execution_mode,
)
from chem_compute_vasp.incar_annotations import missing_task_parameter_reasons
from chem_compute_vasp.input_compile import (
    VaspDailyInputRenderingReceipt,
    VaspDailyInputRenderingRequest,
    VaspKpointsSpec,
    VaspPotcarPolicyManifest,
    render_daily_vasp_input_bundle,
    render_vasp_input_bundle,
    restore_daily_vasp_input_bundle,
    vasp_daily_input_receipt_sha256,
)
from chem_compute_vasp.modeling import (
    AdsorbateModelingRequest,
    CandidateRankingRequest,
    CrystalSearchRequest,
    DefectFormationEnergyRequest,
    DefectModelingRequest,
    ElasticAnalysisRequest,
    ElasticStrainRequest,
    GeneticSearchRequest,
    GeometryOptimizationRequest,
    LocalASEPreoptimizationBackend,
    LocalMLIPScreeningSpec,
    LocalModelCandidate,
    LocalStructureSnapshot,
    NebInterpolationRequest,
    NebOptimizationRequest,
    PhononAnalysisRequest,
    PhononDisplacementRequest,
    PreoptimizationRecord,
    PreoptimizationRequest,
    SlabModelingRequest,
    StructureScreeningRequest,
    SupercellModelingRequest,
    analyze_elastic_stress_strain,
    analyze_phonon_force_set,
    build_candidate_screening_receipt,
    build_elastic_strain_candidates,
    build_neb_candidate_path,
    build_phonon_displacements,
    build_remote_mlip_preoptimization_record,
    build_supercell_candidate,
    build_vasp_candidate_prepare_preview,
    build_vasp_reevaluation_rendering_request,
    calculate_defect_formation_energy,
    enumerate_adsorbate_candidates,
    enumerate_adsorption_sites,
    enumerate_defect_candidates,
    enumerate_slab_candidates,
    generate_crystal_candidates,
    interpolate_neb_candidates,
    optimize_geometry_candidate,
    optimize_neb_path,
    preoptimize_candidates,
    prescreen_candidate_manifest,
    rank_candidates,
    run_genetic_search,
    screening_output_ref,
)
from chem_mcp_shared import JsonDict, ToolSpec
from execution_authority import active_decision_authority_receipt, active_decision_context

from servers.authorization import assert_no_reparse_path, resolve_project_root

T = TypeVar("T")


def _schema(model: type[Any]) -> JsonDict:
    """Publish the Pydantic request contract; the router adds authority fields."""

    return model.model_json_schema()


def _context(arguments: JsonDict) -> ScientificDecisionContext | None:
    raw = arguments.get("decision_context")
    if raw is None:
        raw = active_decision_context()
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise ValueError("decision_context is required")
    receipt = active_decision_authority_receipt()
    consumption = receipt.get("decision_consumption") if receipt else None
    if consumption is not None and "decision_consumption" not in raw:
        raw = {**raw, "decision_consumption": consumption}
    return ScientificDecisionContext.model_validate(raw)


def _required_context(arguments: JsonDict) -> ScientificDecisionContext:
    context = _context(arguments)
    if context is None:
        raise ValueError("decision_context is required for VASP re-evaluation rendering")
    return context


def _request(model: type[T], arguments: JsonDict, **updates: Any) -> T:
    payload = dict(arguments)
    payload.pop("calculator_backend", None)
    payload.pop("resume_session", None)
    payload.update(updates)
    payload["decision_context"] = _context(arguments)
    return model.model_validate(payload)


def _hash(payload: Any) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _dump(value: Any) -> Any:
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    if isinstance(value, tuple):
        return [_dump(item) for item in value]
    if isinstance(value, list):
        return [_dump(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _dump(item) for key, item in value.items()}
    return value


def _candidate_result(operation: str, candidates: tuple[LocalModelCandidate, ...]) -> JsonDict:
    payload = [_dump(item) for item in candidates]
    warnings = sorted({warning for item in candidates for warning in item.warnings})
    if any(item.decision_context is None for item in candidates):
        warnings.append("exploratory_structure_output_has_engineering_validation_ceiling")
        warnings = sorted(set(warnings))
    return {
        "status": "ok",
        "operation": operation,
        "candidate_count": len(candidates),
        "candidates": payload,
        "input_sha256": _hash([item.input_sha256 for item in candidates]),
        "output_sha256": _hash([item.output_sha256 for item in candidates]),
        "qualification_ceiling": "engineering_validation",
        "warnings": warnings,
        "limitations": [
            "local modeling output is candidate or engineering-validation evidence",
            "MCP tool success does not establish scientific success or production readiness",
        ],
    }


def _calculator(arguments: JsonDict) -> Any:
    backend = str(arguments.get("calculator_backend") or "ase_emt").strip().lower()
    if backend != "ase_emt":
        raise ValueError("only calculator_backend=ase_emt is available in the chem-vasp adapter")
    from ase.calculators.emt import EMT

    return EMT()


def _verified_local_mlip_path(spec: LocalMLIPScreeningSpec) -> tuple[Path, str]:
    raw_path = Path(spec.weights_path).expanduser()
    if not raw_path.is_absolute() or ".." in raw_path.parts:
        raise ValueError("local_mlip_weights_path_must_be_absolute_without_traversal")
    current = Path(raw_path.anchor)
    for part in raw_path.parts[1:]:
        current = current / part
        if current.is_symlink():
            raise ValueError("local_mlip_weights_symlinks_are_forbidden")
    path = raw_path.resolve(strict=True)
    if not path.is_file() and not path.is_dir():
        raise ValueError("local_mlip_weights_path_must_be_a_file_or_directory")

    digest = hashlib.sha256()
    if path.is_file():
        with path.open("rb") as source:
            for block in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(block)
    else:
        files = sorted(path.rglob("*"))
        if any(item.is_symlink() for item in files):
            raise ValueError("local_mlip_weights_symlinks_are_forbidden")
        regular_files = [item for item in files if item.is_file()]
        if not regular_files or len(regular_files) > 4096:
            raise ValueError("local_mlip_weights_directory_file_count_out_of_range")
        total_size = sum(item.stat().st_size for item in regular_files)
        if total_size > 2 * 1024**3:
            raise ValueError("local_mlip_weights_directory_exceeds_2_gib")
        for item in regular_files:
            digest.update(item.relative_to(path).as_posix().encode("utf-8"))
            digest.update(b"\0")
            with item.open("rb") as source:
                for block in iter(lambda: source.read(1024 * 1024), b""):
                    digest.update(block)
    actual_sha256 = digest.hexdigest()
    if actual_sha256 != spec.weights_sha256:
        raise ValueError("local_mlip_weights_sha256_mismatch")
    if spec.model_id == "matgl" and not path.is_dir():
        raise ValueError("matgl_weights_path_must_be_a_model_directory")
    if spec.model_id != "matgl" and not path.is_file():
        raise ValueError("selected_model_requires_a_single_checkpoint_file")
    return path, actual_sha256


def _local_mlip_runtime_registry() -> tuple[dict[str, dict[str, Any]], str | None]:
    raw = os.environ.get("CHEM_LOCAL_MLIP_PYTHONS", "").strip()
    if not raw:
        return {}, None
    try:
        configured = json.loads(raw)
    except json.JSONDecodeError:
        return {}, "local_mlip_python_registry_invalid_json"
    if not isinstance(configured, dict) or len(configured) > 12:
        return {}, "local_mlip_python_registry_invalid_shape"
    supported_models = {"chgnet", "sevennet", "mattersim", "mace", "matgl"}
    registry: dict[str, dict[str, Any]] = {}
    for runtime_id, value in configured.items():
        if not isinstance(runtime_id, str) or not re.fullmatch(
            r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", runtime_id
        ):
            return {}, "local_mlip_python_registry_invalid_runtime_id"
        if isinstance(value, str):
            python_path, models = value, []
        elif isinstance(value, dict):
            python_path, models = value.get("python"), value.get("models", [])
        else:
            return {}, "local_mlip_python_registry_invalid_entry"
        if (
            not isinstance(python_path, str)
            or not Path(python_path).is_absolute()
            or not isinstance(models, list)
            or any(model not in supported_models for model in models)
        ):
            return {}, "local_mlip_python_registry_invalid_entry"
        # Keep virtual-environment entrypoints as configured.  On macOS and
        # many Unix installs, ``bin/python`` is a symlink to the base
        # interpreter; resolving it bypasses ``pyvenv.cfg`` and loses that
        # environment's site-packages.
        resolved = Path(os.path.abspath(python_path))
        registry[runtime_id] = {
            "python": str(resolved),
            "models": tuple(sorted(set(models))),
            "available": resolved.is_file() and os.access(resolved, os.X_OK),
        }
    return registry, None


def _resolve_local_mlip_runtime(
    spec: LocalMLIPScreeningSpec,
) -> tuple[str | None, str | None, str | None]:
    registry, error = _local_mlip_runtime_registry()
    if error:
        return None, None, error
    if spec.python_environment:
        entry = registry.get(spec.python_environment)
        if entry is None:
            return None, None, "local_mlip_python_environment_not_registered"
        if not entry["available"]:
            return None, None, "local_mlip_python_environment_unavailable"
        if entry["models"] and spec.model_id not in entry["models"]:
            return None, None, "local_mlip_model_not_registered_in_python_environment"
        return spec.python_environment, entry["python"], None
    compatible = [
        (runtime_id, entry)
        for runtime_id, entry in registry.items()
        if entry["available"] and (not entry["models"] or spec.model_id in entry["models"])
    ]
    if len(compatible) > 1:
        return None, None, "local_mlip_python_environment_ambiguous_for_model"
    if compatible:
        runtime_id, entry = compatible[0]
        return runtime_id, entry["python"], None
    return None, None, None


def _local_mlip_runtime_profile() -> JsonDict:
    registry, error = _local_mlip_runtime_registry()
    return {
        "status": "invalid_configuration" if error else "ok",
        "error": error,
        "runtimes": {
            runtime_id: {
                "models": list(entry["models"]),
                "available": entry["available"],
            }
            for runtime_id, entry in sorted(registry.items())
        },
        "configuration_env": "CHEM_LOCAL_MLIP_PYTHONS",
    }


def _local_mlip_calculator(spec: LocalMLIPScreeningSpec) -> tuple[Any, str, str]:
    """Load an explicitly selected local MLIP without downloading or writing model data."""
    from importlib.metadata import version

    import torch

    path, weights_sha256 = _verified_local_mlip_path(spec)
    if spec.device == "cuda" and not torch.cuda.is_available():
        raise ValueError("local_mlip_cuda_device_unavailable")
    if spec.device == "mps" and not torch.backends.mps.is_available():
        raise ValueError("local_mlip_mps_device_unavailable")

    if spec.model_id == "sevennet":
        from sevenn.calculator import SevenNetCalculator

        calculator = SevenNetCalculator(
            model=str(path),
            file_type="checkpoint",
            device=spec.device,
            modal=spec.model_modal,
        )
        distribution = "sevenn"
    elif spec.model_id == "chgnet":
        from chgnet.model import CHGNet
        from chgnet.model.dynamics import CHGNetCalculator

        model = CHGNet.from_file(str(path)).to(spec.device)
        calculator = CHGNetCalculator(model=model, use_device=spec.device)
        distribution = "chgnet"
    elif spec.model_id == "mattersim":
        from mattersim.forcefield import MatterSimCalculator
        from mattersim.forcefield.potential import M3Gnet, Potential

        checkpoint = torch.load(path, map_location=spec.device, weights_only=True)
        if not isinstance(checkpoint, dict) or checkpoint.get("model_name") != "m3gnet":
            raise ValueError("mattersim_checkpoint_model_name_must_be_m3gnet")
        model = M3Gnet(device=spec.device, **checkpoint["model_args"]).to(spec.device)
        model.load_state_dict(checkpoint["model"], strict=False)
        model.eval()
        potential = Potential(
            model,
            device=spec.device,
            model_name="m3gnet",
            last_epoch=-1,
            validation_metrics={"loss": 0.0},
            description="local prescreen inference",
        )
        calculator = MatterSimCalculator(
            potential=potential,
            compute_stress=False,
            device=spec.device,
        )
        distribution = "mattersim"
    elif spec.model_id == "mace":
        from mace.calculators import MACECalculator

        calculator = MACECalculator(
            model_paths=[str(path)],
            device=spec.device,
            default_dtype="float32",
        )
        distribution = "mace-torch"
    else:
        import matgl
        from matgl.ext.ase import PESCalculator

        potential = matgl.load_model(str(path))
        if hasattr(potential, "to"):
            potential = potential.to(spec.device)
        calculator = PESCalculator(potential=potential, stress=False)
        distribution = "matgl"
    return calculator, version(distribution), weights_sha256


def _screen_with_registered_local_mlip_runtime(
    request: Any,
    *,
    runtime_id: str,
    python_executable: str,
) -> tuple[Any, str, str]:
    spec = request.local_mlip
    if spec is None:
        raise ValueError("local_mlip_spec_required")
    weights_path, weights_sha256 = _verified_local_mlip_path(spec)
    payload = {
        "model_id": spec.model_id,
        "weights_path": str(weights_path),
        "device": spec.device,
        "model_modal": spec.model_modal,
        "optimizer_id": spec.optimizer_id,
        "fmax_ev_per_angstrom": spec.fmax_ev_per_angstrom,
        "max_steps": spec.max_steps,
        "candidates": [
            {
                "candidate_id": entry.candidate_id,
                "structure": entry.structure.model_dump(mode="json"),
            }
            for entry in request.manifest.candidates
        ],
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    if len(encoded) > 64 * 1024 * 1024:
        raise ValueError("local_mlip_worker_input_exceeds_64_mib")
    worker_path = Path(__file__).resolve().parents[1] / "local_mlip_worker.py"
    try:
        completed = subprocess.run(
            [python_executable, "-I", str(worker_path)],
            input=encoded,
            capture_output=True,
            text=True,
            timeout=spec.runtime_timeout_seconds,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise ValueError("local_mlip_runtime_timeout") from exc
    except OSError as exc:
        raise ValueError("local_mlip_runtime_launch_failed") from exc
    try:
        result = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise ValueError("local_mlip_runtime_returned_invalid_json") from exc
    if completed.returncode != 0 or not isinstance(result, dict) or result.get("status") != "ok":
        error_type = result.get("error_type") if isinstance(result, dict) else None
        error = result.get("error") if isinstance(result, dict) else None
        summary = ":".join(part for part in (error_type, error) if isinstance(part, str))
        raise ValueError(f"local_mlip_runtime_failed:{summary[:240] or 'unknown_error'}")
    records = result.get("records")
    expected_ids = {entry.candidate_id for entry in request.manifest.candidates}
    if not isinstance(records, list) or {item.get("candidate_id") for item in records} != expected_ids:
        raise ValueError("local_mlip_runtime_candidate_set_mismatch")
    if len(records) != len(expected_ids):
        raise ValueError("local_mlip_runtime_returned_duplicate_candidates")
    score_values: dict[str, float] = {}
    score_metadata: dict[str, dict[str, Any]] = {}
    entries = {entry.candidate_id: entry for entry in request.manifest.candidates}
    for item in records:
        candidate_id = item["candidate_id"]
        energy = item.get("energy_ev")
        if isinstance(energy, bool) or not isinstance(energy, int | float) or not math.isfinite(energy):
            raise ValueError(f"local_mlip_runtime_invalid_energy:{candidate_id}")
        raw_forces = item.get("forces_ev_per_angstrom")
        source = entries[candidate_id].structure
        if (
            not isinstance(raw_forces, list)
            or len(raw_forces) != len(source.species)
            or any(not isinstance(row, list) or len(row) != 3 for row in raw_forces)
        ):
            raise ValueError(f"local_mlip_runtime_invalid_force_shape:{candidate_id}")
        force_rows = tuple(tuple(float(component) for component in row) for row in raw_forces)
        if not all(math.isfinite(component) for row in force_rows for component in row):
            raise ValueError(f"local_mlip_runtime_nonfinite_forces:{candidate_id}")
        metadata: dict[str, Any] = {
            "forces_ev_per_angstrom": force_rows,
            "force_max_ev_per_angstrom": max(
                (math.sqrt(sum(component**2 for component in row)) for row in force_rows),
                default=0.0,
            ),
            "forces_sha256": _hash(force_rows),
        }
        if spec.optimizer_id != "none":
            fractional = item.get("fractional_coordinates")
            if (
                not isinstance(fractional, list)
                or len(fractional) != len(source.species)
                or any(not isinstance(row, list) or len(row) != 3 for row in fractional)
            ):
                raise ValueError(f"local_mlip_runtime_invalid_relaxed_structure:{candidate_id}")
            coordinates = tuple(tuple(float(value) for value in row) for row in fractional)
            if not all(math.isfinite(value) for row in coordinates for value in row):
                raise ValueError(f"local_mlip_runtime_nonfinite_relaxed_structure:{candidate_id}")
            optimized = LocalStructureSnapshot.from_payload(
                structure_id=f"{source.structure_id}.local-mlip",
                species=source.species,
                lattice_angstrom=source.lattice_angstrom,
                fractional_coordinates=coordinates,
                pbc=source.pbc,
                constraints=source.constraints,
                atom_identity=source.atom_identity,
            )
            metadata.update(
                {
                    "optimized_structure": optimized,
                    "optimizer_id": spec.optimizer_id,
                    "optimizer_converged": bool(item.get("optimizer_converged")),
                    "optimizer_steps": int(item.get("optimizer_steps") or 0),
                }
            )
        score_values[candidate_id] = float(energy)
        score_metadata[candidate_id] = metadata
    _checked_path, final_digest = _verified_local_mlip_path(spec)
    if final_digest != weights_sha256:
        raise ValueError("local_mlip_weights_changed_during_inference")

    receipt = build_candidate_screening_receipt(
        request,
        score_values=score_values,
        score_metadata=score_metadata,
        backend_version=f"{spec.model_id}=={result['package_version']};runtime={runtime_id}",
        now=datetime.now(UTC),
    )
    return receipt, str(result["package_version"]), weights_sha256


def vasp_modeling_profile(arguments: JsonDict) -> JsonDict:
    del arguments
    distributions = {
        "pymatgen": "pymatgen",
        "ase": "ase",
        "spglib": "spglib",
        "numpy": "numpy",
        "scipy": "scipy",
        "phonopy": "phonopy",
        "pyxtal": "pyxtal",
        "ase-ga": "ase-ga",
    }
    availability: dict[str, JsonDict] = {}
    from importlib.metadata import PackageNotFoundError, version

    for name in distributions:
        try:
            availability[name] = {"status": "available", "version": version(name)}
        except PackageNotFoundError:
            availability[name] = {"status": "unavailable"}
    return {
        "status": "ok",
        "server": "chem-vasp",
        "capability": "local_vasp_modeling",
        "qualification_ceiling": "engineering_validation",
        "dependencies": availability,
        "local_mlip_runtime_registry": _local_mlip_runtime_profile(),
        "delegated_capabilities": {
            "chgnet": "chem-mlip",
            "mace": "chem-mlip",
            "matgl_m3gnet": "chem-mlip",
            "vasp_reevaluation_submission": "chem-vasp canonical submission service",
        },
        "limitations": [
            "no handler in this adapter submits a job or writes a remote workdir",
            "local MLIP may use the current MCP Python or a model-compatible interpreter registered through CHEM_LOCAL_MLIP_PYTHONS",
            "USPEX/CALYPSO/AIRSS are not registered because they are not implemented",
        ],
    }


def vasp_modeling_slab_candidates(arguments: JsonDict) -> JsonDict:
    request = _request(SlabModelingRequest, arguments)
    return _candidate_result("slab_generation", enumerate_slab_candidates(request))


def vasp_modeling_adsorption_sites(arguments: JsonDict) -> JsonDict:
    request = _request(AdsorbateModelingRequest, arguments)
    result = enumerate_adsorption_sites(request)
    sites = _dump(result.sites)
    return {
        "status": "ok",
        "operation": "adsorption_site_enumeration",
        "site_count": len(sites),
        "sites": sites,
        "coverage_fraction": result.coverage_fraction,
        "qualification_ceiling": "engineering_validation",
        "warnings": ["site ranking and adsorption relaxation require scientific review"],
    }


def vasp_modeling_adsorbate_candidates(arguments: JsonDict) -> JsonDict:
    request = _request(AdsorbateModelingRequest, arguments)
    return _candidate_result(
        "adsorbate_coverage_enumeration", enumerate_adsorbate_candidates(request)
    )


def vasp_modeling_supercell(arguments: JsonDict) -> JsonDict:
    request = _request(SupercellModelingRequest, arguments)
    return _candidate_result("supercell_transform", (build_supercell_candidate(request),))


def vasp_modeling_defect_candidates(arguments: JsonDict) -> JsonDict:
    request = _request(DefectModelingRequest, arguments)
    return _candidate_result("defect_enumeration", enumerate_defect_candidates(request))


def vasp_modeling_neb_interpolate(arguments: JsonDict) -> JsonDict:
    request = _request(NebInterpolationRequest, arguments)
    candidates = interpolate_neb_candidates(request)
    return {
        **_candidate_result("neb_initial_interpolation", candidates),
        "neb_path": _dump(build_neb_candidate_path(request, candidates)),
    }


def vasp_modeling_geometry_preoptimize(arguments: JsonDict) -> JsonDict:
    request = _request(GeometryOptimizationRequest, arguments)
    result = optimize_geometry_candidate(request, calculator=_calculator(arguments))
    return _candidate_result("geometry_preoptimization", (result,))


def vasp_modeling_neb_optimize(arguments: JsonDict) -> JsonDict:
    request = _request(NebOptimizationRequest, arguments)
    results = optimize_neb_path(request, calculator=_calculator(arguments))
    return {
        **_candidate_result("neb_local_optimization", results),
        "neb_path": _dump(build_neb_candidate_path(request, results)),
    }


def vasp_modeling_phonon_displacements(arguments: JsonDict) -> JsonDict:
    request = _request(PhononDisplacementRequest, arguments)
    return _candidate_result("phonon_displacement_supercell", build_phonon_displacements(request))


def vasp_modeling_phonon_analyze(arguments: JsonDict) -> JsonDict:
    request = _request(PhononAnalysisRequest, arguments)
    result = analyze_phonon_force_set(request)
    return {"status": "ok", "operation": "phonon_analysis", **_dump(result)}


def vasp_modeling_elastic_strains(arguments: JsonDict) -> JsonDict:
    request = _request(ElasticStrainRequest, arguments)
    return _candidate_result("elastic_strain_generation", build_elastic_strain_candidates(request))


def vasp_modeling_elastic_analyze(arguments: JsonDict) -> JsonDict:
    request = _request(ElasticAnalysisRequest, arguments)
    result = analyze_elastic_stress_strain(request)
    return {"status": "ok", "operation": "elastic_analysis", **_dump(result)}


def vasp_modeling_defect_formation_energy(arguments: JsonDict) -> JsonDict:
    request = _request(DefectFormationEnergyRequest, arguments)
    result = calculate_defect_formation_energy(request)
    return {"status": "ok", "operation": "defect_formation_energy", **_dump(result)}


def vasp_modeling_pyxtal_candidates(arguments: JsonDict) -> JsonDict:
    request = _request(CrystalSearchRequest, arguments)
    return _candidate_result(
        "crystal_structure_search_candidate", generate_crystal_candidates(request)
    )


def vasp_modeling_genetic_search(arguments: JsonDict) -> JsonDict:
    request = _request(GeneticSearchRequest, arguments)
    from chem_compute_vasp.modeling.adapters import snapshot_to_ase

    def fitness(snapshot: LocalStructureSnapshot) -> float:
        atoms = snapshot_to_ase(snapshot)
        atoms.calc = _calculator(arguments)
        return float(atoms.get_potential_energy())

    session = run_genetic_search(request, fitness=fitness)
    return {
        "status": "ok",
        "operation": "ase_genetic_search",
        "session": _dump(session),
        "candidate_count": len(session.candidates),
        "input_sha256": session.input_sha256,
        "output_sha256": session.checkpoint_sha256,
        "qualification_ceiling": session.qualification_ceiling,
        "warnings": ["ASE-GA fitness is prescreening evidence and requires VASP re-evaluation"],
    }


def vasp_modeling_preoptimize_candidates(arguments: JsonDict) -> JsonDict:
    request = _request(PreoptimizationRequest, arguments)
    backend = LocalASEPreoptimizationBackend(lambda: _calculator(arguments))
    records = preoptimize_candidates(request, backend=backend)
    return {
        "status": "ok",
        "operation": "mlip_or_calculator_preoptimization",
        "record_count": len(records),
        "records": _dump(records),
        "output_sha256": _hash(_dump(records)),
        "qualification_ceiling": "engineering_validation",
        "warnings": ["preoptimization is candidate screening and not VASP evidence"],
    }


def vasp_modeling_structure_screen_preview(arguments: JsonDict) -> JsonDict:
    request = StructureScreeningRequest.model_validate(arguments)
    if request.mode == "preview":
        return {
            "status": "planned",
            "operation": "structure_screening_preview",
            "screening_mode": "preview",
            "local_backend_executed": False,
            "manifest_id": request.manifest.manifest_id,
            "manifest_sha256": request.manifest.content_sha256,
            "candidate_count": len(request.manifest.candidates),
            "backend": request.backend,
            "model_id": request.local_mlip.model_id if request.local_mlip else None,
            "python_environment": request.local_mlip.python_environment if request.local_mlip else None,
            "weights_sha256": request.local_mlip.weights_sha256 if request.local_mlip else None,
            "device": request.local_mlip.device if request.local_mlip else None,
            "metric": request.metric,
            "unit": request.unit,
            "top_k": request.top_k,
            "deduplicate_geometry": request.deduplicate_geometry,
            "geometry_match_tolerances": {
                "ltol": request.geometry_match_ltol,
                "stol": request.geometry_match_stol,
                "angle_tol_deg": request.geometry_match_angle_tol_deg,
            },
            "tie_break": request.tie_break,
            "failure_policy": request.failure_policy,
            "qualification_ceiling": "dry_run",
            "would_write": False,
            "remote_upload_performed": False,
            "scheduler_submit_performed": False,
        }
    model_provenance: JsonDict | None = None
    calculator_factory = None
    backend_version = None
    receipt = None
    runtime_id = None
    if request.local_mlip is not None:
        runtime_id, python_executable, runtime_error = _resolve_local_mlip_runtime(
            request.local_mlip
        )
        if runtime_error:
            return {
                "status": "blocked",
                "operation": "structure_screening_and_vasp_prepare_preview",
                "blockers": [runtime_error],
                "model_id": request.local_mlip.model_id,
                "python_environment": request.local_mlip.python_environment,
                "side_effects_executed": False,
                "remote_upload_performed": False,
                "scheduler_submit_performed": False,
                "qualification_ceiling": "engineering_validation",
            }
        try:
            if runtime_id and python_executable:
                receipt, _package_version, weights_sha256 = _screen_with_registered_local_mlip_runtime(
                    request,
                    runtime_id=runtime_id,
                    python_executable=python_executable,
                )
                backend_version = receipt.backend_version
            else:
                calculator, backend_version, weights_sha256 = _local_mlip_calculator(
                    request.local_mlip
                )

                def calculator_factory() -> Any:
                    return calculator
        except (ImportError, OSError, RuntimeError, TypeError, ValueError) as exc:
            code = str(exc) or "local_mlip_load_failed"
            return {
                "status": "blocked",
                "operation": "structure_screening_and_vasp_prepare_preview",
                "blockers": [code],
                "model_id": request.local_mlip.model_id,
                "device": request.local_mlip.device,
                "python_environment": runtime_id or "mcp-process",
                "side_effects_executed": False,
                "remote_upload_performed": False,
                "scheduler_submit_performed": False,
                "qualification_ceiling": "engineering_validation",
            }
        model_provenance = {
            "model_id": request.local_mlip.model_id,
            "model_modal": request.local_mlip.model_modal,
            "distribution_version": backend_version,
            "weights_filename": Path(request.local_mlip.weights_path).name,
            "weights_sha256": weights_sha256,
            "device": request.local_mlip.device,
            "python_environment": runtime_id or "mcp-process",
            "optimizer_id": request.local_mlip.optimizer_id,
            "fmax_ev_per_angstrom": request.local_mlip.fmax_ev_per_angstrom,
            "max_steps": request.local_mlip.max_steps,
        }
    try:
        if receipt is None:
            receipt = prescreen_candidate_manifest(
                request,
                calculator_factory=calculator_factory,
                backend_version=backend_version,
            )
    except (ArithmeticError, OSError, RuntimeError, TypeError, ValueError) as exc:
        if request.backend != "local_mlip":
            raise
        return {
            "status": "blocked",
            "operation": "structure_screening_and_vasp_prepare_preview",
            "blockers": [str(exc) or "local_mlip_inference_failed"],
            "model_provenance": model_provenance,
            "side_effects_executed": False,
            "remote_upload_performed": False,
            "scheduler_submit_performed": False,
            "qualification_ceiling": "engineering_validation",
        }
    output_ref = screening_output_ref(receipt)
    prepare_preview = build_vasp_candidate_prepare_preview(
        manifest=request.manifest,
        receipt=receipt,
        output_ref=output_ref,
    )
    return {
        "status": "ok",
        "operation": "structure_screening_and_vasp_prepare_preview",
        "screening_mode": "execute_local",
        "local_backend_executed": True,
        "backend": receipt.backend,
        "backend_version": receipt.backend_version,
        **({"model_provenance": model_provenance} if model_provenance else {}),
        "metric": receipt.metric,
        "unit": receipt.unit,
        "failure_policy": receipt.failure_policy,
        "tie_break": receipt.tie_break,
        "top_k": receipt.top_k,
        "deduplicate_geometry": receipt.deduplicate_geometry,
        "geometry_cluster_count": len(receipt.geometry_clusters),
        "geometry_duplicate_count": sum(
            len(cluster.member_candidate_ids) - 1 for cluster in receipt.geometry_clusters
        ),
        "manifest_id": receipt.manifest_id,
        "manifest_sha256": receipt.manifest_sha256,
        "input_sha256": receipt.manifest_sha256,
        "prescreen_receipt": _dump(receipt),
        "prescreen_output_ref": _dump(output_ref),
        "prescreen_output_sha256": receipt.output_sha256,
        "ranking": [
            {
                "candidate_id": item.candidate_id,
                "rank": item.rank,
                "score": item.score,
                "unit": receipt.unit,
                "structure_sha256": item.structure_sha256,
            }
            for item in receipt.candidate_scores
        ],
        "vasp_prepare_preview": _dump(prepare_preview),
        "output_sha256": prepare_preview.output_sha256,
        "qualification_ceiling": "engineering_candidate_ranking",
        "scientific_qualification_passed": False,
        "vasp_calculation_performed": False,
        "would_write": False,
        "potcar_materialized": False,
        "remote_upload_performed": False,
        "scheduler_submit_performed": False,
        "warnings": [
            (
                "ASE EMT scores are engineering candidate rankings in eV, not DFT energies"
                if receipt.backend == "ase_emt"
                else "Local MLIP energies and forces are screening evidence, not DFT results"
            ),
            "VASP prepare preview does not establish scientific qualification",
        ],
    }


def _confined_local_file(arguments: JsonDict, key: str) -> Path:
    project_value = arguments.get("project_root")
    if "project_root" in arguments and (
        not isinstance(project_value, str) or not project_value.strip()
    ):
        raise ValueError("project_root must be a nonempty absolute project path")
    project = resolve_project_root(project_value)
    root_value = arguments.get("allowed_local_root")
    if not isinstance(root_value, str) or not root_value.strip():
        raise ValueError("allowed_local_root is required")
    root = Path(root_value)
    if not root.is_absolute() or ".." in root.parts or not root.is_relative_to(project):
        raise ValueError("allowed_local_root must be an absolute child of the project")
    assert_no_reparse_path(project, root)
    if not root.is_dir():
        raise ValueError("allowed_local_root must be a directory")
    root = root.resolve(strict=True)
    if not root.is_relative_to(project):
        raise ValueError("allowed_local_root is outside project_root")
    value = arguments.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{key} is required")
    path = Path(value)
    if ".." in path.parts:
        raise ValueError(f"{key} must not contain parent traversal")
    if not path.is_absolute():
        path = root / path
    if not path.is_relative_to(root):
        raise ValueError(f"{key} is outside allowed_local_root")
    assert_no_reparse_path(project, path)
    if not path.is_file():
        raise ValueError(f"{key} must be a regular file")
    resolved = path.resolve(strict=True)
    if not resolved.is_relative_to(root):
        raise ValueError(f"{key} is outside allowed_local_root")
    return resolved


def vasp_modeling_import_remote_mlip_relaxation(arguments: JsonDict) -> JsonDict:
    """Import a transferred cluster MLIP result as a VASP candidate record."""

    input_path = _confined_local_file(arguments, "input_path")
    output_path = _confined_local_file(arguments, "output_path")
    if input_path == output_path:
        raise ValueError("output_path must differ from input_path")
    source_structure = LocalStructureSnapshot.model_validate(arguments["source_structure"])
    canonical_source = LocalStructureSnapshot.from_payload(**source_structure.payload())
    if canonical_source.content_sha256 != source_structure.content_sha256:
        raise ValueError("source_structure content_sha256 does not match its payload")
    record = build_remote_mlip_preoptimization_record(
        summary=arguments["summary"],
        candidate_id=str(arguments["candidate_id"]),
        source_structure=source_structure,
        input_path=input_path,
        output_path=output_path,
        model=str(arguments["model"]),
        model_ref=str(arguments["model_ref"]),
        model_version=str(arguments["model_version"]),
        model_weights_sha256=str(arguments["model_weights_sha256"]),
        decision_context=_context(arguments),
    )
    return {
        "status": "ok",
        "operation": "remote_mlip_relaxation_import",
        "record": _dump(record),
        "qualification_ceiling": record.qualification_ceiling,
        "warnings": list(record.warnings),
        "limitations": [
            "cluster MLIP output remains engineering prescreen evidence",
            "VASP reevaluation requires a bound decision_context and separate input gates",
        ],
    }


def vasp_modeling_rank_candidates(arguments: JsonDict) -> JsonDict:
    request = _request(CandidateRankingRequest, arguments)
    ranking = rank_candidates(request)
    return {
        "status": "ok",
        "operation": "candidate_ranking",
        "ranking": [[candidate, score] for candidate, score in ranking],
        "qualification_ceiling": "engineering_validation",
        "warnings": ["ranking does not establish scientific validity"],
    }


def vasp_modeling_reevaluation_render(arguments: JsonDict) -> JsonDict:
    context = _required_context(arguments)
    record = PreoptimizationRecord.model_validate(arguments.get("record"))
    if record.decision_context.model_dump(mode="json") != context.model_dump(mode="json"):
        raise ValueError("record decision_context does not match the active authority context")
    method_profile = MethodProfile.model_validate(arguments.get("method_profile"))
    potcar_policy = VaspPotcarPolicyManifest.model_validate(arguments.get("potcar_policy"))
    kpoints_payload = arguments.get("kpoints")
    kpoints = VaspKpointsSpec.model_validate(kpoints_payload) if kpoints_payload else None
    request = build_vasp_reevaluation_rendering_request(
        record=record,
        render_id=str(arguments["render_id"]),
        method_profile=method_profile,
        potcar_policy=potcar_policy,
        potcar_content_sha256=str(arguments["potcar_content_sha256"]),
        potcar_byte_length=int(arguments["potcar_byte_length"]),
        incar_tags=dict(arguments.get("incar_tags") or {}),
        kpoints=kpoints,
        canonical_object_id=arguments.get("canonical_object_id"),
        parameter_reasons=arguments.get("parameter_reasons"),
        task_family=arguments.get("task_family"),
        vasp_version=arguments.get("vasp_version"),
    )
    receipt = render_vasp_input_bundle(request)
    return {
        "status": "ok",
        "operation": "vasp_reevaluation_render",
        "render_receipt": _dump(receipt),
        "missing_incar_parameter_reasons": list(
            missing_task_parameter_reasons(request.incar_tags, request.parameter_reasons)
        ),
        "qualification_ceiling": "engineering_validation",
        "warnings": [
            "rendering creates an in-memory input receipt only",
            "final-input approval, materialization, POTCAR verification, and submission remain separate gates",
        ],
    }


def _daily_render_schema(*, restore: bool) -> JsonDict:
    model = VaspDailyInputRenderingReceipt if restore else VaspDailyInputRenderingRequest
    schema = model.model_json_schema()
    definitions = schema.pop("$defs", {})
    for name in (
        "CanonicalStructure",
        "CoordinateSet",
        "MethodProfile",
        "VaspKpointsSpec",
        "VaspPotcarPolicyManifest",
    ):
        definitions[name]["additionalProperties"] = False
    if not restore:
        schema["properties"].pop("execution_mode")
        schema["required"].remove("execution_mode")
    properties: JsonDict = {"receipt" if restore else "request": schema}
    required = list(properties)
    if restore:
        properties["receipt_sha256"] = {"type": "string", "pattern": "^[0-9a-f]{64}$"}
        required.append("receipt_sha256")
    return {
        "type": "object",
        "properties": properties,
        "required": required,
        "additionalProperties": False,
        "$defs": definitions,
    }


def _daily_render(arguments: JsonDict, *, restore: bool) -> JsonDict:
    mode = active_execution_mode() or configured_execution_mode()
    if mode is ExecutionMode.CONTROLLED:
        raise ValueError("daily VASP rendering requires assist or reproducible mode")
    allowed = (
        {"receipt", "receipt_sha256", "execution_mode"}
        if restore
        else {"request", "execution_mode"}
    )
    if set(arguments) - allowed:
        raise ValueError("unsupported daily VASP rendering arguments")
    if arguments.get("execution_mode", mode.value) != mode.value:
        raise ValueError("daily VASP rendering mode must match active route")
    if restore:
        receipt = restore_daily_vasp_input_bundle(
            arguments["receipt"], expected_sha256=arguments["receipt_sha256"]
        )
        if receipt.request.execution_mode != mode.value:
            raise ValueError("saved rendering mode must match active route")
    else:
        payload = dict(arguments["request"])
        if payload.get("execution_mode", mode.value) != mode.value:
            raise ValueError("request mode must match active route")
        payload["execution_mode"] = mode.value
        request = VaspDailyInputRenderingRequest.model_validate_json(
            json.dumps(payload, allow_nan=False)
        )
        receipt = render_daily_vasp_input_bundle(request)
    return {
        "status": "ok",
        "operation": "vasp_input_restore_daily" if restore else "vasp_input_render_daily",
        "execution_mode": mode.value,
        "render_receipt": receipt.model_dump(mode="json"),
        "receipt_sha256": vasp_daily_input_receipt_sha256(receipt),
        "missing_incar_parameter_reasons": list(receipt.missing_incar_parameter_reasons),
        "side_effects_executed": False,
        "qualification_ceiling": "engineering_validation",
        "warnings": [
            "In-memory rendering only; no file materialization, POTCAR verification or execution.",
            "Source references are caller declarations, not authenticated evidence.",
            "Charge, spin and method metadata do not infer INCAR electronic-state settings.",
            "Rendered inputs do not establish scientific validity or production qualification.",
        ],
    }


def vasp_input_render_daily(arguments: JsonDict) -> JsonDict:
    return _daily_render(arguments, restore=False)


def vasp_input_restore_daily(arguments: JsonDict) -> JsonDict:
    return _daily_render(arguments, restore=True)


def _spec(
    name: str,
    description: str,
    model: type[Any],
    handler: Callable[[JsonDict], JsonDict],
) -> ToolSpec:
    return ToolSpec(
        name=name, description=description, input_schema=_schema(model), handler=handler
    )


def vasp_modeling_tools() -> list[ToolSpec]:
    return [
        *[
            ToolSpec(
                name=name,
                description=description,
                input_schema=_daily_render_schema(restore=restore),
                handler=handler,
                annotations={
                    "readOnlyHint": True,
                    "destructiveHint": False,
                    "idempotentHint": True,
                    "openWorldHint": False,
                },
            )
            for name, description, restore, handler in (
                (
                    "vasp_input_render_daily",
                    "Preview explicit canonical structure, constraints, method and VASP parameters in memory in assist/reproducible mode. INCAR includes active assignments, relevant omitted tags, and significant VASP defaults.",
                    False,
                    vasp_input_render_daily,
                ),
                (
                    "vasp_input_restore_daily",
                    "Revalidate saved daily input content and lineage against a separately retained receipt digest; no file reads, writes or execution.",
                    True,
                    vasp_input_restore_daily,
                ),
            )
        ],
        ToolSpec(
            name="vasp_modeling_profile",
            description="Report the local VASP modeling adapters and dependency availability.",
            input_schema={
                "type": "object",
                "properties": {},
                "required": [],
                "additionalProperties": False,
            },
            handler=vasp_modeling_profile,
        ),
        _spec(
            "vasp_modeling_slab_candidates",
            "Enumerate pymatgen slab and surface termination candidates.",
            SlabModelingRequest,
            vasp_modeling_slab_candidates,
        ),
        _spec(
            "vasp_modeling_adsorption_sites",
            "Enumerate validated ontop/bridge/hollow sites; fcc/hcp hollow labels use next-layer registry geometry on supported close-packed slabs.",
            AdsorbateModelingRequest,
            vasp_modeling_adsorption_sites,
        ),
        _spec(
            "vasp_modeling_adsorbate_candidates",
            "Enumerate bounded adsorbate coverage candidates and requested azimuth angles about the surface normal; output records each angle and optional adsorbate anchor atom.",
            AdsorbateModelingRequest,
            vasp_modeling_adsorbate_candidates,
        ),
        _spec(
            "vasp_modeling_supercell",
            "Build a pymatgen supercell candidate.",
            SupercellModelingRequest,
            vasp_modeling_supercell,
        ),
        _spec(
            "vasp_modeling_defect_candidates",
            "Enumerate vacancy or substitution candidates.",
            DefectModelingRequest,
            vasp_modeling_defect_candidates,
        ),
        _spec(
            "vasp_modeling_neb_interpolate",
            "Generate ASE NEB intermediate images.",
            NebInterpolationRequest,
            vasp_modeling_neb_interpolate,
        ),
        _spec(
            "vasp_modeling_geometry_preoptimize",
            "Run bounded ASE geometry preoptimization with the explicit EMT development calculator.",
            GeometryOptimizationRequest,
            vasp_modeling_geometry_preoptimize,
        ),
        _spec(
            "vasp_modeling_neb_optimize",
            "Run bounded local ASE NEB optimization with the explicit EMT development calculator.",
            NebOptimizationRequest,
            vasp_modeling_neb_optimize,
        ),
        _spec(
            "vasp_modeling_phonon_displacements",
            "Generate phonopy displacement supercells.",
            PhononDisplacementRequest,
            vasp_modeling_phonon_displacements,
        ),
        _spec(
            "vasp_modeling_phonon_analyze",
            "Analyze a supplied phonopy force set.",
            PhononAnalysisRequest,
            vasp_modeling_phonon_analyze,
        ),
        _spec(
            "vasp_modeling_elastic_strains",
            "Generate elastic strain candidates.",
            ElasticStrainRequest,
            vasp_modeling_elastic_strains,
        ),
        _spec(
            "vasp_modeling_elastic_analyze",
            "Fit an elastic tensor from supplied stress data.",
            ElasticAnalysisRequest,
            vasp_modeling_elastic_analyze,
        ),
        _spec(
            "vasp_modeling_defect_formation_energy",
            "Calculate a decision-bound defect formation energy from supplied evidence.",
            DefectFormationEnergyRequest,
            vasp_modeling_defect_formation_energy,
        ),
        _spec(
            "vasp_modeling_pyxtal_candidates",
            "Generate bounded pyxtal crystal candidates.",
            CrystalSearchRequest,
            vasp_modeling_pyxtal_candidates,
        ),
        _spec(
            "vasp_modeling_genetic_search",
            "Run bounded ASE genetic candidate search with the explicit EMT prescreen calculator.",
            GeneticSearchRequest,
            vasp_modeling_genetic_search,
        ),
        _spec(
            "vasp_modeling_preoptimize_candidates",
            "Preoptimize existing candidates with the explicit EMT development calculator.",
            PreoptimizationRequest,
            vasp_modeling_preoptimize_candidates,
        ),
        _spec(
            "vasp_modeling_structure_screen_preview",
            (
                "Read a manifest with validated schema, hash, and reference consistency; this "
                "does not authenticate its issuer. Optionally run the registered local ASE EMT "
                "engineering prescreen, rank by potential_energy in eV with stable candidate-id "
                "tie-break, and build an in-memory VASP prepare preview for top_k. Preview mode "
                "does not run ASE; execute_local does not write, upload, submit, or qualify science."
            ),
            StructureScreeningRequest,
            vasp_modeling_structure_screen_preview,
        ),
        ToolSpec(
            name="vasp_modeling_import_remote_mlip_relaxation",
            description=(
                "Import a transferred cluster MLIP relaxation into a bounded VASP candidate record. "
                "output_path is an existing input result, not a file to create. Reads both local "
                "files only after project/root/no-link checks. Set project_root explicitly or "
                "through the project process environment. Never submits or executes a model."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "project_root": {"type": "string", "minLength": 1},
                    "candidate_id": {"type": "string", "minLength": 1},
                    "source_structure": {"type": "object"},
                    "summary": {"type": ["object", "string"]},
                    "input_path": {"type": "string", "minLength": 1},
                    "output_path": {"type": "string", "minLength": 1},
                    "allowed_local_root": {"type": "string", "minLength": 1},
                    "model": {"type": "string", "minLength": 1},
                    "model_ref": {"type": "string", "minLength": 1},
                    "model_version": {"type": "string", "minLength": 1},
                    "model_weights_sha256": {
                        "type": "string",
                        "pattern": "^[0-9a-f]{64}$",
                    },
                },
                "required": [
                    "candidate_id",
                    "source_structure",
                    "summary",
                    "input_path",
                    "output_path",
                    "allowed_local_root",
                    "model",
                    "model_ref",
                    "model_version",
                    "model_weights_sha256",
                ],
                "additionalProperties": False,
            },
            handler=vasp_modeling_import_remote_mlip_relaxation,
            annotations={
                "readOnlyHint": True,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": False,
            },
        ),
        _spec(
            "vasp_modeling_rank_candidates",
            "Rank candidate scores deterministically.",
            CandidateRankingRequest,
            vasp_modeling_rank_candidates,
        ),
        ToolSpec(
            name="vasp_modeling_reevaluation_render",
            description="Render a VASP reevaluation input receipt from an authority-bound preoptimization record.",
            input_schema={
                "type": "object",
                "properties": {
                    "record": {"type": "object"},
                    "render_id": {"type": "string", "minLength": 1},
                    "method_profile": {"type": "object"},
                    "potcar_policy": {"type": "object"},
                    "potcar_content_sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
                    "potcar_byte_length": {"type": "integer", "minimum": 1},
                    "incar_tags": {"type": "object"},
                    "parameter_reasons": {
                        "type": "object",
                        "additionalProperties": {"type": "string"},
                    },
                    "task_family": {"type": "string", "minLength": 1},
                    "vasp_version": {"type": "string", "minLength": 1},
                    "kpoints": {"type": ["object", "null"]},
                    "canonical_object_id": {"type": ["string", "null"]},
                },
                "required": [
                    "record",
                    "render_id",
                    "method_profile",
                    "potcar_policy",
                    "potcar_content_sha256",
                    "potcar_byte_length",
                ],
                "additionalProperties": False,
            },
            handler=vasp_modeling_reevaluation_render,
        ),
    ]
