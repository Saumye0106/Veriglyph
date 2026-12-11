import { useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Link2, Link2Off, ShieldCheck } from "lucide-react";
import { useAudit, useVerifyChain } from "../lib/queries";
import { Button, EmptyState, ErrorNote, Hash, Skeleton, StatusBadge, Time } from "../components/ui";
import { plural } from "../lib/format";
import { Term } from "../components/Term";

const ACTIONS = ["", "auth.login", "auth.reauth", "impact.computed", "label_version.created", "check.completed", "review.opened", "decision.made", "review.status_changed", "release.created"];
const OBJECTS = ["", "label_version", "review_request", "review_item", "decision", "release_package", "rule_version"];

export function AuditPage() {
  const [sp] = useSearchParams();
  const focus = Number(sp.get("focus")) || null;
  const [action, setAction] = useState("");
  const [objectType, setObjectType] = useState("");
  const q = useAudit({ action: action || undefined, object_type: objectType || undefined });
  const verify = useVerifyChain();
  const rows = useMemo(() => q.data?.pages.flatMap((p) => p.items) ?? [], [q.data]);
  const unfiltered = !action && !objectType;

  return (
    <div className="page">
      <div className="pagehead" data-folio="AUDIT">
        <div><h1>Audit trail</h1><p className="sub">Every entry carries the <Term id="hash">fingerprint</Term> of the one before it. Change any past entry and every fingerprint after it stops matching.</p></div>
        <div className="row">
          {verify.data && (verify.data.ok ? <StatusBadge tone="ok">Record intact, {plural(verify.data.checked, "entry", "entries")} checked</StatusBadge>
            : <StatusBadge tone="danger">Broken at entry {verify.data.broken_at}</StatusBadge>)}
          {verify.error && <StatusBadge tone="danger">Could not verify</StatusBadge>}
          <Button variant="primary" loading={verify.isPending} onClick={() => verify.mutate()}><ShieldCheck size={16} aria-hidden />Check the record now</Button>
        </div>
      </div>
      <div className="row wrap" style={{ marginBottom: 12 }}>
        <label className="sr-only" htmlFor="fa">Action</label>
        <select id="fa" className="input" style={{ width: 200 }} value={action} onChange={(e) => setAction(e.target.value)}>{ACTIONS.map((a) => <option key={a} value={a}>{a || "All actions"}</option>)}</select>
        <label className="sr-only" htmlFor="fo">Object</label>
        <select id="fo" className="input" style={{ width: 200 }} value={objectType} onChange={(e) => setObjectType(e.target.value)}>{OBJECTS.map((a) => <option key={a} value={a}>{a || "All objects"}</option>)}</select>
        {!unfiltered && <span className="hint">Filtered lists skip entries, so links between neighbours are not shown.</span>}
      </div>
      {q.isLoading && <Skeleton h={300} />}
      {q.error && <ErrorNote error={q.error} />}
      {!q.isLoading && !q.error && !rows.length && <EmptyState title="No entries">Nothing matches these filters.</EmptyState>}
      {rows.length > 0 && (
        <div className="panel tablewrap">
          <table className="table">
            <thead><tr><th>#</th><th>When</th><th>Action</th><th>Object</th><th>Entry hash</th><th>Previous hash</th></tr></thead>
            <tbody>
              {rows.map((e, i) => {
                const next = rows[i + 1];
                const linked = unfiltered && next ? next.hash === e.prev_hash : null;
                return (
                  <tr key={e.id} className={e.id === focus ? "focus-row" : ""} aria-current={e.id === focus}>
                    <td className="num">{e.id}</td>
                    <td><Time ts={e.occurred_at} /></td>
                    <td><code>{e.action}</code>{e.reason && <div className="sub">{e.reason}</div>}</td>
                    <td><code>{e.object_type}</code> <span className="sub">{e.object_id.slice(0, 8)}</span></td>
                    <td><Hash value={e.hash} n={12} /></td>
                    <td><span className="row" style={{ gap: 6 }}>{linked === true && <Link2 size={14} color="var(--ok)" aria-label="Matches the entry before it" />}{linked === false && <Link2Off size={14} color="var(--danger)" aria-label="Does not match" />}<Hash value={e.prev_hash} n={12} /></span></td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      {q.hasNextPage && <div className="row" style={{ justifyContent: "center", marginTop: 16 }}><Button loading={q.isFetchingNextPage} onClick={() => q.fetchNextPage()}>Load older entries</Button></div>}
    </div>
  );
}
