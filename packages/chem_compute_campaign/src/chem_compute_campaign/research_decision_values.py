"""Pure research decision payload coercion and stable content identity."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from hashlib import sha256
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from chem_compute_campaign.research_decision_models import ResearchDecisionPackageModel


def _has_parameter_authority(source_record: Mapping[str, object]) -> bool:
    return any(
        isinstance(source_record.get(key), str) and str(source_record[key]).strip()
        for key in (
            "source_ref",
            "rule_ref",
            "default_profile_ref",
            "human_decision_ref",
        )
    )


def _required_request_str(request: Mapping[str, Any], field_name: str) -> str:
    return _coerce_required_str(request.get(field_name), field_name)


def _required_request_str_list(
    request: Mapping[str, Any],
    field_name: str,
) -> list[str]:
    return _coerce_required_str_list(request.get(field_name), field_name)


def _coerce_required_str(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")
    return value


def _coerce_required_str_list(value: object, field_name: str) -> list[str]:
    if not isinstance(value, list) or any(
        not isinstance(item, str) or not item.strip() for item in value
    ):
        raise ValueError(f"{field_name} must be a list of non-empty strings")
    if not value:
        raise ValueError(f"{field_name} must be a non-empty list")
    return list(value)


def _unique_strs(values: list[str]) -> list[str]:
    return list(dict.fromkeys(values))


def _mapping_str(payload: Mapping[str, Any], key: str) -> str:
    value = payload.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{key} must be a non-empty string")
    return value


def _optional_mapping_str(payload: Mapping[str, Any], key: str) -> str | None:
    value = payload.get(key)
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{key} must be a non-empty string when provided")
    return value


def _optional_mapping(payload: Mapping[str, Any], key: str) -> dict[str, object]:
    value = payload.get(key, {})
    if not isinstance(value, Mapping):
        raise ValueError(f"{key} must be an object")
    return dict(value)


def _optional_str_list(payload: Mapping[str, Any], key: str) -> list[str]:
    value = payload.get(key, [])
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise ValueError(f"{key} must be a list of strings")
    return list(value)


def _optional_dict_list(payload: Mapping[str, Any], key: str) -> list[dict[str, object]]:
    value = payload.get(key, [])
    if not isinstance(value, list) or any(not isinstance(item, Mapping) for item in value):
        raise ValueError(f"{key} must be a list of objects")
    return [dict(item) for item in value]


def _spec_str(route_spec: Mapping[str, object], key: str) -> str:
    value = route_spec.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{key} must be a non-empty string")
    return value


def _spec_str_list(route_spec: Mapping[str, object], key: str) -> list[str]:
    value = route_spec.get(key)
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise ValueError(f"{key} must be a list of strings")
    return list(value)


def _evidence_records(source_refs: list[str]) -> list[dict[str, object]]:
    return [{"source_ref": source_ref} for source_ref in source_refs]


def _tool_availability_records(tool_refs: list[str]) -> list[dict[str, object]]:
    return [{"tool_ref": tool_ref, "authority": "availability_only"} for tool_ref in tool_refs]


def _evidence_bound_package_sha256(package: ResearchDecisionPackageModel) -> str:
    return _canonical_sha256(
        package.model_dump(
            mode="json",
            exclude={"evidence_binding_sha256"},
        )
    )


def _canonical_sha256(payload: Mapping[str, object]) -> str:
    canonical = json.dumps(
        payload,
        ensure_ascii=True,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    return sha256(canonical).hexdigest()


def _require_sha256(value: object, field_name: str) -> None:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise ValueError(f"{field_name} must be a lowercase SHA-256 digest")


def _require_versioned_ref(value: str, field_name: str) -> None:
    _require_non_empty(value, field_name)
    version_parts = value.rsplit(".v", maxsplit=1)
    if len(version_parts) != 2 or not version_parts[0] or not version_parts[1].isdigit():
        raise ValueError(f"{field_name} must end with a numeric .vN version")


def _require_non_empty(value: object, field_name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")


def _require_non_empty_list(value: Sequence[object], field_name: str) -> None:
    if not value:
        raise ValueError(f"{field_name} must be non-empty")


def _require_unique_refs(value: list[str], field_name: str) -> None:
    _coerce_required_str_list(value, field_name)
    if len(value) != len(set(value)):
        raise ValueError(f"{field_name} must not contain duplicate refs")
