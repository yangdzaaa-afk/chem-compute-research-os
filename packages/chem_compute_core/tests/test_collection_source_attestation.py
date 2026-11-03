from __future__ import annotations

import base64
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

import chem_compute_core as core

NOW = datetime(2026, 11, 3, 12, 0, tzinfo=UTC)


def _ref(ref_id: str, ref_type: str) -> core.DomainRef:
    return core.DomainRef(ref_id=ref_id, ref_type=ref_type)


def _binding(**overrides: object) -> core.RemoteCollectionSourceBindingV1:
    values: dict[str, object] = {
        "project_ref": _ref("project.fixture", "project"),
        "task_ref": _ref("task.fixture", "task"),
        "run_ref": _ref("run.fixture", "run"),
        "execution_attempt_ref": _ref("run.fixture", "execution_attempt"),
        "calculation_ref": _ref("calculation.fixture", "calculation"),
        "runner_profile_ref": "runner.vasp.fixture",
        "runner_identity": "runner-host.fixture",
        "target": "fixture-cluster",
        "resolved_remote_workdir": "/scratch/project/run",
        "collection_request_ref": _ref("collect.fixture", "collection_request"),
        "collection_package_ref": _ref("package.fixture", "collection_package"),
        "collection_result_sha256": "a" * 64,
        "manifest_sha256": "b" * 64,
        "artifacts": (
            core.RemoteCollectionArtifactV1(
                artifact_id="artifact.contcar",
                name="CONTCAR",
                role="raw_output",
                byte_size=12,
                sha256="c" * 64,
            ),
            core.RemoteCollectionArtifactV1(
                artifact_id="artifact.outcar",
                name="OUTCAR",
                role="raw_output",
                byte_size=24,
                sha256="d" * 64,
            ),
        ),
    }
    values.update(overrides)
    return core.RemoteCollectionSourceBindingV1(**values)


def _claims(**overrides: object) -> core.RemoteCollectionSourceAttestationClaimsV1:
    values: dict[str, object] = {
        "binding": _binding(),
        "issuer_authority_ref": _ref("collection-source.fixture", "collection_source_authority"),
        "issuer_key_id": "ed25519." + "e" * 64,
        "issued_at": NOW - timedelta(seconds=1),
        "expires_at": NOW + timedelta(minutes=2),
    }
    values.update(overrides)
    return core.RemoteCollectionSourceAttestationClaimsV1(**values)


def test_remote_collection_attestation_has_canonical_id_and_payload_digest() -> None:
    claims = _claims()
    attestation = core.RemoteCollectionSourceAttestationV1.issue(
        claims=claims,
        signature_b64=base64.b64encode(b"s" * 64).decode("ascii"),
    )

    assert attestation.payload_sha256 == core.remote_collection_attestation_payload_sha256(claims)
    assert attestation.attestation_id == (
        f"remote-collection-attestation.{attestation.payload_sha256}"
    )
    assert attestation.ref().ref_type == "remote_collection_attestation_v1"

    tampered = attestation.model_dump(mode="python")
    tampered["claims"]["binding"]["target"] = "other-cluster"
    with pytest.raises(ValidationError, match="payload hash mismatch"):
        core.RemoteCollectionSourceAttestationV1.model_validate(tampered)


def _collection_observation(**overrides: object) -> core.RemoteCollectionObservationV1:
    values: dict[str, object] = {
        "engine": "vasp",
        "target": "fixture-cluster",
        "resolved_remote_workdir": "/scratch/project/run",
        "requested_artifacts": [
            {"name": "OUTCAR", "role": "raw_output"},
            {"name": "CONTCAR", "role": "raw_output"},
        ],
        "artifacts": [
            {
                "name": "OUTCAR",
                "role": "raw_output",
                "byte_size": 24,
                "local_sha256": "d" * 64,
                "remote_sha256": "d" * 64,
            },
            {
                "name": "CONTCAR",
                "role": "raw_output",
                "byte_size": 12,
                "local_sha256": "c" * 64,
                "remote_sha256": "c" * 64,
            },
        ],
    }
    values.update(overrides)
    return core.RemoteCollectionObservationV1.issue(**values)


def test_remote_collection_observation_digest_is_order_stable_and_unauthenticated() -> None:
    observation = _collection_observation()
    reordered = _collection_observation(
        requested_artifacts=[
            {"name": "CONTCAR", "role": "raw_output"},
            {"name": "OUTCAR", "role": "raw_output"},
        ],
        artifacts=list(reversed(observation.artifacts)),
    )

    assert observation.contract_version == core.REMOTE_COLLECTION_OBSERVATION_CONTRACT_VERSION
    assert observation.manifest_sha256 == reordered.manifest_sha256
    assert observation.collection_result_sha256 == reordered.collection_result_sha256
    assert [item.name for item in observation.artifacts] == ["CONTCAR", "OUTCAR"]
    assert observation.source_issuance_authenticated is False


def test_remote_collection_observation_binds_readback_artifact_facts() -> None:
    original = _collection_observation()
    changed = _collection_observation(
        artifacts=[
            {
                "name": "OUTCAR",
                "role": "raw_output",
                "byte_size": 25,
                "local_sha256": "e" * 64,
                "remote_sha256": "e" * 64,
            },
            {
                "name": "CONTCAR",
                "role": "raw_output",
                "byte_size": 12,
                "local_sha256": "c" * 64,
                "remote_sha256": "c" * 64,
            },
        ]
    )

    assert original.manifest_sha256 == changed.manifest_sha256
    assert original.collection_result_sha256 != changed.collection_result_sha256


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        (
            "requested_artifacts",
            [
                {"name": "OUTCAR", "role": "raw_output"},
                {"name": "OUTCAR", "role": "raw_output"},
            ],
            "unique",
        ),
        (
            "artifacts",
            [
                {
                    "name": "OUTCAR",
                    "role": "raw_output",
                    "byte_size": 24,
                    "local_sha256": "d" * 64,
                    "remote_sha256": "d" * 64,
                }
            ],
            "exactly match",
        ),
        (
            "artifacts",
            [
                {
                    "name": "CONTCAR",
                    "role": "raw_output",
                    "byte_size": 12,
                    "local_sha256": "c" * 64,
                    "remote_sha256": "c" * 64,
                },
                {
                    "name": "OUTCAR",
                    "role": "raw_output",
                    "byte_size": 24,
                    "local_sha256": "d" * 64,
                    "remote_sha256": "d" * 64,
                },
                {
                    "name": "vasp.err",
                    "role": "raw_output",
                    "byte_size": 0,
                    "local_sha256": "0" * 64,
                    "remote_sha256": "0" * 64,
                },
            ],
            "exactly match",
        ),
        (
            "artifacts",
            [
                {
                    "name": "OUTCAR",
                    "role": "log",
                    "byte_size": 24,
                    "local_sha256": "d" * 64,
                    "remote_sha256": "d" * 64,
                },
                {
                    "name": "CONTCAR",
                    "role": "raw_output",
                    "byte_size": 12,
                    "local_sha256": "c" * 64,
                    "remote_sha256": "c" * 64,
                },
            ],
            "exactly match",
        ),
        (
            "artifacts",
            [
                {
                    "name": "OUTCAR",
                    "role": "raw_output",
                    "byte_size": 24,
                    "local_sha256": "d" * 64,
                    "remote_sha256": "0" * 64,
                },
                {
                    "name": "CONTCAR",
                    "role": "raw_output",
                    "byte_size": 12,
                    "local_sha256": "c" * 64,
                    "remote_sha256": "c" * 64,
                },
            ],
            "must match",
        ),
        (
            "artifacts",
            [
                {
                    "name": "OUTCAR",
                    "role": "raw_output",
                    "byte_size": True,
                    "local_sha256": "d" * 64,
                    "remote_sha256": "d" * 64,
                },
                {
                    "name": "CONTCAR",
                    "role": "raw_output",
                    "byte_size": 12,
                    "local_sha256": "c" * 64,
                    "remote_sha256": "c" * 64,
                },
            ],
            "int_type",
        ),
    ],
)
def test_remote_collection_observation_rejects_invalid_file_facts(
    field: str, value: object, message: str
) -> None:
    with pytest.raises((ValidationError, TypeError), match=message):
        _collection_observation(**{field: value})


def test_remote_collection_observation_rejects_digest_tampering() -> None:
    observation = _collection_observation()
    tampered = observation.model_dump(mode="python")
    tampered["collection_result_sha256"] = "0" * 64

    with pytest.raises(ValidationError, match="collection result digest mismatch"):
        core.RemoteCollectionObservationV1.model_validate(tampered)

    authenticated = observation.model_dump(mode="python")
    authenticated["source_issuance_authenticated"] = True
    with pytest.raises(ValidationError, match="Input should be False"):
        core.RemoteCollectionObservationV1.model_validate(authenticated)


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("resolved_remote_workdir", "relative/run", "absolute normalized POSIX"),
        (
            "artifacts",
            (
                core.RemoteCollectionArtifactV1(
                    artifact_id="artifact.outcar",
                    name="OUTCAR",
                    role="raw_output",
                    byte_size=24,
                    sha256="d" * 64,
                ),
                core.RemoteCollectionArtifactV1(
                    artifact_id="artifact.contcar",
                    name="CONTCAR",
                    role="raw_output",
                    byte_size=12,
                    sha256="c" * 64,
                ),
            ),
            "sorted by name",
        ),
    ],
)
def test_remote_collection_binding_rejects_unsafe_or_noncanonical_values(
    field: str, value: object, message: str
) -> None:
    with pytest.raises(ValidationError, match=message):
        _binding(**{field: value})


def test_remote_collection_binding_requires_run_and_collection_identity() -> None:
    with pytest.raises(ValidationError, match="must match run"):
        _binding(execution_attempt_ref=_ref("other.run", "execution_attempt"))
    with pytest.raises(ValidationError, match="calculation or job identity"):
        _binding(calculation_ref=None)
