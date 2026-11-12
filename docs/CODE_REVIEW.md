# Code review, November 2026

Scope: every module under `backend/app` and `frontend/src`, read line by line. Migrations 0002 to 0004, `scripts/` and
the tests were checked with tools and spot reads only. Tools: ruff (broad rule set), vulture, `tsc --noUnusedLocals`,
and the full test suites (138 backend tests green before any change).

## Fixed

| # | Where | Problem | Fix |
|---|---|---|---|
| 1 | `api/deps.py`, all routers | The per-request transaction committed after the response was sent (FastAPI's default scope for `yield` dependencies; checked with a small server test). A client could get "201" for a write that then failed, or read before the commit landed. | `DB` dependency with `scope="function"`; a test walks every route and fails if one uses the old scope. |
| 2 | `services/review.decide` | No row lock: two signers on one item could both pass the "still pending" check. | `SELECT ... FOR UPDATE` on the item; the second signer gets a 409. |
| 3 | `api/errors.py` | Unique-key clashes and database guard triggers surfaced as 500. | Mapped to 409 with the trigger's own message. |
| 4 | `api/schemas.ReviewIn` | A review could hold at most 1,000 labels, but a change can reach more (EU alone has 7,938). | Limit raised to 5,000. |
| 5 | Frontend `ChangeDetail` | "Open review" only appeared for changes under 1,000 labels, because it needed every row in one page. | Draft ids are now read page by page when the button is pressed. |
| 6 | Frontend `useReview` | Read only the first 500 items of a review and ignored `next_cursor`. | Reads every page. |
| 7 | Inbox | The status filter ran over the pages already loaded, so "Analyzed" could show an empty list while matches existed. | `GET /changes?status=` filters on the server. |
| 8 | `review.item_detail`, findings list | Findings sorted by severity as text, which puts "info" before "major". | Sorted critical, major, minor, info; the "latest run" lookup got an id tie-break. |
| 9 | `release._problems` | The rule-base hash (two queries) was recomputed for every label. | Once per market. |
| 10 | `drafts.prepare` | All approved wording was reloaded for every draft. | Loaded once per batch. |
| 11 | `label_version` | Lookups by `content->>'created_for_change'` scanned the table. | Migration 0005 adds a partial index (additive only). |
| 12 | Duplicated code | Role tuples copied into six routers; the "latest decision" query written four times; unused `Inputs` class. | `READ/RUN/OPEN/DECIDE/RELEASE` in `deps.py`; `review.latest_decision`; class removed. |
| 13 | Frontend `Release` | A slow hash could overwrite a newer one after toggling the tamper check. | Stale results are ignored. |

Full backend suite: 138 tests before, 144 after, and about 40% faster (193 s to 115 s). Frontend: 15 tests.

## Found and left alone, with reasons

- **`audit.append` costs two queries per event** and could cache the chain head while the lock is held. This is audit
  logic, so it needs your decision (AGENTS.md).
- **Failed logins for unknown emails each add an audit entry** under the chain lock. With no rate limit in front of the
  API that is a way to grow the chain. A reverse-proxy rate limit is the usual answer.
- **`check_dates_valid` reports only the first bad date** (manufacture before expiry). Changing it changes the finding
  counts the evaluation scores against.
- **A barcode with no expiry date passes silently** (already on the open-items list).
- **Blocking findings have no fix path in the UI.** The "Apply fix" flow and relinking after text edits are not built, so a
  draft with a blocking finding stays stuck. On the demo data many drafts are in this state, by design of the seeded defects.
- **`versions.create_version` and `review.open_review` loop with a few queries per element or label.** Fine at hundreds
  of labels; a 5,000-label review will be slow. Worth a bulk rewrite once real volumes are known.
- **Object types are listed in three places** (`change_impact.OBJECT_TYPES`, `changes.TABLES`, the schema literal).
- Ruff reports `B008` on every `Depends(...)` default; that is FastAPI's normal style, not a defect.
