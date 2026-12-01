from __future__ import annotations

import base64
import hashlib
import json
import os
import sys
import types
from pathlib import Path
from typing import Any

import pytest
from _mcp_test_helpers import (
    call_mcp_tool,
    import_structure_server,
    import_vasp_server,
    initialize_mcp,
    mcp_request,
    start_mcp_server,
    write_adsorption_vasp_input_set,
    write_minimal_vasp_input_set,
)


def _packmol_available() -> bool:
    import importlib.util
    import shutil

    return importlib.util.find_spec("packmol") is not None or shutil.which("packmol") is not None


@pytest.mark.skipif(not _packmol_available(), reason="packmol binary not installed")
def test_structure_mcp_runs_packmol_with_real_input_file(tmp_path: Path) -> None:
    water = tmp_path / "water.xyz"
    water.write_text(
        "3\nwater\nO 0.0 0.0 0.0\nH 0.8 0.0 0.0\nH -0.2 0.7 0.0\n",
        encoding="utf-8",
    )
    input_file = tmp_path / "packmol.inp"
    output_file = tmp_path / "packed.xyz"
    input_file.write_text(
        "\n".join(
            [
                "tolerance 2.0",
                "filetype xyz",
                "output packed.xyz",
                "",
                "structure water.xyz",
                "  number 1",
                "  inside box 0. 0. 0. 5. 5. 5.",
                "end structure",
            ]
        ),
        encoding="utf-8",
    )
    process = start_mcp_server("structure")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "structure_run_packmol",
                    "arguments": {
                        "args": ["-i", str(input_file.name)],
                        "workdir": str(tmp_path),
                        "expected_outputs": [str(output_file)],
                        "timeout_seconds": 60,
                    },
                },
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])
        assert payload["status"] == "completed"
        assert payload["exit_code"] == 0
        assert output_file.exists()
    finally:
        process.kill()


def test_structure_provider_catalog_exposes_registered_source_boundaries() -> None:
    structure = import_structure_server()
    payload = structure.structure_provider_catalog({})

    provider_ids = {provider["provider_id"] for provider in payload["providers"]}

    assert payload["status"] == "ok"
    assert payload["provider_count"] >= 10
    assert {
        "provider.materials-project",
        "provider.optimade-index",
        "provider.cod",
        "provider.oqmd",
        "provider.jarvis",
        "provider.nomad",
        "provider.aflow",
        "provider.c2db",
        "provider.pubchem",
        "provider.rcsb-pdb",
    }.issubset(provider_ids)
    materials_project = next(
        provider
        for provider in payload["providers"]
        if provider["provider_id"] == "provider.materials-project"
    )
    assert materials_project["auth_requirement"]["secret_env_vars"] == [
        "CHEM_COMPUTE_MATERIALS_PROJECT_API_KEY"
    ]
    assert payload["evidence_ceiling"] == "source_metadata_only"
    assert payload["can_promote_to_claim_evidence"] is False
    assert "ResearchDecisionPackage" in payload["qualification_boundary"]


def test_structure_review_vasp_delegates_to_formal_service_and_preserves_receipt(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    from chem_compute_core.contracts import EngineFamily

    from chem_compute_core import (
        DomainRef,
        StructureReviewReplayDocument,
        StructureReviewRunResult,
        reduce_structure_review,
    )

    structure = import_structure_server()
    fixture = (
        Path(__file__).resolve().parents[3]
        / "fixtures"
        / "core"
        / "structure_review"
        / "complete_pass.json"
    )
    replay = StructureReviewReplayDocument.model_validate_json(fixture.read_bytes())
    expected = StructureReviewRunResult(
        review_receipt=reduce_structure_review(replay.reduction_request()),
        review_receipt_ref=DomainRef(
            ref_id="structure-review-receipt.fixture",
            ref_type="structure_review_receipt",
        ),
        execution_receipt_refs=(
            DomainRef(ref_id="execution.fixture", ref_type="execution_receipt"),
        ),
        artifact_refs=(DomainRef(ref_id="artifact.fixture", ref_type="artifact"),),
    )

    class RecordingService:
        def __init__(self) -> None:
            self.requests = []

        def review(self, request):
            self.requests.append(request)
            return expected

    service = RecordingService()
    requested_projects: list[Path] = []

    def build_service(project_root: Path) -> RecordingService:
        requested_projects.append(project_root)
        return service

    monkeypatch.setattr("servers.structure_review._structure_review_service_factory", build_service)
    poscar = tmp_path / "POSCAR"
    poscar.write_text(
        "Si\n1\n5 0 0\n0 5 0\n0 0 5\nSi\n1\nDirect\n0 0 0\n",
        encoding="utf-8",
    )

    payload = structure.structure_review_vasp(
        {
            "request_id": "mcp-review.fixture",
            "invocation_kind": "manual",
            "project_root": str(tmp_path),
            "review_subject_locator": str(poscar),
            "raw_source_locators": [str(poscar)],
            "caller_claims": {"task_family": "adsorption"},
            "expected_hashes": {},
        }
    )

    assert len(service.requests) == 1
    assert requested_projects == [tmp_path.resolve()]
    request = service.requests[0]
    assert request.engine_family == EngineFamily.VASP
    assert request.review_subject_locator == str(poscar.resolve())
    assert request.raw_source_locators == (str(poscar.resolve()),)
    assert request.caller_claims == (("task_family", "adsorption"),)
    assert payload["status"] == "ok"
    assert payload["outcome"] == expected.review_receipt.outcome.value
    assert payload["review_receipt"] == expected.review_receipt.model_dump(mode="json")
    assert payload["review_receipt_ref"] == {
        "ref_id": "structure-review-receipt.fixture",
        "ref_type": "structure_review_receipt",
    }
    assert payload["execution_receipt_refs"] == [
        {"ref_id": "execution.fixture", "ref_type": "execution_receipt"}
    ]
    assert payload["artifact_refs"] == [{"ref_id": "artifact.fixture", "ref_type": "artifact"}]
    assert payload["scientific_success"] is False
    assert payload["runner_dispatch_permitted"] is False


def test_structure_atom_order_alignment_blocks_ambiguous_same_element_mapping(
    tmp_path: Path,
) -> None:
    reference = tmp_path / "reference.xyz"
    target = tmp_path / "target.xyz"
    output = tmp_path / "aligned.xyz"
    reference.write_text("3\nreference\nC 0 0 0\nH 1 0 0\nH -1 0 0\n", encoding="utf-8")
    target.write_text("3\ntarget reordered\nH -1 0 0\nC 0 0 0\nH 1 0 0\n", encoding="utf-8")
    process = start_mcp_server(
        "structure", env_overrides={"CHEM_COMPUTE_PROJECT_ROOT": str(tmp_path)}
    )
    try:
        initialize_mcp(process)
        unique_reference = tmp_path / "unique_reference.xyz"
        unique_target = tmp_path / "unique_target.xyz"
        unique_output = tmp_path / "unique_aligned.xyz"
        unique_reference.write_text("2\nreference\nC 0 0 0\nO 1.2 0 0\n", encoding="utf-8")
        unique_target.write_text("2\ntarget reordered\nO 1.3 0 0\nC 0.1 0 0\n", encoding="utf-8")
        unique = call_mcp_tool(
            process,
            "structure_align_atom_order",
            {
                "reference_path": str(unique_reference),
                "target_path": str(unique_target),
                "output_path": str(unique_output),
                "input_format": "xyz",
            },
            1,
        )
        assert unique["status"] == "ok"
        assert unique["mapping_basis"] == "unique_element_labels"
        assert [item["source_index"] for item in unique["atom_mapping"]] == [1, 0]
        assert unique_output.read_text(encoding="utf-8").splitlines()[2].startswith("C ")

        ambiguous = call_mcp_tool(
            process,
            "structure_align_atom_order",
            {
                "reference_path": str(reference),
                "target_path": str(target),
                "output_path": str(output),
                "input_format": "xyz",
            },
            2,
        )
        assert ambiguous["status"] == "BLOCK"
        assert (
            "same_element_mapping_ambiguous_requires_explicit_atom_mapping"
            in (ambiguous["blockers"])
        )
        assert not output.exists()

        mapped = call_mcp_tool(
            process,
            "structure_align_atom_order",
            {
                "reference_path": str(reference),
                "target_path": str(target),
                "output_path": str(output),
                "input_format": "xyz",
                "atom_mapping": [1, 2, 0],
            },
            3,
        )
        assert mapped["status"] == "ok"
        assert mapped["mapping_basis"] == "caller_supplied_zero_based_atom_mapping"
        assert [item["source_index"] for item in mapped["atom_mapping"]] == [1, 2, 0]
        assert mapped["review_ceiling"] == "atom_ordering_only_no_chemical_identity_claim"
        assert output.read_text(encoding="utf-8").splitlines()[2:] == [
            "C 0.0000000000 0.0000000000 0.0000000000",
            "H 1.0000000000 0.0000000000 0.0000000000",
            "H -1.0000000000 0.0000000000 0.0000000000",
        ]

        qst = call_mcp_tool(
            process,
            "structure_align_qst_endpoints",
            {
                "reactant_path": str(reference),
                "product_path": str(target),
                "product_atom_mapping": [1, 2, 0],
                "output_dir": str(tmp_path / "qst_aligned"),
            },
            4,
        )
        assert qst["status"] == "ok"
        assert qst["outputs"][0]["mapping_basis"] == "same_reference_source_identity"
        assert qst["outputs"][1]["mapping_basis"] == ("caller_supplied_zero_based_atom_mapping")
    finally:
        process.kill()


def test_structure_connectivity_reports_components_as_unreviewed_candidates(
    tmp_path: Path,
) -> None:
    structure_path = tmp_path / "two_components.xyz"
    structure_path.write_text(
        "4\ntwo disconnected coordinate fragments\nH 0 0 0\nH 0.74 0 0\nO 8 0 0\nO 8.74 0 0\n",
        encoding="utf-8",
    )
    process = start_mcp_server(
        "structure", env_overrides={"CHEM_COMPUTE_PROJECT_ROOT": str(tmp_path)}
    )
    try:
        initialize_mcp(process)
        result = call_mcp_tool(
            process,
            "structure_check_connectivity",
            {"structure_path": str(structure_path), "input_format": "xyz"},
            1,
        )
    finally:
        process.kill()

    identity = result["identity_record"]
    assert result["component_count"] == 2
    assert identity["chemical_identity_status"] == "connectivity_candidate_only"
    assert identity["components"] == [
        {"component_id": 0, "source_indices": [0, 1], "element_counts": {"H": 2}},
        {"component_id": 1, "source_indices": [2, 3], "element_counts": {"O": 2}},
    ]
    assert [item["source_index"] for item in identity["source_atom_mapping"]] == [0, 1, 2, 3]
    assert identity["chemical_name"] == "not_assessed"
    assert identity["protonation_state"] == "not_assessed"
    assert identity["tautomer"] == "not_assessed"
    assert identity["adsorbate_scope"]["status"] == "not_separated"
    assert identity["human_review_required"] is True


def test_structure_review_prepare_vasp_returns_codex_prompts_and_mcp_images(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    structure = import_structure_server()
    from chem_compute_ops.codex_host_structure_reviewer import (
        CODEX_HOST_OUTPUT_SCHEMA_VERSION,
        CODEX_HOST_PROVIDER_ID,
        CodexHostReviewBundle,
        CodexHostReviewerPrompt,
        CodexHostReviewImageBinding,
        CodexHostStructureReviewOutput,
    )
    from chem_compute_ops.openai_structure_reviewer import ResolvedReviewImage
    from chem_compute_vasp.structure_review_service import VaspStructureReviewPreparation
    from structure_review_factory import CodexHostPreparedReview

    from chem_compute_core import DomainRef, StructureReviewReplayDocument
    from chem_compute_vasp import VaspStructureReviewPacket

    image_bytes = b"\x89PNG\r\n\x1a\nstructure-review-mcp-fixture"
    image_sha256 = hashlib.sha256(image_bytes).hexdigest()
    image_ref = DomainRef(
        ref_id="artifact.structure-review.TOP",
        ref_type="rendered_view_manifest",
    )
    roles = (
        "visual_geometry_reviewer",
        "vasp_task_family_reviewer",
        "adversarial_consistency_reviewer",
    )
    bundle = CodexHostReviewBundle(
        review_packet_sha256="a" * 64,
        model_id="gpt-5.6-sol",
        provider_id=CODEX_HOST_PROVIDER_ID,
        image_bindings=(
            CodexHostReviewImageBinding(
                backend_id="ovito-tachyon",
                view_id="TOP",
                artifact_ref=image_ref,
                artifact_sha256=image_sha256,
            ),
        ),
        reviewer_prompts=tuple(
            CodexHostReviewerPrompt(
                reviewer_role=role,
                agent_profile_ref=DomainRef(
                    ref_id=f"codex-host.structure-review.{role}.v1",
                    ref_type="agent_profile",
                ),
                system_prompt="Review only the packet-bound evidence.",
                role_instruction=f"Perform the {role} review.",
                output_schema_version=CODEX_HOST_OUTPUT_SCHEMA_VERSION,
                prompt_protocol_sha256=str(index) * 64,
            )
            for index, role in enumerate(roles, start=1)
        ),
        output_schema=CodexHostStructureReviewOutput.model_json_schema(),
    )
    preparation_ref = DomainRef(
        ref_id="vasp-structure-review-preparation.fixture",
        ref_type="vasp_structure_review_preparation",
    )
    replay_path = (
        Path(__file__).resolve().parents[3]
        / "fixtures"
        / "core"
        / "structure_review"
        / "complete_pass.json"
    )
    reduction = StructureReviewReplayDocument.model_validate_json(
        replay_path.read_bytes()
    ).reduction_request()
    prepared = CodexHostPreparedReview(
        preparation=VaspStructureReviewPreparation(
            packet=VaspStructureReviewPacket(
                resolved_request=reduction.resolved_request,
                render_backend_evidence=reduction.render_backend_evidence,
                deterministic_findings=reduction.deterministic_findings,
            )
        ),
        preparation_ref=preparation_ref,
        review_bundle=bundle,
        images=(
            ResolvedReviewImage.from_bytes(
                artifact_ref=image_ref,
                content=image_bytes,
                media_type="image/png",
            ),
        ),
    )

    class RecordingRuntime:
        def __init__(self) -> None:
            self.requests = []

        def prepare(self, request):
            self.requests.append(request)
            return prepared

    runtime = RecordingRuntime()
    monkeypatch.setattr(
        "servers.structure_review._structure_review_service_factory", lambda _root: runtime
    )
    poscar = tmp_path / "POSCAR"
    poscar.write_text(
        "Si\n1\n5 0 0\n0 5 0\n0 0 5\nSi\n1\nDirect\n0 0 0\n",
        encoding="utf-8",
    )

    payload = structure.structure_review_prepare_vasp(
        {
            "request_id": "mcp-review.prepare",
            "invocation_kind": "manual",
            "project_root": str(tmp_path),
            "review_subject_locator": str(poscar),
            "raw_source_locators": [str(poscar)],
        }
    )

    assert len(runtime.requests) == 1
    assert payload["status"] == "prepared_for_codex_review"
    assert payload["preparation_ref"] == preparation_ref.model_dump(mode="json")
    assert payload["review_packet_sha256"] == "a" * 64
    assert [item["reviewer_role"] for item in payload["reviewer_prompts"]] == list(roles)
    assert payload["output_schema"] == CodexHostStructureReviewOutput.model_json_schema()
    assert payload["images"] == [
        {
            "backend_id": "ovito-tachyon",
            "view_id": "TOP",
            "artifact_ref": image_ref.model_dump(mode="json"),
            "artifact_sha256": image_sha256,
            "media_type": "image/png",
        }
    ]
    assert [item["type"] for item in payload["__mcp_content__"]] == ["text", "image"]
    assert base64.b64decode(payload["__mcp_content__"][1]["data"]) == image_bytes
    assert payload["__mcp_content__"][1]["_meta"]["view_id"] == "TOP"
    assert payload["runner_dispatch_permitted"] is False


def test_structure_candidate_review_hook_is_not_an_external_mcp_tool() -> None:
    structure = import_structure_server()
    names = {item.name for item in structure.tools()}

    assert "structure_review_prepare_vasp_candidate" not in names
    assert not hasattr(structure, "structure_review_prepare_vasp_candidate")


def test_structure_review_finalize_vasp_validates_outputs_and_returns_receipt(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    from chem_compute_ops.codex_host_structure_reviewer import CodexHostStructureReviewOutput

    from chem_compute_core import (
        DomainRef,
        StructureReviewReplayDocument,
        StructureReviewRunResult,
        reduce_structure_review,
    )

    structure = import_structure_server()
    fixture = (
        Path(__file__).resolve().parents[3]
        / "fixtures"
        / "core"
        / "structure_review"
        / "complete_pass.json"
    )
    replay = StructureReviewReplayDocument.model_validate_json(fixture.read_bytes())
    expected = StructureReviewRunResult(
        review_receipt=reduce_structure_review(replay.reduction_request()),
        review_receipt_ref=DomainRef(
            ref_id="structure-review-receipt.finalized",
            ref_type="structure_review_receipt",
        ),
        execution_receipt_refs=(),
        artifact_refs=(),
    )
    preparation_ref = DomainRef(
        ref_id="vasp-structure-review-preparation.fixture",
        ref_type="vasp_structure_review_preparation",
    )
    roles = (
        "visual_geometry_reviewer",
        "vasp_task_family_reviewer",
        "adversarial_consistency_reviewer",
    )

    class RecordingRuntime:
        def __init__(self) -> None:
            self.finalized = None

        def finalize(self, submitted_ref, outputs):
            self.finalized = (submitted_ref, outputs)
            return expected

    runtime = RecordingRuntime()
    monkeypatch.setattr(
        "servers.structure_review._structure_review_service_factory", lambda _root: runtime
    )

    payload = structure.structure_review_finalize_vasp(
        {
            "project_root": str(tmp_path),
            "preparation_ref": preparation_ref.model_dump(mode="json"),
            "reviewer_outputs": [
                {
                    "reviewer_role": role,
                    "outcome": "pass",
                    "findings": [],
                    "limitations": [],
                }
                for role in roles
            ],
        }
    )

    assert runtime.finalized is not None
    assert runtime.finalized[0] == preparation_ref
    assert all(isinstance(item, CodexHostStructureReviewOutput) for item in runtime.finalized[1])
    assert payload["status"] == "ok"
    assert payload["request_id"] == expected.review_receipt.resolved_request.request_id
    assert payload["review_receipt_ref"] == expected.review_receipt_ref.model_dump(mode="json")
    assert payload["scientific_success"] is False
    assert payload["capability_promotion_performed"] is False


def test_structure_review_vasp_source_backed_mcp_loads_configured_service(
    tmp_path: Path,
) -> None:
    fixture = (
        Path(__file__).resolve().parents[3]
        / "fixtures"
        / "core"
        / "structure_review"
        / "complete_pass.json"
    )
    factory_module = tmp_path / "configured_structure_review_service.py"
    factory_module.write_text(
        "import os\n"
        "from pathlib import Path\n"
        "from chem_compute_core import StructureReviewReplayDocument, "
        "StructureReviewRunResult, reduce_structure_review\n"
        "\n"
        "class FixtureService:\n"
        "    def review(self, _request):\n"
        "        fixture = Path(os.environ['CHEM_COMPUTE_STRUCTURE_REVIEW_FIXTURE'])\n"
        "        replay = StructureReviewReplayDocument.model_validate_json(fixture.read_bytes())\n"
        "        return StructureReviewRunResult(\n"
        "            review_receipt=reduce_structure_review(replay.reduction_request()),\n"
        "            review_receipt_ref=__import__('chem_compute_core').DomainRef(\n"
        "                ref_id='structure-review-receipt.fixture',\n"
        "                ref_type='structure_review_receipt',\n"
        "            ),\n"
        "            execution_receipt_refs=(),\n"
        "            artifact_refs=(),\n"
        "        )\n"
        "\n"
        "def build_service(_project_root):\n"
        "    return FixtureService()\n",
        encoding="utf-8",
    )
    poscar = tmp_path / "POSCAR"
    poscar.write_text(
        "Si\n1\n5 0 0\n0 5 0\n0 0 5\nSi\n1\nDirect\n0 0 0\n",
        encoding="utf-8",
    )
    inherited_pythonpath = os.environ.get("PYTHONPATH", "")
    pythonpath = os.pathsep.join(item for item in (str(tmp_path), inherited_pythonpath) if item)
    process = start_mcp_server(
        "structure",
        env_overrides={
            "CHEM_COMPUTE_STRUCTURE_REVIEW_SERVICE_FACTORY": (
                "configured_structure_review_service:build_service"
            ),
            "CHEM_COMPUTE_STRUCTURE_REVIEW_FIXTURE": str(fixture),
            "PYTHONPATH": pythonpath,
        },
    )
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "structure_review_vasp",
            {
                "request_id": "mcp-review.subprocess",
                "invocation_kind": "manual",
                "project_root": str(tmp_path),
                "review_subject_locator": str(poscar),
                "raw_source_locators": [str(poscar)],
            },
        )
    finally:
        process.kill()

    assert payload["status"] == "ok", payload
    assert payload["request_id"] == "mcp-review.subprocess"
    assert payload["review_receipt"]["outcome"] == "pass"
    assert payload["scientific_success"] is False
    assert payload["capability_promotion_performed"] is False


def test_structure_review_vasp_unconfigured_source_backed_mcp_blocks_cleanly(
    tmp_path: Path,
) -> None:
    poscar = tmp_path / "POSCAR"
    poscar.write_text(
        "Si\n1\n5 0 0\n0 5 0\n0 0 5\nSi\n1\nDirect\n0 0 0\n",
        encoding="utf-8",
    )
    process = start_mcp_server(
        "structure",
        env_overrides={"CHEM_COMPUTE_STRUCTURE_REVIEW_SERVICE_FACTORY": ""},
    )
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "structure_review_vasp",
            {
                "request_id": "mcp-review.unconfigured",
                "invocation_kind": "manual",
                "project_root": str(tmp_path),
                "review_subject_locator": str(poscar),
                "raw_source_locators": [str(poscar)],
            },
        )
    finally:
        process.kill()

    assert payload["status"] == "blocked", payload
    assert payload["request_id"] == "mcp-review.unconfigured"
    assert payload["review_receipt"] is None
    assert payload["review_receipt_ref"] is None
    assert payload["blockers"] == ["structure_review_runtime_config_missing"]
    assert payload["execution_authorized"] is False
    assert payload["runner_dispatch_permitted"] is False
    assert payload["scientific_success"] is False
    assert payload["capability_promotion_performed"] is False


def test_structure_review_vasp_rejects_sensitive_or_out_of_root_paths(tmp_path: Path) -> None:
    structure = import_structure_server()
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    potcar = allowed / "POTCAR"
    potcar.write_text("sensitive fixture", encoding="utf-8")
    outside = tmp_path / "outside" / "POSCAR"
    outside.parent.mkdir()
    outside.write_text("outside", encoding="utf-8")

    with pytest.raises(ValueError, match="sensitive"):
        structure.structure_review_vasp(
            {
                "request_id": "mcp-review.potcar",
                "invocation_kind": "manual",
                "project_root": str(allowed),
                "review_subject_locator": str(potcar),
                "raw_source_locators": [str(potcar)],
            }
        )
    with pytest.raises(ValueError, match="calculation project root"):
        structure.structure_review_vasp(
            {
                "request_id": "mcp-review.outside",
                "invocation_kind": "manual",
                "project_root": str(allowed),
                "review_subject_locator": str(outside),
                "raw_source_locators": [str(outside)],
            }
        )


def test_structure_source_record_blocks_missing_required_token(monkeypatch: Any) -> None:
    structure = import_structure_server()
    monkeypatch.delenv("CHEM_COMPUTE_MATERIALS_PROJECT_API_KEY", raising=False)
    payload = structure.structure_resolve_source_record(
        {"provider_id": "provider.materials-project", "record_id": "mp-149"}
    )

    assert payload["status"] == "blocked"
    assert payload["retrieval_status"] == "blocked_missing_secret"
    assert payload["source_record"]["provider_id"] == "provider.materials-project"
    assert payload["source_record"]["record_id"] == "mp-149"
    assert payload["source_record"]["raw_hash"] is None
    assert payload["required_secret_env_vars"] == ["CHEM_COMPUTE_MATERIALS_PROJECT_API_KEY"]
    assert payload["secret_values_exposed"] is False
    assert payload["source_quality_boundary"]["evidence_ceiling"] == "source_metadata_only"
    assert payload["source_quality_boundary"]["can_promote_to_claim_evidence"] is False


def test_structure_source_record_fixture_replay_emits_hash_and_canonical_ref() -> None:
    structure = import_structure_server()
    fixture_payload = {
        "provider_id": "provider.cod",
        "record_id": "cod-9008467",
        "content": "data_cod_9008467\n_cell_length_a 5.43\n",
        "canonical_candidate_ref": "canonical-structure.cod-9008467",
    }
    payload = structure.structure_resolve_source_record(
        {"provider_id": "provider.cod", "record_id": "9008467", "fixture": fixture_payload}
    )

    record = payload["source_record"]
    assert payload["status"] == "ok"
    assert payload["retrieval_status"] == "fixture_replay"
    assert record["provider_id"] == "provider.cod"
    assert record["record_id"] == "cod-9008467"
    assert record["canonical_candidate_ref"] == "canonical-structure.cod-9008467"
    assert record["source_url"].endswith("9008467.cif")
    assert record["raw_hash"].startswith("sha256:")
    assert payload["conversion_readiness"]["source_artifact_ref_required"] is True
    assert payload["conversion_readiness"]["conversion_receipt_required"] is True
    assert payload["qualification_boundary"].startswith("provider response is source metadata")
    assert payload["next_steps"][0]["tool"] == "structure_prepare_canonical_package"


def test_structure_prepare_canonical_package_links_source_receipt_lineage_and_gate(
    tmp_path: Path,
) -> None:
    structure = import_structure_server()
    poscar = tmp_path / "POSCAR"
    poscar.write_text(
        "\n".join(
            [
                "Pt slab",
                "1.0",
                "8 0 0",
                "0 8 0",
                "0 0 18",
                "Pt",
                "2",
                "Cartesian",
                "0 0 0",
                "2 2 1.5",
            ]
        ),
        encoding="utf-8",
    )
    source_payload = structure.structure_resolve_source_record(
        {
            "provider_id": "provider.cod",
            "record_id": "9008467",
            "write_source_artifact": True,
            "source_artifact_dir": str(tmp_path / "source-artifacts"),
            "fixture": {
                "provider_id": "provider.cod",
                "record_id": "cod-9008467",
                "content": "data_cod_9008467\n_cell_length_a 5.43\n",
            },
        }
    )

    payload = structure.structure_prepare_canonical_package(
        {
            "structure_path": str(poscar),
            "source_record": source_payload["source_record"],
            "task_family": "slab",
        }
    )

    package = payload["structure_package"]
    canonical = package["canonical_object"]
    receipt = package["conversion_receipt"]
    lineage = package["lineage"]
    gate = package["task_family_structure_gate"]
    assert payload["status"] == "ok"
    assert package["source_artifact_ref"].startswith("source-artifact:")
    assert canonical["canonical_object_id"].startswith("canonical-structure:")
    assert canonical["source_artifact_ref"] == package["source_artifact_ref"]
    assert canonical["representation_kind"] == "periodic"
    assert canonical["elements"] == ["Pt"]
    assert canonical["pbc"] == [True, True, True]
    assert receipt["input_ref"] == package["source_artifact_ref"]
    assert receipt["output_ref"] == canonical["canonical_object_id"]
    assert receipt["conversion_rule"] == "poscar_to_canonical_structure"
    assert lineage["parent_refs"] == [package["source_artifact_ref"]]
    assert lineage["output_ref"] == canonical["canonical_object_id"]
    assert gate["status"] == "PASS"
    assert gate["task_family"] == "slab"
    assert set(package["required_handoff_refs"]) == {
        "source_artifact_ref",
        "canonical_object_ref",
        "conversion_receipt_ref",
        "lineage_ref",
        "task_family_structure_gate_ref",
    }
    assert package["can_promote_to_success"] is False
    assert package["publication_ready"] is False


def test_existing_local_structure_file_can_enter_canonical_handoff(
    tmp_path: Path,
) -> None:
    structure = import_structure_server()
    poscar = tmp_path / "saved" / "POSCAR"
    poscar.parent.mkdir()
    poscar.write_text(
        "\n".join(
            [
                "saved local structure",
                "1.0",
                "6 0 0",
                "0 6 0",
                "0 0 6",
                "Cu",
                "1",
                "Direct",
                "0 0 0",
            ]
        ),
        encoding="utf-8",
    )

    payload = structure.structure_prepare_canonical_package(
        {
            "structure_path": str(poscar),
            "source_record": {},
            "task_family": "static",
        }
    )

    package = payload["structure_package"]
    assert payload["status"] == "ok"
    assert package["source_artifact"]["snapshot_path"] == str(poscar.resolve())
    assert package["source_artifact"]["content_format"] == "poscar"
    assert package["source_artifact"]["content_hash"].startswith("sha256:")
    assert package["canonical_object"]["canonical_structure_path"] == str(poscar.resolve())
    assert package["domain_readiness"]["status"] == "PASS"


def test_structure_source_record_writes_snapshot_and_canonicalizes_from_source_artifact(
    tmp_path: Path,
) -> None:
    structure = import_structure_server()
    artifact_dir = tmp_path / "source_artifacts"
    fixture_payload = {
        "provider_id": "provider.cod",
        "record_id": "cod-pt",
        "content": "\n".join(
            [
                "Pt source POSCAR",
                "1.0",
                "8 0 0",
                "0 8 0",
                "0 0 18",
                "Pt",
                "2",
                "Cartesian",
                "0 0 0",
                "2 2 1.5",
            ]
        ),
        "content_format": "poscar",
    }

    source_payload = structure.structure_resolve_source_record(
        {
            "provider_id": "provider.cod",
            "record_id": "cod-pt",
            "fixture": fixture_payload,
            "write_source_artifact": True,
            "source_artifact_dir": str(artifact_dir),
        }
    )

    source_record = source_payload["source_record"]
    source_artifact = source_payload["source_artifact"]
    assert source_payload["status"] == "ok"
    assert source_artifact["status"] == "written"
    assert source_artifact["source_artifact_ref"].startswith("source-artifact:")
    assert source_record["source_artifact_ref"] == source_artifact["source_artifact_ref"]
    assert Path(source_artifact["snapshot_path"]).exists()
    assert source_artifact["content_hash"] == source_record["raw_hash"]
    assert source_artifact["content_format"] == "poscar"
    assert source_artifact["can_promote_to_claim_evidence"] is False

    package_payload = structure.structure_prepare_canonical_package(
        {
            "source_record": source_record,
            "task_family": "slab",
        }
    )

    package = package_payload["structure_package"]
    assert package_payload["status"] == "ok"
    assert package["source_artifact_ref"] == source_artifact["source_artifact_ref"]
    assert package["source_artifact"]["snapshot_path"] == source_artifact["snapshot_path"]
    assert package["canonical_object"]["structure_hash"] == source_artifact["content_hash"]
    assert package["conversion_receipt"]["input_ref"] == source_artifact["source_artifact_ref"]
    assert package["conversion_receipt"]["input_content_hash"] == source_artifact["content_hash"]
    assert package["task_family_structure_gate"]["status"] == "PASS"
    assert package["handoff_manifest_ref"].startswith("structure-handoff-manifest:")
    assert (
        package["handoff_manifest"]["source_artifact"]["content_hash"]
        == (source_artifact["content_hash"])
    )
    assert package["can_promote_to_claim_evidence"] is False


def test_structure_cif_source_artifact_canonicalizes_with_domain_readiness(
    tmp_path: Path,
) -> None:
    structure = import_structure_server()
    artifact_dir = tmp_path / "source_artifacts"
    cif_text = "\n".join(
        [
            "data_NaCl",
            "_symmetry_space_group_name_H-M 'P 1'",
            "_cell_length_a 5.6402",
            "_cell_length_b 5.6402",
            "_cell_length_c 5.6402",
            "_cell_angle_alpha 90",
            "_cell_angle_beta 90",
            "_cell_angle_gamma 90",
            "_symmetry_Int_Tables_number 1",
            "loop_",
            "_symmetry_equiv_pos_as_xyz",
            "'x, y, z'",
            "loop_",
            "_atom_site_label",
            "_atom_site_type_symbol",
            "_atom_site_fract_x",
            "_atom_site_fract_y",
            "_atom_site_fract_z",
            "Na1 Na 0 0 0",
            "Cl1 Cl 0.5 0.5 0.5",
            "",
        ]
    )
    source_payload = structure.structure_resolve_source_record(
        {
            "provider_id": "provider.cod",
            "record_id": "cod-nacl",
            "fixture": {
                "provider_id": "provider.cod",
                "record_id": "cod-nacl",
                "content": cif_text,
                "content_format": "cif",
            },
            "write_source_artifact": True,
            "source_artifact_dir": str(artifact_dir),
        }
    )

    package_payload = structure.structure_prepare_canonical_package(
        {
            "source_record": source_payload["source_record"],
            "task_family": "bulk",
        }
    )

    package = package_payload["structure_package"]
    readiness = package["domain_readiness"]
    assert package_payload["status"] == "ok"
    assert package["source_artifact"]["content_format"] == "cif"
    assert package["canonical_object"]["elements"] == ["Na", "Cl"]
    assert package["canonical_object"]["source_content_format"] == "cif"
    assert package["canonical_object"]["canonical_format"] == "poscar"
    assert package["conversion_receipt"]["conversion_rule"] == "cif_to_canonical_structure"
    assert package["conversion_receipt"]["tool_backend"] == "pymatgen"
    assert (
        package["conversion_receipt"]["input_content_hash"]
        == source_payload["source_artifact"]["content_hash"]
    )
    assert package["conversion_receipt"]["output_content_hash"].startswith("sha256:")
    assert readiness["status"] == "PASS"
    assert readiness["source_quality"]["status"] == "PASS"
    assert readiness["canonicalization"]["status"] == "PASS"
    assert readiness["conversion_receipt"]["status"] == "PASS"
    assert readiness["task_family_structure_gate"]["status"] == "PASS"
    assert readiness["can_promote_to_claim_evidence"] is False


def test_saved_structure_can_continue_to_vasp_input_bundle(tmp_path: Path) -> None:
    structure = import_structure_server()
    vasp = import_vasp_server()
    source_payload = structure.structure_resolve_source_record(
        {
            "provider_id": "provider.cod",
            "record_id": "cod-nacl",
            "project_root": str(tmp_path),
            "fixture": {
                "record_id": "cod-nacl",
                "content": "\n".join(
                    [
                        "data_NaCl",
                        "_symmetry_space_group_name_H-M 'P 1'",
                        "_cell_length_a 5.6402",
                        "_cell_length_b 5.6402",
                        "_cell_length_c 5.6402",
                        "_cell_angle_alpha 90",
                        "_cell_angle_beta 90",
                        "_cell_angle_gamma 90",
                        "_symmetry_Int_Tables_number 1",
                        "loop_",
                        "_symmetry_equiv_pos_as_xyz",
                        "'x, y, z'",
                        "loop_",
                        "_atom_site_label",
                        "_atom_site_type_symbol",
                        "_atom_site_fract_x",
                        "_atom_site_fract_y",
                        "_atom_site_fract_z",
                        "Na1 Na 0 0 0",
                        "Cl1 Cl 0.5 0.5 0.5",
                        "",
                    ]
                ),
                "content_format": "cif",
            },
            "write_source_artifact": True,
        }
    )
    package_payload = structure.structure_prepare_canonical_package(
        {"source_record": source_payload["source_record"], "task_family": "static"}
    )
    canonical_path = Path(
        package_payload["structure_package"]["canonical_object"]["canonical_structure_path"]
    )
    potcar = tmp_path / "POTCAR"
    potcar.write_text("VRHFIN =Na: s1\nVRHFIN =Cl: s2\n", encoding="utf-8")
    compiled = vasp.vasp_input_bundle_compile(
        {
            "project_root": str(tmp_path),
            "workdir": str(tmp_path / "vasp-input"),
            "task_family": "static",
            "poscar_path": str(canonical_path),
            "potcar_path": str(potcar),
            "write": True,
        }
    )

    assert compiled["status"] == "compiled"
    assert (tmp_path / "vasp-input" / "POSCAR").read_bytes() == canonical_path.read_bytes()
    assert (tmp_path / "vasp-input" / "INCAR").exists()
    assert (tmp_path / "vasp-input" / "KPOINTS").exists()
    assert compiled["submit_handoff"]["input_bundle_gate_status"] == "PASS"


def test_structure_source_record_live_mode_uses_registered_adapter_without_secret_leak(
    monkeypatch: Any,
) -> None:
    structure = import_structure_server()
    calls: list[str] = []

    def fake_fetch(url: str, timeout_seconds: int) -> dict[str, Any]:
        calls.append(url)
        assert timeout_seconds == 3
        return {
            "status_code": 200,
            "content": "data_9008467\n_cell_length_a 5.43\n",
            "content_type": "text/plain",
            "content_length": 31,
        }

    monkeypatch.setattr("servers.structure_sources._fetch_live_source", fake_fetch)
    payload = structure.structure_resolve_source_record(
        {
            "provider_id": "provider.cod",
            "record_id": "9008467",
            "mode": "live",
            "timeout_seconds": 3,
        }
    )

    assert calls == ["https://www.crystallography.net/cod/9008467.cif"]
    assert payload["status"] == "ok"
    assert payload["retrieval_status"] == "live_retrieved"
    assert payload["live_request"]["network_call_performed"] is True
    assert payload["live_request"]["response_status_code"] == 200
    assert payload["source_record"]["raw_hash"].startswith("sha256:")
    assert payload["source_record"]["content_preview"] is None
    assert payload["secret_values_exposed"] is False
    assert payload["can_promote_to_claim_evidence"] is False


def test_failed_live_source_without_body_has_no_content_hash(monkeypatch: Any) -> None:
    structure = import_structure_server()

    def fake_fetch(url: str, timeout_seconds: int) -> dict[str, Any]:
        assert url.endswith("/9008467.cif")
        assert timeout_seconds == 3
        return {
            "status_code": None,
            "raw_content": None,
            "content_type": None,
            "content_length": None,
            "bytes_hashed": None,
            "error_type": "URLError",
            "error_message": "connection timed out",
        }

    monkeypatch.setattr("servers.structure_sources._fetch_live_source", fake_fetch)
    payload = structure.structure_resolve_source_record(
        {
            "provider_id": "provider.cod",
            "record_id": "9008467",
            "mode": "live",
            "timeout_seconds": 3,
        }
    )

    assert payload["status"] == "review"
    assert payload["retrieval_status"] == "live_failed"
    assert payload["source_record"]["raw_hash"] is None


def test_structure_source_artifact_defaults_to_project_root_and_writes_provenance(
    tmp_path: Path,
) -> None:
    structure = import_structure_server()
    cif_text = "\n".join(
        [
            "data_NaCl",
            "_symmetry_space_group_name_H-M 'P 1'",
            "_cell_length_a 5.6402",
            "_cell_length_b 5.6402",
            "_cell_length_c 5.6402",
            "_cell_angle_alpha 90",
            "_cell_angle_beta 90",
            "_cell_angle_gamma 90",
            "_symmetry_Int_Tables_number 1",
            "loop_",
            "_symmetry_equiv_pos_as_xyz",
            "'x, y, z'",
            "loop_",
            "_atom_site_label",
            "_atom_site_type_symbol",
            "_atom_site_fract_x",
            "_atom_site_fract_y",
            "_atom_site_fract_z",
            "Na1 Na 0 0 0",
            "Cl1 Cl 0.5 0.5 0.5",
            "",
        ]
    )
    payload = structure.structure_resolve_source_record(
        {
            "provider_id": "provider.cod",
            "record_id": "9008467",
            "project_root": str(tmp_path),
            "fixture": {
                "record_id": "9008467",
                "content": cif_text,
                "content_format": "cif",
            },
            "write_source_artifact": True,
        }
    )

    artifact = payload["source_artifact"]
    snapshot = Path(artifact["snapshot_path"])
    provenance = Path(artifact["provenance_path"])
    assert snapshot.parent == tmp_path / "structures" / "sources"
    assert snapshot.exists()
    assert provenance.exists()
    metadata = json.loads(provenance.read_text(encoding="utf-8"))
    assert metadata["provider_id"] == "provider.cod"
    assert metadata["record_id"] == "9008467"
    assert metadata["content_hash"] == artifact["content_hash"]
    assert metadata["secret_values_exposed"] is False

    repeated = structure.structure_resolve_source_record(
        {
            "provider_id": "provider.cod",
            "record_id": "9008467",
            "project_root": str(tmp_path),
            "fixture": {
                "record_id": "9008467",
                "content": cif_text,
                "content_format": "cif",
            },
            "write_source_artifact": True,
        }
    )
    assert repeated["source_artifact"]["status"] == "reused"
    assert repeated["source_record"]["source_artifact_snapshot_path"] == str(snapshot)


def test_nomad_live_record_uses_record_specific_system_endpoint(
    tmp_path: Path, monkeypatch: Any
) -> None:
    structure = import_structure_server()
    calls: list[tuple[str, dict[str, str]]] = []

    def fake_fetch(
        url: str, timeout_seconds: int, headers: dict[str, str] | None = None
    ) -> dict[str, Any]:
        calls.append((url, headers or {}))
        assert timeout_seconds == 3
        return {
            "status_code": 200,
            "raw_content": "data_nomad\n_cell_length_a 5.64\n",
            "content_type": "chemical/x-cif",
            "content_length": 34,
            "bytes_hashed": 34,
        }

    monkeypatch.setattr("servers.structure_sources._fetch_live_source", fake_fetch)
    monkeypatch.delenv("CHEM_COMPUTE_NOMAD_ACCESS_TOKEN", raising=False)
    payload = structure.structure_resolve_source_record(
        {
            "provider_id": "provider.nomad",
            "record_id": "entry-123",
            "mode": "live",
            "timeout_seconds": 3,
            "project_root": str(tmp_path),
            "write_source_artifact": True,
        }
    )

    assert calls == [
        (
            "https://nomad-lab.eu/prod/v1/api/v1/systems/entry-123?format=cif",
            {"Accept": "chemical/x-cif"},
        )
    ]
    assert payload["status"] == "ok"
    assert payload["source_record"]["content_format"] == "cif"
    assert Path(payload["source_record"]["source_artifact_snapshot_path"]).exists()


def test_nomad_streamed_octet_structure_uses_requested_cif_format(
    tmp_path: Path, monkeypatch: Any
) -> None:
    structure = import_structure_server()

    def fake_fetch(
        url: str, timeout_seconds: int, headers: dict[str, str] | None = None
    ) -> dict[str, Any]:
        assert url.endswith("/systems/entry-123?format=cif")
        assert timeout_seconds == 3
        assert headers == {"Accept": "chemical/x-cif"}
        return {
            "status_code": 200,
            "raw_content": "data_nomad\n_cell_length_a 5.64\n",
            "content_type": "application/octet-stream",
            "content_length": 34,
            "bytes_hashed": 34,
        }

    monkeypatch.setattr("servers.structure_sources._fetch_live_source", fake_fetch)
    payload = structure.structure_resolve_source_record(
        {
            "provider_id": "provider.nomad",
            "record_id": "entry-123",
            "mode": "live",
            "timeout_seconds": 3,
            "project_root": str(tmp_path),
            "write_source_artifact": True,
        }
    )

    assert payload["status"] == "ok"
    assert payload["source_record"]["content_format"] == "cif"
    assert Path(payload["source_record"]["source_artifact_snapshot_path"]).suffix == ".cif"


def test_nomad_optional_token_is_sent_only_as_bearer_header(
    monkeypatch: Any,
) -> None:
    structure = import_structure_server()
    captured: list[dict[str, str]] = []

    def fake_fetch(
        url: str, timeout_seconds: int, headers: dict[str, str] | None = None
    ) -> dict[str, Any]:
        captured.append(headers or {})
        return {
            "status_code": 200,
            "raw_content": "data_nomad\n_cell_length_a 5.64\n",
            "content_type": "chemical/x-cif",
            "content_length": 34,
            "bytes_hashed": 34,
        }

    monkeypatch.setattr("servers.structure_sources._fetch_live_source", fake_fetch)
    monkeypatch.setenv("CHEM_COMPUTE_NOMAD_ACCESS_TOKEN", "configured-token-placeholder")
    payload = structure.structure_resolve_source_record(
        {
            "provider_id": "provider.nomad",
            "record_id": "entry-123",
            "mode": "live",
        }
    )

    assert payload["status"] == "ok"
    assert captured == [
        {
            "Accept": "chemical/x-cif",
            "Authorization": "Bearer configured-token-placeholder",
        }
    ]
    assert "configured-token-placeholder" not in json.dumps(payload, ensure_ascii=False)


def test_materials_project_rest_structure_payload_is_materialized_as_cif() -> None:
    structure = import_structure_server()
    from pymatgen.core import Lattice, Structure

    pmg_structure = Structure(
        Lattice.cubic(3.6),
        ["Cu"],
        [[0, 0, 0]],
    )
    result = structure._live_result_from_fetch(
        {
            "status_code": 200,
            "raw_content": json.dumps(
                {"data": [{"material_id": "mp-1", "structure": pmg_structure.as_dict()}]}
            ),
            "content_type": "application/json",
        },
        url="https://api.materialsproject.org/materials/summary/",
        adapter="materials_project_rest",
        provider=next(
            item
            for item in structure.STRUCTURE_PROVIDER_CATALOG
            if item["provider_id"] == "provider.materials-project"
        ),
        expected_record_id="mp-1",
    )

    assert result["content_format"] == "cif"
    assert result["raw_content"].startswith("# generated using pymatgen")
    assert result["raw_hash"].startswith("sha256:")


def test_materials_project_rest_rejects_unmatched_or_missing_structure() -> None:
    structure = import_structure_server()
    provider = next(
        item
        for item in structure.STRUCTURE_PROVIDER_CATALOG
        if item["provider_id"] == "provider.materials-project"
    )

    unmatched = structure._live_result_from_fetch(
        {
            "status_code": 200,
            "raw_content": json.dumps({"data": [{"material_id": "mp-other", "structure": {}}]}),
            "content_type": "application/json",
        },
        url="https://api.materialsproject.org/materials/summary/",
        adapter="materials_project_rest",
        provider=provider,
        expected_record_id="mp-requested",
    )
    missing = structure._live_result_from_fetch(
        {
            "status_code": 200,
            "raw_content": json.dumps({"data": [{"material_id": "mp-requested"}]}),
            "content_type": "application/json",
        },
        url="https://api.materialsproject.org/materials/summary/",
        adapter="materials_project_rest",
        provider=provider,
        expected_record_id="mp-requested",
    )

    for result in (unmatched, missing):
        assert result["status"] == "review"
        assert result["retrieval_status"] == "live_failed"
        assert result["raw_content"] is None
        assert result["live_request"]["error_type"] == "ValueError"
        assert "material_id" in result["live_request"]["error_message"]


def test_materials_project_mp_api_receives_configured_key_and_materializes_structure(
    monkeypatch: Any,
) -> None:
    structure = import_structure_server()
    from pymatgen.core import Lattice, Structure

    captured: list[str | None] = []
    pmg_structure = Structure(Lattice.cubic(3.6), ["Cu"], [[0, 0, 0]])

    class FakeSummary:
        def search(self, **kwargs: Any) -> list[Any]:
            assert kwargs["material_ids"] == ["mp-1"]
            assert "structure" in kwargs["fields"]
            return [
                types.SimpleNamespace(
                    material_id="mp-1", formula_pretty="Cu", structure=pmg_structure
                )
            ]

    class FakeMPRester:
        def __init__(self, api_key: str) -> None:
            captured.append(api_key)
            self.materials = types.SimpleNamespace(summary=FakeSummary())

        def __enter__(self) -> FakeMPRester:
            return self

        def __exit__(self, *args: Any) -> None:
            return None

    mp_module = types.ModuleType("mp_api")
    client_module = types.ModuleType("mp_api.client")
    client_module.MPRester = FakeMPRester
    mp_module.client = client_module
    monkeypatch.setitem(sys.modules, "mp_api", mp_module)
    monkeypatch.setitem(sys.modules, "mp_api.client", client_module)
    monkeypatch.setenv("CHEM_COMPUTE_MATERIALS_PROJECT_API_KEY", "configured-key-placeholder")

    result = structure._resolve_materials_project_live(
        next(
            item
            for item in structure.STRUCTURE_PROVIDER_CATALOG
            if item["provider_id"] == "provider.materials-project"
        ),
        "mp-1",
        timeout_seconds=3,
    )

    assert captured == ["configured-key-placeholder"]
    assert result["status"] == "ok"
    assert result["content_format"] == "cif"
    assert "configured-key-placeholder" not in json.dumps(result, ensure_ascii=False)


def test_pubchem_record_is_saved_as_adsorbate_xyz_and_used_for_model_building(
    tmp_path: Path, monkeypatch: Any
) -> None:
    structure = import_structure_server()
    source_payload = {
        "PC_Compounds": [
            {
                "id": {"id": {"cid": 2244}},
                "atoms": {"element": [8, 1, 1]},
                "coords": [
                    {
                        "type": [{"text": "3D"}],
                        "conformers": [
                            {"x": [0.0, 0.9, -0.3], "y": [0.0, 0.0, 0.8], "z": [0.0, 0.0, 0.0]}
                        ],
                    }
                ],
            }
        ]
    }

    def fake_fetch(url: str, timeout_seconds: int) -> dict[str, Any]:
        assert url.endswith("/compound/cid/2244/record/JSON?record_type=3d")
        assert timeout_seconds == 3
        raw = json.dumps(source_payload)
        return {
            "status_code": 200,
            "raw_content": raw,
            "content_type": "application/json",
            "content_length": len(raw),
            "bytes_hashed": len(raw),
        }

    monkeypatch.setattr("servers.structure_sources._fetch_live_source", fake_fetch)
    resolved = structure.structure_resolve_source_record(
        {
            "provider_id": "provider.pubchem",
            "record_id": "2244",
            "mode": "live",
            "timeout_seconds": 3,
            "project_root": str(tmp_path),
            "write_source_artifact": True,
        }
    )

    adsorbate = Path(resolved["source_record"]["source_artifact_snapshot_path"])
    assert resolved["status"] == "ok"
    assert resolved["source_record"]["content_format"] == "xyz"
    assert adsorbate.parent == tmp_path / "structures" / "sources"
    assert adsorbate.read_text(encoding="utf-8").splitlines()[0] == "3"
    assert resolved["next_steps"][0]["tool"] == "structure_build_adsorption_sites"

    slab = tmp_path / "POSCAR.slab"
    slab.write_text(
        "\n".join(
            [
                "Cu slab",
                "1.0",
                "6 0 0",
                "0 6 0",
                "0 0 12",
                "Cu",
                "1",
                "Cartesian",
                "0 0 2",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    built = structure.structure_build_adsorption_sites(
        {
            "slab_path": str(slab),
            "adsorbate_path": str(adsorbate),
            "output_dir": str(tmp_path / "adsorption-candidates"),
            "site_types": ["top"],
        }
    )

    assert built["status"] == "ok"
    assert len(built["candidates"]) == 1
    candidate = Path(built["candidates"][0]["path"])
    assert candidate.exists()
    candidate_structure = structure.parse_poscar(candidate)
    assert set(candidate_structure["symbols"]) == {"Cu", "H", "O"}


def test_structure_provider_catalog_distinguishes_canonical_and_metadata_sources() -> None:
    structure = import_structure_server()
    payload = structure.structure_provider_catalog({})
    providers = {provider["provider_id"]: provider for provider in payload["providers"]}

    assert providers["provider.cod"]["adapter_status"] == "live_http_available"
    assert providers["provider.materials-project"]["adapter_status"] == "live_sdk_requires_secret"
    assert providers["provider.jarvis"]["adapter_status"] == "live_http_available"
    assert providers["provider.oqmd"]["adapter_status"] == "metadata_only"
    assert providers["provider.aflow"]["adapter_status"] == "metadata_only"
    assert providers["provider.c2db"]["adapter_status"] == "metadata_only"
    assert providers["provider.rcsb-pdb"]["adapter_status"] == "metadata_only"
    assert providers["provider.nomad"]["adapter_status"] == "live_http_available"
    assert providers["provider.pubchem"]["adapter_status"] == "live_http_available"


def test_jarvis_live_record_uses_public_cif_adapter(tmp_path: Path, monkeypatch: Any) -> None:
    structure = import_structure_server()
    calls: list[str] = []

    def fake_fetch(url: str, timeout_seconds: int) -> dict[str, Any]:
        calls.append(url)
        assert timeout_seconds == 3
        return {
            "status_code": 200,
            "raw_content": "data_Si\n_cell_length_a 5.43\n",
            "content_type": "chemical/x-cif",
            "content_length": 31,
            "bytes_hashed": 31,
        }

    monkeypatch.setattr("servers.structure_sources._fetch_live_source", fake_fetch)
    payload = structure.structure_resolve_source_record(
        {
            "provider_id": "provider.jarvis",
            "record_id": "JVASP-1002",
            "mode": "live",
            "timeout_seconds": 3,
            "project_root": str(tmp_path),
            "write_source_artifact": True,
        }
    )

    assert calls == [
        "https://www.ctcms.nist.gov/~knc6/jsmol/VASP-FIGS/JVASP-1002/JVASP-1002_prem.cif"
    ]
    assert payload["status"] == "ok"
    assert payload["retrieval_status"] == "live_retrieved"
    assert payload["source_record"]["content_format"] == "cif"
    assert payload["next_steps"][0]["tool"] == "structure_prepare_canonical_package"
    snapshot = Path(payload["source_record"]["source_artifact_snapshot_path"])
    assert snapshot.parent == tmp_path / "structures" / "sources"
    assert snapshot.suffix == ".cif"
    assert snapshot.exists()


def test_jarvis_invalid_record_id_is_blocked_without_network(monkeypatch: Any) -> None:
    structure = import_structure_server()
    calls: list[str] = []

    def fake_fetch(url: str, timeout_seconds: int) -> dict[str, Any]:
        calls.append(url)
        raise AssertionError("invalid JARVIS IDs must not trigger a request")

    monkeypatch.setattr("servers.structure_sources._fetch_live_source", fake_fetch)
    payload = structure.structure_resolve_source_record(
        {"provider_id": "provider.jarvis", "record_id": "../JVASP-1002", "mode": "live"}
    )

    assert payload["status"] == "blocked"
    assert payload["retrieval_status"] == "blocked_invalid_record_id"
    assert payload["live_request"]["network_call_performed"] is False
    assert payload["source_artifact"]["status"] == "not_written"
    assert calls == []


def test_structure_adsorption_preflight_checks_height_lateral_and_potcar(tmp_path: Path) -> None:
    poscar = tmp_path / "POSCAR"
    potcar = tmp_path / "POTCAR"
    poscar.write_text(
        "\n".join(
            [
                "adsorption fixture",
                "1.0",
                "10 0 0",
                "0 10 0",
                "0 0 20",
                "Pt H",
                "2 1",
                "Cartesian",
                "0 0 0",
                "2 0 0",
                "1 1 2.2",
            ]
        ),
        encoding="utf-8",
    )
    potcar.write_text("VRHFIN =Pt: d9s1\nVRHFIN =H: s1\n", encoding="utf-8")
    process = start_mcp_server("structure")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "structure_adsorption_preflight",
                    "arguments": {
                        "structure_path": str(poscar),
                        "potcar_path": str(potcar),
                        "adsorbate_indices": [2],
                        "slab_indices": [0, 1],
                        "adsorbate_bond_pairs": [],
                        "min_adsorbate_height": 1.0,
                        "min_lateral_image_distance": 6.0,
                    },
                },
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])
        assert payload["status"] == "ok"
        assert payload["height_summary"]["min_height_above_slab"] == 2.2
        assert payload["potcar_summary"]["symbols"] == ["Pt", "H"]
        assert payload["problems"] == []
    finally:
        process.kill()


def test_structure_adsorption_batch_preflight_checks_selective_dynamics_and_vacuum(
    tmp_path: Path,
) -> None:
    good_poscar = tmp_path / "POSCAR.good"
    bad_poscar = tmp_path / "POSCAR.bad"
    potcar = tmp_path / "POTCAR"
    good_poscar.write_text(
        "\n".join(
            [
                "adsorption batch fixture good",
                "1.0",
                "10 0 0",
                "0 10 0",
                "0 0 20",
                "Pt H",
                "2 1",
                "Selective dynamics",
                "Cartesian",
                "0 0 0 F F F",
                "2 0 0 F F F",
                "1 1 2.5 T T T",
            ]
        ),
        encoding="utf-8",
    )
    bad_poscar.write_text(
        "\n".join(
            [
                "adsorption batch fixture bad",
                "1.0",
                "10 0 0",
                "0 10 0",
                "0 0 8",
                "Pt H",
                "2 1",
                "Cartesian",
                "0 0 0",
                "2 0 0",
                "1 1 0.3",
            ]
        ),
        encoding="utf-8",
    )
    potcar.write_text("VRHFIN =Pt: d9s1\nVRHFIN =H: s1\n", encoding="utf-8")
    process = start_mcp_server("structure")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "structure_adsorption_batch_preflight",
                    "arguments": {
                        "structure_paths": [str(good_poscar), str(bad_poscar)],
                        "potcar_path": str(potcar),
                        "adsorbate_indices": [2],
                        "slab_indices": [0, 1],
                        "fixed_layer_indices": [0, 1],
                        "adsorbate_bond_pairs": [],
                        "require_selective_dynamics": True,
                        "min_adsorbate_height": 1.0,
                        "min_adsorbate_slab_distance": 1.0,
                        "min_lateral_image_distance": 6.0,
                        "min_vacuum_thickness": 12.0,
                    },
                },
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])
        assert payload["status"] == "invalid"
        assert payload["count"] == 2
        assert payload["consistency_summary"]["valid_count"] == 1
        assert payload["consistency_summary"]["invalid_count"] == 1
        assert payload["consistency_summary"]["element_orders"] == [["Pt", "H"]]
        assert payload["invalid_paths"] == [str(bad_poscar.resolve())]
        assert payload["results"][0]["status"] == "ok"
        assert payload["results"][0]["selective_dynamics"]["unfixed_requested_indices"] == []
        assert payload["results"][0]["vacuum_thickness"] == 17.5
        assert payload["results"][1]["status"] == "invalid"
        assert "selective_dynamics_missing" in payload["results"][1]["problems"]
        assert "adsorbate_too_close_to_slab" in payload["results"][1]["problems"]
    finally:
        process.kill()


def test_structure_adsorption_preflight_rejects_unexpected_fixed_atoms(tmp_path: Path) -> None:
    poscar = tmp_path / "POSCAR"
    poscar.write_text(
        "\n".join(
            [
                "adsorption exact fixed mask fixture",
                "1.0",
                "10 0 0",
                "0 10 0",
                "0 0 20",
                "Pt H",
                "2 1",
                "Selective dynamics",
                "Cartesian",
                "0 0 0 F F F",
                "2 0 0 F F F",
                "1 1 2.5 T T T",
            ]
        ),
        encoding="utf-8",
    )
    structure = import_structure_server()

    payload = structure.structure_adsorption_preflight(
        {
            "structure_path": str(poscar),
            "adsorbate_indices": [2],
            "slab_indices": [0, 1],
            "fixed_layer_indices": [0],
            "adsorbate_bond_pairs": [],
            "require_selective_dynamics": True,
            "min_adsorbate_height": 1.0,
            "min_adsorbate_slab_distance": 1.0,
            "min_lateral_image_distance": 6.0,
            "min_vacuum_thickness": 12.0,
        }
    )

    assert payload["status"] == "invalid"
    assert "fixed_layer_mask_mismatch" in payload["problems"]
    assert payload["selective_dynamics"]["actual_fixed_indices"] == [0, 1]
    assert payload["selective_dynamics"]["unexpected_fixed_indices"] == [1]


@pytest.mark.parametrize("preferred", ["POSCAR", "CONTCAR"])
def test_structure_snapshot_duplicate_names_do_not_overwrite(
    tmp_path: Path, preferred: str
) -> None:
    structure = import_structure_server()
    source = tmp_path / "input"
    source.mkdir()
    for name in ("POSCAR", "CONTCAR"):
        (source / name).write_text(f"original {name}\n", encoding="utf-8")
    original = {path.name: path.read_bytes() for path in source.iterdir()}
    destination = tmp_path / "snapshot"
    result = structure.snapshot_structure_remote_workdir(
        remote_workdir=str(source),
        target="fixture-target",
        destination=destination,
        filenames=[preferred, "POSCAR", "CONTCAR"],
        max_file_bytes=2000,
        fixture_mode="local_snapshot",
    )
    assert result["status"] == "fixture"
    assert len(result["copied_files"]) == 2
    assert {path.name: path.read_bytes() for path in destination.iterdir()} == original
    assert {path.name: path.read_bytes() for path in source.iterdir()} == original
    with pytest.raises(FileExistsError):
        structure.snapshot_structure_remote_workdir(
            remote_workdir=str(source),
            target="fixture-target",
            destination=destination,
            filenames=[preferred],
            max_file_bytes=2000,
            fixture_mode="local_snapshot",
        )
    assert {path.name: path.read_bytes() for path in destination.iterdir()} == original


def test_structure_remote_adsorption_batch_preflight_uses_explicit_indices(
    tmp_path: Path,
) -> None:
    remote_root = tmp_path / "remote_structures"
    task_a = remote_root / "con2c_h2o_ads_relax"
    task_b = remote_root / "con2c_h2o_ads_static"
    write_adsorption_vasp_input_set(task_a, title="remote relax")
    write_adsorption_vasp_input_set(task_b, title="remote static")
    (task_a / "CONTCAR").write_text(
        (task_a / "POSCAR").read_text(encoding="utf-8"), encoding="utf-8"
    )
    (task_b / "CONTCAR").write_text(
        (task_b / "POSCAR").read_text(encoding="utf-8"), encoding="utf-8"
    )
    process = start_mcp_server("structure")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "structure_remote_adsorption_batch_preflight",
            {
                "target": "yzw-cluster",
                "workdirs": [str(task_a), str(task_b)],
                "structure_filename": "CONTCAR",
                "remote_fixture_mode": "local_snapshot",
                "adsorbate_indices": [2],
                "slab_indices": [0, 1],
                "adsorbate_bond_pairs": [],
                "min_adsorbate_height": 1.0,
                "min_lateral_image_distance": 6.0,
            },
        )

        assert payload["status"] == "ok"
        assert payload["backend"] == "remote"
        assert payload["count"] == 2
        assert [result["remote_workdir"] for result in payload["results"]] == [
            str(task_a),
            str(task_b),
        ]
        assert payload["results"][0]["adsorbate_indices"] == [2]
        assert payload["results"][0]["slab_indices"] == [0, 1]
        assert payload["results"][0]["periodic_representation"]["status"] == "ok"
        assert payload["results"][0]["evidence_paths"]["remote_structure_path"].endswith("/CONTCAR")
        assert Path(payload["results"][0]["evidence_paths"]["snapshot_structure_path"]).exists()
    finally:
        process.kill()


def test_structure_remote_snapshot_blocks_case_insensitive_sensitive_payloads(
    tmp_path: Path, monkeypatch: Any
) -> None:
    structure = import_structure_server()
    import chem_mcp_shared

    calls: list[dict[str, Any]] = []
    data = b"sensitive bytes"
    encoded = base64.b64encode(data).decode("ascii")
    digest = hashlib.sha256(data).hexdigest()
    remote_workdir = "/home/gengzi/yzw/structure/run"
    marker = f"__CHEM_TRANSPORT_PATH_V1__|observed|{remote_workdir.encode('utf-8').hex()}|\n"
    for name in ["potcar", "WaVeCaR", "aeccar2"]:
        stdout = "\n".join(
            [
                f"__CHEM_FILE_META__|{name}|15|metadata_only|{digest}",
                f"__CHEM_FILE__|{name}|15",
                encoded,
                "__CHEM_ENDFILE__",
            ]
        )

        def fake_remote_snapshot_process(_stdout: str = stdout, **kwargs: Any) -> dict[str, Any]:
            calls.append(kwargs)
            return {"status": "completed", "stdout": _stdout, "stderr": marker}

        monkeypatch.setattr(
            chem_mcp_shared, "run_remote_snapshot_process", fake_remote_snapshot_process
        )
        destination = tmp_path / f"snapshot-{name}"
        result = structure.snapshot_structure_remote_workdir(
            remote_workdir=remote_workdir,
            target="yzw-cluster",
            destination=destination,
            filenames=[name],
            max_file_bytes=100,
            fixture_mode="",
        )

        assert result["status"] == "BLOCK"
        assert result["failure_class"] == "remote_snapshot_protocol"
        assert result["blockers"] == ["remote_snapshot_sensitive_body_forbidden"]
        assert not (destination / name).exists()
    assert all('tr "[:lower:]" "[:upper:]"' in call["remote_command"] for call in calls)


def test_structure_remote_adsorption_preflight_requires_explicit_atom_groups(
    tmp_path: Path,
) -> None:
    remote_workdir = tmp_path / "remote_structure"
    write_adsorption_vasp_input_set(remote_workdir)
    for name in ["potcar", "WaVeCaR", "aeccar2"]:
        (remote_workdir / name).write_bytes(b"sensitive bytes")
    process = start_mcp_server("structure")
    try:
        initialize_mcp(process)
        for structure_filename in ["potcar", "WaVeCaR"]:
            payload = call_mcp_tool(
                process,
                "structure_remote_adsorption_batch_preflight",
                {
                    "target": "yzw-cluster",
                    "workdirs": [str(remote_workdir)],
                    "structure_filename": structure_filename,
                    "remote_fixture_mode": "local_snapshot",
                },
            )
            result = payload["results"][0]
            assert result["status"] == "review"
            assert result["adsorbate_indices"] == []
            assert result["slab_indices"] == []
            assert "adsorbate_indices_required_for_geometry_diagnostics" in result["review_reasons"]
            snapshot = Path(result["snapshot_workdir"])
            assert result["evidence_paths"]["snapshot_potcar_path"] is None
            for name in ["potcar", "WaVeCaR", "aeccar2", "POTCAR"]:
                assert not (snapshot / name).exists()
    finally:
        process.kill()


def test_structure_remote_adsorption_batch_preflight_parent_model_does_not_apply_adsorption_vacuum_rule(
    tmp_path: Path,
) -> None:
    remote_root = tmp_path / "remote_structures"
    parent = remote_root / "parent_dual_relax"
    write_minimal_vasp_input_set(parent)
    (parent / "CONTCAR").write_text(
        "\n".join(
            [
                "compact interface parent",
                "1.0",
                "10 0 0",
                "0 10 0",
                "0 0 36",
                "Co C N",
                "1 1 1",
                "Cartesian",
                "0 0 0",
                "1 1 18",
                "2 2 35.3",
            ]
        ),
        encoding="utf-8",
    )
    process = start_mcp_server("structure")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "structure_remote_adsorption_batch_preflight",
            {
                "target": "yzw-cluster",
                "workdirs": [str(parent)],
                "structure_filename": "CONTCAR",
                "remote_fixture_mode": "local_snapshot",
                "task_family": "parent",
                "min_vacuum_thickness": 12.0,
            },
            1,
        )

        assert payload["status"] == "ok"
        result = payload["results"][0]
        assert result["status"] == "review"
        assert result["model_type"] == "parent"
        assert result["adsorption_rules_applied"] is False
        assert (
            result["source_poscar_sha256"]
            == hashlib.sha256((parent / "CONTCAR").read_bytes()).hexdigest()
        )
        assert result["problems"] == []
        assert "slab_vacuum_too_thin" not in result["problems"]
    finally:
        process.kill()


def test_structure_remote_adsorption_batch_preflight_interface_parent_skips_adsorption_rules(
    tmp_path: Path,
) -> None:
    remote_root = tmp_path / "remote_structures"
    parent = remote_root / "parent_dual_relax"
    write_minimal_vasp_input_set(parent)
    (parent / "CONTCAR").write_text(
        "\n".join(
            [
                "compact interface parent",
                "1.0",
                "10 0 0",
                "0 10 0",
                "0 0 36",
                "Co C N",
                "1 1 1",
                "Cartesian",
                "0 0 0",
                "1 1 18",
                "2 2 35.3",
            ]
        ),
        encoding="utf-8",
    )
    process = start_mcp_server("structure")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "structure_remote_adsorption_batch_preflight",
            {
                "target": "yzw-cluster",
                "workdirs": [str(parent)],
                "structure_filename": "CONTCAR",
                "remote_fixture_mode": "local_snapshot",
                "model_type": "interface_parent",
                "task_family": "relax",
                "min_vacuum_thickness": 12.0,
            },
            1,
        )

        assert payload["status"] == "ok"
        result = payload["results"][0]
        assert result["status"] == "review"
        assert result["model_type"] == "parent"
        assert result["adsorption_rules_applied"] is False
        assert result["problems"] == []
        assert "slab_vacuum_too_thin" not in result["problems"]
    finally:
        process.kill()


def test_structure_required_high_level_builders_run_on_fixtures(tmp_path: Path) -> None:
    base = tmp_path / "POSCAR.base"
    base.write_text(
        "\n".join(
            [
                "Pt slab",
                "1.0",
                "8 0 0",
                "0 8 0",
                "0 0 16",
                "Pt",
                "2",
                "Cartesian",
                "0 0 0",
                "2 2 1.5",
            ]
        ),
        encoding="utf-8",
    )
    adsorbate = tmp_path / "H.xyz"
    adsorbate.write_text("1\nH\nH 0 0 0\n", encoding="utf-8")
    potcar = tmp_path / "POTCAR"
    potcar.write_text("VRHFIN =Pt: d9s1\nVRHFIN =H: s1\n", encoding="utf-8")
    process = start_mcp_server(
        "structure", env_overrides={"CHEM_COMPUTE_PROJECT_ROOT": str(tmp_path)}
    )
    try:
        initialize_mcp(process)
        slab = call_mcp_tool(
            process,
            "structure_build_slab",
            {
                "input_path": str(base),
                "output_path": str(tmp_path / "POSCAR.slab"),
                "miller_index": [1, 1, 1],
                "layers": 3,
                "vacuum": 18,
            },
            1,
        )
        assert slab["status"] in {"completed", "planned"}
        assert Path(slab["output_path"]).exists()

        sites = call_mcp_tool(
            process,
            "structure_build_adsorption_sites",
            {
                "slab_path": str(slab["output_path"]),
                "adsorbate_path": str(adsorbate),
                "output_dir": str(tmp_path / "ads_sites"),
                "site_types": ["top", "bridge", "hollow"],
                "height": 1.8,
                "freeze_policy": {"mode": "bottom_layers", "layer_count": 1},
            },
            2,
        )
        assert sites["status"] == "ok"
        assert len(sites["candidates"]) == 3
        assert all(Path(candidate["path"]).exists() for candidate in sites["candidates"])
        assert all(
            candidate["constraint_verification"]["status"] == "verified"
            for candidate in sites["candidates"]
        )

        interface = call_mcp_tool(
            process,
            "structure_build_interface",
            {
                "film_path": str(base),
                "substrate_path": str(base),
                "output_path": str(tmp_path / "POSCAR.interface"),
                "gap": 2.5,
            },
            3,
        )
        assert interface["status"] == "ok"
        assert Path(interface["output_path"]).exists()

        vacancy = call_mcp_tool(
            process,
            "structure_build_defect",
            {
                "structure_path": str(base),
                "output_path": str(tmp_path / "POSCAR.vacancy"),
                "defect_type": "vacancy",
                "site_index": 0,
            },
            4,
        )
        assert vacancy["status"] == "ok"
        assert vacancy["defect"]["type"] == "vacancy"

        dopant = call_mcp_tool(
            process,
            "structure_build_dopant",
            {
                "structure_path": str(base),
                "output_path": str(tmp_path / "POSCAR.dopant"),
                "site_index": 1,
                "dopant_symbol": "Au",
            },
            5,
        )
        assert dopant["status"] == "ok"
        assert "Au" in dopant["symbols"]

        vacancy_interstitial = call_mcp_tool(
            process,
            "structure_build_vacancy_interstitial",
            {
                "structure_path": str(base),
                "output_dir": str(tmp_path / "vi"),
                "vacancy_indices": [0],
                "interstitial_symbol": "H",
                "interstitial_frac": [0.5, 0.5, 0.5],
            },
            6,
        )
        assert vacancy_interstitial["status"] == "ok"
        assert Path(vacancy_interstitial["vacancy_path"]).exists()
        assert Path(vacancy_interstitial["interstitial_path"]).exists()

        batch = call_mcp_tool(
            process,
            "structure_batch_generate_candidates",
            {
                "structure_path": str(base),
                "adsorbate_path": str(adsorbate),
                "output_dir": str(tmp_path / "batch"),
                "task_family": "adsorption",
            },
            7,
        )
        assert batch["status"] == "ok"
        assert len(batch["candidates"]) >= 3

        candidate = sites["candidates"][0]
        adsorbate_indices = candidate["adsorbate_indices"]
        slab_indices = [
            index
            for index in range(candidate["fingerprint"]["atom_count"])
            if index not in set(adsorbate_indices)
        ]
        preflight = call_mcp_tool(
            process,
            "structure_scientific_preflight_by_task_family",
            {
                "task_family": "adsorption",
                "structure_path": candidate["path"],
                "potcar_path": str(potcar),
                "adsorbate_indices": adsorbate_indices,
                "slab_indices": slab_indices,
                "adsorbate_bond_pairs": [],
                "min_adsorbate_height": 1.0,
            },
            8,
        )
        assert preflight["status"] == "ok"
        assert preflight["task_family"] == "adsorption"
        assert preflight["preflight"]["problems"] == []
    finally:
        process.kill()


def test_structure_builders_emit_receipt_lineage_fingerprint_and_selection_policy(
    tmp_path: Path,
) -> None:
    structure = import_structure_server()
    base = tmp_path / "POSCAR.base"
    base.write_text(
        "\n".join(
            [
                "Pt slab",
                "1.0",
                "8 0 0",
                "0 8 0",
                "0 0 16",
                "Pt",
                "2",
                "Cartesian",
                "0 0 0",
                "2 2 1.5",
            ]
        ),
        encoding="utf-8",
    )
    adsorbate = tmp_path / "H.xyz"
    adsorbate.write_text("1\nH\nH 0 0 0\n", encoding="utf-8")

    adsorption = structure.structure_build_adsorption_sites(
        {
            "slab_path": str(base),
            "adsorbate_path": str(adsorbate),
            "output_dir": str(tmp_path / "ads_sites"),
            "site_types": ["top", "bridge"],
            "height": 1.8,
        }
    )
    assert adsorption["status"] == "ok"
    assert adsorption["selection_policy"]["policy"] == "enumerate_requested_adsorption_sites"
    assert adsorption["can_promote_to_success"] is False
    assert adsorption["can_promote_to_claim_evidence"] is False
    assert adsorption["publication_ready"] is False
    assert len(adsorption["candidates"]) == 2
    for rank, candidate in enumerate(adsorption["candidates"]):
        assert Path(candidate["path"]).exists()
        assert candidate["builder_receipt"]["builder_receipt_id"].startswith(
            "structure-builder-receipt:"
        )
        assert candidate["builder_receipt"]["operation"] == "build_adsorption_candidate"
        assert candidate["builder_receipt"]["output_hash"].startswith("sha256:")
        assert candidate["lineage"]["parent_refs"]
        assert candidate["lineage"]["operation"] == "build_adsorption_candidate"
        assert (
            candidate["fingerprint"]["content_hash"] == candidate["builder_receipt"]["output_hash"]
        )
        assert candidate["fingerprint"]["atom_count"] == 3
        assert candidate["selection_policy"]["candidate_rank"] == rank
        assert candidate["selection_policy"]["dedupe_key"] == candidate["fingerprint"]["dedupe_key"]
        assert candidate["can_promote_to_success"] is False
        assert candidate["can_promote_to_claim_evidence"] is False
        assert candidate["publication_ready"] is False

    interface = structure.structure_build_interface(
        {
            "film_path": str(base),
            "substrate_path": str(base),
            "output_path": str(tmp_path / "POSCAR.interface"),
            "gap": 2.5,
        }
    )
    assert interface["status"] == "ok"
    assert interface["builder_receipt"]["operation"] == "build_interface_candidate"
    assert interface["lineage"]["parent_refs"]
    assert interface["fingerprint"]["content_hash"].startswith("sha256:")
    assert interface["selection_policy"]["policy"] == "single_interface_candidate_requires_review"
    assert interface["can_promote_to_success"] is False
    assert interface["can_promote_to_claim_evidence"] is False

    defect = structure.structure_build_defect(
        {
            "structure_path": str(base),
            "output_path": str(tmp_path / "POSCAR.vacancy"),
            "defect_type": "vacancy",
            "site_index": 0,
        }
    )
    assert defect["status"] == "ok"
    assert defect["builder_receipt"]["operation"] == "build_defect_candidate"
    assert defect["lineage"]["operation"] == "build_defect_candidate"
    assert defect["fingerprint"]["composition"] == {"Pt": 1}
    assert defect["selection_policy"]["policy"] == "single_defect_candidate_requires_review"
    assert defect["can_promote_to_claim_evidence"] is False


def test_adsorption_builder_maps_adsorbate_indices_after_element_grouping(tmp_path: Path) -> None:
    structure = import_structure_server()
    slab = tmp_path / "POSCAR.slab"
    slab.write_text(
        "\n".join(
            [
                "AgCu slab",
                "1.0",
                "8 0 0",
                "0 8 0",
                "0 0 16",
                "Ag Cu",
                "1 1",
                "Cartesian",
                "0 0 0",
                "2 2 1.5",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    adsorbate = tmp_path / "NO2.xyz"
    adsorbate.write_text("3\nNO2\nN 0 0 0\nO 0.5 0 0\nO -0.5 0 0\n", encoding="utf-8")

    result = structure.structure_build_adsorption_sites(
        {
            "slab_path": str(slab),
            "adsorbate_path": str(adsorbate),
            "output_dir": str(tmp_path / "out"),
            "site_types": ["top"],
        }
    )
    candidate = result["candidates"][0]
    parsed = structure.parse_poscar(Path(candidate["path"]))
    indices = candidate["adsorbate_indices"]
    assert candidate["adsorbate_indices_index_base"] == 0
    assert [parsed["atom_symbols"][index] for index in indices] == ["N", "O", "O"]
    assert indices == [2, 3, 4]


def test_adsorption_builder_preserves_selective_flags_through_grouping(tmp_path: Path) -> None:
    structure = import_structure_server()
    slab = tmp_path / "POSCAR.slab"
    slab.write_text(
        "\n".join(
            [
                "AgCu slab",
                "1.0",
                "8 0 0",
                "0 8 0",
                "0 0 16",
                "Ag Cu",
                "1 1",
                "Selective dynamics",
                "Cartesian",
                "0 0 0 F F F",
                "2 2 1.5 T T T",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    adsorbate = tmp_path / "NO2.xyz"
    adsorbate.write_text("3\nNO2\nN 0 0 0\nO 0.5 0 0\nO -0.5 0 0\n", encoding="utf-8")

    result = structure.structure_build_adsorption_sites(
        {
            "slab_path": str(slab),
            "adsorbate_path": str(adsorbate),
            "output_dir": str(tmp_path / "out"),
            "site_types": ["top"],
        }
    )
    parsed = structure.parse_poscar(Path(result["candidates"][0]["path"]))
    assert parsed["selective_dynamics"] is True
    assert parsed["selective_flags"] == [
        [False, False, False],
        [True, True, True],
        [True, True, True],
        [True, True, True],
        [True, True, True],
    ]


def test_adsorption_builder_freezes_bottom_layers_and_verifies_identity_on_tilted_wrapped_slab(
    tmp_path: Path,
) -> None:
    structure = import_structure_server()
    slab = tmp_path / "POSCAR.slab"
    slab.write_text(
        "\n".join(
            [
                "tilted wrapped Ag O slab",
                "1.0",
                "4 0 0",
                "0 4 4",
                "0 -14 14",
                "Ag O",
                "4 1",
                "Direct",
                "0.1 0.1 0.82",
                "0.6 0.1 0.88",
                "0.1 0.6 0.94",
                "0.6 0.6 0.0",
                "0.3 0.3 0.94",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    adsorbate = tmp_path / "O.xyz"
    adsorbate.write_text("1\nO adsorbate\nO 0 0 0\n", encoding="utf-8")
    output_dir = tmp_path / "adsorption"

    payload = structure.structure_build_adsorption_sites(
        {
            "slab_path": str(slab),
            "adsorbate_path": str(adsorbate),
            "output_dir": str(output_dir),
            "site_types": ["top"],
            "height": 1.8,
            "freeze_policy": {
                "mode": "bottom_layers",
                "layer_count": 2,
                "layer_tolerance_angstrom": 0.35,
            },
        }
    )

    candidate = payload["candidates"][0]
    parsed = structure.parse_poscar(Path(candidate["path"]))
    assert candidate["freeze_policy"] == {
        "mode": "bottom_layers",
        "layer_count": 2,
        "layer_tolerance_angstrom": 0.35,
    }
    assert candidate["surface_layer_analysis"]["surface_normal"] == pytest.approx(
        [0.0, -(2**-0.5), 2**-0.5]
    )
    assert candidate["surface_layer_analysis"]["bottom_side"].startswith("first substrate layer")
    assert [
        layer["source_atom_indices"] for layer in candidate["surface_layer_analysis"]["layers"]
    ] == [
        [0],
        [1],
        [2, 4],
        [3],
    ]
    assert candidate["adsorbate_indices"] == [5]
    assert candidate["substrate_indices"] == [0, 1, 2, 3, 4]
    assert candidate["fixed_atom_indices"] == [0, 1]
    assert parsed["atom_symbols"] == ["Ag", "Ag", "Ag", "Ag", "O", "O"]
    assert parsed["selective_flags"] == [
        [False, False, False],
        [False, False, False],
        [True, True, True],
        [True, True, True],
        [True, True, True],
        [True, True, True],
    ]
    identity_map = candidate["atom_identity_map"]
    assert identity_map[4]["role"] == "substrate"
    assert identity_map[4]["source_atom_index"] == 4
    assert identity_map[5]["role"] == "adsorbate"
    assert identity_map[5]["source_atom_index"] == 0
    assert identity_map[4]["element"] == identity_map[5]["element"] == "O"
    assert identity_map[5]["selective_dynamics"] == ["T", "T", "T"]
    assert candidate["constraint_verification"]["status"] == "verified"
    assert set(candidate["constraint_verification"]["checks"].values()) == {"pass"}
    assert candidate["constraint_verification"]["poscar_sha256"].startswith("sha256:")
    assert (
        candidate["atom_identity_map_sha256"]
        == candidate["constraint_verification"]["atom_identity_map_sha256"]
    )

    normal = candidate["surface_layer_analysis"]["surface_normal"]
    top_projection = max(
        sum(parsed["cartesian"][index][axis] * normal[axis] for axis in range(3)) for index in [3]
    )
    adsorbate_projection = sum(
        parsed["cartesian"][candidate["adsorbate_indices"][0]][axis] * normal[axis]
        for axis in range(3)
    )
    period = candidate["surface_layer_analysis"]["periodic_normal_length_angstrom"]
    assert (adsorbate_projection - top_projection) % period == pytest.approx(1.8)


def test_adsorption_builder_rejects_ambiguous_periodic_vacuum_for_freeze_policy(
    tmp_path: Path,
) -> None:
    structure = import_structure_server()
    slab = tmp_path / "POSCAR.bulk-like"
    slab.write_text(
        "\n".join(
            [
                "ambiguous periodic layers",
                "1.0",
                "4 0 0",
                "0 4 0",
                "0 0 8",
                "Ag",
                "2",
                "Direct",
                "0 0 0",
                "0 0 0.5",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    adsorbate = tmp_path / "H.xyz"
    adsorbate.write_text("1\nH\nH 0 0 0\n", encoding="utf-8")

    with pytest.raises(ValueError, match="vacuum gap is ambiguous"):
        structure.structure_build_adsorption_sites(
            {
                "slab_path": str(slab),
                "adsorbate_path": str(adsorbate),
                "output_dir": str(tmp_path / "out"),
                "site_types": ["top"],
                "freeze_policy": {"mode": "bottom_layers", "layer_count": 1},
            }
        )


def test_adsorption_poscar_verifier_rejects_non_tf_constraint_token(tmp_path: Path) -> None:
    structure = import_structure_server()
    poscar = tmp_path / "POSCAR.invalid-flags"
    poscar.write_text(
        "\n".join(
            [
                "invalid flag token",
                "1.0",
                "4 0 0",
                "0 4 0",
                "0 0 10",
                "Ag",
                "1",
                "Selective dynamics",
                "Cartesian",
                "0 0 0 X F F",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="poscar_selective_flags_invalid"):
        structure.parse_poscar(poscar)


def test_parse_poscar_negative_scale_targets_cell_volume(tmp_path: Path) -> None:
    structure = import_structure_server()
    poscar = tmp_path / "POSCAR.negative-scale"
    poscar.write_text(
        "\n".join(
            [
                "negative volume scale",
                "-27",
                "2 0 0",
                "0 2 0",
                "0 0 2",
                "Ag",
                "1",
                "Direct",
                "0 0 0.25",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    parsed = structure.parse_poscar(poscar)

    assert parsed["lattice"][0] == pytest.approx([3, 0, 0])
    assert parsed["lattice"][1] == pytest.approx([0, 3, 0])
    assert parsed["lattice"][2] == pytest.approx([0, 0, 3])
    assert parsed["cartesian"][0] == pytest.approx([0, 0, 0.75])


def test_parse_poscar_rejects_nonempty_content_after_declared_coordinates(
    tmp_path: Path,
) -> None:
    structure = import_structure_server()
    poscar = tmp_path / "POSCAR.trailing"
    poscar.write_text(
        "\n".join(
            [
                "trailing content must be rejected",
                "1.0",
                "4 0 0",
                "0 4 0",
                "0 0 10",
                "Ag",
                "1",
                "Direct",
                "0 0 0.2",
                "Cartesian",
                "0 0 0",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="poscar_nonempty_trailing_content"):
        structure.parse_poscar(poscar)
    blocked = structure.structure_adsorption_preflight({"structure_path": str(poscar)})
    assert blocked["status"] == "invalid"
    assert blocked["problems"] == ["poscar_nonempty_trailing_content"]
    assert blocked["source_poscar_sha256"] == hashlib.sha256(poscar.read_bytes()).hexdigest()


def test_adsorption_preflight_reviews_periodic_split_and_previews_whole_system_translation(
    tmp_path: Path,
) -> None:
    structure = import_structure_server()
    source = tmp_path / "POSCAR.source"
    corrected = tmp_path / "POSCAR.corrected"

    def write_candidate(
        path: Path, adsorbate_x: tuple[float, float], slab_x: tuple[float, float]
    ) -> None:
        path.write_text(
            "\n".join(
                [
                    "periodic adsorption diagnostic",
                    "1.0",
                    "10 0 0",
                    "0 10 0",
                    "0 0 20",
                    "Pt O",
                    "2 2",
                    "Selective dynamics",
                    "Direct",
                    f"{slab_x[0]} 0.1 0.3 F F F",
                    f"{slab_x[1]} 0.1 0.4 F F F",
                    f"{adsorbate_x[0]} 0.5 0.6 T T T",
                    f"{adsorbate_x[1]} 0.52 0.6 T T T",
                ]
            )
            + "\n",
            encoding="utf-8",
        )

    write_candidate(source, (0.98, 3.02), (0.1, 0.3))
    write_candidate(corrected, (0.48, 0.52), (0.6, 0.8))
    arguments = {
        "adsorbate_indices": [2, 3],
        "slab_indices": [0, 1],
        "fixed_layer_indices": [0, 1],
        "adsorbate_bond_pairs": [[2, 3]],
        "require_selective_dynamics": True,
        "min_adsorbate_height": 1.0,
        "min_adsorbate_slab_distance": 1.0,
        "min_lateral_image_distance": 6.0,
        "min_vacuum_thickness": 12.0,
    }

    source_result = structure.structure_adsorption_preflight(
        {"structure_path": str(source), **arguments, "_adsorption_centering": False}
    )
    corrected_result = structure.structure_adsorption_preflight(
        {"structure_path": str(corrected), **arguments}
    )

    assert source_result["status"] == "review"
    assert (
        source_result["periodic_representation"]["in_plane_axes"]["x"]["crosses_cell_boundary"]
        is True
    )
    assert source_result["periodic_representation"]["writes_structure"] is False
    normalized = structure.structure_adsorption_preflight({"structure_path": str(source), **arguments})
    assert normalized["status"] == "ok", normalized
    assert normalized["adsorption_centering"]["rechecked"] is True
    assert normalized["adsorption_centering"]["published"] is False
    assert normalized["periodic_representation"]["status"] == "ok"
    assert normalized["adsorption_centering"]["files"]["POSCAR"]["source_sha256"] == hashlib.sha256(source.read_bytes()).hexdigest()
    source_review = source_result["periodic_representation"]["transform_review"]
    corrected_review = corrected_result["periodic_representation"]["transform_review"]
    assert source_review["source_poscar_sha256"] == hashlib.sha256(source.read_bytes()).hexdigest()
    assert source_review["source_geometry_sha256"] != source_review["preview_geometry_sha256"]
    assert source_review["preview_geometry_sha256"] == corrected_review["source_geometry_sha256"]
    assert source_review["translation_cartesian_angstrom"] == pytest.approx([5.0, 0.0, 0.0])
    assert source_result["vertical_layout"]["vacuum_above_highest_atom_angstrom"] == pytest.approx(
        8.0
    )
    assert source_result["selective_dynamics"]["actual_fixed_indices"] == [0, 1]

    assert corrected_result["status"] == "ok"
    assert (
        corrected_result["periodic_representation"]["in_plane_axes"]["x"]["crosses_cell_boundary"]
        is False
    )
    assert corrected_result["key_bond_lengths"][0]["distance_angstrom"] == pytest.approx(
        source_result["key_bond_lengths"][0]["distance_angstrom"]
    )
    assert corrected_result["nearest_adsorbate_slab_distance"] == pytest.approx(
        source_result["nearest_adsorbate_slab_distance"]
    )
    assert corrected_result["vertical_layout"]["adsorbate_fractional_z_range"] == pytest.approx(
        source_result["vertical_layout"]["adsorbate_fractional_z_range"]
    )


@pytest.mark.parametrize(
    ("coordinates", "span", "crosses"),
    [
        ([[0.98, 0.5, 0.6]], 0.0, False),
        ([[1.98, 0.5, 0.6], [2.02, 0.6, 0.6]], 0.04, True),
    ],
)
def test_adsorption_periodic_representation_checks_wrapped_span(coordinates, span, crosses):
    structure = import_structure_server()
    snapshot = {
        "fractional": coordinates,
        "lattice": [[10.0, 0.0, 0.0], [0.0, 10.0, 0.0], [0.0, 0.0, 20.0]],
        "atom_symbols": ["O"] * len(coordinates),
        "selective_flags": [],
        "source_poscar_sha256": "a" * 64,
    }
    result = structure.adsorption_periodic_representation(snapshot, list(range(len(coordinates))))
    assert result["in_plane_axes"]["x"]["minimum_periodic_span"] == pytest.approx(span)
    assert result["in_plane_axes"]["x"]["crosses_cell_boundary"] is crosses
    assert result["in_plane_axes"]["x"]["continuous_inside_cell_after_translation"] is True


def test_slab_layer_tolerance_limits_total_layer_projection_span() -> None:
    structure = import_structure_server()

    surface = structure.infer_slab_layers(
        {
            "lattice": [[4.0, 0.0, 0.0], [0.0, 4.0, 0.0], [0.0, 0.0, 12.0]],
            "cartesian": [
                [0.0, 0.0, 0.0],
                [0.0, 0.0, 0.30],
                [0.0, 0.0, 0.50],
                [0.0, 0.0, 5.0],
            ],
        },
        [0, 1, 2, 3],
        tolerance_angstrom=0.35,
    )

    assert [layer["source_atom_indices"] for layer in surface["layers"]] == [
        [0, 1],
        [2],
        [3],
    ]
    assert all(
        layer["projection_max_angstrom"] - layer["projection_min_angstrom"] <= 0.35
        for layer in surface["layers"]
    )


def test_structure_build_slab_blocks_instead_of_writing_fallback(
    monkeypatch: Any, tmp_path: Path
) -> None:
    structure = import_structure_server()
    base = tmp_path / "POSCAR.base"
    output = tmp_path / "POSCAR.slab"
    base.write_text(
        "\n".join(
            [
                "Pt bulk",
                "1.0",
                "4 0 0",
                "0 4 0",
                "0 0 4",
                "Pt",
                "1",
                "Cartesian",
                "0 0 0",
            ]
        ),
        encoding="utf-8",
    )

    def fail_surface(**_kwargs: Any) -> dict[str, Any]:
        return {
            "status": "failed",
            "failure_class": "tool_failed",
            "stderr": "unsupported Miller index for fixture",
        }

    monkeypatch.setattr(structure, "run_process", fail_surface)

    payload = structure.structure_build_slab(
        {
            "input_path": str(base),
            "output_path": str(output),
            "miller_index": [9, 9, 9],
            "layers": 3,
            "vacuum": 18,
        }
    )

    assert payload["status"] == "BLOCK"
    assert "slab_generation_failed" in payload["blockers"]
    assert "fallback_slab_disabled" in payload["blockers"]
    assert payload["output_written"] is False
    assert not output.exists()


def test_structure_build_slab_writes_a_real_vasp_candidate(tmp_path: Path) -> None:
    structure = import_structure_server()
    base = tmp_path / "POSCAR.base"
    output = tmp_path / "POSCAR.slab"
    base.write_text(
        "\n".join(
            [
                "Pt bulk",
                "1.0",
                "4 0 0",
                "0 4 0",
                "0 0 4",
                "Pt",
                "1",
                "Cartesian",
                "0 0 0",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    payload = structure.structure_build_slab(
        {
            "input_path": str(base),
            "output_path": str(output),
            "miller_index": [1, 0, 0],
            "layers": 2,
            "vacuum": 10,
        }
    )

    assert payload["status"] == "completed"
    assert output.exists()
    parsed = structure.parse_poscar(output)
    assert len(parsed["atom_symbols"]) == 2
    assert parsed["atom_symbols"] == ["Pt", "Pt"]
