"""Run one targeted, independently isolated mutation per regression test."""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MUTATIONS = [
    ("test_demo_merges_evidence_and_sets_triage_status", 'key = asset, issue', 'key = asset, issue + ":" + evidence'),
    ("test_follows_relative_pagination", 'if page["next"] is None:\n            return', 'if True:\n            return'),
    ("test_successful_empty_report", 'records.sort(key=', 'if not records: raise IntakeError("No rows")\n    records.sort(key='),
    ("test_timeout_is_not_an_empty_report", 'request, timeout=timeout', 'request, timeout=timeout+1'),
    ("test_second_page_failure_is_not_a_partial_report", 'raise IntakeError(f"Page {n}: {detail}") from exc', 'return'),
    ("test_required_field_is_checked", 'evidence = required(row, "evidence", where)', 'evidence = row.get("evidence", "unknown")'),
    ("test_unrecognized_severity_is_rejected", 'raise IntakeError(f"{where}: unsupported severity")', 'severity = "info"'),
    ("test_invalid_json_is_rejected", 'raise IntakeError("Invalid JSON response") from exc', 'return {"findings": [], "next": None}'),
    ("test_body_limit_is_enforced", 'if len(raw) > MAX_BYTES:', 'if False:'),
    ("test_loop_is_rejected_before_fetching_again", 'if url in seen:', 'if False:'),
    ("test_page_limit_fails_closed", 'range(1, max_pages + 1)', 'range(1, max_pages + 2)'),
    ("test_cross_origin_pagination_is_rejected_before_request", 'if origin(url) != scope:', 'if False:'),
    ("test_redirect_is_not_followed", 'build_opener(ProxyHandler({}), NoRedirect())', 'build_opener(ProxyHandler({}))'),
    ("test_non_loopback_plain_http_is_refused", 'raise IntakeError("Use HTTPS, or HTTP on loopback for local practice")', 'pass'),
]


def run(root, test=None):
    args = ["-m", "unittest", "discover", "-s", "tests", "-v"]
    if test:
        args.extend(["-p", "test_cli.py", "-k", test])
    return subprocess.run([sys.executable, *args], cwd=root,
                          capture_output=True, text=True, timeout=20)


def main():
    clean = run(ROOT)
    if clean.returncode:
        print(clean.stderr, file=sys.stderr)
        return 1
    original = (ROOT / "triage.py").read_text()
    failed = []
    for test, before, after in MUTATIONS:
        if original.count(before) != 1:
            raise RuntimeError(f"Nonunique mutation anchor for {test}")
        mutated = original.replace(before, after, 1)
        compile(mutated, "triage.py", "exec")
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            for folder in ("tests", "fixtures"):
                shutil.copytree(ROOT / folder, work / folder, ignore=shutil.ignore_patterns("__pycache__"))
            (work / "triage.py").write_text(mutated)
            result = run(work, test)
        killed = result.returncode == 1 and "Ran 1 test" in result.stderr and (
            "AssertionError" in result.stderr and "FAIL:" in result.stderr
        )
        print(f"{'Caught' if killed else 'NOT CAUGHT'}: {test}")
        if not killed:
            failed.append(test)
            print(result.stderr, file=sys.stderr)
    print(f"{len(MUTATIONS) - len(failed)}/{len(MUTATIONS)} deliberate mutations caught")
    return bool(failed)


if __name__ == "__main__":
    sys.exit(main())
