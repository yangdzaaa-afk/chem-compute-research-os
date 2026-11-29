"""Materials Project SDK bridge, source records and explicit network probes."""

from __future__ import annotations

import importlib.util
import json
import os
import urllib.request
from collections.abc import Mapping

from chem_mcp_shared import JsonDict

from servers.structure_sources import LIVE_SOURCE_USER_AGENT


def mp_status(_arguments: JsonDict) -> JsonDict:
    sdk_installed = _materials_project_sdk_installed()
    api_key = (os.environ.get("CHEM_COMPUTE_MATERIALS_PROJECT_API_KEY") or "").strip()
    api_key_configured = bool(api_key)
    network = _probe_materials_project_network()
    authenticated = False
    authentication_status = "not_checked"
    authentication_error_type = None
    if sdk_installed and api_key_configured and network["available"]:
        authenticated, authentication_error_type = _probe_materials_project_authentication(api_key)
        authentication_status = "verified" if authenticated else "failed"
    available = bool(
        sdk_installed and api_key_configured and network["available"] and authenticated
    )
    try:
        sdk_version = importlib.metadata.version("mp-api") if sdk_installed else None
    except importlib.metadata.PackageNotFoundError:
        sdk_version = None
    return {
        "status": "ok" if available else "blocked",
        "provider": "materials_project",
        "sdk_installed": sdk_installed,
        "sdk_version": sdk_version,
        "api_key_configured": api_key_configured,
        "api_key_env_var": "CHEM_COMPUTE_MATERIALS_PROJECT_API_KEY",
        "network_available": network["available"],
        "network_status_code": network["status_code"],
        "network_error_type": network["error_type"],
        "authenticated": authenticated,
        "authentication_status": authentication_status,
        "authentication_error_type": authentication_error_type,
        "available": available,
        "secret_values_exposed": False,
    }


def mp_search(arguments: JsonDict) -> JsonDict:
    return _materials_project_mcp_call("search", {"query": str(arguments["query"])})


def mp_fetch(arguments: JsonDict) -> JsonDict:
    return _materials_project_mcp_call("fetch", {"idx": str(arguments["idx"])})


def mp_fetch_many(arguments: JsonDict) -> JsonDict:
    return _materials_project_mcp_call(
        "fetch_many",
        {
            "str_idxs": str(arguments["str_idxs"]),
            "limit_one_per_chemsys": bool(arguments.get("limit_one_per_chemsys", False)),
        },
    )


def mp_fetch_all(_arguments: JsonDict) -> JsonDict:
    return _materials_project_mcp_call("fetch_all", {})


def mp_get_phase_diagram_from_elements(arguments: JsonDict) -> JsonDict:
    return _materials_project_mcp_call(
        "get_phase_diagram_from_elements",
        {
            "elements": str(arguments["elements"]),
            "thermo_type": str(arguments.get("thermo_type") or "GGA_GGA+U_R2SCAN"),
        },
    )


def _materials_project_sdk_installed() -> bool:
    try:
        return importlib.util.find_spec("mp_api") is not None
    except (ImportError, ValueError):
        return False


def _probe_materials_project_network() -> JsonDict:
    request = urllib.request.Request(
        "https://api.materialsproject.org/",
        headers={"User-Agent": LIVE_SOURCE_USER_AGENT},
        method="HEAD",
    )
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return {
                "available": True,
                "status_code": int(response.status),
                "error_type": None,
            }
    except urllib.error.HTTPError as exc:
        # Any HTTP response confirms that the host is reachable; auth is checked separately.
        return {"available": True, "status_code": int(exc.code), "error_type": None}
    except Exception as exc:
        return {"available": False, "status_code": None, "error_type": type(exc).__name__}


def _probe_materials_project_authentication(api_key: str) -> tuple[bool, str | None]:
    try:
        from mp_api.client import MPRester

        with MPRester(api_key=api_key) as client:
            client.materials.summary.search(material_ids=["mp-149"], fields=["material_id"])
        return True, None
    except Exception as exc:
        return False, type(exc).__name__


def _materials_project_mcp_call(method: str, arguments: JsonDict) -> JsonDict:
    api_key = (os.environ.get("CHEM_COMPUTE_MATERIALS_PROJECT_API_KEY") or "").strip()
    if not api_key:
        return {
            "status": "blocked",
            "provider": "materials_project",
            "operation": method,
            "blockers": ["materials_project_api_key_missing"],
            "required_secret_env_vars": ["CHEM_COMPUTE_MATERIALS_PROJECT_API_KEY"],
            "secret_values_exposed": False,
        }
    if not _materials_project_sdk_installed():
        return {
            "status": "blocked",
            "provider": "materials_project",
            "operation": method,
            "blockers": ["materials_project_sdk_missing"],
            "required_dependency": "mp-api>=0.47,<0.48",
            "secret_values_exposed": False,
        }
    try:
        from mp_api.mcp.tools import MPCoreMCP

        with MPCoreMCP(client_kwargs={"api_key": api_key}) as client:
            result = getattr(client, method)(**arguments)
        return {
            "status": "ok",
            "provider": "materials_project",
            "operation": method,
            "authenticated": True,
            "result": _serialize_materials_project_result(result),
            "secret_values_exposed": False,
        }
    except Exception as exc:
        return {
            "status": "failed",
            "provider": "materials_project",
            "operation": method,
            "blockers": ["materials_project_request_failed"],
            "authenticated": False,
            "error_type": type(exc).__name__,
            "secret_values_exposed": False,
        }


def _serialize_materials_project_result(value: object) -> object:
    if hasattr(value, "model_dump"):
        return _serialize_materials_project_result(value.model_dump(mode="json"))
    if hasattr(value, "to_json"):
        return json.loads(value.to_json())
    if isinstance(value, Mapping):
        return {str(key): _serialize_materials_project_result(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_serialize_materials_project_result(item) for item in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if hasattr(value, "as_dict"):
        return _serialize_materials_project_result(value.as_dict())
    raise TypeError(f"unsupported Materials Project result type: {type(value).__name__}")
