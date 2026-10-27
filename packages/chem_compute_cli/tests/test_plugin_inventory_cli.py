from __future__ import annotations

import json

from chem_compute_cli.main import app
from typer.testing import CliRunner


def test_plugin_list_keeps_text_inventory_compatible() -> None:
    result = CliRunner().invoke(app, ["plugin", "list"])

    assert result.exit_code == 0, result.output
    assert result.stdout.splitlines() == [
        "vasp.default",
        "gaussian.default",
        "md.default",
        "ml.default",
    ]


def test_plugin_list_json_is_registry_backed_and_scoped() -> None:
    result = CliRunner().invoke(app, ["plugin", "list", "--json"])

    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert payload["schema_version"] == "chem_compute.cli.plugin_inventory.v1"
    assert payload["source"] == "built_in_plugin_registry"
    assert payload["discovery_scope"] == "built_in_plugins_only"
    assert payload["qualification_ceiling"] == "engineering_validation"
    assert [item["plugin_id"] for item in payload["plugins"]] == [
        "vasp.default",
        "gaussian.default",
        "md.default",
        "ml.default",
    ]
    assert all(item["registered"] is True for item in payload["plugins"])
    assert all(item["execution_available"] is False for item in payload["plugins"])
    assert all(item["probe_scope"] == "local_contract_only" for item in payload["plugins"])
    assert all(item["scientifically_qualified"] is False for item in payload["plugins"])


def test_plugin_inspect_json_returns_one_real_registered_plugin() -> None:
    result = CliRunner().invoke(
        app,
        ["plugin", "inspect", "--plugin-id", "gaussian.default", "--json"],
    )

    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert payload["schema_version"] == "chem_compute.cli.plugin_inspect.v1"
    assert payload["plugin"]["plugin_id"] == "gaussian.default"
    assert payload["plugin"]["engine_family"] == "gaussian"
    assert payload["plugin"]["capabilities"]
    assert payload["plugin"]["execution_available"] is False
    assert payload["plugin"]["qualification_ceiling"] == "engineering_validation"


def test_plugin_inspect_without_id_returns_full_inventory() -> None:
    result = CliRunner().invoke(app, ["plugin", "inspect", "--json"])

    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert payload["schema_version"] == "chem_compute.cli.plugin_inventory.v1"
    assert len(payload["plugins"]) == 4


def test_plugin_inspect_unknown_id_fails_closed() -> None:
    result = CliRunner().invoke(
        app,
        ["plugin", "inspect", "--plugin-id", "unknown.default", "--json"],
    )

    assert result.exit_code != 0
    assert "unknown plugin" in result.output.lower()
