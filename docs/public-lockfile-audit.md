# Two pinned npm lockfile audits

Finding Triage v2's offline lockfile adapter was run on these exact public snapshots, not the current default branches:

- [actions/toolkit: `01538f2`](https://github.com/actions/toolkit/blob/01538f29fbbf970ef8b044790b8c4f5139406db2/package-lock.json)
- [npm/cli: `7acc377`](https://github.com/npm/cli/blob/7acc37758c66bd6c7fb04d80e21b61c2e886a71a/package-lock.json)

| Observation | actions/toolkit | npm/cli |
| --- | ---: | ---: |
| npm lockfile format | 3 | 3 |
| Total package-location entries | 1,174 | 1,185 |
| Remote artifact with declared integrity metadata | 1,173 | 282 |
| Source not recorded in this file | 0 | 584 |
| Bundled entries | 0 | 286 |
| Local links | 0 | 16 |
| Root or workspace entries | 1 | 17 |
| Findings matching these review rules | 0 | 0 |

Counts represent package locations in the file, not unique dependency names or packages used in production. Zero findings means no matching entries under the rules and inputs available. In particular, the second snapshot omits source metadata for 584 entries: the tool cannot make provenance claims for those entries. This can be legitimate; [npm documents configuration for omitting registry resolved URLs](https://docs.npmjs.com/cli/using-npm/config/#omit-lockfile-registry-resolved). The audit doesn't infer why these entries lack a source and doesn't verify downloaded bytes or check known vulnerabilities.

The design decision: show the gap prominently as a coverage count without flooding the review queue with entries that don't describe an actionable failure.

## Reproduce

From the repository root, with Python and curl:

```sh
tmp=$(mktemp -d)
curl -fsS https://raw.githubusercontent.com/actions/toolkit/01538f29fbbf970ef8b044790b8c4f5139406db2/package-lock.json -o "$tmp/toolkit.json"
curl -fsS https://raw.githubusercontent.com/npm/cli/7acc37758c66bd6c7fb04d80e21b61c2e886a71a/package-lock.json -o "$tmp/npm.json"
python3 triage.py --npm-lock "$tmp/toolkit.json"
python3 triage.py --npm-lock "$tmp/npm.json"
rm -f "$tmp/toolkit.json" "$tmp/npm.json"
rmdir "$tmp"
```

Only the public lockfiles are downloaded. No packages need to be installed; no source or third-party artifact referenced in the lockfiles is fetched. For examples that deliberately trigger each rule, run `python3 -m unittest discover -s tests -p test_npm_lock.py -v`.

## Agent-sized comparison on the npm repository

Baseline: [npm v12.2.2 lockfile](https://github.com/npm/cli/blob/60e11343e61316d966c86805d803df5a0eb99230/package-lock.json). Candidate: [npm commit `7acc377` lockfile](https://github.com/npm/cli/blob/7acc37758c66bd6c7fb04d80e21b61c2e886a71a/package-lock.json).

With both snapshots saved locally, `python3 triage.py --npm-diff before.json after.json --max-changes 5` returned a complete comparison: **0 added, 17 removed, 3 changed** package locations. Five detail rows were emitted and 15 omitted by the budget. The first changed location, `node_modules/@npmcli/template-oss`, went from `5.1.1` to `5.3.0`, with source and integrity metadata changes. That is evidence to review, not a vulnerability or policy verdict. A package location can be removed even when the same package name still exists elsewhere in the tree.
