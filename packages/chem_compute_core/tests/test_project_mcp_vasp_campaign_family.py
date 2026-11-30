"""Local and remote campaign families use the same input evidence precedence."""

import ast
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools" / "mcp"))
from servers import vasp

COMPLETE_STATIC = (
    " vasp.6.4.0 20Jan24 (build Jan 20 2024 12:00:00) complex\n"
    " Iteration      1(   1)\n"
    " aborting loop because EDIFF is reached\n"
    " free  energy   TOTEN  =       -2.50000000 eV\n"
    " General timing and accounting informations for this job:\n"
)


def _write_task(tmp_path, *, name="00_benzaldehyde_gas", incar="NSW=0\n", metadata=None):
    workdir = tmp_path / name
    workdir.mkdir()
    if incar is not None:
        (workdir / "INCAR").write_text(incar)
    for filename, content in (metadata or {}).items():
        (workdir / filename).write_text(content)
    (workdir / "OUTCAR").write_text(COMPLETE_STATIC)
    (workdir / "OSZICAR").write_text(" 1 F= -2.5 E0= -2.5 d E =-.1\n")
    (workdir / "CONTCAR").write_text("nonempty restart artifact\n")
    return workdir


def _remote_rows(workdirs):
    script = vasp.build_remote_campaign_summary_script([str(path) for path in workdirs])
    result = subprocess.run(
        ["bash", "-c", script],
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    )
    return result.stdout, [json.loads(line) for line in result.stdout.splitlines()]


def _remote_script_python():
    script = vasp.build_remote_campaign_summary_script(["/validation/static"])
    python = script.split("python3 - <<'PY'\n", 1)[1]
    return python.rsplit("\nPY", 1)[0]


def test_remote_summary_python_accepts_python36_syntax():
    ast.parse(_remote_script_python(), feature_version=(3, 6))


def test_remote_summary_does_not_require_future_annotations():
    tree = ast.parse(_remote_script_python())

    assert not any(
        isinstance(node, ast.ImportFrom)
        and node.module == "__future__"
        and any(alias.name == "annotations" for alias in node.names)
        for node in ast.walk(tree)
    )


def test_remote_summary_functions_do_not_evaluate_modern_type_annotations():
    tree = ast.parse(_remote_script_python())

    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        assert node.returns is None, node.name
        args = node.args
        parameters = [*args.posonlyargs, *args.args, *args.kwonlyargs]
        parameters.extend(arg for arg in (args.vararg, args.kwarg) if arg is not None)
        assert all(arg.annotation is None for arg in parameters), node.name


@pytest.fixture(params=["local", "remote-script"])
def classify(request, tmp_path):
    def run(**inputs):
        workdir = _write_task(tmp_path, **inputs)
        if request.param == "local":
            return vasp.classify_vasp_task_dir(workdir, {})
        _, rows = _remote_rows([workdir])
        assert len(rows) == 1
        return vasp.classify_remote_campaign_summary(rows[0], {})

    return run


@pytest.mark.parametrize("zero", ["0", "+0", "-0", "000", "+000", "-000"])
def test_generic_directory_uses_complete_integer_zero_nsw_for_static(classify, zero):
    task = classify(incar=f"NSW={zero}\n")

    assert task["task_family"] == "static"
    assert task["state"] == "finished"


@pytest.mark.parametrize(
    "value", ["0.0", "0.5", "-0.5", "1e-999", "Infinity", "1e999", "NaN", "40", "bad", "0junk", ""]
)
def test_noninteger_or_nonzero_nsw_does_not_invent_static_or_crash(classify, value):
    task = classify(incar=f"NSW={value}\n")

    assert task["task_family"] == "generic"
    assert task["state"] != "finished"


@pytest.mark.parametrize(
    ("incar", "expected"),
    [
        (None, "generic"),
        ("# NSW=0\n! NSW=0\n", "generic"),
        ("nsw = +000 ! integer zero\n", "static"),
        ("NSW= -0 # integer zero\n", "static"),
        ("NSW=40\nNSW=0\n", "static"),
        ("NSW=0\nNSW=40\n", "generic"),
        ("NSW=0\nNSW=bad\n", "generic"),
        ("NSW=0; IBRION=-1\n", "generic"),
        ("NSWW=0\n", "generic"),
    ],
)
def test_nsw_comments_duplicate_assignments_and_missing_input_keep_local_semantics(
    classify, incar, expected
):
    task = classify(incar=incar)

    assert task["task_family"] == expected
    assert (task["state"] == "finished") is (expected == "static")


@pytest.mark.parametrize(
    ("name", "incar", "metadata", "expected"),
    [
        ("generic", "NSW=40\n", {"metadata.json": '{"task_family":"static"}'}, "static"),
        ("generic", "NSW=40\n", {"metadata.json": '{"stage":"static"}'}, "static"),
        (
            "generic",
            "NSW=0\n",
            {"metadata.json": '{"task_family":"relax","stage":"static"}'},
            "relax",
        ),
        ("relax", "NSW=0\n", {}, "relax"),
        ("static", "NSW=40\n", {}, "static"),
        ("static", "NSW=0\n", {"metadata.json": '{"task_family":"generic"}'}, "generic"),
        (
            "generic",
            "NSW=40\n",
            {
                "metadata.json": '{"task_family":"static"}',
                "run_metadata.json": '{"task_family":"relax"}',
            },
            "static",
        ),
        (
            "generic",
            "NSW=40\n",
            {"metadata.json": "{}", "run_metadata.json": '{"task_family":"static"}'},
            "generic",
        ),
        (
            "generic",
            "NSW=0\n",
            {"metadata.json": "{broken", "run_metadata.json": '{"task_family":"relax"}'},
            "static",
        ),
        (
            "generic",
            "NSW=40\n",
            {"metadata.json": "[]", "run_metadata.json": '{"task_family":"static"}'},
            "generic",
        ),
        ("generic", "NSW=40\n", {"run_metadata.json": '{"stage":"static"}'}, "static"),
        ("generic", "NSW=0\n", {"metadata.json": '{"task_family":"dos"}'}, "dos_band"),
    ],
)
def test_metadata_then_directory_then_nsw_precedence_is_shared(
    classify, name, incar, metadata, expected
):
    task = classify(name=name, incar=incar, metadata=metadata)

    assert task["task_family"] == expected
    assert (task["state"] == "finished") is (expected == "static")


@pytest.mark.parametrize(
    ("family", "expected"), [(" ", "generic"), (False, "static"), (0, "static"), ([], "static")]
)
def test_metadata_fallback_preserves_raw_value_truthiness(classify, family, expected):
    task = classify(
        incar="NSW=40\n",
        metadata={"metadata.json": json.dumps({"task_family": family, "stage": "static"})},
    )

    assert task["task_family"] == expected
    assert (task["state"] == "finished") is (expected == "static")


@pytest.mark.parametrize("entry", ["local", "remote-script"])
@pytest.mark.parametrize("filename", ["INCAR", "metadata.json", "run_metadata.json"])
def test_oversized_family_input_blocks_instead_of_borrowing_lower_priority(
    entry, filename, tmp_path
):
    workdir = _write_task(tmp_path, name="static")
    text = "NSW=0\n#" + "x" * (256 * 1024)
    if filename != "INCAR":
        text = json.dumps({"task_family": "relax", "notes": "x" * 70_000})
    (workdir / filename).write_text(text)
    if entry == "local":
        task = vasp.classify_vasp_task_dir(workdir, {})
    else:
        _, rows = _remote_rows([workdir])
        assert len(rows) == 1
        task = vasp.classify_remote_campaign_summary(rows[0], {})

    assert task["state"] == "blocked"


@pytest.mark.parametrize("entry", ["local", "remote-script"])
@pytest.mark.parametrize("filename", ["INCAR", "metadata.json", "run_metadata.json"])
def test_unreadable_existing_family_input_blocks_instead_of_falling_back(entry, filename, tmp_path):
    workdir = _write_task(tmp_path, name="static")
    path = workdir / filename
    if path.exists():
        path.unlink()
    path.mkdir()  # An existing input path which cannot be read as a file.
    if entry == "local":
        task = vasp.classify_vasp_task_dir(workdir, {})
    else:
        _, rows = _remote_rows([workdir])
        assert len(rows) == 1
        task = vasp.classify_remote_campaign_summary(rows[0], {})

    assert task["state"] == "blocked"


@pytest.mark.parametrize("filename", ["INCAR", "metadata.json"])
def test_local_family_input_changed_during_read_blocks(tmp_path, monkeypatch, filename):
    workdir = _write_task(
        tmp_path, name="static", metadata={"metadata.json": '{"task_family":"static"}'}
    )
    target = workdir / filename
    original_open = Path.open
    original_fdopen = os.fdopen
    target_stat = target.stat()

    class ChangingReader:
        def __init__(self, handle):
            self.handle = handle

        def __enter__(self):
            self.handle.__enter__()
            return self

        def __exit__(self, *args):
            return self.handle.__exit__(*args)

        def __getattr__(self, name):
            return getattr(self.handle, name)

        def read(self, *args, **kwargs):
            value = self.handle.read(*args, **kwargs)
            with original_open(target, "ab") as writer:
                writer.write(b"\n")
            return value

    def open_with_change(fd, *args, **kwargs):
        info = os.fstat(fd)
        handle = original_fdopen(fd, *args, **kwargs)
        same_file = (info.st_dev, info.st_ino) == (target_stat.st_dev, target_stat.st_ino)
        return ChangingReader(handle) if same_file else handle

    monkeypatch.setattr(os, "fdopen", open_with_change)
    assert vasp.classify_vasp_task_dir(workdir, {})["state"] == "blocked"


@pytest.mark.parametrize("entry", ["local", "remote-script"])
def test_complete_incar_at_exact_256kib_boundary_is_usable(entry, tmp_path):
    suffix = "\nNSW=0\n"
    incar = "#" + "x" * (256 * 1024 - len(suffix) - 1) + suffix
    assert len(incar.encode()) == 256 * 1024
    workdir = _write_task(tmp_path, incar=incar)
    if entry == "local":
        task = vasp.classify_vasp_task_dir(workdir, {})
    else:
        _, rows = _remote_rows([workdir])
        assert len(rows) == 1
        task = vasp.classify_remote_campaign_summary(rows[0], {})

    assert task["task_family"] == "static"
    assert task["state"] == "finished"


@pytest.mark.parametrize("source", ["metadata", "incar"])
def test_eight_large_family_inputs_compress_without_losing_precedence_or_rows(source, tmp_path):
    workdirs = []
    for index in range(8):
        inputs = {"incar": "# unrelated settings\n" * 2_500 + "NSW=0\n"}
        if source == "metadata":
            inputs = {
                "incar": "NSW=40\n",
                "metadata": {
                    "metadata.json": json.dumps(
                        {"task_family": "static", "unrelated": "large-sentinel-" + "水" * 10_000},
                        ensure_ascii=False,
                    )
                },
            }
        workdirs.append(_write_task(tmp_path, name=f"generic-{index}", **inputs))
    stdout, rows = _remote_rows(workdirs)

    assert len(stdout.encode("utf-8")) <= 19_000
    assert "large-sentinel-" not in stdout
    assert len(rows) == len(workdirs) == 8
    for row in rows:
        task = vasp.classify_remote_campaign_summary(row, {})
        assert task["task_family"] == "static"
        assert task["state"] == "finished"


@pytest.mark.parametrize("source", ["metadata", "incar"])
def test_oversized_projection_preserves_missing_row_source_and_blocks(
    source, tmp_path, monkeypatch
):
    workdirs = []
    for index in range(8):
        parent = tmp_path / f"case-{index}"
        parent.mkdir()
        inputs = {"incar": "NSW=0 #" + "x" * 5_000 + "\n"}
        if source == "metadata":
            inputs = {
                "incar": "NSW=0\n",
                "metadata": {"metadata.json": json.dumps({"task_family": "x" * 5_000})},
            }
        workdir = _write_task(parent, name="static", **inputs)
        for name in ("INCAR", "metadata.json"):
            path = workdir / name
            if path.exists():
                assert path.stat().st_size < 65_536
        workdirs.append(workdir)
    stdout, rows = _remote_rows(workdirs)

    assert len(stdout.encode("utf-8")) <= 19_000
    assert rows == []
    monkeypatch.setattr(
        'servers.vasp_campaign_snapshot.run_remote_process',
        lambda **kwargs: {"status": "completed", "stdout": stdout},
    )
    tasks = vasp.fetch_remote_campaign_task_summary_batch(
        "test-transport", [str(path) for path in workdirs], 30, {}
    )

    assert len(tasks) == 8
    assert {task["source_workdir"] for task in tasks} == {str(path) for path in workdirs}
    for task in tasks:
        assert task["state"] == "blocked"
        assert task["remote_error"] == "remote_summary_missing_row"
