"""Existing manifest-based MLIP batch routes with shared project input history."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, ClassVar

from chem_compute_core.project_engine import NativeProjectEngine, project_source
from chem_compute_core.project_runtime_ports import project_runtime_scope

from chem_compute_ml import mlip_runtime


class MlProjectEngine(NativeProjectEngine):
    engine_id = "ml"
    adapter_version = "chem.compute.ml.manifest-batch.v1"
    capabilities: ClassVar[dict[str, Any]] = {
        "input_mode": "existing_chem_mlip_batch_manifest_v1",
        "supported_task_families": ["existing_mlip_score_relax_batch"],
        "limitations": ["Uses the existing remote CPU batch process; this is not general ML training or a Slurm job.",
            "Structures and a known physical weight file must have measured hashes; packaged weight aliases without file identity remain blocked.",
            "The manifest output paths must bind this run; runtime availability and scientific validity remain separate."],
    }

    def sources(self, arguments: Any) -> Any:
        selected = arguments.get("manifest_path") or arguments.get("input_path")
        if not selected:
            raise ValueError("mlip_manifest_path_required")
        path = project_source(arguments, selected)
        if path.suffix.lower() != ".json":
            raise ValueError("mlip_manifest_json_required")
        return {path.name: path}

    def check(self, contents: Any, arguments: Any) -> Any:
        name = next(iter(contents), None)
        if not name:
            return {"blockers": ["mlip_manifest_path_required"]}
        manifest = json.loads(contents[name])
        blockers = []
        if not isinstance(manifest, dict) or manifest.get("schema_version") != "chem_mlip_batch_manifest.v1":
            blockers.append("existing_mlip_batch_manifest_required")
        elif not manifest.get("structures") or not manifest.get("model") or not manifest.get("weight_ref"):
            blockers.append("mlip_manifest_structures_model_weight_required")
        else:
            checked = mlip_runtime._validate_mlip_paths([str(item) for item in manifest["structures"]])
            if checked:
                blockers.extend(checked.get("blockers") or [])
            project_root = str(arguments.get("remote_root") or "").rstrip("/")
            if not project_root or any(not str(item).startswith(project_root + "/") for item in manifest["structures"]):
                blockers.append("mlip_structures_outside_selected_remote_project")
        configuration_blockers, remote_identity = [], {}
        weight = (mlip_runtime.WEIGHTS.get(manifest.get("model"), {}).get(manifest.get("weight_ref")) or {})
        weight_path = weight.get("path")
        if not weight_path:
            configuration_blockers.append("mlip_packaged_weight_file_identity_not_connected")
        dependency_roots = [str(arguments.get("remote_root") or ""), mlip_runtime.REMOTE_RUNTIME_ROOT]
        if not blockers and weight_path and arguments.get("execute") is True:
            with project_runtime_scope(self.runtime):
                remote_identity = self.runtime.inspect_dependencies(arguments,
                    [*manifest["structures"], weight_path], dependency_roots)
        elif not blockers:
            configuration_blockers.append("mlip_remote_input_identity_check_required")
        remote_manifest = str(arguments.get("remote_workdir") or "").rstrip("/") + "/" + name
        if manifest.get("results_path") != remote_manifest + ".results.jsonl" or manifest.get("summary_path") != remote_manifest + ".summary.json":
            blockers.append("mlip_manifest_output_paths_must_bind_this_run")
        return {"blockers": blockers, "warnings": [mlip_runtime.EVIDENCE_BOUNDARY],
                "can_submit": not blockers and not configuration_blockers, "input_file": name,
                "configuration_blockers": configuration_blockers,
                "remote_input_identity": remote_identity, "remote_dependency_roots": dependency_roots,
                "engine_adapter_version": self.adapter_version,
                "manifest_summary": {key: manifest.get(key) for key in ("model", "weight_ref", "operation")}}

    def call(self, action: Any, arguments: Any) -> Any:
        if action == "prepare":
            return super().call(action, arguments)
        try:
            args = {**arguments, "engine": "ml", "project_operation": action,
                    "dry_run": arguments.get("execute") is not True}
            name = arguments.get("input_file") or Path(str(arguments.get("manifest_path") or "manifest.json")).name
            remote_manifest = str(arguments["remote_workdir"]).rstrip("/") + "/" + name
            args["manifest_path"] = remote_manifest
            if action == "submit":
                failure, _record = self.runtime.check_prepared(args)
                if failure:
                    return failure
                if arguments.get("execute") is True:
                    staged = self.runtime.stage_prepared(args)
                    if staged.get("blockers"):
                        return staged
                with project_runtime_scope(self.runtime):
                    result = mlip_runtime.mlip_submit_batch(args)
                executed = result.get("remote_execution", {}).get("status") == "completed"
                receipt = mlip_runtime.project_batch_receipt(result, execution_performed=executed,
                    blockers=result.get("blockers") or [], manifest_path=arguments.get("manifest_path"))
                if receipt["mlip_batch_completed"]:
                    return {**result, **receipt, "execution_performed": True, "submit_executed": True}
                if arguments.get("execute") is True and result.get("remote_execution"):
                    return {**result, **receipt, "status": "uncertain", "submission_uncertain": True,
                            "retry_permitted": False, "next_action": "reconcile"}
                return {**result, **receipt}
            if action == "status":
                with project_runtime_scope(self.runtime):
                    return mlip_runtime.mlip_batch_status(args)
            if action == "collect":
                with project_runtime_scope(self.runtime):
                    observed = mlip_runtime.mlip_collect_batch_results(args)
                if str(observed.get("status") or "").lower() in {"block", "blocked", "failed"}:
                    return observed
                return self.runtime.collect(args, self.output_names(args), require_terminal=False)
            if action == "analyze":
                return self.runtime.analyze(args, self.parse)
        except (ValueError, OSError, KeyError, TypeError) as exc:
            return {"status": "blocked", "blockers": [str(exc)], "can_submit": False}
        return {"status": "blocked", "blockers": ["mlip_project_action_not_supported"]}

    def output_names(self, arguments: Any) -> Any:
        name = str(arguments.get("input_file") or "manifest.json")
        return [name + ".results.jsonl", name + ".summary.json"]

    def parse(self, workdir: Path, arguments: Any) -> Any:
        names = self.output_names(arguments)
        summary = json.loads((workdir / names[1]).read_text(encoding="utf-8"))
        rows = [json.loads(line) for line in (workdir / names[0]).read_text(encoding="utf-8").splitlines() if line.strip()]
        return {"status": "analyzed", "result": {"summary": summary, "results": rows},
                "details": {"analysis": {"summary": summary, "results": rows}}, "output_parsed": True,
                "parser_contract": "mlip.batch-results.v1",
                "warnings": [mlip_runtime.EVIDENCE_BOUNDARY]}
