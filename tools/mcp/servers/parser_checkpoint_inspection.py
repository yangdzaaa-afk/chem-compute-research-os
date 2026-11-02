"""Pure-memory MCP inspection for caller-retained parser checkpoints."""

from __future__ import annotations

from copy import deepcopy

from chem_mcp_shared import JsonDict, ToolSpec, object_schema
from pydantic import BaseModel

_HEX = {"type": "string", "pattern": "^[0-9a-f]{64}$"}
_OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "status": {"const": "inspected"},
        "schema_version": {"type": "string", "minLength": 1},
        "checkpoint_sha256": _HEX,
        "side_effects_executed": {"const": False},
        "source_issuance_authenticated": {"const": False},
        "qualification_ceiling": {"const": "engineering_validation_only"},
    },
    "required": [
        "status",
        "schema_version",
        "checkpoint_sha256",
        "parser_checkpoint",
        "side_effects_executed",
        "source_issuance_authenticated",
        "qualification_ceiling",
    ],
    "additionalProperties": False,
}


def _checkpoint_model(schema_version: str) -> type[BaseModel]:
    if schema_version == "chem.compute.ml.vasp-parser-checkpoint.v1":
        from servers.ml_vasp_parser_checkpoint import MlVaspParserCheckpoint

        return MlVaspParserCheckpoint
    if schema_version == "chem.compute.vasp-submission-parser-checkpoint.v2":
        from servers.vasp_submission_parser_checkpoint import VaspParserCheckpoint

        return VaspParserCheckpoint
    raise ValueError("unsupported parser checkpoint schema version")


def inspect_parser_checkpoint(arguments: JsonDict, *, expected_schema_version: str) -> JsonDict:
    if not isinstance(arguments, dict) or set(arguments) != {"checkpoint"}:
        raise ValueError("parser checkpoint inspection accepts only checkpoint")
    checkpoint = arguments["checkpoint"]
    if not isinstance(checkpoint, dict):
        raise ValueError("parser checkpoint must be an object")
    if checkpoint.get("schema_version") != expected_schema_version:
        raise ValueError("parser checkpoint schema version is not accepted by this tool")
    checked = _checkpoint_model(expected_schema_version).model_validate(
        deepcopy(checkpoint), strict=True
    )
    value = checked.model_dump(mode="json")
    return {
        "status": "inspected",
        "schema_version": expected_schema_version,
        "checkpoint_sha256": value["checkpoint_sha256"],
        "parser_checkpoint": value,
        "side_effects_executed": False,
        "source_issuance_authenticated": False,
        "qualification_ceiling": "engineering_validation_only",
    }


def parser_checkpoint_inspection_tool(
    *, name: str, expected_schema_version: str, description: str
) -> ToolSpec:
    checkpoint_schema = _checkpoint_model(expected_schema_version).model_json_schema()
    definitions = checkpoint_schema.pop("$defs", {})
    checkpoint_schema["required"] = list(
        dict.fromkeys(["schema_version", *checkpoint_schema.get("required", [])])
    )
    input_schema = object_schema({"checkpoint": checkpoint_schema}, required=["checkpoint"])
    output_schema = deepcopy(_OUTPUT_SCHEMA)
    output_schema["properties"]["schema_version"] = {"const": expected_schema_version}
    output_schema["properties"]["parser_checkpoint"] = deepcopy(checkpoint_schema)
    # Pydantic references are document-root relative, including when nested.
    if definitions:
        input_schema["$defs"] = deepcopy(definitions)
        output_schema["$defs"] = deepcopy(definitions)

    def handler(arguments: JsonDict) -> JsonDict:
        return inspect_parser_checkpoint(arguments, expected_schema_version=expected_schema_version)

    return ToolSpec(
        name=name,
        description=description,
        input_schema=input_schema,
        output_schema=output_schema,
        handler=handler,
        annotations={
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    )


__all__ = [
    "inspect_parser_checkpoint",
    "parser_checkpoint_inspection_tool",
]
