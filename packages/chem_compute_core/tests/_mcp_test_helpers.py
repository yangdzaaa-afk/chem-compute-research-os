from __future__ import annotations

import importlib
import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]


def mcp_request(process: subprocess.Popen[bytes], request: dict[str, Any]) -> dict[str, Any]:
    body = json.dumps(request, ensure_ascii=False).encode("utf-8")
    assert process.stdin is not None
    process.stdin.write(body + b"\n")
    process.stdin.flush()
    assert process.stdout is not None
    line = process.stdout.readline()
    assert line
    return json.loads(line.decode("utf-8"))


def mcp_notification(process: subprocess.Popen[bytes], notification: dict[str, Any]) -> None:
    body = json.dumps(notification, ensure_ascii=False).encode("utf-8")
    assert process.stdin is not None
    process.stdin.write(body + b"\n")
    process.stdin.flush()


def initialize_mcp(process: subprocess.Popen[bytes]) -> dict[str, Any]:
    response = mcp_request(
        process,
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-11-25",
                "capabilities": {},
                "clientInfo": {"name": "chem-compute-test", "version": "0.1.0"},
            },
        },
    )
    mcp_notification(
        process,
        {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}},
    )
    return response


def call_mcp_tool(
    process: subprocess.Popen[bytes], name: str, arguments: dict[str, Any], request_id: int = 1
) -> dict[str, Any]:
    response = mcp_request(
        process,
        {
            "jsonrpc": "2.0",
            "id": request_id,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        },
    )
    assert "error" not in response, response.get("error")
    return json.loads(response["result"]["content"][0]["text"])


def start_mcp_server(server: str) -> subprocess.Popen[bytes]:
    env = os.environ.copy()
    env.setdefault("CHEM_COMPUTE_REPO_ROOT", str(ROOT))
    return subprocess.Popen(
        [
            sys.executable,
            str(ROOT / "tools" / "mcp" / "chem_mcp_server.py"),
            "--server",
            server,
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        cwd=ROOT,
        env=env,
    )


def import_structure_server() -> Any:
    repo_root = str(ROOT)
    if repo_root not in sys.path:
        sys.path.insert(0, repo_root)
    mcp_path = str(ROOT / "tools" / "mcp")
    if mcp_path not in sys.path:
        sys.path.insert(0, mcp_path)
    return importlib.import_module("tools.mcp.servers.structure")


def import_vasp_server() -> Any:
    repo_root = str(ROOT)
    if repo_root not in sys.path:
        sys.path.insert(0, repo_root)
    mcp_path = str(ROOT / "tools" / "mcp")
    if mcp_path not in sys.path:
        sys.path.insert(0, mcp_path)
    return importlib.import_module("tools.mcp.servers.vasp")


def write_minimal_design_kb_db(tmp_path: Path) -> Path:
    db_path = tmp_path / "design_kb.sqlite"
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            create table chunks (
              chunk_id text primary key,
              doc_id text not null,
              path text not null,
              title text not null,
              heading_path text not null,
              layer text not null,
              owner text not null,
              capability_refs text not null,
              slice_refs text not null,
              keywords text not null,
              chunk_priority text not null,
              update_policy text not null,
              content text not null,
              content_sha256 text not null,
              token_estimate integer not null,
              embedding text not null
            )
            """
        )
        conn.execute(
            """
            insert into chunks (
              chunk_id, doc_id, path, title, heading_path, layer, owner,
              capability_refs, slice_refs, keywords, chunk_priority, update_policy,
              content, content_sha256, token_estimate, embedding
            ) values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "doc.super-list::0001",
                "doc.super-list",
                "ChemCompute_全程序落地超级执行清单.md",
                "ChemCompute 全程序落地超级执行清单",
                "阶段 C2",
                "root",
                "cross_package",
                json.dumps(["capability.research_decision_package"]),
                json.dumps(["SLICE-CAMPAIGN-001"]),
                json.dumps(["ResearchDecisionPackage", "开工顺序", "C2"]),
                "P0",
                "test",
                "阶段 C2 ResearchDecisionPackage 每次任务前 执行规范 开工顺序",
                "sha256-test",
                32,
                "[]",
            ),
        )
    return db_path


def write_minimal_vasp_input_set(workdir: Path) -> None:
    workdir.mkdir(parents=True, exist_ok=True)
    (workdir / "INCAR").write_text("ENCUT = 400\nEDIFF = 1E-5\n", encoding="utf-8")
    (workdir / "KPOINTS").write_text("Gamma\n0\nGamma\n1 1 1\n0 0 0\n", encoding="utf-8")
    (workdir / "POSCAR").write_text(
        "\n".join(
            [
                "H slab",
                "1.0",
                "10 0 0",
                "0 10 0",
                "0 0 15",
                "H",
                "1",
                "Cartesian",
                "0 0 0",
            ]
        ),
        encoding="utf-8",
    )
    (workdir / "POTCAR").write_text("VRHFIN =H: s1\n", encoding="utf-8")


def write_adsorption_vasp_input_set(workdir: Path, *, title: str = "adsorption fixture") -> None:
    workdir.mkdir(parents=True, exist_ok=True)
    (workdir / "INCAR").write_text("ENCUT=400\nEDIFF=1E-5\nPREC=Normal\n", encoding="utf-8")
    (workdir / "KPOINTS").write_text("Gamma\n0\nGamma\n1 1 1\n0 0 0\n", encoding="utf-8")
    (workdir / "POSCAR").write_text(
        "\n".join(
            [
                title,
                "1.0",
                "10 0 0",
                "0 10 0",
                "0 0 20",
                "Pt H",
                "2 1",
                "Cartesian",
                "0 0 0",
                "2 0 0",
                "1 1 2.4",
            ]
        ),
        encoding="utf-8",
    )
    (workdir / "POTCAR").write_text("VRHFIN =Pt: d9s1\nVRHFIN =H: s1\n", encoding="utf-8")


def write_completed_vasp_task(
    workdir: Path,
    *,
    task_family: str,
    logical_task_id: str,
    accepted: bool = True,
    parent_workdir: Path | None = None,
) -> None:
    write_minimal_vasp_input_set(workdir)
    nsw = "40" if task_family == "relax" else "0"
    (workdir / "INCAR").write_text(
        f"ENCUT=400\nEDIFF=1E-5\nNSW={nsw}\nISMEAR=0\nSIGMA=0.05\n",
        encoding="utf-8",
    )
    (workdir / "OSZICAR").write_text(
        " 1 F= -.10000000E+01 E0= -.10000000E+01 d E =-.100000E-05\n",
        encoding="utf-8",
    )
    (workdir / "OUTCAR").write_text(
        "\n".join(
            [
                "vasp.6.2.1",
                "free  energy   TOTEN  =       -1.00000000 eV",
                "reached required accuracy - stopping structural energy minimisation",
                "General timing and accounting informations for this job:",
            ]
        ),
        encoding="utf-8",
    )
    (workdir / "CONTCAR").write_text(
        (workdir / "POSCAR").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    (workdir / "vasp.err").write_text("", encoding="utf-8")
    metadata: dict[str, Any] = {
        "task_id": logical_task_id.replace(" ", "-"),
        "logical_task_id": logical_task_id,
        "task_family": task_family,
        "stage": task_family,
        "accepted": accepted,
        "acceptance_status": "accepted" if accepted else "pending",
    }
    if parent_workdir is not None:
        metadata["parent_workdir"] = str(parent_workdir)
        metadata["dependencies"] = [
            {
                "task_id": "relax-parent",
                "task_family": "relax",
                "stage": "relax",
                "workdir": str(parent_workdir),
                "status": "accepted",
            }
        ]
    (workdir / "metadata.json").write_text(json.dumps(metadata), encoding="utf-8")
