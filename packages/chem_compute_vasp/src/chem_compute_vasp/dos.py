"""Bounded, hash-bound DOS observations from an existing VASP XML output."""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from io import BytesIO
from itertools import pairwise
from pathlib import Path
from typing import Any

from chem_compute_core.contracts import ArtifactReceipt
from chem_compute_core.local_engine_files import verify_artifact_file

_VASPKIT_SHELL_COLUMNS = {
    "s": ("s",),
    "p": ("px", "py", "pz"),
    "d": ("dxy", "dyz", "dz2", "dxz", "dx2-y2"),
    "f": ("fz3", "fyz2", "fxz2", "fxyz", "f(x2-y2)z", "f(x3-3xy2)", "f(y3-3yx2)"),
}


def render_vaspkit_pdos_png(channels: dict[str, dict[str, Any]]) -> bytes:
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    figure = Figure(figsize=(7, 4), layout="constrained")
    FigureCanvasAgg(figure)
    axes = figure.subplots()
    for spin, data in channels.items():
        is_down = spin == "down"
        density = [-abs(value) if is_down else value for value in data["density"]]
        axes.plot(
            data["energy_ev"], density, label=spin, color="tab:blue",
            linestyle="--" if is_down else "-",
        )
    axes.axhline(0, color="0.35", linewidth=0.6)
    axes.set(xlabel="Energy as stored (eV)", ylabel="Projected DOS")
    if len(channels) > 1:
        axes.legend()
    output = BytesIO()
    figure.savefig(output, format="png", dpi=160)
    return output.getvalue()


def vaspkit_projected_dos_sum(path: Path, orbitals: Sequence[str]) -> dict[str, Any]:
    """Read one VASPKIT spin channel and sum the selected plot_dos.py columns."""
    import numpy as np

    if not 0 < path.stat().st_size <= 8_000_000:
        raise ValueError("vaspkit_pdos_file_size_invalid")
    with path.open(encoding="utf-8") as handle:
        header = next((line.strip() for line in handle if line.strip()), "")
        if not header.startswith("#"):
            raise ValueError("vaspkit_pdos_column_header_required")
        columns = header[1:].lower().split()[1:]
        if not columns or len(set(columns)) != len(columns):
            raise ValueError("vaspkit_pdos_column_header_invalid")
        rows = np.loadtxt(handle, ndmin=2, max_rows=10_001)
    if (
        not 2 <= len(rows) <= 10_000
        or rows.shape[1] != len(columns) + 1
        or not np.isfinite(rows).all()
        or not (np.diff(rows[:, 0]) > 0).all()
    ):
        raise ValueError("vaspkit_pdos_invalid_table")
    selected: list[str] = []
    for orbital in orbitals:
        token = orbital.lower()
        names = (token,) if token in columns else _VASPKIT_SHELL_COLUMNS.get(token, ())
        if token == "f" and token not in columns and not set(names).issubset(columns):
            names = tuple(name for name in columns if name.startswith("f"))
            if len(names) != 7:
                names = ()
        if not names or not set(names).issubset(columns) or set(names).intersection(selected):
            raise ValueError(f"vaspkit_pdos_missing_or_overlapping_orbital:{orbital}")
        selected.extend(names)
    if not selected or ("tot" in selected and len(selected) > 1):
        raise ValueError("vaspkit_pdos_orbital_selection_invalid")
    density = rows[:, [columns.index(name) + 1 for name in selected]].sum(axis=1)
    if not np.isfinite(density).all():
        raise ValueError("vaspkit_pdos_nonfinite_sum")
    return {
        "source": str(path),
        "columns_summed": selected,
        "energy_ev": rows[:, 0].tolist(),
        "density": density.tolist(),
    }


def _load_vasprun(path: Path) -> Any:
    # Optional existing modeling extra; never search for proprietary POTCARs.
    from pymatgen.io.vasp.outputs import Vasprun

    return Vasprun(
        path,
        parse_dos=True,
        parse_eigen=False,
        parse_projected_eigen=False,
        parse_potcar_file=False,
        exception_on_bad_xml=True,
    )


def parse_vasp_dos(
    artifact: ArtifactReceipt, *, projection: str = "total", elements: Sequence[str] = ()
) -> dict[str, Any]:
    """Return raw DOS with E-E_F coordinates; no smoothing, mirroring or qualification.

    Projected values sum the selected atoms in the original cell, with no per-atom
    or volume normalization. Completeness and scientific suitability remain separate.
    """
    if (
        projection not in {"total", "spd", "element_spd"}
        or isinstance(elements, str)
        or (projection == "element_spd" and not 1 <= len(elements) <= 4)
        or (projection != "element_spd" and elements)
        or len(set(elements)) != len(elements)
        or any(not isinstance(el, str) or not re.fullmatch(r"[A-Z][a-z]?", el) for el in elements)
    ):
        raise ValueError("vasp_dos_selection_invalid")
    if not 0 < artifact.byte_size <= 128_000_000:
        raise ValueError("vasp_dos_size_limit")
    if not re.fullmatch(r"[a-fA-F0-9]{64}", artifact.sha256):
        raise ValueError("vasp_dos_source_hash_invalid")
    elements = sorted(elements)
    path = verify_artifact_file(artifact)
    if path.suffix.lower() != ".xml":
        raise ValueError("vasp_dos_uncompressed_xml_required")
    try:
        run = _load_vasprun(path)
    except ImportError as exc:
        raise ValueError("vasp_dos_modeling_dependency_required") from exc
    except Exception as exc:
        raise ValueError("vasp_dos_xml_parse_failed") from exc
    verify_artifact_file(artifact)
    if getattr(run, "dos_has_errors", False):
        raise ValueError("vasp_dos_data_invalid")
    parameters = run.parameters
    if parameters.get("LNONCOLLINEAR") or parameters.get("LSORBIT"):
        raise ValueError("vasp_dos_noncollinear_not_supported")
    if run.tdos is None:
        raise ValueError("vasp_dos_data_missing")
    if run.efermi is None or not math.isfinite(float(run.efermi)):
        raise ValueError("vasp_dos_fermi_missing_or_nonfinite")
    efermi = float(run.efermi)
    energies = [float(v) for v in run.tdos.energies]
    if not 2 <= len(energies) <= 10000:
        raise ValueError("vasp_dos_point_limit")
    if any(not math.isfinite(v) for v in energies):
        raise ValueError("vasp_dos_energy_nonfinite")
    if any(b <= a for a, b in pairwise(energies)):
        raise ValueError("vasp_dos_energy_grid_invalid")
    selected = [("Total", run.tdos)]
    if projection != "total":
        if not run.complete_dos.pdos:
            raise ValueError("vasp_dos_projection_missing")
        try:
            if projection == "spd":
                projected = [(str(k), v) for k, v in run.complete_dos.get_spd_dos().items()]
            else:
                if not set(elements).issubset(set(run.atomic_symbols)):
                    raise ValueError("vasp_dos_element_missing")
                projected = [
                    (f"{el} {orbital}", value)
                    for el in elements
                    for orbital, value in run.complete_dos.get_element_spd_dos(el).items()
                ]
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError("vasp_dos_projection_invalid") from exc
        if not projected:
            raise ValueError("vasp_dos_projection_missing")
        selected.extend(projected)
    if len(energies) * sum(len(data.densities) for _, data in selected) > 50000:
        raise ValueError("vasp_dos_total_point_limit")
    series = []
    total_spins = {int(spin) for spin in run.tdos.densities}
    if total_spins not in ({1}, {1, -1}):
        raise ValueError("vasp_dos_spin_channels_invalid")
    if parameters.get("ISPIN") == 2 and total_spins != {1, -1}:
        raise ValueError("vasp_dos_spin_channels_missing")
    for label, data in selected:
        if [float(v) for v in data.energies] != energies:
            raise ValueError("vasp_dos_projection_grid_mismatch")
        if {int(spin) for spin in data.densities} != total_spins:
            raise ValueError("vasp_dos_spin_channels_mismatch")
        for spin, density in sorted(data.densities.items(), key=lambda item: -int(item[0])):
            values = [float(v) for v in density]
            if len(values) != len(energies):
                raise ValueError("vasp_dos_density_shape_invalid")
            if any(not math.isfinite(v) for v in values):
                raise ValueError("vasp_dos_density_nonfinite")
            suffix = (" ↑" if int(spin) == 1 else " ↓") if len(total_spins) == 2 else ""
            series.append(
                {
                    "label": label + suffix,
                    "spin": int(spin) if len(total_spins) == 2 else "unpolarized",
                    "points": [
                        [e - efermi, value] for e, value in zip(energies, values, strict=True)
                    ],
                }
            )
    if len(series) > 32:
        raise ValueError("vasp_dos_series_limit")
    verify_artifact_file(artifact)
    return {
        "schema_version": "chem.compute.vasp.dos-plot.v1",
        "source_sha256": artifact.sha256.lower(),
        "source_name": path.name,
        "projection": projection,
        "elements": list(elements),
        "fermi_energy_ev": efermi,
        "energy_reference": "E-E_F",
        "x_axis_unit": "eV",
        "y_axis_unit": "states/eV/cell",
        "spin_convention": "raw_channels_no_mirroring",
        "sampled": False,
        "row_count": len(energies),
        "series": series,
    }
