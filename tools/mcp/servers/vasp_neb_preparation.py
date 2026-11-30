"""Existing NEB consistency and continuation preparation."""

from __future__ import annotations

from pathlib import Path

from chem_mcp_shared import JsonDict


def vasp_neb_input_consistency_gate(arguments: JsonDict) -> JsonDict:
    from servers.vasp_compute_audit import parse_vasp_audit_poscar
    from servers.vasp_input_contracts import normalize_incar_mapping

    initial = parse_vasp_audit_poscar(Path(str(arguments["initial_poscar"])).resolve())
    final = parse_vasp_audit_poscar(Path(str(arguments["final_poscar"])).resolve())
    incar = normalize_incar_mapping(arguments.get("incar") or {})
    blockers = []
    warnings = []
    if not initial.get("parseable"):
        blockers.append("neb_initial_endpoint_unparseable")
    if not final.get("parseable"):
        blockers.append("neb_final_endpoint_unparseable")
    if initial.get("atom_count") != final.get("atom_count"):
        blockers.append("neb_endpoint_atom_count_mismatch")
    if initial.get("symbols") != final.get("symbols"):
        blockers.append("neb_endpoint_species_order_mismatch")
    if initial.get("counts") != final.get("counts"):
        blockers.append("neb_endpoint_species_count_mismatch")
    if (
        "IMAGES" in incar
        and arguments.get("neb_images") is not None
        and str(incar["IMAGES"]) != str(arguments.get("neb_images"))
    ):
        blockers.append("neb_images_incar_mismatch")
    if incar.get("ISIF") and str(incar["ISIF"]) != "2":
        warnings.append("neb_usually_requires_fixed_cell_isif_2")
    if "LCLIMB" not in incar:
        warnings.append("neb_missing_lclimb")
    if str(incar.get("IBRION")) == "3" and "IOPT" not in incar:
        warnings.append("neb_ibrion_3_without_vtst_iopt")
    return {
        "schema_version": "chem_compute_vasp_neb_input_consistency_gate.v1",
        "gate_status": "PASS" if not blockers else "BLOCK",
        "blockers": sorted(set(blockers)),
        "warnings": sorted(set(warnings)),
        "initial_endpoint": {
            "path": initial.get("path"),
            "parseable": initial.get("parseable"),
            "symbols": initial.get("symbols"),
            "counts": initial.get("counts"),
            "atom_count": initial.get("atom_count"),
        },
        "final_endpoint": {
            "path": final.get("path"),
            "parseable": final.get("parseable"),
            "symbols": final.get("symbols"),
            "counts": final.get("counts"),
            "atom_count": final.get("atom_count"),
        },
        "publication_ready": False,
        "can_promote_to_success": False,
    }


def stage_vasp_neb_continuation(arguments: JsonDict) -> JsonDict:
    from chem_compute_vasp.neb_continuation_staging import (
        VaspNebContinuationStagingError,
        VaspNebContinuationStagingRequest,
        VaspNebContinuationStagingService,
    )

    from servers.vasp_submit_authorization import validate_vasp_continuation_staging_authorization

    request = VaspNebContinuationStagingRequest(
        source_root=Path(str(arguments["source_root"])),
        staging_root=Path(str(arguments["staging_root"])),
        task_id=str(arguments["task_id"]),
        neb_images=int(arguments["neb_images"]),
        submit_script_name=str(arguments["submit_script_name"]),
    )
    service = VaspNebContinuationStagingService()
    try:
        plan = service.plan(request)
    except (OSError, ValueError, VaspNebContinuationStagingError) as exc:
        return {
            "status": "BLOCK",
            "blockers": [str(exc)],
            "submission_performed": False,
            "can_submit": False,
            "side_effect_level": "P0_readonly",
            "publication_ready": False,
        }

    dry_run = bool(arguments.get("dry_run", not arguments.get("write")))
    write = bool(arguments.get("write")) and not dry_run
    authorization_arguments = dict(arguments)
    authorization_arguments["workdir"] = str(plan.staged_locator)
    authorization = (
        validate_vasp_continuation_staging_authorization(
            authorization_arguments,
            action="stage_vasp_neb_continuation",
            expected_artifacts=["NEB_IMAGES.manifest.json"],
        )
        if write
        else {"status": "not_required"}
    )
    if write and authorization.get("status") != "authorized":
        return {
            "status": "BLOCK",
            "blockers": ["authorization_ticket_required"],
            "staging_locator": str(plan.staged_locator),
            "input_manifest": plan.input_manifest.model_dump(mode="json"),
            "authorization": authorization,
            "submission_performed": False,
            "can_submit": False,
            "side_effect_level": "P0_readonly",
            "publication_ready": False,
        }

    try:
        receipt = service.materialize(plan) if write else None
    except (OSError, ValueError, VaspNebContinuationStagingError) as exc:
        return {
            "status": "BLOCK",
            "blockers": [str(exc)],
            "staging_locator": str(plan.staged_locator),
            "input_manifest": plan.input_manifest.model_dump(mode="json"),
            "authorization": authorization,
            "submission_performed": False,
            "can_submit": False,
            "side_effect_level": "P2_local_file_write" if write else "P0_readonly",
            "publication_ready": False,
        }
    return {
        "status": "staged" if receipt is not None else "ready",
        "dry_run": dry_run,
        "write": write,
        "staging_locator": str(plan.staged_locator),
        "input_manifest": plan.input_manifest.model_dump(mode="json"),
        "image_lineage": [
            {
                "image_id": item.image_id,
                "source_relative_path": item.source_relative_path,
                "target_relative_path": item.target_relative_path,
                "sha256": item.sha256,
            }
            for item in plan.image_lineage
        ],
        "lineage_manifest_sha256": (
            receipt.lineage_manifest_sha256 if receipt is not None else None
        ),
        "already_materialized": receipt.already_materialized if receipt is not None else False,
        "authorization": authorization,
        "next_gate": "signed_submission_authority_required",
        "submission_performed": False,
        "can_submit": False,
        "side_effect_level": "P2_local_file_write" if write else "P0_readonly",
        "publication_ready": False,
        "can_promote_to_success": False,
    }


def issue_vasp_neb_continuation_submission(arguments: JsonDict) -> JsonDict:
    from chem_compute_core import DomainRef

    try:
        preparation_ref = DomainRef.model_validate(arguments["preparation_ref"])
        if preparation_ref.ref_type != "vasp_neb_continuation_submission_preparation":
            raise ValueError("preparation_ref_type_invalid")
        try:
            from tools.mcp import vasp_submission_factory
        except ImportError:
            import vasp_submission_factory  # type: ignore[no-redef]

        receipt = vasp_submission_factory.issue_vasp_neb_continuation_submission(
            submission_locator=str(arguments["submission_locator"]),
            preparation_ref=preparation_ref,
        )
    except Exception as exc:
        return {
            "status": "BLOCK",
            "blockers": [getattr(exc, "blocker", str(exc))],
            "submission_performed": False,
            "can_submit": False,
            "side_effect_level": "P0_readonly",
            "publication_ready": False,
            "can_promote_to_success": False,
        }
    return {
        "status": "authority_issued",
        "submission_locator": receipt.submission_locator,
        "submission_ref": receipt.submission_ref.model_dump(mode="json"),
        "resolved_submission_ref": receipt.resolved_submission_ref.model_dump(mode="json"),
        "next_gate": "canonical_submission_preflight_required",
        "submission_performed": False,
        "can_submit": False,
        "side_effect_level": "P3_project_authority_write",
        "publication_ready": False,
        "can_promote_to_success": False,
    }


def prepare_vasp_neb_continuation_submission(arguments: JsonDict) -> JsonDict:
    from chem_compute_core import DomainRef

    try:
        approval_ref = DomainRef.model_validate(arguments["approval_ref"])
        if approval_ref.ref_type != "vasp_neb_execution_input_approval":
            raise ValueError("approval_ref_type_invalid")
        try:
            from tools.mcp import vasp_submission_factory
        except ImportError:
            import vasp_submission_factory  # type: ignore[no-redef]

        receipt = vasp_submission_factory.prepare_vasp_neb_continuation_submission(
            submission_locator=str(arguments["submission_locator"]),
            approval_ref=approval_ref,
            authorization_ticket_path=str(arguments["authorization_ticket_path"]),
            ticket_root=(str(arguments["ticket_root"]) if arguments.get("ticket_root") else None),
        )
    except Exception as exc:
        return {
            "status": "BLOCK",
            "blockers": [getattr(exc, "blocker", str(exc))],
            "submission_performed": False,
            "can_submit": False,
            "side_effect_level": "P0_readonly",
            "publication_ready": False,
            "can_promote_to_success": False,
        }
    return {
        "status": "prepared",
        "preparation_ref": receipt.preparation_ref.model_dump(mode="json"),
        "submission_locator": receipt.submission_locator,
        "source_input_ref": receipt.submission_ref.model_dump(mode="json"),
        "next_gate": "canonical_submission_reference_issuance_required",
        "submission_performed": False,
        "can_submit": False,
        "side_effect_level": "P3_project_authority_write",
        "publication_ready": False,
        "can_promote_to_success": False,
    }
