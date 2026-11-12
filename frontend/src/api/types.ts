export type Role = "admin" | "regulatory" | "labeling_engineer" | "qa_reviewer" | "auditor";

export interface Me { id: string; email: string; display_name: string; role: Role }

export interface Change {
  id: string; type: string; source_system: string; source_record_id: string;
  payload: { changed: ChangedObject[] }; received_at: string; status: string; impacted: number | null;
}
export interface ChangedObject { object_type: string; id: string; key: string; old: unknown; new: unknown }
export interface Page<T> { items: T[]; next_cursor: string | null }

export interface Work { version_id: string; version_no: number; state: string; findings: number | null; blocking: number | null }
export interface ImpactRow {
  id: string; label_id: string; required_action: string; reason: string; origin: string; accepted: boolean | null;
  market: string; language: string; packaging_level: string; stage: Stage; work: Work | null;
}
export type Stage = "not_drafted" | "drafted" | "blocking" | "in_review" | "approved" | "released" | "rejected";
export interface ImpactPage extends Page<ImpactRow> { total: number }
export interface Progress {
  impacted: number; drafted: number; checked: number; blocking: number; in_review: number; approved: number;
  released: number; rejected: number;
}
export interface DraftSummary { created: number; with_blocking: number; remaining: number; version_ids: string[] }

export interface LabelField {
  markets: string[]; languages: string[]; packaging_levels: string[]; ids: string[];
  market: number[]; language: number[]; packaging: number[];
}

export interface ReviewItemRow {
  id: string; status: string; label_version_id: string; label_id: string | null; market: string | null;
  language: string | null; packaging_level: string | null; version_no: number | null;
}
export interface Review {
  id: string; change_event_id: string; opened_by: string; status: string; counts: Record<string, number>;
  release_id: string | null; items: ReviewItemRow[]; next_cursor: string | null;
}
export interface ReviewBrief { id: string; change_event_id: string; status: string; counts: Record<string, number>; release_id: string | null }

export interface Finding {
  id: string; rule_code: string; rule_version_no: number; severity: string; status: string; kind: string;
  blocking: boolean; message: string; expected: string; found: string; suggested_fix: string | null;
  citation_doc: string | null; citation_clause: string | null; citation_version: string | null;
}
export interface DiffChange { element_key: string; change: "added" | "removed" | "changed"; before: string | null; after: string | null }
export interface ItemDetail {
  id: string; status: string;
  label: { id: string; market: string; language: string; packaging_level: string };
  version: { id: string; version_no: number; state: string; created_by: string; content_hash: string | null };
  reasons: string[];
  diff: { baseline_version_id: string | null; changes: DiffChange[] };
  check: { run_id: string; current: boolean; blocking: number; findings: Finding[] } | null;
  decision: { outcome: string; reviewer_id: string; comment: string | null; signature_meaning: string; decided_at: string } | null;
}

export interface AuditEvent {
  id: number; occurred_at: string; actor_id: string | null; actor_type: string; action: string; object_type: string;
  object_id: string; before: unknown; after: Record<string, unknown> | null; reason: string | null;
  prev_hash: string; hash: string;
}
export interface Verify { ok: boolean; checked: number; broken_at: number | null; reason: string | null }

export interface ReleaseSummary { id: string; review_request_id: string; content_hash: string; released_at: string; items: number }
export interface ReleaseVerify { valid: boolean; hash_ok: boolean; signature_ok: boolean; decisions_ok: boolean; versions_ok: boolean }
export interface ReleasePackage { id: string; content_hash: string; manifest: Record<string, unknown> & { items: Record<string, string | number>[] } }

export interface Fix {
  finding_id: string; rule: string; action: "set" | "add" | "remove" | "manual"; element_key: string | null;
  value: string | null; summary: string; current: string | null;
}
export interface FixResult { version_id: string; version_no: number; check: { check_run_id: string; findings: number; blocking: number } }
