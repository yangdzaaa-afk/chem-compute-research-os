import json
import sqlite3
from pathlib import Path

import pytest
from chem_compute_campaign.research_decision import (
    MethodDecisionModel,
    ModelingDecisionModel,
    ParameterDecisionSetModel,
    ResearchDecisionPackageModel,
)
from chem_compute_core.durable_state import durable_state_payload_sha256

from chem_compute_ops import (
    DecisionAuthorityError,
    DecisionAuthorityResolver,
    SqliteDurableStateStore,
    decision_content_sha256,
)


def _payloads() -> dict[str, object]:
    root = Path(__file__).resolve().parents[3] / "fixtures" / "campaign"
    bundle = json.loads((root / "method_modeling_parameter_adsorption.json").read_text())[
        "payload"
    ]
    package = json.loads((root / "research_decision_package_adsorption.json").read_text())[
        "payload"
    ]
    return {
        "research_decision_package": ResearchDecisionPackageModel.model_validate(package),
        "method_decision": MethodDecisionModel.model_validate(bundle["method_decision"]),
        "modeling_decision": ModelingDecisionModel.model_validate(bundle["modeling_decision"]),
        "parameter_decision_set": ParameterDecisionSetModel.model_validate(
            bundle["parameter_decision_set"]
        ),
    }


def _resolver(tmp_path: Path) -> DecisionAuthorityResolver:
    return DecisionAuthorityResolver(
        store=SqliteDurableStateStore(database_path=tmp_path / "authority.sqlite3")
    )


def test_decision_authority_round_trip_binds_version_and_hash(tmp_path: Path) -> None:
    resolver = _resolver(tmp_path)
    decisions = _payloads()
    for kind, model in decisions.items():
        receipt = resolver.write_decision(
            decision_kind=kind,
            decision=model,
            version=1,
            issuer_ref="issuer.fixture",
            source_refs=[f"source:{kind}"],
        )
        assert receipt.record is not None
    package = decisions["research_decision_package"]
    assert package is not None
    payload = package.model_dump(mode="json")
    package_hash = decision_content_sha256(
        "research_decision_package", package.research_decision_package_id, 1, payload
    )
    record, restored, revision = resolver.resolve(
        decision_kind="research_decision_package",
        decision_ref=package.research_decision_package_id,
        version=1,
        expected_content_sha256=package_hash,
        model_type=ResearchDecisionPackageModel,
    )
    assert record.status == "active"
    assert restored == package
    assert revision == 1


def test_decision_authority_bundle_resolves_from_new_resolver_instance(
    tmp_path: Path,
) -> None:
    resolver = _resolver(tmp_path)
    decisions = _payloads()
    hashes: dict[str, str] = {}
    identity_fields = {
        "research_decision_package": "research_decision_package_id",
        "method_decision": "method_decision_id",
        "modeling_decision": "modeling_decision_id",
        "parameter_decision_set": "parameter_decision_set_id",
    }
    for kind, model in decisions.items():
        resolver.write_decision(
            decision_kind=kind,
            decision=model,
            version=1,
            issuer_ref="issuer.fixture",
            source_refs=[f"source:{kind}"],
        )
        ref = getattr(model, identity_fields[kind])
        hashes[kind] = decision_content_sha256(
            kind,
            ref,
            1,
            model.model_dump(mode="json"),
        )

    restored_resolver = _resolver(tmp_path)
    package = decisions["research_decision_package"]
    method = decisions["method_decision"]
    modeling = decisions["modeling_decision"]
    parameter = decisions["parameter_decision_set"]
    assert package is not None
    assert method is not None
    assert modeling is not None
    assert parameter is not None
    bundle = restored_resolver.resolve_decision_bundle(
        research_decision_package_ref=package.research_decision_package_id,
        research_decision_package_version=1,
        research_decision_package_sha256=hashes["research_decision_package"],
        method_decision_ref=method.method_decision_id,
        method_decision_version=1,
        method_decision_sha256=hashes["method_decision"],
        modeling_decision_ref=modeling.modeling_decision_id,
        modeling_decision_version=1,
        modeling_decision_sha256=hashes["modeling_decision"],
        parameter_decision_set_refs=[parameter.parameter_decision_set_id],
        parameter_decision_set_versions=[1],
        parameter_decision_set_sha256=[hashes["parameter_decision_set"]],
        research_decision_package_model=ResearchDecisionPackageModel,
        method_decision_model=MethodDecisionModel,
        modeling_decision_model=ModelingDecisionModel,
        parameter_decision_set_model=ParameterDecisionSetModel,
    )
    assert bundle["research_decision_package"]["model"] == package
    assert bundle["method_decision"]["model"] == method
    assert bundle["modeling_decision"]["model"] == modeling
    assert bundle["parameter_decision_sets"][0]["model"] == parameter
    assert bundle["research_decision_package"]["revision"] == 1


def test_decision_authority_bundle_rejects_parameter_list_length_drift(
    tmp_path: Path,
) -> None:
    resolver = _resolver(tmp_path)
    decisions = _payloads()
    package = decisions["research_decision_package"]
    method = decisions["method_decision"]
    modeling = decisions["modeling_decision"]
    parameter = decisions["parameter_decision_set"]
    assert package is not None
    assert method is not None
    assert modeling is not None
    assert parameter is not None
    with pytest.raises(DecisionAuthorityError, match="version count mismatch"):
        resolver.resolve_decision_bundle(
            research_decision_package_ref=package.research_decision_package_id,
            research_decision_package_version=1,
            research_decision_package_sha256="a" * 64,
            method_decision_ref=method.method_decision_id,
            method_decision_version=1,
            method_decision_sha256="b" * 64,
            modeling_decision_ref=modeling.modeling_decision_id,
            modeling_decision_version=1,
            modeling_decision_sha256="c" * 64,
            parameter_decision_set_refs=[parameter.parameter_decision_set_id],
            parameter_decision_set_versions=[],
            parameter_decision_set_sha256=["d" * 64],
            research_decision_package_model=ResearchDecisionPackageModel,
            method_decision_model=MethodDecisionModel,
            modeling_decision_model=ModelingDecisionModel,
            parameter_decision_set_model=ParameterDecisionSetModel,
        )


@pytest.mark.parametrize(
    ("mutation", "message"),
    [
        ("schema", "schema mismatch"),
        ("envelope_hash", "envelope hash mismatch"),
        ("record", "record is invalid"),
    ],
)
def test_decision_authority_rejects_tampered_persisted_record(
    tmp_path: Path,
    mutation: str,
    message: str,
) -> None:
    database_path = tmp_path / "authority.sqlite3"
    resolver = _resolver(tmp_path)
    method = _payloads()["method_decision"]
    resolver.write_decision(
        decision_kind="method_decision",
        decision=method,
        version=1,
        issuer_ref="issuer.fixture",
        source_refs=["source:method"],
    )
    with sqlite3.connect(database_path) as connection:
        row = connection.execute(
            "select payload_json from durable_state_records where scope = ? and entity_id = ?",
            ("decision_authority:method_decision", f"{method.method_decision_id}@v1"),
        ).fetchone()
    assert row is not None
    envelope = json.loads(row[0])
    schema_ref = "chem_compute_ops.decision_authority.v1"
    if mutation == "schema":
        schema_ref = "chem_compute_ops.decision_authority.tampered"
    elif mutation == "envelope_hash":
        envelope["object_sha256"] = "0" * 64
    else:
        envelope["object"]["content_sha256"] = "0" * 64
        envelope["object_sha256"] = durable_state_payload_sha256(envelope["object"])
    payload_json = json.dumps(envelope, sort_keys=True, separators=(",", ":"))
    payload_sha256 = durable_state_payload_sha256(envelope)
    with sqlite3.connect(database_path) as connection, connection:
        connection.execute(
            "update durable_state_records set schema_ref = ?, payload_json = ?, payload_sha256 = ? "
            "where scope = ? and entity_id = ?",
            (
                schema_ref,
                payload_json,
                payload_sha256,
                "decision_authority:method_decision",
                f"{method.method_decision_id}@v1",
            ),
        )
    with pytest.raises(DecisionAuthorityError, match=message):
        resolver.resolve(
            decision_kind="method_decision",
            decision_ref=method.method_decision_id,
            version=1,
            expected_content_sha256=decision_content_sha256(
                "method_decision",
                method.method_decision_id,
                1,
                method.model_dump(mode="json"),
            ),
            model_type=MethodDecisionModel,
        )


def test_decision_authority_rejects_missing_version_and_hash_mismatch(tmp_path: Path) -> None:
    resolver = _resolver(tmp_path)
    method = _payloads()["method_decision"]
    resolver.write_decision(
        decision_kind="method_decision",
        decision=method,
        version=2,
        issuer_ref="issuer.fixture",
        source_refs=["source:method"],
    )
    with pytest.raises(DecisionAuthorityError, match="missing"):
        resolver.resolve(
            decision_kind="method_decision",
            decision_ref=method.method_decision_id,
            version=1,
            expected_content_sha256="0" * 64,
            model_type=MethodDecisionModel,
        )
    with pytest.raises(DecisionAuthorityError, match="binding mismatch"):
        resolver.resolve(
            decision_kind="method_decision",
            decision_ref=method.method_decision_id,
            version=2,
            expected_content_sha256="0" * 64,
            model_type=MethodDecisionModel,
        )


def test_decision_authority_revocation_is_terminal(tmp_path: Path) -> None:
    resolver = _resolver(tmp_path)
    modeling = _payloads()["modeling_decision"]
    resolver.write_decision(
        decision_kind="modeling_decision",
        decision=modeling,
        version=1,
        issuer_ref="issuer.fixture",
        source_refs=["source:modeling"],
    )
    receipt = resolver.revoke(
        decision_kind="modeling_decision",
        decision_ref=modeling.modeling_decision_id,
        version=1,
        reason="fixture superseded",
        expected_store_revision=1,
    )
    assert receipt.record is not None
    with pytest.raises(DecisionAuthorityError, match="revoked"):
        resolver.resolve(
            decision_kind="modeling_decision",
            decision_ref=modeling.modeling_decision_id,
            version=1,
            expected_content_sha256=decision_content_sha256(
                "modeling_decision",
                modeling.modeling_decision_id,
                1,
                modeling.model_dump(mode="json"),
            ),
            model_type=ModelingDecisionModel,
        )
    with pytest.raises(DecisionAuthorityError, match="already revoked"):
        resolver.revoke(
            decision_kind="modeling_decision",
            decision_ref=modeling.modeling_decision_id,
            version=1,
            reason="second revoke",
            expected_store_revision=2,
        )


def test_decision_authority_bundle_rejects_cross_bound_package_refs(tmp_path: Path) -> None:
    resolver = _resolver(tmp_path)
    decisions = _payloads()
    hashes: dict[str, str] = {}
    for kind, model in decisions.items():
        resolver.write_decision(
            decision_kind=kind,
            decision=model,
            version=1,
            issuer_ref="issuer.fixture",
            source_refs=[f"source:{kind}"],
        )
        ref_field = {
            "research_decision_package": "research_decision_package_id",
            "method_decision": "method_decision_id",
            "modeling_decision": "modeling_decision_id",
            "parameter_decision_set": "parameter_decision_set_id",
        }[kind]
        hashes[kind] = decision_content_sha256(
            kind,
            getattr(model, ref_field),
            1,
            model.model_dump(mode="json"),
        )

    package = decisions["research_decision_package"]
    method = decisions["method_decision"]
    modeling = decisions["modeling_decision"]
    parameter = decisions["parameter_decision_set"]
    assert package is not None
    assert method is not None
    assert modeling is not None
    assert parameter is not None
    unrelated_method = method.model_copy(
        update={"method_decision_id": "method-decision:unrelated"}
    )
    resolver.write_decision(
        decision_kind="method_decision",
        decision=unrelated_method,
        version=1,
        issuer_ref="issuer.fixture",
        source_refs=["source:method:unrelated"],
    )
    unrelated_hash = decision_content_sha256(
        "method_decision",
        unrelated_method.method_decision_id,
        1,
        unrelated_method.model_dump(mode="json"),
    )
    with pytest.raises(DecisionAuthorityError, match="method ref mismatch"):
        resolver.resolve_decision_bundle(
            research_decision_package_ref=package.research_decision_package_id,
            research_decision_package_version=1,
            research_decision_package_sha256=hashes["research_decision_package"],
            method_decision_ref=unrelated_method.method_decision_id,
            method_decision_version=1,
            method_decision_sha256=unrelated_hash,
            modeling_decision_ref=modeling.modeling_decision_id,
            modeling_decision_version=1,
            modeling_decision_sha256=hashes["modeling_decision"],
            parameter_decision_set_refs=[parameter.parameter_decision_set_id],
            parameter_decision_set_versions=[1],
            parameter_decision_set_sha256=[hashes["parameter_decision_set"]],
            research_decision_package_model=ResearchDecisionPackageModel,
            method_decision_model=MethodDecisionModel,
            modeling_decision_model=ModelingDecisionModel,
            parameter_decision_set_model=ParameterDecisionSetModel,
        )


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("selected_workflow_ref", "workflow:unrelated", "workflow ref mismatch"),
        ("selected_workflow_type", "unrelated-workflow", "workflow type mismatch"),
    ],
)
def test_decision_authority_bundle_rejects_workflow_semantic_drift(
    tmp_path: Path,
    field: str,
    value: str,
    message: str,
) -> None:
    resolver = _resolver(tmp_path)
    decisions = _payloads()
    package = decisions["research_decision_package"]
    method = decisions["method_decision"]
    modeling = decisions["modeling_decision"]
    parameter = decisions["parameter_decision_set"]
    assert package is not None
    assert method is not None
    assert modeling is not None
    assert parameter is not None
    drifted_method = method.model_copy(update={field: value})
    stored = {
        "research_decision_package": package,
        "method_decision": drifted_method,
        "modeling_decision": modeling,
        "parameter_decision_set": parameter,
    }
    hashes: dict[str, str] = {}
    identity_fields = {
        "research_decision_package": "research_decision_package_id",
        "method_decision": "method_decision_id",
        "modeling_decision": "modeling_decision_id",
        "parameter_decision_set": "parameter_decision_set_id",
    }
    for kind, model in stored.items():
        resolver.write_decision(
            decision_kind=kind,
            decision=model,
            version=1,
            issuer_ref="issuer.fixture",
            source_refs=[f"source:{kind}"],
        )
        ref = getattr(model, identity_fields[kind])
        hashes[kind] = decision_content_sha256(
            kind,
            ref,
            1,
            model.model_dump(mode="json"),
        )
    with pytest.raises(DecisionAuthorityError, match=message):
        resolver.resolve_decision_bundle(
            research_decision_package_ref=package.research_decision_package_id,
            research_decision_package_version=1,
            research_decision_package_sha256=hashes["research_decision_package"],
            method_decision_ref=drifted_method.method_decision_id,
            method_decision_version=1,
            method_decision_sha256=hashes["method_decision"],
            modeling_decision_ref=modeling.modeling_decision_id,
            modeling_decision_version=1,
            modeling_decision_sha256=hashes["modeling_decision"],
            parameter_decision_set_refs=[parameter.parameter_decision_set_id],
            parameter_decision_set_versions=[1],
            parameter_decision_set_sha256=[hashes["parameter_decision_set"]],
            research_decision_package_model=ResearchDecisionPackageModel,
            method_decision_model=MethodDecisionModel,
            modeling_decision_model=ModelingDecisionModel,
            parameter_decision_set_model=ParameterDecisionSetModel,
        )
