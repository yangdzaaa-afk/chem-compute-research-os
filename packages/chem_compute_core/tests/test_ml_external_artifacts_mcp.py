"""External synthetic worker results enter daily read-only tools, without models."""

from __future__ import annotations

import copy
import importlib
import json
import os
import runpy
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from chem_compute_core.durable_state import durable_state_payload_sha256
from chem_compute_core.execution_mode import ExecutionMode
from chem_compute_core.local_engine_files import local_reference_path
from test_ml_artifact_uri_mcp import _call
from test_project_mcp_router import load_chem_mcp_server

import chem_compute_ml as ml

HELPERS = runpy.run_path(
    str(Path(__file__).parents[2] / "chem_compute_cli/tests/test_ml_worker_external_artifacts.py")
)


@pytest.fixture
def daily_case(tmp_path, monkeypatch, request):
    load_chem_mcp_server()
    importlib.import_module("servers.ml_train")
    mode, flavor = getattr(request, "param", ("assist", "plain"))
    original = ml.prepare_ml_input_object_preview
    monkeypatch.setattr(
        ml,
        "prepare_ml_input_object_preview",
        lambda spec: original(spec.model_copy(update={"execution_mode": ExecutionMode(mode)})),
    )
    case = HELPERS["external_case"].__wrapped__(
        tmp_path, monkeypatch, SimpleNamespace(param=flavor)
    )
    _, _, ranking, _ = HELPERS["_run_and_rank"](case)
    handoff = case.publication.handoff
    preparation = case.case[5].training_request.manifest.request.training_preparation
    evaluation = {
        **preparation.model_dump(mode="json"),
        "request_id": handoff.request.request_id,
        "model_output_contract": handoff.training_preview.model_output_contract.model_dump(
            mode="json"
        ),
        "metric_results": handoff.training_preview.metric_results,
        "prediction_evaluation": handoff.request.validation_receipt.evaluation.model_dump(
            mode="json"
        ),
        "source_refs": handoff.training_preview.source_refs,
    }
    case.arguments = {
        "evaluation_request": evaluation,
        "request": ranking.model_dump(mode="json", exclude={"training_preview"}),
    }
    case.mode = mode
    return case


def _operations(case):
    evaluation = case.arguments["evaluation_request"]
    return [
        (
            "ml_train_evaluate_predictions",
            {"request": evaluation["prediction_evaluation"]["request"]},
        ),
        (
            "ml_train_import_candidate_predictions",
            {"request": case.arguments["request"]["candidate_predictions"]["request"]},
        ),
        ("ml_train_evaluation_preview", {"request": evaluation}),
        ("ml_train_rank_candidates", case.arguments),
    ]


def _files(root):
    return {str(p): (p.read_bytes(), p.stat().st_mtime_ns) for p in root.rglob("*") if p.is_file()}


@pytest.mark.parametrize(
    "daily_case",
    [
        (mode, flavor)
        for mode in ("assist", "reproducible")
        for flavor in ("plain", "electrochemical")
    ],
    indirect=True,
)
def test_external_worker_outputs_evaluate_import_rank_and_restore_readonly(daily_case, monkeypatch):
    case = daily_case
    calls = (list(case.fake.calls), list(case.fake.predict_calls))
    monkeypatch.setattr(
        sys.modules["chem_mcp_shared"], "run_process", lambda **kw: pytest.fail("runner launched")
    )
    monkeypatch.setattr(type(case.store), "write", lambda *a: pytest.fail("store write"))
    before = _files(case.root.parent)
    for tool, arguments in _operations(case):
        missing = _call(case.worker.project_root, tool, arguments, case.mode)
        assert missing["result_status"] == "blocked", missing
        response = _call(
            case.worker.project_root,
            tool,
            {**arguments, "artifact_read_root": str(case.root)},
            case.mode,
        )
        assert response["result_status"] == "ok", response
        assert response["result"]["artifact_read_root"] == str(case.root)
    ranked = response["result"]
    replay = {"snapshot": ranked["snapshot"], "snapshot_sha256": ranked["snapshot_sha256"]}
    missing = _call(case.worker.project_root, "ml_train_validate_ranking", replay, case.mode)
    assert missing["result_status"] == "blocked", missing
    restored = _call(
        case.worker.project_root,
        "ml_train_validate_ranking",
        {**replay, "artifact_read_root": str(case.root)},
        case.mode,
    )
    assert restored["result_status"] == "ok", restored
    assert restored["result"]["snapshot"] == ranked["snapshot"]
    assert restored["result"]["snapshot_sha256"] == ranked["snapshot_sha256"]
    assert calls == (case.fake.calls, case.fake.predict_calls)
    assert before == _files(case.root.parent)


def test_new_source_process_restores_external_ranking_without_models_or_writes(daily_case):
    case = daily_case
    ranked = _call(
        case.worker.project_root,
        "ml_train_rank_candidates",
        {**case.arguments, "artifact_read_root": str(case.root)},
    )
    assert ranked["result_status"] == "ok", ranked
    result = ranked["result"]
    saved = case.worker.project_root / "saved-ranking.json"
    saved.write_text(json.dumps(result))
    script = case.worker.project_root / "readonly-replay.py"
    script.write_text("""import importlib.abc, json, sys
from pathlib import Path
class NoModels(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split(".")[0] in {"sklearn", "skops"}:
            raise AssertionError("model import in readonly tool")
sys.meta_path.insert(0, NoModels())
sys.path.insert(0,sys.argv[4])
from chem_compute_ops import LocalArtifactStoreAdapter
LocalArtifactStoreAdapter.write=lambda *a: (_ for _ in ()).throw(AssertionError("store write"))
from test_project_mcp_router import load_chem_mcp_server
raw=json.loads(Path(sys.argv[1]).read_bytes())
base={"project_root":sys.argv[2],"snapshot":raw["snapshot"],"snapshot_sha256":raw["snapshot_sha256"]}
server=load_chem_mcp_server()
def call(arguments):
    return server.chem_compute_call_tool({"server":"ml-train","tool":"ml_train_validate_ranking","execution_mode":"assist","arguments":arguments})
assert call(base)["result_status"]=="blocked"
response=call({**base,"artifact_read_root":sys.argv[3]})
assert response["result_status"]=="ok", response
assert response["result"]["snapshot"]==raw["snapshot"]
print(json.dumps(response["result"]))
""")
    before = _files(case.root.parent)
    completed = subprocess.run(
        [
            sys.executable,
            str(script),
            str(saved),
            str(case.worker.project_root),
            str(case.root),
            str(Path(__file__).parent),
        ],
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True,
        text=True,
        timeout=45,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    assert json.loads(completed.stdout)["snapshot_sha256"] == result["snapshot_sha256"]
    assert before == _files(case.root.parent)


def _restore(case):
    response = _call(
        case.worker.project_root,
        "ml_train_rank_candidates",
        {**case.arguments, "artifact_read_root": str(case.root)},
        case.mode,
    )
    assert response["result_status"] == "ok", response
    return (
        "ml_train_validate_ranking",
        {k: response["result"][k] for k in ("snapshot", "snapshot_sha256")},
    )


def _forbid_domain_reads(monkeypatch):
    ml_train = load_chem_mcp_server().load_server_module("ml-train")

    for model in (
        ml_train.MlPredictionEvaluationRequest,
        ml_train.MlCandidatePredictionRequest,
        ml_train.MlTrainingEvaluationPreviewRequest,
        ml_train.MlRankingSnapshot,
    ):
        monkeypatch.setattr(
            model, "model_validate_json", lambda *a, **kw: pytest.fail("domain read before scope")
        )


@pytest.mark.parametrize(
    "kind",
    [
        "no-evidence",
        "relative",
        "parent",
        "missing",
        "file",
        "outside",
        "symlink",
        "ancestor-symlink",
        "source",
        "broad",
        "control",
    ],
)
def test_bad_scope_blocks_all_five_tools_before_domain_reads(daily_case, monkeypatch, kind):
    case = daily_case
    operations = [*_operations(case), _restore(case)]
    scope = str(case.root)
    if kind == "no-evidence":
        monkeypatch.delenv("CHEM_COMPUTE_EVIDENCE_ROOT")
    elif kind == "relative":
        scope = "relative"
    elif kind == "parent":
        scope = str(case.root / ".." / "evidence")
    elif kind == "missing":
        scope = str(case.root / "missing")
    elif kind == "file":
        p = case.root / "not-directory"
        p.write_text("fixture")
        scope = str(p)
    elif kind == "outside":
        scope = str(case.worker.project_root)
    elif kind in {"symlink", "ancestor-symlink"}:
        alias = case.root / "alias"
        alias.symlink_to(case.scope, target_is_directory=True)
        scope = str(alias if kind == "symlink" else alias / "artifacts")
    elif kind == "source":
        repo = Path(__file__).resolve().parents[3]
        monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(repo))
        scope = str(repo)
    elif kind == "broad":
        monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", "/")
        scope = "/"
    elif kind == "control":
        scope += "\n"
    _forbid_domain_reads(monkeypatch)
    for tool, arguments in operations:
        response = _call(
            case.worker.project_root, tool, {**arguments, "artifact_read_root": scope}, case.mode
        )
        assert response["result_status"] == "blocked", response
        assert response["result"]["blockers"] == ["ml_artifact_read_scope_invalid"]


@pytest.mark.parametrize("role", ["source", "pool", "model", "validation", "candidate"])
def test_explicit_scope_does_not_relax_source_pool_or_other_artifact_paths(
    daily_case, monkeypatch, role
):
    case = daily_case
    operations = [*_operations(case), _restore(case)]

    # Change every occurrence before constructing any domain object. Sources and
    # pools are moved INTO the admitted directory; historical artifacts OUTSIDE it.
    def change(value):
        if isinstance(value, dict):
            for key, item in value.items():
                if role == "source" and key == "source_path":
                    target = case.root / Path(item).name
                    target.write_bytes(Path(item).read_bytes())
                    value[key] = str(target)
                elif key == {
                    "pool": "pool_artifact",
                    "model": "model_artifact",
                    "validation": "prediction_artifact",
                    "candidate": "prediction_artifact",
                }.get(role):
                    if role in {"validation", "candidate"}:
                        is_candidate = "pool_artifact" in value
                        if (role == "candidate") != is_candidate:
                            continue
                    target = (case.root if role == "pool" else case.root.parent) / (role + ".bin")
                    target.write_bytes(local_reference_path(item["uri"]).read_bytes())
                    item["uri"] = target.as_uri()
                else:
                    change(item)
        elif isinstance(value, list):
            for item in value:
                change(item)

    # Import/rank/replay include every role. Evaluation-only operations do not
    # carry a pool or candidate output.
    operations = [
        op
        for op in operations
        if role not in {"pool", "candidate"}
        or op[0]
        in {
            "ml_train_import_candidate_predictions",
            "ml_train_rank_candidates",
            "ml_train_validate_ranking",
        }
    ]
    for tool, original in operations:
        arguments = copy.deepcopy(original)
        change(arguments)
        if "snapshot" in arguments:
            arguments["snapshot_sha256"] = durable_state_payload_sha256(arguments["snapshot"])
        # Delay patching until fixture payloads and their file copies are ready.
        with monkeypatch.context() as patch:
            _forbid_domain_reads(patch)
            response = _call(
                case.worker.project_root,
                tool,
                {**arguments, "artifact_read_root": str(case.root)},
                case.mode,
            )
        assert response["result_status"] == "blocked", (role, tool, response)
        assert response["result"]["blockers"] == ["ml_dataset_source_path_invalid"]


@pytest.mark.parametrize(
    "kind",
    [
        "symlink",
        "ancestor-symlink",
        "parent",
        "encoded-parent",
        "missing",
        "directory",
        "query",
        "fragment",
    ],
)
def test_external_uri_gate_still_precedes_domain_reads(daily_case, monkeypatch, kind):
    case = daily_case
    raw = copy.deepcopy(_operations(case)[0][1])
    artifact = raw["request"]["model_artifact"]
    original = local_reference_path(artifact["uri"])
    if kind == "symlink":
        path = case.root / "alias.bin"
        path.symlink_to(original)
        uri = path.as_uri()
    elif kind == "ancestor-symlink":
        path = case.root / "alias-dir"
        path.symlink_to(original.parent, target_is_directory=True)
        uri = (path / original.name).as_uri()
    elif kind == "parent":
        uri = "file://" + str(original.parent / ".." / original.parent.name / original.name)
    elif kind == "encoded-parent":
        uri = original.parent.as_uri() + "/%2e%2e/" + original.parent.name + "/" + original.name
    elif kind == "missing":
        uri = (case.root / "missing.bin").as_uri()
    elif kind == "directory":
        uri = case.root.as_uri()
    else:
        uri = artifact["uri"] + ("?" if kind == "query" else "#")
    artifact["uri"] = uri
    _forbid_domain_reads(monkeypatch)
    response = _call(
        case.worker.project_root,
        "ml_train_evaluate_predictions",
        {**raw, "artifact_read_root": str(case.root)},
    )
    assert response["result_status"] == "blocked", response
    assert response["result"]["blockers"] == ["ml_dataset_source_path_invalid"]


@pytest.mark.parametrize("role", ["model_artifact", "prediction_artifact", "candidate"])
def test_external_content_drift_blocks_saved_ranking(daily_case, role):
    case = daily_case
    tool, replay = _restore(case)
    request = replay["snapshot"]["request"]
    artifact = (
        request["candidate_predictions"]["request"]["prediction_artifact"]
        if role == "candidate"
        else request["training_preview"]["prediction_evaluation"]["request"][role]
    )
    local_reference_path(artifact["uri"]).write_bytes(b"corrupt fixture")
    response = _call(
        case.worker.project_root, tool, {**replay, "artifact_read_root": str(case.root)}
    )
    assert response["result_status"] == "blocked", response
    assert response["result"]["blockers"] == ["ml_ranking_validation_failed"]


def test_scope_environment_drift_is_rechecked_at_external_uri(daily_case, monkeypatch):
    case = daily_case
    import chem_compute_core.engine_worker as worker

    original = worker.worker_local_input

    def check(*args, **kwargs):
        # The top-level declaration has passed; change the environment as the
        # first external artifact reaches the shared per-reference path check.
        monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(case.worker.project_root))
        return original(*args, **kwargs)

    monkeypatch.setattr(worker, "worker_local_input", check)
    _forbid_domain_reads(monkeypatch)
    response = _call(
        case.worker.project_root,
        "ml_train_evaluate_predictions",
        {**_operations(case)[0][1], "artifact_read_root": str(case.root)},
    )
    assert response["result_status"] == "blocked", response
    assert response["result"]["blockers"] == ["ml_dataset_source_path_invalid"]


def test_scope_schema_is_opt_in_and_does_not_expand_mutating_tools():
    load_chem_mcp_server()
    from servers import ml_train

    tools = {tool.name: tool for tool in ml_train.tools()}
    names = {
        "ml_train_evaluate_predictions",
        "ml_train_import_candidate_predictions",
        "ml_train_evaluation_preview",
        "ml_train_rank_candidates",
        "ml_train_validate_ranking",
    }
    for name in names:
        tool = tools[name]
        assert "artifact_read_root" in tool.input_schema["properties"]
        assert "artifact_read_root" not in tool.input_schema["required"]
        assert tool.annotations["readOnlyHint"] is True
    assert "artifact_read_root" not in ml_train._ranking_schema(restore=False)["properties"]
    assert "artifact_read_root" not in tools["ml_train_prepare_inputs"].input_schema["properties"]
    assert (
        "artifact_read_root"
        not in tools["ml_train_enqueue_candidate"].input_schema["properties"]["ranking_request"][
            "properties"
        ]
    )


@pytest.mark.parametrize("kind", ["snapshot-hash", "model-ref", "recipe", "groups", "source-refs"])
def test_external_scope_retains_original_snapshot_and_lineage_validation(daily_case, kind):
    case = daily_case
    tool, replay = _restore(case)
    request = replay["snapshot"]["request"]
    evaluation = request["training_preview"]["prediction_evaluation"]["request"]
    if kind == "snapshot-hash":
        replay["snapshot_sha256"] = "0" * 64
    elif kind == "model-ref":
        evaluation["model_artifact"]["artifact_id"] += ".drift"
    elif kind == "recipe":
        evaluation["dataset_snapshot"]["feature_recipe"]["recipe_id"] += ".drift"
    elif kind == "groups":
        evaluation["dataset_snapshot"]["group_columns"] = []
    elif kind == "source-refs":
        evaluation["source_refs"].append("source.unbound.fixture")
    if kind != "snapshot-hash":
        replay["snapshot_sha256"] = durable_state_payload_sha256(replay["snapshot"])
    response = _call(
        case.worker.project_root, tool, {**replay, "artifact_read_root": str(case.root)}
    )
    assert response["result_status"] == "blocked", response
    assert response["result"]["blockers"] == ["ml_ranking_validation_failed"]


def test_null_declaration_retains_project_only_result_and_schema(tmp_path):
    from test_ml_prediction_evaluation_mcp import FIXTURE

    raw, _, _ = FIXTURE["_case"](tmp_path)
    absent = _call(tmp_path, "ml_train_evaluate_predictions", {"request": raw})
    null = _call(
        tmp_path, "ml_train_evaluate_predictions", {"request": raw, "artifact_read_root": None}
    )
    assert absent["result_status"] == null["result_status"] == "ok"
    assert absent["result"] == null["result"]
    assert "artifact_read_root" not in absent["result"]
