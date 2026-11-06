from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast

from chem_compute_core.authorization import (
    AuthorizationTicketIssueRequest,
    AuthorizationTicketModel,
    SideEffectLevel,
    build_compute_authorization_from_ticket,
    issue_authorization_ticket_from_decision,
)
from chem_compute_core.contracts import (
    ArtifactReceipt,
    CalculationTask,
    ClaimReleasePolicy,
    ComputeAuthorization,
    DomainRef,
    EngineFamily,
    GateResult,
    ProvenanceEvent,
    ProviderCapability,
    Quantity,
    RunObservation,
    SecretRef,
    SourceProvider,
)
from chem_compute_core.noop_runner import ComputeRunRegistryEntry, NoOpRunner
from chem_compute_core.plugin import PluginRegistry

from chem_compute_campaign.campaign_plan import _CampaignPlanSpec
from chem_compute_campaign.dry_run import CampaignDryRunSpec, orchestrate_campaign_dry_run
from chem_compute_knowledge import (
    KnowledgeProjectionEdge,
    KnowledgeProjectionNode,
    build_dry_run_claim_evidence_projection,
)
from chem_compute_lit import CrossrefDryRunAdapter
from chem_compute_vasp import VASP_DRY_RUN_METHOD_PROFILE, create_vasp_engine


def build_campaign_dry_run_cli_payload(
    *,
    campaign_id: str,
    hypothesis_id: str,
    hypothesis_text: str,
    claim_text: str,
    literature_query: str,
    literature_rows: int = 5,
    task_id: str,
    requested_properties: list[str] | None = None,
    workdir: Path,
    task_center_readiness: Any | None = None,
    vasp_input_preview: Any | None = None,
    vasp_materialization_authorization_preview: Any | None = None,
    vasp_materialization_authorization: ComputeAuthorization | None = None,
    vasp_preview_readiness_gate: Any | None = None,
    runner_authorization_ticket: AuthorizationTicketModel | None = None,
    runner_authorization_operator: str | None = None,
    runner_authorization_purpose: str | None = None,
) -> dict[str, Any]:
    literature = CrossrefDryRunAdapter().search_works(query=literature_query, rows=literature_rows)
    task_requested_properties = (
        ["dry_run_input_wiring"] if requested_properties is None else requested_properties
    )
    engine = create_vasp_engine()
    registry = PluginRegistry()
    registry.register(engine)
    runner = NoOpRunner(profile_id="local.noop", plugin_id=engine.engine_id)
    task = CalculationTask(
        task_id=task_id,
        engine_family=EngineFamily.VASP,
        method_profile=VASP_DRY_RUN_METHOD_PROFILE.ref(),
        campaign_id=campaign_id,
        hypothesis_refs=[hypothesis_id],
        requested_properties=task_requested_properties,
    )
    receipt = orchestrate_campaign_dry_run(
        CampaignDryRunSpec(
            campaign_id=campaign_id,
            hypothesis_id=hypothesis_id,
            hypothesis_text=hypothesis_text,
            task=task,
            engine_id=engine.engine_id,
            claim_text=claim_text,
            task_center_readiness=task_center_readiness,
            vasp_input_preview=vasp_input_preview,
            vasp_materialization_authorization_preview=(
                vasp_materialization_authorization_preview
            ),
            vasp_materialization_authorization=vasp_materialization_authorization,
            vasp_preview_readiness_gate=vasp_preview_readiness_gate,
            runner_authorization_ticket=runner_authorization_ticket,
            runner_authorization_operator=runner_authorization_operator,
            runner_authorization_purpose=runner_authorization_purpose,
        ),
        plugin_registry=registry,
        runner=runner,
        authorization=(
            None
            if runner_authorization_ticket is not None
            else _dry_run_authorization(
                campaign_id=campaign_id,
                engine_id=engine.engine_id,
            )
        ),
        workdir=workdir,
    )
    projection = build_dry_run_claim_evidence_projection(
        hypothesis_ref=receipt.hypothesis_ref,
        evidence_record=receipt.evidence_record,
        claim=receipt.draft_claim,
        policy=receipt.claim_release_policy,
    )
    payload = {
        "schema_version": "chem_compute.cli.campaign_dry_run.v1",
        "campaign_id": receipt.campaign_id,
        "hypothesis": {
            "id": receipt.hypothesis_ref.ref_id,
            "text": hypothesis_text,
        },
        "literature": {
            "provider_id": literature.provider.provider_id,
            "provider": _source_provider_payload(literature.provider),
            "evidence_id": literature.evidence.evidence_id,
            "request": {
                "method": literature.request.method,
                "url": literature.request.url,
                "params": dict(literature.request.params),
                "redacted": literature.request.redacted,
            },
            "records": [dict(record) for record in literature.records],
            "record_count": literature.record_count,
            "record_summary": dict(literature.record_summary),
            "quality_notes": list(literature.quality_notes),
        },
        "engine": {
            "engine_id": engine.engine_id,
            "family": engine.engine_family.value,
            "method_profile_id": VASP_DRY_RUN_METHOD_PROFILE.profile_id,
        },
        "workflow": {
            "graph_id": receipt.workflow_graph.graph_id,
            "node_ids": [node.node_id for node in receipt.workflow_graph.nodes],
            "nodes": [
                {
                    "node_id": node.node_id,
                    "ref": {
                        "id": node.task_ref.ref_id,
                        "type": node.task_ref.ref_type,
                    },
                    "depends_on": list(node.depends_on),
                }
                for node in receipt.workflow_graph.nodes
            ],
            "edges": [
                {
                    "source": edge.source_node_id,
                    "target": edge.target_node_id,
                    "relation": edge.relation,
                }
                for edge in receipt.workflow_graph.edges
            ],
        },
        "task": {
            "task_id": receipt.task.task_id,
            "method_profile_id": receipt.task.method_profile_id,
            "requested_properties": list(receipt.task.requested_properties),
        },
        "input_bundle": {
            "task_id": receipt.input_bundle.task_id,
            "workdir": str(receipt.input_bundle.workdir),
            "command_preview": list(receipt.input_bundle.command_preview),
            "file_manifest": [
                file.model_dump(mode="json") for file in receipt.input_bundle.file_manifest
            ],
            "artifact_count": len(receipt.input_bundle.artifact_refs),
        },
        "validation_gate": _gate_result_payload(receipt.validation_gate),
        "runner_gates": {
            "authorization": _gate_result_payload(receipt.run_receipt.authorization_gate),
            "resource_budget": _gate_result_payload(receipt.run_receipt.resource_budget_gate),
        },
        "runner_admission": _runner_admission_preview_payload(
            receipt.run_receipt.admission_preview
        ),
        "run": {
            "run_id": receipt.run_receipt.handle.run_id,
            "runner_profile": receipt.run_receipt.handle.runner_profile_id,
            "status": _string_value(receipt.run_receipt.completed_observation.status),
            "authorization_receipt": receipt.run_receipt.authorization_receipt.model_dump(
                mode="json"
            ),
            "authorization_receipt_ref": _domain_ref_payload(
                receipt.run_receipt.authorization_receipt.ref()
            ),
            "observations": {
                "submitted": _run_observation_payload(receipt.run_receipt.submitted_observation),
                "completed": _run_observation_payload(receipt.run_receipt.completed_observation),
            },
            "artifact_receipts": [
                _artifact_receipt_payload(artifact)
                for artifact in receipt.run_receipt.artifact_receipts
            ],
            "provenance_events": [
                _provenance_event_payload(event) for event in receipt.run_receipt.provenance_events
            ],
            "registry_entry": _compute_run_registry_entry_payload(
                receipt.run_receipt.registry_entry
            ),
        },
        "evidence": {
            "evidence_id": receipt.evidence_record.evidence_id,
            "level": receipt.evidence_record.level.value,
            "claim_eligibility": receipt.evidence_record.claim_eligibility.value,
            "summary": receipt.evidence_record.summary,
            "extraction_method": receipt.evidence_record.extraction_method,
            "confidence": receipt.evidence_record.confidence,
            "metadata": dict(receipt.evidence_record.metadata),
            "artifact_refs": [
                _domain_ref_payload(ref) for ref in receipt.evidence_record.artifact_refs
            ],
            "artifact_roles": [
                _string_value(role) for role in receipt.evidence_record.artifact_roles
            ],
            "gate_refs": [_domain_ref_payload(ref) for ref in receipt.evidence_record.gate_refs],
            "gate_statuses": [
                _string_value(status) for status in receipt.evidence_record.gate_statuses
            ],
            "provenance_event_refs": [
                _domain_ref_payload(ref) for ref in receipt.evidence_record.provenance_event_refs
            ],
            "limitations": list(receipt.evidence_record.limitations),
        },
        "claim": {
            "claim_id": receipt.draft_claim.claim_id,
            "version": receipt.draft_claim.version,
            "state": receipt.draft_claim.state.value,
            "text": receipt.draft_claim.text,
            "evidence_refs": [
                _domain_ref_payload(ref) for ref in receipt.draft_claim.evidence_refs
            ],
            "release_policy_ref": _domain_ref_payload(receipt.draft_claim.release_policy_ref),
            "limitations": list(receipt.draft_claim.limitations),
            "release_policy": _claim_release_policy_payload(receipt.claim_release_policy),
        },
        "knowledge_projection": {
            "projection_id": projection.projection_id,
            "node_count": len(projection.nodes),
            "edge_count": len(projection.edges),
            "nodes": [_knowledge_projection_node_payload(node) for node in projection.nodes],
            "edges": [_knowledge_projection_edge_payload(edge) for edge in projection.edges],
            "claim_support_gate": _gate_result_payload(projection.claim_support_gate),
            "limitations": list(projection.limitations),
        },
        "local_evidence_package": _local_evidence_package_payload(
            receipt.local_evidence_package
        ),
        "safety": {
            "external_compute": False,
            "network_provider_call": False,
            "persistent_writes": False,
            "claim_release": "draft_only",
        },
    }
    if receipt.task_center_readiness is not None:
        payload["task_center_readiness"] = _task_center_readiness_payload(
            receipt.task_center_readiness
        )
    if receipt.vasp_input_preview is not None:
        payload["vasp_input_preview"] = _vasp_input_preview_payload(
            receipt.vasp_input_preview
        )
    if receipt.vasp_input_bundle_preview is not None:
        payload["vasp_input_bundle_preview"] = dict(
            receipt.evidence_record.metadata["vasp_input_bundle_preview"]
        )
    if receipt.vasp_materialization_authorization_preview is not None:
        payload["vasp_materialization_authorization_preview"] = dict(
            receipt.evidence_record.metadata[
                "vasp_materialization_authorization_preview"
            ]
        )
    if receipt.vasp_final_input_materialization_preflight is not None:
        payload["vasp_final_input_materialization_preflight"] = dict(
            receipt.evidence_record.metadata[
                "vasp_final_input_materialization_preflight"
            ]
        )
    if "vasp_preflight_runner_admission_gate" in receipt.evidence_record.metadata:
        payload["vasp_preflight_runner_admission_gate"] = dict(
            receipt.evidence_record.metadata["vasp_preflight_runner_admission_gate"]
        )
    return payload


def build_campaign_dry_run_cli_payload_from_spec(
    spec: Mapping[str, object],
    *,
    workdir: Path,
) -> dict[str, Any]:
    plan_spec = _CampaignPlanSpec.from_mapping(spec)
    engine = create_vasp_engine()
    if plan_spec.engine.family is not EngineFamily.VASP:
        raise ValueError("engine.family must be vasp for the current dry-run receipt helper")
    if plan_spec.engine.engine_id != engine.engine_id:
        raise ValueError(f"engine.engine_id must be {engine.engine_id!r}")
    if plan_spec.engine.method_profile_id != VASP_DRY_RUN_METHOD_PROFILE.profile_id:
        raise ValueError(
            f"engine.method_profile_id must be {VASP_DRY_RUN_METHOD_PROFILE.profile_id!r}"
        )
    if plan_spec.literature_query.provider_id != "provider.crossref":
        raise ValueError("literature_query.provider_id must be 'provider.crossref'")

    return build_campaign_dry_run_cli_payload(
        campaign_id=plan_spec.campaign_id,
        hypothesis_id=plan_spec.hypothesis_id,
        hypothesis_text=plan_spec.hypothesis_text,
        claim_text=f"Dry-run receipt for hypothesis {plan_spec.hypothesis_id}.",
        literature_query=plan_spec.literature_query.query,
        literature_rows=plan_spec.literature_query.rows,
        task_id=plan_spec.task.task_id,
        requested_properties=list(plan_spec.task.requested_properties),
        workdir=workdir,
    )


def _dry_run_authorization(*, campaign_id: str, engine_id: str) -> ComputeAuthorization:
    operator = "chem-compute-cli"
    purpose = "Emit a CLI campaign dry-run receipt without external compute."
    stop_conditions = [
        "any external command requested",
        "any network provider call requested",
        "any persistent store write requested",
    ]
    ticket = issue_authorization_ticket_from_decision(
        AuthorizationTicketIssueRequest(
            authorization_ticket_id=f"auth.ticket.cli.{_slug(campaign_id)}.dry_run",
            approval_decision_ref=f"approval.decision.cli.{_slug(campaign_id)}.dry_run",
            side_effect_level=SideEffectLevel.P4,
            allowed_actions=["noop_runner_admission"],
            runner_profile_refs=["local.noop"],
            allowed_commands=_vasp_dry_run_command_preview(),
            resource_limits={
                "plugins": [engine_id],
                "max_walltime_minutes": 5,
                "max_nodes": 0,
                "max_cpus": 0,
                "max_gpus": 0,
                "max_storage_gb": 0.0,
            },
            target_environment="local",
            stop_conditions=stop_conditions,
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        )
    )
    return build_compute_authorization_from_ticket(
        ticket,
        operator=operator,
        purpose=purpose,
    )


def _vasp_dry_run_command_preview() -> list[str]:
    required_inputs = [
        str(item) for item in VASP_DRY_RUN_METHOD_PROFILE.parameters["required_input_files"]
    ]
    return [
        f"dry-run: render VASP input skeleton for profile {VASP_DRY_RUN_METHOD_PROFILE.profile_id}",
        *[f"required-input: {name}" for name in required_inputs],
        "no-real-compute: VASP execution is delegated to an authorized RunnerPort",
    ]


def _string_value(value: object) -> str:
    raw_value = getattr(value, "value", value)
    return str(raw_value)


def _domain_ref_payload(ref: DomainRef) -> dict[str, str]:
    return {
        "id": str(ref.ref_id),
        "type": str(ref.ref_type),
    }


def _source_provider_payload(provider: SourceProvider) -> dict[str, object]:
    return {
        "provider_id": provider.provider_id,
        "name": provider.name,
        "kind": _string_value(provider.kind),
        "base_url": provider.base_url,
        "capabilities": [
            _provider_capability_payload(capability) for capability in provider.capabilities
        ],
        "auth_scheme": _string_value(provider.auth_scheme),
        "secret_refs": [_secret_ref_payload(secret_ref) for secret_ref in provider.secret_refs],
        "license_note": provider.license_note,
        "rate_limit_note": provider.rate_limit_note,
        "terms_url": provider.terms_url,
        "docs_url": provider.docs_url,
        "selected_option": provider.selected_option,
        "selection_reason": provider.selection_reason,
        "legacy_source_refs": [_domain_ref_payload(ref) for ref in provider.legacy_source_refs],
        "oss_alternative_refs": [_domain_ref_payload(ref) for ref in provider.oss_alternative_refs],
        "metadata": dict(provider.metadata),
    }


def _provider_capability_payload(capability: ProviderCapability) -> dict[str, object]:
    return {
        "capability_id": capability.capability_id,
        "kind": _string_value(capability.kind),
        "description": capability.description,
        "input_contract_ref": _optional_domain_ref_payload(capability.input_contract_ref),
        "output_contract_ref": _optional_domain_ref_payload(capability.output_contract_ref),
        "dry_run_supported": capability.dry_run_supported,
    }


def _secret_ref_payload(secret_ref: SecretRef) -> dict[str, object]:
    return {
        "secret_id": secret_ref.secret_id,
        "env_var": secret_ref.env_var,
        "scope": _string_value(secret_ref.scope),
        "description": secret_ref.description,
        "secret_manager_ref": _optional_domain_ref_payload(secret_ref.secret_manager_ref),
    }


def _gate_result_payload(gate: GateResult) -> dict[str, object]:
    return {
        "gate_id": gate.gate_id,
        "status": _string_value(gate.status),
        "severity": _string_value(gate.severity),
        "message": gate.message,
        "evidence_refs": list(gate.evidence_refs),
        "blockers": list(gate.blockers),
        "recommendations": list(gate.recommendations),
        "metrics": {
            metric_name: _quantity_payload(metric) for metric_name, metric in gate.metrics.items()
        },
    }


def _quantity_payload(quantity: Quantity) -> dict[str, object]:
    return {
        "kind": _string_value(quantity.kind),
        "value": quantity.value,
        "unit": quantity.unit,
        "uncertainty": quantity.uncertainty,
    }


def _run_observation_payload(observation: RunObservation) -> dict[str, object]:
    return {
        "run_id": observation.run_id,
        "status": _string_value(observation.status),
        "observed_at": observation.observed_at.isoformat(),
        "message": observation.message,
    }


def _artifact_receipt_payload(receipt: ArtifactReceipt) -> dict[str, object]:
    return {
        "artifact_id": receipt.artifact_id,
        "uri": receipt.uri,
        "sha256": receipt.sha256,
        "byte_size": receipt.byte_size,
        "media_type": receipt.media_type,
        "role": _string_value(receipt.role),
        "producing_run_id": receipt.producing_run_id,
    }


def _provenance_event_payload(event: ProvenanceEvent) -> dict[str, object]:
    return {
        "event_id": event.event_id,
        "kind": _string_value(event.kind),
        "occurred_at": event.occurred_at.isoformat(),
        "task_ref": _optional_domain_ref_payload(event.task_ref),
        "run_ref": _optional_domain_ref_payload(event.run_ref),
        "authorization_ref": _optional_domain_ref_payload(event.authorization_ref),
        "artifact_refs": [_domain_ref_payload(ref) for ref in event.artifact_refs],
        "gate_refs": [_domain_ref_payload(ref) for ref in event.gate_refs],
        "parent_event_refs": [_domain_ref_payload(ref) for ref in event.parent_event_refs],
        "metadata": dict(event.metadata),
    }


def _optional_domain_ref_payload(ref: DomainRef | None) -> dict[str, str] | None:
    return None if ref is None else _domain_ref_payload(ref)


def _compute_run_registry_entry_payload(entry: ComputeRunRegistryEntry) -> dict[str, object]:
    return {
        "run_id": entry.run_id,
        "authorization_id": entry.authorization_id,
        "task_id": entry.task_id,
        "operator": entry.operator,
        "runner_profile": entry.runner_profile,
        "command_job": entry.command_job,
        "started": entry.started.isoformat(),
        "finished": entry.finished.isoformat(),
        "status": _string_value(entry.status),
        "artifact_ids": list(entry.artifact_ids),
        "authorization_receipt_ref": entry.authorization_receipt_ref,
        "notes": entry.notes,
        "markdown_row": entry.to_markdown_row(),
    }


def _local_evidence_package_payload(packet: Any) -> dict[str, object]:
    payload = {
        "packet_id": packet.packet_id,
        "evidence_ref": _domain_ref_payload(packet.evidence_record.ref()),
        "artifact_refs": [
            _domain_ref_payload(ref) for ref in packet.evidence_record.artifact_refs
        ],
        "provenance_event_refs": [
            _domain_ref_payload(ref)
            for ref in packet.evidence_record.provenance_event_refs
        ],
        "context_refs": [_domain_ref_payload(ref) for ref in packet.context_refs],
        "boundary_flags": dict(packet.context_metadata.get("boundary_flags", {})),
        "limitations": list(packet.evidence_record.limitations),
    }
    context_metadata = {}
    for key in (
        "vasp_input_bundle_preview",
        "vasp_materialization_authorization_preview",
        "vasp_final_input_materialization_preflight",
        "vasp_preflight_runner_admission_gate",
    ):
        if key in packet.context_metadata:
            context_metadata[key] = packet.context_metadata[key]
    if context_metadata:
        payload["context_metadata"] = context_metadata
    return payload


def _runner_admission_preview_payload(preview: Any) -> dict[str, object]:
    return {
        "admission_id": preview.admission_id,
        "task_id": preview.task_id,
        "authorization_id": preview.authorization_id,
        "runner_profile_id": preview.runner_profile_id,
        "plugin_id": preview.plugin_id,
        "command_preview": list(preview.command_preview),
        "authorization_gate": _gate_result_payload(preview.authorization_gate),
        "authorization_receipt_ref": _domain_ref_payload(
            preview.authorization_receipt_ref
        ),
        "resource_budget_gate": _gate_result_payload(preview.resource_budget_gate),
        "admission_state": preview.admission_state,
        "dispatch_permitted": preview.dispatch_permitted,
        "external_compute": preview.external_compute,
        "runner_submit_performed": preview.runner_submit_performed,
        "qualification_ceiling": preview.qualification_ceiling,
        "blockers": list(preview.blockers),
        "next_actions": list(preview.next_actions),
        "forbidden_outputs": list(preview.forbidden_outputs),
    }


def _task_center_readiness_payload(readiness: Any) -> dict[str, object]:
    if hasattr(readiness, "model_dump"):
        return cast(dict[str, object], readiness.model_dump(mode="json"))
    if isinstance(readiness, Mapping):
        return dict(readiness)
    return dict(getattr(readiness, "__dict__", {}))


def _vasp_input_preview_payload(preview: Any) -> dict[str, object]:
    if hasattr(preview, "model_dump"):
        return cast(dict[str, object], preview.model_dump(mode="json"))
    if isinstance(preview, Mapping):
        return dict(preview)
    return dict(getattr(preview, "__dict__", {}))


def _claim_release_policy_payload(policy: ClaimReleasePolicy) -> dict[str, object]:
    return {
        "policy_id": policy.policy_id,
        "version": policy.version,
        "minimum_eligibility_by_state": {
            state.value: eligibility.value
            for state, eligibility in policy.minimum_eligibility_by_state.items()
        },
        "background_only_levels": sorted(level.value for level in policy.background_only_levels),
        "engineering_only_levels": sorted(level.value for level in policy.engineering_only_levels),
    }


def _knowledge_projection_node_payload(node: KnowledgeProjectionNode) -> dict[str, object]:
    return {
        "node_id": node.node_id,
        "node_type": node.node_type,
        "ref": _domain_ref_payload(node.ref),
        "metadata": dict(node.metadata),
    }


def _knowledge_projection_edge_payload(edge: KnowledgeProjectionEdge) -> dict[str, object]:
    return {
        "source_node_id": edge.source_node_id,
        "target_node_id": edge.target_node_id,
        "edge_type": edge.edge_type,
        "evidence_ref": (
            _domain_ref_payload(edge.evidence_ref) if edge.evidence_ref is not None else None
        ),
        "metadata": dict(edge.metadata),
    }


def _slug(value: str) -> str:
    return (
        "".join(character.lower() if character.isalnum() else "." for character in value).strip(".")
        or "unknown"
    )
