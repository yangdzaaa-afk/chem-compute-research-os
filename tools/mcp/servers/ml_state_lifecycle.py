"""Current project read authority on accepted fixed-state history.

The application supplies a trusted read-only reader over its original adapter
journal. Saved acceptance binds identity, never current permission. This module
does not issue tickets, execute commands, stage or download files.
"""

from __future__ import annotations

import glob
import re
from collections.abc import Callable, Mapping, Sequence

from chem_compute_campaign._runner_adapter_state import AdapterRunEntry
from chem_compute_core.authorization import (
    AuthorizationTicketModel,
    build_compute_authorization_from_ticket,
)
from chem_compute_core.contracts import ArtifactReceipt, ComputeAuthorization, RunHandle
from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from chem_compute_core.queue_consumer import QueueTaskSpec
from chem_compute_ops.remote_artifact_bytes import artifact_bytes_command
from chem_compute_ops.remote_artifact_manifest import artifact_manifest_command
from chem_compute_ops.ssh_slurm_runner import slurm_observation_commands

from servers import authorization as auth
from servers.ml_state_dispatch import (
    _COLLECT_FILES,
    PublishedVaspStateRunConfiguration,
    fixed_vasp_collection_package,
)

_OPERATIONS = {"run.observe": "observe", "run.collect": "collect"}


def _accepted_source(handle, *, spec, config, reader, project_root):
    raw = reader(handle.model_copy(deep=True))
    if not isinstance(raw, AdapterRunEntry):
        raise ValueError("accepted adapter context model required")
    entry = AdapterRunEntry.model_validate_json(raw.model_dump_json())
    if (
        spec is None
        or config is None
        or spec.engine_family != "vasp"
        or entry.result is None
        or entry.result.run_handle is None
        or entry.materialized_dispatch_sha256 is None
        or entry.authorization_binding is None
        or entry.dispatch_request is None
        or sha(entry.result.run_handle.model_dump(mode="json"))
        != sha(handle.model_dump(mode="json"))
        or not re.fullmatch(r"[1-9][0-9]*", handle.external_id or "")
        or handle.runner_profile_id != spec.runner_profile_ref
        or entry.request.remote_execution_binding is None
        or handle.remote_execution_binding is None
        or sha(entry.request.remote_execution_binding.model_dump(mode="json"))
        != sha(config.remote_execution_binding.model_dump(mode="json"))
        or sha(handle.remote_execution_binding.model_dump(mode="json"))
        != sha(config.remote_execution_binding.model_dump(mode="json"))
        or auth.resolve_project_root(config.project_root) != auth.resolve_project_root(project_root)
        or sha(entry.collection_package.model_dump(mode="json"))
        != sha(
            fixed_vasp_collection_package(entry.dispatch_request, config).model_dump(mode="json")
        )
        or entry.request.canonical_execution_context is not None
    ):
        raise ValueError("accepted fixed-state source, handle or collection plan mismatch")
    entry.authorization_binding.verify_source(spec)
    entry.authorization_binding.verify_source(entry.dispatch_request)
    return entry


class ProjectLeaseFixedStateLifecycleAuthorizationResolver:
    """Narrow one current project operation to a complete accepted source.

    Unlike submit admission, observing an already accepted job allocates no
    CPU/node/GPU time. Collection must fit current storage limits and the exact
    original file/byte plan. An old submit lease can expire without renewing it.
    The saved remote binding keeps its original submit authorization reference.
    Each call requires independent current observe/collect authority.

    Repeated source and ticket observations detect drift, not an atomic lock
    across stores and a later remote read. Reader authenticity, live backend
    behavior and actual byte transfer require separate evidence.
    """

    def __init__(
        self,
        *,
        task_specs: Sequence[QueueTaskSpec],
        configurations: Mapping[str, PublishedVaspStateRunConfiguration],
        accepted_context_reader: Callable[[RunHandle], AdapterRunEntry],
        authorization_context: Mapping[str, str],
        ticket_paths: Mapping[str, str],
    ):
        if not callable(accepted_context_reader):
            raise ValueError("trusted accepted context reader required")
        self._specs = {
            s.task_id: QueueTaskSpec.model_validate_json(s.model_dump_json()) for s in task_specs
        }
        if (
            not self._specs
            or len(self._specs) != len(task_specs)
            or set(self._specs) != set(configurations)
        ):
            raise ValueError("complete original specs and configurations required")
        self._configs = {
            k: PublishedVaspStateRunConfiguration.model_validate_json(v.model_dump_json())
            for k, v in configurations.items()
        }
        self._context = dict(authorization_context)
        if (
            not {"project_root", "evidence_root"}.issubset(self._context)
            or set(self._context) - set(auth.authorization_context_schema())
            or not all(type(v) is str and v.strip() for v in self._context.values())
        ):
            raise ValueError("explicit project and evidence context required")
        self._paths = dict(ticket_paths)
        if (
            not self._paths
            or set(self._paths) - set(_OPERATIONS)
            or not all(type(v) is str and v.strip() for v in self._paths.values())
        ):
            raise ValueError("explicit observe/collect internal ticket paths required")
        self._reader = accepted_context_reader

    def _read_source(self, handle):
        return _accepted_source(
            handle,
            spec=self._specs.get(handle.task_id),
            config=self._configs.get(handle.task_id),
            reader=self._reader,
            project_root=self._context["project_root"],
        )

    def __call__(self, handle: RunHandle, action: str) -> ComputeAuthorization:
        return self._resolve(handle, action)

    def for_artifact_bytes(
        self, handle: RunHandle, *, filename: str, artifact: ArtifactReceipt
    ) -> ComputeAuthorization:
        """Narrow current authority to an explicit original byte-read command.

        The trusted application selects artifact from its original saved collection.
        The runner independently verifies that collection and requires this exact
        hash/size command before any transport. Manifest tickets cannot satisfy it.
        """
        checked = ArtifactReceipt.model_validate_json(artifact.model_dump_json())
        if sha(checked.model_dump(mode="json")) != sha(artifact.model_dump(mode="json")):
            raise ValueError("byte-read artifact JSON identity changed")
        return self._resolve(handle, "run.collect", byte_artifact=(filename, checked))

    def _resolve(self, handle, action, *, byte_artifact=None):
        if action not in self._paths:
            raise ValueError("current lifecycle action not configured")
        handle = RunHandle.model_validate_json(handle.model_dump_json())
        with auth.project_authorization_scope(self._context["project_root"], read_only=True):
            entry = self._read_source(handle)
            source_hash = sha(entry.model_dump(mode="json"))
            path = self._paths[action]
            ticket, lease, lease_path, observed = auth.read_current_project_operation_ticket(
                self._context, path
            )
            operation = _OPERATIONS[action]
            scope = auth.validate_project_operation_projection(
                ticket,
                lease,
                project_root=self._context["project_root"],
                action=action,
                operation=operation,
                engine="vasp",
            )
            binding = handle.remote_execution_binding
            if handle.runner_profile_id not in scope["runner_profile_refs"]:
                raise ValueError("current runner profile not authorized")
            checked = auth.validate_project_lease_scope(
                {**self._context, "lease_path": str(lease_path)},
                target=binding.transport_target,
                engine="vasp",
                operation=operation,
                remote_paths=[binding.remote_workdir],
            )
            if checked.get("status") != "authorized":
                raise ValueError("current project lifecycle scope denied")
            files = list(_COLLECT_FILES) if action == "run.collect" else []
            if action == "run.observe":
                commands = [" ".join(c) for c in slurm_observation_commands(handle)]
            else:
                if byte_artifact is None:
                    size = entry.collection_package.max_transfer_bytes
                else:
                    filename, artifact = byte_artifact
                    if (
                        filename not in _COLLECT_FILES
                        or filename not in entry.collection_package.expected_required_files
                        or artifact.producing_run_id != handle.run_id
                        or artifact.role != entry.collection_package.artifact_role_plan[filename]
                        or artifact.byte_size > entry.collection_package.max_transfer_bytes
                    ):
                        raise ValueError("original byte-read artifact scope mismatch")
                    files = [filename]
                    size = artifact.byte_size
                if size > scope["resource_limits"]["max_storage_gb"] * 1024**3:
                    raise ValueError("collection exceeds current project storage limit")
                allowed_files = lease.get("expected_artifacts")
                if (
                    type(allowed_files) is not list
                    or any(type(v) is not str for v in allowed_files)
                    or ("*" not in allowed_files and not set(files).issubset(allowed_files))
                ):
                    raise ValueError("current project collection artifacts not authorized")
                commands = [
                    " ".join(
                        artifact_manifest_command(
                            files, entry.collection_package.max_transfer_bytes
                        )
                        if byte_artifact is None
                        else artifact_bytes_command(
                            filename, expected_sha256=artifact.sha256, byte_size=artifact.byte_size
                        )
                    )
                ]
            expected_id = auth.project_operation_ticket_id(
                lease_id=lease["authorization_id"],
                lease_sha256=ticket["project_lease_sha256"],
                action=action,
                operation=operation,
                target=binding.transport_target,
                remote_paths=[binding.remote_workdir],
                expected_artifacts=files,
                command_candidates=commands,
                resource_limits=(
                    lease.get("resource_limits")
                    if ticket.get("engine") == "vasp"
                    and ticket.get("operation") in {"submit", "rerun"}
                    else None
                ),
            )
            if (
                ticket.get("authorization_id") != expected_id
                or ticket.get("target") != binding.transport_target
                or ticket.get("remote_paths") != [binding.remote_workdir]
                or ticket.get("expected_artifacts") != files
                or ticket.get("allowed_commands")
                != auth.project_operation_allowed_commands(
                    action=action,
                    operation=operation,
                    command_candidates=commands,
                )
            ):
                raise ValueError(
                    "current ticket exact run commands, paths or artifact scope mismatch"
                )
            projected = AuthorizationTicketModel(
                authorization_ticket_id=expected_id,
                approval_decision_ref="project_lease:"
                + lease["authorization_id"]
                + ":"
                + ticket["project_lease_sha256"],
                side_effect_level="P3",
                allowed_actions=[action],
                runner_profile_refs=[handle.runner_profile_id],
                # The fixed manifest Python program contains [] and *. Escape
                # literal argv text for the original runner's fnmatch contract.
                allowed_commands=[glob.escape(c) for c in commands],
                resource_limits={
                    **scope["resource_limits"],
                    "plugins": ["vasp.default", "ops.ssh_slurm"],
                },
                target_environment="cluster:" + binding.transport_target,
                stop_conditions=[lease["stop_condition"]],
                expires_at=ticket["expires_at"],
            )
            if sha(self._read_source(handle).model_dump(mode="json")) != source_hash:
                raise ValueError("accepted source changed during current authority resolution")
            if auth.read_current_project_operation_ticket(self._context, path)[3] != observed:
                raise ValueError("current lifecycle authority changed during resolution")
            return build_compute_authorization_from_ticket(
                projected,
                operator="campaign_queue_orchestrator",
                purpose=action + " accepted fixed VASP state " + handle.task_id,
            )
