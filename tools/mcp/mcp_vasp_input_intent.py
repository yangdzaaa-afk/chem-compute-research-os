"""Normalize VASP input sources, NEB candidates and candidate provenance without staging."""
from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path

from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    configured_execution_mode,
    normalize_execution_mode,
)
from chem_mcp_shared import JsonDict
from mcp_operation_values import optional_string as optional_string
from mcp_project_context import (
    _project_facade_resolve_local_path as _project_facade_resolve_local_path,
)
from servers.authorization import assert_no_reparse_path


@dataclass
class VaspPreparationIntent:
    arguments: JsonDict
    remote_input_sources: JsonDict
    nested_preflight: JsonDict
    input_bundle_arguments: JsonDict
    execute: bool
    remote_workdir: str | None
    daily_mode: bool
    previous_plan: JsonDict
    local_bundle_path: Path
    neb_contents: dict[str, bytes]
    neb_review: JsonDict | None
    explicit_local_poscar: str | None
    inline_poscar: str | None
    local_poscar_exists: bool
    candidate_source_path: Path | None
    candidate_source_hash: str | None
    candidate_source: JsonDict | None


def _read_preparation_intent(arguments, *, project_root, workdir, backend):
    remote_input_sources = dict(arguments.get("remote_input_sources") or {})
    nested_preflight = (
        dict(arguments.get("preflight_arguments"))
        if isinstance(arguments.get("preflight_arguments"), dict)
        else {}
    )
    input_bundle_arguments = (
        dict(arguments.get("input_bundle_arguments"))
        if isinstance(arguments.get("input_bundle_arguments"), dict)
        else {}
    )
    compile_fields = {
        "poscar_path",
        "poscar_content",
        "potcar_path",
        "potcar_root",
        "kpoints_strategy",
        "kpoints",
        "line_path",
        "incar_overrides",
        "parameter_reasons",
        "vasp_version",
        "potential_family",
        "potential_mapping",
        "prefer_vaspkit",
        "vaspkit_kspacing",
        "expected_kpoints",
        "vaspkit_incar_template",
        "selective_dynamics_policy",
    }
    if not input_bundle_arguments and (set(nested_preflight) & compile_fields) - {
        "potential_family",
        "potential_mapping",
    }:
        input_bundle_arguments = {
            key: nested_preflight[key] for key in compile_fields if key in nested_preflight
        }
    if input_bundle_arguments.get("selective_dynamics_policy") is not None:
        nested_preflight["selective_dynamics_policy"] = input_bundle_arguments[
            "selective_dynamics_policy"
        ]

    execute = arguments.get("execute") is True
    remote_workdir = optional_string(arguments.get("remote_workdir")) or optional_string(
        nested_preflight.get("remote_workdir")
    )
    if not remote_workdir and backend != "local":
        nested_workdir = optional_string(nested_preflight.get("workdir"))
        if nested_workdir and nested_workdir.startswith("/"):
            remote_workdir = nested_workdir
    daily_mode = (
        backend != "local"
        and normalize_execution_mode(
            arguments.get("execution_mode"),
            default=active_execution_mode() or configured_execution_mode(),
        )
        is not ExecutionMode.CONTROLLED
    )
    previous_plan = arguments.get("_project_preparation_plan") or {}
    local_bundle_value = (
        optional_string(arguments.get("local_bundle_dir"))
        or optional_string(input_bundle_arguments.get("workdir"))
        or optional_string(previous_plan.get("local_bundle_dir"))
    )
    local_bundle_path, local_bundle_error = _project_facade_resolve_local_path(
        local_bundle_value or str(workdir), project_root=project_root, field="local_bundle_dir"
    )
    if local_bundle_error is not None or local_bundle_path is None:
        return None, (
            {"status": "blocked", **(local_bundle_error or {})},
            {"execution_order": []},
            None,
        )

    neb_contents: dict[str, bytes] = {}
    neb_review: JsonDict | None = None
    if arguments.get("neb_path") is not None:
        from project_neb import neb_candidate_inputs

        try:
            neb_path, neb_review, input_bundle_arguments, neb_contents = neb_candidate_inputs(
                arguments,
                input_bundle_arguments,
                project_root=project_root,
                directory=local_bundle_path,
            )
            arguments = {**arguments, "neb_image_count": neb_path.intermediate_image_count}
        except (OSError, TypeError, ValueError) as exc:
            return None, (
                {"status": "blocked", "blockers": [str(exc) or "neb_candidate_invalid"]},
                {"execution_order": [], "neb_review": neb_review},
                None,
            )

    explicit_local_poscar = optional_string(
        input_bundle_arguments.get("poscar_path")
    ) or optional_string(nested_preflight.get("poscar_path"))
    inline_poscar = input_bundle_arguments.get("poscar_content")
    local_poscar_exists = (local_bundle_path / "POSCAR").is_file() and not (
        local_bundle_path / "POSCAR"
    ).is_symlink()
    if "POSCAR" in remote_input_sources and (
        explicit_local_poscar or local_poscar_exists or inline_poscar is not None
    ):
        return None, (
            {"status": "blocked", "blockers": ["vasp_poscar_source_conflict"]},
            {"execution_order": []},
            None,
        )
    generated_remote_conflicts = set(remote_input_sources) & {"INCAR", "KPOINTS"}
    if input_bundle_arguments and generated_remote_conflicts:
        return None, (
            {
                "status": "blocked",
                "blockers": ["vasp_generated_input_source_conflict"],
                "conflicting_inputs": sorted(generated_remote_conflicts),
            },
            {"execution_order": []},
            None,
        )

    candidate_source_path = None
    candidate_source_hash = None
    candidate_source = arguments.get("candidate_source")
    if candidate_source is not None:
        try:
            if set(remote_input_sources) - {"POTCAR"}:
                raise ValueError("candidate_source_requires_local_poscar_bundle")
            source_bytes = _project_facade_candidate_source_bytes(candidate_source)
            if inline_poscar is not None:
                if not isinstance(inline_poscar, str):
                    raise ValueError("inline_poscar_content_invalid")
                if explicit_local_poscar:
                    raise ValueError("inline_poscar_source_conflict")
                candidate_poscar = inline_poscar
            else:
                if not explicit_local_poscar:
                    assert_no_reparse_path(project_root, local_bundle_path / "POSCAR")
                candidate_poscar_path, candidate_poscar_error = _project_facade_resolve_local_path(
                    explicit_local_poscar or str(local_bundle_path / "POSCAR"),
                    project_root=project_root,
                    field="poscar_path",
                    allow_external_source=True,
                )
                if candidate_poscar_error is not None:
                    raise ValueError(candidate_poscar_error["blockers"][0])
                if candidate_poscar_path is None or not candidate_poscar_path.is_file():
                    raise ValueError("candidate_source_requires_local_poscar_bundle")
                assert_no_reparse_path(project_root, candidate_poscar_path)
                candidate_poscar = candidate_poscar_path.read_text(encoding="utf-8")
                if explicit_local_poscar:
                    input_bundle_arguments["poscar_path"] = str(candidate_poscar_path)
            normalized_poscar = candidate_poscar.replace("\r\n", "\n").replace("\r", "\n")
            if not normalized_poscar.endswith("\n"):
                normalized_poscar += "\n"
            if (
                hashlib.sha256(normalized_poscar.encode("utf-8")).hexdigest()
                != candidate_source["poscar_sha256"]
            ):
                raise ValueError("candidate_source_poscar_hash_mismatch")
            candidate_source_path = local_bundle_path / "candidate-source.json"
            assert_no_reparse_path(project_root, candidate_source_path)
            if candidate_source_path.is_symlink():
                raise ValueError("candidate_source_sidecar_conflict")
            if candidate_source_path.exists() and (
                not candidate_source_path.is_file()
                or candidate_source_path.read_bytes() != source_bytes
            ):
                raise ValueError("candidate_source_sidecar_conflict")
            candidate_source_hash = hashlib.sha256(source_bytes).hexdigest()
        except (OSError, TypeError, ValueError) as exc:
            return None, (
                {"status": "blocked", "blockers": [str(exc) or "candidate_source_invalid"]},
                {"execution_order": []},
                None,
            )
    return VaspPreparationIntent(
        arguments=arguments,
        remote_input_sources=remote_input_sources,
        nested_preflight=nested_preflight,
        input_bundle_arguments=input_bundle_arguments,
        execute=execute,
        remote_workdir=remote_workdir,
        daily_mode=daily_mode,
        previous_plan=previous_plan,
        local_bundle_path=local_bundle_path,
        neb_contents=neb_contents,
        neb_review=neb_review,
        explicit_local_poscar=explicit_local_poscar,
        inline_poscar=inline_poscar,
        local_poscar_exists=local_poscar_exists,
        candidate_source_path=candidate_source_path,
        candidate_source_hash=candidate_source_hash,
        candidate_source=candidate_source,
    ), None


def _project_facade_candidate_source_bytes(value: object) -> bytes:
    required = {
        "schema_version",
        "candidate_id",
        "candidate_rank",
        "engineering_score",
        "score_unit",
        "structure_sha256",
        "manifest_sha256",
        "screening_receipt_sha256",
        "screening_output_ref",
        "candidate_preview_sha256",
        "poscar_sha256",
    }
    if not isinstance(value, dict) or set(value) != required:
        raise ValueError("candidate_source_invalid")
    if value.get("schema_version") != "chem.compute.vasp.candidate-source.v1":
        raise ValueError("candidate_source_invalid")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", str(value.get("candidate_id") or "")):
        raise ValueError("candidate_source_invalid")
    if type(value.get("candidate_rank")) is not int or value["candidate_rank"] < 1:
        raise ValueError("candidate_source_invalid")
    score = value.get("engineering_score")
    if isinstance(score, bool) or not isinstance(score, (int, float)) or not math.isfinite(score):
        raise ValueError("candidate_source_invalid")
    if value.get("score_unit") != "eV":
        raise ValueError("candidate_source_invalid")
    for key in (
        "structure_sha256",
        "manifest_sha256",
        "screening_receipt_sha256",
        "candidate_preview_sha256",
        "poscar_sha256",
    ):
        if not isinstance(value.get(key), str) or not re.fullmatch(r"[a-f0-9]{64}", value[key]):
            raise ValueError("candidate_source_invalid")
    output_ref = value.get("screening_output_ref")
    if (
        not isinstance(output_ref, dict)
        or output_ref.get("sha256") != value["screening_receipt_sha256"]
        or not isinstance(output_ref.get("ref_id"), str)
    ):
        raise ValueError("candidate_source_invalid")
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")


VASP_INPUT_BUNDLE_FILES = ("INCAR", "KPOINTS", "POSCAR", "POTCAR")
