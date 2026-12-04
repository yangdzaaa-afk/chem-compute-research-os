import unittest

from vasp_brain.incar import parse_incar_text
from vasp_brain.structure import (
    parse_kpoints_text,
    parse_poscar_text,
    parse_pseudopotential_metadata,
)


class ParserTests(unittest.TestCase):
    def test_incar_comments_semicolons_and_arrays(self):
        parsed = parse_incar_text("ENCUT = 520 ! cutoff\nMAGMOM = 2*5.0 2*0.0; ISMEAR = 0\n")
        self.assertEqual(parsed.values["ENCUT"], 520)
        self.assertEqual(parsed.values["ISMEAR"], 0)
        self.assertEqual(parsed.values["MAGMOM"], [5.0, 5.0, 0.0, 0.0])
        self.assertTrue(parsed.supported)

    def test_unsupported_brace_syntax_is_explicit(self):
        parsed = parse_incar_text("LDAU = { U = 4.0 }\n")
        self.assertTrue(parsed.unsupported_syntax)
        self.assertFalse(parsed.supported)

    def test_poscar_and_kpoints(self):
        poscar = parse_poscar_text("Si\n1\n1 0 0\n0 1 0\n0 0 1\nSi\n1\nDirect\n0 0 0\n")
        kpoints = parse_kpoints_text("mesh\n0\nGamma\n4 4 4\n0 0 0\n")
        self.assertTrue(poscar.valid)
        self.assertEqual(poscar.atom_count, 1)
        self.assertTrue(kpoints.valid)
        self.assertEqual(kpoints.mesh, [4, 4, 4])

    def test_pseudopotential_metadata_only(self):
        metadata = parse_pseudopotential_metadata("TITEL  = PAW_PBE Si 05Jan2001\n   ENMAX = 245.0; ENMIN = 180.0\n")
        self.assertEqual(metadata.species, ["Si"])
        self.assertEqual(metadata.enmax, [245.0])


if __name__ == "__main__":
    unittest.main()
