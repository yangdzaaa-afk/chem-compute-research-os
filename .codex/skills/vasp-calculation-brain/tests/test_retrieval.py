import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from vasp_brain.retrieve import DocumentRecord, KnowledgeIndex, default_index_path


class RetrievalTests(unittest.TestCase):
    def test_broader_sources_are_searchable_with_visible_tiers(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / "knowledge.sqlite3"
            with KnowledgeIndex(db) as index:
                index.add(DocumentRecord(
                    title="Parser restart branch",
                    body="The parser records a restart state and preserves the INCAR mutation branch.",
                    path="corpus/parser.py",
                    source_type="implementation_evidence",
                    status="reported",
                ))
                index.add(DocumentRecord(
                    title="Forum workaround",
                    body="A reported workaround for BRMIX oscillation was to compare the charge state.",
                    path="corpus/forum.md",
                    source_type="raw_context",
                    status="reported",
                ))
                index.commit()
            with KnowledgeIndex(db, readonly=True) as index:
                implementation = index.query("parser restart INCAR", limit=4)
                context = index.query("BRMIX workaround", limit=4)
            self.assertEqual(implementation[0]["knowledge_tier"], "implementation")
            self.assertEqual(context[0]["knowledge_tier"], "context")
            self.assertEqual(context[0]["status"], "reported")

    def test_mixed_query_interleaves_all_explicit_bundles_within_budget(self):
        from vasp_brain.intent import route_intent

        task = "relaxation static energy ENCUT KPOINTS DFT+U SOC surface defect charged slab NEB phonon AIMD MLFF GW BSE NMR XAS transport"
        route = route_intent(task)
        expected = {bundle["workflow"] for bundle in route.evidence_bundles}
        self.assertGreaterEqual(len(expected), 10)
        with KnowledgeIndex(default_index_path(), readonly=True) as index:
            rows = index.query_routes(route, limit=20, body_limit=300)
        covered = {workflow for row in rows for workflow in row.get("candidate_for_workflows", [])}
        self.assertTrue(expected.issubset(covered), (expected, covered))

    def test_routed_card_survives_generic_corpus_growth_with_filters_and_bounds(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / "knowledge.sqlite3"
            card_path = "references/evidence/rare-subspace.md"
            route = SimpleNamespace(intent_id="phonon", workflow="phonon", query="phonon",
                                    evidence_bundles=({"workflow": "phonon", "query": "phonon", "references": (card_path,)},))
            with KnowledgeIndex(db) as index:
                # The required card deliberately has no generic phonon token.
                index.add(DocumentRecord(title="Restricted subspace", body="Local Cartesian coordinates " * 1000,
                                         path=card_path, source_id="required", source_type="method_paper",
                                         workflow="phonon free_energy", versions="6.6.1", status="conditional"))
                for n in range(30):
                    index.add(DocumentRecord(title="phonon", body="phonon", path=f"page-{n}.md", source_type="official"))
                index.commit()
                rows = index.query_routes(route, limit=4, body_limit=300)
                self.assertEqual(rows[0]["source_id"], "required")
                self.assertEqual(rows[0]["retrieval_basis"], "routed_reference")
                self.assertLessEqual(len(rows), 4)
                self.assertTrue(all(len(row["body"]) <= 300 for row in rows))
                for filters, expected in (({"source_type": "official"}, False),
                                          ({"status": "confirmed"}, False),
                                          ({"version": "6.6.0"}, False),
                                          ({"workflow": "bands"}, False),
                                          ({"workflow": "free_energy", "version": "6.6.1"}, True)):
                    with self.subTest(filters=filters):
                        found = {row["source_id"] for row in index.query_routes(route, limit=4, **filters)}
                        self.assertEqual("required" in found, expected)

    def test_exact_and_filtered_query(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / "knowledge.sqlite3"
            with KnowledgeIndex(db) as index:
                index.add(DocumentRecord(title="LMAXMIX", body="DFT+U d elements need charge density provenance", path="lmaxmix.html", url="https://vasp.at/wiki/LMAXMIX", source_type="official", tags="LMAXMIX LDAU", workflow="bands", versions="6.5.0", status="confirmed"))
                index.add(DocumentRecord(title="forum case", body="reported workaround", path="case.md", source_type="community_case", workflow="magnetism", status="reported"))
                index.commit()
            with KnowledgeIndex(db, readonly=True) as index:
                rows = index.query("LMAXMIX DFT+U", exact=False, source_type="official")
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["title"], "LMAXMIX")


if __name__ == "__main__":
    unittest.main()
