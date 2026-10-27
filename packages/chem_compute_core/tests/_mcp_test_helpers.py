from __future__ import annotations

import hashlib
import importlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]


def persistent_authority_fixture(root: Path) -> tuple[Path, dict[str, object]]:
    """Create the durable four-decision/TaskCenter/StateCenter fixture used by MCP subprocesses."""
    from chem_compute_campaign.research_decision import (
        MethodDecisionModel,
        ModelingDecisionModel,
        ParameterDecisionSetModel,
        ResearchDecisionPackageModel,
        compile_campaign_spec_from_research_decision,
        compile_task_graph_from_research_decision,
    )
    from chem_compute_core.state_center import (
        StateTransitionRequest,
        build_state_explanation,
        record_state_transition,
    )
    from chem_compute_ops.task_center import (
        TaskCenterAdmissionRequest,
        admit_task_graph_to_task_center,
    )

    from chem_compute_core import SideEffectLevel
    from chem_compute_ops import (
        DecisionAuthorityResolver,
        PersistentTaskAuthority,
        SqliteDurableStateStore,
        authority_snapshot_ref,
        decision_content_sha256,
    )

    fixture_root = ROOT / "fixtures" / "campaign"
    package = ResearchDecisionPackageModel.model_validate(
        json.loads(
            (fixture_root / "research_decision_package_adsorption.json").read_text(encoding="utf-8")
        )["payload"]
    )
    bundle = json.loads(
        (fixture_root / "method_modeling_parameter_adsorption.json").read_text(encoding="utf-8")
    )["payload"]
    method = MethodDecisionModel.model_validate(bundle["method_decision"])
    modeling = ModelingDecisionModel.model_validate(bundle["modeling_decision"])
    parameter = ParameterDecisionSetModel.model_validate(bundle["parameter_decision_set"])
    decisions = {
        "research_decision_package": package,
        "method_decision": method,
        "modeling_decision": modeling,
        "parameter_decision_set": parameter,
    }
    id_fields = {
        "research_decision_package": "research_decision_package_id",
        "method_decision": "method_decision_id",
        "modeling_decision": "modeling_decision_id",
        "parameter_decision_set": "parameter_decision_set_id",
    }
    hashes = {
        kind: decision_content_sha256(
            kind, getattr(model, id_fields[kind]), 1, model.model_dump(mode="json")
        )
        for kind, model in decisions.items()
    }
    campaign = compile_campaign_spec_from_research_decision({"research_decision_package": package})
    bindings = {
        kind: {
            "decision_kind": kind,
            "decision_ref": getattr(model, id_fields[kind]),
            "version": 1,
            "content_sha256": hashes[kind],
        }
        for kind, model in decisions.items()
    }
    graph = compile_task_graph_from_research_decision(
        {
            "research_decision_package": package,
            "decision_authority_bindings": bindings
            | {"parameter_decision_sets": [bindings["parameter_decision_set"]]},
        }
    )
    node = next(item for item in graph.nodes if item.is_executable)
    domain_node = campaign.domain_nodes[0]
    request = TaskCenterAdmissionRequest(
        admission_id="admission.mcp.gaussian.fixture",
        research_decision_package=package,
        campaign_spec=campaign,
        task_graph=graph,
        research_decision_package_ref=package.research_decision_package_id,
        campaign_ref=campaign.campaign_id,
        task_graph_ref=graph.task_graph_id,
        task_node_refs=[node.node_id],
        node_payloads=campaign.domain_nodes,
        authorization_ticket_refs=["authorization.mcp.gaussian.fixture"],
        artifact_expectation_refs=domain_node["artifact_expectation_refs"],
        provenance_expectation_refs=package.provenance_refs,
        evidence_expectation_refs=domain_node["evidence_expectation_refs"],
        requested_side_effect_level=SideEffectLevel.P0,
        qualification_ceiling="engineering_validation_only",
        operator="operator.mcp.gaussian.fixture",
    )
    admission = admit_task_graph_to_task_center(request)
    transition = record_state_transition(
        StateTransitionRequest(
            transition_id="transition.mcp.gaussian.fixture",
            authoritative_ref=graph.task_graph_id,
            state_family="task_graph",
            previous_state="validated",
            current_state="persistence_pending",
            actor=request.operator,
            next_actions=admission.next_actions,
            evidence_refs=admission.evidence_expectation_refs,
            metadata={"admission_id": admission.admission_id},
        )
    )
    explanation = build_state_explanation(transition)
    root.mkdir(parents=True, exist_ok=True)
    database = root / "authority.sqlite3"
    store = SqliteDurableStateStore(database_path=database)
    authority = DecisionAuthorityResolver(store=store)
    for kind, model in decisions.items():
        authority.write_decision(
            decision_kind=kind,
            decision=model,
            version=1,
            issuer_ref="issuer.mcp.fixture",
            source_refs=[f"fixture:{kind}"],
        )
    tasks = PersistentTaskAuthority(store=store)
    tasks.write_research_decision_package(package)
    tasks.write_task_center_admission(request)
    tasks.write_state_transition(transition)
    tasks.write_state_explanation(explanation)
    tasks.write_authority_snapshot(
        research_decision_package=package,
        campaign_spec=campaign,
        task_graph=graph,
        admission=admission,
        transition=transition,
        explanation=explanation,
    )
    snapshot = tasks.read_authority_snapshot(
        admission.admission_id,
        package_model_type=ResearchDecisionPackageModel,
        campaign_model_type=type(campaign),
        task_graph_model_type=type(graph),
        snapshot_ref=authority_snapshot_ref(admission.admission_id, 1),
    )
    assert snapshot is not None
    context = {
        "research_decision_package_ref": package.research_decision_package_id,
        "research_decision_package_version": 1,
        "research_decision_package_sha256": hashes["research_decision_package"],
        "method_decision_ref": method.method_decision_id,
        "method_decision_version": 1,
        "method_decision_sha256": hashes["method_decision"],
        "modeling_decision_ref": modeling.modeling_decision_id,
        "modeling_decision_version": 1,
        "modeling_decision_sha256": hashes["modeling_decision"],
        "parameter_decision_set_refs": [parameter.parameter_decision_set_id],
        "parameter_decision_set_versions": [1],
        "parameter_decision_set_sha256": [hashes["parameter_decision_set"]],
        "task_graph_ref": graph.task_graph_id,
        "task_node_ref": node.node_id,
        "task_center_admission_ref": admission.admission_id,
        "state_center_snapshot_ref": authority_snapshot_ref(admission.admission_id, 1),
        "state_center_snapshot_sha256": snapshot.payload_sha256,
    }
    return database, context


def mcp_request(process: subprocess.Popen[bytes], request: dict[str, Any]) -> dict[str, Any]:
    body = json.dumps(request, ensure_ascii=False).encode("utf-8")
    assert process.stdin is not None
    process.stdin.write(body + b"\n")
    process.stdin.flush()
    assert process.stdout is not None
    line = process.stdout.readline()
    assert line, (
        process.stderr.read().decode("utf-8", errors="replace") if process.stderr else "MCP exited"
    )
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
    authority_context = getattr(process, "_chem_authority_context", None)
    execution_tools = {
        "remote_submit_short_smoke_job",
        "remote_collect_vasp_artifacts",
        "remote_collect_gaussian_outputs",
        "transfer_collect_task_artifacts_with_hash",
        "remote_stage_gaussian_bundle",
        "remote_submit_gaussian_slurm",
        "remote_submit_canonical_gaussian_task",
        "remote_submit_gaussian_batch_from_manifest",
        "gaussian_submit_ready_task",
        "gaussian_prepare_and_submit_missing_tasks",
        "remote_rehome_own_pending_gaussian_job",
        "remote_task_materialize_dirs",
    }
    if authority_context is not None and name in execution_tools:
        arguments = {
            **arguments,
            "decision_context": arguments.get("decision_context", authority_context),
            "execution_binding": arguments.get(
                "execution_binding",
                {
                    "attempt_ref": f"test-execution-{name}-{request_id}",
                    "action_id": f"test-action-{name}-{request_id}",
                    "action_kind": "prepare",
                    "attempt_number": 1,
                    "authorization_ref": {
                        "ref_id": "authorization.mcp.gaussian.fixture",
                        "ref_type": "authorization_ticket",
                    },
                    "input_refs": [{"ref_id": "input.mcp.fixture", "ref_type": "input_manifest"}],
                    "input_sha256": "0" * 64,
                    "idempotency_key": f"test-idempotency-{name}-{request_id}",
                },
            ),
        }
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


def start_mcp_server(
    server: str,
    *,
    env_overrides: dict[str, str] | None = None,
    fixture_evidence_root: Path | None = None,
) -> subprocess.Popen[bytes]:
    env = os.environ.copy()
    env.setdefault("CHEM_COMPUTE_REPO_ROOT", str(ROOT))
    env.setdefault("OPENBLAS_NUM_THREADS", "1")
    package_paths = sorted((ROOT / "packages").glob("*/src"))
    existing_pythonpath = env.get("PYTHONPATH")
    env["PYTHONPATH"] = os.pathsep.join(
        [str(path) for path in package_paths]
        + ([existing_pythonpath] if existing_pythonpath else [])
    )
    env.update(env_overrides or {})
    if "CHEM_COMPUTE_PROJECT_ROOT" not in env:
        env["CHEM_COMPUTE_PROJECT_ROOT"] = tempfile.mkdtemp(prefix="chem-mcp-project-")
    authority_context: dict[str, object] | None = None
    explicit_authority = env_overrides and "CHEM_COMPUTE_AUTHORITY_DB" in env_overrides
    if server in {"gaussian", "remote-cluster", "remote-transfer"} and not explicit_authority:
        if fixture_evidence_root is not None:
            evidence_root = fixture_evidence_root.resolve(strict=True)
            # Keep the test's explicitly scoped ticket/evidence boundary, with
            # a fresh authority database for each subprocess under that root.
            authority_root = Path(tempfile.mkdtemp(prefix="chem-mcp-authority-", dir=evidence_root))
        else:
            fixture_dir = Path(tempfile.mkdtemp(prefix="chem-mcp-authority-"))
            evidence_root = fixture_dir / "evidence"
            evidence_root.mkdir()
            authority_root = evidence_root
        database_path, authority_context = persistent_authority_fixture(authority_root)
        env["CHEM_COMPUTE_AUTHORITY_DB"] = str(database_path)
        env["CHEM_COMPUTE_EVIDENCE_ROOT"] = str(evidence_root)
    # Authorization tests historically supplied only a ticket root. The
    # runtime now requires every ticket root to live under an explicit
    # evidence root, so derive a per-test parent solely for this fixture.
    if env.get("CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT") and not env.get(
        "CHEM_COMPUTE_EVIDENCE_ROOT"
    ):
        env["CHEM_COMPUTE_EVIDENCE_ROOT"] = str(
            Path(env["CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT"]).resolve().parent
        )
    process = subprocess.Popen(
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
    if authority_context is not None:
        process._chem_authority_context = authority_context  # type: ignore[attr-defined]
    return process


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


def file_sha256_ref(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def vasp_poscar_symbols(path: Path) -> list[str]:
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    return lines[5].split() if len(lines) > 5 else ["Pt", "H"]


def vasp_potcar_symbols(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8", errors="replace")
    return re.findall(r"VRHFIN\s*=\s*([A-Za-z][A-Za-z]?)\s*:", text) or ["Pt", "H"]


def parameter_decision_refs(ref: str = "fixture") -> dict[str, str]:
    return {
        "research_decision_package_ref": f"research-decision-package:{ref}",
        "method_decision_ref": f"method-decision:{ref}",
        "modeling_decision_ref": f"modeling-decision:{ref}",
        "parameter_decision_set_ref": f"parameter-decision-set:{ref}",
    }


def vasp_parameter_reasons_for(workdir: Path) -> dict[str, str]:
    reasons: dict[str, str] = {}
    for raw_line in (workdir / "INCAR").read_text(encoding="utf-8").splitlines():
        line = raw_line.split("!", 1)[0].split("#", 1)[0]
        for assignment in line.split(";"):
            if "=" not in assignment:
                continue
            name = assignment.split("=", 1)[0].strip().upper()
            if name:
                reasons[name] = f"Fixture parameter decision reason for {name}."
    return reasons


def vasp_submit_input_bundle_refs(ref: str, *, workdir: Path | None = None) -> dict[str, object]:
    file_specs = {
        "INCAR": ("control", f"sha256:{ref}-incar", 24),
        "KPOINTS": ("kpoints", f"sha256:{ref}-kpoints", 26),
        "POSCAR": ("structure", f"sha256:{ref}-poscar", 80),
        "POTCAR": ("licensed_potential", f"sha256:{ref}-potcar", 24),
    }
    if workdir is not None:
        file_specs = {
            name: (role, file_sha256_ref(workdir / name), (workdir / name).stat().st_size)
            for name, (role, _hash, _size) in file_specs.items()
        }
        poscar_symbols = vasp_poscar_symbols(workdir / "POSCAR")
        potcar_symbols = vasp_potcar_symbols(workdir / "POTCAR")
    else:
        poscar_symbols = ["Pt", "H"]
        potcar_symbols = ["Pt", "H"]
    file_manifest = {
        name: {"role": role, "content_hash": content_hash, "byte_size": byte_size}
        for name, (role, content_hash, byte_size) in file_specs.items()
    }
    file_manifest["POTCAR"] = {
        **file_manifest["POTCAR"],
        "licensed_material": True,
        "content_redacted": True,
    }
    potcar_hash = file_manifest["POTCAR"]["content_hash"]
    potcar_size = file_manifest["POTCAR"]["byte_size"]
    return {
        "input_bundle_ref": f"input-bundle:{ref}",
        "input_bundle_manifest_ref": f"input-bundle-manifest:{ref}",
        "input_bundle_gate_ref": f"input-bundle-gate:{ref}",
        "input_bundle_gate_status": "PASS",
        "final_input_materialization_preflight_ref": f"vasp-final-input-preflight:{ref}",
        "materialization_authorization_preview_ref": (
            f"vasp-materialization-authorization-preview:{ref}"
        ),
        "input_bundle_summary": {
            "input_bundle_ref": f"input-bundle:{ref}",
            "input_bundle_manifest_ref": f"input-bundle-manifest:{ref}",
            "input_bundle_gate_ref": f"input-bundle-gate:{ref}",
            "input_bundle_gate_status": "PASS",
            "final_input_materialization_preflight_ref": (f"vasp-final-input-preflight:{ref}"),
            "materialization_authorization_preview_ref": (
                f"vasp-materialization-authorization-preview:{ref}"
            ),
            "workdir": str(workdir) if workdir is not None else None,
            "materialization_preflight": {
                "preflight_ref": f"vasp-final-input-preflight:{ref}",
                "status": "PASS",
                "final_input_approved": False,
                "materialization_permitted": False,
            },
            "materialization_authorization_preview": {
                "authorization_preview_ref": (f"vasp-materialization-authorization-preview:{ref}"),
                "status": "PASS",
                "materialization_permitted": False,
            },
            "file_manifest": file_manifest,
            "potcar_summary": {
                "status": "ok",
                "potcar_spec_ref": f"potcar-spec:{ref}",
                "poscar_symbols": poscar_symbols,
                "potcar_symbols": potcar_symbols,
                "entry_count": len(potcar_symbols),
                "content_hash": potcar_hash,
                "byte_size": potcar_size,
                "licensed_material": True,
                "content_redacted": True,
                "content_preview": None,
                "problems": [],
            },
        },
    }


def vasp_submit_structure_package_refs(
    ref: str, *, task_family: str = "static", workdir: Path | None = None
) -> dict[str, object]:
    structure_hash = file_sha256_ref(workdir / "POSCAR") if workdir is not None else f"sha256:{ref}"
    return {
        "structure_package_ref": f"structure-package:{ref}",
        "source_artifact_ref": f"source-artifact:{ref}",
        "canonical_object_ref": f"canonical-structure:{ref}",
        "conversion_receipt_ref": f"conversion-receipt:{ref}",
        "lineage_ref": f"structure-lineage:{ref}",
        "task_family_structure_gate_ref": f"structure-gate:{ref}",
        "task_family_structure_gate_status": "PASS",
        "structure_package_summary": {
            "structure_package_ref": f"structure-package:{ref}",
            "source_artifact_ref": f"source-artifact:{ref}",
            "canonical_object_ref": f"canonical-structure:{ref}",
            "conversion_receipt_ref": f"conversion-receipt:{ref}",
            "lineage_ref": f"structure-lineage:{ref}",
            "task_family_structure_gate_ref": f"structure-gate:{ref}",
            "task_family_structure_gate_status": "PASS",
            "source_artifact": {
                "source_artifact_ref": f"source-artifact:{ref}",
                "content_hash": structure_hash,
            },
            "canonical_object": {
                "canonical_object_id": f"canonical-structure:{ref}",
                "source_artifact_ref": f"source-artifact:{ref}",
                "structure_hash": structure_hash,
            },
            "conversion_receipt": {
                "conversion_receipt_id": f"conversion-receipt:{ref}",
                "input_ref": f"source-artifact:{ref}",
                "output_ref": f"canonical-structure:{ref}",
                "input_content_hash": structure_hash,
                "output_content_hash": structure_hash,
            },
            "lineage": {
                "lineage_ref": f"structure-lineage:{ref}",
                "parent_refs": [f"source-artifact:{ref}"],
                "output_ref": f"canonical-structure:{ref}",
            },
            "task_family_structure_gate": {
                "gate_ref": f"structure-gate:{ref}",
                "status": "PASS",
                "task_family": task_family,
            },
            "handoff_manifest": {
                "source_artifact": {"content_hash": structure_hash},
                "canonical_object": {"structure_hash": structure_hash},
                "conversion_receipt": {
                    "input_content_hash": structure_hash,
                    "output_content_hash": structure_hash,
                },
            },
        },
    }


def vasp_submit_preflight_refs(ref: str, *, workdir: Path, task_family: str) -> dict[str, object]:
    return {
        **vasp_submit_structure_package_refs(ref, task_family=task_family, workdir=workdir),
        **vasp_submit_input_bundle_refs(ref, workdir=workdir),
        **parameter_decision_refs(ref),
        "parameter_reasons": vasp_parameter_reasons_for(workdir),
    }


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
