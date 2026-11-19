# Evaluation against the PRD metrics

Run with `python3 scripts/eval/run_eval.py` against a database loaded with `data/synthetic/large` (see
`scripts/demo/run_demo.sh`). The script reads the answer keys in `data/eval`, which app code must never read, and writes
nothing to the database. Raw output: `data/eval/results.json`. Seed 777, 5,000 clean labels, 400 change events.

## Results

| Metric (PRD section 9) | Target | Measured | Notes |
|---|---|---|---|
| Defects caught, hard checks | 100% | **1,327 of 1,327 (100%)** | all nine seeded defect types, each 100% |
| False alarms | under 10% | **0 of 1,327 findings (0%)** | 5,000 clean labels sampled, zero findings on them |
| Impact list recall (Agent 1) | not set | **98.1%** against the full truth, **100%** against what the links can reach | precision 100% |
| Time to list impacted labels | 10x faster than manual | **25 ms per event** (median set up, 400 events) | the manual baseline was not measured, see below |
| Trace completeness | 95% | **98.0%** (164,297 of 167,702 elements have a source link) | source link only, not a full chain |
| Approval integrity | 0 releases without a named approver | 0 | enforced by database triggers, covered by tests |
| Check time | | 10 ms per label | |

## Read these numbers carefully

- **The defects were seeded by this project's own generator, to match the checks.** A 100% score on them shows the checks
  do what they were written to do. It does not show they would find defects in real labels. A real-data run (for example
  GUDID records with real label text) is still needed before claiming this.
- **0% false alarms is on clean synthetic labels** built to be consistent with the product master. Real labels are messier.
- **The 1.9% impact gap is the unlinked elements** (about 2% of elements have no source link by design). Agent 1 follows
  links, so a label whose only link to the changed data is missing is not found. This is the real weakness of a
  link-based engine; closing it needs link repair or a soft (text-matching) pass, which is not built.
- **No manual baseline was measured**, so "10x faster" is unproven. The system side is 25 ms per event; the spreadsheet
  baseline needs a person to time the same events.
- **Soft checks are not built**, so nothing here covers meaning-level defects such as a claim that wording changes.
