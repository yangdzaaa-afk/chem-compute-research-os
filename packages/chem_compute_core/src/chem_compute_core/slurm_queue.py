"""Slurm queue admission for a bounded project, including jobs from other clients."""

from __future__ import annotations

import re
import shlex


def validate_dependency(value: str) -> str:
    if value and not re.fullmatch(
        r"(?:afterok|afterany):\d+(?:_\d+)?(?::\d+(?:_\d+)?)*(?:,(?:afterok|afterany):\d+(?:_\d+)?(?::\d+(?:_\d+)?)*)*",
        value,
    ):
        raise ValueError("scheduler_dependency_invalid")
    return value


def project_queue_guard(root: str, maximum_nodes: int, requested_nodes: int) -> list[str]:
    """Serialize queue observation and submission; emit a shell $project_dependency.

    Every job except a suffix fitting the remaining budget becomes a dependency.
    Thus this job can overlap only that suffix, even when clients submit at once.
    Python is intentionally 3.6 compatible for older cluster login nodes.
    """
    if not 1 <= requested_nodes <= maximum_nodes:
        raise ValueError("project_concurrency_budget_exceeded")
    program = r"""import os, re, sys
root = os.path.realpath(sys.argv[1]).rstrip('/') or '/'
remaining = int(sys.argv[2]) - int(sys.argv[3])
jobs = []
for line in sys.stdin:
    fields = line.rstrip('\n').split('|')
    if len(fields) != 3:
        raise ValueError('scheduler_queue_row_invalid')
    job, path, nodes = (value.strip() for value in fields)
    actual = os.path.realpath(path)
    if actual != root and not actual.startswith(root.rstrip('/') + '/'):
        continue
    if not re.fullmatch(r'[0-9]+(?:_[0-9]+)?', job) or not nodes.isdigit() or int(nodes) < 1:
        raise ValueError('scheduler_project_job_invalid')
    jobs.append((job, int(nodes)))
jobs.sort(key=lambda row: tuple(int(v) for v in row[0].split('_')))
while jobs and jobs[-1][1] <= remaining:
    remaining -= jobs.pop()[1]
print('afterany:' + ':'.join(row[0] for row in jobs) if jobs else '')
"""
    return [
        'test ! -L "$root/.chem-compute-queue.lock"',
        'exec 9>"$root/.chem-compute-queue.lock"',
        "flock -x -w 30 9",
        'queue=$(squeue --noheader --array --user="$(id -un)" --format="%i|%Z|%D")',
        'project_dependency=$(printf "%s\\n" "$queue" | '
        + "python3 -c "
        + shlex.quote(
            program.replace(
                "for line in sys.stdin:\n",
                "for line in sys.stdin:\n    if not line.strip():\n        continue\n",
            )
        )
        + " "
        + shlex.quote(root)
        + f" {maximum_nodes} {requested_nodes})",
    ]
