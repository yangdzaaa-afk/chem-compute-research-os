"""Explicit current collection reads never inherit authority from saved sources."""

import importlib
from pathlib import Path

import pytest
from _mcp_test_helpers import call_mcp_tool, initialize_mcp, start_mcp_server
from test_ml_feedback_mcp import _files
from test_ml_state_collection_mcp import _review
from test_project_mcp_router import load_chem_mcp_server
from test_vasp_electrochemistry_mcp import _call, _request


@pytest.fixture
def external_sources(tmp_path, monkeypatch):
    evidence = tmp_path.parent / (tmp_path.name + "-external")
    evidence.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence))
    sources = []
    for state in ("reactant", "product"):
        request = _request(tmp_path, state=state, energy=-20 if state == "reactant" else -18)
        raw = request.model_dump(
            mode="json", exclude={"convergence_gate", "structure_identity_gate"}
        )
        output = evidence / state
        output.mkdir()
        for source in Path(raw["output_directory"]).iterdir():
            (output / source.name).write_bytes(source.read_bytes())
        raw["output_directory"] = str(output)
        sources.append(raw)
    return evidence, sources


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
def test_explicit_external_collection_scope_reaches_all_energy_operations(
    tmp_path, external_sources, mode
):
    evidence, sources = external_sources
    snapshot = _files(evidence)
    for source in sources:
        assert _call(tmp_path, "source_context", {"source": source}, mode)["result_status"] != "ok"
    scope = {"collected_read_root": str(evidence)}
    receipts = []
    for source in sources:
        context = _call(tmp_path, "source_context", {"source": source, **scope}, mode)
        assert context["result_status"] == "ok", context
        reviewed = _review(source).model_dump(mode="json")
        bound = _call(tmp_path, "bind_state", {"request": reviewed, **scope}, mode)
        assert bound["result_status"] == "ok", bound
        receipt = bound["result"]["receipt"]
        receipts.append(receipt)
        restored = _call(tmp_path, "restore_state", {"receipt": receipt, **scope}, mode)
        assert restored["result_status"] == "ok", restored
        assert restored["result"]["receipt"] == receipt
        assert _call(tmp_path, "restore_state", {"receipt": receipt}, mode)["result_status"] != "ok"
    reaction = {
        "reservoir_convention": {"potential_scale": "RHE", "potential_reference_scale": "RHE"},
        "request_id": "reaction.external",
        "edge_ref": "edge.external",
        "stoichiometry": {"reactant": -1.0, "product": 1.0},
        "states": [r["state"] for r in receipts],
        "method_profile_ref": sources[0]["method_profile_ref"],
        "reference_state_refs": sources[0]["reference_state_refs"],
        "potential_reference_ref": "reference.rhe.synthetic",
        "ph_reference_ref": "reference.ph.synthetic",
    }
    result = _call(
        tmp_path, "derive_label", {"request": reaction, "energy_receipts": receipts, **scope}, mode
    )
    assert result["result_status"] == "ok", result
    assert result["result"]["dataset_row"]["reaction_free_energy_ev"] == pytest.approx(2)
    assert _files(evidence) == snapshot


@pytest.mark.parametrize(
    "fault",
    [
        "relative",
        "parent",
        "missing",
        "file",
        "symlink",
        "outside",
        "source_tree",
        "no_environment",
        "changed_environment",
        "control",
        "boolean",
    ],
)
def test_invalid_current_collection_scope_blocks_before_domain_reads(
    tmp_path, external_sources, monkeypatch, fault
):
    evidence, sources = external_sources
    value = str(evidence)
    if fault == "relative":
        value = "relative"
    elif fault == "parent":
        value = str(evidence / ".." / evidence.name)
    elif fault == "missing":
        value = str(evidence / "missing")
    elif fault == "file":
        value = str(evidence / "reactant" / "OUTCAR")
    elif fault == "symlink":
        link = evidence / "alias"
        link.symlink_to(evidence / "reactant", target_is_directory=True)
        value = str(link)
    elif fault == "outside":
        value = str(evidence.parent)
    elif fault == "source_tree":
        repository = Path(__file__).resolve().parents[3]
        value = str(repository)
        monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(repository.parent))
    elif fault == "no_environment":
        monkeypatch.delenv("CHEM_COMPUTE_EVIDENCE_ROOT")
    elif fault == "changed_environment":
        monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence / "product"))
    elif fault == "control":
        value += "\t"
    else:
        value = True
    load_chem_mcp_server()
    from servers import vasp_electrochemistry_tools as module

    monkeypatch.setattr(
        module,
        "bind_vasp_collected_energy_state",
        lambda *a, **k: pytest.fail("out-of-scope domain read"),
    )
    reviewed = _review(sources[0]).model_dump(mode="json")
    result = _call(tmp_path, "bind_state", {"request": reviewed, "collected_read_root": value})
    assert result["result_status"] != "ok", result
    assert not (result.get("result") or {}).get("readback_attempted", False)


@pytest.mark.parametrize(
    "fault", ["different_root", "symlink_file", "outside_directory", "nested_scope"]
)
def test_valid_scope_cannot_admit_other_sources_or_inherit_scope(
    tmp_path, external_sources, monkeypatch, fault
):
    evidence, sources = external_sources
    source = sources[0]
    payload = {"source": source, "collected_read_root": str(evidence)}
    if fault == "different_root":
        payload["collected_read_root"] = str(evidence / "product")
    elif fault == "symlink_file":
        path = evidence / "reactant" / "OUTCAR"
        path.rename(path.with_name("original.OUTCAR"))
        path.symlink_to(path.with_name("original.OUTCAR"))
    elif fault == "outside_directory":
        source["output_directory"] = str(evidence.parent)
    else:
        payload.pop("collected_read_root")
        source["collected_read_root"] = str(evidence)
    load_chem_mcp_server()
    from servers import vasp_electrochemistry_tools as module

    monkeypatch.setattr(
        module,
        "vasp_collected_energy_review_ref",
        lambda *a, **k: pytest.fail("source before all paths"),
    )
    result = _call(tmp_path, "source_context", payload)
    assert result["result_status"] != "ok", result


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
def test_external_energy_receipt_restores_in_new_source_process_with_current_scope(
    tmp_path, external_sources, mode
):
    evidence, sources = external_sources
    scope = {"collected_read_root": str(evidence)}
    reviewed = _review(sources[0]).model_dump(mode="json")
    bound = _call(tmp_path, "bind_state", {"request": reviewed, **scope}, mode)
    assert bound["result_status"] == "ok", bound
    receipt = bound["result"]["receipt"]
    before = _files(evidence)
    process = start_mcp_server(
        "compute",
        env_overrides={
            "CHEM_COMPUTE_PROJECT_ROOT": str(tmp_path),
            "CHEM_COMPUTE_EXECUTION_MODE": mode,
            "CHEM_COMPUTE_EVIDENCE_ROOT": str(evidence),
            "CHEM_COMPUTE_AUTHORITY_DB": "",
            "PYTHONDONTWRITEBYTECODE": "1",
            "TMPDIR": str(tmp_path),
        },
    )
    try:
        initialize_mcp(process)
        for declared in (False, True):
            result = call_mcp_tool(
                process,
                "chem_compute_call_tool",
                {
                    "server": "vasp",
                    "tool": "vasp_electrochemistry_restore_state",
                    "execution_mode": mode,
                    "arguments": {
                        "project_root": str(tmp_path),
                        "receipt": receipt,
                        **(scope if declared else {}),
                    },
                },
            )
            if declared:
                assert result["result_status"] == "ok", result
                assert result["result"]["receipt"] == receipt
            else:
                assert result["result_status"] != "ok", result
    finally:
        process.terminate()
        process.wait(timeout=15)
    assert _files(evidence) == before


@pytest.mark.parametrize(
    "module_name,handler",
    [
        *[
            ("vasp_electrochemistry_tools", "vasp_electrochemistry_" + name)
            for name in ("source_context", "bind_state", "restore_state", "derive_label")
        ],
        ("ml_state_collection", "ml_train_prepare_published_state_collection"),
        ("ml_materialized_state_collection", "ml_train_prepare_materialized_state_collection"),
        ("ml_collected_feedback", "ml_train_plan_collected_next_round"),
        ("ml_collected_label_update", "ml_data_prepare_collected_label_update"),
        ("ml_collected_label_update", "ml_data_materialize_collected_label_update"),
        ("ml_round_preparation", "ml_train_prepare_collected_next_round"),
    ],
)
def test_controlled_handlers_refuse_before_collection_scope(module_name, handler, monkeypatch):
    from chem_compute_core.execution_mode import execution_mode_scope

    load_chem_mcp_server()
    module = importlib.import_module("servers." + module_name)
    monkeypatch.setattr(
        module, "_collected_read_scope", lambda *a, **k: pytest.fail("controlled admitted scope")
    )
    with execution_mode_scope("controlled"):
        result = getattr(module, handler)({"collected_read_root": "/invalid"})
    assert result["status"] == "BLOCK" and not result["side_effects_executed"]
