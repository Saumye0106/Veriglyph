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
| Time to list impacted labels | 10x faster than manual | **25 ms per event** (mean over 400 events) | the manual baseline was not measured, see below |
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

## Messy-case test (added November 2026)

The 100% above is measured on defects this project's generator made to match its checks, so it cannot show a check that
is too strict or too narrow. `backend/tests/test_hard_checks_messy.py` is a separate check: 34 cases written from how
labels are really typed and extracted (storage as "2 °C – 8 °C" or "2 to 8", wording with non-breaking spaces or PDF
line breaks, a latex disclosure that is correct, full-width digits, leap days and "day 00" dates). Each case states what
a careful reviewer would conclude, whether the label is fine or which rule should fire.

On the first run **12 of 33 cases failed**, so the earlier 0% false-alarm figure was too good. Findings, now fixed:

- A label that correctly says "Contains natural rubber latex" was flagged as contradicting the master. Only wording that
  claims the device is latex-free is flagged now.
- Wording that differed only by trailing, doubled, non-breaking or line-break whitespace was flagged as stale text.
  Whitespace is ignored; a different word or capital letter still counts as a different approved text.
- Storage written with degree signs, en dashes, "to" or plus signs could not be read, so the check did not run.
- A GTIN typed with full-width digits passed the check-digit test.

The cases are hand-written, so they show the checks handle those forms, not that no others exist. Fahrenheit storage is
still reported as "check not run" rather than converted.

## Not modelled: market addition

PRD FR-2 lists adding a market as a change category. It is not built, on purpose: the impact list is a list of existing
labels, and a new market needs labels that do not exist yet, so it needs a schema change (an impact item without a label,
a "create label" step in the drafts, and a release gate that knows about them). Doing it by pointing at a template
label would make the engineer edit, and the release gate demand a review of, a label the change does not affect.
