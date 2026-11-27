from __future__ import annotations

import hashlib

import pytest
from chem_compute_core.project_scientific import ScientificEditError
from chem_compute_ops.project_field_store import ProjectFieldStore
from chem_compute_ops.project_file_store import ProjectFileError, ProjectFileStore
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore


class Registry:
    def __init__(self):
        self.calls = 0

    def read_field(self, path, stream, **options):
        self.calls += 1
        raw = stream.read()
        return {
            "source_sha256": hashlib.sha256(raw).hexdigest(),
            "source_bytes": len(raw),
            "dimensions": [1, 1, 1], "values": [float(raw)],
            "options": options,
        }


@pytest.fixture
def fields(tmp_path):
    root = tmp_path / "project"
    evidence = tmp_path / "evidence"
    root.mkdir()
    files = ProjectFileStore(
        root, evidence,
        durable_store=SqliteDurableStateStore(database_path=evidence / "authority.sqlite3"),
        max_file_bytes=2,
    )
    return ProjectFieldStore(files, Registry())


def test_field_cache_uses_sampling_options_and_source_identity_without_contents_limit(fields):
    path = fields.files.root / "density.cube"
    path.write_bytes(b"123.0")
    first = fields.read("density.cube", {"max_points": 100})
    assert first["values"] == [123.0] and first["cache"]["hit"] is False
    assert fields.read("density.cube", {"max_points": 100})["cache"]["hit"] is True
    assert fields.registry.calls == 1
    fields.read("density.cube", {"max_points": 200})
    assert fields.registry.calls == 2
    path.write_bytes(b"456.0")
    changed = fields.read("density.cube", {"max_points": 100})
    assert changed["values"] == [456.0] and changed["cache"]["hit"] is False
    assert changed["source_sha256"] != first["source_sha256"]
    assert list(fields.files.root.iterdir()) == [path]


def test_field_expected_source_conflict_never_returns_another_revision(fields):
    (fields.files.root / "density.cube").write_bytes(b"123.0")
    with pytest.raises(ProjectFileError, match="field_source_revision_conflict"):
        fields.read("density.cube", {"expected_source_sha256": "0" * 64})
    assert list(fields.directory.glob("*.json")) == []
    fields.read("density.cube", {})
    with pytest.raises(ProjectFileError, match="field_source_revision_conflict"):
        fields.read("density.cube", {"expected_source_sha256": "0" * 64})


def test_field_reader_retains_existing_path_and_sensitive_file_rules(fields, tmp_path):
    external = tmp_path / "elsewhere"
    external.write_text("1")
    (fields.files.root / "escape.cube").symlink_to(external)
    for path in ("../elsewhere", "escape.cube", "POTCAR"):
        with pytest.raises(ProjectFileError):
            fields.read(path, {})
    assert fields.registry.calls == 0


def test_field_source_replaced_during_parse_cannot_return_old_cached_values(fields):
    path = fields.files.root / "density.cube"
    path.write_bytes(b"123.0")
    original = fields.registry.read_field

    def replace(*args, **kwargs):
        result = original(*args, **kwargs)
        replacement = path.with_suffix(".new")
        replacement.write_bytes(b"456.0")
        replacement.replace(path)
        return result

    fields.registry.read_field = replace
    with pytest.raises(ProjectFileError, match="external_file_changed_during_read"):
        fields.read("density.cube", {})


def test_scientific_field_error_maps_to_existing_http_contract(fields):
    (fields.files.root / "density.cube").write_bytes(b"123.0")

    def fail(*args, **kwargs):
        raise ScientificEditError("field_component_missing")

    fields.registry.read_field = fail
    with pytest.raises(ProjectFileError) as error:
        fields.read("density.cube", {})
    assert error.value.status_code == 422 and error.value.code == "field_component_missing"


def test_replaced_parent_directory_cannot_return_an_old_field_under_the_new_path(fields):
    parent = fields.files.root / "nested"
    parent.mkdir()
    path = parent / "density.cube"
    path.write_bytes(b"123.0")
    original = fields.registry.read_field

    def replace_parent(*args, **kwargs):
        result = original(*args, **kwargs)
        parent.rename(parent.with_name("previous-nested"))
        parent.mkdir()
        path.write_bytes(b"456.0")
        return result

    fields.registry.read_field = replace_parent
    with pytest.raises(ProjectFileError, match="external_file_changed_during_read"):
        fields.read("nested/density.cube", {})
    assert path.read_bytes() == b"456.0"
