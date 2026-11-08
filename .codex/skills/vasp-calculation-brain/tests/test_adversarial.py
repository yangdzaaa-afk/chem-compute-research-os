import tempfile
import unittest
from pathlib import Path

from vasp_brain.intent import route_intent
from vasp_brain.retrieve import DocumentRecord, KnowledgeIndex, fts_match


class AdversarialTests(unittest.TestCase):
    def test_version_number_requires_explicit_context(self):
        self.assertNotIn("6.5", route_intent("比较 6.5 eV 的两个结构").query)
        self.assertIn("6.5.0", route_intent("VASP 6.5.0 SOC").query)

    def test_mixed_intent_retains_related_workflows(self):
        route = route_intent("DFT+U 能带不收敛")
        self.assertEqual(route.workflow, "magnetism")
        self.assertIn("bands", route.related_workflows)
        self.assertIn("convergence", route.related_workflows)
        self.assertIn("LMAXMIX", route.query)
        self.assertIn("KPOINTS", route.query)

    def test_short_token_does_not_match_inside_word(self):
        self.assertNotEqual(route_intent("thermodynamics of a solid").intent_id, "aimd")

    def test_fts_quotes_operator_like_input(self):
        expression = fts_match('BRMIX" OR NELM --')
        self.assertIn('"BRMIX"', expression)
        self.assertIn('"OR"', expression)

    def test_query_body_is_bounded(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / "knowledge.sqlite3"
            with KnowledgeIndex(db) as index:
                index.add(DocumentRecord(title="large", body="ENCUT " + "x" * 100000, path="large.md"))
                index.commit()
            with KnowledgeIndex(db, readonly=True) as index:
                rows = index.query("ENCUT", body_limit=512)
            self.assertEqual(len(rows), 1)
            self.assertLessEqual(len(rows[0]["body"]), 512)
            self.assertGreater(rows[0]["body_length"], len(rows[0]["body"]))


if __name__ == "__main__":
    unittest.main()
