"""Read-only snapshot acquisition and existing engine scientific monitoring ports."""
from __future__ import annotations

import contextlib
import hashlib
from datetime import datetime, timedelta, timezone
from pathlib import PurePosixPath

from chem_compute_vasp.scientific_monitor import PROFILE_ID as ADSORBATE_IDENTITY_PROFILE_ID
from chem_compute_vasp.scientific_monitor import (
    PROFILE_VERSION as ADSORBATE_IDENTITY_PROFILE_VERSION,
)
from chem_compute_vasp.scientific_monitor import (
    IntactAdsorbateMonitorProfile,
    observe_intact_adsorbate,
)
from chem_mcp_shared import JsonDict
from project_monitor_values import _json_bytes


def _apply_convergence_evidence(state: JsonDict, snapshot: JsonDict) -> None:
    from chem_compute_vasp.monitor_convergence import assess_monitor_convergence

    settings = state["settings"]
    results = {}
    for job_id in settings["job_ids"]:
        job = ((snapshot.get("jobs") or {}).get("lookup_by_job") or {}).get(job_id) or {}
        workdir = job.get("WorkDir")
        evidence = (snapshot.get("convergence_evidence") or {}).get(workdir) or {}
        result = {"status": "unknown", "blockers": ["exact_allocation_evidence_unavailable"]}
        started = None
        with contextlib.suppress(ValueError, TypeError):
            started = datetime.fromisoformat(str(job.get("StartTime") or "").replace("Z", "+00:00"))
            if started.tzinfo is None:
                offset = evidence.get("timezone_offset_seconds")
                started = started.replace(tzinfo=timezone(timedelta(seconds=offset))) if type(offset) is int else None
        mtime = evidence.get("outcar_mtime")
        if (
            workdir in settings.get("workdirs", []) and started is not None
            and isinstance(mtime, (float, int)) and mtime >= started.timestamp()
            and evidence.get("workdir") == workdir
        ):
            result = assess_monitor_convergence(
                evidence, identity=snapshot.get("scientific_classification"),
                require_identity=bool(settings.get("scientific_profile")),
            )
        result["allocation_epoch"] = job.get("allocation_epoch") or job.get("StartTime")
        results[job_id] = result
    snapshot["scientific_convergence"] = results
    state["scientific_convergence"] = results


def _snapshot_provider(arguments: JsonDict) -> JsonDict:
    if arguments.get("monitor_kind", "vasp") == "slurm":
        from servers.remote_slurm_monitor import remote_slurm_monitor_snapshot

        return remote_slurm_monitor_snapshot(arguments)
    from servers.remote_monitor_snapshot import remote_vasp_monitor_snapshot

    return remote_vasp_monitor_snapshot(arguments)


def _structure_evidence(
    snapshot: JsonDict,
    *,
    workdir: str,
    filename: str,
) -> tuple[str | None, bool, str | None]:
    expected_path = str(PurePosixPath(workdir) / filename)
    for item in snapshot.get("logs") or []:
        if not isinstance(item, dict) or item.get("logical_name") != filename:
            continue
        observation = item.get("path_observation")
        if not isinstance(observation, dict):
            continue
        requested = str(observation.get("requested_path") or "")
        if requested != expected_path:
            continue
        if observation.get("status") != "observed":
            return None, False, str(
                (observation.get("error") or {}).get("failure_class")
                or f"science_{filename.lower()}_not_observed"
            )
        return str(item.get("tail") or ""), bool(item.get("truncated")), None
    return None, False, f"science_{filename.lower()}_not_in_snapshot"


def _apply_scientific_profile(state: JsonDict, snapshot: JsonDict) -> None:
    raw_profile = (state.get("settings") or {}).get("scientific_profile")
    if not isinstance(raw_profile, dict):
        return
    try:
        profile = IntactAdsorbateMonitorProfile.model_validate(raw_profile)
    except Exception as exc:
        snapshot["scientific_classification"] = {
            "profile_id": ADSORBATE_IDENTITY_PROFILE_ID,
            "profile_version": ADSORBATE_IDENTITY_PROFILE_VERSION,
            "status": "unknown",
            "blocker": f"science_profile_invalid:{type(exc).__name__}",
            "can_promote_to_success": False,
        }
        return

    poscar_text, poscar_truncated, poscar_error = _structure_evidence(
        snapshot, workdir=profile.workdir, filename="POSCAR"
    )
    contcar_text, contcar_truncated, contcar_error = _structure_evidence(
        snapshot, workdir=profile.workdir, filename="CONTCAR"
    )
    profile_payload = profile.model_dump(mode="json")
    profile_sha256 = hashlib.sha256(_json_bytes(profile_payload)).hexdigest()
    state_profile = state.setdefault("scientific_monitoring", {})
    if state_profile.get("profile_sha256") != profile_sha256:
        state_profile.clear()
        state_profile.update(
            profile_sha256=profile_sha256,
            input_poscar_sha256=None,
            last_contcar_sha256=None,
            violation_consecutive_observations=0,
            active_episode_id=None,
            active_violation_bonds=None,
            confirmed_episode_id=None,
        )

    if poscar_error or contcar_error:
        classification = {
            "profile_id": profile.profile_id,
            "profile_version": profile.profile_version,
            "profile_sha256": profile_sha256,
            "workdir": profile.workdir,
            "status": "unknown",
            "blocker": poscar_error or contcar_error,
            "automatic_remote_action": "none",
            "evidence_refs": [item.model_dump(mode="json") for item in profile.evidence_refs],
            "can_promote_to_success": False,
        }
        if (poscar_error and poscar_error != "science_poscar_not_observed") or (
            contcar_error and contcar_error != "science_contcar_not_observed"
        ):
            classification["trigger"] = "evidence_unavailable"
        snapshot["scientific_classification"] = classification
        return

    classification = observe_intact_adsorbate(
        poscar_text=poscar_text,
        contcar_text=contcar_text,
        profile=profile,
        bound_poscar_sha256=state_profile.get("input_poscar_sha256"),
        poscar_truncated=poscar_truncated,
        contcar_truncated=contcar_truncated,
    )
    classification["profile_sha256"] = profile_sha256
    classification["confirm_observations"] = profile.confirm_observations
    classification["automatic_remote_action"] = "none"
    geometry_sha256 = classification.get("contcar_sha256")
    if classification.get("status") in {
        "intact_observed",
        "criterion_violated",
        "species_graph_changed",
    }:
        observed_poscar_sha256 = classification.get("poscar_sha256")
        if not state_profile.get("input_poscar_sha256"):
            state_profile["input_poscar_sha256"] = observed_poscar_sha256
        classification["bound_poscar_sha256"] = state_profile.get("input_poscar_sha256")
    if not geometry_sha256 or classification.get("status") not in {
        "intact_observed",
        "criterion_violated",
        "species_graph_changed",
    }:
        if classification.get("blocker") != "science_current_contcar_missing":
            classification["trigger"] = "evidence_unavailable"
        snapshot["scientific_classification"] = classification
        return

    unique_geometry = geometry_sha256 != state_profile.get("last_contcar_sha256")
    classification["unique_geometry_observation"] = unique_geometry
    if not unique_geometry:
        classification["violation_consecutive_observations"] = state_profile.get(
            "violation_consecutive_observations", 0
        )
        classification["episode_id"] = state_profile.get("active_episode_id")
        snapshot["scientific_classification"] = classification
        return
    state_profile["last_contcar_sha256"] = geometry_sha256

    if classification["status"] == "intact_observed":
        state_profile["violation_consecutive_observations"] = 0
        state_profile["active_episode_id"] = None
        state_profile["active_violation_bonds"] = None
        state_profile["confirmed_episode_id"] = None
        classification["violation_consecutive_observations"] = 0
        snapshot["scientific_classification"] = classification
        return

    violating_bonds = classification.get("violated_bonds") or []
    bond_key = [
        [int(item["atom_i"]), int(item["atom_j"])]
        for item in violating_bonds
        if isinstance(item, dict)
    ]
    graph = classification.get("species_graph")
    if classification.get("status") == "species_graph_changed" and isinstance(graph, dict):
        bond_key = [
            "graph",
            graph.get("initial_components"),
            graph.get("current_components"),
        ]
    if (
        state_profile.get("active_episode_id") is None
        or state_profile.get("active_violation_bonds") != bond_key
    ):
        episode_id = hashlib.sha256(
            f"{profile_sha256}|{geometry_sha256}|{bond_key}".encode()
        ).hexdigest()
        state_profile["active_episode_id"] = episode_id
        state_profile["active_violation_bonds"] = bond_key
        state_profile["violation_consecutive_observations"] = 0
        state_profile["confirmed_episode_id"] = None
        classification["trigger"] = "suspect"
    consecutive = int(state_profile.get("violation_consecutive_observations") or 0) + 1
    state_profile["violation_consecutive_observations"] = consecutive
    episode_id = str(state_profile.get("active_episode_id"))
    classification.update(
        episode_id=episode_id,
        violation_consecutive_observations=consecutive,
    )
    if (
        consecutive >= profile.confirm_observations
        and state_profile.get("confirmed_episode_id") != episode_id
    ):
        classification["trigger"] = "persistent_criterion_violation"
        state_profile["confirmed_episode_id"] = episode_id
    snapshot["scientific_classification"] = classification
