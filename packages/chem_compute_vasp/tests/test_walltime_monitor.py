from __future__ import annotations

import pytest
from chem_compute_vasp.walltime_monitor import (
    assess_walltime_budget,
    last_electronic_loop_seconds,
    parse_slurm_duration,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("01:02:03", 3723),
        ("2-03:04:05", 183845),
        ("90:00", 5400),
        ("UNLIMITED", None),
        ("00:00:00", None),
        ("Partition_Limit", None),
        ("1-24:00:00", None),
        ("00:61:00", None),
    ],
)
def test_parse_slurm_duration_is_strict(raw: str, expected: int | None) -> None:
    assert parse_slurm_duration(raw) == expected


def test_last_electronic_loop_ignores_malformed_and_nonfinite_values() -> None:
    text = "\n".join(
        [
            "LOOP: cpu time 2.0: real time 3.5",
            "LOOP: cpu time 2.0: real time nan",
            "LOOP: cpu time 2.0: real time 0.0",
        ]
    )
    assert last_electronic_loop_seconds(text) == 3.5
    assert last_electronic_loop_seconds("DAV: 1") is None
    assert last_electronic_loop_seconds(
        "LOOP+: cpu time 4607.8382: real time 4637.6330"
    ) is None


def test_assess_walltime_budget_flags_only_insufficient_remaining_time() -> None:
    job = {
        "JobState": "RUNNING",
        "TimeLimit": "01:00:00",
        "RunTime": "00:59:00",
    }
    outcar_tail = "LOOP: cpu time 8.0: real time 8.0"

    risk = assess_walltime_budget(job, outcar_tail, minimum_electronic_loops=10)
    assert risk == {
        "status": "risk",
        "reason": "minimum_electronic_loops_exceed_remaining_walltime",
        "minimum_electronic_loops": 10,
        "last_loop_seconds": 8.0,
        "required_seconds": 80.0,
        "remaining_seconds": 60,
    }

    within_budget = assess_walltime_budget(
        {**job, "RunTime": "00:40:00"},
        outcar_tail,
        minimum_electronic_loops=10,
    )
    assert within_budget["status"] == "within_budget"


@pytest.mark.parametrize(
    ("job", "tail", "reason"),
    [
        ({"JobState": "COMPLETED", "TimeLimit": "01:00:00", "RunTime": "00:59:00"}, "LOOP: cpu time 8: real time 8", "job_not_running"),
        ({"JobState": "RUNNING", "TimeLimit": "UNLIMITED", "RunTime": "00:10:00"}, "LOOP: cpu time 8: real time 8", "finite_slurm_time_unavailable"),
        ({"JobState": "RUNNING", "TimeLimit": "01:00:00", "RunTime": "00:10:00"}, "DAV: 1", "outcar_loop_timing_unavailable"),
    ],
)
def test_assess_walltime_budget_returns_unknown_without_required_evidence(
    job: dict[str, str], tail: str, reason: str
) -> None:
    result = assess_walltime_budget(job, tail)
    assert result == {"status": "unknown", "reason": reason}


def test_assess_walltime_budget_rejects_unbounded_loop_count() -> None:
    with pytest.raises(ValueError, match="walltime_minimum_electronic_loops_out_of_range"):
        assess_walltime_budget({}, "", minimum_electronic_loops=101)
