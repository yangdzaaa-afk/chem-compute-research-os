"""Build identity and fallback identity of the deployed runtime."""
from __future__ import annotations

import os

from mcp_paths import PROJECT_ROOT as PROJECT_ROOT
from mcp_paths import RUNTIME_ROOT as RUNTIME_ROOT
from mcp_profiles import MCP_PROTOCOL_VERSION as MCP_PROTOCOL_VERSION


def runtime_server_version() -> str:
    """Return a traceable protocol version for source and installed copies."""
    commit = os.environ.get("CHEM_COMPUTE_SOURCE_COMMIT", "").strip()
    if commit:
        return f"{MCP_PROTOCOL_VERSION}+{commit[:12]}"
    from runtime_parity import runtime_content_sha256

    digest = runtime_content_sha256(RUNTIME_ROOT, PROJECT_ROOT / "packages")[:12]
    return f"{MCP_PROTOCOL_VERSION}+sha256.{digest}"
