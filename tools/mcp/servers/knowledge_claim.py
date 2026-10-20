from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from chem_mcp_shared import JsonDict, ToolSpec, object_schema


def tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            name="knowledge_claim_profile",
            description="Return evidence and claim packet schemas supported by this MCP.",
            input_schema=object_schema({}),
            handler=knowledge_claim_profile,
        ),
        ToolSpec(
            name="knowledge_claim_validate_evidence_record",
            description="Check evidence record field shape only; does not verify sources, results or scientific qualification.",
            input_schema=object_schema({"record": {"type": "object"}, "path": {"type": "string"}}),
            handler=knowledge_claim_validate_evidence_record,
        ),
        ToolSpec(
            name="knowledge_claim_create_claim_candidate",
            description="Create a claim candidate JSON packet from text and evidence IDs.",
            input_schema=object_schema(
                {
                    "output_path": {"type": "string"},
                    "claim": {"type": "string"},
                    "evidence_ids": {"type": "array", "items": {"type": "string"}},
                    "boundary": {"type": "string"},
                    "confidence": {"type": "number"},
                },
                required=["output_path", "claim", "evidence_ids", "boundary"],
            ),
            handler=knowledge_claim_create_claim_candidate,
        ),
        ToolSpec(
            name="knowledge_claim_check_claim_boundary",
            description="Check whether a claim text contains forbidden finality words without support.",
            input_schema=object_schema(
                {"claim": {"type": "string"}, "boundary": {"type": "string"}},
                required=["claim", "boundary"],
            ),
            handler=knowledge_claim_check_claim_boundary,
        ),
        ToolSpec(
            name="knowledge_claim_negative_result_pack",
            description="Create a negative-result packet for failed or non-confirming evidence.",
            input_schema=object_schema(
                {
                    "output_path": {"type": "string"},
                    "experiment_id": {"type": "string"},
                    "reason": {"type": "string"},
                    "evidence_ids": {"type": "array", "items": {"type": "string"}},
                },
                required=["output_path", "experiment_id", "reason"],
            ),
            handler=knowledge_claim_negative_result_pack,
        ),
    ]


def knowledge_claim_profile(_arguments: JsonDict) -> JsonDict:
    return {
        "status": "ok",
        "required_evidence_fields": [
            "evidence_id",
            "source",
            "result_type",
            "qualification_boundary",
        ],
        "claim_candidate_fields": ["claim", "evidence_ids", "boundary", "confidence"],
        "negative_result_fields": ["experiment_id", "reason", "evidence_ids"],
    }


def knowledge_claim_validate_evidence_record(arguments: JsonDict) -> JsonDict:
    record = arguments.get("record")
    if record is None:
        record = json.loads(Path(str(arguments["path"])).read_text(encoding="utf-8"))
    required = ["evidence_id", "source", "result_type", "qualification_boundary"]
    if not isinstance(record, dict):
        return {
            "status": "invalid",
            "blockers": ["evidence_record_must_be_object"],
            "validation_scope": "schema_only",
            "scientifically_qualified": False,
        }
    missing = [field for field in required if field not in record]
    invalid = [
        field
        for field in required
        if field in record and (not isinstance(record[field], str) or not record[field].strip())
    ]
    return {
        "status": "ok" if not missing and not invalid else "invalid",
        "missing": missing,
        "invalid_fields": invalid,
        "record": record,
        "validation_scope": "schema_only",
        "sources_verified": False,
        "results_verified": False,
        "scientifically_qualified": False,
        "can_promote_to_claim_evidence": False,
    }


def knowledge_claim_create_claim_candidate(arguments: JsonDict) -> JsonDict:
    output_path = Path(str(arguments["output_path"])).resolve()
    packet = {
        "packet_type": "claim_candidate",
        "claim": str(arguments["claim"]),
        "evidence_ids": [str(item) for item in arguments["evidence_ids"]],
        "boundary": str(arguments["boundary"]),
        "confidence": float(arguments.get("confidence") or 0.0),
        "created_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with output_path.open("x", encoding="utf-8") as handle:
            handle.write(json.dumps(packet, indent=2, ensure_ascii=False))
    except FileExistsError:
        return {
            "status": "BLOCK",
            "blockers": ["local_output_exists"],
            "output_path": str(output_path),
        }
    return {"status": "ok", "packet_path": str(output_path), "packet": packet}


def knowledge_claim_check_claim_boundary(arguments: JsonDict) -> JsonDict:
    claim = str(arguments["claim"])
    boundary = str(arguments["boundary"])
    lower = claim.lower()
    forbidden = [
        word for word in ["proved", "proves", "definitive", "final conclusion"] if word in lower
    ]
    boundary_ok = bool(boundary.strip()) and not any(
        word in boundary.lower() for word in ["none", "unknown"]
    )
    status = "ok" if not forbidden and boundary_ok else "needs_review"
    return {"status": status, "forbidden_finality_terms": forbidden, "boundary_ok": boundary_ok}


def knowledge_claim_negative_result_pack(arguments: JsonDict) -> JsonDict:
    output_path = Path(str(arguments["output_path"])).resolve()
    packet = {
        "packet_type": "negative_result",
        "experiment_id": str(arguments["experiment_id"]),
        "reason": str(arguments["reason"]),
        "evidence_ids": [str(item) for item in arguments.get("evidence_ids") or []],
        "created_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with output_path.open("x", encoding="utf-8") as handle:
            handle.write(json.dumps(packet, indent=2, ensure_ascii=False))
    except FileExistsError:
        return {
            "status": "BLOCK",
            "blockers": ["local_output_exists"],
            "output_path": str(output_path),
        }
    return {"status": "ok", "packet_path": str(output_path), "packet": packet}
