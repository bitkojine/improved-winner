# Public lockfile runs

These were offline reads of pinned npm v3 lockfiles. No dependency was installed, fetched, or verified.

| Snapshot | Total entries | Remote source + integrity recorded | Source not recorded | Bundled / links / workspace | Review flags |
| --- | ---: | ---: | ---: | ---: | ---: |
| [GitHub Actions Toolkit](https://github.com/actions/toolkit/blob/01538f29fbbf970ef8b044790b8c4f5139406db2/package-lock.json) | 1,174 | 1,173 | 0 | 0 / 0 / 1 | 0 |
| [npm CLI](https://github.com/npm/cli/blob/7acc37758c66bd6c7fb04d80e21b61c2e886a71a/package-lock.json) | 1,185 | 282 | 584 | 286 / 16 / 17 | 0 |

Zero flags means no entries matched the three review rules. The 584 entries remain **unknown**. [npm can omit registry resolved URLs](https://docs.npmjs.com/cli/using-npm/config/#omit-lockfile-registry-resolved), but this run doesn't establish why those URLs were absent.

## Agent-sized comparison on the npm repository

Save the [npm v12.2.2 lockfile](https://github.com/npm/cli/blob/60e11343e61316d966c86805d803df5a0eb99230/package-lock.json) as `before.json` and the [pinned npm CLI lockfile above](https://github.com/npm/cli/blob/7acc37758c66bd6c7fb04d80e21b61c2e886a71a/package-lock.json) as `after.json`.

```sh
python3 triage.py --npm-lock after.json
python3 triage.py --npm-diff before.json after.json --max-changes 5
```

The comparison returned **0 added, 17 removed, 3 changed**, with five detail rows and 15 omitted. One changed location, `node_modules/@npmcli/template-oss`, went from `5.1.1` to `5.3.0` with source and integrity metadata changes. Counts are for locations in the tree. A removed location does not necessarily mean a package name vanished from the repository.
