import unittest

from vasp_brain.integrated.phonopy_force_checks import check_forces


class IntegratedSourceTests(unittest.TestCase):
    def test_fused_force_count_check(self):
        self.assertTrue(check_forces([[0.0, 0.0, 0.0]], 1, "fixture", verbose=False))
        self.assertFalse(check_forces([], 1, "fixture", verbose=False))


if __name__ == "__main__":
    unittest.main()
