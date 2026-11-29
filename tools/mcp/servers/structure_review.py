"""Controlled structure review requests and existing service factory configuration."""

from __future__ import annotations

import base64
import importlib.util
import os
from collections.abc import Callable, Mapping
from pathlib import Path

from chem_mcp_shared import JsonDict, is_remote_sensitive_content_name

STRUCTURE_REVIEW_SERVICE_FACTORY_ENV = "CHEM_COMPUTE_STRUCTURE_REVIEW_SERVICE_FACTORY"


_structure_review_service_factory: Callable[[Path], object] | None = None


def configure_structure_review_service_factory(
    factory: Callable[[Path], object],
) -> None:
    if not callable(factory):
        raise TypeError("structure review service factory must be callable")
    global _structure_review_service_factory
    _structure_review_service_factory = factory


def structure_review_vasp(arguments: JsonDict) -> JsonDict:
    project_root = _structure_review_project_root(arguments)
    request = _structure_review_request(arguments)
    try:
        factory = _structure_review_service_factory or _structure_review_factory_from_environment()
        service = factory(project_root)
    except Exception as exc:
        blocker = getattr(exc, "blocker", "structure_review_service_bootstrap_failed")
        return _blocked_structure_review_payload(request.request_id, str(blocker))
    review = getattr(service, "review", None)
    if not callable(review):
        return _blocked_structure_review_payload(
            request.request_id,
            "structure_review_requires_prepare_finalize",
        )
    try:
        raw_result = review(request)
    except Exception as exc:
        blocker = getattr(exc, "blocker", "structure_review_execution_failed")
        return _blocked_structure_review_payload(request.request_id, str(blocker))
    if not hasattr(raw_result, "model_dump"):
        raise TypeError("structure review service returned an untyped result")
    return _structure_review_result_payload(raw_result, request_id=request.request_id)


def structure_review_prepare_vasp(arguments: JsonDict) -> JsonDict:
    project_root = _structure_review_project_root(arguments)
    request = _structure_review_request(arguments)
    try:
        factory = _structure_review_service_factory or _structure_review_factory_from_environment()
        service = factory(project_root)
    except Exception as exc:
        blocker = getattr(exc, "blocker", "structure_review_service_bootstrap_failed")
        return _blocked_structure_review_payload(request.request_id, str(blocker))
    prepare = getattr(service, "prepare", None)
    if not callable(prepare):
        return _blocked_structure_review_payload(
            request.request_id,
            "structure_review_prepare_not_supported",
        )
    try:
        raw_prepared = prepare(request)
        return _structure_review_prepared_payload(
            raw_prepared,
            request_id=request.request_id,
        )
    except Exception as exc:
        blocker = getattr(exc, "blocker", "structure_review_prepare_failed")
        return _blocked_structure_review_payload(request.request_id, str(blocker))


def _structure_review_prepared_payload(
    raw_prepared: object,
    *,
    request_id: str,
) -> JsonDict:
    from structure_review_factory import CodexHostPreparedReview

    if not hasattr(raw_prepared, "model_dump"):
        raise TypeError("structure review prepare returned an untyped result")
    prepared = CodexHostPreparedReview.model_validate(raw_prepared.model_dump(mode="python"))
    bundle = prepared.review_bundle
    images_by_ref = {
        (image.artifact_ref.ref_id, image.artifact_ref.ref_type): image for image in prepared.images
    }
    if len(images_by_ref) != len(prepared.images):
        raise ValueError("prepared review contains duplicate image refs")
    image_rows: list[JsonDict] = []
    rich_content: list[JsonDict] = []
    for binding in bundle.image_bindings:
        image = images_by_ref.pop(
            (binding.artifact_ref.ref_id, binding.artifact_ref.ref_type),
            None,
        )
        if image is None:
            raise ValueError("prepared review image binding is unresolved")
        if image.content_sha256 != binding.artifact_sha256:
            raise ValueError("prepared review image hash mismatch")
        metadata = {
            "backend_id": binding.backend_id,
            "view_id": binding.view_id,
            "artifact_ref": binding.artifact_ref.model_dump(mode="json"),
            "artifact_sha256": binding.artifact_sha256,
            "media_type": image.media_type,
        }
        image_rows.append(metadata)
        rich_content.extend(
            (
                {
                    "type": "text",
                    "text": (
                        f"backend={binding.backend_id} view={binding.view_id} "
                        f"artifact_ref={binding.artifact_ref.ref_id} "
                        f"sha256={binding.artifact_sha256}"
                    ),
                    "_meta": metadata,
                },
                {
                    "type": "image",
                    "data": base64.b64encode(image.content).decode("ascii"),
                    "mimeType": image.media_type,
                    "_meta": metadata,
                },
            )
        )
    if images_by_ref:
        raise ValueError("prepared review contains unbound images")
    return {
        "status": "prepared_for_codex_review",
        "request_id": request_id,
        "preparation_ref": prepared.preparation_ref.model_dump(mode="json"),
        "review_packet_sha256": bundle.review_packet_sha256,
        "model_id": bundle.model_id,
        "provider_id": bundle.provider_id,
        "reviewer_prompts": [prompt.model_dump(mode="json") for prompt in bundle.reviewer_prompts],
        "output_schema": bundle.output_schema,
        "images": image_rows,
        "__mcp_content__": rich_content,
        "execution_authorized": False,
        "materialization_permitted": False,
        "runner_dispatch_permitted": False,
        "scientific_success": False,
        "claim_release_performed": False,
        "capability_promotion_performed": False,
    }


def structure_review_finalize_vasp(arguments: JsonDict) -> JsonDict:
    from chem_compute_ops.codex_host_structure_reviewer import (
        CodexHostStructureReviewOutput,
    )

    from chem_compute_core import DomainRef

    project_root = _structure_review_project_root(arguments)
    preparation_ref = _optional_domain_ref(
        arguments.get("preparation_ref"),
        "preparation_ref",
        DomainRef,
    )
    if preparation_ref is None:
        raise ValueError("preparation_ref is required")
    raw_outputs = arguments.get("reviewer_outputs")
    if not isinstance(raw_outputs, list) or len(raw_outputs) != 3:
        raise ValueError("reviewer_outputs must contain exactly three objects")
    reviewer_outputs = tuple(
        CodexHostStructureReviewOutput.model_validate(output) for output in raw_outputs
    )
    try:
        factory = _structure_review_service_factory or _structure_review_factory_from_environment()
        service = factory(project_root)
    except Exception as exc:
        blocker = getattr(exc, "blocker", "structure_review_service_bootstrap_failed")
        return _blocked_structure_review_finalize_payload(preparation_ref, str(blocker))
    finalize = getattr(service, "finalize", None)
    if not callable(finalize):
        return _blocked_structure_review_finalize_payload(
            preparation_ref,
            "structure_review_finalize_not_supported",
        )
    try:
        raw_result = finalize(preparation_ref, reviewer_outputs)
    except Exception as exc:
        blocker = getattr(exc, "blocker", "structure_review_finalize_failed")
        return _blocked_structure_review_finalize_payload(preparation_ref, str(blocker))
    return _structure_review_result_payload(raw_result)


def _structure_review_request(arguments: JsonDict):
    from chem_compute_core.contracts import EngineFamily

    from chem_compute_core import DomainRef, StructureReviewRequest

    return StructureReviewRequest(
        request_id=_required_string(arguments, "request_id"),
        engine_family=EngineFamily.VASP,
        invocation_kind=_required_string(arguments, "invocation_kind"),
        review_subject_locator=_controlled_structure_review_path(
            arguments,
            "review_subject_locator",
        ),
        review_subject_ref=_optional_domain_ref(
            arguments.get("review_subject_ref"),
            "review_subject_ref",
            DomainRef,
        ),
        input_candidate_locator=_controlled_structure_review_path(
            arguments,
            "input_candidate_locator",
        ),
        input_candidate_ref=_optional_domain_ref(
            arguments.get("input_candidate_ref"),
            "input_candidate_ref",
            DomainRef,
        ),
        raw_source_locators=tuple(
            _controlled_structure_review_path_value(arguments, value, "raw_source_locator")
            for value in _string_list(
                arguments.get("raw_source_locators"),
                "raw_source_locators",
            )
        ),
        caller_claims=_string_pairs(arguments.get("caller_claims"), "caller_claims"),
        expected_hashes=_string_pairs(arguments.get("expected_hashes"), "expected_hashes"),
    )


def _structure_review_result_payload(
    raw_result: object,
    *,
    request_id: str | None = None,
) -> JsonDict:
    from chem_compute_core import StructureReviewRunResult

    if not hasattr(raw_result, "model_dump"):
        raise TypeError("structure review service returned an untyped result")
    result = StructureReviewRunResult.model_validate(raw_result.model_dump(mode="python"))
    receipt = result.review_receipt
    requirements = receipt.resolved_request.resolved_requirements
    return {
        "status": "ok",
        "request_id": request_id or receipt.resolved_request.request_id,
        "outcome": receipt.outcome.value,
        "review_receipt": receipt.model_dump(mode="json"),
        "review_receipt_ref": result.review_receipt_ref.model_dump(mode="json"),
        "execution_receipt_refs": [
            item.model_dump(mode="json") for item in result.execution_receipt_refs
        ],
        "artifact_refs": [item.model_dump(mode="json") for item in result.artifact_refs],
        "findings": [item.model_dump(mode="json") for item in receipt.findings],
        "blockers": list(receipt.blockers),
        "warnings": list(receipt.warnings),
        "subject_manifest_sha256": receipt.resolved_request.subject_manifest_sha256,
        "runtime_fingerprint_sha256": receipt.resolved_request.runtime_fingerprint_sha256,
        "engine_rule_profile_ref": requirements.engine_rule_profile_ref.model_dump(mode="json"),
        "render_profile_by_backend": {
            backend_id: profile.model_dump(mode="json")
            for backend_id, profile in requirements.render_profile_by_backend
        },
        "review_policy_ref": requirements.review_policy_ref.model_dump(mode="json"),
        "qualification_ceiling": receipt.qualification_ceiling.value,
        "execution_authorized": receipt.execution_authorized,
        "materialization_permitted": receipt.materialization_permitted,
        "runner_dispatch_permitted": receipt.runner_dispatch_permitted,
        "scientific_success": receipt.scientific_success,
        "claim_release_performed": receipt.claim_release_performed,
        "capability_promotion_performed": receipt.capability_promotion_performed,
    }


def _blocked_structure_review_finalize_payload(
    preparation_ref: object,
    blocker: str,
) -> JsonDict:
    payload = _blocked_structure_review_payload("unresolved", blocker)
    payload["request_id"] = None
    payload["preparation_ref"] = preparation_ref.model_dump(mode="json")
    return payload


def _controlled_structure_review_path(arguments: JsonDict, field: str) -> str | None:
    value = arguments.get(field)
    if value is None:
        return None
    return _controlled_structure_review_path_value(arguments, value, field)


def _controlled_structure_review_path_value(
    arguments: JsonDict,
    value: object,
    field: str,
) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty path")
    allowed_root = _structure_review_project_root(arguments)
    requested = Path(value).expanduser()
    if not requested.is_absolute():
        requested = allowed_root / requested
    resolved = requested.resolve(strict=True)
    try:
        resolved.relative_to(allowed_root)
    except ValueError as exc:
        raise ValueError(f"{field} is outside the calculation project root") from exc
    if is_remote_sensitive_content_name(resolved.name):
        raise ValueError(f"{field} references a sensitive content path")
    return str(resolved)


def _structure_review_project_root(arguments: JsonDict) -> Path:
    root_value = arguments.get("project_root")
    if not isinstance(root_value, str) or not root_value.strip():
        raise ValueError("project_root is required for structure review")
    project_root = Path(root_value).expanduser().resolve(strict=True)
    if not project_root.is_dir():
        raise ValueError("structure review project root must be a directory")
    return project_root


def _optional_domain_ref(value: object, field: str, domain_ref_type) -> object | None:
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise ValueError(f"{field} must be an object")
    return domain_ref_type.model_validate(value)


def _required_string(arguments: JsonDict, field: str) -> str:
    value = arguments.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")
    return value.strip()


def _string_list(value: object, field: str) -> tuple[str, ...]:
    if value is None:
        return ()
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise ValueError(f"{field} must be an array of strings")
    return tuple(value)


def _string_pairs(value: object, field: str) -> tuple[tuple[str, str], ...]:
    if value is None:
        return ()
    if not isinstance(value, Mapping) or any(
        not isinstance(key, str) or not isinstance(item, str) for key, item in value.items()
    ):
        raise ValueError(f"{field} must map strings to strings")
    return tuple(sorted(value.items()))


def _structure_review_factory_from_environment() -> Callable[[Path], object] | None:
    factory_path = os.environ.get(STRUCTURE_REVIEW_SERVICE_FACTORY_ENV, "").strip()
    if not factory_path:
        factory_path = "structure_review_factory:build_structure_review_service"
    module_name, separator, attribute_name = factory_path.partition(":")
    if not separator or not module_name or not attribute_name:
        raise RuntimeError(
            f"structure review service is not configured; set {STRUCTURE_REVIEW_SERVICE_FACTORY_ENV}="
            "<module>:<factory>"
        )
    module = importlib.import_module(module_name)
    factory = getattr(module, attribute_name, None)
    if not callable(factory):
        raise TypeError("configured structure review service factory is not callable")
    return factory


def _blocked_structure_review_payload(request_id: str, blocker: str) -> JsonDict:
    return {
        "status": "blocked",
        "request_id": request_id,
        "outcome": None,
        "review_receipt": None,
        "review_receipt_ref": None,
        "execution_receipt_refs": [],
        "artifact_refs": [],
        "findings": [],
        "blockers": [blocker],
        "warnings": [],
        "execution_authorized": False,
        "materialization_permitted": False,
        "runner_dispatch_permitted": False,
        "scientific_success": False,
        "claim_release_performed": False,
        "capability_promotion_performed": False,
    }
