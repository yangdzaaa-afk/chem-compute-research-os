"""Implementation checks need the declared displacement subspace, not a guessed mask."""
import unittest

from vasp_brain.conflicts import compatibility_review, method_conflicts
from vasp_brain.intent import route_intent
from vasp_brain.semantics import analyze_task


class PartialHessianReview(unittest.TestCase):
    def test_ordinary_inputs_do_not_imply_generator_override_evidence(self):
        route = route_intent("POSCAR INCAR KPOINTS POTCAR input consistency")
        self.assertNotIn("references/evidence/generated-input-and-recovery-audit.md", route.references)
        explicit = route_intent("POSCAR INCAR auto_ismear 参数被覆盖")
        self.assertIn("references/evidence/generated-input-and-recovery-audit.md", explicit.references)

    def test_subspace_changes_symmetry_displacement_support_review(self):
        task = "局部频率"
        semantics = analyze_task(task)
        for subspace, ibrion, expected in (("partial", 6, True), ("partial", 5, False), ("full", 6, False)):
            with self.subTest(subspace=subspace, ibrion=ibrion):
                rows = method_conflicts(task, semantics, {"IBRION": ibrion},
                                        context={"finite_difference_subspace": subspace})
                self.assertEqual("PARTIAL_HESSIAN_SYMMETRY_DISPLACEMENTS" in {r["id"] for r in rows}, expected)

    def test_missing_subspace_is_unknown_instead_of_assumed_full(self):
        review = compatibility_review("frequency calculation", {}, {"IBRION": 6})
        self.assertIn("finite_difference_subspace", {g["field"] for g in review["context_gaps"]})
        self.assertFalse(review["compatibility_certified"])

    def test_mixed_thermochemistry_retains_all_evidence_cards(self):
        route = route_intent("气相参考 borrowed frequencies and rate determining step")
        refs = {ref for bundle in route.evidence_bundles for ref in bundle["references"]}
        self.assertIn("references/evidence/molecular-reference-and-correction-ledger.md", refs)
        self.assertIn("references/evidence/kinetic-claims-and-barrier-references.md", refs)


if __name__ == "__main__":
    unittest.main()
