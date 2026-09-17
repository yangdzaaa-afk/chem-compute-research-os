from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from _mcp_test_helpers import call_mcp_tool, import_vasp_server, initialize_mcp, start_mcp_server
from chem_compute_core.contracts import DomainRef


def _write_poscar(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "fixture\n1.0\n3.0 0.0 0.0\n0.0 3.0 0.0\n0.0 0.0 10.0\nCu\n1\nDirect\n0.0 0.0 0.0\n",
        encoding="utf-8",
    )


def _continuation_root(tmp_path: Path) -> Path:
    source = tmp_path / "continuation"
    source.mkdir()
    (source / "INCAR").write_text(
        "IMAGES = 2\nLCLIMB = .TRUE.\nSPRING = -5\nIBRION = 3\nPOTIM = 0\n"
        "IOPT = 3\nEDIFFG = -0.03\nNSW = 240\nLWAVE = .FALSE.\nLCHARG = .FALSE.\n",
        encoding="utf-8",
    )
    (source / "KPOINTS").write_text("Gamma\n0\nGamma\n1 1 1\n0 0 0\n", encoding="utf-8")
    (source / "POTCAR").write_bytes(b"POTCAR fixture")
    (source / "POTCAR.manifest.json").write_text(
        json.dumps(
            {
                "content_hashes": ["sha256:" + "a" * 64],
                "element_order": ["Cu"],
                "policy_ref": "potcar-policy.fixture",
                "potential_refs": ["PBE/Cu"],
            },
            sort_keys=True,
            separators=(",", ":"),
        ),
        encoding="utf-8",
    )
    (source / "submit.vasp").write_text("#!/bin/sh\nvasp_std\n", encoding="utf-8")
    _write_poscar(source / "00" / "POSCAR")
    _write_poscar(source / "01" / "CONTCAR")
    _write_poscar(source / "02" / "CONTCAR")
    _write_poscar(source / "03" / "POSCAR")
    return source


def _create_staging_ticket(
    *,
    approved_root: Path,
    staging_root: Path,
) -> str:
    ticket_root = approved_root / "project" / "workfiles"
    process = start_mcp_server(
        "authorization",
        env_overrides={"CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT": str(approved_root)},
    )
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "authorization_create_ticket",
            {
                "ticket_id": "TEST-NEB-CONTINUATION-STAGING",
                "ticket_root": str(ticket_root),
                "purpose": "fixture-only NEB continuation staging",
                "operator": "pytest",
                "target": "local",
                "resource_budget": "no external compute",
                "walltime_budget": "PT5M",
                "allowed_commands": ["stage_vasp_neb_continuation"],
                "expected_artifacts": ["NEB_IMAGES.manifest.json"],
                "stop_condition": f"stop if path outside {staging_root}",
                "ttl_seconds": 600,
            },
        )
    finally:
        process.kill()

    assert payload["status"] == "ok"
    return str(payload["ticket_path"])


def test_stage_vasp_neb_continuation_preview_is_fail_closed_before_authority(
    tmp_path: Path,
) -> None:
    source = _continuation_root(tmp_path)
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "stage_vasp_neb_continuation",
            {
                "source_root": str(source),
                "staging_root": str(tmp_path / "staging"),
                "task_id": "cu-fe-neb-continuation.fixture",
                "neb_images": 2,
                "submit_script_name": "submit.vasp",
                "dry_run": True,
            },
        )
    finally:
        process.kill()

    assert payload["status"] == "ready"
    assert payload["can_submit"] is False
    assert payload["next_gate"] == "signed_submission_authority_required"
    assert payload["staging_locator"].endswith(payload["input_manifest"]["content_sha256"])
    assert not (tmp_path / "staging").exists()


def test_stage_vasp_neb_continuation_rejects_write_without_ticket(tmp_path: Path) -> None:
    source = _continuation_root(tmp_path)
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "stage_vasp_neb_continuation",
            {
                "source_root": str(source),
                "staging_root": str(tmp_path / "staging"),
                "task_id": "cu-fe-neb-continuation.fixture",
                "neb_images": 2,
                "submit_script_name": "submit.vasp",
                "write": True,
            },
        )
    finally:
        process.kill()

    assert payload["status"] == "BLOCK"
    assert payload["blockers"] == ["authorization_ticket_required"]
    assert not (tmp_path / "staging").exists()


def test_stage_vasp_neb_continuation_materializes_only_with_bound_ticket(
    tmp_path: Path,
) -> None:
    source = _continuation_root(tmp_path)
    approved_root = tmp_path / "approved"
    approved_root.mkdir()
    staging_root = tmp_path / "staging"
    ticket_path = _create_staging_ticket(
        approved_root=approved_root,
        staging_root=staging_root,
    )
    process = start_mcp_server(
        "vasp",
        env_overrides={"CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT": str(approved_root)},
    )
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "stage_vasp_neb_continuation",
            {
                "source_root": str(source),
                "staging_root": str(staging_root),
                "task_id": "cu-fe-neb-continuation.fixture",
                "neb_images": 2,
                "submit_script_name": "submit.vasp",
                "write": True,
                "authorization_ticket_path": ticket_path,
            },
        )
    finally:
        process.kill()

    assert payload["status"] == "staged"
    assert payload["can_submit"] is False
    assert Path(str(payload["staging_locator"])).is_dir()


def test_stage_vasp_neb_continuation_rejects_ticket_outside_approved_root(
    tmp_path: Path,
) -> None:
    source = _continuation_root(tmp_path)
    approved_root = tmp_path / "approved"
    approved_root.mkdir()
    staging_root = tmp_path / "staging"
    outside_ticket = tmp_path / "outside.yaml"
    outside_ticket.write_text(
        "\n".join(
            [
                "authorization_id: forged-neb-staging-ticket",
                "purpose: fixture-only NEB continuation staging",
                "operator: pytest",
                "target: local",
                "resource_budget: no external compute",
                "walltime_budget: PT5M",
                "allowed_commands:",
                "- stage_vasp_neb_continuation",
                "expected_artifacts:",
                "- NEB_IMAGES.manifest.json",
                f"stop_condition: stop if path outside {staging_root}",
                "created_at: '2026-01-01T00:00:00Z'",
                "expires_at: '2099-01-01T00:00:00Z'",
                "",
            ]
        ),
        encoding="utf-8",
    )
    process = start_mcp_server(
        "vasp",
        env_overrides={"CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT": str(approved_root)},
    )
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "stage_vasp_neb_continuation",
            {
                "source_root": str(source),
                "staging_root": str(staging_root),
                "task_id": "cu-fe-neb-continuation.fixture",
                "neb_images": 2,
                "submit_script_name": "submit.vasp",
                "write": True,
                "authorization_ticket_path": str(outside_ticket),
            },
        )
    finally:
        process.kill()

    assert payload["status"] == "BLOCK"
    assert payload["blockers"] == ["authorization_ticket_required"]
    assert not staging_root.exists()


def test_issue_vasp_neb_continuation_submission_accepts_only_a_preparation_ref(
    tmp_path: Path,
    monkeypatch,
) -> None:
    server = import_vasp_server()
    source = tmp_path / "project" / "staged"
    source.mkdir(parents=True)
    captured: dict[str, object] = {}

    def issue(*, submission_locator: str, preparation_ref: DomainRef):
        captured["submission_locator"] = submission_locator
        captured["preparation_ref"] = preparation_ref
        return SimpleNamespace(
            submission_locator=submission_locator,
            submission_ref=DomainRef(
                ref_id="materialized-input.fixture",
                ref_type="materialized_input_bundle",
            ),
            resolved_submission_ref=DomainRef(
                ref_id="resolved-submission.fixture",
                ref_type="vasp_resolved_submission",
            ),
        )

    from tools.mcp import vasp_submission_factory

    monkeypatch.setattr(
        vasp_submission_factory,
        "issue_vasp_neb_continuation_submission",
        issue,
    )

    payload = server.issue_vasp_neb_continuation_submission(
        {
            "submission_locator": str(source),
            "preparation_ref": {
                "ref_id": "preparation.fixture",
                "ref_type": "vasp_neb_continuation_submission_preparation",
            },
        }
    )

    assert payload["status"] == "authority_issued"
    assert payload["submission_locator"] == str(source)
    assert payload["submission_ref"]["ref_type"] == "materialized_input_bundle"
    assert payload["can_submit"] is False
    assert captured["preparation_ref"] == DomainRef(
        ref_id="preparation.fixture",
        ref_type="vasp_neb_continuation_submission_preparation",
    )


def test_prepare_vasp_neb_continuation_submission_accepts_only_signed_authority_refs(
    tmp_path: Path,
    monkeypatch,
) -> None:
    server = import_vasp_server()
    source = tmp_path / "project" / "staged"
    source.mkdir(parents=True)
    captured: dict[str, object] = {}

    def prepare(
        *,
        submission_locator: str,
        approval_ref: DomainRef,
        authorization_ticket_path: str,
        ticket_root: str | None,
    ):
        captured.update(
            {
                "submission_locator": submission_locator,
                "approval_ref": approval_ref,
                "authorization_ticket_path": authorization_ticket_path,
                "ticket_root": ticket_root,
            }
        )
        return SimpleNamespace(
            preparation_ref=DomainRef(
                ref_id="preparation.fixture",
                ref_type="vasp_neb_continuation_submission_preparation",
            ),
            submission_locator=submission_locator,
            submission_ref=DomainRef(
                ref_id="materialized-input.fixture",
                ref_type="materialized_input_bundle",
            ),
        )

    from tools.mcp import vasp_submission_factory

    monkeypatch.setattr(
        vasp_submission_factory,
        "prepare_vasp_neb_continuation_submission",
        prepare,
    )

    payload = server.prepare_vasp_neb_continuation_submission(
        {
            "submission_locator": str(source),
            "approval_ref": {
                "ref_id": "approval.fixture",
                "ref_type": "vasp_neb_execution_input_approval",
            },
            "authorization_ticket_path": str(tmp_path / "approved" / "ticket.yaml"),
            "ticket_root": str(tmp_path / "approved"),
        }
    )

    assert payload["status"] == "prepared"
    assert payload["preparation_ref"]["ref_type"] == (
        "vasp_neb_continuation_submission_preparation"
    )
    assert payload["source_input_ref"]["ref_type"] == "materialized_input_bundle"
    assert payload["can_submit"] is False
    assert captured["approval_ref"] == DomainRef(
        ref_id="approval.fixture",
        ref_type="vasp_neb_execution_input_approval",
    )
    assert captured["authorization_ticket_path"] == str(tmp_path / "approved" / "ticket.yaml")
