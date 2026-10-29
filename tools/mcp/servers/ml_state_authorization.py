"""Read-only current project authority for explicitly configured fixed states.

This application resolver consumes tickets from the existing project issuer.
It never issues authority, stages files or runs a tool. Configurations and
original specs come from the trusted application, never from task payloads.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime

import yaml
from chem_compute_campaign.ml_state_plan import MlStateResources
from chem_compute_core.authorization import AuthorizationTicketModel
from chem_compute_core.contracts import DomainRef
from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from chem_compute_core.queue_consumer import QueueTaskSpec
from chem_compute_core.queue_operation_authority import QueueTaskAuthorizationBinding

from servers import authorization as auth
from servers.ml_state_dispatch import (
    _COLLECT_FILES,
    PublishedVaspStateRunConfiguration,
    fixed_vasp_submission_command,
)

_ACTION = "submit_canonical_vasp_task"


class ProjectLeaseFixedStateAuthorizationResolver:
    """Recheck a current lease/internal ticket and narrow it to original tasks.

    One internal submit ticket must exactly cover the configured commands,
    paths and output files. Old text-only leases continue their original daily
    paths, but cannot grant this route's GPU/storage/profile permissions.
    Resource caps conservatively cover sums across the complete bound group;
    this does not account for other project jobs or enforce scheduler quotas.
    P2 describes the local queue/dispatch projection. Actual remote run.submit
    remains subject to the materializer and runner's independent execution
    gates. No observe, collect, cancel, transfer or enqueue authority is inferred.

    Re-reading catches changes during resolution; it is not an atomic lock over
    external authorization files and subsequent queue/runner side effects.
    """

    def __init__(
        self,
        *,
        task_specs: Sequence[QueueTaskSpec],
        configurations: Mapping[str, PublishedVaspStateRunConfiguration],
        authorization_context: Mapping[str, str],
        ticket_path: str,
    ):
        self._specs = tuple(
            QueueTaskSpec.model_validate_json(s.model_dump_json()) for s in task_specs
        )
        ids = [s.task_id for s in self._specs]
        if not ids or len(ids) != len(set(ids)) or set(ids) != set(configurations):
            raise ValueError("explicit original tasks and matching run configurations required")
        if any(s.engine_family != "vasp" for s in self._specs):
            raise ValueError("only original fixed VASP states are supported")
        self._configs = {
            k: PublishedVaspStateRunConfiguration.model_validate_json(v.model_dump_json())
            for k, v in configurations.items()
        }
        self._context = dict(authorization_context)
        if (
            set(self._context) - set(auth.authorization_context_schema())
            or not all(type(v) is str and v.strip() for v in self._context.values())
            or not {"project_root", "evidence_root"}.issubset(self._context)
        ):
            raise ValueError("explicit project and external evidence context required")
        self._ticket_path = ticket_path

    def __call__(self, ref: DomainRef) -> QueueTaskAuthorizationBinding:
        if not any(
            sha(ref.model_dump(mode="json")) == sha(s.authorization_ref.model_dump(mode="json"))
            for s in self._specs
        ):
            raise ValueError("unknown original queue authorization source")
        with auth.project_authorization_scope(self._context["project_root"], read_only=True):
            return self._resolve()

    def _read(self):
        path, root, _policy, ticket = auth.resolve_bound_ticket(
            {**self._context, "ticket_path": self._ticket_path}
        )
        ticket_bytes = path.read_bytes()
        if sha(yaml.safe_load(ticket_bytes)) != sha(ticket):
            raise ValueError("internal ticket changed during read")
        lease_path, _root, _policy, lease = auth._resolve_project_lease(
            {
                **self._context,
                "ticket_root": str(root),
                "lease_path": ticket.get("project_lease_path"),
            }
        )
        lease_bytes = lease_path.read_bytes()
        if sha(yaml.safe_load(lease_bytes)) != sha(lease):
            raise ValueError("project lease changed during read")
        if hashlib.sha256(lease_bytes).hexdigest() != ticket.get("project_lease_sha256"):
            raise ValueError("current project lease differs from original internal ticket")
        return ticket, lease, lease_path, (ticket_bytes, lease_bytes)

    def _resolve(self):
        ticket, lease, lease_path, observed = self._read()
        scope = auth.validate_project_execution_limits(lease)
        if set(scope) != {"resource_limits", "runner_profile_refs"}:
            raise ValueError("explicit project resource and runner limits required")
        limits, profiles = scope["resource_limits"], scope["runner_profile_refs"]
        project = auth.resolve_project_root(self._context["project_root"])
        now = datetime.now(UTC)
        for record in (lease, ticket):
            created = auth.parse_timestamp(str(record.get("created_at") or ""))
            expires = auth.parse_timestamp(str(record.get("expires_at") or ""))
            if (
                created is None
                or expires is None
                or created.tzinfo is None
                or expires.tzinfo is None
                or not created <= now < expires
            ):
                raise ValueError("current authorization timestamps invalid")
        if auth.parse_timestamp(ticket["expires_at"]) > auth.parse_timestamp(lease["expires_at"]):
            raise ValueError("internal ticket outlives project authorization")
        if (
            lease.get("schema_version") != auth.PROJECT_LEASE_VERSION
            or ticket.get("schema_version") != "chem.compute.internal-operation-ticket.v1"
            or ticket.get("status") != "authorized"
            or ticket.get("revoked_at")
            or ticket.get("engine") != "vasp"
            or ticket.get("operation") != "submit"
            or ticket.get("allowed_actions") != [_ACTION, "submit"]
            or ticket.get("project_lease_id") != lease.get("authorization_id")
            or ticket.get("project_root") != str(project)
            or not isinstance(lease.get("stop_condition"), str)
            or not lease["stop_condition"].strip()
        ):
            raise ValueError("internal submit authority identity or scope invalid")
        for name in (
            "resource_budget",
            "max_concurrent_nodes",
            "walltime_budget",
            "stop_condition",
            "operator",
            "expires_at",
        ):
            if sha({name: ticket.get(name)}) != sha({name: lease.get(name)}):
                raise ValueError("internal authority differs from current parent: " + name)
        commands, paths, targets = set(), set(), set()
        totals = dict.fromkeys(limits, 0)
        for spec in self._specs:
            config = self._configs[spec.task_id]
            binding = config.remote_execution_binding
            if (
                auth.resolve_project_root(config.project_root) != project
                or spec.runner_profile_ref not in profiles
                or binding.runner_profile_ref != spec.runner_profile_ref
                or binding.authorization_ref != ticket.get("authorization_id")
            ):
                raise ValueError("configured project, profile or current authority mismatch")
            resources = MlStateResources.model_validate_json(json.dumps(spec.resource_hints))
            if resources.max_cpus < resources.max_nodes or any(
                getattr(resources, n) > limits[n] for n in limits
            ):
                raise ValueError("fixed state exceeds explicit project resource limits")
            for name in totals:
                totals[name] += getattr(resources, name)
            legacy = auth.evaluate_resource_scope(
                lease,
                {
                    "nodes": resources.max_nodes,
                    "ntasks": resources.max_cpus,
                    "walltime": f"{resources.max_walltime_minutes // 60:02}:{resources.max_walltime_minutes % 60:02}:00",
                },
            )
            if legacy["blockers"]:
                raise ValueError("fixed state exceeds original project text budget")
            if config.max_transfer_bytes > limits["max_storage_gb"] * 1024**3:
                raise ValueError("collection exceeds explicit project storage limits")
            checked = auth.validate_project_lease_scope(
                {**self._context, "lease_path": str(lease_path)},
                target=binding.transport_target,
                engine="vasp",
                operation="submit",
                remote_paths=[binding.remote_workdir],
            )
            if checked.get("status") != "authorized":
                raise ValueError("current project submit scope denied")
            command = " ".join(fixed_vasp_submission_command(resources, config))
            if any(c in command for c in "*?["):
                raise ValueError("exact submit commands cannot contain glob metacharacters")
            commands.add(command)
            paths.add(binding.remote_workdir)
            targets.add(binding.transport_target)
        if any(totals[n] > limits[n] for n in totals):
            raise ValueError("bound state group exceeds explicit project resource limits")
        legacy_totals = auth.evaluate_resource_scope(
            lease,
            {
                "nodes": totals["max_nodes"],
                "ntasks": totals["max_cpus"],
                "walltime": f"{totals['max_walltime_minutes'] // 60:02}:{totals['max_walltime_minutes'] % 60:02}:00",
            },
        )
        concurrent_nodes = legacy_totals["limits"]["max_concurrent_nodes"]
        if legacy_totals["blockers"] or (
            concurrent_nodes is not None and totals["max_nodes"] > concurrent_nodes
        ):
            raise ValueError("bound state group exceeds original project text or node budget")
        if len(targets) != 1 or ticket.get("target") not in targets:
            raise ValueError("internal ticket target differs from configured execution")
        expected_id = auth.project_operation_ticket_id(
            lease_id=lease["authorization_id"],
            lease_sha256=ticket["project_lease_sha256"],
            action=_ACTION,
            operation="submit",
            target=ticket["target"],
            remote_paths=sorted(paths),
            expected_artifacts=list(_COLLECT_FILES),
            command_candidates=sorted(commands),
        )
        allowed_artifacts = lease.get("expected_artifacts")
        if (
            type(allowed_artifacts) is not list
            or any(type(v) is not str for v in allowed_artifacts)
            or (
                "*" not in allowed_artifacts and not set(_COLLECT_FILES).issubset(allowed_artifacts)
            )
            or ticket.get("authorization_id") != expected_id
            or ticket.get("remote_paths") != sorted(paths)
            or ticket.get("expected_artifacts") != list(_COLLECT_FILES)
            or ticket.get("allowed_commands")
            != auth.project_operation_allowed_commands(
                action=_ACTION, operation="submit", command_candidates=commands
            )
        ):
            raise ValueError(
                "internal ticket exact commands, paths or artifacts differ from original issuer"
            )
        current = QueueTaskAuthorizationBinding(
            task_specs=self._specs,
            ticket=AuthorizationTicketModel(
                authorization_ticket_id=expected_id,
                approval_decision_ref="project_lease:"
                + lease["authorization_id"]
                + ":"
                + ticket["project_lease_sha256"],
                side_effect_level="P2",
                allowed_actions=["queue.dispatch", "runner.dispatch", "run.submit"],
                runner_profile_refs=sorted({s.runner_profile_ref for s in self._specs}),
                allowed_commands=sorted(commands),
                resource_limits={**limits, "plugins": ["vasp.default", "ops.ssh_slurm"]},
                target_environment="cluster:" + ticket["target"],
                stop_conditions=[lease["stop_condition"]],
                expires_at=ticket["expires_at"],
            ),
        )
        if self._read()[3] != observed:
            raise ValueError("current authorization changed during resolution")
        # Frozen outer models can still contain mutable nested data.
        return QueueTaskAuthorizationBinding.model_validate_json(current.model_dump_json())
