import json

from chem_compute_cli.main import app
from typer.testing import CliRunner


def test_services_cli_works_with_no_config_and_local_file_workflow(tmp_path, monkeypatch):
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(tmp_path / "evidence"))
    root = tmp_path / "project"
    root.mkdir()
    config = tmp_path / "missing.json"
    options = ["--project", str(root), "--config", str(config)]
    runner = CliRunner()
    result = runner.invoke(app, ["services", "status", *options])
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["settings"]["retrieval"] == "local"
    (root / "report.txt").write_text("result")
    result = runner.invoke(
        app, ["services", "file-put", *options, "--request", '{"source":"report.txt"}']
    )
    assert result.exit_code == 0, result.output
    receipt = json.loads(result.stdout)["receipt"]
    result = runner.invoke(
        app,
        [
            "services",
            "file-get",
            *options,
            "--request",
            json.dumps({"artifact_id": receipt["artifact_id"], "destination": "copy.txt"}),
        ],
    )
    assert result.exit_code == 0, result.output
    assert (root / "copy.txt").read_text() == "result"


def test_service_cli_failures_are_json_and_nonzero(tmp_path):
    result = CliRunner().invoke(
        app,
        [
            "services",
            "configure",
            "--project",
            str(tmp_path),
            "--request",
            '{"settings":{"artifacts":"invalid"}}',
        ],
    )
    assert result.exit_code == 1
    assert json.loads(result.stdout)["status"] == "error"


def test_service_cli_inherits_host_paths_for_same_project_records(tmp_path, monkeypatch):
    import chem_compute_cli.services as services
    from chem_compute_ops.service_backends import ServiceRuntime

    project = tmp_path / "project"
    project.mkdir()
    root = tmp_path / "shared-records"
    monkeypatch.delenv("CHEM_COMPUTE_EVIDENCE_ROOT", raising=False)
    monkeypatch.setattr(
        services,
        "resolve_runtime_environment",
        lambda _: {
            "CHEM_COMPUTE_EVIDENCE_ROOT": str(root),
            "CHEM_COMPUTE_SERVICES_CONFIG": str(tmp_path / "services.json"),
        },
    )
    result = CliRunner().invoke(
        app,
        [
            "services",
            "configure",
            "--project",
            str(project),
            "--request",
            '{"settings":{"cache_ttl_seconds":180}}',
        ],
    )
    assert result.exit_code == 0, result.output
    assert ServiceRuntime(project).settings().cache_ttl_seconds == 180
