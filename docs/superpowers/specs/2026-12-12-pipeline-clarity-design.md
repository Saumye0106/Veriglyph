# Pipeline clarity after "Affected labels": design

## Why
A first-time user (signed in as the demo admin) could not tell what the **Drafts** step is, who does it, whether it is manual, or what they are approving. Reading the code showed three real causes:

1. A draft is an exact copy of the current label (`drafts.prepare` passes no edits). The change is only applied later, when a second button ("Fix what can be fixed automatically") or a manual edit runs. The landing page says "Corrected versions", which is not what happens.
2. Only a labeling engineer can start the step. Every other role sees "Waiting for drafts" with no owner and no action.
3. The hosted demo signs visitors in as admin, who cannot act on this step, and nothing says which role does what.

The affected-label count did not change: counts are stored once per change (CHG-0002 symbols: 543, CHG-0003 shelf life: 30). Two demo changes (CHG-0000, CHG-0002) are identical, which looks like an inconsistency.

## Goals
- Every step names who acts (software or a person, and which role) and what happens next.
- One engineer action produces drafts that already contain the proven corrections, and says how many still need a person.
- The review page says plainly what the reviewer is approving.
- The change header explains its count.
- A demo visitor can see which role does which step.

## Non-goals and anti-goals
- No change to approval, signing, release, or audit logic. Agents still never approve or release (AGENTS.md rule 1).
- No LLM in any check or fix (rule 2). Only fixes `services/fixes.py` already proves are applied.
- Drafts are not created automatically on analysis: an engineer presses the button so authorship is recorded and the author-differs-from-reviewer rule keeps working.
- Do not hide the uncorrected copy: the earlier draft stays in the version history, as the existing single-label fix already does.

## Approaches considered
| Approach | Trade-off |
|---|---|
| Copy only, explain it better (copy changes) | Cheapest, but the user still presses two buttons and the draft is not the answer to the change. |
| **Engineer presses one button; the draft is copied, checked, corrected with proven fixes, and re-checked (chosen)** | Reuses `drafts.prepare`, `fixes.edits_for` and `compliance.run`. One extra version per corrected label in the history. |
| Create drafts automatically when impact is computed | Removes a click but has no author, breaks the non-author review rule, and hides a decision from the audit trail. |

The user chose the second approach on 2026-12-12.
