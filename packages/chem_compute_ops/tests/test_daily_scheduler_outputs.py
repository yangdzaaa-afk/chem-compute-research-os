"""Exercise startup guards after the scheduler has opened its log files."""

from __future__ import annotations

import os
import shlex
import subprocess

import pytest
from chem_compute_ops.daily_execution import submit_daily_script


@pytest.mark.parametrize("existing_output", [None, "vasp.out", "OUTCAR"])
def test_submit_preserves_existing_outputs_and_allows_scheduler_created_logs(tmp_path, existing_output):
    workdir = tmp_path / "run"
    workdir.mkdir()
    if existing_output:
        (workdir / existing_output).write_text("previous output")
    scheduler = tmp_path / "sbatch"
    scheduler.write_text(
        '#!/bin/bash\nset -eu\ncat > submitted.sh\n'
        # Slurm opens these files before executing the guarded batch script.
        'bash submitted.sh >vasp.out 2>vasp.err\nprintf "12345\\n"\n'
    )
    scheduler.chmod(0o755)

    def execute(**request):
        completed = subprocess.run(
            ["bash", "-c", shlex.split(request["remote_command"])[2]],
            capture_output=True, text=True,
            env={**os.environ, "PATH": str(tmp_path) + os.pathsep + os.environ["PATH"]},
        )
        return {"status": "completed" if completed.returncode == 0 else "failed",
                "exit_code": completed.returncode, "stdout": completed.stdout, "stderr": completed.stderr}

    result = submit_daily_script(
        target="fixture", workdir=str(workdir), remote_root=str(tmp_path),
        script=("#!/bin/bash\n#SBATCH --output=vasp.out\n#SBATCH --error=vasp.err\n"
                "set -euo pipefail\nprintf completed > OUTCAR\n"),
        input_hashes={}, protected_outputs=["OUTCAR", "vasp.out", "vasp.err"],
        timeout_seconds=30, executor=execute,
    )
    if existing_output:
        assert result["status"] == "blocked", result
        assert (workdir / existing_output).read_text() == "previous output"
        assert not (workdir / "submitted.sh").exists()
    else:
        assert result["status"] == "submitted", result
        assert (workdir / "OUTCAR").read_text() == "completed"
        assert (workdir / "vasp.err").read_text() == ""
