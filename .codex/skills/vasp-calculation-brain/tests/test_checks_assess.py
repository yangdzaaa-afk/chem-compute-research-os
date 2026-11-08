import tempfile
import unittest
from pathlib import Path

from vasp_brain.assess import assess_run_feedback
from vasp_brain.checks import check_input_directory, compare_input_metadata
from vasp_brain.incar import parse_incar_text
from vasp_brain.model import RunFeedback


class CheckAssessTests(unittest.TestCase):
    def test_declared_dipole_reference_must_match_actual_incar(self):
        declared = {"LDIPOL": True, "IDIPOL": 3, "DIPOL": "0.5 0.5 0.3760"}
        actual = {"incar": parse_incar_text(
            "LDIPOL = .TRUE.\nIDIPOL = 3\nDIPOL = 0.5 0.5 0.46\n"
        ).as_dict()}
        report = compare_input_metadata(declared, actual)
        self.assertEqual([item["field"] for item in report["differences"]], ["DIPOL"])
        self.assertEqual(report["status"], "different")

    def test_dipole_comparison_preserves_changes_and_unknowns(self):
        declared = {"LDIPOL": ".TRUE.", "IDIPOL": "3", "DIPOL": "0.5 0.5 4.6D-1"}
        actual = {"LDIPOL": True, "IDIPOL": 3, "DIPOL": [0.5, 0.5, 0.46]}
        self.assertEqual(compare_input_metadata(declared, actual)["differences"], [])
        for field, value in (("LDIPOL", False), ("IDIPOL", 2), ("DIPOL", [0.5, 0.5, 0.39])):
            with self.subTest(field=field):
                report = compare_input_metadata(actual, {**actual, field: value})
                self.assertEqual([item["field"] for item in report["differences"]], [field])
        self.assertIn("DIPOL", compare_input_metadata({"LDIPOL": True}, actual)["unknowns"])

    def test_version_gate_and_metadata(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "INCAR").write_text("ISPIN = 2\nLNONCOLLINEAR = .TRUE.\n", encoding="utf-8")
            (root / "POSCAR").write_text("Si\n1\n1 0 0\n0 1 0\n0 0 1\nSi\n1\nDirect\n0 0 0\n", encoding="utf-8")
            (root / "KPOINTS").write_text("mesh\n0\nGamma\n2 2 2\n0 0 0\n", encoding="utf-8")
            (root / "POTCAR").write_text("TITEL = PAW_PBE Si\nENMAX = 245.0\n", encoding="utf-8")
            report = check_input_directory(root, vasp_version="6.5.0")
            self.assertTrue(any(item["code"] == "NONCOLLINEAR_ISPIN_GATE" for item in report["findings"]))
            self.assertEqual(report["poscar"]["species"], ["Si"])

    def test_assessment_keeps_numerical_unknown(self):
        feedback = RunFeedback(run_id="r1", execution={"status": "finished", "exit_code": 0}, observations={"electronic": {}}, files={"missing": ["vasprun.xml"]})
        assessment = assess_run_feedback(feedback)
        self.assertEqual(assessment.numerical["electronic"], "unknown")
        self.assertIn("vasprun.xml", assessment.blocking_unknowns)


if __name__ == "__main__":
    unittest.main()
