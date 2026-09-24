"""Fresh-process, import-only probe used by runtime parity checks."""

from __future__ import annotations

import json

import chem_mcp_server as mcp_server


def main() -> int:
    print(
        json.dumps(
            {
                "server_version": mcp_server.runtime_server_version(),
                "server_choices": mcp_server.SERVER_CHOICES,
                "router_tools": sorted(mcp_server.build_tools("compute")),
            },
            ensure_ascii=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
