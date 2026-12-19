# Finding Triage

[Product site](https://bitkojine.github.io/improved-winner/) · [Local MCP setup](docs/mcp.md) · [Agent skill](skills/finding-triage/SKILL.md)

Give an agent the dependency diff, not two lockfiles. Finding Triage is a read-only Python tool for npm lockfile comparisons and finding intake. The CLI and local MCP server run without dependencies or API keys.

## Quickstart

Python 3.10+.

```sh
python3 triage.py --demo
python3 triage.py --npm-diff before.json after.json --max-changes 10
```

| Command | Result |
| --- | --- |
| `--contract` | Machine-readable description of the lockfile-diff command. |
| `--npm-diff BEFORE AFTER` | Versioned JSON: added, removed, and changed package locations. Full counts even when detail is capped. |
| `--npm-lock FILE` | Offline npm v2/v3 provenance review: plain HTTP, missing recorded integrity, and unpinned Git refs. |
| `--url URL` | Normalize and deduplicate a paginated feed you already have permission to read. |

The diff compares versions, sources, integrity metadata, links, and bundling without printing source URLs or integrity values. An input error exits 2 and never looks like an empty successful comparison. The feed reader emits no partial report on timeout or a bad page. It supports the [example fixture format](fixtures/pages.json), no authentication or retries, and same-origin links only.

## Use it from an agent

Use [local MCP](docs/mcp.md) if the client supports it, or run the CLI directly. The [skill source](skills/finding-triage/SKILL.md) explains how to pick inputs and interpret results. Install it through your client's supported skill mechanism; cloning the repository does not install it or turn MCP on.

The [public npm comparison](docs/public-lockfile-audit.md) found 0 additions, 17 removals, and 3 changed package locations. With a five-row budget, the agent received the full totals and an omitted count of 15, without ingesting either lockfile.

## Limits

This is a review aid, not a vulnerability scanner or a release gate. It doesn't install packages, verify downloaded bytes, check advisories, determine what reaches production, or decide whether to merge. An integrity field being present is not the same as a verified artifact. Unrecorded sources count as unknown, not as findings or proof of safety. There is no hosted server, database, or dashboard. Real inputs and outputs may be sensitive; keep them local unless explicitly authorized to share.

## Verify

```sh
python3 -m unittest discover -s tests -v
python3 tools/check_mutations.py
python3 tools/check_mcp_mutations.py
```

The [practice lab](docs/practice.md) covers pagination, partial failures, and reporting. All bundled data is invented. [MIT license](LICENSE).
