import tempfile
import unittest
from pathlib import Path

from vasp_brain.observe import (
    observe_calculation,
    observe_oszicar,
    observe_outcar,
    observe_vasprun_xml,
)


class ObserveTests(unittest.TestCase):
    def test_first_scf_keeps_numeric_evidence_before_any_ionic_step(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "OSZICAR"
            path.write_text(
                " N E dE d eps ncg rms rms(c)\n"
                "DAV: 1 1.2D+03 1.2D+03 -3.0D+02 100 9.0D+00\n"
                "DAV: 2 -2.0E+02 -1.4E+03 -2.0E+02 120 8.0E+00 7.0E+01\n"
                "DAV: 3 1.5E+05 1.502E+05 -1.0E+02 130 7.0E+00 7.8E+01\n"
            )
            observed = observe_oszicar(path, keep=2)
            self.assertEqual(observed["records"], [])
            recent = observed["electronic"]["recent"]
            self.assertEqual(len(recent), 2)
            self.assertEqual(recent[-1]["delta_e"], 150200.0)
            self.assertEqual(recent[-1]["rms_charge"], 78.0)
            self.assertEqual(observed["electronic"]["trend_status"], "requires_model_review")

    def test_scf_tail_does_not_mix_cycles_or_invent_missing_charge_residual(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "OSZICAR"
            path.write_text(
                "DAV: 9 -100 -0.001 -0.002 100 0.01 0.02\n"
                " 1 F= -100 E0= -100 d E = -0.001\n"
                "DAV: 1 -101 -1 -0.1 100 0.1\n"
                "DAV: 2 -101.1 -0.1 -0.01 100 0.01 0.03\n"
                "DAV: 3 **** -0.1 -0.01 100 0.01\n"
            )
            observed = observe_oszicar(path)
            current = observed["electronic"]["current_cycle_recent"]
            self.assertEqual([item["iteration"] for item in current], [1, 2])
            self.assertIsNone(current[0]["rms_charge"])
            self.assertEqual(observed["last"]["ionic_step"], 1)
            self.assertEqual(observed["electronic"]["unparsed_lines"], 1)

    def test_nelm_is_diagnostic_not_convergence(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "OUTCAR"
            path.write_text("vasp.6.5.0\n NELM = 60\n DAV: 60 -0.1\n", encoding="utf-8")
            observed = observe_outcar(path)
            codes = {item["code"] for item in observed["diagnostics"]}
            self.assertIn("NELM_REACHED", codes)
            self.assertEqual(observed["electronic"]["convergence_markers"], 0)

    def test_missing_output_is_explicit(self):
        observed = observe_calculation("/definitely/missing/OUTCAR")
        self.assertEqual(observed["files"]["missing"], ["OUTCAR"])

    def test_force_block_is_bounded_and_summarized(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "OUTCAR"
            path.write_text("POSITION                                       TOTAL-FORCE (eV/Angst)\n -----------------------------------------------------------------------------------\n 0.0 0.0 0.0  0.10 0.00 0.00\n 0.0 0.0 0.0  0.00 0.20 0.00\n\n", encoding="utf-8")
            observed = observe_outcar(path)
            self.assertAlmostEqual(observed["ionic"]["last"]["force_max"], 0.20)
            self.assertEqual(observed["ionic"]["last"]["atom_count"], 2)

    def test_vasprun_iterparse_reports_partial_xml(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "vasprun.xml"
            path.write_text("<model><calculation><energy><i name='e_fr_energy'>-1.2</i></energy></calculation>", encoding="utf-8")
            observed = observe_vasprun_xml(path)
            self.assertEqual(observed["calculations"], 1)
            self.assertEqual(observed["energies"][0]["value"], -1.2)
            self.assertEqual(observed["status"], "partial_or_invalid")


if __name__ == "__main__":
    unittest.main()
