"""External fake-worker rankings feed original in-memory VASP state planning."""

from __future__ import annotations

import copy
import json
import os
import runpy
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from chem_compute_core.local_engine_files import local_reference_path
from test_ml_artifact_uri_mcp import _call
from test_ml_collected_feedback_mcp import _mutate_task
from test_ml_external_artifacts_mcp import HELPERS as EXTERNAL
from test_ml_external_queue_mcp import _admit, _files
from test_ml_external_queue_mcp import admission_case as make_admission_case
from test_ml_state_plan_mcp import state_plan_request
from test_ml_vasp_preparation_mcp import preparation_case as preparation_case
from test_project_mcp_router import load_chem_mcp_server

import chem_compute_ml as ml
from chem_compute_core import read_sqlite_queue_tasks


@pytest.fixture
def external_preparation_case(tmp_path, monkeypatch, request):
    helpers = EXTERNAL["BASE"]["HELPERS"]
    original = helpers["inference_case"].__wrapped__

    def with_roles(*args):
        inference = original(*args)
        rows = helpers["_pool_rows"](inference)
        for row in rows:
            row["product_structure_ref"] = row["structure_ref"] + ".product"
        spec, archive, fake = helpers["_rewrite_pool"](inference, rows)
        spec = ml.MlRandomForestCandidateInferenceRequest.model_validate_json(
            spec.model_copy(
                update={
                    "identity_columns": (*spec.identity_columns, "product_structure_ref"),
                    "label_identity_spec": ml.MlCandidateLabelIdentitySpec(
                        reaction_column="reaction_ref",
                        structure_columns=("structure_ref", "product_structure_ref"),
                    ),
                }
            ).model_dump_json()
        )
        return spec, archive, fake

    monkeypatch.setitem(helpers, "inference_case", SimpleNamespace(__wrapped__=with_roles))
    case = make_admission_case.__wrapped__(tmp_path, monkeypatch, request)
    admitted = _admit(case)
    assert admitted["result_status"] == "ok", admitted
    case.task = admitted["result"]["task"]
    imported = case.ranked["snapshot"]["request"]["candidate_predictions"]
    candidate = next(
        c
        for c in imported["candidate_scores"]
        if c["candidate_ref"] == case.task["spec"]["task_payload"]["candidate_ref"]
    )
    inputs = {}
    render_helpers = runpy.run_path(
        str(Path(__file__).parents[2] / "chem_compute_vasp/tests/test_daily_input_rendering.py")
    )
    for column in imported["request"]["label_identity_spec"]["structure_columns"]:
        identity = candidate["identity_refs"][column]
        raw = render_helpers["daily_payload"]()
        raw.pop("execution_mode")
        raw["canonical_structure"]["canonical_object_id"] = identity
        raw["coordinate_set"]["source_ref"]["ref_id"] = identity
        raw["render_id"] = "render." + identity
        inputs[identity] = raw
    case.preparation = {
        "artifact_read_root": str(case.root),
        "queue_database_path": case.admission["queue_database_path"],
        "task_id": case.task["spec"]["task_id"],
        "task_sha256": admitted["result"]["task_sha256"],
        "snapshot": case.ranked["snapshot"],
        "snapshot_sha256": case.ranked["snapshot_sha256"],
        "structure_requests": inputs,
    }
    return case


def _prepare(case, arguments=None):
    return _call(
        case.worker.project_root,
        "ml_train_prepare_vasp_candidate",
        case.preparation if arguments is None else arguments,
        case.mode,
    )


def _plan_request(case, prepared):
    resources = {
        "max_cpus": 1,
        "max_nodes": 1,
        "max_gpus": 0,
        "max_walltime_minutes": 2,
        "max_storage_gb": 0.5,
    }
    return {
        "preparation_request": {
            k: v for k, v in prepared["replay_request"].items() if k != "project_root"
        },
        "state_assignments": {
            "state." + str(i): {
                "structure_identity_ref": identity,
                "resource_hints": dict(resources),
            }
            for i, identity in enumerate(sorted(case.preparation["structure_requests"]))
        },
        "resource_budget": {
            k: v * len(case.preparation["structure_requests"]) for k, v in resources.items()
        },
    }


def _plan(case, arguments):
    return _call(case.worker.project_root, "ml_train_plan_vasp_states", arguments, case.mode)


@pytest.mark.parametrize("version", ["v1", "v2"])
def test_candidate_preparation_replays_a_pinned_legacy_input(
    external_preparation_case, monkeypatch, version
):
    from chem_compute_vasp.input_compile import replay_daily_vasp_input_bundle
    from servers import ml_vasp_preparation as module

    case = external_preparation_case
    if version == "v1":
        for request in case.preparation["structure_requests"].values():
            request.pop("parameter_reasons")
    with monkeypatch.context() as legacy:
        legacy.setattr(
            module,
            "render_daily_vasp_input_bundle",
            lambda request: replay_daily_vasp_input_bundle(
                request, schema_version=f"chem.compute.vasp.daily-input-rendering.{version}"
            ),
        )
        original = _prepare(case)
    assert original["result_status"] == "ok", original
    saved = original["result"]
    replay = _prepare(
        case,
        {key: value for key, value in saved["replay_request"].items() if key != "project_root"},
    )
    assert replay["result_status"] == "ok", replay
    assert replay["result"]["preparation"] == saved["preparation"]
    assert replay["result"]["preparation_sha256"] == saved["preparation_sha256"]


@pytest.mark.parametrize(
    "external_preparation_case",
    [
        (mode, flavor)
        for mode in ("assist", "reproducible")
        for flavor in ("plain", "electrochemical")
    ],
    indirect=True,
)
def test_external_candidate_prepares_all_structures_and_original_state_plan(
    external_preparation_case, monkeypatch
):
    case = external_preparation_case
    calls = (list(case.fake.calls), list(case.fake.predict_calls))
    monkeypatch.setattr(type(case.store), "write", lambda *a: pytest.fail("artifact write"))
    monkeypatch.setattr(
        "chem_compute_core.SqliteQueueConsumer.__init__",
        lambda *a, **kw: pytest.fail("mutable queue opened"),
    )
    monkeypatch.setattr(
        sys.modules["chem_mcp_shared"], "run_process", lambda **kw: pytest.fail("runner launched")
    )
    before = _files(case.root.parent)
    response = _prepare(case)
    assert response["result_status"] == "ok", response
    prepared = response["result"]
    assert prepared["preparation"]["artifact_read_root"] == str(case.root)
    assert prepared["preparation_sha256"] == sha(prepared["preparation"])
    assert prepared["replay_request"]["artifact_read_root"] == str(case.root)
    assert set(prepared["preparation"]["structure_inputs"]) == set(
        case.preparation["structure_requests"]
    )
    assert (
        prepared["preparation"]["prediction_provenance"]
        == case.task["spec"]["task_payload"]["prediction_provenance"]
    )
    for identity, item in prepared["preparation"]["structure_inputs"].items():
        assert item["receipt_sha256"] == sha(item["render_receipt"])
        assert (
            item["render_receipt"]["request"]["canonical_structure"]["canonical_object_id"]
            == identity
        )
        assert case.task["spec"]["task_id"] in item["render_receipt"]["request"]["source_refs"]
        assert "POTCAR" not in {
            f["relative_path"] for f in item["render_receipt"]["rendered_files"]
        }
    plan = _plan(case, _plan_request(case, prepared))
    assert plan["result_status"] == "ok", plan
    value = plan["result"]
    assert value["plan"]["preparation_sha256"] == prepared["preparation_sha256"]
    assert len(value["plan"]["task_specs"]) == len(case.preparation["structure_requests"])
    assert value["plan_sha256"] == sha(value["plan"])
    assert value["plan"]["queue_mutation_performed"] is False
    assert value["runner_dispatch_permitted"] is False
    assert (
        _prepare(case, prepared["replay_request"])["result"]["preparation"]
        == prepared["preparation"]
    )
    assert _plan(case, value["replay_request"])["result"]["plan"] == value["plan"]
    assert calls == (case.fake.calls, case.fake.predict_calls)
    assert before == _files(case.root.parent)


def test_scoped_preparation_and_plan_do_not_expand_shared_or_write_contracts():
    load_chem_mcp_server()
    from servers import ml_state_admission, ml_train, ml_vasp_preparation

    tools = {t.name: t for t in ml_train.tools()}
    assert "artifact_read_root" not in ml_vasp_preparation._schema()["properties"]
    assert (
        "artifact_read_root"
        not in ml_vasp_preparation._state_plan_schema()["properties"]["preparation_request"][
            "properties"
        ]
    )
    assert (
        "artifact_read_root"
        not in ml_state_admission._schema()["properties"]["plan_request"]["properties"][
            "preparation_request"
        ]["properties"]
    )
    assert (
        "artifact_read_root" in tools["ml_train_prepare_vasp_candidate"].input_schema["properties"]
    )
    assert (
        "artifact_read_root"
        in tools["ml_train_plan_vasp_states"].input_schema["properties"]["preparation_request"][
            "properties"
        ]
    )
    assert tools["ml_train_prepare_vasp_candidate"].annotations["readOnlyHint"] is True
    assert tools["ml_train_plan_vasp_states"].annotations["readOnlyHint"] is True


def test_project_null_scope_preserves_preparation_and_plan(tmp_path, preparation_case):
    original = _call(tmp_path, "ml_train_prepare_vasp_candidate", preparation_case)
    assert original["result_status"] == "ok", original
    null = _call(
        tmp_path,
        "ml_train_prepare_vasp_candidate",
        {**preparation_case, "artifact_read_root": None},
    )
    assert null["result"] == original["result"]
    request = state_plan_request(tmp_path, preparation_case)
    first = _call(tmp_path, "ml_train_plan_vasp_states", request)
    assert first["result_status"] == "ok", first
    request["preparation_request"]["artifact_read_root"] = None
    replay = _call(tmp_path, "ml_train_plan_vasp_states", request)
    assert replay["result"] == first["result"]
    assert "artifact_read_root" not in replay["result"]["plan"]
    assert "artifact_read_root" not in replay["result"]["replay_request"]["preparation_request"]


@pytest.mark.parametrize(
    "kind",
    ["missing", "null", "relative", "parent", "symlink", "outside", "other", "file", "source-tree"],
)
def test_bad_external_scope_stops_before_ranking_queue_or_renderer(
    external_preparation_case, monkeypatch, kind
):
    case = external_preparation_case
    from servers import ml_train
    from servers import ml_vasp_preparation as module

    arguments = copy.deepcopy(case.preparation)
    if kind == "missing":
        arguments.pop("artifact_read_root")
    elif kind == "null":
        arguments["artifact_read_root"] = None
    elif kind == "relative":
        arguments["artifact_read_root"] = "relative"
    elif kind == "parent":
        arguments["artifact_read_root"] += "/../" + case.root.name
    elif kind == "source-tree":
        arguments["artifact_read_root"] = str(Path(__file__).resolve().parents[3])
    else:
        path = case.root.parent / "outside" if kind == "outside" else case.root / "other"
        if kind == "symlink":
            path.symlink_to(case.root, target_is_directory=True)
        elif kind == "file":
            path.write_text("fixture")
        else:
            path.mkdir()
        arguments["artifact_read_root"] = str(path)

    def forbidden(*a, **kw):
        pytest.fail("content/queue/render before scope admission")

    monkeypatch.setattr(ml_train.MlRankingSnapshot, "model_validate_json", forbidden)
    monkeypatch.setattr(module, "read_sqlite_queue_tasks", forbidden)
    monkeypatch.setattr(module, "render_daily_vasp_input_bundle", forbidden)
    before = _files(case.root.parent)
    response = _prepare(case, arguments)
    assert response["result_status"] == "blocked", response
    assert response["result"]["queue_read_attempted"] is False
    assert before == _files(case.root.parent)


@pytest.mark.parametrize("kind", ["source", "pool", "queue", "sidecar"])
def test_external_scope_does_not_admit_source_pool_or_queue(
    external_preparation_case, monkeypatch, kind
):
    case = external_preparation_case
    from servers import ml_train
    from servers import ml_vasp_preparation as module

    arguments = copy.deepcopy(case.preparation)
    if kind == "queue":
        arguments["queue_database_path"] = str(case.root / "outside.sqlite")
    elif kind == "sidecar":
        Path(arguments["queue_database_path"] + "-wal").symlink_to(case.root / "outside")
    else:
        raw = arguments["snapshot"]["request"]["candidate_predictions"]["request"]
        if kind == "pool":
            raw["pool_artifact"]["uri"] = str(case.root / "outside.csv")
        else:
            raw["evaluation_receipt"]["request"]["dataset_snapshot"]["source_hashes"][0][
                "source_path"
            ] = str(case.root / "outside.csv")
        arguments["snapshot_sha256"] = sha(arguments["snapshot"])

    def forbidden(*a, **kw):
        pytest.fail("domain/queue/render before path admission")

    monkeypatch.setattr(ml_train.MlRankingSnapshot, "model_validate_json", forbidden)
    monkeypatch.setattr(module, "read_sqlite_queue_tasks", forbidden)
    monkeypatch.setattr(module, "render_daily_vasp_input_bundle", forbidden)
    before = _files(case.root.parent)
    result = _prepare(case, arguments)
    assert result["result_status"] == "blocked", result
    assert before == _files(case.root.parent)


@pytest.mark.parametrize("kind", ["model", "validation", "candidate", "environment"])
def test_preparation_replay_revalidates_original_external_sources(
    external_preparation_case, monkeypatch, kind
):
    case = external_preparation_case
    first = _prepare(case)
    assert first["result_status"] == "ok", first
    if kind == "environment":
        monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(case.worker.project_root))
    else:
        raw = case.preparation["snapshot"]["request"]["candidate_predictions"]["request"]
        artifact = (
            raw["prediction_artifact"]
            if kind == "candidate"
            else raw["evaluation_receipt"]["request"][
                "model_artifact" if kind == "model" else "prediction_artifact"
            ]
        )
        local_reference_path(artifact["uri"]).write_bytes(b"synthetic drift")
    from servers import ml_vasp_preparation as module

    monkeypatch.setattr(
        module, "render_daily_vasp_input_bundle", lambda *a: pytest.fail("render after drift")
    )
    before = _files(case.root.parent)
    result = _prepare(case, first["result"]["replay_request"])
    assert result["result_status"] == "blocked", result
    assert "preparation" not in result["result"]
    assert before == _files(case.root.parent)


def test_scope_normalization_and_changed_scope_bind_preparation_and_plan(
    external_preparation_case, monkeypatch
):
    case = external_preparation_case
    first = _prepare(case)
    assert first["result_status"] == "ok", first
    raw = copy.deepcopy(case.preparation)
    raw["artifact_read_root"] += "/."
    assert _prepare(case, raw)["result"] == first["result"]
    plan = _plan(case, _plan_request(case, first["result"]))
    assert plan["result_status"] == "ok", plan
    equivalent = _plan_request(case, first["result"])
    equivalent["preparation_request"]["artifact_read_root"] += "/."
    assert _plan(case, equivalent)["result"] == plan["result"]
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(case.root.parent))
    changed = copy.deepcopy(first["result"]["replay_request"])
    changed["artifact_read_root"] = str(case.root.parent)
    refused = _prepare(case, changed)
    assert refused["result_status"] == "blocked", refused
    changed.pop("expected_preparation_sha256")
    wider = _prepare(case, changed)
    assert wider["result_status"] == "ok", wider
    assert wider["result"]["preparation_sha256"] != first["result"]["preparation_sha256"]
    wider_plan = _plan(case, _plan_request(case, wider["result"]))
    assert wider_plan["result_status"] == "ok", wider_plan
    assert wider_plan["result"]["plan_sha256"] != plan["result"]["plan_sha256"]
    replay = copy.deepcopy(plan["result"]["replay_request"])
    replay["preparation_request"] = wider_plan["result"]["replay_request"]["preparation_request"]
    assert _plan(case, replay)["result_status"] == "blocked"


@pytest.mark.parametrize("kind", ["geometry", "missing-structure", "wrong-role", "task", "budget"])
def test_scope_cannot_bypass_structure_task_or_budget_contracts(external_preparation_case, kind):
    case = external_preparation_case
    first = _prepare(case)
    assert first["result_status"] == "ok", first
    arguments = copy.deepcopy(first["result"]["replay_request"])
    identity = next(iter(arguments["structure_requests"]))
    if kind == "budget":
        request = _plan_request(case, first["result"])
        request["resource_budget"]["max_cpus"] = 1
        result = _plan(case, request)
    else:
        if kind == "geometry":
            arguments["structure_requests"][identity]["coordinate_set"]["coordinates"][0][0] = 0.2
        elif kind == "missing-structure":
            arguments["structure_requests"].pop(identity)
        elif kind == "wrong-role":
            arguments["structure_requests"][identity]["canonical_structure"][
                "canonical_object_id"
            ] = "wrong.identity"
        else:
            task_id = arguments["task_id"]
            _mutate_task(
                arguments["queue_database_path"],
                task_id,
                lambda record: record["spec"]["task_payload"].update(selection_score=999),
            )
            observed = read_sqlite_queue_tasks(
                database_path=arguments["queue_database_path"], task_ids=[task_id]
            )[0]
            arguments["task_sha256"] = sha(observed.model_dump(mode="json"))
        result = _prepare(case, arguments)
    assert result["result_status"] == "blocked", result


def test_external_plan_is_rejected_by_default_shared_admission_schema(external_preparation_case):
    from jsonschema import Draft202012Validator
    from servers import ml_state_admission

    case = external_preparation_case
    prepared = _prepare(case)
    assert prepared["result_status"] == "ok", prepared
    plan = _plan(case, _plan_request(case, prepared["result"]))
    assert plan["result_status"] == "ok", plan
    arguments = {
        "project_root": str(case.worker.project_root),
        "plan_request": {
            k: v for k, v in plan["result"]["replay_request"].items() if k != "project_root"
        },
    }
    before = _files(case.root.parent)
    assert not Draft202012Validator(ml_state_admission._schema()).is_valid(arguments)
    assert before == _files(case.root.parent)


def test_new_source_process_restores_preparation_and_plan_without_models_or_writes(
    external_preparation_case,
):
    case = external_preparation_case
    prepared = _prepare(case)
    assert prepared["result_status"] == "ok", prepared
    plan = _plan(case, _plan_request(case, prepared["result"]))
    assert plan["result_status"] == "ok", plan
    saved = case.worker.project_root / "vasp-memory-replay.json"
    saved.write_text(json.dumps({"preparation": prepared["result"], "plan": plan["result"]}))
    script = case.worker.project_root / "vasp-memory-replay.py"
    script.write_text("""import importlib.abc,json,sys
from pathlib import Path
class NoModels(importlib.abc.MetaPathFinder):
    def find_spec(self,fullname,path=None,target=None):
        if fullname.split(".")[0] in {"sklearn","skops"}: raise AssertionError("model import")
sys.meta_path.insert(0,NoModels())
sys.path.insert(0,sys.argv[2])
from chem_compute_core import SqliteQueueConsumer
SqliteQueueConsumer.__init__=lambda *a,**kw: (_ for _ in ()).throw(AssertionError("mutable queue"))
from chem_compute_ops import LocalArtifactStoreAdapter
LocalArtifactStoreAdapter.write=lambda *a: (_ for _ in ()).throw(AssertionError("artifact write"))
from test_project_mcp_router import load_chem_mcp_server
old=json.loads(Path(sys.argv[1]).read_bytes())
server=load_chem_mcp_server()
def call(tool,arguments):
    return server.chem_compute_call_tool({"server":"ml-train","tool":tool,"execution_mode":"assist","arguments":arguments})
for key,tool in [("preparation","ml_train_prepare_vasp_candidate"),("plan","ml_train_plan_vasp_states")]:
    new=call(tool,old[key]["replay_request"])
    assert new["result_status"]=="ok",new
    assert new["result"]==old[key]
print(json.dumps(old))
""")
    before = _files(case.root.parent)
    p = subprocess.run(
        [sys.executable, str(script), str(saved), str(Path(__file__).parent)],
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True,
        text=True,
        timeout=45,
        check=False,
    )
    assert p.returncode == 0, p.stderr
    assert json.loads(p.stdout) == json.loads(saved.read_text())
    assert before == _files(case.root.parent)
