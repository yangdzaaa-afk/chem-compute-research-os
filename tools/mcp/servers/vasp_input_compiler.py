"""VASP input compilation and verified VASPKIT input preparation."""

from __future__ import annotations

import errno
import hashlib
import importlib.util
import math
import re
import shutil
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory

from chem_compute_core.file_output import publish_new_bytes, write_new_bytes
from chem_compute_vasp.daily_inputs import normalize_task_family as normalize_task_family
from chem_compute_vasp.daily_inputs import (
    parse_potcar_metadata_bytes as parse_potcar_metadata_bytes,
)
from chem_compute_vasp.daily_science import incar_values
from chem_compute_vasp.incar_annotations import (
    TEACHER_INCAR_TEMPLATE_VERSION,
    missing_task_parameter_reasons,
    render_annotated_incar,
)
from chem_compute_vasp.incar_catalog import DEFAULT_VASP_VERSION, TAG_CATALOG_SOURCE
from chem_compute_vasp.text_output import parse_poscar_summary_text
from chem_compute_vasp.vaspkit_runtime import (
    LOCAL_VASPKIT_FIXED_STRUCTURE,
    local_vaspkit_pbe_library,
    run_local_vaspkit,
)
from chem_mcp_shared import (
    JsonDict,
    local_command_path,
    optional_string,
)

from servers.authorization import AuthorizationTicketRootPolicyError, assert_no_reparse_path
from servers.vasp_incar_profiles import (
    DEFAULT_BAND_LINE_PATH,
    INCAR_PROFILE_DEFAULTS,
    VASP_TASK_FAMILY_MATRIX,
)


def _run_vaspkit_input_tasks(
    tasks: dict[str, tuple[list[str], list[str]]], inputs: dict[str, bytes]
) -> tuple[dict[str, bytes], JsonDict]:
    """Run only the selected input tasks in scratch and take their exact output bytes."""
    generated: dict[str, bytes] = {}
    executions: JsonDict = {}
    with TemporaryDirectory(prefix="chem-vaspkit-inputs-") as temporary:
        root = Path(temporary).resolve()
        for name, (cli, menu) in tasks.items():
            scratch = root / name
            scratch.mkdir()
            (scratch / "POSCAR").write_bytes(inputs["POSCAR"])
            if name != "POTCAR":
                potcar = generated.get("POTCAR", inputs.get("POTCAR"))
                if potcar is not None:
                    (scratch / "POTCAR").write_bytes(potcar)
            path = scratch / name
            execution = run_local_vaspkit(
                args=cli,
                workdir=str(scratch),
                stdin_text="\n".join(menu) + "\n" if menu else None,
                timeout_seconds=60,
                expected_outputs=[name],
            )
            execution["stdin_lines"] = menu
            executions[name] = execution
            if (
                execution["status"] != "completed"
                or not path.is_file()
                or path.is_symlink()
                or not path.stat().st_size
            ):
                break
            raw = path.read_bytes()
            generated[name] = raw
            execution["output_sha256"] = hashlib.sha256(raw).hexdigest()
    return generated, executions


def _vaspkit_grid_mesh(raw: bytes, scheme: str) -> list[int]:
    try:
        _, count, centering, divisions, shift, *_ = raw.decode("utf-8").splitlines()
        mesh = [int(value) for value in divisions.split()]
        offsets = [float(value) for value in shift.split()]
    except ValueError:
        return []
    if (
        count.strip() != "0"
        or not centering.strip().lower().startswith(scheme[0].lower())
        or offsets != [0.0, 0.0, 0.0]
    ):
        return []
    return mesh if len(mesh) == 3 and all(n > 0 for n in mesh) else []


def verify_kpoints_expectation(content: str, expected: JsonDict, *, provider: str) -> JsonDict:
    """Compare generated mesh, centering and shift, independently of process exit status."""
    from pymatgen.io.vasp.inputs import Kpoints

    mesh = expected.get("mesh") if isinstance(expected, dict) else None
    shift = expected.get("shift", [0, 0, 0]) if isinstance(expected, dict) else None
    center = str(expected.get("centering", "Gamma")).lower() if isinstance(expected, dict) else ""
    centers = {
        "gamma": "Gamma",
        "g": "Gamma",
        "monkhorst-pack": "Monkhorst",
        "monkhorst": "Monkhorst",
        "mp": "Monkhorst",
    }
    if (
        not isinstance(mesh, list)
        or len(mesh) != 3
        or any(type(value) is not int or value <= 0 for value in mesh)
        or center not in centers
        or not isinstance(shift, list)
        or len(shift) != 3
        or any(type(value) not in {int, float} or not math.isfinite(value) for value in shift)
    ):
        raise ValueError("expected_kpoints_invalid")
    actual = None
    try:
        parsed = Kpoints.from_str(content)
        actual = {
            "mesh": list(parsed.kpts[0]),
            "centering": parsed.style.name,
            "shift": list(parsed.kpts_shift),
        }
        matches = parsed.num_kpts == 0 and actual == {
            "mesh": mesh,
            "centering": centers[center],
            "shift": shift,
        }
    except (ValueError, IndexError, TypeError):
        matches = False
    return {
        "status": "ok" if matches else "failed",
        "provider": provider,
        "expected": {"mesh": mesh, "centering": centers[center], "shift": shift},
        "actual": actual,
        "blockers": [] if matches else ["kpoints_expectation_mismatch"],
    }


def _annotate_vaspkit_incar(
    raw: bytes,
    *,
    task_family: str,
    parameter_reasons: JsonDict | None,
    vasp_version: str | None,
) -> str | None:
    """Add comments to simple native assignments while retaining their spelling."""
    try:
        original_lines = raw.decode("utf-8").splitlines()
    except UnicodeDecodeError:
        return None
    settings = {}
    assignment_lines = {}
    assignment = re.compile(
        r"""\s*([A-Za-z][A-Za-z0-9_]*)\s*=\s*([^;#!"'\\=()]+?)"""
        r"(?:[ \t]+\([^;=()\n]*\))?\s*"
    )
    for index, line in enumerate(original_lines):
        setting = re.split(r"[#!]", line, maxsplit=1)[0]
        if not setting.strip() or re.fullmatch(r"[A-Za-z][A-Za-z0-9 _/-]*", setting.strip()):
            continue
        match = assignment.fullmatch(setting)
        if match is None or not match[2].strip():
            return None
        tag = match[1].upper()
        if tag in settings:
            return None
        settings[tag] = match[2].strip()
        assignment_lines[tag] = index
    if not settings:
        return None

    rendered = render_annotated_incar(
        settings,
        task_family=task_family,
        parameter_reasons=parameter_reasons,
        source="vaspkit",
        vasp_version=vasp_version,
    )
    kept_assignments: set[str] = set()
    lines = []
    for line in rendered.splitlines():
        setting, marker, annotation = line.partition("#")
        if not setting.strip():
            lines.append(line)
            continue
        tag = setting.partition("=")[0].strip()
        if not marker or tag not in assignment_lines:
            return None
        kept_assignments.add(tag)
        original = original_lines[assignment_lines[tag]].rstrip()
        separator = " | " if "#" in original or "!" in original else "  # "
        lines.append(original + separator + annotation.strip())
    if kept_assignments != settings.keys():
        return None
    return "\n".join(lines) + "\n"


class _InputCompilationBlocked(ValueError):
    """Carry the existing blocked response across one compiler phase."""

    def __init__(self, result: JsonDict) -> None:
        super().__init__(str(result.get("blockers", [])))
        self.result = result


def _plan_input_providers(arguments, matrix, workdir, family):
    from servers.vasp_input_checks import vasp_kpoints_plan

    kpoints_strategy = optional_string(arguments.get("kpoints_strategy")) or str(
        matrix["kpoints_strategy"]
    )
    strategy_id = kpoints_strategy.strip().lower().replace("_", "-")
    gamma_strategies = {"gamma", "gamma-only"}
    mp_strategies = {"monkhorst", "monkhorst-pack", "mp"}
    kspacing = arguments.get("vaspkit_kspacing")
    incar_template = optional_string(arguments.get("vaspkit_incar_template"))
    use_teacher_template = not incar_template
    incar_template_metadata = (
        {"incar_template_version": TEACHER_INCAR_TEMPLATE_VERSION} if use_teacher_template else {}
    )
    prefer_vaspkit = arguments.get("prefer_vaspkit") is True
    vaspkit_found = False
    if prefer_vaspkit or kspacing is not None or incar_template:
        try:
            vaspkit_found = shutil.which(local_command_path("vaspkit")) is not None
        except ValueError:
            raise _InputCompilationBlocked(
                {"status": "BLOCK", "blockers": ["configured_vaspkit_not_found"]}
            ) from None
    if (
        kspacing is None
        and prefer_vaspkit
        and vaspkit_found
        and strategy_id in gamma_strategies
        and "kpoints" not in arguments
    ):
        # Preserve the default Gamma-only mesh. VASPKIT documents 0 as one point.
        kspacing = 0
    native_tasks: dict[str, tuple[list[str], list[str]]] = {}
    if kspacing is not None:
        if (
            isinstance(kspacing, bool)
            or not isinstance(kspacing, (float, int))
            or not math.isfinite(kspacing)
            or kspacing < 0
            or strategy_id not in gamma_strategies | mp_strategies
            or (strategy_id == "gamma-only" and kspacing != 0)
            or "kpoints" in arguments
        ):
            raise _InputCompilationBlocked(
                {"status": "BLOCK", "blockers": ["vaspkit_kspacing_or_strategy_invalid"]}
            ) from None
        scheme = "Gamma" if strategy_id in gamma_strategies else "Monkhorst-Pack"
        native_tasks["KPOINTS"] = ([], ["102", "2" if scheme == "Gamma" else "1", str(kspacing)])
        kpoints_plan = {
            "status": "planned",
            "provider": "vaspkit",
            "strategy": strategy_id,
            "mode": scheme,
            "kspacing": kspacing,
            "kspacing_unit": "2pi/angstrom",
            "mesh": None,
            "content": None,
        }
    else:
        kpoints_plan = vasp_kpoints_plan(
            {
                "strategy": kpoints_strategy,
                "mesh": arguments.get("kpoints", matrix.get("default_kpoints") or [1, 1, 1]),
                "line_path": arguments.get("line_path", DEFAULT_BAND_LINE_PATH),
                "points_per_segment": arguments.get("points_per_segment", 20),
            }
        )
        if kpoints_plan["status"] != "ok":
            raise _InputCompilationBlocked(
                {
                    "status": "BLOCK",
                    "workdir": str(workdir),
                    "task_family": family,
                    "blockers": list(kpoints_plan.get("blockers") or ["invalid_kpoints"]),
                    "kpoints_plan": kpoints_plan,
                    "files": {},
                    "files_written": False,
                    "can_promote_to_success": False,
                }
            ) from None
        kpoints_plan["provider"] = "builtin"
        if arguments.get("expected_kpoints") is not None:
            verification = verify_kpoints_expectation(
                kpoints_plan["content"], arguments["expected_kpoints"], provider="builtin"
            )
            kpoints_plan["verification"] = verification
            if verification["status"] != "ok":
                raise _InputCompilationBlocked(
                    {
                        "status": "BLOCK",
                        "blockers": verification["blockers"],
                        "kpoints_plan": kpoints_plan,
                        "files_written": False,
                    }
                ) from None
    if incar_template:
        if not re.fullmatch(r"[A-Z]{2,24}", incar_template) or arguments.get("incar_overrides"):
            raise _InputCompilationBlocked(
                {"status": "BLOCK", "blockers": ["vaspkit_incar_template_or_overrides_invalid"]}
            ) from None
        native_tasks["INCAR"] = (["-task", "101", "-inp", incar_template], [])
    if native_tasks and not vaspkit_found:
        raise _InputCompilationBlocked(
            {"status": "BLOCK", "blockers": ["local_vaspkit_not_found"]}
        ) from None
    return (
        kpoints_plan,
        native_tasks,
        kspacing,
        incar_template,
        use_teacher_template,
        incar_template_metadata,
        prefer_vaspkit,
        vaspkit_found,
    )


def _read_input_sources(
    arguments,
    workdir,
    family,
    planned,
    inline_poscar,
    defer_potcar,
    potcar_root_value,
    native_potcar,
    native_tasks,
):
    copied_files = []
    if inline_poscar is not None:
        if not isinstance(inline_poscar, str) or len(inline_poscar.encode("utf-8")) > 8_000_000:
            raise _InputCompilationBlocked(
                {
                    "status": "BLOCK",
                    "workdir": str(workdir),
                    "task_family": family,
                    "blockers": ["inline_poscar_content_invalid"],
                    "files": {},
                    "files_written": False,
                    "can_promote_to_success": False,
                }
            ) from None
        if arguments.get("poscar_path"):
            raise _InputCompilationBlocked(
                {
                    "status": "BLOCK",
                    "workdir": str(workdir),
                    "task_family": family,
                    "blockers": ["inline_poscar_source_conflict"],
                    "files": {},
                    "files_written": False,
                    "can_promote_to_success": False,
                }
            ) from None
        if not (
            defer_potcar
            or potcar_root_value
            or native_potcar
            or native_tasks
            or arguments.get("write")
        ):
            raise _InputCompilationBlocked(
                {
                    "status": "BLOCK",
                    "workdir": str(workdir),
                    "task_family": family,
                    "blockers": ["inline_poscar_preview_requires_deferred_potcar"],
                    "files": {},
                    "files_written": False,
                    "can_promote_to_success": False,
                }
            ) from None
        poscar_text = inline_poscar.replace("\r\n", "\n").replace("\r", "\n")
        if not poscar_text.endswith("\n"):
            poscar_text += "\n"
        summary = parse_poscar_summary_text(poscar_text)
        if (
            summary is None
            or not summary.get("symbols")
            or not summary.get("counts")
            or any(type(count) is not int or count < 1 for count in summary["counts"])
            or summary["atom_count"] < 1
        ):
            raise _InputCompilationBlocked(
                {
                    "status": "BLOCK",
                    "workdir": str(workdir),
                    "task_family": family,
                    "blockers": ["inline_poscar_unparseable"],
                    "files": {},
                    "files_written": False,
                    "can_promote_to_success": False,
                }
            ) from None
        planned["POSCAR"] = poscar_text.encode("utf-8")
    for field, name in (("poscar_path", "POSCAR"), ("potcar_path", "POTCAR")):
        if name == "POSCAR" and inline_poscar is not None:
            continue
        if name == "POTCAR" and (defer_potcar or potcar_root_value or native_potcar):
            continue
        source_path = Path(str(arguments.get(field) or workdir / name)).absolute()
        try:
            assert_no_reparse_path(Path(source_path.anchor), source_path)
        except AuthorizationTicketRootPolicyError as exc:
            raise _InputCompilationBlocked(
                {
                    "status": "BLOCK",
                    "workdir": str(workdir),
                    "task_family": family,
                    "blockers": [exc.code],
                    "files": {},
                    "files_written": False,
                    "can_promote_to_success": False,
                }
            ) from None
        if arguments.get(field) and not source_path.exists():
            raise FileNotFoundError(f"VASP input source missing: {source_path}")
        if source_path.exists():
            if not source_path.is_file():
                raise _InputCompilationBlocked(
                    {
                        "status": "BLOCK",
                        "workdir": str(workdir),
                        "task_family": family,
                        "blockers": [f"{name.lower()}_source_not_regular_file"],
                        "files": {},
                        "files_written": False,
                        "can_promote_to_success": False,
                    }
                ) from None
            planned[name] = source_path.read_bytes()
            copied_files.append(name)
    return copied_files


def _apply_compilation_constraints(arguments, planned, poscar_path, write):
    selective_policy_summary = None
    if arguments.get("selective_dynamics_policy") is not None:
        try:
            constrained_poscar, selective_policy_summary = (
                apply_selective_dynamics_policy_to_poscar(
                    planned.get("POSCAR"),
                    arguments["selective_dynamics_policy"],
                    execute_vaspkit=write,
                    working_directory=(
                        str(poscar_path.parent)
                        if write
                        and poscar_path.name == "POSCAR"
                        and poscar_path.is_file()
                        and poscar_path.read_bytes() == planned.get("POSCAR")
                        else None
                    ),
                )
            )
        except (OSError, TypeError, ValueError) as exc:
            raise _InputCompilationBlocked(
                {
                    "status": "BLOCK",
                    "blockers": [str(exc) or "selective_dynamics_policy_invalid"],
                    "files_written": False,
                    **(
                        {"vaspkit_executions": {"POSCAR_constraint_402": exc.execution}}
                        if isinstance(exc, VaspkitConstraintExecutionError)
                        else {}
                    ),
                }
            ) from None
        planned["POSCAR"] = constrained_poscar
    return selective_policy_summary


def _generate_native_inputs(
    arguments,
    planned,
    files,
    native_tasks,
    native_potcar,
    write,
    kpoints_plan,
    kspacing,
    family,
    parameter_reasons,
    vasp_version,
    incar_annotations,
):
    from servers.vasp_input_checks import normalize_potential_family, normalize_potential_mapping

    vaspkit_executions: JsonDict = {}
    if native_tasks or native_potcar:
        structure = parse_poscar_summary_text(planned.get("POSCAR", b"").decode("utf-8", "replace"))
        if not structure:
            raise _InputCompilationBlocked(
                {"status": "BLOCK", "blockers": ["vaspkit_poscar_required"]}
            ) from None
        if native_potcar:
            symbols = structure["symbols"]
            declared = arguments.get("potential_mapping")
            mapping = (
                normalize_potential_mapping(declared)
                if declared is not None
                else {symbol: symbol for symbol in symbols}
            )
            if (
                not mapping
                or set(mapping) != set(symbols)
                or any(
                    not re.fullmatch(r"[A-Za-z][A-Za-z0-9_.]*", name) for name in mapping.values()
                )
            ):
                raise _InputCompilationBlocked(
                    {"status": "BLOCK", "blockers": ["vaspkit_potential_mapping_invalid"]}
                ) from None
            native_tasks = {
                "POTCAR": ([], ["104", *(mapping[symbol] for symbol in symbols)]),
                **native_tasks,
            }
        if write:
            generated, vaspkit_executions = _run_vaspkit_input_tasks(native_tasks, planned)
            if generated.keys() != native_tasks.keys():
                raise _InputCompilationBlocked(
                    {
                        "status": "BLOCK",
                        "blockers": ["vaspkit_input_generation_failed"],
                        "vaspkit_executions": vaspkit_executions,
                        "files_written": False,
                    }
                ) from None
            if native_potcar:
                metadata = parse_potcar_metadata_bytes(generated["POTCAR"])
                expected = [{"element": symbol, "potential": mapping[symbol]} for symbol in symbols]
                if (
                    metadata["symbols"] != symbols
                    or metadata["dataset_end_count"] != len(symbols)
                    or normalize_potential_family(metadata["potential_family"]) != "PBE"
                    or metadata["potential_mapping"] != expected
                ):
                    raise _InputCompilationBlocked(
                        {
                            "status": "BLOCK",
                            "blockers": ["vaspkit_potcar_verification_failed"],
                            "vaspkit_executions": vaspkit_executions,
                            "files_written": False,
                        }
                    ) from None
            if "KPOINTS" in generated:
                mesh = _vaspkit_grid_mesh(generated["KPOINTS"], kpoints_plan["mode"])
                if not mesh or (kspacing == 0 and mesh != [1, 1, 1]):
                    raise _InputCompilationBlocked(
                        {
                            "status": "BLOCK",
                            "blockers": ["vaspkit_kpoints_verification_failed"],
                            "vaspkit_executions": vaspkit_executions,
                            "files_written": False,
                        }
                    ) from None
                files["KPOINTS"] = generated["KPOINTS"].decode("utf-8")
                kpoints_plan.update(status="ok", mesh=mesh, content=files["KPOINTS"])
                if arguments.get("expected_kpoints") is not None:
                    verification = verify_kpoints_expectation(
                        files["KPOINTS"], arguments["expected_kpoints"], provider="vaspkit"
                    )
                    kpoints_plan["verification"] = verification
                    if verification["status"] != "ok":
                        raise _InputCompilationBlocked(
                            {
                                "status": "BLOCK",
                                "blockers": verification["blockers"],
                                "kpoints_plan": kpoints_plan,
                                "files_written": False,
                            }
                        ) from None
            if "INCAR" in generated:
                annotated = _annotate_vaspkit_incar(
                    generated["INCAR"],
                    task_family=family,
                    parameter_reasons=parameter_reasons,
                    vasp_version=vasp_version,
                )
                if annotated is not None:
                    generated["INCAR"] = annotated.encode("utf-8")
                    incar_annotations = "rendered"
                else:
                    incar_annotations = "native_syntax_preserved"
                files["INCAR"] = generated["INCAR"].decode("utf-8", "replace")
            planned.update(generated)
    return native_tasks, incar_annotations, vaspkit_executions


def _readback_compiled_inputs(
    arguments,
    workdir,
    defer_potcar,
    write,
    poscar_path,
    potcar_path,
    potential_family,
    native_potcar,
    potcar_assembly,
    copied_files,
    planned,
    native_tasks,
    family,
):
    from servers.vasp_input_checks import vasp_potcar_verify_order, vasp_validate_input_set
    from servers.vasp_input_contracts import build_vasp_input_bundle_submit_handoff

    input_summary = (
        vasp_validate_input_set({"workdir": str(workdir)})
        if workdir.exists() and not defer_potcar
        else None
    )
    # Once written, the destination bytes are the input authority for this check.
    checked_poscar = workdir / "POSCAR" if write else poscar_path
    checked_potcar = workdir / "POTCAR" if write else potcar_path
    potcar_summary = (
        vasp_potcar_verify_order(
            {
                "poscar_path": str(checked_poscar),
                "potcar_path": str(checked_potcar),
                "potential_family": potential_family,
                "potential_mapping": arguments.get("potential_mapping"),
                "require_complete": native_potcar or potcar_assembly is not None,
            }
        )
        if checked_poscar.exists()
        and checked_potcar.exists()
        and not defer_potcar
        and (write or ("POSCAR" in copied_files and "POTCAR" in copied_files))
        else None
    )
    planned_input_bytes = {name: raw for name, raw in planned.items() if name != "runbook.md"}
    submit_handoff = None
    if not defer_potcar and (write or (not native_tasks and potcar_assembly is None)):
        submit_handoff = build_vasp_input_bundle_submit_handoff(
            workdir=workdir,
            family=family,
            input_summary=input_summary,
            potcar_summary=potcar_summary,
            planned_input_bytes=planned_input_bytes,
            poscar_path=checked_poscar,
            potcar_path=checked_potcar,
            potential_family=potential_family,
            potential_mapping=arguments.get("potential_mapping"),
        )
    return input_summary, potcar_summary, submit_handoff


def _validate_and_publish_inputs(
    arguments,
    workdir_path,
    workdir,
    planned,
    files,
    write,
    family,
    incar_annotations,
    incar_template_metadata,
    incar_annotation_warnings,
    missing_incar_parameter_reasons,
):
    if write:
        try:
            assert_no_reparse_path(Path(workdir_path.anchor), workdir_path)
            # Report an existing destination conflict before semantic write gates. This
            # keeps retries fail-closed and preserves the path-boundary contract even
            # when the planned INCAR still needs parameter reasons.
            if workdir.exists() and workdir.is_dir():
                for name, raw in planned.items():
                    _vasp_compiled_input_exists(workdir / name, raw)
        except FileExistsError:
            raise _InputCompilationBlocked(
                {
                    "status": "BLOCK",
                    "blockers": ["local_output_exists"],
                    "message": "输入文件内容冲突, 已有文件已保留。请使用新目录或原请求重试。",
                }
            ) from None
        except AuthorizationTicketRootPolicyError as exc:
            raise _InputCompilationBlocked({"status": "BLOCK", "blockers": [exc.code]}) from None
    if (
        write
        and arguments.get("require_task_reasons") is True
        and (missing_incar_parameter_reasons or incar_annotations == "native_syntax_preserved")
    ):
        raise _InputCompilationBlocked(
            {
                "status": "BLOCK",
                "blockers": [
                    "incar_annotation_syntax_unsupported"
                    if incar_annotations == "native_syntax_preserved"
                    else "missing_incar_parameter_reasons",
                ],
                "workdir": str(workdir),
                "task_family": family,
                "files": {
                    "INCAR": {
                        "path": str(workdir / "INCAR"),
                        "content": files["INCAR"],
                        "written": False,
                    }
                },
                "files_written": False,
                "incar_annotations": incar_annotations,
                **incar_template_metadata,
                "incar_annotation_warnings": incar_annotation_warnings,
                "missing_incar_parameter_reasons": missing_incar_parameter_reasons,
            }
        ) from None
    publication = None
    if write:
        try:
            assert_no_reparse_path(Path(workdir_path.anchor), workdir_path)
            publication = _publish_vasp_compiled_inputs(workdir, planned)
        except FileExistsError:
            raise _InputCompilationBlocked(
                {
                    "status": "BLOCK",
                    "blockers": ["local_output_exists"],
                    "message": "输入文件内容冲突, 已有文件已保留。请使用新目录或原请求重试。",
                }
            ) from None
        except AuthorizationTicketRootPolicyError as exc:
            raise _InputCompilationBlocked({"status": "BLOCK", "blockers": [exc.code]}) from None
    return publication


def _compile_input_bundle(arguments: JsonDict) -> JsonDict:
    # Keep the lexical path until link checks; resolve() would hide aliases.
    from servers.vasp_incar_profiles import normalize_profile
    from servers.vasp_input_checks import (
        normalize_potential_family,
    )
    from servers.vasp_potcar import _assemble_local_potcar

    workdir_path = Path(str(arguments["workdir"])).absolute()
    workdir = workdir_path.resolve()
    family = normalize_task_family(str(arguments["task_family"]))
    if family not in VASP_TASK_FAMILY_MATRIX:
        raise ValueError(f"unsupported VASP task family: {family}")
    profile = normalize_profile(family)
    matrix = VASP_TASK_FAMILY_MATRIX[family]
    defaults = dict(INCAR_PROFILE_DEFAULTS.get(profile, {}))
    overrides = {
        str(key).upper(): str(value)
        for key, value in (arguments.get("incar_overrides") or {}).items()
    }
    defaults.update(overrides)
    parameter_reasons = arguments.get("parameter_reasons")
    vasp_version = optional_string(arguments.get("vasp_version"))
    (
        kpoints_plan,
        native_tasks,
        kspacing,
        incar_template,
        use_teacher_template,
        incar_template_metadata,
        prefer_vaspkit,
        vaspkit_found,
    ) = _plan_input_providers(arguments, matrix, workdir, family)
    poscar_path = Path(str(arguments.get("poscar_path") or workdir / "POSCAR")).resolve()
    potcar_path = Path(str(arguments.get("potcar_path") or workdir / "POTCAR")).resolve()
    potcar_root_value = optional_string(arguments.get("potcar_root"))
    potential_family = optional_string(arguments.get("potential_family"))
    defer_potcar = arguments.get("defer_potcar") is True
    if potcar_root_value and (defer_potcar or arguments.get("potcar_path")):
        return {
            "status": "BLOCK",
            "blockers": ["potcar_source_conflict"],
            "files_written": False,
        }
    native_potcar = False
    if (
        prefer_vaspkit
        and not defer_potcar
        and not potcar_root_value
        and not arguments.get("potcar_path")
        and not potcar_path.exists()
    ):
        library = local_vaspkit_pbe_library()
        family_name = normalize_potential_family(potential_family)
        if library["available"] and (
            family_name == "PBE" or (family_name is None and library["selected"])
        ):
            potential_family = potential_family or "PBE"
            if not vaspkit_found:
                return {"status": "BLOCK", "blockers": ["local_vaspkit_not_found"]}
            native_potcar = True
    inline_poscar = arguments.get("poscar_content")
    runbook_text = (
        "\n".join(
            [
                f"method_profile: {profile}",
                f"task_family: {family}",
                "acceptance_tool: vasp_acceptance_by_family",
                "postprocess_route_tool: vasp_postprocess_route",
            ]
        )
        + "\n"
    )
    files = {
        "INCAR": (
            None
            if incar_template
            else render_annotated_incar(
                defaults,
                task_family=family,
                parameter_reasons=parameter_reasons,
                source="template",
                parameter_sources={key: "explicit" for key in overrides},
                vasp_version=vasp_version,
                use_teacher_template=use_teacher_template,
            )
        ),
        "KPOINTS": kpoints_plan["content"],
        "runbook.md": runbook_text,
    }
    incar_annotations = "planned" if incar_template else "rendered"
    planned = {}
    for name, content in files.items():
        if content is None:
            continue
        normalized = content.replace("\r\n", "\n").replace("\r", "\n")
        if not normalized.endswith("\n"):
            normalized += "\n"
        planned[name] = normalized.encode("utf-8")
    copied_files = _read_input_sources(
        arguments,
        workdir,
        family,
        planned,
        inline_poscar,
        defer_potcar,
        potcar_root_value,
        native_potcar,
        native_tasks,
    )
    potcar_assembly = None
    if potcar_root_value:
        structure = parse_poscar_summary_text(planned.get("POSCAR", b"").decode("utf-8", "replace"))
        combined, potcar_assembly = _assemble_local_potcar(
            symbols=(structure or {}).get("symbols") or [],
            potcar_root=Path(potcar_root_value).expanduser().resolve(),
            potential_family=potential_family,
            potential_mapping=arguments.get("potential_mapping"),
        )
        if combined is None:
            return {
                "status": "BLOCK",
                "blockers": potcar_assembly["blockers"],
                "potcar_assembly": potcar_assembly,
                "files_written": False,
            }
        planned["POTCAR"] = combined
    write = bool(arguments.get("write"))
    selective_policy_summary = _apply_compilation_constraints(
        arguments, planned, poscar_path, write
    )
    native_tasks, incar_annotations, vaspkit_executions = _generate_native_inputs(
        arguments,
        planned,
        files,
        native_tasks,
        native_potcar,
        write,
        kpoints_plan,
        kspacing,
        family,
        parameter_reasons,
        vasp_version,
        incar_annotations,
    )
    incar_annotation_warnings = []
    if vasp_version and vasp_version != DEFAULT_VASP_VERSION:
        incar_annotation_warnings.append(
            f"目标 VASP {vasp_version}; 注释目录参考 {DEFAULT_VASP_VERSION}, 版本兼容性未核验。"
        )
    missing_incar_parameter_reasons: list[str] = []
    if incar_annotations == "native_syntax_preserved":
        incar_annotation_warnings.append(
            "原 VASPKIT INCAR 使用无法安全追加说明的语法。已保留原字节。"
        )
    elif files["INCAR"] is not None:
        missing_incar_parameter_reasons = list(
            missing_task_parameter_reasons(incar_values(files["INCAR"]), parameter_reasons)
        )
    if missing_incar_parameter_reasons:
        incar_annotation_warnings.append(
            "有活跃 INCAR 设置缺少本任务的选值依据。可通过 parameter_reasons 补充。"
        )
    publication = _validate_and_publish_inputs(
        arguments,
        workdir_path,
        workdir,
        planned,
        files,
        write,
        family,
        incar_annotations,
        incar_template_metadata,
        incar_annotation_warnings,
        missing_incar_parameter_reasons,
    )
    input_summary, potcar_summary, submit_handoff = _readback_compiled_inputs(
        arguments,
        workdir,
        defer_potcar,
        write,
        poscar_path,
        potcar_path,
        potential_family,
        native_potcar,
        potcar_assembly,
        copied_files,
        planned,
        native_tasks,
        family,
    )
    return {
        "status": ("partial" if write else "preview")
        if defer_potcar
        else ("compiled" if write else "preview"),
        "workdir": str(workdir),
        "task_family": family,
        "profile": profile,
        "required_inputs": matrix["required_inputs"],
        "expected_outputs": matrix["expected_outputs"],
        "files": {
            name: {
                "path": str(workdir / name),
                "would_write": not write,
                "written": write and name in publication["written_files"],
                **({"reused": name in publication["reused_files"]} if write else {}),
                "content": content,
            }
            for name, content in files.items()
        },
        "copied_files": copied_files,
        "source_files": {
            "POSCAR": None if inline_poscar is not None else str(poscar_path),
            "POTCAR": None
            if defer_potcar or potcar_root_value or native_potcar
            else str(potcar_path),
        },
        "deferred_inputs": ["POTCAR"] if defer_potcar else [],
        "local_potcar_read": False if defer_potcar else None,
        "kpoints_plan": kpoints_plan,
        **(
            {"selective_dynamics_policy": selective_policy_summary}
            if selective_policy_summary is not None
            else {}
        ),
        "incar_annotations": incar_annotations,
        **incar_template_metadata,
        "incar_annotation_warnings": incar_annotation_warnings,
        "target_vasp_version": vasp_version,
        "annotation_catalog_version": DEFAULT_VASP_VERSION,
        "annotation_catalog_source": TAG_CATALOG_SOURCE,
        "missing_incar_parameter_reasons": missing_incar_parameter_reasons,
        "input_providers": {
            "POSCAR": "provided" if "POSCAR" in planned else "missing",
            "INCAR": "vaspkit" if incar_template else "builtin",
            "KPOINTS": kpoints_plan["provider"],
            "POTCAR": (
                "deferred"
                if defer_potcar
                else "vaspkit"
                if native_potcar
                else "builtin"
                if potcar_assembly
                else "provided"
                if "POTCAR" in planned
                else "missing"
            ),
        },
        "vaspkit_tasks": {
            name: {"args": cli, "stdin_lines": menu} for name, (cli, menu) in native_tasks.items()
        },
        "vaspkit_executions": vaspkit_executions,
        "potcar_order": potcar_summary,
        **({"potcar_assembly": potcar_assembly} if potcar_assembly is not None else {}),
        "input_summary": input_summary,
        "submit_handoff": submit_handoff,
        **({"publication": publication} if write else {}),
    }


def vasp_input_bundle_compile(arguments: JsonDict) -> JsonDict:
    try:
        return _compile_input_bundle(arguments)
    except _InputCompilationBlocked as exc:
        return exc.result


def apply_selective_dynamics_policy_to_poscar(
    raw_poscar: bytes | None,
    raw_policy: object,
    *,
    execute_vaspkit: bool = False,
    working_directory: str | Path | None = None,
) -> tuple[bytes, JsonDict]:
    if not raw_poscar:
        raise ValueError("selective_dynamics_policy_poscar_required")
    structure_module = importlib.import_module("servers.structure")
    uses_input_directory = working_directory is not None
    if uses_input_directory:
        requested_directory = Path(working_directory).expanduser()
        if (
            not requested_directory.is_absolute()
            or not requested_directory.is_dir()
            or requested_directory.is_symlink()
        ):
            raise ValueError("selective_dynamics_policy_workdir_invalid")
        directory_context = nullcontext(requested_directory.resolve())
    else:
        directory_context = TemporaryDirectory(prefix="chem-vasp-selective-policy-")
    with directory_context as temporary:
        scratch = Path(temporary).resolve()
        source = scratch / "POSCAR"
        if uses_input_directory:
            if source.is_symlink() or not source.is_file():
                raise ValueError("selective_dynamics_policy_poscar_required_in_workdir")
            if source.read_bytes() != raw_poscar:
                raise ValueError("selective_dynamics_policy_poscar_changed_before_vaspkit")
            output_paths = [
                scratch / LOCAL_VASPKIT_FIXED_STRUCTURE,
                scratch / "SELECTED_ATOMS_LIST",
            ]
            if any(path.exists() or path.is_symlink() for path in output_paths):
                raise ValueError("vaspkit_constraint_output_exists")
        else:
            source.write_bytes(raw_poscar)
        try:
            structure = structure_module.parse_poscar(source)
        except (OSError, ValueError) as exc:
            raise ValueError("selective_dynamics_policy_poscar_invalid") from exc
        resolved = structure_module.resolve_selective_dynamics_policy(structure, raw_policy)
        if resolved["status"] == "PASS" and structure["selective_dynamics"]:
            expected_flags = [
                [old and new for old, new in zip(old_row, new_row, strict=True)]
                for old_row, new_row in zip(
                    structure["selective_flags"], resolved["expected_flags"], strict=True
                )
            ]
            resolved = {
                **resolved,
                "expected_flags": expected_flags,
                "expected_fixed_indices": [
                    index for index, row in enumerate(expected_flags) if not any(row)
                ],
            }
        menu = vaspkit_constraint_menu(resolved, version="1.5.0")
        summary = {**resolved["summary"], "vaspkit_runs": []}
        if not execute_vaspkit:
            return raw_poscar, {
                **summary,
                "generation_source": "preview_requires_vaspkit_402" if menu else "preview",
                "planned_menu": menu,
            }
        if not menu:
            if (
                structure["selective_dynamics"]
                and structure["selective_flags"] != resolved["expected_flags"]
            ):
                raise ValueError("vaspkit_constraint_cannot_clear_all_flags")
            return raw_poscar, {**summary, "generation_source": "all_atoms_mobile"}
        execution = run_local_vaspkit(
            args=[],
            workdir=str(scratch),
            stdin_text="\n".join(menu) + "\n",
            timeout_seconds=60,
            expected_outputs=[LOCAL_VASPKIT_FIXED_STRUCTURE],
        )
        output = scratch / LOCAL_VASPKIT_FIXED_STRUCTURE
        try:
            if execution.get("status") != "completed":
                blockers = execution.get("blockers") or ["vaspkit_constraint_task_failed"]
                raise VaspkitConstraintExecutionError(",".join(blockers), execution)
            if output.is_symlink():
                raise ValueError("unsafe output")
            updated = structure_module.parse_poscar(output)
            generated = output.read_bytes()
            if blocker := vaspkit_constraint_readback(
                structure, updated, resolved["expected_flags"]
            ):
                raise VaspkitConstraintExecutionError(blocker, execution)
        except (OSError, ValueError) as exc:
            if uses_input_directory:
                _cleanup_vaspkit_constraint_outputs(scratch)
            if isinstance(exc, VaspkitConstraintExecutionError):
                raise
            raise VaspkitConstraintExecutionError(
                "vaspkit_constraint_output_invalid", execution
            ) from exc
        result = (
            generated,
            {
                **summary,
                "generation_source": "vaspkit_402_verified",
                "vaspkit_runs": [
                    {
                        "task_code": "402",
                        "menu_mode": menu[3],
                        "vaspkit_version": execution.get("version"),
                        "execution_location": execution.get("execution_location", "local_process"),
                        "interactive_transport": execution.get("interactive_transport"),
                        "status": "verified",
                        "poscar_sha256": hashlib.sha256(generated).hexdigest(),
                    }
                ],
            },
        )
        if uses_input_directory:
            try:
                _cleanup_vaspkit_constraint_outputs(scratch)
            except OSError as exc:
                raise VaspkitConstraintExecutionError(
                    "vaspkit_constraint_output_cleanup_failed", execution
                ) from exc
        return result


def _cleanup_vaspkit_constraint_outputs(directory: Path) -> None:
    for name in (LOCAL_VASPKIT_FIXED_STRUCTURE, "SELECTED_ATOMS_LIST"):
        path = directory / name
        if path.is_symlink() or path.is_file():
            path.unlink()
        elif path.exists():
            raise OSError("VASPKIT constraint output is not a regular file")


def vaspkit_constraint_menu(resolved: JsonDict, *, version: str) -> list[str]:
    if resolved["status"] != "PASS":
        raise ValueError(",".join(resolved["blockers"]))
    fixed = resolved["expected_fixed_indices"]
    if not fixed:
        return []
    if version == "1.5.0":
        summary = resolved["summary"]
        groups = [group for group in summary["groups"] if group["fixed_atom_count"]]
        if (
            len(groups) == 1
            and groups[0]["constraint"] == "bottom_layers"
            and (groups[0]["atom_count"] == summary["atom_count"])
        ):
            threshold = summary["layer_tolerance_angstrom"] / summary["c_lattice_length_angstrom"]
            return [
                "04",
                "402",
                "1",
                "2",
                f"{threshold:.8g}",
                (
                    "1"
                    if groups[0]["requested_layer_count"] == 1
                    else f"1-{groups[0]['requested_layer_count']}"
                ),
                "all",
            ]
        if len(groups) == 1 and groups[0]["constraint"] == "z_range":
            group = groups[0]
            return ["04", "402", "1", "3", f"{group['z_min']} {group['z_max']}", "2", "all"]
        # The policy has already resolved layers and heights using Angstroms.
        # Pass their exact atom indices to the native menu.
        fixed_selection = " ".join(str(index + 1) for index in fixed)
        if len(fixed) > len(resolved["expected_flags"]) / 2:
            mobile_selection = " ".join(
                str(index + 1) for index, row in enumerate(resolved["expected_flags"]) if all(row)
            )
            if not mobile_selection:
                fixed_selection = "all"
            elif len(mobile_selection) + len(" inverse") < len(fixed_selection):
                fixed_selection = mobile_selection + " inverse"
        return ["04", "402", "1", "1", fixed_selection, "all"]
    if version != "1.3.0":
        raise ValueError("vaspkit_constraint_version_not_verified")
    summary = resolved["summary"]
    groups = [group for group in summary["groups"] if group["fixed_atom_count"]]
    group = groups[0]
    if (
        len(groups) == 1
        and group["constraint"] == "bottom_layers"
        and (group["atom_count"] == summary["atom_count"])
    ):
        count = group["requested_layer_count"]
        answers = ["1", str(summary["layer_tolerance_angstrom"]), str(count)]
    elif len(groups) == 1 and group["constraint"] == "z_range":
        answers = ["2", f"{group['z_min']} {group['z_max']}", "2"]
    else:
        # A native layer or height selection spans the whole structure. Use a
        # single selection of explicit indices for the union of role groups.
        answers = ["3", " ".join(str(index + 1) for index in fixed)]
    return ["4", "402", "1", *answers]


def vaspkit_constraint_readback(
    source: JsonDict, output: JsonDict, expected_flags: list[list[bool]]
) -> str | None:
    if not poscar_geometry_matches(source, output):
        return "vaspkit_constraint_geometry_changed"
    if output["selective_flags"] != expected_flags:
        return "vaspkit_constraint_mask_mismatch"
    return None


class VaspkitConstraintExecutionError(ValueError):
    def __init__(self, message: str, execution: JsonDict) -> None:
        super().__init__(message)
        self.execution = execution


def poscar_geometry_matches(reference: JsonDict, candidate: JsonDict) -> bool:
    if (
        reference["symbols"] != candidate["symbols"]
        or reference["counts"] != candidate["counts"]
        or len(reference["cartesian"]) != len(candidate["cartesian"])
    ):
        return False
    return all(
        abs(reference["lattice"][row][axis] - candidate["lattice"][row][axis]) <= 1e-7
        for row in range(3)
        for axis in range(3)
    ) and all(
        abs(reference["cartesian"][index][axis] - candidate["cartesian"][index][axis]) <= 1e-6
        for index in range(len(reference["cartesian"]))
        for axis in range(3)
    )


def _vasp_compiled_input_exists(path: Path, raw: bytes) -> bool:
    assert_no_reparse_path(Path(path.anchor), path)
    if not path.exists():
        return False
    if not path.is_file() or path.read_bytes() != raw:
        # Never include the bytes of licensed potentials in an error or receipt.
        raise FileExistsError(f"VASP input destination conflict: {path.name}")
    return True


def _publish_vasp_compiled_inputs(workdir: Path, planned: dict[str, bytes]) -> JsonDict:
    # Reject all known conflicts before publishing the first file. The exclusive
    # core primitive closes the later leaf-name race without truncating its winner.
    for name, raw in planned.items():
        _vasp_compiled_input_exists(workdir / name, raw)
    written, reused = [], []
    publication_modes: set[str] = set()
    for name, raw in planned.items():
        path = workdir / name
        if _vasp_compiled_input_exists(path, raw):
            reused.append(name)
            continue
        try:
            publish_new_bytes(path, raw)
        except FileExistsError:
            if not _vasp_compiled_input_exists(path, raw):
                raise
            reused.append(name)
        except OSError as exc:
            # The workspace may live on exFAT, whose macOS driver does not
            # implement hard links.  Keep the normal hard-link publication on
            # filesystems that support it; for this local, generated input
            # bundle only, fall back to exclusive creation so the existing
            # project remains usable.  Other I/O errors still fail closed.
            unsupported_link_errors = {
                error
                for error in (errno.ENOTSUP, getattr(errno, "EOPNOTSUPP", None), errno.EXDEV)
                if error is not None
            }
            if exc.errno not in unsupported_link_errors:
                raise
            try:
                write_new_bytes(path, raw)
            except FileExistsError:
                if not _vasp_compiled_input_exists(path, raw):
                    raise
                reused.append(name)
            else:
                written.append(name)
            publication_modes.add("exclusive_create")
        else:
            written.append(name)
            publication_modes.add("hard_link")
    # No successful handoff if a file was removed or changed during publication.
    for name, raw in planned.items():
        if not _vasp_compiled_input_exists(workdir / name, raw):
            raise FileExistsError(f"VASP input destination disappeared: {name}")
    if not publication_modes:
        publication_mode = "reused"
    elif len(publication_modes) == 1:
        publication_mode = next(iter(publication_modes))
    else:
        publication_mode = "mixed"
    return {
        "written_files": written,
        "reused_files": reused,
        "multi_file_atomic": False,
        "publication_mode": publication_mode,
    }
