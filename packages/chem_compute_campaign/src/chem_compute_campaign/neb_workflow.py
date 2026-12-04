"""The finite NEB candidate path through the existing project and queue adapters."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping
from pathlib import Path, PurePosixPath
from typing import Any

from chem_compute_core.workflow_envelope import OutputRef, StageReceipt

from chem_compute_campaign.workflow_recipe_registry import (
    VASP_NEB_LIFECYCLE_RECIPE_ID,
    RecipeParameterSource,
    WorkflowRecipe,
    WorkflowRecipeStage,
    WorkflowStepAdapter,
    _base_receipt_values,
    _input_refs,
    _monitor_vasp_candidate,
    _payload_sha256,
    _project_lifecycle_arguments,
    _qualify_vasp_candidate,
    _receipt_state,
    _result_blockers,
    _safe_vasp_prepared_identity,
    _submit_vasp_candidate,
    _verified_handoff_ref,
)

_BACKEND = "project.neb-lifecycle.v1"
_PATH_REF = "vasp-neb-path:"


def registered_neb_workflow() -> Any:
    """Register adapters only; construction never reviews, writes or submits."""
    inputs = (
        "neb_path", "task_id", "workdir", "backend", "target", "remote_root",
        "remote_workdir", "local_bundle_dir", "local_dir", "potential_family",
        "potential_mapping", "kpoints_strategy", "kpoints", "incar_overrides", "resources",
        "timeout_seconds", "project_lease_path", "lease_id", "submit_authorized",
        "artifact_names", "qualification_arguments",
    )
    sources = {
        name: RecipeParameterSource(source="recipe_input", input_name=name) for name in inputs
    }

    def previous(stage: Any, name: Any) -> Any:
        return {name: RecipeParameterSource(
            source="output_ref", predecessor_stage=stage, output_index=0
        )}

    definitions: tuple[Any, ...] = (
        ("review", "chem_compute_project_workflow", "operation", "none", (), {}),
        ("prepare", "chem_compute_project_prepare", "prepare", "remote_write", ("review",),
         previous("review", "neb_path_review")),
        ("submit", "chem_compute_project_submit", "submit", "remote_write", ("prepare",), {
            **previous("prepare", "prepared_input"),
            "expected_input_identity": RecipeParameterSource(
                source="receipt_field", predecessor_stage="prepare", receipt_field="input_identity"
            ),
        }),
        ("monitor", "chem_compute_project_status", "monitor", "read_only", ("submit",),
         previous("submit", "scheduler_job")),
        ("collect", "chem_compute_project_collect", "collect", "local_write", ("monitor",),
         previous("monitor", "scheduler_observation")),
        ("parse", "chem_compute_project_analyze", "analyze", "read_only", ("collect",),
         previous("collect", "collected_output")),
        ("qualify", "chem_compute_real_run_qualify", "qualify", "read_only", ("parse",),
         previous("parse", "parsed_output")),
    )
    stages = tuple(
        WorkflowRecipeStage(
            stage_id=stage, tool_name=tool, backend=_BACKEND, stage_kind=kind,
            side_effect_level=effect, depends_on=parents, argument_sources={**sources, **handoff},
        )
        for stage, tool, kind, effect, parents, handoff in definitions
    )
    handlers = (
        _review_neb_path, _prepare_neb_path, _submit_neb_path, _monitor_neb_path,
        _collect_neb_outputs, _parse_neb_outputs, _qualify_neb_outputs,
    )
    return (
        WorkflowRecipe(recipe_id=VASP_NEB_LIFECYCLE_RECIPE_ID, input_names=inputs, stages=stages),
        tuple(WorkflowStepAdapter(stage.tool_name, _BACKEND, handler)
              for stage, handler in zip(stages, handlers, strict=True)),
    )


def _checked_path(arguments: Any) -> Any:
    from chem_compute_vasp.modeling import NebCandidatePath, review_neb_candidate_path

    path = NebCandidatePath.model_validate(arguments["neb_path"])
    review = review_neb_candidate_path(path)
    if review.get("status") != "ok":
        raise ValueError(";".join(review.get("blockers") or ["workflow_neb_path_review_blocked"]))
    return path, review


def _path_ref(invocation: Any, path: Any, review: Any, *, attempt_id: Any=None) -> Any:
    return OutputRef(
        workflow_id=invocation.workflow_id, recipe_id=invocation.recipe_id,
        stage_id="review", attempt_id=attempt_id or invocation.attempt_id,
        ref_id=_PATH_REF + path.content_sha256,
        sha256=_payload_sha256({"path_sha256": path.content_sha256, "review": review}),
        media_type="application/vnd.chem-compute.vasp-neb-path-review+json",
    )


def _blocked(invocation: Any, exc: Any, *, backend: Any="local") -> Any:
    # Pydantic validation errors contain newlines. Keep their cause readable
    # within the receipt's printable-text contract instead of raising again.
    reason = " ".join("".join(char if char.isprintable() else " " for char in str(exc)).split())
    return StageReceipt(**_base_receipt_values(
        invocation, state="blocked", blockers=(reason or type(exc).__name__,), backend=backend
    ))


def _review_neb_path(invocation: Any, _invoke_tool: Any) -> Any:
    try:
        path, review = _checked_path(invocation.arguments)
        _artifact_names(invocation.arguments)
    except (KeyError, TypeError, ValueError) as exc:
        return _blocked(invocation, exc)
    return StageReceipt(
        **_base_receipt_values(invocation, state="completed", backend="local.neb-review"),
        output_refs=(_path_ref(invocation, path, review),),
        legacy_input_hash=path.content_sha256,
        output_collected=True, output_parsed=True, integrity_passed=True,
        qualification_ceiling="engineering_validation",
    )


def _prepare_neb_path(invocation: Any, invoke_tool: Any) -> Any:
    try:
        path, review = _checked_path(invocation.arguments)
        predecessor = _verified_handoff_ref(invocation, prefix=_PATH_REF)
        expected = _path_ref(invocation, path, review, attempt_id=predecessor.attempt_id)
        if predecessor != expected or OutputRef.model_validate(
            invocation.arguments["neb_path_review"]
        ) != expected:
            raise ValueError("workflow_neb_path_review_handoff_mismatch")
        if invocation.arguments.get("backend") != "remote":
            raise ValueError("workflow_neb_prepare_requires_remote_backend")
        for name in ("local_bundle_dir", "workdir"):
            value = invocation.arguments.get(name)
            if not isinstance(value, str) or not Path(value).is_absolute():
                raise ValueError("workflow_neb_prepare_paths_invalid")
        arguments = {
            **_project_lifecycle_arguments(invocation.arguments, project_root=invocation.project_root),
            "engine": "vasp", "task_family": "neb", "execute": True,
            "neb_path": path.model_dump(mode="json"),
            "local_bundle_dir": invocation.arguments["local_bundle_dir"],
            "input_bundle_arguments": {
                name: invocation.arguments[name]
                for name in ("potential_family", "potential_mapping", "kpoints_strategy",
                             "kpoints", "incar_overrides")
                if invocation.arguments.get(name) is not None
            },
        }
    except (KeyError, TypeError, ValueError) as exc:
        return _blocked(invocation, exc, backend="remote")
    result = invoke_tool(invocation.stage.tool_name, arguments)
    stages = result.get("prepare_stages") or {}
    identity = stages.get("input_identity") or result.get("input_identity") or {}
    identity = _safe_vasp_prepared_identity(identity) if isinstance(identity, Mapping) else {}
    expected_files = {"neb-path.json": _payload_sha256(path.model_dump(mode="json"))}
    expected_files.update({image["image_id"] + "/POSCAR": image["sha256"] for image in review["images"]})
    readback = stages.get("readback_verified") is True and all(
        identity.get(name, {}).get("sha256") == digest for name, digest in expected_files.items()
    ) and all(name in identity for name in ("INCAR", "KPOINTS", "POTCAR"))
    state = _receipt_state(result)
    if (state == "blocked" and result.get("status") == "planned"
        and all(result.get(name) is True for name in (
            "execute_requested", "execution_allowed", "execution_performed", "files_written"
        )) and result.get("blockers") == []):
        state = "completed"
    if not readback:
        state = "blocked"
    blockers = () if state == "completed" else _result_blockers(
        result, "workflow_neb_prepare_readback_unverified" if not readback else "workflow_neb_prepare_blocked"
    )
    outputs: tuple[OutputRef, ...] = ()
    if state == "completed":
        outputs = (OutputRef(
            workflow_id=invocation.workflow_id, recipe_id=invocation.recipe_id,
            stage_id=invocation.stage.stage_id, attempt_id=invocation.attempt_id,
            ref_id="vasp-prepared-input:neb-" + path.content_sha256,
            sha256=_payload_sha256({"input_identity": identity, "review": expected.model_dump(mode="json")}),
            media_type="application/vnd.chem-compute.vasp-prepared-input+json",
        ),)
    return StageReceipt(
        **_base_receipt_values(invocation, state=state, blockers=blockers, backend="remote"),
        output_refs=outputs, input_identity=identity,
        execution_requested=True, execution_performed=bool(result.get("execution_performed")),
        files_written=bool(result.get("files_written")), output_collected=state == "completed",
        integrity_passed=state == "completed", qualification_ceiling="engineering_validation",
    )


def _with_neb_task(invocation: Any) -> Any:
    from dataclasses import replace

    arguments = {**invocation.arguments, "task_family": "neb"}
    local_dir = arguments.get("local_dir")
    if (
        isinstance(local_dir, str) and local_dir.strip()
        and not Path(local_dir).is_absolute() and invocation.project_root
    ):
        arguments["local_dir"] = str((Path(invocation.project_root) / local_dir).resolve())
    return replace(invocation, arguments=arguments)


def _submit_neb_path(invocation: Any, invoke_tool: Any) -> Any:
    return _submit_vasp_candidate(_with_neb_task(invocation), invoke_tool)


def _monitor_neb_path(invocation: Any, invoke_tool: Any) -> Any:
    return _monitor_vasp_candidate(_with_neb_task(invocation), invoke_tool)


def _artifact_names(arguments: Any) -> Any:
    names = arguments.get("artifact_names")
    if not isinstance(names, list) or not names or len(set(names)) != len(names):
        raise ValueError("workflow_neb_artifact_names_required")
    for name in names:
        if (not isinstance(name, str) or not name or "\\" in name
            or PurePosixPath(name).is_absolute() or ".." in PurePosixPath(name).parts
            or str(PurePosixPath(name)) != name
            or not re.fullmatch(r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)?", name)
            or "POTCAR" in PurePosixPath(name).parts):
            raise ValueError("workflow_neb_artifact_name_invalid")
    _, expected = _path_input_hashes(arguments)
    if not {"INCAR", *expected}.issubset(names):
        raise ValueError("workflow_neb_collection_path_inputs_required")
    return names


def _path_input_hashes(arguments: Any) -> Any:
    path, review = _checked_path(arguments)
    expected = {"neb-path.json": _payload_sha256(path.model_dump(mode="json"))}
    expected.update({image["image_id"] + "/POSCAR": image["sha256"] for image in review["images"]})
    return path, expected


def _collection_arguments(invocation: Any) -> Any:
    invocation = _with_neb_task(invocation)
    arguments = _project_lifecycle_arguments(invocation.arguments, project_root=invocation.project_root)
    arguments.pop("remote_root", None)
    return {
        **arguments, "engine": "vasp", "task_family": "neb", "backend": "remote",
        "execute": True, "local_dir": invocation.arguments["local_dir"],
        "artifact_names": _artifact_names(invocation.arguments),
    }


def _collect_neb_outputs(invocation: Any, invoke_tool: Any) -> Any:
    try:
        predecessor = _verified_handoff_ref(invocation, prefix="scheduler-observation:")
        if OutputRef.model_validate(invocation.arguments["scheduler_observation"]) != predecessor:
            raise ValueError("workflow_neb_scheduler_observation_handoff_mismatch")
        arguments = _collection_arguments(invocation)
    except (KeyError, TypeError, ValueError) as exc:
        return _blocked(invocation, exc, backend="remote")
    result = invoke_tool(invocation.stage.tool_name, arguments)
    state = _receipt_state(result)
    collection = result.get("vasp_collection") or {}
    refs = []
    try:
        if state != "completed" or collection.get("collection_status") != "completed":
            raise ValueError("workflow_neb_collection_incomplete")
        names = arguments["artifact_names"]
        artifacts = collection.get("artifacts")
        if not isinstance(artifacts, list) or len(artifacts) != len(names):
            raise ValueError("workflow_neb_collection_artifact_set_mismatch")
        by_name = {item["name"]: item for item in artifacts}
        if set(by_name) != set(names):
            raise ValueError("workflow_neb_collection_artifact_set_mismatch")
        root = Path(arguments["local_dir"]).resolve(strict=True)
        _, expected_inputs = _path_input_hashes(invocation.arguments)
        for name in names:
            artifact = by_name[name]
            local = Path(artifact["local_path"])
            resolved = local.resolve(strict=True)
            if local.is_symlink() or resolved != root / name or not resolved.is_file():
                raise ValueError("workflow_neb_collection_path_invalid")
            digest = hashlib.sha256(resolved.read_bytes()).hexdigest()
            if artifact.get("local_sha256") != digest:
                raise ValueError("workflow_neb_collection_hash_mismatch")
            if name in expected_inputs and expected_inputs[name] != digest:
                raise ValueError("workflow_neb_collected_path_input_hash_mismatch")
            refs.append(OutputRef(
                workflow_id=invocation.workflow_id, recipe_id=invocation.recipe_id,
                stage_id=invocation.stage.stage_id, attempt_id=invocation.attempt_id,
                ref_id="artifact:" + name, sha256=digest,
            ))
    except (KeyError, OSError, RuntimeError, TypeError, ValueError) as exc:
        return StageReceipt(
            **_base_receipt_values(invocation, state="blocked", blockers=_result_blockers(result, str(exc)), backend="remote"),
            execution_requested=True, execution_performed=bool(result.get("collect_executed")),
        )
    return StageReceipt(
        **_base_receipt_values(invocation, state="completed", backend="remote"),
        output_refs=tuple(refs), execution_requested=True, execution_performed=True,
        files_written=True, output_collected=True, integrity_passed=True,
    )


def _parse_neb_outputs(invocation: Any, invoke_tool: Any) -> Any:
    try:
        arguments = _collection_arguments(invocation)
        refs = _input_refs(invocation)
        if not refs or OutputRef.model_validate(invocation.arguments["collected_output"]) != refs[0]:
            raise ValueError("workflow_neb_collected_output_handoff_mismatch")
        if [ref.ref_id for ref in refs] != ["artifact:" + name for name in arguments["artifact_names"]]:
            raise ValueError("workflow_neb_collected_output_set_mismatch")
        arguments["analysis_kind"] = "neb"
    except (KeyError, TypeError, ValueError) as exc:
        return _blocked(invocation, exc)
    result = invoke_tool(invocation.stage.tool_name, arguments)
    identity = result.get("output_identity") or {}
    parsed = (
        _receipt_state(result) == "completed" and result.get("output_origin") == "collected"
        and isinstance(result.get("analysis_result"), Mapping)
        and set(identity) == set(arguments["artifact_names"])
        and all(identity.get(ref.ref_id.removeprefix("artifact:"), {}).get("sha256") == ref.sha256 for ref in refs)
    )
    outputs: tuple[OutputRef, ...] = ()
    if parsed:
        digest = _payload_sha256({"analysis_result": result["analysis_result"], "output_identity": identity})
        outputs = (OutputRef(
            workflow_id=invocation.workflow_id, recipe_id=invocation.recipe_id,
            stage_id=invocation.stage.stage_id, attempt_id=invocation.attempt_id,
            ref_id="parsed-vasp-output:neb-" + digest, sha256=digest,
            media_type="application/vnd.chem-compute.vasp-neb-parsed-output+json",
        ),)
    return StageReceipt(
        **_base_receipt_values(invocation, state="completed" if parsed else "blocked", backend="local",
                              blockers=() if parsed else _result_blockers(result, "workflow_neb_parse_identity_or_origin_unverified")),
        output_refs=outputs, output_collected=parsed, output_parsed=parsed, integrity_passed=parsed,
        scientific_qualification_passed=False, qualification_ceiling="engineering_validation",
    )


def _qualify_neb_outputs(invocation: Any, invoke_tool: Any) -> Any:
    observed = {}

    def qualify(tool: Any, arguments: Any) -> Any:
        result = invoke_tool(tool, arguments)
        observed.update(result)
        return result

    receipt = _qualify_vasp_candidate(_with_neb_task(invocation), qualify)
    if receipt.state != "completed":
        return receipt
    digest = _payload_sha256(observed)
    # The terminal gate observation is an output for the existing queue runner;
    # it does not promote the adapter's scientific or publication ceiling.
    return StageReceipt.model_validate({
        **receipt.model_dump(mode="json"), "output_collected": True,
        "output_refs": [OutputRef(
            workflow_id=invocation.workflow_id, recipe_id=invocation.recipe_id,
            stage_id=invocation.stage.stage_id, attempt_id=invocation.attempt_id,
            ref_id="vasp-neb-qualification-observation:" + digest, sha256=digest,
            media_type="application/vnd.chem-compute.vasp-neb-qualification-observation+json",
        ).model_dump(mode="json")],
    })
