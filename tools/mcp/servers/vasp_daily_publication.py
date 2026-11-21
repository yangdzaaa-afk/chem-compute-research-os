"""Publish explicit daily VASP receipts locally without changing parameters."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    configured_execution_mode,
)
from chem_mcp_shared import JsonDict, ToolSpec
from jsonschema import Draft202012Validator

from chem_compute_vasp import VaspDailyInputRenderingRequest, restore_daily_vasp_input_bundle
from servers.authorization import (
    AuthorizationTicketRootPolicyError,
    assert_no_reparse_path,
    resolve_project_root,
)
from servers.vasp_modeling_tools import _daily_render_schema

MAX_POTCAR_BYTES = 128 * 1024 * 1024
MANIFEST_NAME = "daily-input-publication.json"


def _schema() -> JsonDict:
    schema = _daily_render_schema(restore=True)
    text = {"type": "string", "minLength": 1}
    schema["properties"].update(
        project_root=dict(text),
        workdir=dict(text),
        potcar_component_paths={
            "type": "array",
            "minItems": 1,
            "maxItems": 256,
            "items": dict(text),
        },
        expected_manifest_sha256={"type": "string", "pattern": "^[0-9a-f]{64}$"},
    )
    schema["required"].extend(["project_root", "workdir", "potcar_component_paths"])
    return schema


def tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            name="vasp_input_publish_daily",
            description=(
                "Publish a hash-pinned daily rendering receipt into an explicit project child "
                "workdir, preserving exact rendered bytes and all caller parameters. New receipts "
                "require task-specific Chinese reasons for all active INCAR values. Require "
                "ordered project-local POTCAR component paths matching every policy hash, "
                "combined hash and byte length (maximum 128 MiB). Persist a deterministic "
                "receipt/source/file manifest before input publication. Existing identical files "
                "are reused; conflicts/links are refused, never overwritten. Replay rechecks "
                "original receipt and sources and resumes partial publication. No multi-file "
                "transaction, scientific/license authentication, queue changes, execution or "
                "remote writes. assist/reproducible only. POTCAR bytes are never returned."
            ),
            input_schema=_schema(),
            handler=vasp_input_publish_daily,
            annotations={
                "readOnlyHint": False,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": False,
            },
        )
    ]


def _project_path(project: Path, value: str) -> Path:
    path = Path(value)
    if not path.is_absolute() or ".." in path.parts or not path.is_relative_to(project):
        raise AuthorizationTicketRootPolicyError("vasp_daily_publication_path_out_of_scope")
    assert_no_reparse_path(project, path)
    if not path.resolve().is_relative_to(project):
        raise AuthorizationTicketRootPolicyError("vasp_daily_publication_path_out_of_scope")
    return path


def _potcar_snapshot(paths: list[Path], request: VaspDailyInputRenderingRequest) -> bytes:
    if len(paths) != len(request.potcar_policy.content_hashes):
        raise ValueError("POTCAR component count differs from explicit policy")
    expected_length = request.potcar_byte_length
    if expected_length > MAX_POTCAR_BYTES:
        raise ValueError("POTCAR exceeds the local publication size bound")
    sizes = [path.stat().st_size for path in paths]
    if any(size <= 0 for size in sizes) or sum(sizes) != expected_length:
        raise ValueError("POTCAR component sizes differ from explicit total byte length")
    parts = []
    for path, expected, size in zip(
        paths, request.potcar_policy.content_hashes, sizes, strict=True
    ):
        # Read a bounded snapshot, including one sentinel byte to detect growth.
        # Hash and publish these same bytes, never a second later source read.
        with path.open("rb") as handle:
            raw = handle.read(size + 1)
        if len(raw) != size or "sha256:" + hashlib.sha256(raw).hexdigest() != expected:
            raise ValueError("POTCAR component content differs from explicit policy")
        parts.append(raw)
    content = b"".join(parts)
    if hashlib.sha256(content).hexdigest() != request.potcar_content_sha256:
        raise ValueError("combined POTCAR content differs from explicit receipt")
    return content


def _manifest(project, workdir, mode, receipt, receipt_sha256, sources, planned):
    """Pure manifest construction shared with read-only published-state recovery."""
    return {
        "schema_version": "chem.compute.vasp.daily-input-publication.v1",
        "project_root": str(project),
        "workdir": str(workdir),
        "execution_mode": mode.value,
        "receipt": receipt.model_dump(mode="json"),
        "receipt_sha256": receipt_sha256,
        "potcar_component_paths": [str(path) for path in sources],
        "files": [
            {"name": name, "sha256": hashlib.sha256(raw).hexdigest(), "byte_length": len(raw)}
            for name, raw in planned.items()
        ],
        "runner_dispatch_permitted": False,
        "execution_permitted": False,
        "final_input_approved": False,
        "qualification_ceiling": "engineering_validation",
    }


def vasp_input_publish_daily(arguments: JsonDict) -> JsonDict:
    from servers.vasp import _publish_vasp_compiled_inputs

    mode = active_execution_mode() or configured_execution_mode()
    write_attempted = False

    def result(**values: object) -> JsonDict:
        return {
            "schema_version": "chem.compute.vasp.daily-input-publication-operation.v1",
            "status": "BLOCK",
            "execution_mode": mode.value,
            "side_effect_level": "P2_local_file_write",
            "write_attempted": write_attempted,
            "side_effects_executed": None if write_attempted else False,
            "side_effects_may_have_occurred": write_attempted,
            "filesystem_materialized": False,
            "runner_dispatch_permitted": False,
            "execution_permitted": False,
            "final_input_approved": False,
            "potcar_content_returned": False,
            "qualification_ceiling": "engineering_validation",
            **values,
        }

    if mode is ExecutionMode.CONTROLLED:
        return result(blockers=["vasp_daily_publication_daily_mode_required"])
    try:
        payload = json.loads(json.dumps(arguments, allow_nan=False))
        if not Draft202012Validator(_schema()).is_valid(payload):
            raise ValueError("daily input publication request schema is invalid")
        receipt = restore_daily_vasp_input_bundle(
            payload["receipt"], expected_sha256=payload["receipt_sha256"]
        )
        if receipt.request.execution_mode != mode.value:
            raise ValueError("daily input receipt mode differs from current route")
        if missing := receipt.missing_incar_parameter_reasons:
            return result(
                blockers=["missing_incar_parameter_reasons"],
                missing_incar_parameter_reasons=list(missing),
            )
        lexical_project = Path(payload["project_root"])
        if lexical_project.is_absolute():
            assert_no_reparse_path(Path(lexical_project.anchor), lexical_project)
        project = resolve_project_root(payload["project_root"])
        workdir = _project_path(project, payload["workdir"])
        if workdir == project or (workdir.exists() and not workdir.is_dir()):
            raise ValueError("workdir must be a project child directory")
        sources = [_project_path(project, value) for value in payload["potcar_component_paths"]]
        # Admit all sources and all output names before reading any source bytes.
        # Restored receipts already reconstruct exactly the four standard names.
        for path in sources:
            if not path.is_file():
                raise ValueError("POTCAR source must be an existing regular file")
        names = [item.relative_path for item in receipt.rendered_files] + ["POTCAR", MANIFEST_NAME]
        for name in names:
            _project_path(project, str(workdir / name))
        planned = {
            item.relative_path: item.content.encode("utf-8") for item in receipt.rendered_files
        }
        planned["POTCAR"] = _potcar_snapshot(sources, receipt.request)
        manifest = _manifest(
            project, workdir, mode, receipt, payload["receipt_sha256"], sources, planned
        )
        manifest_bytes = (
            json.dumps(manifest, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
        ).encode()
        digest = hashlib.sha256(manifest_bytes).hexdigest()
        if payload.get("expected_manifest_sha256", digest) != digest:
            raise ValueError("daily input publication manifest differs from pinned digest")
        write_attempted = True
        publication = _publish_vasp_compiled_inputs(
            workdir, {MANIFEST_NAME: manifest_bytes, **planned}
        )
        return result(
            status="ok",
            filesystem_materialized=True,
            side_effects_executed=bool(publication["written_files"]),
            side_effects_may_have_occurred=bool(publication["written_files"]),
            publication=publication,
            manifest=manifest,
            manifest_path=str(workdir / MANIFEST_NAME),
            manifest_sha256=digest,
            replay_request={**payload, "expected_manifest_sha256": digest},
            warnings=[
                "Source content hashes do not authenticate POTCAR licensing, identity or scientific suitability.",
                "Single-file exclusive publication is not a multi-file or power-loss transaction.",
                "Retain original sources for replay; failures after write_attempted may leave complete files.",
                "No parameter inference, queue changes, runner dispatch or scientific qualification.",
            ],
        )
    except AuthorizationTicketRootPolicyError as exc:
        return result(blockers=[exc.code])
    except FileExistsError:
        return result(blockers=["local_output_exists"])
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        return result(blockers=["vasp_daily_publication_invalid"], message=str(exc)[:500])
    except OSError as exc:
        return result(
            blockers=["vasp_daily_publication_io_failed"], exception_type=type(exc).__name__
        )
