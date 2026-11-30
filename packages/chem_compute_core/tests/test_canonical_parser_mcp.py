"""Exercise real domain parsers through the durable, source-backed MCP router."""

from __future__ import annotations

import json
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import pytest
from _mcp_router_helpers import load_chem_mcp_server, load_mcp_module
from chem_compute_campaign.research_decision import (
    MethodDecisionModel,
    ModelingDecisionModel,
    ParameterDecisionSetModel,
    ResearchDecisionPackageModel,
    compile_campaign_spec_from_research_decision,
    compile_task_graph_from_research_decision,
)
from chem_compute_core.durable_state import DurableStateKey
from chem_compute_core.execution_lifecycle import (
    ExecutionActionKind,
    ExecutionAttemptRecord,
    ExecutionLifecycleStage,
)
from chem_compute_core.state_center import (
    StateTransitionRequest,
    build_state_explanation,
    record_state_transition,
)
from chem_compute_ml.external_evaluation import (
    ExternalEvaluationDatasetRecord,
    ExternalEvaluationMetricRecord,
    build_external_evaluation_package,
)
from chem_compute_ops.task_center import (
    TaskCenterAdmissionRequest,
    admit_task_graph_to_task_center,
)

from chem_compute_core import CanonicalExecutionContext, DomainRef, SideEffectLevel
from chem_compute_ops import (
    DecisionAuthorityResolver,
    PersistentTaskAuthority,
    SqliteDurableStateStore,
    authority_snapshot_ref,
    decision_content_sha256,
)

ROOT = Path(__file__).resolve().parents[3]
ENGINES = ("vasp", "gaussian", "md", "ml")
BACKENDS = {
    "vasp": "vasp_output_replay",
    "gaussian": "gaussian_log_replay",
    "md": "md_metrics_replay",
    "ml": "ml_external_evaluation",
}
DECISIONS = (
    ("research_decision_package", ResearchDecisionPackageModel, "research_decision_package_id"),
    ("method_decision", MethodDecisionModel, "method_decision_id"),
    ("modeling_decision", ModelingDecisionModel, "modeling_decision_id"),
    ("parameter_decision_set", ParameterDecisionSetModel, "parameter_decision_set_id"),
)


def _receipt(path: Path, *, engine: str, role: str = "raw_output") -> dict:
    data = path.read_bytes()
    return {
        "artifact_id": f"artifact.canonical.{engine}.{path.name}",
        "uri": str(path),
        "sha256": sha256(data).hexdigest(),
        "byte_size": len(data),
        "media_type": "application/json" if path.suffix == ".json" else "text/plain",
        "role": role,
        "producer_ref": None,
        "producing_run_id": f"run.canonical.{engine}",
    }


def _sources(directory: Path, engine: str) -> list[dict]:
    directory.mkdir()
    if engine == "ml":
        dataset_path = directory / "dataset.json"
        dataset_path.write_text('{"features": [[0.1]], "labels": [1]}\n', encoding="utf-8")
        dataset = _receipt(dataset_path, engine=engine, role="input")
        evaluation = build_external_evaluation_package(
            model_registry_package_ref="registry.canonical.ml",
            evaluation_datasets=[
                ExternalEvaluationDatasetRecord(
                    dataset_id="dataset.canonical.ml",
                    dataset_source_ref="source.synthetic.canonical.ml",
                    dataset_artifact_ref=dataset["artifact_id"],
                    content_hash=dataset["sha256"],
                    row_count=1,
                    feature_schema_hash="schema.canonical.ml",
                    split_name="external_test",
                    contamination_check_refs=["check.canonical.ml"],
                    provenance_refs=["provenance.canonical.ml"],
                )
            ],
            evaluation_metrics=[
                ExternalEvaluationMetricRecord(
                    metric_id="metric.canonical.ml.accuracy",
                    metric_name="accuracy",
                    split_name="external_test",
                    observed_value=0.85,
                    evaluation_protocol_ref="protocol.canonical.ml",
                    source_refs=["source.synthetic.canonical.ml"],
                )
            ],
        )
        evaluation_path = directory / "evaluation.json"
        evaluation_path.write_text(evaluation.model_dump_json(), encoding="utf-8")
        return [dataset, _receipt(evaluation_path, engine=engine, role="analysis_result")]
    files = {
        "vasp": [
            ("outcar_minimal_converged.txt", "OUTCAR"),
            ("vasprun_minimal_converged.xml", "vasprun.xml"),
            ("contcar_minimal_converged.txt", "CONTCAR"),
        ],
        "gaussian": [("gaussian_opt_freq_thermo_realistic.txt", "result.log")],
        "md": [("md_diffusion_metrics.json", "metrics.json")],
    }
    receipts = []
    for fixture_name, local_name in files[engine]:
        source = ROOT / "packages" / f"chem_compute_{engine}" / "tests" / "fixtures" / fixture_name
        destination = directory / local_name
        destination.write_bytes(source.read_bytes())
        receipts.append(_receipt(destination, engine=engine))
    return receipts


def _decisions(engine: str) -> dict:
    fixture_root = ROOT / "fixtures" / "campaign"
    package = ResearchDecisionPackageModel.model_validate(
        json.loads((fixture_root / "research_decision_package_adsorption.json").read_text())[
            "payload"
        ]
    ).model_dump(mode="json")
    bundle = json.loads((fixture_root / "method_modeling_parameter_adsorption.json").read_text())[
        "payload"
    ]
    payloads = {"research_decision_package": package} | {
        kind: bundle[kind] for kind, _, _ in DECISIONS[1:]
    }
    for payload in payloads.values():
        payload["selected_workflow_ref"] = f"workflow.canonical.{engine}"
        payload["selected_workflow_type"] = f"{engine}_parser_fixture"
    payloads["parameter_decision_set"]["domain"] = engine
    package.pop("evidence_binding_sha256")
    package["evidence_binding_sha256"] = sha256(
        json.dumps(package, ensure_ascii=True, separators=(",", ":"), sort_keys=True).encode()
    ).hexdigest()
    return {kind: model.model_validate(payloads[kind]) for kind, model, _ in DECISIONS}


def _collected_identities(sources: list[dict]):
    from chem_compute_core.execution_lifecycle import CollectedArtifactIdentity

    identities = (
        CollectedArtifactIdentity(
            artifact_ref=DomainRef(ref_id=source["artifact_id"], ref_type="artifact"),
            run_ref=DomainRef(ref_id=source["producing_run_id"], ref_type="run"),
            sha256=source["sha256"],
            byte_size=source["byte_size"],
            role=source["role"],
        )
        for source in sources
    )
    return tuple(sorted(identities, key=lambda item: item.artifact_ref.ref_id))


def _persist_case(
    directory: Path,
    engine: str,
    *,
    canonical_identity: bool,
    collected_binding: bool = True,
    legacy_record: bool = False,
    stop_at_observed: bool = False,
) -> SimpleNamespace:
    directory.mkdir()
    sources = _sources(directory / "sources", engine)
    decisions = _decisions(engine)
    package = decisions["research_decision_package"]
    hashes = {
        kind: decision_content_sha256(
            kind, getattr(decisions[kind], id_field), 1, decisions[kind].model_dump(mode="json")
        )
        for kind, _, id_field in DECISIONS
    }
    bindings = {
        kind: {
            "decision_kind": kind,
            "decision_ref": getattr(decisions[kind], id_field),
            "version": 1,
            "content_sha256": hashes[kind],
        }
        for kind, _, id_field in DECISIONS
    }
    campaign = compile_campaign_spec_from_research_decision({"research_decision_package": package})
    graph = compile_task_graph_from_research_decision(
        {
            "research_decision_package": package,
            "decision_authority_bindings": {kind: bindings[kind] for kind, _, _ in DECISIONS[:-1]}
            | {"parameter_decision_sets": [bindings["parameter_decision_set"]]},
        }
    )
    node = next(item for item in graph.nodes if item.is_executable)
    assert node.engine_family == engine
    assert node.owner_package == f"chem_compute_{engine}"
    admission_request = TaskCenterAdmissionRequest(
        admission_id=f"admission.canonical.{engine}",
        research_decision_package=package,
        campaign_spec=campaign,
        task_graph=graph,
        research_decision_package_ref=package.research_decision_package_id,
        campaign_ref=campaign.campaign_id,
        task_graph_ref=graph.task_graph_id,
        task_node_refs=[node.node_id],
        node_payloads=campaign.domain_nodes,
        authorization_ticket_refs=[f"authorization.canonical.{engine}"],
        artifact_expectation_refs=campaign.domain_nodes[0]["artifact_expectation_refs"],
        provenance_expectation_refs=package.provenance_refs,
        evidence_expectation_refs=campaign.domain_nodes[0]["evidence_expectation_refs"],
        requested_side_effect_level=SideEffectLevel.P0,
        qualification_ceiling="engineering_validation_only",
        operator="operator.canonical.fixture",
    )
    admission = admit_task_graph_to_task_center(admission_request)
    transition = record_state_transition(
        StateTransitionRequest(
            transition_id=f"transition.canonical.{engine}",
            authoritative_ref=graph.task_graph_id,
            state_family="task_graph",
            previous_state="validated",
            current_state="persistence_pending",
            actor="operator.canonical.fixture",
            next_actions=admission.next_actions,
            evidence_refs=admission.evidence_expectation_refs,
            metadata={"admission_id": admission.admission_id},
        )
    )
    explanation = build_state_explanation(transition)
    database = directory / "authority.sqlite3"
    store = SqliteDurableStateStore(database_path=database)
    decision_authority = DecisionAuthorityResolver(store=store)
    for kind, decision in decisions.items():
        decision_authority.write_decision(
            decision_kind=kind,
            decision=decision,
            version=1,
            issuer_ref="issuer.canonical.fixture",
            source_refs=[f"fixture:{kind}"],
        )
    authority = PersistentTaskAuthority(store=store)
    authority.write_research_decision_package(package)
    authority.write_task_center_admission(admission_request)
    authority.write_state_transition(transition)
    authority.write_state_explanation(explanation)
    authority.write_authority_snapshot(
        research_decision_package=package,
        campaign_spec=campaign,
        task_graph=graph,
        admission=admission,
        transition=transition,
        explanation=explanation,
    )
    snapshot_ref = authority_snapshot_ref(admission.admission_id, 1)
    snapshot = authority.read_authority_snapshot(
        admission.admission_id,
        package_model_type=ResearchDecisionPackageModel,
        campaign_model_type=type(campaign),
        task_graph_model_type=type(graph),
        snapshot_ref=snapshot_ref,
    )
    assert snapshot is not None
    context = {
        "task_graph_ref": graph.task_graph_id,
        "task_node_ref": node.node_id,
        "task_center_admission_ref": admission.admission_id,
        "state_center_snapshot_ref": snapshot_ref,
        "state_center_snapshot_sha256": snapshot.payload_sha256,
        "parameter_decision_set_refs": [
            decisions["parameter_decision_set"].parameter_decision_set_id
        ],
        "parameter_decision_set_versions": [1],
        "parameter_decision_set_sha256": [hashes["parameter_decision_set"]],
    }
    for kind, _, id_field in DECISIONS[:-1]:
        context[f"{kind}_ref"] = getattr(decisions[kind], id_field)
        context[f"{kind}_version"] = 1
        context[f"{kind}_sha256"] = hashes[kind]
    base = {
        "attempt_ref": DomainRef(
            ref_id=f"attempt.canonical.{engine}", ref_type="execution_attempt"
        ),
        "attempt_number": 1,
        "task_graph_ref": DomainRef(ref_id=graph.task_graph_id, ref_type="task_graph"),
        "task_node_ref": DomainRef(ref_id=node.node_id, ref_type="task_node"),
        "task_ref": DomainRef(ref_id=node.task_ref_id, ref_type=node.task_ref_type),
        "decision_package_ref": DomainRef(
            ref_id=package.research_decision_package_id, ref_type="research_decision_package"
        ),
        "authority_snapshot_ref": snapshot_ref,
        "authority_snapshot_sha256": snapshot.payload_sha256,
        "authorization_ref": DomainRef(
            ref_id=f"authorization.canonical.{engine}", ref_type="authorization_ticket"
        ),
        "input_refs": (DomainRef(ref_id=f"input.canonical.{engine}", ref_type="artifact"),),
        "input_sha256": "1" * 64,
        "idempotency_key": f"attempt.canonical.{engine}",
    }
    if legacy_record:
        base["contract_version"] = "chem_compute_core.execution_attempt.v1"
    run_ref = DomainRef(ref_id=f"run.canonical.{engine}", ref_type="run")
    execution_context = CanonicalExecutionContext.issue(
        research_decision_package_ref=base["decision_package_ref"],
        task_graph_ref=base["task_graph_ref"],
        task_ref=base["task_ref"],
        submission_request_ref=DomainRef(
            ref_id=f"submission.canonical.{engine}", ref_type="submission_request"
        ),
        run_ref=run_ref,
    )
    stages = (
        (ExecutionActionKind.PREPARE, ExecutionLifecycleStage.PREPARED),
        (ExecutionActionKind.SUBMIT, ExecutionLifecycleStage.SUBMITTED),
        (ExecutionActionKind.OBSERVE, ExecutionLifecycleStage.OBSERVED),
        (ExecutionActionKind.COLLECT, ExecutionLifecycleStage.COLLECTED),
    )
    previous_stage = None
    for revision, (action, stage) in enumerate(stages):
        if stop_at_observed and stage is ExecutionLifecycleStage.COLLECTED:
            break
        attempt = ExecutionAttemptRecord.issue(
            **base,
            action_id=f"fixture:{action}",
            action_kind=action,
            action_name=f"fixture:{action}",
            previous_stage=previous_stage,
            stage=stage,
            run_ref=None if revision == 0 else run_ref,
            artifact_refs=tuple(
                DomainRef(ref_id=source["artifact_id"], ref_type="artifact") for source in sources
            )
            if stage is ExecutionLifecycleStage.COLLECTED
            else (),
            canonical_execution_context=execution_context
            if canonical_identity and revision > 0
            else None,
            **(
                {"collected_artifacts": _collected_identities(sources)}
                if stage is ExecutionLifecycleStage.COLLECTED and collected_binding
                else {}
            ),
        )
        authority.write_execution_attempt(attempt, expected_revision=revision)
        previous_stage = stage
    binding = {
        "attempt_ref": base["attempt_ref"].model_dump(mode="json"),
        "authorization_ref": base["authorization_ref"].model_dump(mode="json"),
        "input_refs": [item.model_dump(mode="json") for item in base["input_refs"]],
        "input_sha256": base["input_sha256"],
    }
    return SimpleNamespace(
        engine=engine,
        sources=sources,
        context=context,
        binding=binding,
        attempt=attempt,
        execution_context=execution_context,
        database=database,
        directory=directory,
        authority=authority,
    )


@pytest.fixture
def canonical_case(monkeypatch, tmp_path):
    server = load_chem_mcp_server()

    def create(engine: str, *, canonical_identity: bool = True, **options):
        case = _persist_case(
            tmp_path / engine, engine, canonical_identity=canonical_identity, **options
        )
        monkeypatch.setenv("CHEM_COMPUTE_AUTHORITY_DB", str(case.database))
        monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(case.directory))
        monkeypatch.setenv("CHEM_COMPUTE_PROJECT_ROOT", str(case.directory))
        monkeypatch.setenv("CHEM_COMPUTE_EXECUTION_MODE", "controlled")
        server.configure_decision_authority_resolver(None)
        server.configure_task_authority_resolver(None)
        load_mcp_module('mcp_authority_runtime')._configure_persistent_authority_from_environment()
        case.server = server
        return case

    yield create
    server.configure_decision_authority_resolver(None)
    server.configure_task_authority_resolver(None)


def _invoke(
    case,
    *,
    action: str = "parse",
    sources: list[dict] | None = None,
    engine=None,
    backend=None,
    execute: bool = True,
    binding: dict | None = None,
):
    tool = f"chem_compute_real_run_{'qualify' if action == 'qualification' else action}"
    return case.server.invoke_mcp_tool(
        server="compute",
        requested_tool=tool,
        tools={item.name: item for item in case.server.compute_router_tools()},
        arguments={
            "engine": engine or case.engine,
            **(
                {"collector": "canonical_local"} if action == "collect" else {"parser": "canonical"}
            ),
            "canonical_input": {
                "backend": backend or BACKENDS[case.engine],
                "sources": sources if sources is not None else case.sources,
            },
            "decision_context": case.context,
            "execute": execute,
        },
        execution_mode="controlled",
        execution_binding=(case.binding if binding is None else binding) | {"action_kind": action},
    )


def _assert_blocked(case, outcome, blocker: str):
    assert outcome["call_status"] == "ok", json.dumps(outcome, indent=2)
    assert outcome["handler_executed"] is True
    assert outcome["result_status"] == "blocked"
    payload = outcome["payload"]
    assert payload["status"] == "BLOCK", payload
    assert blocker in payload["blockers"]
    persisted = case.authority.read_execution_attempt(case.attempt.attempt_ref.ref_id)
    assert persisted is not None
    assert persisted.stage is ExecutionLifecycleStage.BLOCKED
    assert blocker in persisted.failure_reason
    assert persisted.qualification_result_ref is None
    return payload


@pytest.mark.parametrize("engine", ENGINES)
def test_canonical_parser_mcp_binds_real_domain_package_and_survives_resolver_rebuild(
    canonical_case, engine
):
    case = canonical_case(engine)
    parsed = _invoke(case)
    assert parsed["call_status"] == "ok", parsed
    assert parsed["handler_executed"] is True
    payload = parsed["payload"]
    assert payload["status"] == "ok", payload
    package = payload["parser_package"]
    assert package["parser_receipt"]["engine"] == engine
    assert package["parser_receipt"]["task_ref"] == case.attempt.task_ref.model_dump(mode="json")
    assert payload["source_bindings"] == case.sources
    assert payload["scientific_claims_permitted"] is False
    assert payload["can_promote_to_success"] is False
    assert payload["claim_release_performed"] is False
    parser_only_chain = payload["canonical_execution_chain"]
    assert parser_only_chain["parser_receipt_ref"] == payload["parser_receipt_ref"]
    assert parser_only_chain["qualification_result_ref"] is None
    attempt_id = case.attempt.attempt_ref.ref_id
    reopened = PersistentTaskAuthority(store=SqliteDurableStateStore(database_path=case.database))
    durable_parsed = reopened.read_execution_attempt(attempt_id)
    assert durable_parsed is not None
    assert durable_parsed.stage is ExecutionLifecycleStage.PARSED
    assert (
        durable_parsed.parser_receipt_ref.model_dump(mode="json") == payload["parser_receipt_ref"]
    )
    assert durable_parsed.qualification_result_ref is None
    assert durable_parsed.canonical_execution_chain.model_dump(mode="json") == parser_only_chain

    case.server.configure_decision_authority_resolver(None)
    case.server.configure_task_authority_resolver(None)
    load_mcp_module('mcp_authority_runtime')._configure_persistent_authority_from_environment()
    qualified = _invoke(case, action="qualification")
    assert qualified["call_status"] == "ok", qualified
    qualification = qualified["payload"]
    assert qualification["status"] == "ok", qualification
    assert qualification["parser_receipt_ref"] == payload["parser_receipt_ref"]
    assert qualification["scientific_claims_permitted"] is False
    assert qualification["publication_ready"] is False
    assert qualification["scientific_qualification_performed"] is False
    rebuilt = PersistentTaskAuthority(store=SqliteDurableStateStore(database_path=case.database))
    durable_qualified = rebuilt.read_execution_attempt(attempt_id)
    assert durable_qualified is not None
    assert durable_qualified.stage is ExecutionLifecycleStage.QUALIFIED
    assert (
        durable_qualified.qualification_result_ref.model_dump(mode="json")
        == qualification["qualification_result_ref"]
    )
    assert (
        durable_qualified.canonical_execution_chain.model_dump(mode="json")
        == qualification["canonical_execution_chain"]
    )
    assert [item.stage.value for item in rebuilt.read_execution_attempt_history(attempt_id)] == [
        "prepared",
        "submitted",
        "observed",
        "collected",
        "parsed",
        "qualified",
    ]


@pytest.mark.parametrize("engine", ENGINES)
def test_canonical_parser_mcp_rejects_source_absent_from_durable_collection(canonical_case, engine):
    case = canonical_case(engine)
    sources = [dict(item) for item in case.sources]
    sources[0]["artifact_id"] = "artifact.uncollected.replacement"
    payload = _assert_blocked(
        case, _invoke(case, sources=sources), "canonical_parser_source_not_collected"
    )
    assert payload["parser_invoked"] is False


@pytest.mark.parametrize("engine", ENGINES)
def test_canonical_parser_mcp_requires_actual_submission_identity(canonical_case, engine):
    case = canonical_case(engine, canonical_identity=False)
    payload = _assert_blocked(case, _invoke(case), "canonical_parser_canonical_identity_required")
    assert payload["parser_invoked"] is False


@pytest.mark.parametrize("engine", ENGINES)
def test_canonical_parser_mcp_rejects_engine_mismatch(canonical_case, engine):
    case = canonical_case(engine)
    other_engine = "gaussian" if engine == "md" else "md"
    compatible_source = next(
        source for source in case.sources if source["role"] in {"raw_output", "analysis_result"}
    )
    payload = _assert_blocked(
        case,
        _invoke(
            case,
            engine=other_engine,
            backend=BACKENDS[other_engine],
            sources=[compatible_source],
        ),
        "canonical_parser_authority_engine_mismatch",
    )
    assert payload["parser_invoked"] is False


@pytest.mark.parametrize("engine", ENGINES)
def test_canonical_parser_mcp_rejects_backend_engine_mismatch(canonical_case, engine):
    case = canonical_case(engine)
    other_engine = "gaussian" if engine != "gaussian" else "vasp"
    payload = _assert_blocked(
        case,
        _invoke(case, engine=other_engine),
        "canonical_parser_backend_engine_mismatch",
    )
    assert payload["parser_invoked"] is False


@pytest.mark.parametrize("engine", ENGINES)
def test_canonical_parser_mcp_qualification_rejects_changed_source_bytes(canonical_case, engine):
    case = canonical_case(engine)
    parsed = _invoke(case)
    assert parsed["call_status"] == "ok", parsed
    assert parsed["payload"]["status"] == "ok", parsed
    sources = [dict(item) for item in case.sources]
    source = sources[-1] if engine == "ml" else sources[0]
    path = Path(source["uri"])
    path.write_bytes(path.read_bytes() + b"\n")
    source.update(_receipt(path, engine=engine, role=source["role"]))
    payload = _assert_blocked(
        case,
        _invoke(case, action="qualification", sources=sources),
        "canonical_parser_collected_identity_mismatch",
    )
    assert payload["parser_invoked"] is False
    durable = case.authority.read_execution_attempt(case.attempt.attempt_ref.ref_id)
    assert (
        durable.parser_receipt_ref.model_dump(mode="json")
        == parsed["payload"]["parser_receipt_ref"]
    )


def _prepare_preview(case, action: str):
    if action == "qualification":
        parsed = _invoke(case)
        assert parsed["call_status"] == "ok", parsed
        assert parsed["payload"]["status"] == "ok", parsed
    attempt_id = case.attempt.attempt_ref.ref_id
    return case.authority.read_execution_attempt_history(attempt_id)


@pytest.mark.parametrize("engine", ENGINES)
@pytest.mark.parametrize("action", ("parse", "qualification"))
def test_canonical_parser_mcp_preview_preserves_history_without_source_reads(
    canonical_case, engine, action
):
    case = canonical_case(engine)
    history_before = _prepare_preview(case, action)
    expected_stage = (
        ExecutionLifecycleStage.COLLECTED if action == "parse" else ExecutionLifecycleStage.PARSED
    )
    assert history_before[-1].stage is expected_stage
    for source in case.sources:
        Path(source["uri"]).unlink()

    outcome = _invoke(case, action=action, execute=False)
    assert outcome["call_status"] == "ok", outcome
    assert outcome["handler_executed"] is True
    payload = outcome["payload"]
    assert payload["status"] == "planned", payload
    assert payload["parser_invoked"] is False
    assert payload["source_bytes_read"] is False
    assert payload["side_effects_executed"] is False
    reopened = PersistentTaskAuthority(store=SqliteDurableStateStore(database_path=case.database))
    assert (
        reopened.read_execution_attempt_history(case.attempt.attempt_ref.ref_id) == history_before
    )


@pytest.mark.parametrize("engine", ENGINES)
@pytest.mark.parametrize("action", ("parse", "qualification"))
def test_canonical_parser_mcp_preview_missing_attempt_never_creates_prepared_record(
    canonical_case, engine, action
):
    case = canonical_case(engine)
    history_before = _prepare_preview(case, action)
    missing_attempt = f"attempt.canonical.missing.{engine}"
    binding = case.binding | {
        "attempt_ref": {"ref_id": missing_attempt, "ref_type": "execution_attempt"}
    }
    assert case.authority.read_execution_attempt(missing_attempt) is None

    outcome = _invoke(case, action=action, execute=False, binding=binding)
    assert outcome["call_status"] == "error", outcome
    assert outcome["handler_executed"] is False
    assert outcome["error"]["code"] == "execution_lifecycle_preview_attempt_required"
    reopened = PersistentTaskAuthority(store=SqliteDurableStateStore(database_path=case.database))
    assert reopened.read_execution_attempt(missing_attempt) is None
    assert reopened.read_execution_attempt_history(missing_attempt) == ()
    assert (
        reopened.read_execution_attempt_history(case.attempt.attempt_ref.ref_id) == history_before
    )


@pytest.mark.parametrize("engine", ENGINES)
@pytest.mark.parametrize("action", ("parse", "qualification"))
def test_canonical_parser_mcp_rejected_preview_preserves_history(canonical_case, engine, action):
    case = canonical_case(engine)
    history_before = _prepare_preview(case, action)
    sources = [dict(item) for item in case.sources]
    sources[0]["artifact_id"] = "artifact.uncollected.preview"
    for source in case.sources:
        Path(source["uri"]).unlink()

    outcome = _invoke(case, action=action, execute=False, sources=sources)
    assert outcome["call_status"] == "ok", outcome
    assert outcome["result_status"] == "blocked"
    payload = outcome["payload"]
    assert payload["status"] == "BLOCK", payload
    assert "canonical_parser_source_not_collected" in payload["blockers"]
    assert payload["parser_invoked"] is False
    assert payload["side_effects_executed"] is False
    reopened = PersistentTaskAuthority(store=SqliteDurableStateStore(database_path=case.database))
    assert (
        reopened.read_execution_attempt_history(case.attempt.attempt_ref.ref_id) == history_before
    )


def _complete_action(case, action: str):
    outcome = _invoke(case)
    assert outcome["call_status"] == "ok", outcome
    assert outcome["payload"]["status"] == "ok", outcome
    if action == "qualification":
        outcome = _invoke(case, action=action)
        assert outcome["call_status"] == "ok", outcome
        assert outcome["payload"]["status"] == "ok", outcome
    return outcome["payload"], case.authority.read_execution_attempt_history(
        case.attempt.attempt_ref.ref_id
    )


@pytest.mark.parametrize("engine", ENGINES)
@pytest.mark.parametrize("action", ("parse", "qualification"))
def test_canonical_parser_mcp_completed_action_retry_preserves_refs_and_history(
    canonical_case, engine, action
):
    case = canonical_case(engine)
    original, history_before = _complete_action(case, action)

    outcome = _invoke(case, action=action)
    assert outcome["call_status"] == "ok", json.dumps(outcome, indent=2)
    payload = outcome["payload"]
    assert payload["status"] == "ok", payload
    assert payload["parser_receipt_ref"] == original["parser_receipt_ref"]
    if action == "qualification":
        assert payload["qualification_result_ref"] == original["qualification_result_ref"]
    assert payload["canonical_execution_chain"] == original["canonical_execution_chain"]
    reopened = PersistentTaskAuthority(store=SqliteDurableStateStore(database_path=case.database))
    assert (
        reopened.read_execution_attempt_history(case.attempt.attempt_ref.ref_id) == history_before
    )


@pytest.mark.parametrize("engine", ENGINES)
@pytest.mark.parametrize("action", ("parse", "qualification"))
def test_canonical_parser_mcp_changed_source_retry_preserves_successful_history(
    canonical_case, engine, action
):
    case = canonical_case(engine)
    _, history_before = _complete_action(case, action)
    sources = [dict(item) for item in case.sources]
    source = sources[-1] if engine == "ml" else sources[0]
    path = Path(source["uri"])
    path.write_bytes(path.read_bytes() + b"\n")
    source.update(_receipt(path, engine=engine, role=source["role"]))

    outcome = _invoke(case, action=action, sources=sources)
    assert outcome["call_status"] == "ok", json.dumps(outcome, indent=2)
    assert outcome["result_status"] == "blocked"
    payload = outcome["payload"]
    assert payload["status"] == "BLOCK", payload
    assert "canonical_parser_collected_identity_mismatch" in payload["blockers"]
    assert payload["parser_invoked"] is False
    reopened = PersistentTaskAuthority(store=SqliteDurableStateStore(database_path=case.database))
    assert (
        reopened.read_execution_attempt_history(case.attempt.attempt_ref.ref_id) == history_before
    )


@pytest.mark.parametrize("engine", ENGINES)
def test_canonical_parser_mcp_legacy_missing_collected_identity_is_rejected(canonical_case, engine):
    case = canonical_case(engine, collected_binding=False, legacy_record=True)
    attempt_id = case.attempt.attempt_ref.ref_id
    history_before = case.authority.read_execution_attempt_history(attempt_id)
    key = DurableStateKey(scope="execution_attempt", entity_id=attempt_id)
    original_records = tuple(
        case.authority.store.read_revision(key, revision)
        for revision in range(1, len(history_before) + 1)
    )
    assert all(
        item.contract_version == "chem_compute_core.execution_attempt.v1" for item in history_before
    )

    payload = _assert_blocked(case, _invoke(case), "canonical_parser_collected_identity_required")
    assert payload["parser_invoked"] is False
    reopened = PersistentTaskAuthority(store=SqliteDurableStateStore(database_path=case.database))
    assert (
        reopened.read_execution_attempt_history(attempt_id)[: len(history_before)] == history_before
    )
    assert (
        tuple(
            reopened.store.read_revision(key, revision)
            for revision in range(1, len(history_before) + 1)
        )
        == original_records
    )


@pytest.mark.parametrize("engine", ENGINES)
def test_canonical_parser_mcp_first_parse_rejects_replaced_collected_bytes(canonical_case, engine):
    case = canonical_case(engine)
    original_identities = case.attempt.collected_artifacts
    sources = [dict(item) for item in case.sources]
    source = sources[-1] if engine == "ml" else sources[0]
    path = Path(source["uri"])
    path.write_bytes(path.read_bytes() + b"\n")
    source.update(_receipt(path, engine=engine, role=source["role"]))

    payload = _assert_blocked(
        case,
        _invoke(case, sources=sources),
        "canonical_parser_collected_identity_mismatch",
    )
    assert payload["parser_invoked"] is False
    persisted = case.authority.read_execution_attempt(case.attempt.attempt_ref.ref_id)
    assert persisted.collected_artifacts == original_identities


@pytest.mark.parametrize("engine", ENGINES)
def test_canonical_local_collection_mcp_binds_sources_before_parse_and_qualification(
    canonical_case, engine
):
    case = canonical_case(engine, stop_at_observed=True)
    assert case.attempt.stage is ExecutionLifecycleStage.OBSERVED
    outcome = _invoke(case, action="collect")
    assert outcome["call_status"] == "ok", json.dumps(outcome, indent=2)
    assert outcome["handler_executed"] is True
    payload = outcome["payload"]
    assert payload["status"] == "ok", payload
    assert payload["collection_origin"] == "local_import"
    identities = _collected_identities(case.sources)
    assert payload["collected_artifacts"] == [item.model_dump(mode="json") for item in identities]
    assert sorted(payload["artifact_refs"], key=lambda item: item["ref_id"]) == [
        item.artifact_ref.model_dump(mode="json") for item in identities
    ]
    attempt_id = case.attempt.attempt_ref.ref_id
    reopened = PersistentTaskAuthority(store=SqliteDurableStateStore(database_path=case.database))
    collected = reopened.read_execution_attempt(attempt_id)
    assert collected.stage is ExecutionLifecycleStage.COLLECTED
    assert collected.collected_artifacts == identities
    case.server.configure_decision_authority_resolver(None)
    case.server.configure_task_authority_resolver(None)
    load_mcp_module('mcp_authority_runtime')._configure_persistent_authority_from_environment()

    parsed = _invoke(case)
    assert parsed["call_status"] == "ok", parsed
    assert parsed["payload"]["status"] == "ok", parsed
    qualified = _invoke(case, action="qualification")
    assert qualified["call_status"] == "ok", qualified
    assert qualified["payload"]["status"] == "ok", qualified
    rebuilt = PersistentTaskAuthority(store=SqliteDurableStateStore(database_path=case.database))
    final = rebuilt.read_execution_attempt(attempt_id)
    assert final.stage is ExecutionLifecycleStage.QUALIFIED
    assert final.collected_artifacts == identities
    assert (
        final.parser_receipt_ref.model_dump(mode="json") == parsed["payload"]["parser_receipt_ref"]
    )
    assert (
        final.qualification_result_ref.model_dump(mode="json")
        == qualified["payload"]["qualification_result_ref"]
    )
    assert [item.stage.value for item in rebuilt.read_execution_attempt_history(attempt_id)] == [
        "prepared",
        "submitted",
        "observed",
        "collected",
        "parsed",
        "qualified",
    ]


@pytest.mark.parametrize("engine", ENGINES)
def test_canonical_local_collection_mcp_rejects_bytes_that_disagree_with_receipt(
    canonical_case, engine
):
    case = canonical_case(engine, stop_at_observed=True)
    source = case.sources[-1] if engine == "ml" else case.sources[0]
    path = Path(source["uri"])
    path.write_bytes(path.read_bytes() + b"\n")

    outcome = _invoke(case, action="collect")
    assert outcome["call_status"] == "ok", json.dumps(outcome, indent=2)
    assert outcome["result_status"] == "blocked"
    payload = outcome["payload"]
    assert payload["status"] == "BLOCK", payload
    assert payload["blockers"]
    rebuilt = PersistentTaskAuthority(store=SqliteDurableStateStore(database_path=case.database))
    current = rebuilt.read_execution_attempt(case.attempt.attempt_ref.ref_id)
    assert current.stage is ExecutionLifecycleStage.BLOCKED
    assert current.collected_artifacts == ()
    assert current.artifact_refs == ()
    assert current.parser_receipt_ref is None


def test_canonical_local_collection_mcp_preview_and_completed_retry_preserve_history(
    canonical_case,
):
    case = canonical_case("gaussian", stop_at_observed=True)
    attempt_id = case.attempt.attempt_ref.ref_id
    history_before = case.authority.read_execution_attempt_history(attempt_id)
    path = Path(case.sources[0]["uri"])
    original_bytes = path.read_bytes()
    path.unlink()

    preview = _invoke(case, action="collect", execute=False)
    assert preview["call_status"] == "ok", json.dumps(preview, indent=2)
    assert preview["payload"]["status"] == "planned", preview
    assert preview["payload"]["source_bytes_read"] is False
    assert case.authority.read_execution_attempt_history(attempt_id) == history_before

    path.write_bytes(original_bytes)
    collected = _invoke(case, action="collect")
    assert collected["call_status"] == "ok", collected
    assert collected["payload"]["status"] == "ok", collected
    assert collected["payload"]["remote_artifact_transfer_executed"] is False
    assert collected["payload"]["source_issuance_authenticated"] is False
    collected_history = case.authority.read_execution_attempt_history(attempt_id)
    retry = _invoke(case, action="collect")
    assert retry["call_status"] == "ok", json.dumps(retry, indent=2)
    assert retry["payload"]["status"] == "ok", retry
    assert retry["payload"]["collected_artifacts"] == collected["payload"]["collected_artifacts"]
    reopened = PersistentTaskAuthority(store=SqliteDurableStateStore(database_path=case.database))
    assert reopened.read_execution_attempt_history(attempt_id) == collected_history


@pytest.mark.parametrize("field", ("collected_artifacts", "artifact_refs"))
def test_canonical_local_collection_mcp_caller_binding_cannot_replace_collection_facts(
    canonical_case, field
):
    case = canonical_case("gaussian", stop_at_observed=True)
    attempt_id = case.attempt.attempt_ref.ref_id
    history_before = case.authority.read_execution_attempt_history(attempt_id)
    if field == "collected_artifacts":
        replacements = [
            item.model_dump(mode="json") for item in _collected_identities(case.sources)
        ]
        replacements[0]["sha256"] = "0" * 64
    else:
        replacements = [{"ref_id": "artifact.caller.forged", "ref_type": "artifact"}]

    outcome = _invoke(case, action="collect", binding=case.binding | {field: replacements})
    assert outcome["call_status"] == "error", outcome
    reopened = PersistentTaskAuthority(store=SqliteDurableStateStore(database_path=case.database))
    assert reopened.read_execution_attempt_history(attempt_id) == history_before
    assert reopened.read_execution_attempt(attempt_id).collected_artifacts == ()
