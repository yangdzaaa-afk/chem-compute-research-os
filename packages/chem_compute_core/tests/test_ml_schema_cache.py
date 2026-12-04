"""Static schema reuse must preserve strict validation and caller isolation."""

from copy import deepcopy

import pytest
from _mcp_router_helpers import load_mcp_module
from jsonschema import Draft202012Validator
from pydantic import BaseModel


def test_dataset_schema_reuses_model_generation_without_sharing_mutable_schema(monkeypatch):
    module = load_mcp_module("servers.ml_data")

    class Child(BaseModel):
        label: str

    class Request(BaseModel):
        child: Child

    generated = []
    original = Request.model_json_schema

    def generate(cls, *args, **kwargs):
        generated.append(cls)
        return original(*args, **kwargs)

    monkeypatch.setattr(Request, "model_json_schema", classmethod(generate))
    first = module._dataset_schema("request", Request)
    expected = deepcopy(first)
    assert first["$defs"]["Child"]["additionalProperties"] is False
    first["$defs"]["Child"]["properties"]["label"]["type"] = "integer"
    first["required"].append("injected")
    assert module._dataset_schema("request", Request) == expected
    assert generated == [Request]
    alternate = module._dataset_schema("payload", Request)
    assert "payload" in alternate["properties"] and "request" not in alternate["properties"]
    assert generated == [Request, Request]
    validator = Draft202012Validator(expected)
    assert validator.is_valid({"project_root": "/fixture", "request": {"child": {"label": "N"}}})
    assert not validator.is_valid({"project_root": "/fixture", "request": {"child": {"label": "N", "injected": True}}})


@pytest.mark.parametrize("builder", ["_schema", "_state_plan_schema"])
@pytest.mark.parametrize("artifact_scope", [False, True])
def test_preparation_schema_cache_preserves_scope_and_nested_values(builder, artifact_scope):
    module = load_mcp_module("servers.ml_vasp_preparation")
    build = getattr(module, builder)
    template = getattr(module, builder + "_template")
    schema = build(artifact_scope=artifact_scope)
    expected = template.__wrapped__(artifact_scope=artifact_scope)
    assert schema == expected
    Draft202012Validator.check_schema(schema)
    request = schema if builder == "_schema" else schema["properties"]["preparation_request"]
    assert ("artifact_read_root" in request["properties"]) is artifact_scope
    schema["$defs"].clear()
    request["properties"].clear()
    schema["required"].append("injected")
    assert build(artifact_scope=artifact_scope) == expected
    other = build(artifact_scope=not artifact_scope)
    other_request = other if builder == "_schema" else other["properties"]["preparation_request"]
    assert ("artifact_read_root" in other_request["properties"]) is not artifact_scope


def test_schema_cache_keeps_tool_handlers_current(monkeypatch):
    module = load_mcp_module("servers.ml_vasp_preparation")
    original = module.tools()[0].handler

    def replacement(arguments):
        return {"fixture": arguments}

    monkeypatch.setattr(module, "ml_train_prepare_vasp_candidate", replacement)
    assert module.tools()[0].handler is replacement
    assert replacement is not original
