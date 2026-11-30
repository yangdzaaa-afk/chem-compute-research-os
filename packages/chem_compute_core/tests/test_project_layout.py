from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from _mcp_router_helpers import load_mcp_module
from test_project_task_continuation import task_tool

pytest_plugins = ["test_daily_project_flow"]


def clean_arguments(arguments, **extra):
    return {k: v for k, v in {**arguments, **extra}.items()
            if k not in {"workdir", "remote_workdir", "local_bundle_dir"}}


def test_fixed_layout_and_native_remote_paths(project):
    server, arguments, _ = project
    from project_layout import LOCAL_DIRECTORIES, bind_project_paths

    args = clean_arguments(arguments, display_name="Cu111_纯Cu_四层_结构优化",
                           remote_name="Cu111_clean_4L_relax")
    bound = bind_project_paths(args, action="prepare")
    root = Path(args["project_root"])
    assert {p.name for p in root.iterdir() if p.is_dir()} == set(LOCAL_DIRECTORIES)
    assert Path(bound["workdir"]).relative_to(root).as_posix() == "03_计算/Cu111_纯Cu_四层_结构优化_01"
    assert bound["remote_workdir"] == "/scratch/project/calculations/Cu111_clean_4L_relax_01"
    assert bind_project_paths(args, action="prepare") == bound
    planned = server.remote_task_path_plan({"engine": "gaussian", "remote_root": "/scratch/project",
        "logical_task_id": "h2_opt_freq", "stage_id": "opt_freq", "run_id": "run_003"})
    assert planned["plan"]["workdir"] == "/scratch/project/calculations/h2_opt_freq_03"
    assert set(planned["plan"]["directories"]) == {"calculations", "analyses", "exports"}
    assert not list(root.rglob("layout_policy.json"))


def test_explicit_remote_directory_cannot_be_bound_to_two_tasks(project):
    _, arguments, _ = project
    from project_layout import allocate_run

    shared = arguments["remote_root"] + "/calculations/explicit_collision_01"
    first = allocate_run({
        **clean_arguments(arguments),
        "task_id": "remote-owner-a",
        "display_name": "Cu111_结构优化",
        "remote_workdir": shared,
    })
    assert first["remote_workdir"] == shared
    with pytest.raises(ValueError, match="remote_path_owned_by_another_task"):
        allocate_run({
            **clean_arguments(arguments),
            "task_id": "remote-owner-b",
            "display_name": "Zn000_结构优化",
            "remote_workdir": shared,
        })


def test_remote_analysis_directories_remain_unique_across_distinct_inputs(project):
    _, arguments, _ = project
    from project_layout import analysis_directory
    from project_tasks import save_task_event

    paths = []
    for task_id, display_name in (
        ("analysis-source-a", "Cu111_对照分析"),
        ("analysis-source-b", "Zn000_对照分析"),
    ):
        values = {
            **clean_arguments(arguments),
            "task_id": task_id,
            "display_name": display_name,
            "remote_name": "shared_source_01",
            "remote_workdir": arguments["remote_root"] + "/calculations/shared_source_01",
            "analysis_kind": "energy",
        }
        save_task_event(values, action="prepare", result={"status": "prepared"})
        paths.append(analysis_directory(values, remote=True))

    assert paths[0] != paths[1]


@pytest.mark.parametrize("record,reason", [
    ({"job_ids": ["123"]}, "Correct input"),
    ({"submission_uncertain": True}, "Correct input"),
    ({"task_id": "prepared"}, None),
])
def test_run_revision_keeps_submitted_uncertain_and_unexplained_paths_bound(project, record, reason):
    _, arguments, _ = project
    from project_layout import allocate_run, bind_project_paths

    args = clean_arguments(arguments, remote_workdir="/scratch/project/calculations/original_01")
    original = bind_project_paths(args, action="prepare")
    with pytest.raises(ValueError, match="layout_remote_name_already_bound"):
        bind_project_paths(
            {**original, "remote_workdir": "/scratch/project/calculations/revision_01",
             "input_revision_reason": reason}, action="prepare", record=record,
        )
    assert allocate_run(args)["remote_workdir"] == original["remote_workdir"]


def test_historical_remote_directory_below_explicit_root_is_compatible_but_escape_is_blocked(project):
    _, arguments, _ = project
    from project_layout import bind_project_paths

    historical = arguments["remote_root"] + "/site/Cu/continuation-2026-11-30"
    bound = bind_project_paths(
        {
            **clean_arguments(arguments),
            "task_id": "historical-layout-task",
            "display_name": "Cu111_历史续算",
            "remote_workdir": historical,
        },
        action="prepare",
    )
    assert bound["remote_workdir"] == historical
    with pytest.raises(ValueError, match="remote_path_outside_configured_root"):
        bind_project_paths(
            {
                **clean_arguments(arguments),
                "task_id": "historical-layout-escape",
                "display_name": "Cu111_越界续算",
                "remote_workdir": "/scratch/other-project/site/Cu/run",
            },
            action="prepare",
        )
def test_parallel_allocations_and_retries_survive_restart(project):
    _, arguments, _ = project
    from project_layout import allocate_run, ensure_project

    ensure_project(arguments["project_root"])
    args = clean_arguments(arguments, display_name="Sn100_洁净表面_结构优化", remote_name="Sn100_clean_relax")

    def allocate(index):
        return allocate_run({**args, "task_id": f"internal_{index}"})

    with ThreadPoolExecutor(max_workers=6) as pool:
        bound = list(pool.map(allocate, range(12)))
    assert len({item["local"] for item in bound}) == 12
    assert len({item["remote_name"] for item in bound}) == 12
    assert {item["sequence"] for item in bound} == set(range(1, 13))
    assert [allocate(index) for index in range(12)] == bound


def test_separate_processes_allocate_once_and_restore_same_binding(project):
    _, arguments, _ = project
    root = Path(__file__).resolve().parents[3]
    args = clean_arguments(arguments, display_name="Cu111_纯Cu_结构优化", remote_name="Cu111_clean_relax")
    code = "\n".join([
        "import json,sys",
        f"sys.path.insert(0,{str(root / 'tools/mcp')!r})",
        "from project_layout import bind_project_paths",
        "print(json.dumps(bind_project_paths(json.loads(sys.argv[1]),action='prepare')))",
    ])

    def run(index):
        result = subprocess.run([sys.executable, "-c", code, json.dumps({**args, "task_id": f"process_{index}"})],
                                text=True, capture_output=True, check=True)
        return json.loads(result.stdout)

    with ThreadPoolExecutor(max_workers=4) as pool:
        bindings = list(pool.map(run, range(4)))
    assert len({item["workdir"] for item in bindings}) == 4
    assert [run(index) for index in range(4)] == bindings


def test_postgresql_path_allocation_retries_share_one_durable_binding(project, monkeypatch):
    dsn = os.environ.get("CHEM_COMPUTE_TEST_DURABLE_STATE_DSN")
    if not dsn:
        pytest.skip("PostgreSQL test DSN not configured")
    _, args, _ = project
    from project_layout import allocate_run

    schema = "test_layout_" + uuid.uuid4().hex[:12]
    monkeypatch.setenv("CHEM_COMPUTE_TASK_AUTHORITY_DSN", dsn)
    monkeypatch.setenv("CHEM_COMPUTE_TASK_AUTHORITY_SCHEMA", schema)
    args = clean_arguments(args, display_name="Sn100_结构优化", remote_name="Sn100_relax")
    try:
        with ThreadPoolExecutor(max_workers=4) as pool:
            repeated = list(pool.map(lambda _: allocate_run(args), range(8)))
        assert all(item == repeated[0] for item in repeated)
        assert allocate_run(args, persist=False) == repeated[0]
    finally:
        import psycopg

        with psycopg.connect(dsn) as connection:
            connection.execute(f"drop schema if exists {schema} cascade")


def test_depth_checks_include_hidden_dependencies_and_neb(project):
    _, args, _ = project
    from project_layout import directory_path, ensure_project

    root = Path(args["project_root"])
    ensure_project(root)
    image = directory_path(root, "03_计算/Cu111_反应路径_01/00")
    image.mkdir(parents=True)
    (image / "POSCAR").write_text("image")
    for value in ("03_计算/Cu111_反应路径_01/00/deeper", ".chem-compute/.cache/task/hidden"):
        with pytest.raises(ValueError, match="layout_directory_depth_exceeded"):
            directory_path(root, value).mkdir(parents=True)
        assert not (root / value).exists()


def test_three_recoveries_are_siblings_and_only_copy_inputs(project):
    server, args, _ = project
    from project_layout import bind_project_paths
    from project_tasks import save_task_event

    args = bind_project_paths(clean_arguments(args, backend="local", display_name="Cu111_纯Cu_四层_结构优化"), action="prepare")
    source = Path(args["workdir"])
    source.mkdir()
    raw = b"NSW=5\n"
    (source / "INCAR").write_bytes(raw)
    (source / "OUTCAR").write_text("historical output")
    save_task_event(args, action="prepare", result={"status": "prepared",
        "input_identity": {"INCAR": {"sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}}})
    recover = task_tool(server, "recover", lambda **_: pytest.fail("local recovery called SSH"))
    for index in range(2, 5):
        request = {"project_root": args["project_root"], "task_id": args["task_id"],
                   "new_task_id": f"recovery_{index}", "execute": True}
        result = recover(request)
        assert result["status"] == "inputs_recovered", result
        destination = Path(result["workdir"])
        assert destination.parent == source.parent
        assert destination.name == f"Cu111_纯Cu_四层_结构优化_{index:02d}"
        assert [p.name for p in destination.iterdir()] == ["INCAR"]
        assert recover(request)["workdir"] == str(destination)
        args = {**args, "task_id": result["task_id"]}
    assert (source / "OUTCAR").read_text() == "historical output"


def test_collect_reuses_hash_equal_files_and_preserves_conflicts(project, monkeypatch):
    _server, args, _ = project
    path = Path(args["project_root"]) / "OUTCAR"
    path.write_bytes(b"finished")
    digest = hashlib.sha256(b"finished").hexdigest()
    monkeypatch.setattr(load_mcp_module('mcp_project_analysis_ports'), "remote_checksum", lambda _: {"status": "completed", "stdout": digest + "  OUTCAR"})
    item = load_mcp_module('mcp_project_analysis_ports')._project_reuse_collected_file(args, path, "/scratch/project/OUTCAR", "OUTCAR")
    assert item["transfer_status"] == "reused"
    monkeypatch.setattr(load_mcp_module('mcp_project_analysis_ports'), "remote_checksum", lambda _: {"status": "completed", "stdout": "a" * 64})
    with pytest.raises(ValueError, match="collection_existing_content_conflict"):
        load_mcp_module('mcp_project_analysis_ports')._project_reuse_collected_file(args, path, "/scratch/project/OUTCAR", "OUTCAR")
    assert path.read_bytes() == b"finished"


def test_migration_resumes_rebinds_tasks_and_preserves_original_history(project, monkeypatch):
    _, args, _ = project
    import project_layout_migration as migration
    from project_layout import ensure_project
    from project_tasks import latest_task, read_task_record, save_task_event

    root = Path(args["project_root"])
    ensure_project(root)
    old = root / "old" / "nested"
    old.mkdir(parents=True)
    (old / "INCAR").write_text("NSW=0\n")
    record = old / "receipt.json"
    raw = json.dumps({"task_id": args["task_id"], "original": str(old)}).encode()
    record.write_bytes(raw)
    args = {**args, "backend": "local", "workdir": str(old), "remote_workdir": None}
    reference = save_task_event(args, action="prepare", result={"status": "prepared",
        "input_identity": {"INCAR": {"sha256": hashlib.sha256(b"NSW=0\n").hexdigest()}}})
    calculation = latest_task(args)["calculation_id"]
    from project_layout import analysis_directory

    analysis = analysis_directory({**args, "log_path": str(record), "analysis_kind": "log"})
    alias = root / "02_模型" / "model"
    alias.mkdir()
    (alias / "input").symlink_to(os.path.relpath(old / "INCAR", alias))
    target = root / "03_计算" / "Cu111_静态计算_01"
    request = {"project_root": str(root), "execute": True, "layout_moves": [{"source": str(old),
        "destination": str(target), "reason": "flatten run"}], "legacy_record_paths": [str(record)]}
    rebind = migration.rebind_records
    monkeypatch.setattr(migration, "rebind_records", lambda *_: (_ for _ in ()).throw(RuntimeError("interrupt")))
    with pytest.raises(RuntimeError, match="interrupt"):
        migration.organize_project(request)
    assert target.is_dir() and not old.exists()
    monkeypatch.setattr(migration, "rebind_records", rebind)
    result = migration.organize_project(request)
    assert result["moves"][0]["state"] == "done"
    assert latest_task(args)["context"]["workdir"] == str(target)
    assert latest_task(args)["calculation_id"] == calculation
    assert analysis_directory({**args, "log_path": str(target / "receipt.json"), "analysis_kind": "log"}) == analysis
    assert read_task_record(reference, args)["context"]["workdir"] == str(old)
    assert (target / "receipt.json").read_bytes() == raw
    from task_record_migration import read_imported_document

    assert read_imported_document(args, str(target / "receipt.json")) == raw
    assert (alias / "input").resolve() == target / "INCAR"
    assert migration.organize_project(request)["moves"] == result["moves"]


def test_recycle_archive_retains_deep_history_and_is_not_discovered(project):
    _server, args, _ = project
    from project_layout import ensure_project
    from project_layout_migration import organize_project

    root = Path(args["project_root"])
    ensure_project(root)
    deep = root / "old_history" / "a" / "b" / "c"
    deep.mkdir(parents=True)
    (deep / "INCAR").write_text("historical")
    request = {"project_root": str(root), "execute": True, "layout_moves": [{
        "source": "old_history", "destination": "回收站/20261126_目录整理/历史嵌套目录.tar.gz",
        "reason": "retired", "archive": True}]}
    result = organize_project(request)
    assert result["status"] == "organized", result
    archive = root / request["layout_moves"][0]["destination"]
    assert archive.is_file()
    assert organize_project(request)["status"] == "organized"
    retired = archive.parent / "input.gjf"
    retired.write_text("retired")
    _, error = load_mcp_module('mcp_project_context')._project_facade_resolve_local_path(str(retired), project_root=root, field="log_path")
    assert error["blockers"] == ["recycled_material_not_an_input"]
    assert archive.is_file()


def test_active_directory_waits_while_observation_remains_available(project):
    _, args, _ = project
    from project_layout_migration import organize_project
    from project_tasks import hydrate_task, save_task_event

    root = Path(args["project_root"])
    old = root / "active"
    old.mkdir()
    (old / "OUTCAR").write_text("growing")
    args = {**args, "workdir": str(old)}
    save_task_event(args, action="submit", result={"status": "submitted", "job_id": "123"})
    request = {"project_root": str(root), "execute": True, "layout_moves": [{"source": "active",
        "destination": "03_计算/Cu111_结构优化_01", "reason": "flatten"}]}
    result = organize_project(request)
    assert result["status"] == "migration_pending"
    assert result["moves"][0]["state"] == "pending_active"
    assert hydrate_task({"project_root": str(root), "task_id": args["task_id"]})[0]["workdir"] == str(old)
    assert (old / "OUTCAR").read_text() == "growing"
    save_task_event(args, action="status", result={"status": "completed", "scheduler_terminal_confirmed": True})
    result = organize_project(request)
    assert result["moves"][0]["state"] == "done"


def test_legacy_active_submit_retry_reuses_job_before_layout_allocation(project, monkeypatch):
    server, args, _ = project
    from project_tasks import save_task_event

    root = Path(args["project_root"])
    legacy = root / ".chem-compute" / "tasks" / "old-run"
    legacy.mkdir(parents=True)
    args = {**args, "workdir": str(legacy), "remote_workdir": "/scratch/project/old/nested/run"}
    save_task_event(args, action="submit", result={"status": "submitted", "job_id": "123"})
    monkeypatch.setattr(load_mcp_module('mcp_project_submission'), "_project_facade_daily_submit", lambda *_a, **_k: pytest.fail("retry submitted twice"))
    result = server.chem_compute_project_submit({"project_root": str(root), "task_id": args["task_id"], "execute": True})
    assert result["status"] == "already_running", result
    assert result["job_ids"] == ["123"]
    assert not (root / "03_计算").exists()


def test_analysis_versions_bind_sources_and_parameters(project):
    _, args, _ = project
    from project_layout import analysis_directory, ensure_project

    ensure_project(args["project_root"])
    first = analysis_directory({**args, "analysis_kind": "dos"})
    assert first.parent.name == "04_分析"
    assert analysis_directory({**args, "analysis_kind": "dos"}) == first
    changed = analysis_directory({**args, "analysis_kind": "dos", "dos_projection": "element_spd"})
    assert changed.parent == first.parent and changed != first
    remote = analysis_directory({**args, "analysis_kind": "dos"}, remote=True)
    assert str(remote).startswith("/scratch/project/analyses/")


def test_organize_is_exposed_by_existing_task_tool(project):
    server, args, _ = project
    listing = task_tool(server, "tasks", lambda **_: pytest.fail("local inventory called SSH"))
    result = listing({"project_root": args["project_root"], "view": "organize"})
    assert result["status"] == "planned"
    assert not list(Path(args["project_root"]).iterdir())


def test_layout_inventory_separates_data_access_from_recorded_exceptions(project, tmp_path):
    from project_layout_migration import inventory

    root = tmp_path / "layout-project"
    root.mkdir()
    (root / "README.md").write_text("required project overview")
    old = root / "历史研究树" / "论文脚本" / "版本01" / "deep"
    old.mkdir(parents=True)
    (old / "analyze.py").write_text("print('kept')")

    pending = inventory(root)
    assert pending["data_access_status"] == "complete"
    assert pending["layout_policy_status"] == "pending"
    assert pending["unassigned"] == ["README.md", "历史研究树"]
    assert pending["deep_directories"]

    retained = inventory(
        root,
        retained_root_files=["README.md"],
        retained_directories=["历史研究树"],
    )
    assert retained["data_access_status"] == "complete"
    assert retained["layout_policy_status"] == "exception_recorded"
    assert retained["retained_exceptions"] == ["README.md", "历史研究树"]
    assert retained["unassigned"] == []
    assert retained["deep_directories"] == []


def test_monitor_rebinding_keeps_snapshot_event_delivery_and_ack_keys(project, monkeypatch):
    _, args, _ = project
    import monitor_storage
    import project_background as background
    from project_layout_migration import organize_project

    root = Path(args["project_root"])
    old = root / "old_run"
    old.mkdir()
    (old / "OUTCAR").write_text("done")
    from servers.authorization import configured_authorization_context

    evidence = Path(configured_authorization_context(args)["evidence_root"])
    directory = evidence / "background-monitors" / "monitor.test"
    directory.mkdir(parents=True)
    monitor_storage.registry(directory, {"monitor_dir": str(directory)})
    monitor_storage.write(directory, "state.json", {"status": "completed", "settings": {"workdirs": [str(old)]}})
    components = {"snapshot-test.json": {"workdir": str(old), "energy": -1.0},
                  "event:1": {"event_id": "same", "handled": True}, "delivery:1": {"processed": True}}
    for key, payload in components.items():
        monitor_storage.write(directory, key, payload)
    prefix = monitor_storage.prefix(directory)
    import project_monitor_control
    import project_monitor_process
    import project_monitor_registration

    for consumer in (background, project_monitor_control, project_monitor_process, project_monitor_registration):
        monkeypatch.setattr(consumer, "_worker_is_alive", lambda _: False)
    result = organize_project({"project_root": str(root), "execute": True, "layout_moves": [{
        "source": "old_run", "destination": "03_计算/Cu111_结构优化_01", "reason": "flatten"}]})
    assert result["status"] == "organized", result
    assert monitor_storage.prefix(directory) == prefix
    for key, payload in components.items():
        assert monitor_storage.read(directory, key) == payload
    assert monitor_storage.read(directory, "state.json")["settings"]["workdirs"] == [str(root / "03_计算/Cu111_结构优化_01")]


def test_remote_vaspkit_results_are_flat_and_retries_preserve_checked_files(project, monkeypatch):
    _, args, _ = project
    import vaspkit_remote as remote

    root = Path(args["project_root"])
    source = root / "calculations" / "Cu111_static_01"
    source.mkdir(parents=True)
    (source / "DOSCAR").write_text("original input")
    destination = root / "analyses" / "Cu111_dos_01"

    def run(folder, *_, **__):
        (folder / "TDOS.dat").write_text("# E DOS\n0 1\n1 2\n")
        return "VASPKIT Version: 1.5.1"

    monkeypatch.setattr(remote, "_run_vaspkit", run)
    config = {"root": str(root), "workdir": str(source), "analysis_dir": str(destination),
              "task": "111", "inputs": ["DOSCAR"], "outputs": ["TDOS.dat"], "timeout": 10}
    first = remote.analyze_on_cluster(config)
    assert first["status"] == "completed", first
    output = destination / "TDOS.dat"
    before = output.stat().st_ino, output.stat().st_mtime_ns
    assert remote.analyze_on_cluster(config)["status"] == "completed"
    assert (output.stat().st_ino, output.stat().st_mtime_ns) == before
    assert first["input_identity"]["DOSCAR"]["sha256"] == hashlib.sha256(b"original input").hexdigest()
    assert list(source.iterdir()) == [source / "DOSCAR"]


def test_vaspkit_project_analysis_binds_sources_outputs_and_matching_directories(project, monkeypatch):
    server, args, _ = project
    from project_tasks import latest_task

    source_hash, result_hash = "a" * 64, "b" * 64
    arguments = {**args, "execute": True, "analysis_kind": "dos", "parser": "vaspkit"}
    calls = []

    def lease(values, **kwargs):
        assert kwargs["operation"] == "analyze"
        assert kwargs["remote_paths"][0] == args["remote_workdir"]
        assert kwargs["remote_paths"][1].startswith(args["remote_root"] + "/analyses/")
        return None

    def delegate(**kwargs):
        assert kwargs["tool"] == "vaspkit_run_task"
        calls.append(kwargs)
        directory = kwargs["arguments"]["analysis_dir"]
        return {"result": {"status": "completed", "exit_code": 0, "version": "1.5.1",
            "files_written": True, "output_dir": directory,
            "input_identity": {"DOSCAR": {"sha256": source_hash, "bytes": 10}},
            "artifacts": [{"name": "TDOS.dat", "path": directory + "/TDOS.dat", "size": 12, "sha256": result_hash}]}}

    def collect(**kwargs):
        assert kwargs["local_dir"].parent.name == "04_分析"
        assert kwargs["remote_workdir"].startswith(args["remote_root"] + "/analyses/")
        assert kwargs["expected_artifacts"] == ["TDOS.dat"]
        return {"status": "ok", "result": {"status": "collected"}}

    monkeypatch.setattr(load_mcp_module('mcp_gaussian_analysis'), "_project_facade_remote_lease_block", lease)
    monkeypatch.setattr(load_mcp_module('mcp_project_analysis'), "_project_facade_remote_lease_block", lease)
    monkeypatch.setattr(load_mcp_module('mcp_vasp_analysis'), "_project_facade_remote_lease_block", lease)
    monkeypatch.setattr(load_mcp_module('mcp_vaspkit_analysis'), "_project_facade_remote_lease_block", lease)
    monkeypatch.setattr(load_mcp_module('mcp_project_adapters'), "lifecycle_delegate_tool", delegate)
    monkeypatch.setattr(load_mcp_module('mcp_project_results'), "lifecycle_delegate_tool", delegate)
    monkeypatch.setattr(load_mcp_module('mcp_vasp_analysis'), "_project_facade_collect_vasp_read_only_outputs", collect)
    monkeypatch.setattr(load_mcp_module('mcp_vaspkit_analysis'), "_project_facade_collect_vasp_read_only_outputs", collect)
    result = server.chem_compute_project_analyze(arguments)
    assert result["status"] == "ok", result
    assert len(calls) == 1
    record = latest_task(arguments)
    assert record["analysis_input_identity"]["DOSCAR"]["sha256"] == source_hash
    assert record["output_identity"]["TDOS.dat"]["sha256"] == result_hash
    assert record["parser_contract"]["task_code"] == "111"
    assert record["analysis_id"].startswith("analysis.")


def test_overview_preserves_human_ledger_and_does_not_claim_latest_is_qualified(project):
    _, args, _ = project
    from project_layout_migration import organize_project

    root = Path(args["project_root"])
    ledger = root / "00_计算任务总台账.md"
    content = "# 人工项目说明\n\n这个结果尚未验收。\n"
    ledger.write_text(content)
    result = organize_project({"project_root": str(root), "execute": True})
    assert result["status"] == "organized", result
    assert (root / "01_资料/方法依据" / ledger.name).read_text() == content
    overview = (root / "00_项目概览.md").read_text()
    assert content in overview
    assert "当前运行" in overview and "最近结束" in overview and "已验收可复用" in overview
    assert "有效结果以任务验收记录为准" in overview
