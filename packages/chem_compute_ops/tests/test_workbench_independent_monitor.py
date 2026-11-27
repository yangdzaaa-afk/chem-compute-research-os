from __future__ import annotations

from datetime import UTC, datetime, timedelta

from chem_compute_core.durable_state import DurableStateKey, DurableStateWriteRequest
from chem_compute_ops.project_file_store import ProjectFileStore
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore
from chem_compute_ops.workbench_monitor import observe_projects
from chem_compute_ops.workbench_service import WorkbenchProject, WorkbenchService


def test_known_jobs_round_robin_reuse_and_deadline_do_not_submit(tmp_path):
    class Application:
        def __init__(self):
            self.observed = []

        def call(self, action, arguments):
            if action == "tasks":
                return {
                    "tasks": [
                        {"task_id": f"t{i}", "job_ids": [str(i)], "status": "running"}
                        for i in range(20)
                    ]
                    + [
                        {"task_id": "no-job"},
                        {
                            "task_id": "legacy",
                            "job_ids": ["999"],
                            "status": "running",
                            "background_monitor": {
                                "monitor_id": "legacy.monitor",
                                "status": "registered",
                            },
                        },
                    ]
                }
            assert action == "status"
            self.observed.append(arguments["task_id"])
            return {"status": "ok", "scheduler_state": "RUNNING"}

    project_root = tmp_path / "project"
    project_root.mkdir()
    evidence = tmp_path / "evidence"
    evidence.mkdir()
    backend = SqliteDurableStateStore(database_path=evidence / "authority.sqlite3")
    application = Application()
    files = ProjectFileStore(project_root, evidence, durable_store=backend)
    project = WorkbenchProject(project_root, files, application)
    service = WorkbenchService(
        [project],
        stores={project.id: backend},
        evidence_root=evidence,
        static_root=project_root,
        monitor_seconds=30,
    )
    observe_projects(service)
    assert len(application.observed) == 16
    observe_projects(service)
    assert len(application.observed) == 20
    assert set(application.observed) == {f"t{i}" for i in range(20)}
    deferred = backend.read(
        DurableStateKey(scope="workbench_monitor", entity_id=project.id + ":legacy")
    )
    assert deferred.payload["status"] == "legacy_monitor_not_adopted"
    # Another service instance shares the existing receipt and does not double SSH traffic.
    service2 = WorkbenchService(
        [project], stores={project.id: backend}, evidence_root=evidence, static_root=project_root
    )
    observe_projects(service2)
    assert len(application.observed) == 20
    key = DurableStateKey(scope="workbench_monitor", entity_id=project.id + ":t0")
    previous = backend.read(key)
    backend.compare_and_set(
        DurableStateWriteRequest(
            key=key,
            schema_ref=previous.schema_ref,
            expected_revision=previous.revision,
            payload={
                **previous.payload,
                "next_poll_at": datetime.now(UTC).isoformat(),
                "deadline": (datetime.now(UTC) - timedelta(seconds=1)).isoformat(),
            },
            recorded_at=datetime.now(UTC),
        )
    )
    service._monitor_offset = 0
    observe_projects(service)
    assert backend.read(key).payload["status"] == "paused_deadline"
    assert len(application.observed) == 20
    service.close()
    service2.close()
