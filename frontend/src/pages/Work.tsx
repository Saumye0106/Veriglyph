import { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, CheckCheck } from "lucide-react";
import { useAuth } from "../lib/auth";
import { useWork } from "../lib/queries";
import { EmptyState, ErrorNote, OriginChip, Skeleton } from "../components/ui";
import { ROLE_LABELS, changeTitle, plural } from "../lib/format";
import type { Task } from "../api/types";

const MORE: Record<Task["kind"], string> = {
  decide: "reviews waiting for a decision", release: "reviews ready to release", fix_blocking: "changes with blocked drafts",
  rework_rejected: "changes with rejected drafts", prepare_drafts: "changes without drafts", run_impact: "changes to analyze",
};

function describe(t: Task): { title: string; why: string; to: string; cta: string } {
  const change = changeTitle(t.change_type);
  switch (t.kind) {
    case "decide": return { title: `Decide on ${plural(t.count, "label")}`, why: `${change}: drafts are waiting for your approval or rejection.`, to: `/reviews/${t.review_id}`, cta: "Open review" };
    case "release": return { title: `Release ${plural(t.count, "approved label")}`, why: `${change}: every item is approved. Signing the release package is the last step.`, to: `/reviews/${t.review_id}`, cta: "Open review" };
    case "fix_blocking": return { title: `${plural(t.count, "draft")} blocked by findings`, why: `${change}: ${t.fixable ? `A fix is ready for ${t.fixable.toLocaleString()}.` : "These need your edit."}`, to: `/changes/${t.change_id}`, cta: "Fix drafts" };
    case "rework_rejected": return { title: `${plural(t.count, "draft")} rejected`, why: `${change}: a reviewer sent these back with a comment.`, to: `/changes/${t.change_id}`, cta: "Rework" };
    case "prepare_drafts": return { title: `${plural(t.count, "label")} without a draft`, why: `${change}: each draft is checked automatically as soon as it is made.`, to: `/changes/${t.change_id}`, cta: "Prepare drafts" };
    case "run_impact": return { title: "New change to analyze", why: `${change} (${t.source_record_id}) has not been analyzed yet.`, to: `/changes/${t.change_id}`, cta: "Find affected labels" };
  }
}

export function WorkPage() {
  const { me } = useAuth();
  const q = useWork();
  const tasks = q.data?.tasks ?? [];
  const hidden = (Object.entries(q.data?.totals ?? {}) as [Task["kind"], number][])
    .map(([kind, total]) => ({ kind, more: total - tasks.filter((t) => t.kind === kind).length }))
    .filter((h) => h.more > 0);
  const [next, ...rest] = tasks;
  const [all, setAll] = useState(false);
  const shown = all ? rest : rest.slice(0, 6);
  return (
    <div className="stack" style={{ gap: 20 }}>
      <div className="pagehead hero" data-folio="YOUR WORK" style={{ marginBottom: 0 }}>
        <div><h1>Your work</h1><p className="sub">{me ? `${ROLE_LABELS[me.role] ?? me.role}. ` : ""}What is waiting for you, most urgent first.</p></div>
      </div>
      {q.isLoading ? <Skeleton h={120} /> : q.isError ? <ErrorNote error={q.error} /> : tasks.length === 0 ? (
        <div className="panel"><EmptyState title="Nothing is waiting for you">
          {me?.role === "auditor" ? "Auditors read and verify. Open the audit trail to check the chain." : "New work shows up here when a change arrives or a draft needs your decision."}
        </EmptyState></div>
      ) : (
        <>
          <TaskCard t={next} lead />
          {rest.length > 0 && <div className="stack" style={{ gap: 10 }}>{shown.map((t, i) => <TaskCard key={`${t.kind}${t.change_id}${i}`} t={t} />)}</div>}
          {rest.length > shown.length && <button className="btn" style={{ justifySelf: "start" }} onClick={() => setAll(true)}>Show {(rest.length - shown.length).toLocaleString()} more</button>}
        </>
      )}
      {hidden.length > 0 && (
        <p className="hint">{hidden.map((h) => `${h.more.toLocaleString()} more ${MORE[h.kind]}`).join("; ")}. The oldest are listed first.</p>
      )}
      <section className="panel" aria-labelledby="who-h">
        <header><h2 id="who-h">Who does what</h2></header>
        <div className="body who">
          <div><OriginChip origin="agent" agent={1} /><p>Finds every label that shows the changed detail. The same change always gives the same list.</p></div>
          <div><OriginChip origin="agent" agent={2} /><p>Runs ten fixed checks on each draft and proposes corrections it can prove.</p></div>
          <div><OriginChip origin="human" /><p>Decides and signs. The software never approves or releases a label.</p></div>
        </div>
      </section>
    </div>
  );
}

function TaskCard({ t, lead }: { t: Task; lead?: boolean }) {
  const d = describe(t);
  return (
    <Link to={d.to} className={`task${lead ? " lead" : ""}`}>
      <div>
        {lead && <span className="hint">Next up</span>}
        <div className="tasktitle">{d.title}</div>
        <div className="hint">{d.why}</div>
      </div>
      <span className={`btn small${lead ? " primary" : ""}`}>{lead ? <CheckCheck size={14} aria-hidden /> : null}{d.cta}<ArrowRight size={14} aria-hidden /></span>
    </Link>
  );
}
