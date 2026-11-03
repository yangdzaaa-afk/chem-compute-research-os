"""Relaxation completion uses ordered evidence from one stable output suffix."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools" / "mcp"))
from servers import vasp

HEADER = " vasp.6.4.0 20Jan24 (build Jan 20 2024 12:00:00) complex\n"
ITERATION = "-------------------------------- Iteration      1(   1) --------------------\n"
ACCURACY = " reached required accuracy - stopping structural energy minimisation\n"
FOOTER = " General timing and accounting informations for this job:\n"
COMPLETE = HEADER + ITERATION + ACCURACY + FOOTER


def _run_dir(tmp_path, text):
    workdir = tmp_path / "relax"
    workdir.mkdir()
    (workdir / "INCAR").write_text("NSW=40\nIBRION=2\nEDIFFG=-0.02\n")
    (workdir / "OUTCAR").write_text(text)
    (workdir / "OSZICAR").write_text(" 1 F= -1.0 E0= -1.0 d E =-.1\n")
    (workdir / "CONTCAR").write_text("nonempty restart artifact\n")
    return workdir


def _remote_row(workdir):
    script = vasp.build_remote_campaign_summary_script([str(workdir)])
    result = subprocess.run(
        ["bash", "-c", script], check=True, capture_output=True, text=True, timeout=30
    )
    rows = [json.loads(line) for line in result.stdout.splitlines()]
    assert len(rows) == 1
    return rows[0]


@pytest.fixture(params=["local", "remote-script"])
def classify(request, tmp_path):
    def run(text):
        workdir = _run_dir(tmp_path, text)
        if request.param == "local":
            return vasp.classify_vasp_task_dir(workdir, {})
        return vasp.classify_remote_campaign_summary(_remote_row(workdir), {})

    return run


@pytest.mark.parametrize(
    "text",
    [
        COMPLETE,
        HEADER
        + ITERATION
        + " Iteration 1( 2)\n Iteration 2( 1)\n Iteration 3( 1)\n"
        + ACCURACY
        + FOOTER,
        COMPLETE.replace(FOOTER, " Voluntary context switches: 12\n"),
    ],
    ids=["normal", "multiple-normal-ionic-steps", "alternate-footer"],
)
def test_current_ionic_accuracy_followed_by_footer_is_finished(classify, text):
    assert classify(text)["state"] == "finished"


@pytest.mark.parametrize(
    "text",
    [
        HEADER + ITERATION + FOOTER + ACCURACY,
        HEADER + ITERATION + ACCURACY + " Iteration 2( 1)\n" + FOOTER,
        COMPLETE + " Iteration 2( 1)\n",
        COMPLETE + HEADER,
        COMPLETE + COMPLETE,
        COMPLETE + " The electronic self-consistency was not achieved in the given\n"
        " number of steps (NELM).\n",
        COMPLETE + " ERROR EDDDAV\n",
        COMPLETE + " ZBRENT: fatal error\n",
        HEADER + ITERATION + FOOTER,
        HEADER + ITERATION + ACCURACY,
        HEADER + ACCURACY + ITERATION + FOOTER,
        HEADER + ITERATION + FOOTER + " Iteration 2( 1)\n" + ACCURACY,
        COMPLETE + HEADER + ITERATION + ACCURACY + FOOTER,
    ],
    ids=[
        "footer-before-accuracy",
        "old-accuracy-before-new-iteration",
        "new-iteration-after-finished",
        "new-header-after-finished",
        "two-complete-runs",
        "multiline-nelm",
        "edddav",
        "zbrent",
        "no-accuracy",
        "no-footer",
        "accuracy-before-new-iteration",
        "old-footer-before-new-iteration",
        "two-headers-with-new-success",
    ],
)
def test_stale_unordered_or_failed_ionic_evidence_cannot_finish(classify, text):
    assert classify(text)["state"] != "finished"


def test_large_output_accepts_complete_ionic_evidence_in_contiguous_tail(classify):
    text = HEADER + " real-style diagnostic padding\n" * 12_000
    text += ITERATION + ACCURACY + FOOTER
    assert len(text.encode()) > 262_144

    assert classify(text)["state"] == "finished"


def test_large_output_cannot_join_head_accuracy_to_tail_footer(classify):
    text = HEADER + ITERATION + ACCURACY + " real-style diagnostic padding\n" * 12_000
    text += FOOTER
    assert len(text.encode()) > 262_144

    assert classify(text)["state"] != "finished"


def test_summary_only_remote_row_cannot_certify_ionic_completion():
    row = {
        "workdir": "/campaign/relax",
        "files": {"OUTCAR": {"exists": True, "size": 100}},
        "outcar_summary": {
            "completed": True,
            "reached_required_accuracy": True,
            "nelm_reached": False,
            "error_markers": [],
        },
        "stderr_summary": {"markers": []},
        "metrics": {"ionic_steps": 1},
    }

    assert vasp.classify_remote_campaign_summary(row, {})["state"] != "finished"


def test_local_output_changed_during_read_cannot_certify_completion(tmp_path, monkeypatch):
    workdir = _run_dir(tmp_path, COMPLETE)
    target = workdir / "OUTCAR"
    original_open = Path.open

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

        def __iter__(self):
            return iter(self.handle)

        def read(self, *args, **kwargs):
            value = self.handle.read(*args, **kwargs)
            with original_open(target, "ab") as writer:
                writer.write(b"\n")
            return value

    def open_with_change(path, mode="r", *args, **kwargs):
        handle = original_open(path, mode, *args, **kwargs)
        return ChangingReader(handle) if path == target and "r" in mode else handle

    monkeypatch.setattr(Path, "open", open_with_change)

    assert vasp.classify_vasp_task_dir(workdir, {})["state"] != "finished"
