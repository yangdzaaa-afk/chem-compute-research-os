import json
import subprocess
import sys
import unittest
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parents[1]
CHECKER = SKILL_ROOT / "scripts" / "check_response_contract.py"


class ResponseContractCliTests(unittest.TestCase):
    def run_stdin_check(self, draft: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(CHECKER), "--markdown", "--markdown-stdin"],
            input=draft,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_exact_markdown_draft_can_be_validated_from_stdin(self):
        draft = """## 建议
| recommendation | basis | conditions | vasp_versions | evidence_ids |
| --- | --- | --- | --- | --- |
| Increase ENCUT | proposed | Converge the target energy | unknown | not_applicable |
"""
        result = self.run_stdin_check(draft)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertEqual(json.loads(result.stdout)["status"], "passed")

    def test_stdin_check_rejects_missing_recommendation_provenance(self):
        draft = "建议提高 ENCUT 后检查目标能量收敛。"
        result = self.run_stdin_check(draft)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(json.loads(result.stdout)["status"], "failed")


if __name__ == "__main__":
    unittest.main()
