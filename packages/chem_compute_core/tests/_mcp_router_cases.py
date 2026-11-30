from __future__ import annotations

import base64
import hashlib
import importlib.util
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from _mcp_router_helpers import _persistent_router_decision_payloads, _router_authority_context
from chem_compute_core.contracts import scientific_decision_content_sha256

import chem_compute_core as core


@pytest.fixture(autouse=True)
def router_project_identity(monkeypatch, tmp_path: Path) -> None:
    project_root = tmp_path / "router-project"
    project_root.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_PROJECT_ROOT", str(project_root))


def expected_router_run_directory(
    project_root: Path,
    *,
    task_id: str,
    engine: str,
    task_family: str | None = None,
) -> Path:
    from project_layout import run_names

    arguments: dict[str, object] = {
        "project_root": str(project_root),
        "task_id": task_id,
        "engine": engine,
    }
    if task_family is not None:
        arguments["task_family"] = task_family
    name, _remote_name = run_names(arguments)
    return project_root / "03_计算" / f"{name}_01"


def router_stub_error(mcp_server, arguments, *, exception_type):
    tool = str(arguments.get("tool") or "")
    server = str(arguments.get("server") or "")
    outcome = {
        "requested_tool": tool,
        "canonical_tool": tool,
        "compatibility_alias_used": False,
        "handler_executed": True,
        "call_status": "error",
        "result_status": "failed",
        "payload": None,
        "error": mcp_server.canonical_mcp_error(
            code="handler_exception",
            message="The MCP tool handler raised an exception.",
            details={"exception_type": exception_type},
        ),
    }
    return mcp_server.mcp_invocation_envelope(
        outcome,
        server=server,
        requested_server=server,
        server_alias_used=None,
    )


def gaussian_probe_stdout(utilities, *, missing=(), gauss_exedir="/opt/gaussian/g16"):
    marker = "__CHEM_GAUSSIAN_PROBE__"
    lines = [f"{marker}|module_loaded|{gauss_exedir}"]
    for utility in utilities:
        if utility in missing:
            lines.append(f"{marker}|utility_missing|{utility}")
        else:
            lines.append(f"{marker}|utility_available|{utility}|/opt/gaussian/bin/{utility}")
    lines.append("__CHEM_GAUSSIAN_PROBE_DONE__")
    return "\n".join(lines) + "\n"


def write_router_authorization_ticket(
    path: Path,
    *,
    authorization_id: str,
    allowed_command: str,
    remote_scope: str,
    ticket_root: Path | None = None,
) -> Path:
    resolved_ticket_root = (ticket_root or path.parent).resolve()
    ticket_root_policy_id = (
        "authorization-ticket-root.v1:"
        + hashlib.sha256(os.path.normcase(str(resolved_ticket_root)).encode("utf-8")).hexdigest()[
            :16
        ]
    )
    path.write_text(
        "\n".join(
            [
                f"authorization_id: {authorization_id}",
                f"ticket_root: {resolved_ticket_root}",
                f"ticket_root_policy_id: {ticket_root_policy_id}",
                "purpose: fixture-only router authorization",
                "operator: assistant",
                "target: yzw-cluster",
                "resource_budget: max_nodes=1 max_ntasks=52 max_walltime=00:10:00",
                "walltime_budget: max_walltime=00:10:00",
                "allowed_commands:",
                f"- {allowed_command}",
                "expected_artifacts:",
                "- OUTCAR",
                "- OSZICAR",
                f"stop_condition: stop if path outside {remote_scope}",
                "created_at: '2026-07-20T00:00:00Z'",
                "expires_at: '2099-01-01T00:00:00Z'",
                "",
            ]
        ),
        encoding="utf-8",
    )
    return path


def create_router_project_lease(
    project_root: Path, *, remote_root: str, evidence_root: Path | None = None
) -> dict[str, object]:
    project_root.mkdir(parents=True, exist_ok=True)
    authorization = importlib.import_module("servers.authorization")
    resolved_evidence_root = evidence_root or project_root.parent / "evidence"
    resolved_evidence_root.mkdir(parents=True, exist_ok=True)
    return authorization.authorization_create_project_lease(
        {
            "project_root": str(project_root),
            "evidence_root": str(resolved_evidence_root),
            "target": "yzw-cluster",
            "remote_root": remote_root,
            "engines": ["gaussian"],
            "allowed_operations": ["submit", "collect"],
            "resource_budget": "max_nodes=1 max_ntasks=1",
            "walltime_budget": "max_walltime=00:10:00",
            "ttl_seconds": 3600,
        }
    )


class _RouterAuthorityFixture:
    def __init__(self, failure: str | None = None) -> None:
        self.failure = failure
        self.calls: list[dict[str, object]] = []
        self.store = object()

    def resolve(self, **kwargs):
        self.calls.append(kwargs)
        if self.failure:
            raise ValueError(self.failure)
        return (object(), object(), 1)


class _RouterTaskAuthorityFixture:
    def __init__(self, decision_resolver: _RouterAuthorityFixture) -> None:
        self.decision_resolver = decision_resolver
        self.store = decision_resolver.store

    def resolve_execution_context(self, context: dict[str, object]) -> dict[str, object]:
        for decision_kind in (
            "research_decision_package",
            "method_decision",
            "modeling_decision",
            "parameter_decision_set",
        ):
            self.decision_resolver.resolve(decision_kind=decision_kind)
        return {
            "decisions": [
                "research_decision_package",
                "method_decision",
                "modeling_decision",
                "parameter_decision_set",
            ],
            "task_center_admission_ref": context["task_center_admission_ref"],
            "task_graph_ref": context["task_graph_ref"],
            "task_node_ref": context["task_node_ref"],
            "state_center_snapshot_ref": context["state_center_snapshot_ref"],
            "state_center_snapshot_sha256": context["state_center_snapshot_sha256"],
        }


def _persistent_authority_models():
    from chem_compute_campaign.research_decision import (
        CampaignSpecModel,
        MethodDecisionModel,
        ModelingDecisionModel,
        ParameterDecisionSetModel,
        ResearchDecisionPackageModel,
    )
    from chem_compute_campaign.task_graph import ResearchDecisionTaskGraphModel

    from chem_compute_ops import PersistentExecutionAuthorityModels

    return PersistentExecutionAuthorityModels(
        research_decision_package=ResearchDecisionPackageModel,
        method_decision=MethodDecisionModel,
        modeling_decision=ModelingDecisionModel,
        parameter_decision_set=ParameterDecisionSetModel,
        campaign_spec=CampaignSpecModel,
        task_graph=ResearchDecisionTaskGraphModel,
    )


class _PersistentRouterDecisionResolver:
    def __init__(self, store: object) -> None:
        self.store = store

    def resolve_decision_bundle(self, **kwargs: object) -> dict[str, object]:
        payloads = _persistent_router_decision_payloads()
        return {
            "research_decision_package": {
                "record": SimpleNamespace(
                    decision_ref=kwargs["research_decision_package_ref"],
                    version=kwargs["research_decision_package_version"],
                    content_sha256=scientific_decision_content_sha256(
                        "research_decision_package",
                        "rdp-1",
                        1,
                        payloads["research_decision_package"],
                    ),
                    payload=payloads["research_decision_package"],
                ),
                "model": SimpleNamespace(
                    model_dump=lambda **dump_kwargs: {"research_decision_package_id": "rdp-1"}
                ),
            },
            "method_decision": {
                "record": SimpleNamespace(
                    decision_ref="method-1",
                    version=1,
                    content_sha256=scientific_decision_content_sha256(
                        "method_decision", "method-1", 1, payloads["method_decision"]
                    ),
                    payload=payloads["method_decision"],
                )
            },
            "modeling_decision": {
                "record": SimpleNamespace(
                    decision_ref="model-1",
                    version=1,
                    content_sha256=scientific_decision_content_sha256(
                        "modeling_decision", "model-1", 1, payloads["modeling_decision"]
                    ),
                    payload=payloads["modeling_decision"],
                )
            },
            "parameter_decision_sets": [
                {
                    "record": SimpleNamespace(
                        decision_ref="params-1",
                        version=1,
                        content_sha256=scientific_decision_content_sha256(
                            "parameter_decision_set",
                            "params-1",
                            1,
                            payloads["parameter_decision_set"],
                        ),
                        payload=payloads["parameter_decision_set"],
                    )
                }
            ],
        }


class _PersistentRouterTaskAuthority:
    def __init__(self, store: object, *, graph_id: str = "graph-1") -> None:
        self.store = store
        self.graph_id = graph_id

    def read_authority_snapshot(self, admission_id: str, **kwargs: object) -> object:
        context = _router_authority_context()
        return SimpleNamespace(
            admission=SimpleNamespace(
                admission_id=admission_id,
                research_decision_package_ref="rdp-1",
                task_node_refs=["node-1"],
                authorization_ticket_refs=["authorization.router.sqlite"],
            ),
            research_decision_package=SimpleNamespace(
                model_dump=lambda **dump_kwargs: {"research_decision_package_id": "rdp-1"}
            ),
            task_graph=SimpleNamespace(
                model_dump=lambda **dump_kwargs: {
                    "task_graph_id": self.graph_id,
                    "decision_authority_source": "durable_authority",
                    "research_decision_package_version": 1,
                    "research_decision_package_sha256": context["research_decision_package_sha256"],
                    "method_decision_ref": "method-1",
                    "method_decision_version": 1,
                    "method_decision_sha256": context["method_decision_sha256"],
                    "modeling_decision_ref": "model-1",
                    "modeling_decision_version": 1,
                    "modeling_decision_sha256": context["modeling_decision_sha256"],
                    "parameter_decision_set_refs": ["params-1"],
                    "parameter_decision_set_versions": [1],
                    "parameter_decision_set_sha256": context["parameter_decision_set_sha256"],
                    "nodes": [
                        {
                            "node_id": "node-1",
                            "node_type": "engine_task_plan",
                            "engine_family": "vasp",
                            "owner_package": "chem_compute_vasp",
                            "task_ref_id": "task-1",
                            "task_ref_type": "vasp_task",
                            "is_executable": True,
                            "research_decision_package_ref": "rdp-1",
                            "method_decision_ref": "method-1",
                            "modeling_decision_ref": "model-1",
                            "parameter_decision_set_refs": ["params-1"],
                        }
                    ],
                }
            ),
            revision=3,
            payload_sha256="e" * 64,
        )


def _persistent_router_resolver(*, graph_id: str = "graph-1"):
    from chem_compute_ops.persistent_task_authority import (
        PersistentExecutionAuthorityResolver,
        authority_snapshot_ref,
    )

    store = object()
    decision_resolver = _PersistentRouterDecisionResolver(store)
    task_authority = _PersistentRouterTaskAuthority(store, graph_id=graph_id)
    resolver = PersistentExecutionAuthorityResolver(
        decision_resolver=decision_resolver,
        task_authority=task_authority,
        models=_persistent_authority_models(),
    )
    context = _router_authority_context()
    context["state_center_snapshot_ref"] = authority_snapshot_ref("admission-1", 3)
    context["state_center_snapshot_sha256"] = "e" * 64
    return resolver, context


def _signed_collection_source_attestation_fixture() -> dict[str, object]:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    def ref(ref_id: str, ref_type: str) -> core.DomainRef:
        return core.DomainRef(ref_id=ref_id, ref_type=ref_type)

    binding = core.RemoteCollectionSourceBindingV1(
        project_ref=ref("project.fixture", "project"),
        task_ref=ref("task.fixture", "task"),
        run_ref=ref("run.fixture", "run"),
        execution_attempt_ref=ref("run.fixture", "execution_attempt"),
        calculation_ref=ref("calculation.fixture", "calculation"),
        runner_profile_ref="runner.fixture",
        runner_identity="runner-host.fixture",
        target="fixture-cluster",
        resolved_remote_workdir="/scratch/project/run",
        collection_request_ref=ref("request.fixture", "collection_request"),
        collection_package_ref=ref("package.fixture", "collection_package"),
        collection_result_sha256="a" * 64,
        manifest_sha256="b" * 64,
        artifacts=(
            core.RemoteCollectionArtifactV1(
                artifact_id="artifact.outcar",
                name="OUTCAR",
                role="raw_output",
                byte_size=1,
                sha256="c" * 64,
            ),
        ),
    )
    claims = core.RemoteCollectionSourceAttestationClaimsV1(
        binding=binding,
        issuer_authority_ref=ref("authority.fixture", "collection_source_authority"),
        issuer_key_id="ed25519." + "d" * 64,
        issued_at=datetime.now(UTC) - timedelta(seconds=1),
        expires_at=datetime.now(UTC) + timedelta(minutes=1),
    )
    private_key = Ed25519PrivateKey.generate()
    public_key = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    key_id = "ed25519." + hashlib.sha256(public_key).hexdigest()
    claims = claims.model_copy(update={"issuer_key_id": key_id})
    signature = private_key.sign(core.remote_collection_attestation_payload_bytes(claims))
    return core.RemoteCollectionSourceAttestationV1.issue(
        claims=claims,
        signature_b64=base64.b64encode(signature).decode("ascii"),
    ).model_dump(mode="json")


class _NonPrimitiveJobId:
    def __bool__(self) -> bool:
        pytest.fail("a scheduler job ID must be type-checked before truth testing")

    def __str__(self) -> str:
        return "looks-like-a-job"


def _original_project_collection_request(workdir: Path, task_id: str) -> dict[str, object]:
    return {
        "submission": {
            "request_id": f"submission.{task_id}",
            "submission_locator": str(workdir),
            "submission_ref": {
                "ref_id": f"input.{task_id}",
                "ref_type": "materialized_input_bundle",
            },
        },
        "operation": "collect",
        "artifact_names": ["OUTCAR"],
        "max_transfer_bytes": 1024,
        "execute": True,
    }


def _fake_original_project_source(
    project_root: Path,
    workdir: Path,
    task_id: str,
    *,
    target: str = "fixture-cluster",
    remote_workdir: str = "/scratch/fixture/run",
) -> SimpleNamespace:
    binding = SimpleNamespace(
        transport_target=target,
        remote_workdir=remote_workdir,
    )
    handle = SimpleNamespace(
        task_id=task_id,
        external_id="job-123",
        remote_execution_binding=binding,
    )
    native = SimpleNamespace(run_handle=handle)
    submission = SimpleNamespace(
        runner_result=native,
        saga=SimpleNamespace(task_key=task_id),
    )
    return SimpleNamespace(project_root=project_root, submission=submission)


def _fake_project_task_record(
    project_root: Path,
    workdir: Path,
    task_id: str,
    *,
    target: str = "fixture-cluster",
    remote_workdir: str = "/scratch/fixture/run",
    job_ids: list[str] | None = None,
    submission_uncertain: bool = False,
) -> dict[str, object]:
    return {
        "project_root": str(project_root.resolve()),
        "task_id": task_id,
        "context": {
            "engine": "vasp",
            "workdir": str(workdir.resolve()),
            "target": target,
            "remote_workdir": remote_workdir,
        },
        "job_ids": job_ids or ["job-123"],
        "submission_uncertain": submission_uncertain,
    }
