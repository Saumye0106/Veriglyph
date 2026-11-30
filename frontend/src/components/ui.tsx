import { type ButtonHTMLAttributes, type ReactNode, useState } from "react";
import { HashGlyph } from "./HashGlyph";
import { AlertTriangle, CheckCircle2, Circle, Copy, Info, Loader2, Sparkles, UserCheck, XOctagon, Check } from "lucide-react";

type Tone = "ok" | "warn" | "danger" | "info" | "pending";
const TONE_ICON = { ok: CheckCircle2, warn: AlertTriangle, danger: XOctagon, info: Info, pending: Circle } as const;

/** Icon, word and colour together: status is never colour alone. */
export function StatusBadge({ tone, children }: { tone: Tone; children: ReactNode }) {
  const Icon = TONE_ICON[tone];
  return <span className={`badge ${tone}`}><Icon size={13} aria-hidden />{children}</span>;
}

/** Who did it. An agent is named by number and job, so nobody has to guess which one acted. */
export function OriginChip({ origin, agent }: { origin: "agent" | "human"; agent?: 1 | 2 }) {
  const Icon = origin === "agent" ? Sparkles : UserCheck;
  const word = origin === "human" ? "Human" : agent === 2 ? "Agent 2 · checks" : agent === 1 ? "Agent 1 · impact" : "Agent";
  const why = agent === 1 ? "Agent 1 follows the database links from the changed data to labels. No model, same answer every time."
    : agent === 2 ? "Agent 2 runs fixed checks against the product master and approved wording." : undefined;
  return <span className={`badge ${origin}`} title={why}><Icon size={13} aria-hidden />{word}</span>;
}

export function SeverityTag({ severity }: { severity: string }) {
  const blocking = severity === "critical" || severity === "major";
  const Icon = blocking ? XOctagon : severity === "minor" ? AlertTriangle : Info;
  return <span className={`sev ${blocking ? "blocking" : severity}`}><Icon size={14} aria-hidden />{blocking ? "Blocking" : severity === "minor" ? "Minor" : "Info"}</span>;
}

export function Button({ variant = "secondary", small, loading, children, ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "ghost" | "danger"; small?: boolean; loading?: boolean }) {
  const cls = ["btn", variant === "secondary" ? "" : variant, small ? "small" : "", rest.className ?? ""].join(" ").trim();
  return (
    <button {...rest} className={cls} disabled={rest.disabled || loading} aria-busy={loading || undefined}>
      {loading && <Loader2 size={15} className="spin" aria-hidden />}{children}
    </button>
  );
}

export function Hash({ value, n = 10, copy = true }: { value: string; n?: number; copy?: boolean }) {
  const [done, setDone] = useState(false);
  return (
    <span className="row" style={{ gap: 4, display: "inline-flex" }}>
      <HashGlyph hash={value} size={16} />
      <code className="hashchip" title={value}>{value.slice(0, n)}</code>
      {copy && (
        <button className="btn ghost small iconbtn" style={{ minHeight: 24, minWidth: 24 }} aria-label="Copy full hash"
          onClick={() => { navigator.clipboard?.writeText(value); setDone(true); setTimeout(() => setDone(false), 1200); }}>
          {done ? <Check size={13} /> : <Copy size={13} />}
        </button>
      )}
    </span>
  );
}

export function EmptyState({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return <div className="empty"><h3>{title}</h3>{children && <p>{children}</p>}{action}</div>;
}

export function Skeleton({ h = 16, w = "100%" }: { h?: number; w?: number | string }) {
  return <div className="skeleton" style={{ height: h, width: w }} aria-hidden />;
}

export function ErrorNote({ error }: { error: unknown }) {
  const msg = error instanceof Error ? error.message : "Could not load this.";
  return <div className="errtext" role="alert"><XOctagon size={16} aria-hidden />{msg}</div>;
}

export function Time({ ts }: { ts: string }) {
  const d = new Date(ts);
  return <time dateTime={ts} title={ts.replace("T", " ")} className="num">{d.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })}</time>;
}

export const stageTone = (s: string): Tone =>
  ({ approved: "ok", released: "ok", blocking: "danger", rejected: "danger", in_review: "info", drafted: "info", not_drafted: "pending" } as Record<string, Tone>)[s] ?? "pending";
export const stageWord = (s: string) =>
  ({ not_drafted: "Not drafted", drafted: "Drafted and checked", blocking: "Blocked by a finding", in_review: "In review", approved: "Approved", released: "Released", rejected: "Rejected" } as Record<string, string>)[s] ?? s;
