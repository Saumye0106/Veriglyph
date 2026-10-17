# PRD: Change-Driven Label Compliance with a Verifiable Audit Trail

Teliport Season 4 | Case Study 4: End-to-End Medical Device Labeling Automation Management
Team: Vineet Sahoo (lead), Pallem Venkata Panendar Reddy, Saumye Singh

## 1. Summary

When a product or regulatory change occurs, the platform finds every affected label, market and language, checks the updated content against structured regulatory rules, and records every decision in an audit trail. A named person gives final approval. Nothing is released without it.

Two agents do the work, and a human reviewer sits between them and release:

1. **Change Impact Engine (Agent 1):** lists every affected label, market and language.
2. **Compliance Checker (Agent 2):** checks text, symbols, UDI and barcodes against cited rules and proposes fixes.
3. **Human review, pull-request style:** the reviewer sees the diff and the reasons, then approves or rejects.
4. **Audit trail:** source, requirement, result, approver and time for every label element.

## 2. Problem

- One product change can touch 30+ labels in 20+ languages, across several packaging levels.
- Teams re-key the same data across PLM, ERP and spreadsheets, then check symbols, UDI and warnings by eye.
- Labeling errors are a leading cause of device recalls, and it is hard to show why a given label element exists.

## 3. Goals and Non-Goals

### Goals
- G1. Given a change event, list impacted labels, markets and languages in seconds, with a reason for each.
- G2. Check label content against a structured rule base. Every finding cites the rule behind it.
- G3. Catch seeded defects (missing symbol, wrong UDI format, outdated warning, stale translation) with a low false-alarm rate.
- G4. Give each label element a full trace: product data, requirement, source document, check result, approver, change order.
- G5. Keep human approval mandatory, in line with 21 CFR Part 11 expectations.

### Non-Goals
- Real PLM or ERP integration. Both are mocked with a feed and fixtures.
- Legal sign-off on the rule base. Rules are a curated, cited subset for the demo.
- Autonomous release. The system never approves or releases on its own.
- Full artwork generation. Stretch only.

## 4. Pain Points Covered

The brief lists 10 pain points. This product covers 2, 3, 4, 7, 8, 9 and 10.

| # | Pain point | How we address it |
|---|------------|-------------------|
| 2 | Frequent regulatory updates | A regulatory change event is a trigger. Agent 1 maps it to affected labels through rule-to-element links. |
| 3 | Symbol management | A rule engine checks required symbols, the ISO 15223-1 symbol version, and market applicability. |
| 4 | Multiple sources of truth | One normalized product record, fed from mock PLM and ERP. Each label element links back to it. |
| 7 | Repetitive review | The same checks run as deterministic rules. People review exceptions only. |
| 8 | Traceability | Append-only audit trail linking element, requirement, source, result, approver and time. |
| 9 | Variant explosion | The impact graph (product, variant, market, language, label) is queried, not scanned by hand. |
| 10 | Human error | Checks catch wrong identifiers, outdated symbols, stale translations and wrong market data before review. |

Not covered: 1 (manual process, only partly), 5 (expertise dependency, partly via cited rules) and 6 (manual redlining, partly via the diff view). Computer-vision artwork comparison is out of scope.

## 5. Users

| Persona | Need | Main screen |
|---------|------|-------------|
| Regulatory Affairs specialist | See the impact of a change and approve compliance decisions | Change inbox, review |
| Labeling Engineer | Fix flagged elements and re-submit | Label detail, fix suggestions |
| QA reviewer | Verify evidence and give final approval | Review (PR-style diff) |
| Auditor | Answer why an element exists | Trace explorer, audit export |
| Admin | Manage rules and users | Rule base, users |

## 6. Core User Flow

1. A change arrives from the mock PLM or ERP feed, or a user uploads a regulatory change.
2. Agent 1 builds the impact set: labels, markets, languages, required actions.
3. Agent 2 checks each impacted label and produces findings and suggested fixes, each with a rule citation.
4. A review request is opened. The reviewer sees old versus new content, findings, and the reasons.
5. The reviewer approves or rejects each item, with a comment. A rejection returns the item to the Labeling Engineer.
6. When all items are approved, the label package is released. The package is signed and stored with its trace.

## 7. Functional Requirements

### 7.1 Change intake
- FR-1. Accept change events through `POST /changes` and a mock PLM/ERP feed.
- FR-2. Event types: `product_parameter_change`, `symbol_standard_update`, `regulation_update`, `market_addition`.
- FR-3. Each event stores its source system, source record id, payload and received time.

### 7.2 Change Impact Engine (Agent 1)
- FR-4. Return every affected label, market and language for an event.
- FR-5. Attach a reason to each impacted item, naming the link that caused it (for example: "label shows sterilization method; parameter changed").
- FR-6. Return required actions per item: `update_text`, `update_symbol`, `update_udi`, `retranslate`, `review_only`.
- FR-7. Resolve impact by graph query first. The LLM may only rank or explain. It may not add or remove items from the deterministic set without flagging them as `llm_suggested`.

### 7.3 Compliance Checker (Agent 2)
- FR-8. Accept a structured label (JSON) or a label PDF or artwork image. Files go through parsing and OCR into structured elements.
- FR-9. Hard checks are rules, not LLM calls:
  - required elements present for the market (manufacturer, REF, LOT, UDI, and so on)
  - required symbols present, correct, and the right standard version
  - UDI structure and GS1 check digit, with the format required for the market
  - barcode content matches the human-readable text
  - dates in the required format
- FR-10. Soft checks use an LLM with retrieval over the rule base:
  - warning text matches the current approved wording
  - translation matches the approved source meaning and the terminology list
  - ambiguous or unstructured text
- FR-11. Every finding includes `rule_id`, `citation` (document, clause, version), `severity`, `evidence` (element, expected, found) and a `suggested_fix`.
- FR-12. A soft-check finding must carry a retrieved rule passage. Findings with no supporting passage are dropped, not shown.

### 7.4 Human review
- FR-13. Show a diff of old versus new content per element, with the finding and reason beside it.
- FR-14. The reviewer can approve, reject, or approve with a comment. Reject requires a comment.
- FR-15. Approval requires an authenticated user with the reviewer role. The author of a change cannot approve it.
- FR-16. Approval is re-authentication plus a stated meaning (for example "reviewed and approved"), as 21 CFR Part 11 describes for signatures.

### 7.5 Release
- FR-17. A package can be released only when every impacted item is approved and no blocking finding is open.
- FR-18. Release produces a package (labels plus manifest) with a content hash recorded in the audit trail.

### 7.6 Audit trail and trace
- FR-19. Every state change writes an audit event: actor, action, object, before, after, reason, time.
- FR-20. Audit events are append-only and hash-chained so tampering is detectable.
- FR-21. A trace view shows, for any label element: product field, requirement, source document, check results, approver, change order.
- FR-22. Export the trail for a label or change as JSON and PDF.

### 7.7 Rule base
- FR-23. Rules are structured records (see DATABASE.md) with citation, scope (market, device class), version and effective dates.
- FR-24. Rules can be added or versioned through the API. Prior versions are kept.

### 7.8 Stretch
- S1. GenAI authoring assistant: drafts compliant label text for a market from product data and rules. Output is a draft that goes through the same checks and review.
- S2. Translation consistency view across languages.

## 8. Non-Functional Requirements

| Area | Requirement |
|------|-------------|
| Performance | Impact list for a change within 5 seconds for the demo set. Hard checks for one label within 2 seconds. LLM checks within 20 seconds. |
| Accuracy | Hard-check recall on seeded defects of 100%. Overall recall of at least 90% and false alarms under 10% of findings, measured on the synthetic set. |
| Determinism | Hard checks give the same result for the same input. LLM calls use temperature 0 and are logged with prompt and model version. |
| Traceability | At least 95% of label elements have a complete trace. Target is 100%. |
| Security | See SECURITY.md. |
| Deployment | Docker, CI/CD, runs on a single cloud VM or container service. |
| Accessibility | Review UI meets WCAG 2.1 AA for contrast and keyboard use. |

## 9. Success Metrics

| Metric | How measured | Target |
|--------|--------------|--------|
| Defects caught | Seeded defects found / seeded defects | At least 90% overall, 100% for hard checks |
| False alarms | Findings that are not seeded defects, reviewed by hand / all findings | Under 10% |
| Time to list impacted labels | System time against a manual baseline (a person using spreadsheets on the same data set) | At least 10x faster |
| Trace completeness | Elements with a full trace / all elements | At least 95% |
| Approval integrity | Releases without a named approver | 0 |

## 10. Demo Data (Synthetic)

- One product family (for example a sterile single-use catheter set) with 3 variants.
- 4 markets: US, EU, Japan, China. 6 to 8 languages. 30+ label records.
- Seeded defects, at least 3 of each type:
  1. missing required symbol (for example "Do not re-use")
  2. wrong UDI format (bad GS1 check digit, wrong AI order)
  3. outdated warning (old wording superseded by a rule version)
  4. stale translation (source changed, translation did not)
- A set of clean labels to measure false alarms.
- Change scenarios: sterilization method change, new symbol revision, new market added.

## 11. Scope and Milestones

| Milestone | Content |
|-----------|---------|
| M1 | Data model, seed data, rule base, mock feed |
| M2 | Agent 1 impact engine and its API |
| M3 | Agent 2 hard checks, then soft checks with retrieval |
| M4 | Review UI, approvals, audit trail, trace view |
| M5 | Evaluation harness, metrics, demo script, deploy |
| Stretch | Authoring assistant |

## 12. Risks

| Risk | Mitigation |
|------|------------|
| LLM invents a rule or citation | Retrieval-only citations, drop findings with no passage, hard checks stay deterministic |
| Rule base accuracy | Cite exact clause, label the base as a demo subset, version every rule |
| OCR errors on artwork | Prefer structured input for the demo, show OCR confidence, route low confidence to review |
| Overclaiming compliance | State plainly that the tool assists review and does not replace regulatory judgement |
| Scope creep | Hold to the two agents and the audit trail. Stretch only after M5 |

## 13. Open Questions

- Which exact UDI issuing agency formats (GS1 only, or also HIBCC and ICCBBA) are in the demo? Default: GS1.
- Is a PDF export of the audit trail needed for the demo, or is JSON enough? Default: both, PDF simple.
- Which LLM provider is used in the cloud deployment? Default: Anthropic Claude via a provider interface.

## 14. Regulatory References

1. FDA, General Device Labeling Requirements (21 CFR Part 801).
2. FDA, UDI System (21 CFR Part 830, Part 801 Subpart B).
3. EU MDR, Regulation (EU) 2017/745, Annex I Chapter III.
4. ISO 15223-1, symbols used with medical devices.
5. ISO 20417, information supplied by the manufacturer.
6. IMDRF N52, principles of labelling.
7. European Commission, UDI guidance.
8. 21 CFR Part 11, electronic records and signatures.
