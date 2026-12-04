"""Injected scientific file adapters used by ordinary project applications.

The registry contains no engine imports.  A composition root supplies the same
engine adapters to HTTP and other project clients; views never become parsers.
"""

from __future__ import annotations

import copy
import math
from collections.abc import Iterable, Mapping
from hashlib import sha256
from typing import Any, Protocol


class ScientificEditError(ValueError):
    def __init__(self, code: str, *, blockers: Iterable[str] = ()) -> None:
        super().__init__(code)
        self.code = code
        self.blockers = list(blockers) or [code]


class ProjectScientificAdapter(Protocol):
    engine: str

    def supports_structure(self, path: str, content: bytes) -> bool: ...

    def read_structure(self, path: str, content: bytes) -> dict[str, Any]: ...

    def write_structure(self, path: str, content: bytes, geometry: Mapping[str, Any]) -> bytes: ...

    def supports_parameters(self, path: str, content: bytes) -> bool: ...

    def read_parameters(self, path: str, content: bytes) -> dict[str, Any]: ...

    def write_parameters(self, path: str, content: bytes, request: Mapping[str, Any]) -> bytes: ...


class ProjectScientificRegistry:
    def __init__(self, adapters: Iterable[ProjectScientificAdapter] = ()) -> None:
        self._adapters: dict[str, ProjectScientificAdapter] = {}
        for adapter in adapters:
            self.register(adapter)

    def register(self, adapter: ProjectScientificAdapter) -> None:
        if adapter.engine in self._adapters:
            raise ValueError(f"duplicate project scientific adapter: {adapter.engine}")
        self._adapters[adapter.engine] = adapter

    def resolve(
        self, path: str, content: bytes, *, kind: str, engine: str | None = None
    ) -> ProjectScientificAdapter:
        if kind not in {"structure", "parameters"}:
            raise ValueError("unknown scientific file kind")
        candidates = (
            ([self._adapters[engine]] if engine in self._adapters else [])
            if engine is not None
            else list(self._adapters.values())
        )
        for adapter in candidates:
            supports = (
                adapter.supports_structure if kind == "structure" else adapter.supports_parameters
            )
            if supports(path, content):
                return adapter
        raise ScientificEditError(f"{kind}_format_not_supported")

    @property
    def engines(self) -> tuple[str, ...]:
        return tuple(self._adapters)


def source_site_ids(content: bytes, count: int) -> list[str]:
    digest = sha256(content).hexdigest()
    return [f"{digest}:{index}" for index in range(count)]


def checked_geometry(geometry: Mapping[str, Any]) -> dict[str, Any]:
    """Validate the transport shape; physical validation stays in each engine."""
    if not isinstance(geometry, Mapping):
        raise ScientificEditError("geometry_object_required")
    symbols = geometry.get("symbols")
    identifiers = geometry.get("site_ids")
    if (
        not isinstance(symbols, list)
        or not symbols
        or not all(
            isinstance(symbol, str) and symbol.strip() == symbol and symbol for symbol in symbols
        )
    ):
        raise ScientificEditError("geometry_symbols_invalid")
    if (
        not isinstance(identifiers, list)
        or len(identifiers) != len(symbols)
        or not all(isinstance(identifier, str) and identifier for identifier in identifiers)
        or len(set(identifiers)) != len(identifiers)
    ):
        raise ScientificEditError("geometry_site_ids_invalid")
    positions = _matrix(geometry.get("positions"), len(symbols), "positions")
    cell = _matrix(geometry.get("cell"), 3, "cell")
    pbc = geometry.get("pbc")
    if not isinstance(pbc, list) or len(pbc) != 3 or not all(type(x) is bool for x in pbc):
        raise ScientificEditError("geometry_pbc_invalid")
    result: dict[str, Any] = {
        "symbols": symbols.copy(),
        "positions": positions,
        "cell": cell,
        "pbc": pbc.copy(),
        "site_ids": identifiers.copy(),
    }
    if "constraints" in geometry:
        result["constraints"] = checked_constraints(geometry["constraints"], identifiers)
    if "site_properties" in geometry:
        properties = geometry["site_properties"]
        if not isinstance(properties, Mapping) or not all(
            isinstance(key, str) and isinstance(values, list) and len(values) == len(symbols)
            for key, values in properties.items()
        ):
            raise ScientificEditError("geometry_site_properties_invalid")
        result["site_properties"] = copy.deepcopy(dict(properties))
    return result


def checked_constraints(value: Any, site_ids: list[str]) -> list[dict[str, Any]]:
    """Canonical per-site fixed components; true means fixed, never movable."""
    if not isinstance(value, list):
        raise ScientificEditError("geometry_constraints_invalid")
    result = []
    seen = set()
    for constraint in value:
        if not isinstance(constraint, Mapping):
            raise ScientificEditError("geometry_constraints_invalid")
        identifier, mask, basis = (
            constraint.get("site_id"),
            constraint.get("mask"),
            constraint.get("basis"),
        )
        if (
            identifier not in site_ids
            or identifier in seen
            or basis not in {"cartesian", "fractional"}
            or not isinstance(mask, list)
            or len(mask) != 3
            or not all(type(component) is bool for component in mask)
        ):
            raise ScientificEditError("geometry_constraints_invalid")
        seen.add(identifier)
        if any(mask):
            result.append({"site_id": identifier, "mask": mask.copy(), "basis": basis})
    return sorted(result, key=lambda item: site_ids.index(item["site_id"]))


def require_fixed_sites(original: Mapping[str, Any], geometry: Mapping[str, Any]) -> None:
    if geometry["site_ids"] != original["site_ids"]:
        raise ScientificEditError("site_mapping_change_requires_explicit_property_mapping")
    if geometry["symbols"] != original["symbols"]:
        raise ScientificEditError("element_change_requires_explicit_input_mapping")


def same_geometry(
    left: Mapping[str, Any], right: Mapping[str, Any], *, atol: float = 1e-12
) -> bool:
    return (
        left["symbols"] == right["symbols"]
        and left["pbc"] == right["pbc"]
        and len(left["positions"]) == len(right["positions"])
        and (
            "constraints" not in left
            or "constraints" not in right
            or _constraint_signature(left["constraints"])
            == _constraint_signature(right["constraints"])
        )
        and all(
            math.isclose(a, b, rel_tol=0, abs_tol=atol)
            for field in ("positions", "cell")
            for row_a, row_b in zip(left[field], right[field], strict=True)
            for a, b in zip(row_a, row_b, strict=True)
        )
    )


def structure_dto(
    *,
    engine: str,
    path: str,
    content: bytes,
    format: str,
    symbols: list[str],
    positions: list[list[float]],
    cell: list[list[float]],
    pbc: list[bool],
    metadata: dict[str, Any] | None = None,
    blockers: Iterable[str] = (),
    constraints: list[dict[str, Any]] | None = None,
    capabilities: dict[str, Any] | None = None,
) -> dict[str, Any]:
    blocked = list(blockers)
    result: dict[str, Any] = {
        "engine": engine,
        "path": path,
        "format": format,
        "symbols": symbols,
        "positions": positions,
        "cell": cell,
        "pbc": pbc,
        "site_ids": source_site_ids(content, len(symbols)),
        "source_sha256": sha256(content).hexdigest(),
        "editable": not blocked,
        "blockers": blocked,
        "metadata": {"coordinates": "cartesian", "length_unit": "angstrom", **(metadata or {})},
    }
    result["constraints"] = checked_constraints(constraints or [], result["site_ids"])
    result["capabilities"] = capabilities or structure_capabilities({}, blockers=blocked)
    result["candidate_operations"] = candidate_operation_capabilities(result)
    return result


def _constraint_signature(constraints: list[dict[str, Any]]) -> list[tuple[Any, ...]]:
    return sorted(
        (item["site_id"], tuple(item["mask"]), "all" if all(item["mask"]) else item["basis"])
        for item in constraints
    )


def structure_capabilities(
    operations: Mapping[str, bool | str],
    *,
    blockers: Iterable[str] = (),
    precision: Mapping[str, float] | None = None,
    requires_regeneration: Mapping[str, list[str]] | None = None,
    save_formats: Iterable[str] = (),
    conversion_blockers: Iterable[str] | None = None,
) -> dict[str, Any]:
    blocked = list(blockers)
    conversion_blocked = blocked if conversion_blockers is None else list(conversion_blockers)
    units = {
        "coordinates": "angstrom",
        "cell": "angstrom",
        "elements": "element_symbol",
        "atom_count": "atoms",
        "constraints": "fixed_boolean_components",
    }
    return {
        "protocol_version": "chem_compute.structure.capabilities.v1",
        "operations": {
            key: {
                "supported": value is True and not blocked,
                "reason": ";".join(blocked)
                if blocked
                else "supported"
                if value is True
                else value
                if isinstance(value, str)
                else "not_supported_by_source_format",
                "unit": unit,
                **({"precision": precision[key]} if precision and key in precision else {}),
                "requires_regeneration": list((requires_regeneration or {}).get(key, [])),
            }
            for key, unit in units.items()
            for value in [operations.get(key, False)]
        },
        "save_formats": [
            {
                "format": format,
                "supported": not conversion_blocked,
                "reason": ";".join(conversion_blocked)
                if conversion_blocked
                else "explicit_candidate_conversion",
                "requires_regeneration": ["input_bundle_check"],
            }
            for format in save_formats
        ],
    }


def candidate_operation_capabilities(source: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Candidate transforms are distinct from safe in-place source edits."""
    metadata = source.get("metadata") or {}
    blocked = []
    if metadata.get("is_ordered") is False or metadata.get("partial_occupancy"):
        blocked.append("ordered_full_occupancy_structure_required")
    if metadata.get("frames", 1) != 1:
        blocked.append("explicit_single_frame_required")
    if not source.get("symbols"):
        blocked.append("explicit_cartesian_geometry_required")
    if metadata.get(
        "element_identity_trusted"
    ) is False or "gro_element_inference_requires_explicit_topology_mapping" in source.get(
        "blockers", []
    ):
        blocked.append("explicit_topology_element_mapping_required")
    periodic = bool(source.get("pbc") and all(source["pbc"]))
    result = []
    for operation in (
        "supercell",
        "center",
        "surface",
        "vacancy",
        "substitute",
        "translate",
        "rotate",
        "adsorbate",
        "constraints",
    ):
        reasons = blocked.copy()
        if operation in {"supercell", "surface"} and not periodic:
            reasons.append("three_periodic_axes_required")
        result.append(
            {
                "operation": operation,
                "supported": not reasons,
                "reason": ";".join(reasons) if reasons else "explicit_candidate_preview",
                "requires_regeneration": ["input_bundle_check"],
            }
        )
    return result


def _matrix(value: Any, rows: int, field: str) -> list[list[float]]:
    if not isinstance(value, list) or len(value) != rows:
        raise ScientificEditError(f"geometry_{field}_invalid")
    result: list[list[float]] = []
    for row in value:
        if (
            not isinstance(row, list)
            or len(row) != 3
            or not all(type(number) in {int, float} and math.isfinite(number) for number in row)
        ):
            raise ScientificEditError(f"geometry_{field}_invalid")
        result.append([float(number) for number in row])
    return result
