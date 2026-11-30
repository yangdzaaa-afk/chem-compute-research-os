"""Independent output recovery configurations remain independent during reentry."""
from __future__ import annotations

import importlib
import shutil
from types import SimpleNamespace

from _vasp_submission_output_cases import original_submission_case as original_submission_case
from _vasp_submission_output_cases import outputs_case as outputs_case
from _vasp_submission_output_cases import submission_case as submission_case
from tools.mcp import vasp_submission_factory as factory
from tools.mcp.vasp_submission_output_source import _build_vasp_submission_output_source


def test_public_output_types_have_one_definition(outputs_case):
    runtime_factory = importlib.import_module("vasp_submission_factory")
    assert runtime_factory.VaspSubmissionOutputSource is factory.VaspSubmissionOutputSource
    assert runtime_factory.VaspSubmissionBootstrapError is factory.VaspSubmissionBootstrapError


def test_nested_recovery_keeps_configuration_authority_and_executor_per_call(outputs_case):
    case = outputs_case
    second_project = case.project.with_name("second-project")
    second_database = second_project / ".chem-compute/vasp-submission/state.sqlite3"
    second_database.parent.mkdir(parents=True)
    shutil.copyfile(case.output_database, second_database)
    authorities = [
        case.project_authority,
        SimpleNamespace(**(vars(case.project_authority) | {"project_root": second_project})),
    ]
    executors = [
        SimpleNamespace(transport_profile=case.runner.transport_profile) for _ in range(2)
    ]
    results, events = {}, []
    before = [path.read_bytes() for path in (case.output_database, second_database)]

    def recover(index):
        document = SimpleNamespace(
            settings=SimpleNamespace(transport_profile=case.runner.transport_profile),
            model_dump=lambda **kwargs: {"signed_config": str(index)},
        )

        def select_runtime(**kwargs):
            assert kwargs["authority"] is authorities[index]
            assert kwargs["settings"] is document.settings
            events.append(index)
            if index == 0:
                results[1] = recover(1)

        return _build_vasp_submission_output_source(
            case.request,
            load_runtime=lambda **kwargs: (document, object(), object()),
            resolve_authority=lambda *args, **kwargs: authorities[index],
            select_runtime=select_runtime,
            validate_history=lambda *args, **kwargs: None,
            executor_factory=lambda profile: executors[index],
        )

    results[0] = recover(0)
    assert events == [0, 1]
    assert results[0].source_sha256 != results[1].source_sha256
    for index, source in results.items():
        assert source.project_root == authorities[index].project_root
        assert source.runner.executor is executors[index]
        assert source.submission == case.original
        assert source.state_database.read_bytes() == before[index]
