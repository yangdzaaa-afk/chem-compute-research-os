from __future__ import annotations

import json

import pytest
from chem_compute_core.stage_response import build_stage_response
from chem_compute_core.workflow_envelope import (
    NextStageHandoff,
    OutputRef,
    StageReceipt,
    StageSpec,
    WorkflowPlan,
    assert_same_stage_attempt,
    build_next_stage_handoff,
    output_refs_sha256,
    resume_waiting_receipt,
    stage_receipt_from_payload,
    workflow_plan_from_payload,
)

WORKFLOW = "workflow.demo"
RECIPE = "recipe.relax"
SHA_A = "a" * 64
SHA_B = "b" * 64


def _output(*, stage: str = "prepare", attempt: str = "attempt.1", digest: str = SHA_A) -> OutputRef:
    return OutputRef(
        workflow_id=WORKFLOW,
        recipe_id=RECIPE,
        stage_id=stage,
        attempt_id=attempt,
        ref_id=f"output:{stage}:poscar",
        sha256=digest,
        media_type="text/plain",
    )


@pytest.mark.parametrize("name", ["00/POSCAR", "01/POSCAR", "100/POSCAR"])
def test_neb_image_input_identity_survives_typed_receipt_roundtrip(name):
    receipt = StageReceipt(
        workflow_id=WORKFLOW, recipe_id="vasp.neb-lifecycle.v1", stage_id="prepare",
        attempt_id="attempt.1", state="completed",
        input_identity={name: {"sha256": SHA_A, "bytes": 100}},
    )
    assert StageReceipt.model_validate_json(receipt.to_json()).input_identity == receipt.input_identity


def test_stage_receipt_accepts_legacy_payload_without_result_summary():
    receipt = StageReceipt(
        workflow_id=WORKFLOW,
        recipe_id=RECIPE,
        stage_id="parse",
        attempt_id="attempt.legacy",
        state="completed",
    )
    legacy = receipt.model_dump(mode="json")
    legacy.pop("result_summary")

    restored = StageReceipt.model_validate(legacy)

    assert restored.result_summary == {}


@pytest.mark.parametrize("name", ["../POSCAR", "01/../POSCAR", "01/POTCAR", "/01/POSCAR"])
def test_neb_image_input_identity_rejects_unrelated_or_escaping_paths(name):
    with pytest.raises(ValueError, match="input identity"):
        StageReceipt(
            workflow_id=WORKFLOW, recipe_id="vasp.neb-lifecycle.v1", stage_id="prepare",
            attempt_id="attempt.1", state="completed", input_identity={name: {"sha256": SHA_A}},
        )


def test_dtos_are_json_safe_and_roundtrip() -> None:
    stage = StageSpec(
        workflow_id=WORKFLOW,
        recipe_id=RECIPE,
        stage_id="prepare",
        tool_name="chem_compute_project_prepare",
        side_effect_level="remote_write",
    )
    plan = WorkflowPlan(
        workflow_id=WORKFLOW,
        recipe_id=RECIPE,
        stages=(stage,),
        preview=True,
    )

    encoded = plan.to_json()
    decoded = WorkflowPlan.model_validate(json.loads(encoded))

    assert decoded == plan
    assert json.loads(encoded)["stages"][0]["tool_name"] == "chem_compute_project_prepare"
    assert decoded.stages[0].side_effect_level == "remote_write"


@pytest.mark.parametrize(
    ("state", "continuation"),
    [
        ("planned", None),
        ("ready", None),
        ("running", None),
        ("waiting", "continue.1"),
        ("completed", None),
        ("failed", None),
        ("cancelled", None),
        ("blocked", None),
    ],
)
def test_workflow_state_projection_supports_the_declared_lifecycle(
    state: str, continuation: str | None
) -> None:
    receipt = StageReceipt(
        workflow_id=WORKFLOW,
        recipe_id=RECIPE,
        stage_id="state-check",
        attempt_id="attempt.1",
        state=state,
        continuation_token=continuation,
    )
    assert receipt.state == state


def test_handoff_accepts_only_completed_outputs_and_validates_hash() -> None:
    output = _output()
    receipt = StageReceipt(
        workflow_id=WORKFLOW,
        recipe_id=RECIPE,
        stage_id="prepare",
        attempt_id="attempt.1",
        output_refs=(output,),
        state="completed",
        next_stage="analyze",
        next_tool="chem_compute_project_analyze",
        output_parsed=True,
        integrity_passed=True,
    )
    next_stage = StageSpec(
        workflow_id=WORKFLOW,
        recipe_id=RECIPE,
        stage_id="analyze",
        tool_name="chem_compute_project_analyze",
        depends_on=("prepare",),
        input_refs=(output.ref_id,),
        input_hash=output_refs_sha256((output,)),
        side_effect_level="read_only",
    )

    handoff = build_next_stage_handoff(receipt, next_stage)

    assert isinstance(handoff, NextStageHandoff)
    assert handoff.input_refs == (output,)
    assert handoff.predecessor_refs == (receipt.receipt_ref,)
    assert json.loads(handoff.to_json())["input_hash"] == output_refs_sha256((output,))

    with pytest.raises(ValueError, match="completed"):
        build_next_stage_handoff(receipt.model_copy(update={"state": "running"}), next_stage)
    with pytest.raises(ValueError, match="hash"):
        StageReceipt(
            workflow_id=WORKFLOW,
            recipe_id=RECIPE,
            stage_id="prepare",
            attempt_id="attempt.1",
            output_refs=(output,),
            state="completed",
            input_refs=(output,),
            input_hash=SHA_B,
            predecessor_refs=("stage-receipt:wrong",),
        )
    foreign_output = OutputRef(
        workflow_id="workflow.other",
        recipe_id=RECIPE,
        stage_id="prepare",
        attempt_id="attempt.other",
        ref_id="output:foreign",
        sha256=SHA_B,
    )
    with pytest.raises(ValueError, match="identity"):
        StageReceipt(
            workflow_id=WORKFLOW,
            recipe_id=RECIPE,
            stage_id="analyze",
            attempt_id="attempt.2",
            predecessor_refs=("stage-receipt:workflow.other:recipe.relax:prepare:attempt.other",),
            input_refs=(foreign_output,),
            input_hash=output_refs_sha256((foreign_output,)),
            state="ready",
        )
    with pytest.raises(ValueError, match="identity"):
        build_next_stage_handoff(
            receipt.model_copy(update={"output_refs": (foreign_output,)}), next_stage
        )


def test_waiting_receipt_can_resume_only_with_matching_identity_and_token() -> None:
    waiting = StageReceipt(
        workflow_id=WORKFLOW,
        recipe_id=RECIPE,
        stage_id="submit",
        attempt_id="attempt.2",
        state="waiting",
        continuation_token="resume.abc",
        pending_task_run_attempt="task-run.2",
        side_effect_level="remote_write",
    )

    resumed = resume_waiting_receipt(
        waiting,
        attempt_id="attempt.2",
        continuation_token="resume.abc",
        task_run_attempt="task-run.2",
    )
    assert resumed.state == "ready"
    assert resumed.continuation_token is None

    with pytest.raises(ValueError, match="attempt"):
        resume_waiting_receipt(waiting, attempt_id="attempt.old", continuation_token="resume.abc")
    with pytest.raises(ValueError, match="token"):
        resume_waiting_receipt(waiting, attempt_id="attempt.2", continuation_token="wrong")
    with pytest.raises(ValueError, match="waiting receipts"):
        resume_waiting_receipt(
            waiting.model_copy(
                update={"continuation_token": None, "pending_task_run_attempt": None}
            ),
            attempt_id="attempt.2",
        )


def test_unknown_state_refs_and_late_attempt_updates_fail_closed() -> None:
    with pytest.raises(ValueError, match="unknown workflow state"):
        stage_receipt_from_payload(
            {"workflow_id": WORKFLOW, "recipe_id": RECIPE, "stage_id": "x", "status": "mystery", "attempt_id": "a"}
        )
    with pytest.raises(ValueError, match="reference"):
        OutputRef(
            workflow_id=WORKFLOW,
            recipe_id=RECIPE,
            stage_id="prepare",
            attempt_id="attempt.1",
            ref_id="",
            sha256=SHA_A,
        )
    with pytest.raises(ValueError, match="traversal"):
        OutputRef(
            workflow_id=WORKFLOW,
            recipe_id=RECIPE,
            stage_id="prepare",
            attempt_id="attempt.1",
            ref_id="artifact/../outside",
            sha256=SHA_A,
        )
    with pytest.raises(ValueError):
        StageSpec(
            workflow_id=WORKFLOW,
            recipe_id=RECIPE,
            stage_id="unknown",
            tool_name="chem_compute_project_unknown",
            side_effect_level="sideways",
        )
    with pytest.raises(ValueError, match="side-effect"):
        StageSpec.from_autonomous_tool_step(
            {"step_id": "unknown", "tool_name": "chem_compute_project_unknown"},
            workflow_id=WORKFLOW,
            recipe_id=RECIPE,
        )

    nested_attempt = stage_receipt_from_payload(
        {
            "stage_response": build_stage_response(
                source_mode="real.remote",
                execution_performed=True,
                execution_completed=True,
                run_id="run.nested",
                attempt_id="attempt.nested",
            )
        },
        workflow_id=WORKFLOW,
        recipe_id=RECIPE,
        stage_id="submit",
    )
    assert nested_attempt.attempt_id == "attempt.nested"
    assert nested_attempt.legacy_run_id == "run.nested"
    assert nested_attempt.side_effect_level == "process_execution"

    first = StageReceipt(
        workflow_id=WORKFLOW,
        recipe_id=RECIPE,
        stage_id="prepare",
        attempt_id="attempt.1",
        state="completed",
    )
    second = first.model_copy(update={"attempt_id": "attempt.2"})
    with pytest.raises(ValueError, match="identity"):
        assert_same_stage_attempt(first, second)


def test_legacy_stage_response_and_autonomous_step_projection_preserve_old_fields() -> None:
    legacy = {
        "plan_id": WORKFLOW,
        "status": "collected",
        "step_id": "collect",
        "attempt_id": "attempt.3",
        "input_identity": {
            "POSCAR": {"sha256": SHA_A, "bytes": 128, "snapshot_path": "/redacted/POSCAR"},
            "POTCAR": {"sha256": SHA_B, "bytes": 256, "content_redacted": True},
        },
        "stage_response": build_stage_response(
            source_mode="fixture",
            backend="local.fake",
            execution_completed=True,
            output_collected=True,
            output_parsed=True,
            integrity_passed=True,
            input_hash="sha256:old",
            output_hash="sha256:old-output",
        ),
    }
    receipt = stage_receipt_from_payload(legacy)
    assert receipt.state == "completed"
    assert receipt.legacy_status == "collected"
    assert receipt.source_mode == "fixture"
    assert receipt.output_parsed is True
    assert receipt.integrity_passed is True
    assert receipt.qualification_ceiling == "fixture_only"
    assert receipt.claim_release_allowed is False
    assert receipt.input_identity == {
        "POSCAR": {"sha256": SHA_A, "bytes": 128},
        "POTCAR": {"sha256": SHA_B, "bytes": 256},
    }
    assert receipt.to_legacy_payload()["status"] == "collected"
    assert receipt.to_legacy_payload()["stage_response"]["output_parsed"] is True
    assert receipt.to_legacy_payload()["stage_response"]["claim_release_allowed"] is False

    plan = workflow_plan_from_payload(
        {
            "plan_id": WORKFLOW,
            "steps": [
                {
                    "step_id": "prepare",
                    "tool_name": "chem_compute_project_prepare",
                    "stage_kind": "operation",
                    "depends_on": [],
                }
            ],
            "status": "preview",
        }
    )
    assert plan.preview is True
    assert plan.qualification_ceiling == "dry_run"
    assert plan.stages[0].side_effect_level == "local_write"

    terminal_step = StageSpec.from_autonomous_tool_step(
        {
            "step_id": "monitor",
            "tool_name": "chem_compute_project_status",
            "stage_kind": "monitor",
            "depends_on": ["submit"],
            "after_terminal": ["terminal-check"],
        },
        workflow_id=WORKFLOW,
        recipe_id=RECIPE,
    )
    assert terminal_step.depends_on == ("submit",)
    assert terminal_step.after_terminal == ("terminal-check",)
    assert terminal_step.side_effect_level == "read_only"


def test_queue_completion_and_autonomous_waiting_receipts_project_without_unverified_outputs() -> None:
    queue = {
        "task_id": "task.collect",
        "run_id": "run.7",
        "attempt_id": "attempt.7",
        "state": "completed",
        "completion_receipt": {
            "receipt_id": "completion-output.7",
            "task_id": "task.collect",
            "run_id": "run.7",
            "attempt_id": "attempt.7",
            "source": "artifact_collection",
            "output_refs": ["artifact:opaque"],
        },
    }
    receipt = stage_receipt_from_payload(queue, workflow_id=WORKFLOW, recipe_id=RECIPE)
    assert receipt.state == "completed"
    assert receipt.stage_id == "task.collect"
    assert receipt.output_refs == ()
    assert receipt.queue_completion_receipt_id == "completion-output.7"
    assert receipt.queue_output_refs == ("artifact:opaque",)
    assert receipt.to_legacy_payload()["completion_receipt"]["output_refs"] == [
        "artifact:opaque"
    ]
    with pytest.raises(ValueError, match="no validated output"):
        build_next_stage_handoff(
            receipt,
            StageSpec(
                workflow_id=WORKFLOW,
                recipe_id=RECIPE,
                stage_id="analyze",
                tool_name="chem_compute_project_analyze",
                depends_on=("task.collect",),
            ),
        )

    waiting = stage_receipt_from_payload(
        {
            "plan_id": WORKFLOW,
            "status": "waiting",
            "current_stage": "monitor",
            "attempt_id": "attempt.monitor",
            "resume_token": "resume.monitor",
            "qualification_ceiling": "claim_release",
        },
        recipe_id=RECIPE,
    )
    assert waiting.state == "waiting"
    assert waiting.continuation_token == "resume.monitor"
    assert waiting.qualification_ceiling == "not_qualified"

    stored_waiting = stage_receipt_from_payload(
        {
            "plan_id": WORKFLOW,
            "status": "completed",
            "latest_receipt": {
                "plan_id": WORKFLOW,
                "status": "waiting",
                "current_stage": "monitor",
                "resume_token": "resume.stored",
            },
        },
        recipe_id=RECIPE,
        attempt_id="attempt.stored",
    )
    assert stored_waiting.state == "waiting"
    assert stored_waiting.continuation_token == "resume.stored"


def test_preview_receipt_and_claim_ceiling_cannot_gain_qualification() -> None:
    with pytest.raises(ValueError, match="preview"):
        StageReceipt(
            workflow_id=WORKFLOW,
            recipe_id=RECIPE,
            stage_id="prepare",
            attempt_id="attempt.preview",
            state="planned",
            preview=True,
            side_effect_level="remote_write",
        )

    receipt = StageReceipt(
        workflow_id=WORKFLOW,
        recipe_id=RECIPE,
        stage_id="analyze",
        attempt_id="attempt.4",
        state="completed",
        qualification_ceiling="claim_release",
    )
    assert receipt.qualification_ceiling == "not_qualified"
    assert receipt.scientific_qualification_passed is False
    assert receipt.claim_release_allowed is False


def test_direct_receipts_cannot_exceed_stage_response_qualification_gates() -> None:
    fixture = StageReceipt(
        workflow_id=WORKFLOW,
        recipe_id=RECIPE,
        stage_id="fixture-run",
        attempt_id="attempt.fixture",
        state="completed",
        qualification_ceiling="claim_release",
        source_mode="fixture",
        backend="vasp",
        execution_performed=True,
        process_started=True,
        execution_completed=True,
        output_collected=True,
        output_parsed=True,
        integrity_passed=True,
        scientific_qualification_passed=True,
        evidence_recorded=True,
        claim_release_allowed=True,
        legacy_run_id="run.fixture",
        legacy_input_hash=SHA_A,
        legacy_output_hash=SHA_B,
    )
    assert fixture.output_parsed is True
    assert fixture.integrity_passed is True
    assert fixture.scientific_qualification_passed is False
    assert fixture.claim_release_allowed is False
    assert fixture.qualification_ceiling == "fixture_only"

    incomplete = StageReceipt(
        workflow_id=WORKFLOW,
        recipe_id=RECIPE,
        stage_id="incomplete-run",
        attempt_id="attempt.incomplete",
        state="completed",
        qualification_ceiling="claim_release",
        source_mode="real.remote",
        backend="vasp",
        output_parsed=True,
        integrity_passed=True,
        scientific_qualification_passed=True,
        evidence_recorded=True,
        claim_release_allowed=True,
        legacy_run_id="run.incomplete",
        legacy_input_hash=SHA_A,
        legacy_output_hash=SHA_B,
    )
    assert incomplete.output_parsed is False
    assert incomplete.integrity_passed is False
    assert incomplete.scientific_qualification_passed is False
    assert incomplete.claim_release_allowed is False
    assert incomplete.qualification_ceiling == "not_qualified"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("task_id", "task.other"),
        ("run_id", "run.other"),
        ("attempt_id", "attempt.other"),
    ],
)
def test_queue_completion_projection_requires_matching_outer_attempt(
    field: str, value: str
) -> None:
    queue = {
        "task_id": "task.collect",
        "run_id": "run.7",
        "attempt_id": "attempt.7",
        "state": "completed",
        "completion_receipt": {
            "receipt_id": "completion-output.7",
            "task_id": "task.collect",
            "run_id": "run.7",
            "attempt_id": "attempt.7",
            "source": "artifact_collection",
            "output_refs": ["artifact:opaque"],
        },
    }
    queue["completion_receipt"][field] = value

    with pytest.raises(ValueError, match="does not match the outer task attempt"):
        stage_receipt_from_payload(queue, workflow_id=WORKFLOW, recipe_id=RECIPE)
