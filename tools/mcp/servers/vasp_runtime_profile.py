"""VASP environment capability descriptions and version probes."""

from __future__ import annotations

import json

from chem_mcp_shared import (
    DEFAULT_AUDIT_ROOT,
    JsonDict,
    normalize_remote_target,
    optional_string,
    quote_linux,
    read_audit_text,
    run_remote_process,
)


def vasp_profile(_arguments: JsonDict) -> JsonDict:
    audit_text = read_audit_text("cluster-yzw-audit.txt")
    packages = load_main_python_packages()
    return {
        "status": "ok",
        "audit_root": str(DEFAULT_AUDIT_ROOT),
        "remote": {
            "target": "yzw-cluster",
            "module_hints": [
                module
                for module in ["VASP/6.2.1", "VASP/5.4.4-jcpack", "VASPKIT/1.4.0"]
                if module in audit_text
            ],
            "executables_seen": [
                exe for exe in ["vasp_std", "vasp_gam", "vasp_ncl", "vaspkit"] if exe in audit_text
            ],
        },
        "python_packages": {
            "pymatgen": packages.get("pymatgen"),
            "cclib": packages.get("cclib"),
            "custodian": packages.get("custodian"),
        },
        "reuse_mode": "wrap audited tools and use lightweight fixture parsers; no new dependency installed",
    }


def vasp_remote_version_smoke(arguments: JsonDict) -> JsonDict:
    target = normalize_remote_target(optional_string(arguments.get("target")))
    module = optional_string(arguments.get("module")) or "VASP/6.2.1"
    executable = optional_string(arguments.get("executable")) or "vasp_std"
    command = "\n".join(
        [
            "set -e",
            f"module load {quote_linux(module)} >/dev/null 2>&1",
            f"command -v {quote_linux(executable)}",
        ]
    )
    return run_remote_process(
        target=target,
        remote_command="bash -lc " + quote_linux(command),
        timeout_seconds=int(arguments.get("timeout_seconds") or 60),
        tool_id=executable,
        side_effect_level="P3_remote_probe",
    )


def load_main_python_packages() -> dict[str, str]:
    path = DEFAULT_AUDIT_ROOT / "python-packages-main-python.json"
    if not path.exists():
        return {}
    packages = json.loads(path.read_text(encoding="utf-8"))
    return {str(row.get("name", "")).lower(): str(row.get("version", "")) for row in packages}
