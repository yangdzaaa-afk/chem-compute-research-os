from __future__ import annotations

from hashlib import sha256

import pytest
from chem_compute_core.contracts import (
    CompiledInputFileBinding,
    DecisionBoundInputManifest,
    EngineFamily,
    ScientificDecisionContext,
)
from chem_compute_core.input_manifest import (
    compiled_input_file_binding,
    issue_decision_bound_input_manifest,
)


def _context() -> ScientificDecisionContext:
    return ScientificDecisionContext(
        research_decision_package_ref="rdp.001",
        research_decision_package_version=1,
        research_decision_package_sha256="a" * 64,
        method_decision_ref="method.001",
        method_decision_version=1,
        method_decision_sha256="b" * 64,
        modeling_decision_ref="modeling.001",
        modeling_decision_version=1,
        modeling_decision_sha256="c" * 64,
        parameter_decision_set_refs=("params.001",),
        parameter_decision_set_versions=(1,),
        parameter_decision_set_sha256=("d" * 64,),
        task_graph_ref="task-graph.001",
        task_node_ref="task-node.001",
        task_center_admission_ref="admission.001",
        state_center_snapshot_ref="research_task_authority:admission.001:r1",
        state_center_snapshot_sha256="e" * 64,
    )


def _files() -> list[CompiledInputFileBinding]:
    return [
        CompiledInputFileBinding(
            relative_path="input.in",
            role="engine_input",
            byte_length=4,
            content_sha256=sha256(b"TEST").hexdigest(),
        ),
        CompiledInputFileBinding(
            relative_path="params.json",
            role="parameter_input",
            byte_length=2,
            content_sha256=sha256(b"{}").hexdigest(),
        ),
    ]


def test_manifest_binds_engine_decisions_and_bytes() -> None:
    manifest = DecisionBoundInputManifest.issue(
        engine_family=EngineFamily.MD,
        candidate_ref="md.protocol.001",
        decision_context=_context(),
        files=_files(),
    )

    assert manifest.engine_family is EngineFamily.MD
    assert manifest.candidate_ref == "md.protocol.001"
    assert manifest.candidate_sha256
    assert manifest.manifest_sha256
    assert DecisionBoundInputManifest.model_validate(manifest.model_dump(mode="python")) == manifest


def test_manifest_rejects_file_hash_and_duplicate_path_tampering() -> None:
    manifest = DecisionBoundInputManifest.issue(
        engine_family=EngineFamily.VASP,
        candidate_ref="vasp.input.001",
        decision_context=_context(),
        files=_files(),
    )

    with pytest.raises(ValueError, match="candidate hash mismatch"):
        DecisionBoundInputManifest.model_validate(
            manifest.model_copy(update={"candidate_sha256": "f" * 64}).model_dump(mode="python")
        )

    duplicate = manifest.model_copy(update={"files": (manifest.files[0], manifest.files[0])})
    with pytest.raises(ValueError, match="paths must be unique"):
        DecisionBoundInputManifest.model_validate(duplicate.model_dump(mode="python"))


def test_manifest_candidate_hash_changes_with_decision_or_potcar_binding() -> None:
    context = _context()
    baseline = DecisionBoundInputManifest.issue(
        engine_family=EngineFamily.VASP,
        candidate_ref="vasp.input.001",
        decision_context=context,
        files=_files(),
        potcar_content_sha256="f" * 64,
    )
    changed_context = context.model_copy(update={"method_decision_version": 2})
    changed_decision = DecisionBoundInputManifest.issue(
        engine_family=EngineFamily.VASP,
        candidate_ref="vasp.input.001",
        decision_context=changed_context,
        files=_files(),
        potcar_content_sha256="f" * 64,
    )
    changed_potcar = DecisionBoundInputManifest.issue(
        engine_family=EngineFamily.VASP,
        candidate_ref="vasp.input.001",
        decision_context=context,
        files=_files(),
        potcar_content_sha256="a" * 64,
    )

    assert changed_decision.candidate_sha256 != baseline.candidate_sha256
    assert changed_potcar.candidate_sha256 != baseline.candidate_sha256


def test_byte_binding_uses_exact_bytes_and_shared_manifest_contract() -> None:
    binding = compiled_input_file_binding(
        relative_path="input.in",
        role="engine_input",
        content=b"TEST",
    )
    manifest = issue_decision_bound_input_manifest(
        engine_family=EngineFamily.MD,
        candidate_ref="md.protocol.001",
        decision_context=_context(),
        files=[binding],
    )

    assert binding.byte_length == 4
    assert binding.content_sha256 == sha256(b"TEST").hexdigest()
    assert manifest.files == (binding,)
