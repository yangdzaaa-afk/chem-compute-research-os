"""Existing tool side-effect and dependency admission explanation."""
from __future__ import annotations

from chem_mcp_shared import JsonDict


def chem_compute_side_effect_policy(_arguments: JsonDict) -> JsonDict:
    return {
        "status": "ok",
        "levels": {
            "P0_readonly": {"writes": False, "remote": False, "requires_authorization": False},
            "P2_local_file_write": {
                "writes": True,
                "remote": False,
                "requires_authorization": False,
            },
            "P3_remote_read": {"writes": False, "remote": True, "requires_authorization": False},
            "P4_remote_file_write": {
                "writes": True,
                "remote": True,
                "requires_authorization": True,
            },
            "P5_remote_scheduler_write": {
                "writes": True,
                "remote": True,
                "requires_authorization": True,
            },
            "P6_destructive": {"writes": True, "remote": True, "requires_authorization": True},
        },
        "can_promote_to_success": False,
    }
