"""Behavioral regressions for independently discovered contract failures."""
import tempfile
import unittest
from pathlib import Path

from vasp_brain.assess import assess_run_feedback
from vasp_brain.checks import check_input_directory, compare_input_metadata
from vasp_brain.incar import parse_incar_text
from vasp_brain.intent import route_intent
from vasp_brain.model import RunFeedback
from vasp_brain.observe import observe_calculation
from vasp_brain.retrieve import DocumentRecord, KnowledgeIndex
from vasp_brain.structure import parse_kpoints_text, parse_poscar_text, parse_pseudopotential_metadata


POSCAR = "FeO\n1\n1 0 0\n0 1 0\n0 0 1\nFe O\n1 1\nDirect\n0 0 0\n0.5 0.5 0.5\n"


class AuditRepairs(unittest.TestCase):
    def test_poscar_grammar_and_geometry(self):
        self.assertTrue(parse_poscar_text(POSCAR).valid)
        for bad in (POSCAR.replace("0.5 0.5 0.5", "garbage"), POSCAR.replace("0 0 1", "0 0 0"), POSCAR.replace("Fe O\n", "Fe O C\n"), POSCAR.replace("1 1\nDirect", "3 -1\nDirect"), POSCAR.replace("Direct", "nonsense"), POSCAR.replace("0.5 0.5 0.5", "nan 0 0")):
            with self.subTest(bad=bad):
                self.assertFalse(parse_poscar_text(bad).valid)
        self.assertTrue(parse_poscar_text(POSCAR.replace("\n1\n1 0", "\n-10\n1 0")).valid)
        self.assertTrue(parse_poscar_text(POSCAR.replace("\n1\n1 0", "\n1 2 3\n1 0")).valid)

    def test_kpoints_modes(self):
        line = "path\n40\nLine-mode\nReciprocal\n0 0 0 ! G\n0.5 0 0 ! X\n"
        self.assertTrue(parse_kpoints_text(line).valid)
        self.assertFalse(parse_kpoints_text(line.replace("40", "0")).valid)
        self.assertTrue(parse_kpoints_text("auto\n0\nAuto\n30\n").valid)
        self.assertFalse(parse_kpoints_text("explicit\n1\nReciprocal\n0 0 0\n").valid)
        self.assertTrue(parse_kpoints_text("explicit\n1\nReciprocal\n0 0 0 1\n").valid)

    def test_metadata_and_repetitions(self):
        parsed = parse_incar_text("ISPIN=2 # collinear\nMAGMOM=2*5.0 0\nLDAUU=2*0.0\nSYSTEM='a # b'\n")
        self.assertEqual(parsed.values["ISPIN"], 2)
        self.assertEqual(parsed.values["MAGMOM"], [5.0, 5.0, 0])
        self.assertEqual(parsed.values["LDAUU"], [0.0, 0.0])
        self.assertEqual(parsed.values["SYSTEM"], "a # b")
        self.assertFalse(parse_incar_text("MAGMOM=1000000000*1").supported)
        pot = parse_pseudopotential_metadata("TITEL = PAW_PBE Fe_pv 06Sep2000\nENMAX=300; ENMIN=200\n")
        self.assertEqual(pot.species, ["Fe"])
        self.assertEqual((pot.enmax, pot.enmin), ([300.0], [200.0]))

    def test_kspacing_without_kpoints(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "INCAR").write_text("KSPACING=0.2\nMAGMOM=2*5\n")
            (root / "POSCAR").write_text(POSCAR)
            (root / "POTCAR").write_text("TITEL=PAW_PBE Fe_pv\nENMAX=300\nTITEL=PAW_PBE O\nENMAX=400\n")
            report = check_input_directory(root)
            self.assertFalse(any(f["code"] in {"MISSING_INPUT", "POTCAR_POSCAR_ORDER_MISMATCH", "INPUT_ARRAY_LENGTH"} for f in report["findings"]))

    def test_real_observe_feedback_assess_chain(self):
        cases = [
            ("NELM=3\nDAV: 1\nEDIFF is reached\nDAV: 3\n", "not_converged"),
            ("NELM=3\nDAV: 1\nEDIFF is reached\n", "converged"),
            ("NELM=3\nDAV: 1\nreached required accuracy\n", "unknown"),
            ("EDIFF is reached\n", "unknown"),
            ("NELM=3\nIteration 1( 1)\nEDIFF is reached\nIteration 2( 3)\n", "not_converged"),
            ("NELM=3\nIteration 1( 2)\nEDIFF is reached\n", "converged"),
        ]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "OUTCAR"
            for content, expected in cases:
                with self.subTest(content=content):
                    path.write_text(content)
                    observations = observe_calculation(outcar=path)
                    feedback = RunFeedback(run_id="test", observations=observations, execution={"status": "finished", "exit_code": 0}, files=observations["files"])
                    self.assertEqual(assess_run_feedback(feedback).numerical["electronic"], expected)

    def test_force_closing_separator_cannot_absorb_later_numbers(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "OUTCAR"
            path.write_text("POSITION TOTAL-FORCE\n------\n0 0 0 0.01 0.02 0.03\n------\ntotal drift: 1 2 3\n1 2 3 99 99 99\n")
            observed = observe_calculation(outcar=path)
            self.assertEqual(observed["outcar"]["ionic"]["last"]["atom_count"], 1)

    def test_comparison_never_hides_method_changes(self):
        base = {"ENCUT": 520, "GGA": "PE", "POTCAR": "Fe", "KPOINTS": [2, 2, 2]}
        for key, value in (("GGA", "PS"), ("POTCAR", "Fe_pv"), ("KPOINTS", [8, 8, 8])):
            result = compare_input_metadata(base, {**base, key: value})
            self.assertEqual(result["status"], "different")
            self.assertIn(key, [d["field"] for d in result["differences"]])
        self.assertEqual(compare_input_metadata(base, base)["status"], "unknown")

    def test_multiobjective_routes_and_ambiguity(self):
        self.assertEqual(route_intent("FeO Fe_pv POTCAR 配对 U数组长度").workflow, "input_audit")
        md = route_intent("AIMD liquid lithium diffusion MSD error finite-size correction")
        self.assertNotIn("defect_charge_correction", [b["workflow"] for b in md.evidence_bundles])
        multi = route_intent("phonon LO-TO NAC plus HSE DOS and charged oxygen vacancy eFNV")
        self.assertTrue({"phonon", "hybrid", "bands", "defect_charge_correction"}.issubset({b["workflow"] for b in multi.evidence_bundles}))
        thermo = route_intent("CO/Pt adsorption Gibbs 298 K 1 bar 1 M coverage")
        self.assertTrue({"surface", "free_energy"}.issubset({b["workflow"] for b in thermo.evidence_bundles}))

    def test_long_page_match_and_internal_exclusion(self):
        with tempfile.TemporaryDirectory() as folder:
            with KnowledgeIndex(Path(folder) / "index.db") as index:
                index.add(DocumentRecord(title="Known issues", path="issues", body="intro " * 4000 + "FERWE corrected state order version 6.6.0"))
                index.add(DocumentRecord(title="capabilities", path="references/capability-matrix.json", body="FERWE"))
                index.commit()
                rows = index.query("FERWE")
                self.assertEqual(len(rows), 1)
                self.assertIn("FERWE", rows[0]["body"])
                self.assertLessEqual(len(rows[0]["body"]), 1800)
                self.assertEqual(index.query_routes(route_intent("xyzzy")), [])
                continuation = index.read_document(rows[0]["doc_id"], offset=24000, limit=400)
                self.assertIn("FERWE", continuation["body"])


if __name__ == "__main__":
    unittest.main()
