import json
import unittest
from pathlib import Path

from vasp_brain.rules import load_json_records, select_rules, validate_rules, validate_workflows


ROOT = Path(__file__).resolve().parents[1]


class RuleTests(unittest.TestCase):
    def test_catalogs_have_evidence_and_unique_ids(self):
        rules = load_json_records(ROOT / "references/decision-rules/core.json", "rules")
        workflows = load_json_records(ROOT / "references/workflows/catalog.json", "workflows")
        self.assertEqual(validate_rules(rules), [])
        self.assertEqual(validate_workflows(workflows), [])
        self.assertTrue(select_rules(rules, topic="phonon"))

    def test_case_records_remain_machine_readable(self):
        cases = load_json_records(ROOT / "references/cases/curated-cases.json", "cases")
        self.assertGreaterEqual(len(cases), 5)
        self.assertTrue(all(case.get("evidence_ids") for case in cases))

    def test_workflow_contract_rejects_malformed_declarations(self):
        errors = validate_workflows([{
            "workflow_id": "bad", "objective": ["not text"],
            "prerequisites": ["known", ""], "steps": "single step",
            "acceptance": [], "evidence_ids": [""]
        }])
        self.assertTrue(any("objective" in error for error in errors))
        self.assertTrue(any("prerequisites" in error for error in errors))
        self.assertTrue(any("steps" in error for error in errors))
        self.assertTrue(any("acceptance" in error for error in errors))
        self.assertTrue(any("evidence_ids" in error for error in errors))


if __name__ == "__main__":
    unittest.main()
