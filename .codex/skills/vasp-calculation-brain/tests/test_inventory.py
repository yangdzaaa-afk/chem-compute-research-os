import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.inventory_corpus import _tutorial_zip_snapshot, build_report

ROOT = Path(__file__).resolve().parents[1]


class CorpusInventoryTests(unittest.TestCase):
    def test_snapshot_matches_runtime_artifacts(self):
        report = build_report(ROOT)
        snapshot = json.loads((ROOT / "references/corpus-inventory.json").read_text(encoding="utf-8"))
        self.assertEqual(report["runtime_index"], snapshot["runtime_index"])
        self.assertEqual(report["runtime_corpus_snapshot"], snapshot["runtime_corpus_snapshot"])

    def test_document_count_is_not_case_count(self):
        report = build_report(ROOT)
        self.assertGreater(report["runtime_index"]["documents"], report["runtime_corpus_snapshot"]["curated_cases"])
        snapshot = json.loads((ROOT / "references/corpus-inventory.json").read_text(encoding="utf-8"))
        self.assertEqual(report["runtime_index"]["documents"], snapshot["runtime_index"]["documents"])
        self.assertEqual(report["runtime_corpus_snapshot"]["curated_cases"], snapshot["runtime_corpus_snapshot"]["curated_cases"])

    def test_tutorial_zip_counts_distinguish_new_downloads_from_local_inventory(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            existing = root / "existing.zip"
            new_download = root / "new.zip"
            existing.write_bytes(b"zip")
            new_download.write_bytes(b"zip")
            manifest = root / "manifest.json"
            manifest.write_text(json.dumps({
                "count_discovered": 3,
                "count_downloaded_this_run": 1,
                "records": [
                    {"file": str(existing), "zip_test": "passed", "status": "existing-sanitized"},
                    {"file": str(new_download), "zip_test": "passed", "status": "downloaded"},
                    {"file": str(root / "missing.zip"), "zip_test": "passed", "status": "existing-user-supplied"},
                ],
            }), encoding="utf-8")

            snapshot = _tutorial_zip_snapshot(manifest)

        self.assertEqual(snapshot["tutorial_zip_discovered"], 3)
        self.assertEqual(snapshot["tutorial_zip_locally_present_validated"], 2)
        self.assertEqual(snapshot["tutorial_zip_newly_downloaded_this_run"], 1)


if __name__ == "__main__":
    unittest.main()
