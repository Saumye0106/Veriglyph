# Pipeline Clarity Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the steps after "Affected labels" understandable: say who acts, make one draft action produce corrected drafts, and say what a reviewer approves.

**Architecture:** `drafts.prepare` additionally applies the deterministic fixes `services/fixes.py` already proposes and re-checks, reporting how many drafts were corrected and how many need a person. The frontend reads that result and adds an owner to every pipeline step. No approval, signing, release or audit code changes.

**Tech Stack:** FastAPI, SQLAlchemy 2, pytest (backend); React, TypeScript, TanStack Query, vitest (frontend).

**Spec:** `docs/superpowers/specs/2026-12-12-pipeline-clarity-design.md`

## Global Constraints

- Human approval is mandatory; agents never call approval or release (AGENTS.md rule 1).
- Hard checks and fixes are plain code, no LLM (rule 2). Only fixes from `services/fixes.py` are applied.
- The audit trail is written only through `services/audit.py` (rule 5). Do not touch `decision`, signature or release code.
- Synthetic data only (rule 6). No invented regulations.
- UI words: plain language, "Software" or "Person" for who acted, sentence case, no jargon (docs/DESIGN_SYSTEM.md).
- Backend gate: `cd backend && ruff check . && pytest -q`. Frontend gate: `cd frontend && npm run typecheck && npm test && npm run build`.
- Conventional Commits. End every commit message with the attribution lines from the session reminder.

## Review Focus

- A label whose draft needs only a manual fix (a date): must count as `needs_person`, not be corrected, and not loop.
- Pressing "Prepare" twice, or after a partial run: no duplicate drafts, and `remaining` counts down to 0.
- A change of 5,000+ labels: batches of `limit` stay under the request time limit and report `remaining`.
- A signed-in role that cannot act (admin, QA, auditor): sees who must act, never a dead end or a button that returns 403.
- A label with a blocking finding that a fix does not clear: stays blocked and is counted `still_blocking`, never approved.

---

### Task 1: Drafts arrive corrected

**Files:**
- Modify: `backend/app/services/drafts.py`
- Modify: `backend/app/api/schemas.py:262` (`DraftSummary`)
- Test: `backend/tests/api/test_drafts_correct_api.py` (new)

**Interfaces:**
- Consumes: `fixes.propose(session, version_id) -> list[Fix]`, `fixes.edits_for(session, version_id, finding_ids) -> list[Edit]`, `versions.create_version(session, label_id, author_id, edits, from_version_id=..., change_event_id=...)`, `compliance.run(session, version_id, actor_id=..., approved=...)`, `review.blocking_findings(session, run) -> int`.
- Produces: `drafts.prepare(...)` returns `{"created", "with_blocking", "remaining", "version_ids", "corrected", "needs_person"}`. `version_ids` holds the latest version per label. `DraftSummary` gains `corrected: int` and `needs_person: int`.

- [ ] **Step 1: Write the failing tests** in `backend/tests/api/test_drafts_correct_api.py`, reusing the `flow` fixture and `check` helper from `tests/api/test_review_api.py`: `test_prepare_applies_proven_fixes_and_rechecks` (seed a storage defect as `test_fixes_api.py` does; after `POST /changes/{id}/drafts` assert `corrected == 1`, `with_blocking == 0`, the latest version has `version_no == 3`), `test_prepare_leaves_manual_findings_for_a_person` (an invalid expiry date; assert `needs_person == 1`, `corrected == 0`, `with_blocking == 1`), `test_prepare_twice_makes_no_duplicates` (second call returns `created == 0`).
- [ ] **Step 2: Run** `pytest backend/tests/api/test_drafts_correct_api.py -v`. Expected: FAIL on missing `corrected`.
- [ ] **Step 3: Implement** in `drafts.prepare`: after `compliance.run` on the copy, if `review.blocking_findings` is positive, build `edits = fixes.edits_for(session, version.id, [f.finding_id for f in fixes.propose(session, version.id) if f.action != "manual"])`. With edits: `create_version(..., edits, from_version_id=version.id, change_event_id=change_id)`, run the check again, count `corrected` when no blocking remains. Without edits and still blocking: count `needs_person`. Record the newest version id in `version_ids`. Add the two fields to `DraftSummary` (default 0).
- [ ] **Step 4: Run** the new tests and `pytest backend/tests/api -q`. Expected: all PASS (existing draft tests keep their `created` counts).
- [ ] **Step 5: Commit** `feat(drafts): prepare corrected drafts, report corrected and needs_person`.

### Task 2: One button, honest result message

**Files:**
- Modify: `frontend/src/pages/ChangeDetail.tsx:48-91`, `frontend/src/api/types.ts:23`
- Test: `frontend/src/__tests__/changedetail.test.tsx` (new)

**Interfaces:**
- Consumes: Task 1 response fields `corrected`, `needs_person`.
- Produces: `DraftSummary` TS type with `corrected: number; needs_person: number`.

- [ ] **Step 1: Write the failing test** `it("labels the button 'Prepare corrected drafts' for an engineer and shows 'N corrected, M need your edit'")` with the mocks pattern from `work.test.tsx`.
- [ ] **Step 2: Run** `npm test -- changedetail`. Expected: FAIL.
- [ ] **Step 3: Implement** the button text `Prepare ${plural(notDrafted, "corrected draft")}` and the toast `${corrected} corrected automatically, ${needs_person} need your edit.`, summed across batches in `prepare()`. Update the type.
- [ ] **Step 4: Run** the frontend gate. Expected: PASS.
- [ ] **Step 5: Commit** `feat(ui): one prepare button with a corrected/needs-edit result`.

### Task 3: Every step names its owner

**Files:**
- Modify: `frontend/src/components/PipelineRail.tsx`, `frontend/src/styles.css` (rail block)
- Test: `frontend/src/__tests__/components.test.tsx`

**Interfaces:**
- Produces: `pipelineSteps(change, p, role?)` returns steps with `owner: string` and `waiting?: string`. Owners: Received "Software", Affected labels "Software", Drafts "Labeling engineer", Checks "Software", Review "QA reviewer", Release "Regulatory". When the signed-in role is not the owner and the step is active, `waiting` reads `Waiting for a ${owner.toLowerCase()}`.

- [ ] **Step 1: Write the failing test** `it("shows the owner of each step and who it is waiting for")`: with `role="admin"` and an active Drafts step, expect text `Waiting for a labeling engineer`; with `role="labeling_engineer"` expect no waiting text.
- [ ] **Step 2: Run** it. Expected: FAIL.
- [ ] **Step 3: Implement** the owner line under each step's detail (small muted text) and pass `me?.role` from `ChangeDetail`. Keep the step numbering and `aria-current` as they are.
- [ ] **Step 4: Run** the frontend gate. Expected: PASS.
- [ ] **Step 5: Commit** `feat(ui): show who owns each pipeline step`.

### Task 4: Say what is being approved

**Files:**
- Modify: `frontend/src/pages/Review.tsx:129-184`, `frontend/src/pages/Landing.tsx` (step 3 and 5 copy), `frontend/src/components/AgentStrip.tsx:58`
- Test: `frontend/src/__tests__/landing.test.tsx`

- [ ] **Step 1: Write the failing test** asserting the landing step reads `Drafts prepared` with detail `A working copy of each label with the proven corrections applied.` and the Review page renders the line `You approve the label wording. The software only checks it.`
- [ ] **Step 2: Run** it. Expected: FAIL.
- [ ] **Step 3: Implement** the copy changes. In `AgentStrip` replace "Waiting for drafts." with `Waiting for a labeling engineer to prepare drafts.` Keep the diff panel as is.
- [ ] **Step 4: Run** the frontend gate. Expected: PASS.
- [ ] **Step 5: Commit** `docs(ui): plain copy for drafts and approval`.

### Task 5: Explain the count and remove duplicate demo events

**Files:**
- Modify: `frontend/src/pages/ChangeDetail.tsx` (header sub-line and big number), `scripts/data/generate_large.py` (event generation)
- Test: `frontend/src/__tests__/changedetail.test.tsx`, `backend/tests/test_large_dataset.py`

- [ ] **Step 1: Write failing tests:** the header shows `CHG-0003 · 30 labels` after analysis; `test_no_two_change_events_are_identical` over the generated `change_event.csv` (same type and same changed object ids).
- [ ] **Step 2: Run** both. Expected: FAIL (the second fails on CHG-0000 / CHG-0002).
- [ ] **Step 3: Implement** the header count and a one-line `Labels whose approved version links to the changed item.` under the big number. In the generator, find why two `required_symbols_revised` events share the same rule version and make the second target a different rule or skip it; keep `--seed 777` output otherwise stable.
- [ ] **Step 4: Run** both gates plus `make test`. Expected: PASS. If the dedupe changes ground-truth counts in `docs/EVALUATION.md`, rerun `scripts/eval/run_eval.py` and update the numbers.
- [ ] **Step 5: Commit** `feat: explain change counts, stop generating duplicate demo events`.

### Task 6: Demo role guide

**Files:**
- Modify: `frontend/src/pages/Login.tsx`
- Test: `frontend/src/__tests__/components.test.tsx`

- [ ] **Step 1: Write the failing test** that with `VITE_DEMO=1` the sign-in lists the four working roles with one line each (`Labeling engineer: prepares corrected drafts`, `QA reviewer: approves or rejects`, `Regulatory: releases the package`, `Auditor: checks the record`) and that choosing one fills the email.
- [ ] **Step 2: Run** it. Expected: FAIL.
- [ ] **Step 3: Implement** the role list in the existing demo block of `Login.tsx`; default selection is `labeling_engineer`.
- [ ] **Step 4: Run** the frontend gate. Expected: PASS.
- [ ] **Step 5: Commit** `feat(ui): demo sign-in explains each role`.

### Task 7: Docs, verification, ship

**Files:**
- Modify: `docs/ARCHITECTURE.md` (drafts section), `docs/DEPLOY.md` (nothing to change unless env changes)

- [ ] **Step 1:** Update `docs/ARCHITECTURE.md` "Work queues" to say a draft is prepared, corrected and re-checked in one call, with `corrected` and `needs_person` in the response.
- [ ] **Step 2: Run** `cd backend && ruff check . && pytest -q` and the frontend gate. Expected: green apart from the known `alembic/env.py` import-order finding.
- [ ] **Step 3:** Request a fresh review with `superpowers:requesting-code-review` over the whole branch.
- [ ] **Step 4:** Push `feat/pipeline-clarity`, open the PR, and after merge confirm Render redeploys (`list_deploys`) and Vercel builds from the fork, then re-run the demo as engineer, QA and regulatory on the live site.
