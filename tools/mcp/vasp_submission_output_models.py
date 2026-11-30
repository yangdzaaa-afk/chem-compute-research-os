"""Stable types shared by VASP submission bootstrap and output recovery."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from chem_compute_core.contracts import ComputeAuthorization
from chem_compute_vasp.submission_service import VaspSubmissionResult

from chem_compute_ops import SshSlurmRunner, SshSlurmTransportProfile


class VaspSubmissionBootstrapError(RuntimeError):
    def __init__(self, blocker: str) -> None:
        super().__init__(blocker)
        self.blocker = blocker


@dataclass(frozen=True)
class VaspSubmissionOutputSource:
    submission: VaspSubmissionResult
    authorization: ComputeAuthorization
    runner: SshSlurmRunner
    source_sha256: str
    project_root: Path | None = None
    state_database: Path | None = None
    evidence_root: Path | None = None


@dataclass(frozen=True)
class NoOutputTransport:
    transport_profile: SshSlurmTransportProfile

    def run(self, *args: object, **kwargs: object) -> None:
        raise VaspSubmissionBootstrapError("vasp_materialized_source_transport_forbidden")
