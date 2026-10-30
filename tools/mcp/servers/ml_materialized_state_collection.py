"""Recover an energy source from the original collection and saved local receipts."""

from __future__ import annotations

import json
from pathlib import Path

from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    configured_execution_mode,
)
from chem_compute_vasp.modeling import VaspCollectedEnergySource
from chem_mcp_shared import ToolSpec
from jsonschema import Draft202012Validator

from servers import authorization as auth
from servers.ml_state_artifact_archive import (
    MAX_ARCHIVE_BYTES,
    _checkpoint,
    _destination,
    _load,
    _OriginalRunner,
    _scoped_store,
)
from servers.ml_state_artifact_materialization import _ordinary_receipt, _read_receipt, _receipt
from servers.ml_state_artifact_read import _schema as read_schema
from servers.ml_state_collection import ml_train_prepare_published_state_collection
from servers.ml_state_dispatch import _COLLECT_FILES
from servers.ml_training_publication import _path
from servers.vasp_electrochemistry_tools import (
    _check_source_paths,
    _collected_read_scope,
    _collected_scope_result,
    _collected_scope_schema,
)

MAX_TOTAL_BYTES = 256 * 1024**2


def _schema():
    schema = read_schema()
    for name in ("filename", "max_bytes", "project_lease_path"):
        schema["properties"].pop(name)
        schema["required"].remove(name)
    text = {"type": "string", "minLength": 1}
    digest = {"type": "string", "pattern": "^[0-9a-f]{64}$"}
    pinned = {
        "type": "object",
        "properties": {
            "checkpoint_path": text,
            "checkpoint_sha256": digest,
            "receipt_path": text,
            "receipt_sha256": digest,
        },
        "required": ["checkpoint_path", "checkpoint_sha256", "receipt_path", "receipt_sha256"],
        "additionalProperties": False,
    }
    source = VaspCollectedEnergySource.model_json_schema()
    schema["$defs"].update(source["$defs"])
    schema["properties"].update(
        materializations={
            "type": "object",
            "properties": {name: pinned for name in _COLLECT_FILES},
            "required": list(_COLLECT_FILES),
            "additionalProperties": False,
        },
        energy_selection={
            "type": "object",
            "properties": {
                name: source["properties"][name]
                for name in ("energy_kind", "reference_state_refs", "correction_terms")
            },
            "required": ["energy_kind", "reference_state_refs"],
            "additionalProperties": False,
        },
        max_total_bytes={"type": "integer", "minimum": 0, "maximum": MAX_TOTAL_BYTES},
        expected_recovery_sha256=digest,
    )
    schema["required"].extend(["materializations", "energy_selection", "max_total_bytes"])
    return _collected_scope_schema(schema)


def tools():
    return [
        ToolSpec(
            name="ml_train_prepare_materialized_state_collection",
            description=(
                "Recover one energy source from original completed fixed-state inspection/runtime/collection digests "
                "and exactly seven materializations keyed by original filenames. Each pin supplies checkpoint_path/sha256 "
                "and receipt_path/sha256. Require explicit strict integer max_total_bytes (0..256 MiB; each file <=128 MiB) "
                "and energy_selection with energy_kind/reference_state_refs and optional correction_terms. Derive all "
                "run/state/structure/method/atom/artifact identities from original history, never caller-filled bundle or "
                "file mappings. Revalidate historical admissions, archives and unchanged same-directory local files, "
                "then reuse published-state input preparation; recheck sources/files before returning source/review context "
                "and hash-pinned replay_request. No current lease or environment write permission needed. Collected files "
                "remain project-local unless current collected_read_root explicitly admits them within the configured "
                "evidence root; original materialization evidence scope remains required. "
                "No transport, tickets, writes, queue changes, reviews, training or scientific qualification. Daily modes "
                "only. Receipt pins do not grant read scope or authenticate issuers; observations are not atomic."
            ),
            input_schema=_schema(),
            handler=ml_train_prepare_materialized_state_collection,
            annotations={
                "readOnlyHint": True,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": False,
            },
        )
    ]


def ml_train_prepare_materialized_state_collection(arguments):
    mode = active_execution_mode() or configured_execution_mode()
    state = {"runtime_store_open_attempted": False}
    attempted = False

    def result(**values):
        return {
            "schema_version": "chem.compute.ml.materialized-state-collection.v1",
            "status": "BLOCK",
            "execution_mode": mode.value,
            **state,
            "readback_attempted": attempted,
            "side_effects_executed": False,
            "original_collection_verified": False,
            "local_files_verified": False,
            "review_gates_created": False,
            "queue_mutation_performed": False,
            "runner_dispatch_permitted": False,
            "training_executed": False,
            "qualification_ceiling": "engineering_validation_only",
            **values,
        }

    if mode not in {ExecutionMode.ASSIST, ExecutionMode.REPRODUCIBLE}:
        return result(blockers=["materialized_state_collection_daily_mode_required"])
    try:
        payload = json.loads(json.dumps(arguments, allow_nan=False))
        if (
            not Draft202012Validator(_schema()).is_valid(payload)
            or type(payload["max_total_bytes"]) is not int
        ):
            raise ValueError("materialized state collection request schema invalid")
        collection_scope = _collected_read_scope(payload)
        # Admit all saved-record paths before opening original journals/readers.
        with auth.project_authorization_scope(payload["project_root"], read_only=True):
            evidence = auth.configured_authorization_context(
                payload["runtime"]["authorization_context"], create_directories=False
            )["evidence_root"]
        for pin in payload["materializations"].values():
            for key in ("checkpoint_path", "receipt_path"):
                _path([evidence], pin[key])
        common = {
            **payload,
            "filename": "OUTCAR",
            "max_bytes": min(payload["max_total_bytes"], MAX_ARCHIVE_BYTES),
        }
        attempted = True
        _runtime, source, accepted_evidence = _load(common, mode, state)
        if evidence != accepted_evidence:
            raise ValueError("materialized state collection evidence scope mismatch")
        runner = _OriginalRunner(source, state)
        collection = runner.read_artifact_collection(source[7])
        names = source[7].collection_package.expected_required_files
        if tuple(names) != tuple(_COLLECT_FILES):
            raise ValueError("materialized state requires the original seven-file collection")
        originals = dict(zip(names, collection.artifact_bundle.artifacts, strict=True))
        if (
            any(a.byte_size > MAX_ARCHIVE_BYTES for a in originals.values())
            or sum(a.byte_size for a in originals.values()) > payload["max_total_bytes"]
        ):
            raise ValueError("materialized state exceeds caller payload budget")

        def restore():
            receipts = {}
            documents = {}
            for name in names:
                pin = payload["materializations"][name]
                per_file = {**common, **pin, "filename": name}
                checkpoint = _checkpoint(
                    per_file,
                    evidence,
                    {"path": pin["checkpoint_path"], "sha256": pin["checkpoint_sha256"]},
                )
                documents[name] = _receipt(
                    per_file,
                    evidence,
                    {"path": pin["receipt_path"], "sha256": pin["receipt_sha256"]},
                    checkpoint,
                )
                receipt = _ordinary_receipt(documents[name])
                if sha(receipt.original_artifact.model_dump(mode="json")) != sha(
                    originals[name].model_dump(mode="json")
                ):
                    raise ValueError("materialized artifact differs from original collection")
                receipts[name] = receipt
            if len({r.request.destination_directory for r in receipts.values()}) != 1:
                raise ValueError("materialized state requires one original output directory")
            # Every collected-file path must be admitted before any local payload
            # is restored. Original record/archive scope does not grant this scope.
            _check_source_paths(
                Path(payload["project_root"]).resolve(),
                {
                    "output_directory": receipts["OUTCAR"].request.destination_directory,
                    "input_binding": True,
                },
                collected_read_root=collection_scope,
            )
            for name, receipt in receipts.items():
                destination, _ = _destination(
                    receipt.request.checkpoint.request.destination.model_dump(mode="json"), evidence
                )
                _read_receipt(
                    documents[name],
                    runner=runner,
                    artifact_store=_scoped_store(destination.profile, evidence),
                    collection_request=source[7],
                )
            return receipts

        receipts = restore()
        spec, config, handle = source[2:5]
        prepared = spec.task_payload["prepared_input"]["render_receipt"]["request"]
        ids = {name: a.artifact_id for name, a in originals.items()}
        context = {
            "task_id": spec.task_id,
            "run_id": handle.run_id,
            "state_ref": spec.task_payload["state_ref"],
            "output_directory": receipts["OUTCAR"].request.destination_directory,
            "artifact_bundle": collection.artifact_bundle.model_dump(mode="json"),
            "file_artifact_ids": {
                name: ids[name] for name in ("OUTCAR", "vasprun.xml", "CONTCAR", "POSCAR")
            },
            "collection_evidence_ref": "runner.collection." + payload["expected_collection_sha256"],
            "execution_evidence_ref": "runner.acceptance."
            + sha(source[5](handle).model_dump(mode="json")),
            "expected_atom_count": len(prepared["coordinate_set"]["atom_labels"]),
            "structure_identity_ref": spec.task_payload["structure_identity_ref"],
            "method_profile_ref": prepared["method_profile"]["profile_id"],
            **payload["energy_selection"],
        }
        prepared_source = ml_train_prepare_published_state_collection(
            {
                "project_root": payload["project_root"],
                **_collected_scope_result(collection_scope),
                **(
                    {"artifact_read_root": payload["artifact_read_root"]}
                    if "artifact_read_root" in payload
                    else {}
                ),
                "publication_binding_path": config.publication_binding_path,
                "publication_binding_sha256": config.publication_binding_sha256,
                "source": context,
                "input_file_artifact_ids": {
                    name: ids[name] for name in ("POSCAR", "INCAR", "KPOINTS", "POTCAR")
                },
            }
        )
        if prepared_source["status"] != "ok":
            return result(blockers=prepared_source["blockers"])
        source[9]()
        if {n: r.receipt_id for n, r in restore().items()} != {
            n: r.receipt_id for n, r in receipts.items()
        }:
            raise ValueError("materialized state receipt identity changed")
        identity = {
            **_collected_scope_result(collection_scope),
            "source": prepared_source["source"],
            "source_sha256": prepared_source["source_sha256"],
            "review_context_ref": prepared_source["review_context_ref"],
            "required_review_evidence_refs": prepared_source["required_review_evidence_refs"],
            "materialization_receipt_ids": {n: r.receipt_id for n, r in receipts.items()},
            "original_collection_sha256": payload["expected_collection_sha256"],
            "materializations": payload["materializations"],
        }
        digest = sha(identity)
        if payload.get("expected_recovery_sha256", digest) != digest:
            raise ValueError("materialized state recovery differs from saved result")
        return result(
            status="ok",
            blockers=[],
            **identity,
            recovery_sha256=digest,
            replay_request={
                **payload,
                **_collected_scope_result(collection_scope),
                "expected_recovery_sha256": digest,
            },
            original_collection_verified=True,
            local_files_verified=True,
            published_inputs_verified=True,
            queue_binding_verified=True,
        )
    except Exception as error:
        return result(
            blockers=["materialized_state_collection_failed"],
            exception_type=type(error).__name__,
        )
