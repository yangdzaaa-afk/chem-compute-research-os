"""Native Gaussian project actions sharing the daily input checks and parser."""

from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path
from typing import Any, ClassVar

from chem_compute_core.project_engine import NativeProjectEngine, project_source, resource_blockers
from chem_compute_core.project_structure_io import read_xyz_structure
from chem_compute_core.runtime_support import quote_linux

from chem_compute_gaussian import toolkit
from chem_compute_gaussian.daily_inputs import (
    _input_checks,
    _memory_mb,
    render_gaussian_batch_sbatch,
)
from chem_compute_gaussian.workbench_adapter import GaussianWorkbenchAdapter


class GaussianProjectEngine(NativeProjectEngine):
    engine_id = "gaussian"
    adapter_version = "chem.compute.gaussian.native-project.v1"
    capabilities: ClassVar[dict[str, Any]] = {
        "input_mode": "existing_explicit_cartesian_gjf_com",
        "supported_task_families": ["single_point", "optimization", "frequency", "opt_freq"],
        "recovery_modes": ["original", "final_geometry"],
        "limitations": ["The existing daily audit requires explicit Cartesian geometry and matching Link0 resources.",
            "Link1, checkpoint geometry, external/restart inputs use their existing specialized route.",
            "Registration does not confirm a configured Gaussian executable or scientific qualification."],
    }

    def sources(self, arguments: Any) -> Any:
        selected = arguments.get("input_path") or arguments.get("input_file")
        if not selected:
            raise ValueError("gaussian_input_file_required")
        path = project_source(arguments, selected)
        if path.suffix.lower() not in {".gjf", ".com"}:
            raise ValueError("gaussian_input_gjf_or_com_required")
        sources = {path.name: path}
        for value in arguments.get("input_paths") or []:
            child = project_source(arguments, value)
            if child.name in sources and child != sources[child.name]:
                raise ValueError("input_basename_conflict")
            sources[child.name] = child
        return sources

    def check(self, contents: Any, arguments: Any) -> Any:
        names = [name for name in contents if Path(name).suffix.lower() in {".gjf", ".com"}]
        if len(names) != 1:
            raise ValueError("one_gaussian_input_file_required")
        name = names[0]
        text = contents[name].decode("utf-8")
        resources = resource_blockers(arguments)
        audit = toolkit.audit_input_text({"text": text})
        blockers = list(audit.get("blockers") or [])
        if not resources:
            audit, native_blockers, _ = _input_checks(text, arguments["resources"])
            blockers.extend(native_blockers)
        if arguments.get("resources", {}).get("nodes", 1) != 1:
            resources.append("gaussian_requires_one_explicit_node")
        script = self.script({**arguments, "input_file": name}) if not resources else None
        return {"blockers": list(dict.fromkeys(blockers)), "warnings": audit.get("warnings", []),
                "can_submit": not blockers and not resources, "configuration_blockers": resources,
                "input_file": name, "input_audit": audit, "engine_adapter_version": self.adapter_version,
                "slurm_script_sha256": hashlib.sha256(script.encode()).hexdigest() if script else None}

    def script(self, arguments: Any) -> Any:
        resources = arguments["resources"]
        name = Path(arguments["input_file"]).name
        module = str(arguments.get("module") or os.environ.get("CHEM_COMPUTE_GAUSSIAN_MODULE") or "")
        executable = str(arguments.get("executable") or os.environ.get("CHEM_COMPUTE_GAUSSIAN_EXECUTABLE") or "g16")
        script = render_gaussian_batch_sbatch(task_name=Path(name).stem, input_file=name,
            partition=resources["partition"], node=None, cpus=resources["ntasks"],
            mem=f"{_memory_mb(str(resources['mem']))}M", scratch_root=arguments["remote_workdir"] + "/.scratch")
        script = script.replace("#SBATCH --exclusive\n", f"#SBATCH --time={resources['walltime']}\n")
        script = script.replace("set -euo pipefail\n", "set -euo pipefail\nset -o noclobber\n" +
                                ("module load " + quote_linux(module) + "\n" if module else ""))
        script = script.replace("\ng16 <", "\n" + quote_linux(executable) + " <")
        return script

    def output_names(self, arguments: Any) -> Any:
        stem = Path(arguments.get("input_file") or "input.gjf").stem
        return [stem + ".log", stem + ".chk", stem + ".fchk", "stdout", "stderr"]

    def log_names(self, arguments: Any) -> Any:
        return [self.output_names(arguments)[0], "stdout", "stderr"]

    def recovery_artifact_name(self, arguments: Any) -> Any:
        return self.output_names(arguments)[0]

    def final_geometry_inputs(self, inputs: Any, output: Any, arguments: Any) -> Any:
        name = Path(str(arguments["input_file"])).name
        adapter = GaussianWorkbenchAdapter()
        original = adapter.read_structure(name, inputs[name])
        if original["blockers"]:
            raise ValueError("gaussian_final_geometry_original_input_not_editable:" + ",".join(original["blockers"]))
        if original["metadata"]["link1_count"]:
            raise ValueError("gaussian_final_geometry_link1_requires_specialized_route")
        parsed = toolkit.parse_gaussian_file({"path": str(output),
            "python": sys.executable, "use_cclib": True})["parsed"]
        geometry = (parsed.get("cclib") or {}).get("geometry_xyz")
        if parsed.get("cclib_status", {}).get("status") != "ok" or not geometry or parsed.get("source_unchanged") is False:
            raise ValueError("gaussian_complete_final_geometry_unavailable")
        observed = read_xyz_structure(self.engine_id, "final.xyz", geometry.encode("utf-8"))
        if observed["blockers"] or observed["symbols"] != original["symbols"]:
            raise ValueError("gaussian_final_geometry_site_mapping_mismatch")
        # cclib's complete XYZ is used here. The summary's last_atomcoords is
        # intentionally unsuitable because it contains at most twenty atoms.
        observed["site_ids"] = original["site_ids"]
        return {**inputs, name: adapter.write_structure(name, inputs[name], observed)}

    def progress(self, logs: Any, arguments: Any) -> Any:
        name = self.output_names(arguments)[0]
        item: dict[str, Any] = next((item for item in logs if item["name"] == name), {})
        parsed = toolkit.parse_gaussian_text(item.get("text", ""), source=name)
        return {"status": "observed" if item.get("status") == "observed" else "unavailable",
                "percentage": None, "parsed": parsed, "source_file": {
                    key: item[key] for key in ("name", "tail_sha256", "mtime_ns", "truncated") if key in item}}

    def parse(self, workdir: Path, arguments: Any) -> Any:
        name = self.output_names(arguments)[0]
        parsed = toolkit.parse_gaussian_file({"path": str(workdir / name),
            "python": sys.executable, "use_cclib": True})
        geometry = (parsed.get("parsed") or {}).get("cclib", {}).get("geometry_xyz")
        return {"status": "analyzed", "result": parsed, "details": {"analysis": parsed},
                "analysis_result": parsed.get("parsed") or {},
                "structure_preview_unavailable": not bool(geometry),
                "visualization_structures": [{"role": "observed", "format": "xyz", "source_name": name,
                                               "data": geometry}] if geometry else [],
                "output_parsed": True, "parser_contract": "gaussian.toolkit.native.v1",
                "warnings": parsed.get("parsed", {}).get("warnings", [])}
