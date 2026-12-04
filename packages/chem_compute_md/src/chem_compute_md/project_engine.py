"""Prepared GROMACS task adapter for the ordinary project service.

This intentionally accepts an already built ``.tpr``. It does not pretend to
be a system builder; source ``.mdp/.gro/.top/.itp`` changes require a new TPR.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, ClassVar

from chem_compute_core.project_engine import NativeProjectEngine, project_source, resource_blockers
from chem_compute_core.project_runtime_ports import project_runtime_scope

from chem_compute_md import daily_runtime


class MdProjectEngine(NativeProjectEngine):
    engine_id = "md"
    adapter_version = "chem.compute.md.prepared-tpr.v1"
    capabilities: ClassVar[dict[str, Any]] = {
        "input_mode": "already_prepared_tpr",
        "supported_task_families": ["gromacs_prepared_run", "existing_energy_msd_rdf_analysis"],
        "limitations": ["Does not build a system or recompile MDP/topology changes into a TPR.",
            "Uses the existing bounded GROMACS daily route; statistical qualification remains separate.",
            "The selected remote GROMACS module/executable must be configured and probed."],
    }

    def sources(self, arguments: Any) -> Any:
        selected = arguments.get("tpr_path") or arguments.get("input_file") or arguments.get("input_path")
        if not selected:
            raise ValueError("gromacs_tpr_path_required")
        path = project_source(arguments, selected)
        if path.suffix.lower() != ".tpr":
            raise ValueError("gromacs_prepared_tpr_required")
        return {path.name: path}

    def check(self, contents: Any, arguments: Any) -> Any:
        names = list(contents)
        blockers = [] if len(names) == 1 and names[0].lower().endswith(".tpr") else ["gromacs_prepared_tpr_required"]
        resources = resource_blockers(arguments)
        return {"blockers": blockers, "warnings": [
            "prepared TPR is an input identity; this adapter does not build a GROMACS system"
        ], "can_submit": not blockers and not resources, "configuration_blockers": resources,
        "input_file": names[0] if names else None, "engine_adapter_version": self.adapter_version,
        "requires_recompile_on_source_change": True}

    def call(self, action: Any, arguments: Any) -> Any:
        if action not in {"submit", "analyze"}:
            return super().call(action, arguments)
        args = {**arguments, "engine": self.engine_id, "operation": action, "project_operation": action,
                "tpr_path": Path(arguments.get("input_file") or arguments.get("tpr_path") or "md.tpr").name}
        if action == "submit":
            blockers = resource_blockers(args)
            if blockers:
                return {"status": "blocked", "blockers": blockers, "can_submit": False}
            failure, record = self.runtime.check_prepared(args)
            if failure:
                return failure
            if arguments.get("execute") is True:
                staged = self.runtime.stage_prepared(args)
                if staged.get("blockers"):
                    return staged
            args["expected_input_identity"] = record["input_identity"]
        with project_runtime_scope(self.runtime):
            result = daily_runtime.md_engine_gromacs_run(args)
        if action == "submit" and result.get("job_id"):
            result["scheduler_identity"] = self.runtime.capture_scheduler_identity(args, result["job_id"])
        return {**result, "submit_executed": result.get("submission_performed", False)}

    def script(self, arguments: Any) -> Any:
        raise ValueError("gromacs_uses_existing_daily_submit_handler")

    def output_names(self, arguments: Any) -> Any:
        deffnm = str(arguments.get("deffnm") or Path(arguments.get("input_file") or "run.tpr").stem)
        return [deffnm + suffix for suffix in (".log", ".edr", ".xtc", ".gro", ".cpt")] + ["stdout", "stderr"]

    def log_names(self, arguments: Any) -> Any:
        return [self.output_names(arguments)[0], "stdout", "stderr"]

    def progress(self, logs: Any, arguments: Any) -> Any:
        return {"status": "observed", "percentage": None,
                "source_files": [item.get("name") for item in logs],
                "qualification": "md_progress_requires_explicit_step_observation"}
