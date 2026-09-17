#!/usr/bin/env python3
"""Workflow compliance checker for Chem Compute development tasks.

This tool validates that implementation tasks follow the complete development
workflow, including OSS reuse checks, design tree consultation, and proper
documentation.

Usage:
    python tools/check_workflow_compliance.py --task-id PROM-T0034
    python tools/check_workflow_compliance.py --pr-branch feature/gaussian-evidence
    python tools/check_workflow_compliance.py --check-all

Exit codes:
    0: All checks passed
    1: Workflow violations found
    2: Usage error
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Literal


@dataclass
class WorkflowViolation:
    """A workflow compliance violation."""

    severity: Literal["error", "warning"]
    category: str
    message: str
    fix_hint: str | None = None


@dataclass
class WorkflowCheck:
    """Result of workflow compliance check."""

    task_id: str
    task_level: str
    violations: list[WorkflowViolation]
    passed: bool


class WorkflowChecker:
    """Checks workflow compliance for implementation tasks."""

    def __init__(self, repo_root: Path):
        self.repo_root = repo_root
        self.oss_ledger = repo_root / "docs" / "execution" / "OSS_REUSE_LEDGER.md"
        self.legacy_ledger = repo_root / "docs" / "execution" / "LEGACY_REUSE_LEDGER.md"
        self.task_registry = repo_root / "docs" / "execution" / "TASK_REGISTRY.md"
        self.design_tree = Path(r"D:\SYSTEM\Desktop\ChemCompute_终态设计文档树")

    def check_task(self, task_id: str) -> WorkflowCheck:
        """Check workflow compliance for a task."""
        violations: list[WorkflowViolation] = []

        # Determine task level from ID pattern
        task_level = self._classify_task_level(task_id)

        # Run checks based on task level
        if task_level in ("L2_capability_slice", "L3_real_compute"):
            violations.extend(self._check_oss_reuse(task_id))
            violations.extend(self._check_design_tree_consultation(task_id))
            violations.extend(self._check_task_registration(task_id))
            
            if self._is_nontrivial_feature(task_id):
                violations.extend(self._check_nontrivial_requirements(task_id))

        # Check for errors vs warnings
        has_errors = any(v.severity == "error" for v in violations)

        return WorkflowCheck(
            task_id=task_id,
            task_level=task_level,
            violations=violations,
            passed=not has_errors,
        )

    def _classify_task_level(self, task_id: str) -> str:
        """Classify task level from ID pattern."""
        if task_id.startswith("PROM-T"):
            return "L3_real_compute"  # Production promotion often involves real compute
        elif task_id.startswith("TASK-") or task_id.startswith("SYS-T"):
            return "L2_capability_slice"
        elif task_id.startswith("INIT-"):
            return "L2_capability_slice"
        else:
            return "L1_repair"

    def _check_oss_reuse(self, task_id: str) -> list[WorkflowViolation]:
        """Check if OSS reuse evaluation was performed."""
        violations = []

        if not self.oss_ledger.exists():
            violations.append(
                WorkflowViolation(
                    severity="error",
                    category="oss_reuse",
                    message="OSS_REUSE_LEDGER.md does not exist",
                    fix_hint="Create docs/execution/OSS_REUSE_LEDGER.md",
                )
            )
            return violations

        content = self.oss_ledger.read_text(encoding="utf-8")

        # Check if task ID appears in ledger
        if task_id not in content:
            violations.append(
                WorkflowViolation(
                    severity="error",
                    category="oss_reuse",
                    message=f"Task {task_id} has no OSS reuse check record",
                    fix_hint=(
                        "Add entry to OSS_REUSE_LEDGER.md documenting:\n"
                        "  - Search terms used\n"
                        "  - Projects considered (3-5 minimum)\n"
                        "  - Selected option and why\n"
                        "  - License evidence\n"
                        "See docs/23_OPEN_SOURCE_REUSE_POLICY.md for requirements"
                    ),
                )
            )
            return violations

        # Extract the row for this task
        lines = content.split("\n")
        task_row = None
        for line in lines:
            if task_id in line and line.startswith("|"):
                task_row = line
                break

        if not task_row:
            return violations

        # Check row has minimum required fields
        fields = [f.strip() for f in task_row.split("|")]
        if len(fields) < 13:  # Expected: Date|TaskID|Feature|SearchTerms|...
            violations.append(
                WorkflowViolation(
                    severity="warning",
                    category="oss_reuse",
                    message=f"Task {task_id} OSS ledger entry is incomplete",
                    fix_hint="Ensure all columns are filled: Date, Task ID, Feature, Search terms, Projects considered, Selected option, Reuse mode, License evidence, Owner package, Dependency impact, Tests, Risk, PR",
                )
            )

        # Check for placeholder text
        if any(
            placeholder in task_row.lower()
            for placeholder in ["todo", "tbd", "fixme", "xxx"]
        ):
            violations.append(
                WorkflowViolation(
                    severity="warning",
                    category="oss_reuse",
                    message=f"Task {task_id} OSS ledger entry contains placeholders",
                    fix_hint="Replace TODO/TBD/FIXME placeholders with actual information",
                )
            )

        return violations

    def _check_design_tree_consultation(self, task_id: str) -> list[WorkflowViolation]:
        """Check if design tree was consulted."""
        violations = []

        # Check if design tree exists
        if not self.design_tree.exists():
            violations.append(
                WorkflowViolation(
                    severity="warning",
                    category="design_tree",
                    message="Design tree not found at D:\\SYSTEM\\Desktop\\ChemCompute_终态设计文档树",
                    fix_hint="Verify design tree location or update checker path",
                )
            )
            return violations

        # For now, this is a manual check - we can't automatically verify
        # if someone queried the design tree. Add a reminder.
        violations.append(
            WorkflowViolation(
                severity="warning",
                category="design_tree",
                message=f"Manual check: Verify design tree was consulted for {task_id}",
                fix_hint=(
                    "Confirm in task notes or commit message that:\n"
                    "  - Design tree was queried for related specs\n"
                    "  - IMPLEMENTATION_QUEUE.yaml was checked\n"
                    "  - No conflicts with C2 research-decision gates"
                ),
            )
        )

        return violations

    def _check_task_registration(self, task_id: str) -> list[WorkflowViolation]:
        """Check if task is registered in TASK_REGISTRY.md."""
        violations = []

        if not self.task_registry.exists():
            violations.append(
                WorkflowViolation(
                    severity="error",
                    category="task_registry",
                    message="TASK_REGISTRY.md does not exist",
                    fix_hint="Create docs/execution/TASK_REGISTRY.md",
                )
            )
            return violations

        content = self.task_registry.read_text(encoding="utf-8")

        if task_id not in content:
            violations.append(
                WorkflowViolation(
                    severity="warning",
                    category="task_registry",
                    message=f"Task {task_id} not found in TASK_REGISTRY.md",
                    fix_hint=(
                        "Add task row with:\n"
                        "  - Task ID, title, owner, status, phase\n"
                        "  - Required reading pack\n"
                        "  - Completion standard\n"
                        "  - Verification commands"
                    ),
                )
            )

        return violations

    def _is_nontrivial_feature(self, task_id: str) -> bool:
        """Check if task implements a non-trivial feature requiring OSS check."""
        # Keywords that indicate non-trivial features
        nontrivial_keywords = [
            "parser",
            "input",
            "output",
            "workflow",
            "dag",
            "scheduler",
            "retry",
            "recovery",
            "object-store",
            "provenance",
            "event",
            "structure",
            "trajectory",
            "quantum",
            "vasp",
            "gaussian",
            "ml",
            "active",
            "literature",
            "citation",
            "schema",
            "validation",
            "cli",
            "visualization",
            "security",
            "audit",
        ]

        # Check task registry for description
        if self.task_registry.exists():
            content = self.task_registry.read_text(encoding="utf-8").lower()
            if task_id.lower() in content:
                # Check if any nontrivial keyword appears near task ID
                task_section = self._extract_task_section(content, task_id.lower())
                if any(kw in task_section for kw in nontrivial_keywords):
                    return True

        return False

    def _extract_task_section(self, content: str, task_id: str) -> str:
        """Extract the section of content related to a task."""
        lines = content.split("\n")
        task_lines = []
        in_task = False

        for line in lines:
            if task_id in line.lower():
                in_task = True
            elif in_task and (line.startswith("##") or line.startswith("| ")):
                # Stop at next section or table row
                if len(task_lines) > 0:
                    break
            
            if in_task:
                task_lines.append(line)

        return " ".join(task_lines)

    def _check_nontrivial_requirements(self, task_id: str) -> list[WorkflowViolation]:
        """Check requirements specific to non-trivial features."""
        violations = []

        # For non-trivial features, OSS reuse check is MANDATORY
        if not self.oss_ledger.exists():
            violations.append(
                WorkflowViolation(
                    severity="error",
                    category="nontrivial_feature",
                    message=f"Task {task_id} implements non-trivial feature but has no OSS reuse check",
                    fix_hint=(
                        "Per docs/23_OPEN_SOURCE_REUSE_POLICY.md:\n"
                        "  1. Search PyPI, GitHub, official docs\n"
                        "  2. Evaluate 3-5 candidate projects\n"
                        "  3. Document decision in OSS_REUSE_LEDGER.md\n"
                        "  4. Record license and integration mode"
                    ),
                )
            )
        else:
            content = self.oss_ledger.read_text(encoding="utf-8")
            if task_id not in content:
                violations.append(
                    WorkflowViolation(
                        severity="error",
                        category="nontrivial_feature",
                        message=f"Non-trivial feature {task_id} missing OSS reuse record",
                        fix_hint="Add complete OSS reuse evaluation to OSS_REUSE_LEDGER.md",
                    )
                )

        return violations


def print_check_result(check: WorkflowCheck) -> None:
    """Print workflow check result in human-readable format."""
    print(f"\n{'='*70}")
    print(f"Workflow Compliance Check: {check.task_id}")
    print(f"Task Level: {check.task_level}")
    print(f"{'='*70}\n")

    if check.passed and not check.violations:
        print("✅ All workflow checks PASSED")
        return

    # Group violations by category
    errors = [v for v in check.violations if v.severity == "error"]
    warnings = [v for v in check.violations if v.severity == "warning"]

    if errors:
        print(f"❌ ERRORS ({len(errors)}):\n")
        for i, violation in enumerate(errors, 1):
            print(f"{i}. [{violation.category}] {violation.message}")
            if violation.fix_hint:
                print(f"   Fix: {violation.fix_hint.replace(chr(10), chr(10) + '        ')}")
            print()

    if warnings:
        print(f"⚠️  WARNINGS ({len(warnings)}):\n")
        for i, violation in enumerate(warnings, 1):
            print(f"{i}. [{violation.category}] {violation.message}")
            if violation.fix_hint:
                print(f"   Hint: {violation.fix_hint.replace(chr(10), chr(10) + '         ')}")
            print()

    if errors:
        print(f"\n❌ Workflow compliance check FAILED for {check.task_id}")
        print(f"   Please fix {len(errors)} error(s) before proceeding.")
    elif warnings:
        print(f"\n⚠️  Workflow check passed with {len(warnings)} warning(s)")
        print(f"   Consider addressing warnings for better compliance.")
    else:
        print(f"\n✅ Workflow compliance check PASSED for {check.task_id}")


def main() -> int:
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Check workflow compliance for Chem Compute tasks",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--task-id",
        help="Task ID to check (e.g., PROM-T0034, TASK-0200)",
    )
    parser.add_argument(
        "--check-all",
        action="store_true",
        help="Check all tasks in recent commits",
    )
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=Path(__file__).parent.parent,
        help="Repository root path",
    )

    args = parser.parse_args()

    if not args.task_id and not args.check_all:
        parser.error("Either --task-id or --check-all must be specified")
        return 2

    checker = WorkflowChecker(args.repo_root)

    if args.task_id:
        check = checker.check_task(args.task_id)
        print_check_result(check)
        return 0 if check.passed else 1

    if args.check_all:
        print("Checking all recent tasks...")
        print("(Full implementation of --check-all requires git integration)")
        return 0

    return 0


if __name__ == "__main__":
    sys.exit(main())
