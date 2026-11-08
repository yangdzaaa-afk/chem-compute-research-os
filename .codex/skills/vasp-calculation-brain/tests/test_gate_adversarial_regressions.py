"""Regression tests for defects confirmed by the adversarial review of the geometry/runtime gates."""
import math
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from vasp_brain.geometry import (
    Structure, cart_to_frac, close_contacts, compare_bond_identity, compare_to_parent, deduplicate,
    element_of, lattice_automorphisms, parse_structure_text, presubmit_geometry_gate,
)
from vasp_brain.runtime import estimate_walltime, measure_outcar_timing, review_force_history

ROOT = Path(__file__).resolve().parents[1]
CELL = [[10.0, 0.0, 0.0], [0.0, 10.0, 0.0], [0.0, 0.0, 30.0]]


def cu111_with_pyridines(n_mol=3, rotate=False, shift=(0.0, 0.0)):
    """6-layer Cu(111) (5x2 rows simplified to a hexagonal cell) + 4-methylpyridine N-down on top sites."""
    a = 2.556
    nx, ny, layers = 4, 4, 4
    lattice = [[nx * a, 0.0, 0.0], [-ny * a / 2, ny * a * math.sqrt(3) / 2, 0.0], [0.0, 0.0, 35.0]]
    frac, species, flags = [], [], []
    dz = a * math.sqrt(2.0 / 3.0)
    stack = [(0, 0), (1 / 3, 2 / 3), (2 / 3, 1 / 3)]
    for layer in range(layers):
        ox, oy = stack[layer % 3]
        for i in range(nx):
            for j in range(ny):
                frac.append([(i + ox) / nx, (j + oy) / ny, (2.0 + layer * dz) / 35.0])
                species.append("Cu")
                flags.append((False,) * 3 if layer < 2 else (True,) * 3)
    top_z = 2.0 + (layers - 1) * dz
    top = [(i + stack[(layers - 1) % 3][0]) / nx for i in range(nx)]
    # Molecule template (Cartesian, N at origin, ring in xz plane, tilted ~80 deg handled as upright here).
    ring = [("N", 0.0, 0.0, 0.0), ("C", 1.14, 0.0, 0.69), ("C", 1.19, 0.0, 2.08), ("C", 0.0, 0.0, 2.80),
            ("C", -1.19, 0.0, 2.08), ("C", -1.14, 0.0, 0.69), ("C", 0.0, 0.0, 4.30),
            ("H", 2.07, 0.0, 0.13), ("H", 2.16, 0.0, 2.57), ("H", -2.16, 0.0, 2.57), ("H", -2.07, 0.0, 0.13),
            ("H", 0.0, 1.02, 4.68), ("H", 0.88, -0.51, 4.68), ("H", -0.88, -0.51, 4.68)]
    sites = [(0, 0), (2, 1), (1, 3)][:n_mol]
    for (si, sj) in sites:
        site_frac = [(si + stack[(layers - 1) % 3][0]) / nx, (sj + stack[(layers - 1) % 3][1]) / ny]
        base = [site_frac[0] * lattice[0][k] + site_frac[1] * lattice[1][k] for k in range(3)]
        base[2] = top_z + 2.05
        for el, x, y, z in ring:
            if rotate:
                x, y = y, x
            cart = [base[0] + x, base[1] + y, base[2] + z]
            f = cart_to_frac(cart, lattice)
            frac.append([f[0] + shift[0], f[1] + shift[1], f[2]])
            species.append(el)
            flags.append((True,) * 3)
    order = sorted(range(len(species)), key=lambda i: ["Cu", "N", "C", "H"].index(species[i]))
    return Structure(lattice=lattice, species=[species[i] for i in order], frac=[frac[i] for i in order],
                     flags=[flags[i] for i in order]), len([s for s in species if s == "Cu"])


def mol(species, frac, lattice=CELL, flags=None):
    return Structure(lattice=lattice, species=list(species), frac=[list(f) for f in frac], flags=flags)


class SubstrateDeclarationTests(unittest.TestCase):
    def test_undeclared_metal_slab_cannot_pass(self):
        slab, ncu = cu111_with_pyridines()
        report = close_contacts(slab)
        self.assertEqual(report["status"], "blocked")
        self.assertIn("SUBSTRATE_UNDECLARED", {f["code"] for f in report["findings"]})
        self.assertNotIn("SUBSTRATE_UNDECLARED", {f["code"] for f in close_contacts(slab, substrate_species=["Cu"])["findings"]})

    def test_realistic_intact_adsorbates_have_no_errors_and_n_cu_is_an_anchor(self):
        slab, ncu = cu111_with_pyridines()
        report = close_contacts(slab, substrate_atoms=range(1, ncu + 1))
        errors = [f for f in report["findings"] if f["severity"] == "error"]
        self.assertEqual(errors, [], report["findings"])
        self.assertEqual(sorted(f["formula"] for f in report["fragments"]), ["C6H7N"] * 3)

    def test_substrate_by_index_keeps_oxide_adsorbate_bonds_intramolecular(self):
        # Ti O support + N O adsorbate; by element the N-O break would look like an anchor change.
        ref = mol(["Ti", "O", "N", "O"], [[0, 0, 0.1], [0.2, 0, 0.1], [0.5, 0.5, 0.3], [0.5, 0.5, 0.34]])
        cand = mol(ref.species, ref.frac[:3] + [[0.5, 0.5, 0.384]])
        by_index = compare_bond_identity(ref, cand, substrate_atoms=[1, 2])
        self.assertIn("INTRAMOLECULAR_BOND_BROKEN", {f["code"] for f in by_index["findings"]})

    def test_potcar_suffix_species_labels_normalize(self):
        self.assertEqual(element_of("Cu_pv"), "Cu")
        self.assertEqual(element_of("Cu/1a2b3c"), "Cu")
        text = "c\n1.0\n10 0 0\n0 10 0\n0 0 30\nCu_pv N\n1 1\nDirect\n0 0 0.1\n0.5 0.5 0.2\n"
        self.assertEqual(parse_structure_text(text).species, ["Cu", "N"])


class ContactAndBondTests(unittest.TestCase):
    def test_duplicated_atom_is_an_overlap(self):
        s = mol(["N", "O", "O"], [[0.5, 0.5, 0.5], [0.5, 0.5, 0.54], [0.5, 0.5, 0.5401]])
        self.assertIn("ATOM_OVERLAP", {f["code"] for f in close_contacts(s, no_substrate=True)["findings"]})

    def test_h2_is_bonded_not_a_clash(self):
        h2 = mol(["H", "H"], [[0.5, 0.5, 0.5], [0.5, 0.5, 0.5 + 0.751 / 30]])
        report = close_contacts(h2, no_substrate=True)
        self.assertEqual(report["status"], "passed_geometry_checks", report["findings"])
        stretched = mol(["H", "H"], [[0.5, 0.5, 0.5], [0.5, 0.5, 0.5 + 0.740 / 30]])
        self.assertEqual(compare_bond_identity(stretched, h2, no_substrate=True)["status"], "passed_geometry_checks")

    def test_overbonded_hydrogen_flags_interpenetrating_molecules(self):
        s = mol(["C", "H", "C"], [[0.40, 0.5, 0.5], [0.50, 0.5, 0.5], [0.60, 0.5, 0.5]])
        self.assertIn("HYDROGEN_OVERBONDED", {f["code"] for f in close_contacts(s, no_substrate=True)["findings"]})

    def test_real_hh_214_contact_warns(self):
        # Two CH4-like H atoms from different molecules at 2.14 A.
        s = mol(["C", "H", "C", "H"], [[0.30, 0.5, 0.5], [0.409, 0.5, 0.5], [0.732, 0.5, 0.5], [0.623, 0.5, 0.5]])
        report = close_contacts(s, no_substrate=True)
        self.assertIn("TIGHT_CONTACT", {f["code"] for f in report["findings"]})

    def test_ring_carbon_near_surface_is_undeclared_anchor(self):
        s = mol(["Cu", "Cu", "Cu", "Cu", "C", "H"], [[0, 0, 0.1], [0.25, 0, 0.1], [0, 0.25, 0.1], [0.25, 0.25, 0.1], [0.0, 0.0, 0.1 + 2.04 / 30], [0.0, 0.0, 0.1 + 3.13 / 30]])
        codes = {f["code"] for f in close_contacts(s, substrate_species=["Cu"])["findings"]}
        self.assertIn("UNDECLARED_ANCHOR", codes)

    def test_anchor_hysteresis_ignores_small_step(self):
        cu = [[0, 0, 0.1], [0.25, 0, 0.1], [0, 0.25, 0.1], [0.25, 0.25, 0.1]]
        a = mol(["Cu"] * 4 + ["O"], cu + [[0, 0, 0.1 + 2.36 / 30]])
        b = mol(a.species, cu + [[0, 0, 0.1 + 2.39 / 30]])
        self.assertNotIn("SURFACE_ANCHOR_CHANGED", {f["code"] for f in compare_bond_identity(a, b, substrate_species=["Cu"])["findings"]})


class DisplacementTests(unittest.TestCase):
    def setUp(self):
        self.flags = [(False,) * 3, (True, True, False)]
        self.parent = mol(["Cu", "N"], [[0, 0, 0.1], [0.5, 0.5, 0.2]], flags=self.flags)

    def child(self, n_frac):
        return mol(["Cu", "N"], [[0, 0, 0.1], n_frac], flags=self.flags)

    def test_partial_flag_component_motion_blocks(self):
        report = compare_to_parent(self.parent, self.child([0.5, 0.5, 0.22]), expected_max_displacement=1.0)
        self.assertIn("FROZEN_COMPONENT_MOVED", {f["code"] for f in report["findings"]})

    def test_wrap_noise_is_not_a_collapse(self):
        p = mol(["N"], [[0.9999999, 0.5, 0.5]])
        c = mol(["N"], [[0.0, 0.5, 0.5]])
        self.assertEqual(compare_to_parent(p, c)["status"], "passed_geometry_checks")
        p2 = mol(["N"], [[-0.0005, 0.5, 0.5]])
        self.assertNotIn("COORDINATE_COLLAPSED_TO_ZERO", {f["code"] for f in compare_to_parent(p2, c)["findings"]})

    def test_tiny_negative_collapse_is_caught_and_undeclared_jump_blocks(self):
        p = mol(["N"], [[0.5, 0.5, 0.46]])
        c = mol(["N"], [[0.5, 0.5, -3e-16]])
        codes = {f["code"] for f in compare_to_parent(p, c)["findings"]}
        self.assertIn("COORDINATE_COLLAPSED_TO_ZERO", codes)
        self.assertEqual(compare_to_parent(p, c)["status"], "blocked")
        jump = compare_to_parent(p, mol(["N"], [[0.5, 0.5, 0.15]]))
        self.assertEqual(jump["status"], "blocked")

    def test_unapplied_displacement_blocks(self):
        report = compare_to_parent(self.parent, self.parent, expected_max_displacement=0.0786)
        self.assertIn("DISPLACEMENT_NOT_APPLIED", {f["code"] for f in report["findings"]})

    def test_declared_stage_flag_change_is_info(self):
        child = mol(["Cu", "N"], self.parent.frac, flags=[(False,) * 3, (True,) * 3])
        report = compare_to_parent(self.parent, child, allow_flag_change=True)
        self.assertEqual(report["status"], "passed_geometry_checks")

    def test_identity_requested_without_parent_is_reported(self):
        report = presubmit_geometry_gate(self.parent, check_identity=True, no_substrate=True)
        self.assertEqual(report["status"], "blocked")


class EquivalenceTests(unittest.TestCase):
    def test_metric_tolerance_not_loosened_by_vacuum(self):
        rect = [[7.70, 0, 0], [0, 7.75, 0], [0, 0, 30.0]]
        ops = lattice_automorphisms(rect, in_plane_only=True)
        self.assertEqual(len(ops), 4)

    def test_tilted_c_keeps_in_plane_rotations(self):
        a = 2.556 * 3
        hexa = [[a, 0, 0], [-a / 2, a * math.sqrt(3) / 2, 0], [a / 3, a / (2 * math.sqrt(3)), 30.0]]
        ops = lattice_automorphisms(hexa, in_plane_only=True)
        self.assertGreater(len(ops), 2)

    def test_partial_flag_difference_is_not_duplicate(self):
        a = mol(["N", "O"], [[0.5, 0.5, 0.3], [0.5, 0.5, 0.34]], flags=[(True,) * 3, (True,) * 3])
        b = mol(["N", "O"], a.frac, flags=[(True,) * 3, (True, True, False)])
        self.assertEqual(deduplicate({"a": a, "b": b})["unique_count"], 2)

    def test_realistic_translation_duplicate_and_distinct_candidate(self):
        base, ncu = cu111_with_pyridines()
        shifted, _ = cu111_with_pyridines(shift=(0.25, 0.25))
        rotated, _ = cu111_with_pyridines(rotate=True)
        start = time.time()
        report = deduplicate({"arr01": base, "arr02": shifted, "arr03": rotated})
        self.assertLess(time.time() - start, 60)
        self.assertIn(["arr01", "arr02"], report["classes"])
        self.assertEqual(report["unique_count"], 2)

    def test_near_duplicates_warn(self):
        a = mol(["N", "O"], [[0.5, 0.5, 0.3], [0.5, 0.5, 0.34]])
        b = mol(["N", "O"], [[0.512, 0.5, 0.3], [0.5, 0.5, 0.34]])
        report = deduplicate({"a": a, "b": b})
        self.assertIn("NEAR_DUPLICATE_CANDIDATES", {f["code"] for f in report["findings"]})


def outcar_text(steps, loops_per_step, loop_s=100.0, ionic_s=None, first_loops=None, partial=0):
    lines = []
    for n in range(steps):
        count = first_loops if (n == 0 and first_loops) else loops_per_step
        lines += [f"      LOOP:  cpu time  {loop_s:.4f}: real time  {loop_s:.4f}"] * count
        t = ionic_s if ionic_s is not None else loop_s * count
        lines.append(f"     LOOP+:  cpu time{t:10.4f}: real time{t:10.4f}")
    lines += [f"      LOOP:  cpu time  {loop_s:.4f}: real time  {loop_s:.4f}"] * partial
    return "\n".join(lines) + "\n"


class RuntimeRegressionTests(unittest.TestCase):
    def measure(self, text):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "OUTCAR"
            p.write_text(text)
            return measure_outcar_timing(p)

    def test_five_digit_loop_plus_fields_are_counted(self):
        m = self.measure(outcar_text(2, 15, ionic_s=12345.6789))
        self.assertEqual(m["completed_ionic_steps"], 2)

    def test_first_scf_and_partial_step_are_separated(self):
        m = self.measure(outcar_text(3, 15, first_loops=70, partial=9))
        self.assertEqual(m["first_scf_steps"], 70)
        self.assertEqual(m["electronic_steps_per_later_ionic_step"], 15)
        self.assertEqual(m["partial_step_electronic_steps"], 9)

    def test_per_ionic_overhead_is_counted(self):
        m = self.measure(outcar_text(5, 15, loop_s=100, ionic_s=2500))
        r = estimate_walltime(seconds_per_electronic_step=m["seconds_per_electronic_step"], expected_ionic_steps=45,
                              electronic_steps_per_ionic=m["electronic_steps_per_later_ionic_step"], completed_ionic_steps=5,
                              per_ionic_overhead_seconds=m["per_ionic_overhead_seconds"], seconds_per_ionic_step=m["seconds_per_later_ionic_step"], margin=1.0)
        self.assertAlmostEqual(r["central_hours"], 40 * 2500 / 3600, places=1)

    def test_pilot_does_not_subtract_steps(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "OUTCAR"
            p.write_text(outcar_text(3, 15, first_loops=70))
            cmd = [sys.executable, str(ROOT / "scripts/review_runtime.py"), "walltime", "--pilot", str(p), "--expected-ionic-steps", "40"]
            out = subprocess.run(cmd, capture_output=True, text=True)
            self.assertIn('"completed_ionic_steps": 0', out.stdout, out.stderr)
            self.assertIn('"first_scf_steps_used": 70', out.stdout)
            cont = subprocess.run(cmd[:3] + ["--continuing", str(p), "--expected-ionic-steps", "40"], capture_output=True, text=True)
            self.assertIn('"completed_ionic_steps": 3', cont.stdout, cont.stderr)

    def test_site_limit_gives_chain_required_not_block(self):
        r = estimate_walltime(seconds_per_electronic_step=300, electronic_steps_per_ionic=20, first_scf_steps=80,
                              expected_ionic_steps=80, requested_hours=48, site_max_hours=48)
        self.assertEqual(r["status"], "chain_required")
        over = estimate_walltime(seconds_per_electronic_step=300, electronic_steps_per_ionic=20, first_scf_steps=80,
                                 expected_ionic_steps=10, requested_hours=72, site_max_hours=48)
        self.assertEqual(over["status"], "insufficient")

    def test_authorized_limit_is_respected(self):
        r = estimate_walltime(seconds_per_electronic_step=100, electronic_steps_per_ionic=10, first_scf_steps=50,
                              expected_ionic_steps=10, requested_hours=30, authorized_max_hours=24)
        self.assertIn("REQUEST_ABOVE_LIMIT", {f["code"] for f in r["findings"]})

    def test_converging_noise_is_not_oscillation(self):
        for history in ([0.05, 0.04, 0.045, 0.03, 0.035, 0.025], [0.6, 0.4, 0.45, 0.3, 0.32, 0.2]):
            with self.subTest(history=history):
                self.assertNotEqual(review_force_history(history, target=0.02)["status"], "pause_and_diagnose")

    def test_stall_just_above_target_is_reported(self):
        r = review_force_history([0.09, 0.08, 0.085, 0.08, 0.082, 0.081, 0.08, 0.081], target=0.02)
        self.assertIn("FORCE_STALLED", {f["code"] for f in r["findings"]})

    def test_slow_monotone_is_slow_not_stalled(self):
        r = review_force_history([0.10 * 0.97 ** n for n in range(8)], target=0.02)
        codes = {f["code"] for f in r["findings"]}
        self.assertNotIn("FORCE_STALLED", codes)
        self.assertIn("FORCE_SLOW", codes)

    def test_single_spike_is_warning(self):
        r = review_force_history([0.5, 0.3, 0.2, 0.15, 0.5], target=0.02)
        spike = [f for f in r["findings"] if f["code"] == "FORCE_SPIKE"][0]
        self.assertEqual(spike["severity"], "warning")

    def test_invalid_inputs_raise_and_cli_exit_3(self):
        with self.assertRaises(ValueError):
            review_force_history([float("nan")], target=0.02)
        with self.assertRaises(ValueError):
            review_force_history([0.1], target=0)
        out = subprocess.run([sys.executable, str(ROOT / "scripts/check_geometry.py"), "/nonexistent/POSCAR", "--no-substrate"], capture_output=True, text=True)
        self.assertEqual(out.returncode, 3)
        out = subprocess.run([sys.executable, str(ROOT / "scripts/review_runtime.py"), "walltime", "--pilot", "/nonexistent/OUTCAR", "--expected-ionic-steps", "5"], capture_output=True, text=True)
        self.assertEqual(out.returncode, 3)

    def test_usage_errors_exit_3_not_blocked(self):
        g, r = str(ROOT / "scripts/check_geometry.py"), str(ROOT / "scripts/review_runtime.py")
        with tempfile.TemporaryDirectory() as d:
            pos = Path(d) / "POSCAR"
            pos.write_text("c\n1.0\n10 0 0\n0 10 0\n0 0 30\nN\n1\nDirect\n0.5 0.5 0.5\n")
            one = Path(d) / "OUTCAR"
            one.write_text(outcar_text(1, 15))
            cases = [
                [g, str(pos), "--bogus"],
                [g, str(pos), "--identity", "--no-substrate"],
                [r],
                [r, "forces", "--target", "0.02"],
                [r, "walltime", "--expected-ionic-steps", "x"],
                [r, "walltime", "--pilot", str(one), "--expected-ionic-steps", "10"],
            ]
            for args in cases:
                with self.subTest(args=args[1:]):
                    out = subprocess.run([sys.executable, *args], capture_output=True, text=True)
                    self.assertEqual(out.returncode, 3, out.stdout + out.stderr)
            ok = subprocess.run([sys.executable, g, str(pos), "--no-substrate"], capture_output=True, text=True)
            self.assertEqual(ok.returncode, 0, ok.stdout)

    def test_one_sided_core_scaling_warns(self):
        r = estimate_walltime(seconds_per_electronic_step=100, electronic_steps_per_ionic=10, first_scf_steps=40,
                              expected_ionic_steps=5, target_physical_cores=52)
        self.assertIn("CORE_SCALING_INCOMPLETE", {f["code"] for f in r["findings"]})


if __name__ == "__main__":
    unittest.main()
