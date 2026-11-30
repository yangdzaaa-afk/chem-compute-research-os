"""Interpret declared GROMACS source identities and artifact observations."""

from __future__ import annotations

import posixpath
import re

from chem_compute_core.runtime_support import JsonDict

from chem_compute_md.gromacs_request_plan import _SAFE_BASENAME_RE


def _gromacs_analysis_input_identity(stdout: str, *, plan: JsonDict) -> JsonDict:
    """Accept exactly one matching before/after identity for every actual input."""
    roles = {"source"}
    if plan.get("analysis_kind") in {"msd", "rdf"}:
        roles.add("tpr")
    if plan.get("analysis_index_path"):
        roles.add("index")
    observed: dict[tuple[str, str], JsonDict] = {}
    for line in stdout.splitlines():
        if not line.startswith("CHEM_MD_INPUT"):
            continue
        match = re.fullmatch(
            r"CHEM_MD_INPUT (before|after) (source|tpr|index) ([a-f0-9]{64}) ([0-9]{1,20})", line
        )
        if match is None:
            return {}
        phase, role, digest, size = match.groups()
        key = (phase, role)
        if role not in roles or key in observed or int(size) <= 0:
            return {}
        observed[key] = {"sha256": digest, "bytes": int(size)}
    if set(observed) != {(phase, role) for phase in ("before", "after") for role in roles}:
        return {}
    if any(observed["before", role] != observed["after", role] for role in roles):
        return {}
    return {role: observed["before", role] for role in sorted(roles)}


def _parse_gromacs_artifact_manifest(stdout: str, *, remote_workdir: str) -> list[JsonDict]:
    artifacts: list[JsonDict] = []
    for line in stdout.splitlines():
        fields = line.split(None, 1)
        if len(fields) != 2 or not re.fullmatch(r"[0-9a-fA-F]{64}", fields[0]):
            continue
        name = fields[1].strip()
        if not _SAFE_BASENAME_RE.fullmatch(name):
            continue
        artifacts.append(
            {
                "name": name,
                "remote_path": posixpath.join(remote_workdir, name),
                "remote_sha256": fields[0].lower(),
            }
        )
    return artifacts


def _parse_job_id(stdout: str) -> str | None:
    match = re.search(r"JOB_ID=([0-9]+(?:_[0-9]+)?)", stdout)
    return match.group(1) if match else None


def _gromacs_scientific_warnings() -> list[str]:
    return [
        "trajectory_sampling_not_qualified",
        "thermodynamic_convergence_not_evaluated",
        "diffusion_or_other_observable_not_claim_ready",
    ]
