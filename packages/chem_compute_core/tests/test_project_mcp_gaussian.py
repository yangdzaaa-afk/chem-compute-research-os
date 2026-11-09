from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any

import pytest
from _mcp_test_helpers import (
    ROOT,
    call_mcp_tool,
    initialize_mcp,
)
from _mcp_test_helpers import (
    start_mcp_server as _start_mcp_server,
)


@pytest.fixture(autouse=True)
def scoped_gaussian_project(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("CHEM_COMPUTE_PROJECT_ROOT", str(tmp_path))
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(tmp_path))
    monkeypatch.setenv("CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT", str(tmp_path))
    # Every remote response is a fixture. A missed mock must fail locally:
    # Python cannot execute the SSH host argument as a script or open a network connection.
    monkeypatch.setenv("CHEM_COMPUTE_COMMAND_SSH", sys.executable)


def start_mcp_server(server: str, *, env_overrides: dict[str, str] | None = None) -> Any:
    return _start_mcp_server(
        server,
        env_overrides=env_overrides,
        fixture_evidence_root=Path(os.environ["CHEM_COMPUTE_EVIDENCE_ROOT"]),
    )


def gaussian_submit_chain_refs(ref: str = "fixture") -> dict[str, str]:
    return {
        "canonical_molecule_ref": f"canonical-molecule:{ref}",
        "charge_spin_readiness_ref": f"charge-spin-readiness:{ref}",
        "charge_spin_readiness_status": "PASS",
    }


def gaussian_decision_refs(ref: str = "fixture") -> dict[str, str]:
    return {
        "research_decision_package_ref": f"research-decision-package:{ref}",
        "method_decision_ref": f"method-decision:{ref}",
        "modeling_decision_ref": f"modeling-decision:{ref}",
        "parameter_decision_set_ref": f"parameter-decision-set:{ref}",
    }


def write_gaussian_submit_scope_ticket(workdir: Path, *, scope: str | None = None) -> Path:
    ticket_path = workdir / "authorization.submit.yaml"
    authorized_scope = scope or workdir.as_posix()
    ticket_root = Path(os.environ["CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT"]).resolve()
    policy_digest = hashlib.sha256(os.path.normcase(str(ticket_root)).encode()).hexdigest()[:16]
    ticket_path.write_text(
        "\n".join(
            [
                "authorization_id: auth.test-gaussian-canonical-submit",
                "purpose: fixture-only canonical Gaussian submit",
                "operator: assistant",
                "target: yzw-cluster",
                "resource_budget: max_nodes=1 max_ntasks=52 max_walltime=00:10:00",
                "walltime_budget: max_walltime=00:10:00",
                "allowed_commands:",
                "- submit_canonical_slurm",
                f"stop_condition: stop if path outside {authorized_scope} or resources exceed max_nodes=1 max_ntasks=52",
                "created_at: '2026-07-19T00:00:00Z'",
                "expires_at: '2099-01-01T00:00:00Z'",
                f"ticket_root: {ticket_root}",
                f"ticket_root_policy_id: authorization-ticket-root.v1:{policy_digest}",
                "",
            ]
        ),
        encoding="utf-8",
    )
    return ticket_path


def write_exact_remote_mutation_ticket(
    path: Path, *, command: str, scope: str, expected_artifacts: list[str]
) -> Path:
    ticket_root = Path(os.environ["CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT"]).resolve()
    policy_digest = hashlib.sha256(os.path.normcase(str(ticket_root)).encode()).hexdigest()[:16]
    path.write_text(
        "\n".join(
            [
                "authorization_id: auth.test-exact-remote-mutation",
                "purpose: fixture-only exact remote mutation",
                "operator: assistant",
                "target: yzw-cluster",
                "resource_budget: max_nodes=1 max_ntasks=8 max_walltime=00:10:00",
                "walltime_budget: max_walltime=00:10:00",
                "allowed_commands:",
                f"- {json.dumps(command)}",
                "expected_artifacts:",
                *[f"- {json.dumps(artifact)}" for artifact in expected_artifacts],
                f"stop_condition: stop if path outside {scope}",
                "created_at: '2026-07-19T00:00:00Z'",
                "expires_at: '2099-01-01T00:00:00Z'",
                f"ticket_root: {ticket_root}",
                f"ticket_root_policy_id: authorization-ticket-root.v1:{policy_digest}",
                "",
            ]
        ),
        encoding="utf-8",
    )
    return path


def import_gaussian_server():
    root = Path(__file__).resolve().parents[3]
    mcp_path = str(root / "tools" / "mcp")
    if mcp_path not in sys.path:
        sys.path.insert(0, mcp_path)
    return __import__("tools.mcp.servers.gaussian", fromlist=["gaussian"])


@pytest.mark.parametrize(
    "path",
    [
        "relative/task",
        "/home/gengzi/other-project/task",
        "/home/gengzi/yzw/gaussian/../escape",
        r"D:\\home\\gengzi\\yzw\\gaussian\\task",
        "/home/$USER/yzw/gaussian/task",
    ],
)
def test_gaussian_legacy_remote_path_policy_rejects_noncanonical_paths(path: str) -> None:
    gaussian = import_gaussian_server()
    assert gaussian._gaussian_remote_path_blocker(path) is not None


def test_gaussian_legacy_remote_path_policy_accepts_literal_controlled_child() -> None:
    gaussian = import_gaussian_server()
    assert gaussian._gaussian_remote_path_blocker("/home/gengzi/yzw/gaussian/task") is None


def test_gaussian_parameter_reason_coverage_blocks_missing_method_reason() -> None:
    gaussian = import_gaussian_server()

    payload = gaussian.gaussian_parameter_reason_coverage(
        {
            "route": "#p wb97xd/def2tzvp opt freq",
            "link0": {"nprocshared": 52, "mem": "120GB", "chk": "job.chk"},
            "charge": 0,
            "multiplicity": 1,
            "task_family": "opt_freq",
            "parameter_reasons": {
                "basis": "Basis set follows the method decision for this molecule family.",
                "job_type": "Optimization plus frequency checks minimum character.",
                "charge": "Neutral molecule from the supplied source contract.",
                "multiplicity": "Closed-shell singlet from charge/spin readiness.",
            },
            "decision_refs": gaussian_decision_refs("opt-freq"),
        }
    )

    assert payload["gate_status"] == "BLOCK"
    assert "gaussian_critical_parameter_reasons_missing" in payload["blockers"]
    assert "method" in payload["missing_parameters"]
    assert payload["can_promote_to_success"] is False
    assert payload["publication_ready"] is False


def test_gaussian_parameter_reason_coverage_accepts_decision_backed_reasons() -> None:
    gaussian = import_gaussian_server()

    payload = gaussian.gaussian_parameter_reason_coverage(
        {
            "route": "#p wb97xd/def2tzvp opt freq scf=tight",
            "link0": {"nprocshared": 52, "mem": "120GB", "chk": "job.chk"},
            "charge": 0,
            "multiplicity": 1,
            "task_family": "opt_freq",
            "parameter_reasons": {
                "method": "Functional selected by the method decision.",
                "basis": "Basis set selected by the parameter decision set.",
                "job_type": "Opt+freq required for stationary-point qualification.",
                "charge": "Neutral charge follows the molecule source record.",
                "multiplicity": "Singlet state follows charge/spin readiness.",
                "nprocshared": "Core count follows the authorized cluster profile.",
                "mem": "Memory follows the queue resource plan.",
                "chk": "Checkpoint is required for restart and fchk conversion.",
                "opt_settings": "Default opt settings are accepted for this reproduction.",
                "freq": "Frequency calculation checks the optimized minimum.",
                "scf_settings": "Tight SCF was selected for stable frequencies.",
            },
            "decision_refs": gaussian_decision_refs("opt-freq"),
        }
    )

    assert payload["gate_status"] == "PASS"
    assert payload["blockers"] == []
    assert payload["missing_parameters"] == []
    assert {"method", "basis", "charge", "multiplicity"}.issubset(
        {item["name"] for item in payload["covered_parameters"]}
    )
    assert payload["gaussian_normal_termination"] is None


def test_gaussian_tools_report_modredundant_scan_and_spin_diagnostics(tmp_path: Path) -> None:
    gjf = tmp_path / "bad_scan.gjf"
    gjf.write_text(
        "%nprocshared=52\n"
        "%mem=120GB\n"
        "#p ub3lyp/6-31g(d) opt=modredundant\n\n"
        "scan\n\n"
        "0 2\n"
        "H 0 0 0\n"
        "H 0 0 1\n\n"
        "B 1 2 S 30 -0.100000\n",
        encoding="utf-8",
    )
    log_text = "\n".join(
        [
            " Entering Link 101",
            " B 1 2 S 30 -0.100000",
            " Wanted a floating point number as input.",
            " Found an integer as input.",
            " Error termination via Lnk1e in l101.exe",
            " S**2 before annihilation     1.0050,   after     0.7520",
        ]
    )
    log = tmp_path / "bad_scan.log"
    log.write_text(log_text, encoding="utf-8")

    process = start_mcp_server("gaussian")
    try:
        initialize_mcp(process)
        audit = call_mcp_tool(
            process,
            "gaussian_audit_modredundant",
            {"path": str(gjf), "max_nprocshared": 52, "max_memory_gb": 120},
            1,
        )
        assert audit["status"] == "BLOCK"
        assert "modredundant_scan_initial_value_missing" in audit["blockers"]
        assert audit["modredundant_findings"][0]["line_number"] == 10
        assert "B 1 2 S 30 -0.100000" in audit["modredundant_findings"][0]["line"]

        parsed = call_mcp_tool(process, "gaussian_parse_scan", {"path": str(log)}, 2)
        parsed_payload = parsed["parsed"]
        assert parsed_payload["failure_stage"] == "input_parsing"
        assert parsed_payload["failure_link"] == "l101.exe"
        assert parsed_payload["offending_token"] == "30"
        assert "modredundant" in parsed_payload["suggested_fix"].lower()

        gated = call_mcp_tool(process, "gaussian_gate_scan", {"path": str(log)}, 3)
        assert gated["status"] == "BLOCK"
        assert "scan_input_parse_error" in gated["blockers"]

        summary = call_mcp_tool(process, "gaussian_parse_log_summary", {"path": str(log)}, 4)
        spin = summary["parsed"]["spin_diagnostics"]
        assert spin["s2_before"] == 1.005
        assert spin["s2_after"] == 0.752
        assert spin["spin_contamination"] > 0.2
        assert summary["parsed"]["error_link"] == "l101.exe"

        text_summary = call_mcp_tool(
            process,
            "gaussian_parse_log_summary",
            {"log_text": log_text},
            5,
        )
        assert text_summary["status"] == "ok"
        assert text_summary["parsed"]["spin_diagnostics"]["s2_before"] == 1.005
        assert text_summary["parsed"]["failure_stage"] == "input_parsing"
    finally:
        process.kill()


def test_gaussian_route_check_accepts_guess_read_with_geom_allcheck() -> None:
    process = start_mcp_server("gaussian")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "gaussian_route_check",
            {
                "route": "#p uwB97XD/def2SVP Stable=Opt Guess=Read Geom=AllCheck SCRF=(SMD,Solvent=Ethanol) SCF=(XQC,NoVarAcc) NoSymm"
            },
            1,
        )
    finally:
        process.kill()

    assert payload["status"] == "PASS"
    assert "guess_read_without_geom_check" not in payload["warnings"]


def test_gaussian_gate_ignores_nonterminal_link9999_when_normal_termination(
    tmp_path: Path,
) -> None:
    log = tmp_path / "normal_with_history.log"
    log.write_text(
        "\n".join(
            [
                " Entering Link 9999 -- final archive step",
                " Charge = 0 Multiplicity = 3",
                " SCF Done:  E(UB3LYP) =  -100.123456 A.U. after 8 cycles",
                " Frequencies --   45.0  120.0  315.0",
                " S**2 before annihilation     2.0586,   after     2.0015",
                " Normal termination of Gaussian 16 at Thu Jul  2 08:58:19 2026.",
            ]
        ),
        encoding="utf-8",
    )
    process = start_mcp_server("gaussian")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "gaussian_gate_open_shell",
            {"path": str(log), "max_bytes": 50000000, "spin_tolerance": 0.01},
            1,
        )
    finally:
        process.kill()

    assert payload["status"] == "PASS"
    assert payload["blockers"] == []
    assert "failure_marker:link9999" not in payload["warnings"]
    assert payload["parsed"]["normal_termination"] is True
    assert payload["parsed"]["error_termination"] is False
    assert payload["parsed"]["failure_class"] == "none"


def test_gaussian_check_chk_reports_fchk_geometry_consistency(tmp_path: Path) -> None:
    chk = tmp_path / "job.chk"
    fchk = tmp_path / "job.fchk"
    log = tmp_path / "job.log"
    chk.write_bytes(b"checkpoint bytes")
    fchk.write_text(
        "Number of atoms                            I                2\n"
        "Current cartesian coordinates              R   N=           6\n"
        " 0.00000000E+00 0.00000000E+00 0.00000000E+00\n"
        " 0.00000000E+00 0.00000000E+00 7.40000000E-01\n",
        encoding="utf-8",
    )
    log.write_text("Normal termination of Gaussian 16\n", encoding="utf-8")

    process = start_mcp_server("gaussian")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "gaussian_check_chk",
            {"chk_path": str(chk), "fchk_path": str(fchk), "log_path": str(log)},
            1,
        )
    finally:
        process.kill()

    assert payload["status"] == "ok"
    assert payload["chk"]["exists"] is True
    assert payload["fchk"]["exists"] is True
    assert payload["consistency"]["normal_termination"] is True
    assert payload["final_geometry"]["atom_count"] == 2


def test_gaussian_high_level_tools_expose_authorization_manifest_and_workfiles(
    tmp_path: Path,
) -> None:
    ticket = tmp_path / "auth.yaml"
    ticket.write_text(
        "\n".join(
            [
                "authorization_id: gaussian-test",
                "purpose: gaussian test",
                "operator: codex",
                "target: yzw-cluster",
                "resource_budget: small",
                "walltime_budget: 00:30:00",
                "allowed_commands:",
                "  - sinfo",
                "  - squeue",
                "  - sbatch",
                "  - scontrol show job",
                "  - sacct",
                "  - mkdir",
                "  - scp",
                "  - rsync",
                "expected_artifacts:",
                "  - log",
                "stop_condition: stop",
                "created_at: 2026-07-01T00:00:00Z",
                "expires_at: 2099-01-01T00:00:00Z",
                "",
            ]
        ),
        encoding="utf-8",
    )
    task_dir = tmp_path / "task_1"
    task_dir.mkdir()
    (task_dir / "input.gjf").write_text("#p hf/sto-3g sp\n\n", encoding="utf-8")
    review = tmp_path / "review.json"
    review.write_text('{"status":"ok"}', encoding="utf-8")
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "tasks": [
                    {
                        "id": "task-1",
                        "name": "gaussian_task_1",
                        "local_dir": str(task_dir),
                        "remote_dir": "/home/gengzi/yzw/gaussian/task_1",
                        "node": "cn8",
                        "partition": "64cores",
                        "cpus": 64,
                        "mem": "160GB",
                        "parent": "parent_1",
                        "pre_submit_review": str(review),
                    }
                ]
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    work_root = tmp_path / "pytest-1205" / "workfiles"
    indexed_task = work_root / "campaign" / "task_1"
    indexed_task.mkdir(parents=True)
    (indexed_task / "input.gjf").write_text("#p hf/sto-3g sp\n\n", encoding="utf-8")

    process = start_mcp_server("gaussian")
    try:
        initialize_mcp(process)
        auth = call_mcp_tool(
            process,
            "remote_validate_compute_authorization",
            {
                "target": "yzw-cluster",
                "authorization_ticket_path": str(ticket),
                "intended_actions": ["sinfo", "squeue", "sbatch", "rsync"],
                "intended_nodes": ["cn8"],
                "intended_task_prefix": "gaussian_task_",
            },
            1,
        )
        assert auth["status"] == "ok"
        assert auth["authorized"] is True
        assert "sbatch" in auth["allowed_commands"]
        assert auth["blockers"] == []
        expired_ticket = tmp_path / "expired_auth.yaml"
        expired_ticket.write_text(
            ticket.read_text(encoding="utf-8").replace(
                "expires_at: 2099-01-01T00:00:00Z",
                "expires_at: 2000-01-01T00:00:00Z",
            ),
            encoding="utf-8",
        )
        expired_auth = call_mcp_tool(
            process,
            "remote_validate_compute_authorization",
            {
                "target": "yzw-cluster",
                "authorization_ticket_path": str(expired_ticket),
                "intended_actions": ["sbatch"],
                "intended_nodes": ["cn8"],
            },
            11,
        )
        assert expired_auth["status"] == "BLOCK"
        assert "authorization_expired" in expired_auth["blockers"]

        batch = call_mcp_tool(
            process,
            "remote_submit_gaussian_batch_from_manifest",
            {
                "target": "yzw-cluster",
                "manifest_path": str(manifest),
                "authorization_ticket_path": str(ticket),
                "dry_run": True,
                "max_submissions": 1,
                **gaussian_submit_chain_refs("task-1"),
            },
            2,
        )
        assert batch["status"] == "ok"
        assert batch["dry_run"] is True
        assert batch["submissions"][0]["name"] == "gaussian_task_1"
        assert batch["submissions"][0]["status"] == "planned"
        assert "#SBATCH --cpus-per-task=64" in batch["submissions"][0]["slurm_script"]
        assert batch["submissions"][0]["resource_contract"]["exclusive"] is True

        ready_task = call_mcp_tool(
            process,
            "gaussian_submit_ready_task",
            {
                "target": "yzw-cluster",
                "manifest_path": str(manifest),
                "authorization_ticket_path": str(ticket),
                "dry_run": True,
                **gaussian_submit_chain_refs("task-1"),
            },
            21,
        )
        assert ready_task["status"] == "ok"
        assert ready_task["submission"]["name"] == "gaussian_task_1"
        assert ready_task["submission"]["status"] == "planned"

        missing_batch = call_mcp_tool(
            process,
            "gaussian_prepare_and_submit_missing_tasks",
            {
                "target": "yzw-cluster",
                "manifest_path": str(manifest),
                "authorization_ticket_path": str(ticket),
                "dry_run": True,
                **gaussian_submit_chain_refs("task-1"),
            },
            22,
        )
        assert missing_batch["status"] == "ok"
        assert missing_batch["submissions"][0]["name"] == "gaussian_task_1"

        index = call_mcp_tool(
            process,
            "gaussian_index_workfiles",
            {
                "work_root": str(work_root),
                "campaign_id": "campaign",
                "remote_root": "/home/gengzi/yzw/gaussian/campaign",
            },
            3,
        )
        assert index["status"] == "ok"
        assert index["tasks"][0]["task_name"] == "task_1"
        assert index["tasks"][0]["latest_state"] == "STAGED"
        assert index["tasks"][0]["submitted_job_ids"] == []
        assert index["tasks"][0]["ready_to_submit"] is False
        assert "missing_review" in index["tasks"][0]["blockers"]
        assert index["tasks"][0]["remote_dir"].endswith("/campaign/task_1")
    finally:
        process.kill()


def test_remote_validate_compute_authorization_accepts_allowed_actions(
    tmp_path: Path,
) -> None:
    ticket = tmp_path / "auth_actions.yaml"
    ticket.write_text(
        "\n".join(
            [
                "authorization_id: gaussian-actions",
                "target: yzw-cluster",
                "allowed_actions:",
                "  - submit_gaussian",
                "allowed_nodes:",
                "  - cn7",
                "expires_at: 2099-01-01T00:00:00Z",
                "",
            ]
        ),
        encoding="utf-8",
    )
    process = start_mcp_server("gaussian")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_validate_compute_authorization",
            {
                "target": "yzw-cluster",
                "authorization_ticket_path": str(ticket),
                "intended_actions": ["submit_gaussian"],
                "intended_nodes": ["cn7"],
                "intended_task_prefix": "ni_zn_",
            },
            1,
        )
    finally:
        process.kill()

    assert payload["status"] == "ok"
    assert payload["authorized"] is True
    assert payload["missing_actions"] == []
    assert payload["blockers"] == []
    assert "submit_gaussian" in payload["allowed_actions"]


def test_gaussian_submit_ready_task_blocks_missing_canonical_molecule_and_charge_spin_refs(
    tmp_path: Path,
) -> None:
    ticket = tmp_path / "auth.yaml"
    ticket.write_text(
        "\n".join(
            [
                "authorization_id: gaussian-molecule-gate",
                "target: yzw-cluster",
                "allowed_commands:",
                "  - sbatch",
                "  - sinfo",
                "  - squeue",
                "  - mkdir",
                "  - scp",
                "expires_at: 2099-01-01T00:00:00Z",
                "",
            ]
        ),
        encoding="utf-8",
    )
    task_dir = tmp_path / "task_1"
    task_dir.mkdir()
    (task_dir / "input.gjf").write_text("#p hf/sto-3g sp\n\n0 1\nH 0 0 0\n\n", encoding="utf-8")
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "tasks": [
                    {
                        "id": "task-1",
                        "name": "gaussian_task_1",
                        "local_dir": str(task_dir),
                        "remote_dir": "/home/gengzi/yzw/gaussian/task_1",
                        "node": "cn8",
                        "partition": "64cores",
                        "cpus": 64,
                        "mem": "160GB",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    process = start_mcp_server("gaussian")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "gaussian_submit_ready_task",
            {
                "target": "yzw-cluster",
                "manifest_path": str(manifest),
                "authorization_ticket_path": str(ticket),
                "dry_run": True,
            },
            1,
        )
    finally:
        process.kill()

    assert payload["status"] == "BLOCK"
    assert "molecule_readiness_refs_missing" in payload["blockers"]
    gate = payload["molecule_readiness"]
    assert gate["status"] == "BLOCK"
    assert {
        "canonical_molecule_ref",
        "charge_spin_readiness_ref",
    }.issubset(set(gate["missing_refs"]))
    assert gate["can_promote_to_success"] is False
    assert payload["can_promote_to_claim_evidence"] is False

    alias_ticket = tmp_path / "auth_action_alias.yaml"
    alias_ticket.write_text(
        ticket.read_text(encoding="utf-8").replace(
            "  - submit_gaussian",
            "  - submit_gaussian_slurm\n  - submit_canonical_gaussian_task",
        ),
        encoding="utf-8",
    )
    process = start_mcp_server("gaussian")
    try:
        initialize_mcp(process)
        alias_payload = call_mcp_tool(
            process,
            "remote_validate_compute_authorization",
            {
                "target": "yzw-cluster",
                "authorization_ticket_path": str(alias_ticket),
                "intended_actions": ["submit_gaussian"],
                "intended_nodes": ["cn7"],
            },
            1,
        )
    finally:
        process.kill()

    assert alias_payload["status"] == "ok"
    assert alias_payload["missing_actions"] == []


def test_gaussian_submit_ready_task_accepts_explicit_manual_molecule_source_contract() -> None:
    gaussian = import_gaussian_server()
    missing_contract = gaussian.build_gaussian_molecule_readiness_gate(
        {
            "charge_spin_readiness_ref": "charge-spin-readiness:manual",
            "charge_spin_readiness_status": "PASS",
        }
    )
    manual_contract = gaussian.build_gaussian_molecule_readiness_gate(
        {
            "manual_molecule_source_contract": {
                "source_ref": "manual-molecule-source:operator-geometry",
                "operator": "codex",
                "reason": "operator supplied reproduction geometry",
                "qualification_ceiling": "manual_reproduction_only",
                "forbid_claim_evidence": True,
            },
            "charge_spin_readiness_ref": "charge-spin-readiness:manual",
            "charge_spin_readiness_status": "PASS",
        }
    )

    assert missing_contract["status"] == "BLOCK"
    assert "molecule_source_contract_missing" in missing_contract["blockers"]

    readiness = manual_contract
    assert readiness["status"] == "PASS"
    assert readiness["source_mode"] == "manual_reproduction"
    assert readiness["manual_molecule_source_contract"]["source_ref"].startswith(
        "manual-molecule-source:"
    )
    assert readiness["can_promote_to_claim_evidence"] is False


def test_gaussian_submit_ready_task_prefers_canonical_molecule_over_invalid_manual_contract() -> (
    None
):
    gaussian = import_gaussian_server()
    readiness = gaussian.build_gaussian_molecule_readiness_gate(
        {
            "canonical_molecule_ref": "canonical-molecule:fixture",
            "manual_molecule_source_contract": {"source_ref": "manual-molecule-source:partial"},
            "charge_spin_readiness_ref": "charge-spin-readiness:fixture",
            "charge_spin_readiness_status": "PASS",
        }
    )

    assert readiness["status"] == "PASS"
    assert readiness["source_mode"] == "canonical_molecule"
    assert readiness["manual_molecule_source_contract"] is None
    assert readiness["blockers"] == []


def test_remote_validate_compute_authorization_accepts_target_alias_default(
    tmp_path: Path,
) -> None:
    ticket = tmp_path / "auth_alias.yaml"
    ticket.write_text(
        "\n".join(
            [
                "authorization_id: gaussian-target-alias",
                "target: yzw-cluster",
                "allowed_actions:",
                "  - submit_gaussian_slurm",
                "allowed_nodes:",
                "  - cn2",
                "expires_at: 2099-01-01T00:00:00Z",
                "",
            ]
        ),
        encoding="utf-8",
    )
    process = start_mcp_server("gaussian")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_validate_compute_authorization",
            {
                "target": "default",
                "authorization_ticket_path": str(ticket),
                "intended_actions": ["submit_gaussian_slurm"],
                "intended_nodes": ["cn2"],
                "intended_task_prefix": "ni_zn_",
            },
            1,
        )
    finally:
        process.kill()

    assert payload["status"] == "ok"
    assert payload["authorized"] is True
    assert payload["target"] == "default"
    assert payload["resolved_target"] == "yzw-cluster"
    assert payload["blockers"] == []


def test_gaussian_rewrite_link0_resources_updates_all_link1_sections(
    tmp_path: Path,
) -> None:
    source = tmp_path / "source.gjf"
    output = tmp_path / "fixed.gjf"
    source.write_text(
        "%chk=a.chk\n%nprocshared=104\n%mem=240GB\n#p wb97xd/def2tzvp opt\n\n"
        "title\n\n0 1\nH 0 0 0\n\n--Link1--\n"
        "%chk=a.chk\n%nprocshared=104\n%mem=240GB\n#p wb97xd/def2tzvp freq geom=check guess=read\n\n",
        encoding="utf-8",
    )
    process = start_mcp_server("gaussian")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "gaussian_rewrite_link0_resources",
            {
                "input_path": str(source),
                "output_path": str(output),
                "nprocshared": 64,
                "mem": "240GB",
                "apply_to_all_link1_sections": True,
                "validate_after_write": True,
            },
            1,
        )
    finally:
        process.kill()

    assert payload["status"] == "ok"
    assert payload["section_count"] == 2
    assert [change["old"]["nprocshared"] for change in payload["changes"]] == ["104", "104"]
    assert [change["new"]["nprocshared"] for change in payload["changes"]] == ["64", "64"]
    assert output.read_text(encoding="utf-8").count("%nprocshared=64") == 2
    assert "#p wb97xd/def2tzvp freq geom=check guess=read" in output.read_text(encoding="utf-8")


def test_remote_gaussian_progress_summarizes_scheduler_and_log_text() -> None:
    process = start_mcp_server("gaussian")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_gaussian_progress",
            {
                "target": "fixture",
                "job_ids": ["40870"],
                "include_scheduler": True,
                "include_log_stage": True,
                "fixture_squeue_stdout": (
                    "40870|104cores|ni_zn_conf2|gengzi|RUNNING|10:00|1|cn10|"
                    "/home/gengzi/yzw/gaussian/task\n"
                ),
                "fixture_log_text_by_job_id": {
                    "40870": " Entering Link 1 = l502.exe\n Cycle 12  E= -123.4\n"
                    " Step number 4 out of a maximum of 50\n",
                },
                "fixture_stderr_by_job_id": {"40870": ""},
            },
            1,
        )
    finally:
        process.kill()

    assert payload["status"] == "ok"
    assert payload["jobs"][0]["job_id"] == "40870"
    assert payload["jobs"][0]["scheduler_state"] == "RUNNING"
    assert payload["jobs"][0]["log_stage"]["current_link"] == "l502.exe"
    assert payload["jobs"][0]["log_stage"]["scf_cycle"] == 12
    assert payload["jobs"][0]["log_stage"]["opt_step"] == 4
    assert payload["jobs"][0]["stderr_empty"] is True


def test_remote_gaussian_progress_discovers_log_from_scheduler_workdir(tmp_path: Path) -> None:
    workdir = tmp_path / "remote_gaussian_task"
    workdir.mkdir()
    (workdir / "task.log").write_text(
        " Entering Link 1 = l401.exe\n"
        " Cycle 11 Pass 1 IDiag 1\n"
        " SCF Done:  E(UB3LYP) = -123.456 A.U. after 11 cycles\n",
        encoding="utf-8",
    )
    (workdir / "gaussian.40944.err").write_text("", encoding="utf-8")
    process = start_mcp_server("gaussian")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_gaussian_progress",
            {
                "target": "fixture",
                "job_ids": ["40944"],
                "include_scheduler": True,
                "include_log_stage": True,
                "fixture_squeue_stdout": (
                    f"40944|52cores2|ni_zn_task|gengzi|RUNNING|10:00|1|cn2|{workdir}\n"
                ),
            },
            1,
        )
    finally:
        process.kill()

    job = payload["jobs"][0]
    assert job["workdir"] == str(workdir)
    assert job["log_path"].endswith("task.log")
    assert job["log_stage"]["current_link"] == "l401.exe"
    assert job["log_stage"]["scf_cycle"] == 11
    assert job["stderr_empty"] is True


def test_gaussian_index_workfiles_merges_scheduler_state(tmp_path: Path) -> None:
    task = tmp_path / "ni_zn_phenethyl_reduced_cbr_relaxed_scan"
    task.mkdir()
    (task / "ni_zn_phenethyl_reduced_cbr_relaxed_scan.gjf").write_text(
        "#p wb97xd/def2svp sp\n\nscan\n\n0 1\nH 0 0 0\n\n",
        encoding="utf-8",
    )
    remote_root = "/home/gengzi/yzw/gaussian/project"
    remote_dir = f"{remote_root}/ni_zn_phenethyl_reduced_cbr_relaxed_scan"
    process = start_mcp_server("gaussian")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "gaussian_index_workfiles",
            {
                "work_root": str(tmp_path),
                "remote_root": remote_root,
                "include_scheduler_state": True,
                "fixture_squeue_stdout": (
                    "40913|52cores2|ni_zn_phenethyl_reduced_cbr_relaxed_scan|gengzi|"
                    f"RUNNING|1:00|1|cn2|{remote_dir}\n"
                ),
            },
            1,
        )
    finally:
        process.kill()

    indexed = payload["tasks"][0]
    assert indexed["latest_state"] == "RUNNING"
    assert indexed["submitted_job_ids"] == ["40913"]
    assert indexed["ready_to_submit"] is False
    assert "missing_review" not in indexed["blockers"]


def test_gaussian_expert_mcp_renders_parses_gates_and_recovers(tmp_path: Path) -> None:
    gjf = tmp_path / "water_opt_freq.gjf"
    log = tmp_path / "water_opt_freq.log"
    log.write_text(
        "\n".join(
            [
                " Entering Gaussian System",
                " SCF Done:  E(RB3LYP) =  -76.4000000000     A.U. after   10 cycles",
                " Optimization completed.",
                        " Stationary point found.",
                " Frequencies --   1600.0000  3700.0000  3800.0000",
                " Normal termination of Gaussian 16",
            ]
        ),
        encoding="utf-8",
    )
    process = start_mcp_server("gaussian")
    try:
        initialize_mcp(process)
        rendered = call_mcp_tool(
            process,
            "gaussian_render_opt_freq",
            {
                "output_path": str(gjf),
                "method": "B3LYP",
                "basis": "6-31G(d)",
                "title": "water opt freq",
                "charge": 0,
                "multiplicity": 1,
                "coordinates": "O 0 0 0\nH 0 0 0.96\nH 0.91 0 -0.24",
                "checkpoint": "water.chk",
                "memory": "2GB",
                "nprocshared": 2,
            },
            1,
        )
        assert rendered["status"] == "ok"
        assert Path(rendered["path"]).exists()
        assert "# opt freq B3LYP/6-31G(d)" in gjf.read_text(encoding="utf-8")
        assert rendered["scheduler_completed"] is None
        assert rendered["gaussian_normal_termination"] is None
        assert rendered["publication_ready"] is False
        assert rendered["can_promote_to_success"] is False

        parsed = call_mcp_tool(process, "gaussian_parse_opt_freq", {"path": str(log)}, 2)
        assert parsed["status"] == "ok"
        assert parsed["gaussian_normal_termination"] is True
        assert parsed["parsed"]["last_scf_energy_hartree"] == -76.4
        assert parsed["parsed"]["imaginary_frequency_count"] == 0
        assert parsed["can_promote_to_success"] is False

        gate = call_mcp_tool(process, "gaussian_gate_minimum", {"path": str(log)}, 3)
        assert gate["status"] == "PASS"
        assert gate["scientific_gate_status"] == "PASS"
        assert gate["gaussian_normal_termination"] is True
        assert gate["publication_ready"] is False

        failure = call_mcp_tool(
            process,
            "gaussian_classify_error",
            {"log_text": "Error termination via Lnk1e in l9999.exe"},
            4,
        )
        assert failure["status"] == "ok"
        assert failure["failure_class"] in {"link9999", "unknown_failure"}

        recovery = call_mcp_tool(
            process,
            "gaussian_recovery_plan",
            {"failure_class": "scf_convergence", "path": str(log)},
            5,
        )
        assert recovery["status"] == "ok"
        assert recovery["options"]
        assert recovery["can_promote_to_success"] is False
    finally:
        process.kill()


def test_gaussian_checkpoint_tools_block_when_required_files_or_commands_missing(
    tmp_path: Path,
) -> None:
    process = start_mcp_server("gaussian")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "gaussian_formchk",
            {
                "backend": "local",
                "chk_path": str(tmp_path / "missing.chk"),
                "fchk_path": str(tmp_path / "missing.fchk"),
            },
            1,
        )
        assert payload["status"] == "BLOCK"
        assert "missing_input" in payload["blockers"]
        assert payload["can_promote_to_success"] is False
    finally:
        process.kill()


def test_gaussian_input_audit_accepts_checkpoint_only_inputs() -> None:
    process = start_mcp_server("gaussian")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "gaussian_audit_input",
            {
                "text": "%chk=parent.chk\n#p wb97xd/def2tzvp geom=allcheck guess=read stable=opt\n\nTitle\n\n"
            },
            1,
        )
        assert payload["status"] == "ok"
        assert payload["blockers"] == []
        assert payload["checkpoint_geometry"] is True
        assert payload["checkpoint_charge_multiplicity"] is True
    finally:
        process.kill()


def test_gaussian_modredundant_scan_accepts_explicit_scan_line_without_initial_value_block() -> (
    None
):
    process = start_mcp_server("gaussian")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "gaussian_audit_modredundant",
            {"text": "B 1 18 5.859779 S 15 -0.100000"},
            1,
        )
        assert payload["status"] == "ok"
        assert payload["blockers"] == []
        assert payload["modredundant_findings"] == []
    finally:
        process.kill()


def test_gaussian_log_summary_reports_wavefunction_stability() -> None:
    process = start_mcp_server("gaussian")
    text = "The wavefunction is stable under the perturbations considered.\nNormal termination of Gaussian 16\n"
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "gaussian_parse_log_summary",
            {"log_text": text},
            1,
        )
        assert payload["status"] == "ok"
        assert payload["parsed"]["normal_termination"] is True
        assert payload["parsed"]["wavefunction_stability"]["checked"] is True
        assert payload["parsed"]["wavefunction_stability"]["stable"] is True
    finally:
        process.kill()


def test_gaussian_remote_slurm_smoke_requires_authorization_ticket() -> None:
    process = start_mcp_server("gaussian")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "gaussian_remote_slurm_smoke",
            {"target": "default", "node": "cn7", "partition": "compute", "timeout_seconds": 30},
        )

        assert payload["status"] == "BLOCK"
        assert "authorization_ticket_required" in payload["blockers"]
        assert payload["side_effect_level"] == "P5_remote_scheduler_write"
        assert payload["scheduler_completed"] is False
        assert payload["can_promote_to_success"] is False
    finally:
        process.kill()


def test_gaussian_remote_file_write_requires_authorization(monkeypatch: Any) -> None:
    gaussian = import_gaussian_server()
    called: list[dict[str, Any]] = []

    def fake_run_remote_process(**kwargs: Any) -> dict[str, Any]:
        called.append(kwargs)
        return {"status": "completed", "stdout": "", "stderr": ""}

    monkeypatch.setattr(gaussian, "run_remote_process", fake_run_remote_process)

    payload = gaussian.gaussian_formchk(
        {
            "backend": "ssh",
            "target": "default",
            "workdir": "/home/example/gaussian",
            "chk_path": "job.chk",
            "fchk_path": "job.fchk",
        }
    )

    assert payload["status"] == "BLOCK"
    assert payload["blockers"] == ["authorization_ticket_required"]
    assert payload["authorization"]["authorized"] is False
    assert payload["side_effect_level"] == "P4_remote_file_write"
    assert called == []


def test_gaussian_remote_file_write_accepts_file_authorization(
    tmp_path: Path, monkeypatch: Any
) -> None:
    gaussian = import_gaussian_server()
    called: list[dict[str, Any]] = []
    ticket = tmp_path / "authorization.yaml"
    ticket.write_text(
        "target: yzw-cluster\nallowed_commands:\n  - formchk\nexpires_at: 2099-01-01T00:00:00Z\n",
        encoding="utf-8",
    )

    def fake_run_remote_process(**kwargs: Any) -> dict[str, Any]:
        called.append(kwargs)
        return {"status": "completed", "stdout": "", "stderr": ""}

    monkeypatch.setattr(gaussian, "run_remote_process", fake_run_remote_process)

    payload = gaussian.gaussian_formchk(
        {
            "backend": "ssh",
            "target": "default",
            "workdir": "/home/example/gaussian",
            "chk_path": "job.chk",
            "fchk_path": "job.fchk",
            "authorization_ticket_path": str(ticket),
        }
    )

    assert payload["status"] == "completed"
    assert payload["side_effect_level"] == "P4_remote_file_write"
    assert len(called) == 1
    assert called[0]["tool_id"] == "formchk"


def test_remote_rehome_own_pending_gaussian_job_requires_authorization() -> None:
    process = start_mcp_server("gaussian")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_rehome_own_pending_gaussian_job",
            {
                "job_id": "40123",
                "target_node": "cn7",
                "target_partition": "52cores2",
                "dry_run": False,
                "fixture_job_detail_stdout": (
                    "JobId=40123 JobName=g16 UserId=yangz(1000) "
                    "JobState=PENDING WorkDir=/home/example/gaussian\n"
                ),
            },
        )

        assert payload["status"] == "BLOCK"
        assert "authorization_ticket_required" in payload["blockers"]
        assert payload["authorization"]["authorized"] is False
        assert payload["side_effect_level"] == "P5_remote_scheduler_write"
    finally:
        process.kill()


def test_remote_gaussian_submit_requires_authorization_ticket(tmp_path: Path) -> None:
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "job.gjf").write_text(
        "# sp hf/sto-3g\n\nh2\n\n0 1\nH 0 0 0\nH 0 0 0.74\n\n", encoding="utf-8"
    )
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_submit_gaussian_slurm",
            {
                "backend": "local",
                "workdir": str(bundle),
                "input_file": "job.gjf",
                "job_name": "gaussian-test",
            },
            1,
        )
        assert payload["status"] == "BLOCK"
        assert "authorization_ticket_required" in payload["blockers"]
        assert payload["side_effect_level"] == "P5_remote_scheduler_write"
        assert payload["can_promote_to_success"] is False
    finally:
        process.kill()


def test_remote_gaussian_submit_slurm_consumes_resource_contract(tmp_path: Path) -> None:
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    ticket = tmp_path / "authorization.yaml"
    ticket.write_text("purpose: gaussian fixture submit\n", encoding="utf-8")
    (bundle / "job.gjf").write_text(
        "%nprocshared=52\n%mem=120GB\n# sp hf/sto-3g\n\nh2\n\n0 1\nH 0 0 0\nH 0 0 0.74\n\n",
        encoding="utf-8",
    )
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_submit_gaussian_slurm",
            {
                "backend": "local",
                "workdir": str(bundle),
                "input_file": "job.gjf",
                "job_name": "gaussian-test",
                "authorization_ticket_path": str(ticket),
                "resources": {
                    "nodes": 1,
                    "ntasks": 1,
                    "cpus_per_task": 52,
                    "mem": "120GB",
                    "exclusive": True,
                    "partition": "52cores2",
                },
                "dry_run": True,
                "render_only": True,
            },
            1,
        )
    finally:
        process.kill()

    script = payload["submission"]["script_text"]
    assert payload["status"] == "dry_run"
    assert not (bundle / "gaussian.sbatch").exists()
    assert payload["resource_contract"]["consumed_fields"] == [
        "cpus_per_task",
        "exclusive",
        "mem",
        "nodes",
        "ntasks",
        "partition",
    ]
    assert "#SBATCH --partition=52cores2" in script
    assert "#SBATCH --nodes=1" in script
    assert "#SBATCH --ntasks=1" in script
    assert "#SBATCH --cpus-per-task=52" in script
    assert "#SBATCH --mem=120GB" in script
    assert "#SBATCH --exclusive" in script
    assert "--cpus-per-task=52" in payload["submission"]["command_preview"]
    assert "--mem=120GB" in payload["submission"]["command_preview"]
    assert "--exclusive" in payload["submission"]["command_preview"]


def test_remote_gaussian_submit_slurm_accepts_resource_nodelist(tmp_path: Path) -> None:
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    ticket = tmp_path / "authorization.yaml"
    ticket.write_text("purpose: gaussian fixture submit\n", encoding="utf-8")
    (bundle / "job.gjf").write_text(
        "%nprocshared=52\n%mem=120GB\n# sp hf/sto-3g\n\nh2\n\n0 1\nH 0 0 0\nH 0 0 0.74\n\n",
        encoding="utf-8",
    )
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_submit_gaussian_slurm",
            {
                "backend": "local",
                "workdir": str(bundle),
                "input_file": "job.gjf",
                "job_name": "gaussian-test-cn2",
                "authorization_ticket_path": str(ticket),
                "resources": {
                    "nodes": 1,
                    "ntasks": 1,
                    "cpus_per_task": 52,
                    "mem": "120GB",
                    "partition": "52cores2",
                    "nodelist": "cn2",
                    "exclusive": True,
                },
                "dry_run": True,
                "render_only": True,
            },
            1,
        )
    finally:
        process.kill()

    assert payload["status"] == "dry_run"
    assert "nodelist" in payload["resource_contract"]["consumed_fields"]
    assert payload["resource_contract"]["resources"]["nodelist"] == "cn2"
    assert "#SBATCH --nodelist=cn2" in payload["submission"]["script_text"]
    assert "--nodelist=cn2" in payload["submission"]["command_preview"]


def test_remote_canonical_gaussian_submit_selects_authorized_node_and_writes_provenance(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "campaign" / "h2_sp"
    workdir.mkdir(parents=True)
    (workdir / "h2.gjf").write_text(
        "%nprocshared=52\n%mem=100GB\n#p hf/sto-3g sp\n\nh2\n\n0 1\nH 0 0 0\nH 0 0 0.74\n\n",
        encoding="utf-8",
    )
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        blocked = call_mcp_tool(
            process,
            "remote_submit_canonical_gaussian_task",
            {
                "backend": "local",
                "workdir": str(workdir),
                "logical_task_id": "h2_sp",
                "task_family": "sp",
                "authorized_nodes": ["cn7", "cn9"],
                "fixture_sinfo_stdout": "cn7|idle|52|0/52/0/52|\ncn9|mixed|64|32/0/32/64|\n",
            },
            1,
        )
        assert blocked["status"] == "BLOCK"
        assert blocked["blockers"] == ["authorization_ticket_required"]
        assert blocked["preflight"]["status"] == "PASS"

        payload = call_mcp_tool(
            process,
            "remote_submit_canonical_gaussian_task",
            {
                "backend": "local",
                "workdir": str(workdir),
                "input_file": "h2.gjf",
                "logical_task_id": "h2_sp",
                "task_family": "sp",
                "authorization_ticket_path": str(write_gaussian_submit_scope_ticket(workdir)),
                "authorized_nodes": ["cn7", "cn9"],
                "resources": {
                    "nodes": 1,
                    "ntasks": 1,
                    "cpus_per_task": 52,
                    "mem": "120GB",
                    "exclusive": True,
                    "nprocshared": 52,
                },
                "fixture_sinfo_stdout": "cn7|idle|52|0/52/0/52|\ncn9|mixed|64|32/0/32/64|\n",
                "fixture_squeue_stdout": "40700|64cores|other|yangz|RUNNING|1:00|1|cn9|/tmp/other\n",
                "fixture_sbatch_stdout": "Submitted batch job 40801\n",
            },
            2,
        )

        script = workdir / "chem_compute_gaussian_submit.sbatch"
        provenance = workdir / "chem_compute_gaussian_provenance.json"
        assert payload["status"] == "submitted"
        assert payload["job_id"] == "40801"
        assert payload["node"] == "cn7"
        assert payload["partition"]
        assert payload["preflight"]["status"] == "PASS"
        assert payload["resource_contract"]["status"] == "PASS"
        assert payload["active_conflict"]["status"] == "PASS"
        assert payload["link0_check"]["status"] == "PASS"
        assert payload["post_submit_verification"]["status"] == "SKIP"
        assert "--nodelist=cn7" in payload["submission"]["command_preview"]
        assert "--cpus-per-task=52" in payload["submission"]["command_preview"]
        assert "--mem=120GB" in payload["submission"]["command_preview"]
        assert "--exclusive" in payload["submission"]["command_preview"]
        script_text = script.read_text(encoding="utf-8")
        assert f"#SBATCH --chdir={workdir}" in script_text
        assert "#SBATCH --ntasks=1" in script_text
        assert "#SBATCH --cpus-per-task=52" in script_text
        assert "#SBATCH --mem=120GB" in script_text
        assert "#SBATCH --exclusive" in script_text
        assert "module load 'Gaussian/16.A03'" in script_text
        assert "'g16' < 'h2.gjf' > 'h2.log'" in script_text
        assert b"\r\n" not in script.read_bytes()
        assert b"\r\n" not in provenance.read_bytes()
        provenance_payload = json.loads(provenance.read_text(encoding="utf-8"))
        assert provenance_payload["engine"] == "gaussian"
        assert provenance_payload["logical_task_id"] == "h2_sp"
        assert provenance_payload["job_id"] == "40801"
        assert provenance_payload["node"] == "cn7"
        assert provenance_payload["runtime"]["cpus_per_task"] == 52
        assert provenance_payload["runtime"]["memory"] == "120GB"
        assert provenance_payload["runtime"]["exclusive"] is True
        assert provenance_payload["scheduler_completed"] is False
        assert provenance_payload["publication_ready"] is False
    finally:
        process.kill()


def test_remote_canonical_gaussian_submit_returns_structured_blockers_for_bad_state() -> None:
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_submit_canonical_gaussian_task",
            {
                "target": "yzw-cluster",
                "backend": "slurm",
                "workdir": r"D:\Program Files\Yangclaw\workspace\missing_gaussian_automation",
                "logical_task_id": "probe",
                "task_family": "gaussian",
                "timeout_seconds": 1,
            },
            1,
        )
        assert payload["status"] == "BLOCK"
        assert payload["blockers"] == ["authorization_ticket_required"]
        assert payload["preflight"]["status"] == "BLOCK"
        assert payload["preflight"]["reason"] == "authorization_required_before_remote_preflight"
        assert payload["node_strategy"]["status"] == "blocked"
        assert payload["node_strategy"]["reason"] == "authorization_required_before_node_selection"
        assert payload["job_id"] is None
        assert payload["remote_mutation_performed"] is False
        assert payload["can_promote_to_success"] is False
    finally:
        process.kill()


@pytest.mark.parametrize(
    "backend",
    ["slurm", "ssh", "scheduler", "remote-slurm", "remote_slurm", "SLURM", " SSH "],
)
def test_normalize_remote_submit_backend_preserves_remote_aliases(backend: str) -> None:
    mcp_path = str(ROOT / "tools" / "mcp")
    if mcp_path not in sys.path:
        sys.path.insert(0, mcp_path)
    import chem_mcp_server

    assert chem_mcp_server.normalize_remote_submit_backend(backend) == "remote"


def test_remote_canonical_gaussian_submit_rejects_invalid_backend_before_remote_calls(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mcp_path = str(ROOT / "tools" / "mcp")
    if mcp_path not in sys.path:
        sys.path.insert(0, mcp_path)
    import chem_mcp_server

    calls: list[str] = []

    def record_call(name: str):
        def _call(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
            calls.append(name)
            return {}

        return _call

    monkeypatch.setattr(
        chem_mcp_server,
        "validate_gaussian_authorization",
        lambda *_args, **_kwargs: {"status": "authorized"},
    )
    for name in (
        "gaussian_recovery_ledger_preflight",
        "build_gaussian_submit_preflight",
        "select_gaussian_submit_node",
        "run_remote_process",
        "run_process",
        "remote_scheduler",
    ):
        monkeypatch.setattr(chem_mcp_server, name, record_call(name))

    spec = next(
        item
        for item in chem_mcp_server.remote_cluster_tools()
        if item.name == "remote_submit_canonical_gaussian_task"
    )

    payload = spec.handler(
        {
            "backend": "typo",
            "workdir": "/home/gengzi/yzw/tp02-invalid-backend",
            "input_file": "h2.gjf",
            "authorization_ticket_path": "/tmp/valid-authorization-stub.yaml",
        }
    )

    assert payload["status"] == "BLOCK"
    assert payload["failure_class"] == "backend_invalid"
    assert payload["blockers"] == ["backend_must_be_local_remote_or_supported_alias"]
    assert payload["remote_preflight_performed"] is False
    assert payload["remote_mutation_performed"] is False
    assert calls == []


def test_remote_canonical_gaussian_submit_accepts_layout_policy_workdir(
    tmp_path: Path,
) -> None:
    logical_task_id = "ni_zn_phenethyl_neutral_adsorbed_opt_freq"
    stage_id = "attempt_0001"
    run_id = "node_resume_20260630"
    workdir = (
        tmp_path
        / "gaussian"
        / "projects"
        / "project_a"
        / "campaign_a"
        / logical_task_id
        / stage_id
        / run_id
    )
    input_dir = workdir / "input"
    input_dir.mkdir(parents=True)
    (input_dir / f"{logical_task_id}.gjf").write_text(
        "%nprocshared=52\n#p hf/sto-3g sp\n\nh2\n\n0 1\nH 0 0 0\nH 0 0 0.74\n\n",
        encoding="utf-8",
    )
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_submit_canonical_gaussian_task",
            {
                "backend": "local",
                "workdir": str(workdir),
                "logical_task_id": logical_task_id,
                "stage_id": stage_id,
                "run_id": run_id,
                "naming_policy": "campaign_logical_task_stage_run",
                "input_file": f"input/{logical_task_id}.gjf",
                "task_family": "opt_freq",
                "authorized_nodes": ["cn7"],
                "resources": {"cpus_per_task": 52, "nprocshared": 52},
                "fixture_sinfo_stdout": "cn7|idle|52|0/52/0/52|\n",
            },
            1,
        )
        assert payload["status"] == "BLOCK"
        assert payload["blockers"] == ["authorization_ticket_required"]
        assert payload["preflight"]["status"] == "PASS"
        canonical = payload["preflight"]["canonical_directory"]
        assert canonical["status"] == "PASS"
        assert canonical["actual_task_name"] == logical_task_id
        assert canonical["actual_stage_name"] == stage_id
        assert canonical["actual_name"] == run_id
    finally:
        process.kill()


def test_canonical_gaussian_submit_uses_layout_role_directories(
    tmp_path: Path,
) -> None:
    logical_task_id = "rec_p3_zn7_base_pbp_m1_001"
    stage_id = "baseline"
    run_id = "run-001"
    workdir = tmp_path / logical_task_id / stage_id / "run_001"
    for role in ["input", "submit", "logs", "output", "provenance", "scratch"]:
        (workdir / role).mkdir(parents=True, exist_ok=True)
    input_name = f"{logical_task_id}.gjf"
    (workdir / "input" / input_name).write_text(
        (
            f"%chk={logical_task_id}.chk\n"
            "%nprocshared=52\n"
            "%mem=120GB\n"
            "#p hf/sto-3g sp\n\n"
            "h2\n\n"
            "0 1\n"
            "H 0 0 0\n"
            "H 0 0 0.74\n\n"
        ),
        encoding="utf-8",
    )
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_submit_canonical_gaussian_task",
            {
                "backend": "local",
                "workdir": str(workdir),
                "logical_task_id": logical_task_id,
                "stage_id": stage_id,
                "run_id": run_id,
                "input_file": f"input/{input_name}",
                "task_family": "sp",
                "authorization_ticket_path": str(write_gaussian_submit_scope_ticket(workdir)),
                "authorized_nodes": ["cn7"],
                "resources": {
                    "nodes": 1,
                    "ntasks": 1,
                    "cpus_per_task": 52,
                    "nprocshared": 52,
                    "mem": "120GB",
                },
                "fixture_sinfo_stdout": "cn7|idle|52|0/52/0/52|\n",
                "fixture_sbatch_stdout": "Submitted batch job 40801\n",
            },
            1,
        )

        script = workdir / "submit" / "chem_compute_gaussian_submit.sbatch"
        provenance = workdir / "provenance" / "chem_compute_gaussian_provenance.json"
        script_text = script.read_text(encoding="utf-8")
        assert payload["status"] == "submitted"
        assert payload["submission"]["script_path"] == str(script)
        assert payload["provenance_path"] == str(provenance)
        assert not (workdir / "chem_compute_gaussian_submit.sbatch").exists()
        assert not (workdir / "chem_compute_gaussian_provenance.json").exists()
        assert "#SBATCH --output=logs/gaussian.%j.out" in script_text
        assert "#SBATCH --error=logs/gaussian.%j.err" in script_text
        assert f"'g16' < 'input/{input_name}' > 'logs/{logical_task_id}.log'" in script_text
        assert "mv -f -- \"$checkpoint_path\" 'output/'" in script_text
    finally:
        process.kill()


def test_canonical_gaussian_submit_render_only_has_zero_file_mutation(
    tmp_path: Path,
) -> None:
    logical_task_id = "rec_p3_zn7_base_pbp_m1_001"
    stage_id = "baseline"
    run_id = "run-001"
    workdir = tmp_path / logical_task_id / stage_id / "run_001"
    for role in ["input", "submit", "logs", "output", "provenance", "scratch"]:
        (workdir / role).mkdir(parents=True, exist_ok=True)
    input_name = f"{logical_task_id}.gjf"
    (workdir / "input" / input_name).write_text(
        (
            f"%chk={logical_task_id}.chk\n"
            "%nprocshared=52\n"
            "%mem=120GB\n"
            "#p hf/sto-3g sp\n\n"
            "h2\n\n"
            "0 1\n"
            "H 0 0 0\n"
            "H 0 0 0.74\n\n"
        ),
        encoding="utf-8",
    )
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_submit_canonical_gaussian_task",
            {
                "backend": "local",
                "workdir": str(workdir),
                "logical_task_id": logical_task_id,
                "stage_id": stage_id,
                "run_id": run_id,
                "input_file": f"input/{input_name}",
                "task_family": "sp",
                "authorization_ticket_path": str(write_gaussian_submit_scope_ticket(workdir)),
                "authorized_nodes": ["cn7"],
                "resources": {
                    "nodes": 1,
                    "ntasks": 1,
                    "cpus_per_task": 52,
                    "nprocshared": 52,
                    "mem": "120GB",
                },
                "fixture_sinfo_stdout": "cn7|idle|52|0/52/0/52|\n",
                "render_only": True,
            },
            1,
        )

        script = workdir / "submit" / "chem_compute_gaussian_submit.sbatch"
        provenance = workdir / "provenance" / "chem_compute_gaussian_provenance.json"
        assert payload["status"] == "dry_run"
        assert payload["remote_mutation_performed"] is False
        assert payload["submission"]["script_path"] == str(script)
        assert payload["provenance_path"] == str(provenance)
        assert "#SBATCH --output=logs/gaussian.%j.out" in payload["submission"]["script_text"]
        assert not script.exists()
        assert not provenance.exists()
    finally:
        process.kill()


def test_canonical_gaussian_submit_keeps_selected_node_partition_pair(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "h2_sp"
    workdir.mkdir()
    (workdir / "h2.gjf").write_text(
        (
            "%chk=h2.chk\n"
            "%nprocshared=52\n"
            "%mem=120GB\n"
            "#p hf/sto-3g sp\n\n"
            "h2\n\n"
            "0 1\n"
            "H 0 0 0\n"
            "H 0 0 0.74\n\n"
        ),
        encoding="utf-8",
    )
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_submit_canonical_gaussian_task",
            {
                "backend": "local",
                "workdir": str(workdir),
                "input_file": "h2.gjf",
                "logical_task_id": "h2_sp",
                "task_family": "sp",
                "authorization_ticket_path": str(write_gaussian_submit_scope_ticket(workdir)),
                "authorized_nodes": ["cn2"],
                "partition_candidates": ["52cores1", "52cores2"],
                "resources": {
                    "nodes": 1,
                    "ntasks": 1,
                    "cpus_per_task": 52,
                    "nprocshared": 52,
                    "mem": "120GB",
                },
                "fixture_sinfo_stdout": "cn2|alloc|52|52/0/0/52|52cores2\n",
                "render_only": True,
                "queue_allowed": True,
            },
            1,
        )

        assert payload["status"] == "dry_run"
        assert payload["node"] == "cn2"
        assert payload["partition"] == "52cores2"
        assert "#SBATCH --partition=52cores2" in payload["submission"]["script_text"]
    finally:
        process.kill()


def test_remote_canonical_gaussian_submit_auto_accepts_planned_layout_workdir(
    tmp_path: Path,
) -> None:
    logical_task_id = "ni_zn_phenethyl_neutral_adsorbed_opt_freq"
    stage_id = "attempt_0001"
    run_id = "node_resume_20260630"
    workdir = (
        tmp_path
        / "gaussian"
        / "projects"
        / "project_a"
        / "campaign_a"
        / logical_task_id
        / stage_id
        / run_id
    )
    input_dir = workdir / "input"
    input_dir.mkdir(parents=True)
    (input_dir / f"{logical_task_id}.gjf").write_text(
        "%nprocshared=52\n#p hf/sto-3g sp\n\nh2\n\n0 1\nH 0 0 0\nH 0 0 0.74\n\n",
        encoding="utf-8",
    )
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_submit_canonical_gaussian_task",
            {
                "backend": "local",
                "workdir": str(workdir),
                "logical_task_id": logical_task_id,
                "stage_id": stage_id,
                "run_id": run_id,
                "input_file": f"input/{logical_task_id}.gjf",
                "task_family": "opt_freq",
                "authorized_nodes": ["cn7"],
                "resources": {"cpus_per_task": 52, "nprocshared": 52},
                "fixture_sinfo_stdout": "cn7|idle|52|0/52/0/52|\n",
            },
            1,
        )
        assert payload["status"] == "BLOCK"
        assert payload["blockers"] == ["authorization_ticket_required"]
        assert payload["preflight"]["status"] == "PASS"
        canonical = payload["preflight"]["canonical_directory"]
        assert canonical["status"] == "PASS"
        assert canonical["naming_policy"] == "campaign_logical_task_stage_run"
        assert canonical["actual_task_name"] == logical_task_id
        assert canonical["actual_stage_name"] == stage_id
        assert canonical["actual_name"] == run_id
    finally:
        process.kill()


def test_remote_canonical_gaussian_submit_rejects_unknown_resource_fields(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "campaign" / "h2_sp"
    workdir.mkdir(parents=True)
    (workdir / "h2.gjf").write_text(
        "%nprocshared=52\n%mem=100GB\n#p hf/sto-3g sp\n\nh2\n\n0 1\nH 0 0 0\nH 0 0 0.74\n\n",
        encoding="utf-8",
    )
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_submit_canonical_gaussian_task",
            {
                "backend": "local",
                "workdir": str(workdir),
                "input_file": "h2.gjf",
                "logical_task_id": "h2_sp",
                "authorization_ticket_path": str(write_gaussian_submit_scope_ticket(workdir)),
                "authorized_nodes": ["cn7"],
                "resources": {
                    "cpus_per_task": 52,
                    "mem": "120GB",
                    "exclusive": True,
                    "nprocshared": 52,
                    "unused_scheduler_knob": "silently-dangerous",
                },
                "fixture_sinfo_stdout": "cn7|idle|52|0/52/0/52|\n",
            },
            1,
        )
        assert payload["status"] == "BLOCK"
        assert "resource_contract_failed" in payload["blockers"]
        assert payload["resource_contract"]["unknown_fields"] == ["unused_scheduler_knob"]
    finally:
        process.kill()


def test_remote_canonical_gaussian_submit_blocks_link0_nproc_mismatch(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "campaign" / "h2_sp"
    workdir.mkdir(parents=True)
    (workdir / "h2.gjf").write_text(
        "%nprocshared=1\n%mem=100GB\n#p hf/sto-3g sp\n\nh2\n\n0 1\nH 0 0 0\nH 0 0 0.74\n\n",
        encoding="utf-8",
    )
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_submit_canonical_gaussian_task",
            {
                "backend": "local",
                "workdir": str(workdir),
                "input_file": "h2.gjf",
                "logical_task_id": "h2_sp",
                "authorization_ticket_path": str(write_gaussian_submit_scope_ticket(workdir)),
                "authorized_nodes": ["cn7"],
                "resources": {
                    "cpus_per_task": 52,
                    "mem": "120GB",
                    "exclusive": True,
                    "nprocshared": 52,
                },
                "fixture_sinfo_stdout": "cn7|idle|52|0/52/0/52|\n",
            },
            1,
        )
        assert payload["status"] == "BLOCK"
        assert "link0_resource_mismatch" in payload["blockers"]
        assert "link0_nprocshared_mismatch" in payload["link0_check"]["blockers"]
    finally:
        process.kill()


def test_remote_canonical_gaussian_submit_allows_authorized_pending_queue_with_split_resources(
    tmp_path: Path,
) -> None:
    workdir = "/home/gengzi/yzw/gaussian/test/h2_sp"
    ledger = tmp_path / "recovery_lineage.json"
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_submit_canonical_gaussian_task",
            {
                "backend": "remote",
                "target": "yzw-cluster",
                "workdir": workdir,
                "input_file": "h2.gjf",
                "logical_task_id": "h2_sp",
                "authorization_ticket_path": str(
                    write_gaussian_submit_scope_ticket(tmp_path, scope=workdir)
                ),
                "authorized_nodes": ["cn10"],
                "partition_candidates": ["104cores"],
                "queue_allowed": True,
                "resources": {
                    "nodes": 1,
                    "ntasks": 1,
                    "slurm_allocated_cpus": 104,
                    "gaussian_nprocshared": 64,
                    "mem": "240GB",
                    "partition": "104cores",
                    "exclusive": True,
                    "account": "yimin",
                },
                "supersedes_job_ids": ["40857"],
                "recovery_reason": "Gaussian rejected nprocshared=104; fixed Link0 to nprocshared=64",
                "recovery_proposal": {
                    "proposal_id": "proposal.gaussian.fixture",
                    "parent_task_id": "parent-task",
                    "parent_run_id": "parent-run",
                    "parent_attempt_id": "parent-attempt",
                    "failure_class": "nprocshared_mismatch",
                    "suggested_action": "submit_new_attempt",
                    "expected_side_effects": ["bounded scheduler submission"],
                    "admitted_scopes": [workdir],
                    "max_attempts": 2,
                    "attempts_used": 0,
                    "correction_budget": 1,
                    "corrections_used": 0,
                    "evidence_ceiling": "recovery_advice_only",
                    "failure_snapshot_id": "snapshot.gaussian.fixture",
                    "failure_snapshot_sha256": "0" * 64,
                },
                "recovery_parent_task_id": "parent-task",
                "recovery_parent_run_id": "parent-run",
                "recovery_parent_attempt_id": "parent-attempt",
                "recovery_parent_state": "failed",
                "recovery_isolated_scope": workdir,
                "recovery_authorization_ref": str(
                    write_gaussian_submit_scope_ticket(tmp_path, scope=workdir)
                ),
                "recovery_snapshot_id": "snapshot.gaussian.fixture",
                "recovery_snapshot_sha256": "0" * 64,
                "recovery_snapshot_fresh": True,
                "recovery_new_attempt_id": "h2_sp",
                "recovery_prior_attempt_ids": ["parent-attempt"],
                "recovery_attempts_used": 0,
                "recovery_corrections_used": 0,
                "fixture_recovery_input_sha256": "1" * 64,
                "local_or_remote_ledger_path": str(ledger),
                "ledger_backend": "local",
                "fixture_sinfo_stdout": "cn10|alloc|104|104/0/0/104|\n",
                "fixture_squeue_stdout": "40655|104cores|vasp|gengzi|RUNNING|1:00|1|cn10|/other\n",
                "fixture_preflight_stdout": f"__WORKDIR__|{workdir}\nh2.gjf\n",
                "fixture_link0_text": "%nprocshared=64\n%mem=240GB\n#p hf/sto-3g sp\n",
                "fixture_sbatch_stdout": "Submitted batch job 40870\n",
                "fixture_scontrol_stdout": (
                    f"JobId=40870 JobName=h2_sp JobState=PENDING Partition=104cores "
                    f"NodeList=(null) ReqNodeList=cn10 NumNodes=1-1 NumCPUs=104 NumTasks=1 "
                    f"MinCPUsNode=104 OverSubscribe=NO Command={workdir}/chem_compute_gaussian_submit.sbatch "
                    f"WorkDir={workdir}\n"
                ),
            },
            1,
        )
    finally:
        process.kill()

    assert payload["status"] == "submitted"
    assert payload["node_strategy"]["queue_allowed"] is True
    assert payload["runtime"]["cpus_per_task"] == 104
    assert payload["runtime"]["nprocshared"] == 64
    assert payload["link0_check"]["status"] == "PASS"
    assert "--cpus-per-task=104" in payload["submission"]["command_preview"]
    assert payload["post_submit_verification"]["status"] == "PASS"
    assert ledger.exists(), payload.get("recovery_lineage")
    lineage = json.loads(ledger.read_text(encoding="utf-8"))
    assert lineage["entries"][0]["supersedes_job_ids"] == ["40857"]
    assert lineage["entries"][0]["replacement_job_id"] == "40870"


def test_remote_canonical_gaussian_submit_accepts_equivalent_memory_aliases(
    tmp_path: Path,
) -> None:
    workdir = "/home/gengzi/yzw/gaussian/test/h2_alias"
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_submit_canonical_gaussian_task",
            {
                "backend": "remote",
                "target": "yzw-cluster",
                "workdir": workdir,
                "input_file": "h2.gjf",
                "logical_task_id": "h2_alias",
                "authorization_ticket_path": str(
                    write_gaussian_submit_scope_ticket(tmp_path, scope=workdir)
                ),
                "authorized_nodes": ["cn7"],
                "partition_candidates": ["52cores2"],
                "resources": {
                    "nodes": 1,
                    "ntasks": 1,
                    "cpus_per_task": 52,
                    "slurm_allocated_cpus": 52,
                    "gaussian_nprocshared": 52,
                    "mem": "120G",
                    "memory": "120GB",
                    "walltime": "1-00:00:00",
                    "partition": "52cores2",
                    "exclusive": True,
                },
                "fixture_sinfo_stdout": "cn7|idle|52|0/52/0/52|52cores2\n",
                "fixture_preflight_stdout": f"__WORKDIR__|{workdir}\nh2.gjf\n",
                "fixture_link0_text": "%nprocshared=52\n%mem=120GB\n#p hf/sto-3g sp\n",
                "fixture_sbatch_stdout": "Submitted batch job 40871\n",
                "fixture_scontrol_stdout": (
                    f"JobId=40871 JobName=h2_alias JobState=RUNNING Partition=52cores2 "
                    f"NodeList=cn7 NumNodes=1 NumCPUs=52 NumTasks=1 MinCPUsNode=52 "
                    f"OverSubscribe=NO Command={workdir}/chem_compute_gaussian_submit.sbatch "
                    f"WorkDir={workdir}\n"
                ),
            },
            1,
        )
    finally:
        process.kill()

    assert payload["status"] == "submitted"
    assert "conflicting_memory_aliases" not in payload["resource_contract"]["blockers"]
    assert payload["runtime"]["memory"] == "120GB"


def test_remote_canonical_gaussian_submit_suggests_site_module_on_load_failure(
    tmp_path: Path,
) -> None:
    workdir = "/home/gengzi/yzw/gaussian/test/h2_module"
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_submit_canonical_gaussian_task",
            {
                "backend": "remote",
                "target": "yzw-cluster",
                "workdir": workdir,
                "input_file": "h2.gjf",
                "logical_task_id": "h2_module",
                "authorization_ticket_path": str(
                    write_gaussian_submit_scope_ticket(tmp_path, scope=workdir)
                ),
                "authorized_nodes": ["cn7"],
                "partition_candidates": ["52cores2"],
                "module": "g16",
                "executable": "g16",
                "resources": {
                    "nodes": 1,
                    "ntasks": 1,
                    "cpus_per_task": 52,
                    "gaussian_nprocshared": 52,
                    "mem": "120GB",
                    "partition": "52cores2",
                    "exclusive": True,
                },
                "fixture_sinfo_stdout": "cn7|idle|52|0/52/0/52|52cores2\n",
                "fixture_preflight_stdout": f"__WORKDIR__|{workdir}\nh2.gjf\n",
                "fixture_link0_text": "%nprocshared=52\n%mem=120GB\n#p hf/sto-3g sp\n",
                "fixture_module_probe_exit_code": 1,
                "fixture_module_probe_stderr": 'The following module(s) are unknown: "g16"\n',
            },
            1,
        )
    finally:
        process.kill()

    assert payload["status"] == "BLOCK"
    assert "module_preflight_failed" in payload["blockers"]
    assert "Gaussian/16.A03" in payload["module_preflight"]["suggested_modules"]


def test_remote_canonical_gaussian_submit_defaults_to_compact_payload(tmp_path: Path) -> None:
    workdir = "/home/gengzi/yzw/gaussian/test/h2_compact"
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_submit_canonical_gaussian_task",
            {
                "backend": "remote",
                "target": "yzw-cluster",
                "workdir": workdir,
                "input_file": "h2.gjf",
                "logical_task_id": "h2_compact",
                "authorization_ticket_path": str(
                    write_gaussian_submit_scope_ticket(tmp_path, scope=workdir)
                ),
                "authorized_nodes": ["cn7"],
                "partition_candidates": ["52cores2"],
                "resources": {
                    "nodes": 1,
                    "ntasks": 1,
                    "cpus_per_task": 52,
                    "gaussian_nprocshared": 52,
                    "mem": "120GB",
                    "partition": "52cores2",
                    "exclusive": True,
                },
                "fixture_sinfo_stdout": "cn7|idle|52|0/52/0/52|52cores2\n",
                "fixture_preflight_stdout": f"__WORKDIR__|{workdir}\nh2.gjf\n",
                "fixture_link0_text": "%nprocshared=52\n%mem=120GB\n#p hf/sto-3g sp\n",
                "fixture_sbatch_stdout": "Submitted batch job 40872\n",
                "fixture_scontrol_stdout": (
                    f"JobId=40872 JobName=h2_compact JobState=RUNNING Partition=52cores2 "
                    f"NodeList=cn7 NumNodes=1 NumCPUs=52 NumTasks=1 MinCPUsNode=52 "
                    f"OverSubscribe=NO Command={workdir}/chem_compute_gaussian_submit.sbatch "
                    f"WorkDir={workdir}\n"
                ),
            },
            1,
        )
    finally:
        process.kill()

    assert payload["status"] == "submitted"
    assert payload["payload_mode"] == "compact"
    assert payload["provenance_path"].endswith("chem_compute_gaussian_provenance.json")
    assert "logical_task_id" not in payload["provenance"]
    assert "runtime" not in payload["provenance"]
    assert "command_preview" in payload["submission"]
    assert "execution" not in payload["submission"]
    assert "cat >" not in payload["submission"]["command_preview"]


def test_remote_canonical_gaussian_submit_blocks_active_workdir_conflict(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "campaign" / "h2_sp"
    workdir.mkdir(parents=True)
    (workdir / "h2.gjf").write_text(
        "%nprocshared=52\n%mem=100GB\n#p hf/sto-3g sp\n\nh2\n\n0 1\nH 0 0 0\nH 0 0 0.74\n\n",
        encoding="utf-8",
    )
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_submit_canonical_gaussian_task",
            {
                "backend": "local",
                "workdir": str(workdir),
                "input_file": "h2.gjf",
                "logical_task_id": "h2_sp",
                "authorization_ticket_path": str(write_gaussian_submit_scope_ticket(workdir)),
                "authorized_nodes": ["cn7"],
                "resources": {
                    "cpus_per_task": 52,
                    "mem": "120GB",
                    "exclusive": True,
                    "nprocshared": 52,
                },
                "fixture_sinfo_stdout": "cn7|idle|52|0/52/0/52|\n",
                "fixture_squeue_stdout": f"40800|52cores|h2_sp|yangz|RUNNING|0:01|1|cn7|{workdir}\n",
            },
            1,
        )
        assert payload["status"] == "BLOCK"
        assert "active_workdir_conflict" in payload["blockers"]
        assert payload["active_conflict"]["conflicts"][0]["job_id"] == "40800"
    finally:
        process.kill()


def test_remote_canonical_gaussian_submit_reviews_post_submit_cpu_mismatch(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "campaign" / "h2_sp"
    workdir.mkdir(parents=True)
    (workdir / "h2.gjf").write_text(
        "%nprocshared=52\n%mem=100GB\n#p hf/sto-3g sp\n\nh2\n\n0 1\nH 0 0 0\nH 0 0 0.74\n\n",
        encoding="utf-8",
    )
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_submit_canonical_gaussian_task",
            {
                "backend": "remote",
                "target": "yzw-cluster",
                "workdir": str(workdir).replace("\\", "/"),
                "input_file": "h2.gjf",
                "logical_task_id": "h2_sp",
                "authorization_ticket_path": str(write_gaussian_submit_scope_ticket(workdir)),
                "authorized_nodes": ["cn7"],
                "resources": {
                    "cpus_per_task": 52,
                    "mem": "120GB",
                    "exclusive": True,
                    "nprocshared": 52,
                },
                "fixture_sinfo_stdout": "cn7|idle|52|0/52/0/52|\n",
                "fixture_sbatch_stdout": "Submitted batch job 40801\n",
                "fixture_preflight_stdout": f"__WORKDIR__|{str(workdir).replace(chr(92), '/')}\nh2.gjf\n",
                "fixture_link0_text": "%nprocshared=52\n%mem=100GB\n#p hf/sto-3g sp\n",
                "fixture_scontrol_stdout": (
                    "JobId=40801 JobName=h2_sp Partition=52cores2 NodeList=cn7 "
                    "NumNodes=1 NumCPUs=1 NumTasks=1 OverSubscribe=OK "
                    f"Command={str(workdir / 'chem_compute_gaussian_submit.sbatch').replace(chr(92), '/')} "
                    f"WorkDir={str(workdir).replace(chr(92), '/')}\n"
                ),
            },
            2,
        )
        assert payload["status"] == "REVIEW"
        assert "post_submit_verification_failed" in payload["blockers"]
        post_submit = payload["post_submit_verification"]
        assert post_submit["status"] == "BLOCK"
        assert "post_submit_num_cpus_mismatch" in post_submit["blockers"]
        assert "post_submit_exclusive_not_enforced" in post_submit["blockers"]
        assert payload["job_id"] == "40801"
    finally:
        process.kill()


def test_remote_canonical_gaussian_submit_passes_post_submit_resource_verification(
    tmp_path: Path,
) -> None:
    workdir = "/home/gengzi/yzw/gaussian/test/h2_sp"
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_submit_canonical_gaussian_task",
            {
                "backend": "remote",
                "target": "yzw-cluster",
                "workdir": workdir,
                "input_file": "h2.gjf",
                "logical_task_id": "h2_sp",
                "authorization_ticket_path": str(
                    write_gaussian_submit_scope_ticket(tmp_path, scope=workdir)
                ),
                "authorized_nodes": ["cn7"],
                "resources": {
                    "nodes": 1,
                    "ntasks": 1,
                    "cpus_per_task": 52,
                    "mem": "120GB",
                    "exclusive": True,
                    "nprocshared": 52,
                    "account": "chem",
                    "qos": "normal",
                    "output": "slurm.%j.out",
                    "error": "slurm.%j.err",
                },
                "fixture_sinfo_stdout": "cn7|idle|52|0/52/0/52|\n",
                "fixture_preflight_stdout": f"__WORKDIR__|{workdir}\nh2.gjf\n",
                "fixture_link0_text": "%nprocshared=52\n%mem=100GB\n#p hf/sto-3g sp\n",
                "fixture_sbatch_stdout": "Submitted batch job 40801\n",
                "fixture_scontrol_stdout": (
                    "JobId=40801 JobName=h2_sp Partition=52cores2 NodeList=cn7 "
                    "NumNodes=1 NumCPUs=52 NumTasks=1 OverSubscribe=NO "
                    f"Command={workdir}/chem_compute_gaussian_submit.sbatch "
                    f"WorkDir={workdir}\n"
                ),
            },
            2,
        )
        assert payload["status"] == "submitted"
        assert payload["post_submit_verification"]["status"] == "PASS"
        command_preview = payload["submission"]["command_preview"]
        assert "--cpus-per-task=52" in command_preview
        assert "--mem=120GB" in command_preview
        assert "--exclusive" in command_preview
        assert "--account=chem" in command_preview
        assert "--qos=normal" in command_preview
    finally:
        process.kill()


def test_remote_canonical_gaussian_submit_blocks_invalid_module_before_sbatch(
    tmp_path: Path,
) -> None:
    workdir = "/home/gengzi/yzw/gaussian/test/h2_sp"
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_submit_canonical_gaussian_task",
            {
                "backend": "remote",
                "target": "yzw-cluster",
                "workdir": workdir,
                "input_file": "h2.gjf",
                "logical_task_id": "h2_sp",
                "authorization_ticket_path": str(
                    write_gaussian_submit_scope_ticket(tmp_path, scope=workdir)
                ),
                "authorized_nodes": ["cn7"],
                "resources": {
                    "cpus_per_task": 52,
                    "mem": "120GB",
                    "exclusive": True,
                    "nprocshared": 52,
                },
                "module": "gaussian",
                "fixture_sinfo_stdout": "cn7|idle|52|0/52/0/52|\n",
                "fixture_preflight_stdout": f"__WORKDIR__|{workdir}\nh2.gjf\n",
                "fixture_link0_text": "%nprocshared=52\n%mem=100GB\n#p hf/sto-3g sp\n",
                "fixture_module_probe_exit_code": 1,
                "fixture_module_probe_stderr": "Lmod has detected the following error: module not found\n",
                "fixture_sbatch_stdout": "Submitted batch job 40801\n",
            },
            2,
        )

        assert payload["status"] == "BLOCK"
        assert "module_preflight_failed" in payload["blockers"]
        assert payload["module_preflight"]["status"] == "BLOCK"
        assert payload["job_id"] is None
        assert "submission" not in payload
    finally:
        process.kill()


def test_remote_canonical_gaussian_submit_expands_default_scratch_root(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "campaign" / "h2_sp"
    workdir.mkdir(parents=True)
    (workdir / "h2.gjf").write_text(
        "%nprocshared=52\n%mem=100GB\n#p hf/sto-3g sp\n\nh2\n\n0 1\nH 0 0 0\nH 0 0 0.74\n\n",
        encoding="utf-8",
    )
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_submit_canonical_gaussian_task",
            {
                "backend": "local",
                "workdir": str(workdir),
                "input_file": "h2.gjf",
                "logical_task_id": "h2_sp",
                "authorization_ticket_path": str(write_gaussian_submit_scope_ticket(workdir)),
                "authorized_nodes": ["cn7"],
                "resources": {
                    "cpus_per_task": 52,
                    "mem": "120GB",
                    "exclusive": True,
                    "nprocshared": 52,
                },
                "fixture_sinfo_stdout": "cn7|idle|52|0/52/0/52|\n",
                "fixture_sbatch_stdout": "Submitted batch job 40801\n",
            },
            1,
        )
        script_text = (workdir / "chem_compute_gaussian_submit.sbatch").read_text(encoding="utf-8")

        assert payload["status"] == "submitted"
        assert b"\r\n" not in (workdir / "chem_compute_gaussian_submit.sbatch").read_bytes()
        assert "GAUSS_SCRDIR='$HOME/gaussian_scratch'" not in script_text
        assert 'export GAUSS_SCRDIR="$HOME/gaussian_scratch"/$USER/$SLURM_JOB_ID' in script_text
    finally:
        process.kill()


def test_remote_canonical_gaussian_submit_accepts_pending_job_requested_node(
    tmp_path: Path,
) -> None:
    workdir = "/home/gengzi/yzw/gaussian/test/h2_sp"
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_submit_canonical_gaussian_task",
            {
                "backend": "remote",
                "target": "yzw-cluster",
                "workdir": workdir,
                "input_file": "h2.gjf",
                "logical_task_id": "h2_sp",
                "authorization_ticket_path": str(
                    write_gaussian_submit_scope_ticket(tmp_path, scope=workdir)
                ),
                "authorized_nodes": ["cn7"],
                "resources": {
                    "nodes": 1,
                    "ntasks": 1,
                    "cpus_per_task": 52,
                    "mem": "120GB",
                    "exclusive": True,
                    "nprocshared": 52,
                },
                "fixture_sinfo_stdout": "cn7|idle|52|0/52/0/52|\n",
                "fixture_preflight_stdout": f"__WORKDIR__|{workdir}\nh2.gjf\n",
                "fixture_link0_text": "%nprocshared=52\n%mem=100GB\n#p hf/sto-3g sp\n",
                "fixture_sbatch_stdout": "Submitted batch job 40801\n",
                "fixture_scontrol_stdout": (
                    "JobId=40801 JobName=h2_sp JobState=PENDING Partition=52cores2 "
                    "NodeList=(null) ReqNodeList=cn7 NumNodes=1 NumCPUs=52 NumTasks=1 "
                    "MinCPUsNode=52 OverSubscribe=NO "
                    f"Command={workdir}/chem_compute_gaussian_submit.sbatch "
                    f"WorkDir={workdir}\n"
                ),
            },
            2,
        )

        assert payload["status"] == "submitted"
        post_submit = payload["post_submit_verification"]
        assert post_submit["status"] == "PASS"
        assert post_submit["actual"]["JobState"] == "PENDING"
        assert "post_submit_node_mismatch" not in post_submit["blockers"]
    finally:
        process.kill()


def test_remote_canonical_gaussian_submit_accepts_pending_num_nodes_range(
    tmp_path: Path,
) -> None:
    workdir = "/home/gengzi/yzw/gaussian/test/h2_sp"
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_submit_canonical_gaussian_task",
            {
                "backend": "remote",
                "target": "yzw-cluster",
                "workdir": workdir,
                "input_file": "h2.gjf",
                "logical_task_id": "h2_sp",
                "authorization_ticket_path": str(
                    write_gaussian_submit_scope_ticket(tmp_path, scope=workdir)
                ),
                "authorized_nodes": ["cn7"],
                "resources": {
                    "nodes": 1,
                    "ntasks": 1,
                    "cpus_per_task": 52,
                    "mem": "120GB",
                    "exclusive": True,
                    "nprocshared": 52,
                },
                "fixture_sinfo_stdout": "cn7|idle|52|0/52/0/52|\n",
                "fixture_preflight_stdout": f"__WORKDIR__|{workdir}\nh2.gjf\n",
                "fixture_link0_text": "%nprocshared=52\n%mem=100GB\n#p hf/sto-3g sp\n",
                "fixture_sbatch_stdout": "Submitted batch job 40801\n",
                "fixture_scontrol_stdout": (
                    "JobId=40801 JobName=h2_sp JobState=PENDING Partition=52cores2 "
                    "NodeList=(null) ReqNodeList=cn7 NumNodes=1-1 NumCPUs=52 NumTasks=1 "
                    "MinCPUsNode=52 OverSubscribe=NO "
                    f"Command={workdir}/chem_compute_gaussian_submit.sbatch "
                    f"WorkDir={workdir}\n"
                ),
            },
            2,
        )

        assert payload["status"] == "submitted"
        post_submit = payload["post_submit_verification"]
        assert post_submit["status"] == "PASS"
        assert "post_submit_num_nodes_mismatch" not in post_submit["blockers"]
    finally:
        process.kill()


def test_remote_gaussian_adapt_node_resume_package_writes_resource_variants(
    tmp_path: Path,
) -> None:
    package_dir = tmp_path / "node_resume"
    manifests = package_dir / "manifests"
    manifests.mkdir(parents=True)
    package = package_dir / "node_resume_submission_package.json"
    package.write_text(
        json.dumps(
            {
                "tasks": [
                    {
                        "task_id": "a",
                        "resources": {
                            "partition": "104cores",
                            "cpus_per_task": 104,
                            "exclusive": True,
                            "memory": "240GB",
                            "nprocshared": 64,
                        },
                        "gjf_text": "%nprocshared=64\n#p b3lyp/6-31g(d) sp\n",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    (manifests / "a.dry_run_manifest.json").write_text(
        json.dumps(
            {
                "scheduler": {
                    "partition": "104cores",
                    "cpus_per_task": 104,
                    "memory": "240GB",
                },
                "input": "%nprocshared=64\n",
            }
        ),
        encoding="utf-8",
    )
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_gaussian_adapt_node_resume_package",
            {
                "package_path": str(package),
                "output_dir": str(tmp_path / "variants"),
                "node_classes": ["52", "64"],
            },
            1,
        )
        assert payload["status"] == "ok"
        assert len(payload["outputs"]) == 2
        variant_52 = Path(payload["outputs"][0]["package_path"])
        adapted = json.loads(variant_52.read_text(encoding="utf-8"))
        resources = adapted["tasks"][0]["resources"]
        assert resources["partition"] == "52cores"
        assert resources["cpus_per_task"] == 52
        assert resources["memory"] == "120GB"
        assert "%nprocshared=52" in adapted["tasks"][0]["gjf_text"]
        assert adapted["chem_compute_resource_adaptation"]["publication_ready"] is False
        adapted_manifest = json.loads(
            (variant_52.parent / "manifests" / "a.dry_run_manifest.json").read_text(
                encoding="utf-8"
            )
        )
        assert adapted_manifest["scheduler"]["partition"] == "52cores"
        assert adapted_manifest["scheduler"]["cpus_per_task"] == 52
        assert (variant_52.parent / "gaussian_node_resource_adaptation_provenance.json").exists()
    finally:
        process.kill()


def test_remote_task_layout_policy_keeps_shared_shape_and_engine_differences(
    tmp_path: Path,
) -> None:
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        profile = call_mcp_tool(
            process,
            "remote_task_layout_profile",
            {"remote_root": "/home/gengzi/yzw"},
            1,
        )
        assert profile["status"] == "ok"
        assert profile["shared_layout"]["observed_top_level"]["vasp"] == "/home/gengzi/yzw/vasp"
        assert "POTCAR" in profile["engine_profiles"]["vasp"]["input_roles"]
        assert "*.gjf" in profile["engine_profiles"]["gaussian"]["input_roles"]
        assert "trajectory" in profile["engine_profiles"]["md"]["output_roles"]
        assert "checkpoint" in profile["engine_profiles"]["ml"]["output_roles"]

        planned = call_mcp_tool(
            process,
            "remote_task_path_plan",
            {
                "engine": "gaussian",
                "remote_root": "/home/gengzi/yzw",
                "project_id": "benzaldehyde rxn",
                "campaign_id": "screen 01",
                "logical_task_id": "h2 opt freq",
                "stage_id": "opt freq",
                "run_id": "run 001",
            },
            2,
        )
        assert planned["status"] == "ok"
        assert planned["plan"]["workdir"] == (
            "/home/gengzi/yzw/gaussian/projects/"
            "benzaldehyde_rxn/screen_01/h2_opt_freq/opt_freq/run_001"
        )
        assert planned["plan"]["directories"]["input"].endswith("/input")

        audit = call_mcp_tool(
            process,
            "remote_task_path_audit",
            {
                "backend": "remote",
                "engine": "gaussian",
                "remote_root": "/home/gengzi/yzw",
                "project_id": "benzaldehyde rxn",
                "campaign_id": "screen 01",
                "logical_task_id": "h2 opt freq",
                "stage_id": "opt freq",
                "run_id": "run 001",
                "workdir": planned["plan"]["workdir"],
                "fixture_stdout": "input|dir|1|/x/input\nsubmit|dir|0|/x/submit\n",
            },
            3,
        )
        assert audit["status"] == "BLOCK"
        assert any(
            item["code"] == "layout.required_directory_missing" for item in audit["findings"]
        )

        local_root = tmp_path / "remote_root"
        materialize_arguments = {
            "backend": "local",
            "engine": "vasp",
            "remote_root": str(local_root),
            "project_id": "project a",
            "campaign_id": "campaign a",
            "logical_task_id": "static h2",
            "stage_id": "static",
            "run_id": "run 001",
        }
        blocked = call_mcp_tool(
            process,
            "remote_task_materialize_dirs",
            materialize_arguments,
            4,
        )
        assert blocked["status"] == "BLOCK"
        assert blocked["blockers"] == ["authorization_ticket_required"]
        ticket = write_exact_remote_mutation_ticket(
            tmp_path / "authorization.materialize.yaml",
            command=blocked["command_candidate"],
            scope=str(local_root),
            expected_artifacts=["layout_policy.json"],
        )

        materialized = call_mcp_tool(
            process,
            "remote_task_materialize_dirs",
            {
                **materialize_arguments,
                "authorization_ticket_path": str(ticket),
            },
            5,
        )
        assert materialized["status"] == "ok"
        manifest_path = Path(materialized["manifest_path"])
        assert manifest_path.exists()
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        assert manifest["engine"] == "vasp"
        assert manifest["publication_ready"] is False
        assert (Path(materialized["plan"]["plan"]["directories"]["input"])).is_dir()
    finally:
        process.kill()


def test_structure_gaussian_helpers_use_rdkit_to_write_coordinates(tmp_path: Path) -> None:
    xyz = tmp_path / "ethanol.xyz"
    process = start_mcp_server(
        "structure", env_overrides={"CHEM_COMPUTE_PROJECT_ROOT": str(tmp_path)}
    )
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "structure_from_smiles",
            {
                "smiles": "CCO",
                "output_path": str(xyz),
                "output_format": "xyz",
                "embed_3d": True,
                "optimize": True,
            },
            1,
        )
        assert payload["status"] == "ok"
        assert payload["atom_count"] >= 3
        assert xyz.exists()
        assert payload["can_promote_to_success"] is False

        checked = call_mcp_tool(
            process,
            "structure_check_connectivity",
            {"structure_path": str(xyz), "input_format": "xyz"},
            2,
        )
        assert checked["status"] in {"ok", "WARN", "REVIEW"}
        assert checked["atom_count"] >= 3
    finally:
        process.kill()


def test_structure_rdkit_bridge_accepts_poscar_input(tmp_path: Path) -> None:
    poscar = tmp_path / "POSCAR"
    poscar.write_text(
        "\n".join(
            [
                "Cu O molecule fixture",
                "1.0",
                "10 0 0",
                "0 10 0",
                "0 0 10",
                "Cu O",
                "1 1",
                "Direct",
                "0.01 0 0",
                "0.99 0 0",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    process = start_mcp_server("structure")
    try:
        initialize_mcp(process)
        for tool_name in (
            "structure_check_connectivity",
            "structure_check_bond_lengths",
            "structure_check_clashes",
        ):
            checked = call_mcp_tool(
                process,
                tool_name,
                {"structure_path": str(poscar), "input_format": "poscar"},
                10,
            )
            assert checked["status"] in {"ok", "REVIEW"}, checked
            assert "rdkit_bridge_exception" not in checked.get("blockers", [])
            assert checked["input_format"] == "poscar"
            assert checked["atom_count"] == 2
            assert "periodic_minimum_image_used" in checked["warnings"]
            assert checked["min_distance"] == pytest.approx(0.2)
            identity = checked["identity_record"]
            assert identity["structure_kind"] == "unclassified_periodic_cell"
            assert identity["chemical_identity_status"] == "not_assessed_for_periodic_cell"
            assert identity["periodic_boundary"]["minimum_image_applied"] is True
            assert [atom["source_index"] for atom in identity["source_atom_mapping"]] == [0, 1]
            assert identity["chemical_name"] == "not_assessed"
            assert identity["charge"]["presence"] == "not_parsed_by_this_path"
            assert identity["spin_multiplicity"]["presence"] == "not_parsed_by_this_path"
            assert identity["review_ceiling"].startswith("connectivity_candidate_only")
    finally:
        process.kill()


def test_gaussian_gates_do_not_promote_incomplete_scientific_evidence() -> None:
    process = start_mcp_server("gaussian")
    try:
        initialize_mcp(process)
        minimum = call_mcp_tool(
            process,
            "gaussian_gate_minimum",
            {
                "log_text": "\n".join(
                    [
                        " SCF Done:  E(RHF) =  -76.1234567890     A.U.",
                        " Frequencies --   1590.0 3650.0 3750.0",
                        " Normal termination of Gaussian 16",
                    ]
                ),
            },
            20,
        )
        assert minimum["status"] == "BLOCK"
        assert "optimization_completion_missing" in minimum["blockers"]
        assert "stationary_point_missing" in minimum["blockers"]

        thermochemistry = call_mcp_tool(
            process,
            "gaussian_gate_thermochemistry",
            {
                "log_text": "\n".join(
                    [
                        " SCF Done:  E(RHF) =  -76.1234567890     A.U.",
                        " Frequencies --   1590.0 3650.0 3750.0",
                        " Normal termination of Gaussian 16",
                    ]
                ),
            },
            21,
        )
        assert thermochemistry["status"] == "BLOCK"
        assert "thermochemistry_data_missing" in thermochemistry["blockers"]
        assert "temperature_condition_missing" in thermochemistry["blockers"]
        assert "pressure_condition_missing" in thermochemistry["blockers"]
    finally:
        process.kill()
