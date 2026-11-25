from __future__ import annotations

import json
import math
import re
import tempfile
from pathlib import Path

from chem_mcp_shared import (
    B_DRIVE_MAIN_PYTHON,
    B_DRIVE_MAIN_SCRIPTS,
    B_DRIVE_PYPROCAR_PYTHON,
    B_DRIVE_PYPROCAR_SCRIPTS,
    JsonDict,
    ToolSpec,
    environment_command,
    local_command_path,
    object_schema,
    run_process,
)

MAIN_PYTHON = str(B_DRIVE_MAIN_PYTHON)
MAIN_SCRIPTS = B_DRIVE_MAIN_SCRIPTS
PYPROCAR_PYTHON = str(B_DRIVE_PYPROCAR_PYTHON)
PYPROCAR_SCRIPTS = B_DRIVE_PYPROCAR_SCRIPTS


def tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            name="electronic_post_profile",
            description="Return audited electronic post-processing tools.",
            input_schema=object_schema({}),
            handler=electronic_post_profile,
        ),
        ToolSpec(
            name="electronic_post_python_probe",
            description="Probe electronic post-processing Python libraries in main Python.",
            input_schema=object_schema(
                {"timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300}}
            ),
            handler=electronic_post_python_probe,
        ),
        ToolSpec(
            name="electronic_run_tool",
            description="Run bader, critic2, lobster, Multiwfn, sumo, phonopy, ifermi, or BoltzTraP2 wrappers.",
            input_schema=object_schema(
                {
                    "tool_id": {"type": "string"},
                    "args": {"type": "array", "items": {"type": "string"}},
                    "stdin_text": {"type": "string"},
                    "workdir": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 600},
                    "expected_outputs": {"type": "array", "items": {"type": "string"}},
                },
                required=["tool_id"],
            ),
            handler=electronic_run_tool,
        ),
        ToolSpec(
            name="bader_run_and_parse",
            description="Run or parse Bader ACF.dat and optionally compare atom charges to POTCAR valence.",
            input_schema=object_schema(
                {
                    "workdir": {"type": "string"},
                    "parse_only": {"type": "boolean"},
                    "include_valence_deltas": {"type": "boolean"},
                    "timeout_seconds": {"type": "integer"},
                },
                required=["workdir"],
            ),
            handler=bader_run_and_parse,
        ),
        ToolSpec(
            name="critic2_run_and_parse",
            description="Run or parse critic2 output for critical-point summaries.",
            input_schema=object_schema(
                {
                    "workdir": {"type": "string"},
                    "parse_only": {"type": "boolean"},
                    "timeout_seconds": {"type": "integer"},
                },
                required=["workdir"],
            ),
            handler=critic2_run_and_parse,
        ),
        ToolSpec(
            name="lobster_run_and_parse",
            description="Run or parse LOBSTER output for spilling and completion summary.",
            input_schema=object_schema(
                {
                    "workdir": {"type": "string"},
                    "parse_only": {"type": "boolean"},
                    "cohp_label": {
                        "type": "string",
                        "description": "Optional COHPCAR.lobster curve label, such as average or 1.",
                    },
                    "timeout_seconds": {"type": "integer"},
                },
                required=["workdir"],
            ),
            handler=lobster_run_and_parse,
        ),
        ToolSpec(
            name="phonopy_run_and_parse",
            description="Run or parse phonopy outputs for frequency and imaginary-mode summary.",
            input_schema=object_schema(
                {
                    "workdir": {"type": "string"},
                    "parse_only": {"type": "boolean"},
                    "timeout_seconds": {"type": "integer"},
                },
                required=["workdir"],
            ),
            handler=phonopy_run_and_parse,
        ),
        ToolSpec(
            name="sumo_band_dos_render",
            description="Run or plan/parse sumo band/DOS rendering inputs and lightweight artifacts.",
            input_schema=object_schema(
                {
                    "workdir": {"type": "string"},
                    "parse_only": {"type": "boolean"},
                    "timeout_seconds": {"type": "integer"},
                },
                required=["workdir"],
            ),
            handler=sumo_band_dos_render,
        ),
        ToolSpec(
            name="pyprocar_band_dos_render",
            description="Run or plan/parse pyprocar band/DOS rendering inputs and PROCAR summary.",
            input_schema=object_schema(
                {
                    "workdir": {"type": "string"},
                    "parse_only": {"type": "boolean"},
                    "timeout_seconds": {"type": "integer"},
                },
                required=["workdir"],
            ),
            handler=pyprocar_band_dos_render,
        ),
        ToolSpec(
            name="wannier90_postprocess_check",
            description="Check Wannier90 win/wout files for postprocess readiness and spread summary.",
            input_schema=object_schema({"workdir": {"type": "string"}}, required=["workdir"]),
            handler=wannier90_postprocess_check,
        ),
    ]


def electronic_post_profile(_arguments: JsonDict) -> JsonDict:
    return {
        "status": "ok",
        "python": MAIN_PYTHON,
        "pyprocar_python": PYPROCAR_PYTHON,
        "tools": {
            "bader": local_command_path("bader"),
            "critic2": local_command_path("critic2"),
            "lobster": local_command_path("lobster"),
            "Multiwfn": local_command_path("Multiwfn"),
            "sumo-bandplot": environment_command(MAIN_SCRIPTS, "sumo-bandplot"),
            "phonopy": environment_command(MAIN_SCRIPTS, "phonopy"),
            "procar.py": str(PYPROCAR_SCRIPTS / "procar.py"),
            "wsl-ifermi": local_command_path("wsl-ifermi"),
            "wsl-boltztrap2": local_command_path("wsl-boltztrap2"),
        },
    }


def electronic_post_python_probe(arguments: JsonDict) -> JsonDict:
    code = """
import importlib, json, sys
mods = {}
for name in sys.argv[1:]:
    try:
        mod = importlib.import_module(name)
        mods[name] = {"available": True, "version": getattr(mod, "__version__", "unknown")}
    except Exception as exc:
        mods[name] = {"available": False, "error": type(exc).__name__ + ": " + str(exc)}
print(json.dumps(mods, ensure_ascii=False))
"""
    main_result = run_process(
        command=[MAIN_PYTHON, "-c", code, "phonopy", "sumo", "pymatgen"],
        workdir=tempfile.gettempdir(),
        timeout_seconds=int(arguments.get("timeout_seconds") or 60),
        tool_id="electronic-python-probe-main",
        env_id="main-python",
        side_effect_level="P1_local_process",
        qualification_boundary="electronic post-processing import probe only",
    )
    pyprocar_result = run_process(
        command=[PYPROCAR_PYTHON, "-c", code, "pyprocar", "pyvista", "vtk", "numpy"],
        workdir=tempfile.gettempdir(),
        timeout_seconds=int(arguments.get("timeout_seconds") or 60),
        tool_id="electronic-python-probe-pyprocar",
        env_id="pyprocar",
        side_effect_level="P1_local_process",
        qualification_boundary="electronic post-processing import probe only",
    )
    if main_result["status"] == "completed":
        main_result["libraries"] = json.loads(main_result["stdout"])
    if pyprocar_result["status"] == "completed":
        pyprocar_result["libraries"] = json.loads(pyprocar_result["stdout"])
    status = (
        "completed"
        if main_result["status"] == "completed" and pyprocar_result["status"] == "completed"
        else "failed"
    )
    return {
        "status": status,
        "main_python": main_result,
        "pyprocar_python": pyprocar_result,
        "libraries": {
            **main_result.get("libraries", {}),
            **pyprocar_result.get("libraries", {}),
        },
    }


def electronic_run_tool(arguments: JsonDict) -> JsonDict:
    tool_id = str(arguments["tool_id"])
    allowed = {
        "bader": local_command_path("bader"),
        "critic2": local_command_path("critic2"),
        "lobster": local_command_path("lobster"),
        "Multiwfn": local_command_path("Multiwfn"),
        "multiwfn": local_command_path("Multiwfn"),
        "sumo-bandplot": environment_command(MAIN_SCRIPTS, "sumo-bandplot"),
        "phonopy": environment_command(MAIN_SCRIPTS, "phonopy"),
        "procar.py": str(PYPROCAR_SCRIPTS / "procar.py"),
        "wsl-ifermi": local_command_path("wsl-ifermi"),
        "wsl-boltztrap2": local_command_path("wsl-boltztrap2"),
    }
    key = tool_id if tool_id in allowed else tool_id.lower()
    if key not in allowed:
        raise ValueError(f"unsupported electronic post-processing tool: {tool_id}")
    args = [str(arg) for arg in arguments.get("args") or []]
    command = [allowed[key], *args]
    env_id = "electronic-post"
    if key == "procar.py":
        command = [PYPROCAR_PYTHON, allowed[key], *args]
        env_id = "pyprocar"
    return run_process(
        command=command,
        workdir=arguments.get("workdir"),
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        expected_outputs=[str(path) for path in arguments.get("expected_outputs") or []],
        tool_id=tool_id,
        env_id=env_id,
        side_effect_level="P2_local_science_tool",
        stdin_text=arguments.get("stdin_text"),
        qualification_boundary="electronic post-processing command result only",
    )


def bader_run_and_parse(arguments: JsonDict) -> JsonDict:
    workdir = Path(str(arguments["workdir"])).resolve()
    run_result = None
    if not bool(arguments.get("parse_only")):
        run_result = electronic_run_tool(
            {
                "tool_id": "bader",
                "args": ["CHGCAR"],
                "workdir": str(workdir),
                "timeout_seconds": int(arguments.get("timeout_seconds") or 120),
            }
        )
    summary = parse_bader_acf(workdir / "ACF.dat")
    if arguments.get("include_valence_deltas") is True:
        try:
            summary["valence_deltas"] = bader_valence_deltas(workdir, summary)
        except (ImportError, OSError, ValueError) as exc:
            summary["valence_deltas"] = {"status": "unavailable", "reason": str(exc)}
    return {
        "status": "ok" if summary["exists"] else "missing_output",
        "workdir": str(workdir),
        "run_result": run_result,
        "summary": summary,
    }


def critic2_run_and_parse(arguments: JsonDict) -> JsonDict:
    workdir = Path(str(arguments["workdir"])).resolve()
    run_result = None
    if not bool(arguments.get("parse_only")):
        run_result = electronic_run_tool(
            {
                "tool_id": "critic2",
                "args": [],
                "workdir": str(workdir),
                "timeout_seconds": int(arguments.get("timeout_seconds") or 120),
            }
        )
    summary = parse_critic2_output(
        first_existing(workdir, ["critic2.out", "critic2.log", "stdout.txt"])
    )
    return {
        "status": "ok" if summary["exists"] else "missing_output",
        "workdir": str(workdir),
        "run_result": run_result,
        "summary": summary,
    }


def lobster_run_and_parse(arguments: JsonDict) -> JsonDict:
    workdir = Path(str(arguments["workdir"])).resolve()
    run_result = None
    if not bool(arguments.get("parse_only")):
        run_result = electronic_run_tool(
            {
                "tool_id": "lobster",
                "args": [],
                "workdir": str(workdir),
                "timeout_seconds": int(arguments.get("timeout_seconds") or 120),
            }
        )
    summary = parse_lobster_output(workdir / "lobsterout")
    if label := arguments.get("cohp_label"):
        try:
            summary["cohp"] = parse_lobster_cohp(workdir, label)
        except (ImportError, OSError, ValueError, KeyError, IndexError) as exc:
            summary["cohp"] = {"status": "unavailable", "reason": str(exc)}
    return {
        "status": "ok" if summary["exists"] else "missing_output",
        "workdir": str(workdir),
        "run_result": run_result,
        "summary": summary,
    }


def phonopy_run_and_parse(arguments: JsonDict) -> JsonDict:
    workdir = Path(str(arguments["workdir"])).resolve()
    run_result = None
    if not bool(arguments.get("parse_only")):
        run_result = electronic_run_tool(
            {
                "tool_id": "phonopy",
                "args": ["--version"],
                "workdir": str(workdir),
                "timeout_seconds": int(arguments.get("timeout_seconds") or 120),
            }
        )
    summary = parse_phonopy_summary(
        first_existing(workdir, ["phonopy.yaml", "band.yaml", "mesh.yaml"])
    )
    return {
        "status": "ok" if summary["exists"] else "missing_output",
        "workdir": str(workdir),
        "run_result": run_result,
        "summary": summary,
    }


def sumo_band_dos_render(arguments: JsonDict) -> JsonDict:
    workdir = Path(str(arguments["workdir"])).resolve()
    run_result = None
    if not bool(arguments.get("parse_only")):
        run_result = electronic_run_tool(
            {
                "tool_id": "sumo-bandplot",
                "args": ["--help"],
                "workdir": str(workdir),
                "timeout_seconds": int(arguments.get("timeout_seconds") or 120),
            }
        )
    artifacts = [
        name
        for name in ["vasprun.xml", "EIGENVAL", "DOSCAR", "band.dat", "dos.dat"]
        if (workdir / name).exists()
    ]
    return {
        "status": "ok" if artifacts else "missing_input",
        "workdir": str(workdir),
        "run_result": run_result,
        "artifacts": artifacts,
        "render_plan": ["sumo-bandplot", "sumo-dosplot"],
    }


def pyprocar_band_dos_render(arguments: JsonDict) -> JsonDict:
    workdir = Path(str(arguments["workdir"])).resolve()
    run_result = None
    if not bool(arguments.get("parse_only")):
        run_result = electronic_run_tool(
            {
                "tool_id": "procar.py",
                "args": ["--help"],
                "workdir": str(workdir),
                "timeout_seconds": int(arguments.get("timeout_seconds") or 120),
            }
        )
    summary = parse_procar_summary(workdir / "PROCAR")
    return {
        "status": "ok" if summary["exists"] else "missing_input",
        "workdir": str(workdir),
        "run_result": run_result,
        "summary": summary,
        "render_plan": ["pyprocar bandsplot", "pyprocar dosplot"],
    }


def wannier90_postprocess_check(arguments: JsonDict) -> JsonDict:
    workdir = Path(str(arguments["workdir"])).resolve()
    win = workdir / "wannier90.win"
    wout = workdir / "wannier90.wout"
    summary = parse_wannier_summary(win, wout)
    missing = [
        name
        for name, path in {"wannier90.win": win, "wannier90.wout": wout}.items()
        if not path.exists()
    ]
    return {
        "status": "ok" if not missing else "missing_input",
        "workdir": str(workdir),
        "missing": missing,
        "summary": summary,
    }


def first_existing(workdir: Path, names: list[str]) -> Path:
    for name in names:
        path = workdir / name
        if path.exists():
            return path
    return workdir / names[0]


def parse_bader_acf(path: Path) -> JsonDict:
    if not path.exists():
        return {"exists": False, "path": str(path), "atom_count": 0, "total_charge": None}
    charges = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        values = parse_floats(line)
        if len(values) >= 5 and line.strip() and line.split()[0].isdigit():
            charges.append(values[4])
    return {
        "exists": True,
        "path": str(path),
        "atom_count": len(charges),
        "charges": charges,
        "total_charge": sum(charges) if charges else None,
    }


def bader_valence_deltas(workdir: Path, summary: JsonDict) -> JsonDict:
    """Compare Bader populations to the matching PAW valence populations."""
    from pymatgen.io.vasp.inputs import Poscar, Potcar

    poscar = Poscar.from_file(workdir / "POSCAR", check_for_potcar=False)
    potentials = Potcar.from_file(workdir / "POTCAR")
    charges = summary.get("charges") or []
    if (
        not charges or len(charges) != len(poscar.structure)
        or poscar.site_symbols != [potential.element for potential in potentials]
    ):
        raise ValueError("bader_poscar_potcar_atom_order_or_count_mismatch")
    reference = [
        float(potential.nelectrons)
        for count, potential in zip(poscar.natoms, potentials, strict=True)
        for _ in range(count)
    ]
    return {
        "status": "ok",
        "convention": "bader_population_minus_paw_valence",
        "index_base": 1,
        "atoms": [
            {"atom_index": i, "bader_e": charge, "zval_e": zval, "delta_e": charge - zval}
            for i, (charge, zval) in enumerate(zip(charges, reference, strict=True), 1)
        ],
    }


def parse_critic2_output(path: Path) -> JsonDict:
    if not path.exists():
        return {"exists": False, "path": str(path), "critical_point_count": 0}
    text = path.read_text(encoding="utf-8", errors="replace")
    point_lines = [
        line
        for line in text.splitlines()
        if re.search(r"^\s*(?:BCP|RCP|CCP|NACP|CP)\b", line, flags=re.I)
    ]
    return {
        "exists": True,
        "path": str(path),
        "critical_point_count": len(point_lines),
        "rho_values": [
            float(match.group(1))
            for match in re.finditer(
                r"\brho\s+([+-]?(?:\d+\.\d+|\d+)(?:[Ee][+-]?\d+)?)", text, flags=re.I
            )
        ],
    }


def parse_lobster_output(path: Path) -> JsonDict:
    if not path.exists():
        return {"exists": False, "path": str(path), "finished": False}
    text = path.read_text(encoding="utf-8", errors="replace")
    spilling = None
    match = re.search(r"Total spilling:\s*([+-]?(?:\d+\.\d+|\d+))\s*%", text, flags=re.I)
    if match:
        spilling = float(match.group(1))
    return {
        "exists": True,
        "path": str(path),
        "finished": "finished" in text.lower(),
        "total_spilling_percent": spilling,
    }


def parse_lobster_cohp(workdir: Path, label: str) -> JsonDict:
    from pymatgen.io.lobster import Cohpcar

    path = (workdir / "COHPCAR.lobster").resolve()
    if not path.is_relative_to(workdir) or not path.is_file() or path.stat().st_size > 32_000_000:
        raise ValueError("bounded_cohpcar_required_under_workdir")
    source = Cohpcar(filename=str(path))
    energies = source.energies.tolist()
    if not 0 < len(energies) <= 10_000 or not all(map(math.isfinite, energies)):
        raise ValueError("cohp_energy_grid_invalid")
    data = source.cohp_data[label]["COHP"]
    channels = {}
    for spin, values in data.items():
        minus_cohp = (-values).tolist()
        if len(minus_cohp) != len(energies) or not all(map(math.isfinite, minus_cohp)):
            raise ValueError("cohp_curve_invalid")
        channels["up" if int(spin) == 1 else "down"] = {
            "bonding": [max(0.0, value) for value in minus_cohp],
            "antibonding": [min(0.0, value) for value in minus_cohp],
        }
    return {
        "status": "parsed", "source": str(path), "label": label,
        "energy_ev": energies, "energy_reference": "as_stored",
        "convention": "minus_cohp", "channels": channels,
    }


def parse_phonopy_summary(path: Path) -> JsonDict:
    if not path.exists():
        return {"exists": False, "path": str(path), "frequency_count": 0, "imaginary_mode_count": 0}
    text = path.read_text(encoding="utf-8", errors="replace")
    frequencies = [
        float(match.group(1))
        for match in re.finditer(
            r"frequency:\s*([+-]?(?:\d+\.\d+|\d+)(?:[Ee][+-]?\d+)?)", text, flags=re.I
        )
    ]
    return {
        "exists": True,
        "path": str(path),
        "frequency_count": len(frequencies),
        "imaginary_mode_count": sum(1 for value in frequencies if value < 0),
        "min_frequency": min(frequencies) if frequencies else None,
    }


def parse_procar_summary(path: Path) -> JsonDict:
    if not path.exists():
        return {"exists": False, "path": str(path)}
    text = path.read_text(encoding="utf-8", errors="replace")
    header = re.search(
        r"#\s*of\s*k-points:\s*(\d+).*?#\s*of\s*bands:\s*(\d+).*?#\s*of\s*ions:\s*(\d+)",
        text,
        flags=re.I | re.S,
    )
    return {
        "exists": True,
        "path": str(path),
        "kpoint_count": int(header.group(1)) if header else None,
        "band_count": int(header.group(2)) if header else None,
        "ion_count": int(header.group(3)) if header else None,
    }


def parse_wannier_summary(win: Path, wout: Path) -> JsonDict:
    num_wann = None
    if win.exists():
        match = re.search(
            r"\bnum_wann\s*=\s*(\d+)", win.read_text(encoding="utf-8", errors="replace"), flags=re.I
        )
        if match:
            num_wann = int(match.group(1))
    total_spread = None
    if wout.exists():
        values = parse_floats(wout.read_text(encoding="utf-8", errors="replace"))
        total_spread = values[-1] if values else None
    return {
        "num_wann": num_wann,
        "total_spread": total_spread,
        "win_exists": win.exists(),
        "wout_exists": wout.exists(),
    }


def parse_floats(text: str) -> list[float]:
    return [
        float(match) for match in re.findall(r"[+-]?(?:\d+\.\d+|\.\d+|\d+)(?:[Ee][+-]?\d+)?", text)
    ]
