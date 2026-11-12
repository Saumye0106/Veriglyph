# Design System

The UI is for regulatory and quality people who read carefully and sign their names. It should feel calm, precise and trustworthy. Information density is fine. Ambiguity is not.

## 1. Principles

1. **Evidence beside every claim.** A finding never appears without its reason and citation.
2. **Review like a pull request.** Diffs, comments, clear approve and reject.
3. **Status is never color alone.** Pair color with an icon and a word.
4. **Human decisions look weighty.** Approval has its own step and wording. Agent output looks different from human decisions.
5. **Quiet by default.** Color is used for status, not decoration.

Brand note: the hackathon is Tata Elxsi's Teliport. We use a neutral blue-led palette in the same family and do not copy their logo into the product UI.

## 2. Design Tokens

Define once as CSS variables. Components use tokens only.

### Color

| Token | Light | Dark | Use |
|-------|-------|------|-----|
| `--bg` | #FFFFFF | #0F1720 | Page |
| `--bg-subtle` | #F5F7FA | #16212D | Panels |
| `--surface` | #FFFFFF | #1B2837 | Cards |
| `--border` | #D8DEE6 | #2C3B4D | Lines |
| `--text` | #14202E | #E8EDF3 | Body |
| `--text-muted` | #5A6878 | #9AA8B8 | Secondary |
| `--primary` | #1F6FB5 | #5AA6E6 | Actions, links |
| `--primary-contrast` | #FFFFFF | #0F1720 | Text on primary |
| `--focus` | #F2A100 | #FFC24D | Focus ring |

### Status colors

| Token | Light | Dark | Meaning | Icon |
|-------|-------|------|---------|------|
| `--ok` | #1E7B4A | #4CC38A | Pass, approved | check-circle |
| `--warn` | #A86500 | #F0B24A | Needs attention, minor | alert-triangle |
| `--danger` | #B3261E | #FF8A80 | Blocking finding, rejected | x-octagon |
| `--info` | #1F6FB5 | #5AA6E6 | Neutral information | info |
| `--agent` | #6B4FBB | #B39DFF | Produced by an agent | sparkles |
| `--human` | #0E6B6B | #4FD1D1 | Human decision | user-check |

Diff colors: added `#E6F4EA` / removed `#FCE8E6` on light, with matching dark equivalents. Always add `+` and `−` markers.

All text and icon pairs meet WCAG 2.1 AA contrast (4.5:1 for text, 3:1 for large text and UI).

### Type

| Token | Value |
|-------|-------|
| `--font-sans` | "Inter", system-ui, sans-serif |
| `--font-mono` | "JetBrains Mono", ui-monospace, monospace (UDI, ids, diffs) |
| Scale | 12, 14 (body), 16, 20, 24, 32 px |
| Weights | 400, 500, 600 |
| Line height | 1.5 body, 1.25 headings |

Rule ids and UDI strings are always monospace.

### Space, radius, elevation

- Spacing scale (px): 4, 8, 12, 16, 24, 32, 48. Base unit 4.
- Radius: 4 (inputs, chips), 8 (cards), 999 (pills).
- Elevation: border first, shadow only for popovers and dialogs.
- Layout grid: 12 columns, max content width 1280, 16 px side gutter on mobile.

### Motion
- 120 to 200 ms, ease-out. No motion on status changes beyond a fade.
- Respect `prefers-reduced-motion`.

## 3. Core Components

| Component | Notes |
|-----------|-------|
| Button | Primary, secondary, ghost, destructive. A loading state that disables clicks. |
| StatusBadge | Icon, word and color. Variants: `ok`, `warn`, `danger`, `info`, `pending`. |
| SeverityTag | `blocking`, `major`, `minor`, `info`. |
| OriginChip | `Agent` (sparkles, purple) or `Human` (user-check, teal). Shown on every finding and decision. |
| CitationLink | Shows `ISO 15223-1:2021 §5.2.3` with a popover for the passage text and version. |
| FindingCard | Title, element, expected versus found, citation, suggested fix, actions. |
| DiffView | Side by side and inline. Word-level highlights. Supports text, symbol images and UDI strings. |
| ImpactTable | Rows are labels. Columns: market, language, action, reason, origin. Filter and group by market or language. |
| ReviewPanel | Items list left, diff center, findings right. |
| SignatureDialog | Re-authentication, meaning selector ("Reviewed and approved"), name and time shown. |
| TraceTimeline | Vertical chain: product field → requirement → source → check → approver → change order. |
| AuditTable | Time, actor, action, object. Hash chain indicator per row. |
| ChainStatus | "Chain verified at <time>" or a broken-at row, in danger style. |
| EmptyState | Short sentence and a next action. |
| Toast | Success and error, with a request id on errors. |

## 4. Key Screens

1. **Change Inbox.** List of change events with status. Primary action: open. Shows count of impacted labels.
2. **Change Detail.** Summary of the event, then the ImpactTable. Buttons: run checks, open review.
3. **Label Detail.** Label preview (or structured view), elements, findings per element, version history.
4. **Review (PR style).** The main screen.
   - Header: change title, author, status, progress "7 of 12 approved".
   - Left: items with status.
   - Center: DiffView of old versus new.
   - Right: findings with reasons and citations, comment box.
   - Footer: Approve, Reject (comment required). Approve opens the SignatureDialog.
5. **Trace Explorer.** Search an element or label, then TraceTimeline.
6. **Audit.** Filterable AuditTable, ChainStatus, export.
7. **Rule Base.** Rules with versions, scope and citation. Add version form (admin and regulatory).
8. **Evaluation Dashboard.** Defects caught, false alarms, time, trace completeness. Used in the demo.

## 5. Interaction Patterns

- **Reasons first.** Hovering or opening any item shows the "why" in one sentence and the citation.
- **Blocking is explicit.** The release button is disabled with a list of what blocks it.
- **Agent suggestions are suggestions.** Suggested fixes are applied only by clicking "Apply fix", which creates a new draft version. The old text stays visible.
- **No silent changes.** Any status change shows a toast and appears in the audit view.
- **Confirmation for irreversible actions.** Release and reject use a dialog that states the consequence.
- **Keyboard.** `j/k` to move between items, `a` to open approve, `r` to reject, `?` for help. All actions reachable by Tab.

## 6. Content and Voice

- Plain, specific, short. "UDI check digit is wrong. Expected 4, found 7." not "Invalid UDI."
- Use the regulation's term, then explain once.
- State what the system did and what the person must do.
- Do not say "compliant" for the whole label. Say "No findings from N checks."
- Dates in ISO format with timezone on hover. Times in the user's zone.

## 7. Accessibility

- WCAG 2.1 AA.
- Visible focus ring using `--focus`, 2 px, offset 2 px.
- All icon-only buttons have an accessible name.
- Status uses icon, text and color.
- Dialogs trap focus and return it on close. Esc closes non-destructive dialogs.
- Diffs are readable by screen readers: added and removed text is announced with "added" and "removed".
- Symbol images always have text alternatives with the symbol name and ISO reference number.
- Minimum touch target 40 px. Layout works at 360 px width for the inbox and review summary. The three-pane review collapses to tabs.

## 8. Theming

- Light and dark themes through tokens, following `prefers-color-scheme`, with a manual toggle.
- No component hardcodes a color.

## 9. Implementation

- React with Tailwind configured from these tokens, and Radix UI primitives for dialogs, popovers and menus.
- Icons: Lucide.
- Storybook for components, with an accessibility check addon.
- Visual states to cover in each story: default, hover, focus, disabled, loading, error, empty.

## 10. Reviewer UI as built

The UI lives in `frontend/` (see its README). Two things go beyond the screens in section 4: the "label field" on the
change page (every label as a dot, grouped by market, lit by stage) and the release page, which hashes the manifest in
the browser and compares it with the stored hash next to the server's own verification.
