"""Compose existing molecular helpers, Gaussian writer and daily remote preflight."""

from __future__ import annotations

import hashlib
import math
import re
import tempfile
from pathlib import Path

import project_remote_inputs
from chem_compute_core.file_output import write_new_bytes
from project_remote_inputs import scoped_paths, stage_new_remote_files
from servers import gaussian, structure
from servers.gaussian_daily import _input_checks, _memory_mb, daily_gaussian_request_blockers


def prepare_molecular_input(arguments, executor):
    from servers.gaussian_daily import daily_gaussian_submit

    info = {
        "execution_order": [
            "molecular_geometry",
            "gaussian_render",
            "local_input_check",
            "remote_input_staging",
            "submission_preflight",
        ],
        "readback_verified": False,
    }

    def blocked(code):
        return {"status": "blocked", "blockers": [code], "can_submit": False}, info

    bundle = dict(arguments.get("input_bundle_arguments") or {})
    spec = dict(arguments.get("scientific_spec") or {})
    allowed = {"smiles", "structure_path"}
    if set(bundle) - allowed:
        return blocked("gaussian_molecule_option_unsupported")
    source = arguments.get("structure_path") or bundle.get("structure_path")
    if (
        arguments.get("structure_path")
        and bundle.get("structure_path")
        and arguments["structure_path"] != bundle["structure_path"]
    ):
        return blocked("ambiguous_molecular_source")
    smiles = bundle.get("smiles")
    if any(value is not None and not isinstance(value, str) for value in (source, smiles)):
        return blocked("molecular_source_must_be_string")
    if bool(source) == bool(smiles):
        return blocked("one_molecular_source_required")
    for field in ("charge", "multiplicity"):
        if type(spec.get(field)) is not int:
            return blocked("explicit_gaussian_" + field + "_required")
    if spec["multiplicity"] < 1:
        return blocked("invalid_multiplicity")
    allowed_spec = {
        "method",
        "basis",
        "route",
        "charge",
        "multiplicity",
        "extra_route",
        "title",
        "checkpoint",
        "temperature",
        "pressure",
    }
    if set(spec) - allowed_spec:
        return blocked("gaussian_scientific_option_unsupported")
    if not spec.get("route") and not (spec.get("method") and spec.get("basis")):
        return blocked("explicit_gaussian_method_and_basis_or_route_required")
    # Only the renderer's single-section Cartesian branch is composed here.
    if any(
        not isinstance(value, str) or not value.strip() or any(c in value for c in "\r\n\x00")
        for key, value in spec.items()
        if key not in {"charge", "multiplicity", "temperature", "pressure"}
    ):
        return blocked("invalid_gaussian_scientific_setting")
    resources = dict(arguments.get("resources") or {})
    kind = {
        "static": "sp",
        "single_point": "sp",
        "single_point_energy": "sp",
        "geometry_optimization": "opt",
        "optimization": "opt",
        "thermochemistry": "opt_freq",
    }.get(str(arguments.get("task_family") or ""), str(arguments.get("task_family") or ""))
    if kind not in {"sp", "opt", "freq", "opt_freq"}:
        return blocked("gaussian_molecular_task_family_unsupported")
    conditions = []
    route_text = str(spec.get("route") or "") + " " + str(spec.get("extra_route") or "")
    for key in ("temperature", "pressure"):
        if key in spec:
            value = spec[key]
            if type(value) not in {int, float} or not math.isfinite(value) or value <= 0:
                return blocked("invalid_gaussian_" + key)
            if re.search(r"\b" + key + r"\s*=", route_text, re.I):
                return blocked("ambiguous_gaussian_" + key)
            conditions.append(f"{key}={value}")
        elif kind in {"freq", "opt_freq"} and not re.search(
            r"\b" + key + r"\s*=\s*\d", route_text, re.I
        ):
            return blocked("explicit_gaussian_" + key + "_required")
    spec = {key: value for key, value in spec.items() if key not in {"temperature", "pressure"}}
    if spec.get("route") and spec.get("extra_route"):
        spec["route"] += " " + spec.pop("extra_route")
    if conditions:
        # An explicit route bypasses renderer extras, so append to that same route.
        key = "route" if spec.get("route") else "extra_route"
        spec[key] = " ".join([str(spec.get(key) or ""), *conditions]).strip()
    name = str(arguments.get("input_file") or "input.gjf")
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*\.(?:gjf|com)", name, re.I):
        return blocked("explicit_input_basename_required")
    request_blockers = daily_gaussian_request_blockers(
        {
            **arguments,
            "input_file": name,
            "workdir": arguments.get("remote_workdir"),
            "dry_run": True,
        }
    )
    if request_blockers:
        return {"status": "blocked", "blockers": request_blockers}, info
    project = Path(arguments["project_root"]).resolve()
    local_source = Path(
        arguments.get("local_bundle_dir") or Path(arguments["workdir"]) / "input-bundle"
    )
    local = local_source.resolve()
    if local_source.is_symlink() or not local.is_relative_to(project):
        return blocked("local_input_outside_project")
    parent = local_source
    while parent != project and parent != parent.parent:
        if parent.is_symlink():
            return blocked("local_input_bundle_symlink")
        parent = parent.parent
    try:
        scoped_paths(arguments, str(arguments.get("remote_workdir") or ""))
        path = Path(source) if source else None
        if path and (
            path.is_symlink()
            or not path.is_file()
            or not 0 < path.stat().st_size <= 2_000_000
            or path.suffix.lower() not in {".xyz", ".mol", ".sdf"}
        ):
            return blocked("molecular_source_missing_or_unsafe")
        if arguments.get("execute") is not True:
            return {"status": "planned", "can_submit": False, "blockers": []}, info
        with tempfile.TemporaryDirectory(prefix=".molecular-prepare-", dir=project) as temporary:
            xyz = Path(temporary) / "geometry.xyz"
            if path:
                raw = path.read_bytes()
                info["molecular_source"] = {
                    "path": str(path),
                    "sha256": hashlib.sha256(raw).hexdigest(),
                }
                snapshot = Path(temporary) / ("source" + path.suffix.lower())
                write_new_bytes(snapshot, raw)
                path = snapshot
            else:
                info["molecular_source"] = {"smiles": smiles}
            if path and path.suffix.lower() == ".xyz":
                geometry = structure.run_rdkit_bridge("inspect_xyz", {"input_path": str(path)})
            else:
                geometry = structure.run_rdkit_bridge(
                    "mmff_optimize" if path else "from_smiles",
                    {
                        "input_path": str(path),
                        "optimize": False,
                        "output_path": str(xyz),
                        "output_format": "xyz",
                    }
                    if path
                    else {
                        "smiles": smiles,
                        "output_path": str(xyz),
                        "output_format": "xyz",
                        "embed_3d": True,
                        "optimize": True,
                    },
                )
                info["initial_geometry"] = geometry
                if str(geometry.get("status")).lower() != "ok":
                    return geometry, info
                geometry = structure.run_rdkit_bridge("inspect_xyz", {"input_path": str(xyz)})
            info["geometry_check"] = geometry
            if str(geometry.get("status")).lower() != "ok":
                return geometry, info
            electrons = geometry["nuclear_charge"] - spec["charge"]
            spin = spec["multiplicity"] - 1
            if electrons < 1 or spin > electrons or (electrons - spin) % 2:
                return blocked("electron_count_multiplicity_inconsistent")
            rendered = gaussian.toolkit.render_gaussian_input(
                kind,
                {
                    **spec,
                    "coordinates": geometry["coordinates"],
                    "memory": f"{_memory_mb(str(resources['mem']))}MB",
                    "nprocshared": resources["ntasks"],
                },
            )
            if re.search(r"\bgen(?:ecp)?\b|pseudo\s*=\s*read", rendered.route, re.I):
                return blocked("gaussian_custom_basis_requires_specialized_path")
            audit, blockers, _ = _input_checks(rendered.text, resources)
            info["local_check"] = audit
            if blockers:
                return {"status": "blocked", "blockers": blockers}, info
            local_contents = {}
            if xyz.exists():
                local_contents["geometry.xyz"] = xyz.read_bytes()
            if path:
                local_contents[path.name] = path.read_bytes()
            local_contents[name] = rendered.text.encode("utf-8")
            local_hashes = {
                filename: hashlib.sha256(contents).digest()
                for filename, contents in local_contents.items()
            }
            if arguments.get("project_lease_path") or arguments.get("lease_id"):
                lease = project_remote_inputs.validate_project_lease_scope(
                    arguments,
                    target=arguments.get("target"),
                    engine="gaussian",
                    operation="prepare",
                    remote_paths=[str(arguments.get("remote_workdir") or "")],
                    resources=resources,
                )
                if lease.get("status") != "authorized":
                    return {
                        "status": "blocked",
                        "blockers": lease.get("blockers") or ["project_lease_required"],
                        "can_submit": False,
                    }, info
                arguments = {
                    **arguments,
                    "project_lease_path": lease.get("lease_path")
                    or arguments.get("project_lease_path"),
                    "lease_id": lease.get("lease_id") or arguments.get("lease_id"),
                }
            if local_source.is_symlink():
                return blocked("local_input_bundle_symlink")
            if local.exists():
                if not local.is_dir():
                    return blocked("local_input_bundle_not_directory")
                entries = list(local.iterdir())
                if any(entry.is_symlink() or not entry.is_file() for entry in entries):
                    return blocked("local_input_bundle_unsafe_entry")
                if {entry.name for entry in entries} != set(local_contents):
                    return blocked("local_input_bundle_file_set_mismatch")
                for filename in local_contents:
                    existing_bytes = (local / filename).read_bytes()
                    if hashlib.sha256(existing_bytes).digest() != local_hashes[filename]:
                        return blocked("local_input_bundle_content_mismatch")
                info["local_input_bundle_reused"] = True
            else:
                local.mkdir(parents=True, exist_ok=False)
                for filename, contents in local_contents.items():
                    write_new_bytes(local / filename, contents)
            output = local / name
            if xyz.exists():
                retained = local / "geometry.xyz"
                info["initial_geometry"]["output_path"] = str(retained)
                info["initial_geometry"]["output_refs"] = [str(retained)]
                info["initial_geometry"]["input_refs"] = [source] if source else []
        info["input_path"] = str(output)
        staged = stage_new_remote_files(
            arguments, executor, {name: output}, engine="gaussian", action="daily_gaussian_prepare"
        )
        info["remote_staging"] = staged
        info["readback_verified"] = staged["readback_verified"]
        if not staged["readback_verified"]:
            return staged, info
        result = daily_gaussian_submit(
            {
                **arguments,
                "input_file": name,
                "workdir": arguments["remote_workdir"],
                "dry_run": True,
            }
        )
        info["submission_preflight"] = result
        expected = staged["input_identity"][name]["sha256"]
        observed = (result.get("input_identity") or {}).get(name, {}).get("sha256")
        if result.get("can_submit") and observed != expected:
            return blocked("gaussian_staged_input_changed_before_preflight")
        result["scientific_warnings"] = [
            "initial_geometry_and_input_checks_do_not_qualify_scientific_result",
            *(info.get("initial_geometry", {}).get("warnings") or []),
        ]
        result["input_file"] = name
        if result.get("can_submit"):
            result["input_identity"] = staged["input_identity"]
            info["visualization_structures"] = [
                {
                    "role": "initial",
                    "format": "xyz",
                    "source_name": name,
                    "data": f"{geometry['atom_count']}\nInitial molecular geometry (angstrom)\n{geometry['coordinates'].strip()}\n",
                }
            ]
        return result, info
    except (ValueError, OSError) as exc:
        return blocked(str(exc))
