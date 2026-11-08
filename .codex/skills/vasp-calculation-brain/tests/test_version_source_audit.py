import datetime as dt
import json
import ssl
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import urllib.error

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import audit_version_sources


class VersionSourceAuditTests(unittest.TestCase):
    def test_fresh_local_snapshot_passes_offline_and_expiry_is_visible(self):
        current = audit_version_sources.audit(ROOT, today=dt.date(2026, 10, 24))
        self.assertEqual(current["status"], "passed")
        self.assertFalse(current["runtime_network"])
        expired = audit_version_sources.audit(ROOT, today=dt.date(2026, 12, 1))
        self.assertEqual(expired["status"], "refresh_required")
        self.assertEqual(len(expired["stale_sources"]), 3)

    def test_online_revision_or_issue_drift_requires_refresh(self):
        def fake_snapshot(record, timeout=20.0):
            if record["source_id"] == "vasp-known-issues":
                return 38250, "<span id=\"KnownIssue115\"></span>"
            return record["revision_id"], ""

        with patch.object(audit_version_sources, "_wiki_snapshot", side_effect=fake_snapshot):
            result = audit_version_sources.audit(ROOT, today=dt.date(2026, 10, 24), check_online=True)
        self.assertEqual(result["status"], "refresh_required")
        self.assertIn("vasp-known-issues", result["stale_sources"])
        self.assertEqual(len(result["revision_mismatches"]), 2)

    def test_official_known_issue_template_ids_are_parsed(self):
        source = "{{KnownIssue\n| ID = 112\n}}\n{{KnownIssue\n| ID = 114\n}}"
        self.assertEqual(audit_version_sources._known_issue_ids(source), [112, 114])

    def test_curl_fallback_uses_system_trust_only_after_python_ca_failure(self):
        payload = {"query": {"pages": [{"revisions": [{"revid": 123, "slots": {"main": {"content": "page"}}}]}]}}
        cert_error = urllib.error.URLError(ssl.SSLCertVerificationError("missing local CA bundle"))
        with patch.object(audit_version_sources.urllib.request, "urlopen", side_effect=cert_error), \
             patch.object(audit_version_sources, "shutil") as mocked_shutil, \
             patch.object(audit_version_sources.subprocess, "run", return_value=SimpleNamespace(stdout=json.dumps(payload))) as mocked_run:
            mocked_shutil.which.return_value = "/usr/bin/curl"
            revision, content = audit_version_sources._wiki_snapshot({"page_title": "Known_issues"})
        self.assertEqual((revision, content), (123, "page"))
        self.assertEqual(mocked_run.call_args.args[0][0], "/usr/bin/curl")
        self.assertIn("--fail", mocked_run.call_args.args[0])
        self.assertNotIn("--insecure", mocked_run.call_args.args[0])

    def test_curl_fallback_does_not_hide_other_network_errors(self):
        network_error = urllib.error.URLError("connection reset")
        with patch.object(audit_version_sources.urllib.request, "urlopen", side_effect=network_error), \
             patch.object(audit_version_sources.subprocess, "run") as mocked_run:
            with self.assertRaises(urllib.error.URLError):
                audit_version_sources._wiki_snapshot({"page_title": "Known_issues"})
        mocked_run.assert_not_called()

    def test_evidence_hash_mismatch_fails_closed(self):
        state = ROOT / "references/version-source-state.json"
        with patch.object(audit_version_sources, "hashlib") as mocked_hashlib:
            mocked_hashlib.sha256.return_value.hexdigest.return_value = "bad"
            result = audit_version_sources.audit(ROOT, today=dt.date(2026, 10, 24))
        self.assertEqual(result["status"], "failed")
        self.assertTrue(any("evidence hash mismatch" in error for error in result["errors"]))


if __name__ == "__main__":
    unittest.main()
