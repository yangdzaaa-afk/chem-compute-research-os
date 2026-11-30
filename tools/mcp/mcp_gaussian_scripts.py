"""Gaussian scripts over existing execution ports."""
from __future__ import annotations

from pathlib import Path

from chem_mcp_shared import JsonDict
from mcp_gaussian_resources import gaussian_submit_resource_policy
from mcp_operation_values import optional_string as optional_string
from mcp_operation_values import positive_int as positive_int
from mcp_operation_values import quote_linux as quote_linux
from mcp_operation_values import quote_linux_args as quote_linux_args


def build_gaussian_submit_runtime(
    arguments: JsonDict, node_strategy: JsonDict, *, family: str
) -> JsonDict:
    resources = dict(arguments.get("resources") or {})
    policy = gaussian_submit_resource_policy(family)
    cpus = positive_int((node_strategy.get("candidates") or [{}])[0].get("cpus"), default=32)
    cpus_per_task = positive_int(resources.get("slurm_allocated_cpus"), default=0)
    if cpus_per_task <= 0:
        cpus_per_task = positive_int(resources.get("cpus_per_task"), default=0)
    if cpus_per_task <= 0:
        cpus_per_task = positive_int(resources.get("cpus"), default=cpus)
    nprocshared = positive_int(resources.get("gaussian_nprocshared"), default=0)
    if nprocshared <= 0:
        nprocshared = positive_int(resources.get("nprocshared"), default=cpus_per_task)
    return {
        "nodes": positive_int(resources.get("nodes"), default=1),
        "ntasks": positive_int(resources.get("ntasks"), default=1),
        "cpus_per_task": cpus_per_task,
        "walltime": str(
            resources.get("walltime") or resources.get("time") or policy["default_walltime"]
        ),
        "nodelist": optional_string(
            resources.get("nodelist") or resources.get("req_node_list") or resources.get("node")
        ),
        "memory": str(resources.get("memory") or resources.get("mem") or ""),
        "mem_per_cpu": str(resources.get("mem_per_cpu") or ""),
        "exclusive": bool(resources.get("exclusive", False)),
        "nprocshared": nprocshared,
        "partition": optional_string(resources.get("partition")),
        "account": optional_string(resources.get("account")),
        "qos": optional_string(resources.get("qos")),
        "constraint": optional_string(resources.get("constraint")),
        "reservation": optional_string(resources.get("reservation")),
        "dependency": optional_string(resources.get("dependency")),
        "gres": optional_string(resources.get("gres")),
        "licenses": optional_string(resources.get("licenses")),
        "mail_user": optional_string(resources.get("mail_user")),
        "mail_type": optional_string(resources.get("mail_type")),
        "export": optional_string(resources.get("export")),
        "nice": resources.get("nice"),
        "comment": optional_string(resources.get("comment")),
        "output": optional_string(resources.get("output")) or "gaussian.%j.out",
        "error": optional_string(resources.get("error")) or "gaussian.%j.err",
        "resource_policy": policy,
    }


def gaussian_scratch_root_shell_expr(scratch_root: str) -> str:
    text = scratch_root.strip()
    if text == "~":
        return '"$HOME"'
    for prefix in ["$HOME/", "${HOME}/", "~/"]:
        if text.startswith(prefix):
            suffix = text[len(prefix) :]
            return '"$HOME/' + suffix.replace('"', '\\"') + '"'
    return quote_linux(text)


def render_gaussian_slurm_script(
    *,
    workdir: str,
    input_file: str,
    log_file: str,
    job_name: str,
    partition: str,
    node: str,
    runtime: JsonDict,
    module: str,
    executable: str,
    scratch_root: str,
    checkpoint_output_dir: str | None = None,
) -> str:
    memory_line = [f"#SBATCH --mem={runtime['memory']}"] if runtime.get("memory") else []
    mem_per_cpu_line = (
        [f"#SBATCH --mem-per-cpu={runtime['mem_per_cpu']}"] if runtime.get("mem_per_cpu") else []
    )
    exclusive_line = ["#SBATCH --exclusive"] if runtime.get("exclusive") else []
    optional_lines = []
    for key, directive in [
        ("account", "account"),
        ("qos", "qos"),
        ("constraint", "constraint"),
        ("reservation", "reservation"),
        ("dependency", "dependency"),
        ("gres", "gres"),
        ("licenses", "licenses"),
        ("mail_user", "mail-user"),
        ("mail_type", "mail-type"),
        ("export", "export"),
        ("comment", "comment"),
    ]:
        if runtime.get(key):
            optional_lines.append(f"#SBATCH --{directive}={runtime[key]}")
    if runtime.get("nice") is not None:
        optional_lines.append(f"#SBATCH --nice={runtime['nice']}")
    finalize_lines = (
        [
            f"mkdir -p {quote_linux(checkpoint_output_dir)}",
            "finalize_gaussian() {",
            "  status=$?",
            (
                "  checkpoint_name=$(sed -n "
                "'/^[[:space:]]*%[cC][hH][kK][[:space:]]*=/{"
                "s/^[^=]*=[[:space:]]*//;p;q;}' "
                f"{quote_linux(input_file)})"
            ),
            '  case "$checkpoint_name" in',
            '    ""|/*|*/*|*..*) ;;',
            "    *)",
            '      checkpoint_path="$checkpoint_name"',
            (
                '      if [ -f "$checkpoint_path" ]; then mv -f -- "$checkpoint_path" '
                f"{quote_linux(checkpoint_output_dir.rstrip('/') + '/')}; fi"
            ),
            "      ;;",
            "  esac",
            '  rm -rf "$GAUSS_SCRDIR"',
            '  exit "$status"',
            "}",
            "trap finalize_gaussian EXIT",
        ]
        if checkpoint_output_dir
        else ["trap 'rm -rf \"$GAUSS_SCRDIR\"' EXIT"]
    )
    return "\n".join(
        [
            "#!/usr/bin/env bash",
            f"#SBATCH --job-name={job_name}",
            f"#SBATCH --partition={partition}",
            f"#SBATCH --nodes={runtime['nodes']}",
            f"#SBATCH --ntasks={runtime['ntasks']}",
            f"#SBATCH --cpus-per-task={runtime['cpus_per_task']}",
            f"#SBATCH --nodelist={node}",
            f"#SBATCH --chdir={workdir}",
            f"#SBATCH --time={runtime['walltime']}",
            *memory_line,
            *mem_per_cpu_line,
            *exclusive_line,
            *optional_lines,
            f"#SBATCH --output={runtime['output']}",
            f"#SBATCH --error={runtime['error']}",
            "set -euo pipefail",
            f"cd {quote_linux(workdir)}",
            f"test -s {quote_linux(input_file)}",
            f"module load {quote_linux(module)}",
            f"export GAUSS_SCRDIR={gaussian_scratch_root_shell_expr(scratch_root)}/$USER/$SLURM_JOB_ID",
            'mkdir -p "$GAUSS_SCRDIR"',
            *finalize_lines,
            f"{quote_linux(executable)} < {quote_linux(input_file)} > {quote_linux(log_file)}",
            "",
        ]
    )


def build_gaussian_sbatch_command(
    *,
    workdir: str,
    script_path: str,
    node: str,
    partition: str,
    runtime: JsonDict,
    job_name: str,
) -> str:
    args = [
        "sbatch",
        f"--chdir={workdir}",
        f"--nodelist={node}",
        "-p",
        partition,
        "-N",
        str(runtime["nodes"]),
        "-n",
        str(runtime["ntasks"]),
        f"--cpus-per-task={runtime['cpus_per_task']}",
    ]
    if runtime.get("memory"):
        args.append(f"--mem={runtime['memory']}")
    if runtime.get("mem_per_cpu"):
        args.append(f"--mem-per-cpu={runtime['mem_per_cpu']}")
    if runtime.get("exclusive"):
        args.append("--exclusive")
    for key, option in [
        ("account", "--account"),
        ("qos", "--qos"),
        ("constraint", "--constraint"),
        ("reservation", "--reservation"),
        ("dependency", "--dependency"),
        ("gres", "--gres"),
        ("licenses", "--licenses"),
        ("mail_user", "--mail-user"),
        ("mail_type", "--mail-type"),
        ("export", "--export"),
        ("comment", "--comment"),
    ]:
        if runtime.get(key):
            args.append(f"{option}={runtime[key]}")
    if runtime.get("nice") is not None:
        args.append(f"--nice={runtime['nice']}")
    args.extend(["-J", job_name, script_path])
    return quote_linux_args(args)


def gaussian_scheduler_script(
    *,
    scheduler: str,
    job_name: str,
    module: str,
    input_file: str,
    runtime: JsonDict | None = None,
    partition: str | None = None,
    node: str | None = None,
    executable: str = "g16",
    scratch_root: str = "$HOME/gaussian_scratch",
) -> str:
    if scheduler == "slurm":
        runtime = runtime or {
            "nodes": 1,
            "ntasks": 1,
            "cpus_per_task": 1,
            "walltime": "00:10:00",
            "memory": "",
            "exclusive": False,
            "output": "gaussian.%j.out",
            "error": "gaussian.%j.err",
        }
        return render_gaussian_slurm_script(
            workdir="$SLURM_SUBMIT_DIR",
            input_file=input_file,
            log_file=f"{Path(input_file).stem}.log",
            job_name=job_name,
            partition=partition or str(runtime.get("partition") or "compute"),
            node=node or "",
            runtime=runtime,
            module=module,
            executable=executable,
            scratch_root=scratch_root,
        )
    return "\n".join(
        [
            "#!/usr/bin/env bash",
            f"#PBS -N {job_name}",
            "#PBS -l nodes=1:ppn=1",
            "#PBS -l walltime=00:10:00",
            "set -euo pipefail",
            'cd "$PBS_O_WORKDIR"',
            f"module load {module}",
            f"g16 < {input_file} > {Path(input_file).stem}.log",
            "",
        ]
    )
