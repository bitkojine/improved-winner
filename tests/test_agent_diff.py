import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def lock(entries, root_version="1"):
    return {"lockfileVersion": 3, "packages": {"": {"version": root_version}, **entries}}


def node(version, **extra):
    return {"version": version, **extra}


class AgentDiffTest(unittest.TestCase):
    def invoke(self, *args):
        return subprocess.run([sys.executable, str(ROOT / "triage.py"), *args],
                              capture_output=True, text=True, timeout=7)

    def diff(self, old, new, *args):
        with tempfile.TemporaryDirectory() as tmp:
            before, after = Path(tmp) / "before.json", Path(tmp) / "after.json"
            if old is not None:
                before.write_text(json.dumps(old))
            if new is not None:
                after.write_text(json.dumps(new))
            return self.invoke("--npm-diff", str(before), str(after), *args)

    def read(self, r, exit_code=0):
        self.assertEqual((r.returncode, r.stderr), (exit_code, ""))
        result = json.loads(r.stdout)
        self.assertEqual((result["schema_version"], result["command"]), (1, "npm-lock-diff"))
        return result

    def test_contract_describes_read_only_agent_command(self):
        r = self.invoke("--contract")
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        data = json.loads(r.stdout)
        self.assertEqual(data["schema_version"], 1)
        tool = data["tools"][0]
        self.assertEqual(tool["name"], "npm-lock-diff")
        self.assertEqual(tool["effects"], {"filesystem_writes": False, "network": False,
                                           "installs_packages": False})
        self.assertEqual(tool["inputs"]["max-changes"]["default"], 25)
        self.assertEqual(tool["result"]["error"]["exit"], 2)

    def test_diff_classifies_entries_and_preserves_full_counts_under_cap(self):
        a = lock({"node_modules/z": node("1"), "node_modules/b": node("1"),
                  "node_modules/unchanged": node("1")})
        b = lock({"node_modules/b": node("2"), "node_modules/a": node("1"),
                  "node_modules/unchanged": node("1")})
        r = self.read(self.diff(a, b, "--max-changes", "2"))
        self.assertEqual(r["status"], "complete")
        self.assertEqual(r["summary"], {"added": 1, "removed": 1, "changed": 1,
                                        "before_entries": 3, "after_entries": 3,
                                        "before_lockfile_version": 3, "after_lockfile_version": 3})
        self.assertEqual(r["omitted_changes"], 1)
        self.assertEqual([(x["location"], x["kind"]) for x in r["changes"]],
                         [("node_modules/a", "added"), ("node_modules/b", "changed")])
        self.assertIsNone(r["changes"][0]["before"])
        self.assertEqual(r["changes"][1]["changed_fields"], ["version"])
        self.assertEqual(r["changes"][1]["after"]["version"], "2")
        self.assertEqual(self.read(self.diff(a, b, "--max-changes", "0"))["omitted_changes"], 3)

    def test_equal_dependencies_ignore_root_version_changes(self):
        rows = {"node_modules/a": node("1")}
        r = self.read(self.diff(lock(rows), lock(rows, root_version="2")))
        self.assertEqual((r["summary"]["changed"], r["omitted_changes"], r["changes"]), (0, 0, []))

    def test_source_and_integrity_changes_are_detected_but_not_echoed(self):
        values = ("https://example.invalid/a?marker=keep-private",
                  "https://example.invalid/b?marker=keep-private",
                  "synthetic-integrity-before", "synthetic-integrity-after")
        a = lock({"node_modules/a": node("1", resolved=values[0], integrity=values[2])})
        b = lock({"node_modules/a": node("1", resolved=values[1], integrity=values[3])})
        r = self.read(self.diff(a, b))
        self.assertEqual(r["changes"][0]["changed_fields"], ["source", "integrity"])
        self.assertEqual(r["changes"][0]["before"]["source_kind"], "https")
        self.assertTrue(r["changes"][0]["after"]["has_integrity"])
        self.assertTrue(all(v not in json.dumps(r) for v in values))

    def test_bad_second_input_has_versioned_error_and_no_partial_data(self):
        result = self.read(self.diff(lock({}), {"packages": {} }), 2)
        self.assertEqual(result, {"schema_version": 1, "command": "npm-lock-diff",
                                 "status": "error",
                                 "error": {"code": "INVALID_LOCKFILE", "input": "after"}})

    def test_unreadable_input_reports_side_without_local_path(self):
        result = self.read(self.diff(None, lock({})), 2)
        self.assertEqual(result["error"], {"code": "INPUT_UNREADABLE", "input": "before"})
        self.assertNotIn("changes", result)

    def test_invalid_budget_returns_machine_error(self):
        result = self.read(self.diff(lock({}), lock({}), "--max-changes", "1001"), 2)
        self.assertEqual(result["error"], {"code": "INVALID_LIMIT", "input": "max-changes"})


if __name__ == "__main__":
    unittest.main()
