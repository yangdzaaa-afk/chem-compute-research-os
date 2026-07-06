from chem_compute_core.contracts import CalculationTask, EngineFamily, GateStatus, RuntimeContext
from chem_compute_core.plugin import PluginRegistry

from chem_compute_vasp import VASP_DRY_RUN_METHOD_PROFILE, VaspEngine, create_vasp_engine


def test_vasp_engine_registers_and_advertises_no_compute_capabilities(tmp_path) -> None:
    engine = create_vasp_engine()
    registry = PluginRegistry()

    registry.register(engine)
    probe = engine.probe(RuntimeContext(workspace=tmp_path))

    assert isinstance(engine, VaspEngine)
    assert registry.get("vasp.default") is engine
    assert probe.ok is True
    assert probe.plugin_id == "vasp.default"
    assert "method_profile:vasp.dry_run.skeleton.v1" in probe.capabilities
    assert "render_inputs:dry_run_no_write" in probe.capabilities
    assert "submit:runner_port_only" in probe.capabilities
    assert "parse:oszicar_fixture_replay" in probe.capabilities


def test_vasp_engine_validates_supported_profile_and_renders_dry_run_bundle(tmp_path) -> None:
    engine = VaspEngine()
    task = CalculationTask(
        task_id="task.vasp.dry_run",
        engine_family=EngineFamily.VASP,
        method_profile=VASP_DRY_RUN_METHOD_PROFILE.ref(),
        requested_properties=["energy"],
    )

    gate = engine.validate_task(task)
    bundle = engine.render_inputs(task, tmp_path)

    assert gate.status == GateStatus.PASS
    assert gate.gate_id == "vasp.default.validate"
    assert gate.evidence_refs == [VASP_DRY_RUN_METHOD_PROFILE.profile_id]
    assert bundle.task_id == "task.vasp.dry_run"
    assert bundle.workdir == tmp_path
    assert bundle.artifact_refs == []
    assert bundle.command_preview == [
        "dry-run: render VASP input skeleton for profile vasp.dry_run.skeleton.v1",
        "required-input: POSCAR",
        "required-input: INCAR",
        "required-input: KPOINTS",
        "no-real-compute: VASP execution is delegated to an authorized Runner",
    ]
    assert [entry.relative_path for entry in bundle.file_manifest] == [
        "POSCAR",
        "INCAR",
        "KPOINTS",
        "POTCAR",
    ]
    assert [entry.role for entry in bundle.file_manifest] == [
        "structure_input",
        "parameter_input",
        "kpoint_input",
        "pseudopotential_input",
    ]
    assert [entry.write_mode for entry in bundle.file_manifest] == [
        "dry_run_preview",
        "dry_run_preview",
        "dry_run_preview",
        "selection_required",
    ]
    assert all(entry.would_write is False for entry in bundle.file_manifest)
    assert all(entry.evidence_level == "dry_run" for entry in bundle.file_manifest)
    assert bundle.file_manifest[-1].limitations == [
        "POTCAR is listed as a required VASP input role, but no pseudopotential is selected or rendered in this dry-run fixture."
    ]
    assert bundle.model_dump(mode="json")["file_manifest"][0] == {
        "relative_path": "POSCAR",
        "role": "structure_input",
        "description": "VASP structure input placeholder; no coordinates are rendered in this fixture.",
        "write_mode": "dry_run_preview",
        "would_write": False,
        "evidence_level": "dry_run",
        "limitations": [
            "Preview metadata only; no final VASP input approval or filesystem write is performed."
        ],
    }
    assert list(tmp_path.iterdir()) == []


def test_vasp_engine_rejects_non_vasp_and_unsupported_profiles() -> None:
    engine = VaspEngine()
    wrong_family = CalculationTask(
        task_id="task.gaussian",
        engine_family=EngineFamily.GAUSSIAN,
        method_profile=VASP_DRY_RUN_METHOD_PROFILE.ref(),
    )
    unsupported_profile = CalculationTask(
        task_id="task.vasp.unknown",
        engine_family=EngineFamily.VASP,
        method_profile_id="vasp.unknown.profile.v1",
    )

    family_gate = engine.validate_task(wrong_family)
    profile_gate = engine.validate_task(unsupported_profile)

    assert family_gate.status == GateStatus.FAIL
    assert family_gate.blockers == ["engine_family_mismatch"]
    assert profile_gate.status == GateStatus.FAIL
    assert profile_gate.blockers == ["unsupported_method_profile"]
