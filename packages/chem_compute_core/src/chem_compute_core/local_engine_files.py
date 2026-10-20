"""Shared local input materialization and artifact identity for engine adapters."""

from __future__ import annotations

import hashlib
from pathlib import Path
from urllib.parse import unquote, urlparse

from chem_compute_core.contracts import (
    ArtifactReceipt,
    CalculationTask,
    EngineFamily,
    GateResult,
    GateStatus,
    MaterializedInputBundle,
    MaterializedInputFile,
    Severity,
)
from chem_compute_core.file_output import write_new_bytes


def local_reference_path(reference: str) -> Path:
    if reference.startswith("file:"):
        parsed = urlparse(reference)
        if parsed.netloc not in {"", "localhost"}:
            raise ValueError("nonlocal_artifact_uri")
        reference = unquote(parsed.path)
        if (
            __import__("os").name == "nt"
            and len(reference) > 2
            and reference[0] == "/"
            and reference[2] == ":"
        ):
            reference = reference[1:]
    elif "://" in reference:
        raise ValueError("local_artifact_uri_required")
    path = Path(reference)
    if not path.is_absolute() or path.is_symlink() or not path.is_file():
        raise ValueError("explicit_existing_local_file_required")
    return path


def verify_artifact_file(artifact: ArtifactReceipt) -> Path:
    path = local_reference_path(artifact.uri)
    before = path.stat()
    if before.st_size != artifact.byte_size:
        raise ValueError("artifact_size_mismatch")
    with path.open("rb") as handle:
        digest = hashlib.file_digest(handle, "sha256").hexdigest()
    if digest != artifact.sha256.lower() or path.stat().st_mtime_ns != before.st_mtime_ns:
        raise ValueError("artifact_hash_mismatch_or_source_changed")
    return path


def validate_task_files(
    task: CalculationTask, *, family: EngineFamily, required_names: set[str] | None = None
) -> GateResult:
    blockers = []
    if task.engine_family != family:
        blockers.append("engine_family_mismatch")
    if not task.input_refs or len(task.input_refs) > 128:
        blockers.append("explicit_local_input_files_required_max_128")
    names = []
    for reference in task.input_refs[:128]:
        try:
            names.append(local_reference_path(reference).name)
        except ValueError as exc:
            blockers.append(str(exc))
    if len(names) != len(set(names)):
        blockers.append("duplicate_input_basenames")
    if required_names and not required_names.issubset(set(names)):
        blockers.append("required_engine_inputs_missing")
    return GateResult(
        gate_id=f"{family.value}.local_input_shape.v1",
        status=GateStatus.BLOCKED if blockers else GateStatus.PASS,
        severity=Severity.HIGH if blockers else Severity.INFO,
        message="Local input-file shape only; method suitability and execution authority are checked separately.",
        blockers=blockers,
        evidence_refs=list(task.input_refs),
    )


def materialize_task_files(
    task: CalculationTask, workdir: Path, *, gate: GateResult
) -> MaterializedInputBundle:
    if gate.status != GateStatus.PASS:
        raise ValueError(";".join(gate.blockers))
    if not workdir.is_absolute() or workdir.is_symlink() or workdir.exists():
        raise ValueError("materialization_requires_new_absolute_directory")
    files = [local_reference_path(ref) for ref in task.input_refs]
    if sum(path.stat().st_size for path in files) > 128_000_000:
        raise ValueError("input_materialization_budget_exceeded")
    workdir.mkdir(parents=True, exist_ok=False)
    refs = []
    manifests = []
    for path in files:
        data = path.read_bytes()
        write_new_bytes(workdir / path.name, data)
        refs.append(str(workdir / path.name))
        manifests.append(
            MaterializedInputFile(
                relative_path=path.name,
                role="input",
                description="Explicit supplied input, SHA-256 " + hashlib.sha256(data).hexdigest(),
                write_mode="exclusive",
                would_write=True,
                limitations=["Input shape only; no scientific approval or execution."],
            )
        )
    return MaterializedInputBundle(
        task_id=task.task_id,
        workdir=workdir,
        artifact_refs=refs,
        file_manifest=manifests,
        command_preview=[
            "Inputs materialized exclusively; execution requires the configured authorized runner."
        ],
    )
