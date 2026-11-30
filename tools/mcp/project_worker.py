"""Bounded detached daily workflow; all chemistry and mutations use project tools."""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path


def atomic_json(path, value):
    temporary = path.with_name(path.name + "." + uuid.uuid4().hex)
    with temporary.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, allow_nan=False)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


@contextlib.contextmanager
def worker_lock(directory):
    with (directory / "worker.lock").open("a+b") as stream:
        if os.name == "nt":
            import msvcrt

            stream.seek(0)
            stream.write(b"0")
            stream.flush()
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def workflow_directory(arguments):
    from project_tasks import task_directory

    path, _ = task_directory({**arguments, "task_id": arguments["workflow_id"]})
    return path / "workflow"


def source_fingerprint():
    root = Path(__file__).resolve().parent
    digest = hashlib.sha256()
    # Bind all tool and production Python sources, including authorization and parsers.
    repo = root.parents[1]
    for path in sorted([*root.rglob("*.py"), *repo.glob("packages/*/src/**/*.py")]):
        digest.update(str(path.relative_to(repo)).encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def workflow_control(arguments):
    from project_tasks import hydrate_task, task_directory
    from project_vasp import scoped_paths

    directory = workflow_directory(arguments)
    action = arguments.get("action", "status")
    if action in {"create", "start"}:
        from daily_execution import daily_automation_mode

        mode = daily_automation_mode(arguments)
    if action == "create":
        branches = arguments.get("branches") or []
        seconds = arguments.get("max_seconds")
        interval = arguments.get("poll_seconds", 60)
        if (
            not 1 <= len(branches) <= 100
            or type(seconds) is not int
            or not 1 <= seconds <= 604800
            or type(interval) is not int
            or not 1 <= interval <= 3600
        ):
            raise ValueError("bounded_workflow_limits_required")
        rows, seen, task_ids = [], set(), set()
        for branch in branches:
            stages = branch.get("stages") or []
            if not 1 <= len(stages) <= 3:
                raise ValueError("bounded_explicit_stage_plan_required")
            values, record = hydrate_task({**arguments, **branch, "task_id": stages[0]["task_id"]})
            if not record or not record.get("job_ids") or record.get("submission_uncertain"):
                raise ValueError("workflow_requires_confirmed_initial_job")
            context = {
                key: value
                for key, value in values.items()
                if key not in {"branches", "stages", "action"}
            }
            context.update(engine="vasp", backend="remote", execute=True, execution_mode=mode)
            for index, stage in enumerate(stages):
                task_directory({**context, "task_id": stage["task_id"]})
                scoped_paths(context, stage["remote_workdir"])
                if index:
                    from project_layout import run_path

                    run_path(context["remote_root"], stage["remote_workdir"], remote=True)
                identity = (context["target"], stage["remote_workdir"])
                if identity in seen or stage["task_id"] in task_ids:
                    raise ValueError("workflow_stage_directory_reused")
                seen.add(identity)
                task_ids.add(stage["task_id"])
                if stage["stage"] not in {"relax", "static", "frequency"} or (
                    index
                    and stage["stage"]
                    != {"relax": "static", "static": "frequency"}.get(stages[index - 1]["stage"])
                ):
                    raise ValueError("workflow_stage_order_invalid")
                if index and not stage.get("stage_incar_overrides"):
                    raise ValueError("explicit_stage_incar_parameters_required")
            if stages[0]["remote_workdir"] != values["remote_workdir"]:
                raise ValueError("workflow_initial_directory_mismatch")
            rows.append({"context": context, "stages": stages, "index": 0, "status": "waiting"})
        if arguments.get("execute") is not True:
            return {"status": "planned", "branches": rows, "max_seconds": seconds}
        directory.mkdir(parents=True, exist_ok=False)
        plan = {
            "version": 1,
            "branches": rows,
            "created_at": time.time(),
            "deadline": time.time() + seconds,
            "poll_seconds": interval,
            "source_sha256": source_fingerprint(),
            "status": "ready",
        }
        atomic_json(directory / "state.json", plan)
        return {"status": "created", "workflow_dir": str(directory)}
    if not directory.is_dir() or directory.is_symlink():
        raise ValueError("workflow_not_found")
    state = json.loads((directory / "state.json").read_text())
    if action == "status":
        return {"status": "ok", "workflow": state, "stop_requested": (directory / "stop").exists()}
    if arguments.get("execute") is not True:
        return {"status": "planned", "action": action}
    if action == "stop":
        (directory / "stop").touch(exist_ok=True)
        return {"status": "stop_requested", "running_jobs_cancelled": False}
    if action == "start":
        if time.time() >= state["deadline"] or (directory / "stop").exists():
            raise ValueError("workflow_expired_or_stopped")
        # A process holds the same lock for its lifetime; multiple starts cannot submit twice.
        with (directory / "worker.log").open("ab", buffering=0) as log:
            options = (
                {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS}
                if os.name == "nt"
                else {"start_new_session": True}
            )
            child = subprocess.Popen(
                [sys.executable, str(Path(__file__).resolve()), str(directory)],
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=log,
                cwd=directory,
                env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
                **options,
            )
        atomic_json(directory / "process.json", {"pid": child.pid, "started_at": time.time()})
        return {
            "status": "started",
            "pid": child.pid,
            "workflow_dir": str(directory),
            "host_must_remain_running": True,
        }
    raise ValueError("workflow_action_invalid")


def tick(directory, state, facade, task_tools):
    from project_tasks import hydrate_task, latest_task

    if (directory / "stop").exists() or time.time() >= state["deadline"]:
        state["status"] = "stopped" if (directory / "stop").exists() else "expired"
        return state
    for branch in state["branches"]:
        if (directory / "stop").exists() or time.time() >= state["deadline"]:
            break
        if branch["status"] in {"completed", "blocked"}:
            continue
        stages, index = branch["stages"], branch["index"]
        current = stages[index]
        args, record = hydrate_task(
            {
                **{
                    key: value
                    for key, value in branch["context"].items()
                    if key
                    not in {
                        "remote_workdir",
                        "workdir",
                        "job_id",
                        "job_ids",
                        "source_dir",
                        "scheduler_dependency",
                        "scheduler_workdir",
                        "array_task_index",
                        "task_family",
                        "local_bundle_dir",
                        "remote_input_sources",
                        "expected_remote_hashes",
                    }
                },
                "task_id": current["task_id"],
                "execute": True,
            }
        )
        try:
            if branch["status"] == "advancing":
                following = stages[index + 1]
                next_record = latest_task({**args, "task_id": following["task_id"]})
                if (
                    next_record
                    and next_record.get("job_ids")
                    and not next_record.get("submission_uncertain")
                ):
                    branch.update(index=index + 1, status="waiting")
                    continue
                raise ValueError("interrupted_stage_advance_requires_reconciliation")
            observation = task_tools["reconcile"](args)
            states = observation.get("accounting") or {}
            if observation.get("status") != "observed":
                branch["last_observation"] = "unavailable"
                continue
            if not observation.get("scheduler_terminal_confirmed"):
                continue
            if not states or any(
                row.get("state", "").split(" ", 1)[0] != "COMPLETED"
                or row.get("exit_code") != "0:0"
                for row in states.values()
            ):
                raise ValueError("upstream_scheduler_failed")
            if not branch.get("source_dir"):
                from project_layout import allocate_run

                source = Path(allocate_run({k: v for k, v in args.items()
                                            if k not in {"workdir", "local_bundle_dir"}})["local"])
                collected = facade["collect"](
                    {
                        **args,
                        "local_dir": str(source),
                        "artifact_names": ["INCAR", "POSCAR", "KPOINTS", "OUTCAR", "CONTCAR"],
                    }
                )
                if collected.get("status") != "collected":
                    raise ValueError("stage_collection_failed")
                for name in ("INCAR", "POSCAR", "KPOINTS"):
                    expected = record.get("input_identity", {}).get(name, {}).get("sha256")
                    if (
                        not expected
                        or hashlib.sha256((source / name).read_bytes()).hexdigest() != expected
                    ):
                        raise ValueError("collected_input_identity_mismatch:" + name)
                branch["source_dir"] = str(source)
                atomic_json(directory / "state.json", state)
            args.update(source_dir=branch["source_dir"], stage=current["stage"])
            if index == len(stages) - 1:
                result = task_tools["vasp_assess"](args)
                branch.update(
                    status="completed" if result.get("status") == "accepted" else "blocked",
                    result=result,
                )
                continue
            following = stages[index + 1]
            branch["status"] = "advancing"
            atomic_json(directory / "state.json", state)
            if (directory / "stop").exists() or time.time() >= state["deadline"]:
                branch["status"] = "waiting"
                continue
            result = task_tools["advance"](
                {
                    **args,
                    "new_task_id": following["task_id"],
                    "new_remote_workdir": following["remote_workdir"],
                    "stage_incar_overrides": following["stage_incar_overrides"],
                    **{
                        key: following[key]
                        for key in ("parameter_reasons", "vasp_version")
                        if key in following
                    },
                    "submit_next": True,
                }
            )
            branch["last_advance"] = result
            if not result.get("submission_performed"):
                raise ValueError(
                    "stage_advance_not_confirmed:"
                    + str(result.get("blockers", result.get("status")))
                )
            branch.update(index=index + 1, status="waiting")
            branch.pop("source_dir", None)
        except Exception as exc:
            branch.update(status="blocked", error=str(exc))
        state["heartbeat"] = time.time()
        atomic_json(directory / "state.json", state)
    state["status"] = (
        "completed"
        if all(branch["status"] == "completed" for branch in state["branches"])
        else "finished_with_blocks"
        if all(branch["status"] in {"blocked", "completed"} for branch in state["branches"])
        else "running"
    )
    return state


def run(directory):
    # Internal source worker; public control is the project workflow MCP tool.
    repo = Path(__file__).resolve().parents[2]
    for source in repo.glob("packages/*/src"):
        sys.path.insert(0, str(source))
    from mcp_process import run_process, run_remote_process
    from project_host import project_task_tools, shared_project_action

    facade = {
        action: (lambda arguments, action=action: shared_project_action(
            action, arguments, executor=run_remote_process, transfer=run_process
        ))
        for action in ("prepare", "submit", "collect")
    }
    tools = {
        tool.name.removeprefix("chem_compute_project_"): tool.handler
        for tool in project_task_tools(run_remote_process, facade=facade)
    }
    with worker_lock(directory):
        state = json.loads((directory / "state.json").read_text())
        if source_fingerprint() != state["source_sha256"]:
            state.update(status="blocked", error="worker_source_changed")
            atomic_json(directory / "state.json", state)
            return
        while True:
            state = tick(directory, state, facade, tools)
            atomic_json(directory / "state.json", state)
            if state["status"] != "running":
                return
            for _ in range(state["poll_seconds"]):
                if (directory / "stop").exists() or time.time() >= state["deadline"]:
                    break
                time.sleep(1)


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve())
