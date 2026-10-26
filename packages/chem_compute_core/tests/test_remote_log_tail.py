import importlib
import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(
    os.name == "nt",
    reason="Remote Linux descriptor protocol; local executable smoke requires POSIX",
)


def module():
    root = Path(__file__).resolve().parents[3] / "tools" / "mcp"
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    return importlib.import_module("remote_log_tail")


def capture(root, names, transform=None):
    reader = module()
    root = root.resolve()
    command = shlex.split(
        reader.build_remote_log_tail_command(
            workdir=str(root), names=names, remote_root=str(root.parent)
        )
    )
    command[0] = sys.executable
    if transform:
        command[2] = transform(command[2])
    result = subprocess.run(command, capture_output=True, text=True, timeout=5, check=True)
    return reader.decode_remote_log_tails(result.stdout, names=names)


def test_tail_has_bounded_bytes_and_hash_and_preserves_empty_log(tmp_path):
    (tmp_path / "run.log").write_bytes(b"A" * 70000 + b"Segmentation fault\n")
    (tmp_path / "run.err").write_bytes(b"")
    rows = capture(tmp_path, ["run.log", "run.err", "missing.log"])
    assert len(rows[0]["text"].encode()) == module().LOG_TAIL_MAX_BYTES
    assert rows[0]["truncated"] is True
    assert rows[0]["offset_bytes"] + rows[0]["captured_bytes"] == rows[0]["size_bytes"]
    assert rows[1]["status"] == "observed" and rows[1]["text"] == ""
    assert rows[2]["status"] == "missing"


def test_long_valid_engine_prefix_is_supported(tmp_path):
    name = "a" * 120 + ".slurm.err"
    (tmp_path / name).write_text("Segmentation fault")
    assert capture(tmp_path, [name])[0]["status"] == "observed"


@pytest.mark.skipif(os.name == "nt", reason="Linux remote protocol uses descriptor flags")
def test_symlink_directory_and_fifo_rejected_without_blocking(tmp_path):
    (tmp_path / "target").write_text("secret")
    (tmp_path / "link.log").symlink_to(tmp_path / "target")
    (tmp_path / "directory.log").mkdir()
    os.mkfifo(tmp_path / "pipe.log")
    rows = capture(tmp_path, ["link.log", "directory.log", "pipe.log"])
    assert [row["status"] for row in rows] == ["unsafe"] * 3
    assert "secret" not in str(rows)
    (tmp_path / "alias").symlink_to(tmp_path, target_is_directory=True)
    reader = module()
    command = shlex.split(
        reader.build_remote_log_tail_command(
            workdir=str(tmp_path.resolve() / "alias"),
            names=["target"],
            remote_root=str(tmp_path.resolve()),
        )
    )
    command[0] = sys.executable
    result = subprocess.run(command, capture_output=True, text=True, timeout=5, check=True)
    assert (
        reader.decode_remote_log_tails(result.stdout, names=["target"])[0]["status"]
        == "unavailable"
    )


def test_file_changed_during_read_is_not_trusted(tmp_path):
    (tmp_path / "run.log").write_text("initial")

    def change(source):
        anchor = "                after = os.fstat(fd)"
        assert source.count(anchor) == 1
        return source.replace(
            anchor,
            '                with open(os.path.join(workdir, name), "a") as out: out.write("changed")\n'
            + anchor,
        )

    rows = capture(tmp_path, ["run.log"], change)
    assert rows == [{"name": "run.log", "status": "changed"}]


@pytest.mark.parametrize("names", [["../secret"], ["run.log;id"], ["run.log"] * 2, ["x"] * 4])
def test_invalid_names_blocked_before_remote_command(tmp_path, names):
    with pytest.raises(ValueError):
        module().build_remote_log_tail_command(
            workdir=str(tmp_path), names=names, remote_root=str(tmp_path.parent)
        )


def test_path_escape_and_control_characters_blocked(tmp_path):
    for workdir in [str(tmp_path / ".." / "outside"), str(tmp_path) + "\n", "/outside"]:
        with pytest.raises(ValueError):
            module().build_remote_log_tail_command(
                workdir=workdir, names=["run.log"], remote_root=str(tmp_path)
            )


def test_corrupt_frame_is_not_domain_input(tmp_path):
    (tmp_path / "run.log").write_text("test")
    reader = module()
    command = shlex.split(
        reader.build_remote_log_tail_command(
            workdir=str(tmp_path.resolve()),
            names=["run.log"],
            remote_root=str(tmp_path.resolve().parent),
        )
    )
    command[0] = sys.executable
    raw = json.loads(subprocess.run(command, capture_output=True, text=True, check=True).stdout)
    for key, value in [
        ("tail_sha256", "0" * 64),
        ("size_bytes", True),
        ("offset_bytes", 999),
        ("content_base64", "bad"),
    ]:
        changed = json.loads(json.dumps(raw))
        changed["files"][0][key] = value
        with pytest.raises(ValueError, match="log_tail_response_invalid"):
            reader.decode_remote_log_tails(json.dumps(changed), names=["run.log"])
    with pytest.raises(ValueError):
        reader.decode_remote_log_tails(json.dumps(raw), names=["other.log"])
