"""Teaching routes return the right explanation level and focused evidence."""
import unittest
from pathlib import Path

from vasp_brain.intent import route_intent
from vasp_brain.retrieve import KnowledgeIndex, default_index_path

ROOT = Path(__file__).resolve().parents[1]


class TeachingSupportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = default_index_path()
        if not cls.db.exists():
            raise unittest.SkipTest("packaged knowledge index is missing")

    def test_real_confusion_query_recalls_ediff_definition(self):
        route = route_intent("我看不懂你的输出\uff0cEDIFF 是啥")
        self.assertEqual(route.intent_id, "terminology_lookup")
        self.assertEqual(route.response_mode, "teaching")
        self.assertIn("references/terminology.md", route.references)
        with KnowledgeIndex(self.db, readonly=True) as index:
            rows = index.query_routes(route, limit=6)
        glossary = next((row for row in rows if row["path"] == "references/terminology.md"), None)
        self.assertIsNotNone(glossary, [row["path"] for row in rows])
        with KnowledgeIndex(self.db, readonly=True) as index:
            body = index.read_document(glossary["doc_id"], limit=30000)["body"]
        self.assertIn("EDIFF", body)
        self.assertIn("电子自洽能量阈值", body)
        self.assertIn("不负责停止离子几何优化", body)

    def test_real_confusion_query_returns_the_focused_glossary_entry(self):
        route = route_intent("EDIFF 是啥")
        with KnowledgeIndex(self.db, readonly=True) as index:
            rows = index.query_routes(route, limit=4, body_limit=900)
        glossary = next(row for row in rows if row["path"] == "references/terminology.md")
        self.assertEqual(glossary["retrieval_basis"], "routed_reference_entry")
        self.assertIn("EDIFF", glossary["body"])
        self.assertIn("电子自洽能量阈值", glossary["body"])
        self.assertLess(len(glossary["body"]), 900)

    def test_why_encut_query_recalls_reasoning_card(self):
        route = route_intent("为什么比较结构时要统一 ENCUT")
        self.assertEqual(route.intent_id, "teaching_why")
        self.assertEqual(route.response_mode, "teaching")
        self.assertIn("references/teaching-cards.md", route.references)
        with KnowledgeIndex(self.db, readonly=True) as index:
            rows = index.query_routes(route, limit=6)
        card = next((row for row in rows if row["path"] == "references/teaching-cards.md"), None)
        self.assertIsNotNone(card, [row["path"] for row in rows])
        with KnowledgeIndex(self.db, readonly=True) as index:
            body = index.read_document(card["doc_id"], limit=30000)["body"]
        self.assertIn("ENCUT", body)
        self.assertIn("平面波基组", body)
        self.assertIn("不等于已经收敛", body)
        self.assertIn("为什么重要", body)
        self.assertIn("怎么检查", body)

    def test_why_queries_recall_the_requested_teaching_section(self):
        cases = {
            "为什么 NEB 势垒不自动等于反应速率": "NEB",
            "为什么 AIMD 轨迹很长仍可能采样不足": "AIMD",
            "为什么自由能不能只看 TOTEN": "TOTEN",
            "为什么不能忽略虚频": "虚频",
        }
        with KnowledgeIndex(self.db, readonly=True) as index:
            for task, expected in cases.items():
                route = route_intent(task)
                rows = index.query_routes(route, limit=4, body_limit=1200)
                card = next(row for row in rows if row["path"] == "references/teaching-cards.md")
                self.assertIn(expected, card.get("section_heading", ""), task)
                self.assertIn(expected, card["body"], task)

    def test_chinese_teaching_queries_select_specific_cards(self):
        cases = {
            "为什么频率要完整": "频率",
            "为什么先优化结构": "结构",
        }
        with KnowledgeIndex(self.db, readonly=True) as index:
            for task, expected in cases.items():
                route = route_intent(task)
                rows = index.query_routes(route, limit=4, body_limit=1200)
                card = next(row for row in rows if row["path"] == "references/teaching-cards.md")
                self.assertIn(expected, card.get("section_heading", ""), task)

    def test_compact_request_overrides_profile_and_plain_tasks_use_profile(self):
        compact = route_intent("ENCUT convergence, just the answer")
        ordinary = route_intent("结构优化后静态能")
        self.assertEqual(compact.response_mode, "compact")
        self.assertEqual(ordinary.response_mode, "profile")
        profile = (ROOT / "user_profile.md").read_text(encoding="utf-8")
        self.assertIn("teaching_mode: on_request", profile)
        self.assertIn("default_detail: concise", profile)
        skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("direct request in the current turn takes precedence", skill)
        self.assertIn("keep ordinary calculation answers concise", skill)
        self.assertIn("Do not add a generic glossary lesson", skill)

    def test_concept_teaching_does_not_require_a_build_version(self):
        self.assertEqual(route_intent("EDIFF 是什么").unknowns, ())
        self.assertEqual(route_intent("为什么先优化结构").unknowns, ())


if __name__ == "__main__":
    unittest.main()
