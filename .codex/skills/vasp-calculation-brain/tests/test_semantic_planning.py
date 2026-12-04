import json
import unittest
from pathlib import Path

from vasp_brain.conflicts import method_conflicts
from vasp_brain.graph import dependency_layers
from vasp_brain.intent import route_intent
from vasp_brain.model import CalculationPlan, StepSpec
from vasp_brain.planner import assess_plan_readiness, build_workflow_plan
from vasp_brain.semantics import analyze_task


class SemanticPlanningTests(unittest.TestCase):
    def test_common_bilingual_variants_reach_existing_workflows(self):
        expected = {
            "phonons": "phonon",
            "defects": "defect",
            "surfaces": "surface",
            "relaxations": "relax_static",
            "frequencies": "phonon",
            "单点计算": "static_energy",
            "展宽怎么选": "electronic_settings",
            "NVT": "aimd",
            "MSD": "aimd",
            "machine learned potential": "mlff",
            "SHE RHE": "solvation",
            "reaction coordinate": "advanced_md",
            "Bethe Salpeter": "response",
        }
        for task, workflow in expected.items():
            with self.subTest(task=task):
                route = route_intent(task)
                self.assertIn(workflow, {bundle["workflow"] for bundle in route.evidence_bundles})
                self.assertNotEqual(route.intent_id, "unknown")

    def test_release_number_does_not_resolve_version_sensitive_build_gate(self):
        task = "VASP 6.6.1 Known issues for GPU noncollinear response"
        plan = build_workflow_plan(task, vasp_version="6.6.1")
        nodes = {node["id"]: node for node in plan["nodes"]}
        self.assertEqual(nodes["decision:vasp_build_identity"]["status"], "unresolved")
        self.assertTrue(any("VASP exact version/build" in item for item in plan["blocking_unknowns"]))
        self.assertIn("site build identifier or binary SHA-256", nodes["decision:vasp_build_identity"]["resolution_request"])

        build = {
            "version": "6.6.1", "executable_flavor": "ncl", "backend": "gpu",
            "build_id": "site-build-42", "evidence_ids": ["run:OUTCAR:1"],
            "provenance": {"source": "module metadata", "site_build_id": "site-build-42"},
        }
        validated = build_workflow_plan(task, vasp_version="6.6.1", vasp_build_identity=build)
        validated_nodes = {node["id"]: node for node in validated["nodes"]}
        self.assertEqual(validated_nodes["decision:vasp_build_identity"]["status"], "bound")
        self.assertFalse(any("VASP exact version/build" in item for item in validated["blocking_unknowns"]))

    def test_known_and_unregistered_combinations_always_need_interface_review(self):
        registered = build_workflow_plan("NEB transition state free energy rate prefactor")
        gate = next(node for node in registered["nodes"] if node["id"] == "decision:workflow_composition_review")
        self.assertEqual(gate["status"], "unresolved")
        self.assertEqual(registered["composition_review"]["status"], "regression_case_only")
        self.assertTrue(any("not scientific completeness proof" in item for item in registered["blocking_unknowns"]))
        self.assertEqual(assess_plan_readiness(registered)["states"]["decision:workflow_composition_review"], "needs_method_choice")

        unregistered = build_workflow_plan("SOC phonon and charged defect correction with GW")
        self.assertEqual(unregistered["composition_review"]["status"], "unregistered_requires_model_review")
        self.assertTrue(any("no registered regression case" in item for item in unregistered["blocking_unknowns"]))
        self.assertEqual(assess_plan_readiness(unregistered)["states"]["decision:workflow_composition_review"], "needs_method_choice")

    def test_charged_defects_retain_defect_and_electrostatic_routes(self):
        route = route_intent("charged defects")
        workflows = {bundle["workflow"] for bundle in route.evidence_bundles}
        self.assertIn("defect", workflows)
        self.assertIn("charged_system", workflows)

    def test_explicit_exclusions_do_not_retrieve_excluded_workflows(self):
        for task, excluded, included in (
            ("不要计算声子\uff0c先检查 INCAR 与 POSCAR\uff1b随后规划自由能差", "phonon", "input_audit"),
            ("不做 NEB\uff0c只用 improved dimer 找鞍点", "neb", "dimer"),
            ("Do not calculate phonons; plan HSE DOS", "phonon", "bands"),
            ("Skip HSE; calculate PBE band structure", "hybrid", "bands"),
            ("Do not calculate phonons. Plan HSE DOS in VASP 6.5.0", "phonon", "bands"),
            ("不用计算声子\uff0c做 DOS", "phonon", "bands"),
            ("without SOC, calculate band structure", "magnetism", "bands"),
        ):
            with self.subTest(task=task):
                route = route_intent(task)
                workflows = {b["workflow"] for b in route.evidence_bundles}
                self.assertIn(excluded, route.task_semantics["excluded_targets"])
                self.assertNotIn(excluded, workflows)
                self.assertIn(included, workflows)

    def test_bse_without_new_gw_preserves_bse_and_excludes_only_gw_stage(self):
        task = "BSE-only optical spectrum with no new GW calculation"
        route = route_intent(task)
        self.assertIn("gw", route.task_semantics["excluded_targets"])
        self.assertNotIn("bse", route.task_semantics["excluded_targets"])
        workflows = {bundle["workflow"] for bundle in route.evidence_bundles}
        self.assertIn("response", workflows)
        plan = build_workflow_plan(route)
        nodes = {node["id"] for node in plan["nodes"]}
        self.assertIn("response:bse", nodes)
        self.assertNotIn("response:gw", nodes)
        self.assertTrue(any("bse_reference" in item for item in plan["blocking_unknowns"]))

    def test_symptoms_and_not_only_are_not_action_prohibitions(self):
        for task in ("电子不收敛\uff0c检查声子虚频", "SCF did not converge, inspect phonons", "不仅要声子\uff0c还要 DOS", "不要只做声子\uff0c还要 DOS", "not only phonons but also DOS"):
            with self.subTest(task=task):
                self.assertEqual(analyze_task(task)["excluded_targets"], [])

    def test_existing_phonons_can_be_analyzed_without_new_calculations(self):
        route = route_intent("不要重算声子\uff1b分析已有声子虚频")
        self.assertIn("phonon", {b["workflow"] for b in route.evidence_bundles})
        plan = build_workflow_plan(route)
        self.assertNotIn("prepare:validated_force_constants_and_modes", {n["id"] for n in plan["nodes"]})
        gate = next(n for n in plan["nodes"] if n["id"] == "artifact:validated_force_constants_and_modes")
        self.assertEqual(gate["acquisition_policy"], "excluded")
        self.assertEqual(gate["status"], "awaiting_evidence")

    def test_reuse_existing_phonons_in_free_energy_request_is_scoped(self):
        task = "我不想重算声子\uff0c只想用已有结果画自由能图"
        semantics = analyze_task(task)
        self.assertIn("phonon", semantics["existing_evidence_targets"])
        self.assertIn("phonon", {bundle["workflow"] for bundle in route_intent(task).evidence_bundles})
        plan = build_workflow_plan(task, choices={"free_energy_method": "harmonic"})
        ids = {node["id"] for node in plan["nodes"]}
        self.assertNotIn("prepare:validated_force_constants_and_modes", ids)
        gate = next(node for node in plan["nodes"] if node["id"] == "artifact:validated_force_constants_and_modes")
        self.assertEqual(gate["acquisition_policy"], "excluded")

    def test_object_scoped_exclusion_does_not_become_global_relaxation_ban(self):
        task = "Do not relax the substrate, but use the relaxed adsorbate for frequencies."
        semantics = analyze_task(task)
        self.assertEqual(semantics["excluded_targets"], [])
        self.assertTrue(any(item["code"] == "OBJECT_SCOPE_REQUIRES_BINDING" for item in semantics["ambiguities"]))
        self.assertTrue(any(item.get("object_roles") == ["substrate"] for item in semantics["object_scopes"]))
        route = route_intent(task)
        self.assertIn("phonon", {bundle["workflow"] for bundle in route.evidence_bundles})

    def test_comparison_and_stage_scope_are_preserved(self):
        comparison = analyze_task("Compare bands with and without SOC")
        self.assertEqual(comparison["excluded_targets"], [])
        self.assertTrue(comparison["alternatives"])
        self.assertTrue(analyze_task("NEB vs dimer")["alternatives"])
        scoped = analyze_task("Do not use SOC during relaxation; include SOC for bands")
        self.assertNotIn("magnetism", scoped["excluded_targets"])
        self.assertIn("STAGE_SCOPE_REQUIRES_BINDING", {a["code"] for a in scoped["ambiguities"]})

    def test_deferred_task_is_not_permanent_exclusion(self):
        for task in ("暂时不做声子\uff1b先规划 HSE DOS", "Skip phonons for now; calculate DOS"):
            with self.subTest(task=task):
                result = analyze_task(task)
                self.assertIn("phonon", result["deferred_targets"])
                self.assertNotIn("phonon", result["excluded_targets"])
                self.assertEqual(result["ambiguities"], [])

    def test_contradictory_scope_is_visible(self):
        result = route_intent("不要计算声子\uff1b计算声子色散")
        self.assertIn("CONTRADICTORY_REQUEST", result.unknowns)
        self.assertEqual(result.confidence, "low")

    def test_free_energy_has_method_choice_not_all_methods(self):
        unresolved = build_workflow_plan("规划自由能")
        ids = {n["id"] for n in unresolved["nodes"]}
        self.assertIn("decision:free_energy_method", ids)
        self.assertNotIn("prepare:validated_force_constants_and_modes", ids)
        ti = build_workflow_plan("规划自由能", choices={"free_energy_method": "ti"})
        ids = {n["id"] for n in ti["nodes"]}
        self.assertIn("prepare:reversible_lambda_sampling", ids)
        self.assertNotIn("prepare:validated_force_constants_and_modes", ids)

    def test_excluded_prerequisite_becomes_blocking_existing_evidence_gate(self):
        task = "不要计算声子\uff1b规划 harmonic free energy"
        plan = build_workflow_plan(task, choices={"free_energy_method": "harmonic"})
        gate = next(n for n in plan["nodes"] if n["id"] == "artifact:validated_force_constants_and_modes")
        self.assertEqual(gate["depends_on"], [])
        self.assertEqual(gate["status"], "awaiting_evidence")
        existing = {"validated_force_constants_and_modes": {"status": "validated_external", "provenance": {"structure_hash": "abc", "method": "recorded"}, "evidence_ids": ["external:modes"]}}
        validated = build_workflow_plan(task, choices={"free_energy_method": "harmonic"}, evidence=existing)
        self.assertFalse(any("new phonon" in b for b in validated["blocking_unknowns"]))

    def test_hybrid_dos_and_band_path_share_validated_regular_mesh(self):
        plan = build_workflow_plan("HSE band structure and DOS")
        nodes = {n["id"]: n for n in plan["nodes"]}
        for key in ("bands:path", "bands:dos"):
            self.assertIn("artifact:converged_hybrid_regular_mesh", nodes[key]["depends_on"])
        self.assertNotIn("bands:path", nodes["bands:dos"]["depends_on"])
        only_dos = build_workflow_plan("HSE DOS")
        self.assertNotIn("bands:path", {n["id"] for n in only_dos["nodes"]})

    def test_saddle_is_prerequisite_of_transition_thermochemistry(self):
        plan = build_workflow_plan("NEB transition state free energy rate prefactor", choices={"free_energy_method": "harmonic"})
        nodes = {n["id"]: n for n in plan["nodes"]}
        self.assertIn("result:neb", nodes["result:free_energy"]["depends_on"])

    def test_gw_bse_dependency_is_explicit_and_conditional(self):
        plan = build_workflow_plan("GW BSE spectrum", choices={"bse_reference": "gw"})
        nodes = {n["id"]: n for n in plan["nodes"]}
        self.assertEqual(nodes["artifact:validated_quasiparticles_and_screening"]["depends_on"], ["response:gw"])
        self.assertIn("artifact:validated_quasiparticles_and_screening", nodes["response:bse"]["depends_on"])
        bse_only = build_workflow_plan("BSE spectrum")
        self.assertNotIn("response:gw", {n["id"] for n in bse_only["nodes"]})
        self.assertTrue(any("bse_reference" in b for b in bse_only["blocking_unknowns"]))

    def test_independent_targets_are_not_chained(self):
        plan = build_workflow_plan("phonon LO-TO HSE DOS charged vacancy eFNV")
        nodes = {n["id"]: n for n in plan["nodes"]}
        self.assertNotIn("result:bands", nodes["result:defect_charge_correction"]["depends_on"])
        self.assertEqual(plan["graph_errors"], [])

    def test_user_ordering_and_alternative_branches(self):
        plan = build_workflow_plan("先做声子\uff0c然后做 DOS")
        nodes = {n["id"]: n for n in plan["nodes"]}
        self.assertIn("artifact:validated_force_constants_and_modes", nodes["result:bands"]["depends_on"])
        alternatives = build_workflow_plan("Compare NEB and dimer")
        self.assertTrue(alternatives["alternative_branches"])
        readiness = assess_plan_readiness(alternatives)
        self.assertEqual(readiness["states"]["decision:alternative_1"], "needs_method_choice")
        self.assertEqual(readiness["states"]["search:neb"], "waiting_dependencies")

    def test_forbidden_settings_are_not_interpreted_as_proposed_settings(self):
        task = "不要用 ICHARG=11\uff1b规划 HSE bands"
        semantics = analyze_task(task)
        self.assertIn("exclude_setting_value", {c["action"] for c in semantics["constraints"]})
        self.assertNotIn("HYBRID_FIXED_CHARGE", {c["id"] for c in method_conflicts(task, semantics)})

    def test_scope_ambiguity_has_a_binding_gate(self):
        plan = build_workflow_plan("Do not use SOC during relaxation; include SOC for bands")
        self.assertEqual(assess_plan_readiness(plan)["states"]["decision:task_scope"], "needs_method_choice")
        bound = build_workflow_plan("Do not use SOC during relaxation; include SOC for bands", choices={"scope_bindings": {"0": {"node_ids": ["workflow:relax_static:1"], "resolution": "SOC is disabled in the relaxation stage", "settings": {"LSORBIT": False}}}})
        self.assertEqual(bound["resolved_scope_indices"], [0])
        self.assertEqual(assess_plan_readiness(bound)["states"]["decision:task_scope"], "satisfied")
        bad = build_workflow_plan("Do not use SOC during relaxation; include SOC for bands", choices={"scope_bindings": {"0": {"node_ids": ["nonexistent"], "resolution": "arbitrary"}}})
        self.assertEqual(bad["resolved_scope_indices"], [])

    def test_inconsistent_user_order_is_reported_as_cycle(self):
        plan = build_workflow_plan("先规划自由能\uff0c然后做声子", choices={"free_energy_method": "harmonic"})
        self.assertTrue(any("cycle" in error for error in plan["graph_errors"]))

    def test_no_scf_stage_for_input_only_task(self):
        plan = build_workflow_plan("检查 POSCAR POTCAR 文件配对")
        self.assertNotIn("reference:scf", {n["id"] for n in plan["nodes"]})

    def test_saddle_check_respects_no_new_phonons(self):
        plan = build_workflow_plan("不计算声子\uff1b只用 improved dimer 找鞍点")
        self.assertNotIn("prepare:saddle_modes_and_connectivity:dimer", {n["id"] for n in plan["nodes"]})
        self.assertTrue(any("saddle_modes_and_connectivity" in item for item in plan["blocking_unknowns"]))

    def test_conflicts_have_real_references_and_resolution(self):
        cases = {
            "HSE bands ICHARG=11": "HYBRID_FIXED_CHARGE",
            "DOS on a line-mode path": "DOS_LINE_PATH",
            "charged 2D slab bulk eFNV": "BULK_EFNV_NONBULK",
            "ML_LFAST=.TRUE. Bayesian error": "FAST_MLFF_BAYESIAN",
            "improved dimer ISIF=3": "DIMER_CELL_RELAXATION",
            "stock VASP VTST NEB IOPT=3": "VTST_STOCK_BUILD",
            "QHA harmonic free energy imaginary modes": "HARMONIC_UNSTABLE_REFERENCE",
            "DFT-D3 LUSE_VDW=.TRUE.": "DISPERSION_COMBINATION",
        }
        root = Path(__file__).resolve().parents[1]
        for task, expected in cases.items():
            with self.subTest(task=task):
                conflicts = method_conflicts(task, analyze_task(task))
                conflict = next(c for c in conflicts if c["id"] == expected)
                self.assertTrue(conflict["resolution"])
                self.assertTrue(conflict["sources"])
                for reference in conflict["references"]:
                    self.assertTrue((root / reference).exists(), reference)
        self.assertEqual(method_conflicts("HSE bands ICHARG=2", analyze_task("HSE bands ICHARG=2")), [])
        comparison = "Compare DFT-D3 and nonlocal vdW"
        self.assertEqual(method_conflicts(comparison, analyze_task(comparison))[0]["status"], "alternative_branch_review")
        mixed = "Compare NEB and dimer; HSE bands ICHARG=11"
        self.assertEqual(method_conflicts(mixed, analyze_task(mixed))[0]["status"], "requires_resolution")
        self.assertEqual(method_conflicts(comparison, analyze_task(comparison), {"IVDW": 12, "LUSE_VDW": True})[0]["status"], "requires_resolution")

    def test_conflicts_block_configuration_not_explanation(self):
        plan = build_workflow_plan("Explain HSE bands with ICHARG=11")
        self.assertIn("HYBRID_FIXED_CHARGE", {c["id"] for c in plan["method_conflicts"]})
        self.assertTrue(any(n.get("blocked_by_conflicts") for n in plan["nodes"]))
        self.assertEqual(assess_plan_readiness(plan)["states"]["decision:method_conflicts"], "blocked_conflict")

    def test_readiness_rejects_unbacked_completion(self):
        plan = build_workflow_plan("HSE DOS")
        result = assess_plan_readiness(plan, {"bands:dos": {"status": "validated_external", "evidence_ids": ["x"], "provenance": {"hash": "abc"}}})
        self.assertTrue(any("unsatisfied prerequisites" in e for e in result["errors"]))
        self.assertEqual(result["states"]["bands:dos"], "waiting_dependencies")
        conflicting = build_workflow_plan("HSE DOS ICHARG=11", evidence={
            "input_model_provenance": {"status": "validated_external", "evidence_ids": ["old-model"], "provenance": {"hash": "abc"}},
        })
        states = assess_plan_readiness(conflicting)["states"]
        self.assertEqual(states["artifact:input_model_provenance"], "waiting_dependencies")
        self.assertEqual(states["reference:scf"], "waiting_dependencies")

    def test_graph_cycles_and_self_edges_rejected_in_contracts(self):
        plan = CalculationPlan(plan_id="p", objective="test", steps=[StepSpec(step_id="a", depends_on=["b"]), StepSpec(step_id="b", depends_on=["a"])])
        self.assertTrue(any("cycle" in error for error in plan.validate()))
        self.assertTrue(dependency_layers([{"id": "a", "depends_on": ["a"]}])[1])
        self.assertTrue(dependency_layers([{"id": "a", "depends_on": ["missing"]}])[1])

    def test_serializable_without_runtime_dependencies(self):
        plan = build_workflow_plan("HSE DOS and phonon")
        self.assertTrue(json.dumps(plan, ensure_ascii=False))


if __name__ == "__main__":
    unittest.main()
