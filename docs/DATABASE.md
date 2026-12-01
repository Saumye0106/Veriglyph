# Database

PostgreSQL 16 with the `pgvector` extension. Migrations with Alembic. All ids are UUIDs. All timestamps are `timestamptz` in UTC.

## 1. Entity Overview

```
product ─< variant ─< label ─< label_version ─< label_element
   │                                   │              │
   │                                   │              ├─< element_source_link >─ product_field / rule
   │                                   │              └─< finding >─ rule_version
   │                                   │
change_event ─< impact_item >──────────┘
change_event ─< review_request ─< review_item ─< decision
rule ─< rule_version ─< rule_passage (embedding)
audit_event (hash chain)
user, role
```

## 2. Tables

### Identity
| Table | Columns |
|-------|---------|
| `app_user` | id, email (unique), display_name, password_hash, role, is_active, created_at |
| `role` values | `admin`, `regulatory`, `labeling_engineer`, `qa_reviewer`, `auditor` |

### Product data (from mock PLM/ERP)
| Table | Columns |
|-------|---------|
| `product` | id, code (unique), name, device_class, source_system, source_record_id, created_at |
| `product_field` | id, product_id, key, value, unit, source_system, source_record_id, valid_from, valid_to |
| `variant` | id, product_id, code (unique), attributes (jsonb) |
| `market` | code (PK, e.g. `US`, `EU`, `JP`, `CN`), name, regime |
| `language` | code (PK, e.g. `en`, `de`), name |

`product_field` is versioned by `valid_from` and `valid_to`, so a change closes one row and opens another.

### Labels
| Table | Columns |
|-------|---------|
| `label` | id, variant_id, market_code, language_code, packaging_level (`unit`, `box`, `shipper`), status, created_at. Unique on (variant_id, market_code, language_code, packaging_level) |
| `label_version` | id, label_id, version_no, content (jsonb), file_uri, file_hash, created_by, created_at, state (`draft`, `checked`, `in_review`, `approved`, `released`, `rejected`) |
| `label_element` | id, label_version_id, element_key, element_type, value, locale, bbox (jsonb), ocr_confidence, position |

`element_type` values: `text`, `symbol`, `udi_hri`, `udi_barcode`, `warning`, `date`, `identifier`.

### Traceability links
| Table | Columns |
|-------|---------|
| `element_source_link` | id, label_element_id, link_type (`product_field`, `rule`, `approved_text`), product_field_id (nullable), rule_version_id (nullable), approved_text_id (nullable), note |

This table drives both impact analysis (Agent 1) and the trace view. If an element has no link, it counts against trace completeness.

| Table | Columns |
|-------|---------|
| `approved_text` | id, key, language_code, text, source_text_id (nullable, translation source), source_version, status, effective_from |
| `terminology` | id, language_code, term, preferred_translation, concept_key |

### Rules
| Table | Columns |
|-------|---------|
| `rule` | id, code (unique, e.g. `ISO15223-1.SYM.STERILE_EO`), title, kind (`hard`, `soft`), check_type, created_at |
| `rule_version` | id, rule_id, version_no, params (jsonb), applies_to (jsonb: markets, device_classes, packaging_levels), severity, citation_doc, citation_clause, citation_version, source_url, effective_from, effective_to, supersedes_id |
| `rule_passage` | id, rule_version_id, text, embedding `vector(1024)` |

Index: `ivfflat` or `hnsw` on `rule_passage.embedding`.

### Change and impact
| Table | Columns |
|-------|---------|
| `change_event` | id, type, source_system, source_record_id, payload (jsonb), received_at, status |
| `impact_item` | id, change_event_id, label_id, required_action, reason, origin (`deterministic`, `llm_suggested`), accepted (nullable boolean), path (jsonb, the link chain found) |

### Findings
| Table | Columns |
|-------|---------|
| `check_run` | id, label_version_id, rule_base_hash, started_at, finished_at, status |
| `finding` | id, check_run_id, label_element_id (nullable), rule_version_id, passage_id (nullable), severity, kind (`hard`, `soft`), expected, found, message, suggested_fix, status (`open`, `accepted_fix`, `waived`, `resolved`) |

### Review and release
| Table | Columns |
|-------|---------|
| `review_request` | id, change_event_id, opened_by, opened_at, status |
| `review_item` | id, review_request_id, label_version_id, status |
| `decision` | id, review_item_id, reviewer_id, outcome (`approved`, `rejected`), comment, signature_meaning, reauth_at, decided_at |
| `release_package` | id, review_request_id, manifest (jsonb), package_uri, content_hash, released_by, released_at |

### Audit
| Table | Columns |
|-------|---------|
| `audit_event` | id (bigserial), occurred_at, actor_id, actor_type (`user`, `agent`, `system`), action, object_type, object_id, before (jsonb), after (jsonb), reason, prev_hash, hash |
| `llm_call_log` | id, audit_event_id, model, prompt_hash, prompt (text), passage_ids (uuid[]), response (jsonb), latency_ms |

## 3. Constraints and Rules

- `audit_event` and `decision` are append-only. The application role has `INSERT` and `SELECT` only. A trigger rejects `UPDATE` and `DELETE`.
- `decision.reviewer_id` must differ from `label_version.created_by` (check in a trigger and in the service).
- A `release_package` can be inserted only when every `review_item` of the request has an `approved` decision (checked in a function).
- `rule_version` rows are never edited. A change creates a new version and sets `effective_to` on the old one.
- `label_version.content` is immutable after the state leaves `draft`.
- Foreign keys use `ON DELETE RESTRICT`.

## 4. Impact Query (Agent 1 core)

Given the product fields changed, find the labels:

```sql
SELECT DISTINCT l.id, l.market_code, l.language_code, e.element_key
FROM element_source_link s
JOIN label_element e   ON e.id = s.label_element_id
JOIN label_version v   ON v.id = e.label_version_id AND v.state IN ('approved','released')
JOIN label l           ON l.id = v.label_id
JOIN variant va        ON va.id = l.variant_id
WHERE s.product_field_id = ANY(:changed_field_ids)
   OR s.rule_version_id  = ANY(:changed_rule_version_ids);
```

For translations, a second step follows `approved_text.source_text_id` to find dependents.

## 5. Indexes

- `label(variant_id, market_code, language_code)` unique
- `label_element(label_version_id)`
- `element_source_link(product_field_id)`, `(rule_version_id)`, `(approved_text_id)`
- `finding(check_run_id)`, `(label_element_id)`
- `audit_event(object_type, object_id)`, `(occurred_at)`
- `rule_version(rule_id, effective_from)`
- HNSW on `rule_passage.embedding`

## 6. Seed Data

- `data/rules/*.yaml`: rule base source, loaded into `rule`, `rule_version`, `rule_passage`.
- `data/synthetic/`: products, variants, labels, elements and links. Seeded defects are tagged in `data/eval/ground_truth.json`, not in the database, so the checker cannot read the answers.
- Loaded with `python -m app.db.seed`.

## 7. Backups and Retention

- Daily logical backup. Audit data is kept for the life of the demo and never pruned by the app.
- Production note: Part 11 expects records to be retained for the period of the device record, so retention would be set by policy.

## 8. Migrations and guards (as built)

- `backend/alembic/versions/0001_initial_schema.py` creates every table above and the `vector` extension.
- `0002_database_guards.py` adds the triggers: append-only `audit_event`, `decision` and `release_package`; the chain-head check on audit inserts; reviewer must differ from the label version's author; release only when the latest decision of every review item is `approved`; `rule_version` is only ever closed with `effective_to`; `label_version` content is frozen once the state leaves `draft`.
- Tests: `backend/tests/db/` (set `VERIGLYPH_TEST_ADMIN_URL`, see `conftest.py`). A superuser can still disable a trigger; the audit chain check (`audit.verify`) is what notices the edit afterwards.
- Load a dataset: `python -m app.db.seed data/synthetic/large` after `alembic upgrade head`.
- Known limit: deleting the newest audit rows cannot be detected from inside the table. Anchoring the head hash outside the database is still to do.
- Agent 1 (`app/agents/change_impact.py`) on the large set: precision 1.00, recall 0.981, which is exactly the share of affected labels that element links can reach. The remainder are unlinked elements and labels still carrying superseded approved text.

## 9. Agent 2 hard checks (as built)

- Inputs come from the database: label elements of the version, current `product_field` rows (`valid_to IS NULL`), current `approved_text`, and the rule versions in force today.
- Mock-PLM key convention: `product_field.key` is `<variant code>.<name>`, for example `SYN-000-00.gtin.unit`, `.shelf_life_months`, `.contains_nrl`, `.storage_c`. Variant codes are unique.
- Every hard check has a rule row `HARD.<id>` with a version (created by `python -m app.cli sync-rules`, audited as `rule.created`). The required-symbol rule is per market and comes from the rule base data. Clauses are `TODO(verify)` and the API shows that.
- `check_run.rule_base_hash` is the SHA-256 of the rule version ids the run used. The release gate compares it with the rule base at release time.
- Blocking: an open finding with severity `critical` or `major`. A check that cannot run (missing element, missing master data, no rule for the market) is a `check_not_run` finding, severity `major`, so missing information never reads as compliant.
- Each run is kept. The latest run per label version is the current result.
- On the large set, read back from the database: 1,327 seeded defects found, 0 false alarms, 0 missed (`backend/tests/db/test_compliance_eval.py`).

## 10. Versions, review and decisions (as built)

- `POST /labels/{id}/versions` (labeling engineer only) copies an earlier version, applies element edits, and copies the element links. Known gap: if an edit sets text to the current approved wording, the link still points at the old approved text row; relinking is not done yet. An optional `change_event_id` tags the new draft as the answer to that change (it must reach the label), so the work board counts it; without it the draft is untagged.
- `POST /reviews` needs an analysed change, drafts that have a completed check run, and labels that are in the change's impact set. Versions move to `in_review`, which freezes their content.
- A decision needs the role (regulatory or QA reviewer), a token with a password re-entry under 5 minutes old, a signature meaning, and a comment when rejecting. The author cannot decide (checked in the service and by a trigger).
- Approval is refused when the latest check is out of date (rule base changed) or has open blocking findings. A rejected item is replaced by a fixed version with `POST /reviews/{id}/items`; the rejected item becomes `superseded`. Migration 0004 makes the release gate ignore superseded items. Nothing else about the gate changed.
- Decisions are audit events carrying the version's content hash and the signature meaning.
- Not built yet: finding waivers, release packages (next branch).

## 11. Release (as built)

- `POST /reviews/{id}/release` (regulatory or admin, fresh password re-entry). Allowed only when the request is approved, every impacted label that was not rejected as an impact suggestion has an item, every item is approved, and each version's check is current and has no open blocking finding. The database gate (trigger) is the last line and refuses anything the service missed.
- The package is a manifest: the approved versions with content hashes, decision ids, signer, signature meaning, check run and rule-base hash. `content_hash` is its SHA-256 and the manifest carries a signature block. With `VERIGLYPH_SIGNING_PRIVATE_KEY` set it is Ed25519 (anyone with the public key can verify, only the private key can sign); otherwise it is an HMAC-SHA256 made with `VERIGLYPH_SIGNING_KEY`, which older packages use. Either reveals tampering; neither is a qualified electronic signature. Without a signing key, releasing returns 503.
- `GET /releases/{id}` returns the package, `GET /releases/{id}/verify` recomputes the hash, the signature, the decisions and the version hashes.
- Released versions get state `released`; the request becomes `released`. Release packages cannot be edited or deleted.
- Tested end to end on the large set: `backend/tests/db/test_full_flow_large.py` (impact, new versions, checks, review, approvals, release, verify).
