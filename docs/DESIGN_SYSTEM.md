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

The brand palette is four colors: Bold Blue `#1E466B`, Light Blue `#67BAF4`, Soft White `#FAFAFA` and Jet Black `#0D0D0D`. Light mode uses Bold Blue as the action color; dark mode swaps to Light Blue. Light Blue is never used for text on Soft White (2:1). The other tokens are cool-tinted neutrals derived from the four.

| Token | Light | Dark | Use |
|-------|-------|------|-----|
| `--bg` | #FAFAFA | #0D0D0D | Page |
| `--bg-subtle` | #EEF1F5 | #141A21 | Panel headers, wells |
| `--surface` | #FFFFFF | #101419 | Cards |
| `--border` | #D6DCE3 | #25303B | Hairlines |
| `--border-strong` | #8593A3 | #4F6378 | Controls, inputs |
| `--text` | #0D0D0D | #FAFAFA | Body |
| `--text-muted` | #4A5561 | #9FB0C0 | Secondary |
| `--primary` | #1E466B | #67BAF4 | Actions, links, human decisions |
| `--primary-contrast` | #FFFFFF | #0D0D0D | Text on primary |
| `--focus` | #D94A00 | #FFA64D | Focus ring |

### Status colors

| Token | Light | Dark | Meaning | Icon |
|-------|-------|------|---------|------|
| `--ok` | #0A6E4F | #3FD6A0 | Pass, approved | check-circle |
| `--warn` | #8E5300 | #F2B44D | Needs attention, minor | alert-triangle |
| `--danger` | #C2123F | #FF7A93 | Blocking finding, rejected | x-octagon |
| `--info` | #1E466B | #67BAF4 | Neutral information | info |
| `--agent` | #0B6F85 | #4DD0E8 | Produced by an agent | sparkles |
| `--human` | #1E466B | #8CC9F6 | Human decision | user-check |

Diff colors are tinted green and rose (`--diff-add`, `--diff-del`). Always add `+` and `−` markers.

All text and icon pairs meet WCAG 2.1 AA contrast. Measured on all three surfaces in both themes: body text 16:1 or more, muted text 6.7:1 or more, status colors 5.1:1 or more.

### Type

| Token | Value |
|-------|-------|
| `--font-display` | Unbounded Variable, weights 300 to 500 (headings, big numbers) |
| `--font-sans` | Instrument Sans Variable (body, controls) |
| `--font-mono` | JetBrains Mono (hashes, UDI, rule ids, diffs) |
| Scale | 12, 14 (body), 16, 20, 24, 32 px |
| Weights | 400, 500, 600 |
| Line height | 1.5 body, 1.25 headings |

Fonts are bundled with `@fontsource`, so nothing loads from a third party. Rule ids and UDI strings are always monospace.

### The proof vocabulary

The interface borrows from print proofing, because a label is something that gets proofed and signed off.

- **HashGlyph.** Every hash is drawn as a 5×5 mirrored mark next to its text (`components/HashGlyph.tsx`). The same hash always gives the same mark and a one-character change gives a different one, so a changed record is visible before anyone reads the hex. It is decorative (`aria-hidden`) because the hash text always sits beside it.
- **Dashed means agent, solid means human.** Agent output has a dashed outline in `--agent`; a human decision has a solid one.
- **Crop marks** on the "where this change lands" panel.
- **Light and grain.** Blurred Light Blue and Bold Blue gradients sit on the login story panel and the top of the work page, with film grain over the whole app (`--grain`). Figures in the impact panel are bracketed, like `[ 30 ]`.
- **Ink rail.** The pipeline rail fills with ink as stages complete.

### Space, radius, elevation

- Spacing scale (px): 4, 8, 12, 16, 24, 32, 48. Base unit 4.
- Radius: `--r` = 3 px everywhere. Squared corners read as a printed proof; pills are not used.
- Elevation: border first, shadow only for popovers and dialogs.
- Layout grid: 12 columns, max content width 1280, 16 px side gutter on mobile.

### Motion
- 120 to 200 ms, ease-out for interface feedback. No motion on status changes beyond a fade.
- Three deliberate moments only: the login chain drawing itself, a glyph "stamping" in when a hash is new (chain head, sealed review), and hashes resolving left to right (`lib/scramble.ts`).
- Smooth scrolling uses Lenis (`lib/smooth.ts`). It leaves dialogs, popovers, lists and tables to native scrolling.
- Respect `prefers-reduced-motion`: Lenis, the scramble and all keyframes are off, and the final state shows immediately.
- GSAP was considered and not added; CSS and the Web Animations API cover every effect above.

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

## The collage (bolder pass)

Every page opens with the same tile: a bracketed folio label (`data-folio` on `.pagehead`), a large light Unbounded headline, a blob of Light Blue and Bold Blue light, and a fold line. The release verdict is a solid Bold Blue panel with white type. Entrances are one 520 ms rise with the shared ease-out curve, off under reduced motion. Buttons shrink to 0.97 when pressed.

## Landing page and plain wording

`/welcome` is a public page (`frontend/src/pages/Landing.tsx`) for people who do not work in compliance or IT. A first visit to `/` while signed out lands there; deep links still go to sign-in. It says what the product does, the problem it addresses, the six steps, who does what, the ten checks, why the record can be trusted, and what the demo is not yet. It uses the same tokens, the bracketed folios and the dashed-means-software, solid-means-person rule.

Wording rules for every screen:

- Software is called "software", not "Agent 1" or "Agent 2". The docs keep the agent names so the PRD and the code still line up.
- A technical word is either replaced or sits beside a plain explanation. Plain meanings live in one place, `frontend/src/lib/glossary.ts`, and `components/Term.tsx` shows one on tap or keyboard. The landing page lists the same entries, and a test checks that it does.
- Say "fingerprint" for hash and "record" for audit chain on screens; the exact terms stay in the docs and in code.
