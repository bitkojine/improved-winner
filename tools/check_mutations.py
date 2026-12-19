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
LOCK_MUTATIONS = [
    ("test_inventory_separates_metadata_gaps_from_review_findings", 'counts["source_not_recorded"] += 1', 'counts["remote_without_integrity"] += 1'),
    ("test_remote_missing_integrity_is_an_evidence_linked_finding", 'if not integrity:', 'if False:'),
    ("test_plaintext_transport_is_reported_without_echoing_url", 'if scheme == "http":', 'if False:'),
    ("test_named_git_refs_are_flagged_but_commit_refs_are_not", 'url.fragment) is None:', 'url.fragment) is not None:'),
    ("test_lockfile_v1_is_rejected", 'not in (2, 3):', 'not in (1, 2, 3):'),
    ("test_lockfile_requires_root_metadata", 'if "" not in packages:', 'if False:'),
    ("test_lockfile_rejects_nontext_source_metadata", 'raise ValueError(f"{location}: invalid {field} field")', 'return None'),
]
MUTATIONS = (
    [("triage.py", *case) for case in MUTATIONS]
    + [("npm_lock.py", *case) for case in LOCK_MUTATIONS]
    + [("triage.py", "test_case_distinct_workspace_paths_are_not_merged",
        "normalize_asset=lambda asset: asset", "normalize_asset=str.lower")]
    + [("agent_diff.py", *case) for case in (
        ("test_contract_describes_read_only_agent_command", '"network": False', '"network": True'),
        ("test_diff_classifies_entries_and_preserves_full_counts_under_cap", 'if len(shown) < limit:', 'if True:'),
        ("test_equal_dependencies_ignore_root_version_changes", 'if not fields:\n                continue', 'if False:\n                continue'),
        ("test_source_and_integrity_changes_are_detected_but_not_echoed", '"version": public_version(entry["version"]),', '"version": public_version(entry["version"]), "raw_source": entry["source"],'),
        ("test_bad_second_input_has_versioned_error_and_no_partial_data", 'after_path, "after"', 'after_path, "before"'),
        ("test_unreadable_input_reports_side_without_local_path", '("INPUT_UNREADABLE", side)', '("INVALID_LOCKFILE", side)'),
        ("test_invalid_budget_returns_machine_error", 'if not 0 <= limit <= MAX_LIMIT:', 'if False:'),
    )]
)


def run(root, test=None):
    args = ["-m", "unittest", "discover", "-s", "tests", "-v"]
    if test:
        args.extend(["-k", test])
    return subprocess.run([sys.executable, *args], cwd=root,
                          capture_output=True, text=True, timeout=20)


def main():
    clean = run(ROOT)
    if clean.returncode:
        print(clean.stderr, file=sys.stderr)
        return 1
    failed = []
    for filename, test, before, after in MUTATIONS:
        original = (ROOT / filename).read_text()
        if original.count(before) != 1:
            raise RuntimeError(f"Nonunique mutation anchor for {test}")
        mutated = original.replace(before, after, 1)
        compile(mutated, filename, "exec")
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            for folder in ("tests", "fixtures"):
                shutil.copytree(ROOT / folder, work / folder, ignore=shutil.ignore_patterns("__pycache__"))
            for source in ("triage.py", "npm_lock.py", "agent_diff.py"):
                shutil.copyfile(ROOT / source, work / source)
            (work / filename).write_text(mutated)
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
