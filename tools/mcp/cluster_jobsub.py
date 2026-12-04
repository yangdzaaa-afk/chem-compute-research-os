"""Use the live cluster jobsub catalog and preserve its generated submission files."""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import shlex
import uuid
from pathlib import Path, PurePosixPath

from chem_mcp_shared import JsonDict, quote_linux
from servers.adsorption_policy_schema import adsorption_policy_schema_properties

JOBSUB_SCHEMA = {
    "type": "object",
    "description": "Use the cluster's jobsub template generator before sbatch. Omit to use the configured profile for this target, if any. Explicit Slurm resources are passed to sbatch while the generated file is preserved.",
    "properties": {
        "command": {"type": "string", "default": "jobsub"},
        "software": {"type": "string", "description": "Software ID from the live jobsub --list output."},
        "version": {"type": "string", "minLength": 1},
        "variant": {"type": "string", "description": "Variant ID from the live catalog. Omit for software without variants."},
        "task": {"type": "integer", "minimum": 1},
    },
    "required": ["version"],
    "additionalProperties": False,
}

JOBSUB_TOOL_PROPERTIES = {
    **{key: value for key, value in adsorption_policy_schema_properties().items() if key.startswith("adsorption_")},
    "task_id": {"type": "string"},
    "run_id": {"type": "string"},
    "target": {"type": "string"},
    "action": {"type": "string", "enum": ["help", "list", "preview", "generate", "submit"]},
    "jobsub": {**JOBSUB_SCHEMA, "required": []},
    "command": {"type": "string", "default": "jobsub"},
    "batch_answers": {"type": "array", "items": {"type": "string"}, "description": "Native --batch menu answers, one entry per prompt. The explicit job_name bypasses the final name prompt."},
    "job_name": {"type": "string"},
    "workdir": {"type": "string"},
    "remote_root": {"type": "string"},
    "project_root": {"type": "string"},
    "project_lease_path": {"type": "string"},
    "lease_id": {"type": "string"},
    "resources": {
        "type": "object",
        "description": "Optional sbatch resource overrides. Omitted values come from the live generated script.",
        "properties": {
            **{key: {"type": "integer", "minimum": 1} for key in ("nodes", "ntasks", "cpus_per_task")},
            "gpus": {"type": "integer", "minimum": 0},
            **{key: {"type": "string"} for key in ("partition", "walltime", "mem")},
            "exclusive": {"type": "boolean"},
            "exclude_nodes": {"type": "array", "items": {"type": "string"}},
        },
        "additionalProperties": False,
    },
    "input_hashes": {"type": "object", "additionalProperties": {"type": "string", "pattern": "^[a-f0-9]{64}$"}, "description": "Relative input file names and SHA-256 values. Required for submit."},
    "protected_outputs": {"type": "array", "items": {"type": "string"}},
    "script_arguments": {"type": "array", "items": {"type": "string"}, "description": "Positional arguments passed after the generated script, for example a CP2K input filename."},
    "scheduler_dependency": {"type": "string"},
    "expected_script_sha256": {"type": "string", "pattern": "^[a-f0-9]{64}$"},
    "force": {"type": "boolean", "default": False, "description": "Pass --force to jobsub to replace its generated script and do.pbs inside this task directory."},
    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300},
}


def resolve_jobsub_profile(arguments: JsonDict, target: str) -> JsonDict | None:
    profile = arguments.get("jobsub")
    if profile is None:
        configured = json.loads(os.environ.get("CHEM_COMPUTE_VASP_JOBSUB_PROFILES") or "{}")
        if not isinstance(configured, dict):
            raise ValueError("jobsub_target_profiles_invalid")
        profile = configured.get(target)
    if profile is None:
        return None
    if not isinstance(profile, dict) or set(profile) - set(JOBSUB_SCHEMA["properties"]):
        raise ValueError("jobsub_profile_invalid")
    resolved = {"command": "jobsub", "software": "vasp-cpu", **profile}
    if any(not isinstance(value, str) for key, value in resolved.items() if key != "task"):
        raise ValueError("jobsub_profile_invalid")
    if (
        any(not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.+-]*", resolved[key])
            for key in ("software", "version", "variant") if key in resolved)
        or not resolved.get("version")
        or ("task" in resolved and (type(resolved["task"]) is not int or resolved["task"] < 1))
        or not re.fullmatch(r"(?:/[A-Za-z0-9_.+-]+)+|[A-Za-z0-9_][A-Za-z0-9_.+-]*", str(resolved["command"]))
    ):
        raise ValueError("jobsub_profile_invalid")
    return resolved


def plan_jobsub_submission(
    profile: JsonDict, *, target: str, family: str, job_name: str,
    resources: JsonDict, excluded_nodes: list[str], timeout_seconds: int, executor,
    batch_answers: list[str] | None = None, force: bool = False,
) -> JsonDict:
    argv = [profile.get("command", "jobsub")]
    stdin = ""
    if batch_answers is not None:
        if any(not isinstance(answer, str) or any(c in answer for c in "\r\n\x00") for answer in batch_answers):
            raise ValueError("jobsub_batch_answers_invalid")
        argv.append("--batch")
        stdin = "\n".join(batch_answers) + "\n"
    task = profile.get("task", 2 if family == "neb" else 1 if family else None)
    if task is not None:
        argv.extend(["--task", str(task)])
    if batch_answers is None and task is None:
        argv.extend(["--task", "3"])
    for key, flag in (("software", "-s"), ("version", "-v"), ("variant", "-k")):
        if profile.get(key):
            argv.extend([flag, profile[key]])
    if resources.get("partition"):
        argv.extend(["-p", resources["partition"]])
    argv.extend(["-J", job_name])
    if force:
        argv.append("--force")
    preview = jobsub_command([*argv, "--dry-run"], stdin)
    execution = executor(
        target=target,
        remote_command="bash -lc " + quote_linux(preview),
        timeout_seconds=timeout_seconds,
        tool_id="jobsub-preview",
        side_effect_level="P3_remote_probe",
    )
    script = str(execution.get("stdout") or "")
    if execution.get("status") != "completed" or not script.startswith("#!") or "\n" not in script:
        return {"status": "blocked", "blockers": ["jobsub_preview_failed"], "execution": execution}
    selected = re.search(r"\[jobsub\].* 软件=(\S+) 版本=(\S+) 变体=(\S+) 分区=(\S+) 作业名=(\S+)", str(execution.get("stderr") or ""))
    if selected:
        software, version, variant, _partition, selected_job_name = selected.groups()
        profile = {**profile, "software": software, "version": version}
        if variant != "-":
            profile["variant"] = variant
        else:
            profile.pop("variant", None)
        job_name = selected_job_name
    elif batch_answers is not None or "variant" not in profile:
        return {"status": "blocked", "blockers": ["jobsub_selection_metadata_missing"], "execution": execution}
    for value in (profile["software"], profile["version"], profile.get("variant", "unused")):
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.+-]*", value):
            raise ValueError("jobsub_selection_invalid")
    filename = f"jobsub_{profile['software']}_{profile['version']}"
    if profile.get("variant"):
        filename += "_" + profile["variant"]
    filename += ".slurm"
    template_resources = jobsub_script_resources(script)
    effective_resources = {**template_resources, **resources}
    nodes = effective_resources["nodes"]
    ntasks = effective_resources["ntasks"]
    per_node_gpus = re.search(r"^#SBATCH\s+--(gres|gpus-per-node)[=\s]+([^\n]+)", script, re.MULTILINE)
    if per_node_gpus:
        if "gpus" not in resources:
            effective_resources["gpus"] = template_resources["gpus"] * nodes // template_resources["nodes"]
        elif resources["gpus"] % nodes:
            raise ValueError("jobsub_gpu_count_must_match_node_layout")
    options = []
    for key, flag in {
        "partition": "partition", "nodes": "nodes", "ntasks": "ntasks",
        "cpus_per_task": "cpus-per-task", "walltime": "time", "mem": "mem",
        "gpus": "gpus",
    }.items():
        native_value = template_resources.get(key)
        if key == "gpus" and per_node_gpus:
            native_value = template_resources["gpus"] * nodes // template_resources["nodes"]
        if key in resources and resources[key] != native_value:
            if key == "gpus" and per_node_gpus:
                count = resources["gpus"] // nodes
                if per_node_gpus[1] == "gres":
                    native_count = template_resources["gpus"] // template_resources["nodes"]
                    requests = []
                    for request in per_node_gpus[2].split(","):
                        gpu = re.fullmatch(r"(gpu(?::[^,:]+)*):([0-9]+)", request.strip())
                        if gpu:
                            scaled = count * int(gpu[2])
                            if scaled % native_count:
                                raise ValueError("jobsub_gpu_count_must_match_gpu_types")
                            if scaled:
                                requests.append(f"{gpu[1]}:{scaled // native_count}")
                        else:
                            requests.append(request.strip())
                    if count and not native_count:
                        requests.append(f"gpu:{count}")
                    options.append("--gres=" + (",".join(requests) or "none"))
                else:
                    options.append(f"--gpus-per-node={count}")
            else:
                options.append(f"--{flag}={resources[key]}")
    if "ntasks" in resources or "nodes" in resources:
        options.append(f"--ntasks-per-node={math.ceil(ntasks / nodes)}")
    if resources.get("exclusive") is True:
        options.append("--exclusive")
    if excluded_nodes:
        options.append("--exclude=" + ",".join(excluded_nodes))
    return {
        "status": "planned", "profile": profile, "generation_argv": argv,
        "job_name": job_name,
        "messages": str(execution.get("stderr") or ""),
        "batch_stdin": stdin, "force": force,
        "script_filename": filename, "slurm_script": script,
        "script_sha256": hashlib.sha256(script.encode("utf-8")).hexdigest(),
        "sbatch_options": options, "resources": effective_resources,
        "template_resources": template_resources,
    }


def jobsub_generation_guard(plan: JsonDict) -> tuple[str, ...]:
    filename = quote_linux(plan["script_filename"])
    digest = quote_linux(plan["script_sha256"])
    condition = "true" if plan.get("force") else (
        'test ! -e "$jobsub_file" && test ! -L "$jobsub_file" '
        '&& test ! -e do.pbs && test ! -L do.pbs '
        '&& test ! -e jobsub.log && test ! -L jobsub.log'
    )
    return (
        f"jobsub_file={filename}",
        'for file in "$jobsub_file" do.pbs jobsub.log; do',
        '  test ! -L "$file"; if test -e "$file"; then test -f "$file"; fi',
        "done",
        f"if {condition}; then",
        "  " + jobsub_command(plan["generation_argv"], plan.get("batch_stdin", "")) + " >&2",
        "fi",
        'for file in "$jobsub_file" do.pbs jobsub.log; do test ! -L "$file"; test -s "$file"; done',
        f"printf '%s  %s\\n' {digest} \"$jobsub_file\" | sha256sum --status -c -",
        f"printf '%s  %s\\n' {digest} do.pbs | sha256sum --status -c -",
        'for file in "$jobsub_file" do.pbs jobsub.log; do',
        '  printf "CHEM_COMPUTE_JOBSUB_ARTIFACT " >&2; sha256sum -- "$file" >&2',
        "done",
    )


def jobsub_command(argv: list[str], stdin: str = "") -> str:
    command = shlex.join(argv)
    return f"printf %s {quote_linux(stdin)} | {command}" if stdin else command + " </dev/null"


def jobsub_script_resources(script: str) -> JsonDict:
    aliases = {"-N": "nodes", "-n": "ntasks", "-c": "cpus-per-task", "-t": "time", "-p": "partition"}
    options = {}
    for line in script.splitlines():
        if not line.strip() or line.startswith("#!"):
            continue
        if not line.startswith("#"):
            break
        if not line.startswith("#SBATCH"):
            continue
        words = shlex.split(line[len("#SBATCH"):])
        while words:
            flag = words.pop(0)
            key, marker, value = flag.partition("=")
            if not marker and len(key) > 2 and not key.startswith("--"):
                key, value = key[:2], key[2:]
            elif not marker:
                value = words.pop(0) if words and not words[0].startswith("-") else ""
            options[aliases.get(key, key.removeprefix("--"))] = value
    nodes = int(options.get("nodes", 1))
    cpus = int(options.get("cpus-per-task", 1))
    ntasks = int(options.get("ntasks", int(options.get("ntasks-per-node", 1)) * nodes))
    result = {"nodes": nodes, "ntasks": ntasks, "cpus_per_task": cpus}
    if min(nodes, cpus, ntasks) <= 0:
        raise ValueError("jobsub_template_resources_invalid")
    for key, option in (("partition", "partition"), ("walltime", "time"), ("mem", "mem")):
        if option in options:
            result[key] = options[option]
    gpu_count = options.get("gpus")
    if gpu_count:
        result["gpus"] = int(gpu_count.rsplit(":", 1)[-1])
    else:
        if options.get("gpus-per-node"):
            result["gpus"] = int(options["gpus-per-node"].rsplit(":", 1)[-1]) * nodes
        else:
            matches = re.findall(r"(?:^|,)gpu(?::[^,:]+)*:([0-9]+)(?:,|$)", options.get("gres", ""))
            result["gpus"] = sum(int(value) for value in matches) * nodes
    return result


def remote_jobsub(arguments: JsonDict) -> JsonDict:
    """Discover, preview, generate or submit through the cluster's current jobsub."""
    from chem_mcp_shared import normalize_remote_target, run_remote_process
    from daily_execution import active_queue_guard, submit_daily_script
    from servers.authorization import record_project_execution, validate_project_lease_scope

    target = normalize_remote_target(arguments.get("target"))
    action = arguments["action"]
    command = str(arguments.get("command") or (arguments.get("jobsub") or {}).get("command") or "jobsub")
    if not re.fullmatch(r"(?:/[A-Za-z0-9_.+-]+)+|[A-Za-z0-9_][A-Za-z0-9_.+-]*", command):
        raise ValueError("jobsub_command_invalid")
    timeout = int(arguments.get("timeout_seconds") or 120)
    if action in {"list", "help"}:
        execution = run_remote_process(
            target=target,
            remote_command="bash -lc " + quote_linux(jobsub_command([command, "--list" if action == "list" else "--help"])),
            timeout_seconds=timeout, tool_id="jobsub-" + action, side_effect_level="P3_remote_probe",
        )
        text = str(execution.get("stdout") or "")
        entries = []
        if action == "list":
            for line in text.splitlines()[1:]:
                row = line.split(maxsplit=2)
                if len(row) == 3:
                    entries.append({"software": row[0], "version": row[1], "variants": [] if row[2] == "-" else row[2].split()})
        return {
            "status": "ok" if execution.get("status") == "completed" else "failed",
            "target": target, "action": action, "text": text, "catalog": entries,
            "execution": execution, "files_written": False, "submission_performed": False,
        }
    if action not in {"preview", "generate", "submit"}:
        raise ValueError("jobsub_action_invalid")
    workdir = str(arguments.get("workdir") or "")
    name = str(arguments.get("job_name") or PurePosixPath(workdir).name or "jobsub")
    if len(name) > 512 or any(char in name for char in "\r\n\x00"):
        raise ValueError("jobsub_job_name_invalid")
    batch_answers = arguments.get("batch_answers")
    profile = {"command": command, **(arguments.get("jobsub") or {})}
    if batch_answers is None:
        if not profile.get("software"):
            raise ValueError("jobsub_software_required")
        profile = resolve_jobsub_profile({"jobsub": profile}, target)
    resources = dict(arguments.get("resources") or {})
    plan = plan_jobsub_submission(
        profile, target=target, family="", job_name=name, resources=resources,
        excluded_nodes=resources.get("exclude_nodes") or [], timeout_seconds=timeout,
        executor=run_remote_process, batch_answers=batch_answers, force=arguments.get("force") is True,
    )
    if plan.get("blockers"):
        return plan
    expected = arguments.get("expected_script_sha256")
    if expected and expected != plan["script_sha256"]:
        return {"status": "blocked", "blockers": ["jobsub_script_changed"], "plan": plan}
    if action == "preview":
        return {**plan, "status": "preview", "target": target, "files_written": False, "submission_performed": False}

    root = str(arguments.get("remote_root") or "")
    for path in (root, workdir):
        if not path.startswith("/") or ".." in PurePosixPath(path).parts or any(c in path for c in "\r\n\x00"):
            raise ValueError("jobsub_remote_path_invalid")
    if root == "/" or not workdir.startswith(root.rstrip("/") + "/"):
        raise ValueError("jobsub_workdir_outside_project_root")
    hashes = dict(arguments.get("input_hashes") or {})
    protected = list(arguments.get("protected_outputs") or [])
    if action == "submit" and not hashes:
        raise ValueError("jobsub_submit_input_hashes_required")
    for filename in [*hashes, *protected]:
        if not filename or PurePosixPath(filename).is_absolute() or ".." in PurePosixPath(filename).parts or any(c in filename for c in "\r\n\x00"):
            raise ValueError("jobsub_input_or_output_path_invalid")
    if any(not re.fullmatch(r"[a-f0-9]{64}", value) for value in hashes.values()):
        raise ValueError("jobsub_input_hash_invalid")
    software = plan["profile"]["software"]
    engine = {"vasp-cpu": "vasp", "vasp-gpu": "vasp", "cp-vasp": "vasp", "gpumd": "md", "umlps": "ml"}.get(software, software)
    admission = None
    if action == "submit" and engine == "vasp":
        if arguments.get("task_id") and arguments.get("project_root"):
            from project_tasks import hydrate_task

            try:
                hydrated, _ = hydrate_task({**arguments, "target": target, "engine": engine, "remote_workdir": workdir})
                for field in ("adsorption_scientific_policy", "adsorption_scientific_review"):
                    if hydrated.get(field) is not None:
                        arguments = {**arguments, field: hydrated[field]}
            except ValueError as exc:
                return {"status": "blocked", "blockers": [str(exc)], "submission_performed": False}
        if arguments.get("adsorption_scientific_policy") is not None or arguments.get("adsorption_scientific_review") is not None:
            from chem_compute_vasp.adsorption_policy import assess_adsorption_policy
            from servers import vasp

            try:
                snapshot = vasp.vasp_validate_input_set({
                    **arguments, "backend": "remote", "target": target, "workdir": workdir, "remote_root": root,
                })
                if snapshot.get("status") != "ok":
                    raise ValueError("adsorption_policy_input_snapshot_invalid")
                source = (Path(snapshot["snapshot_workdir"]) / "POSCAR").read_bytes()
                source_hash = hashlib.sha256(source).hexdigest()
                metadata = {row["name"]: row for row in (snapshot.get("remote") or {}).get("files", [])}
                if hashes.get("POSCAR") != source_hash or (metadata.get("POSCAR") or {}).get("sha256") != source_hash:
                    raise ValueError("adsorption_policy_final_poscar_hash_mismatch")
                policy = arguments.get("adsorption_scientific_policy")
                parent_path = policy.get("parent_structure_path") if isinstance(policy, dict) else None
                admission = assess_adsorption_policy(
                    source.decode(), policy,
                    parent_poscar=Path(parent_path).read_bytes().decode() if parent_path else None,
                    review=arguments.get("adsorption_scientific_review"),
                )
                if admission["status"] != "PASS":
                    return {"status": "blocked", "blockers": admission["blockers"], "adsorption_scientific_review": admission, "submission_performed": False}
            except (ValueError, TypeError, OSError, KeyError) as exc:
                return {"status": "blocked", "blockers": [str(exc)], "submission_performed": False}
    effective = plan["resources"]
    # Project CPU ceilings include threads as well as MPI ranks.
    authorization_resources = {**effective, "ntasks": effective["ntasks"] * effective["cpus_per_task"]}
    authorization = validate_project_lease_scope(
        arguments, target=target, engine=engine, operation="submit" if action == "submit" else "prepare",
        remote_paths=[workdir], resources=authorization_resources,
    )
    if authorization.get("status") != "authorized":
        return {"status": "blocked", "blockers": authorization.get("blockers", []), "authorization": authorization, "plan": plan}
    record = {
        **arguments, "project_lease_path": authorization["lease_path"], "lease_id": authorization["lease_id"],
        "run_id": arguments.get("run_id") or "jobsub." + uuid.uuid4().hex,
        "target": target, "engine": engine, "operation": "submit" if action == "submit" else "prepare",
        "action": "jobsub_" + action, "task_path": workdir, "remote_paths": [workdir],
        "resources": authorization_resources,
    }
    started = record_project_execution({**record, "event": "started", "status": "started"})
    if started.get("status") != "ok":
        return {"status": "blocked", "blockers": started.get("blockers", []), "execution_record": started}
    try:
        result = submit_daily_script(
            target=target, workdir=workdir, remote_root=root, script=plan["slurm_script"],
            input_hashes=hashes, protected_outputs=protected, timeout_seconds=timeout,
            executor=run_remote_process, reviewed_script_sha256=plan["script_sha256"],
            submission_script_file=plan["script_filename"], script_preparation=jobsub_generation_guard(plan),
            scheduler_options=tuple(plan["sbatch_options"]),
            script_arguments=tuple(arguments.get("script_arguments") or []),
            scheduler_dependency=str(arguments.get("scheduler_dependency") or ""),
            maximum_project_nodes=(authorization.get("resource_limits") or {}).get("max_concurrent_nodes") if action == "submit" else None,
            requested_nodes=effective["nodes"], prepare_only=action == "generate",
            pre_submit_guard=active_queue_guard(workdir) if action == "submit" else (),
        )
    except Exception as error:
        record_project_execution({
            **record, "event": "failed", "status": "failed",
            "result_summary": "jobsub execution failed: " + type(error).__name__,
        })
        raise
    plan["generated_files"] = {
        filename: {"sha256": digest}
        for digest, filename in re.findall(r"^CHEM_COMPUTE_JOBSUB_ARTIFACT ([a-f0-9]{64})  ([^\n]+)$", str((result.get("execution") or {}).get("stderr") or ""), re.MULTILINE)
    }
    finished = record_project_execution({
        **record, "event": "completed" if result["status"] in {"generated", "submitted"} else "failed",
        "status": result["status"], "job_id": result.get("job_id"),
        "result_summary": "jobsub " + software + "/" + plan["profile"]["version"] + " " + plan["script_sha256"],
    })
    return {**result, "target": target, "jobsub": plan, "execution_record": finished, "files_written": bool(plan["generated_files"]),
            **({"adsorption_scientific_review": admission} if admission else {})}
