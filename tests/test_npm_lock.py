import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def lock(entries, version=3):
    return {"lockfileVersion": version, "packages": {"": {"name": "synthetic"}, **entries}}


class LockfileTest(unittest.TestCase):
    def run_lock(self, value):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "package-lock.json"
            path.write_text(value if isinstance(value, str) else json.dumps(value))
            return subprocess.run([sys.executable, str(ROOT / "triage.py"), "--npm-lock", str(path)],
                                  cwd=ROOT, capture_output=True, text=True, timeout=7)

    def good(self, value):
        r = self.run_lock(value)
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        return json.loads(r.stdout)

    def bad(self, value, message):
        r = self.run_lock(value)
        self.assertEqual((r.returncode, r.stdout), (2, ""))
        self.assertIn(message, r.stderr)

    def test_inventory_separates_metadata_gaps_from_review_findings(self):
        r = self.good(lock({"node_modules/plain": {"version": "1.0.0"},
                            "node_modules/linked": {"link": True, "resolved": "packages/linked"},
                            "node_modules/bundled": {"inBundle": True},
                            "packages/linked": {"name": "linked"},
                            "node_modules/local": {"resolved": "file:../local"},
                            "node_modules/healthy": {"resolved": "https://example.invalid/a.tgz",
                                                     "integrity": "sha512-example"}}, version=2))
        self.assertEqual(r["findings"], [])
        self.assertEqual(r["inventory"], {"entries": 7, "lockfile_version": 2, "counts": {
            "bundled": 1, "linked": 1, "local_or_relative": 1,
            "project_or_workspace": 2, "remote_with_integrity": 1, "source_not_recorded": 1,
        }})

    def test_remote_missing_integrity_is_an_evidence_linked_finding(self):
        r = self.good(lock({"node_modules/@scope/thing": {"resolved": "https://example.invalid/a.tgz"}}))
        self.assertEqual(r["findings"], [{
            "asset": "node_modules/@scope/thing", "severity": "low", "owners": [],
            "issue": "ARTIFACT_INTEGRITY_NOT_RECORDED", "decision": "needs_owner",
            "evidence": ["package-lock.json#/packages/node_modules~1@scope~1thing"],
        }])
        self.assertEqual(r["inventory"]["counts"]["remote_without_integrity"], 1)

    def test_plaintext_transport_is_reported_without_echoing_url(self):
        package = {"resolved": "http://example.invalid/a.tgz?placeholder=not-for-report",
                   "integrity": "sha512-example"}
        r = self.good(lock({"node_modules/plain": package}))
        self.assertEqual([(x["issue"], x["severity"]) for x in r["findings"]],
                         [("PLAINTEXT_ARTIFACT_SOURCE", "medium")])
        self.assertNotIn(package["resolved"], json.dumps(r))

    def test_named_git_refs_are_flagged_but_commit_refs_are_not(self):
        url = "git+https://example.invalid/o/r.git#"
        r = self.good(lock({"node_modules/main": {"resolved": url+"main"},
                            "node_modules/fixed": {"resolved": url+"a"*40}}))
        self.assertEqual([(x["asset"], x["issue"]) for x in r["findings"]],
                         [("node_modules/main", "GIT_REF_NOT_PINNED")])
        self.assertEqual(r["inventory"]["counts"]["git"], 2)

    def test_lockfile_v1_is_rejected(self):
        self.bad(lock({}, version=1), "version 2 or 3")

    def test_lockfile_requires_root_metadata(self):
        self.bad({"lockfileVersion": 3, "packages": {}}, "Missing the root")

    def test_lockfile_rejects_nontext_source_metadata(self):
        self.bad(lock({"node_modules/thing": {"resolved": 123}}), "invalid resolved field")

    def test_case_distinct_workspace_paths_are_not_merged(self):
        r = self.good(lock({
            "Packages/a/node_modules/mod": {"resolved": "https://example.invalid/mod"},
            "packages/a/node_modules/mod": {"resolved": "https://example.invalid/mod"},
        }))
        self.assertEqual([x["asset"] for x in r["findings"]],
                         ["Packages/a/node_modules/mod", "packages/a/node_modules/mod"])


if __name__ == "__main__":
    unittest.main()
