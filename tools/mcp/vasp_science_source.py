"""Separate original daily VASP inputs from their retained result directory."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from servers.authorization import assert_no_reparse_path, configured_authorization_context
from vasp_retained_collection import (
    assert_retained_vasp_collection_unchanged,
    load_retained_vasp_collection,
)

_INPUTS = ("INCAR", "POSCAR", "KPOINTS", "POTCAR")


def _project_path(project, value):
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = project / path
    if not path.is_relative_to(project):
        raise ValueError("scientific_source_outside_project")
    assert_no_reparse_path(project, path)
    resolved = path.resolve()
    if not resolved.is_relative_to(project):
        raise ValueError("scientific_source_outside_project")
    return resolved


def _hash(project, path):
    path = _project_path(project, path)
    if not path.is_file():
        raise ValueError("scientific_input_missing_or_symlink:" + path.name)
    before = path.stat()
    with path.open("rb") as handle:
        digest = hashlib.file_digest(handle, "sha256").hexdigest()
    after = path.stat()
    fields = ("st_dev", "st_ino", "st_mode", "st_nlink", "st_size", "st_mtime_ns", "st_ctime_ns")
    if any(getattr(before, field) != getattr(after, field) for field in fields):
        raise ValueError("scientific_source_changed_during_read")
    return digest


def original_input_digest(record, name):
    digest = record.get("input_identity", {}).get(name, {}).get("sha256")
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError("original_scientific_input_identity_required:" + name)
    return digest


def _read_stable_text(project, path):
    path = _project_path(project, path)
    if path.is_symlink() or not path.is_file():
        raise ValueError("scientific_input_missing_or_symlink:" + path.name)
    before = path.stat()
    text = path.read_text(encoding="utf-8")
    after = path.stat()
    if any(
        getattr(before, field) != getattr(after, field)
        for field in ("st_dev", "st_ino", "st_size", "st_mtime_ns", "st_ctime_ns")
    ):
        raise ValueError("scientific_source_changed_during_read")
    return text


def infer_vasp_stage(values, record, input_directory, *, binding=None):
    """Derive the prior VASP stage from the trusted input INCAR.

    ``task_family`` is a routing hint and is intentionally not used here.  A
    retained collection or the original task workdir must still match the
    recorded INCAR digest; an explicitly unbound local observation is parsed
    from its own INCAR so it can be assessed without gaining continuation
    authority.
    """
    project = Path(configured_authorization_context(values)["project_root"])
    path = _project_path(project, Path(input_directory) / "INCAR")
    digest = _hash(project, path)
    original = (record or {}).get("context", {}).get("workdir")
    trusted_original = False
    if original:
        trusted_original = path.parent == _project_path(project, original)
    if binding is not None or trusted_original:
        expected = original_input_digest(record, "INCAR")
        if digest != expected:
            raise ValueError("upstream_input_identity_changed:INCAR")
    from chem_compute_vasp.daily_science import incar_values

    values_by_key = incar_values(_read_stable_text(project, path))
    try:
        ibrion = int(float(values_by_key["IBRION"]))
        nsw = int(float(values_by_key["NSW"]))
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("scientific_stage_identity_required") from exc
    if ibrion == -1 and nsw == 0:
        return "static"
    if ibrion in {5, 6} and nsw > 0:
        return "frequency"
    if nsw > 0 and ibrion not in {-1, 5, 6}:
        return "relax"
    raise ValueError("scientific_stage_identity_required")


def resolve_science_directories(values, record, *, stage=None, required_inputs=("INCAR", "POSCAR")):
    project = Path(configured_authorization_context(values)["project_root"])
    explicit = values.get("source_dir")
    # An explicitly different local source retains the existing local assessment path.
    retained = (record or {}).get("retained_vasp_collection")
    alternate = False
    if explicit and isinstance(retained, dict):
        relative = retained.get("directory_relative")
        if isinstance(relative, str):
            alternate = _project_path(project, explicit) != project / relative
    lookup = {
        key: value for key, value in values.items() if key not in {"local_dir", "artifact_names"}
    }
    source = None if alternate else load_retained_vasp_collection(lookup)
    if source is None:
        directory = _project_path(
            project, explicit or values.get("workdir") or project / values["task_id"]
        )
        return directory, directory, None
    output, _, binding = source
    if binding["calculation_id"] != (record or {}).get("calculation_id"):
        raise ValueError("scientific_source_calculation_changed")
    names = {item["name"] for item in binding["artifacts"]}
    if stage not in {None, "relax", "static", "frequency"}:
        raise ValueError("scientific_stage_invalid")
    required_outputs = (
        ({"OUTCAR", "CONTCAR"} if stage == "relax" else {"OUTCAR"}) if stage is not None else set()
    )
    if stage is not None and (values.get("scientific_spec") or {}).get("require_vasprun_xml") is True:
        required_outputs.add("vasprun.xml")
    if not required_outputs.issubset(names):
        raise ValueError("retained_scientific_outputs_incomplete")
    if set(required_inputs).issubset(names):
        inputs = output
    else:
        original = (record or {}).get("context", {}).get("workdir")
        if not original:
            raise ValueError("original_scientific_input_directory_required")
        inputs = _project_path(project, original)
    revalidate_science_source(
        values, record, output, inputs, binding, required_inputs=required_inputs
    )
    return output, inputs, binding


def revalidate_science_source(
    values,
    record,
    output_dir,
    input_dir,
    binding,
    *,
    required_inputs=("INCAR", "POSCAR"),
    assessment_hashes=None,
    outcar_sha256=None,
):
    project = Path(configured_authorization_context(values)["project_root"])
    if binding is not None:
        if binding["calculation_id"] != (record or {}).get("calculation_id"):
            raise ValueError("scientific_source_calculation_changed")
        lookup = {
            key: value
            for key, value in values.items()
            if key not in {"local_dir", "artifact_names"}
        }
        assert_retained_vasp_collection_unchanged(lookup, binding)
        for name in required_inputs:
            if _hash(project, input_dir / name) != original_input_digest(record, name):
                raise ValueError("upstream_input_identity_changed:" + name)
        for item in binding["artifacts"]:
            name = item["name"]
            if name in _INPUTS and item["sha256"] != original_input_digest(record, name):
                raise ValueError("collected_input_identity_mismatch:" + name)
    for path, digest in (assessment_hashes or {}).items():
        if _hash(project, Path(path)) != digest:
            raise ValueError("assessed_scientific_input_changed")
    if outcar_sha256 is not None and _hash(project, output_dir / "OUTCAR") != outcar_sha256:
        raise ValueError("assessed_scientific_output_changed")
