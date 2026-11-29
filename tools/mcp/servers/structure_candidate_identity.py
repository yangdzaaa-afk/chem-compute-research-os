"""Candidate identity, selection and provenance projection."""

from __future__ import annotations

from pathlib import Path

from chem_mcp_shared import JsonDict

from servers.structure_source_artifacts import file_sha256_ref, stable_json_hash


def structure_builder_candidate_payload(
    *,
    output_path: Path,
    output_structure: JsonDict,
    operation: str,
    parent_paths: list[Path],
    parameters: JsonDict,
    selection_policy: JsonDict,
    extra: JsonDict | None = None,
) -> JsonDict:
    output_hash = file_sha256_ref(output_path)
    parent_refs = [file_sha256_ref(path) for path in parent_paths if path.exists()]
    normalized_parameters = {key: value for key, value in parameters.items() if value is not None}
    fingerprint = structure_candidate_fingerprint(
        output_structure=output_structure,
        output_hash=output_hash,
        operation=operation,
        parameters=normalized_parameters,
    )
    receipt_id = (
        "structure-builder-receipt:"
        + stable_json_hash(
            {
                "operation": operation,
                "parents": parent_refs,
                "output": output_hash,
                "parameters": normalized_parameters,
            }
        )[:16]
    )
    lineage_ref = (
        "structure-builder-lineage:"
        + stable_json_hash(
            {
                "operation": operation,
                "parents": parent_refs,
                "output": output_hash,
            }
        )[:16]
    )
    payload = {
        "builder_receipt": {
            "builder_receipt_id": receipt_id,
            "operation": operation,
            "parent_refs": parent_refs,
            "output_ref": f"structure-candidate:{output_hash.removeprefix('sha256:')[:16]}",
            "output_path": str(output_path),
            "output_hash": output_hash,
            "operation_parameters": normalized_parameters,
            "tool_backend": "chem-structure.local-builder",
            "boundary": "developer-tool builder receipt only; candidate still requires canonical package and task-family gate before engine handoff",
        },
        "lineage": {
            "lineage_ref": lineage_ref,
            "parent_refs": parent_refs,
            "operation": operation,
            "operation_parameters": normalized_parameters,
            "output_ref": f"structure-candidate:{output_hash.removeprefix('sha256:')[:16]}",
            "output_hash": output_hash,
        },
        "fingerprint": fingerprint,
        "selection_policy": {
            **selection_policy,
            "dedupe_key": fingerprint["dedupe_key"],
        },
        "evidence_ceiling": "developer_tool_structure_builder_candidate_only",
        "can_promote_to_success": False,
        "can_promote_to_claim_evidence": False,
        "publication_ready": False,
    }
    if extra:
        payload.update(extra)
    return payload


def structure_candidate_selection_policy(
    *, policy: str, candidate_rank: int, candidate_path: Path
) -> JsonDict:
    return {
        "policy": policy,
        "candidate_rank": candidate_rank,
        "candidate_path": str(candidate_path),
        "dedupe_policy": "content_hash_and_operation_parameters",
        "review_required_before_engine_handoff": True,
    }


def structure_candidate_fingerprint(
    *,
    output_structure: JsonDict,
    output_hash: str,
    operation: str,
    parameters: JsonDict,
) -> JsonDict:
    composition = {
        symbol: int(count)
        for symbol, count in zip(
            output_structure["symbols"], output_structure["counts"], strict=True
        )
    }
    dedupe_key = stable_json_hash(
        {
            "composition": composition,
            "content_hash": output_hash,
            "operation": operation,
            "parameters": parameters,
        }
    )
    return {
        "content_hash": output_hash,
        "composition": composition,
        "atom_count": len(output_structure["cartesian"]),
        "symbols": list(output_structure["symbols"]),
        "counts": list(output_structure["counts"]),
        "operation": operation,
        "dedupe_key": dedupe_key,
    }
