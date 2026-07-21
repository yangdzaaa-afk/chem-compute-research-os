from __future__ import annotations

from datetime import UTC, datetime

from chem_compute_core.installed_runtime import (
    AliasRetirementState,
    AutomationHeartbeatRequest,
    RuntimeCatalogSnapshot,
    RuntimeFreshnessStatus,
    ToolCatalogEntry,
    compare_runtime_catalogs,
    evaluate_automation_heartbeat,
)

NOW = datetime(2026, 7, 21, 18, 0, tzinfo=UTC)
SHA = "1" * 64


def test_runtime_catalog_detects_missing_and_drift() -> None:
    source = RuntimeCatalogSnapshot(
        source="repository",
        commit="5cb186ce1dba2a18a08c31d475015cc949c28323",
        observed_at=NOW,
        tools=(
            ToolCatalogEntry(
                canonical_name="submit_canonical_vasp_task",
                aliases=("remote_submit_canonical_vasp_task",),
                alias_status=AliasRetirementState.DEPRECATED,
                input_schema_sha256=SHA,
            ),
        ),
    )
    installed = RuntimeCatalogSnapshot(
        source="installed",
        commit="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        observed_at=NOW,
        tools=(
            ToolCatalogEntry(
                canonical_name="submit_canonical_vasp_task",
                aliases=("remote_submit_canonical_vasp_task",),
                alias_status=AliasRetirementState.DEPRECATED,
                input_schema_sha256="2" * 64,
            ),
        ),
    )
    report = compare_runtime_catalogs(source=source, installed=installed)
    assert report.status is RuntimeFreshnessStatus.DRIFT
    assert "submit_canonical_vasp_task" in report.drifted_tools
    assert "installed_commit_mismatch" in report.blockers
    assert report.live_validation_performed is False


def test_runtime_catalog_flags_retired_alias_exposed_as_canonical() -> None:
    source = RuntimeCatalogSnapshot(
        source="repository",
        commit="5cb186ce1dba2a18a08c31d475015cc949c28323",
        observed_at=NOW,
        tools=(
            ToolCatalogEntry(
                canonical_name="submit_canonical_vasp_task",
                aliases=("remote_submit_canonical_vasp_task",),
                alias_status=AliasRetirementState.RETIRED,
                input_schema_sha256=SHA,
            ),
        ),
    )
    installed = RuntimeCatalogSnapshot(
        source="installed",
        commit=source.commit,
        observed_at=NOW,
        tools=(
            source.tools[0],
            ToolCatalogEntry(
                canonical_name="remote_submit_canonical_vasp_task",
                aliases=(),
                alias_status=AliasRetirementState.CANONICAL,
                input_schema_sha256=SHA,
            ),
        ),
    )

    report = compare_runtime_catalogs(source=source, installed=installed)

    assert report.status is RuntimeFreshnessStatus.DRIFT
    assert "remote_submit_canonical_vasp_task" in report.retired_aliases_still_primary
    assert "retired_aliases_still_primary" in report.blockers


def test_automation_heartbeat_requires_ledger_alignment() -> None:
    aligned = evaluate_automation_heartbeat(
        AutomationHeartbeatRequest(
            automation_id="codex.heartbeat.v1",
            observed_at=NOW,
            active_task_keys=("task.1", "task.2"),
            ledger_active_task_keys=("task.1", "task.2"),
            source_commit="5cb186ce1dba2a18a08c31d475015cc949c28323",
        )
    )
    assert aligned.status == "aligned"
    assert aligned.discovered_task_keys == ("task.1", "task.2")

    blocked = evaluate_automation_heartbeat(
        AutomationHeartbeatRequest(
            automation_id="codex.heartbeat.v1",
            observed_at=NOW,
            active_task_keys=("task.ghost",),
            ledger_active_task_keys=("task.1",),
            source_commit="5cb186ce1dba2a18a08c31d475015cc949c28323",
        )
    )
    assert blocked.status == "blocked"
    assert "task.ghost" in blocked.unknown_task_keys
    assert "task.1" in blocked.missing_ledger_task_keys
    assert blocked.live_cluster_action is False
