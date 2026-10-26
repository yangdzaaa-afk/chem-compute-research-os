"""Presentation must not turn completion/unknown evidence into scientific success."""

import json

import pytest
from chem_compute_ops.workbench_projection import record_project_operation_result


def record(tmp_path, engine="vasp", analysis=None, **extra):
    result = {"status": "ok", "run_id": "run.1", **extra}
    if analysis is not None:
        result["analysis_result"] = analysis
    path = record_project_operation_result(
        project_root=tmp_path,
        task_id="sample",
        engine=engine,
        action="analyze",
        result=result,
    )
    return json.loads(path.read_text())


def note(payload):
    return payload["tasks"][0]["stages"][0]["result_note"]


def test_md_unknown_statistics_is_information_with_explicit_use_limit(tmp_path):
    payload = record(
        tmp_path,
        "gromacs",
        {"observations": ["xvg observed"]},
        scientific_warnings=[
            "thermodynamic_convergence_not_evaluated",
            "trajectory_sampling_not_qualified",
            "diffusion_or_other_observable_not_claim_ready",
        ],
    )
    assert payload["tasks"][0]["needs_attention"] is False
    result = note(payload)
    assert result["state"] == "observed"
    assert "统计" in " ".join(result["findings"])
    assert "采样" in " ".join(result["next_actions"])
    assert result["source_id"] == "run.1"
    assert result["recorded_at"]
    assert payload["qualification_ceiling"] == "not_qualified"


@pytest.mark.parametrize(
    "warning",
    [
        "vasp_electronic_not_converged",
        "vasp_not_converged",
        "vasp_runtime_error",
        "unrecognized_scientific_issue",
    ],
)
def test_vasp_negative_or_unknown_diagnostic_remains_review(tmp_path, warning):
    payload = record(
        tmp_path,
        analysis={
            "energy_ev": -1,
            "max_force_ev_per_ang": 0.001,
            "convergence": {"status": "converged"},
        },
        scientific_warnings=[warning],
    )
    assert note(payload)["state"] == "review"
    assert payload["tasks"][0]["needs_attention"] is True
    assert warning in [item["code"] for item in note(payload)["diagnostics"]]


def test_gaussian_normal_termination_and_imaginary_frequency_are_conditional(tmp_path):
    payload = record(
        tmp_path,
        "gaussian",
        {"normal_termination": True, "imaginary_frequency_count": 1},
        scientific_warnings=["imaginary_frequencies"],
    )
    result = note(payload)
    assert result["state"] == "review"
    assert "正常终止" in " ".join(result["findings"])
    assert "过渡态" in " ".join(result["next_actions"])
    assert "失败" not in result["summary"]


def test_gaussian_contradictory_termination_is_review_even_without_warning_codes(tmp_path):
    payload = record(tmp_path, "gaussian", {"normal_termination": True, "error_termination": True})
    assert note(payload)["state"] == "review"
    assert "异常终止" in " ".join(note(payload)["findings"])


def test_gaussian_notes_show_observed_conditions_without_replacing_scf_energy(tmp_path):
    payload = record(
        tmp_path,
        "gaussian",
        {
            "normal_termination": True,
            "optimization_completed": True,
            "last_scf_energy_hartree": -1.1175058852,
            "route_metadata": {
                "method": "RHF",
                "basis": "STO-3G",
                "route_line": "#p RHF/STO-3G Freq",
            },
            "route_history": [{"job_keywords": ["Opt", "Freq"]}],
            "charge": 0,
            "multiplicity": 1,
            "frequency_count": 1,
            "thermochemistry_requested": True,
            "conditions": {"temperature_kelvin": 298.15, "pressure_atm": 1.0},
            "thermochemistry": {
                "zero_point_correction_hartree": 0.012487,
                "sum_electronic_thermal_gibbs_hartree": -1.116427,
            },
        },
    )
    result = note(payload)
    text = " ".join(result["findings"])
    for expected in [
        "RHF/STO-3G",
        "电荷: 0",
        "多重度: 1",
        "结构优化",
        "振动频率",
        "298.15 K",
        "1 atm",
        "-1.116427",
        "0.012487",
        "Hartree",
        "2/8",
    ]:
        assert expected in text
    assert payload["figures"][0]["series"][0]["points"][0]["y"] == -1.1175058852
    assert payload["qualification_ceiling"] == "not_qualified"
    assert "仍需" in result["use_limit"]


def test_gaussian_single_point_and_unsafe_metadata_notes(tmp_path):
    payload = record(
        tmp_path,
        "gaussian",
        {
            "normal_termination": True,
            "route_metadata": {
                "method": "<script>bad()</script>",
                "basis": "/private/secret",
                "route_line": "# SP",
            },
            "thermochemistry_requested": False,
            "conditions": {"temperature_kelvin": float("inf")},
            "thermochemistry": {},
        },
    )
    text = " ".join(note(payload)["findings"])
    assert "单点" in text
    assert "secret" not in text and "script" not in text and "inf" not in text
    assert note(payload)["state"] == "observed"


def test_missing_analysis_or_just_small_force_cannot_imply_convergence(tmp_path):
    assert note(record(tmp_path))["state"] == "missing"
    result = note(record(tmp_path, analysis={"energy_ev": -1, "max_force_ev_per_ang": 0.001}))
    assert "收敛证据尚未提供" in " ".join(result["findings"])
    assert "已收敛" not in " ".join(result["findings"])


def test_status_refresh_preserves_notes_and_new_run_does_not_rebind_history(tmp_path):
    record(tmp_path, analysis={"convergence": {"status": "converged"}})

    def update(action, result):
        path = record_project_operation_result(
            project_root=tmp_path, task_id="sample", engine="vasp", action=action, result=result
        )
        return json.loads(path.read_text())

    refreshed = update("status", {"status": "completed"})
    assert note(refreshed)["source_id"] == "run.1"
    assert refreshed["tasks"][0]["current_run_id"] == "run.1"
    new = update("submit", {"status": "submitted", "run_id": "run.2"})
    assert note(new)["source_id"] == "run.1"
    assert new["tasks"][0]["current_run_id"] == "run.2"
    assert new["notice_task_ids"] == ["vasp:sample"]


def test_result_notes_keep_sanitization_and_do_not_consume_untrusted_claims(tmp_path):
    payload = record(
        tmp_path,
        analysis={"publication_ready": True, "details": {"token": "secret"}},
        scientific_warnings=["token=should-not-leak /private/sample"],
    )
    assert "should-not-leak" not in json.dumps(payload)
    assert "/private/sample" not in json.dumps(payload)
    assert payload["qualification_ceiling"] == "not_qualified"


def test_running_or_completed_status_does_not_create_analysis_evidence(tmp_path):
    for status in ("running", "completed"):
        path = record_project_operation_result(
            project_root=tmp_path,
            task_id="sample",
            engine="vasp",
            action="status",
            result={"status": status, "run_id": "run.1"},
        )
        task = json.loads(path.read_text())["tasks"][0]
        assert task["stages"][0]["result_note"] is None
        assert task["needs_attention"] is False


def test_new_run_does_not_inherit_previous_analysis_alarm(tmp_path):
    record(tmp_path, analysis={"convergence": {"status": "not_converged"}})
    path = record_project_operation_result(
        project_root=tmp_path,
        task_id="sample",
        engine="vasp",
        action="submit",
        result={"status": "submitted", "run_id": "run.2"},
    )
    task = json.loads(path.read_text())["tasks"][0]
    assert task["needs_attention"] is False
    assert task["stages"][0]["result_note"]["state"] == "review"
