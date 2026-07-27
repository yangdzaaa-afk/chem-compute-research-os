from __future__ import annotations

from _mcp_test_helpers import import_vasp_server
from chem_compute_vasp.submission_service import VaspSubmissionLocatorRequest


def _locator_arguments() -> dict[str, object]:
    return {
        "request_id": "submit-request-001",
        "submission_locator": "C:/staging/vasp/request-001",
        "submission_ref": {
            "ref_id": "sha256:" + "a" * 64,
            "ref_type": "vasp_submission_request",
        },
    }


class _FakeSubmissionResult:
    def model_dump(self, *, mode: str) -> dict[str, object]:
        assert mode == "json"
        return {
            "status": "blocked",
            "blockers": ["production_isolation_not_verified"],
            "submission_performed": False,
            "resubmission_permitted": True,
            "can_promote_to_success": False,
            "can_release_claim": False,
        }


class _RecordingSubmissionService:
    def __init__(self) -> None:
        self.calls: list[VaspSubmissionLocatorRequest] = []

    def submit(self, request: VaspSubmissionLocatorRequest) -> _FakeSubmissionResult:
        self.calls.append(request)
        return _FakeSubmissionResult()


class _BootstrapError(RuntimeError):
    blocker = "vasp_submission_runtime_config_missing"


class _RecordingSubmissionServiceFactory:
    def __init__(self, service: _RecordingSubmissionService | None = None) -> None:
        self.service = service
        self.calls: list[VaspSubmissionLocatorRequest] = []

    def __call__(
        self,
        request: VaspSubmissionLocatorRequest,
    ) -> _RecordingSubmissionService:
        self.calls.append(request)
        if self.service is None:
            raise _BootstrapError("runtime unavailable")
        return self.service


def test_vasp_submit_tool_schemas_are_locator_ref_only() -> None:
    vasp = import_vasp_server()
    specs = {spec.name: spec for spec in vasp.tools()}
    expected_properties = {"request_id", "submission_locator", "submission_ref"}

    for name in ("submit_canonical_vasp_task", "remote_submit_canonical_vasp_task"):
        schema = specs[name].input_schema
        assert set(schema["properties"]) == expected_properties
        assert set(schema["required"]) == expected_properties
        assert schema["additionalProperties"] is False
        ref_schema = schema["properties"]["submission_ref"]
        assert set(ref_schema["properties"]) == {"ref_id", "ref_type"}
        assert set(ref_schema["required"]) == {"ref_id", "ref_type"}


def test_vasp_submit_tool_fails_closed_when_default_factory_cannot_bootstrap() -> None:
    vasp = import_vasp_server()
    vasp.configure_vasp_submission_service(None)
    factory = _RecordingSubmissionServiceFactory()
    vasp.configure_vasp_submission_service_factory(factory)

    try:
        payload = vasp.submit_canonical_vasp_task(_locator_arguments())
    finally:
        vasp.configure_vasp_submission_service_factory(None)

    assert payload["status"] == "BLOCK"
    assert payload["blockers"] == ["vasp_submission_runtime_config_missing"]
    assert payload["submission_performed"] is False
    assert payload["side_effect_level"] == "P0_readonly"
    assert len(factory.calls) == 1


def test_vasp_submit_tool_builds_default_service_for_each_request() -> None:
    vasp = import_vasp_server()
    service = _RecordingSubmissionService()
    factory = _RecordingSubmissionServiceFactory(service)
    vasp.configure_vasp_submission_service(None)
    vasp.configure_vasp_submission_service_factory(factory)

    try:
        first = vasp.submit_canonical_vasp_task(_locator_arguments())
        second_arguments = _locator_arguments()
        second_arguments["request_id"] = "submit-request-002"
        second = vasp.submit_canonical_vasp_task(second_arguments)
    finally:
        vasp.configure_vasp_submission_service_factory(None)

    assert [call.request_id for call in factory.calls] == [
        "submit-request-001",
        "submit-request-002",
    ]
    assert [call.request_id for call in service.calls] == [
        "submit-request-001",
        "submit-request-002",
    ]
    assert first["status"] == second["status"] == "blocked"


def test_vasp_submit_tool_delegates_once_to_injected_engine_service() -> None:
    vasp = import_vasp_server()
    service = _RecordingSubmissionService()
    vasp.configure_vasp_submission_service(service)
    try:
        payload = vasp.submit_canonical_vasp_task(_locator_arguments())
    finally:
        vasp.configure_vasp_submission_service(None)

    assert len(service.calls) == 1
    request = service.calls[0]
    assert request.request_id == "submit-request-001"
    assert request.submission_locator == "C:/staging/vasp/request-001"
    assert request.submission_ref.ref_type == "vasp_submission_request"
    assert payload["status"] == "blocked"
    assert payload["blockers"] == ["production_isolation_not_verified"]
    assert payload["side_effect_level"] == "P0_readonly"


def test_vasp_submit_tool_rejects_legacy_submit_arguments_without_delegation() -> None:
    vasp = import_vasp_server()
    service = _RecordingSubmissionService()
    vasp.configure_vasp_submission_service(service)
    try:
        payload = vasp.submit_canonical_vasp_task(
            {
                **_locator_arguments(),
                "workdir": "C:/mutable/legacy-inputs",
                "authorization_ticket_path": "C:/tickets/legacy.yaml",
            }
        )
    finally:
        vasp.configure_vasp_submission_service(None)

    assert payload["status"] == "BLOCK"
    assert payload["blockers"] == ["invalid_submission_locator_request"]
    assert payload["submission_performed"] is False
    assert service.calls == []
    assert "workdir" in str(payload["validation_errors"])


def test_vasp_submit_alias_uses_the_same_thin_handler() -> None:
    vasp = import_vasp_server()
    specs = {spec.name: spec for spec in vasp.tools()}

    assert specs["submit_canonical_vasp_task"].handler is vasp.submit_canonical_vasp_task
    assert specs["remote_submit_canonical_vasp_task"].handler is vasp.submit_canonical_vasp_task


def test_vasp_submission_service_configuration_accepts_only_service_or_none() -> None:
    vasp = import_vasp_server()

    try:
        vasp.configure_vasp_submission_service(object())
    except TypeError as exc:
        assert "submit" in str(exc)
    else:
        raise AssertionError("service without submit() must be rejected")
    finally:
        vasp.configure_vasp_submission_service(None)


def test_vasp_submission_service_factory_configuration_accepts_only_callable_or_none() -> None:
    vasp = import_vasp_server()

    try:
        vasp.configure_vasp_submission_service_factory(object())
    except TypeError as exc:
        assert "factory" in str(exc)
    else:
        raise AssertionError("non-callable service factory must be rejected")
    finally:
        vasp.configure_vasp_submission_service_factory(None)
