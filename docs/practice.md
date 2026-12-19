# Practice lab

Run this from the repository root:

```sh
python3 triage.py --demo
python3 -m unittest discover -s tests -v -k second_page_failure
```

1. **Follow one finding.** Find `DEMO-101` in both input pages and in the output. Explain why the two observations on the same asset merge, but the same issue on a different asset stays separate.
2. **Explain a failure.** Page two is unavailable after page one succeeds. Why is that different from a complete feed with zero findings? What should the caller retry or report?
3. **Prove a regression test.** Add a test requiring repeated evidence to appear once when two sources disagree about the owner. Change the merge in a temporary copy. Check that the test fails on the duplicate evidence, then undo the change.

If you have more time, compare [two real npm lockfiles](public-lockfile-audit.md), request five detail rows, and explain what can and cannot be inferred from the result.
