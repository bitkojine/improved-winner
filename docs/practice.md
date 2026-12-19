# Practice lab

## 1. Explain the pipeline (10 minutes)

Start with `python3 triage.py --demo`. Follow `DEMO-101` through the two input pages and into the report. Explain out loud why records with the same issue but on two different assets stay separate. Explain why collecting two evidence references is useful and why a severity change must not create another finding.

## 2. Run the transport tests (15 minutes)

Run `python3 -m unittest discover -s tests -v -k follows_relative_pagination`. Trace the relative link from the first HTTP response to the second request. Repeat with `-k second_page_failure` and `-k timeout`. Describe why a valid empty result and an incomplete collection must have different exit statuses.

## 3. Add a test first (20 minutes)

Add a regression requiring repeated evidence from different pages to be listed once even if two sources disagree about the owner. Assert the exact owners, evidence, and decision. Run it against the real CLI. Then change evidence aggregation to append every occurrence in a temporary copy. Check that the test fails on the duplicate evidence assertion, not because the program crashes. Undo the deliberate break.

## Discuss the design (15 minutes)

- The feed starts producing a stable package version in each record. When should the deduplication key include it? How would you migrate existing IDs without opening duplicates?
- A second input has a newer response that appears to lower severity. Why does this tool keep the highest severity? What source or evidence would justify lowering it?
- When would you retry a temporarily unavailable source? What metrics would distinguish a bad feed from a truly empty scan?
- Suppose a review result must be linked to a requirement and a tracking ticket. What ID would you pass between systems? Which system should own the final decision?
- A dependency has a routine update and a different dependency has an urgent fix. How should an exception to a waiting policy be approved and recorded? What evidence would you keep?
- In a real deployment, who can view the raw findings and approve a risk decision? What information belongs in operational logs, and what should stay out?

## Stretch

Write a separate adapter that maps a second synthetic JSON shape into the same input contract. Keep the report engine free of source-specific conditions. Compare test-first development with asking an AI assistant to draft the adapter: in both cases, use the same acceptance tests and review the diff before trusting it.
