"""Bounded monitor trend, stall, and warning-notification contracts.

Trend and notification receipts cite observation windows and fingerprints.
They cannot release scientific claims or promote capability maturity.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from hashlib import sha256
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

MONITOR_TREND_CONTRACT_VERSION = "chem_compute_core.monitor_trend.v1"
_SHA256_PATTERN = "^[0-9a-f]{64}$"


class StallSeverity(StrEnum):
    NONE = "none"
    WATCH = "watch"
    STALLED = "stalled"


class WarningAction(StrEnum):
    SUPPRESS = "suppress"
    EMIT = "emit"
    RATE_LIMITED = "rate_limited"


class _FrozenModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class ObservationSample(_FrozenModel):
    observed_at: datetime
    observation_sha256: str = Field(pattern=_SHA256_PATTERN)
    progress_marker: str = Field(min_length=1)
    warning_codes: tuple[str, ...] = ()

    @field_validator("observation_sha256")
    @classmethod
    def normalize_sha(cls, value: str) -> str:
        return value.lower()


class SnapshotHistoryWindow(_FrozenModel):
    campaign_id: str = Field(min_length=1)
    task_key: str = Field(min_length=1)
    max_samples: int = Field(ge=2, le=128)
    samples: tuple[ObservationSample, ...] = ()

    @model_validator(mode="after")
    def validate_bounds(self) -> Self:
        if len(self.samples) > self.max_samples:
            raise ValueError("snapshot history exceeds max_samples")
        if len(self.samples) >= 2:
            for earlier, later in zip(self.samples, self.samples[1:], strict=False):
                if later.observed_at < earlier.observed_at:
                    raise ValueError("snapshot history must be time-ordered")
        return self


class StallDecision(_FrozenModel):
    campaign_id: str
    task_key: str
    severity: StallSeverity
    window_size: int = Field(ge=0)
    unchanged_progress_count: int = Field(ge=0)
    threshold: int = Field(ge=1)
    evidence_sha256: str = Field(pattern=_SHA256_PATTERN)
    reason: str = Field(min_length=1)


class WarningNotificationReceipt(_FrozenModel):
    campaign_id: str
    task_key: str
    fingerprint: str = Field(pattern=_SHA256_PATTERN)
    warning_code: str = Field(min_length=1)
    action: WarningAction
    observed_at: datetime
    window_seconds: int = Field(ge=1)
    prior_emit_count: int = Field(ge=0)
    citation_sha256: str = Field(pattern=_SHA256_PATTERN)


def append_observation(
    history: SnapshotHistoryWindow,
    sample: ObservationSample,
) -> SnapshotHistoryWindow:
    history = SnapshotHistoryWindow.model_validate(history.model_dump(mode="json"))
    sample = ObservationSample.model_validate(sample.model_dump(mode="json"))
    samples = list(history.samples)
    if samples and sample.observed_at < samples[-1].observed_at:
        raise ValueError("new observation is older than the latest sample")
    samples.append(sample)
    if len(samples) > history.max_samples:
        samples = samples[-history.max_samples :]
    return history.model_copy(update={"samples": tuple(samples)})


def evaluate_stall(
    history: SnapshotHistoryWindow,
    *,
    threshold: int,
) -> StallDecision:
    if threshold < 1:
        raise ValueError("stall threshold must be >= 1")
    history = SnapshotHistoryWindow.model_validate(history.model_dump(mode="json"))
    samples = history.samples
    unchanged = 0
    if len(samples) >= 2:
        latest = samples[-1].progress_marker
        for sample in reversed(samples):
            if sample.progress_marker == latest:
                unchanged += 1
            else:
                break
    if unchanged >= threshold:
        severity = StallSeverity.STALLED
        reason = f"progress marker unchanged for {unchanged} consecutive observations"
    elif unchanged >= max(2, threshold // 2):
        severity = StallSeverity.WATCH
        reason = f"progress marker unchanged for {unchanged} consecutive observations"
    else:
        severity = StallSeverity.NONE
        reason = "progress markers are advancing within the observation window"
    payload = {
        "campaign_id": history.campaign_id,
        "contract_version": MONITOR_TREND_CONTRACT_VERSION,
        "progress_markers": [sample.progress_marker for sample in samples],
        "severity": severity.value,
        "task_key": history.task_key,
        "threshold": threshold,
        "unchanged_progress_count": unchanged,
    }
    import json

    evidence = sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
            "utf-8"
        )
    ).hexdigest()
    return StallDecision(
        campaign_id=history.campaign_id,
        task_key=history.task_key,
        severity=severity,
        window_size=len(samples),
        unchanged_progress_count=unchanged,
        threshold=threshold,
        evidence_sha256=evidence,
        reason=reason,
    )


def warning_fingerprint(
    *,
    campaign_id: str,
    task_key: str,
    warning_code: str,
    source_observation_sha256: str,
) -> str:
    import json

    payload = {
        "campaign_id": campaign_id,
        "contract_version": MONITOR_TREND_CONTRACT_VERSION,
        "source_observation_sha256": source_observation_sha256.lower(),
        "task_key": task_key,
        "warning_code": warning_code,
    }
    return sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
            "utf-8"
        )
    ).hexdigest()


def decide_warning_notification(
    *,
    campaign_id: str,
    task_key: str,
    warning_code: str,
    observed_at: datetime,
    source_observation_sha256: str,
    prior_emits: tuple[datetime, ...],
    window_seconds: int,
    max_emits_in_window: int,
) -> WarningNotificationReceipt:
    if window_seconds < 1 or max_emits_in_window < 1:
        raise ValueError("notification window bounds must be positive")
    fingerprint = warning_fingerprint(
        campaign_id=campaign_id,
        task_key=task_key,
        warning_code=warning_code,
        source_observation_sha256=source_observation_sha256,
    )
    recent = tuple(
        stamp for stamp in prior_emits if (observed_at - stamp).total_seconds() <= window_seconds
    )
    if len(recent) >= max_emits_in_window:
        action = WarningAction.RATE_LIMITED
    elif any(stamp == observed_at for stamp in prior_emits):
        action = WarningAction.SUPPRESS
    else:
        action = WarningAction.EMIT
    import json

    citation = sha256(
        json.dumps(
            {
                "action": action.value,
                "fingerprint": fingerprint,
                "observed_at": observed_at.isoformat(),
                "prior_emit_count": len(recent),
                "warning_code": warning_code,
                "window_seconds": window_seconds,
            },
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
        ).encode("utf-8")
    ).hexdigest()
    return WarningNotificationReceipt(
        campaign_id=campaign_id,
        task_key=task_key,
        fingerprint=fingerprint,
        warning_code=warning_code,
        action=action,
        observed_at=observed_at,
        window_seconds=window_seconds,
        prior_emit_count=len(recent),
        citation_sha256=citation,
    )
