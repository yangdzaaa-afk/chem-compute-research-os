"""Daily project VASP operations composed over the existing lease and executor."""

from __future__ import annotations

import base64
import hashlib
import json
import posixpath
import re
from functools import wraps
from pathlib import Path, PurePosixPath

from chem_compute_vasp.incar_annotations import (
    missing_task_parameter_reasons,
    render_annotated_incar,
)
from chem_mcp_shared import ToolSpec, object_schema, quote_linux
from project_host import project_task_call
from project_remote_inputs import mutation, scoped_paths
from project_tasks import hydrate_task, latest_task, save_task_event, task_directory
from servers.authorization import (
    assert_no_reparse_path,
    configured_authorization_context,
)

INPUTS = ("INCAR", "POSCAR", "KPOINTS", "POTCAR")
CHECKPOINTS = ("WAVECAR", "CHGCAR")


def stage_remote_inputs(arguments, executor):
    workdir = str(arguments.get("remote_workdir") or "")
    sources = dict(arguments.get("remote_input_sources") or {})
    if set(sources) - set((*INPUTS, *CHECKPOINTS)):
        raise ValueError("remote_input_name_invalid")
    generate_potcar = arguments.get("generate_remote_potcar") is True
    if generate_potcar and "POTCAR" in sources:
        raise ValueError("remote_potcar_source_conflicts_with_generation")
    input_names = tuple(name for name in INPUTS if not (generate_potcar and name == "POTCAR"))
    neb_count = arguments.get("neb_image_count")
    if neb_count is not None and (
        isinstance(neb_count, bool) or not isinstance(neb_count, int) or not 1 <= neb_count <= 99
    ):
        raise ValueError("neb_image_count_invalid")
    neb_names = (
        tuple(f"{index:02d}/POSCAR" for index in range(neb_count + 2))
        if neb_count is not None
        else ()
    )
    checkpoints = set(sources) & set(CHECKPOINTS)
    identity = arguments.get("restart_identity") or {}
    if checkpoints and (
        set(identity) != checkpoints
        or any(
            identity[name].get("sha256")
            != (arguments.get("expected_remote_hashes") or {}).get(name)
            for name in checkpoints
        )
    ):
        raise ValueError("verified_checkpoint_identity_required")
    root = posixpath.normpath(scoped_paths(arguments, workdir, *sources.values()))
    workdir = posixpath.normpath(workdir)
    context = configured_authorization_context(arguments)
    project = Path(context["project_root"])
    local = Path(
        arguments.get("local_bundle_dir")
        or arguments.get("workdir")
        or project / arguments["task_id"]
    ).resolve()
    if not local.is_relative_to(project):
        raise ValueError("local_input_outside_project")
    checks, writes = [], []
    expected_hashes: dict[str, str] = {}
    expected_hash_commands: list[str] = []
    staged_names = (*input_names, *sorted(checkpoints), *neb_names)
    staged_dirs = sorted({
        str(parent) for name in staged_names for parent in PurePosixPath(name).parents
        if str(parent) != "."
    })
    for name in staged_names:
        if name in sources:
            source = str(sources[name])
            checks.extend(
                [
                    f"test ! -L {quote_linux(source)}",
                    f"source=$(readlink -f -- {quote_linux(source)})",
                    'case "$source" in "$root"/*) ;; *) exit 64;; esac',
                    'test -s "$source"',
                    f"hash_{name}=$(sha256sum -- \"$source\" | cut -d ' ' -f 1)",
                ]
            )
            expected = (arguments.get("expected_remote_hashes") or {}).get(name)
            if expected:
                if not re.fullmatch(r"[a-f0-9]{64}", expected):
                    raise ValueError("expected_remote_hash_invalid")
                checks.append(f'test "$hash_{name}" = {quote_linux(expected)}')
                expected_hashes[name] = expected
                expected_hash_commands.append(
                    f'test "$(sha256sum -- {quote_linux(workdir + "/" + name)} | cut -d " " -f 1)" = {quote_linux(expected)}'
                )
            else:
                expected_hash_commands.append(
                    f'test "$(sha256sum -- {quote_linux(workdir + "/" + name)} | cut -d " " -f 1)" = "$hash_{name}"'
                )
            writes.extend(
                [
                    f"cp --no-clobber -- {quote_linux(source)} {quote_linux(workdir + '/' + name)}",
                    f"printf '%s  %s\\n' \"$hash_{name}\" {quote_linux(workdir + '/' + name)} | sha256sum --status -c -",
                ]
            )
        else:
            path = local / name
            assert path is not None
            if (
                path.is_symlink()
                or any(parent.is_symlink() for parent in path.parents if parent != local.parent)
                or not path.resolve().is_relative_to(project.resolve())
                or not path.is_file()
                or not 0 < path.stat().st_size <= 8_000_000
            ):
                raise ValueError("local_input_missing_or_unsafe:" + name)
            data = path.read_bytes()
            digest = hashlib.sha256(data).hexdigest()
            expected_hashes[name] = digest
            expected_hash_commands.append(
                f'test "$(sha256sum -- {quote_linux(workdir + "/" + name)} | cut -d " " -f 1)" = {quote_linux(digest)}'
            )
            encoded = base64.b64encode(data).decode("ascii")
            writes.extend(
                [
                    f"printf %s {quote_linux(encoded)} | base64 --decode > {quote_linux(workdir + '/' + name)}",
                    f"printf '%s  %s\\n' {hashlib.sha256(data).hexdigest()} {quote_linux(workdir + '/' + name)} | sha256sum --status -c -",
                ]
            )
    from project_layout import remote_directory_commands, run_path

    run_path(root, workdir, remote=True)

    command = "\n".join(
        [
            "set -euo pipefail",
            # A new project's root may not exist yet; create only the declared
            # root. An existing destination is reusable only when its complete
            # file tree is the expected input tree and every file matches the
            # expected hash; no existing file is overwritten.
            f"mkdir -p -- {quote_linux(root)}",
            f"test ! -L {quote_linux(root)} || {{ echo remote_input_path_identity_conflict >&2; exit 73; }}",
            f"probe={quote_linux(workdir)}",
            f"while test \"$probe\" != {quote_linux(root.rstrip('/'))}; do",
            '  test ! -L "$probe" || { echo remote_input_path_identity_conflict >&2; exit 73; }',
            '  probe=$(dirname -- "$probe")',
            'done',
            f"root=$(readlink -f -- {quote_linux(root)})",
            *remote_directory_commands(root),
            f"path=$(readlink -m -- {quote_linux(workdir)})",
            'case "$path" in "$root"/*) ;; *) exit 64;; esac',
            'created=0',
            *checks,
            'mkdir -p -- "$(dirname -- "$path")"',
            'if test -e "$path" || test -L "$path"; then',
            '  test -d "$path"; test ! -L "$path"',
            '  while IFS= read -r existing; do',
            '    test ! -L "$existing"',
            '    relative=${existing#"$path"/}',
            '    case "$relative" in',
            f"      {'|'.join(staged_names)} ) test -f \"$existing\" ;;",
            *([f"      {'|'.join(staged_dirs)} ) test -d \"$existing\" ;;"] if staged_dirs else []),
            '      *) echo remote_input_existing_content_conflict >&2; exit 73 ;;',
            '    esac',
            '  done < <(find "$path" -mindepth 1 -print)',
            'else',
            '  mkdir -- "$path"',
            '  created=1',
            *(
                [
                    f"  mkdir -- {quote_linux(workdir + '/' + str(index).zfill(2))}"
                    for index in range(neb_count + 2)
                ]
                if neb_count is not None
                else []
            ),
            'fi',
            'if test "$created" = 1; then',
            '  set -o noclobber',
            *[f"  {line}" for line in writes],
            'fi',
            *[line + ' || { echo remote_input_hash_conflict >&2; exit 74; }'
              for line in expected_hash_commands],
            f"cd -- {quote_linux(workdir)}",
            "sha256sum -- " + " ".join(staged_names),
            *[
                f"printf '__CHEM_INPUT_SIZE__ %s %s\\n' \"$(wc -c < {quote_linux(name)} | tr -d '[:space:]')\" {quote_linux(name)}"
                for name in staged_names
            ],
            'printf "__CHEM_INPUT_REUSED__ %s\\n" "$((1-created))"',
        ]
    )
    if arguments.get("execute") is not True:
        return {"status": "planned", "remote_command": command, "readback_verified": False}
    execution = mutation(arguments, executor, command, paths=[root, workdir, *sources.values()])
    hashes = {}
    sizes = {}
    staging_reused = None
    expected_names = set(staged_names)
    for line in str(execution.get("stdout") or "").splitlines():
        match = re.fullmatch(r"([a-f0-9]{64})  ([A-Za-z0-9_./-]+)", line)
        if match and match[2] in expected_names:
            hashes[match[2]] = {"sha256": match[1]}
        size = re.fullmatch(r"__CHEM_INPUT_SIZE__ ([0-9]+) ([A-Za-z0-9_./-]+)", line)
        if size and size[2] in expected_names and int(size[1]) > 0:
            sizes[size[2]] = int(size[1])
        reuse = re.fullmatch(r"__CHEM_INPUT_REUSED__ ([01])", line)
        if reuse:
            staging_reused = reuse[1] == "1"
    for name, identity in hashes.items():
        if name in sizes:
            identity["bytes"] = sizes[name]
    verified = (
        execution.get("status") == "completed"
        and set(hashes) == set(sizes) == expected_names
        and all(hashes.get(name, {}).get("sha256") == digest for name, digest in expected_hashes.items())
    )
    return {
        "status": "prepared" if verified else "blocked",
        "execution": execution,
        "input_identity": hashes,
        "readback_verified": verified,
        "files_written": staging_reused is False,
        "reused_existing_inputs": verified and staging_reused is True,
        "transfer_summary": {
            "planned_files": len(staged_names),
            "transferred_files": sum(name not in sources for name in staged_names) if staging_reused is False else 0,
            "transferred_bytes": sum(sizes.get(name, 0) for name in staged_names if name not in sources) if staging_reused is False else 0,
            "reused_files": len(staged_names) if staging_reused is True else 0,
            "remote_copied_files": len(sources) if staging_reused is False else 0,
            "temporary_cleanup": "not_needed",
        },
        "blockers": [] if verified else ["remote_input_staging_not_verified"],
        "workdir": str(local),
        "remote_workdir": workdir,
    }


def recover_remote_geometry(arguments, source, record, executor):
    from project_layout import recovery_paths
    from project_tasks import latest_task, save_task_event, task_directory

    electronic = arguments.get("recovery_mode") == "electronic"
    if (
        arguments.get("recovery_mode") not in {"final_geometry", "electronic"}
        or source.get("engine") != "vasp"
    ):
        raise ValueError("recovery_mode_unsupported")
    new_id = str(arguments.get("new_task_id") or "")
    if not arguments.get("_recovery_workdir"):
        paths = recovery_paths(source, arguments)
        arguments = {
            **arguments,
            "new_remote_workdir": paths.get("remote_workdir"),
            "_recovery_workdir": paths["workdir"],
        }
    task_directory({**source, "task_id": new_id})
    if new_id == record["task_id"] or latest_task({**source, "task_id": new_id}):
        raise ValueError("new_task_identity_required")
    old = str(source["remote_workdir"])
    new = str(arguments.get("new_remote_workdir") or "")
    scoped_paths(source, old, new)
    if electronic and not record.get("scheduler_terminal_confirmed"):
        raise ValueError("electronic_restart_requires_confirmed_terminal_source")
    if new == old:
        raise ValueError("new_remote_workdir_required")
    if not electronic:
        from vaspkit_remote import recovery_script

        if arguments.get("execute") is True and not record.get("scheduler_terminal_confirmed"):
            raise ValueError("geometry_restart_requires_confirmed_terminal_source")
        next_args = {
            **source,
            **arguments,
            "task_id": new_id,
            "remote_workdir": new,
            "workdir": arguments["_recovery_workdir"],
        }
        for key in ("job_id", "job_ids", "scheduler_workdir", "array_task_index",
                    "expected_remote_hashes", "remote_input_sources", "restart_identity"):
            next_args.pop(key, None)
        result = {
            "status": "planned",
            "task_id": new_id,
            "workdir": next_args["workdir"],
            "remote_workdir": new,
            "execution_location": "remote_target",
            "source_contcar": old + "/CONTCAR",
            "submission_performed": False,
            "readback_verified": False,
        }
        script = recovery_script(source, arguments, record, old=old, new=new)
        if arguments.get("execute") is not True:
            return result
        execution = mutation(
            next_args, executor, script, paths=[old, new], action="daily_vasp_prepare"
        )
        try:
            observed = json.loads(str(execution.get("stdout") or ""))
        except (ValueError, TypeError):
            observed = {}
        if execution.get("status") == "completed" and isinstance(observed, dict):
            result.update(observed)
        else:
            result.update(
                status="blocked",
                blockers=execution.get("blockers") or ["remote_geometry_recovery_execution_failed"],
            )
        if result.get("status") == "planned":
            result.update(status="blocked", blockers=["remote_geometry_recovery_receipt_invalid"])
        result["execution"] = execution
        if result.get("readback_verified"):
            result["task_record_ref"] = save_task_event(
                next_args, action="recover_inputs", result={**result, "job_ids": []}
            )
        return result
    # Source geometry must be parsed and species/count/cell compared before copy.
    from servers import vasp

    snapshot = vasp.vasp_validate_input_set({**source, "backend": "remote", "workdir": old})
    if snapshot.get("status") != "ok":
        return snapshot
    root = str(source["remote_root"])
    contcar = old + "/CONTCAR"
    read_command = "\n".join(
        [
            "set -euo pipefail",
            f"root=$(readlink -f -- {quote_linux(root)})",
            f"path=$(readlink -f -- {quote_linux(contcar)})",
            'case "$path" in "$root"/*) ;; *) exit 64;; esac',
            f'test ! -L {quote_linux(contcar)}; test -s "$path"',
            'test "$(stat -c %s -- "$path")" -le 8000000',
            'before=$(sha256sum -- "$path")',
            'base64 -- "$path"',
            'test "$before" = "$(sha256sum -- "$path")"',
        ]
    )
    observation = executor(
        target=source["target"],
        remote_command="bash -lc " + quote_linux(read_command),
        timeout_seconds=30,
        tool_id="read_contcar",
        side_effect_level="P3_remote_probe",
        expected_outputs=[],
    )
    if observation.get("status") != "completed":
        return {"status": "blocked", "blockers": ["restart_geometry_read_failed"]}
    data = base64.b64decode(str(observation.get("stdout") or ""), validate=False)
    from chem_compute_vasp.daily_science import compare_geometry_text

    reference = (Path(snapshot["snapshot_workdir"]) / "POSCAR").read_text()
    from chem_compute_vasp.daily_science import incar_values

    incar = incar_values((Path(snapshot["snapshot_workdir"]) / "INCAR").read_text())
    geometry = compare_geometry_text(
        reference, data.decode("utf-8"), source.get("scientific_spec") or {}
    )
    if geometry["blockers"]:
        return {"status": "blocked", "blockers": geometry["blockers"], "geometry": geometry}
    next_args = {
        **source,
        **arguments,
        "task_id": new_id,
        "remote_workdir": new,
        "workdir": arguments["_recovery_workdir"],
        "local_bundle_dir": arguments["_recovery_workdir"],
        "remote_input_sources": {
            name: old + "/" + ("CONTCAR" if name == "POSCAR" else name) for name in INPUTS
        },
        "expected_remote_hashes": {"POSCAR": hashlib.sha256(data).hexdigest()},
    }
    for key in (
        "scheduler_workdir",
        "array_task_index",
        "job_id",
        "job_ids",
        "restart_identity",
        "electronic_restart_mode",
    ):
        next_args.pop(key, None)
    if electronic:
        from chem_compute_vasp.daily_science import render_incar_stage
        from chem_compute_vasp.electronic_restart import validate_restart

        from chem_compute_vasp import checkpoint_probe

        mode = arguments.get("electronic_restart_mode")
        names = {
            "wavefunction": ["WAVECAR"],
            "charge": ["CHGCAR"],
            "wavefunction_and_charge": ["WAVECAR", "CHGCAR"],
        }.get(mode)
        if not names:
            raise ValueError("explicit_electronic_restart_mode_required")
        probe = Path(checkpoint_probe.__file__).read_text()
        observed = executor(
            target=source["target"],
            remote_command="python3 -c "
            + quote_linux(probe)
            + " "
            + quote_linux(old)
            + " "
            + " ".join(names),
            timeout_seconds=120,
            tool_id="checkpoint_integrity",
            side_effect_level="P3_remote_probe",
            expected_outputs=[],
        )
        if observed.get("status") != "completed":
            return {
                "status": "blocked",
                "blockers": ["checkpoint_integrity_failed"],
                "inspection": observed,
            }
        metadata = json.loads(observed["stdout"])
        snapshot_dir = Path(snapshot["snapshot_workdir"])
        incar_text = (snapshot_dir / "INCAR").read_text()
        updates = validate_restart(incar_text, data.decode(), metadata, mode)
        incar = incar_values(render_incar_stage(incar_text, updates))
        reasons = {
            "ISTART": (
                "读取已校验的 WAVECAR 作为波函数起点。"
                if mode != "charge"
                else "仅复用电荷密度。波函数从头初始化。"
            ),
            "ICHARG": (
                "由已校验的 WAVECAR 中读取的波函数构建初始电荷密度。"
                if mode == "wavefunction"
                else "从已校验的 CHGCAR 读取初始电荷密度。"
            ),
            **(
                {"NBANDS": "为保持波函数格式一致而沿用已校验的 WAVECAR 中记录的能带数。"}
                if "NBANDS" in updates
                else {}
            ),
            **(arguments.get("parameter_reasons") or {}),
        }
        annotated_incar = render_annotated_incar(
            incar,
            task_family="restart",
            source="inherited",
            parameter_reasons=reasons,
            parameter_sources={name: "explicit" for name in updates},
            vasp_version=arguments.get("vasp_version"),
        )
        missing = list(missing_task_parameter_reasons(incar, reasons))
        local = Path(next_args["local_bundle_dir"])
        if arguments.get("execute") is not True or missing:
            return {
                "status": "blocked" if missing and arguments.get("execute") is True else "planned",
                **(
                    {"blockers": ["missing_incar_parameter_reasons"]}
                    if missing and arguments.get("execute") is True
                    else {}
                ),
                "restart_identity": metadata,
                "incar_overrides": updates,
                "incar_preview": annotated_incar,
                "missing_incar_parameter_reasons": missing,
                "remote_workdir": new,
                "submission_performed": False,
            }
        local.mkdir(parents=True, exist_ok=False)
        from chem_compute_core.file_output import write_new_bytes

        write_new_bytes(local / "INCAR", annotated_incar.encode("utf-8"))
        for name in ("POSCAR", "KPOINTS"):
            write_new_bytes(
                local / name, data if name == "POSCAR" else (snapshot_dir / name).read_bytes()
            )
        next_args["remote_input_sources"] = {
            "POTCAR": old + "/POTCAR",
            **{name: old + "/" + name for name in names},
        }
        input_metadata = {row["name"]: row for row in snapshot.get("remote", {}).get("files", [])}
        next_args["expected_remote_hashes"] = {name: metadata[name]["sha256"] for name in names}
        if not input_metadata.get("POTCAR", {}).get("sha256"):
            raise ValueError("source_potential_identity_required")
        next_args["expected_remote_hashes"]["POTCAR"] = input_metadata["POTCAR"]["sha256"]
        binding = {
            name: hashlib.sha256((local / name).read_bytes()).hexdigest()
            for name in ("INCAR", "POSCAR", "KPOINTS")
        }
        binding["POTCAR"] = input_metadata["POTCAR"]["sha256"]
        for details in metadata.values():
            details["target_input_sha256"] = binding
        next_args["restart_identity"] = metadata
        next_args["electronic_restart_mode"] = mode
    result = stage_remote_inputs(next_args, executor)
    if result.get("readback_verified"):
        result["task_id"] = new_id
        result["restart_identity"] = next_args.get("restart_identity", {})
        result["submission_performed"] = False
        result["task_record_ref"] = save_task_event(
            next_args, action="recover_inputs", result={**result, "job_ids": []}
        )
    return result


def verify_project_scheduler_job(
    arguments, executor, *, project, input_hashes=None, scheduler_workdir=None
):
    job = str(arguments.get("job_id") or "")
    if not re.fullmatch(r"\d+(?:_\d+)?", job):
        raise ValueError("concrete_job_id_required")
    workdir = str(arguments.get("remote_workdir") or "")
    scheduler_workdir = str(scheduler_workdir or workdir)
    root = scoped_paths(arguments, workdir, scheduler_workdir)
    inputs = input_hashes or {}
    command = "\n".join(
        [
            "set -euo pipefail",
            f"root=$(readlink -f -- {quote_linux(root)})",
            f"path=$(readlink -f -- {quote_linux(workdir)})",
            f"scheduler_path=$(readlink -f -- {quote_linux(scheduler_workdir)})",
            'test -d "$path"',
            'case "$path" in "$root"/*) ;; *) exit 64;; esac',
            'test -d "$scheduler_path"',
            'case "$scheduler_path" in "$root"/*) ;; *) exit 64;; esac',
            f"if ! rows=$(squeue --noheader --array --jobs={job} --format='%i|%u|%Z|%T'); then rows=''; fi",
            "source=squeue",
            f'if test -z "$rows"; then source=sacct; rows=$(sacct -n -P -j {job} --format=JobID%64,User,WorkDir,State,ExitCode); fi',
            'printf "OWNER=%s\\nWORKDIR=%s\\nSCHEDULER_WORKDIR=%s\\nSOURCE=%s\\n%s\\n" "$(id -un)" "$path" "$scheduler_path" "$source" "$rows"',
            *(
                f'file="$path"/{quote_linux(name)}; '
                'if test -f "$file" && test ! -L "$file" && test "$(readlink -f -- "$file")" = "$file"; '
                f'then digest=$(sha256sum < "$file"); printf "INPUT|%s|%s\\n" {quote_linux(name)} "${{digest%% *}}"; fi'
                for name in inputs
            ),
        ]
    )
    if arguments.get("execute") is not True:
        return {"status": "planned", "remote_command": command}
    observed = executor(
        target=arguments["target"],
        remote_command="bash -lc " + quote_linux(command),
        timeout_seconds=30,
        tool_id="squeue",
        side_effect_level="P3_remote_probe",
        expected_outputs=[],
    )
    lines = str(observed.get("stdout") or "").splitlines()
    owner = next((line[6:] for line in lines if line.startswith("OWNER=")), None)
    path = next((line[8:] for line in lines if line.startswith("WORKDIR=")), None)
    observed_scheduler_workdir = next(
        (line[18:] for line in lines if line.startswith("SCHEDULER_WORKDIR=")), None
    )
    source = next((line[7:] for line in lines if line.startswith("SOURCE=")), None)
    matches = [line.rstrip("|").split("|") for line in lines if line.split("|")[0] == job]
    if (
        observed.get("status") != "completed"
        or not owner
        or path != workdir
        or not observed_scheduler_workdir
        or observed_scheduler_workdir != scheduler_workdir
        or len(matches) != 1
        or len(matches[0]) not in ({4, 5} if source == "sacct" else {4})
        or matches[0][1:3] != [owner, observed_scheduler_workdir]
    ):
        return {
            "status": "blocked",
            "blockers": ["job_owner_or_workdir_not_verified"],
            "execution": observed,
        }
    observed_hashes = {
        fields[1]: fields[2]
        for line in lines if line.startswith("INPUT|")
        and len(fields := line.split("|")) == 3
    }
    if inputs and (source not in {"squeue", "sacct"} or observed_hashes != inputs):
        return {
            "status": "blocked", "blockers": ["ssh_fallback_remote_input_identity_mismatch"],
            "input_identity_mismatches": [
                {"field": name, "expected_sha256": digest, "observed_sha256": observed_hashes.get(name)}
                for name, digest in sorted(inputs.items()) if observed_hashes.get(name) != digest
            ],
        }
    return {
        "status": "verified",
        "job_id": job,
        "job_identity": {
            "job_id": job,
            "owner": owner,
            "target": arguments["target"],
            "project_root": str(project),
            "remote_root": root,
            "remote_workdir": path,
            "scheduler_workdir": observed_scheduler_workdir,
            "source": source if source in {"squeue", "sacct"} else None,
            "history_is_authorization": False,
        },
        "scheduler_state": matches[0][3],
        **({"scheduler_exit_code": matches[0][4]} if len(matches[0]) == 5 else {}),
        "scheduler_terminal_confirmed": matches[0][3].split(" ", 1)[0]
        in {
            "COMPLETED", "FAILED", "CANCELLED", "TIMEOUT", "NODE_FAIL",
            "OUT_OF_MEMORY", "PREEMPTED", "BOOT_FAIL", "DEADLINE",
        },
        "history_is_authorization": False,
        **({"input_identity": {
            name: {"sha256": digest, "source": "verified_remote_adoption",
                   **({"content_redacted": True} if name == "POTCAR" else {})}
            for name, digest in observed_hashes.items()
        }} if inputs else {}),
    }


def guarded(handler):
    @wraps(handler)
    def call(arguments):
        try:
            return handler(arguments)
        except (ValueError, OSError, KeyError, ImportError) as exc:
            return {"status": "blocked", "blockers": [str(exc)]}

    return call


class _ProjectVaspActions:
    def __init__(self, executor, *, facade=None):
        self.executor = executor
        self.facade = facade

    def adopt(self, arguments):
        engine = arguments.get("engine") or "vasp"
        if engine not in {"vasp", "gaussian", "md", "ml"}:
            raise ValueError("unsupported_engine")
        _, project = task_directory(arguments)
        if latest_task(arguments):
            raise ValueError("task_record_already_exists")
        input_hashes = arguments.get("input_hashes")
        if input_hashes is not None and (
            engine != "vasp" or not isinstance(input_hashes, dict)
            or set(input_hashes) != set(INPUTS)
            or any(not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{64}", value)
                   for value in input_hashes.values())
        ):
            raise ValueError("complete_vasp_input_hashes_required")
        result = verify_project_scheduler_job(
            arguments,
            self.executor,
            project=project,
            input_hashes=input_hashes,
            scheduler_workdir=arguments.get("scheduler_workdir"),
        )
        if result["status"] != "verified":
            return result
        result["status"] = "adopted"
        recorded_context = {
            key: value for key, value in arguments.items()
            if key not in {"project_lease_path", "lease_id", "array_task_index"}
        }
        result["task_record_ref"] = save_task_event(
            {
                **recorded_context, "engine": engine, "backend": "remote",
                "scheduler_workdir": result["job_identity"]["scheduler_workdir"],
            },
            action="adopt",
            result=result,
        )
        return result

    def route(self, arguments):
        return {
            "status": "ok",
            "execution_mode": "assist",
            "steps": [
                "chem_compute_project_submit(execute=true)",
            ],
            "when": "Complete inputs and execution choices are available and the user requests calculation.",
            "after_submit": "Return the trusted job ID and wait for monitor events; no mandatory status/queue/detail/progress call.",
            "optional_operations": {
                "resume": "chem_compute_project_tasks",
                "historical_job": "chem_compute_project_adopt",
                "prepare_only": "chem_compute_project_prepare",
                "preview_or_diagnosis": "chem_compute_project_submit(execute=false)",
                "user_requests_status": "chem_compute_project_status",
                "user_requests_collection": "chem_compute_project_collect(execute=true)",
                "scientific_qualification": "chem_compute_project_vasp_assess",
                "next_stage": "chem_compute_project_advance(submit_next=true)",
                "uncertain_submission": "chem_compute_project_reconcile",
            },
            "reuse_context": "Pass project_root and task_id after first preparation; lease, launcher and scientific checks persist.",
            "research_approval_required": False,
            "array_policy": "Independent task directories via project_batch; aggregate node budget applies across sessions.",
        }

    def assess(self, arguments):
        values, record = hydrate_task(arguments)
        result, _, _, binding, _ = self.assess_source(values, record)
        result["scientific_qualification_passed"] = (
            binding is not None and result.get("status") == "accepted"
        )
        if result["scientific_qualification_passed"]:
            result["qualification_ceiling"] = "engineering_validation"
            result["_retained_vasp_collection_pin"] = binding
        return result

    def assess_source(self, values, record, *, required_inputs=("INCAR", "POSCAR")):
        from chem_compute_vasp.daily_science import assess_directory
        from chem_compute_vasp.model_identity import (
            MODEL_REQUIRED_INPUT_NAMES,
            bind_model_identity,
            normalize_model_identity_spec,
        )
        from vasp_science_source import (
            infer_vasp_stage,
            resolve_science_directories,
            revalidate_science_source,
        )

        context = configured_authorization_context(values)
        project = Path(context["project_root"])
        spec = dict(values.get("scientific_spec") or {})
        model_identity = (record or {}).get("model_identity")
        if normalize_model_identity_spec(spec) is not None or model_identity is not None:
            if model_identity is None:
                raise ValueError("vasp_model_identity_not_prepared")
            current_identity = bind_model_identity(spec, record.get("input_identity"))
            if current_identity != model_identity:
                raise ValueError("vasp_model_identity_changed")
            required_inputs = tuple(dict.fromkeys((*required_inputs, *MODEL_REQUIRED_INPUT_NAMES)))
        directory, input_directory, binding = resolve_science_directories(
            values, record, stage=None, required_inputs=required_inputs
        )
        stage = infer_vasp_stage(values, record, input_directory, binding=binding)
        requested_stage = values.get("stage")
        if requested_stage is not None and requested_stage != stage:
            raise ValueError("scientific_stage_identity_conflict")
        directory, input_directory, binding = resolve_science_directories(
            values, record, stage=stage, required_inputs=required_inputs
        )
        if not directory.is_relative_to(project):
            raise ValueError("scientific_source_outside_project")
        for key in ("parent_path", "frozen_parent_path"):
            if spec.get(key):
                parent = Path(spec[key]).absolute()
                if not parent.is_relative_to(project):
                    raise ValueError("scientific_parent_outside_project")
                assert_no_reparse_path(project, parent)
                if not parent.resolve().is_relative_to(project):
                    raise ValueError("scientific_parent_outside_project")
        result = assess_directory(directory, spec, stage=stage, input_directory=input_directory)
        if model_identity is not None:
            result["model_identity"] = model_identity
            verified = list(MODEL_REQUIRED_INPUT_NAMES)
            potential = input_directory / "POTCAR"
            if "POTCAR" in model_identity["input_sha256"] and (potential.exists() or potential.is_symlink()):
                verified.append("POTCAR")
            for name in verified:
                path = str(input_directory / name)
                expected = model_identity["input_sha256"][name]
                observed = result["input_sha256"].setdefault(path, expected)
                if observed != expected:
                    raise ValueError("upstream_input_identity_changed:" + name)
            result["model_identity_locally_verified_inputs"] = verified
        revalidate_science_source(
            values,
            record,
            directory,
            input_directory,
            binding,
            required_inputs=required_inputs,
            assessment_hashes={
                **result["input_sha256"],
                **(
                    {str(directory / "vasprun.xml"): result["vasprun_xml"]["source_sha256"]}
                    if result["vasprun_xml"]["status"] == "complete"
                    else {}
                ),
            },
            outcar_sha256=result["summary"]["source_sha256"],
        )
        result["source_dir"] = str(directory)
        result["input_dir"] = str(input_directory)
        result["stage"] = stage
        return result, directory, input_directory, binding, stage

    def advance(self, arguments):
        from chem_compute_core.file_output import write_new_bytes
        from chem_compute_vasp.daily_science import incar_values, render_incar_stage
        from vasp_science_source import original_input_digest, revalidate_science_source

        values, record = hydrate_task(arguments)
        if not record:
            raise ValueError("task_record_missing")
        assessment, source, input_directory, binding, previous_stage = self.assess_source(
            values, record, required_inputs=("INCAR", "POSCAR", "KPOINTS")
        )
        next_stage = {"relax": "static", "static": "frequency"}.get(previous_stage)
        if next_stage is None:
            raise ValueError("no_next_calculation_stage")
        original_workdir = record.get("context", {}).get("workdir")
        if binding is None and (
            not original_workdir
            or Path(input_directory).resolve() != Path(original_workdir).resolve()
        ):
            raise ValueError("scientific_source_binding_required_for_advance")
        if assessment["status"] != "accepted":
            return {
                "status": "blocked",
                "blockers": assessment["blockers"],
                "assessment": assessment,
                "submission_performed": False,
            }
        advance_inputs = ("INCAR", "POSCAR", "KPOINTS")
        potential = input_directory / "POTCAR"
        if binding is not None and (potential.exists() or potential.is_symlink()):
            advance_inputs = (*advance_inputs, "POTCAR")
            revalidate_science_source(
                values,
                record,
                source,
                input_directory,
                binding,
                required_inputs=advance_inputs,
            )
        new_id = str(values.get("new_task_id") or "")
        _, _project = task_directory({**values, "task_id": new_id})
        if new_id == values["task_id"] or latest_task({**values, "task_id": new_id}):
            raise ValueError("new_task_identity_required")
        from project_layout import next_stage_paths

        paths = next_stage_paths(values, values, "static" if next_stage == "static" else "phonon")
        destination = Path(paths["workdir"])
        if destination.exists() or destination.is_symlink():
            raise ValueError("stage_destination_exists")
        updates = dict(values.get("stage_incar_overrides") or {})
        incar_bytes = (input_directory / "INCAR").read_bytes()
        if (
            hashlib.sha256(incar_bytes).hexdigest()
            != assessment["input_sha256"][str(input_directory / "INCAR")]
        ):
            raise ValueError("assessed_stage_parameters_changed")
        incar = incar_values(render_incar_stage(incar_bytes.decode("utf-8"), updates))
        required = (
            {"IBRION": "-1", "NSW": "0", "ISTART": "0", "ICHARG": "2"}
            if next_stage == "static"
            else {"IBRION": "5", "NFREE": "2", "ISTART": "0", "ICHARG": "2"}
        )
        if any(incar.get(key) != value for key, value in required.items()) or (
            next_stage == "frequency"
            and (float(incar.get("POTIM", "0")) <= 0 or int(incar.get("NSW", "0")) < 1)
        ):
            raise ValueError("explicit_stage_incar_parameters_required")
        annotated_incar = render_annotated_incar(
            incar,
            task_family=next_stage,
            parameter_reasons=values.get("parameter_reasons"),
            source="inherited",
            parameter_sources={name.upper(): "explicit" for name in updates},
            vasp_version=values.get("vasp_version"),
        )
        missing = list(missing_task_parameter_reasons(incar, values.get("parameter_reasons")))
        if missing and values.get("execute") is True:
            return {
                "status": "blocked",
                "blockers": ["missing_incar_parameter_reasons"],
                "assessment": assessment,
                "incar_preview": annotated_incar,
                "missing_incar_parameter_reasons": missing,
                "submission_performed": False,
            }
        geometry = source / "CONTCAR" if previous_stage == "relax" else input_directory / "POSCAR"
        data = {
            "POSCAR": geometry.read_bytes(),
            "INCAR": annotated_incar.encode("utf-8"),
            "KPOINTS": (input_directory / "KPOINTS").read_bytes(),
        }
        if hashlib.sha256(data["POSCAR"]).hexdigest() != assessment["input_sha256"][str(geometry)]:
            raise ValueError("assessed_stage_geometry_changed")
        if binding is not None and hashlib.sha256(
            data["KPOINTS"]
        ).hexdigest() != original_input_digest(record, "KPOINTS"):
            raise ValueError("upstream_input_identity_changed:KPOINTS")
        for name in ("KPOINTS", "POTCAR"):
            identity = record.get("input_identity", {}).get(name, {})
            path = input_directory / name
            if (
                path.is_file()
                and identity.get("sha256")
                and hashlib.sha256(path.read_bytes()).hexdigest() != identity["sha256"]
            ):
                raise ValueError("upstream_input_identity_changed:" + name)
        sources = {}
        remote_parent_workdir = str(values.get("remote_workdir") or "").rstrip("/")
        reuse_remote_potcar = (
            binding is not None
            and str(values.get("backend") or "remote").lower() != "local"
            and bool(remote_parent_workdir)
        )
        if (input_directory / "POTCAR").is_file() and not reuse_remote_potcar:
            data["POTCAR"] = (input_directory / "POTCAR").read_bytes()
        elif remote_parent_workdir:
            sources["POTCAR"] = remote_parent_workdir + "/POTCAR"
        else:
            raise ValueError("continuation_potcar_source_unavailable")
        remote = str(paths.get("remote_workdir") or "")
        scoped_paths(values, remote)
        next_values = {
            key: values[key]
            for key in (
                "project_root",
                "engine",
                "backend",
                "target",
                "remote_root",
                "resources",
                "module",
                "executable",
                "launcher",
                "mpi_type",
                "mpi_library",
                "project_lease_path",
                "lease_id",
                "scientific_spec",
                "authorized_nodes",
                "background_monitor",
                "codex_thread_id",
                "monitor_max_seconds",
                "monitor_poll_seconds",
                "monitor_options",
            )
            if key in values
        }
        next_values.update(
            task_id=new_id,
            display_name=paths["display_name"],
            remote_name=paths.get("remote_name"),
            task_family="static" if next_stage == "static" else "phonon",
            workdir=str(destination),
            local_bundle_dir=str(destination),
            remote_workdir=remote,
            remote_input_sources=sources,
            execute=values.get("execute") is True,
        )
        if binding is not None:
            potential_digest = original_input_digest(record, "POTCAR")
            if "POTCAR" in data:
                if hashlib.sha256(data["POTCAR"]).hexdigest() != potential_digest:
                    raise ValueError("upstream_input_identity_changed:POTCAR")
            else:
                next_values["expected_remote_hashes"] = {"POTCAR": potential_digest}
        if arguments.get("scheduler_dependency") is not None:
            next_values["scheduler_dependency"] = arguments["scheduler_dependency"]
        elif record.get("job_ids") and not record.get("scheduler_terminal_confirmed"):
            next_values["scheduler_dependency"] = "afterok:" + ":".join(record["job_ids"])
        revalidate_science_source(
            values,
            record,
            source,
            input_directory,
            binding,
            required_inputs=advance_inputs,
            assessment_hashes=assessment["input_sha256"],
            outcar_sha256=assessment["summary"]["source_sha256"],
        )
        if values.get("execute") is not True:
            return {
                "status": "planned",
                "assessment": assessment,
                "next_task": next_values,
                "incar_preview": annotated_incar,
                "missing_incar_parameter_reasons": missing,
                "submission_performed": False,
            }
        destination.mkdir(parents=True, exist_ok=False)
        for name, content in data.items():
            write_new_bytes(destination / name, content)
        save_task_event(
            next_values, action="prepare", result={"status": "stage_inputs_prepared", "job_ids": [],
                "lineage": {"parent_task_id": values["task_id"], "parent_calculation_id": record.get("calculation_id"),
                            "reason": "stage_transition:" + next_stage}}
        )
        result = {
            "status": "stage_inputs_prepared",
            "assessment": assessment,
            "next_task": next_values,
            "submission_performed": False,
        }
        if values.get("submit_next") is True:
            if not self.facade:
                raise ValueError("project_facade_not_available")
            preparation = self.facade["prepare"](next_values)
            result["preparation"] = preparation
            if preparation.get("status", "").lower() in {"blocked", "block", "failed", "error"}:
                result["status"] = "blocked"
                return result
            submission = self.facade["submit"](next_values)
            result.update(
                status=submission.get("status"),
                submission=submission,
                submission_performed=bool(submission.get("submit_executed")),
            )
        return result

    def batch(self, arguments):
        if arguments.get("submission_mode") == "array":
            from project_array import submit_project_array

            return submit_project_array(arguments, self.executor, self.facade)
        tasks = arguments.get("tasks") or []
        if not self.facade or not 1 <= len(tasks) <= 100:
            raise ValueError("bounded_task_batch_required")
        failure_policy = arguments.get("failure_policy", "isolate")
        if failure_policy not in {"stop", "isolate"}:
            raise ValueError("batch_failure_policy_invalid")
        ids, paths = set(), set()
        for task in tasks:
            if (
                task.get("task_id") in ids
                or task.get("remote_workdir") in paths
                or not task.get("task_id")
                or not task.get("remote_workdir")
            ):
                raise ValueError("batch_independent_task_directories_required")
            ids.add(task["task_id"])
            paths.add(task["remote_workdir"])
        outcomes = []
        for task in tasks:
            values = {
                **arguments,
                **task,
                "execute": arguments.get("execute") is True,
                "engine": "vasp",
            }
            values.pop("tasks", None)
            outcome = {"task_id": task["task_id"]}
            outcomes.append(outcome)
            try:
                _, record = hydrate_task(values)
                if record and record.get("submission_uncertain"):
                    outcome.update(
                        status="blocked", blockers=["submission_uncertain_reconcile_required"],
                    )
                elif record and record.get("job_ids"):
                    # Keep the facade's identity/configuration checks on retry;
                    # it owns confirmed submission reuse and never needs a new prepare.
                    outcome["submission"] = self.facade["submit"](values)
                    outcome["status"] = outcome["submission"].get("status", "unknown")
                else:
                    preparation = self.facade["prepare"](values)
                    outcome["preparation"] = preparation
                    if preparation.get("status", "").lower() in {"blocked", "block", "failed", "error"}:
                        outcome["status"] = "blocked"
                    else:
                        outcome["submission"] = self.facade["submit"](values)
                        outcome["status"] = outcome["submission"].get("status", "unknown")
            except (OSError, TypeError, ValueError) as exc:
                outcome.update(status="blocked", blockers=[str(exc) or "batch_item_failed"])
            if outcome.get("status", "").lower() in {"blocked", "block", "failed", "error", "uncertain", "unknown"} and failure_policy == "stop":
                break
        ok = len(outcomes) == len(tasks) and all(
            "submission" in row
            and row["submission"].get("status", "").lower()
            not in {"blocked", "block", "failed", "error", "uncertain", "unknown", ""}
            for row in outcomes
        )
        return {
            "status": "completed" if ok else "partial" if failure_policy == "isolate" else "blocked",
            "tasks": outcomes,
            "failure_policy": failure_policy,
            "retry_permitted": False,
            "batch_is_native_slurm_array": False,
        }

    def free_energy(self, arguments):
        from chem_compute_vasp.daily_science import free_energy_components

        return free_energy_components(
            arguments["states"],
            arguments["reference_stoichiometry"],
            method_profile=arguments["method_profile"],
            temperature_k=float(arguments["temperature_k"]),
        )

    def workflow(self, arguments):
        from project_worker import workflow_control

        return workflow_control(arguments)


def project_vasp_tools(executor, *, facade=None):
    actions = _ProjectVaspActions(executor, facade=facade)
    return _project_vasp_action_tools(actions)


def _project_vasp_action_tools(actions):
    tracked_assess = project_task_call(guarded(actions.assess), action_name="assess")
    common = {
        key: {"type": "string"}
        for key in (
            "project_root",
            "task_id",
            "target",
            "remote_root",
            "remote_workdir",
            "job_id",
            "workdir",
            "local_bundle_dir",
            "project_lease_path",
            "lease_id",
            "task_family",
            "launcher",
            "module",
            "executable",
            "mpi_type",
            "mpi_library",
            "scheduler_dependency",
        )
    }
    common.update(
        {
            "execute": {"type": "boolean"},
            "remote_input_sources": {"type": "object"},
            "scientific_spec": {"type": "object"},
            "resources": {"type": "object"},
            "background_monitor": {"type": "boolean"},
            "codex_thread_id": {"type": "string"},
            "monitor_max_seconds": {"type": "integer", "minimum": 60, "maximum": 604800},
            "monitor_poll_seconds": {"type": "integer", "minimum": 15, "maximum": 3600},
            "monitor_options": {"type": "object", "description": "Agent-selected notification_profile, reason, debounce and wake_on for the submitted stage monitor."},
        }
    )
    return [
        ToolSpec(
            "chem_compute_project_workflow",
            "Run bounded detached VASP stage chains or exact queue-backed research plan batches (up to 2000 plans, up to six active adapters). Inspect heartbeat, stage progress and owned compute processes; pause future submissions or drain local operations, stop verified local worker child processes, resume, or stop progression. Cluster cancellation uses project_cancel; local stops recheck UID, worker command/directory, child command, ancestry and process start identity.",
            object_schema(
                {
                    **common,
                    "workflow_id": {"type": "string"},
                    "action": {"type": "string", "enum": ["create", "start", "status", "pause_submissions", "pause_local", "stop_local", "resume", "stop"]},
                    "branches": {"type": "array", "items": {"type": "object"}},
                    "plan_ids": {"type": "array", "minItems": 1, "maxItems": 2000, "items": {"type": "string"}, "description": "Exact existing queue-backed research plans, initialized with execute=true and dispatch_limit=0. Reuses saved stages and submission receipts."},
                    "recipe_batch": {"type": "object", "description": "Explicit recipe_id, shared_inputs and items (each overrides shared recipe inputs). The worker initializes and persists one queued research plan per item before executing stages.", "properties": {
                        "recipe_id": {"type": "string"}, "shared_inputs": {"type": "object"},
                        "research_question": {"type": "string"},
                        "items": {"type": "array", "minItems": 1, "maxItems": 2000, "items": {"type": "object"}},
                    }, "required": ["recipe_id", "items"], "additionalProperties": False},
                    "max_concurrent_plans": {"type": "integer", "minimum": 1, "maximum": 6, "default": 6},
                    "max_seconds": {"type": "integer", "minimum": 1, "maximum": 604800},
                    "poll_seconds": {"type": "integer", "minimum": 1, "maximum": 3600},
                },
                required=["workflow_id"],
            ),
            guarded(actions.workflow),
        ),
        ToolSpec(
            "chem_compute_project_route",
            "Shortest daily calculation route and reusable project context.",
            object_schema({}),
            guarded(actions.route),
        ),
        ToolSpec(
            "chem_compute_project_adopt",
            "Adopt an existing own Slurm job after exact path/owner verification; no execution permission granted.",
            object_schema(
                {
                    **common,
                    "engine": {"type": "string", "enum": ["vasp", "gaussian", "md", "ml"]},
                    "input_hashes": {"type": "object", "description": "Optional complete four-file VASP identity. Each remote input is read back after owner/workdir verification; mismatches name the field and both hashes.", "properties": {name: {"type": "string", "pattern": "^[a-f0-9]{64}$"} for name in INPUTS}, "required": list(INPUTS), "additionalProperties": False},
                },
                required=["task_id", "job_id", "target", "remote_root", "remote_workdir"],
            ),
            guarded(actions.adopt),
        ),
        ToolSpec(
            "chem_compute_project_vasp_assess",
            "Check final electronic/ionic convergence, frozen parent, bonds, hydrogen owners and local frequency corrections using a versioned project method.",
            object_schema(
                {
                    **common,
                    "source_dir": {"type": "string"},
                    "stage": {"type": "string", "enum": ["relax", "static", "frequency"]},
                },
                required=["task_id"],
            ),
            guarded(tracked_assess),
        ),
        ToolSpec(
            "chem_compute_project_advance",
            "Assess collected outputs and prepare/optionally submit the next static or local-frequency stage; failed science never advances.",
            object_schema(
                {
                    **common,
                    "new_task_id": {"type": "string"},
                    "new_remote_workdir": {"type": "string"},
                    "source_dir": {"type": "string"},
                    "stage": {"type": "string", "enum": ["relax", "static"]},
                    "stage_incar_overrides": {"type": "object"},
                    "parameter_reasons": {
                        "type": "object",
                        "additionalProperties": {"type": "string"},
                        "description": "Explicit reasons for the selected INCAR settings in the next stage.",
                    },
                    "vasp_version": {"type": "string"},
                    "submit_next": {"type": "boolean"},
                },
                required=["task_id", "new_task_id"],
            ),
            guarded(actions.advance),
        ),
        ToolSpec(
            "chem_compute_project_batch",
            "Prepare and queue independent project task directories, reuse confirmed task receipts and isolate individual failures; failure_policy=stop halts at the first failure.",
            object_schema(
                {
                    **common,
                    "submission_mode": {"type": "string", "enum": ["independent", "array"]},
                    "failure_policy": {"type": "string", "enum": ["isolate", "stop"], "default": "isolate"},
                    "array_concurrency": {"type": "integer", "minimum": 1},
                    "array_workdir": {"type": "string"},
                    "tasks": {
                        "type": "array",
                        "minItems": 1,
                        "maxItems": 100,
                        "items": {"type": "object"},
                    },
                },
                required=["tasks"],
            ),
            guarded(actions.batch),
        ),
        ToolSpec(
            "chem_compute_project_free_energy",
            "Sum explicit VASP eV static, vibrational and signed reference contributions with method/temperature/evidence checks.",
            object_schema(
                {
                    "states": {"type": "array", "items": {"type": "object"}},
                    "reference_stoichiometry": {"type": "object"},
                    "method_profile": {"type": "string"},
                    "temperature_k": {"type": "number", "exclusiveMinimum": 0},
                },
                required=["states", "reference_stoichiometry", "method_profile", "temperature_k"],
            ),
            guarded(actions.free_energy),
        ),
    ]
