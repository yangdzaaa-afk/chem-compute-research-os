"""Sampling routes retain evidence without turning analysis into execution."""
import unittest

from vasp_brain.intent import route_intent
from vasp_brain.retrieve import KnowledgeIndex, default_index_path


class AdvancedSamplingRoutes(unittest.TestCase):
    def test_multiple_sampling_methods_keep_separate_requirements(self):
        route = route_intent("比较 Blue moon 与 umbrella 和 metadynamics 的自由能\uff0c不要运行计算")
        refs = {r for b in route.evidence_bundles for r in b["references"]}
        for stem in ("blue-moon-estimator-and-barrier", "umbrella-overlap-and-cv-validation", "metadynamics-bias-and-reweighting"):
            self.assertIn(f"references/evidence/{stem}.md", refs)
        requirements = {r for b in route.evidence_bundles for r in b["required_evidence"]}
        self.assertIn("paired REPORT numerator/denominator production series", requirements)
        self.assertIn("orthogonal-state mixing and basin measure", requirements)
        self.assertIn("continuous bias and aligned trajectory ledger", requirements)

    def test_named_input_files_do_not_erase_sampling_evidence(self):
        route = route_intent("INCAR LBLUEOUT Blue moon REPORT 平均约束力核对")
        refs = {r for b in route.evidence_bundles for r in b["references"]}
        self.assertIn("references/evidence/blue-moon-estimator-and-barrier.md", refs)

    def test_harmonic_thermochemistry_does_not_require_bias_history(self):
        route = route_intent("气相参考 borrowed frequencies 热化学修正")
        self.assertNotIn("references/evidence/metadynamics-bias-and-reweighting.md", route.references)

    def test_irc_routes_to_bidirectional_path_and_endpoint_review(self):
        route = route_intent("IRC_DIRECTION 正反两个方向的 IRC_STOP 终点怎么验")
        self.assertEqual(route.intent_id, "irc_path_validation")
        self.assertIn("references/evidence/irc-path-validation.md", route.references)

    def test_mlff_metadynamics_routes_to_extrapolation_failure_card(self):
        route = route_intent("MLFF metadynamics SFF=1 后哪些结构和 hills 还能用")
        self.assertEqual(route.intent_id, "mlff_metadynamics_failure")
        self.assertIn("references/evidence/mlff-metadynamics-failure-boundaries.md", route.references)

    def test_blue_moon_card_records_build_flag_prerequisite(self):
        route = route_intent("LBLUEOUT -Dtbdyn REPORT Blue Moon")
        self.assertIn("references/evidence/blue-moon-estimator-and-barrier.md", route.references)
        with KnowledgeIndex(default_index_path(), readonly=True) as index:
            rows = index.query_routes(route, limit=4)
        self.assertTrue(any("-Dtbdyn" in row["body"] for row in rows), [row["title"] for row in rows])


if __name__ == "__main__":
    unittest.main()
