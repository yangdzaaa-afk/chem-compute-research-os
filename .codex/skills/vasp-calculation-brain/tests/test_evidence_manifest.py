import copy
import unittest
from pathlib import Path

from vasp_brain.campaign import audit_campaign
from vasp_brain.evidence_manifest import audit_evidence_manifest
from vasp_brain.intent import route_intent
from vasp_brain.retrieve import KnowledgeIndex


def fixture():
    expected = [{"atom": 2, "direction": axis, "amplitude_A": sign * .015}
                for axis in "xyz" for sign in (-1, 1)]
    return {"geometries": {"g": {"elements": ["Ti", "O", "H"]}},
            "role_maps": [{"geometry_id": "g", "required_roles": ["adsorbate"],
                           "expected_counts": {"adsorbate": 2}, "evidence_ids": ["roles"],
                           "assignments": [{"atom": 2, "element": "O", "role": "adsorbate"},
                                           {"atom": 3, "element": "H", "role": "adsorbate"}]}],
            "finite_displacements": {"reference_geometry_id": "g", "settings_id": "s",
                                     "plan_evidence_ids": ["plan"], "expected": expected,
                                     "observed": [{**r, "reference_geometry_id": "g", "settings_id": "s",
                                                   "scf_converged": True, "force_evidence_ids": [f"force-{n}"]}
                                                  for n, r in enumerate(expected)]}}


class EvidenceManifestTests(unittest.TestCase):
    def test_malformed_input_stays_reviewable(self):
        for data in (None, [], {"finite_displacements": None}, {"role_maps": [None]},
                     {"geometries": {"g": {"elements": None}}}):
            with self.subTest(data=data):
                self.assertIn("MANIFEST_SCHEMA_INVALID", self.codes(data))

    def codes(self, data):
        return {r["code"] for r in audit_evidence_manifest(data)["findings"]}

    def test_valid_declared_coverage_is_not_scientific_acceptance(self):
        result = audit_evidence_manifest(fixture())
        self.assertEqual(result["status"], "declared_integrity_checked")
        self.assertEqual(result["scientific_acceptance"], "calling_model_review_required")

    def test_empty_slice_cannot_pass_required_role(self):
        data = fixture()
        data["role_maps"][0]["assignments"] = []
        self.assertIn("REQUIRED_ROLE_EMPTY", self.codes(data))

    def test_stale_reordered_element_map_is_rejected(self):
        data = fixture()
        data["geometries"]["g"]["elements"] = ["Ti", "H", "O"]
        self.assertIn("ROLE_ASSIGNMENT_INVALID", self.codes(data))

    def test_count_preserving_duplicate_cannot_hide_missing_direction(self):
        data = fixture()
        obs = data["finite_displacements"]["observed"]
        obs[-1] = copy.deepcopy(obs[0])
        self.assertEqual(len(obs), len(data["finite_displacements"]["expected"]))
        self.assertTrue({"DISPLACEMENT_DUPLICATE", "DISPLACEMENT_MISSING"} <= self.codes(data))

    def test_mixed_reference_and_unconverged_forces_are_not_complete(self):
        data = fixture()
        obs = data["finite_displacements"]["observed"]
        obs[0]["reference_geometry_id"] = "different-parent"
        obs[1]["scf_converged"] = False
        obs[2]["force_evidence_ids"] = []
        self.assertTrue({"DISPLACEMENT_REFERENCE_MISMATCH", "DISPLACEMENT_FORCE_UNVERIFIED"} <= self.codes(data))

    def test_nan_zero_and_wrong_atom_are_rejected(self):
        for value in (float("nan"), 0):
            data = fixture()
            data["finite_displacements"]["observed"][0]["amplitude_A"] = value
            self.assertIn("DISPLACEMENT_INVALID", self.codes(data))
        data = fixture()
        data["role_maps"][0]["assignments"][0]["atom"] = 95
        self.assertIn("ROLE_ASSIGNMENT_INVALID", self.codes(data))

    def test_transfer_cannot_reuse_target_atom(self):
        data = fixture()
        data["transfers"] = [{"source_geometry_id": "g", "target_geometry_id": "g",
            "evidence_ids": ["map"], "pairs": [{"source_atom": 2, "target_atom": 2},
                                                {"source_atom": 3, "target_atom": 2}]}]
        self.assertIn("TRANSFER_MAPPING_INVALID", self.codes(data))

    def test_campaign_propagates_manifest_gap_despite_supported_reviews(self):
        review = {"status": "supported", "basis": "reviewed", "evidence_ids": ["review"]}
        row = {"id": "S", "target_label": "adsorbate", "identity_review": {**review, "relation": "matches_target"},
               **{key: review for key in ("pairing_review", "constraint_review", "numerical_review", "thermochemistry_review")},
               "selected": {stage: {"source": stage, "geometry_id": "g", "evidence_ids": [stage]}
                            for stage in ("relax", "static", "frequency")}, "evidence_manifest": fixture()}
        row["evidence_manifest"]["finite_displacements"]["observed"].pop()
        result = audit_campaign({"states": [row]})
        self.assertIn("evidence_manifest_integrity", result["states"][0]["gaps"])

    def test_real_use_force_wording_selects_symptom_guidance(self):
        task = "结构优化过程中最大力先下降后升高\uff0cIBRION POTIM EDIFF\uff0c诊断力波动"
        route = route_intent(task)
        self.assertEqual(route.intent_id, "ionic_force_history")
        self.assertEqual(route.evidence_bundles[0]["references"][0], "references/evidence/ionic-force-history-diagnosis.md")

    def test_force_diagnosis_recalls_primary_source_within_eight_results(self):
        root = Path(__file__).resolve().parents[1]
        route = route_intent("结构优化过程中最大力先下降后升高\uff0cIBRION POTIM EDIFF\uff0c诊断力波动")
        with KnowledgeIndex(root / "index/vasp_knowledge.sqlite3", readonly=True) as index:
            rows = index.query_routes(route, limit=8)
        self.assertEqual(rows[0]["source_id"], "ionic-force-history-diagnosis")
        self.assertTrue(any(row["source_type"] == "official" and row["url"].endswith("/Structure_optimization") for row in rows))
        self.assertFalse(any("edwav-20734" in row["source_id"] for row in rows))


if __name__ == "__main__":
    unittest.main()
