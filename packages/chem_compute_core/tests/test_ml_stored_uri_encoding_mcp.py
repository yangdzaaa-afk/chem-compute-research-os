"""Original stored model results under encoded paths, with fake models only."""

from types import SimpleNamespace

import pytest
from test_ml_artifact_uri_mcp import (
    stored_case,
)
from test_ml_artifact_uri_mcp import (
    test_new_source_mcp_process_recovers_original_store_results_without_fake_backend as assert_process_replay,
)
from test_ml_artifact_uri_mcp import (
    test_original_stored_file_uris_evaluate_rank_restore_and_enqueue as assert_tool_chain,
)


def _case(tmp_path, monkeypatch, mode, source):
    project = tmp_path / "合金 labels %23 # space"
    project.mkdir()
    return project, stored_case.__wrapped__(
        project, monkeypatch, SimpleNamespace(param=(mode, source))
    )


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
@pytest.mark.parametrize("source", [None, "electrochemical"])
def test_original_store_encoded_root_drives_ml_tools_and_queue(tmp_path, monkeypatch, mode, source):
    project, case = _case(tmp_path, monkeypatch, mode, source)
    assert "%2523" in case[2].uri and "%23" in case[2].uri
    assert_tool_chain(case, project, monkeypatch)


@pytest.mark.parametrize("source", [None, "electrochemical"])
def test_original_store_encoded_root_recovers_in_new_source_process(tmp_path, monkeypatch, source):
    project, case = _case(tmp_path, monkeypatch, "assist", source)
    assert_process_replay(case, project)
