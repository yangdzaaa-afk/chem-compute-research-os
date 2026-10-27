"""Source-bound electronic observations through the existing optional VASP I/O library."""

from __future__ import annotations

import math
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

from chem_compute_core.contracts import ArtifactReceipt
from chem_compute_core.local_engine_files import verify_artifact_file

OSZICAR_ELECTRONIC_CONTRACT = "chem.compute.vasp.oszicar-electronic.v1"
_FIELDS = ("E", "dE", "deps", "ncg", "rms", "rms(c)")


def _load_oszicar(path: Path) -> Any:
    from pymatgen.io.vasp.outputs import Oszicar

    return Oszicar(path)


def _finite(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        return float(value) if math.isfinite(value) else None
    except OverflowError:
        return None


def parse_oszicar_electronic_history(artifact: ArtifactReceipt) -> dict[str, Any]:
    """Preserve original electronic N and signed values; never infer convergence.

    Iteration groups are upstream observation groups, not certified ionic steps.
    Unsupported/incomplete headers or rows may be unavailable until the next read.
    No repaired file, synthesized header or alternate parser is used.
    """
    if not 0 < artifact.byte_size <= 8_000_000:
        raise ValueError("vasp_electronic_size_limit")
    if Path(artifact.uri).suffix.lower() in {".gz", ".bz2", ".xz", ".zip"}:
        raise ValueError("vasp_electronic_uncompressed_input_required")
    path = verify_artifact_file(artifact)
    try:
        run = _load_oszicar(path)
    except ImportError as exc:
        raise ValueError("vasp_electronic_modeling_dependency_required") from exc
    except Exception as exc:
        raise ValueError("vasp_electronic_parse_failed") from exc
    verify_artifact_file(artifact)
    groups = run.electronic_steps
    if not groups or not any(groups):
        raise ValueError("vasp_electronic_records_missing")
    count = sum(len(group) for group in groups)
    if count > 100_000:
        raise ValueError("vasp_electronic_record_limit")
    cycles = []
    for index, group in enumerate(groups, start=1):
        rows = []
        for record in group:
            step = record.get("N")
            rows.append(
                {
                    "N": step if type(step) is int and step > 0 else None,
                    **{key: _finite(record.get(key)) for key in _FIELDS},
                }
            )
        cycles.append({"record_index": index, "steps": rows})
    upstream_versions = {}
    for package in ("pymatgen", "pymatgen-core"):
        try:
            upstream_versions[package] = version(package)
        except PackageNotFoundError:
            upstream_versions[package] = "unknown"
    return {
        "schema_version": OSZICAR_ELECTRONIC_CONTRACT,
        "status": "available",
        "source_sha256": artifact.sha256.lower(),
        "upstream_versions": upstream_versions,
        "cycle_count": len(cycles),
        "electronic_step_count": count,
        "cycles": cycles,
        "scientific_qualification": "not_evaluated",
    }
