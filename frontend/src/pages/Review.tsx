import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { ArrowRight, CheckCircle2, Circle, ShieldCheck, XOctagon, Clock3, Stamp, Wrench } from "lucide-react";
import { api } from "../api/client";
import type { AuditEvent, Page, ReviewItemRow } from "../api/types";
import { useAuth } from "../lib/auth";
import { useToast } from "../lib/toast";
import { CHANGE_STATE_KEYS, post, useAct, useChange, useItem, useReview } from "../lib/queries";
import { can, changeTitle, localTime, packagingLabel, plural } from "../lib/format";
import { HashGlyph } from "../components/HashGlyph";
import { Button, EmptyState, ErrorNote, Hash, Skeleton, StatusBadge } from "../components/ui";
import { DiffView } from "../components/DiffView";
import { FindingCard } from "../components/FindingCard";
import { Checklist } from "../components/Checklist";
import { SignDialog } from "../components/SignDialog";
import { FixDialog } from "../components/FixDialog";

const DECISION_MEANINGS = ["Reviewed and approved for release", "Reviewed and rejected"];
const itemIcon = (s: string) => s === "approved" ? <CheckCircle2 size={15} color="var(--ok)" aria-label="Approved" />
  : s === "rejected" ? <XOctagon size={15} color="var(--danger)" aria-label="Rejected" /> : <Circle size={15} color="var(--text-muted)" aria-label="Waiting" />;

interface Sealed { item?: string; number: number; hash: string; outcome: string }

export function ReviewPage() {
  const { id = "" } = useParams();
  const nav = useNavigate();
  const [sp, setSp] = useSearchParams();
  const { me } = useAuth();
  const toast = useToast();
  const qc = useQueryClient();
  const review = useReview(id);
  const change = useChange(review.data?.change_event_id ?? "");
  const [filter, setFilter] = useState<"all" | "waiting" | "done">("all");
  const [dialog, setDialog] = useState<"approve" | "reject" | "release" | null>(null);
  const [sealed, setSealed] = useState<Sealed | null>(null);
  const [fixing, setFixing] = useState(false);

  const items = useMemo(() => (review.data?.items ?? []).filter((i) => i.status !== "superseded"), [review.data]);
  const shown = items.filter((i) => filter === "all" || (filter === "waiting" ? i.status === "pending" : i.status !== "pending"));
  const selectedId = sp.get("item") ?? shown[0]?.id ?? items[0]?.id;
  const item = useItem(id, selectedId);
  const refresh = CHANGE_STATE_KEYS;

  const decide = useAct((a: { outcome: string; comment: string; meaning: string }) =>
    post<{ id: string; request_status: string }>(`/reviews/${id}/items/${selectedId}/decision`, { outcome: a.outcome, comment: a.comment || null, signature_meaning: a.meaning }), refresh);
  const release = useAct(() => post<{ id: string }>(`/reviews/${id}/release`), refresh);

  const select = (itemId: string) => { setSealed(null); setSp({ item: itemId }, { replace: true }); };
  const advance = () => {
    const next = items.find((i) => i.status === "pending" && i.id !== selectedId);
    if (next) select(next.id);
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (dialog || (e.target instanceof HTMLElement && /INPUT|TEXTAREA|SELECT/.test(e.target.tagName))) return;
      const idx = shown.findIndex((i) => i.id === selectedId);
      if (e.key === "j" && shown[idx + 1]) select(shown[idx + 1].id);
      if (e.key === "k" && shown[idx - 1]) select(shown[idx - 1].id);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  if (review.isLoading) return <div className="page"><Skeleton h={28} w={320} /><Skeleton h={400} /></div>;
  if (review.error || !review.data) return <div className="page"><ErrorNote error={review.error} /></div>;
  const r = review.data;
  const canDecide = can(me?.role, "regulatory", "qa_reviewer");
  const detail = item.data;
  const pendingBlocking = detail?.check?.blocking ?? 0;
  const itemDone = detail?.decision != null;
  const approvedCount = r.counts.approved ?? 0, total = items.length;

  const sign = (outcome: "approved" | "rejected") => async (v: { meaning: string; comment: string }) => {
    const out = await decide.mutateAsync({ outcome, comment: v.comment, meaning: v.meaning });
    const ev = await api<Page<AuditEvent>>("/audit", { params: { object_type: "decision", object_id: out.id, limit: 1 } }).catch(() => null);
    const e = ev?.items[0];
    setDialog(null);
    if (e) setSealed({ item: selectedId, number: e.id, hash: e.hash, outcome });
    toast.ok(outcome === "approved" ? "Approved and signed." : "Rejected and signed.");
    qc.invalidateQueries({ queryKey: ["impact", r.change_event_id] });
  };

  return (
    <div className="page wide">
      <div className="pagehead" data-folio="REVIEW">
        <div>
          <h1>Review: {change.data ? changeTitle(change.data.type) : "label change"}</h1>
          <p className="sub"><Link to={`/changes/${r.change_event_id}`}>Back to change</Link> · {approvedCount} of {plural(total, "label")} approved</p>
        </div>
        <div className="row">
          <StatusBadge tone={r.status === "released" ? "ok" : r.status === "approved" ? "info" : "pending"}>{r.status === "released" ? "Released" : r.status === "approved" ? "Ready to release" : "In review"}</StatusBadge>
          {r.release_id && <Button variant="primary" onClick={() => nav(`/releases/${r.release_id}`)}><ShieldCheck size={16} aria-hidden />Open release<ArrowRight size={15} aria-hidden /></Button>}
          {r.status === "approved" && !r.release_id && can(me?.role, "admin", "regulatory") && <Button variant="primary" onClick={() => setDialog("release")}><Stamp size={16} aria-hidden />Release package</Button>}
        </div>
      </div>

      <div className="review">
        <nav className="rv-list" aria-label="Labels in this review">
          <div className="seg" role="group" aria-label="Filter">
            {(["all", "waiting", "done"] as const).map((f) => <button key={f} aria-pressed={filter === f} onClick={() => setFilter(f)}>{f === "all" ? "All" : f === "waiting" ? "Waiting" : "Decided"}</button>)}
          </div>
          <ul>
            {shown.map((i: ReviewItemRow) => (
              <li key={i.id}>
                <button className={i.id === selectedId ? "on" : ""} aria-current={i.id === selectedId} onClick={() => select(i.id)}>
                  {itemIcon(i.status)}
                  <span className="rv-main"><strong>{i.market} · {i.language}</strong><span>{packagingLabel(i.packaging_level ?? "")}{i.version_no ? ` · v${i.version_no}` : ""}</span></span>
                </button>
              </li>
            ))}
            {!shown.length && <li className="sub" style={{ padding: 12 }}>Nothing here.</li>}
          </ul>
          <p className="hint" style={{ padding: "0 12px 12px" }}>j and k move between labels.</p>
        </nav>

        <div className="rv-main-col">
          {item.isLoading && <Skeleton h={300} />}
          {item.error && <ErrorNote error={item.error} />}
          {detail && (
            <>
              <h2 className="rv-title">{detail.label.market} · {detail.label.language} · {packagingLabel(detail.label.packaging_level)} <span className="sub">version {detail.version.version_no}</span></h2>
              <section className="panel">
                <header><h3>Why this label is affected</h3></header>
                <ul className="reasons">{detail.reasons.length ? detail.reasons.map((x, i) => <li key={i}>{x}</li>) : <li>No reason recorded.</li>}</ul>
              </section>
              <section className="panel">
                <header><h3>What changed in the text</h3><span className="sub">against the last approved version</span></header>
                <div style={{ padding: 16 }}><DiffView changes={detail.diff.changes} /></div>
              </section>
            </>
          )}
          {!detail && !item.isLoading && !item.error && <EmptyState title="No label selected">Pick a label on the left.</EmptyState>}
        </div>

        <aside className="rv-side" aria-label="Checks and decision">
          {detail && (
            <>
              <section className="panel">
                <header><h3>Checks</h3>
                  {detail.check ? (detail.check.current ? <StatusBadge tone={detail.check.blocking ? "danger" : "ok"}>{detail.check.blocking ? `${detail.check.blocking} blocking` : "No blocking findings"}</StatusBadge>
                    : <StatusBadge tone="warn">Out of date</StatusBadge>) : <StatusBadge tone="warn">Not run</StatusBadge>}
                </header>
                <div className="stack" style={{ padding: 12 }}>
                  {detail.check?.findings.length ? detail.check.findings.map((f) => <FindingCard key={f.id} f={f} />)
                    : <p className="sub">{detail.check ? "All rule checks passed for this draft." : "No check has run on this draft yet."}</p>}
                  {detail.check && <Checklist versionId={detail.version.id} />}
                  <Link className="hint" to={`/versions/${detail.version.id}/trace`}>See where every element comes from</Link>
                </div>
              </section>

              <section className="panel decision">
                <header><h3>Decision</h3></header>
                <div className="stack" style={{ padding: 14 }}>
                  {sealed && sealed.item === selectedId ? (
                    <div className="seal" role="status">
                      <div className="seal-mark"><HashGlyph hash={sealed.hash} size={30} stamp /></div>
                      <div>
                        <strong>{sealed.outcome === "approved" ? "Approved and sealed" : "Rejected and sealed"}</strong>
                        <p className="sub">Audit entry #{sealed.number}</p>
                        <Hash value={sealed.hash} n={16} />
                        <p><Link to={`/audit?focus=${sealed.number}`}>See it in the audit trail</Link></p>
                        {items.some((i) => i.status === "pending" && i.id !== selectedId) && <Button small onClick={advance}>Next label<ArrowRight size={14} aria-hidden /></Button>}
                      </div>
                    </div>
                  ) : itemDone && detail.decision ? (
                    <div className="stack" style={{ gap: 4 }}>
                      <StatusBadge tone={detail.decision.outcome === "approved" ? "ok" : "danger"}>{detail.decision.outcome === "approved" ? "Approved" : "Rejected"}</StatusBadge>
                      <p>{detail.decision.signature_meaning}</p>
                      {detail.decision.comment && <p className="sub">“{detail.decision.comment}”</p>}
                      <p className="sub"><Clock3 size={13} aria-hidden /> {localTime(detail.decision.decided_at)}</p>
                      {detail.status === "rejected" && can(me?.role, "labeling_engineer") && (
                        <Button small variant="primary" onClick={() => setFixing(true)}><Wrench size={14} aria-hidden />Fix and send again</Button>
                      )}
                    </div>
                  ) : !canDecide ? <p className="sub">Your role can read this review but not decide it.</p>
                    : detail.check && !detail.check.current ? <p className="sub">The check is out of date. Run the check again before deciding.</p>
                    : (
                      <>
                        <p className="sub">You approve the label wording. The software only checks it.</p>
                        {pendingBlocking > 0 && <p className="sub">This draft has blocking findings, so it cannot be approved. You can reject it with a reason.</p>}
                        <div className="row">
                          <Button variant="primary" disabled={pendingBlocking > 0 || !detail.check} onClick={() => setDialog("approve")}><CheckCircle2 size={16} aria-hidden />Approve</Button>
                          <Button variant="danger" onClick={() => setDialog("reject")}><XOctagon size={16} aria-hidden />Reject</Button>
                        </div>
                      </>
                    )}
                </div>
              </section>
            </>
          )}
        </aside>
      </div>

      <FixDialog versionId={fixing ? detail?.version.id ?? null : null} onClose={() => setFixing(false)}
        label={detail ? `${detail.label.market} · ${detail.label.language}` : ""}
        onApplied={async (r) => {
          if (r.check.blocking) return;      // still blocked: keep fixing before it goes back to the reviewer
          await post(`/reviews/${id}/items`, { label_version_id: r.version_id });
          toast.ok("Sent back for review.");
        }} />
      <SignDialog open={dialog === "approve"} onOpenChange={(o) => !o && setDialog(null)} title="Approve this label"
        summary={detail ? <>{detail.label.market} · {detail.label.language} · {packagingLabel(detail.label.packaging_level)}, version {detail.version.version_no}. Your signature is recorded in the audit trail.</> : null}
        confirmLabel="Approve and sign" meanings={[DECISION_MEANINGS[0]]} onSign={(v) => sign("approved")(v)} />
      <SignDialog open={dialog === "reject"} onOpenChange={(o) => !o && setDialog(null)} title="Reject this label" danger commentRequired
        summary="A rejected label goes back for a new draft. Say what needs fixing." confirmLabel="Reject and sign" meanings={[DECISION_MEANINGS[1]]} onSign={(v) => sign("rejected")(v)} />
      <SignDialog open={dialog === "release"} onOpenChange={(o) => !o && setDialog(null)} title="Release this package" withComment={false}
        summary={`${plural(total, "approved label")} will be sealed into one signed package. This cannot be undone.`}
        confirmLabel="Release and sign" meanings={["Released for distribution"]}
        onSign={async () => { const out = await release.mutateAsync(undefined); setDialog(null); toast.ok("Package released."); nav(`/releases/${out.id}`); }} />
    </div>
  );
}
