from __future__ import annotations

import json
from pathlib import Path

from chem_compute_cli.main import app
from click import unstyle
from typer.testing import CliRunner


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


def _assert_crossref_provider_metadata(payload: dict[str, object]) -> None:
    literature = payload["literature"]
    assert isinstance(literature, dict)
    assert literature["provider_id"] == "provider.crossref"
    assert literature["provider"] == _crossref_provider()
    assert literature["records"] == _crossref_records()
    assert literature["record_count"] == 2
    assert literature["record_summary"] == {
        "record_count": 2,
        "primary_evidence_candidate_count": 1,
        "background_only_record_count": 1,
    }
    assert literature["quality_notes"] == _crossref_quality_notes()
    provider = literature["provider"]
    assert isinstance(provider, dict)
    secret_refs = provider["secret_refs"]
    assert isinstance(secret_refs, list)
    assert "secret_value" not in secret_refs[0]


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


def _assert_knowledge_projection_graph(
    payload: dict[str, object],
    hypothesis_id: str,
    evidence_id: str,
    claim_id: str,
) -> None:
    projection = payload["knowledge_projection"]
    assert isinstance(projection, dict)
    assert projection["nodes"] == [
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
    evidence_ref = _ref(evidence_id, "evidence_record")
    assert projection["edges"] == [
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


def _assert_claim_support_gate(
    payload: dict[str, object],
    *,
    claim_id: str,
    evidence_id: str,
) -> None:
    projection = payload["knowledge_projection"]
    assert isinstance(projection, dict)
    assert projection["claim_support_gate"] == _empty_metrics_gate(
        gate_id=f"knowledge.claim_support.{claim_id}",
        status="pass",
        severity="info",
        message="Knowledge dry-run claim evidence projection passed.",
        evidence_refs=[evidence_id],
    )


def _assert_run_observations(payload: dict[str, object], run_id: str) -> None:
    run_payload = payload["run"]
    assert isinstance(run_payload, dict)
    observations = run_payload["observations"]
    assert isinstance(observations, dict)
    submitted = observations["submitted"]
    completed = observations["completed"]
    assert submitted == {
        "run_id": run_id,
        "status": "submitted",
        "observed_at": submitted["observed_at"],
        "message": "No-op run submitted to local in-memory runner.",
    }
    assert isinstance(submitted["observed_at"], str)
    assert completed == {
        "run_id": run_id,
        "status": "succeeded",
        "observed_at": completed["observed_at"],
        "message": "No-op run completed without external execution.",
    }
    assert isinstance(completed["observed_at"], str)


def _assert_run_artifact_receipts(payload: dict[str, object], run_id: str) -> None:
    run_payload = payload["run"]
    assert isinstance(run_payload, dict)
    artifact_receipts = run_payload["artifact_receipts"]
    assert isinstance(artifact_receipts, list)
    assert len(artifact_receipts) == 1
    receipt = artifact_receipts[0]
    assert receipt["artifact_id"] == f"artifact.{run_id}.noop_log"
    assert receipt["uri"] == f"memory://{run_id}/noop-log"
    assert len(receipt["sha256"]) == 64
    assert receipt["byte_size"] > 0
    assert receipt["media_type"] == "text/plain"
    assert receipt["role"] == "log"
    assert receipt["producing_run_id"] == run_id


def _assert_run_provenance_events(
    payload: dict[str, object],
    run_id: str,
    task_id: str,
    authorization_id: str,
) -> None:
    run_payload = payload["run"]
    assert isinstance(run_payload, dict)
    provenance_events = run_payload["provenance_events"]
    assert isinstance(provenance_events, list)
    assert len(provenance_events) == 5
    assert [event["event_id"] for event in provenance_events] == [
        f"prov.{run_id}.authorized",
        f"prov.{run_id}.submitted",
        f"prov.{run_id}.observed",
        f"prov.{run_id}.completed",
        f"prov.{run_id}.artifact_registered",
    ]
    assert [event["kind"] for event in provenance_events] == [
        "run_authorized",
        "run_submitted",
        "run_observed",
        "run_completed",
        "artifact_registered",
    ]
    assert all(isinstance(event["occurred_at"], str) for event in provenance_events)
    assert all(
        event["task_ref"] == _ref(task_id, "calculation_task") for event in provenance_events
    )
    assert all(event["run_ref"] == _ref(run_id, "run") for event in provenance_events)
    assert all(
        event["authorization_ref"] == _ref(authorization_id, "compute_authorization")
        for event in provenance_events
    )
    assert provenance_events[0]["gate_refs"] == [
        _ref("core.noop_runner.compute_authorization", "gate_result"),
        _ref("core.noop_runner.resource_budget", "gate_result"),
    ]
    assert provenance_events[-1]["artifact_refs"] == [
        _ref(f"artifact.{run_id}.noop_log", "artifact")
    ]
    assert all(event["parent_event_refs"] == [] for event in provenance_events)
    # Metadata now includes authorization_receipt_ref in addition to runner_profile, external_compute, and no_op
    for event in provenance_events:
        metadata = event["metadata"]
        assert metadata["runner_profile"] == "local.noop"
        assert metadata["external_compute"] is False
        assert metadata["no_op"] is True
        assert "authorization_receipt_ref" in metadata
        assert metadata["authorization_receipt_ref"].startswith("authorization.receipt.v1.")


def _assert_run_registry_entry(
    payload: dict[str, object],
    run_id: str,
    task_id: str,
    authorization_id: str,
) -> None:
    run_payload = payload["run"]
    assert isinstance(run_payload, dict)
    registry_entry = run_payload["registry_entry"]
    assert isinstance(registry_entry, dict)
    artifact_id = f"artifact.{run_id}.noop_log"
    command_job = (
        "dry-run: render VASP input skeleton for profile vasp.dry_run.skeleton.v1; "
        "required-input: POSCAR; required-input: INCAR; required-input: KPOINTS; "
        "no-real-compute: VASP execution is delegated to an authorized RunnerPort"
    )
    notes = "No external compute; local no-op runner receipt only."
    markdown_row = registry_entry["markdown_row"]
    assert isinstance(markdown_row, str)
    assert run_id in markdown_row
    assert authorization_id in markdown_row
    assert task_id in markdown_row
    assert artifact_id in markdown_row
    assert "succeeded" in markdown_row
    # Registry entry now includes authorization_receipt_ref
    expected_entry = {
        "run_id": run_id,
        "authorization_id": authorization_id,
        "task_id": task_id,
        "operator": "chem-compute-cli",
        "runner_profile": "local.noop",
        "command_job": command_job,
        "started": registry_entry["started"],
        "finished": registry_entry["finished"],
        "status": "succeeded",
        "artifact_ids": [artifact_id],
        "notes": notes,
        "markdown_row": markdown_row,
    }
    if "authorization_receipt_ref" in registry_entry:
        expected_entry["authorization_receipt_ref"] = registry_entry["authorization_receipt_ref"]
    assert registry_entry == expected_entry
    assert isinstance(registry_entry["started"], str)
    assert isinstance(registry_entry["finished"], str)


def _assert_claim_release_policy(payload: dict[str, object]) -> None:
    claim_payload = payload["claim"]
    assert isinstance(claim_payload, dict)
    assert "release_policy_id" not in claim_payload
    assert claim_payload["release_policy"] == {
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


def _assert_claim_binding(
    payload: dict[str, object],
    evidence_id: str,
) -> None:
    claim_payload = payload["claim"]
    assert isinstance(claim_payload, dict)
    assert claim_payload["version"] == "0.1"
    assert claim_payload["evidence_refs"] == [_ref(evidence_id, "evidence_record")]
    assert claim_payload["release_policy_ref"] == _ref(
        "chem_compute.default_claim_release_policy", "claim_release_policy"
    )
    assert claim_payload["limitations"] == [
        "Draft claim is bound only to dry-run engineering evidence.",
        "Claim is not eligible for accepted or external release without stronger evidence and review gates.",
    ]


def test_campaign_dry_run_cli_emits_machine_readable_dry_run_receipt(tmp_path: Path) -> None:
    runner = CliRunner()

    result = runner.invoke(
        app,
        [
            "campaign",
            "dry-run",
            "--campaign-id",
            "campaign.cli.alpha",
            "--hypothesis-id",
            "hypothesis.cli.alpha",
            "--hypothesis-text",
            "Candidate alpha may improve a dry-run objective.",
            "--claim-text",
            "Candidate alpha dry-run command wiring is inspectable.",
            "--literature-query",
            "dry run oxide catalysis",
            "--task-id",
            "task.cli.vasp.alpha",
            "--workdir",
            str(tmp_path),
        ],
    )

    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["schema_version"] == "chem_compute.cli.campaign_dry_run.v1"
    assert payload["campaign_id"] == "campaign.cli.alpha"
    assert payload["hypothesis"] == {
        "id": "hypothesis.cli.alpha",
        "text": "Candidate alpha may improve a dry-run objective.",
    }
    _assert_crossref_provider_metadata(payload)
    assert payload["literature"]["request"]["method"] == "GET"
    assert payload["literature"]["request"]["redacted"] is True
    assert payload["workflow"]["node_ids"] == [
        "hypothesis_refine",
        "render_engine_inputs",
        "compute_run",
        "update_knowledge",
        "claim_review",
    ]
    assert payload["workflow"]["nodes"][0] == {
        "node_id": "hypothesis_refine",
        "ref": {"id": "hypothesis.cli.alpha", "type": "hypothesis"},
        "depends_on": [],
    }
    assert payload["run"]["runner_profile"] == "local.noop"
    assert payload["run"]["status"] == "succeeded"
    _assert_run_observations(payload, "run.noop.task.cli.vasp.alpha.local.noop")
    _assert_run_artifact_receipts(payload, "run.noop.task.cli.vasp.alpha.local.noop")
    _assert_run_provenance_events(
        payload,
        "run.noop.task.cli.vasp.alpha.local.noop",
        "task.cli.vasp.alpha",
        "auth.ticket.cli.campaign.cli.alpha.dry_run",
    )
    _assert_run_registry_entry(
        payload,
        "run.noop.task.cli.vasp.alpha.local.noop",
        "task.cli.vasp.alpha",
        "auth.ticket.cli.campaign.cli.alpha.dry_run",
    )
    assert payload["task"]["method_profile_id"] == "vasp.dry_run.skeleton.v1"
    assert payload["input_bundle"]["task_id"] == "task.cli.vasp.alpha"
    assert payload["input_bundle"]["workdir"] == str(tmp_path.resolve())
    assert payload["input_bundle"]["command_preview"] == [
        "dry-run: render VASP input skeleton for profile vasp.dry_run.skeleton.v1",
        "required-input: POSCAR",
        "required-input: INCAR",
        "required-input: KPOINTS",
        "no-real-compute: VASP execution is delegated to an authorized RunnerPort",
    ]
    assert payload["input_bundle"]["artifact_count"] == 0
    assert [
        file["relative_path"] for file in payload["input_bundle"]["file_manifest"]
    ] == ["POSCAR", "INCAR", "KPOINTS", "POTCAR"]
    assert all(
        file["would_write"] is False
        for file in payload["input_bundle"]["file_manifest"]
    )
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
            evidence_refs=["auth.ticket.cli.campaign.cli.alpha.dry_run"],
        ),
        "resource_budget": _empty_metrics_gate(
            gate_id="core.noop_runner.resource_budget",
            status="pass",
            severity="info",
            message="No-op runner resource budget passed with zero external resource request.",
            evidence_refs=["auth.ticket.cli.campaign.cli.alpha.dry_run"],
        ),
    }
    assert payload["runner_admission"]["admission_id"] == (
        "runner.admission_preview.task.cli.vasp.alpha.local.noop"
    )
    assert payload["runner_admission"]["admission_state"] == (
        "admitted_for_noop_receipt_only"
    )
    assert payload["runner_admission"]["dispatch_permitted"] is False
    assert payload["runner_admission"]["external_compute"] is False
    assert payload["runner_admission"]["runner_submit_performed"] is False
    assert payload["evidence"]["level"] == "dry_run"
    assert payload["evidence"]["summary"] == (
        "Campaign campaign.cli.alpha dry-run orchestrated task task.cli.vasp.alpha "
        "through engine vasp.default and the local no-op runner."
    )
    assert payload["evidence"]["extraction_method"] == (
        "chem_compute_campaign.dry_run_orchestration.v1"
    )
    assert payload["evidence"]["confidence"] == "engineering_validation_only"
    assert payload["evidence"]["metadata"] == {
        "campaign_id": "campaign.cli.alpha",
        "hypothesis_id": "hypothesis.cli.alpha",
        "hypothesis_text": "Candidate alpha may improve a dry-run objective.",
        "task_id": "task.cli.vasp.alpha",
        "engine_id": "vasp.default",
        "run_id": "run.noop.task.cli.vasp.alpha.local.noop",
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
        _ref("artifact.run.noop.task.cli.vasp.alpha.local.noop.noop_log", "artifact")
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
        _ref("prov.run.noop.task.cli.vasp.alpha.local.noop.authorized", "provenance_event"),
        _ref("prov.run.noop.task.cli.vasp.alpha.local.noop.submitted", "provenance_event"),
        _ref("prov.run.noop.task.cli.vasp.alpha.local.noop.observed", "provenance_event"),
        _ref("prov.run.noop.task.cli.vasp.alpha.local.noop.completed", "provenance_event"),
        _ref(
            "prov.run.noop.task.cli.vasp.alpha.local.noop.artifact_registered",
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
    assert payload["evidence"]["claim_eligibility"] == "engineering_validation"
    assert payload["claim"]["state"] == "draft"
    _assert_claim_binding(payload, "evidence.campaign.cli.alpha.task.cli.vasp.alpha.dry_run")
    _assert_claim_release_policy(payload)
    _assert_claim_support_gate(
        payload,
        claim_id="claim.campaign.cli.alpha.hypothesis.cli.alpha.draft",
        evidence_id="evidence.campaign.cli.alpha.task.cli.vasp.alpha.dry_run",
    )
    assert payload["knowledge_projection"]["node_count"] == 5
    assert payload["knowledge_projection"]["edge_count"] == 4
    _assert_knowledge_projection_graph(
        payload,
        "hypothesis.cli.alpha",
        "evidence.campaign.cli.alpha.task.cli.vasp.alpha.dry_run",
        "claim.campaign.cli.alpha.hypothesis.cli.alpha.draft",
    )
    assert payload["safety"] == {
        "external_compute": False,
        "network_provider_call": False,
        "persistent_writes": False,
        "claim_release": "draft_only",
    }


def test_campaign_dry_run_cli_emits_receipt_from_spec_file(tmp_path: Path) -> None:
    runner = CliRunner()
    repo_root = Path(__file__).resolve().parents[3]
    spec_file = repo_root / "examples" / "campaign_specs" / "dry_run_plan_alpha.json"

    result = runner.invoke(
        app,
        [
            "campaign",
            "dry-run",
            "--spec-file",
            str(spec_file),
            "--workdir",
            str(tmp_path),
        ],
    )

    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["schema_version"] == "chem_compute.cli.campaign_dry_run.v1"
    assert payload["campaign_id"] == "campaign.example.plan.alpha"
    _assert_crossref_provider_metadata(payload)
    assert payload["workflow"]["nodes"][-1] == {
        "node_id": "claim_review",
        "ref": {
            "id": "claim.campaign.example.plan.alpha.hypothesis.example.plan.alpha.draft",
            "type": "claim",
        },
        "depends_on": ["update_knowledge"],
    }
    assert payload["run"]["status"] == "succeeded"
    _assert_run_observations(payload, "run.noop.task.example.plan.vasp.alpha.local.noop")
    _assert_run_artifact_receipts(payload, "run.noop.task.example.plan.vasp.alpha.local.noop")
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
    assert payload["task"]["method_profile_id"] == "vasp.dry_run.skeleton.v1"
    assert payload["input_bundle"]["task_id"] == "task.example.plan.vasp.alpha"
    assert payload["input_bundle"]["workdir"] == str(tmp_path.resolve())
    assert payload["input_bundle"]["artifact_count"] == 0
    assert payload["validation_gate"]["gate_id"] == "vasp.default.validate"
    assert payload["validation_gate"]["status"] == "pass"
    assert payload["validation_gate"]["evidence_refs"] == ["vasp.dry_run.skeleton.v1"]
    assert payload["validation_gate"]["metrics"] == {}
    assert payload["runner_gates"]["authorization"]["status"] == "pass"
    assert payload["runner_gates"]["authorization"]["evidence_refs"] == [
        "auth.ticket.cli.campaign.example.plan.alpha.dry_run"
    ]
    assert payload["runner_gates"]["authorization"]["metrics"] == {}
    assert payload["runner_gates"]["resource_budget"]["gate_id"] == (
        "core.noop_runner.resource_budget"
    )
    assert payload["runner_gates"]["resource_budget"]["metrics"] == {}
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
    assert payload["evidence"]["claim_eligibility"] == "engineering_validation"
    assert payload["evidence"]["metadata"]["parser_replay"]["parser_id"] == (
        "vasp.oszicar.fixture_replay.v1"
    )
    assert payload["claim"]["state"] == "draft"
    _assert_claim_binding(
        payload, "evidence.campaign.example.plan.alpha.task.example.plan.vasp.alpha.dry_run"
    )
    _assert_claim_release_policy(payload)
    _assert_claim_support_gate(
        payload,
        claim_id="claim.campaign.example.plan.alpha.hypothesis.example.plan.alpha.draft",
        evidence_id="evidence.campaign.example.plan.alpha.task.example.plan.vasp.alpha.dry_run",
    )
    _assert_knowledge_projection_graph(
        payload,
        "hypothesis.example.plan.alpha",
        "evidence.campaign.example.plan.alpha.task.example.plan.vasp.alpha.dry_run",
        "claim.campaign.example.plan.alpha.hypothesis.example.plan.alpha.draft",
    )
    assert payload["safety"]["external_compute"] is False
    assert payload["safety"]["network_provider_call"] is False
    assert payload["safety"]["claim_release"] == "draft_only"


def test_campaign_dry_run_cli_emits_receipt_from_inline_spec(tmp_path: Path) -> None:
    runner = CliRunner()
    spec = {
        "schema_version": "chem_compute.campaign_plan_spec.v1",
        "campaign_id": "campaign.cli.inline.alpha",
        "hypothesis": {
            "id": "hypothesis.cli.inline.alpha",
            "text": "Candidate alpha may improve inline dry-run receipt wiring.",
        },
        "literature_query": {
            "query": "dry run oxide catalysis",
            "provider_id": "provider.crossref",
            "rows": 3,
        },
        "engine": {
            "engine_id": "vasp.default",
            "family": "vasp",
            "method_profile_id": "vasp.dry_run.skeleton.v1",
        },
        "task": {
            "task_id": "task.cli.inline.vasp.alpha",
            "requested_properties": ["dry_run_input_wiring"],
        },
    }

    result = runner.invoke(
        app,
        [
            "campaign",
            "dry-run",
            "--spec",
            json.dumps(spec),
            "--workdir",
            str(tmp_path),
        ],
    )

    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["schema_version"] == "chem_compute.cli.campaign_dry_run.v1"
    assert payload["campaign_id"] == "campaign.cli.inline.alpha"
    assert payload["hypothesis"] == {
        "id": "hypothesis.cli.inline.alpha",
        "text": "Candidate alpha may improve inline dry-run receipt wiring.",
    }
    _assert_crossref_provider_metadata(payload)
    assert payload["literature"]["request"]["params"]["rows"] == "3"
    assert payload["workflow"]["nodes"][1] == {
        "node_id": "render_engine_inputs",
        "ref": {"id": "task.cli.inline.vasp.alpha", "type": "calculation_task"},
        "depends_on": ["hypothesis_refine"],
    }
    assert payload["run"]["status"] == "succeeded"
    _assert_run_observations(payload, "run.noop.task.cli.inline.vasp.alpha.local.noop")
    _assert_run_artifact_receipts(payload, "run.noop.task.cli.inline.vasp.alpha.local.noop")
    _assert_run_provenance_events(
        payload,
        "run.noop.task.cli.inline.vasp.alpha.local.noop",
        "task.cli.inline.vasp.alpha",
        "auth.ticket.cli.campaign.cli.inline.alpha.dry_run",
    )
    _assert_run_registry_entry(
        payload,
        "run.noop.task.cli.inline.vasp.alpha.local.noop",
        "task.cli.inline.vasp.alpha",
        "auth.ticket.cli.campaign.cli.inline.alpha.dry_run",
    )
    assert payload["task"]["method_profile_id"] == "vasp.dry_run.skeleton.v1"
    assert payload["input_bundle"]["task_id"] == "task.cli.inline.vasp.alpha"
    assert payload["input_bundle"]["workdir"] == str(tmp_path.resolve())
    assert payload["input_bundle"]["command_preview"][0] == (
        "dry-run: render VASP input skeleton for profile vasp.dry_run.skeleton.v1"
    )
    assert payload["validation_gate"]["status"] == "pass"
    assert payload["validation_gate"]["severity"] == "info"
    assert payload["validation_gate"]["metrics"] == {}
    assert payload["runner_gates"]["authorization"]["gate_id"] == (
        "core.noop_runner.compute_authorization"
    )
    assert payload["runner_gates"]["authorization"]["metrics"] == {}
    assert payload["runner_gates"]["resource_budget"]["status"] == "pass"
    assert payload["runner_gates"]["resource_budget"]["metrics"] == {}
    assert payload["evidence"]["claim_eligibility"] == "engineering_validation"
    assert payload["claim"]["state"] == "draft"
    _assert_claim_binding(
        payload, "evidence.campaign.cli.inline.alpha.task.cli.inline.vasp.alpha.dry_run"
    )
    _assert_claim_release_policy(payload)
    _assert_claim_support_gate(
        payload,
        claim_id="claim.campaign.cli.inline.alpha.hypothesis.cli.inline.alpha.draft",
        evidence_id="evidence.campaign.cli.inline.alpha.task.cli.inline.vasp.alpha.dry_run",
    )
    _assert_knowledge_projection_graph(
        payload,
        "hypothesis.cli.inline.alpha",
        "evidence.campaign.cli.inline.alpha.task.cli.inline.vasp.alpha.dry_run",
        "claim.campaign.cli.inline.alpha.hypothesis.cli.inline.alpha.draft",
    )
    assert payload["safety"]["external_compute"] is False
    assert payload["safety"]["network_provider_call"] is False
    assert payload["safety"]["claim_release"] == "draft_only"


def test_campaign_dry_run_cli_requires_exactly_one_spec_source(tmp_path: Path) -> None:
    runner = CliRunner()
    spec_file = tmp_path / "campaign_plan_spec.json"
    spec_file.write_text("{}", encoding="utf-8")

    result = runner.invoke(
        app,
        [
            "campaign",
            "dry-run",
            "--spec",
            "{}",
            "--spec-file",
            str(spec_file),
        ],
    )

    assert result.exit_code == 2
    assert "provide exactly one of --spec or --spec-file" in unstyle(result.output)
