#!/usr/bin/env python3
"""Size wall time from measured step cost and review an ionic force history.

--expected-ionic-steps is always the TOTAL for the relaxation.

  # fresh production job sized from a pilot of the same system and method
  review_runtime.py walltime --pilot pilot/OUTCAR --expected-ionic-steps 60 --requested-hours 24 \
      --measured-cores 26 --target-cores 52 --site-max-hours 72
  # continuation of a timed-out job: completed steps are taken from its OUTCAR
  review_runtime.py walltime --continuing old/OUTCAR --expected-ionic-steps 60 --requested-hours 24
  # force history (active max force per completed ionic step)
  review_runtime.py forces --target 0.02 1.148 0.800 1.166 0.863 0.714 1.995 0.829

walltime exit: 0 sized, 1 tight, 2 insufficient, 4 chain_required (request = limit; submit only as
a declared link of a bounded continuation chain inside the authorized attempt budget).
forces exit: 0 progressing/below target, 1 review, 2 pause_and_diagnose.  Exit 3: the tool failed or was called incorrectly.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if str(Path(__file__).resolve().parents[1] / "src") not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from vasp_brain.runtime import estimate_walltime, measure_outcar_timing, review_force_history

PACKAGE_ROOT = Path(__file__).resolve().parents[1] / "src"


class GateArgumentParser(argparse.ArgumentParser):
    """Usage errors exit 3 ("tool failed"), never 2, which means blocked/insufficient."""

    def error(self, message: str) -> None:  # type: ignore[override]
        self.print_usage(sys.stderr)
        print(json.dumps({"status": "error", "error": f"usage: {message}"}, ensure_ascii=False, indent=2))
        sys.exit(3)


def run(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    if args.command == "forces":
        report = review_force_history(args.values, target=args.target)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return {"pause_and_diagnose": 2, "requires_review": 1}.get(report["status"], 0)
    source = args.pilot or args.continuing
    measured = measure_outcar_timing(source) if source else {}
    per_step = args.seconds_per_step or measured.get("seconds_per_electronic_step")
    per_ionic = args.steps_per_ionic or measured.get("electronic_steps_per_later_ionic_step")
    first = args.first_scf_steps if args.first_scf_steps is not None else measured.get("first_scf_steps")
    notes = []
    if args.continuing:
        completed = args.completed_ionic_steps if args.completed_ionic_steps is not None else measured.get("completed_ionic_steps", 0)
    else:
        completed = args.completed_ionic_steps or 0
    if first is None and measured.get("first_scf_lower_bound"):
        first = measured["first_scf_lower_bound"]
        notes.append({"code": "FIRST_SCF_LOWER_BOUND", "severity": "warning",
                      "message": "Measured first SCF has not finished; its LOOP count is used as a lower bound."})
    if not per_step:
        parser.error("no measured step cost: pass --pilot/--continuing OUTCAR with LOOP records or --seconds-per-step")
    if not per_ionic:
        parser.error("electronic steps per later ionic step unknown (needs >= 2 completed ionic steps); pass --steps-per-ionic from a comparable run")
    report = estimate_walltime(
        seconds_per_electronic_step=per_step, expected_ionic_steps=args.expected_ionic_steps,
        electronic_steps_per_ionic=per_ionic, first_scf_steps=first, completed_ionic_steps=completed or 0,
        margin=args.margin, per_ionic_overhead_seconds=measured.get("per_ionic_overhead_seconds") or 0.0,
        seconds_per_ionic_step=measured.get("seconds_per_later_ionic_step"),
        requested_hours=args.requested_hours, measured_on_physical_cores=args.measured_cores,
        target_physical_cores=args.target_cores, site_max_hours=args.site_max_hours,
        authorized_max_hours=args.authorized_max_hours)
    report["findings"] = notes + report["findings"]
    report["measured"] = measured
    report["measured_source"] = {"path": str(source), "role": "continuing" if args.continuing else "pilot"} if source else None
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return {"insufficient": 2, "tight": 1, "chain_required": 4}.get(report["status"], 0)


def main() -> None:
    parser = GateArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True, parser_class=GateArgumentParser)
    w = sub.add_parser("walltime")
    src = w.add_mutually_exclusive_group()
    src.add_argument("--pilot", type=Path, help="OUTCAR of a pilot/earlier run used only for step cost (completed steps NOT subtracted)")
    src.add_argument("--continuing", type=Path, help="OUTCAR of the job being continued (its completed ionic steps are subtracted)")
    w.add_argument("--seconds-per-step", type=float)
    w.add_argument("--steps-per-ionic", type=float, help="electronic steps per ionic step after the first SCF")
    w.add_argument("--first-scf-steps", type=float)
    w.add_argument("--expected-ionic-steps", type=int, required=True, help="TOTAL ionic steps expected for the relaxation")
    w.add_argument("--completed-ionic-steps", type=int)
    w.add_argument("--margin", type=float, default=1.5)
    w.add_argument("--requested-hours", type=float)
    w.add_argument("--measured-cores", type=int, help="physical cores of the measured run (not logical CPUs)")
    w.add_argument("--target-cores", type=int, help="physical cores of the target allocation")
    w.add_argument("--site-max-hours", type=float)
    w.add_argument("--authorized-max-hours", type=float, help="user-authorized per-job wall-time limit")
    f = sub.add_parser("forces")
    f.add_argument("--target", type=float, required=True, help="active max-force target in eV/A")
    f.add_argument("values", type=float, nargs="+", help="active max force per completed ionic step")
    args = parser.parse_args()
    try:
        code = run(args, parser)
    except (OSError, ValueError) as exc:
        print(json.dumps({"status": "error", "error": f"{type(exc).__name__}: {exc}"}, ensure_ascii=False, indent=2))
        code = 3
    sys.exit(code)


if __name__ == "__main__":
    main()
