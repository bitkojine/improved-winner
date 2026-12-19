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

## Use it from an agent

An agent can compare two authorized local npm lockfiles without sending them to a model:

```sh
python3 triage.py --contract
python3 triage.py --npm-diff before.json after.json --max-changes 10
```

The versioned JSON response gives total additions, removals, and changed package locations, with bounded detail and an omitted count. Changed fields distinguish version, source, integrity metadata, links, and bundling. Source URLs and integrity strings are compared but never echoed. A valid comparison exits 0 even if it finds changes; input errors return a structured error and exit 2. See [the agent usage guide](AGENTS.md) and [the public comparison](docs/public-lockfile-audit.md#agent-sized-comparison-on-the-npm-repository).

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

## Status: learning project, not a production security tool

Use it to practice building an adapter, handling partial failures, and making a review queue. Don't use it to declare a repository secure, replace a dependency scanner, or block releases.

| Area | What works | What's missing |
| --- | --- | --- |
| **Input** | Reads the bundled demo, a feed with this project's JSON contract, or one local npm v2/v3 lockfile. The feed reader follows same-origin pagination, refuses redirects, and fails without emitting a partial report. | No authentication, retries, rate-limit handling, or resume. No adapters for other scanners or package managers. The default 5-second timeout is per network operation, not a whole-run deadline. |
| **Triage** | Groups findings by asset and issue, keeps the highest reported severity, preserves distinct evidence references, and surfaces missing or conflicting owners. Given the same observations, it emits the same report. | No severity adjudication, ownership lookup, issue tracker sync, persistent queue, approvals, or history. Text normalization isn't a substitute for a real asset registry. |
| **Lockfile review** | Flags explicit plaintext artifact URLs, absent integrity metadata on HTTP(S) entries, and Git sources without a full commit reference. Separates workspaces, bundled packages, links, and entries with no source recorded. | It does not check vulnerabilities, signatures, package contents, installed versions, transitive reachability, or effective registry settings. It checks whether an integrity value is present, not whether it's valid or matches the artifact. Missing source URLs get a count, not a per-package follow-up list. |
| **Output and limits** | Emits JSON to standard output. Input errors exit 2 with no report; successful audits exit 0 even when there are findings. Inputs are capped at 1 MB per feed page and 8 MB per lockfile. The default maximum is 25 pages. | No web UI, policy threshold exit code, scheduler, telemetry, database, or notification delivery. Findings only exist in the report unless something else stores them. |

Verification so far: **29 end-to-end tests, 29 targeted mutations caught**, and two real lockfiles. The public runs exercised inventory and coverage, not live vulnerability discovery. The synthetic tests are what demonstrate the three lockfile rules actually flag the inputs they are meant to flag. That isn't a coverage percentage, and there is no production deployment or independent audit.

A useful next milestone would be to ingest a saved report from an established dependency scanner and preserve its advisory, version, and fix information in the review queue. Let that scanner do the detection.

## Practice

See [the practice lab](docs/practice.md) for a walkthrough, debugging drills, and review questions.

MIT licensed. All bundled data is invented.
