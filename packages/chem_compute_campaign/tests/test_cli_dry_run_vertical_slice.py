from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from chem_compute_campaign.cli_dry_run import _gate_result_payload
from chem_compute_core.authorization import (
    AuthorizationTicketIssueRequest,
    SideEffectLevel,
    issue_authorization_ticket_from_decision,
)
from chem_compute_core.contracts import (
    ComputeAuthorization,
    GateResult,
    GateStatus,
    Quantity,
    QuantityKind,
)
from chem_compute_ops.task_center import (
    LocalExecutionReadinessPackageModel,
    TaskCenterAdmissionState,
)

from chem_compute_campaign import (
    build_campaign_dry_run_cli_payload,
    build_campaign_dry_run_cli_payload_from_spec,
)
from chem_compute_vasp import (
    VaspInputPreviewRequest,
    build_vasp_preview_materialized_input_bundle,
    compile_vasp_input_preview,
    evaluate_vasp_input_materialization_readiness,
    preview_vasp_input_materialization_authorization,
)


def _workflow_node(
    node_id: str,
    ref_id: str,
    ref_type: str,
    depends_on: list[str],
) -> dict[str, object]:
    return {
        "node_id": node_id,
        "ref": {"id": ref_id, "type": ref_type},
        "depends_on": depends_on,
    }


def _ref(ref_id: str, ref_type: str) -> dict[str, str]:
    return {"id": ref_id, "type": ref_type}


def _crossref_provider() -> dict[str, object]:
    return {
        "provider_id": "provider.crossref",
        "name": "Crossref",
        "kind": "literature_metadata",
        "base_url": "https://api.crossref.org",
        "capabilities": [
            {
                "capability_id": "crossref.works.search",
                "kind": "literature_search",
                "description": "Preview Crossref works metadata search requests.",
                "input_contract_ref": None,
                "output_contract_ref": None,
                "dry_run_supported": True,
            },
            {
                "capability_id": "crossref.works.citation-metadata",
                "kind": "citation_metadata",
                "description": "Preview Crossref citation metadata retrieval requests.",
                "input_contract_ref": None,
                "output_contract_ref": None,
                "dry_run_supported": True,
            },
        ],
        "auth_scheme": "optional_api_key",
        "secret_refs": [
            {
                "secret_id": "secret.crossref.mailto",
                "env_var": "CHEM_COMPUTE_CROSSREF_MAILTO",
                "scope": "local_dev",
                "description": "Optional contact email reference for Crossref polite pool requests.",
                "secret_manager_ref": None,
            }
        ],
        "license_note": "Crossref metadata and API terms must be checked before production ingestion.",
        "rate_limit_note": "Use Crossref polite pool guidance when live requests are enabled.",
        "terms_url": "https://www.crossref.org/documentation/retrieve-metadata/rest-api/",
        "docs_url": "https://www.crossref.org/documentation/retrieve-metadata/rest-api/",
        "selected_option": "official REST API dry-run adapter",
        "selection_reason": (
            "Crossref official REST API is the canonical metadata source; a small dry-run "
            "adapter avoids adding a dependency before live network ingestion exists."
        ),
        "legacy_source_refs": [],
        "oss_alternative_refs": [],
        "metadata": {"mode": "dry_run_only", "live_network_enabled": False},
    }


def _crossref_records() -> list[dict[str, object]]:
    return [
        {
            "record_id": "crossref:10.1038/s41929-023-01008-0",
            "doi": "10.1038/s41929-023-01008-0",
            "title": "Electrochemical CO2 reduction with single-atom catalysts",
            "container_title": "Nature Catalysis",
            "published_year": 2023,
            "author_count": 2,
            "authors": ["Jane Q. Researcher", "Alex T. Chemist"],
            "source_type": "journal-article",
            "primary_evidence_candidate": True,
            "quality_notes": [],
        },
        {
            "record_id": "crossref:10.1021/example-editorial",
            "doi": "10.1021/example-editorial",
            "title": "Editorial: Perspectives on CO2 electrocatalysis",
            "container_title": "ACS Energy Letters",
            "published_year": 2022,
            "author_count": 1,
            "authors": ["Taylor Editor"],
            "source_type": "editorial",
            "primary_evidence_candidate": False,
            "quality_notes": [
                "Source type editorial is background-only and not primary claim evidence."
            ],
        },
    ]


def _crossref_quality_notes() -> list[str]:
    return [
        "Normalized 2 Crossref fixture records without a live provider call.",
        "1 fixture record is marked background-only because its source type is editorial.",
    ]


def _runner_authorization_ticket():
    return issue_authorization_ticket_from_decision(
        AuthorizationTicketIssueRequest(
            authorization_ticket_id="auth.ticket.cli.campaign-dry-run",
            approval_decision_ref="approval.decision.cli.campaign-dry-run",
            side_effect_level=SideEffectLevel.P4,
            allowed_actions=["noop_runner_admission"],
            runner_profile_refs=["local.noop"],
            allowed_commands=[
                "dry-run: render VASP input skeleton for profile vasp.dry_run.skeleton.v1",
                "required-input: POSCAR",
                "required-input: INCAR",
                "required-input: KPOINTS",
                "no-real-compute: VASP execution is delegated to an authorized RunnerPort",
            ],
            resource_limits={
                "plugins": ["vasp.default"],
                "max_walltime_minutes": 5,
                "max_nodes": 0,
                "max_cpus": 0,
                "max_gpus": 0,
                "max_storage_gb": 0,
            },
            target_environment="local",
            stop_conditions=[
                "any external command requested",
                "any network provider call requested",
                "any persistent store write requested",
            ],
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        )
    )


def _knowledge_node(
    node_id: str,
    node_type: str,
    ref_id: str,
    ref_type: str,
    metadata: dict[str, str] | None = None,
) -> dict[str, object]:
    return {
        "node_id": node_id,
        "node_type": node_type,
        "ref": _ref(ref_id, ref_type),
        "metadata": metadata or {},
    }


def _knowledge_edge(
    source_node_id: str,
    target_node_id: str,
    edge_type: str,
    evidence_ref: dict[str, str] | None = None,
    metadata: dict[str, str] | None = None,
) -> dict[str, object]:
    return {
        "source_node_id": source_node_id,
        "target_node_id": target_node_id,
        "edge_type": edge_type,
        "evidence_ref": evidence_ref,
        "metadata": metadata or {},
    }


def _task_center_readiness(campaign_id: str) -> LocalExecutionReadinessPackageModel:
    return LocalExecutionReadinessPackageModel(
        readiness_package_id="local.execution_readiness.taskcenter.admission.adsorption.001",
        admission_state=TaskCenterAdmissionState.ADMITTED,
        research_decision_package_ref="research-decision.rq.mission.adsorption.co2.ni111",
        campaign_ref=campaign_id,
        task_graph_ref="task-graph.research-decision.rq.mission.adsorption.co2.ni111",
        task_graph_contract_version="chem_compute_campaign.research_decision_task_graph.v2",
        source_package_sha256="a" * 64,
        task_graph_sha256="b" * 64,
        task_node_refs=["domain_task_plan"],
        task_center_admission_ref="taskcenter.admission.adsorption.001",
        task_center_state_ref="taskcenter.state.taskcenter.admission.adsorption.001",
        state_explanation_ref="state.explanation.taskcenter.admission.adsorption.001",
        state_explanation_current_state="ready_to_dispatch",
        node_readiness={"domain_task_plan": "admitted"},
        next_actions=["await_taskcenter_persistence_slice"],
        authorization_ticket_refs=["authorization.ticket.vasp-preview.001"],
        artifact_expectation_refs=[
            "artifact.expectation.research-decision.rq.mission.adsorption.co2.ni111"
        ],
        provenance_expectation_refs=[
            "provenance.expectation.research-decision.rq.mission.adsorption.co2.ni111"
        ],
        evidence_expectation_refs=[
            "evidence.expectation.research-decision.rq.mission.adsorption.co2.ni111"
        ],
        requested_side_effect_level="P0",
        qualification_ceiling="engineering_validation_only",
        operator="assistant.fixture",
    )


def _vasp_input_preview():
    fixture_path = (
        Path(__file__).resolve().parents[3]
        / "fixtures"
        / "vasp"
        / "adsorption_minimal_request.json"
    )
    payload = json.loads(fixture_path.read_text(encoding="utf-8"))
    request = VaspInputPreviewRequest.model_validate(payload)
    return compile_vasp_input_preview(request)


def _vasp_materialization_authorization() -> ComputeAuthorization:
    return ComputeAuthorization(
        authorization_id="auth.vasp.materialization.preview",
        operator="assistant",
        purpose="Preview VASP input materialization authorization boundary.",
        allowed_plugins=["vasp.default"],
        allowed_runner_profiles=["local.noop"],
        allowed_commands=["vasp.input.materialize"],
        max_walltime_minutes=5,
        expires_at=datetime.now(UTC) + timedelta(days=1),
        stop_conditions=["stop before filesystem materialization"],
    )


def _vasp_materialization_authorization_preview(tmp_path: Path):
    preview = _vasp_input_preview()
    bundle = build_vasp_preview_materialized_input_bundle(
        preview,
        tmp_path / "vasp_input_preview_bundle",
    )
    readiness = evaluate_vasp_input_materialization_readiness(bundle)
    authorization = _vasp_materialization_authorization()
    return preview_vasp_input_materialization_authorization(
        readiness,
        authorization,
    )


def _knowledge_projection_nodes(
    hypothesis_id: str,
    evidence_id: str,
    claim_id: str,
) -> list[dict[str, object]]:
    return [
        _knowledge_node(f"hypothesis:{hypothesis_id}", "hypothesis", hypothesis_id, "hypothesis"),
        _knowledge_node(
            f"evidence:{evidence_id}",
            "evidence_record",
            evidence_id,
            "evidence_record",
            {"level": "dry_run", "claim_eligibility": "engineering_validation"},
        ),
        _knowledge_node(
            f"claim:{claim_id}",
            "claim",
            claim_id,
            "claim",
            {"state": "draft"},
        ),
        _knowledge_node(
            "policy:chem_compute.default_claim_release_policy",
            "claim_release_policy",
            "chem_compute.default_claim_release_policy",
            "claim_release_policy",
            {"version": "0.1"},
        ),
        _knowledge_node(
            f"gate:knowledge.claim_support.{claim_id}",
            "gate_result",
            f"knowledge.claim_support.{claim_id}",
            "gate_result",
            {"status": "pass"},
        ),
    ]


def _knowledge_projection_edges(
    hypothesis_id: str,
    evidence_id: str,
    claim_id: str,
) -> list[dict[str, object]]:
    evidence_ref = _ref(evidence_id, "evidence_record")
    return [
        _knowledge_edge(
            f"hypothesis:{hypothesis_id}",
            f"evidence:{evidence_id}",
            "has_evidence",
            evidence_ref,
        ),
        _knowledge_edge(
            f"evidence:{evidence_id}",
            f"claim:{claim_id}",
            "supports_draft_claim",
            evidence_ref,
        ),
        _knowledge_edge(
            f"claim:{claim_id}",
            "policy:chem_compute.default_claim_release_policy",
            "governed_by",
        ),
        _knowledge_edge(
            "policy:chem_compute.default_claim_release_policy",
            f"gate:knowledge.claim_support.{claim_id}",
            "evaluates_claim_support",
        ),
    ]


def _claim_support_gate(claim_id: str, evidence_id: str) -> dict[str, object]:
    return _empty_metrics_gate(
        gate_id=f"knowledge.claim_support.{claim_id}",
        status="pass",
        severity="info",
        message="Knowledge dry-run claim evidence projection passed.",
        evidence_refs=[evidence_id],
    )


def _run_observation(
    run_id: str, status: str, message: str, observed_at: object
) -> dict[str, object]:
    return {
        "run_id": run_id,
        "status": status,
        "observed_at": observed_at,
        "message": message,
    }


def _artifact_receipt(
    artifact_id: str,
    uri: str,
    sha256: str,
    byte_size: int,
    producing_run_id: str,
) -> dict[str, object]:
    return {
        "artifact_id": artifact_id,
        "uri": uri,
        "sha256": sha256,
        "byte_size": byte_size,
        "media_type": "text/plain",
        "role": "log",
        "producing_run_id": producing_run_id,
    }


def _provenance_event(
    event_id: str,
    kind: str,
    run_id: str,
    task_id: str,
    authorization_id: str,
    occurred_at: object,
    *,
    authorization_receipt_ref: str,
    artifact_refs: list[dict[str, str]] | None = None,
    gate_refs: list[dict[str, str]] | None = None,
) -> dict[str, object]:
    return {
        "event_id": event_id,
        "kind": kind,
        "occurred_at": occurred_at,
        "task_ref": _ref(task_id, "calculation_task"),
        "run_ref": _ref(run_id, "run"),
        "authorization_ref": _ref(authorization_id, "compute_authorization"),
        "artifact_refs": artifact_refs or [],
        "gate_refs": gate_refs or [],
        "parent_event_refs": [],
        "metadata": {
            "runner_profile": "local.noop",
            "external_compute": False,
            "no_op": True,
            "authorization_receipt_ref": authorization_receipt_ref,
        },
    }


def _assert_run_provenance_events(
    payload: dict[str, object],
    run_id: str,
    task_id: str,
    authorization_id: str,
) -> None:
    provenance_events = payload["run"]["provenance_events"]
    authorization_receipt_ref = payload["run"]["authorization_receipt_ref"]["id"]
    assert provenance_events == [
        _provenance_event(
            f"prov.{run_id}.authorized",
            "run_authorized",
            run_id,
            task_id,
            authorization_id,
            provenance_events[0]["occurred_at"],
            authorization_receipt_ref=authorization_receipt_ref,
            gate_refs=[
                _ref("core.noop_runner.compute_authorization", "gate_result"),
                _ref("core.noop_runner.resource_budget", "gate_result"),
            ],
        ),
        _provenance_event(
            f"prov.{run_id}.submitted",
            "run_submitted",
            run_id,
            task_id,
            authorization_id,
            provenance_events[1]["occurred_at"],
            authorization_receipt_ref=authorization_receipt_ref,
        ),
        _provenance_event(
            f"prov.{run_id}.observed",
            "run_observed",
            run_id,
            task_id,
            authorization_id,
            provenance_events[2]["occurred_at"],
            authorization_receipt_ref=authorization_receipt_ref,
        ),
        _provenance_event(
            f"prov.{run_id}.completed",
            "run_completed",
            run_id,
            task_id,
            authorization_id,
            provenance_events[3]["occurred_at"],
            authorization_receipt_ref=authorization_receipt_ref,
        ),
        _provenance_event(
            f"prov.{run_id}.artifact_registered",
            "artifact_registered",
            run_id,
            task_id,
            authorization_id,
            provenance_events[4]["occurred_at"],
            authorization_receipt_ref=authorization_receipt_ref,
            artifact_refs=[_ref(f"artifact.{run_id}.noop_log", "artifact")],
        ),
    ]
    assert all(isinstance(event["occurred_at"], str) for event in provenance_events)


def _registry_entry(
    run_id: str,
    authorization_id: str,
    task_id: str,
    started: object,
    finished: object,
    authorization_receipt_ref: str,
    markdown_row: str,
) -> dict[str, object]:
    artifact_id = f"artifact.{run_id}.noop_log"
    command_job = (
        "dry-run: render VASP input skeleton for profile vasp.dry_run.skeleton.v1; "
        "required-input: POSCAR; required-input: INCAR; required-input: KPOINTS; "
        "no-real-compute: VASP execution is delegated to an authorized RunnerPort"
    )
    notes = "No external compute; local no-op runner receipt only."
    return {
        "run_id": run_id,
        "authorization_id": authorization_id,
        "task_id": task_id,
        "operator": "chem-compute-cli",
        "runner_profile": "local.noop",
        "command_job": command_job,
        "started": started,
        "finished": finished,
        "status": "succeeded",
        "artifact_ids": [artifact_id],
        "authorization_receipt_ref": authorization_receipt_ref,
        "notes": notes,
        "markdown_row": markdown_row,
    }


def _assert_run_registry_entry(
    payload: dict[str, object],
    run_id: str,
    task_id: str,
    authorization_id: str,
) -> None:
    registry_entry = payload["run"]["registry_entry"]
    markdown_row = registry_entry["markdown_row"]
    assert isinstance(markdown_row, str)
    assert run_id in markdown_row
    assert authorization_id in markdown_row
    assert task_id in markdown_row
    assert f"artifact.{run_id}.noop_log" in markdown_row
    assert "succeeded" in markdown_row
    assert registry_entry == _registry_entry(
        run_id,
        authorization_id,
        task_id,
        registry_entry["started"],
        registry_entry["finished"],
        registry_entry["authorization_receipt_ref"],
        markdown_row,
    )
    assert isinstance(registry_entry["started"], str)
    assert isinstance(registry_entry["finished"], str)


def _claim_release_policy() -> dict[str, object]:
    return {
        "policy_id": "chem_compute.default_claim_release_policy",
        "version": "0.1",
        "minimum_eligibility_by_state": {
            "draft": "background_only",
            "internal_review": "internal_review",
            "accepted": "accepted_claim",
            "external_release": "external_release",
            "rejected": "background_only",
            "superseded": "background_only",
            "needs_more_evidence": "background_only",
        },
        "background_only_levels": ["literature_background"],
        "engineering_only_levels": ["dry_run", "fixture", "parser_replay", "remote_receipt"],
    }


def _empty_metrics_gate(
    *,
    gate_id: str,
    status: str,
    severity: str,
    message: str,
    evidence_refs: list[str],
) -> dict[str, object]:
    return {
        "gate_id": gate_id,
        "status": status,
        "severity": severity,
        "message": message,
        "evidence_refs": evidence_refs,
        "blockers": [],
        "recommendations": [],
        "metrics": {},
    }


def test_gate_result_payload_serializes_quantity_metrics() -> None:
    gate = GateResult(
        gate_id="campaign.fake.metric_gate",
        status=GateStatus.PASS,
        message="Metric gate passed.",
        metrics={
            "energy_delta": Quantity(
                kind=QuantityKind.ENERGY,
                value=-1.25,
                unit="eV",
                uncertainty=0.05,
            )
        },
    )

    assert _gate_result_payload(gate)["metrics"] == {
        "energy_delta": {
            "kind": "energy",
            "value": -1.25,
            "unit": "eV",
            "uncertainty": 0.05,
        }
    }


def test_campaign_cli_payload_wires_lit_run_evidence_claim_and_projection(tmp_path) -> None:
    payload = build_campaign_dry_run_cli_payload(
        campaign_id="campaign.helper.alpha",
        hypothesis_id="hypothesis.helper.alpha",
        hypothesis_text="Candidate alpha may improve a dry-run objective.",
        claim_text="Candidate alpha dry-run command wiring is inspectable.",
        literature_query="dry run oxide catalysis",
        task_id="task.helper.vasp.alpha",
        workdir=tmp_path,
    )

    assert payload["schema_version"] == "chem_compute.cli.campaign_dry_run.v1"
    assert payload["literature"]["provider_id"] == "provider.crossref"
    assert payload["literature"]["provider"] == _crossref_provider()
    assert "secret_value" not in payload["literature"]["provider"]["secret_refs"][0]
    assert payload["literature"]["records"] == _crossref_records()
    assert payload["literature"]["record_count"] == 2
    assert payload["literature"]["record_summary"] == {
        "record_count": 2,
        "primary_evidence_candidate_count": 1,
        "background_only_record_count": 1,
    }
    assert payload["literature"]["quality_notes"] == _crossref_quality_notes()
    assert payload["engine"] == {
        "engine_id": "vasp.default",
        "family": "vasp",
        "method_profile_id": "vasp.dry_run.skeleton.v1",
    }
    assert payload["task"]["method_profile_id"] == "vasp.dry_run.skeleton.v1"
    assert payload["input_bundle"] == {
        "task_id": "task.helper.vasp.alpha",
        "workdir": str(tmp_path),
        "command_preview": [
            "dry-run: render VASP input skeleton for profile vasp.dry_run.skeleton.v1",
            "required-input: POSCAR",
            "required-input: INCAR",
            "required-input: KPOINTS",
            "no-real-compute: VASP execution is delegated to an authorized RunnerPort",
        ],
        "file_manifest": [
            {
                "relative_path": "POSCAR",
                "role": "structure_input",
                "description": (
                    "VASP structure input placeholder; no coordinates are rendered in this fixture."
                ),
                "write_mode": "dry_run_preview",
                "would_write": False,
                "evidence_level": "dry_run",
                "limitations": [
                    "Preview metadata only; no final VASP input approval or filesystem write is performed."
                ],
            },
            {
                "relative_path": "INCAR",
                "role": "parameter_input",
                "description": "VASP parameter input placeholder; no INCAR tags are rendered.",
                "write_mode": "dry_run_preview",
                "would_write": False,
                "evidence_level": "dry_run",
                "limitations": [
                    "Preview metadata only; no final VASP input approval or filesystem write is performed."
                ],
            },
            {
                "relative_path": "KPOINTS",
                "role": "kpoint_input",
                "description": "VASP k-point input placeholder; no mesh or path is rendered.",
                "write_mode": "dry_run_preview",
                "would_write": False,
                "evidence_level": "dry_run",
                "limitations": [
                    "Preview metadata only; no final VASP input approval or filesystem write is performed."
                ],
            },
            {
                "relative_path": "POTCAR",
                "role": "pseudopotential_input",
                "description": "VASP pseudopotential input placeholder; no POTCAR is selected.",
                "write_mode": "selection_required",
                "would_write": False,
                "evidence_level": "dry_run",
                "limitations": [
                    "POTCAR is listed as a required VASP input role, but no pseudopotential "
                    "is selected or rendered in this dry-run fixture."
                ],
            },
        ],
        "artifact_count": 0,
    }

    assert payload["validation_gate"] == _empty_metrics_gate(
        gate_id="vasp.default.validate",
        status="pass",
        severity="info",
        message="VASP dry-run plugin skeleton validation passed.",
        evidence_refs=["vasp.dry_run.skeleton.v1"],
    )
    assert payload["runner_gates"] == {
        "authorization": _empty_metrics_gate(
            gate_id="core.noop_runner.compute_authorization",
            status="pass",
            severity="info",
            message="No-op runner authorization passed.",
            evidence_refs=["auth.ticket.cli.campaign.helper.alpha.dry_run"],
        ),
        "resource_budget": _empty_metrics_gate(
            gate_id="core.noop_runner.resource_budget",
            status="pass",
            severity="info",
            message="No-op runner resource budget passed with zero external resource request.",
            evidence_refs=["auth.ticket.cli.campaign.helper.alpha.dry_run"],
        ),
    }
    assert payload["runner_admission"]["admission_id"] == (
        "runner.admission_preview.task.helper.vasp.alpha.local.noop"
    )
    assert payload["runner_admission"]["admission_state"] == (
        "admitted_for_noop_receipt_only"
    )
    assert payload["runner_admission"]["dispatch_permitted"] is False
    assert payload["runner_admission"]["external_compute"] is False
    assert payload["runner_admission"]["runner_submit_performed"] is False
    assert payload["runner_admission"]["authorization_gate"]["status"] == "pass"
    assert payload["runner_admission"]["authorization_receipt_ref"] == payload["run"][
        "authorization_receipt_ref"
    ]
    assert payload["runner_admission"]["resource_budget_gate"]["status"] == "pass"
    assert payload["workflow"]["nodes"] == [
        _workflow_node("hypothesis_refine", "hypothesis.helper.alpha", "hypothesis", []),
        _workflow_node(
            "render_engine_inputs",
            "task.helper.vasp.alpha",
            "calculation_task",
            ["hypothesis_refine"],
        ),
        _workflow_node(
            "compute_run",
            "task.helper.vasp.alpha",
            "calculation_task",
            ["render_engine_inputs"],
        ),
        _workflow_node("update_knowledge", "campaign.helper.alpha", "campaign", ["compute_run"]),
        _workflow_node(
            "claim_review",
            "claim.campaign.helper.alpha.hypothesis.helper.alpha.draft",
            "claim",
            ["update_knowledge"],
        ),
    ]
    assert payload["run"]["status"] == "succeeded"
    assert payload["run"]["observations"]["submitted"] == _run_observation(
        "run.noop.task.helper.vasp.alpha.local.noop",
        "submitted",
        "No-op run submitted to local in-memory runner.",
        payload["run"]["observations"]["submitted"]["observed_at"],
    )
    assert isinstance(payload["run"]["observations"]["submitted"]["observed_at"], str)
    assert payload["run"]["observations"]["completed"] == _run_observation(
        "run.noop.task.helper.vasp.alpha.local.noop",
        "succeeded",
        "No-op run completed without external execution.",
        payload["run"]["observations"]["completed"]["observed_at"],
    )
    assert isinstance(payload["run"]["observations"]["completed"]["observed_at"], str)
    assert payload["run"]["artifact_receipts"] == [
        _artifact_receipt(
            "artifact.run.noop.task.helper.vasp.alpha.local.noop.noop_log",
            "memory://run.noop.task.helper.vasp.alpha.local.noop/noop-log",
            payload["run"]["artifact_receipts"][0]["sha256"],
            payload["run"]["artifact_receipts"][0]["byte_size"],
            "run.noop.task.helper.vasp.alpha.local.noop",
        )
    ]
    assert len(payload["run"]["artifact_receipts"][0]["sha256"]) == 64
    assert payload["run"]["artifact_receipts"][0]["byte_size"] > 0
    _assert_run_provenance_events(
        payload,
        "run.noop.task.helper.vasp.alpha.local.noop",
        "task.helper.vasp.alpha",
        "auth.ticket.cli.campaign.helper.alpha.dry_run",
    )
    _assert_run_registry_entry(
        payload,
        "run.noop.task.helper.vasp.alpha.local.noop",
        "task.helper.vasp.alpha",
        "auth.ticket.cli.campaign.helper.alpha.dry_run",
    )
    assert payload["evidence"]["level"] == "dry_run"
    assert payload["evidence"]["summary"] == (
        "Campaign campaign.helper.alpha dry-run orchestrated task task.helper.vasp.alpha "
        "through engine vasp.default and the local no-op runner."
    )
    assert payload["evidence"]["extraction_method"] == (
        "chem_compute_campaign.dry_run_orchestration.v1"
    )
    assert payload["evidence"]["confidence"] == "engineering_validation_only"
    assert payload["evidence"]["metadata"] == {
        "campaign_id": "campaign.helper.alpha",
        "hypothesis_id": "hypothesis.helper.alpha",
        "hypothesis_text": "Candidate alpha may improve a dry-run objective.",
        "task_id": "task.helper.vasp.alpha",
        "engine_id": "vasp.default",
        "run_id": "run.noop.task.helper.vasp.alpha.local.noop",
        "parser_replay": {
            "parser_id": "vasp.oszicar.fixture_replay.v1",
            "artifact_id": "artifact.fixture.oszicar.minimal",
            "convergence_summary": {
                "ionic_steps_completed": 2,
                "latest_ionic_step": 2,
                "latest_electronic_iterations": 1,
                "latest_solver": "DAV",
                "electronic_converged": True,
                "ionic_converged": False,
                "latest_delta_energy_ev": -1.0,
            },
        },
    }
    assert payload["evidence"]["artifact_refs"] == [
        _ref("artifact.run.noop.task.helper.vasp.alpha.local.noop.noop_log", "artifact")
    ]
    assert payload["evidence"]["artifact_roles"] == ["log"]
    assert payload["evidence"]["gate_refs"] == [
        _ref("vasp.default.validate", "gate_result"),
        _ref("core.noop_runner.compute_authorization", "gate_result"),
        _ref("core.noop_runner.resource_budget", "gate_result"),
        _ref("vasp.oszicar.fixture_replay.parser_quality", "gate_result"),
    ]
    assert payload["evidence"]["gate_statuses"] == ["pass", "pass", "pass", "pass"]
    assert payload["evidence"]["provenance_event_refs"] == [
        _ref("prov.run.noop.task.helper.vasp.alpha.local.noop.authorized", "provenance_event"),
        _ref("prov.run.noop.task.helper.vasp.alpha.local.noop.submitted", "provenance_event"),
        _ref("prov.run.noop.task.helper.vasp.alpha.local.noop.observed", "provenance_event"),
        _ref("prov.run.noop.task.helper.vasp.alpha.local.noop.completed", "provenance_event"),
        _ref(
            "prov.run.noop.task.helper.vasp.alpha.local.noop.artifact_registered",
            "provenance_event",
        ),
        _ref("prov.parser_replay.artifact.fixture.oszicar.minimal", "provenance_event"),
    ]
    assert payload["claim"]["state"] == "draft"
    assert payload["claim"]["version"] == "0.1"
    assert payload["claim"]["evidence_refs"] == [
        _ref("evidence.campaign.helper.alpha.task.helper.vasp.alpha.dry_run", "evidence_record")
    ]
    assert payload["claim"]["release_policy_ref"] == _ref(
        "chem_compute.default_claim_release_policy", "claim_release_policy"
    )
    assert payload["claim"]["limitations"] == [
        "Draft claim is bound only to dry-run engineering evidence.",
        "Claim is not eligible for accepted or external release without stronger evidence and review gates.",
    ]
    assert "release_policy_id" not in payload["claim"]
    assert payload["claim"]["release_policy"] == _claim_release_policy()
    assert payload["knowledge_projection"]["claim_support_gate"] == _claim_support_gate(
        "claim.campaign.helper.alpha.hypothesis.helper.alpha.draft",
        "evidence.campaign.helper.alpha.task.helper.vasp.alpha.dry_run",
    )
    assert payload["knowledge_projection"]["nodes"] == _knowledge_projection_nodes(
        "hypothesis.helper.alpha",
        "evidence.campaign.helper.alpha.task.helper.vasp.alpha.dry_run",
        "claim.campaign.helper.alpha.hypothesis.helper.alpha.draft",
    )
    assert payload["knowledge_projection"]["edges"] == _knowledge_projection_edges(
        "hypothesis.helper.alpha",
        "evidence.campaign.helper.alpha.task.helper.vasp.alpha.dry_run",
        "claim.campaign.helper.alpha.hypothesis.helper.alpha.draft",
    )
    assert payload["local_evidence_package"] == {
        "packet_id": "packet.campaign.helper.alpha.task.helper.vasp.alpha.local_execution",
        "evidence_ref": {
            "id": "packet.campaign.helper.alpha.task.helper.vasp.alpha.local_execution.evidence",
            "type": "evidence_record",
        },
        "artifact_refs": [
            _ref("artifact.run.noop.task.helper.vasp.alpha.local.noop.noop_log", "artifact")
        ],
        "provenance_event_refs": [
            _ref("prov.run.noop.task.helper.vasp.alpha.local.noop.authorized", "provenance_event"),
            _ref("prov.run.noop.task.helper.vasp.alpha.local.noop.submitted", "provenance_event"),
            _ref("prov.run.noop.task.helper.vasp.alpha.local.noop.observed", "provenance_event"),
            _ref("prov.run.noop.task.helper.vasp.alpha.local.noop.completed", "provenance_event"),
            _ref(
                "prov.run.noop.task.helper.vasp.alpha.local.noop.artifact_registered",
                "provenance_event",
            ),
        ],
            "context_refs": [
                _ref("runner.admission_preview.task.helper.vasp.alpha.local.noop", "runner_admission"),
                payload["run"]["authorization_receipt_ref"],
                _ref("prov.parser_replay.artifact.fixture.oszicar.minimal", "provenance_event"),
            ],
        "boundary_flags": {
            "external_compute": False,
            "persistent_writes": False,
            "runner_submit_performed": False,
            "dispatch_permitted": False,
            "claim_release": "draft_only",
            "evidence_level": "dry_run",
            "claim_eligibility": "engineering_validation",
        },
        "limitations": [
            "not accepted scientific-result evidence",
            "No real compute, object-store write, database write, or claim release was executed.",
        ],
    }
    assert payload["safety"]["external_compute"] is False
    assert payload["safety"]["network_provider_call"] is False
    assert payload["safety"]["persistent_writes"] is False
    assert payload["safety"]["claim_release"] == "draft_only"
    assert list(tmp_path.iterdir()) == []


def test_campaign_cli_payload_can_use_runner_authorization_ticket(tmp_path) -> None:
    payload = build_campaign_dry_run_cli_payload(
        campaign_id="campaign.ticket.cli",
        hypothesis_id="hypothesis.ticket.cli",
        hypothesis_text="Issued ticket should drive CLI dry-run admission.",
        claim_text="Ticket-backed CLI dry-run admission is inspectable.",
        literature_query="dry run oxide catalysis",
        task_id="task.ticket.cli.vasp",
        runner_authorization_ticket=_runner_authorization_ticket(),
        runner_authorization_operator="chem-compute-cli",
        runner_authorization_purpose="Emit a CLI campaign dry-run receipt from an issued ticket.",
        workdir=tmp_path,
    )

    assert payload["run"]["registry_entry"]["authorization_id"] == (
        "auth.ticket.cli.campaign-dry-run"
    )
    assert payload["runner_admission"]["authorization_id"] == (
        "auth.ticket.cli.campaign-dry-run"
    )
    assert payload["run"]["status"] == "succeeded"
    assert list(tmp_path.iterdir()) == []


def test_campaign_cli_payload_serializes_supplied_task_center_readiness(tmp_path) -> None:
    readiness = _task_center_readiness("campaign.helper.readiness")

    payload = build_campaign_dry_run_cli_payload(
        campaign_id="campaign.helper.readiness",
        hypothesis_id="hypothesis.helper.readiness",
        hypothesis_text="TaskCenter readiness should be inspectable in CLI dry-run output.",
        claim_text="Readiness metadata is bound to engineering evidence.",
        literature_query="dry run oxide catalysis",
        task_id="task.helper.vasp.readiness",
        workdir=tmp_path,
        task_center_readiness=readiness,
    )

    assert payload["task_center_readiness"]["readiness_package_id"] == (
        "local.execution_readiness.taskcenter.admission.adsorption.001"
    )
    assert payload["task_center_readiness"]["admission_state"] == "admitted"
    assert payload["task_center_readiness"]["dispatch_approval_state"] == (
        "not_dispatch_approved"
    )
    assert payload["task_center_readiness"]["research_decision_package_ref"] == (
        "research-decision.rq.mission.adsorption.co2.ni111"
    )
    assert payload["task_center_readiness"]["task_graph_ref"] == (
        "task-graph.research-decision.rq.mission.adsorption.co2.ni111"
    )
    assert payload["task_center_readiness"]["node_readiness"] == {
        "domain_task_plan": "admitted"
    }
    assert payload["task_center_readiness"]["next_actions"] == [
        "await_taskcenter_persistence_slice"
    ]
    assert payload["evidence"]["metadata"]["task_center_readiness"] == {
        key: payload["task_center_readiness"][key]
        for key in (
            "readiness_package_id",
            "closure_level",
            "admission_state",
            "dispatch_approval_state",
            "research_decision_package_ref",
            "campaign_ref",
            "task_graph_ref",
            "task_graph_contract_version",
            "source_package_sha256",
            "task_graph_sha256",
            "task_center_admission_ref",
            "task_center_state_ref",
            "state_explanation_ref",
            "state_explanation_current_state",
            "node_readiness",
            "blockers",
            "warnings",
            "next_actions",
            "authorization_ticket_refs",
            "artifact_expectation_refs",
            "provenance_expectation_refs",
            "evidence_expectation_refs",
            "requested_side_effect_level",
            "qualification_ceiling",
            "operator",
        )
    }
    assert "run_handle" not in payload["task_center_readiness"]
    assert payload["safety"]["external_compute"] is False
    assert list(tmp_path.iterdir()) == []


def test_campaign_cli_payload_serializes_supplied_vasp_input_preview(tmp_path) -> None:
    preview = _vasp_input_preview()

    payload = build_campaign_dry_run_cli_payload(
        campaign_id="campaign.helper.vasp.preview",
        hypothesis_id="hypothesis.helper.vasp.preview",
        hypothesis_text="VASP input preview should be inspectable in CLI dry-run output.",
        claim_text="VASP input preview metadata is bound to engineering evidence.",
        literature_query="dry run oxide catalysis",
        task_id="task.helper.vasp.preview",
        workdir=tmp_path,
        vasp_input_preview=preview,
    )

    assert payload["vasp_input_preview"]["preview_receipt_id"] == (
        "vasp-input-preview.adsorption.fixture.receipt"
    )
    assert payload["vasp_input_preview"]["request_id"] == (
        "vasp-input-preview.adsorption.fixture"
    )
    assert payload["vasp_input_preview"]["task_family"] == "adsorption"
    assert payload["vasp_input_preview"]["task_graph_ref"] == (
        "task-graph.adsorption.fixture"
    )
    assert payload["vasp_input_preview"]["input_role_previews"][0]["relative_path"] == (
        "INCAR"
    )
    assert payload["vasp_input_preview"]["input_role_previews"][0]["would_write"] is False
    assert payload["vasp_input_preview"]["writes_files"] is False
    assert payload["vasp_input_preview"]["creates_run_directory"] is False
    assert payload["vasp_input_preview"]["final_input_approved"] is False
    assert payload["vasp_input_preview"]["rejected_remote_execution"] is True
    assert payload["input_bundle"]["task_id"] == "task.helper.vasp.preview"
    assert payload["vasp_input_bundle_preview"]["task_id"] == (
        "vasp-input-preview.adsorption.fixture"
    )
    assert payload["vasp_input_bundle_preview"]["workdir"] == str(
        tmp_path / "vasp_input_preview_bundle"
    )
    assert payload["vasp_input_bundle_preview"]["artifact_count"] == 0
    assert payload["vasp_input_bundle_preview"]["file_manifest"][0][
        "relative_path"
    ] == "INCAR"
    assert payload["vasp_input_bundle_preview"]["file_manifest"][0][
        "would_write"
    ] is False
    assert payload["vasp_input_bundle_preview"]["file_manifest"][3][
        "write_mode"
    ] == "selection_required"
    assert payload["vasp_input_bundle_preview"]["boundary_flags"] == {
        "writes_files": False,
        "creates_run_directory": False,
        "filesystem_materialized": False,
        "final_input_status": "not_approved",
        "potcar_content_rendered": False,
        "runner_dispatch_permitted": False,
    }
    assert "preview_text" not in payload["vasp_input_bundle_preview"]
    assert "run_directory" not in payload["vasp_input_bundle_preview"]
    assert "final_input_approved" not in payload["vasp_input_bundle_preview"]
    assert payload["evidence"]["metadata"]["vasp_input_preview"] == {
        "preview_receipt_id": "vasp-input-preview.adsorption.fixture.receipt",
        "request_id": "vasp-input-preview.adsorption.fixture",
        "task_family": "adsorption",
        "task_family_decision_ref": "vasp-task-family.adsorption.fixture.decision",
        "research_decision_package_ref": "rdp.adsorption.fixture",
        "task_graph_ref": "task-graph.adsorption.fixture",
        "method_decision_ref": "method-decision.vasp.adsorption.fixture",
        "modeling_decision_ref": "modeling-decision.slab-adsorbate.fixture",
        "parameter_decision_set_refs": [
            "parameter-decision-set.vasp.adsorption.fixture"
        ],
        "authorization_ticket_ref": "authorization-ticket.preview-p0.fixture",
        "periodic_structure_ref": "structure.pt111-co.fixture",
        "method_profile_ref": "vasp.method.adsorption.fixture",
        "input_roles": [
            {
                "relative_path": "INCAR",
                "role": "parameter_input",
                "write_mode": "dry_run_preview",
                "would_write": False,
            },
            {
                "relative_path": "KPOINTS",
                "role": "kpoint_input",
                "write_mode": "dry_run_preview",
                "would_write": False,
            },
            {
                "relative_path": "POSCAR",
                "role": "structure_input",
                "write_mode": "dry_run_preview",
                "would_write": False,
            },
            {
                "relative_path": "POTCAR",
                "role": "pseudopotential_input",
                "write_mode": "selection_required",
                "would_write": False,
            },
        ],
        "blockers": [
            "potcar_selection_required_before_final_input",
            "final_input_compilation_not_approved_by_preview",
        ],
        "next_actions": [
            "review_preview_against_method_modeling_parameter_decisions",
            "route_to_final_input_compile_only_after_authorized_method_gate",
        ],
        "writes_files": False,
        "creates_run_directory": False,
        "final_input_approved": False,
        "rejected_remote_execution": True,
        "qualification_ceiling": "fixture_validated_only",
        "side_effect_level": "P0",
        "evidence_level": "dry_run",
    }
    assert payload["evidence"]["metadata"]["vasp_input_bundle_preview"] == payload[
        "vasp_input_bundle_preview"
    ]
    assert payload["local_evidence_package"]["context_metadata"][
        "vasp_input_bundle_preview"
    ] == payload["vasp_input_bundle_preview"]
    assert "run_handle" not in payload["evidence"]["metadata"]["vasp_input_preview"]
    assert "run_directory" not in payload["evidence"]["metadata"]["vasp_input_preview"]
    assert "workdir" not in payload["evidence"]["metadata"]["vasp_input_preview"]
    assert payload["safety"]["external_compute"] is False
    assert list(tmp_path.iterdir()) == []


def test_campaign_cli_payload_serializes_vasp_materialization_authorization_preview(
    tmp_path,
) -> None:
    preview = _vasp_input_preview()
    materialization_preview = _vasp_materialization_authorization_preview(tmp_path)

    payload = build_campaign_dry_run_cli_payload(
        campaign_id="campaign.helper.vasp.materialization.auth",
        hypothesis_id="hypothesis.helper.vasp.materialization.auth",
        hypothesis_text=(
            "VASP materialization authorization should be inspectable in "
            "CLI dry-run output."
        ),
        claim_text="VASP materialization authorization metadata remains preview-only.",
        literature_query="dry run oxide catalysis",
        task_id="task.helper.vasp.materialization.auth",
        workdir=tmp_path,
        vasp_input_preview=preview,
        vasp_materialization_authorization_preview=materialization_preview,
    )

    metadata = payload["vasp_materialization_authorization_preview"]
    assert metadata["authorization_preview_id"] == (
        "vasp-input-materialization-authorization."
        "vasp-input-preview.adsorption.fixture"
    )
    assert metadata["readiness_id"] == (
        "vasp-input-materialization-readiness."
        "vasp-input-preview.adsorption.fixture"
    )
    assert metadata["authorization_id"] == "auth.vasp.materialization.preview"
    assert metadata["required_authorization_command"] == "vasp.input.materialize"
    assert metadata["filesystem_authorized"] is True
    assert metadata["materialization_permitted"] is False
    assert metadata["filesystem_materialized"] is False
    assert metadata["writes_files"] is False
    assert metadata["creates_run_directory"] is False
    assert metadata["final_input_approved"] is False
    assert metadata["potcar_content_rendered"] is False
    assert metadata["runner_dispatch_permitted"] is False
    assert metadata["final_input_gate"]["status"] == "blocked"
    assert metadata["potcar_policy_gate"]["status"] == "blocked"
    assert metadata["filesystem_authorization_gate"]["status"] == "pass"
    assert metadata["file_manifest"][3]["relative_path"] == "POTCAR"
    assert metadata["file_manifest"][3]["write_mode"] == "selection_required"
    assert metadata["file_manifest"][3]["would_write"] is False
    assert (
        "final_input_approval_required_before_materialization"
        in metadata["blockers"]
    )
    assert (
        payload["evidence"]["metadata"]["vasp_materialization_authorization_preview"]
        == metadata
    )
    assert (
        payload["local_evidence_package"]["context_metadata"][
            "vasp_materialization_authorization_preview"
        ]
        == metadata
    )
    assert "run_directory" not in metadata
    assert "run_handle" not in metadata
    assert payload["safety"]["external_compute"] is False
    assert list(tmp_path.iterdir()) == []


def test_campaign_cli_payload_derives_vasp_materialization_authorization_preview(
    tmp_path,
) -> None:
    preview = _vasp_input_preview()
    authorization = _vasp_materialization_authorization()

    payload = build_campaign_dry_run_cli_payload(
        campaign_id="campaign.helper.vasp.materialization.auth.derived",
        hypothesis_id="hypothesis.helper.vasp.materialization.auth.derived",
        hypothesis_text=(
            "VASP materialization authorization should be derived in the "
            "CLI dry-run path."
        ),
        claim_text="Derived VASP materialization authorization remains preview-only.",
        literature_query="dry run oxide catalysis",
        task_id="task.helper.vasp.materialization.auth.derived",
        workdir=tmp_path,
        vasp_input_preview=preview,
        vasp_materialization_authorization=authorization,
    )

    metadata = payload["vasp_materialization_authorization_preview"]
    assert metadata["authorization_preview_id"] == (
        "vasp-input-materialization-authorization."
        "vasp-input-preview.adsorption.fixture"
    )
    assert metadata["readiness_id"] == (
        "vasp-input-materialization-readiness."
        "vasp-input-preview.adsorption.fixture"
    )
    assert metadata["authorization_id"] == "auth.vasp.materialization.preview"
    assert metadata["required_authorization_command"] == "vasp.input.materialize"
    assert metadata["filesystem_authorized"] is True
    assert metadata["materialization_permitted"] is False
    assert metadata["writes_files"] is False
    assert metadata["creates_run_directory"] is False
    assert metadata["final_input_gate"]["status"] == "blocked"
    assert metadata["potcar_policy_gate"]["status"] == "blocked"
    assert metadata["filesystem_authorization_gate"]["status"] == "pass"
    assert metadata["file_manifest"][3]["relative_path"] == "POTCAR"
    assert metadata["file_manifest"][3]["write_mode"] == "selection_required"
    assert (
        payload["evidence"]["metadata"]["vasp_materialization_authorization_preview"]
        == metadata
    )
    assert (
        payload["local_evidence_package"]["context_metadata"][
            "vasp_materialization_authorization_preview"
        ]
        == metadata
    )
    assert payload["safety"]["external_compute"] is False
    assert list(tmp_path.iterdir()) == []


def test_campaign_cli_payload_derives_vasp_final_input_materialization_preflight(
    tmp_path,
) -> None:
    preview = _vasp_input_preview()
    authorization = _vasp_materialization_authorization()

    payload = build_campaign_dry_run_cli_payload(
        campaign_id="campaign.helper.vasp.final.preflight.derived",
        hypothesis_id="hypothesis.helper.vasp.final.preflight.derived",
        hypothesis_text=(
            "VASP final input materialization preflight should be derived in "
            "the CLI dry-run path."
        ),
        claim_text="Derived VASP final input preflight remains preview-only.",
        literature_query="dry run oxide catalysis",
        task_id="task.helper.vasp.final.preflight.derived",
        workdir=tmp_path,
        vasp_input_preview=preview,
        vasp_materialization_authorization=authorization,
    )

    metadata = payload["vasp_final_input_materialization_preflight"]
    assert metadata["preflight_id"] == (
        "vasp-final-input-materialization-preflight."
        "vasp-input-preview.adsorption.fixture"
    )
    assert metadata["preview_receipt_id"] == preview.preview_receipt_id
    assert metadata["task_id"] == "vasp-input-preview.adsorption.fixture"
    assert metadata["authorization_ticket_ref"] == preview.authorization_ticket_ref
    assert metadata["final_input_compiler_permitted"] is False
    assert metadata["materialization_permitted"] is False
    assert metadata["filesystem_materialized"] is False
    assert metadata["writes_files"] is False
    assert metadata["creates_run_directory"] is False
    assert metadata["final_input_approved"] is False
    assert metadata["potcar_content_rendered"] is False
    assert metadata["runner_dispatch_permitted"] is False
    assert metadata["final_input_gate"]["status"] == "blocked"
    assert metadata["potcar_policy_gate"]["status"] == "blocked"
    assert metadata["filesystem_authorization_gate"]["status"] == "pass"
    assert metadata["file_manifest"][3]["relative_path"] == "POTCAR"
    assert metadata["file_manifest"][3]["write_mode"] == "selection_required"
    assert (
        metadata["materialization_authorization_preview"]
        == payload["vasp_materialization_authorization_preview"]
    )
    assert (
        payload["evidence"]["metadata"][
            "vasp_final_input_materialization_preflight"
        ]
        == metadata
    )
    assert (
        payload["local_evidence_package"]["context_metadata"][
            "vasp_final_input_materialization_preflight"
        ]
        == metadata
    )
    gate = payload["vasp_preflight_runner_admission_gate"]
    assert gate["status"] == "blocked"
    assert gate["preflight_task_id"] == "vasp-input-preview.adsorption.fixture"
    assert gate["runner_admission_task_id"] == "task.helper.vasp.final.preflight.derived"
    assert gate["runner_dispatch_permitted"] is False
    assert gate["final_input_compiler_permitted"] is False
    assert gate["materialization_permitted"] is False
    assert gate["blockers"] == ["preflight_task_mismatch"]
    assert (
        payload["evidence"]["metadata"]["vasp_preflight_runner_admission_gate"]
        == gate
    )
    assert (
        payload["local_evidence_package"]["context_metadata"][
            "vasp_preflight_runner_admission_gate"
        ]
        == gate
    )
    assert "run_directory" not in metadata
    assert "run_handle" not in metadata
    assert payload["safety"]["external_compute"] is False
    assert list(tmp_path.iterdir()) == []


def test_campaign_cli_payload_from_spec_wires_end_to_end_receipt(tmp_path) -> None:
    repo_root = Path(__file__).resolve().parents[3]
    spec_file = repo_root / "examples" / "campaign_specs" / "dry_run_plan_alpha.json"
    spec = json.loads(spec_file.read_text(encoding="utf-8"))

    payload = build_campaign_dry_run_cli_payload_from_spec(spec, workdir=tmp_path)

    assert payload["schema_version"] == "chem_compute.cli.campaign_dry_run.v1"
    assert payload["campaign_id"] == "campaign.example.plan.alpha"
    assert payload["hypothesis"]["id"] == "hypothesis.example.plan.alpha"
    assert payload["literature"]["provider_id"] == "provider.crossref"
    assert payload["literature"]["provider"] == _crossref_provider()
    assert "secret_value" not in payload["literature"]["provider"]["secret_refs"][0]
    assert payload["literature"]["request"]["params"]["query"] == "dry run oxide catalysis"
    assert payload["literature"]["records"] == _crossref_records()
    assert payload["literature"]["record_count"] == 2
    assert payload["literature"]["record_summary"] == {
        "record_count": 2,
        "primary_evidence_candidate_count": 1,
        "background_only_record_count": 1,
    }
    assert payload["literature"]["quality_notes"] == _crossref_quality_notes()
    assert payload["task"]["method_profile_id"] == "vasp.dry_run.skeleton.v1"
    assert payload["workflow"]["nodes"][0] == _workflow_node(
        "hypothesis_refine", "hypothesis.example.plan.alpha", "hypothesis", []
    )
    assert payload["workflow"]["nodes"][-1] == _workflow_node(
        "claim_review",
        "claim.campaign.example.plan.alpha.hypothesis.example.plan.alpha.draft",
        "claim",
        ["update_knowledge"],
    )
    assert payload["run"]["status"] == "succeeded"
    assert payload["run"]["observations"]["submitted"]["run_id"] == (
        "run.noop.task.example.plan.vasp.alpha.local.noop"
    )
    assert payload["run"]["observations"]["submitted"]["status"] == "submitted"
    assert isinstance(payload["run"]["observations"]["submitted"]["observed_at"], str)
    assert payload["run"]["observations"]["completed"]["run_id"] == (
        "run.noop.task.example.plan.vasp.alpha.local.noop"
    )
    assert payload["run"]["observations"]["completed"]["status"] == "succeeded"
    assert isinstance(payload["run"]["observations"]["completed"]["observed_at"], str)
    assert payload["run"]["artifact_receipts"][0]["artifact_id"] == (
        "artifact.run.noop.task.example.plan.vasp.alpha.local.noop.noop_log"
    )
    assert payload["run"]["artifact_receipts"][0]["uri"] == (
        "memory://run.noop.task.example.plan.vasp.alpha.local.noop/noop-log"
    )
    assert payload["run"]["artifact_receipts"][0]["role"] == "log"
    assert payload["run"]["artifact_receipts"][0]["producing_run_id"] == (
        "run.noop.task.example.plan.vasp.alpha.local.noop"
    )
    assert len(payload["run"]["artifact_receipts"][0]["sha256"]) == 64
    assert payload["run"]["artifact_receipts"][0]["byte_size"] > 0
    _assert_run_provenance_events(
        payload,
        "run.noop.task.example.plan.vasp.alpha.local.noop",
        "task.example.plan.vasp.alpha",
        "auth.ticket.cli.campaign.example.plan.alpha.dry_run",
    )
    _assert_run_registry_entry(
        payload,
        "run.noop.task.example.plan.vasp.alpha.local.noop",
        "task.example.plan.vasp.alpha",
        "auth.ticket.cli.campaign.example.plan.alpha.dry_run",
    )
    assert payload["evidence"]["level"] == "dry_run"
    assert payload["evidence"]["artifact_refs"] == [
        _ref("artifact.run.noop.task.example.plan.vasp.alpha.local.noop.noop_log", "artifact")
    ]
    assert payload["evidence"]["gate_statuses"] == ["pass", "pass", "pass", "pass"]
    assert payload["evidence"]["provenance_event_refs"] == [
        _ref(
            "prov.run.noop.task.example.plan.vasp.alpha.local.noop.authorized", "provenance_event"
        ),
        _ref("prov.run.noop.task.example.plan.vasp.alpha.local.noop.submitted", "provenance_event"),
        _ref("prov.run.noop.task.example.plan.vasp.alpha.local.noop.observed", "provenance_event"),
        _ref("prov.run.noop.task.example.plan.vasp.alpha.local.noop.completed", "provenance_event"),
        _ref(
            "prov.run.noop.task.example.plan.vasp.alpha.local.noop.artifact_registered",
            "provenance_event",
        ),
        _ref("prov.parser_replay.artifact.fixture.oszicar.minimal", "provenance_event"),
    ]
    assert payload["evidence"]["metadata"]["parser_replay"] == {
        "parser_id": "vasp.oszicar.fixture_replay.v1",
        "artifact_id": "artifact.fixture.oszicar.minimal",
        "convergence_summary": {
            "ionic_steps_completed": 2,
            "latest_ionic_step": 2,
            "latest_electronic_iterations": 1,
            "latest_solver": "DAV",
            "electronic_converged": True,
            "ionic_converged": False,
            "latest_delta_energy_ev": -1.0,
        },
    }
    assert payload["claim"]["state"] == "draft"
    assert payload["claim"]["version"] == "0.1"
    assert payload["claim"]["evidence_refs"] == [
        _ref(
            "evidence.campaign.example.plan.alpha.task.example.plan.vasp.alpha.dry_run",
            "evidence_record",
        )
    ]
    assert payload["claim"]["release_policy_ref"] == _ref(
        "chem_compute.default_claim_release_policy", "claim_release_policy"
    )
    assert payload["claim"]["limitations"] == [
        "Draft claim is bound only to dry-run engineering evidence.",
        "Claim is not eligible for accepted or external release without stronger evidence and review gates.",
    ]
    assert "release_policy_id" not in payload["claim"]
    assert payload["claim"]["release_policy"] == _claim_release_policy()
    assert payload["knowledge_projection"]["claim_support_gate"] == _claim_support_gate(
        "claim.campaign.example.plan.alpha.hypothesis.example.plan.alpha.draft",
        "evidence.campaign.example.plan.alpha.task.example.plan.vasp.alpha.dry_run",
    )
    assert payload["knowledge_projection"]["nodes"] == _knowledge_projection_nodes(
        "hypothesis.example.plan.alpha",
        "evidence.campaign.example.plan.alpha.task.example.plan.vasp.alpha.dry_run",
        "claim.campaign.example.plan.alpha.hypothesis.example.plan.alpha.draft",
    )
    assert payload["knowledge_projection"]["edges"] == _knowledge_projection_edges(
        "hypothesis.example.plan.alpha",
        "evidence.campaign.example.plan.alpha.task.example.plan.vasp.alpha.dry_run",
        "claim.campaign.example.plan.alpha.hypothesis.example.plan.alpha.draft",
    )
    assert payload["safety"]["external_compute"] is False
    assert payload["safety"]["network_provider_call"] is False
    assert payload["safety"]["persistent_writes"] is False
    assert payload["safety"]["claim_release"] == "draft_only"
    assert list(tmp_path.iterdir()) == []


def test_campaign_cli_payload_from_spec_uses_literature_row_budget(tmp_path) -> None:
    repo_root = Path(__file__).resolve().parents[3]
    spec_file = repo_root / "examples" / "campaign_specs" / "dry_run_plan_alpha.json"
    spec = json.loads(spec_file.read_text(encoding="utf-8"))
    spec["literature_query"]["rows"] = 3

    payload = build_campaign_dry_run_cli_payload_from_spec(spec, workdir=tmp_path)

    assert payload["literature"]["request"]["params"]["rows"] == "3"


def test_campaign_cli_payload_from_spec_uses_requested_properties(tmp_path) -> None:
    repo_root = Path(__file__).resolve().parents[3]
    spec_file = repo_root / "examples" / "campaign_specs" / "dry_run_plan_alpha.json"
    spec = json.loads(spec_file.read_text(encoding="utf-8"))
    spec["task"]["requested_properties"] = ["formation_energy", "band_gap"]

    payload = build_campaign_dry_run_cli_payload_from_spec(spec, workdir=tmp_path)

    assert payload["task"]["requested_properties"] == ["formation_energy", "band_gap"]


def test_campaign_cli_payload_preserves_empty_requested_properties(tmp_path) -> None:
    payload = build_campaign_dry_run_cli_payload(
        campaign_id="campaign.helper.empty",
        hypothesis_id="hypothesis.helper.empty",
        hypothesis_text="Candidate empty may improve a dry-run objective.",
        claim_text="Candidate empty dry-run command wiring is inspectable.",
        literature_query="dry run oxide catalysis",
        task_id="task.helper.vasp.empty",
        requested_properties=[],
        workdir=tmp_path,
    )

    assert payload["task"]["requested_properties"] == []
    assert payload["evidence"]["metadata"]["parser_replay"]["parser_id"] == (
        "vasp.oszicar.fixture_replay.v1"
    )
