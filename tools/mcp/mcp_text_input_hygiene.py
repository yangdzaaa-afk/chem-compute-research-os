"""Scoped input text inspection and existing LF normalization."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from chem_compute_core.text_hygiene import (
    RESULT_OR_BINARY_NAMES,
    RESULT_OR_BINARY_SUFFIXES,
    TEXT_INPUT_NAMES,
    TEXT_INPUT_SUFFIXES,
    UTF8_BOM,
    TextHygienePolicy,
    normalize_text_inputs_in_workdir,
    scan_text_inputs_in_workdir,
)
from chem_mcp_shared import JsonDict
from mcp_execution_ports import run_remote_process as run_remote_process
from mcp_operation_values import local_command_path as local_command_path
from mcp_operation_values import normalize_remote_target as normalize_remote_target
from mcp_operation_values import optional_string as optional_string
from mcp_operation_values import quote_linux as quote_linux


def chem_compute_text_input_hygiene(arguments: JsonDict) -> JsonDict:
    mode = optional_string(arguments.get("mode")) or "preflight"
    if mode not in {"preflight", "submit"}:
        return {
            "status": "failed",
            "failure_class": "invalid_mode",
            "mode": mode,
            "allowed_modes": ["preflight", "submit"],
            "can_promote_to_success": False,
        }
    backend = str(arguments.get("backend") or "local").lower()
    policy = TextHygienePolicy(
        max_file_bytes=int(arguments.get("max_file_bytes") or 16 * 1024 * 1024),
        preflight_issue_status=optional_string(arguments.get("preflight_issue_status")) or "BLOCK",
        treat_potcar_as_text_input=bool(arguments.get("treat_potcar_as_text_input")),
    )
    if backend in {"remote", "ssh", "slurm", "remote-slurm", "remote_slurm"}:
        return chem_compute_remote_text_input_hygiene(
            arguments,
            mode=mode,
            policy=policy,
        )
    workdir = Path(str(arguments["workdir"]))
    result = (
        scan_text_inputs_in_workdir(workdir, policy=policy)
        if mode == "preflight"
        else normalize_text_inputs_in_workdir(workdir, mode="submit", policy=policy)
    )
    payload = result.to_dict()
    payload["can_promote_to_success"] = False
    return payload


def chem_compute_remote_text_input_hygiene(
    arguments: JsonDict,
    *,
    mode: str,
    policy: TextHygienePolicy,
) -> JsonDict:
    target = normalize_remote_target(optional_string(arguments.get("target")))
    workdir = str(arguments["workdir"])
    timeout_seconds = int(arguments.get("timeout_seconds") or 120)
    side_effect_level = "P3_remote_read" if mode == "preflight" else "P4_remote_file_write"
    remote_command = build_remote_text_input_hygiene_command(
        workdir=workdir,
        mode=mode,
        policy=policy,
    )
    if bool(arguments.get("dry_run")):
        return {
            "status": "dry_run",
            "backend": "remote",
            "target": target,
            "workdir": workdir,
            "mode": mode,
            "side_effect_level": side_effect_level,
            "command_preview": [local_command_path("ssh"), target, remote_command],
            "can_promote_to_success": False,
        }

    execution = run_remote_process(
        target=target,
        remote_command=remote_command,
        timeout_seconds=timeout_seconds,
        expected_outputs=[],
        tool_id="chem-text-input-hygiene",
        side_effect_level=side_effect_level,
    )
    if execution.get("status") != "completed":
        return {
            "status": "failed",
            "failure_class": "remote_text_hygiene_failed",
            "backend": "remote",
            "target": target,
            "workdir": workdir,
            "mode": mode,
            "execution": execution,
            "can_promote_to_success": False,
        }
    try:
        payload = json.loads(str(execution.get("stdout") or "{}").strip())
    except json.JSONDecodeError:
        return {
            "status": "failed",
            "failure_class": "remote_text_hygiene_json_parse_failed",
            "backend": "remote",
            "target": target,
            "workdir": workdir,
            "mode": mode,
            "execution": execution,
            "can_promote_to_success": False,
        }
    payload["backend"] = "remote"
    payload["target"] = target
    payload["side_effect_level"] = side_effect_level
    payload["execution"] = {
        "status": execution.get("status"),
        "exit_code": execution.get("exit_code"),
        "duration_seconds": execution.get("duration_seconds"),
    }
    payload["can_promote_to_success"] = False
    return payload


def build_remote_text_input_hygiene_command(
    *,
    workdir: str,
    mode: str,
    policy: TextHygienePolicy,
) -> str:
    script = remote_text_input_hygiene_python_script(policy)
    env = " ".join(
        [
            f"CHEM_TEXT_HYGIENE_WORKDIR={quote_linux(workdir)}",
            f"CHEM_TEXT_HYGIENE_MODE={quote_linux(mode)}",
        ]
    )
    return f"{env} python3 - <<'PY'\n{script}\nPY"


def remote_text_input_hygiene_python_script(policy: TextHygienePolicy) -> str:
    return f"""
import json
import os
from datetime import datetime, timezone

TEXT_INPUT_NAMES = set({json.dumps(sorted(TEXT_INPUT_NAMES))})
TEXT_INPUT_SUFFIXES = set({json.dumps(sorted(TEXT_INPUT_SUFFIXES))})
RESULT_OR_BINARY_NAMES = set({json.dumps(sorted(RESULT_OR_BINARY_NAMES))})
RESULT_OR_BINARY_SUFFIXES = set({json.dumps(sorted(RESULT_OR_BINARY_SUFFIXES))})
UTF8_BOM = {UTF8_BOM!r}
MAX_FILE_BYTES = {int(policy.max_file_bytes)}
PREFLIGHT_ISSUE_STATUS = {policy.preflight_issue_status!r}
TREAT_POTCAR_AS_TEXT_INPUT = {bool(policy.treat_potcar_as_text_input)!r}


def utc_timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def role_for(path):
    name = os.path.basename(path)
    suffix = os.path.splitext(name)[1].lower()
    if name in RESULT_OR_BINARY_NAMES or suffix in RESULT_OR_BINARY_SUFFIXES:
        return None
    if name == "POTCAR" and not TREAT_POTCAR_AS_TEXT_INPUT:
        return None
    if name in {{"INCAR", "KPOINTS", "POSCAR"}}:
        return "vasp:" + name.lower()
    if name == "POTCAR":
        return "vasp:potcar_text_input"
    if suffix in {{".gjf", ".com"}}:
        return "gaussian:input"
    if suffix == ".inp":
        return "generic_quantum:input"
    if suffix == ".in":
        return "qe_or_lammps:input"
    if suffix in {{".sh", ".sbatch", ".pbs"}}:
        return "scheduler:script"
    if name in {{"control", "input"}}:
        return "xtb_crest:text_input"
    if suffix == ".data":
        return "lammps:data"
    if suffix in {{".mdp", ".ndx", ".top", ".itp"}}:
        return "gromacs:text_input"
    if suffix in {{".json", ".yaml", ".yml", ".csv", ".md", ".txt"}}:
        return "metadata:text"
    if suffix in TEXT_INPUT_SUFFIXES or name in TEXT_INPUT_NAMES:
        return "generic:text_input"
    return None


def is_probably_binary(data):
    if b"\\x00" in data:
        return True
    if not data:
        return False
    sample = data[:4096]
    control_bytes = sum(1 for byte in sample if byte < 9 or 14 <= byte < 32)
    return control_bytes / min(len(data), 4096) > 0.05


def findings_for(path, role, data):
    name = os.path.basename(path)
    findings = []
    if data.startswith(UTF8_BOM):
        findings.append({{
            "file_name": name,
            "path": path,
            "role": role,
            "issue": "utf8_bom",
            "severity": PREFLIGHT_ISSUE_STATUS,
            "action": "remove_utf8_bom",
        }})
    if b"\\r\\n" in data or b"\\r" in data.replace(b"\\r\\n", b""):
        findings.append({{
            "file_name": name,
            "path": path,
            "role": role,
            "issue": "crlf",
            "severity": PREFLIGHT_ISSUE_STATUS,
            "action": "normalize_lf",
        }})
    try:
        data[len(UTF8_BOM) if data.startswith(UTF8_BOM) else 0:].decode("utf-8")
    except UnicodeDecodeError:
        findings.append({{
            "file_name": name,
            "path": path,
            "role": role,
            "issue": "utf8_decode_error",
            "severity": PREFLIGHT_ISSUE_STATUS,
            "action": "manual_review",
        }})
    return findings


def normalize_bytes(path, role, data, file_findings):
    rewritten = data
    records = []
    timestamp = utc_timestamp()
    issues = {{finding["issue"] for finding in file_findings}}
    if "utf8_bom" in issues:
        rewritten = rewritten.removeprefix(UTF8_BOM)
        records.append({{
            "file_name": os.path.basename(path),
            "path": path,
            "role": role,
            "issue": "utf8_bom",
            "action": "removed_utf8_bom",
            "timestamp_utc": timestamp,
        }})
    if "crlf" in issues:
        rewritten = rewritten.replace(b"\\r\\n", b"\\n").replace(b"\\r", b"\\n")
        records.append({{
            "file_name": os.path.basename(path),
            "path": path,
            "role": role,
            "issue": "crlf",
            "action": "normalized_lf",
            "timestamp_utc": timestamp,
        }})
    return rewritten, records


def main():
    workdir = os.path.abspath(os.environ["CHEM_TEXT_HYGIENE_WORKDIR"])
    mode = os.environ.get("CHEM_TEXT_HYGIENE_MODE", "preflight")
    scanned = []
    skipped = []
    findings = []
    provenance = []
    if not os.path.isdir(workdir):
        print(json.dumps({{
            "status": "failed",
            "failure_class": "workdir_not_found",
            "workdir": workdir,
            "mode": mode,
            "scanned_files": [],
            "skipped_files": [],
            "findings": [],
            "provenance": [],
        }}))
        return
    for name in sorted(os.listdir(workdir)):
        path = os.path.join(workdir, name)
        if not os.path.isfile(path):
            continue
        role = role_for(path)
        if role is None:
            continue
        size = os.path.getsize(path)
        if size > MAX_FILE_BYTES:
            skipped.append({{"path": path, "reason": "file_too_large"}})
            continue
        with open(path, "rb") as handle:
            data = handle.read()
        if is_probably_binary(data):
            skipped.append({{"path": path, "reason": "binary_file"}})
            continue
        scanned.append(path)
        file_findings = findings_for(path, role, data)
        findings.extend(file_findings)
        if mode == "submit" and file_findings:
            rewritten, records = normalize_bytes(path, role, data, file_findings)
            if rewritten != data:
                with open(path, "wb") as handle:
                    handle.write(rewritten)
            provenance.extend(records)
    if mode == "submit":
        status = PREFLIGHT_ISSUE_STATUS if any(
            finding["action"] == "manual_review" for finding in findings
        ) else "ok"
    else:
        status = PREFLIGHT_ISSUE_STATUS if findings else "ok"
    print(json.dumps({{
        "status": status,
        "workdir": workdir,
        "mode": mode,
        "scanned_files": scanned,
        "skipped_files": skipped,
        "findings": findings,
        "provenance": provenance,
    }}))


main()
""".strip()


def relative_path_or_name(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.name


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
