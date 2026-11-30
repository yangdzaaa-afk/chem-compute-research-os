"""Adapt existing checkpoint and cube utilities without claiming scientific qualification."""

from __future__ import annotations

import re
import tempfile
from pathlib import Path

from chem_mcp_shared import (
    JsonDict,
    local_command_path,
    optional_string,
    quote_linux,
    run_process,
    run_remote_process,
)

from servers.gaussian_remote_authorization import remote_validate_compute_authorization
from servers.gaussian_toolkit_runtime import (
    _block,
    _command_found,
    _developer_utility_boundary,
    _input_exists,
    toolkit,
)


def gaussian_check_chk(arguments: JsonDict) -> JsonDict:
    backend = optional_string(arguments.get("backend")) or "local"
    chk_path = str(arguments["chk_path"])
    if backend in {"remote", "ssh"}:
        module = optional_string(arguments.get("module")) or "Gaussian/16.A03"
        command = "\n".join(
            [
                f"module load {quote_linux(module)} >/dev/null 2>&1 || true",
                f"test -f {quote_linux(chk_path)}",
                f"chkchk {quote_linux(chk_path)} >/dev/null",
            ]
        )
        result = run_remote_process(
            target=optional_string(arguments.get("target")),
            remote_command="bash -lc " + quote_linux(command),
            timeout_seconds=int(arguments.get("timeout_seconds") or 120),
            tool_id="chkchk",
            side_effect_level="P3_remote_read",
        )
        return toolkit.boundary_payload(
            {**result, **_developer_utility_boundary("chkchk")},
            status="ok" if result.get("status") == "completed" else "BLOCK",
            side_effect_level="P3_remote_read",
        )
    path = Path(chk_path).resolve()
    if not path.exists():
        return _block(
            "missing_input",
            {
                "path": str(path),
                "tool": "chkchk",
                **_developer_utility_boundary("chkchk"),
            },
        )
    fchk_path = Path(str(arguments["fchk_path"])).resolve() if arguments.get("fchk_path") else None
    log_path = Path(str(arguments["log_path"])).resolve() if arguments.get("log_path") else None
    fchk = checkpoint_sidecar_summary(fchk_path)
    log = gaussian_log_sidecar_summary(log_path)
    final_geometry = (
        parse_fchk_final_geometry(fchk_path) if fchk_path and fchk_path.exists() else {}
    )
    return toolkit.boundary_payload(
        {
            "path": str(path),
            "size": path.stat().st_size,
            "chk": {"path": str(path), "exists": True, "size": path.stat().st_size},
            "fchk": fchk,
            "log": log,
            "consistency": {
                "normal_termination": log.get("normal_termination"),
                "fchk_available": fchk.get("exists"),
                "chk_available": True,
            },
            "final_geometry": final_geometry,
            **_developer_utility_boundary("checkpoint_summary"),
        },
        status="ok",
        side_effect_level="P0_readonly",
    )


def gaussian_formchk(arguments: JsonDict) -> JsonDict:
    return _gaussian_file_utility(
        arguments,
        utility="formchk",
        inputs=[str(arguments["chk_path"])],
        outputs=[str(arguments["fchk_path"])],
        remote_args=[str(arguments["chk_path"]), str(arguments["fchk_path"])],
        local_args=[str(arguments["chk_path"]), str(arguments["fchk_path"])],
    )


def gaussian_unfchk(arguments: JsonDict) -> JsonDict:
    return _gaussian_file_utility(
        arguments,
        utility="unfchk",
        inputs=[str(arguments["fchk_path"])],
        outputs=[str(arguments["chk_path"])],
        remote_args=[str(arguments["fchk_path"]), str(arguments["chk_path"])],
        local_args=[str(arguments["fchk_path"]), str(arguments["chk_path"])],
    )


def gaussian_extract_geometry_from_chk(arguments: JsonDict) -> JsonDict:
    return _gaussian_file_utility(
        arguments,
        utility="newzmat",
        inputs=[str(arguments["chk_path"])],
        outputs=[],
        remote_args=["-ichk", str(arguments["chk_path"]), "-oxyz", "-"],
        local_args=["-ichk", str(arguments["chk_path"]), "-oxyz", "-"],
    )


def checkpoint_sidecar_summary(path: Path | None) -> JsonDict:
    if path is None:
        return {"exists": False, "path": None}
    return {
        "exists": path.exists(),
        "path": str(path),
        "size": path.stat().st_size if path.exists() and path.is_file() else None,
    }


def gaussian_log_sidecar_summary(path: Path | None) -> JsonDict:
    if path is None:
        return {"exists": False, "path": None, "normal_termination": None}
    if not path.exists():
        return {"exists": False, "path": str(path), "normal_termination": None}
    text = path.read_text(encoding="utf-8", errors="replace")
    return {
        "exists": True,
        "path": str(path),
        "size": path.stat().st_size,
        "normal_termination": "normal termination of gaussian" in text.lower(),
    }


def parse_fchk_final_geometry(path: Path) -> JsonDict:
    text = path.read_text(encoding="utf-8", errors="replace")
    atom_match = re.search(r"Number of atoms\s+I\s+(\d+)", text)
    coord_match = re.search(r"Current cartesian coordinates\s+R\s+N=\s*(\d+)", text)
    atom_count = int(atom_match.group(1)) if atom_match else None
    coord_count = int(coord_match.group(1)) if coord_match else None
    return {
        "source": str(path),
        "atom_count": atom_count,
        "coordinate_count": coord_count,
        "coordinate_triplets": coord_count // 3 if coord_count else None,
        "coordinate_count_matches_atoms": bool(
            atom_count is not None and coord_count is not None and coord_count == atom_count * 3
        ),
    }


def cube_handler(kind: str):
    def _handler(arguments: JsonDict) -> JsonDict:
        cube_arg = {
            "density": "density=scf",
            "spin": "spin=scf",
            "esp": "potential=scf",
            "mo": f"mo={int(arguments.get('mo') or 1)}",
        }[kind]
        return _gaussian_file_utility(
            arguments,
            utility="cubegen",
            inputs=[str(arguments["fchk_path"])],
            outputs=[str(arguments["cube_path"])],
            remote_args=[
                "0",
                cube_arg,
                str(arguments["fchk_path"]),
                str(arguments["cube_path"]),
                optional_string(arguments.get("grid")) or "0",
                "h",
            ],
            local_args=[
                "0",
                cube_arg,
                str(arguments["fchk_path"]),
                str(arguments["cube_path"]),
                optional_string(arguments.get("grid")) or "0",
                "h",
            ],
        )

    return _handler


def gaussian_restart_from_chk(arguments: JsonDict) -> JsonDict:
    args = dict(arguments)
    args["route"] = optional_string(args.get("route")) or "# opt restart geom=check guess=read"
    args["raw_text"] = "\n".join(
        [
            str(args["route"]),
            "",
            optional_string(args.get("title")) or "Chem Compute Gaussian restart from checkpoint",
            "",
            "",
        ]
    )
    return toolkit.write_gaussian_input("input", args)


def _checkpoint_render(arguments: JsonDict, job_keyword: str) -> JsonDict:
    args = dict(arguments)
    method = optional_string(args.get("method")) or "B3LYP"
    basis = optional_string(args.get("basis")) or "6-31G(d)"
    args["route"] = (
        optional_string(args.get("route"))
        or f"# {job_keyword} {method}/{basis} geom=check guess=read"
    )
    args["raw_text"] = "\n".join(
        [
            str(args["route"]),
            "",
            optional_string(args.get("title"))
            or f"Chem Compute Gaussian {job_keyword} from checkpoint",
            "",
            "",
        ]
    )
    return toolkit.write_gaussian_input("input", args)


def _gaussian_file_utility(
    arguments: JsonDict,
    *,
    utility: str,
    inputs: list[str],
    outputs: list[str],
    remote_args: list[str],
    local_args: list[str],
) -> JsonDict:
    backend = optional_string(arguments.get("backend")) or "local"
    missing = [path for path in inputs if not _input_exists(path, backend)]
    if missing:
        return _block(
            "missing_input",
            {
                "missing_inputs": missing,
                "tool": utility,
                **_developer_utility_boundary(utility),
            },
        )
    if backend in {"remote", "ssh"}:
        side_effect_level = "P4_remote_file_write" if outputs else "P3_remote_read"
        if outputs:
            authorization = remote_validate_compute_authorization(
                {
                    "target": arguments.get("target"),
                    "authorization_ticket": arguments.get("authorization_ticket"),
                    "authorization_ticket_path": arguments.get("authorization_ticket_path"),
                    "intended_actions": [utility],
                }
            )
            if not authorization.get("authorized"):
                return toolkit.boundary_payload(
                    {
                        "status": "BLOCK",
                        "tool": utility,
                        "authorization": authorization,
                        "blockers": authorization.get("blockers")
                        or ["authorization_ticket_required"],
                        **_developer_utility_boundary(utility),
                    },
                    status="BLOCK",
                    scientific_gate_status="not_evaluated",
                    side_effect_level=side_effect_level,
                )
        module = optional_string(arguments.get("module")) or "Gaussian/16.A03"
        workdir = optional_string(arguments.get("workdir"))
        cd = f"cd {quote_linux(workdir)}" if workdir else ":"
        command = "\n".join(
            [
                f"module load {quote_linux(module)} >/dev/null 2>&1 || true",
                cd,
                "command -v " + quote_linux(utility),
                f"{quote_linux(utility)} " + " ".join(quote_linux(arg) for arg in remote_args),
            ]
        )
        result = run_remote_process(
            target=optional_string(arguments.get("target")),
            remote_command="bash -lc " + quote_linux(command),
            timeout_seconds=int(arguments.get("timeout_seconds") or 300),
            tool_id=utility,
            side_effect_level=side_effect_level,
        )
        return toolkit.boundary_payload(
            {**result, **_developer_utility_boundary(utility)},
            status="ok" if result.get("status") == "completed" else "BLOCK",
            scheduler_completed=None,
            side_effect_level=side_effect_level,
        )
    executable = local_command_path(utility)
    if executable == utility and not _command_found(utility):
        return _block(
            "missing_command",
            {"tool": utility, **_developer_utility_boundary(utility)},
        )
    result = run_process(
        command=[executable, *local_args],
        workdir=optional_string(arguments.get("workdir")) or tempfile.gettempdir(),
        timeout_seconds=int(arguments.get("timeout_seconds") or 300),
        expected_outputs=outputs,
        tool_id=utility,
        env_id="local",
        side_effect_level="P2_local_file_write" if outputs else "P0_readonly",
        qualification_boundary="Gaussian utility execution only",
    )
    return toolkit.boundary_payload(
        {**result, **_developer_utility_boundary(utility)},
        status="ok" if result.get("status") == "completed" else "BLOCK",
        side_effect_level="P2_local_file_write" if outputs else "P0_readonly",
    )
