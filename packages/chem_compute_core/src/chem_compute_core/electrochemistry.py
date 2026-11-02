"""Engine-independent condition shifts for explicitly referenced CHE reservoirs.

State energies must already represent the declared baseline reservoirs. This
module only changes conditions; it cannot supply missing reference energies,
activity/standard-state corrections, or constant-potential electronic response.
"""

from __future__ import annotations

import math
from typing import Literal

from pydantic import BaseModel, ConfigDict


class ElectrochemicalReservoirConvention(BaseModel):
    """Versioned ideal proton/electron reservoir, with both voltage scales explicit."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    version: Literal["chem_compute.electrochemical_reservoir.v2"] = (
        "chem_compute.electrochemical_reservoir.v2"
    )
    potential_scale: Literal["SHE", "RHE"]
    potential_reference_scale: Literal["SHE", "RHE"]


def electrochemical_reservoir_corrections(
    *,
    convention: ElectrochemicalReservoirConvention,
    electrons_consumed: float,
    protons_consumed: float,
    potential_v: float,
    potential_reference_v: float,
    ph: float,
    ph_reference: float,
    temperature_k: float,
) -> tuple[float, float]:
    """Return electron and proton condition shifts in eV per reaction as written.

    Products minus reactants subtracts consumed reservoir chemical potentials:
    ``delta_mu_e = -delta_U_SHE`` and ``delta_mu_H = -kT ln(10) delta_pH``.
    ``U_SHE = U_RHE - kT ln(10) pH / e`` at each endpoint independently.
    The eV/V convention absorbs positive elementary charge in the electron term.
    Thus paired H+/e- pH dependence cancels at fixed RHE voltage; unequal counts
    retain their residual pH dependence. Counts are non-negative consumption.
    """
    convention = ElectrochemicalReservoirConvention.model_validate(convention.model_dump())
    values = (
        electrons_consumed,
        protons_consumed,
        potential_v,
        potential_reference_v,
        ph,
        ph_reference,
        temperature_k,
    )
    if any(
        isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)
        for value in values
    ):
        raise ValueError("reservoir conditions require finite numeric values")
    if electrons_consumed < 0 or protons_consumed < 0 or temperature_k <= 0:
        raise ValueError("reservoir counts must be non-negative and temperature positive")
    nernst_ev = 8.617333262145e-5 * temperature_k * math.log(10.0)
    target_she = potential_v - (nernst_ev * ph if convention.potential_scale == "RHE" else 0.0)
    reference_she = potential_reference_v - (
        nernst_ev * ph_reference if convention.potential_reference_scale == "RHE" else 0.0
    )
    electron_shift = electrons_consumed * (target_she - reference_she)
    proton_shift = protons_consumed * nernst_ev * (ph - ph_reference)
    if not all(math.isfinite(value) for value in (electron_shift, proton_shift)):
        raise ValueError("reservoir corrections must remain finite numeric values")
    return electron_shift, proton_shift
