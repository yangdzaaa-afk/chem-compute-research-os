"""Can real troubleshooting wording retrieve the exact reviewed guidance?"""
import json
import unittest
from pathlib import Path

from vasp_brain.intent import route_intent
from vasp_brain.retrieve import KnowledgeIndex, default_index_path

ROOT = Path(__file__).resolve().parents[1]


class ProactiveSourceRecall(unittest.TestCase):
    def test_source_derived_bilingual_cases_recall_reviewed_card(self):
        cases = json.loads((ROOT / "references/cases/proactive-gap-cases.json").read_text())["cases"]
        failures = []
        with KnowledgeIndex(default_index_path(), readonly=True) as index:
            for case in cases:
                if not case.get("source_id"):
                    continue
                for task in case["tasks"]:
                    route = route_intent(task)
                    rows = index.query_routes(route, limit=12)
                    if case["source_id"] not in {row["source_id"] for row in rows}:
                        failures.append({"case": case["id"], "task": task, "intent": route.intent_id,
                                         "returned": [row["source_id"] for row in rows]})
        self.assertEqual(failures, [])

    def test_shared_workflow_keeps_specialized_references(self):
        route = route_intent("magnetic restart and charge density difference result assessment")
        refs = {r for bundle in route.evidence_bundles for r in bundle["references"]}
        self.assertIn("references/evidence/restart-state-provenance.md", refs)
        self.assertIn("references/evidence/density-difference-and-electrode-ensemble.md", refs)


if __name__ == "__main__":
    unittest.main()
