"""Regression cases generalized from two real sessions (no private artifacts).

1. A hand-written inverse matrix wrote active-atom z fractions as 0 (~17 A jumps).
2. A selected HNO3* output had a broken N-O bond before the next stage.
3. Three "distinct" adsorption arrangements were one periodic configuration.
4. Adsorbates were built with tight intermolecular / molecule-surface contacts.
5. Wall-time limits were picked without measuring step cost.
6. A relaxation kept running while the max active force oscillated.
"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from vasp_brain.geometry import (
    Structure,
    cart_to_frac,
    close_contacts,
    compare_bond_identity,
    compare_to_parent,
    deduplicate,
    frac_to_cart,
    inverse3,
    min_image_distance,
    parse_structure_text,
)
from vasp_brain.runtime import estimate_walltime, measure_outcar_timing, review_force_history

ROOT = Path(__file__).resolve().parents[1]
CELL = [[10.0, 0.0, 0.0], [0.0, 10.0, 0.0], [0.0, 0.0, 30.0]]
HEX = [[7.7, 0.0, 0.0], [-3.85, 6.668, 0.0], [0.0, 0.0, 30.0]]


def poscar(lattice, species, counts, frac, flags=None):
    lines = ["test", "1.0", *(" ".join(map(str, v)) for v in lattice), " ".join(species), " ".join(map(str, counts))]
    if flags:
        lines.append("Selective dynamics")
    lines.append("Direct")
    for i, f in enumerate(frac):
        row = " ".join(f"{x:.10f}" for x in f)
        if flags:
            row += " " + " ".join("T" if v else "F" for v in flags[i])
        lines.append(row)
    return "\n".join(lines) + "\n"


def slab_with_molecule():
    # 4 fixed Cu + an N-O "molecule" above the surface.
    frac = [[0.0, 0.0, 0.10], [0.5, 0.0, 0.10], [0.0, 0.5, 0.10], [0.5, 0.5, 0.10],
            [0.25, 0.25, 0.20], [0.25, 0.25, 0.24]]
    flags = [(False,) * 3] * 4 + [(True,) * 3] * 2
    return Structure(lattice=CELL, species=["Cu"] * 4 + ["N", "O"], frac=frac, flags=flags)


class GeometryGateTests(unittest.TestCase):
    def test_inverse_is_verified_and_round_trips_skew_cells(self):
        inv = inverse3(HEX)
        f = [0.31, 0.77, 0.46]
        self.assertTrue(all(abs(a - b) < 1e-12 for a, b in zip(cart_to_frac(frac_to_cart(f, HEX), HEX), f, strict=True)))
        self.assertEqual(len(inv), 3)

    def test_min_image_handles_skew_cell(self):
        # Atoms near opposite corners of a 120-degree cell are close through an image.
        self.assertLess(min_image_distance([0.02, 0.02, 0.5], [0.98, 0.98, 0.5], HEX), 0.5)

    def test_z_collapse_from_wrong_inverse_is_blocked(self):
        parent = slab_with_molecule()
        child = Structure(lattice=CELL, species=parent.species, flags=parent.flags,
                          frac=[list(f) for f in parent.frac])
        for i in (4, 5):  # the active atoms: y += z, z -> 0 (the real bug's signature)
            child.frac[i] = [child.frac[i][0], child.frac[i][1] + child.frac[i][2], 0.0]
        report = compare_to_parent(parent, child, expected_max_displacement=0.1)
        codes = {f["code"] for f in report["findings"]}
        self.assertEqual(report["status"], "blocked")
        self.assertIn("COORDINATE_COLLAPSED_TO_ZERO", codes)
        self.assertIn("DISPLACEMENT_EXCEEDS_INTENT", codes)
        self.assertGreater(report["max_displacement_A"], 5.0)

    def test_small_intended_displacement_passes_and_frozen_motion_blocks(self):
        parent = slab_with_molecule()
        child = Structure(lattice=CELL, species=parent.species, flags=parent.flags, frac=[list(f) for f in parent.frac])
        child.frac[4][0] += 0.005  # 0.05 A
        self.assertEqual(compare_to_parent(parent, child, expected_max_displacement=0.08)["status"], "passed_geometry_checks")
        child.frac[0][2] += 0.01
        codes = {f["code"] for f in compare_to_parent(parent, child, expected_max_displacement=0.08)["findings"]}
        self.assertIn("FROZEN_COMPONENT_MOVED", codes)

    def test_wrap_across_boundary_is_not_a_displacement(self):
        parent = slab_with_molecule()
        child = Structure(lattice=CELL, species=parent.species, flags=parent.flags, frac=[list(f) for f in parent.frac])
        child.frac[4][0] += 1.0
        self.assertLess(compare_to_parent(parent, child)["max_displacement_A"], 1e-9)

    def test_broken_intramolecular_bond_blocks_stage_handoff(self):
        ref = slab_with_molecule()
        out = Structure(lattice=CELL, species=ref.species, flags=ref.flags, frac=[list(f) for f in ref.frac])
        out.frac[5][2] = 0.30  # N-O stretches from 1.2 A to 3.0 A
        report = compare_bond_identity(ref, out, substrate_species=["Cu"])
        codes = {f["code"] for f in report["findings"]}
        self.assertEqual(report["status"], "blocked")
        self.assertIn("INTRAMOLECULAR_BOND_BROKEN", codes)
        self.assertIn("FRAGMENT_COMPOSITION_CHANGED", codes)
        self.assertEqual(compare_bond_identity(ref, ref, substrate_species=["Cu"])["status"], "passed_geometry_checks")

    def test_periodic_translation_duplicates_are_detected(self):
        base = slab_with_molecule()
        shifted = Structure(lattice=CELL, species=base.species, flags=base.flags,
                            frac=[[f[0] + 0.5, f[1] + 0.5, f[2]] for f in base.frac])
        distinct = Structure(lattice=CELL, species=base.species, flags=base.flags,
                             frac=[list(f) for f in base.frac[:4]] + [[0.25, 0.0, 0.20], [0.25, 0.0, 0.24]])
        report = deduplicate({"arr01": base, "arr02": shifted, "arr03": distinct})
        self.assertEqual(report["status"], "blocked")
        self.assertEqual(report["unique_count"], 2)
        self.assertIn(["arr01", "arr02"], report["classes"])

    def test_tight_and_overlapping_contacts(self):
        s = slab_with_molecule()
        crowded = Structure(lattice=CELL, species=[*s.species, "N", "O"], flags=None,
                            frac=[*s.frac, [0.25, 0.45, 0.2], [0.25, 0.45, 0.24]])  # second molecule 2.0 A away
        report = close_contacts(crowded, substrate_species=["Cu"])
        codes = {f["code"] for f in report["findings"]}
        self.assertIn("SEVERE_CLOSE_CONTACT", codes)
        self.assertEqual(sorted(f["formula"] for f in report["fragments"]), ["NO", "NO"])
        # Closer than a bond cutoff, the two molecules merge into one fragment;
        # the fragment formula exposes that instead of the contact screen.
        merged = Structure(lattice=CELL, species=[*s.species, "N", "O"], flags=None,
                           frac=[*s.frac, [0.25, 0.37, 0.2], [0.25, 0.37, 0.24]])
        self.assertEqual([f["formula"] for f in close_contacts(merged, substrate_species=["Cu"])["fragments"]], ["N2O2"])
        self.assertEqual(close_contacts(s, substrate_species=["Cu"])["status"], "passed_geometry_checks")

    def test_parser_reads_cartesian_and_flags(self):
        text = "c\n1.0\n10 0 0\n0 10 0\n0 0 30\nCu N\n1 1\nSelective dynamics\nCartesian\n0 0 3 F F F\n5 5 6 T T T\n"
        s = parse_structure_text(text)
        self.assertAlmostEqual(s.frac[1][2], 0.2)
        self.assertEqual(s.flags[0], (False, False, False))

    def test_cli_exit_status_blocks(self):
        parent = slab_with_molecule()
        bad = [list(f) for f in parent.frac]
        bad[4] = [bad[4][0], bad[4][1] + bad[4][2], 0.0]
        with tempfile.TemporaryDirectory() as d:
            p, c = Path(d) / "parent", Path(d) / "child"
            p.write_text(poscar(CELL, ["Cu", "N", "O"], [4, 1, 1], parent.frac, parent.flags))
            c.write_text(poscar(CELL, ["Cu", "N", "O"], [4, 1, 1], bad, parent.flags))
            r = subprocess.run([sys.executable, str(ROOT / "scripts/check_geometry.py"), str(c), "--parent", str(p),
                                "--expected-max-displacement", "0.1", "--substrate", "Cu"], capture_output=True, text=True)
            self.assertEqual(r.returncode, 2, r.stderr)


class RuntimeGateTests(unittest.TestCase):
    def test_short_limit_is_flagged_from_measured_cost(self):
        # ~184 s per DAV on 26 physical cores, cold first SCF ~70 steps, 15 per later ionic step.
        r = estimate_walltime(seconds_per_electronic_step=184, first_scf_steps=70, electronic_steps_per_ionic=15,
                              expected_ionic_steps=40, requested_hours=12)
        self.assertEqual(r["status"], "insufficient")
        self.assertGreater(r["recommended_hours"], 12)

    def test_physical_core_scaling_is_labelled(self):
        r = estimate_walltime(seconds_per_electronic_step=184, first_scf_steps=70, electronic_steps_per_ionic=15,
                              expected_ionic_steps=10, measured_on_physical_cores=26, target_physical_cores=52)
        self.assertAlmostEqual(r["inputs"]["seconds_per_electronic_step_used"], 92.0)
        self.assertIn("physical cores", r["scaling_note"])

    def test_unmeasured_first_scf_and_site_limit_are_explicit(self):
        r = estimate_walltime(seconds_per_electronic_step=200, electronic_steps_per_ionic=20, expected_ionic_steps=80, site_max_hours=24)
        codes = {f["code"] for f in r["findings"]}
        self.assertIn("FIRST_SCF_UNMEASURED", codes)
        self.assertIn("ESTIMATE_EXCEEDS_LIMIT", codes)

    def test_outcar_timing_is_measured(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "OUTCAR"
            p.write_text("      LOOP:  cpu time  100.0: real time  120.0\n" * 4 + "     LOOP+:  cpu time  500.0: real time  520.0\n")
            m = measure_outcar_timing(p)
            self.assertEqual(m["electronic_steps"], 4)
            self.assertEqual(m["completed_ionic_steps"], 1)
            self.assertAlmostEqual(m["seconds_per_electronic_step"], 120.0)

    def test_real_oscillating_force_history_pauses(self):
        r = review_force_history([1.148, 0.800, 1.166, 0.863, 0.714, 1.995, 0.829], target=0.02)
        self.assertEqual(r["status"], "pause_and_diagnose")
        codes = {f["code"] for f in r["findings"]}
        self.assertIn("FORCE_OSCILLATION", codes)
        self.assertIn("FORCE_FAR_FROM_TARGET", codes)

    def test_monotone_history_progresses(self):
        self.assertEqual(review_force_history([0.9, 0.5, 0.3, 0.15, 0.08, 0.04], target=0.02)["status"], "progressing")
        self.assertEqual(review_force_history([0.05, 0.015], target=0.02)["status"], "below_target")


if __name__ == "__main__":
    unittest.main()
