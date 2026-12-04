import unittest

from vasp_brain.intent import route_intent


class IntentRouterTests(unittest.TestCase):
    def test_bilingual_routes(self):
        cases = {
            "结构优化后静态能": "relax_static",
            "DFT+U 能带不收敛\uff0cVASP 6.5.0": "spin_u_soc",
            "表面吸附功函数": "surface_adsorption",
            "带电空位缺陷形成能": "defect",
            "NEB transition state barrier": "neb",
            "声子虚频": "phonon",
            "AIMD POTIM": "aimd",
            "GW BSE spectrum": "response",
            "电化学隐式溶剂": "solvation_electrochem",
            "VASPsol++ 恒电势隐式电解质": "solvation_electrochem",
            "6.6.0 GRACE tensorpotential 0.5.8 兼容性": "mlff",
            "Berry phase 极化": "polarization_field",
            "elastic constants": "elastic_thermo",
            "约束磁矩": "constrained_state",
            "OOM 内存不足": "convergence",
            "周期性边界 原子距离 MIC": "structure_geometry",
            "AMSET 迁移率 dense uniform k mesh": "transport",
            "Delta-SCF 激发态缺陷 occupation spin": "excited_state_defect",
            "DFT+U 占据矩阵控制 局域化态": "occupation_matrix_control",
            "QHA 热力学自由能和零点能": "thermochemistry_free_energy",
            "带电缺陷 eFNV 势对齐": "defect_charge_correction",
            "BSE optical absorption exciton": "bse_optics",
            "LSCDM CUTOFF_TYPE Wannier window": "wannier_crpa",
            "ELPH transport band range crash": "electron_phonon",
            "LNOAUGXC ISPIN=2 wrong potential": "convergence",
            "FERWE FERDO constrained occupation VASP 6.6": "constrained_state",
            "GW NCORE wrong result": "response",
            "KERNEL_TRUNCATION stress relaxation": "charged_system",
            "libMBD NEB ScaLAPACK": "neb",
            "Gamma ALGO=TIMEEV TDDFT": "response",
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                route = route_intent(text)
                self.assertEqual(route.intent_id, expected)
                self.assertTrue(route.query)

    def test_version_is_extracted_from_task(self):
        route = route_intent("SOC 非共线磁性 VASP 6.5.0")
        self.assertIn("6.5.0", route.query)
        self.assertTrue(route.version_sensitive)

    def test_specific_model_and_phonon_terms_survive_routing(self):
        grace = route_intent("6.6.0 GRACE tensorpotential 0.5.8 兼容性")
        self.assertIn("GRACE", grace.query)
        self.assertIn("tensorpotential", grace.query)
        phonon = route_intent("低对称超胞声子 Fourier interpolation q 点")
        self.assertIn("low-symmetry", phonon.query)
        self.assertIn("interpolation", phonon.query)
        geometry = route_intent("周期性边界原子距离 minimum image")
        self.assertEqual(geometry.intent_id, "structure_geometry")
        self.assertIn("MIC", geometry.query)

    def test_unknown_is_conservative(self):
        route = route_intent("帮我算这个材料")
        self.assertEqual(route.intent_id, "unknown")
        self.assertEqual(route.confidence, "low")

    def test_expanded_routes_preserve_specialized_terms(self):
        transport = route_intent("AMSET mobility dense k mesh")
        self.assertIn("uniform k-mesh", transport.query)
        excited = route_intent("Delta-SCF excited defect")
        self.assertIn("state identity", excited.query)
        occupation = route_intent("occupation matrix DFT+U")
        self.assertIn("metastable", occupation.query)
        free_energy = route_intent("QHA vibrational free energy entropy")
        self.assertIn("QHA", free_energy.query)
        defect = route_intent("charged defect eFNV potential alignment")
        self.assertIn("eFNV", defect.query)
        bse = route_intent("BSE optical absorption exciton")
        self.assertIn("frequency grid", bse.query)
        bse_gpu = route_intent("BSE GPU excitonic wavefunction crash")
        self.assertEqual(bse_gpu.intent_id, "bse_optics")
        self.assertIn("KnownIssue97", bse_gpu.query)

    def test_known_issue_tags_are_preserved(self):
        wannier = route_intent("LSCDM CUTOFF_TYPE Wannier window")
        self.assertIn("KnownIssue106", wannier.query)
        self.assertIn("KPOINTS_WAN", wannier.query)
        elph = route_intent("ELPH_SELFEN_GAPS restrictive band range crash")
        self.assertIn("ELPH_SELFEN_BAND_START", elph.query)
        self.assertIn("ELPH_SELFEN_BAND_STOP", elph.query)
        gpu = route_intent("LNOAUGXC ISPIN=2 uneven FFT grid OpenACC")
        self.assertIn("KnownIssue103", gpu.query)
        constrained = route_intent("FERWE FERDO constrained occupations ionic steps")
        self.assertIn("state order", constrained.query)
        gw = route_intent("GW NCORE NPAR band parallelization")
        self.assertIn("KnownIssue59", gw.query)
        kernel = route_intent("KERNEL_TRUNCATION stress cell relaxation")
        self.assertIn("KnownIssue40", kernel.query)


if __name__ == "__main__":
    unittest.main()
