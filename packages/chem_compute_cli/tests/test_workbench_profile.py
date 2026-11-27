from __future__ import annotations

import pytest
from chem_compute_cli.workbench_profile import resolve_runtime_environment


def test_existing_host_authority_is_shared_without_loading_model_credentials(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text(
        "[mcp_servers.chem-compute.env]\n"
        'CHEM_COMPUTE_EVIDENCE_ROOT="/evidence"\n'
        'CHEM_COMPUTE_TASK_AUTHORITY_DSN="postgresql://fixture/local"\n'
        'PGPASSFILE="/private/pgpass"\n'
        'OPENAI_API_KEY="excluded"\n'
        'CHEM_COMPUTE_MATERIALS_PROJECT_API_KEY="excluded"\n'
    )
    result = resolve_runtime_environment({}, environ={}, config_path=path)
    assert result["CHEM_COMPUTE_TASK_AUTHORITY_DSN"] == "postgresql://fixture/local"
    assert result["PGPASSFILE"] == "/private/pgpass"
    assert set(result) == {
        "CHEM_COMPUTE_EVIDENCE_ROOT",
        "CHEM_COMPUTE_TASK_AUTHORITY_DSN",
        "PGPASSFILE",
    }
    assert (
        resolve_runtime_environment({}, inherit_host_profile=False, environ={}, config_path=path)
        == {}
    )
    explicit = resolve_runtime_environment(
        {"environment": {"CHEM_COMPUTE_TASK_AUTHORITY_DSN": "profile"}},
        environ={"CHEM_COMPUTE_TASK_AUTHORITY_DSN": "shell"},
        config_path=path,
    )
    assert explicit["CHEM_COMPUTE_TASK_AUTHORITY_DSN"] == "profile"
    with pytest.raises(ValueError, match="known_runtime_settings"):
        resolve_runtime_environment(
            {"environment": {"OPENAI_API_KEY": "excluded"}}, environ={}, config_path=path
        )
