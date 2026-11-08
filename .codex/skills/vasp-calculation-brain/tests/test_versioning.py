import unittest

from vasp_brain.versioning import validate_build_identity, version_notes


class VersioningTests(unittest.TestCase):
    def test_unknown_version_requires_gate(self):
        records = version_notes("unknown")
        self.assertTrue(any(item["record_id"] == "all-version-gate" for item in records))

    def test_65_soc_gate(self):
        records = version_notes("6.5.0", topic="soc")
        self.assertTrue(any(item["record_id"] == "vasp-6.5-noncollinear-input" for item in records))

    def test_prefix_scope(self):
        records = version_notes("6.4.2", topic="mlff")
        self.assertTrue(any(item["record_id"] == "vasp-6-mlff-tags" for item in records))

    def test_inclusive_range_and_all_scope(self):
        records = version_notes("6.6.0", topic="charged_system")
        ids = {item["record_id"] for item in records}
        self.assertIn("kernel-truncation-66-noisy-potential", ids)
        self.assertIn("charged-slab-legacy-background-limit", ids)

    def test_range_excludes_newer_fix(self):
        records = version_notes("6.6.1", topic="charged_system")
        self.assertNotIn("kernel-truncation-65x-numerical-bugs", {item["record_id"] for item in records})

    def test_known_issues_112_to_114_are_version_scoped_and_retrievable(self):
        expected = {
            "crpa": "known-issue-112-gamma-crpa",
            "gw": "known-issue-113-metal-low-scaling-gw-rpa",
            "gpu": "known-issue-114-noncollinear-linear-response-gpu-omp",
        }
        for topic, record_id in expected.items():
            with self.subTest(topic=topic):
                records = version_notes("6.6.1", topic=topic)
                self.assertIn(record_id, {item["record_id"] for item in records})

    def test_unknown_build_does_not_drop_unknown_version_gate(self):
        records = version_notes("unknown", topic="gpu")
        self.assertIn("all-version-gate", {item["record_id"] for item in records})

    def test_release_number_alone_is_not_an_exact_build_identity(self):
        result = validate_build_identity(None, declared_version="6.6.1")
        self.assertFalse(result["valid"])
        self.assertEqual(result["status"], "incomplete_declaration")
        self.assertIn("no structured VASP build identity", result["errors"][0])

    def test_build_identity_requires_traceable_flavor_backend_and_provenance(self):
        valid = {
            "version": "6.6.1",
            "executable_flavor": "std",
            "backend": "cpu",
            "build_id": "site-build-2026-10-01-a",
            "evidence_ids": ["run:OUTCAR:sha256:abc"],
            "provenance": {"source": "cluster module metadata and binary manifest", "site_build_id": "site-build-2026-10-01-a"},
        }
        complete = validate_build_identity(valid, declared_version="6.6.1")
        self.assertTrue(complete["valid"])
        self.assertEqual(complete["status"], "complete_declaration_unverified")
        mismatch = validate_build_identity(valid, declared_version="6.6.0")
        self.assertFalse(mismatch["valid"])
        self.assertTrue(any("does not match" in item for item in mismatch["errors"]))


if __name__ == "__main__":
    unittest.main()
