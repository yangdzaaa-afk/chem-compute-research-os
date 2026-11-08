import unittest

from vasp_brain.response_contract import check_markdown_response, check_response


class ResponseContractTests(unittest.TestCase):
    def test_teaching_requires_explanation_and_evidence(self):
        result = check_response({"mode": "teaching", "sections": {"answer": "EDIFF controls SCF"}})
        self.assertEqual(result["status"], "failed")
        self.assertTrue(any("why" in error for error in result["errors"]))

    def test_compact_can_omit_teaching_text_but_keeps_unknowns(self):
        result = check_response({"mode": "compact", "sections": {"answer": "Convergence status is not yet established.", "blocking_unknowns": []}})
        self.assertEqual(result["status"], "passed")

    def test_json_actionable_answer_requires_structured_recommendation(self):
        result = check_response({"mode": "compact", "sections": {"answer": "Use a convergence test", "blocking_unknowns": []}})
        self.assertTrue(any("structured recommendations" in error for error in result["errors"]))

    def test_recommendation_requires_provenance(self):
        result = check_response({"mode": "profile", "sections": {"answer": "recommend", "blocking_unknowns": []}, "recommendations": [{"name": "ENCUT", "value": 520, "role": "cutoff", "basis": "proposed", "conditions": []}]})
        self.assertEqual(result["status"], "failed")
        self.assertTrue(any("conditions" in error for error in result["errors"]))

    def test_evidence_recommendation_requires_typed_fields_and_scope(self):
        result = check_response({
            "mode": "profile", "sections": {"answer": "Set ENCUT", "blocking_unknowns": []},
            "recommendations": [{"name": "ENCUT", "value": 520, "role": "cutoff",
                                 "basis": "official_default", "conditions": ["for this POTCAR"],
                                 "vasp_versions": [], "evidence_ids": ["vasp-wiki:ENCUT"]}],
        })
        self.assertEqual(result["status"], "failed")
        self.assertTrue(any("vasp_versions" in error for error in result["errors"]))

    def test_version_scope_must_be_a_version_or_explicit_unknown(self):
        response = {
            "mode": "profile", "sections": {"answer": "Use the parameter", "blocking_unknowns": []},
            "recommendations": [{"name": "ENCUT", "value": 520, "role": "cutoff", "basis": "proposed",
                                 "conditions": ["converge the target observable"], "vasp_versions": ["latest"], "evidence_ids": []}],
        }
        self.assertTrue(any("vasp_versions" in error for error in check_response(response)["errors"]))
        response["recommendations"][0]["vasp_versions"] = ["unknown"]
        self.assertEqual(check_response(response)["status"], "passed")

    def test_rendered_markdown_recommendation_requires_all_provenance_columns(self):
        valid = """## 建议
| recommendation | basis | conditions | vasp_versions | evidence_ids |
| --- | --- | --- | --- | --- |
| Increase ENCUT | proposed | Converge the target energy | [6.6.1] | [vasp-wiki:ENCUT] |
"""
        self.assertEqual(check_markdown_response(valid)["status"], "passed")
        missing_column = valid.replace(" | evidence_ids |", " |")
        self.assertEqual(check_markdown_response(missing_column)["status"], "failed")
        missing_value = valid.replace("| proposed | Converge the target energy |", "| proposed | - |")
        self.assertEqual(check_markdown_response(missing_value)["status"], "failed")

    def test_rendered_markdown_rejects_actionable_advice_outside_the_provenance_table(self):
        valid = """## Recommendations
| recommendation | basis | conditions | vasp_versions | evidence_ids |
| --- | --- | --- | --- | --- |
| Increase ENCUT | proposed | Converge target energy | unknown | local:test |

Also set NSW=100 for the relaxation.
"""
        result = check_markdown_response(valid)
        self.assertEqual(result["status"], "failed")
        self.assertTrue(any("actionable prose outside" in error for error in result["errors"]))

    def test_rendered_markdown_checks_later_sections_and_evidence_basis(self):
        after_table = """## Recommendations
| recommendation | basis | conditions | vasp_versions | evidence_ids |
| --- | --- | --- | --- | --- |
| Increase ENCUT | proposed | converge target energy | unknown | not_applicable |

## Next steps
Set NSW=100 for the relaxation.
"""
        result = check_markdown_response(after_table)
        self.assertEqual(result["status"], "failed")
        self.assertTrue(any("outside the recommendations table" in error for error in result["errors"]))

        bad_basis = after_table.replace("proposed", "vague")
        bad_basis = bad_basis.replace("## Next steps\nSet NSW=100 for the relaxation.\n", "")
        result = check_markdown_response(bad_basis)
        self.assertEqual(result["status"], "failed")
        self.assertTrue(any("basis" in error for error in result["errors"]))

    def test_markdown_without_recommendations_does_not_force_a_table(self):
        self.assertEqual(check_markdown_response("EDIFF controls electronic SCF convergence.")["status"], "passed")
        self.assertEqual(check_markdown_response("建议提高 ENCUT 后检查目标能量收敛。")["status"], "failed")
        self.assertEqual(check_markdown_response("## 说明\n这里解释为什么要检查收敛。\n")["status"], "passed")

    def test_markdown_rejects_unscoped_version_claim(self):
        text = """## Recommendations
| recommendation | basis | conditions | vasp_versions | evidence_ids |
| --- | --- | --- | --- | --- |
| Increase ENCUT | proposed | converge target energy | latest | local:test |
"""
        result = check_markdown_response(text)
        self.assertTrue(any("VASP version" in error for error in result["errors"]))


if __name__ == "__main__":
    unittest.main()
