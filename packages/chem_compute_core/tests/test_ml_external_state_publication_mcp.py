"""External fixed state sources use original local publication and recovery."""

from __future__ import annotations

import copy
import hashlib
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from test_daily_vasp_publication_mcp import publication_case as publication_case
from test_ml_artifact_uri_mcp import _call
from test_ml_collected_feedback_mcp import _mutate_task
from test_ml_external_queue_mcp import _files
from test_ml_external_state_admission_mcp import _enqueue, _source_path
from test_ml_external_vasp_preparation_mcp import _plan, _plan_request, _prepare
from test_ml_external_vasp_preparation_mcp import (
    external_preparation_case as external_preparation_case,
)
from test_ml_state_publication_mcp import _records
from test_ml_state_publication_mcp import queued_publication as queued_publication
from test_ml_vasp_preparation_mcp import preparation_case as preparation_case

TOOL = "ml_train_publish_vasp_state"


@pytest.fixture
def external_publication_case(external_preparation_case):
    case = external_preparation_case
    directory = case.worker.project_root / "synthetic-potentials"
    directory.mkdir()
    paths = []
    for raw in case.preparation["structure_requests"].values():
        parts = []
        current = []
        for element in raw["potcar_policy"]["element_order"]:
            content = f"synthetic engineering potential {element}\n".encode()
            path = directory / element
            path.write_bytes(content)
            parts.append(content)
            current.append(str(path))
        raw["potcar_policy"]["content_hashes"] = [
            "sha256:" + hashlib.sha256(part).hexdigest() for part in parts
        ]
        raw["potcar_content_sha256"] = hashlib.sha256(b"".join(parts)).hexdigest()
        raw["potcar_byte_length"] = sum(map(len, parts))
        assert not paths or paths == current
        paths = current
    prepared = _prepare(case)
    assert prepared["result_status"] == "ok", prepared
    planned = _plan(case, _plan_request(case, prepared["result"]))
    assert planned["result_status"] == "ok", planned
    case.state_admission = {
        "plan_request": {
            k: v for k, v in planned["result"]["replay_request"].items() if k != "project_root"
        }
    }
    admitted = _enqueue(case)
    assert admitted["result_status"] == "ok", admitted
    case.admitted = admitted["result"]
    spec = case.admitted["tasks"][0]["spec"]
    case.publication = {
        "admission_request": {
            k: v for k, v in case.admitted["replay_request"].items() if k != "project_root"
        },
        "task_id": spec["task_id"],
        "task_spec_sha256": sha(spec),
        "workdir": str(case.worker.project_root / "published-state"),
        "potcar_component_paths": paths,
    }
    return case


def _publish(case, arguments=None):
    return _call(
        case.worker.project_root,
        TOOL,
        case.publication if arguments is None else arguments,
        case.mode,
    )


@pytest.mark.parametrize(
    "external_preparation_case",
    [
        (mode, flavor)
        for mode in ("assist", "reproducible")
        for flavor in ("plain", "electrochemical")
    ],
    indirect=True,
)
def test_external_state_publishes_exact_inputs_and_binding(external_publication_case, monkeypatch):
    case = external_publication_case

    def forbidden(*a, **kw):
        pytest.fail("model, store write, mutable queue or runner during publication")

    monkeypatch.setattr("chem_compute_core.SqliteQueueConsumer.__init__", forbidden)
    monkeypatch.setattr(type(case.store), "write", forbidden)
    monkeypatch.setattr(sys.modules["chem_mcp_shared"], "run_process", forbidden)
    calls = (list(case.fake.calls), list(case.fake.predict_calls))
    protected = {**_files(case.scope), **_files(case.root / "worker-runs")}
    records = _records(case.publication)
    first = _publish(case)
    assert first["result_status"] == "ok", first
    value = first["result"]
    assert value["artifact_read_root"] == str(case.root)
    assert value["binding"]["operation_id"] == case.admitted["operation_id"]
    assert value["filesystem_materialized"] and value["queue_binding_verified"]
    assert not value["queue_mutation_performed"] and not value["runner_dispatch_permitted"]
    assert not value["execution_permitted"] and not value["final_input_approved"]
    target = Path(case.publication["workdir"])
    spec = case.admitted["tasks"][0]["spec"]
    receipt = spec["task_payload"]["prepared_input"]["render_receipt"]
    assert value["binding"]["task_spec"] == spec
    assert value["binding"]["publication_request"]["receipt"] == receipt
    for item in receipt["rendered_files"]:
        assert (target / item["relative_path"]).read_bytes() == item["content"].encode()
    potential = b"".join(Path(p).read_bytes() for p in case.publication["potcar_component_paths"])
    assert (target / "POTCAR").read_bytes() == potential
    assert potential.decode() not in json.dumps(value)
    assert len(list(target.iterdir())) == 7
    assert json.loads(Path(value["binding_path"]).read_bytes()) == value["binding"]
    assert (
        hashlib.sha256(Path(value["binding_path"]).read_bytes()).hexdigest()
        == value["binding_sha256"]
    )
    before = _files(target)
    again = _publish(case, value["replay_request"])
    assert again["result_status"] == "ok", again
    assert again["result"]["binding"] == value["binding"]
    assert not again["result"]["side_effects_executed"]
    assert before == _files(target)
    assert records == _records(case.publication)
    assert protected == {**_files(case.scope), **_files(case.root / "worker-runs")}
    assert calls == (case.fake.calls, case.fake.predict_calls)


def test_project_null_keeps_original_publication(tmp_path, queued_publication):
    first = _call(tmp_path, TOOL, queued_publication)
    assert first["result_status"] == "ok", first
    raw = copy.deepcopy(queued_publication)
    raw["admission_request"]["plan_request"]["preparation_request"]["artifact_read_root"] = None
    before = _files(Path(raw["workdir"]))
    second = _call(tmp_path, TOOL, raw)
    assert second["result_status"] == "ok", second
    assert second["result"]["binding"] == first["result"]["binding"]
    assert second["result"]["replay_request"] == first["result"]["replay_request"]
    assert "artifact_read_root" not in second["result"]
    assert before == _files(Path(raw["workdir"]))


def test_equivalent_scope_keeps_binding_and_other_valid_scope_cannot_adopt(
    external_publication_case, monkeypatch
):
    case = external_publication_case
    first = _publish(case)
    assert first["result_status"] == "ok", first
    raw = copy.deepcopy(case.publication)
    request = raw["admission_request"]["plan_request"]["preparation_request"]
    request["artifact_read_root"] += "/."
    second = _publish(case, raw)
    assert second["result_status"] == "ok", second
    assert second["result"]["binding"] == first["result"]["binding"]
    assert second["result"]["replay_request"] == first["result"]["replay_request"]
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(case.root.parent))
    request["artifact_read_root"] = str(case.root.parent)
    before = _files(Path(raw["workdir"]))
    rejected = _publish(case, raw)
    assert rejected["result_status"] == "blocked", rejected
    assert not rejected["result"]["write_attempted"]
    assert before == _files(Path(raw["workdir"]))


def _forbid_plan_and_publish(monkeypatch):
    from servers import ml_state_collection
    from servers import ml_state_publication as module

    def fail(*a, **kw):
        pytest.fail("domain/queue/publication entered before path admission")

    monkeypatch.setattr(ml_state_collection, "_revalidate_inputs", fail)
    monkeypatch.setattr(module, "vasp_input_publish_daily", fail)


@pytest.mark.parametrize(
    "kind", ["missing", "null", "relative", "parent", "symlink", "other", "file", "source-tree"]
)
def test_scope_refused_before_plan_or_writes(external_publication_case, monkeypatch, kind):
    case = external_publication_case
    raw = copy.deepcopy(case.publication)
    request = raw["admission_request"]["plan_request"]["preparation_request"]
    if kind == "missing":
        request.pop("artifact_read_root")
    elif kind == "null":
        request["artifact_read_root"] = None
    elif kind == "relative":
        request["artifact_read_root"] = "relative"
    elif kind == "parent":
        request["artifact_read_root"] += "/../" + case.root.name
    elif kind == "source-tree":
        request["artifact_read_root"] = str(Path(__file__).resolve().parents[3])
    else:
        other = case.root / "other"
        if kind == "symlink":
            other.symlink_to(case.root, target_is_directory=True)
        elif kind == "file":
            other.write_bytes(b"fixture")
        else:
            other.mkdir()
        request["artifact_read_root"] = str(other)
    _forbid_plan_and_publish(monkeypatch)
    before = _files(case.root.parent)
    rejected = _publish(case, raw)
    assert rejected["result_status"] == "blocked", rejected
    assert not rejected["result"]["write_attempted"]
    assert before == _files(case.root.parent)


@pytest.mark.parametrize(
    "kind", ["source", "pool", "queue", "sidecar", "model", "prediction", "workdir", "potcar"]
)
def test_all_paths_precede_domain_or_output_access(external_publication_case, monkeypatch, kind):
    case = external_publication_case
    raw = copy.deepcopy(case.publication)
    request = raw["admission_request"]["plan_request"]["preparation_request"]
    candidate = request["snapshot"]["request"]["candidate_predictions"]["request"]
    if kind == "queue":
        request["queue_database_path"] = str(case.root / "outside.sqlite")
    elif kind == "sidecar":
        Path(request["queue_database_path"] + "-wal").symlink_to(case.root / "outside-wal")
    elif kind == "source":
        request["snapshot"]["request"]["training_preview"]["prediction_evaluation"]["request"][
            "dataset_snapshot"
        ]["source_hashes"][0]["source_path"] = str(case.root / "outside.csv")
    elif kind == "pool":
        candidate["pool_artifact"]["uri"] = str(case.root / "outside.csv")
    elif kind == "model":
        candidate["evaluation_receipt"]["request"]["model_artifact"]["uri"] = str(
            case.root.parent / "outside.bin"
        )
    elif kind == "prediction":
        candidate["prediction_artifact"]["uri"] = str(case.root.parent / "outside.json")
    elif kind == "workdir":
        raw["workdir"] = str(case.root / "outside-workdir")
    else:
        raw["potcar_component_paths"] = [str(case.root / "outside-potential")]
    request["snapshot_sha256"] = sha(request["snapshot"])
    _forbid_plan_and_publish(monkeypatch)
    before = _files(case.root.parent)
    rejected = _publish(case, raw)
    assert rejected["result_status"] == "blocked", rejected
    assert not rejected["result"]["write_attempted"]
    assert before == _files(case.root.parent)


@pytest.mark.parametrize(
    "kind", ["model", "validation", "candidate", "source", "pool", "environment"]
)
def test_replay_checks_original_sources_and_environment(
    external_publication_case, monkeypatch, kind
):
    case = external_publication_case
    first = _publish(case)
    assert first["result_status"] == "ok", first
    if kind == "environment":
        monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(case.worker.project_root))
    else:
        _source_path(case, kind).write_bytes(b"synthetic replay drift")
    from servers import ml_state_publication as module

    monkeypatch.setattr(
        module, "vasp_input_publish_daily", lambda *a: pytest.fail("publish after source drift")
    )
    before = _files(case.root.parent)
    rejected = _publish(case, first["result"]["replay_request"])
    assert rejected["result_status"] == "blocked", rejected
    assert not rejected["result"]["write_attempted"]
    assert before == _files(case.root.parent)


@pytest.mark.parametrize("kind", ["geometry", "role", "queue-spec"])
def test_external_publication_keeps_structure_and_task_commitments(external_publication_case, kind):
    case = external_publication_case
    raw = copy.deepcopy(case.publication)
    request = raw["admission_request"]["plan_request"]["preparation_request"]
    render = next(iter(request["structure_requests"].values()))
    if kind == "geometry":
        render["coordinate_set"]["coordinates"][0][0] = 0.2
    elif kind == "role":
        render["canonical_structure"]["canonical_object_id"] = "wrong.identity"
    else:
        _mutate_task(
            request["queue_database_path"],
            raw["task_id"],
            lambda row: row["spec"]["task_payload"].update(candidate_ref="forged.candidate"),
        )
        raw["task_spec_sha256"] = sha(_records(raw)[0]["spec"])
    before = _files(case.root.parent)
    rejected = _publish(case, raw)
    assert rejected["result_status"] == "blocked", rejected
    assert not rejected["result"]["write_attempted"]
    assert before == _files(case.root.parent)


@pytest.mark.parametrize("kind", ["model", "environment"])
@pytest.mark.parametrize(
    "stage,expected_files", [("before-inputs", 0), ("before-binding", 6), ("before-success", 7)]
)
def test_source_drift_at_write_boundaries_preserves_files_and_resumes(
    external_publication_case, monkeypatch, kind, stage, expected_files
):
    case = external_publication_case
    from servers import ml_state_publication as module
    from servers import vasp_input_compiler as vasp

    source = _source_path(case, "model")
    original_bytes = source.read_bytes()
    original_env = os.environ["CHEM_COMPUTE_EVIDENCE_ROOT"]
    records = _records(case.publication)

    def drift():
        if kind == "model":
            source.write_bytes(b"synthetic boundary drift")
        else:
            monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(case.worker.project_root))

    with monkeypatch.context() as context:
        if stage == "before-inputs":
            observe = module._observe

            def observed(*a):
                value = observe(*a)
                drift()
                return value

            context.setattr(module, "_observe", observed)
        elif stage == "before-binding":
            publish = module.vasp_input_publish_daily

            def published(*a):
                value = publish(*a)
                assert value["status"] == "ok", value
                drift()
                return value

            context.setattr(module, "vasp_input_publish_daily", published)
        else:
            save = vasp.publish_new_bytes

            def saved(path, raw):
                value = save(path, raw)
                if path.name == "candidate-state-inputs.json":
                    drift()
                return value

            context.setattr(vasp, "publish_new_bytes", saved)
        rejected = _publish(case)
    assert rejected["result_status"] == "blocked", rejected
    assert not rejected["result"]["queue_binding_verified"]
    assert not rejected["result"]["filesystem_materialized"]
    assert rejected["result"]["write_attempted"] == bool(expected_files)
    target = Path(case.publication["workdir"])
    before = _files(target)
    assert len(before) == expected_files
    source.write_bytes(original_bytes)
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", original_env)
    restored = _publish(case, rejected["result"]["replay_request"])
    assert restored["result_status"] == "ok", restored
    assert len(_files(target)) == 7
    assert all(_files(target)[path] == facts for path, facts in before.items())
    assert records == _records(case.publication)


@pytest.mark.parametrize("position", [0, 3, 6])
@pytest.mark.parametrize("after", [False, True])
def test_partial_external_publication_reuses_exact_files(
    external_publication_case, monkeypatch, position, after
):
    case = external_publication_case
    from servers import vasp_input_compiler as vasp

    original = vasp.publish_new_bytes
    count = 0

    def interrupted(path, raw):
        nonlocal count
        selected = count == position
        count += 1
        if selected and not after:
            raise OSError("synthetic external interruption before exclusive link")
        result = original(path, raw)
        if selected:
            raise OSError("synthetic external interruption after exclusive link")
        return result

    with monkeypatch.context() as context:
        context.setattr(vasp, "publish_new_bytes", interrupted)
        first = _publish(case)
    assert first["result_status"] == "blocked", first
    assert first["result"]["side_effects_may_have_occurred"]
    target = Path(case.publication["workdir"])
    before = _files(target)
    assert len(before) == position + int(after)
    restored = _publish(case, first["result"]["replay_request"])
    assert restored["result_status"] == "ok", restored
    assert len(_files(target)) == 7
    assert all(_files(target)[path] == facts for path, facts in before.items())


@pytest.mark.parametrize("partial", [False, True])
def test_new_source_process_recovers_external_publication_without_models_or_queue_writes(
    external_publication_case, monkeypatch, partial
):
    case = external_publication_case
    from servers import vasp_input_compiler as vasp

    with monkeypatch.context() as context:
        if partial:
            original = vasp.publish_new_bytes

            def interrupted(path, raw):
                if path.name == "KPOINTS":
                    raise OSError("synthetic partial external process publication")
                return original(path, raw)

            context.setattr(vasp, "publish_new_bytes", interrupted)
        first = _publish(case)
    assert first["result_status"] == ("blocked" if partial else "ok"), first
    target = Path(case.publication["workdir"])
    before = _files(target)
    saved = case.worker.project_root / "external-publication-replay.json"
    saved.write_text(json.dumps(first["result"]))
    script = case.worker.project_root / "external-publication-replay.py"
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
LocalArtifactStoreAdapter.write=lambda *a: (_ for _ in ()).throw(AssertionError("artifact store write"))
from _mcp_router_helpers import load_chem_mcp_server
server=load_chem_mcp_server()
from servers import ml_state_admission
def fail(*a,**kw): raise AssertionError("enqueue/runner")
ml_state_admission.ml_train_enqueue_vasp_states=fail
import chem_mcp_shared
chem_mcp_shared.run_process=fail
old=json.loads(Path(sys.argv[1]).read_bytes())
response=server.chem_compute_call_tool({"server":"ml-train","tool":"ml_train_publish_vasp_state","execution_mode":"assist","arguments":old["replay_request"]})
assert response["result_status"]=="ok",response
assert response["result"]["binding_sha256"]==old["binding_sha256"]
print(json.dumps(response["result"]))
""")
    process = subprocess.run(
        [sys.executable, str(script), str(saved), str(Path(__file__).parent)],
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert process.returncode == 0, process.stderr
    value = json.loads(process.stdout)
    assert value["artifact_read_root"] == str(case.root)
    assert len(_files(target)) == 7
    assert all(_files(target)[path] == facts for path, facts in before.items())


def test_concurrent_external_publication_keeps_original_binding(external_publication_case):
    case = external_publication_case
    records = _records(case.publication)
    with ThreadPoolExecutor(max_workers=3) as pool:
        responses = list(pool.map(lambda _: _publish(case), range(3)))
    assert all(r["result_status"] == "ok" for r in responses), responses
    assert len({r["result"]["binding_sha256"] for r in responses}) == 1
    assert len(_files(Path(case.publication["workdir"]))) == 7
    assert records == _records(case.publication)


def test_only_publication_registration_expands_its_contract(external_publication_case):
    from servers import ml_state_admission, ml_state_collection, ml_state_publication

    def supports(schema):
        return (
            "artifact_read_root"
            in schema["properties"]["plan_request"]["properties"]["preparation_request"][
                "properties"
            ]
        )

    assert not supports(ml_state_admission._schema())
    assert not supports(ml_state_collection.admission_schema())
    assert supports(ml_state_publication._schema()["properties"]["admission_request"])
    assert not ml_state_publication.tools()[0].annotations["readOnlyHint"]
