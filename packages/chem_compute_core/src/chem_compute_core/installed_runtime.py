"""Installed Chem MCP freshness, alias retirement, and automation discovery.

These contracts compare source-backed catalogs to installed snapshots and bind
automation heartbeats to campaign-ledger active tasks. They do not execute live
cluster mutations or promote capabilities.
"""

from __future__ import annotations

import json
from datetime import datetime
from enum import StrEnum
from hashlib import sha256
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

INSTALLED_RUNTIME_CONTRACT_VERSION = "chem_compute_core.installed_runtime.v1"
_SHA256_PATTERN = "^[0-9a-f]{64}$"


class AliasRetirementState(StrEnum):
    CANONICAL = "canonical"
    DEPRECATED = "deprecated"
    RETIRED = "retired"


class RuntimeFreshnessStatus(StrEnum):
    MATCH = "match"
    STALE = "stale"
    MISSING = "missing"
    DRIFT = "drift"


class _FrozenModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class ToolCatalogEntry(_FrozenModel):
    canonical_name: str = Field(min_length=1)
    aliases: tuple[str, ...] = ()
    alias_status: AliasRetirementState = AliasRetirementState.DEPRECATED
    input_schema_sha256: str = Field(pattern=_SHA256_PATTERN)

    @field_validator("input_schema_sha256")
    @classmethod
    def normalize_sha(cls, value: str) -> str:
        return value.lower()

    @model_validator(mode="after")
    def validate_aliases(self) -> Self:
        if self.canonical_name in self.aliases:
            raise ValueError("canonical name cannot also be listed as an alias")
        if len(self.aliases) != len(set(self.aliases)):
            raise ValueError("aliases must be unique")
        return self


class RuntimeCatalogSnapshot(_FrozenModel):
    source: str = Field(min_length=1)
    commit: str = Field(min_length=7)
    observed_at: datetime
    tools: tuple[ToolCatalogEntry, ...]

    @model_validator(mode="after")
    def validate_tools(self) -> Self:
        names = [tool.canonical_name for tool in self.tools]
        if len(names) != len(set(names)):
            raise ValueError("canonical tool names must be unique")
        return self


class RuntimeFreshnessReport(_FrozenModel):
    contract_version: str = INSTALLED_RUNTIME_CONTRACT_VERSION
    status: RuntimeFreshnessStatus
    source_catalog_sha256: str = Field(pattern=_SHA256_PATTERN)
    installed_catalog_sha256: str = Field(pattern=_SHA256_PATTERN)
    missing_canonical_tools: tuple[str, ...] = ()
    drifted_tools: tuple[str, ...] = ()
    retired_aliases_still_primary: tuple[str, ...] = ()
    blockers: tuple[str, ...] = ()
    live_validation_performed: bool = False
    capability_promoted: bool = False

    @model_validator(mode="after")
    def forbid_live_promotion(self) -> Self:
        if self.live_validation_performed or self.capability_promoted:
            raise ValueError("freshness report cannot claim live validation or promotion")
        return self


class AutomationHeartbeatRequest(_FrozenModel):
    automation_id: str = Field(min_length=1)
    observed_at: datetime
    active_task_keys: tuple[str, ...] = ()
    ledger_active_task_keys: tuple[str, ...] = ()
    source_commit: str = Field(min_length=7)


class AutomationHeartbeatReceipt(_FrozenModel):
    contract_version: str = INSTALLED_RUNTIME_CONTRACT_VERSION
    automation_id: str
    status: str
    discovered_task_keys: tuple[str, ...] = ()
    unknown_task_keys: tuple[str, ...] = ()
    missing_ledger_task_keys: tuple[str, ...] = ()
    blockers: tuple[str, ...] = ()
    uses_authoritative_ledger: bool = True
    live_cluster_action: bool = False

    @model_validator(mode="after")
    def forbid_cluster_action(self) -> Self:
        if self.live_cluster_action:
            raise ValueError("heartbeat receipt cannot perform live cluster actions")
        return self


def catalog_sha256(snapshot: RuntimeCatalogSnapshot) -> str:
    payload = snapshot.model_dump(mode="json")
    return sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
            "utf-8"
        )
    ).hexdigest()


def compare_runtime_catalogs(
    *,
    source: RuntimeCatalogSnapshot,
    installed: RuntimeCatalogSnapshot,
) -> RuntimeFreshnessReport:
    source = RuntimeCatalogSnapshot.model_validate(source.model_dump(mode="json"))
    installed = RuntimeCatalogSnapshot.model_validate(installed.model_dump(mode="json"))
    source_map = {tool.canonical_name: tool for tool in source.tools}
    installed_map = {tool.canonical_name: tool for tool in installed.tools}
    missing = tuple(sorted(set(source_map) - set(installed_map)))
    drifted = tuple(
        sorted(
            name
            for name, tool in source_map.items()
            if name in installed_map
            and (
                tool.input_schema_sha256 != installed_map[name].input_schema_sha256
                or set(tool.aliases) != set(installed_map[name].aliases)
                or tool.alias_status != installed_map[name].alias_status
            )
        )
    )
    retired_still_primary = tuple(
        sorted(
            name
            for name, tool in installed_map.items()
            if tool.alias_status is AliasRetirementState.RETIRED
            and name in {alias for entry in installed.tools for alias in entry.aliases}
        )
    )
    blockers: list[str] = []
    if missing:
        blockers.append("installed_catalog_missing_canonical_tools")
    if drifted:
        blockers.append("installed_catalog_schema_or_alias_drift")
    if retired_still_primary:
        blockers.append("retired_aliases_still_primary")
    if source.commit != installed.commit:
        blockers.append("installed_commit_mismatch")

    if not blockers:
        status = RuntimeFreshnessStatus.MATCH
    elif missing and not installed.tools:
        status = RuntimeFreshnessStatus.MISSING
    elif missing or drifted or retired_still_primary:
        status = (
            RuntimeFreshnessStatus.DRIFT
            if drifted or retired_still_primary
            else RuntimeFreshnessStatus.STALE
        )
    else:
        status = RuntimeFreshnessStatus.STALE

    return RuntimeFreshnessReport(
        status=status,
        source_catalog_sha256=catalog_sha256(source),
        installed_catalog_sha256=catalog_sha256(installed),
        missing_canonical_tools=missing,
        drifted_tools=drifted,
        retired_aliases_still_primary=retired_still_primary,
        blockers=tuple(blockers),
        live_validation_performed=False,
        capability_promoted=False,
    )


def evaluate_automation_heartbeat(
    request: AutomationHeartbeatRequest,
) -> AutomationHeartbeatReceipt:
    request = AutomationHeartbeatRequest.model_validate(request.model_dump(mode="json"))
    active = set(request.active_task_keys)
    ledger = set(request.ledger_active_task_keys)
    unknown = tuple(sorted(active - ledger))
    missing = tuple(sorted(ledger - active))
    blockers: list[str] = []
    if unknown:
        blockers.append("automation_references_unknown_tasks")
    if missing:
        blockers.append("automation_missing_ledger_active_tasks")
    status = "aligned" if not blockers else "blocked"
    return AutomationHeartbeatReceipt(
        automation_id=request.automation_id,
        status=status,
        discovered_task_keys=tuple(sorted(active & ledger)),
        unknown_task_keys=unknown,
        missing_ledger_task_keys=missing,
        blockers=tuple(blockers),
        uses_authoritative_ledger=True,
        live_cluster_action=False,
    )
