"""Synthetic archive recovery materializes original identities without overwrite."""

import pytest

from .test_ssh_slurm_artifact_archive import _archive, _archive_case


@pytest.mark.parametrize("content", [b"", b"\0\xffbinary"], ids=["empty", "binary"])
def test_archive_materializes_original_bytes_and_identity(tmp_path, content):
    from chem_compute_ops.artifact_local_materialization import (
        ARTIFACT_MATERIALIZATION_PROFILE,
        ArtifactMaterializationRequest,
        artifact_materialization_command,
        materialize_archived_artifact,
    )

    from .test_local_artifact_store import _ticket

    request, _, executor, runner, store = _archive_case(tmp_path, content)
    checkpoint = _archive(request, runner, store)
    output = tmp_path / "collected"
    output.mkdir()
    original = checkpoint.source.collection_result.artifact_bundle.artifacts[0]
    ticket = _ticket(ARTIFACT_MATERIALIZATION_PROFILE, storage_bytes=4096)
    ticket.allowed_actions = ["artifact.materialize"]
    ticket.allowed_commands = [
        artifact_materialization_command(output, original, filename=request.filename)
    ]
    materialization = ArtifactMaterializationRequest(
        checkpoint=checkpoint,
        collection_request=request.collection_request,
        destination_directory=str(output),
        max_bytes=4096,
        authorization_ticket=ticket,
        operator="fixture",
        purpose="local materialization fixture",
    )
    before = len(executor.calls)
    receipt = materialize_archived_artifact(materialization, runner=runner, artifact_store=store)
    assert (output / request.filename).read_bytes() == content
    assert receipt.original_artifact == original
    assert receipt.archived_artifact == checkpoint.raw_write_receipt.artifact_receipt
    assert receipt.authorization_receipt.action == "artifact.materialize"
    assert len(executor.calls) == before


def _case(tmp_path, content=b"original"):
    from chem_compute_ops.artifact_local_materialization import (
        ARTIFACT_MATERIALIZATION_PROFILE,
        ArtifactMaterializationRequest,
        artifact_materialization_command,
    )

    from .test_local_artifact_store import _ticket

    request, _, executor, runner, store = _archive_case(tmp_path, content)
    checkpoint = _archive(request, runner, store)
    output = tmp_path / "collected"
    output.mkdir()
    original = checkpoint.source.collection_result.artifact_bundle.artifacts[0]
    ticket = _ticket(ARTIFACT_MATERIALIZATION_PROFILE, storage_bytes=4096)
    ticket.allowed_actions = ["artifact.materialize"]
    ticket.allowed_commands = [
        artifact_materialization_command(output, original, filename=request.filename)
    ]
    materialization = ArtifactMaterializationRequest(
        checkpoint=checkpoint,
        collection_request=request.collection_request,
        destination_directory=str(output),
        max_bytes=4096,
        authorization_ticket=ticket,
        operator="fixture",
        purpose="synthetic materialization",
    )
    return materialization, executor, runner, store


def _materialize(case):
    from chem_compute_ops.artifact_local_materialization import materialize_archived_artifact

    request, _, runner, store = case
    return materialize_archived_artifact(request, runner=runner, artifact_store=store)


def _read(receipt, case):
    from chem_compute_ops.artifact_local_materialization import read_materialized_artifact

    request, _, runner, store = case
    return read_materialized_artifact(
        receipt, runner=runner, artifact_store=store, collection_request=request.collection_request
    )


@pytest.mark.parametrize(
    "fault", ["missing", "expired", "action", "command", "target", "profile", "budget", "operator"]
)
def test_current_materialization_authority_is_independent_and_required(tmp_path, fault):
    from datetime import UTC, datetime, timedelta

    from chem_compute_ops.artifact_local_materialization import ArtifactMaterializationError

    case = _case(tmp_path)
    request, executor, runner, store = case
    ticket = request.authorization_ticket
    if fault == "missing":
        request = request.model_copy(update={"authorization_ticket": None})
    elif fault == "expired":
        ticket.expires_at = datetime.now(UTC) - timedelta(days=1)
    elif fault == "action":
        ticket.allowed_actions = ["object_store.write", "run.collect"]
    elif fault == "command":
        ticket.allowed_commands = ["another directory or artifact"]
    elif fault == "target":
        ticket.target_environment = "cluster:test"
    elif fault == "profile":
        ticket.runner_profile_refs = ["object-store"]
    elif fault == "budget":
        ticket.resource_limits["storage_bytes"] = 0
    else:
        request = request.model_copy(update={"operator": " "})
    before = len(executor.calls)
    with pytest.raises(ArtifactMaterializationError, match="admission") as stopped:
        _materialize((request, executor, runner, store))
    assert stopped.value.authorization_receipt.gate_status == "fail"
    assert stopped.value.publication_may_have_occurred is False
    assert list((tmp_path / "collected").iterdir()) == []
    assert len(executor.calls) == before


@pytest.mark.parametrize("kind", ["same", "different", "directory", "symlink", "broken"])
def test_unreceipted_existing_name_is_never_adopted_or_overwritten(tmp_path, kind):
    from chem_compute_ops.artifact_local_materialization import ArtifactMaterializationError

    case = _case(tmp_path)
    request = case[0]
    path = tmp_path / "collected" / request.checkpoint.request.filename
    if kind == "directory":
        path.mkdir()
    elif kind in {"symlink", "broken"}:
        other = tmp_path / "other"
        if kind == "symlink":
            other.write_bytes(b"keep")
        path.symlink_to(other)
    else:
        path.write_bytes(b"original" if kind == "same" else b"different")
    before = path.lstat()
    with pytest.raises(ArtifactMaterializationError):
        _materialize(case)
    assert path.lstat() == before
    assert [p.name for p in path.parent.iterdir()] == [path.name]


def test_receipt_restores_read_only_after_ticket_expiration(tmp_path, monkeypatch):
    from datetime import UTC, datetime, timedelta

    from chem_compute_ops.artifact_local_materialization import ArtifactMaterializationError

    from chem_compute_core import authorization

    from .test_ssh_slurm_artifact_archive import _StoreSpy
    from .test_ssh_slurm_restart import _durable
    from .test_ssh_slurm_runner import RecordingRemoteExecutor

    request, _, runner, delegate = _case(tmp_path)
    store = _StoreSpy(delegate)
    case = (request, None, runner, store)
    receipt = _materialize(case)
    before = {str(p): p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    future = datetime.now(UTC) + timedelta(days=2)
    monkeypatch.setattr(
        authorization, "_normalized_utc_timestamp", lambda now: now if now is not None else future
    )
    executor = RecordingRemoteExecutor([])
    runner = _durable(tmp_path, executor)
    restored_case = (request, executor, runner, store)
    assert (
        _read(type(receipt).model_validate_json(receipt.model_dump_json()), restored_case)
        == receipt
    )
    assert store.writes == []
    assert executor.calls == []
    assert before == {str(p): p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    with pytest.raises(ArtifactMaterializationError, match="admission"):
        _materialize(restored_case)


@pytest.mark.parametrize(
    "change",
    [
        "same_bytes_new_inode",
        "hash",
        "size",
        "touch",
        "symlink",
        "alias",
        "directory",
        "missing",
        "root",
    ],
)
def test_recovery_refuses_changed_path_identity_or_bytes_without_repair(tmp_path, change):
    import os
    from pathlib import Path

    case = _case(tmp_path)
    receipt = _materialize(case)
    path = receipt.path
    if change == "root":
        root = path.parent
        root.rename(tmp_path / "old-root")
        root.mkdir()
        (root / path.name).write_bytes(b"original")
    elif change == "touch":
        os.utime(path, ns=(path.stat().st_atime_ns, path.stat().st_mtime_ns + 1000000))
    elif change == "hash":
        path.write_bytes(b"XXXXXXXX")
    elif change == "size":
        path.write_bytes(b"longer than original")
    elif change == "alias":
        os.link(path, path.with_name("alias"))
    else:
        path.rename(tmp_path / "old-output")
        if change == "same_bytes_new_inode":
            path.write_bytes(b"original")
        elif change == "symlink":
            path.symlink_to(tmp_path / "old-output")
        elif change == "directory":
            path.mkdir()
    names = sorted(str(p.relative_to(tmp_path)) for p in tmp_path.rglob("*"))
    with pytest.raises((ValueError, OSError)):
        _read(receipt, case)
    assert names == sorted(str(p.relative_to(tmp_path)) for p in tmp_path.rglob("*"))
    assert Path(receipt.request.destination_directory) == tmp_path / "collected"


@pytest.mark.parametrize(
    "field",
    [
        "archive_checkpoint_sha256",
        "collection_result_sha256",
        "original_artifact",
        "archived_artifact",
        "directory_identity",
        "file_identity",
        "operator",
        "ticket",
        "version",
        "receipt_id",
    ],
)
def test_recovery_rechecks_semantics_even_for_rehashed_receipt(tmp_path, field):
    from chem_compute_core.durable_state import durable_state_payload_sha256

    case = _case(tmp_path)
    receipt = _materialize(case)
    raw = receipt.model_dump(mode="json")
    if field in {"archive_checkpoint_sha256", "collection_result_sha256"}:
        raw[field] = "0" * 64
    elif field in {"original_artifact", "archived_artifact"}:
        raw[field]["artifact_id"] = "artifact.spoofed"
    elif field in {"directory_identity", "file_identity"}:
        raw[field][0] += 1
    elif field == "operator":
        raw["request"]["operator"] = "different actor"
    elif field == "ticket":
        raw["request"]["authorization_ticket"]["allowed_actions"] = ["read"]
    elif field == "version":
        raw["contract_version"] = "future"
    raw["receipt_id"] = "artifact.materialization." + durable_state_payload_sha256(
        {k: v for k, v in raw.items() if k != "receipt_id"}
    )
    if field == "receipt_id":
        raw["receipt_id"] = "artifact.materialization." + "0" * 64
    with pytest.raises(ValueError):
        _read(type(receipt).model_validate(raw), case)


@pytest.mark.parametrize(
    "fault", ["budget", "path", "traversal", "symlink", "incomplete", "collection", "archive"]
)
def test_invalid_source_or_destination_has_no_publication(tmp_path, fault):
    case = _case(tmp_path)
    request, executor, runner, store = case
    if fault == "budget":
        request = request.model_copy(update={"max_bytes": 0})
    elif fault == "path":
        request = request.model_copy(update={"destination_directory": "relative"})
    elif fault == "traversal":
        request = request.model_copy(
            update={"destination_directory": str(tmp_path / "other" / ".." / "collected")}
        )
    elif fault == "symlink":
        (tmp_path / "collected").rmdir()
        (tmp_path / "collected").symlink_to(tmp_path, target_is_directory=True)
    elif fault == "incomplete":
        cp = request.checkpoint.model_copy(update={"descriptor_write_receipt": None})
        request = request.model_copy(update={"checkpoint": cp})
    elif fault == "collection":
        request.collection_request.request_id = "collection.unrelated"
    else:
        request.checkpoint.raw_write_receipt.artifact_receipt.sha256 = "0" * 64
    before = len(executor.calls)
    with pytest.raises((ValueError, OSError)):
        _materialize((request, executor, runner, store))
    assert len(executor.calls) == before
    assert not list((tmp_path / "collected").glob(".chem-publish-*.tmp"))
    assert not (tmp_path / "collected" / request.checkpoint.request.filename).exists()


@pytest.mark.parametrize("fault", ["sync", "cleanup", "after_publish", "directory_swap"])
def test_unknown_publication_never_deletes_or_automatically_adopts_file(
    tmp_path, monkeypatch, fault
):
    from pathlib import Path

    from chem_compute_core import file_output
    from chem_compute_ops import artifact_local_materialization as module

    case = _case(tmp_path)
    request = case[0]
    path = Path(request.destination_directory) / request.checkpoint.request.filename
    original = module.publish_new_bytes

    def changed(*args, **kwargs):
        result = original(*args, **kwargs)
        if fault == "after_publish":
            raise TimeoutError("unknown after final link")
        if fault == "directory_swap":
            path.parent.rename(tmp_path / "moved")
            path.parent.symlink_to(tmp_path, target_is_directory=True)
        return result

    def fail(*args, **kwargs):
        raise OSError("injected")

    if fault in {"sync", "cleanup"}:
        monkeypatch.setattr(file_output.os, "fsync" if fault == "sync" else "unlink", fail)
    else:
        monkeypatch.setattr(module, "publish_new_bytes", changed)
    with pytest.raises(module.ArtifactMaterializationError) as stopped:
        _materialize(case)
    assert stopped.value.publication_may_have_occurred
    monkeypatch.undo()
    if fault == "sync":
        assert not path.exists()
    elif fault == "directory_swap":
        assert (tmp_path / "moved" / path.name).read_bytes() == b"original"
        assert not (tmp_path / path.name).exists()
    else:
        assert path.read_bytes() == b"original"
        with pytest.raises(module.ArtifactMaterializationError):
            _materialize(case)
        assert path.read_bytes() == b"original"


def test_saved_receipt_recovers_in_new_source_process_without_writes(tmp_path):
    import json
    import os
    import subprocess
    import sys

    case = _case(tmp_path)
    receipt = _materialize(case)
    (tmp_path / "receipt.json").write_text(receipt.model_dump_json())
    (tmp_path / "transport.json").write_text(case[2].transport_profile.model_dump_json())
    script = tmp_path / "recover_materialization.py"
    script.write_text("""import sys
from pathlib import Path
from chem_compute_ops.artifact_local_materialization import ArtifactMaterializationReceipt, read_materialized_artifact
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore
from chem_compute_ops.local_artifact_store import LocalArtifactStoreAdapter
from chem_compute_ops.ssh_slurm_runner import SshSlurmRunner, SshSlurmTransportProfile
root = Path(sys.argv[1])
receipt = ArtifactMaterializationReceipt.model_validate_json((root/'receipt.json').read_text())
profile = SshSlurmTransportProfile.model_validate_json((root/'transport.json').read_text())
class Forbidden:
    transport_profile = profile
    def run(self, **kwargs):
        raise AssertionError('recovery used remote transport')
runner = SshSlurmRunner(transport_profile=profile, executor=Forbidden(), state_store=SqliteDurableStateStore(database_path=root/'state.sqlite3'), state_namespace='test.restart')
store = LocalArtifactStoreAdapter(receipt.request.checkpoint.request.destination.profile)
result = read_materialized_artifact(receipt, runner=runner, artifact_store=store, collection_request=receipt.request.collection_request)
print(result.model_dump_json())
""")
    before = {str(p): p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    completed = subprocess.run(
        [sys.executable, str(script), str(tmp_path)],
        capture_output=True,
        text=True,
        env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
        timeout=20,
    )
    assert completed.returncode == 0, completed.stderr
    assert json.loads(completed.stdout) == receipt.model_dump(mode="json")
    assert before == {str(p): p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}


def test_seven_original_archives_materialize_into_existing_energy_binding(tmp_path):
    import base64
    import json
    import runpy
    from hashlib import sha256
    from pathlib import Path

    from chem_compute_core.contracts import RunnerPollRequest
    from chem_compute_ops.artifact_local_materialization import (
        ARTIFACT_MATERIALIZATION_PROFILE,
        ArtifactMaterializationRequest,
        artifact_materialization_command,
        read_materialized_artifact,
    )
    from chem_compute_ops.local_artifact_store import LocalArtifactStoreAdapter
    from chem_compute_ops.ssh_slurm_artifact_archive import SshSlurmArtifactArchiveRequest
    from chem_compute_vasp.modeling import (
        bind_vasp_collected_energy_state,
        validate_vasp_collected_energy_receipt,
    )

    from .test_local_artifact_store import _policy, _profile, _ticket
    from .test_ssh_slurm_restart import _submitted
    from .test_ssh_slurm_runner import RemoteCommandResult, _collection_request

    helpers = runpy.run_path(
        str(Path(__file__).parents[2] / "chem_compute_vasp/tests/test_collected_input_binding.py")
    )
    (tmp_path / "synthetic-source").mkdir()
    prepared = helpers["bound_request"](tmp_path / "synthetic-source")
    source_dir = Path(prepared.output_directory)
    names = ["OUTCAR", "vasprun.xml", "CONTCAR", "POSCAR", "INCAR", "KPOINTS", "POTCAR"]
    content = {name: (source_dir / name).read_bytes() for name in names}
    roles = {
        name: "input" if name in {"POSCAR", "INCAR", "KPOINTS", "POTCAR"} else "raw_output"
        for name in names
    }
    auth, _, submitted, executor, runner = _submitted(tmp_path)
    executor.responses = [
        RemoteCommandResult(0, "COMPLETED\n"),
        RemoteCommandResult(
            0,
            json.dumps(
                {
                    "schema_version": "chem.compute.remote-artifact-manifest.v1",
                    "artifacts": [
                        {
                            "filename": name,
                            "sha256": sha256(content[name]).hexdigest(),
                            "byte_size": len(content[name]),
                        }
                        for name in names
                    ],
                }
            ),
        ),
    ]
    runner.poll(RunnerPollRequest(run_handle=submitted.run_handle, authorization=auth))
    collection = _collection_request(submitted.run_handle, auth)
    collection.collection_package.expected_required_files = names
    collection.collection_package.artifact_role_plan = roles
    collection.collection_package.max_transfer_bytes = 64000
    collected = runner.collect_artifacts(collection)
    assert collected.failure is None
    original_bundle = collected.artifact_bundle.model_dump(mode="json")
    output = tmp_path / "materialized-seven"
    output.mkdir()
    profile = _profile(tmp_path)
    store = LocalArtifactStoreAdapter(profile)
    receipts = []
    for name in names:
        executor.responses = [
            RemoteCommandResult(
                0,
                json.dumps(
                    {
                        "schema_version": "chem.compute.remote-artifact-bytes.v1",
                        "filename": name,
                        "sha256": sha256(content[name]).hexdigest(),
                        "byte_size": len(content[name]),
                        "content_base64": base64.b64encode(content[name]).decode("ascii"),
                    }
                ),
            )
        ]
        archive_request = SshSlurmArtifactArchiveRequest(
            collection_request=collection,
            filename=name,
            max_bytes=64000,
            destination={
                "profile": profile,
                "namespace_policy": _policy().model_copy(update={"max_object_bytes": 64000}),
                "object_key": "raw/" + name,
                "authorization_ticket": _ticket(profile.profile_id, storage_bytes=64000),
                "operator": "fixture",
                "purpose": "synthetic seven-file archive",
                "idempotency_key": "archive." + name,
            },
        )
        checkpoint = _archive(archive_request, runner, store)
        original = original_bundle["artifacts"][names.index(name)]
        ticket = _ticket(ARTIFACT_MATERIALIZATION_PROFILE, storage_bytes=64000)
        ticket.allowed_actions = ["artifact.materialize"]
        ticket.allowed_commands = [
            artifact_materialization_command(
                output,
                checkpoint.source.collection_result.artifact_bundle.artifacts[names.index(name)],
                filename=name,
            )
        ]
        request = ArtifactMaterializationRequest(
            checkpoint=checkpoint,
            collection_request=collection,
            destination_directory=str(output),
            max_bytes=64000,
            authorization_ticket=ticket,
            operator="fixture",
            purpose="synthetic seven-file materialization",
        )
        receipt = _materialize((request, executor, runner, store))
        assert receipt.original_artifact.model_dump(mode="json") == original
        assert receipt.archived_artifact.artifact_id != original["artifact_id"]
        assert receipt.original_artifact.role == roles[name]
        assert (
            receipt.request.checkpoint.source.collection_result.artifact_bundle.model_dump(
                mode="json"
            )
            == original_bundle
        )
        receipts.append(receipt)
    before = len(executor.calls)
    for receipt in receipts:
        assert (
            read_materialized_artifact(
                receipt, runner=runner, artifact_store=store, collection_request=collection
            )
            == receipt
        )
    raw = prepared.model_dump(mode="json")
    raw.update(
        output_directory=str(output),
        run_id=collected.artifact_bundle.run_id,
        artifact_bundle=original_bundle,
    )
    ids = {name: original_bundle["artifacts"][names.index(name)]["artifact_id"] for name in names}
    raw["file_artifact_ids"] = {
        name: ids[name] for name in ("OUTCAR", "vasprun.xml", "CONTCAR", "POSCAR")
    }
    raw["input_binding"]["file_artifact_ids"] = {
        name: ids[name] for name in ("POSCAR", "INCAR", "KPOINTS", "POTCAR")
    }
    raw["collection_evidence_ref"] = "synthetic.collection.original"
    raw["execution_evidence_ref"] = "synthetic.execution.original"
    energy = bind_vasp_collected_energy_state(helpers["reviewed"](raw))
    assert energy.request.artifact_bundle.model_dump(mode="json") == original_bundle
    assert validate_vasp_collected_energy_receipt(energy) == energy
    assert {p.name: p.read_bytes() for p in output.iterdir()} == content
    assert len(executor.calls) == before
    (output / "INCAR").write_bytes(b"changed")
    with pytest.raises(ValueError):
        read_materialized_artifact(
            receipts[names.index("INCAR")],
            runner=runner,
            artifact_store=store,
            collection_request=collection,
        )
    with pytest.raises(ValueError):
        validate_vasp_collected_energy_receipt(energy)


@pytest.mark.parametrize("budget", ["nan", "inf", "invalid", True])
def test_nonfinite_or_nonnumeric_ticket_budget_cannot_authorize_materialization(tmp_path, budget):
    case = _case(tmp_path)
    case[0].authorization_ticket.resource_limits["storage_bytes"] = budget
    with pytest.raises(ValueError, match="finite numeric storage budget"):
        _materialize(case)
    assert list((tmp_path / "collected").iterdir()) == []
