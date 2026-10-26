from __future__ import annotations

import base64
import csv
import http.server
import io
import json
import re
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from chem_compute_ops.workbench_runtime import ProjectionFileStore, WorkbenchServer

STATIC = Path(__file__).resolve().parents[3] / "apps" / "research_workbench"


def _source(tmp_path: Path) -> Path:
    path = tmp_path / "projection.json"
    path.write_text(
        json.dumps(
            {
                "workspace_id": "report.test",
                "title": "阶段报告 </script><script>window.pwned=1</script>",
                "projection_state": "live",
                "stale": True,
                "stale_reason": "需要检查新一轮输入",
                "qualification_ceiling": "engineering_validation",
                "updated_at": "2026-10-26T08:00:00Z",
                "tasks": [{"task_id": "md:first", "title": "第一次", "status": "running"}],
                "evidence_refs": [{"ref_type": "artifact", "ref_id": "artifact.original"}],
                "figures": [
                    {
                        "figure_id": "md.energy",
                        "task_ids": ["md:first"],
                        "figure_type": "md_energy",
                        "chart_type": "line",
                        "title": "Potential",
                        "x_axis_label": "Time",
                        "x_axis_unit": "ps",
                        "y_axis_label": "Potential",
                        "y_axis_unit": "kJ/mol",
                        "series": [
                            {
                                "series_id": "potential",
                                "label": '=HYPERLINK("https://example.org")',
                                "points": [
                                    {
                                        "point_id": "first",
                                        "x": 0.1234567890123456,
                                        "y": -123.4567890123456,
                                        "error_low": 0.12,
                                        "error_high": 0.24,
                                        "source_ref": {"ref_type": "artifact", "ref_id": "xvg.1"},
                                    },
                                    {"point_id": "missing", "x": 1, "y": None, "status": "pending"},
                                ],
                            }
                        ],
                    }
                ],
                "energy_path": [
                    {
                        "point_id": "state.a",
                        "task_ids": ["md:first"],
                        "label": "A*",
                        "order": 0,
                        "energy": -10.123456789,
                        "relative_energy": 0,
                        "status": "preliminary",
                        "calculation_ref": {"ref_type": "calculation", "ref_id": "calc.1"},
                    }
                ],
                "raw_results": [{"result_id": "result.1", "value": -123.4567890123456}],
            }
        ),
        encoding="utf-8",
    )
    return path


def _embedded(html: bytes) -> dict:
    match = re.search(
        rb'<script id="workbench-report-data" type="application/json">(.*?)</script>', html, re.S
    )
    assert match
    return json.loads(match[1])


def _csv(html: bytes, name: str) -> list[dict[str, str]]:
    match = re.search(
        rb'href="data:text/csv;charset=utf-8;base64,([^"]+)" download="' + name.encode() + rb'"',
        html,
    )
    assert match
    return list(csv.DictReader(io.StringIO(base64.b64decode(match[1]).decode("utf-8-sig"))))


def test_report_is_a_fixed_exact_snapshot_with_sources_and_missing_values(tmp_path: Path) -> None:
    from chem_compute_ops.workbench_report import build_workbench_report

    path = _source(tmp_path)
    snapshot = ProjectionFileStore(path).read()
    html = build_workbench_report(snapshot, static_root=STATIC)
    path.write_text("broken later", encoding="utf-8")
    payload = _embedded(html)

    assert payload["projection"] == snapshot.projection.model_dump(mode="json")
    assert payload["manifest"]["source_fingerprint"] == snapshot.fingerprint
    assert payload["manifest"]["claim_release_performed"] is False
    assert payload["manifest"]["raw_artifacts_included"] is False
    assert payload["manifest"]["qualification_ceiling"] == "engineering_validation"
    assert payload["projection"]["stale"] is True
    assert payload["projection"]["figures"][0]["series"][0]["points"][1]["y"] is None
    assert b"window.pwned=1</script>" not in html
    assert b"connect-src 'none'" in html
    assert not re.search(rb"<script\s+[^>]*src=", html)
    assert not re.search(rb"<link\s+[^>]*href=", html)
    rows = _csv(html, "figure-data.csv")
    first, missing = [row for row in rows if row["figure_id"] == "md.energy"]
    assert float(first["x"]) == 0.1234567890123456
    assert float(first["y"]) == -123.4567890123456
    assert first["task_ids"] == '["md:first"]'
    assert first["x_unit"] == "ps" and first["y_unit"] == "kJ/mol"
    assert first["source_ref_id"] == "xvg.1"
    assert first["error_low"] == "0.12" and first["error_high"] == "0.24"
    assert first["series_label"].startswith("'=HYPERLINK")
    assert missing["y"] == "" and missing["status"] == "pending"
    assert rows[-1]["energy"] == "-10.123456789"
    assert rows[-1]["relative_energy"] == "0.0"
    assert rows[-1]["source_ref_id"] == "calc.1"


@pytest.mark.parametrize("state", ["demo", "unavailable"])
def test_report_refuses_nonresult_projection(tmp_path: Path, state: str) -> None:
    from chem_compute_ops.workbench_report import build_workbench_report

    path = _source(tmp_path)
    payload = json.loads(path.read_text())
    payload["projection_state"] = state
    path.write_text(json.dumps(payload))
    with pytest.raises(ValueError, match="report_projection_unavailable"):
        build_workbench_report(ProjectionFileStore(path).read(), static_root=STATIC)


def test_report_keeps_current_and_historical_bindings_in_snapshot_and_csv(tmp_path):
    from chem_compute_ops.workbench_report import build_workbench_report

    path = _source(tmp_path)
    payload = json.loads(path.read_text())
    payload["tasks"][0]["current_calculation_id"] = "calculation.new"
    payload["figures"][0]["calculation_id"] = "calculation.old"
    payload["energy_path"][0]["calculation_id"] = "calculation.new"
    path.write_text(json.dumps(payload))
    report = build_workbench_report(ProjectionFileStore(path).read(), static_root=STATIC)
    snapshot = _embedded(report)
    assert snapshot["projection"]["tasks"][0]["current_calculation_id"] == "calculation.new"
    assert snapshot["projection"]["figures"][0]["calculation_id"] == "calculation.old"
    assert _csv(report, "figure-data.csv")[0]["calculation_id"] == "calculation.old"
    assert _csv(report, "figure-data.csv")[-1]["calculation_id"] == "calculation.new"
    assert b'id="result-version"' in report


def test_report_rejects_nonfinite_data_before_output(tmp_path: Path) -> None:
    from chem_compute_ops.workbench_report import export_workbench_report

    source = _source(tmp_path)
    payload = json.loads(source.read_text())
    payload["raw_results"][0]["value"] = float("nan")
    source.write_text(json.dumps(payload))
    target = tmp_path / "report.html"
    with pytest.raises(ValueError, match="report_nonfinite_data"):
        export_workbench_report(source, static_root=STATIC, output_path=target)
    assert not target.exists()


def test_export_never_overwrites_and_rejects_symlink_output_parent(tmp_path: Path) -> None:
    from chem_compute_ops.workbench_report import export_workbench_report

    source = _source(tmp_path)
    target = tmp_path / "report.html"
    result = export_workbench_report(source, static_root=STATIC, output_path=target)
    assert result["status"] == "exported"
    original = target.read_bytes()
    with pytest.raises(FileExistsError):
        export_workbench_report(source, static_root=STATIC, output_path=target)
    assert target.read_bytes() == original
    linked = tmp_path / "linked"
    linked.symlink_to(tmp_path, target_is_directory=True)
    with pytest.raises(ValueError, match="report_output_path_unsafe"):
        export_workbench_report(source, static_root=STATIC, output_path=linked / "new.html")
    assert not (tmp_path / "new.html").exists()


def test_report_download_reads_current_projection_without_changing_it(tmp_path: Path) -> None:
    source = _source(tmp_path)
    before = source.read_bytes()
    with WorkbenchServer(source, static_root=STATIC, port=0).start() as server:
        with urllib.request.urlopen(server.url + "report.html", timeout=10) as response:
            assert response.headers["Content-Disposition"].startswith("attachment;")
            payload = _embedded(response.read())
        assert source.read_bytes() == before
        assert payload["projection"]["title"].startswith("阶段报告")
        source.write_text("broken", encoding="utf-8")
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(server.url + "report.html", timeout=10)
        assert exc.value.code == 409
    assert before != source.read_bytes()  # Only the explicit corruption above changed the source.


def test_missing_snapshot_anchor_refuses_instead_of_exporting_a_demo_page(tmp_path: Path) -> None:
    from chem_compute_ops.workbench_report import build_workbench_report

    source = _source(tmp_path)
    assets = tmp_path / "assets"
    assets.mkdir()
    for name in ("index.html", "app.js", "styles.css", "task_scope.js"):
        (assets / name).write_bytes((STATIC / name).read_bytes())
    index = assets / "index.html"
    index.write_text(index.read_text().replace("</head>", ""))
    with pytest.raises(ValueError, match="report_static_template_incompatible"):
        build_workbench_report(ProjectionFileStore(source).read(), static_root=assets)


def test_cli_exports_report_and_reports_no_overwrite(tmp_path: Path) -> None:
    from chem_compute_cli.main import app
    from typer.testing import CliRunner

    source = _source(tmp_path)
    target = tmp_path / "cli-report.html"
    args = [
        "ops",
        "report",
        "--projection",
        str(source),
        "--static-root",
        str(STATIC),
        "--output",
        str(target),
    ]
    result = CliRunner().invoke(app, args)
    assert result.exit_code == 0, result.output
    assert json.loads(result.output)["status"] == "exported"
    assert _embedded(target.read_bytes())["projection"]["workspace_id"] == "report.test"
    repeat = CliRunner().invoke(app, args)
    assert repeat.exit_code == 2
    assert "report_output_exists" in repeat.output


def test_browser_cancelled_download_does_not_raise_a_server_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = _source(tmp_path)
    server = WorkbenchServer(source, static_root=STATIC, port=0)
    handler = object.__new__(server.httpd.RequestHandlerClass)

    def disconnected(_handler: object) -> None:
        raise BrokenPipeError("browser cancelled download")

    monkeypatch.setattr(http.server.BaseHTTPRequestHandler, "handle", disconnected)
    try:
        handler.handle()
    finally:
        server.httpd.server_close()
