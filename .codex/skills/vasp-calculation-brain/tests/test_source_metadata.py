import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from scripts.audit_source_metadata import audit, classify_license


class SourceMetadataTests(unittest.TestCase):
    def test_classification_does_not_upgrade_unknown_terms(self):
        self.assertEqual(classify_license("official", "", "https://vasp.at/wiki/ENCUT"), "official_upstream_terms_unverified")
        self.assertEqual(classify_license("author_document", "", "https://example.org"), "author_terms_unverified")

    def test_report_counts_unknown_date(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); (root / "index").mkdir()
            with sqlite3.connect(root / "index/vasp_knowledge.sqlite3") as db:
                db.execute("CREATE TABLE sources (source_id TEXT, source_type TEXT, url TEXT, license TEXT, retrieved_at TEXT)")
                db.execute("INSERT INTO sources VALUES ('a','official','https://vasp.at/wiki/ENCUT','','unknown')")
                db.commit()
            result = audit(root)
        self.assertEqual(result["status"], "passed")
        self.assertEqual(result["retrieval_status_counts"]["unknown"], 1)


if __name__ == "__main__":
    unittest.main()
