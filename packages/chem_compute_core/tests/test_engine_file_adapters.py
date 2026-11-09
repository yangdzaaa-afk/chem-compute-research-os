from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from chem_compute_core.contracts import (
    ArtifactBundle,
    ArtifactReceipt,
    CalculationTask,
    EngineFamily,
    FailureRecord,
    GateStatus,
)
from chem_compute_core.recovery_receipts import (
    build_recovery_proposal,
    evaluate_recovery_action,
)


def engines():
    from chem_compute_gaussian.plugin import GaussianEngine
    from chem_compute_md.plugin import MdEngine
    from chem_compute_ml.plugin import MlEngine
    from chem_compute_vasp.plugin import VaspEngine

    return {"gaussian": GaussianEngine(), "md": MdEngine(), "ml": MlEngine(), "vasp": VaspEngine()}


@pytest.mark.parametrize(
    "family,failure_type",
    [
        ("gaussian", "scf_failure"),
        ("md", "backend_launch_failed"),
        ("vasp", "scf_nonconverged"),
    ],
)
def test_engine_recover_returns_classified_review_only_proposal(family, failure_type):
    plan = engines()[family].recover(
        FailureRecord(
            run_id=f"run.{family}.fixture",
            parent_task_id=f"task.{family}.fixture",
            attempt_id=f"attempt.{family}.fixture.1",
            snapshot_id=f"snapshot.{family}.fixture",
            snapshot_sha256="d" * 64,
            admitted_scopes=(f"/isolated/{family}/recovery-1",),
            failure_type=failure_type,
            message="fixture failure",
        )
    )

    proposal = plan.proposal_receipt
    assert proposal is not None
    assert proposal.parent_task_id == f"task.{family}.fixture"
    assert proposal.parent_run_id == f"run.{family}.fixture"
    assert proposal.parent_attempt_id == f"attempt.{family}.fixture.1"
    assert proposal.admitted_scopes == (f"/isolated/{family}/recovery-1",)
    assert proposal.failure_snapshot_id == f"snapshot.{family}.fixture"
    assert proposal.failure_snapshot_sha256 == "d" * 64
    assert proposal.authorization_required is True
    assert proposal.side_effects_performed is False
    assert plan.gate_result is not None
    assert plan.gate_result.status in {GateStatus.BLOCKED, GateStatus.NOT_APPLICABLE}


def test_recovery_proposal_blocks_when_attempt_budget_is_exactly_exhausted() -> None:
    proposal = build_recovery_proposal(
        parent_task_id="task.parent",
        parent_run_id="run.parent",
        parent_attempt_id="attempt.parent.2",
        failure_class="scf_convergence",
        suggested_action="retry_after_review",
        expected_side_effects=("submit a new authorized attempt",),
        admitted_scopes=("/isolated/recovery/attempt-3",),
        max_attempts=2,
        attempts_used=2,
        correction_budget=1,
        corrections_used=0,
        failure_snapshot_id="snapshot.parent",
        failure_snapshot_sha256="a" * 64,
    )

    decision = evaluate_recovery_action(
        proposal,
        authorization_ref="authorization.parent",
        isolated_scope="/isolated/recovery/attempt-3",
        parent_state="failed",
        failure_snapshot_id="snapshot.parent",
        failure_snapshot_sha256="a" * 64,
        snapshot_fresh=True,
        attempts_used=2,
        corrections_used=0,
        new_attempt_id="attempt.parent.3",
        prior_attempt_ids=("attempt.parent.1", "attempt.parent.2"),
        parent_task_id="task.parent",
        parent_run_id="run.parent",
        parent_attempt_id="attempt.parent.2",
    )

    assert "recovery_attempt_limit_reached" in proposal.blockers
    assert decision.status == "blocked"
    assert "recovery_attempt_limit_reached" in decision.blockers


def receipt(path):
    raw = path.read_bytes()
    return ArtifactReceipt(
        artifact_id=path.name,
        uri=path.as_uri(),
        sha256=hashlib.sha256(raw).hexdigest(),
        byte_size=len(raw),
        media_type="text/plain",
        role="output",
        producer_ref="test-task",
    )


@pytest.mark.parametrize("family", ["gaussian", "md", "ml", "vasp"])
def test_actual_engine_file_materialization_requires_matching_task_and_new_directory(
    tmp_path, family
):
    engine = engines()[family]
    names = {
        "gaussian": ["input.gjf"],
        "md": ["run.tpr"],
        "ml": ["train.json"],
        "vasp": ["INCAR", "POSCAR", "KPOINTS", "POTCAR"],
    }[family]
    source = tmp_path / "inputs"
    source.mkdir()
    refs = []
    for name in names:
        path = source / name
        path.write_text(
            "# HF/STO-3G sp\n\nTitle\n\n0 1\nH 0 0 0\n\n"
            if family == "gaussian"
            else json.dumps(
                {"dataset_ref": "dataset:fixed", "model_name": "model", "parameters": {"seed": 1}}
            )
            if family == "ml"
            else "supplied input"
        )
        refs.append(str(path))
    task = CalculationTask(
        task_id="test",
        engine_family=EngineFamily(family),
        method_profile_id="explicit-test-profile",
        input_refs=refs,
    )
    assert engine.validate_task(task).status == GateStatus.PASS
    output = tmp_path / "rendered"
    bundle = engine.render_inputs(task, output)
    assert len(bundle.artifact_refs) == len(refs)
    for ref in refs:
        assert (output / Path(ref).name).read_bytes() == Path(ref).read_bytes()
    with pytest.raises(ValueError, match="new_absolute_directory"):
        engine.render_inputs(task, output)
    mismatch = task.model_copy(
        update={"engine_family": EngineFamily("ml" if family != "ml" else "md")}
    )
    assert engine.validate_task(mismatch).status != GateStatus.PASS


@pytest.mark.parametrize(
    "family,name,text",
    [
        ("gaussian", "result.log", "SCF Done: E(RHF) = -1.2\nNormal termination of Gaussian\n"),
        ("md", "energy.xvg", '@ xaxis label "Time (ps)"\n0 1\n1 2\n'),
        ("ml", "metrics.json", '{"metrics":{"rmse":0.12}}'),
        (
            "vasp",
            "OUTCAR",
            "free energy TOTEN = -1.2\nGeneral timing and accounting informations\n",
        ),
    ],
)
def test_engine_parsers_consume_verified_real_bytes_and_return_nonempty_summary(
    tmp_path, family, name, text
):
    path = tmp_path / name
    path.write_text(text)
    artifact = receipt(path)
    engine = engines()[family]
    parsed = engine.parse(ArtifactBundle(run_id="test-run", artifacts=[artifact]))
    assert parsed.task_id == "test-task" and parsed.data
    analysis = engine.analyze(parsed)
    assert analysis.summary and analysis.summary["scientifically_qualified"] is False
    path.write_text("tampered")
    with pytest.raises(ValueError, match="artifact_"):
        engine.parse(ArtifactBundle(run_id="test-run", artifacts=[artifact]))


@pytest.mark.parametrize(
    "family,name,text",
    [("md", "energy.xvg", "0 nan\n"), ("ml", "metrics.json", '{"metrics":{"rmse":true}}')],
)
def test_numeric_parser_refuses_invalid_values(tmp_path, family, name, text):
    path = tmp_path / name
    path.write_text(text)
    with pytest.raises(ValueError):
        engines()[family].parse(ArtifactBundle(run_id="test-run", artifacts=[receipt(path)]))
