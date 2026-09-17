from __future__ import annotations

from enum import StrEnum
from typing import Final


class MdBoundaryError(ValueError):
    """Raised when an MD local preview crosses its allowed boundary."""


class MdForbiddenSideEffectError(MdBoundaryError):
    """Raised when an MD local preview implies a side effect."""


class MdQualificationBoundaryError(MdBoundaryError):
    """Raised when an MD local preview overstates evidence qualification."""


class MdTaskFamily(StrEnum):
    MINIMIZATION = "minimization"
    NVT_EQUILIBRATION = "nvt_equilibration"
    NPT_EQUILIBRATION = "npt_equilibration"
    PRODUCTION = "production_md"
    DIFFUSION = "diffusion"
    INTERFACE_ELECTROLYTE = "interface_electrolyte"
    FREE_ENERGY = "free_energy"
    REVIEW_REQUIRED = "review_required"
    UNSUPPORTED = "unsupported"


FORBIDDEN_OUTPUTS: Final = {
    "RunHandle",
    "accepted_claim",
    "capability_promoted",
    "final_success",
    "remote_submit_receipt",
    "scientific_conclusion",
}

FORBIDDEN_SIDE_EFFECTS: Final = {
    "capability_registry_promotion",
    "claim_release",
    "filesystem_write_outside_declared_temp_fixture",
    "ledger_mutation_without_authorization",
    "network_call",
    "remote_scheduler_submit",
}


def normalize_md_task_family(value: str) -> MdTaskFamily:
    normalized = value.strip().casefold().replace(" ", "_").replace("/", "_")
    aliases = {
        "nvt": MdTaskFamily.NVT_EQUILIBRATION,
        "npt": MdTaskFamily.NPT_EQUILIBRATION,
        "production": MdTaskFamily.PRODUCTION,
        "production_md": MdTaskFamily.PRODUCTION,
        "transport": MdTaskFamily.DIFFUSION,
        "interface": MdTaskFamily.INTERFACE_ELECTROLYTE,
        "electrolyte": MdTaskFamily.INTERFACE_ELECTROLYTE,
        "fep": MdTaskFamily.FREE_ENERGY,
        "ti": MdTaskFamily.FREE_ENERGY,
    }
    if normalized in aliases:
        return aliases[normalized]
    try:
        return MdTaskFamily(normalized)
    except ValueError:
        return MdTaskFamily.REVIEW_REQUIRED


def require_non_empty(value: str, field_name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")


def require_non_empty_list(values: list[str], field_name: str) -> None:
    if not values:
        raise ValueError(f"{field_name} must contain at least one value")
    for index, value in enumerate(values):
        require_non_empty(value, f"{field_name}[{index}]")
