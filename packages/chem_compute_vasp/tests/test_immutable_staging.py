from __future__ import annotations

import inspect
import stat
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path

import chem_compute_vasp.materialization as materialization
import pytest
from chem_compute_vasp.materialization import (
    ImmutableVaspStagingService,
)
from chem_compute_vasp.task_families import QualificationBoundaryError

from chem_compute_core import (
    DomainRef,
    SubmissionHashBinding,
    SubmissionInputManifest,
)

_FILES = {
    "INCAR": b"ENCUT = 520\n",
    "KPOINTS": b"Automatic mesh\n0\nGamma\n1 1 1\n0 0 0\n",
    "POSCAR": b"fixture\n1.0\n1 0 0\n0 1 0\n0 0 1\nH\n1\nDirect\n0 0 0\n",
    "POTCAR.manifest.json": b'{"content_rendering":"not_performed"}\n',
    "submit.sh": b"#!/bin/sh\nexit 0\n",
}


def _digest(data: bytes) -> str:
    return sha256(data).hexdigest()


def _source_manifest() -> SubmissionInputManifest:
    return SubmissionInputManifest.issue(
        namespace="local/materialized.fixture",
        files=tuple(
            SubmissionHashBinding(label=label, sha256=_digest(data))
            for label, data in _FILES.items()
        ),
        structure_sha256=_digest(_FILES["POSCAR"]),
        script_sha256=_digest(_FILES["submit.sh"]),
    )


def _write_source(path: Path) -> None:
    path.mkdir()
    for label, data in _FILES.items():
        (path / label).write_bytes(data)


def _service(staging_root: Path) -> ImmutableVaspStagingService:
    return ImmutableVaspStagingService(
        staging_root=staging_root,
        expected_source_manifest=_source_manifest(),
        authorization_ref="authorization.fixture",
        runner_profile_ref="runner.vasp.fixture",
        service_identity="vasp-staging-service",
        caller_identity="mcp-caller",
        scheduler_identity="slurm-runner",
        isolation_authority_ref=DomainRef(
            ref_id="staging-isolation.local-candidate",
            ref_type="staging_isolation_authority",
        ),
    )


def _source_ref() -> DomainRef:
    return DomainRef(
        ref_id="materialized-input.fixture",
        ref_type="materialized_input_bundle",
    )


def test_immutable_staging_creates_fresh_content_addressed_namespace(
    tmp_path: Path,
) -> None:
    source = tmp_path / "source"
    staging_root = tmp_path / "staging"
    _write_source(source)
    service = _service(staging_root)

    receipt = service.stage(source_locator=source, source_ref=_source_ref())

    assert set(inspect.signature(service.stage).parameters) == {
        "source_locator",
        "source_ref",
    }
    assert receipt.staged_locator == staging_root / receipt.manifest.namespace
    assert len(receipt.manifest.namespace) == 64
    assert receipt.manifest.namespace != _source_manifest().namespace
    assert receipt.manifest.files == _source_manifest().files
    assert receipt.readback.manifest == receipt.manifest
    assert receipt.readback.content_addressed is True
    assert receipt.readback.immutable is True
    assert receipt.readback.path_safety_verified is True
    assert receipt.readback.overwrite_allowed is False
    assert receipt.readback.production_isolation_verified is False
    assert {path.name for path in receipt.staged_locator.iterdir()} == set(_FILES)


def test_immutable_staging_exposes_expected_manifest_and_local_readback(
    tmp_path: Path,
) -> None:
    source = tmp_path / "source"
    _write_source(source)
    service = _service(tmp_path / "staging")

    local_readback = service.read_local(
        source_locator=source,
        source_ref=_source_ref(),
    )

    assert set(inspect.signature(service.read_local).parameters) == {
        "source_locator",
        "source_ref",
    }
    assert local_readback.manifest == _source_manifest()
    assert local_readback.production_isolation_verified is False
    assert service.expected_staged_manifest.namespace != _source_manifest().namespace
    assert service.expected_staged_manifest.files == _source_manifest().files


def test_immutable_staging_exclusive_create_prevents_race_and_reuse(
    tmp_path: Path,
) -> None:
    source = tmp_path / "source"
    staging_root = tmp_path / "staging"
    _write_source(source)
    service = _service(staging_root)

    def attempt() -> object:
        try:
            return service.stage(source_locator=source, source_ref=_source_ref())
        except QualificationBoundaryError as exc:
            return exc

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(lambda _: attempt(), range(2)))

    receipts = [
        outcome for outcome in outcomes if not isinstance(outcome, QualificationBoundaryError)
    ]
    failures = [outcome for outcome in outcomes if isinstance(outcome, QualificationBoundaryError)]
    assert len(receipts) == 1
    assert len(failures) == 1
    assert str(failures[0]) == "staging_namespace_exists"
    assert (receipts[0].staged_locator / "INCAR").read_bytes() == _FILES["INCAR"]


def test_immutable_staging_detects_post_seal_tampering(tmp_path: Path) -> None:
    source = tmp_path / "source"
    _write_source(source)
    service = _service(tmp_path / "staging")
    receipt = service.stage(source_locator=source, source_ref=_source_ref())
    (receipt.staged_locator / "INCAR").write_bytes(b"tampered\n")

    with pytest.raises(
        QualificationBoundaryError,
        match="staged_file_hash_mismatch:INCAR",
    ):
        service.readback(staged_locator=receipt.staged_locator)


def test_immutable_staging_rejects_symlink_source(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = tmp_path / "source"
    linked_source = tmp_path / "linked-source"
    _write_source(source)
    try:
        linked_source.symlink_to(source, target_is_directory=True)
    except OSError:
        original_is_symlink = Path.is_symlink

        def is_symlink(path: Path) -> bool:
            return path == linked_source or original_is_symlink(path)

        monkeypatch.setattr(Path, "is_symlink", is_symlink)

    with pytest.raises(
        QualificationBoundaryError,
        match="staging_path_link_or_reparse",
    ):
        _service(tmp_path / "staging").stage(
            source_locator=linked_source,
            source_ref=_source_ref(),
        )


def test_windows_reparse_attribute_is_treated_as_unsafe(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class _ReparseStat:
        st_file_attributes = getattr(
            stat,
            "FILE_ATTRIBUTE_REPARSE_POINT",
            0x400,
        )

    monkeypatch.setattr(Path, "is_symlink", lambda self: False)
    monkeypatch.setattr(Path, "lstat", lambda self: _ReparseStat())

    assert materialization._path_is_link_or_reparse(tmp_path / "junction") is True
