"""Read-only application materializer for published fixed VASP queue states.

Configure this object explicitly on the durable campaign adapter. It is not an
MCP execution tool, staging service, authority issuer or remote verifier. The
application supplies an independently obtained staging manifest/binding and a
trusted, pinned submission script; hashes do not authenticate their issuer.
"""

from __future__ import annotations

import json
import math
import re
import shlex
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Literal

from chem_compute_campaign.ml_state_plan import MlStateResources
from chem_compute_core._queue_authorization import LocalOperationAuthorization
from chem_compute_core.authorization import build_compute_authorization_from_ticket
from chem_compute_core.contracts import (
    ArtifactRole,
    CollectionPackage,
    ComputeAuthorization,
    DomainRef,
    ExecutionPackage,
    MaterializedInputBundle,
    MaterializedInputFile,
    RemoteExecutionBindingV1,
    RunnerSubmitRequest,
)
from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    execution_mode_scope,
)
from chem_compute_core.queue_operation_authority import QueueTaskAuthorizationBinding
from chem_compute_core.runner_dispatcher import RunnerSubmissionRejectedError
from chem_compute_core.submission_gate import SubmissionInputManifest
from pydantic import BaseModel, ConfigDict, Field

from chem_compute_core import (
    QueueTaskState,
    RunnerDispatchMaterialization,
    RunnerDispatchRequest,
    read_sqlite_queue_tasks,
    runner_dispatch_request_sha256,
)
from servers.ml_queue_admission import _queue_path
from servers.ml_state_collection import (
    _restore_published_state_inputs,
    _verify_file,
    _verify_published_state_inputs,
)
from servers.vasp_daily_publication import _project_path

_COLLECT_FILES = ("POSCAR", "INCAR", "KPOINTS", "POTCAR", "OUTCAR", "vasprun.xml", "CONTCAR")
_MAX_SCRIPT_BYTES = 1024 * 1024


class PublishedVaspStateRunConfiguration(BaseModel):
    """Current application configuration, never loaded from a queue payload.

    The script is trusted executable configuration. Its scientific launcher,
    environment and backend limits still require independent runner validation.
    No final-input research approval is required for these daily modes.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    project_root: str = Field(min_length=1)
    publication_binding_path: str = Field(min_length=1)
    publication_binding_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    artifact_read_root: str | None = None
    execution_mode: Literal["assist", "reproducible"]
    submission_script_path: str = Field(min_length=1)
    submission_script_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    partition: str = Field(pattern=r"^[A-Za-z0-9_][A-Za-z0-9_.-]*$")
    staged_manifest: SubmissionInputManifest
    remote_execution_binding: RemoteExecutionBindingV1
    max_transfer_bytes: int = Field(gt=0, strict=True)


def fixed_vasp_submission_command(
    resources, config: PublishedVaspStateRunConfiguration
) -> list[str]:
    """One exact scheduler descriptor shared by materialization and authorization."""
    if not isinstance(resources, MlStateResources):
        resources = MlStateResources.model_validate_json(json.dumps(resources))
    return [
        "sbatch",
        f"--chdir={config.remote_execution_binding.remote_workdir}",
        f"--nodes={resources.max_nodes}",
        f"--ntasks={resources.max_cpus}",
        "--cpus-per-task=1",
        f"--time={resources.max_walltime_minutes}",
        f"--gpus={resources.max_gpus}",
        f"--partition={config.partition}",
        Path(config.submission_script_path).name,
    ]


def fixed_vasp_collection_package(
    request: RunnerDispatchRequest, config: PublishedVaspStateRunConfiguration
) -> CollectionPackage:
    """Original complete collection plan shared with accepted-run validation."""
    binding = config.remote_execution_binding
    return CollectionPackage(
        collection_package_id="vasp-state-collection." + runner_dispatch_request_sha256(request),
        execution_attempt_ref=DomainRef(ref_type="run", ref_id=request.task_id),
        source_locations=["ssh://" + binding.transport_target + binding.remote_workdir],
        artifact_role_plan={
            n: ArtifactRole.INPUT
            if n in {"POSCAR", "INCAR", "KPOINTS", "POTCAR"}
            else ArtifactRole.RAW_OUTPUT
            for n in _COLLECT_FILES
        },
        sensitive_scan_required=True,
        max_transfer_bytes=config.max_transfer_bytes,
        expected_required_files=list(_COLLECT_FILES),
        missing_file_policy="block_collection",
    )


def _observe_claim(context, request):
    _queue_path(context.project, str(context.database))
    records = read_sqlite_queue_tasks(
        database_path=context.database, task_ids=[s.task_id for s in context.expected]
    )
    if [r.spec for r in records] != list(context.expected):
        raise ValueError("committed state group differs from current queue specs")
    task = next(r for r in records if r.spec.task_id == request.task_id)
    spec = task.spec
    if (
        task.state != QueueTaskState.READY
        or task.run_id is not None
        or task.dispatch_claim_id != request.dispatch_claim_id
        or sha(spec.model_dump(mode="json")) != request.queue_task_spec_sha256
        or request.engine_family != "vasp"
        or request.campaign_id != spec.campaign_id
        or request.engine_family != spec.engine_family
        or request.runner_profile_ref != spec.runner_profile_ref
        or request.authorization_ref != spec.authorization_ref
        or request.decision_package_ref != spec.decision_package_ref
        or request.task_payload != spec.task_payload
        or request.resource_hints != spec.resource_hints
        or request.evidence_refs != spec.evidence_refs
    ):
        raise ValueError("published state original dispatch or current claim mismatch")
    return task


def _restore_fixed_vasp_state_sources(config, task_id, mode):
    """Recheck the original publication and pinned script without claiming a task."""
    context = _restore_published_state_inputs(
        config.model_dump(
            mode="json",
            include={
                "project_root",
                "publication_binding_path",
                "publication_binding_sha256",
                "artifact_read_root",
            },
        ),
        task_id,
    )
    files = _verify_published_state_inputs(context, mode)
    script = _project_path(context.project, config.submission_script_path)
    if (
        script.parent != context.workdir
        or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*\.sh", script.name)
        or not script.is_file()
        or script.stat().st_size > _MAX_SCRIPT_BYTES
    ):
        raise ValueError("submission script must be a bounded pinned publication child")
    script_size = script.stat().st_size
    _verify_file(context.project, script, config.submission_script_sha256, script_size)
    files[script.name] = (config.submission_script_sha256, script_size)
    return context, files, script, script_size


class PublishedVaspStateMaterializer:
    """Bind current explicit runtime configuration to an unchanged queued source.

    The trusted resolver may return an explicit QueueTaskAuthorizationBinding
    for distinct current authority; its ticket must authorize runner.dispatch
    in this configured remote target. ComputeAuthorization is projected by the
    existing core helper, then independently checked for actual run.submit.
    A plain ComputeAuthorization retains the original exact reference rule.
    """

    def __init__(
        self,
        *,
        configurations: Mapping[str, PublishedVaspStateRunConfiguration],
        authorization_resolver: Callable[
            [DomainRef], ComputeAuthorization | QueueTaskAuthorizationBinding
        ],
    ):
        if not configurations or not callable(authorization_resolver):
            raise ValueError("explicit configurations and current authorization resolver required")
        self._configurations = {
            task: PublishedVaspStateRunConfiguration.model_validate_json(value.model_dump_json())
            for task, value in configurations.items()
        }
        self._authorization_resolver = authorization_resolver

    def materialize_dispatch(self, request: RunnerDispatchRequest) -> RunnerDispatchMaterialization:
        # This whole operation is read-only. A known rejection can release the
        # queue claim; an arbitrary exception after submit must never do so.
        try:
            return self._materialize(request)
        except (OSError, KeyError, ValueError, TypeError, OverflowError, StopIteration) as exc:
            raise RunnerSubmissionRejectedError(
                "published VASP state materialization: " + str(exc)
            ) from exc

    def _materialize(self, request):
        request = RunnerDispatchRequest.model_validate_json(request.model_dump_json())
        digest = runner_dispatch_request_sha256(request)
        config = PublishedVaspStateRunConfiguration.model_validate_json(
            self._configurations[request.task_id].model_dump_json()
        )
        mode = ExecutionMode(config.execution_mode)
        if active_execution_mode() not in {None, mode}:
            raise ValueError("current execution mode differs from configured daily mode")
        with execution_mode_scope(mode):
            return self._build(request, config, mode, digest)

    def _build(self, request, config, mode, digest):
        context, files, script, script_size = _restore_fixed_vasp_state_sources(
            config, request.task_id, mode
        )
        _observe_claim(context, request)
        binding, manifest = config.remote_execution_binding, config.staged_manifest
        if (
            binding.runner_profile_ref != request.runner_profile_ref
            or binding.namespace != manifest.namespace
            or binding.staged_manifest_sha256 != manifest.content_sha256
            or {f.label: f.sha256 for f in manifest.files} != {n: d for n, (d, _) in files.items()}
            or manifest.structure_sha256 != files["POSCAR"][0]
            or manifest.script_sha256 != config.submission_script_sha256
            or manifest.restart_sha256 is not None
        ):
            raise ValueError("explicit staged manifest or remote execution binding mismatch")
        resources = MlStateResources.model_validate_json(json.dumps(request.resource_hints))
        if resources.max_cpus < resources.max_nodes:
            raise ValueError("task CPU budget must cover all requested nodes")
        if (
            max(sum(size for _, size in files.values()), config.max_transfer_bytes)
            > resources.max_storage_gb * 1024**3
        ):
            raise ValueError("fixed-state input or collection exceeds task storage budget")
        if config.max_transfer_bytes < sum(files[n][1] for n in _COLLECT_FILES[:4]):
            raise ValueError("collection budget cannot cover the four required input files")
        command = fixed_vasp_submission_command(resources, config)
        authority = self._authorization_resolver(request.authorization_ref.model_copy(deep=True))
        authority_binding = None
        expected_authority_id = request.authorization_ref.ref_id
        if isinstance(authority, QueueTaskAuthorizationBinding):
            authority_binding = QueueTaskAuthorizationBinding.model_validate_json(
                authority.model_dump_json()
            )
            LocalOperationAuthorization(
                skip_authorization=False,
                authorization_ticket_resolver=lambda ref: authority_binding,
                target_environment="cluster:" + binding.transport_target,
            ).authorize(request, action="runner.dispatch")
            authority = build_compute_authorization_from_ticket(
                authority_binding.ticket,
                operator="campaign_queue_orchestrator",
                purpose="Submit published fixed VASP state " + request.task_id,
            )
            expected_authority_id = authority_binding.ticket.authorization_ticket_id
        if not isinstance(authority, ComputeAuthorization):
            raise ValueError("current compute authorization type invalid")
        authority = ComputeAuthorization.model_validate_json(authority.model_dump_json())
        if (
            authority.authorization_id != expected_authority_id
            or binding.authorization_ref != expected_authority_id
            or authority.authorization_ticket_ref != authority.authorization_id
            or authority.expires_at <= datetime.now(UTC)
            or request.runner_profile_ref not in authority.allowed_runner_profiles
            or "vasp.default" not in authority.allowed_plugins
            or "ops.ssh_slurm" not in authority.allowed_plugins
            or "run.submit" not in authority.allowed_actions
            or authority.target_environment != "cluster:" + binding.transport_target
            or not authority.stop_conditions
            or not math.isfinite(authority.max_storage_gb)
            or not any(
                fnmatchcase(" ".join(command), pattern) for pattern in authority.allowed_commands
            )
            or any(
                getattr(resources, k) > getattr(authority, k) for k in type(resources).model_fields
            )
            or sum(size for _, size in files.values()) > authority.max_storage_gb * 1024**3
            or config.max_transfer_bytes > authority.max_storage_gb * 1024**3
        ):
            raise ValueError(
                "current compute authorization identity, action or resource budget mismatch"
            )
        # The authority resolver is an application callback: repeat the source,
        # byte and claim observations afterwards before returning anything runnable.
        _observe_claim(context, request)
        if files != {
            **_verify_published_state_inputs(context, mode),
            script.name: (config.submission_script_sha256, script_size),
        }:
            raise ValueError("publication changed during authorization resolution")
        _verify_file(context.project, script, config.submission_script_sha256, script_size)
        _observe_claim(context, request)
        spec = context.selected
        source_ref = DomainRef(
            ref_type="published_vasp_state",
            ref_id="ml.state-input-publication." + config.publication_binding_sha256,
        )
        package = ExecutionPackage(
            execution_package_id="vasp-state-execution." + digest,
            mission_ref=DomainRef(ref_type="campaign", ref_id=spec.campaign_id),
            task_graph_ref=DomainRef(ref_type="task_graph", ref_id=spec.graph_id),
            node_ref=DomainRef(ref_type="task_node", ref_id=spec.node_id),
            capability_ref=DomainRef(ref_type="capability", ref_id="vasp.fixed_candidate_state"),
            engine_or_provider_ref=DomainRef(ref_type="engine_plugin", ref_id="vasp.default"),
            authorization_ticket_ref=authority.ref(),
            materialized_input_refs=[source_ref, binding.staged_ref],
            runner_profile_ref=request.runner_profile_ref,
            command_or_submission_descriptor=shlex.join(command),
            expected_artifact_roles=[ArtifactRole.RAW_OUTPUT, ArtifactRole.INPUT],
            collect_policy="collect_fixed_vasp_inputs_and_energy_outputs",
            failure_policy="retain_unknown_submission_and_require_fresh_collection",
        )
        return RunnerDispatchMaterialization(
            dispatch_request_sha256=digest,
            authorization_binding=authority_binding,
            submit_request=RunnerSubmitRequest(
                request_id="submit_req." + request.task_id,
                execution_package=package,
                input_bundle=MaterializedInputBundle(
                    task_id=request.task_id,
                    workdir=Path(binding.remote_workdir),
                    artifact_refs=[
                        source_ref.ref_id,
                        binding.staged_ref.ref_id,
                        manifest.manifest_id,
                    ],
                    command_preview=command,
                    file_manifest=[
                        MaterializedInputFile(
                            relative_path=name,
                            role="published_input",
                            description="Pinned published or application-configured staged input.",
                            write_mode="read_only_verified",
                            would_write=False,
                        )
                        for name in files
                    ],
                ),
                authorization=authority,
                runner_profile_id=request.runner_profile_ref,
                remote_execution_binding=binding,
            ),
            collection_package=fixed_vasp_collection_package(request, config),
        )
