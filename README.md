# Finding Triage

A dependency-free Python command-line tool that turns messy findings into a review queue. It merges duplicates, keeps evidence and owner information, and distinguishes **nothing to review** from **not enough information**.

| Input | What you get |
| --- | --- |
| `--demo` | An offline walkthrough with invented data and no credentials. |
| `--url` | A queue built from a paginated JSON feed you already have permission to read. |
| `--npm-lock` | A read-only review of dependency source metadata in an npm lockfile. |

The tool leaves decisions to people. It doesn't scan systems, change repositories, or send messages.

## Run it

Requires Python 3.10 or later. No package install or credentials needed for the demo.

```sh
python3 triage.py --demo
python3 -m unittest discover -s tests -v
python3 tools/check_mutations.py
```

The offline demo reads two synthetic pages (six observations, four distinct findings). The output is sorted by severity, asset, then issue. A live read can use the same schema with `python3 triage.py --url 'https://your-feed.example/findings' --timeout 5 --max-pages 25`. Only point it at feeds you're authorized to read. The CLI has no authentication integration.

## Input and output

Each response is an object containing `findings` and `next`:

```json
{
  "findings": [
    {
      "asset": "sample-service",
      "issue": "DEMO-101",
      "severity": "medium",
      "owner": "example-team",
      "evidence": "snapshot-1/record-1"
    }
  ],
  "next": null
}
```

- `next` is a same-origin URL, relative link, or `null`. HTTPS is required except for HTTP on loopback. Redirects aren't followed, and repeated links and excessive pagination are rejected.
- Findings are grouped by normalized asset and issue. The highest severity wins, evidence is deduplicated, and all distinct owners are retained. The demo uses a fictitious issue ID; evidence is a reference string and is never fetched.
- `ready_for_review`, `needs_owner`, and `owner_conflict` are routing suggestions, not resolution or approval.
- A genuinely empty feed returns a complete report with zero findings. A malformed response, timeout, or later-page failure exits with status 2 and no JSON report. Repeating the same successful input produces the same output. There is no stored state.
- The demo uses two pages bundled locally. The end-to-end tests exercise actual HTTP pagination on loopback, without external services. The mutation runner temporarily breaks each covered behavior, checks that the relevant test fails, and never modifies the working files.
- Keep output private when using real data. The report can contain internal asset, owner, and evidence references. This is a standalone CLI, not an endpoint for accepting arbitrary URLs from other users.

## Audit a repository lockfile

Run `python3 triage.py --npm-lock /path/to/package-lock.json`. This reads npm v2/v3 metadata offline. It doesn't install dependencies, execute repository code, fetch sources, verify artifact bytes, or look up vulnerabilities.

- Review findings: a remote artifact URL uses plain HTTP, a remote artifact has no declared integrity field, or a Git source lacks a full commit reference.
- Coverage counts: workspaces, symlinks, bundled entries, and sources not recorded in the lockfile are classified separately. Missing source metadata is **unknown**, not clean or vulnerable, and isn't emitted as hundreds of per-package alerts.
- These are local review rules, not a security certification. A recorded integrity value is not proof that the artifact was checked.

### What it found in real repositories

| Pinned snapshot | Entries with a recorded remote source and integrity value | Entries with no source recorded | Review flags |
| --- | ---: | ---: | ---: |
| [GitHub Actions Toolkit](https://github.com/actions/toolkit/blob/01538f29fbbf970ef8b044790b8c4f5139406db2/package-lock.json) | 1,173 | 0 | 0 |
| [npm CLI](https://github.com/npm/cli/blob/7acc37758c66bd6c7fb04d80e21b61c2e886a71a/package-lock.json) | 282 | 584 | 0 |

**Zero flags didn't mean full coverage.** For npm, the source of 584 entries couldn't be determined from the lockfile. They show up as a coverage gap, not as 584 alerts. The tool also didn't check either snapshot against vulnerability advisories or download any packages to verify them.

See the [case study](docs/public-lockfile-audit.md) for all inventory categories and exact commands.

## Practice

See [the practice lab](docs/practice.md) for a walkthrough, debugging drills, and review questions.

MIT licensed. All bundled data is invented.
