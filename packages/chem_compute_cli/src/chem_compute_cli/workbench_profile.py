"""Reuse existing host persistence/backend settings without starting MCP."""

from __future__ import annotations

import os
import tomllib
from pathlib import Path
from typing import Any

# Credentials for models and unrelated connected services are never imported.
RUNTIME_ENVIRONMENT_KEYS = frozenset(
    {
        "CHEM_COMPUTE_EVIDENCE_ROOT",
        "CHEM_COMPUTE_TASK_AUTHORITY_DSN",
        "CHEM_COMPUTE_TASK_AUTHORITY_SCHEMA",
        "PGPASSFILE",
        "CHEM_COMPUTE_EXECUTION_MODE",
        "CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT",
        "CHEM_REMOTE_SSH_TARGET",
        "CHEM_REMOTE_YZW_SSH_TARGET",
        "CHEM_REMOTE_PROJECT_ROOT",
        "CHEM_REMOTE_PROJECT_ROOTS",
        "CHEM_COMPUTE_VASP_JOBSUB_PROFILES",
        "CHEM_COMPUTE_VASP_MODULE",
        "CHEM_COMPUTE_VASP_EXECUTABLE",
        "CHEM_COMPUTE_GAUSSIAN_MODULE",
        "CHEM_COMPUTE_GAUSSIAN_EXECUTABLE",
        "CHEM_MLIP_RUNTIME_ROOT",
        "CHEM_COMPUTE_MAIN_PYTHON",
        "CHEM_COMPUTE_SERVICES_CONFIG",
    }
)


def resolve_runtime_environment(
    profile: dict[str, Any],
    *,
    inherit_host_profile: bool = True,
    environ: dict[str, str] | None = None,
    config_path: Path | None = None,
) -> dict[str, str]:
    environment = dict(os.environ if environ is None else environ)
    selected: dict[str, str] = {}
    if inherit_host_profile:
        path = (
            config_path
            or Path(environment.get("CODEX_HOME", str(Path.home() / ".codex"))) / "config.toml"
        )
        if path.is_file():
            if path.stat().st_size > 4 * 1024 * 1024:
                raise ValueError("host_runtime_configuration_too_large")
            with path.open("rb") as handle:
                configuration = tomllib.load(handle)
            host = configuration.get("mcp_servers", {}).get("chem-compute", {})
            configured = host.get("env", {})
            if isinstance(configured, dict):
                selected.update(
                    {
                        key: value
                        for key, value in configured.items()
                        if key in RUNTIME_ENVIRONMENT_KEYS and isinstance(value, str)
                    }
                )
            for key in host.get("env_vars", []):
                if key in RUNTIME_ENVIRONMENT_KEYS and environment.get(key):
                    selected[key] = environment[key]
    selected.update(
        {key: value for key, value in environment.items() if key in RUNTIME_ENVIRONMENT_KEYS}
    )
    explicit = profile.get("environment", {})
    if not isinstance(explicit, dict) or any(
        key not in RUNTIME_ENVIRONMENT_KEYS or not isinstance(value, str)
        for key, value in explicit.items()
    ):
        raise ValueError("workbench_environment_requires_known_runtime_settings")
    selected.update(explicit)
    return selected


def apply_runtime_environment(environment: dict[str, str]) -> None:
    if any(
        key not in RUNTIME_ENVIRONMENT_KEYS or not isinstance(value, str)
        for key, value in environment.items()
    ):
        raise ValueError("workbench_runtime_environment_invalid")
    os.environ.update(environment)
