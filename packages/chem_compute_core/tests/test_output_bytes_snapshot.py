"""Only bounded, identity-matched memory bytes enter a private parser snapshot."""

from hashlib import sha256
from pathlib import Path
from types import MappingProxyType

import pytest
from tools.mcp import output_identity


def _request():
    content = b"\x00\xfforiginal output\n"
    return {
        "contents": {"OUTCAR": content},
        "identity": {"OUTCAR": {"sha256": sha256(content).hexdigest(), "bytes": len(content)}},
        "max_bytes": len(content),
        "max_total_bytes": len(content),
    }


def test_binary_and_empty_bytes_keep_exact_identity_and_cleanup():
    request = _request()
    request["contents"]["vasprun.xml"] = b""
    request["identity"]["vasprun.xml"] = {"sha256": sha256(b"").hexdigest(), "bytes": 0}
    request["identity"]["OUTCAR"]["sha256"] = request["identity"]["OUTCAR"]["sha256"].upper()
    request["contents"] = MappingProxyType(request["contents"])
    request["identity"] = MappingProxyType(request["identity"])

    with output_identity.verified_output_bytes_snapshot(**request) as snapshot:
        assert snapshot.directory == snapshot.directory.resolve(strict=True)
        assert snapshot.origin == "collected_bytes"
        assert {path.name for path in snapshot.directory.iterdir()} == set(request["contents"])
        for name, content in request["contents"].items():
            assert (snapshot.directory / name).read_bytes() == content
            assert snapshot.identity[name] == {
                "sha256": sha256(content).hexdigest(),
                "bytes": len(content),
            }

    assert not snapshot.directory.exists()


def test_zero_byte_artifact_accepts_zero_budgets():
    with output_identity.verified_output_bytes_snapshot(
        {"OUTCAR": b""},
        identity={"OUTCAR": {"sha256": sha256(b"").hexdigest(), "bytes": 0}},
        max_bytes=0,
        max_total_bytes=0,
    ) as snapshot:
        assert (snapshot.directory / "OUTCAR").read_bytes() == b""
    assert not snapshot.directory.exists()


def test_explicit_external_root_overrides_tmpdir_pointing_at_source(monkeypatch, tmp_path):
    external = tmp_path / "external-evidence"
    external.mkdir()
    source = Path(__file__).resolve().parents[3]
    monkeypatch.setenv("TMPDIR", str(source))
    original_temporary = output_identity.TemporaryDirectory

    def scoped_temporary(**kwargs):
        # Fail before touching the source tree if explicit placement regresses.
        assert kwargs.get("dir") == external
        return original_temporary(**kwargs)

    monkeypatch.setattr(output_identity, "TemporaryDirectory", scoped_temporary)
    with output_identity.verified_output_bytes_snapshot(
        **_request(), temporary_root=external
    ) as snapshot:
        assert snapshot.directory.parent == external.resolve(strict=True)
        assert not snapshot.directory.is_relative_to(source)
        assert (snapshot.directory / "OUTCAR").read_bytes() == _request()["contents"]["OUTCAR"]
    assert not snapshot.directory.exists()
    assert list(external.iterdir()) == []


@pytest.mark.parametrize(
    "fault",
    [
        "contents_type",
        "identity_type",
        "empty",
        "identity_missing",
        "identity_extra",
        "identity_item_type",
        "identity_field_missing",
        "identity_field_extra",
        "data_text",
        "data_bytearray",
        "data_memoryview",
        "digest_type",
        "digest_format",
        "digest_mismatch",
        "size_bool",
        "size_float",
        "size_text",
        "size_negative",
        "size_mismatch",
        "file_budget_bool",
        "file_budget_float",
        "file_budget_text",
        "file_budget_negative",
        "file_budget_limit",
        "file_budget_small",
        "total_budget_bool",
        "total_budget_float",
        "total_budget_text",
        "total_budget_negative",
        "total_budget_small",
    ],
)
def test_invalid_bytes_or_identity_never_create_a_temporary_directory(monkeypatch, fault):
    request = _request()
    item = request["identity"]["OUTCAR"]
    if fault == "contents_type":
        request["contents"] = [b"output"]
    elif fault == "identity_type":
        request["identity"] = []
    elif fault == "empty":
        request.update(contents={}, identity={})
    elif fault == "identity_missing":
        request["identity"] = {}
    elif fault == "identity_extra":
        request["identity"]["OSZICAR"] = dict(item)
    elif fault == "identity_item_type":
        request["identity"]["OUTCAR"] = []
    elif fault == "identity_field_missing":
        item.pop("bytes")
    elif fault == "identity_field_extra":
        item["local_path"] = "/untrusted/OUTCAR"
    elif fault.startswith("data_"):
        request["contents"]["OUTCAR"] = {
            "data_text": "output",
            "data_bytearray": bytearray(b"output"),
            "data_memoryview": memoryview(b"output"),
        }[fault]
    elif fault.startswith("digest_"):
        item["sha256"] = {
            "digest_type": b"a" * 64,
            "digest_format": "g" * 64,
            "digest_mismatch": "0" * 64,
        }[fault]
    elif fault.startswith("size_"):
        item["bytes"] = {
            "size_bool": True,
            "size_float": float(item["bytes"]),
            "size_text": str(item["bytes"]),
            "size_negative": -1,
            "size_mismatch": item["bytes"] + 1,
        }[fault]
    else:
        key = "max_bytes" if fault.startswith("file_budget_") else "max_total_bytes"
        kind = fault.removeprefix("file_budget_").removeprefix("total_budget_")
        request[key] = {
            "bool": True,
            "float": float(request[key]),
            "text": str(request[key]),
            "negative": -1,
            "limit": 128_000_001,
            "small": 0,
        }[kind]

    def forbidden(**_kwargs):
        pytest.fail("invalid memory bytes reached temporary-directory creation")

    monkeypatch.setattr(output_identity, "TemporaryDirectory", forbidden)
    with (
        pytest.raises(ValueError, match="output_"),
        output_identity.verified_output_bytes_snapshot(**request),
    ):
        pytest.fail("invalid memory bytes admitted")


@pytest.mark.parametrize(
    "name", ["", ".", "..", "../OUTCAR", "/OUTCAR", "a/OUTCAR", "a\\OUTCAR", "O\nCAR", "x" * 129, 1]
)
def test_invalid_names_never_create_a_temporary_directory(monkeypatch, name):
    request = _request()
    request["contents"] = {name: request["contents"]["OUTCAR"]}
    request["identity"] = {name: request["identity"]["OUTCAR"]}

    def forbidden(**_kwargs):
        pytest.fail("invalid name reached temporary-directory creation")

    monkeypatch.setattr(output_identity, "TemporaryDirectory", forbidden)
    with (
        pytest.raises(ValueError, match="output_"),
        output_identity.verified_output_bytes_snapshot(**request),
    ):
        pytest.fail("invalid name admitted")


def test_total_budget_applies_to_all_files_before_directory_creation(monkeypatch):
    request = _request()
    request["contents"]["CONTCAR"] = request["contents"]["OUTCAR"]
    request["identity"]["CONTCAR"] = dict(request["identity"]["OUTCAR"])

    def forbidden(**_kwargs):
        pytest.fail("over-budget bundle reached temporary-directory creation")

    monkeypatch.setattr(output_identity, "TemporaryDirectory", forbidden)
    with (
        pytest.raises(ValueError, match="output_"),
        output_identity.verified_output_bytes_snapshot(**request),
    ):
        pytest.fail("bundle total budget ignored")


def test_snapshot_detaches_input_mappings_and_cleans_up_after_consumer_failure():
    request = _request()
    content = request["contents"]["OUTCAR"]
    expected = dict(request["identity"]["OUTCAR"])
    with (
        pytest.raises(RuntimeError, match="consumer stopped"),
        output_identity.verified_output_bytes_snapshot(**request) as snapshot,
    ):
        request["contents"]["OUTCAR"] = b"replacement"
        request["identity"]["OUTCAR"]["sha256"] = "0" * 64
        assert snapshot.identity == {"OUTCAR": expected}
        assert (snapshot.directory / "OUTCAR").read_bytes() == content
        raise RuntimeError("consumer stopped")
    assert not snapshot.directory.exists()


def test_partial_snapshot_is_cleaned_up_when_a_file_write_fails(monkeypatch):
    request = _request()
    request["contents"]["CONTCAR"] = b""
    request["identity"]["CONTCAR"] = {"sha256": sha256(b"").hexdigest(), "bytes": 0}
    original_write = Path.write_bytes
    directories = []

    def write(path, data):
        directories.append(path.parent)
        if path.name == "CONTCAR":
            raise OSError("synthetic write failure")
        return original_write(path, data)

    monkeypatch.setattr(Path, "write_bytes", write)
    with (
        pytest.raises(OSError, match="synthetic write failure"),
        output_identity.verified_output_bytes_snapshot(**request),
    ):
        pytest.fail("failed snapshot yielded")
    assert directories and all(not path.exists() for path in directories)
