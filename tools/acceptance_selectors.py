import argparse
import json
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANAGED_PYTHON = Path(r"B:\Chem_Compute\.venv-main\Scripts\python.exe")
RUN_FOCUSED_TESTS = ROOT / "tools" / "run_focused_tests.py"


@dataclass(frozen=True)
class AcceptanceSelector:
    selector_id: str
    area: str
    purpose: str
    pytest_args: tuple[str, ...]
    evidence_level: str
    production_gap: str


ACCEPTANCE_SELECTORS: tuple[AcceptanceSelector, ...] = (
    AcceptanceSelector(
        "core.authoritative_state_models",
        "core",
        "Core Mission/Campaign/TaskGraph fixture contracts.",
        ("packages/chem_compute_core/tests/test_authoritative_state_models.py", "-q"),
        "fixture_local",
        "missing durable authoritative-state selector",
    ),
    AcceptanceSelector(
        "core.authorization_ticket",
        "core",
        "Core authorization ticket scope and denial contracts.",
        ("packages/chem_compute_core/tests/test_authorization_ticket.py", "-q"),
        "fixture_local",
        "missing production authorization workflow selector",
    ),
    AcceptanceSelector(
        "core.artifact_provenance_receipt",
        "core",
        "Core artifact and provenance receipt contracts.",
        ("packages/chem_compute_core/tests/test_artifact_provenance_receipt.py", "-q"),
        "fixture_local",
        "missing production artifact/provenance store selector",
    ),
    AcceptanceSelector(
        "core.state_center",
        "core",
        "Core state-center local transition contracts.",
        ("packages/chem_compute_core/tests/test_state_center.py", "-q"),
        "fixture_local",
        "missing durable state-center selector",
    ),
    AcceptanceSelector(
        "runner.noop_runner",
        "runner",
        "Shared runner-port and no-op runner authorization contracts.",
        ("packages/chem_compute_core/tests/test_noop_runner.py", "-q"),
        "local_smoke",
        "missing authorized runner transport selector",
    ),
    AcceptanceSelector(
        "runner.local_fake",
        "runner",
        "Ops local fake-runner lifecycle selector.",
        ("packages/chem_compute_ops/tests/test_local_fake_runner.py", "-q"),
        "local_smoke",
        "missing authorized real runner lifecycle selector",
    ),
    AcceptanceSelector(
        "runner.ssh_slurm",
        "runner",
        "Ops SSH/SLURM adapter contract selector.",
        ("packages/chem_compute_ops/tests/test_ssh_slurm_runner.py", "-q"),
        "local_contract",
        "missing authorized remote transport selector",
    ),
    AcceptanceSelector(
        "campaign.mission_service",
        "campaign",
        "Campaign mission seed and TaskGraph preview selector.",
        ("packages/chem_compute_campaign/tests/test_mission_service.py", "-q"),
        "fixture_local",
        "missing authoritative mission persistence selector",
    ),
    AcceptanceSelector(
        "campaign.research_decision",
        "campaign",
        "Research-decision package and TaskGraph compilation selector.",
        ("packages/chem_compute_campaign/tests/test_research_decision.py", "-q"),
        "fixture_local",
        "missing production research-decision fixture pack selector",
    ),
    AcceptanceSelector(
        "campaign.multi_engine_dag",
        "campaign",
        "Multi-engine DAG scheduling selector.",
        ("packages/chem_compute_campaign/tests/test_multi_engine_dag_scheduler.py", "-q"),
        "local_contract",
        "missing production queue/runner integration selector",
    ),
    AcceptanceSelector(
        "campaign.repair_orchestration",
        "campaign",
        "Campaign repair orchestration selector.",
        ("packages/chem_compute_campaign/tests/test_repair_orchestration.py", "-q"),
        "local_contract",
        "missing authorized repair execution selector",
    ),
    AcceptanceSelector(
        "lit.source_route",
        "campaign",
        "Literature/source route and quality selector.",
        ("packages/chem_compute_lit/tests/test_source_route.py", "-q"),
        "fixture_local",
        "missing production source retrieval selector",
    ),
    AcceptanceSelector(
        "knowledge.evidence_claim",
        "campaign",
        "Knowledge evidence and draft claim selector.",
        ("packages/chem_compute_knowledge/tests/test_evidence_and_claim_basics.py", "-q"),
        "fixture_local",
        "missing durable evidence/claim store selector",
    ),
    AcceptanceSelector(
        "cli.workflow_audit",
        "cli",
        "CLI workflow gap audit selector.",
        ("packages/chem_compute_cli/tests/test_workflow_audit.py", "-q"),
        "local_contract",
        "missing end-to-end operator workflow selector",
    ),
    AcceptanceSelector(
        "cli.run",
        "cli",
        "CLI runner command selector.",
        ("packages/chem_compute_cli/tests/test_run_cli.py", "-q"),
        "local_smoke",
        "missing authorized real runner CLI selector",
    ),
    AcceptanceSelector(
        "cli.evidence_repair",
        "cli",
        "CLI evidence and repair command selector.",
        ("packages/chem_compute_cli/tests/test_evidence_repair_cli.py", "-q"),
        "local_contract",
        "missing durable evidence/repair workflow selector",
    ),
    AcceptanceSelector(
        "report.ops_projection",
        "report",
        "Ops projection, release wording, and negative-result selector.",
        ("packages/chem_compute_ops/tests/test_ops_projection_cli.py", "-q"),
        "local_contract",
        "missing published-report qualification selector",
    ),
    AcceptanceSelector(
        "report.cli_projection",
        "report",
        "CLI projection command selector.",
        ("packages/chem_compute_cli/tests/test_ops_projection_cli.py", "-q"),
        "local_contract",
        "missing UI/API report path selector",
    ),
    AcceptanceSelector(
        "report.release_decision",
        "report",
        "Knowledge release-decision gate selector.",
        ("packages/chem_compute_knowledge/tests/test_release_decision.py", "-q"),
        "local_contract",
        "missing claim-release workflow selector",
    ),
    AcceptanceSelector(
        "vasp.task_family_intake",
        "vasp",
        "VASP task-family intake selector.",
        ("packages/chem_compute_vasp/tests/test_task_family_intake.py", "-q"),
        "fixture_local",
        "missing authorized VASP chain selector",
    ),
    AcceptanceSelector(
        "vasp.input_preview_compile",
        "vasp",
        "VASP input preview compile selector.",
        ("packages/chem_compute_vasp/tests/test_input_preview_compile.py", "-q"),
        "fixture_local",
        "missing authorized VASP input/materialization selector",
    ),
    AcceptanceSelector(
        "vasp.domain_chain",
        "vasp",
        "VASP local domain-chain selector.",
        ("packages/chem_compute_vasp/tests/test_domain_chain_preview.py", "-q"),
        "local_contract",
        "missing real VASP artifact qualification selector",
    ),
    AcceptanceSelector(
        "vasp.recovery",
        "vasp",
        "VASP recovery policy selector.",
        ("packages/chem_compute_vasp/tests/test_recovery_policy.py", "-q"),
        "fixture_local",
        "missing authorized VASP recovery selector",
    ),
    AcceptanceSelector(
        "gaussian.route_preview",
        "gaussian",
        "Gaussian route preview selector.",
        ("packages/chem_compute_gaussian/tests/test_route_preview.py", "-q"),
        "fixture_local",
        "missing authorized Gaussian chain selector",
    ),
    AcceptanceSelector(
        "gaussian.domain_chain",
        "gaussian",
        "Gaussian local domain-chain selector.",
        ("packages/chem_compute_gaussian/tests/test_domain_chain_preview.py", "-q"),
        "local_contract",
        "missing real Gaussian artifact qualification selector",
    ),
    AcceptanceSelector(
        "gaussian.recovery",
        "gaussian",
        "Gaussian recovery policy selector.",
        ("packages/chem_compute_gaussian/tests/test_recovery_policy.py", "-q"),
        "fixture_local",
        "missing authorized Gaussian recovery selector",
    ),
    AcceptanceSelector(
        "md.backend_preview",
        "md",
        "MD backend preview selector.",
        ("packages/chem_compute_md/tests/test_backend_preview.py", "-q"),
        "fixture_local",
        "missing authorized MD backend selector",
    ),
    AcceptanceSelector(
        "md.domain_chain",
        "md",
        "MD local domain-chain selector.",
        ("packages/chem_compute_md/tests/test_domain_chain_preview.py", "-q"),
        "local_contract",
        "missing real MD trajectory qualification selector",
    ),
    AcceptanceSelector(
        "md.recovery",
        "md",
        "MD recovery policy selector.",
        ("packages/chem_compute_md/tests/test_recovery_policy.py", "-q"),
        "fixture_local",
        "missing authorized MD recovery selector",
    ),
    AcceptanceSelector(
        "ml.dataset_freeze",
        "ml",
        "ML dataset freeze selector.",
        ("packages/chem_compute_ml/tests/test_dataset_freeze.py", "-q"),
        "fixture_local",
        "missing production dataset lineage selector",
    ),
    AcceptanceSelector(
        "ml.domain_chain",
        "ml",
        "ML local domain-chain selector.",
        ("packages/chem_compute_ml/tests/test_domain_chain_preview.py", "-q"),
        "local_contract",
        "missing real training/evaluation selector",
    ),
    AcceptanceSelector(
        "ml.recovery",
        "ml",
        "ML recovery policy selector.",
        ("packages/chem_compute_ml/tests/test_recovery_policy.py", "-q"),
        "fixture_local",
        "missing authorized ML retry/recovery selector",
    ),
)


def select_acceptance_selectors(*, area: str) -> list[AcceptanceSelector]:
    if area == "all":
        return list(ACCEPTANCE_SELECTORS)
    return [selector for selector in ACCEPTANCE_SELECTORS if selector.area == area]


def compose_selector_command(selector: AcceptanceSelector) -> list[str]:
    return [
        str(DEFAULT_MANAGED_PYTHON),
        str(RUN_FOCUSED_TESTS),
        *selector.pytest_args,
    ]


def run_command(command: Sequence[str]) -> int:
    completed = subprocess.run(list(command), check=False)
    return completed.returncode


def _print_text(selectors: Sequence[AcceptanceSelector]) -> None:
    for selector in selectors:
        command = " ".join(compose_selector_command(selector))
        print(
            f"{selector.selector_id}\t{selector.area}\t{selector.evidence_level}\t"
            f"{selector.production_gap}\t{command}"
        )


def _print_json(selectors: Sequence[AcceptanceSelector]) -> None:
    print(
        json.dumps(
            [
                asdict(selector) | {"command": compose_selector_command(selector)}
                for selector in selectors
            ],
            indent=2,
        )
    )


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="List or run focused Chem Compute production acceptance selectors."
    )
    subparsers = parser.add_subparsers(dest="command")

    list_parser = subparsers.add_parser("list", help="List focused acceptance selectors.")
    list_parser.add_argument("--area", default="all", help="Selector area or all.")
    list_parser.add_argument("--format", choices=("text", "json"), default="text")

    run_parser = subparsers.add_parser("run", help="Run focused acceptance selectors.")
    run_parser.add_argument("--area", default="all", help="Selector area or all.")
    run_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print commands without executing them.",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    command = args.command or "list"
    area = getattr(args, "area", "all")
    selectors = select_acceptance_selectors(area=area)
    if not selectors:
        print(f"no acceptance selectors matched area: {area}", file=sys.stderr)
        return 2

    if command == "list":
        if args.format == "json":
            _print_json(selectors)
        else:
            _print_text(selectors)
        return 0

    exit_code = 0
    for selector in selectors:
        selector_command = compose_selector_command(selector)
        print(" ".join(selector_command))
        if args.dry_run:
            continue
        result = run_command(selector_command)
        if result != 0:
            exit_code = result
            break
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
