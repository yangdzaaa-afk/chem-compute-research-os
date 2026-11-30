"""Bound local and remote VASPKIT postprocessing while retaining its exact artifact contracts."""
from __future__ import annotations

import hashlib
import re
import tempfile
from pathlib import Path

from chem_compute_vasp.vaspkit_runtime import (
    LOCAL_VASPKIT_ANALYSIS_INPUTS,
    LOCAL_VASPKIT_ANALYSIS_MAX_BYTES,
    LOCAL_VASPKIT_ANALYSIS_OUTPUTS,
    LOCAL_VASPKIT_SPIN_OUTPUTS,
    LOCAL_VASPKIT_STRUCTURE_INPUTS,
    LOCAL_VASPKIT_STRUCTURE_OUTPUTS,
    LOCAL_VASPKIT_SUMMARY_TASKS,
    run_local_vaspkit,
)
from chem_mcp_shared import (
    JsonDict,
    remote_project_root_for_target,
    remote_read_path_blocker,
)
from mcp_operation_values import normalize_remote_target as normalize_remote_target
from mcp_operation_values import optional_string as optional_string
from mcp_operation_values import parse_float_values as parse_float_values
from mcp_project_context import (
    _project_facade_delegated_blocked as _project_facade_delegated_blocked,
)
from mcp_project_context import _project_facade_projection as _project_facade_projection
from mcp_project_context import (
    _project_facade_remote_lease_block as _project_facade_remote_lease_block,
)
from mcp_project_context import _project_facade_result_payload as _project_facade_result_payload
from mcp_vasp_collection import _project_facade_collect_vasp_read_only_outputs
from servers.authorization import assert_no_reparse_path


def _run_small_local_vaspkit_analysis(
    *,
    task_id: str,
    source: Path,
    destination: Path,
    args: list[str],
    timeout_seconds: int,
    expected_outputs: list[str],
    stdin_text: str | None = None,
    executable: str = "vaspkit",
) -> JsonDict:
    from output_identity import verified_output_snapshot
    from servers.vasp import _publish_vasp_compiled_inputs

    names = (
        LOCAL_VASPKIT_ANALYSIS_INPUTS.get(task_id)
        or LOCAL_VASPKIT_STRUCTURE_INPUTS.get(task_id)
    )
    output_contract = {
        **LOCAL_VASPKIT_ANALYSIS_OUTPUTS,
        **LOCAL_VASPKIT_STRUCTURE_OUTPUTS,
        **{task: () for task in LOCAL_VASPKIT_SUMMARY_TASKS},
    }
    if task_id in LOCAL_VASPKIT_SPIN_OUTPUTS:
        output_contract[task_id] = local_vaspkit_spin_output_names(task_id, source)
    required_outputs = output_contract.get(task_id)
    if names is None or required_outputs is None:
        return {
            "task_id": task_id,
            "status": "blocked",
            "blockers": ["vaspkit_local_task_not_registered"],
            "recommended_backend": "remote",
            "exit_code": None,
            "artifacts": [],
        }
    if not expected_outputs:
        expected_outputs = list(required_outputs)
    details: JsonDict = {
        "task_id": task_id,
        "workdir": str(source),
        "output_dir": str(destination),
        "required_inputs": list(names),
        "max_total_input_bytes": LOCAL_VASPKIT_ANALYSIS_MAX_BYTES,
        "input_identity": {},
        "artifacts": [],
        "files_written": False,
        "exit_code": None,
    }
    if not source.is_absolute() or not source.is_dir():
        return {**details, "status": "blocked", "blockers": ["vaspkit_local_source_dir_required"]}
    if tuple(expected_outputs) != tuple(required_outputs):
        return {
            **details,
            "status": "blocked",
            "blockers": ["vaspkit_local_task_output_contract_mismatch"],
            "required_outputs": list(required_outputs),
        }
    if any(arg.lower() == "-file" for arg in args) or any(
        Path(name).name != name or name in {*names, "", ".", ".."}
        for name in expected_outputs
    ):
        return {**details, "status": "blocked", "blockers": ["vaspkit_local_analysis_uses_named_files"]}
    try:
        with verified_output_snapshot(
            [source / name for name in names], max_total_bytes=LOCAL_VASPKIT_ANALYSIS_MAX_BYTES
        ) as snapshot:
            details["input_identity"] = snapshot.identity
            missing = [name for name in names if not snapshot.identity.get(name, {}).get("bytes")]
            if missing:
                return {
                    **details,
                    "status": "blocked",
                    "blockers": ["vaspkit_analysis_inputs_missing"],
                    "missing_inputs": missing,
                }
            execution = run_local_vaspkit(
                args=args,
                workdir=str(snapshot.directory.resolve()),
                expected_outputs=expected_outputs,
                timeout_seconds=timeout_seconds,
                stdin_text=stdin_text,
                executable=executable,
            )
            details.update(execution, workdir=str(source), scratch_dir=execution["workdir"])
            if execution["status"] != "completed":
                return details
            if task_id in LOCAL_VASPKIT_SUMMARY_TASKS:
                from vaspkit_remote import vaspkit_band_gap_summary

                summary = vaspkit_band_gap_summary(str(execution.get("stdout") or ""))
                if summary is None:
                    return {
                        **details,
                        **execution,
                        "status": "failed",
                        "blockers": ["vaspkit_band_gap_summary_not_parseable"],
                        "files_written": False,
                        "artifacts": [],
                    }
                details["analysis_summary"] = summary
            generated = {name: (snapshot.directory / name).read_bytes() for name in expected_outputs}
            validation_error = validate_local_vaspkit_artifacts(
                task_id=task_id,
                input_dir=snapshot.directory,
                generated=generated,
                input_identity=snapshot.identity,
            )
            if validation_error:
                return {
                    **details,
                    **execution,
                    "status": "failed",
                    "blockers": [validation_error],
                    "files_written": False,
                    "artifacts": [],
                }
        if generated:
            publication = _publish_vasp_compiled_inputs(destination, generated)
            details["files_written"] = bool(publication["written_files"])
            details["artifacts"] = [
                {
                    "name": name,
                    "path": str(destination / name),
                    "exists": True,
                    "size": len(data),
                    "sha256": hashlib.sha256(data).hexdigest(),
                    "reused": name in publication["reused_files"],
                }
                for name, data in generated.items()
            ]
        return details
    except FileExistsError:
        blocker = "vaspkit_analysis_output_exists"
    except ValueError as exc:
        blocker = str(exc) if str(exc).startswith("output_") else "vaspkit_analysis_failed"
    except OSError:
        blocker = "vaspkit_analysis_io_failed"
    return {
        **details,
        "status": "blocked",
        "blockers": [blocker],
        **({"recommended_backend": "remote"} if blocker == "output_bytes_budget_exceeded" else {}),
    }


def local_vaspkit_spin_output_names(task_id: str, workdir: Path) -> tuple[str, ...]:
    spin_contract = LOCAL_VASPKIT_SPIN_OUTPUTS.get(task_id)
    if not spin_contract:
        return ()
    ispin = "1"
    try:
        for line in (workdir / "INCAR").read_text(
            encoding="utf-8", errors="replace"
        ).splitlines():
            assignment = line.split("#", 1)[0].split("!", 1)[0]
            match = re.match(r"^\s*ISPIN\s*=\s*([12])(?:\s|$)", assignment, re.IGNORECASE)
            if match:
                ispin = match.group(1)
    except OSError:
        pass
    return spin_contract.get(ispin, spin_contract["1"])


def validate_local_vaspkit_artifacts(
    *, task_id: str, input_dir: Path, generated: dict[str, bytes], input_identity: JsonDict
) -> str | None:
    if any(not data or len(data) > LOCAL_VASPKIT_ANALYSIS_MAX_BYTES for data in generated.values()):
        return "vaspkit_local_output_empty_or_oversized"
    if task_id == "111":
        for name in ("TDOS.dat", "ITDOS.dat"):
            rows = [
                parse_float_values(line.decode("utf-8", errors="replace"))
                for line in generated.get(name, b"").splitlines()
            ]
            if not any(len(row) >= 2 for row in rows):
                return "vaspkit_dos_output_not_parseable"
        return None
    if task_id == "116":
        for name in local_vaspkit_spin_output_names(task_id, input_dir):
            rows = [
                parse_float_values(line.decode("utf-8", errors="replace"))
                for line in generated.get(name, b"").splitlines()
            ]
            if not any(len(row) >= 2 for row in rows):
                return "vaspkit_pdos_output_not_parseable"
        return None
    if task_id in {"211", "252"}:
        for name in ("BAND.dat", "REFORMATTED_BAND.dat"):
            rows = [
                parse_float_values(line.decode("utf-8", errors="replace"))
                for line in generated.get(name, b"").splitlines()
            ]
            if sum(len(row) >= 2 for row in rows) < 2:
                return "vaspkit_band_output_not_parseable"
        if b"K-Label" not in generated.get("KLABELS", b""):
            return "vaspkit_band_labels_not_parseable"
        if not any(
            len(parse_float_values(line.decode("utf-8", errors="replace"))) >= 2
            for line in generated.get("KLINES.dat", b"").splitlines()
        ):
            return "vaspkit_band_path_not_parseable"
        return None
    if task_id in {"608", "609"}:
        summary = generated.get("SYMMETRY", b"").decode("utf-8", errors="replace")
        if task_id == "609":
            total_atoms = re.search(r"(?im)^\s*Total Atoms:\s*(\d+)", summary)
            valid_output = "ATOM GROUP" in summary and "CELL" in summary
            return (
                None
                if valid_output and total_atoms and int(total_atoms.group(1)) > 0
                else "vaspkit_symmetry_output_not_parseable"
            )
        operation_count = re.search(
            r"(?im)^\s*Symmetry Operation:\s*(\d+)", summary
        )
        total_atoms = re.search(r"(?im)^\s*Total Atoms:\s*(\d+)", summary)
        return (
            None
            if operation_count
            and int(operation_count.group(1)) > 0
            and total_atoms
            and int(total_atoms.group(1)) > 0
            else "vaspkit_symmetry_output_not_parseable"
        )
    if task_id not in LOCAL_VASPKIT_STRUCTURE_INPUTS:
        return None
    output = next(iter(generated.values()))
    with tempfile.TemporaryDirectory(prefix="chem-vaspkit-output-parse-") as temporary:
        path = Path(temporary) / "POSCAR"
        path.write_bytes(output)
        try:
            from servers.structure import parse_poscar

            parsed = parse_poscar(path)
        except (ImportError, OSError, ValueError):
            return "vaspkit_structure_output_not_parseable"
    source_path = input_dir / "POSCAR"
    try:
        with tempfile.TemporaryDirectory(prefix="chem-vaspkit-input-parse-") as temporary:
            path = Path(temporary) / "POSCAR"
            path.write_bytes(source_path.read_bytes())
            source = parse_poscar(path)
    except (ImportError, OSError, ValueError):
        return "vaspkit_structure_source_not_parseable"
    source_counts = {symbol: count for symbol, count in zip(source["symbols"], source["counts"], strict=True)}
    output_counts = {symbol: count for symbol, count in zip(parsed["symbols"], parsed["counts"], strict=True)}
    if task_id in {"107", "920", "921", "922"} and source_counts != output_counts:
        return "vaspkit_structure_output_species_mismatch"
    if task_id == "602" and (
        set(source_counts) != set(output_counts)
        or any(output_counts[symbol] > source_counts[symbol] for symbol in source_counts)
    ):
        return "vaspkit_primitive_cell_species_mismatch"
    if task_id in {"107", "920", "921", "922", "602"} and not parsed["cartesian"]:
        return "vaspkit_structure_output_empty"
    return None


def _project_facade_vaspkit_analysis(arguments: JsonDict, *, project_root: Path, task_id: str, workdir: Path, backend: str, execute_requested: bool, delegate, checksum_tool, download, resolve_source) -> JsonDict:
    kind = optional_string(arguments.get("analysis_kind")) or "output"
    remote = backend in {"remote", "vasp", "vasp-slurm", "vasp_slurm"}
    projection = arguments.get("dos_projection", "total")
    code = {
        "dos": {"total": "111", "element_spd": "116"}.get(projection),
        "band": "252" if arguments.get("task_family") == "hybrid" else "211",
        "band_gap": "911",
    }.get(kind)
    blockers: list[str] = []
    execution: JsonDict = {}
    source = (
        optional_string(arguments.get("remote_workdir")) or ""
        if remote else str(Path(str(arguments.get("vasp_output_dir") or workdir)))
    )
    from project_layout import analysis_directory

    output_names = list(LOCAL_VASPKIT_ANALYSIS_OUTPUTS.get(code or "", ()))
    target = optional_string(arguments.get("target"))
    remote_root = optional_string(arguments.get("remote_root"))
    if remote and not remote_root:
        remote_root, root_error = remote_project_root_for_target(normalize_remote_target(target))
        if root_error:
            blockers.append(root_error)
    if not code or arguments.get("dos_elements"):
        blockers.append("vaspkit_project_analysis_selection_unsupported")
    elif backend != "local" and not remote:
        blockers.append("vaspkit_analysis_backend_unsupported")
    elif remote and (not source or not remote_root):
        blockers.append("vaspkit_remote_workdir_and_root_required")
    elif remote and arguments.get("vasp_output_dir"):
        blockers.append("vaspkit_remote_analysis_requires_remote_workdir")
    elif remote and remote_read_path_blocker(source, remote_root=remote_root):
        blockers.append("vaspkit_remote_workdir_outside_project")
    layout_arguments = {**arguments, **({"remote_root": remote_root} if remote_root else {})}
    destination = Path(str(arguments.get("local_dir") or analysis_directory(layout_arguments, persist=execute_requested and not blockers)))
    remote_destination = str(analysis_directory(layout_arguments, persist=execute_requested and not blockers, remote=True)) if remote and remote_root else None
    if not blockers and execute_requested:
        timeout = int(arguments.get("timeout_seconds") or 600)
        try:
            if remote:
                lease_block = _project_facade_remote_lease_block(
                    arguments, project_root=project_root, engine="vasp",
                    operation="analyze", remote_paths=[source, remote_destination] if remote_destination else [source],
                )
                if lease_block:
                    blockers.extend(lease_block["blockers"])
                else:
                    result = delegate(
                        server="vaspkit-vtst",
                        tool="vaspkit_run_task",
                        arguments={
                            "task_lines": [code], "backend": "remote",
                            "target": target or normalize_remote_target(None),
                            "workdir": source, "remote_root": remote_root,
                            **({"analysis_dir": remote_destination} if remote_destination else {}),
                            "verify_analysis": True, "timeout_seconds": timeout,
                        },
                    )
                    execution = _project_facade_result_payload(result)
                    if not execution:
                        blockers.append("remote_vaspkit_dispatch_failed")
            else:
                assert destination is not None
                assert_no_reparse_path(project_root, destination)
                execution = _run_small_local_vaspkit_analysis(
                    task_id=code, source=Path(source), destination=destination,
                    args=["-task", code], timeout_seconds=timeout, expected_outputs=[],
                )
        except (OSError, ValueError) as exc:
            blockers.append(getattr(exc, "code", f"vaspkit_analysis_{type(exc).__name__}"))
        if execution and execution.get("status") != "completed":
            blockers.extend(execution.get("blockers") or ["vaspkit_analysis_failed"])
        if remote and not blockers and execution.get("artifacts"):
            collection = _project_facade_collect_vasp_read_only_outputs(
                arguments=arguments, project_root=project_root, local_dir=destination,
                remote_workdir=str(execution["output_dir"]),
                expected_artifacts=[item["name"] for item in execution["artifacts"]],
            checksum_tool=checksum_tool, download=download, resolve_source=resolve_source)
            if _project_facade_delegated_blocked(collection):
                blockers.extend(_project_facade_result_payload(collection).get("blockers") or ["analysis_collection_failed"])
            execution["local_analysis_dir"] = str(destination)
    performed = bool(
        execution.get("exit_code") is not None or execution.get("failure_class") == "timeout"
        or execution.get("execution_performed")
    )
    artifacts = {
        item["name"]: {**item, "bytes": item["size"]}
        for item in execution.get("artifacts", []) if execution.get("status") == "completed"
    }
    return _project_facade_projection(
        action="analyze",
        project_root=project_root,
        task_id=task_id,
        engine="vasp",
        workdir=workdir,
        backend=backend,
        delegated={
            "status": "blocked" if blockers else "ok" if execute_requested else "planned",
            "blockers": blockers,
            "execution_performed": performed,
        },
        execution_allowed=not blockers,
        execute_requested=execute_requested,
        extra={
            "source_mode": (
                ("real.remote" if remote else "real.local") if performed
                else "mcp.handler" if execute_requested else "preview"
            ),
            "files_written": bool(execution.get("files_written")),
            "output_identity": {name: {"sha256": item["sha256"], "bytes": item["bytes"], "path": item["path"]}
                                for name, item in artifacts.items()},
            "output_origin": "derived_analysis" if artifacts else None,
            "analysis_input_identity": execution.get("input_identity", {}),
            "parser_contract": {"parser": "vaspkit", "version": execution.get("version"), "task_code": code}
            if execution.get("status") == "completed" else None,
            "parser_parameters": {"analysis_kind": kind, "dos_projection": projection, "task_code": code},
            "analysis_result": {
                "analysis_kind": kind,
                "parser": "vaspkit",
                "task_code": code,
                "source_dir": source,
                "execution_location": "remote_target" if remote else "local_process",
                "required_inputs": list(LOCAL_VASPKIT_ANALYSIS_INPUTS.get(code or "", ())),
                "max_total_input_bytes": None if remote else LOCAL_VASPKIT_ANALYSIS_MAX_BYTES,
                "planned_outputs": [str(destination / name) for name in output_names] if destination else output_names,
                "artifacts": artifacts,
                "summary": execution.get("analysis_summary"),
                "execution": execution or None,
            },
        },
    )
