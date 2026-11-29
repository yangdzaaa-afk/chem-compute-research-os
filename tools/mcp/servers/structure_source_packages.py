"""Source selection and canonical structure package handoff."""

from __future__ import annotations

from pathlib import Path

from chem_mcp_shared import JsonDict

from servers.structure_builders import structure_scientific_preflight_by_task_family
from servers.structure_poscar import parse_poscar
from servers.structure_source_artifacts import (
    build_source_artifact_ref,
    build_source_artifact_snapshot,
    build_structure_domain_readiness,
    file_sha256_ref,
    prepare_structure_for_canonical_package,
    source_structure_path,
    stable_json_hash,
    structure_handoff_gate_status,
)
from servers.structure_sources import (
    SOURCE_METADATA_EVIDENCE_CEILING,
    _bounded_timeout,
    _coalesce_record_id,
    _empty_live_request,
    _fixture_hash,
    _provider_for_id,
    _provider_secret_status,
    _required_secret_env_vars,
    _resolve_live_source_record,
    _source_quality_boundary,
    _source_url,
)
from servers.structure_values import _optional_string, structure_boundary


def structure_resolve_source_record(arguments: JsonDict) -> JsonDict:
    provider = _provider_for_id(str(arguments["provider_id"]))
    fixture = arguments.get("fixture")
    record_id = _coalesce_record_id(arguments.get("record_id"), fixture)
    available, missing_required = _provider_secret_status(provider)
    mode = str(arguments.get("mode") or "dry_run")
    retrieval_status = "dry_run_no_network"
    status = "review"
    raw_hash = None
    canonical_candidate_ref = None
    live_request = _empty_live_request(provider)
    raw_content = None
    content_format = None
    if fixture:
        retrieval_status = "fixture_replay"
        status = "ok"
        raw_hash = _fixture_hash(fixture)
        if isinstance(fixture, dict):
            canonical_candidate_ref = _optional_string(fixture.get("canonical_candidate_ref"))
            record_id = _coalesce_record_id(record_id, fixture)
            raw_content = _optional_string(fixture.get("content"))
            content_format = _optional_string(fixture.get("content_format"))
    elif missing_required:
        retrieval_status = "blocked_missing_secret"
        status = "blocked"
    elif mode == "live":
        live_result = _resolve_live_source_record(
            provider,
            record_id,
            timeout_seconds=_bounded_timeout(arguments.get("timeout_seconds")),
        )
        live_request = live_result["live_request"]
        retrieval_status = str(live_result["retrieval_status"])
        status = str(live_result["status"])
        raw_hash = _optional_string(live_result.get("raw_hash"))
        canonical_candidate_ref = _optional_string(live_result.get("canonical_candidate_ref"))
        raw_content = _optional_string(live_result.get("raw_content"))
        content_format = _optional_string(live_result.get("content_format"))
    elif available:
        retrieval_status = "dry_run_secret_available"
    source_record = {
        "provider_id": provider["provider_id"],
        "record_id": record_id,
        "source_url": _source_url(provider, record_id),
        "license_note": provider["license_note"],
        "auth_requirement": provider["auth_requirement"],
        "retrieval_status": retrieval_status,
        "raw_hash": raw_hash,
        "canonical_candidate_ref": canonical_candidate_ref,
        "content_preview": None,
    }
    source_artifact = build_source_artifact_snapshot(
        arguments,
        provider=provider,
        source_record=source_record,
        raw_content=raw_content,
        raw_hash=raw_hash,
        content_format=content_format,
    )
    if source_artifact["source_artifact_ref"]:
        source_record["source_artifact_ref"] = source_artifact["source_artifact_ref"]
    if source_artifact["snapshot_path"]:
        source_record["source_artifact_snapshot_path"] = source_artifact["snapshot_path"]
    if source_artifact.get("provenance_path"):
        source_record["source_provenance_path"] = source_artifact["provenance_path"]
    if source_artifact["content_hash"]:
        source_record["raw_hash"] = source_artifact["content_hash"]
    if source_artifact["content_format"]:
        source_record["content_format"] = source_artifact["content_format"]
    return {
        "status": status,
        "provider_id": provider["provider_id"],
        "mode": mode,
        "retrieval_status": retrieval_status,
        "source_record": source_record,
        "source_artifact": source_artifact,
        "live_request": live_request,
        "required_secret_env_vars": _required_secret_env_vars(provider),
        "available_secret_env_vars": available,
        "missing_secret_env_vars": missing_required,
        "secret_values_exposed": False,
        "source_quality_boundary": _source_quality_boundary(),
        "conversion_readiness": {
            "source_artifact_ref_required": True,
            "canonical_object_required": True,
            "conversion_receipt_required": True,
            "lineage_required_before_engine_handoff": True,
            "domain_gate_required": True,
        },
        "qualification_boundary": (
            "provider response is source metadata only; it cannot become claim evidence, "
            "final input approval, or a ResearchDecisionPackage substitute"
        ),
        "next_steps": _source_record_next_steps(
            _optional_string(source_record.get("content_format"))
            or _optional_string(source_artifact.get("content_format"))
        ),
        "can_promote_to_claim_evidence": False,
    }


def _source_record_next_steps(content_format: str | None) -> list[JsonDict]:
    if content_format == "xyz":
        return [
            {
                "tool": "structure_build_adsorption_sites",
                "purpose": "将已保存的 XYZ 分子作为吸附物, 放到已有 slab POSCAR 上生成吸附候选 POSCAR",
                "required_arguments": {
                    "adsorbate_path": "source_record.source_artifact_snapshot_path",
                    "slab_path": "已有 slab POSCAR 路径",
                    "output_dir": "项目内新的候选输出目录",
                },
            },
            {
                "tool": "vasp_input_bundle_compile",
                "purpose": "为选中的吸附候选 POSCAR 生成 VASP INCAR、KPOINTS 和 runbook",
                "required_arguments": {
                    "workdir": "项目内新的 VASP 工作目录",
                    "task_family": "adsorption",
                    "poscar_path": "选中的 adsorption candidate.path",
                    "potcar_path": "用户已有的 POTCAR 路径",
                },
            },
        ]
    return [
        {
            "tool": "structure_prepare_canonical_package",
            "purpose": "读取保存的 CIF/POSCAR 并生成 canonical POSCAR、转换回执和结构门禁",
            "required_arguments": {
                "source_record": "source_record",
                "task_family": "bulk|slab|adsorption|...",
            },
        },
        {
            "tool": "structure_build_slab",
            "purpose": "从 canonical POSCAR 构建 slab; 若任务需要表面吸附, 可继续用 structure_build_adsorption_sites",
            "required_arguments": {
                "input_path": "structure_package.canonical_object.canonical_structure_path",
                "output_path": "项目内新的 slab POSCAR 路径",
            },
        },
        {
            "tool": "vasp_input_bundle_compile",
            "purpose": "使用 canonical POSCAR 和现有 POTCAR 生成 INCAR/KPOINTS/runbook",
            "required_arguments": {
                "workdir": "项目内新的 VASP 工作目录",
                "task_family": "所需 VASP 任务类型",
                "poscar_path": "structure_package.canonical_object.canonical_structure_path",
                "potcar_path": "用户已有的 POTCAR 路径",
            },
        },
    ]


def structure_prepare_canonical_package(arguments: JsonDict) -> JsonDict:
    source_record = dict(arguments.get("source_record") or {})
    structure_path = source_structure_path(arguments, source_record)
    family = str(arguments.get("task_family") or "unknown").lower().replace("-", "_")
    prepared = prepare_structure_for_canonical_package(structure_path, source_record)
    # An explicitly supplied local file is already the immutable input snapshot
    # for this handoff.  Keep the same source-artifact/readiness contract used
    # by provider downloads, while allowing users to continue from a POSCAR or
    # CIF they already saved without first fabricating a provider record.
    if not _optional_string(source_record.get("source_artifact_snapshot_path")):
        source_record["source_artifact_snapshot_path"] = str(structure_path)
        source_record["raw_hash"] = file_sha256_ref(structure_path)
        source_record["content_format"] = prepared["source_content_format"]
    canonical_structure_path = Path(str(prepared["canonical_structure_path"])).resolve()
    structure = parse_poscar(canonical_structure_path)
    structure_hash = file_sha256_ref(canonical_structure_path)
    source_artifact_ref = _optional_string(
        source_record.get("source_artifact_ref")
    ) or build_source_artifact_ref(source_record)
    source_artifact = {
        "source_artifact_ref": source_artifact_ref,
        "snapshot_path": _optional_string(source_record.get("source_artifact_snapshot_path")),
        "provenance_path": _optional_string(source_record.get("source_provenance_path")),
        "content_hash": _optional_string(source_record.get("raw_hash")) or structure_hash,
        "content_format": _optional_string(source_record.get("content_format")) or "poscar",
        "provider_id": source_record.get("provider_id"),
        "record_id": source_record.get("record_id"),
        "evidence_ceiling": SOURCE_METADATA_EVIDENCE_CEILING,
        "can_promote_to_claim_evidence": False,
    }
    canonical_object_id = f"canonical-structure:{structure_hash.removeprefix('sha256:')[:16]}"
    conversion_receipt_id = f"conversion-receipt:{stable_json_hash({'input': source_artifact_ref, 'output': canonical_object_id})[:16]}"
    lineage_ref = f"structure-lineage:{stable_json_hash({'parent': source_artifact_ref, 'output': canonical_object_id, 'family': family})[:16]}"
    gate = structure_scientific_preflight_by_task_family(
        {"task_family": family, "structure_path": str(canonical_structure_path)}
    )
    gate_status = structure_handoff_gate_status(str(gate.get("status")))
    gate_ref = f"structure-gate:{stable_json_hash({'family': family, 'status': gate_status, 'object': canonical_object_id})[:16]}"
    canonical_object = {
        "canonical_object_id": canonical_object_id,
        "source_artifact_ref": source_artifact_ref,
        "representation_kind": "periodic",
        "elements": list(structure["symbols"]),
        "coordinates_ref": f"{canonical_object_id}:coordinates",
        "cell_ref": f"{canonical_object_id}:cell",
        "pbc": [True, True, True],
        "coordinate_basis": str(arguments.get("coordinate_basis") or structure["coordinate_mode"]),
        "charge": arguments.get("charge"),
        "spin_multiplicity": arguments.get("spin_multiplicity"),
        "structure_hash": structure_hash,
        "source_content_format": prepared["source_content_format"],
        "canonical_format": prepared["canonical_format"],
        "canonical_structure_path": str(canonical_structure_path),
        "provenance_summary": {
            "source_provider_id": source_record.get("provider_id"),
            "source_record_id": source_record.get("record_id"),
            "conversion_rule": prepared["conversion_rule"],
            "lineage_ref": lineage_ref,
        },
    }
    conversion_receipt = {
        "conversion_receipt_id": conversion_receipt_id,
        "input_ref": source_artifact_ref,
        "output_ref": canonical_object_id,
        "input_content_hash": source_artifact["content_hash"],
        "output_content_hash": structure_hash,
        "conversion_rule": prepared["conversion_rule"],
        "unit_transformations": [],
        "loss_of_information": False,
        "warnings": list(prepared["warnings"]) + gate.get("preflight", {}).get("warnings", []),
        "tool_backend": prepared["tool_backend"],
        "boundary": "developer-tool handoff receipt only; not a persisted product artifact",
        "canonical_structure_path": str(canonical_structure_path),
    }
    lineage = {
        "lineage_ref": lineage_ref,
        "parent_refs": [source_artifact_ref],
        "operation": prepared["operation"],
        "operation_parameters": {
            "task_family": family,
            "source_content_format": prepared["source_content_format"],
            "canonical_format": prepared["canonical_format"],
        },
        "tool_backend": prepared["tool_backend"],
        "input_hashes": [source_record.get("raw_hash"), structure_hash],
        "output_ref": canonical_object_id,
    }
    task_family_gate = {
        "gate_ref": gate_ref,
        "status": gate_status,
        "task_family": family,
        "blockers": gate.get("preflight", {}).get("problems", []),
        "warnings": gate.get("preflight", {}).get("warnings", []),
        "source_status": gate.get("status"),
        "preflight": gate.get("preflight", {}),
    }
    blockers: list[str] = []
    handoff_manifest = {
        "source_artifact": source_artifact,
        "canonical_object": {
            "canonical_object_id": canonical_object_id,
            "source_artifact_ref": source_artifact_ref,
            "structure_hash": structure_hash,
            "representation_kind": canonical_object["representation_kind"],
        },
        "conversion_receipt": {
            "conversion_receipt_id": conversion_receipt_id,
            "input_ref": source_artifact_ref,
            "output_ref": canonical_object_id,
            "input_content_hash": source_artifact["content_hash"],
            "output_content_hash": structure_hash,
        },
        "lineage": {
            "lineage_ref": lineage_ref,
            "parent_refs": [source_artifact_ref],
            "output_ref": canonical_object_id,
        },
        "task_family_structure_gate": {
            "gate_ref": gate_ref,
            "status": gate_status,
            "task_family": family,
        },
        "domain_readiness": build_structure_domain_readiness(
            source_record=source_record,
            source_artifact=source_artifact,
            prepared=prepared,
            conversion_receipt_id=conversion_receipt_id,
            lineage_ref=lineage_ref,
            gate_status=gate_status,
            gate_ref=gate_ref,
        ),
    }
    domain_readiness = handoff_manifest["domain_readiness"]
    blockers = list(domain_readiness.get("blockers", []))
    package = {
        "structure_package_ref": (
            f"structure-package:{stable_json_hash({'source': source_artifact_ref, 'canonical': canonical_object_id, 'receipt': conversion_receipt_id, 'gate': gate_ref})[:16]}"
        ),
        "source_artifact_ref": source_artifact_ref,
        "canonical_object_ref": canonical_object_id,
        "conversion_receipt_ref": conversion_receipt_id,
        "lineage_ref": lineage_ref,
        "task_family_structure_gate_ref": gate_ref,
        "task_family_structure_gate_status": gate_status,
        "source_artifact": source_artifact,
        "canonical_object": canonical_object,
        "conversion_receipt": conversion_receipt,
        "lineage": lineage,
        "task_family_structure_gate": task_family_gate,
        "domain_readiness": domain_readiness,
        "handoff_manifest_ref": f"structure-handoff-manifest:{stable_json_hash(handoff_manifest)[:16]}",
        "handoff_manifest": handoff_manifest,
        "required_handoff_refs": [
            "source_artifact_ref",
            "canonical_object_ref",
            "conversion_receipt_ref",
            "lineage_ref",
            "task_family_structure_gate_ref",
        ],
        "evidence_ceiling": "developer_tool_structure_handoff_only",
        "can_promote_to_success": False,
        "can_promote_to_claim_evidence": False,
        "publication_ready": False,
    }
    return structure_boundary(
        {
            "blockers": blockers,
            "structure_package": package,
            "qualification_boundary": (
                "MCP structure package carries handoff refs only; it is not final input approval, "
                "claim evidence, or a persisted product artifact"
            ),
        },
        status="ok" if not blockers else "BLOCK",
        side_effect_level="P0_readonly",
    )
