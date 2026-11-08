import json
import unittest
from pathlib import Path

from vasp_brain.intent import route_intent
from vasp_brain.retrieve import KnowledgeIndex, default_index_path


ROOT = Path(__file__).resolve().parents[1]


class RetrievalRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = json.loads((ROOT / "tests/retrieval_regression.json").read_text(encoding="utf-8"))
        cls.db = default_index_path()
        if not cls.db.exists():
            raise unittest.SkipTest("packaged knowledge index is missing")

    def test_representative_tasks_recall_expected_evidence(self):
        misses = []
        with KnowledgeIndex(self.db, readonly=True) as index:
            for case in self.cases:
                route = route_intent(case["task"])
                self.assertEqual(route.intent_id, case["intent"], case["task"])
                rows = index.query_routes(route, limit=12)
                # Legacy source-recall assertions; context correctness has separate long-page tests.
                haystack = "\n".join(f"{row['title']} {row['url']} " + index.connection.execute("SELECT body FROM documents WHERE doc_id=?", (row["doc_id"],)).fetchone()[0] for row in rows).casefold()
                if not any(term.casefold() in haystack for term in case["must_find"]):
                    misses.append({"task": case["task"], "query": route.query, "results": [row["title"] for row in rows]})
        self.assertEqual(misses, [], json.dumps(misses, ensure_ascii=False, indent=2))

    def test_lvthw_results_retain_author_provenance(self):
        route = route_intent("LVTHW A28 周期性边界 原子距离 MIC")
        self.assertEqual(route.intent_id, "structure_geometry")
        with KnowledgeIndex(self.db, readonly=True) as index:
            rows = index.query(route.query, limit=20)
        self.assertTrue(
            any(
                row["source_type"] == "author_document"
                and row["url"].startswith("https://github.com/BigBroSci-LVTHW/LVTHW/")
                and "/A28.md" in row["url"]
                for row in rows
            ),
            [row["title"] for row in rows],
        )


if __name__ == "__main__":
    unittest.main()
