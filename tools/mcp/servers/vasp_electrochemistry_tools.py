"""Daily, read-only project adapter for collected VASP energy and reaction labels."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from chem_compute_core.engine_worker import worker_artifact_read_root
from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    configured_execution_mode,
)
from chem_compute_vasp.modeling import (
    ElectrochemicalReactionRequest,
    VaspCollectedEnergyReceipt,
    VaspCollectedEnergyRequest,
    VaspCollectedEnergySource,
    bind_vasp_collected_energy_state,
    derive_collected_electrochemical_reaction_label,
    validate_vasp_collected_energy_receipt,
    vasp_collected_energy_review_ref,
)
from chem_mcp_shared import JsonDict, ToolSpec
from jsonschema import Draft202012Validator
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from servers.authorization import (
    AuthorizationTicketRootPolicyError,
    assert_no_reparse_path,
    resolve_project_root,
)

Operation = Literal["source_context", "bind_state", "restore_state", "derive_label"]
_FILES = ("OUTCAR", "vasprun.xml", "CONTCAR", "POSCAR")


class _ProjectRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    project_root: str = Field(min_length=1)
    collected_read_root: str | None = Field(default=None, min_length=1)


class _SourceRequest(_ProjectRequest):
    source: VaspCollectedEnergySource


class _BindRequest(_ProjectRequest):
    request: VaspCollectedEnergyRequest


class _RestoreRequest(_ProjectRequest):
    receipt: VaspCollectedEnergyReceipt


class _LabelRequest(_ProjectRequest):
    request: ElectrochemicalReactionRequest
    energy_receipts: tuple[VaspCollectedEnergyReceipt, ...] = Field(min_length=2, max_length=256)


_MODELS = {
    "source_context": _SourceRequest,
    "bind_state": _BindRequest,
    "restore_state": _RestoreRequest,
    "derive_label": _LabelRequest,
}


def _schema(operation: Operation) -> JsonDict:
    schema = _MODELS[operation].model_json_schema()

    def reject_unknown(value: object) -> None:
        if isinstance(value, dict):
            # Preserve arbitrary-key metadata, metric, stoichiometry and file
            # mappings; only record-shaped objects have named properties.
            if value.get("type") == "object" and "properties" in value:
                value["additionalProperties"] = False
            for child in value.values():
                reject_unknown(child)
        elif isinstance(value, list):
            for child in value:
                reject_unknown(child)

    reject_unknown(schema)
    return _collected_scope_schema(schema)


def _collected_scope_schema(schema: JsonDict) -> JsonDict:
    schema["properties"]["collected_read_root"] = {
        "type": ["string", "null"],
        "minLength": 1,
        "description": (
            "Optional explicit current absolute collected-file read directory within "
            "CHEM_COMPUTE_EVIDENCE_ROOT, without links, traversal or source-tree overlap. "
            "Only output_directory and its four/seven collected files; grants no write, "
            "CSV, queue, publication or model scope. Redeclare at each top-level call/replay; "
            "saved receipts and nested feedback never grant this scope."
        ),
    }
    return schema


def _collected_read_scope(arguments: JsonDict) -> Path | None:
    value = arguments.get("collected_read_root")
    if value is None:
        return None
    try:
        if not isinstance(value, str) or any(ord(c) < 32 or ord(c) == 127 for c in value):
            raise ValueError("invalid collected directory")
        return worker_artifact_read_root(Path(value))
    except (ValueError, OSError) as exc:
        raise AuthorizationTicketRootPolicyError("collected_read_scope_invalid") from exc


def _collected_scope_result(scope: Path | None) -> JsonDict:
    return {} if scope is None else {"collected_read_root": str(scope)}


def tools() -> list[ToolSpec]:
    descriptions = {
        "source_context": (
            "Validate a declared project-local source context and return its review-context "
            "hash reference. Checks path scope and file presence but does NOT read file bytes "
            "or create passing reviews. Save the context and obtain explicit convergence and "
            "structure reviews citing it before bind_state."
        ),
        "bind_state": (
            "Reparse four project-local collected files, compare their actual hashes/sizes "
            "to the expected core artifact manifest and explicit reviews. An explicit "
            "input_binding additionally checks prepared structure/method identity and all "
            "four collected input contents against the pinned daily receipt. Return a "
            "complete replayable energy-state receipt. Energy kind is explicit and required."
        ),
        "restore_state": (
            "Re-read original project-local files and rederive an entire saved energy-state "
            "receipt, rejecting source or derived-content drift even with a recomputed hash. "
            "Original files must remain available; this does not persist artifacts."
        ),
        "derive_label": (
            "Revalidate every saved energy-state receipt against its original project-local "
            "files, require exact state coverage and one energy kind, and derive a reaction "
            "label plus the existing ML dataset-row contract. Does not write a dataset."
        ),
    }
    handlers = {
        "source_context": vasp_electrochemistry_source_context,
        "bind_state": vasp_electrochemistry_bind_state,
        "restore_state": vasp_electrochemistry_restore_state,
        "derive_label": vasp_electrochemistry_derive_label,
    }
    return [
        ToolSpec(
            name="vasp_electrochemistry_" + operation,
            description=description
            + (
                " Daily assist/reproducible only; read-only engineering consistency. Does not "
                "authenticate collection/review issuers, qualify science, train or dispatch."
                " Optional collected_read_root explicitly admits external collected files within "
                "the current evidence root; redeclare on every call, including restore/label. "
                "It grants no write or other input scope."
            ),
            input_schema=_schema(operation),
            handler=handlers[operation],
            annotations={
                "readOnlyHint": True,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": False,
            },
        )
        for operation, description in descriptions.items()
    ]


def _check_source_paths(
    project: Path, source: object, *, collected_read_root: Path | None = None
) -> Path:
    if not isinstance(source, dict):
        raise ValueError("full collected source JSON is required")
    value = source.get("output_directory")
    if not isinstance(value, str) or not value.strip():
        raise AuthorizationTicketRootPolicyError("vasp_electrochemistry_source_path_invalid")
    root = Path(value)
    base = project if root.is_relative_to(project) else collected_read_root
    if (
        not root.is_absolute()
        or ".." in root.parts
        or any(ord(c) < 32 or ord(c) == 127 for c in value)
        or base is None
        or not root.is_relative_to(base)
    ):
        raise AuthorizationTicketRootPolicyError("vasp_electrochemistry_source_path_invalid")
    try:
        assert_no_reparse_path(base, root)
        if not root.is_dir() or not root.resolve().is_relative_to(base):
            raise AuthorizationTicketRootPolicyError("vasp_electrochemistry_source_path_invalid")
        names = (*_FILES, *(("INCAR", "KPOINTS", "POTCAR") if source.get("input_binding") else ()))
        for name in names:
            path = root / name
            assert_no_reparse_path(base, path)
            if not path.is_file() or not path.resolve().is_relative_to(base):
                raise AuthorizationTicketRootPolicyError(
                    "vasp_electrochemistry_source_path_invalid"
                )
    except AuthorizationTicketRootPolicyError as exc:
        raise AuthorizationTicketRootPolicyError(
            "vasp_electrochemistry_source_path_invalid"
        ) from exc
    return base


def _check_all_paths(project: Path, payload: JsonDict, operation: Operation) -> Path | None:
    scope = _collected_read_scope(payload)
    if operation == "source_context":
        sources = [payload["source"]]
    elif operation == "bind_state":
        sources = [payload["request"]]
    elif operation == "restore_state":
        sources = [payload["receipt"]["request"]]
    else:
        if payload["request"].get("decision_context") is not None:
            raise ValueError("daily collected-label request must not contain decision_context")
        sources = [receipt["request"] for receipt in payload["energy_receipts"]]
    # Admit ALL paths before constructing domain models or reading any source.
    # Artifact URI strings are provenance only; domain code never fetches them.
    for source in sources:
        _check_source_paths(project, source, collected_read_root=scope)
    return scope


def vasp_electrochemistry_source_context(arguments: JsonDict) -> JsonDict:
    return _operation(arguments, "source_context")


def vasp_electrochemistry_bind_state(arguments: JsonDict) -> JsonDict:
    return _operation(arguments, "bind_state")


def vasp_electrochemistry_restore_state(arguments: JsonDict) -> JsonDict:
    return _operation(arguments, "restore_state")


def vasp_electrochemistry_derive_label(arguments: JsonDict) -> JsonDict:
    return _operation(arguments, "derive_label")


def _operation(arguments: JsonDict, operation: Operation) -> JsonDict:
    mode = active_execution_mode() or configured_execution_mode()
    readback_started = False

    def result(**values: object) -> JsonDict:
        return {
            "schema_version": "chem.compute.vasp.electrochemistry-operation.v1",
            "operation": operation,
            "status": "ok",
            "execution_mode": mode.value,
            "side_effects_executed": False,
            "side_effect_level": "P0",
            "training_executed": False,
            "runner_dispatch_permitted": False,
            "qualification_ceiling": "engineering_validation",
            # Failure after entering the domain may follow partial or complete
            # file reads. Do not report that no read occurred in that case.
            "readback_performed": None if readback_started else False,
            "readback_attempted": readback_started,
            "limitations": [
                "caller-selected collection manifest and review issuers are not authenticated",
                "actual execution method, references and corrections are not scientifically qualified",
                "no real computation, training, artifact persistence or next-round dispatch",
            ],
            **values,
        }

    if mode not in {ExecutionMode.ASSIST, ExecutionMode.REPRODUCIBLE}:
        return result(status="BLOCK", blockers=["vasp_electrochemistry_daily_mode_required"])
    try:
        payload = json.loads(json.dumps(arguments, allow_nan=False))
        # Same published schema applies to direct handlers too. Validation here
        # is JSON-only; constructing domain models comes AFTER every path check.
        if not Draft202012Validator(_schema(operation)).is_valid(payload):
            raise ValueError("collected electrochemistry request schema is invalid")
        if not payload["project_root"].strip():
            raise AuthorizationTicketRootPolicyError("project_root_invalid")
        project = resolve_project_root(payload["project_root"])
        scope = _check_all_paths(project, payload, operation)
        scoped = _collected_scope_result(scope)
        checked = _MODELS[operation].model_validate_json(json.dumps(payload, allow_nan=False))
        if operation == "source_context":
            return result(
                **scoped,
                source=checked.source.model_dump(mode="json"),
                review_context_ref=vasp_collected_energy_review_ref(checked.source),
                validation_scope="declared_source_context_only",
            )
        readback_started = True
        if operation == "bind_state":
            receipt = bind_vasp_collected_energy_state(checked.request)
        elif operation == "restore_state":
            receipt = validate_vasp_collected_energy_receipt(checked.receipt)
        else:
            label = derive_collected_electrochemical_reaction_label(
                checked.request,
                energy_receipts=checked.energy_receipts,
            )
            return result(
                **scoped,
                label=label.model_dump(mode="json"),
                dataset_row=label.as_dataset_row(),
                energy_binding_refs=[item.binding_id for item in checked.energy_receipts],
                readback_performed=True,
                validation_scope="reparsed_state_and_reaction_binding",
            )
        return result(
            **scoped,
            receipt=receipt.model_dump(mode="json"),
            receipt_sha256=receipt.receipt_sha256,
            readback_performed=True,
            validation_scope="reparsed_collected_energy_binding",
        )
    except AuthorizationTicketRootPolicyError as exc:
        return result(status="BLOCK", blockers=[exc.code])
    except ValidationError as exc:
        return result(
            status="BLOCK",
            blockers=["vasp_electrochemistry_validation_failed"],
            validation_errors=exc.errors(
                include_input=False, include_context=False, include_url=False
            ),
        )
    except (KeyError, ValueError, TypeError) as exc:
        return result(
            status="BLOCK",
            blockers=["vasp_electrochemistry_validation_failed"],
            message=str(exc)[:500],
        )
    except OSError as exc:
        return result(
            status="BLOCK",
            blockers=["vasp_electrochemistry_read_failed"],
            exception_type=type(exc).__name__,
        )
