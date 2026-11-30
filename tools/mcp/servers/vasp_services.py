"""Existing controlled submission service ports and factory configuration."""

from __future__ import annotations

import importlib.util
import os
from collections.abc import Callable
from typing import Protocol

from chem_compute_vasp.submission_service import VaspSubmissionLocatorRequest
from chem_mcp_shared import JsonDict
from pydantic import ValidationError


class _VaspSubmissionResultPort(Protocol):
    def model_dump(self, *, mode: str) -> JsonDict: ...


class _VaspSubmissionServicePort(Protocol):
    def submit(
        self,
        request: VaspSubmissionLocatorRequest,
    ) -> _VaspSubmissionResultPort: ...


_vasp_submission_service: _VaspSubmissionServicePort | None = None


_vasp_submission_service_factory: (
    Callable[[VaspSubmissionLocatorRequest], _VaspSubmissionServicePort] | None
) = None


def configure_vasp_submission_service(
    service: _VaspSubmissionServicePort | None,
) -> None:
    if service is not None and not callable(getattr(service, "submit", None)):
        raise TypeError("VASP submission service must expose submit()")
    global _vasp_submission_service
    _vasp_submission_service = service


def configure_vasp_submission_service_factory(
    factory: Callable[[VaspSubmissionLocatorRequest], _VaspSubmissionServicePort] | None,
) -> None:
    if factory is not None and not callable(factory):
        raise TypeError("VASP submission service factory must be callable")
    global _vasp_submission_service_factory
    _vasp_submission_service_factory = factory


def submit_canonical_vasp_task(arguments: JsonDict) -> JsonDict:
    try:
        request = VaspSubmissionLocatorRequest(**arguments)
    except ValidationError as exc:
        return {
            "status": "BLOCK",
            "blockers": ["invalid_submission_locator_request"],
            "validation_errors": exc.errors(include_url=False),
            "submission_performed": False,
            "resubmission_permitted": True,
            "can_promote_to_success": False,
            "can_release_claim": False,
            "side_effect_level": "P0_readonly",
        }
    service = _vasp_submission_service
    if service is None:
        try:
            factory = (
                _vasp_submission_service_factory
                or _vasp_submission_service_factory_from_environment()
            )
            service = factory(request)
        except Exception as exc:
            blocker = getattr(exc, "blocker", "vasp_submission_service_bootstrap_failed")
            return _blocked_vasp_submission_payload(str(blocker))

    result = service.submit(request)
    payload = result.model_dump(mode="json")
    payload["side_effect_level"] = (
        "P5_remote_scheduler_write"
        if payload.get("submission_attempted") or payload.get("submission_performed")
        else "P0_readonly"
    )
    return payload


def _vasp_submission_service_factory_from_environment() -> Callable[
    [VaspSubmissionLocatorRequest], _VaspSubmissionServicePort
]:
    factory_path = os.environ.get(
        "CHEM_COMPUTE_VASP_SUBMISSION_SERVICE_FACTORY",
        "vasp_submission_factory:build_vasp_submission_service",
    ).strip()
    module_name, separator, attribute_name = factory_path.partition(":")
    if not separator or not module_name or not attribute_name:
        raise RuntimeError("VASP submission service factory is invalid")
    module = importlib.import_module(module_name)
    factory = getattr(module, attribute_name, None)
    if not callable(factory):
        raise TypeError("VASP submission service factory is unavailable")
    return factory


def _blocked_vasp_submission_payload(blocker: str) -> JsonDict:
    return {
        "status": "BLOCK",
        "blockers": [blocker],
        "submission_performed": False,
        "resubmission_permitted": True,
        "can_promote_to_success": False,
        "can_release_claim": False,
        "side_effect_level": "P0_readonly",
    }
