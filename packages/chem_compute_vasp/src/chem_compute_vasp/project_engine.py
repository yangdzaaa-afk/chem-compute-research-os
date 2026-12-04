"""Native VASP project actions using the existing scientific parsers."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, ClassVar

from chem_compute_core.contracts import ArtifactReceipt
from chem_compute_core.project_engine import NativeProjectEngine, project_source, resource_blockers
from chem_compute_core.runtime_support import quote_linux

from chem_compute_vasp.daily_inputs import (
    check_relax,
    check_static,
    parse_potcar_metadata_bytes,
    render_vasp_slurm_script,
)
from chem_compute_vasp.parse import VaspRealOutputDirectoryRequest, parse_vasp_real_output_directory
from chem_compute_vasp.text_output import stream_outcar_summary


class VaspProjectEngine(NativeProjectEngine):
    engine_id = "vasp"
    adapter_version = "chem.compute.vasp.native-project.v1"
    capabilities: ClassVar[dict[str, Any]] = {
        "input_mode": "complete_local_native_bundle",
        "supported_task_families": ["static", "single_point", "relax", "optimization"],
        "recovery_modes": ["original", "final_geometry"],
        "limitations": ["Requires local POSCAR, INCAR, KPOINTS and POTCAR; POTCAR content is never returned.",
            "Remote VASPKIT POTCAR generation and specialized NEB/restart workflows retain the existing MCP adapter.",
            "Engine software availability is not established by registration."],
    }

    def sources(self, arguments: Any) -> Any:
        source = arguments.get("source_directory")
        selected = arguments.get("input_path") or arguments.get("input_file")
        if source:
            root = project_source(arguments, source)
        elif selected:
            root = project_source(arguments, selected).parent
        else:
            raise ValueError("vasp_source_directory_or_poscar_required")
        files = {name: root / name for name in ("POSCAR", "INCAR", "KPOINTS", "POTCAR")}
        if selected:
            structure = project_source(arguments, selected)
            if structure.name not in {"POSCAR", "CONTCAR"} and structure.suffix.lower() not in {".vasp", ".poscar"}:
                raise ValueError("vasp_selected_native_structure_required")
            files["POSCAR"] = structure
        if not files["POTCAR"].is_file():
            raise ValueError("native_vasp_remote_potcar_preparation_not_connected_supply_complete_local_bundle")
        for value in arguments.get("input_paths") or []:
            path = project_source(arguments, value)
            if path.name in files and path != files[path.name]:
                raise ValueError("input_basename_conflict")
            files[path.name] = path
        return files

    def check(self, contents: Any, arguments: Any) -> Any:
        from pymatgen.io.vasp.inputs import Incar, Kpoints, Poscar

        required = {"POSCAR", "INCAR", "KPOINTS", "POTCAR"}
        blockers = ["vasp_native_input_missing:" + name for name in sorted(required - contents.keys())]
        if blockers:
            return {"blockers": blockers}
        structure = Poscar.from_str(contents["POSCAR"].decode("utf-8"))
        incar = Incar.from_str(contents["INCAR"].decode("utf-8"))
        kpoints = Kpoints.from_str(contents["KPOINTS"].decode("utf-8"))
        potential = parse_potcar_metadata_bytes(contents["POTCAR"])
        if potential["symbols"] != structure.site_symbols or potential["dataset_end_count"] != len(structure.site_symbols):
            blockers.append("potcar_order_or_dataset_count_mismatch")
        if int(incar.get("IMAGES", 0)):
            blockers.append("neb_requires_existing_specialized_project_handler")
        family = str(arguments.get("task_family") or "").lower()
        if family and family not in {"default", "static", "single_point", "sp", "relax", "opt", "optimization"}:
            blockers.append("native_vasp_project_task_family_not_connected")
        task_family_check = (check_relax if family in {"relax", "opt", "optimization"} else check_static)(
            Path(arguments["workdir"]), {key: str(value) for key, value in incar.items()}, {},
            {"failure_class": "not_enough_output"}, "preflight")
        blockers.extend(task_family_check.get("blockers") or [])
        resources = resource_blockers(arguments)
        script = self.script(arguments) if not resources else None
        return {"blockers": blockers, "warnings": [], "can_submit": not blockers and not resources,
                "configuration_blockers": resources, "engine_adapter_version": self.adapter_version,
                "input_file": "POSCAR", "atom_count": len(structure.structure),
                "task_family_check": task_family_check,
                "species": structure.site_symbols, "incar_tags": dict(incar),
                "kpoints_style": str(kpoints.style),
                "potential_metadata": {key: potential[key] for key in ("symbols", "dataset_end_count", "potential_family")},
                "slurm_script_sha256": hashlib.sha256(script.encode()).hexdigest() if script else None}

    def script(self, arguments: Any) -> Any:
        resources = arguments["resources"]
        name = str(arguments.get("job_name") or arguments["task_id"])
        module = str(arguments.get("module") or os.environ.get("CHEM_COMPUTE_VASP_MODULE") or "")
        executable = str(arguments.get("executable") or os.environ.get("CHEM_COMPUTE_VASP_EXECUTABLE") or "vasp_std")
        script = render_vasp_slurm_script(workdir=arguments["remote_workdir"], job_name=name,
            partition=resources["partition"], node="", runtime=resources, module=module, executable=executable)
        script = script.replace("#SBATCH --nodelist=\n", "")
        script = script.replace("set -euo pipefail\n", "\n".join([
            f"#SBATCH --mem={str(resources['mem']).upper().removesuffix('B')}", "#SBATCH --output=vasp.out",
            "#SBATCH --error=vasp.err", "set -euo pipefail", ""]))
        if not module:
            script = script.replace("module load \n", "")
        launcher = str(arguments.get("launcher") or "srun")
        if launcher not in {"srun", "mpirun"}:
            raise ValueError("launcher_must_be_srun_or_mpirun")
        launch = [launcher]
        if launcher == "srun" and arguments.get("mpi_type"):
            launch.append("--mpi=" + arguments["mpi_type"])
        if launcher == "mpirun":
            launch.extend(["-np", str(resources["ntasks"])])
        launch.append(executable)
        script = script.replace("srun " + executable, " ".join(quote_linux(value) for value in launch))
        if arguments.get("mpi_library"):
            script = script.replace("set -euo pipefail\n", "set -euo pipefail\nexport I_MPI_PMI_LIBRARY=" + quote_linux(arguments["mpi_library"]) + "\n")
        return script

    def output_names(self, arguments: Any) -> Any:
        return ["OUTCAR", "OSZICAR", "CONTCAR", "vasprun.xml", "vasp.out", "vasp.err", "DOSCAR", "EIGENVAL"]

    def log_names(self, arguments: Any) -> Any:
        return ["OSZICAR", "OUTCAR", "vasp.out", "vasp.err"]

    def recovery_artifact_name(self, arguments: Any) -> Any:
        return "CONTCAR"

    def final_geometry_inputs(self, inputs: Any, output: Any, arguments: Any) -> Any:
        import numpy as np
        from pymatgen.io.vasp.inputs import Incar, Poscar

        original = Poscar.from_str(inputs["POSCAR"].decode("utf-8"))
        observed_bytes = output.read_bytes()
        observed = Poscar.from_str(observed_bytes.decode("utf-8"))
        if ([str(site.specie) for site in original.structure] !=
            [str(site.specie) for site in observed.structure]):
            raise ValueError("vasp_final_geometry_site_mapping_mismatch")
        if (not np.isfinite(observed.structure.cart_coords).all()
            or not np.isfinite(observed.structure.lattice.matrix).all()
            or observed.structure.volume <= 0):
            raise ValueError("vasp_final_geometry_invalid")
        # CONTCAR preserves VASP's site order. A geometry continuation must
        # preserve its selective-dynamics mask as well as the element order.
        original_mask = (np.asarray(original.selective_dynamics, dtype=bool)
                         if original.selective_dynamics is not None
                         else np.ones((len(original.structure), 3), dtype=bool))
        observed_mask = (np.asarray(observed.selective_dynamics, dtype=bool)
                         if observed.selective_dynamics is not None
                         else np.ones((len(observed.structure), 3), dtype=bool))
        if not np.array_equal(original_mask, observed_mask):
            raise ValueError("vasp_final_geometry_constraints_changed")
        incar = Incar.from_str(inputs["INCAR"].decode("utf-8"))
        if (int(incar.get("ISTART", 0)) > 0 or int(incar.get("ICHARG", 2)) in {1, 11}
            or incar.get("LPARD", False)
            or set(inputs) & {"WAVECAR", "CHGCAR", "WAVEDER", "TMPCAR"}):
            raise ValueError("vasp_final_geometry_electronic_restart_requires_specialized_route")
        return {**inputs, "POSCAR": observed_bytes}

    def progress(self, logs: Any, arguments: Any) -> Any:
        from chem_compute_vasp.daily_science import incar_values
        from chem_compute_vasp.oszicar_electronic import parse_oszicar_electronic_history

        texts = {item["name"]: item.get("text", "") for item in logs}
        oszicar: dict[str, Any] = next((item for item in logs if item.get("name") == "OSZICAR"), {})
        history = {"status": "unavailable", "reason": "oszicar_not_observed"}
        if oszicar.get("status") == "observed":
            text = texts.get("OSZICAR", "")
            if not text:
                history["reason"] = "oszicar_empty"
            elif oszicar.get("truncated"):
                history["reason"] = "oszicar_tail_requires_complete_header"
            else:
                # The source-bound parser accepts verified artifacts, not raw
                # text. Materialize only this bounded observation temporarily;
                # an empty/partial log must never prevent the log view itself.
                data = text.encode("utf-8")
                parent = arguments.get("evidence_root") or os.environ.get("CHEM_COMPUTE_EVIDENCE_ROOT")
                with TemporaryDirectory(prefix="vasp-log-observation-", dir=parent) as directory:
                    path = Path(directory) / "OSZICAR"
                    path.write_bytes(data)
                    artifact = ArtifactReceipt(artifact_id="workbench-oszicar-observation",
                        uri=str(path), sha256=hashlib.sha256(data).hexdigest(), byte_size=len(data),
                        media_type="text/plain", role="observation")
                    try:
                        history = parse_oszicar_electronic_history(artifact)
                    except ValueError as exc:
                        history = {"status": "unavailable", "reason": str(exc)}
        return {"status": "observed", "percentage": None, "electronic_history": history,
                "source_files": [{key: item[key] for key in ("name", "tail_sha256", "mtime_ns", "truncated") if key in item} for item in logs],
                "observed_incar": incar_values(texts.get("OUTCAR", ""))}

    def parse(self, workdir: Path, arguments: Any) -> Any:
        package = parse_vasp_real_output_directory(VaspRealOutputDirectoryRequest(
            task_id=arguments["task_id"], run_label=workdir.name, output_directory=str(workdir)))
        payload = package.model_dump(mode="json")
        summary = stream_outcar_summary(workdir / "OUTCAR", poscar_path=workdir / "POSCAR")
        analysis = {"energy_ev": summary.get("total_energy_ev"),
            "max_force_ev_per_ang": summary.get("max_force_ev_per_ang"), "outcar_summary": summary,
            "convergence": payload["parsed_result"]["data"].get("convergence_summary"),
            "scientific_warnings": list(payload.get("parser_quality_gate", {}).get("blockers") or []),
            "qualification_ceiling": "not_qualified"}
        geometry = workdir / "CONTCAR"
        structures = ([{"role": "observed", "format": "vasp", "source_name": "CONTCAR",
                        "data": geometry.read_text(encoding="utf-8")}]
                      if geometry.is_file() and geometry.stat().st_size <= 2_000_000 else [])
        return {"status": "analyzed", "result": payload, "details": {"analysis": payload},
                "analysis_result": analysis,
                "visualization_structures": structures,
                "output_parsed": True, "parser_contract": "vasp.output.real_directory.v2",
                "warnings": payload.get("limitations", [])}
