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
export interface DraftSummary { created: number; with_blocking: number; remaining: number; version_ids: string[]; corrected: number; needs_person: number }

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

export interface AgentOne { ran_at: string; labels: number; triggered_by: "agent" | "user"; method: string; detail: string }
export interface AgentTwo { last_run_at: string; runs: number; labels_checked: number; blocking: number; rule_base_hash: string | null; rule_bases_used: number; method: string; detail: string }
export interface Activity { change_id: string; agent1: AgentOne | null; agent2: AgentTwo | null; progress: Progress; blocked_drafts: number; fixable_drafts: number }
export interface CheckItem {
  rule_id: string; title: string; severity: string; status: "passed" | "found" | "not_run"; blocking: boolean;
  citation_doc: string | null; citation_clause: string | null; finding_ids: string[]; detail: string | null;
}
export interface Checklist { version_id: string; check_run_id: string | null; items: CheckItem[]; current?: boolean; passed?: number; found?: number; not_run?: number }
export type TaskKind = "decide" | "release" | "fix_blocking" | "rework_rejected" | "prepare_drafts" | "run_impact";
export interface Task { kind: TaskKind; change_id: string; change_type: string; source_record_id: string; count: number; review_id?: string; fixable?: number }
export interface WorkQueue { role: Role; tasks: Task[]; totals?: Partial<Record<TaskKind, number>> }
export interface BulkFixResult { fixed: number; still_blocking: number; needs_person: number; remaining: number }

export interface TraceSource { type: "product_field" | "rule" | "approved_text"; name: string; value?: string; system?: string; record?: string; title?: string; version?: number | string; citation?: string; status?: string; language?: string; current?: boolean; note?: string | null }
export interface TraceElement { element_key: string; element_type: string; locale: string; value: string; sources: TraceSource[]; findings: { rule: string; severity: string; message: string; status: string }[] }
export interface Trace {
  version: { id: string; label_id: string; version_no: number; state: string; market: string; language: string; author: string; created_at: string };
  change: { id: string; type: string; source_system: string; source_record_id: string } | null;
  check: { id: string; rule_base_hash: string; started_at: string } | null;
  review: { request_id: string; item_id: string; status: string; decisions: { id: string; reviewer: string; outcome: string; meaning: string; comment: string | null; decided_at: string }[]; release: { id: string; content_hash: string; released_at: string } | null } | null;
  elements: TraceElement[];
  completeness: { elements: number; with_source: number; ratio: number };
}

export interface RuleVersionInfo {
  id: string; version_no: number; severity: string; effective_from: string; effective_to: string | null; in_force: boolean;
  citation_doc: string | null; citation_clause: string | null;
}
export interface RuleSummary {
  code: string; title: string; kind: string; check_type: string; versions: number; current: RuleVersionInfo | null;
}
export interface RuleHistory { code: string; title: string; versions: RuleVersionInfo[] }
export interface RuleProposal {
  id: string; code: string; status: "pending" | "approved" | "rejected"; reason: string; proposed_by: string;
  proposed_at: string; severity: string; decided_by: string | null; decided_at: string | null; decision_comment: string | null;
}
/** A version, or a pending proposal when the new severity is lower than the one in force. */
export type VersionResult = Partial<RuleVersionInfo> & { proposal_id?: string; status?: string };
