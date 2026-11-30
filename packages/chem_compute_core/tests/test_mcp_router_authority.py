from __future__ import annotations

import json
from pathlib import Path

import pytest
from _mcp_router_cases import (
    _persistent_router_resolver,
    _RouterAuthorityFixture,
    _RouterTaskAuthorityFixture,
)
from _mcp_router_cases import router_project_identity as router_project_identity
from _mcp_router_helpers import _router_authority_context, load_chem_mcp_server, load_mcp_module


def test_compute_router_authority_readback_requires_lifecycle_writer_before_handler(
    monkeypatch,
) -> None:
    mcp_server = load_chem_mcp_server()
    resolver = _RouterAuthorityFixture()
    task_resolver = _RouterTaskAuthorityFixture(resolver)
    mcp_server.configure_decision_authority_resolver(resolver)
    mcp_server.configure_task_authority_resolver(task_resolver)
    calls: list[dict[str, object]] = []
    tool = mcp_server.ToolSpec(
        name="remote_run_command",
        description="lifecycle writer unavailable fixture",
        input_schema=mcp_server.object_schema(properties={}),
        handler=lambda arguments: calls.append(arguments) or {"status": "ok"},
    )
    monkeypatch.setattr(load_mcp_module('mcp_router_call'), "build_tools", lambda server: {tool.name: tool})
    try:
        payload = mcp_server.chem_compute_call_tool(
            {
                "server": "remote-cluster",
                "tool": tool.name,
                "decision_context": _router_authority_context(),
                "arguments": {},
                "execution_binding": {
                    "attempt_ref": "attempt.authority-without-writer",
                    "action_kind": "prepare",
                    "authorization_ref": {
                        "ref_id": "authorization.authority-without-writer",
                        "ref_type": "authorization_ticket",
                    },
                    "input_refs": [
                        {"ref_id": "input.authority-without-writer", "ref_type": "artifact"}
                    ],
                    "input_sha256": "1" * 64,
                },
                "execution_mode": "controlled",
            }
        )
    finally:
        mcp_server.configure_decision_authority_resolver(None)
        mcp_server.configure_task_authority_resolver(None)
    assert payload["status"] == "error"
    assert payload["handler_executed"] is False
    assert payload["error"]["code"] == "execution_lifecycle_authority_unavailable"
    assert len(resolver.calls) == 4
    assert calls == []


@pytest.mark.parametrize(
    "failure", ["missing", "revoked", "binding mismatch", "cross-ref mismatch"]
)
def test_compute_router_authority_readback_fail_closed(monkeypatch, failure: str) -> None:
    mcp_server = load_chem_mcp_server()
    resolver = _RouterAuthorityFixture(failure)
    task_resolver = _RouterTaskAuthorityFixture(resolver)
    mcp_server.configure_decision_authority_resolver(resolver)
    mcp_server.configure_task_authority_resolver(task_resolver)
    calls: list[dict[str, object]] = []
    tool = mcp_server.ToolSpec(
        name="remote_run_command",
        description="execution fixture",
        input_schema=mcp_server.object_schema(properties={}),
        handler=lambda arguments: calls.append(arguments) or {"status": "ok"},
    )
    monkeypatch.setattr(load_mcp_module('mcp_router_call'), "build_tools", lambda server: {tool.name: tool})
    try:
        payload = mcp_server.chem_compute_call_tool(
            {
                "server": "remote-cluster",
                "tool": tool.name,
                "decision_context": _router_authority_context(),
                "arguments": {},
                "execution_mode": "controlled",
            }
        )
    finally:
        mcp_server.configure_decision_authority_resolver(None)
        mcp_server.configure_task_authority_resolver(None)
    assert payload["status"] == "error"
    assert payload["handler_executed"] is False
    assert payload["error"]["code"] == "decision_authority_unresolved"
    assert calls == []


def test_compute_router_authority_readback_requires_configured_resolver(monkeypatch) -> None:
    mcp_server = load_chem_mcp_server()
    mcp_server.configure_decision_authority_resolver(None)
    calls: list[dict[str, object]] = []
    tool = mcp_server.ToolSpec(
        name="remote_run_command",
        description="execution fixture",
        input_schema=mcp_server.object_schema(properties={}),
        handler=lambda arguments: calls.append(arguments) or {"status": "ok"},
    )
    monkeypatch.setattr(load_mcp_module('mcp_router_call'), "build_tools", lambda server: {tool.name: tool})
    payload = mcp_server.chem_compute_call_tool(
        {
            "server": "remote-cluster",
            "tool": tool.name,
            "decision_context": _router_authority_context(),
            "arguments": {},
            "execution_mode": "controlled",
        }
    )
    assert payload["status"] == "error"
    assert payload["handler_executed"] is False
    assert payload["error"]["code"] == "decision_authority_unresolved"
    assert calls == []


def test_compute_router_uses_real_persistent_composite_authority(monkeypatch) -> None:
    mcp_server = load_chem_mcp_server()
    resolver, context = _persistent_router_resolver()
    calls: list[dict[str, object]] = []
    tool = mcp_server.ToolSpec(
        name="remote_targets",
        description="persistent authority fixture",
        input_schema=mcp_server.passthrough_object_schema(properties={}),
        handler=lambda arguments: calls.append(arguments) or {"status": "ok"},
    )
    monkeypatch.setattr(load_mcp_module('mcp_router_call'), "build_tools", lambda server: {tool.name: tool})
    mcp_server.configure_decision_authority_resolver(resolver.decision_resolver)
    mcp_server.configure_task_authority_resolver(resolver)
    try:
        payload = mcp_server.chem_compute_call_tool(
            {
                "server": "remote-cluster",
                "tool": tool.name,
                "decision_context": context,
                "arguments": {},
            }
        )
    finally:
        mcp_server.configure_decision_authority_resolver(None)
        mcp_server.configure_task_authority_resolver(None)

    assert payload["status"] == "ok", payload
    assert payload["handler_executed"] is True
    assert calls == [{}]


def test_compute_router_blocks_execution_without_lifecycle_write_authority(monkeypatch) -> None:
    mcp_server = load_chem_mcp_server()
    resolver, context = _persistent_router_resolver()
    calls: list[dict[str, object]] = []
    tool = mcp_server.ToolSpec(
        name="remote_run_command",
        description="lifecycle write authority fixture",
        input_schema=mcp_server.passthrough_object_schema(properties={}),
        handler=lambda arguments: calls.append(arguments) or {"status": "ok"},
    )
    monkeypatch.setattr(load_mcp_module('mcp_router_call'), "build_tools", lambda server: {tool.name: tool})
    mcp_server.configure_decision_authority_resolver(resolver.decision_resolver)
    mcp_server.configure_task_authority_resolver(resolver)
    try:
        payload = mcp_server.chem_compute_call_tool(
            {
                "server": "remote-cluster",
                "tool": tool.name,
                "decision_context": context,
                "arguments": {},
                "execution_binding": {
                    "attempt_ref": "attempt.without-writer",
                    "action_kind": "prepare",
                    "authorization_ref": {
                        "ref_id": "authorization.without-writer",
                        "ref_type": "authorization_ticket",
                    },
                    "input_refs": [{"ref_id": "input.without-writer", "ref_type": "artifact"}],
                    "input_sha256": "1" * 64,
                },
                "execution_mode": "controlled",
            }
        )
    finally:
        mcp_server.configure_decision_authority_resolver(None)
        mcp_server.configure_task_authority_resolver(None)

    assert payload["status"] == "error", payload
    assert payload["handler_executed"] is False
    assert payload["error"]["code"] == "execution_lifecycle_authority_unavailable"
    assert calls == []


def test_compute_router_blocks_real_persistent_composite_authority_drift(monkeypatch) -> None:
    mcp_server = load_chem_mcp_server()
    resolver, context = _persistent_router_resolver(graph_id="graph-other")
    calls: list[dict[str, object]] = []
    tool = mcp_server.ToolSpec(
        name="remote_run_command",
        description="persistent authority drift fixture",
        input_schema=mcp_server.object_schema(properties={}),
        handler=lambda arguments: calls.append(arguments) or {"status": "ok"},
    )
    monkeypatch.setattr(load_mcp_module('mcp_router_call'), "build_tools", lambda server: {tool.name: tool})
    mcp_server.configure_decision_authority_resolver(resolver.decision_resolver)
    mcp_server.configure_task_authority_resolver(resolver)
    try:
        payload = mcp_server.chem_compute_call_tool(
            {
                "server": "remote-cluster",
                "tool": tool.name,
                "decision_context": context,
                "arguments": {},
                "execution_mode": "controlled",
            }
        )
    finally:
        mcp_server.configure_decision_authority_resolver(None)
        mcp_server.configure_task_authority_resolver(None)

    assert payload["status"] == "error"
    assert payload["handler_executed"] is False
    assert payload["error"]["code"] == "decision_authority_unresolved"
    assert calls == []


def test_compute_router_reads_real_sqlite_authority_after_resolver_rebuild(
    monkeypatch, tmp_path: Path
) -> None:
    """Prove the router gate uses durable decision and task/state records."""

    from chem_compute_campaign.research_decision import (
        MethodDecisionModel,
        ModelingDecisionModel,
        ParameterDecisionSetModel,
        ResearchDecisionPackageModel,
        compile_campaign_spec_from_research_decision,
        compile_task_graph_from_research_decision,
    )
    from chem_compute_core.execution_lifecycle import ExecutionLifecycleStage
    from chem_compute_core.state_center import (
        StateTransitionRequest,
        build_state_explanation,
        record_state_transition,
    )
    from chem_compute_ops.task_center import (
        TaskCenterAdmissionRequest,
        admit_task_graph_to_task_center,
    )

    from chem_compute_core import CanonicalExecutionChain, DomainRef, SideEffectLevel
    from chem_compute_ops import (
        DecisionAuthorityResolver,
        PersistentTaskAuthority,
        SqliteDurableStateStore,
        authority_snapshot_ref,
        decision_content_sha256,
    )

    fixture_root = Path(__file__).resolve().parents[3] / "fixtures" / "campaign"
    package = ResearchDecisionPackageModel.model_validate(
        json.loads(
            (fixture_root / "research_decision_package_adsorption.json").read_text(encoding="utf-8")
        )["payload"]
    )
    decision_bundle = json.loads(
        (fixture_root / "method_modeling_parameter_adsorption.json").read_text(encoding="utf-8")
    )["payload"]
    method = MethodDecisionModel.model_validate(decision_bundle["method_decision"])
    modeling = ModelingDecisionModel.model_validate(decision_bundle["modeling_decision"])
    parameter = ParameterDecisionSetModel.model_validate(decision_bundle["parameter_decision_set"])
    hashes = {
        kind: decision_content_sha256(
            kind,
            getattr(
                decision,
                {
                    "research_decision_package": "research_decision_package_id",
                    "method_decision": "method_decision_id",
                    "modeling_decision": "modeling_decision_id",
                    "parameter_decision_set": "parameter_decision_set_id",
                }[kind],
            ),
            1,
            decision.model_dump(mode="json"),
        )
        for kind, decision in (
            ("research_decision_package", package),
            ("method_decision", method),
            ("modeling_decision", modeling),
            ("parameter_decision_set", parameter),
        )
    }
    campaign = compile_campaign_spec_from_research_decision({"research_decision_package": package})
    task_graph = compile_task_graph_from_research_decision(
        {
            "research_decision_package": package,
            "decision_authority_bindings": {
                "research_decision_package": {
                    "decision_kind": "research_decision_package",
                    "decision_ref": package.research_decision_package_id,
                    "version": 1,
                    "content_sha256": hashes["research_decision_package"],
                },
                "method_decision": {
                    "decision_kind": "method_decision",
                    "decision_ref": method.method_decision_id,
                    "version": 1,
                    "content_sha256": hashes["method_decision"],
                },
                "modeling_decision": {
                    "decision_kind": "modeling_decision",
                    "decision_ref": modeling.modeling_decision_id,
                    "version": 1,
                    "content_sha256": hashes["modeling_decision"],
                },
                "parameter_decision_sets": [
                    {
                        "decision_kind": "parameter_decision_set",
                        "decision_ref": parameter.parameter_decision_set_id,
                        "version": 1,
                        "content_sha256": hashes["parameter_decision_set"],
                    }
                ],
            },
        }
    )
    domain_node = campaign.domain_nodes[0]
    admission_request = TaskCenterAdmissionRequest(
        admission_id="admission.router.sqlite",
        research_decision_package=package,
        campaign_spec=campaign,
        task_graph=task_graph,
        research_decision_package_ref=package.research_decision_package_id,
        campaign_ref=campaign.campaign_id,
        task_graph_ref=task_graph.task_graph_id,
        task_node_refs=[node.node_id for node in task_graph.nodes if node.is_executable],
        node_payloads=campaign.domain_nodes,
        authorization_ticket_refs=["authorization.router.sqlite"],
        artifact_expectation_refs=domain_node["artifact_expectation_refs"],
        provenance_expectation_refs=package.provenance_refs,
        evidence_expectation_refs=domain_node["evidence_expectation_refs"],
        requested_side_effect_level=SideEffectLevel.P0,
        qualification_ceiling="engineering_validation_only",
        operator="operator.router.sqlite",
    )
    admission = admit_task_graph_to_task_center(admission_request)
    transition = record_state_transition(
        StateTransitionRequest(
            transition_id="transition.router.sqlite",
            authoritative_ref=task_graph.task_graph_id,
            state_family="task_graph",
            previous_state="validated",
            current_state="persistence_pending",
            actor="operator.router.sqlite",
            next_actions=admission.next_actions,
            evidence_refs=admission.evidence_expectation_refs,
            metadata={"admission_id": admission.admission_id},
        )
    )
    explanation = build_state_explanation(transition)
    evidence_root = tmp_path / "evidence"
    evidence_root.mkdir()
    database_path = evidence_root / "authority.sqlite3"
    write_store = SqliteDurableStateStore(database_path=database_path)
    decision_authority = DecisionAuthorityResolver(store=write_store)
    for kind, decision in (
        ("research_decision_package", package),
        ("method_decision", method),
        ("modeling_decision", modeling),
        ("parameter_decision_set", parameter),
    ):
        decision_authority.write_decision(
            decision_kind=kind,
            decision=decision,
            version=1,
            issuer_ref="issuer.router.sqlite",
            source_refs=[f"fixture:{kind}"],
        )
    task_authority = PersistentTaskAuthority(store=write_store)
    task_authority.write_research_decision_package(package)
    task_authority.write_task_center_admission(admission_request)
    task_authority.write_state_transition(transition)
    task_authority.write_state_explanation(explanation)
    task_authority.write_authority_snapshot(
        research_decision_package=package,
        campaign_spec=campaign,
        task_graph=task_graph,
        admission=admission,
        transition=transition,
        explanation=explanation,
    )

    read_store = SqliteDurableStateStore(database_path=database_path)
    rebuilt_tasks = PersistentTaskAuthority(store=read_store)
    context = {
        "research_decision_package_ref": package.research_decision_package_id,
        "research_decision_package_version": 1,
        "research_decision_package_sha256": hashes["research_decision_package"],
        "method_decision_ref": method.method_decision_id,
        "method_decision_version": 1,
        "method_decision_sha256": hashes["method_decision"],
        "modeling_decision_ref": modeling.modeling_decision_id,
        "modeling_decision_version": 1,
        "modeling_decision_sha256": hashes["modeling_decision"],
        "parameter_decision_set_refs": [parameter.parameter_decision_set_id],
        "parameter_decision_set_versions": [1],
        "parameter_decision_set_sha256": [hashes["parameter_decision_set"]],
        "task_graph_ref": task_graph.task_graph_id,
        "task_node_ref": next(node.node_id for node in task_graph.nodes if node.is_executable),
        "task_center_admission_ref": admission.admission_id,
        "state_center_snapshot_ref": authority_snapshot_ref(admission.admission_id, 1),
        "state_center_snapshot_sha256": "",  # filled from the durable readback below
    }
    snapshot = rebuilt_tasks.read_authority_snapshot(
        admission.admission_id,
        package_model_type=ResearchDecisionPackageModel,
        campaign_model_type=type(campaign),
        task_graph_model_type=type(task_graph),
        snapshot_ref=context["state_center_snapshot_ref"],
    )
    assert snapshot is not None
    context["state_center_snapshot_sha256"] = snapshot.payload_sha256

    mcp_server = load_chem_mcp_server()
    import execution_authority

    try:
        monkeypatch.setenv("CHEM_COMPUTE_AUTHORITY_DB", str(database_path))
        monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence_root))
        monkeypatch.setenv("CHEM_COMPUTE_EXECUTION_MODE", "controlled")
        mcp_server.configure_decision_authority_resolver(None)
        mcp_server.configure_task_authority_resolver(None)
        load_mcp_module('mcp_authority_runtime')._configure_persistent_authority_from_environment()
        rebuilt_decisions = execution_authority.configured_decision_authority_resolver()
        resolver = execution_authority.configured_task_authority_resolver()
        assert rebuilt_decisions is not None
        assert resolver is not None
        assert rebuilt_decisions.store is resolver.store

        calls: list[dict[str, object]] = []
        chain_ref_drift: str | None = None

        def handler(arguments: dict[str, object]) -> dict[str, object]:
            nonlocal chain_ref_drift
            receipt = execution_authority.active_decision_authority_receipt()
            assert receipt is not None
            receipt["decision_consumption"]["method_decision"]["decision_ref"] = "tampered-copy"
            fresh_receipt = execution_authority.active_decision_authority_receipt()
            assert fresh_receipt is not None
            assert (
                fresh_receipt["decision_consumption"]["method_decision"]["decision_ref"]
                == method.method_decision_id
            )
            receipt = fresh_receipt
            calls.append({"arguments": arguments, "authority_receipt": receipt})
            current_attempt = resolver.task_authority.read_execution_attempt(
                "attempt.router.sqlite"
            )
            assert current_attempt is not None
            parser_ref = None
            qualification_ref = None
            canonical_chain = None
            if current_attempt.stage == ExecutionLifecycleStage.COLLECTED:
                parser_ref = DomainRef(
                    ref_id=(
                        "parser.drift" if chain_ref_drift == "parser" else "parser.router.sqlite"
                    ),
                    ref_type="parser_receipt",
                )
                canonical_chain = CanonicalExecutionChain.issue(
                    research_decision_package_ref=current_attempt.decision_package_ref,
                    task_graph_ref=current_attempt.task_graph_ref,
                    task_ref=current_attempt.task_ref,
                    submission_request_ref=DomainRef(
                        ref_id="submission.router.sqlite", ref_type="submission_request"
                    ),
                    run_ref=current_attempt.run_ref,
                    parser_receipt_ref=DomainRef(
                        ref_id="parser.router.sqlite", ref_type="parser_receipt"
                    ),
                )
            elif current_attempt.stage == ExecutionLifecycleStage.PARSED:
                parser_ref = DomainRef(
                    ref_id=(
                        "parser.drift"
                        if chain_ref_drift == "persisted_parser"
                        else "parser.router.sqlite"
                    ),
                    ref_type="parser_receipt",
                )
                qualification_ref = DomainRef(
                    ref_id=(
                        "qualification.drift"
                        if chain_ref_drift == "qualification"
                        else "qualification.router.sqlite"
                    ),
                    ref_type="qualification_result",
                )
                canonical_chain = CanonicalExecutionChain.issue(
                    research_decision_package_ref=current_attempt.decision_package_ref,
                    task_graph_ref=current_attempt.task_graph_ref,
                    task_ref=current_attempt.task_ref,
                    submission_request_ref=DomainRef(
                        ref_id="submission.router.sqlite", ref_type="submission_request"
                    ),
                    run_ref=current_attempt.run_ref,
                    parser_receipt_ref=current_attempt.parser_receipt_ref,
                    qualification_result_ref=DomainRef(
                        ref_id="qualification.router.sqlite",
                        ref_type="qualification_result",
                    ),
                )
            result = {
                "status": "ok",
                "run_ref": {"ref_id": "run.router.sqlite", "ref_type": "run"},
                "scheduler_job_ref": {
                    "ref_id": "job.router.sqlite",
                    "ref_type": "scheduler_job",
                },
                "artifact_refs": [{"ref_id": "artifact.router.sqlite", "ref_type": "artifact"}],
            }
            if parser_ref is not None:
                result["parser_receipt_ref"] = parser_ref.model_dump(mode="json")
            if qualification_ref is not None:
                result["qualification_result_ref"] = qualification_ref.model_dump(mode="json")
            if canonical_chain is not None:
                result["canonical_execution_chain"] = canonical_chain.model_dump(mode="json")
                if chain_ref_drift == "nested_chain":
                    result["result"] = {
                        "canonical_execution_chain": CanonicalExecutionChain.issue(
                            research_decision_package_ref=canonical_chain.research_decision_package_ref,
                            task_graph_ref=canonical_chain.task_graph_ref,
                            task_ref=canonical_chain.task_ref,
                            submission_request_ref=DomainRef(
                                ref_id="submission.drift", ref_type="submission_request"
                            ),
                            run_ref=canonical_chain.run_ref,
                            parser_receipt_ref=canonical_chain.parser_receipt_ref,
                            qualification_result_ref=canonical_chain.qualification_result_ref,
                        ).model_dump(mode="json")
                    }
                elif chain_ref_drift == "nested_parser":
                    result["result"] = {
                        "parser_receipt_ref": {
                            "ref_id": "parser.drift",
                            "ref_type": "parser_receipt",
                        }
                    }
            return result

        tool = mcp_server.ToolSpec(
            name="remote_run_command",
            description="real sqlite authority fixture",
            input_schema=mcp_server.object_schema(properties={}),
            handler=handler,
        )
        monkeypatch.setattr(load_mcp_module('mcp_router_call'), "build_tools", lambda server: {tool.name: tool})
        accepted = mcp_server.chem_compute_call_tool(
            {
                "server": "remote-cluster",
                "tool": tool.name,
                "decision_context": context,
                "arguments": {},
                "execution_binding": {
                    "attempt_ref": "attempt.router.sqlite",
                    "action_kind": "prepare",
                    "authorization_ref": {
                        "ref_id": "authorization.router.sqlite",
                        "ref_type": "authorization_ticket",
                    },
                    "input_refs": [{"ref_id": "input.router.sqlite", "ref_type": "artifact"}],
                    "input_sha256": "1" * 64,
                },
            }
        )
        auto_binding = mcp_server.chem_compute_call_tool(
            {
                "server": "remote-cluster",
                "tool": tool.name,
                "decision_context": context,
                "arguments": {},
            }
        )
        assert auto_binding["status"] == "ok", auto_binding
        assert auto_binding["handler_executed"] is True
        auto_lifecycle = auto_binding["result"]["execution_lifecycle"]
        assert auto_lifecycle["attempt_ref"].startswith("attempt.auto.")
        assert [
            item.stage.value
            for item in resolver.task_authority.read_execution_attempt_history(
                "attempt.router.sqlite"
            )
        ] == ["prepared"]
        assert len(calls) == 2

        out_of_order = mcp_server.chem_compute_call_tool(
            {
                "server": "remote-cluster",
                "tool": tool.name,
                "decision_context": context,
                "arguments": {},
                "execution_binding": {
                    "attempt_ref": "attempt.router.sqlite",
                    "action_kind": "observe",
                    "authorization_ref": {
                        "ref_id": "authorization.router.sqlite",
                        "ref_type": "authorization_ticket",
                    },
                    "input_refs": [{"ref_id": "input.router.sqlite", "ref_type": "artifact"}],
                    "input_sha256": "1" * 64,
                },
            }
        )
        assert out_of_order["status"] == "error"
        assert out_of_order["handler_executed"] is False
        assert out_of_order["error"]["code"] == "execution_lifecycle_transition_invalid"
        assert len(calls) == 2

        drifted_binding = mcp_server.chem_compute_call_tool(
            {
                "server": "remote-cluster",
                "tool": tool.name,
                "decision_context": context,
                "arguments": {},
                "execution_binding": {
                    "attempt_ref": "attempt.router.sqlite",
                    "action_kind": "prepare",
                    "authorization_ref": {
                        "ref_id": "authorization.router.sqlite",
                        "ref_type": "authorization_ticket",
                    },
                    "input_refs": [{"ref_id": "input.router.sqlite", "ref_type": "artifact"}],
                    "input_sha256": "2" * 64,
                },
            }
        )
        assert drifted_binding["status"] == "error"
        assert drifted_binding["handler_executed"] is False
        assert drifted_binding["error"]["code"] == "execution_lifecycle_binding_drift"
        assert len(calls) == 2

        assert accepted["handler_executed"] is True, accepted
        lifecycle = accepted["result"].get("execution_lifecycle")
        assert lifecycle["stage"] == "prepared"
        assert [
            item.stage.value
            for item in resolver.task_authority.read_execution_attempt_history(
                "attempt.router.sqlite"
            )
        ] == ["prepared"]

        lifecycle_binding = {
            "attempt_ref": "attempt.router.sqlite",
            "authorization_ref": {
                "ref_id": "authorization.router.sqlite",
                "ref_type": "authorization_ticket",
            },
            "input_refs": [{"ref_id": "input.router.sqlite", "ref_type": "artifact"}],
            "input_sha256": "1" * 64,
        }

        def advance_lifecycle(action_kind: str) -> dict[str, object]:
            advanced = mcp_server.chem_compute_call_tool(
                {
                    "server": "remote-cluster",
                    "tool": tool.name,
                    "decision_context": context,
                    "arguments": {},
                    "execution_binding": {
                        **lifecycle_binding,
                        "action_kind": action_kind,
                    },
                }
            )
            return advanced

        for action_kind in ("submit", "observe", "collect"):
            advanced = advance_lifecycle(action_kind)
            assert advanced["status"] == "ok", advanced
            assert advanced["handler_executed"] is True, advanced

        chain_ref_drift = "parser"
        rejected_parse = advance_lifecycle("parse")
        assert rejected_parse["status"] == "error"
        assert rejected_parse["handler_executed"] is True
        assert rejected_parse["error"]["code"] == "execution_lifecycle_persist_failed", (
            rejected_parse
        )
        assert resolver.task_authority.read_execution_attempt("attempt.router.sqlite").stage == (
            ExecutionLifecycleStage.COLLECTED
        )

        for drift in ("nested_chain", "nested_parser"):
            chain_ref_drift = drift
            rejected_nested = advance_lifecycle("parse")
            assert rejected_nested["status"] == "error", rejected_nested
            assert rejected_nested["error"]["code"] == "execution_lifecycle_persist_failed"
            assert resolver.task_authority.read_execution_attempt(
                "attempt.router.sqlite"
            ).stage == (ExecutionLifecycleStage.COLLECTED)

        chain_ref_drift = None
        parsed = advance_lifecycle("parse")
        assert parsed["status"] == "ok", parsed
        assert parsed["handler_executed"] is True, parsed

        for drift in ("qualification", "persisted_parser"):
            chain_ref_drift = drift
            rejected_qualification = advance_lifecycle("qualification")
            assert rejected_qualification["status"] == "error", rejected_qualification
            assert rejected_qualification["handler_executed"] is True
            assert rejected_qualification["error"]["code"] == "execution_lifecycle_persist_failed"
            assert resolver.task_authority.read_execution_attempt(
                "attempt.router.sqlite"
            ).stage == (ExecutionLifecycleStage.PARSED)

        chain_ref_drift = None
        qualified = advance_lifecycle("qualification")
        assert qualified["status"] == "ok", qualified
        assert qualified["handler_executed"] is True, qualified

        attempt_history = resolver.task_authority.read_execution_attempt_history(
            "attempt.router.sqlite"
        )
        assert [item.stage.value for item in attempt_history] == [
            "prepared",
            "submitted",
            "observed",
            "collected",
            "parsed",
            "qualified",
        ]
        assert attempt_history[-2].canonical_execution_chain is not None
        assert attempt_history[-2].canonical_execution_chain.parser_receipt_ref == (
            attempt_history[-2].parser_receipt_ref
        )
        assert attempt_history[-2].canonical_execution_chain.qualification_result_ref is None
        assert attempt_history[-1].canonical_execution_chain is not None
        assert attempt_history[-1].canonical_execution_chain.parser_receipt_ref == (
            attempt_history[-1].parser_receipt_ref
        )
        assert attempt_history[-1].canonical_execution_chain.qualification_result_ref == (
            attempt_history[-1].qualification_result_ref
        )
        restarted_authority = PersistentTaskAuthority(
            store=SqliteDurableStateStore(database_path=database_path)
        )
        restarted_history = restarted_authority.read_execution_attempt_history(
            "attempt.router.sqlite"
        )
        assert [item.stage.value for item in restarted_history] == [
            "prepared",
            "submitted",
            "observed",
            "collected",
            "parsed",
            "qualified",
        ]
        assert restarted_history[-2].canonical_execution_chain == (
            attempt_history[-2].canonical_execution_chain
        )
        assert restarted_history[-1].canonical_execution_chain == (
            attempt_history[-1].canonical_execution_chain
        )
        assert len(calls) == 12
        consumption = calls[0]["authority_receipt"]["decision_consumption"]
        assert consumption["research_decision_package"]["decision_ref"] == (
            package.research_decision_package_id
        )
        assert consumption["method_decision"]["content_sha256"] == hashes["method_decision"]
        assert calls[0]["authority_receipt"]["task_node_ref"] == context["task_node_ref"]
        assert execution_authority.active_decision_authority_receipt() is None

        unknown_node = dict(context)
        unknown_node["task_node_ref"] = "node.unknown"
        rejected_node = mcp_server.chem_compute_call_tool(
            {
                "server": "remote-cluster",
                "tool": tool.name,
                "decision_context": unknown_node,
                "arguments": {},
            }
        )
        assert rejected_node["status"] == "error"
        assert rejected_node["handler_executed"] is False
        assert rejected_node["error"]["code"] == "decision_authority_unresolved"
        assert len(calls) == 12

        rebuilt_decisions.revoke(
            decision_kind="method_decision",
            decision_ref=method.method_decision_id,
            version=1,
            reason="fixture revocation",
            expected_store_revision=1,
        )
        assert accepted["handler_executed"] is True
        assert len(calls) == 12

        rejected = mcp_server.chem_compute_call_tool(
            {
                "server": "remote-cluster",
                "tool": tool.name,
                "decision_context": context,
                "arguments": {},
            }
        )
        assert rejected["status"] == "error"
        assert rejected["handler_executed"] is False
        assert rejected["error"]["code"] == "decision_authority_unresolved"
        assert len(calls) == 12
    finally:
        mcp_server.configure_decision_authority_resolver(None)
        mcp_server.configure_task_authority_resolver(None)


def test_router_authority_to_bytes_to_parser_qualification_chain(monkeypatch) -> None:
    """Exercise one local MCP call across authority, bytes, parser, and qualification."""

    from chem_compute_core.contracts import EngineFamily, EvidenceLevel, GateStatus
    from chem_compute_core.input_manifest import (
        compiled_input_file_binding,
        issue_decision_bound_input_manifest,
    )

    from chem_compute_core import (
        CanonicalExecutionChain,
        CanonicalExecutionContext,
        ClaimEligibility,
        DomainRef,
        ParserReceipt,
        QualificationResult,
        ScientificDecisionContext,
    )

    mcp_server = load_chem_mcp_server()
    resolver, authority_context = _persistent_router_resolver()
    decision_context = ScientificDecisionContext.model_validate(authority_context)
    manifest = issue_decision_bound_input_manifest(
        engine_family=EngineFamily.MD,
        candidate_ref="md-input.integration",
        decision_context=decision_context,
        files=(
            compiled_input_file_binding(
                relative_path="md-protocol.json",
                role="md_compiled_protocol",
                content=b'{"temperature_k":300}',
            ),
        ),
    )
    execution_context = CanonicalExecutionContext.issue(
        research_decision_package_ref=DomainRef(
            ref_id="rdp-1", ref_type="research_decision_package"
        ),
        task_graph_ref=DomainRef(ref_id="graph-1", ref_type="task_graph"),
        task_ref=DomainRef(ref_id="task-1", ref_type="calculation_task"),
        submission_request_ref=DomainRef(ref_id="submit-1", ref_type="submission_request"),
        run_ref=DomainRef(ref_id="run-1", ref_type="run"),
    )
    chain = CanonicalExecutionChain.issue(
        research_decision_package_ref=execution_context.research_decision_package_ref,
        task_graph_ref=execution_context.task_graph_ref,
        task_ref=execution_context.task_ref,
        submission_request_ref=execution_context.submission_request_ref,
        run_ref=execution_context.run_ref,
    )
    parser_receipt = ParserReceipt.issue(
        engine=EngineFamily.MD,
        task_ref=execution_context.task_ref,
        canonical_execution_context=execution_context,
        parsed_result_ref=DomainRef(ref_id="parsed-1", ref_type="parsed_result"),
        artifact_refs=[DomainRef(ref_id="artifact-1", ref_type="artifact")],
        evidence_ref=DomainRef(ref_id="evidence-1", ref_type="evidence_record"),
        gate_ref=DomainRef(ref_id="gate-1", ref_type="gate_result"),
        provenance_ref=DomainRef(ref_id="provenance-1", ref_type="provenance_event"),
        evidence_level=EvidenceLevel.PARSER_REPLAY,
        claim_eligibility_ceiling=ClaimEligibility.ENGINEERING_VALIDATION,
        status=GateStatus.PASS,
        limitations=["fixture replay only"],
    )
    qualification = QualificationResult.issue(
        parser_receipt=parser_receipt,
        qualification_gate_refs=[DomainRef(ref_id="qualification-gate-1", ref_type="gate_result")],
        evidence_ref=DomainRef(ref_id="evidence-1", ref_type="evidence_record"),
        evidence_level=EvidenceLevel.PARSER_REPLAY,
        claim_eligibility_ceiling=ClaimEligibility.ENGINEERING_VALIDATION,
        status=GateStatus.BLOCKED,
        limitations=["authorized real compute required"],
    )
    staged_chain = chain.bind_parser_receipt(parser_receipt).bind_qualification_result(
        qualification
    )
    calls: list[dict[str, object]] = []
    tool = mcp_server.ToolSpec(
        name="md_execute_fixture",
        description="fixture-only cross-stage authority chain",
        input_schema=mcp_server.passthrough_object_schema(properties={}),
        handler=lambda arguments: (
            calls.append(arguments)
            or {
                "status": "ok",
                "decision_to_bytes": {
                    "candidate_sha256": manifest.candidate_sha256,
                    "manifest_sha256": manifest.manifest_sha256,
                },
                "parser_receipt_ref": staged_chain.parser_receipt_ref.ref_id,
                "qualification_result_ref": staged_chain.qualification_result_ref.ref_id,
                "scientific_claims_permitted": qualification.scientific_claims_permitted,
            }
        ),
    )
    monkeypatch.setattr(load_mcp_module('mcp_router_call'), "build_tools", lambda server: {tool.name: tool})
    mcp_server.configure_decision_authority_resolver(resolver.decision_resolver)
    mcp_server.configure_task_authority_resolver(resolver)
    try:
        payload = mcp_server.chem_compute_call_tool(
            {
                "server": "remote-cluster",
                "tool": tool.name,
                "decision_context": authority_context,
                "arguments": {},
            }
        )
    finally:
        mcp_server.configure_decision_authority_resolver(None)
        mcp_server.configure_task_authority_resolver(None)

    assert payload["status"] == "ok", payload.get("error")
    assert payload["handler_executed"] is True
    assert payload["result"]["decision_to_bytes"]["candidate_sha256"] == manifest.candidate_sha256
    assert payload["result"]["parser_receipt_ref"] == parser_receipt.ref().ref_id
    assert payload["result"]["qualification_result_ref"] == qualification.ref().ref_id
    assert payload["result"]["scientific_claims_permitted"] is False
    assert calls == [{}]
