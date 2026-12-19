# Finding Triage

A small, dependency-free Python CLI for turning paginated JSON findings into one review queue. It consumes findings you already have. It doesn't scan systems, exploit vulnerabilities, accept findings, or send messages.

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

## Practice

See [the practice lab](docs/practice.md) for a walkthrough, debugging drills, and review questions.

MIT licensed. All bundled data is invented.
