"""Generalized scenarios from real usage; no private calculation artifacts."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from vasp_brain.campaign import audit_campaign
from vasp_brain.checks import compare_input_metadata
from vasp_brain.intent import route_intent
from vasp_brain.observe import observe_outcar
from vasp_brain.planner import build_workflow_plan

ROOT = Path(__file__).resolve().parents[1]


def review(**extra):
    return {"status": "supported", "basis": "Synthetic linked review", "evidence_ids": ["fixture-review"], **extra}


def ledger():
    rows = []
    for sid, energy in (("A", -100), ("B", -101), ("C", -99)):
        rows.append({"id": sid, "target_label": "intact molecule", "normalization": "eV_per_selected_cell",
                     "electronic_eV": energy, "vib_eV": 0.2,
                     "identity_review": review(relation="matches_target"),
                     **{k: review() for k in ("pairing_review", "constraint_review", "numerical_review", "thermochemistry_review")},
                     "selected": {k: {"source": sid + "/" + k, "geometry_id": sid, "evidence_ids": [sid]} for k in ("relax", "static", "frequency")}})
    edges = [{"id": eid, "state_coefficients": {"A": -1, sid: 1}, "reference_coefficients": {"H": -1},
              "balance_review": review(), "other_corrections_review": review(), "other_eV": 0} for eid, sid in (("R1", "B"), ("R2", "C"))]
    return {"states": rows, "edges": edges, "references": {"H": {"mu_eV": -0.5, "convention": "same reservoir", "evidence_ids": ["H-ref"]}},
            "comparison_review": review(), "edge_comparisons": [{"left": "R1", "right": "R2"}]}


class RealSessionRegression(unittest.TestCase):
    def test_paired_structure_is_not_chemical_identity(self):
        data = ledger()
        data["states"][1]["identity_review"] = review(relation="mismatch")
        result = audit_campaign(data)
        self.assertEqual(result["status"], "requires_review")
        self.assertIn("chemical_identity", result["states"][1]["gaps"])
        self.assertEqual(result["scientific_acceptance"], "calling_model_review_required")
        self.assertIn("STATE_NOT_ACCEPTED_FOR_EDGE", {f["code"] for f in result["findings"]})
        self.assertNotIn("delta_g_eV", result["edges"][0])

    def test_ambiguous_identity_blocks_free_energy_edge(self):
        data = ledger()
        data["states"][1]["identity_review"] = {"status": "unknown", "basis": "Bond identity uncertain", "evidence_ids": ["geometry"]}
        result = audit_campaign(data)
        self.assertIn("STATE_NOT_ACCEPTED_FOR_EDGE", {f["code"] for f in result["findings"]})
        self.assertEqual(result["edges"][0]["status"], "requires_review")
        self.assertNotIn("delta_g_eV", result["edges"][0])

    def test_relabelled_coadsorbate_is_not_automatically_discarded(self):
        data = ledger()
        data["states"][1]["identity_review"] = review(relation="relabelled_branch", actual_label="fragment + surface H")
        self.assertEqual(audit_campaign(data)["status"], "evidence_linked_bookkeeping")

    def test_local_update_cannot_validate_old_state_or_missing_constraints(self):
        data = ledger()
        data["states"][2].pop("constraint_review")
        result = audit_campaign(data)
        self.assertEqual(result["states"][0]["status"], "evidence_linked")
        self.assertEqual(result["states"][2]["status"], "requires_review")
        self.assertEqual(result["status"], "requires_review")

    def test_components_reference_cancellation_and_arithmetic(self):
        data = ledger()
        result = audit_campaign(data)
        self.assertAlmostEqual(result["edges"][0]["delta_g_eV"], -0.5)
        self.assertTrue(result["edge_comparisons"][0]["shared_references_cancel"])
        data["edges"][0]["reported_delta_g_eV"] = 8
        self.assertIn("REPORTED_TOTAL_MISMATCH", {f["code"] for f in audit_campaign(data)["findings"]})
        data["references"]["H"]["mu_eV"] = float("nan")
        self.assertNotIn("delta_g_eV", audit_campaign(data)["edges"][0])

    def test_reviewed_reuse_before_new_or_pending_candidates(self):
        data = ledger()
        data["states"][0]["candidates"] = [{"id": "old-correct", "reuse_review": review()}, {"id": "repair", "status": "in_progress"}]
        result = audit_campaign(data)["states"][0]
        self.assertEqual(result["candidate_ids"], ["old-correct"])
        self.assertFalse(result["recompute_authorized"])
        data["states"][0]["candidates"][0]["reuse_review"] = {"status": "supported"}
        self.assertEqual(audit_campaign(data)["states"][0]["candidate_action"], "inspect_in_progress_before_duplicate")

    def test_declared_value_normalization_preserves_real_differences(self):
        result = compare_input_metadata({"LREAL": "A", "SIGMA": "1D-1", "LASPH": ".TRUE."}, {"LREAL": "Auto", "SIGMA": 0.1, "LASPH": True})
        self.assertEqual(result["differences"], [])
        self.assertIn("POTCAR", result["unknowns"])
        self.assertEqual(compare_input_metadata({"LREAL": "On"}, {"LREAL": "Auto"})["differences"][0]["field"], "LREAL")

    def test_frozen_reaction_forces_displaced_forces_and_truncated_tail(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "OUTCAR"
            table = "POSITION TOTAL-FORCE (eV/Angst)\n -----\n 0 0 0 0.22 0 0\n 1 0 0 0.046 0 0\n -----\n"
            context = {"geometry_binding": "verified_same_equilibrium_geometry", "evidence_ids": ["mask"], "active_cartesian": [[False]*3, [True]*3]}
            path.write_text("IBRION = 2\n" + table)
            result = observe_outcar(path, force_context=context)["ionic"]["last"]
            self.assertAlmostEqual(result["force_max"], 0.22)
            self.assertAlmostEqual(result["active_force_max"], 0.046)
            path.write_text("IBRION = 5\n" + table)
            result = observe_outcar(path, force_context=context)["ionic"]["last"]
            self.assertIsNone(result["active_force_max"])
            self.assertEqual(result["residual_force_status"], "not_equilibrium_residual")
            path.write_text(table)
            self.assertEqual(observe_outcar(path, force_context=context)["ionic"]["last"]["residual_force_status"], "unknown")
            path.write_text("IBRION = 2\n" + table.rsplit(" -----", 1)[0])
            self.assertFalse(observe_outcar(path, force_context=context)["ionic"]["last"]["table_complete"])

    def test_cli_version_context_matches_api_and_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "context.json"
            path.write_text(json.dumps({"vasp_version": "6.5.0"}))
            cmd = [sys.executable, str(ROOT / "scripts/plan_workflow.py"), "--task", "HSE band structure", "--context", str(path)]
            result = json.loads(subprocess.check_output(cmd, text=True))
            api = build_workflow_plan("HSE band structure", vasp_version="6.5.0")
            self.assertEqual(result["plan"]["blocking_unknowns"], api["blocking_unknowns"])
            self.assertNotIn("VASP exact version/build", result["plan"]["blocking_unknowns"])
            override = json.loads(subprocess.check_output(cmd + ["--vasp-version", "6.4.3"], text=True))
            self.assertEqual(override["version_context"], {
                "value": "6.4.3", "source": "cli", "build_identity_status": "blocking_unknown"
            })

            build = {
                "version": "6.5.0", "executable_flavor": "std", "backend": "cpu",
                "build_id": "site-build-1", "evidence_ids": ["cluster:module-list"],
                "provenance": {"source": "site module manifest", "site_build_id": "site-build-1"},
            }
            path.write_text(json.dumps({"vasp_build_identity": build}))
            declared = json.loads(subprocess.check_output(cmd, text=True))
            self.assertEqual(declared["version_context"]["build_identity_status"], "complete_declaration_unverified")
            self.assertIn("not independently authenticated", declared["plan"]["vasp_build_identity_check"]["verification_scope"])

    def test_bilingual_routes_and_reaction_ledger_gate(self):
        for task in ("结构身份 质子转移 最小重算", "proton transfer candidate reuse frozen substrate", "reaction free energy diagram"):
            route = route_intent(task)
            refs = {ref for bundle in route.evidence_bundles for ref in bundle["references"]}
            self.assertIn("references/reaction-state-audit.md", refs)
        plan = build_workflow_plan("reaction free energy diagram", choices={"free_energy_method": "reaction_cycle"})
        self.assertIn("artifact:selected_state_identity_constraints_and_reaction_ledger", {node["id"] for node in plan["nodes"]})
        harmonic = build_workflow_plan("谐振近似自由能图", choices={"free_energy_method": "harmonic"})
        self.assertIn("artifact:selected_state_identity_constraints_and_reaction_ledger", {node["id"] for node in harmonic["nodes"]})


if __name__ == "__main__":
    unittest.main()
