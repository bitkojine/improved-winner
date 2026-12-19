"""Round-trip checks against the stdio process, with isolated fixture workspaces."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SERVER = Path(__file__).resolve().parents[1] / "mcp_server.py"
INIT = {"protocolVersion": "2025-11-25", "capabilities": {},
        "clientInfo": {"name": "integration-test", "version": "1"}}
INITIALIZED = {"jsonrpc": "2.0", "method": "notifications/initialized"}


def req(method, ident, params=None):
    value = {"jsonrpc": "2.0", "id": ident, "method": method}
    if params is not None:
        value["params"] = params
    return value


def call(ident, **patch):
    return req("tools/call", ident, {"name": "npm-lock-diff", "arguments": {
        "before": "in/before.json", "after": "in/after.json", **patch}})


def lock(*packages):
    return json.dumps({"lockfileVersion": 3, "packages": {"": {}, **{
        f"node_modules/{name}": {"version": version, "resolved": "https://nonpublic.invalid/key"}
        for name, version in packages
    }}})


class MCPServerTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        home = Path(temporary.name).resolve()
        self.root, self.outside = home / "workspace", home / "outside"
        (self.root / "in").mkdir(parents=True)
        self.outside.mkdir()
        (self.root / "in/before.json").write_text(lock(("a", "1.0.0"), ("c", "3.0.0")))
        (self.root / "in/after.json").write_text(lock(("a", "2.0.0"), ("b", "1.0.0")))
        (self.outside / "snapshot.json").write_text(lock(("outside", "1.0.0")))
        (self.root / "in/bad.json").write_text('{"lockfileVersion":3}')

    def run_server(self, messages, startup=None, args=None):
        data = messages if startup is False else [req("initialize", 1, startup or INIT), INITIALIZED, *messages]
        lines = [entry if isinstance(entry, str) else json.dumps(entry) for entry in data]
        return subprocess.run([sys.executable, str(SERVER), *(
            args if args is not None else ["--root", str(self.root)]
        )], text=True, input="\n".join(lines) + "\n", capture_output=True, timeout=5)

    def transcript(self, messages, **kwargs):
        process = self.run_server(messages, **kwargs)
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertEqual(process.stderr, "")
        rows = [json.loads(line) for line in process.stdout.splitlines()]
        self.assertEqual(len(rows), len({row["id"] for row in rows}))
        self.assertTrue(all(row["jsonrpc"] == "2.0" for row in rows))
        return {row["id"]: row for row in rows}

    def assert_tool_error(self, row, code, side=None):
        result = row["result"]
        self.assertIs(result["isError"], True)
        payload = result["structuredContent"]
        self.assertEqual(json.loads(result["content"][0]["text"]), payload)
        self.assertEqual(payload["status"], "error")
        self.assertEqual(payload["error"], {"code": code, **({"input": side} if side else {})})

    def test_explicit_absolute_root(self):
        for args in ([], ["--root", "."], ["--root", str(self.outside / "snapshot.json")]):
            with self.subTest(args=args):
                result = self.run_server([], startup=False, args=args)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")

    def test_handshake_listing_and_unknown_requests(self):
        rows = self.transcript([req("initialize", 1, INIT), req("tools/list", 2),
                                INITIALIZED, req("tools/list", 3), req("ping", "p"),
                                req("other", 4), req("tools/call", 5, {"name": "other"}),
                                req("tools/list", 6, {"cursor": "not-issued"})], startup=False)
        self.assertEqual(list(rows), [1, 2, 3, "p", 4, 5, 6])
        self.assertEqual(rows[1]["result"]["protocolVersion"], INIT["protocolVersion"])
        self.assertEqual(rows[1]["result"]["capabilities"], {"tools": {}})
        self.assertEqual(rows[2].get("error", {}).get("code"), -32000)
        tools = rows[3]["result"]["tools"]
        self.assertEqual([tool["name"] for tool in tools], ["npm-lock-diff"])
        self.assertIs(tools[0]["annotations"]["readOnlyHint"], True)
        self.assertFalse(tools[0]["inputSchema"]["additionalProperties"])
        self.assertEqual(rows["p"]["result"], {})
        self.assertEqual(rows[4]["error"]["code"], -32601)
        self.assertEqual(rows[5]["error"]["code"], -32602)
        self.assertEqual(rows[6]["error"]["code"], -32602)

    def test_version_negotiation_and_legacy_results(self):
        old = self.transcript([call(2)], startup={**INIT, "protocolVersion": "2024-11-05"})
        self.assertEqual(old[1]["result"]["protocolVersion"], "2024-11-05")
        self.assertNotIn("structuredContent", old[2]["result"])
        self.assertEqual(json.loads(old[2]["result"]["content"][0]["text"])["status"], "complete")
        future = self.transcript([], startup={**INIT, "protocolVersion": "2099-01-01"})
        self.assertEqual(future[1]["result"]["protocolVersion"], "2025-11-25")

    def test_real_diff_and_bounded_details(self):
        rows = self.transcript([call(2, max_changes=1), call(3, max_changes=0)])
        data = rows[2]["result"]
        self.assertIs(data["isError"], False)
        content = data["structuredContent"]
        self.assertEqual(json.loads(data["content"][0]["text"]), content)
        self.assertEqual(content["summary"], {"added": 1, "removed": 1, "changed": 1,
                                             "before_entries": 2, "after_entries": 2,
                                             "before_lockfile_version": 3, "after_lockfile_version": 3})
        self.assertEqual(content["omitted_changes"], 2)
        self.assertEqual(len(content["changes"]), 1)
        change = content["changes"][0]
        self.assertEqual((change["location"], change["kind"], change["changed_fields"]),
                         ("node_modules/a", "changed", ["version"]))
        self.assertEqual((change["before"]["version"], change["after"]["version"]), ("1.0.0", "2.0.0"))
        self.assertNotIn("nonpublic.invalid", json.dumps(data))
        zero = rows[3]["result"]["structuredContent"]
        self.assertEqual(zero["changes"], [])
        self.assertEqual(zero["omitted_changes"], 3)

    def test_escaping_paths_and_special_files_are_denied(self):
        (self.root / "link.json").symlink_to(self.outside / "snapshot.json")
        (self.root / "linked-directory").symlink_to(self.outside, target_is_directory=True)
        os.mkfifo(self.root / "pipe")
        candidates = [str(self.outside / "snapshot.json"), "../outside/snapshot.json",
                      "in/../../outside/snapshot.json", "link.json", "linked-directory/snapshot.json",
                      "in", "pipe", "in\\before.json", "in/./before.json"]
        for n, value in enumerate(candidates, 2):
            with self.subTest(value=value):
                row = self.transcript([call(n, before=value)])[n]
                self.assert_tool_error(row, "PATH_DENIED", "before")
                self.assertNotIn(str(self.outside), json.dumps(row))
        self.assert_tool_error(self.transcript([call(2, after="link.json")])[2], "PATH_DENIED", "after")

    def test_invalid_arguments_and_lockfile(self):
        messages = [call(2, max_changes=True), call(3, max_changes=101), call(4, before=5),
                    call(5, unexpected="value"), call(6, after="in/bad.json"), call(7, max_changes=-1)]
        rows = self.transcript(messages)
        for ident, code, side in [(2, "INVALID_ARGUMENTS", "max_changes"),
                                  (3, "INVALID_ARGUMENTS", "max_changes"), (4, "INVALID_ARGUMENTS", "before"),
                                  (5, "INVALID_ARGUMENTS", None), (6, "INVALID_LOCKFILE", "after"),
                                  (7, "INVALID_ARGUMENTS", "max_changes")]:
            self.assert_tool_error(rows[ident], code, side)

    def test_rate_limit_has_structured_error(self):
        rows = self.transcript([call(i, max_changes=0) for i in range(2, 63)])
        self.assertIs(rows[61]["result"]["isError"], False)
        self.assert_tool_error(rows[62], "RATE_LIMITED")

    def test_malformed_and_oversized_frames_do_not_poison_next_message(self):
        for bad in ("not JSON", 'NaN', "x" * 70_000):
            with self.subTest(bad=bad[:20]):
                rows = self.transcript([bad, req("ping", 2)])
                self.assertEqual(rows[None]["error"]["code"], -32700)
                self.assertEqual(rows[2]["result"], {})


if __name__ == "__main__":
    unittest.main()
