import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class CapabilityMatrixTests(unittest.TestCase):
    def test_matrix_is_auditable(self):
        script = ROOT / "scripts/audit_capabilities.py"
        result = subprocess.run(
            [sys.executable, str(script), str(ROOT)],
            cwd=ROOT,
            text=True,
            capture_output=True,
            check=False,
        )
        if result.returncode:
            self.fail(result.stdout + "\n" + result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["status"], "passed")
        self.assertGreaterEqual(report["checked"], 40)
        self.assertEqual(report["workflow_route_coverage"]["covered"], report["workflow_route_coverage"]["total"])
        self.assertEqual(report["workflow_evidence_anchor_coverage"]["covered"], report["workflow_evidence_anchor_coverage"]["total"])
        self.assertFalse(report["scientific_completeness_proven"])
        self.assertIn("arbitrary method composition", report["scientific_completeness_limit"])


if __name__ == "__main__":
    unittest.main()
