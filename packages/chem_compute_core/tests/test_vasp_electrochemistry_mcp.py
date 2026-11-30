"""Source-backed daily VASP readback tools; only synthetic external files."""

from __future__ import annotations

import copy
import json
import runpy
from pathlib import Path

import pytest
from _mcp_router_helpers import load_chem_mcp_server, load_mcp_module
from _mcp_test_helpers import call_mcp_tool, initialize_mcp, start_mcp_server

_helpers = runpy.run_path(
    str(
        Path(__file__).parents[2]
        / "chem_compute_vasp/tests/test_collected_electrochemical_states.py"
    )
)
_request = _helpers["_request"]
PREFIX = "vasp_electrochemistry_"
OPERATIONS = ("source_context", "bind_state", "restore_state", "derive_label")


def test_fixed_charge_work_function_series_keeps_modeling_export_compatible():
    from chem_compute_vasp.modeling import fixed_charge_work_function_series
    from chem_compute_vasp.modeling.electrochemistry import (
        fixed_charge_work_function_series as implementation,
    )

    assert fixed_charge_work_function_series is implementation


def _call(project, operation, payload, mode="assist"):
    return load_chem_mcp_server().chem_compute_call_tool(
        {
            "server": "vasp",
            "tool": PREFIX + operation,
            "execution_mode": mode,
            "arguments": {"project_root": str(project), **payload},
        }
    )


def _unwrap(response):
    assert response["result_status"] == "ok", response
    return json.loads(json.dumps(response["result"]))


@pytest.fixture
def requests(tmp_path):
    return (_request(tmp_path), _request(tmp_path, state="product", energy=-18))


def _receipt(project, request):
    return _unwrap(_call(project, "bind_state", {"request": request.model_dump(mode="json")}))[
        "receipt"
    ]


def _payloads(project, requests):
    receipts = [_receipt(project, request) for request in requests]
    return {
        "source_context": {
            "source": requests[0].model_dump(
                mode="json",
                exclude={"convergence_gate", "structure_identity_gate"},
            )
        },
        "bind_state": {"request": requests[0].model_dump(mode="json")},
        "restore_state": {"receipt": receipts[0]},
        "derive_label": {
            "request": _reaction_json(receipts),
            "energy_receipts": receipts,
        },
    }


def _reaction_json(receipts):
    # The router test loader refreshes domain modules. Cross that boundary with
    # JSON, not stale class instances captured by a runpy helper.
    return {
        "reservoir_convention": {"potential_scale": "SHE", "potential_reference_scale": "SHE"},
        "request_id": "request.collected",
        "edge_ref": "edge.collected",
        "stoichiometry": {"reactant": -1.0, "product": 1.0},
        "states": [r["state"] for r in receipts],
        "method_profile_ref": "method.synthetic.v1",
        "reference_state_refs": ["reference.synthetic.v1"],
        "potential_reference_ref": "potential.synthetic",
        "ph_reference_ref": "ph.synthetic",
    }


def _directory(payload, operation):
    if operation == "source_context":
        return payload["source"]
    if operation == "bind_state":
        return payload["request"]
    if operation == "restore_state":
        return payload["receipt"]["request"]
    return payload["energy_receipts"][-1]["request"]


def test_discovery_has_full_schemas_and_readonly_annotations():
    tools = load_chem_mcp_server().build_tools("vasp")
    for operation in OPERATIONS:
        assert PREFIX + operation in tools, "daily collected-energy tool missing"
        tool = tools[PREFIX + operation]
        fields = {
            "source_context": {"source"},
            "bind_state": {"request"},
            "restore_state": {"receipt"},
            "derive_label": {"request", "energy_receipts"},
        }[operation]
        assert set(tool.input_schema["required"]) == {"project_root", *fields}
        assert tool.input_schema["additionalProperties"] is False
        assert "VaspCollectedEnergy" in json.dumps(tool.input_schema)
        assert tool.annotations == {
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        }


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
def test_collected_tool_replays_v3_bookkeeping_without_research_admission(tmp_path, requests, mode):
    payload = _payloads(tmp_path, requests)["derive_label"]
    reaction = payload["request"]
    reaction["reaction_bookkeeping"] = {
        "method_profile_ref": "method.reaction.bookkeeping.v1",
        "balance_tolerance": 1e-12,
        "baseline_energy_mode": "explicit_reservoirs_excluded_from_state_and_edge_energies",
        "baseline_conditions": {
            "temperature_k": 298.15,
            "potential_v": 0.0,
            "potential_scale": "SHE",
            "potential_reference_ref": "potential.synthetic",
            "ph": 0.0,
            "ph_reference_ref": "ph.synthetic",
        },
        # Explicit reviewed composition, never inferred from a POSCAR title.
        "state_species": [
            {
                "species_ref": state["state_ref"],
                "element_counts": {"Pt": 1, "C": 1, "O": 1},
                "charge_e": 0,
                "identity_ref": state["structure_identity_ref"],
                "composition_source_ref": state["structure_identity_gate_ref"],
            }
            for state in reaction["states"]
        ],
    }
    result = _unwrap(_call(tmp_path, "derive_label", payload, mode))
    assert result["label"]["contract_version"].endswith(".v3")
    assert result["dataset_row"]["reaction_free_energy_ev"] == 2.0
    assert result["dataset_row"]["reaction_bookkeeping_result"]["gate"]["status"] == "pass"
    reaction["reaction_bookkeeping"]["state_species"][1]["charge_e"] = 1
    refused = _call(tmp_path, "derive_label", payload, mode)
    assert refused["result_status"] != "ok"
    assert "reaction_charge_imbalance" in json.dumps(refused)


def _add_v4_accounting(reaction):
    reaction["reaction_bookkeeping"] = {
        "method_profile_ref": "method.reaction.bookkeeping.v1",
        "balance_tolerance": 1e-12,
        "baseline_energy_mode": "explicit_reservoirs_excluded_from_state_and_edge_energies",
        "baseline_conditions": dict(
            temperature_k=298.15,
            potential_v=0,
            potential_scale="SHE",
            potential_reference_ref="potential.synthetic",
            ph=0,
            ph_reference_ref="ph.synthetic",
        ),
        "state_species": [
            dict(
                species_ref=state["state_ref"],
                element_counts={"Pt": 1, "C": 1, "O": 1},
                charge_e=0,
                identity_ref=state["structure_identity_ref"],
                composition_source_ref=state["structure_identity_gate_ref"],
            )
            for state in reaction["states"]
        ],
    }
    reaction["correction_accounting"] = {
        "method_profile_ref": "method.energy.coverage.v1",
        "bindings": [
            dict(
                input_kind="state_energy",
                subject_ref=state["state_ref"],
                evidence_ref=state["energy_source_ref"],
                review_ref="review.components",
                component_keys=[
                    dict(subject_ref=state["state_ref"], component_ref="component.electronic.v1")
                ],
            )
            for state in reaction["states"]
        ],
    }


def _add_v5_uncertainty(reaction):
    from chem_compute_core.electrochemical_uncertainty import electrochemical_uncertainty_inputs

    _add_v4_accounting(reaction)
    reaction.update(
        electrons_consumed=0.0,
        protons_consumed=0.0,
        potential_v=0.0,
        potential_reference_v=0.0,
        ph=0.0,
        ph_reference=0.0,
        temperature_k=298.15,
        potential_evidence_ref="potential.target.synthetic",
        potential_reference_evidence_ref="potential.reference.synthetic",
        ph_evidence_ref="ph.target.synthetic",
        ph_reference_evidence_ref="ph.reference.synthetic",
        temperature_evidence_ref="temperature.synthetic",
    )
    reaction["uncertainty"] = dict(
        method_profile_ref="method.linear-uncertainty.v1",
        basis_assumption="uncorrelated_unit_variance_sources",
        sources=[
            dict(
                source_ref="synthetic.common",
                evidence_ref="estimate.synthetic",
                review_ref="review.basis",
            )
        ],
        bindings=[
            dict(
                key=item.key.model_dump(mode="json"),
                unit=item.unit,
                evidence_ref=item.evidence_ref,
                review_ref="review.uncertainty",
                status="estimated" if item.key.quantity_kind == "state_energy" else "exact",
                source_loadings={"synthetic.common": 0.1}
                if item.key.quantity_kind == "state_energy"
                else {},
            )
            for item in electrochemical_uncertainty_inputs(reaction)
        ],
    )


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
def test_collected_tool_replays_v5_uncertainty_and_reports_unknown(tmp_path, requests, mode):
    payload = _payloads(tmp_path, requests)["derive_label"]
    reaction = payload["request"]
    _add_v5_uncertainty(reaction)
    result = _unwrap(_call(tmp_path, "derive_label", payload, mode))
    assert result["label"]["contract_version"].endswith(".v5")
    assert result["label"]["uncertainty_result"]["standard_uncertainty"] == 0.0
    reaction["uncertainty"]["bindings"][-1]["status"] = "unknown"
    result = _unwrap(_call(tmp_path, "derive_label", payload, mode))
    assert result["label"]["uncertainty_result"]["standard_uncertainty"] is None
    assert result["label"]["uncertainty_result"]["gate"]["status"] == "blocked"
    reaction["uncertainty"]["bindings"].pop()
    refused = _call(tmp_path, "derive_label", payload, mode)
    assert refused["result_status"] != "ok"
    assert "bind exactly every" in json.dumps(refused)


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
def test_collected_tool_replays_v4_energy_coverage_before_returning_labels(
    tmp_path, requests, mode
):
    payload = _payloads(tmp_path, requests)["derive_label"]
    reaction = payload["request"]
    _add_v4_accounting(reaction)
    result = _unwrap(_call(tmp_path, "derive_label", payload, mode))
    assert result["label"]["contract_version"].endswith(".v4")
    assert result["dataset_row"]["correction_accounting_result"]["gate"]["status"] == "pass"
    reaction["correction_accounting"]["bindings"].pop()
    refused = _call(tmp_path, "derive_label", payload, mode)
    assert refused["result_status"] != "ok"
    assert "bind exactly every" in json.dumps(refused)


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
def test_collected_tool_uses_rhe_reservoir_without_double_ph(tmp_path, requests, mode):
    payload = _payloads(tmp_path, requests)["derive_label"]
    payload["request"].update(
        reservoir_convention={"potential_scale": "RHE", "potential_reference_scale": "RHE"},
        electrons_consumed=1,
        protons_consumed=1,
        potential_v=0.0,
        potential_reference_v=0.0,
        ph=1.0,
        ph_reference=1.0,
    )
    base = _unwrap(_call(tmp_path, "derive_label", payload, mode))
    payload["request"]["potential_v"] = -0.6
    lower = _unwrap(_call(tmp_path, "derive_label", payload, mode))
    payload["request"]["ph"] = 8.0
    shifted = _unwrap(_call(tmp_path, "derive_label", payload, mode))
    assert lower["dataset_row"]["reaction_free_energy_ev"] - base["dataset_row"][
        "reaction_free_energy_ev"
    ] == pytest.approx(-0.6)
    assert shifted["dataset_row"]["reaction_free_energy_ev"] == pytest.approx(
        lower["dataset_row"]["reaction_free_energy_ev"]
    )
    assert shifted["dataset_row"]["dataset_row_contract_version"].endswith(".v2")
    assert shifted["side_effects_executed"] is False


def test_collected_tool_refuses_unversioned_legacy_derivation(tmp_path, requests):
    payload = _payloads(tmp_path, requests)["derive_label"]
    payload["request"].pop("reservoir_convention")
    response = _call(tmp_path, "derive_label", payload)
    assert response["result_status"] == "blocked", response
    assert response["result"]["side_effects_executed"] is False


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
def test_daily_json_workflow_reparses_without_writes_or_research_gate(
    tmp_path, requests, monkeypatch, mode
):
    monkeypatch.setattr(
        load_mcp_module('mcp_router_call'), "_ensure_controlled_authority", lambda *a: pytest.fail("research gate")
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_invocation'), "_ensure_controlled_authority", lambda *a: pytest.fail("research gate")
    )
    before = {
        str(p): (p.read_bytes(), p.stat().st_mtime_ns) for p in tmp_path.rglob("*") if p.is_file()
    }
    payloads = _payloads(tmp_path, requests)
    original = copy.deepcopy(payloads)
    results = {op: _unwrap(_call(tmp_path, op, payloads[op], mode)) for op in OPERATIONS}
    for op, result in results.items():
        assert result["execution_mode"] == mode
        assert result["side_effects_executed"] is False
        assert result["side_effect_level"] == "P0"
        assert result["training_executed"] is False
        assert result["runner_dispatch_permitted"] is False
        assert result["qualification_ceiling"] == "engineering_validation"
        assert _unwrap(_call(tmp_path, op, payloads[op], mode)) == result
    assert results["source_context"]["readback_performed"] is False
    assert results["source_context"]["validation_scope"] == "declared_source_context_only"
    assert "convergence_gate" not in results["source_context"]["source"]
    assert (
        results["source_context"]["review_context_ref"]
        in requests[0].convergence_gate.evidence_refs
    )
    assert results["bind_state"]["receipt"] == results["restore_state"]["receipt"]
    assert results["derive_label"]["dataset_row"]["reaction_free_energy_ev"] == pytest.approx(2.0)
    assert results["derive_label"]["readback_performed"] is True
    assert payloads == original
    assert {
        str(p): (p.read_bytes(), p.stat().st_mtime_ns) for p in tmp_path.rglob("*") if p.is_file()
    } == before


@pytest.mark.parametrize("operation", OPERATIONS)
@pytest.mark.parametrize("kind", ["outside", "relative", "parent", "symlink", "missing", "file"])
def test_all_raw_directories_checked_before_any_domain_read(
    tmp_path, requests, monkeypatch, operation, kind
):
    payload = _payloads(tmp_path, requests)[operation]
    from servers import vasp_electrochemistry_tools as module

    bad = {
        "outside": tmp_path.parent,
        "relative": Path("relative"),
        "parent": tmp_path / ".." / tmp_path.name / "reactant",
        "symlink": tmp_path / "alias",
        "missing": tmp_path / "missing",
        "file": tmp_path / "reactant" / "OUTCAR",
    }[kind]
    if kind == "symlink":
        bad.symlink_to(tmp_path / "reactant", target_is_directory=True)
    _directory(payload, operation)["output_directory"] = str(bad)
    for name in (
        "vasp_collected_energy_review_ref",
        "bind_vasp_collected_energy_state",
        "validate_vasp_collected_energy_receipt",
        "derive_collected_electrochemical_reaction_label",
    ):
        monkeypatch.setattr(module, name, lambda *a, **k: pytest.fail("domain before all paths"))
    result = _call(tmp_path, operation, payload)
    assert result["result_status"] == "blocked", result
    assert result["result"]["side_effects_executed"] is False


@pytest.mark.parametrize("operation", OPERATIONS)
@pytest.mark.parametrize("name", ["OUTCAR", "vasprun.xml", "CONTCAR", "POSCAR"])
def test_each_fixed_file_admitted_before_domain(tmp_path, requests, monkeypatch, operation, name):
    payload = _payloads(tmp_path, requests)[operation]
    source = Path(_directory(payload, operation)["output_directory"]) / name
    target = tmp_path / ("outside-" + name)
    target.write_bytes(source.read_bytes())
    source.unlink()
    source.symlink_to(target)
    from servers import vasp_electrochemistry_tools as module

    for function in (
        "vasp_collected_energy_review_ref",
        "bind_vasp_collected_energy_state",
        "validate_vasp_collected_energy_receipt",
        "derive_collected_electrochemical_reaction_label",
    ):
        monkeypatch.setattr(
            module, function, lambda *a, **k: pytest.fail("domain before fixed-file check")
        )
    assert _call(tmp_path, operation, payload)["result_status"] == "blocked"


@pytest.mark.parametrize("operation", OPERATIONS)
def test_direct_controlled_call_blocks_before_project_or_domain(
    tmp_path, requests, monkeypatch, operation
):
    payload = _payloads(tmp_path, requests)[operation]
    from chem_compute_core.execution_mode import execution_mode_scope
    from servers import vasp_electrochemistry_tools as module

    monkeypatch.setattr(
        module, "resolve_project_root", lambda *a: pytest.fail("controlled path read")
    )
    with execution_mode_scope("controlled"):
        result = getattr(module, PREFIX + operation)({"project_root": str(tmp_path), **payload})
    assert result["status"] == "BLOCK"
    assert result["readback_performed"] is False


@pytest.mark.parametrize("operation", OPERATIONS)
def test_router_controlled_call_reaches_explicit_daily_boundary(tmp_path, requests, operation):
    payload = _payloads(tmp_path, requests)[operation]
    response = _call(tmp_path, operation, payload, "controlled")
    assert response["result_status"] == "blocked", response
    assert response["result"]["blockers"] == ["vasp_electrochemistry_daily_mode_required"]
    assert response["result"]["readback_attempted"] is False


@pytest.mark.parametrize("operation", OPERATIONS)
def test_explicit_project_is_required_and_repo_root_is_rejected(tmp_path, requests, operation):
    payload = _payloads(tmp_path, requests)[operation]
    missing = load_chem_mcp_server().chem_compute_call_tool(
        {
            "server": "vasp",
            "tool": PREFIX + operation,
            "arguments": payload,
            "execution_mode": "assist",
        }
    )
    assert missing["result_status"] == "failed"
    assert missing["error"]["code"] == "schema_validation_failed"
    assert missing["handler_executed"] is False
    assert _call(Path(__file__).parents[3], operation, payload)["result_status"] == "blocked"


@pytest.mark.parametrize("change", ["file", "energy", "review", "kind", "state", "nested_context"])
def test_tool_rejects_source_receipt_and_label_drift(tmp_path, requests, change):
    payload = _payloads(tmp_path, requests)["derive_label"]
    if change == "file":
        path = Path(payload["energy_receipts"][0]["request"]["output_directory"]) / "OUTCAR"
        path.write_bytes(path.read_bytes() + b"\n")
    elif change == "energy":
        payload["energy_receipts"][0]["state"]["total_energy_ev"] = -999
    elif change == "review":
        payload["energy_receipts"][0]["request"]["convergence_gate"]["evidence_refs"] = []
    elif change == "kind":
        payload["energy_receipts"][0]["energy_kind"] = "energy_sigma0"
    elif change == "state":
        payload["request"]["states"][0]["total_energy_ev"] = -999
    elif change == "nested_context":
        payload["request"]["decision_context"] = {}
    result = _call(tmp_path, "derive_label", payload)
    if change == "nested_context":
        assert result["result_status"] == "failed"
        assert result["handler_executed"] is False
        return
    assert result["result_status"] == "blocked", result
    assert result["result"]["side_effects_executed"] is False


@pytest.mark.parametrize("operation", OPERATIONS)
def test_unknown_fields_and_read_errors_are_bounded(tmp_path, requests, monkeypatch, operation):
    payload = _payloads(tmp_path, requests)[operation]
    bad = _call(tmp_path, operation, {**payload, "unknown": True})
    assert bad["result_status"] == "failed"
    assert bad["error"]["code"] == "schema_validation_failed"
    assert bad["handler_executed"] is False
    if operation == "source_context":
        return
    from servers import vasp_electrochemistry_tools as module

    function = {
        "bind_state": "bind_vasp_collected_energy_state",
        "restore_state": "validate_vasp_collected_energy_receipt",
        "derive_label": "derive_collected_electrochemical_reaction_label",
    }[operation]

    def denied(*args, **kwargs):
        raise PermissionError("private details must not escape")

    monkeypatch.setattr(module, function, denied)
    result = _call(tmp_path, operation, payload)["result"]
    assert result["status"] == "BLOCK"
    assert result["exception_type"] == "PermissionError"
    assert result["readback_performed"] is None
    assert result["readback_attempted"] is True
    assert "private details" not in json.dumps(result)


@pytest.mark.parametrize("operation", OPERATIONS)
def test_missing_fixed_file_and_project_root_types_fail_before_read(
    tmp_path, requests, monkeypatch, operation
):
    payload = _payloads(tmp_path, requests)[operation]
    from servers import vasp_electrochemistry_tools as module

    for root in ("", "   ", None, 123):
        result = getattr(module, PREFIX + operation)({"project_root": root, **payload})
        assert result["status"] == "BLOCK"
        assert result["readback_attempted"] is False
    (Path(_directory(payload, operation)["output_directory"]) / "POSCAR").unlink()
    monkeypatch.setattr(
        Path, "read_bytes", lambda *a: pytest.fail("missing file caused content read")
    )
    result = getattr(module, PREFIX + operation)({"project_root": str(tmp_path), **payload})
    assert result["status"] == "BLOCK"
    assert result["readback_attempted"] is False


def test_source_context_does_not_read_content_and_does_not_issue_reviews(
    tmp_path, requests, monkeypatch
):
    payload = _payloads(tmp_path, requests)["source_context"]
    from servers import vasp_electrochemistry_tools as module

    monkeypatch.setattr(Path, "read_bytes", lambda *a: pytest.fail("context read actual bytes"))
    result = module.vasp_electrochemistry_source_context({"project_root": str(tmp_path), **payload})
    assert result["status"] == "ok"
    assert result["readback_performed"] is False
    assert set(result["source"]).isdisjoint({"convergence_gate", "structure_identity_gate"})


def test_valid_nested_context_is_rejected_before_any_domain_read(tmp_path, requests, monkeypatch):
    from test_project_mcp_vasp_modeling import _bound_context

    payload = _payloads(tmp_path, requests)["derive_label"]
    payload["request"]["decision_context"] = _bound_context().model_dump(mode="json")
    from servers import vasp_electrochemistry_tools as module

    monkeypatch.setattr(
        module,
        "derive_collected_electrochemical_reaction_label",
        lambda *a, **k: pytest.fail("controlled nested context read"),
    )
    result = _call(tmp_path, "derive_label", payload)
    assert result["result_status"] == "blocked"
    assert result["result"]["readback_attempted"] is False


@pytest.mark.parametrize("label_version", ["v2", "v4", "v5"])
def test_current_source_stdio_readback_label_and_ml_freeze(tmp_path, requests, label_version):
    import csv

    from chem_compute_ml import (
        DatasetFreezeRequest,
        ElectrochemicalDatasetPolicy,
        FeatureRecipeSpec,
        SplitStrategySpec,
    )

    payloads = _payloads(tmp_path, requests)
    process = start_mcp_server(
        "compute",
        env_overrides={
            "CHEM_COMPUTE_PROJECT_ROOT": str(tmp_path),
            "CHEM_COMPUTE_EXECUTION_MODE": "assist",
            "CHEM_COMPUTE_AUTHORITY_DB": "",
            "CHEM_COMPUTE_EVIDENCE_ROOT": "",
            "PYTHONDONTWRITEBYTECODE": "1",
            "TMPDIR": str(tmp_path),
        },
    )
    try:
        initialize_mcp(process)
        listing = call_mcp_tool(process, "chem_compute_list_tools", {"server": "vasp"}, 2)
        assert {PREFIX + op for op in OPERATIONS}.issubset({t["name"] for t in listing["tools"]})
        request_id = 2

        def invoke(server, tool, arguments):
            nonlocal request_id
            request_id += 1
            return _unwrap(
                call_mcp_tool(
                    process,
                    "chem_compute_call_tool",
                    {
                        "server": server,
                        "tool": tool,
                        "arguments": arguments,
                    },
                    request_id,
                )
            )

        results = {}
        for operation in OPERATIONS:
            if operation == "restore_state":
                payloads[operation]["receipt"] = results["bind_state"]["receipt"]
            elif operation == "derive_label":
                second = invoke(
                    "vasp",
                    PREFIX + "bind_state",
                    {
                        "project_root": str(tmp_path),
                        "request": requests[1].model_dump(mode="json"),
                    },
                )
                receipts = [results["bind_state"]["receipt"], second["receipt"]]
                payloads[operation] = {
                    "request": _reaction_json(receipts),
                    "energy_receipts": receipts,
                }
                if label_version == "v5":
                    _add_v5_uncertainty(payloads[operation]["request"])
                elif label_version == "v4":
                    _add_v4_accounting(payloads[operation]["request"])
            results[operation] = invoke(
                "vasp",
                PREFIX + operation,
                {"project_root": str(tmp_path), **payloads[operation]},
            )
        assert results["bind_state"]["receipt"] == results["restore_state"]["receipt"]
        row = {**results["derive_label"]["dataset_row"], "split": "train"}
        assert row["dataset_row_contract_version"].endswith("." + label_version)
        path = tmp_path / "labels.csv"
        with path.open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(row))
            writer.writeheader()
            writer.writerow(
                {k: json.dumps(v) if isinstance(v, (dict, list)) else v for k, v in row.items()}
            )
        freeze_request = DatasetFreezeRequest(
            dataset_id="dataset.synthetic.mcp",
            source_path=str(path),
            source_refs=tuple(r["binding_id"] for r in payloads["derive_label"]["energy_receipts"]),
            split_strategy=SplitStrategySpec(
                strategy_id="split.synthetic",
                strategy="fixed_column",
                split_column="split",
                group_columns=("reaction_edge_ref",),
                method_profile_ref="method.split",
                source_refs=("source.split",),
            ),
            feature_recipe=FeatureRecipeSpec(
                recipe_id="features.synthetic",
                feature_columns=("potential_v", "ph"),
                target_column="reaction_free_energy_ev",
                method_profile_ref="method.features",
                source_refs=("source.features",),
            ),
            electrochemical_policy=ElectrochemicalDatasetPolicy(
                reservoir_convention={"potential_scale": "SHE", "potential_reference_scale": "SHE"},
                method_profile_ref="method.synthetic.v1",
                reference_state_refs=("reference.synthetic.v1",),
                potential_reference_ref="potential.synthetic",
                ph_reference_ref="ph.synthetic",
                reaction_bookkeeping_policy=(
                    {
                        "method_profile_ref": "method.reaction.bookkeeping.v1",
                        "balance_tolerance": 1e-12,
                    }
                    if label_version in ("v4", "v5")
                    else None
                ),
                correction_accounting_policy=(
                    {"method_profile_ref": "method.energy.coverage.v1"}
                    if label_version in ("v4", "v5")
                    else None
                ),
                uncertainty_policy=(
                    {
                        "method_profile_ref": "method.linear-uncertainty.v1",
                        "basis_assumption": "uncorrelated_unit_variance_sources",
                    }
                    if label_version == "v5"
                    else None
                ),
            ),
        )
        frozen = invoke(
            "ml-data",
            "ml_data_freeze_dataset",
            {
                "project_root": str(tmp_path),
                "request": freeze_request.model_dump(mode="json"),
            },
        )
        assert frozen["snapshot"]["label_provenance"][0]["input_sha256"] == row["input_sha256"]
    finally:
        process.terminate()
        process.wait(timeout=15)
    assert set(p.name for p in tmp_path.iterdir()) == {"reactant", "product", "labels.csv"}
