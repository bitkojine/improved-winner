"""Check that each stdio MCP regression catches an intentional behavioral change."""
from pathlib import Path
import tempfile
import shutil
import sys

from check_mutations import run

ROOT = Path(__file__).resolve().parents[1]
MUTATIONS = (
    ("test_explicit_absolute_root", "if not os.path.isabs(args.root):", "if False:"),
    ("test_handshake_listing_and_unknown_requests", "if not self.ready:", "if False:"),
    ("test_version_negotiation_and_legacy_results",
     "self.version = version if version in SUPPORTED else CURRENT", "self.version = CURRENT"),
    ("test_real_diff_and_bounded_details", "return compare(before, after, limit)",
     "return compare(before, after, DEFAULT_LIMIT)"),
    ("test_escaping_paths_and_special_files_are_denied",
     "os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=current", "os.O_NONBLOCK, dir_fd=current"),
    ("test_invalid_arguments_and_lockfile", "type(limit) is not int", "not isinstance(limit, int)"),
    ("test_rate_limit_has_structured_error", "if len(self.calls) >= MAX_CALLS_PER_MINUTE:", "if False:"),
    ("test_malformed_and_oversized_frames_do_not_poison_next_message",
     'rpc_error(None, -32700, "Message too large")', 'rpc_error(None, -32600, "Message too large")'),
)


def main():
    clean = run(ROOT, "test_mcp_server")
    if clean.returncode or f"Ran {len(MUTATIONS)} tests" not in clean.stderr:
        print(clean.stderr, file=sys.stderr)
        return 1
    original = (ROOT / "mcp_server.py").read_text()
    killed = 0
    for test, before, after in MUTATIONS:
        if original.count(before) != 1:
            raise RuntimeError(f"Nonunique mutation anchor for {test}")
        mutant = original.replace(before, after, 1)
        compile(mutant, "mcp_server.py", "exec")
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            (work / "tests").mkdir()
            shutil.copyfile(ROOT / "tests/test_mcp_server.py", work / "tests/test_mcp_server.py")
            for name in ("npm_lock.py", "agent_diff.py"):
                shutil.copyfile(ROOT / name, work / name)
            (work / "mcp_server.py").write_text(mutant)
            result = run(work, test)
        caught = result.returncode == 1 and "Ran 1 test" in result.stderr and (
            "AssertionError" in result.stderr and "FAIL:" in result.stderr
        )
        killed += caught
        print(f"{'Caught' if caught else 'NOT CAUGHT'}: {test}")
        if not caught:
            print(result.stderr, file=sys.stderr)
    print(f"{killed}/{len(MUTATIONS)} deliberate MCP mutations caught")
    return int(killed != len(MUTATIONS))


if __name__ == "__main__":
    sys.exit(main())
