from __future__ import annotations

import hashlib

import pytest
from chem_compute_core.log_stream import scan_text_log


def test_stream_complete_byte_identity_and_bounded_blocks(tmp_path):
    path = tmp_path / "log"
    content = ("日志\n" * 2000).encode()
    path.write_bytes(content)
    blocks = []
    receipt = scan_text_log(path, blocks.append, buffer_bytes=128)
    assert "".join(blocks).encode() == content
    assert max(len(block.encode()) for block in blocks) < 140
    assert receipt["consumed_bytes"] == len(content)
    assert receipt["source_sha256"] == hashlib.sha256(content).hexdigest()
    assert not receipt["truncated"]


def test_stream_detects_source_changed_during_read(tmp_path):
    path = tmp_path / "log"
    path.write_text("original\n")
    receipt = scan_text_log(path, lambda _: path.write_text("changed\n"), buffer_bytes=128)
    assert receipt["truncated"]
    assert not receipt["source_unchanged"]


def test_giant_line_refuses_boundedly(tmp_path):
    path = tmp_path / "log"
    path.write_bytes(b"x" * 70000)
    with pytest.raises(ValueError, match="log_line_exceeds_buffer_limit"):
        scan_text_log(path, lambda _: None, buffer_bytes=128)
