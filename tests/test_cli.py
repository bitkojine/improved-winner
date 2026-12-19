import json
import subprocess
import sys
import threading
import time
import unittest
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def finding(**updates):
    return {"asset": "sample", "issue": "demo-1", "severity": "medium",
            "owner": "team-a", "evidence": "obs-1"} | updates


def page(*rows, next_url=None):
    return {"findings": list(rows), "next": next_url}


@contextmanager
def server(routes):
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append(self.path)
            status, headers, body, delay = routes[self.path]
            time.sleep(delay)
            self.send_response(status)
            for name, value in headers.items():
                self.send_header(name, value)
            self.end_headers()
            try:
                self.wfile.write(body if isinstance(body, bytes) else json.dumps(body).encode())
            except (BrokenPipeError, ConnectionResetError):
                pass

        def log_message(self, *_):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as httpd:
        worker = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.02})
        worker.start()
        try:
            yield f"http://127.0.0.1:{httpd.server_port}", seen
        finally:
            httpd.shutdown()
            worker.join()


def ok(body):
    return 200, {}, body, 0


class CliTest(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, str(ROOT / "triage.py"), *args],
                              cwd=ROOT, capture_output=True, text=True, timeout=7)

    def good(self, result):
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        return json.loads(result.stdout)

    def bad(self, result, detail):
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(result.stdout, "", "Malformed or incomplete data must not produce a report")
        self.assertIn(detail, result.stderr)

    def test_demo_merges_evidence_and_sets_triage_status(self):
        first = self.run_cli("--demo")
        out = self.good(first)
        self.assertEqual(first.stdout, self.run_cli("--demo").stdout)
        self.assertEqual((out["status"], out["pages"], out["received"], out["unique"]),
                         ("complete", 2, 6, 4))
        rows = out["findings"]
        self.assertEqual([(r["asset"], r["issue"]) for r in rows],
                         [("atlas", "DEMO-101"), ("beacon", "DEMO-303"),
                          ("relay", "DEMO-101"), ("relay", "DEMO-202")])
        self.assertEqual(rows[0], {"asset": "atlas", "issue": "DEMO-101", "severity": "high",
                                  "owners": ["team-a"], "evidence": ["batch-1/record-1", "batch-2/record-1"],
                                  "decision": "ready_for_review"})
        self.assertEqual((rows[1]["owners"], rows[1]["decision"]), (["team-a", "team-b"], "owner_conflict"))
        self.assertEqual((rows[-1]["owners"], rows[-1]["decision"]), ([], "needs_owner"))

    def test_follows_relative_pagination(self):
        with server({"/a": ok(page(finding(), next_url="/b")), "/b": ok(page(finding(asset="next")))}) as (url, seen):
            out = self.good(self.run_cli("--url", url + "/a"))
        self.assertEqual((seen, out["pages"], out["unique"]), (["/a", "/b"], 2, 2))

    def test_successful_empty_report(self):
        with server({"/": ok(page())}) as (url, _):
            self.assertEqual(self.good(self.run_cli("--url", url)),
                             {"status": "complete", "pages": 1, "received": 0, "unique": 0, "findings": []})

    def test_timeout_is_not_an_empty_report(self):
        with server({"/": (200, {}, page(), 0.4)}) as (url, _):
            self.bad(self.run_cli("--url", url, "--timeout", "0.05"), "timed out")

    def test_second_page_failure_is_not_a_partial_report(self):
        with server({"/a": ok(page(finding(), next_url="/b")), "/b": (503, {}, b"", 0)}) as (url, _):
            self.bad(self.run_cli("--url", url + "/a"), "Page 2: HTTP 503")

    def test_required_field_is_checked(self):
        row = finding()
        del row["evidence"]
        with server({"/": ok(page(row))}) as (url, _):
            self.bad(self.run_cli("--url", url), "missing or invalid evidence")

    def test_unrecognized_severity_is_rejected(self):
        with server({"/": ok(page(finding(severity="improbable")))}) as (url, _):
            self.bad(self.run_cli("--url", url), "unsupported severity")

    def test_invalid_json_is_rejected(self):
        with server({"/": ok(b'{"findings":')}) as (url, _):
            self.bad(self.run_cli("--url", url), "Invalid JSON")

    def test_body_limit_is_enforced(self):
        with server({"/": ok(b" " * 1_000_001)}) as (url, _):
            self.bad(self.run_cli("--url", url), "size limit")

    def test_loop_is_rejected_before_fetching_again(self):
        with server({"/a": ok(page(next_url="/a"))}) as (url, seen):
            self.bad(self.run_cli("--url", url + "/a"), "pagination loop")
        self.assertEqual(seen, ["/a"])

    def test_page_limit_fails_closed(self):
        with server({"/a": ok(page(next_url="/b")), "/b": ok(page())}) as (url, seen):
            self.bad(self.run_cli("--url", url + "/a", "--max-pages", "1"), "Page limit reached")
        self.assertEqual(seen, ["/a"])

    def test_cross_origin_pagination_is_rejected_before_request(self):
        with server({"/": ok(page())}) as (other, external):
            with server({"/": ok(page(next_url=other + "/"))}) as (url, _):
                self.bad(self.run_cli("--url", url), "original origin")
        self.assertEqual(external, [])

    def test_redirect_is_not_followed(self):
        with server({"/a": (302, {"Location": "/b"}, b"", 0), "/b": ok(page())}) as (url, seen):
            self.bad(self.run_cli("--url", url + "/a"), "HTTP 302")
        self.assertEqual(seen, ["/a"])

    def test_non_loopback_plain_http_is_refused(self):
        self.bad(self.run_cli("--url", "http://example.invalid"), "Use HTTPS")


if __name__ == "__main__":
    unittest.main()
