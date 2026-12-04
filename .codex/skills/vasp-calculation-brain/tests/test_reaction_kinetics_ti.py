"""New scientific routes preserve method scope and explicit user exclusions."""
import unittest

from vasp_brain.intent import route_intent


def references(route):
    return {ref for bundle in route.evidence_bundles for ref in bundle["references"]}


class ReactionKineticsTI(unittest.TestCase):
    def test_static_saddle_does_not_reintroduce_excluded_shooting(self):
        for task in ("只验收NEB静态鞍点\uff0c不做committor", "NEB static saddle; do not run committor"):
            with self.subTest(task=task):
                route = route_intent(task)
                self.assertEqual(route.workflow, "neb")
                self.assertNotIn("references/evidence/committor-dividing-surface-validation.md", references(route))
                self.assertIn("committor_validation", route.task_semantics["excluded_targets"])

    def test_existing_shooting_evidence_remains_analyzable(self):
        route = route_intent("只分析已有committor结果\uff0c不做committor")
        self.assertIn("committor_validation", route.task_semantics["existing_evidence_targets"])
        self.assertIn("references/evidence/committor-dividing-surface-validation.md", references(route))

    def test_deferred_ti_does_not_remove_active_coordinate_integration(self):
        route = route_intent("先不做TILAMBDA\uff0c只分析 Blue moon 约束力积分")
        self.assertIn("hamiltonian_ti_audit", route.task_semantics["deferred_targets"])
        self.assertNotIn("references/evidence/hamiltonian-ti-reference-and-endpoints.md", references(route))
        self.assertIn("references/evidence/blue-moon-estimator-and-barrier.md", references(route))

    def test_distinct_estimands_keep_evidence_in_comparison(self):
        route = route_intent("对比 Blue moon 约束力积分与 Hamiltonian TI\uff0c并核对 committor 分界面验证")
        required = {item for bundle in route.evidence_bundles for item in bundle["required_evidence"]}
        self.assertIn("coupled Hamiltonian derivative and ensemble", required)
        self.assertIn("paired REPORT numerator/denominator production series", required)
        self.assertIn("per-configuration A/B/unresolved counts and uncertainty", required)
        self.assertTrue(route.task_semantics["alternatives"])

    def test_excluding_specialized_kinetics_keeps_ordinary_metadynamics(self):
        route = route_intent("不要 infrequent metadynamics\uff0c只分析普通 metadynamics 自由能")
        self.assertNotIn("references/evidence/infrequent-metadynamics-rate-validation.md", references(route))
        self.assertIn("references/evidence/metadynamics-bias-and-reweighting.md", references(route))


if __name__ == "__main__":
    unittest.main()
