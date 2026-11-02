"""Verify explicit parser sources through the current domain implementations."""

from __future__ import annotations

import importlib
import json
from hashlib import sha256
from pathlib import Path

import pytest
from chem_compute_core.execution_mode import execution_mode_scope
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[3]
BACKENDS = {
    "vasp": "vasp_output_replay",
    "gaussian": "gaussian_log_replay",
    "md": "md_metrics_replay",
    "ml": "ml_external_evaluation",
}
PARSERS = {
    "vasp": "vasp.output.fixture_replay.v2",
    "gaussian": "gaussian.log.fixture_parser.v2",
    "md": "md.trajectory_metrics.fixture_index.v1",
    "ml": "ml.external_evaluation.package_parser.v1",
}


def _receipt(path: Path, *, role: str = "raw_output") -> dict:
    data = path.read_bytes()
    return {
        "artifact_id": f"artifact.parser-source.{path.name}",
        "uri": str(path),
        "sha256": sha256(data).hexdigest(),
        "byte_size": len(data),
        "media_type": "application/json" if path.suffix == ".json" else "text/plain",
        "role": role,
        "producing_run_id": "run.parser-source",
    }


def _sources(directory: Path, engine: str) -> list[dict]:
    if engine == "ml":
        from chem_compute_ml.external_evaluation import (
            ExternalEvaluationDatasetRecord,
            ExternalEvaluationMetricRecord,
            build_external_evaluation_package,
        )

        dataset_path = directory / "dataset.bin"
        dataset_path.write_bytes(b"\x00\xff\x80binary-dataset\x00")
        dataset = _receipt(dataset_path, role="input")
        evaluation = build_external_evaluation_package(
            model_registry_package_ref="model.parser-source",
            evaluation_datasets=[
                ExternalEvaluationDatasetRecord(
                    dataset_id="dataset.parser-source",
                    dataset_source_ref="source.synthetic.parser-source",
                    dataset_artifact_ref=dataset["artifact_id"],
                    content_hash=dataset["sha256"],
                    row_count=100,
                    feature_schema_hash="schema.parser-source",
                    split_name="external_test",
                    contamination_check_refs=["check.parser-source"],
                    provenance_refs=["provenance.parser-source"],
                )
            ],
            evaluation_metrics=[
                ExternalEvaluationMetricRecord(
                    metric_id="metric.parser-source.accuracy",
                    metric_name="accuracy",
                    split_name="external_test",
                    observed_value=0.85,
                    evaluation_protocol_ref="protocol.parser-source",
                    source_refs=["source.synthetic.parser-source"],
                )
            ],
        )
        evaluation_path = directory / "evaluation.json"
        evaluation_path.write_text(evaluation.model_dump_json(), encoding="utf-8")
        return [dataset, _receipt(evaluation_path, role="analysis_result")]

    filenames = {
        "vasp": [
            ("outcar_minimal_converged.txt", "OUTCAR"),
            ("vasprun_minimal_converged.xml", "vasprun.xml"),
            ("contcar_minimal_converged.txt", "CONTCAR"),
        ],
        "gaussian": [("gaussian_opt_freq_thermo_realistic.txt", "result.log")],
        "md": [("md_diffusion_metrics.json", "metrics.json")],
    }
    sources = []
    for fixture_name, local_name in filenames[engine]:
        fixture = ROOT / "packages" / f"chem_compute_{engine}" / "tests/fixtures" / fixture_name
        path = directory / local_name
        path.write_bytes(fixture.read_bytes())
        sources.append(_receipt(path))
    return sources


def _payload(directory: Path, engine: str = "gaussian") -> dict:
    return {
        "backend": BACKENDS[engine],
        "sources": _sources(directory, engine),
        "task_id": "task.parser-source",
    }


def _forbidden(*args, **kwargs):
    raise AssertionError(
        "daily parsing must not consult research authority or preview source bytes"
    )


@pytest.fixture
def canonical(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "tools/mcp"))
    module = importlib.import_module("canonical_parsing")
    monkeypatch.setattr(module, "active_execution_attempt", lambda: None)
    monkeypatch.setattr(module, "active_decision_authority_receipt", _forbidden)
    with execution_mode_scope("assist"):
        yield module


def _assert_blocked(result: dict, *, parser_invoked: bool = False) -> None:
    assert result["status"] == "BLOCK", result
    assert result["parser_invoked"] is parser_invoked
    assert result["blockers"]
    assert "parser_receipt_ref" not in result
    assert "qualification_result_ref" not in result
    assert "parser_package" not in result
    assert result["scientific_claims_permitted"] is False


def test_parser_schema_is_embeddable_and_rejects_caller_context(canonical, tmp_path):
    schema = canonical.canonical_parser_schema()
    Draft202012Validator.check_schema(schema)
    assert "$defs" not in schema
    assert '"$ref"' not in json.dumps(schema)
    validator = Draft202012Validator(schema)
    payload = _payload(tmp_path)
    validator.validate(payload)

    payload["canonical_execution_context"] = {"run_ref": "run.caller"}
    assert list(validator.iter_errors(payload))
    payload.pop("canonical_execution_context")
    payload["sources"][0]["canonical_execution_context"] = {"run_ref": "run.caller"}
    assert list(validator.iter_errors(payload))


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
@pytest.mark.parametrize("action", ["parse", "qualification"])
@pytest.mark.parametrize("engine", BACKENDS)
def test_daily_modes_invoke_native_parsers_without_research_authority(
    canonical, tmp_path, mode, action, engine
):
    payload = _payload(tmp_path, engine)
    with execution_mode_scope(mode):
        result = canonical.parse_canonical_result(engine=engine, payload=payload, action=action)

    assert result["status"] == "ok", result
    assert result["parser_invoked"] is True
    assert result["source_bytes_read"] is True
    assert result["canonical_execution_chain"] is None
    assert result["source_bindings"] == [
        {**source, "producer_ref": None} for source in payload["sources"]
    ]
    package = result["parser_package"]
    assert package["parsed_result"]["parser_id"] == PARSERS[engine]
    assert package["parser_receipt"]["task_ref"]["ref_id"] == payload["task_id"]
    assert package["parser_receipt"]["engine"] == engine
    assert result["parser_receipt_ref"]["ref_id"] == package["parser_receipt"]["receipt_id"]
    assert ("qualification_result_ref" in result) is (action == "qualification")
    for boundary in (
        "scientific_claims_permitted",
        "scientific_qualification_performed",
        "claim_release_performed",
        "publication_ready",
        "can_promote_to_success",
        "can_promote_to_claim_evidence",
        "side_effects_executed",
    ):
        assert result[boundary] is False
    if engine == "md":
        assert package["parsed_result"]["data"]["unit_system"] == "md_fixture_units"
        assert package["parsed_result"]["data"]["pbc_unwrapped"] is False


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("sha256", "0" * 64),
        ("byte_size", 0),
        ("byte_size", 128_000_000),
    ],
)
def test_declared_source_bytes_must_match_before_parser_invocation(
    canonical, tmp_path, monkeypatch, field, value
):
    payload = _payload(tmp_path)
    payload["sources"][0][field] = value
    monkeypatch.setattr(canonical, "_parse_package", _forbidden)
    result = canonical.parse_canonical_result(engine="gaussian", payload=payload)
    _assert_blocked(result)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("sha256", "A" * 64),
        ("sha256", "0" * 63),
        ("sha256", "z" * 64),
        ("byte_size", True),
        ("byte_size", -1),
        ("byte_size", 128_000_001),
        ("byte_size", "10"),
        ("byte_size", 10.0),
        ("artifact_id", ""),
        ("artifact_id", " artifact.source"),
        ("artifact_id", "artifact.\nsource"),
        ("producing_run_id", ""),
        ("producing_run_id", "run.source "),
        ("uri", " /absolute/source.log"),
        ("uri", "/absolute/source\x00.log"),
        ("media_type", ""),
        ("role", "dataset"),
        ("canonical_execution_context", {"run_ref": "run.caller"}),
    ],
)
def test_malformed_source_receipts_are_rejected_without_io(
    canonical, tmp_path, monkeypatch, field, value
):
    payload = _payload(tmp_path)
    payload["sources"][0][field] = value
    monkeypatch.setattr(canonical, "verified_output_snapshot", _forbidden)
    _assert_blocked(canonical.parse_canonical_result(engine="gaussian", payload=payload))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("canonical_execution_context", {"run_ref": "run.caller"}),
        ("canonical_execution_chain", {"run_ref": "run.caller"}),
        ("parser_receipt_ref", "receipt.caller"),
        ("task_id", "task.source\ncaller"),
        ("task_id", " task.source"),
        ("backend", "caller_parser"),
    ],
)
def test_caller_identity_and_extra_context_are_rejected(
    canonical, tmp_path, monkeypatch, field, value
):
    payload = _payload(tmp_path)
    payload[field] = value
    monkeypatch.setattr(canonical, "verified_output_snapshot", _forbidden)
    _assert_blocked(canonical.parse_canonical_result(engine="gaussian", payload=payload))


@pytest.mark.parametrize(
    "uri",
    [
        "relative/result.log",
        "https://example.invalid/result.log",
        "s3://bucket/result.log",
        "file://remote-host/result.log",
        "file:///absolute/result.log?query=yes",
        "file:///absolute/result.log#fragment",
        "//remote-host/share/result.log",
        "\\\\remote-host\\share\\result.log",
    ],
)
def test_source_paths_require_absolute_local_files(canonical, tmp_path, monkeypatch, uri):
    payload = _payload(tmp_path)
    payload["sources"][0]["uri"] = uri
    monkeypatch.setattr(canonical, "verified_output_snapshot", _forbidden)
    result = canonical.parse_canonical_result(engine="gaussian", payload=payload)
    _assert_blocked(result)
    assert result["blockers"] == ["canonical_parser_source_not_local_absolute"]


def test_local_file_uri_preserves_original_source_uri(canonical, tmp_path):
    payload = _payload(tmp_path)
    source = payload["sources"][0]
    source["uri"] = Path(source["uri"]).as_uri()
    result = canonical.parse_canonical_result(engine="gaussian", payload=payload)
    assert result["status"] == "ok", result
    assert result["source_bindings"][0]["uri"] == source["uri"]
    assert result["parser_package"]["provenance_event"]["metadata"]["source"] == source["uri"]


@pytest.mark.parametrize("parent_symlink", [False, True])
def test_symlink_sources_are_rejected(canonical, tmp_path, parent_symlink):
    payload = _payload(tmp_path)
    target = Path(payload["sources"][0]["uri"])
    if parent_symlink:
        directory_link = tmp_path / "directory-link"
        directory_link.symlink_to(tmp_path, target_is_directory=True)
        linked = directory_link / target.name
    else:
        linked = tmp_path / "linked.log"
        linked.symlink_to(target)
    payload["sources"][0]["uri"] = str(linked)
    _assert_blocked(canonical.parse_canonical_result(engine="gaussian", payload=payload))


@pytest.mark.parametrize(
    ("error", "blocker"),
    [
        ("id", "canonical_parser_source_id_duplicate"),
        ("name", "canonical_parser_source_name_duplicate"),
        ("run", "canonical_parser_source_run_mismatch"),
        ("missing", "canonical_parser_vasp_sources_invalid"),
        ("role", "canonical_parser_vasp_sources_invalid"),
    ],
)
def test_source_collections_reject_ambiguous_identity_and_layout(
    canonical, tmp_path, monkeypatch, error, blocker
):
    payload = _payload(tmp_path, "vasp")
    first, second, _third = payload["sources"]
    if error == "id":
        second["artifact_id"] = first["artifact_id"]
    elif error == "name":
        second["uri"] = str(tmp_path / "another-directory" / "OUTCAR")
    elif error == "run":
        second["producing_run_id"] = "run.another"
    elif error == "missing":
        payload["sources"].pop()
    else:
        second["role"] = "log"
    monkeypatch.setattr(canonical, "verified_output_snapshot", _forbidden)
    result = canonical.parse_canonical_result(engine="vasp", payload=payload)
    _assert_blocked(result)
    assert result["blockers"] == [blocker]


@pytest.mark.parametrize("engine", ["gaussian", "md", "ml"])
def test_engine_source_roles_are_enforced(canonical, tmp_path, monkeypatch, engine):
    payload = _payload(tmp_path, engine)
    payload["sources"][0]["role"] = "checkpoint"
    monkeypatch.setattr(canonical, "verified_output_snapshot", _forbidden)
    _assert_blocked(canonical.parse_canonical_result(engine=engine, payload=payload))


def test_backend_cannot_be_routed_to_another_engine(canonical, tmp_path, monkeypatch):
    payload = _payload(tmp_path)
    monkeypatch.setattr(canonical, "verified_output_snapshot", _forbidden)
    result = canonical.parse_canonical_result(engine="vasp", payload=payload)
    _assert_blocked(result)
    assert result["blockers"] == ["canonical_parser_backend_engine_mismatch"]


@pytest.mark.parametrize("engine", BACKENDS)
@pytest.mark.parametrize("action", ["parse", "qualification"])
def test_preview_does_not_read_absent_sources_or_invoke_parser(
    canonical, tmp_path, monkeypatch, engine, action
):
    payload = _payload(tmp_path, engine)
    for source in payload["sources"]:
        Path(source["uri"]).unlink()
    monkeypatch.setattr(canonical, "verified_output_snapshot", _forbidden)
    monkeypatch.setattr(canonical, "_parse_package", _forbidden)
    result = canonical.parse_canonical_result(
        engine=engine, payload=payload, action=action, execute=False
    )
    assert result["status"] == "planned", result
    assert result["source_bytes_read"] is False
    assert result["parser_invoked"] is False
    assert "parser_receipt_ref" not in result
    assert "qualification_result_ref" not in result


def test_daily_unbound_parsing_requires_a_task_id(canonical, tmp_path, monkeypatch):
    payload = _payload(tmp_path)
    payload.pop("task_id")
    monkeypatch.setattr(canonical, "verified_output_snapshot", _forbidden)
    result = canonical.parse_canonical_result(engine="gaussian", payload=payload)
    _assert_blocked(result)
    assert result["blockers"] == ["canonical_parser_task_id_required"]


def test_controlled_parsing_requires_durable_attempt(canonical, tmp_path, monkeypatch):
    payload = _payload(tmp_path)
    monkeypatch.setattr(canonical, "verified_output_snapshot", _forbidden)
    with execution_mode_scope("controlled"):
        result = canonical.parse_canonical_result(engine="gaussian", payload=payload)
    _assert_blocked(result)
    assert result["blockers"] == ["canonical_parser_execution_attempt_required"]


@pytest.mark.parametrize("engine", BACKENDS)
def test_raw_source_changes_bind_distinct_receipts_even_when_parsed_data_is_equal(
    canonical, tmp_path, engine
):
    payload = _payload(tmp_path, engine)
    original = canonical.parse_canonical_result(engine=engine, payload=payload)
    assert original["status"] == "ok", original
    source = payload["sources"][-1] if engine == "ml" else payload["sources"][0]
    path = Path(source["uri"])
    data = path.read_bytes()
    if engine == "gaussian":
        data = data.replace(
            b"Chem Compute Gaussian opt freq thermo fixture", b"Parser source title"
        )
    else:
        data += b"\n\n"
    path.write_bytes(data)
    source.update(_receipt(path, role=source["role"]))
    changed = canonical.parse_canonical_result(engine=engine, payload=payload)
    assert changed["status"] == "ok", changed
    assert original["parser_package"]["parsed_result"] == changed["parser_package"]["parsed_result"]
    assert original["parser_receipt_ref"] != changed["parser_receipt_ref"]


def test_source_mutation_during_parsing_discards_parser_receipt(canonical, tmp_path, monkeypatch):
    payload = _payload(tmp_path)
    path = Path(payload["sources"][0]["uri"])
    original_parser = canonical._parse_package

    def mutate_after_parse(*args, **kwargs):
        package = original_parser(*args, **kwargs)
        path.write_bytes(path.read_bytes() + b"\nchanged during parsing\n")
        return package

    monkeypatch.setattr(canonical, "_parse_package", mutate_after_parse)
    result = canonical.parse_canonical_result(engine="gaussian", payload=payload)
    _assert_blocked(result, parser_invoked=True)


def test_ml_dataset_content_hash_must_match_verified_dataset(canonical, tmp_path):
    payload = _payload(tmp_path, "ml")
    evaluation_source = payload["sources"][1]
    path = Path(evaluation_source["uri"])
    evaluation = json.loads(path.read_text(encoding="utf-8"))
    evaluation["evaluation_datasets"][0]["content_hash"] = "0" * 64
    path.write_text(json.dumps(evaluation), encoding="utf-8")
    evaluation_source.update(_receipt(path, role="analysis_result"))
    result = canonical.parse_canonical_result(engine="ml", payload=payload)
    _assert_blocked(result, parser_invoked=True)
    assert result["blockers"] == ["canonical_parser_ml_dataset_hash_mismatch"]


def test_error_log_is_parsed_without_erasing_native_quality_blockers(canonical, tmp_path):
    path = tmp_path / "error.log"
    fixture = ROOT / "packages/chem_compute_gaussian/tests/fixtures/gaussian_error_termination.txt"
    path.write_bytes(fixture.read_bytes())
    payload = {
        "backend": "gaussian_log_replay",
        "task_id": "task.parser-source",
        "sources": [_receipt(path)],
    }
    result = canonical.parse_canonical_result(engine="gaussian", payload=payload)
    assert result["status"] == "ok", result
    assert result["parser_invoked"] is True
    assert result["parser_status"] == "blocked"
    assert result["qualification_status"] == "blocked"
    assert result["parser_package"]["parser_quality_gate"]["blockers"]
    assert result["scientific_claims_permitted"] is False
