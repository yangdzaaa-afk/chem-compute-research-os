import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class PortableRebuildTests(unittest.TestCase):
    def test_internal_review_instructions_are_not_scientific_retrieval_evidence(self):
        import sqlite3

        database = ROOT / "index/vasp_knowledge.sqlite3"
        with sqlite3.connect(database) as connection:
            for name in ("workflow-quality-review", "execution-authorization"):
                with self.subTest(internal_reference=name):
                    indexed = connection.execute(
                        "SELECT count(*) FROM documents WHERE path LIKE ?", ("%" + name + "%",)
                    ).fetchone()[0]
                    skipped = connection.execute(
                        "SELECT count(*) FROM audit WHERE path=? AND action='skipped'", (name + ".md",)
                    ).fetchone()[0]
                    self.assertEqual(indexed, 0)
                    self.assertEqual(skipped, 1)

    def test_relocated_package_rebuilds_same_database_offline(self):
        with tempfile.TemporaryDirectory() as folder:
            relocated = Path(folder) / "relocated"
            relocated.mkdir()
            for name in ("src", "scripts", "assets", "references"):
                shutil.copytree(ROOT / name, relocated / name, ignore=shutil.ignore_patterns("__pycache__"))
            output = Path(folder) / "rebuilt.sqlite3"
            result = subprocess.run([sys.executable, "-B", str(relocated / "scripts/build_index.py"), "--output", str(output)], capture_output=True, text=True, timeout=60, cwd=folder)
            self.assertEqual(result.returncode, 0, result.stderr)
            expected = json.loads((ROOT / "index/vasp_knowledge.manifest.json").read_text())
            actual = json.loads(result.stdout)
            self.assertEqual(actual["indexed"], expected["indexed"])
            # SQLite headers and FTS5 page layouts can differ across library
            # versions even when all logical indexed content is identical.
            # Compare the stable canonical content digest emitted by the
            # builder; the packaged artifact's raw SHA-256 is checked by the
            # release validator separately.
            self.assertEqual(actual["database_content_sha256"], expected["database_content_sha256"])


if __name__ == "__main__":
    unittest.main()
