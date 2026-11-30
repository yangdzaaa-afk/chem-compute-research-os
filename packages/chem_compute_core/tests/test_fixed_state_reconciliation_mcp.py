"""Current-source accepted-state reconciliation, synthetic transport only."""

import copy
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pytest
import yaml
from _mcp_router_helpers import load_chem_mcp_server, load_mcp_module
from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from chem_compute_ops.ssh_slurm_runner import RemoteCommandResult, SshSlurmRunner
from packages.chem_compute_ops.tests.test_ssh_slurm_runner import RecordingRemoteExecutor
from test_ml_candidate_predictions_mcp import _call
from test_project_fixed_state_lifecycle import _manifest
from test_project_fixed_state_lifecycle import accepted_case as accepted_case
from test_project_fixed_state_lifecycle import bound_case as bound_case
from test_project_fixed_state_lifecycle import lease_context as lease_context
from test_project_fixed_state_lifecycle import preparation_case as preparation_case
from test_project_fixed_state_lifecycle import project_authority_case as project_authority_case
from test_project_fixed_state_lifecycle import publication_case as publication_case
from test_project_fixed_state_lifecycle import queued_publication as queued_publication


def test_accepted_state_reconciliation_is_a_callable_source_tool():
    load_chem_mcp_server()
    from servers.ml_train import tools

    tool = next((t for t in tools() if t.name == "ml_train_reconcile_vasp_state"), None)
    assert tool is not None, "accepted fixed-state reconciliation has no source tool"
    assert not tool.annotations["readOnlyHint"]
    assert tool.input_schema["additionalProperties"] is False


@pytest.fixture
def reconciliation_case(tmp_path, monkeypatch, accepted_case):
    from servers import ml_state_reconciliation as module
    from servers.authorization import configured_authorization_context

    c = accepted_case
    context = c["base"]["options"]["authorization_context"]
    root = configured_authorization_context(context, create_directories=False)["evidence_root"]
    destination = Path(root) / "synthetic-reconciliation"
    destination.mkdir()
    paths = {}
    for name, source in {
        "runner": tmp_path / "accepted-bottom.sqlite3",
        "adapter": tmp_path / "accepted-adapter" / "adapter.sqlite3",
        "dispatcher": tmp_path / "project-dispatch.sqlite3",
    }.items():
        target = destination / (name + ".sqlite3")
        with (
            closing(sqlite3.connect(source)) as original,
            closing(sqlite3.connect(target)) as copied,
        ):
            original.backup(copied)
        paths[name + "_database_path"] = str(target)
    runtime = {
        **paths,
        "runner_state_namespace": "synthetic.fixed",
        "adapter_state_namespace": "test.adapter",
        "dispatcher_state_namespace": "synthetic.project.fixed-state",
        "max_concurrent": 10,
        "configuration": c["config"].model_dump(mode="json"),
        "authorization_context": context,
        "ticket_paths": c["paths"],
    }
    request = {
        "project_root": c["config"].project_root,
        "admission_request": copy.deepcopy(c["base"]["request"]["admission_request"]),
        "task_id": c["spec"].task_id,
        "runtime": runtime,
        "expected_runtime_sha256": sha(runtime),
    }
    request["admission_request_sha256"] = sha(request["admission_request"])
    profile = c["submit_executor"].transport_profile
    responses = [
        RemoteCommandResult(0, "COMPLETED\n"),
        RemoteCommandResult(0, "COMPLETED\n"),
        RemoteCommandResult(0, _manifest(c)),
    ]
    executors = []
    profile_provider = module._transport_profile

    def runner(profile, store, namespace):
        fake = RecordingRemoteExecutor(list(responses), profile)
        executors.append(fake)
        return SshSlurmRunner(
            transport_profile=profile, executor=fake, state_store=store, state_namespace=namespace
        )

    monkeypatch.setattr(module, "_transport_profile", lambda: profile)
    monkeypatch.setattr(module, "_runner", runner)
    return dict(
        base=c,
        request=request,
        executors=executors,
        responses=responses,
        module=module,
        profile_provider=profile_provider,
    )


@pytest.mark.parametrize("preparation_case", ["assist", "reproducible"], indirect=True)
def test_source_tool_restores_collects_and_completes_original_state(reconciliation_case):
    c = reconciliation_case
    base = c["base"]
    original = base["spec"].model_dump(mode="json")
    result = _call(
        Path(base["config"].project_root),
        "ml_train_reconcile_vasp_state",
        c["request"],
        base["base"]["mode"],
    )
    assert result["result_status"] == "ok", result
    payload = result["result"]
    assert payload["task_record"]["state"] == "completed"
    assert len(payload["task_record"]["produced_evidence_refs"]) == 7
    collected = payload["collection_result"]
    assert payload["collection_result_sha256"] == sha(collected)
    assert payload["collection_receipt_available"]
    assert len(collected["artifact_bundle"]["artifacts"]) == 7
    assert payload["task_record"]["spec"] == original
    assert not payload["files_downloaded"]
    assert not payload["scientific_qualification_verified"]
    assert [call[2][0] for call in c["executors"][0].calls] == ["squeue", "squeue", "python3"]
    again = _call(
        Path(base["config"].project_root),
        "ml_train_reconcile_vasp_state",
        c["request"],
        base["base"]["mode"],
    )
    assert again["result_status"] == "ok", again
    assert again["result"]["collection_result"] == collected
    assert again["result"]["collection_result_sha256"] == sha(collected)
    assert not c["executors"][-1].calls
    assert len(base["submit_executor"].calls) == 1


def _invoke(c, *, mode=None):
    base = c["base"]
    return _call(
        Path(base["config"].project_root),
        "ml_train_reconcile_vasp_state",
        c["request"],
        mode or base["base"]["mode"],
    )


def _repin(c):
    c["request"]["expected_runtime_sha256"] = sha(c["request"]["runtime"])


@pytest.mark.parametrize(
    "fault",
    [
        "runtime_hash",
        "admission_hash",
        "task",
        "configuration_mode",
        "context_project",
        "profile",
        "target",
        "remote_root",
        "missing_store",
        "outside_store",
        "adapter_namespace",
        "runner_namespace",
        "dispatcher_namespace",
        "capacity",
        "collection",
        "source",
        "executable",
    ],
)
def test_invalid_context_cannot_reach_remote_operations(
    reconciliation_case, monkeypatch, tmp_path, fault
):
    c = reconciliation_case
    runtime = c["request"]["runtime"]
    if fault == "runtime_hash":
        c["request"]["expected_runtime_sha256"] = "0" * 64
    elif fault == "admission_hash":
        c["request"]["admission_request_sha256"] = "0" * 64
    elif fault == "task":
        c["request"]["task_id"] = "other"
    elif fault == "configuration_mode":
        runtime["configuration"]["execution_mode"] = "reproducible"
    elif fault == "context_project":
        runtime["authorization_context"]["project_root"] = str(tmp_path / "other")
    elif fault in {"profile", "target", "remote_root"}:
        original = c["module"]._transport_profile()
        key, value = {
            "profile": ("profile_id", "other"),
            "target": ("ssh_target", "other.invalid"),
            "remote_root": ("remote_root", "/outside"),
        }[fault]
        monkeypatch.setattr(
            c["module"], "_transport_profile", lambda: original.model_copy(update={key: value})
        )
    elif fault in {"missing_store", "outside_store"}:
        runtime["runner_database_path"] = str(tmp_path / "missing.sqlite3")
        if fault == "outside_store":
            Path(runtime["runner_database_path"]).write_bytes(b"outside")
    elif fault.endswith("_namespace"):
        runtime[fault.replace("_namespace", "_state_namespace")] = "unknown"
    elif fault == "capacity":
        runtime["max_concurrent"] = 9
    elif fault == "collection":
        runtime["configuration"]["max_transfer_bytes"] += 1
    elif fault == "source":
        Path(runtime["configuration"]["publication_binding_path"]).write_bytes(b"{}")
    elif fault == "executable":
        runtime["ssh_executable"] = "/arbitrary/ssh"
    if fault != "runtime_hash":
        _repin(c)
    result = _invoke(c)
    assert result["result_status"] != "ok", result
    assert not any(e.calls for e in c["executors"])
    assert len(c["base"]["submit_executor"].calls) == 1


@pytest.mark.parametrize("action", ["run.observe", "run.collect"])
@pytest.mark.parametrize("fault", ["revoked", "expired", "command", "missing_action"])
def test_current_permission_denial_never_collects_or_completes(reconciliation_case, action, fault):
    c = reconciliation_case
    path = Path(c["base"]["paths"][action])
    if fault == "missing_action":
        c["request"]["runtime"]["ticket_paths"].pop(action)
        _repin(c)
    else:
        raw = yaml.safe_load(path.read_text())
        if fault == "revoked":
            raw["revoked_at"] = "2026-01-01T00:00:00Z"
        elif fault == "expired":
            raw["expires_at"] = "2020-01-01T00:00:00Z"
        else:
            raw["allowed_commands"] = ["*"]
        path.write_text(yaml.safe_dump(raw))
    result = _invoke(c)
    assert result["result_status"] != "ok", result
    assert not any(call[2][0] == "python3" for e in c["executors"] for call in e.calls)
    assert (
        c["base"]["base"]["queue"].get_task(c["base"]["spec"].task_id).state.value == "dispatched"
    )


def test_source_tool_observes_running_then_resumes_collection(reconciliation_case):
    c = reconciliation_case
    c["responses"][:] = [RemoteCommandResult(0, "RUNNING\n")]
    first = _invoke(c)
    assert first["result_status"] == "ok", first
    assert first["result"]["task_record"]["state"] == "running"
    c["responses"][:] = [
        RemoteCommandResult(0, "COMPLETED\n"),
        RemoteCommandResult(0, "COMPLETED\n"),
        RemoteCommandResult(0, _manifest(c["base"])),
    ]
    second = _invoke(c)
    assert second["result_status"] == "ok", second
    assert second["result"]["task_record"]["state"] == "completed"
    assert all(
        call[2][0] in {"squeue", "sacct", "python3"} for e in c["executors"] for call in e.calls
    )


def test_manifest_failure_preserves_queue_and_can_continue_without_resubmission(
    reconciliation_case,
):
    c = reconciliation_case
    c["responses"][-1] = RemoteCommandResult(1, "", "synthetic manifest unavailable")
    first = _invoke(c)
    assert first["result_status"] != "ok", first
    assert not first["result"]["queue_mutation_performed"]
    c["responses"][-1] = RemoteCommandResult(0, _manifest(c["base"]))
    second = _invoke(c)
    assert second["result_status"] == "ok", second
    assert len(c["base"]["submit_executor"].calls) == 1


def test_controlled_route_cannot_open_runtime_or_start_operation(reconciliation_case):
    c = reconciliation_case
    result = _invoke(c, mode="controlled")
    assert result["result_status"] != "ok", result
    assert not c["executors"]


def test_default_profile_uses_application_configuration_and_fixed_manifest_allowlist(
    reconciliation_case, monkeypatch
):
    c = reconciliation_case
    server = load_chem_mcp_server()
    monkeypatch.setitem(sys.modules, "chem_mcp_server", server)
    original = c["base"]["submit_executor"].transport_profile
    source = original.model_dump(mode="json")
    source["allowed_commands"].remove("python3")
    monkeypatch.setattr(
        load_mcp_module('mcp_remote_profile'),
        "remote_cluster_profile",
        lambda: {
            "status": "ok",
            "runner_transport_profile": copy.deepcopy(source),
        },
    )
    profile = c["profile_provider"]()
    assert profile.ssh_executable == original.ssh_executable
    assert profile.ssh_target == original.ssh_target
    assert "python3" in profile.allowed_commands
    assert "python3" not in source["allowed_commands"]
    monkeypatch.setattr(load_mcp_module('mcp_remote_profile'), "remote_cluster_profile", lambda: {"status": "needs_configuration"})
    with pytest.raises(ValueError, match="unavailable"):
        c["profile_provider"]()


def test_source_tool_continues_in_a_new_python_process(reconciliation_case, tmp_path):
    c = reconciliation_case
    root = Path(__file__).resolve().parents[3]
    payload_path = tmp_path / "child-reconciliation.json"
    payload_path.write_text(
        json.dumps(
            {
                "request": c["request"],
                "profile": c["base"]["submit_executor"].transport_profile.model_dump(mode="json"),
                "manifest": _manifest(c["base"]),
                "mode": c["base"]["base"]["mode"],
            }
        )
    )
    script = tmp_path / "child-reconciliation.py"
    script.write_text("""import json,sys
from pathlib import Path
root=Path(sys.argv[1]);sys.path.insert(0,str(root/'packages/chem_compute_core/tests'))
from _mcp_router_helpers import load_chem_mcp_server
server=load_chem_mcp_server()
from servers import ml_state_reconciliation as module
from chem_compute_ops.ssh_slurm_runner import SshSlurmRunner,SshSlurmTransportProfile,RemoteCommandResult
payload=json.loads(Path(sys.argv[2]).read_text());calls=[]
profile=SshSlurmTransportProfile.model_validate(payload['profile'])
class Fake:
    def __init__(self):
        self.transport_profile=profile
        self.responses=[RemoteCommandResult(0,'COMPLETED\\n'),RemoteCommandResult(0,'COMPLETED\\n'),RemoteCommandResult(0,payload['manifest'])]
    def run(self,**kw):
        calls.append(kw['command'][0]);return self.responses.pop(0)
module._transport_profile=lambda:profile
module._runner=lambda profile,store,namespace:SshSlurmRunner(transport_profile=profile,executor=Fake(),state_store=store,state_namespace=namespace)
result=server.chem_compute_call_tool({'server':'ml-train','tool':'ml_train_reconcile_vasp_state','execution_mode':payload['mode'],'arguments':payload['request']})
print(json.dumps({'result':result,'calls':calls}))
""")
    completed = subprocess.run(
        [sys.executable, str(script), str(root), str(payload_path)],
        capture_output=True,
        text=True,
        timeout=60,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )
    assert completed.returncode == 0, completed.stderr
    child = json.loads(completed.stdout)
    assert child["result"]["result_status"] == "ok", child
    assert child["result"]["result"]["task_record"]["state"] == "completed"
    assert child["calls"] == ["squeue", "squeue", "python3"]
    historical = child["result"]["result"]["collection_result"]
    replay = _invoke(c)
    assert replay["result_status"] == "ok", replay
    assert replay["result"]["collection_result"] == historical
    assert not c["executors"][-1].calls


def test_store_path_change_during_source_check_is_rejected_before_open(
    reconciliation_case, monkeypatch, tmp_path
):
    c = reconciliation_case
    original = c["module"].ml_train_inspect_vasp_states
    path = Path(c["request"]["runtime"]["runner_database_path"])
    saved = tmp_path / "synthetic-runner.saved.sqlite3"

    def inspection(*args, **kwargs):
        result = original(*args, **kwargs)
        path.rename(saved)
        path.symlink_to(saved)
        return result

    monkeypatch.setattr(c["module"], "ml_train_inspect_vasp_states", inspection)
    result = _invoke(c)
    assert result["result_status"] != "ok", result
    assert not result["result"]["runtime_store_open_attempted"]
    assert not c["executors"]


@pytest.mark.parametrize("fault", ["unrelated", "missing_history", "missing_revision"])
def test_unrelated_or_old_sqlite_is_never_initialized_or_repaired(reconciliation_case, fault):
    c = reconciliation_case
    source = Path(c["request"]["runtime"]["runner_database_path"])
    path = source.parent / (fault + ".sqlite3")
    with closing(sqlite3.connect(path)) as connection:
        if fault == "missing_revision":
            with closing(sqlite3.connect(source)) as original:
                original.backup(connection)
            connection.execute("delete from durable_state_record_history")
        else:
            connection.execute("create table user_data (content text)")
            connection.execute("insert into user_data values ('synthetic preserve me')")
        if fault == "missing_history":
            connection.execute(
                "create table durable_state_records (scope text, entity_id text, revision integer)"
            )
        connection.commit()
    before = path.read_bytes()
    c["request"]["runtime"]["runner_database_path"] = str(path)
    _repin(c)
    result = _invoke(c)
    assert result["result_status"] != "ok", result
    assert path.read_bytes() == before
    assert not result["result"]["runtime_store_open_attempted"]
    assert not c["executors"]


def test_source_drift_after_observation_blocks_collection(reconciliation_case, monkeypatch):
    c = reconciliation_case
    original = c["module"]._runner
    binding = Path(c["request"]["runtime"]["configuration"]["publication_binding_path"])

    def runner(*args):
        bottom = original(*args)
        executor = c["executors"][-1]
        run = executor.run

        def observe(**kwargs):
            response = run(**kwargs)
            binding.write_bytes(b"{}")
            return response

        monkeypatch.setattr(executor, "run", observe)
        return bottom

    monkeypatch.setattr(c["module"], "_runner", runner)
    result = _invoke(c)
    assert result["result_status"] != "ok", result
    assert [call[2][0] for e in c["executors"] for call in e.calls] == ["squeue"]
    assert not result["result"]["queue_mutation_performed"]
    assert len(c["base"]["submit_executor"].calls) == 1


def test_legacy_completed_task_reports_missing_collection_without_remote_read(reconciliation_case):
    c = reconciliation_case
    assert _invoke(c)["result_status"] == "ok"
    with sqlite3.connect(c["request"]["runtime"]["runner_database_path"]) as connection:
        connection.execute(
            "delete from durable_state_records where scope like 'ops.ssh_slurm_collections.%'"
        )
    replay = _invoke(c)
    assert replay["result_status"] == "ok", replay
    assert replay["result"]["task_record"]["state"] == "completed"
    assert replay["result"]["collection_receipt_available"] is False
    assert replay["result"]["collection_result"] is None
    assert replay["result"]["collection_result_sha256"] is None
    assert not c["executors"][-1].calls


@pytest.mark.parametrize("after_commit", [False, True])
def test_collection_receipt_is_durable_before_queue_completion(
    reconciliation_case, monkeypatch, after_commit
):
    c = reconciliation_case
    original = c["module"]._runner

    def runner(*args):
        bottom = original(*args)
        write = bottom._state_store.compare_and_set

        def interrupted(request):
            if "collections" in request.key.scope:
                if after_commit:
                    write(request)
                raise RuntimeError("synthetic collection persistence interruption")
            return write(request)

        monkeypatch.setattr(bottom._state_store, "compare_and_set", interrupted)
        return bottom

    monkeypatch.setattr(c["module"], "_runner", runner)
    failed = _invoke(c)
    assert failed["result_status"] != "ok", failed
    assert failed["result"]["task_record"]["state"] != "completed"
    assert [call[2][0] for call in c["executors"][-1].calls] == ["squeue", "squeue", "python3"]
    monkeypatch.setattr(c["module"], "_runner", original)
    resumed = _invoke(c)
    assert resumed["result_status"] == "ok", resumed
    assert resumed["result"]["task_record"]["state"] == "completed"
    assert resumed["result"]["collection_receipt_available"]
    assert [call[2][0] for call in c["executors"][-1].calls] == (
        ["squeue", "squeue"] if after_commit else ["squeue", "squeue", "python3"]
    )
    assert len(c["base"]["submit_executor"].calls) == 1


def test_recovered_manifest_preserves_actual_bytes_and_original_roles(reconciliation_case):
    from test_collected_input_binding_mcp import HELPERS, synthetic_output_bytes

    c = reconciliation_case
    base = c["base"]
    config = base["config"]
    project = Path(config.project_root)
    workdir = Path(config.publication_binding_path).parent
    payload = base["spec"].task_payload
    prepared = payload["prepared_input"]["render_receipt"]["request"]
    synthetic = HELPERS["HELPERS"]["_request"](project, state=payload["state_ref"])
    for name, content in synthetic_output_bytes(
        synthetic, len(prepared["coordinate_set"]["atom_labels"])
    ).items():
        (workdir / name).write_bytes(content)
    (workdir / "CONTCAR").write_bytes((workdir / "POSCAR").read_bytes())
    names = base["entry"].collection_package.expected_required_files
    c["responses"][-1] = RemoteCommandResult(
        0,
        json.dumps(
            {
                "schema_version": "chem.compute.remote-artifact-manifest.v1",
                "artifacts": [
                    {
                        "filename": name,
                        "sha256": hashlib.sha256((workdir / name).read_bytes()).hexdigest(),
                        "byte_size": (workdir / name).stat().st_size,
                    }
                    for name in names
                ],
            }
        ),
    )
    first = _invoke(c)
    assert first["result_status"] == "ok", first
    recovered = _invoke(c)
    assert recovered["result_status"] == "ok", recovered
    bundle = recovered["result"]["collection_result"]["artifact_bundle"]
    assert bundle == first["result"]["collection_result"]["artifact_bundle"]
    expected_roles = base["entry"].collection_package.artifact_role_plan
    for item in bundle["artifacts"]:
        name = item["uri"].rsplit("/", 1)[-1]
        assert item["role"] == expected_roles[name]
        assert item["sha256"] == hashlib.sha256((workdir / name).read_bytes()).hexdigest()
        assert item["byte_size"] == (workdir / name).stat().st_size
        assert item["artifact_id"] in recovered["result"]["task_record"]["produced_evidence_refs"]
    assert not c["executors"][-1].calls


@pytest.mark.parametrize("preparation_case", ["assist", "reproducible"], indirect=True)
def test_recovered_manifest_feeds_existing_local_energy_binding(reconciliation_case):
    from _mcp_test_helpers import call_mcp_tool, initialize_mcp, start_mcp_server
    from test_collected_input_binding_mcp import HELPERS, synthetic_output_bytes
    from test_ml_state_collection_mcp import _review
    from test_vasp_electrochemistry_mcp import _call as energy_call

    from chem_compute_vasp import modeling

    c = reconciliation_case
    base = c["base"]
    config = base["config"]
    project = Path(config.project_root)
    workdir = Path(config.publication_binding_path).parent
    payload = base["spec"].task_payload
    prepared = payload["prepared_input"]["render_receipt"]["request"]
    synthetic = HELPERS["HELPERS"]["_request"](project, state=payload["state_ref"])
    for name, content in synthetic_output_bytes(
        synthetic, len(prepared["coordinate_set"]["atom_labels"])
    ).items():
        (workdir / name).write_bytes(content)
    (workdir / "CONTCAR").write_bytes((workdir / "POSCAR").read_bytes())
    names = base["entry"].collection_package.expected_required_files
    c["responses"][-1] = RemoteCommandResult(
        0,
        json.dumps(
            {
                "schema_version": "chem.compute.remote-artifact-manifest.v1",
                "artifacts": [
                    {
                        "filename": name,
                        "sha256": hashlib.sha256((workdir / name).read_bytes()).hexdigest(),
                        "byte_size": (workdir / name).stat().st_size,
                    }
                    for name in names
                ],
            }
        ),
    )
    first = _invoke(c)
    assert first["result_status"] == "ok", first
    recovered = _invoke(c)
    assert recovered["result_status"] == "ok", recovered
    bundle = recovered["result"]["collection_result"]["artifact_bundle"]
    ids = {item["uri"].rsplit("/", 1)[-1]: item["artifact_id"] for item in bundle["artifacts"]}
    collection = _call(
        project,
        "ml_train_prepare_published_state_collection",
        {
            "project_root": str(project),
            "publication_binding_path": config.publication_binding_path,
            "publication_binding_sha256": config.publication_binding_sha256,
            "source": {
                "task_id": base["spec"].task_id,
                "run_id": bundle["run_id"],
                "state_ref": payload["state_ref"],
                "output_directory": str(workdir),
                "artifact_bundle": bundle,
                "file_artifact_ids": {
                    name: ids[name] for name in ("OUTCAR", "vasprun.xml", "CONTCAR", "POSCAR")
                },
                "collection_evidence_ref": "synthetic.collection."
                + recovered["result"]["collection_result_sha256"],
                "execution_evidence_ref": "synthetic.execution",
                "expected_atom_count": len(prepared["coordinate_set"]["atom_labels"]),
                "energy_kind": "free_energy",
                "structure_identity_ref": payload["structure_identity_ref"],
                "method_profile_ref": prepared["method_profile"]["profile_id"],
                "reference_state_refs": ["reference.synthetic.v1"],
            },
            "input_file_artifact_ids": {
                name: ids[name] for name in ("POSCAR", "INCAR", "KPOINTS", "POTCAR")
            },
        },
        base["base"]["mode"],
    )
    assert collection["result_status"] == "ok", json.dumps(collection)
    source = collection["result"]["source"]
    energy = modeling.bind_vasp_collected_energy_state(_review(source))
    assert energy.request.artifact_bundle.model_dump(mode="json") == bundle
    assert energy.state.structure_identity_ref == payload["structure_identity_ref"]
    assert not c["executors"][-1].calls
    bound = energy_call(
        project,
        "bind_state",
        {"request": energy.request.model_dump(mode="json")},
        base["base"]["mode"],
    )
    assert bound["result_status"] == "ok", bound
    receipt = bound["result"]["receipt"]
    assert receipt == energy.model_dump(mode="json")
    process = start_mcp_server(
        "compute",
        env_overrides={
            "CHEM_COMPUTE_PROJECT_ROOT": str(project),
            "CHEM_COMPUTE_EXECUTION_MODE": base["base"]["mode"],
            "CHEM_COMPUTE_AUTHORITY_DB": "",
            "CHEM_COMPUTE_EVIDENCE_ROOT": "",
            "PYTHONDONTWRITEBYTECODE": "1",
            "TMPDIR": str(project),
        },
    )
    try:
        initialize_mcp(process)
        restored = call_mcp_tool(
            process,
            "chem_compute_call_tool",
            {
                "server": "vasp",
                "tool": "vasp_electrochemistry_restore_state",
                "execution_mode": base["base"]["mode"],
                "arguments": {"project_root": str(project), "receipt": receipt},
            },
            2,
        )
        assert restored["result_status"] == "ok", restored
        assert restored["result"]["receipt"] == receipt
        assert restored["result"]["receipt"]["request"]["artifact_bundle"] == bundle
    finally:
        process.terminate()
        process.wait(timeout=15)
