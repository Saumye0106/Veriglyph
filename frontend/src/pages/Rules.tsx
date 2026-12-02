import { Fragment, useState } from "react";
import { useAuth } from "../lib/auth";
import { useToast } from "../lib/toast";
import { post, useAct, useProposals, useRuleHistory, useRules } from "../lib/queries";
import { Button, EmptyState, ErrorNote, Skeleton, StatusBadge, Time } from "../components/ui";
import { SignDialog } from "../components/SignDialog";
import { ApiError } from "../api/client";
import type { RuleProposal, VersionResult } from "../api/types";

const SEVERITIES = ["critical", "major", "minor", "info"];
const EDITORS = ["admin", "regulatory"];
const sevWord = (s: string) => (s === "critical" || s === "major" ? `${s} (blocks release)` : s);

function History({ code, canEdit }: { code: string; canEdit: boolean }) {
  const h = useRuleHistory(code);
  const toast = useToast();
  const [picked, setPicked] = useState("");
  const [reason, setReason] = useState("");
  const [from, setFrom] = useState(() => { const d = new Date(Date.now() + 60_000); return new Date(d.getTime() - d.getTimezoneOffset() * 60_000).toISOString().slice(0, 16); })   // a datetime-local input wants local time, not UTC;
  const [error, setError] = useState<string | null>(null);
  const current = h.data?.versions.find((v) => v.in_force);
  const severity = picked || current?.severity || "critical";     // starts at what is in force, so nothing changes by accident
  const send = useAct(
    () => post<VersionResult>(`/rules/${encodeURIComponent(code)}/versions`, { severity, reason, effective_from: new Date(from).toISOString() }),
    [["rules"], ["rule", code], ["rule-proposals"]],
  );
  const submit = async (e: React.FormEvent) => {
    e.preventDefault(); setError(null);
    try {
      const out = await send.mutateAsync(undefined);
      toast.ok(out.proposal_id ? "Sent for approval. A second person has to approve a weaker rule." : "New version created.");
      setReason("");
    } catch (err) { setError(err instanceof ApiError ? err.message : "Could not save. Try again."); }
  };
  if (h.isLoading) return <Skeleton h={80} />;
  if (h.error) return <ErrorNote error={h.error} />;
  return (
    <div className="stack" style={{ gap: 14, padding: "12px 16px" }}>
      <ol className="stack" style={{ gap: 6, margin: 0, paddingLeft: 18 }} aria-label={`Versions of ${code}`}>
        {h.data?.versions.map((v) => (
          <li key={v.id}>
            Version {v.version_no}, {sevWord(v.severity)}. From <Time ts={v.effective_from} />{v.effective_to && <> to <Time ts={v.effective_to} /></>}
            {v.in_force && <> <StatusBadge tone="ok">in force</StatusBadge></>}
            {v.citation_doc && <div className="sub">{v.citation_doc}{v.citation_clause ? `, ${v.citation_clause}` : ""}</div>}
          </li>
        ))}
      </ol>
      {canEdit && (
        <form onSubmit={submit} className="stack" style={{ gap: 10, maxWidth: 520 }}>
          <strong>New version</strong>
          <div className="field">
            <label htmlFor={`sev-${code}`}>Severity</label>
            <select id={`sev-${code}`} className="input" value={severity} onChange={(e) => setPicked(e.target.value)}>
              {SEVERITIES.map((s) => <option key={s} value={s}>{sevWord(s)}</option>)}
            </select>
            {current && SEVERITIES.indexOf(severity) > SEVERITIES.indexOf(current.severity) &&
              <span className="hint">This lowers the severity, so a second person must approve it before it applies.</span>}
          </div>
          <div className="field">
            <label htmlFor={`from-${code}`}>Starts</label>
            <input id={`from-${code}`} type="datetime-local" className="input" value={from} onChange={(e) => setFrom(e.target.value)} required />
          </div>
          <div className="field">
            <label htmlFor={`why-${code}`}>Reason (required)</label>
            <textarea id={`why-${code}`} className="textarea" rows={2} value={reason} minLength={3} required onChange={(e) => setReason(e.target.value)} />
          </div>
          {error && <div role="alert" className="hint" style={{ color: "var(--danger)" }}>{error}</div>}
          <div><Button variant="primary" type="submit" loading={send.isPending}>Save version</Button></div>
        </form>
      )}
    </div>
  );
}

function Proposals({ canDecide, meId }: { canDecide: boolean; meId: string }) {
  const q = useProposals();
  const toast = useToast();
  const [target, setTarget] = useState<{ p: RuleProposal; outcome: "approved" | "rejected" } | null>(null);
  const decide = useAct(
    (a: { id: string; outcome: string; comment: string }) =>
      post(`/rules/proposals/${a.id}/decision`, { outcome: a.outcome, comment: a.comment || null }),
    [["rules"], ["rule"], ["rule-proposals"]],
  );
  const pending = (q.data ?? []).filter((p) => p.status === "pending");
  if (!pending.length) return null;
  return (
    <section className="panel" style={{ marginBottom: 20 }} aria-label="Waiting for a second person">
      <header><h2>Waiting for a second person ({pending.length})</h2></header>
      <ul className="stack" style={{ gap: 0, margin: 0, padding: 0, listStyle: "none" }}>
        {pending.map((p) => (
          <li key={p.id} className="row wrap" style={{ gap: 12, padding: "12px 16px", borderTop: "1px solid var(--border)", justifyContent: "space-between" }}>
            <div>
              <code>{p.code}</code> would become <strong>{sevWord(p.severity)}</strong>
              <div className="sub">{p.reason}</div>
            </div>
            {canDecide && p.proposed_by !== meId ? (
              <div className="row" style={{ gap: 8 }}>
                <Button small onClick={() => setTarget({ p, outcome: "rejected" })}>Reject</Button>
                <Button small variant="primary" onClick={() => setTarget({ p, outcome: "approved" })}>Approve</Button>
              </div>
            ) : <span className="hint">{p.proposed_by === meId ? "You proposed this, so someone else decides." : "Needs an administrator or regulatory user."}</span>}
          </li>
        ))}
      </ul>
      {target && (
        <SignDialog open onOpenChange={(o) => !o && setTarget(null)} danger={target.outcome === "rejected"}
          commentRequired={target.outcome === "rejected"} title={target.outcome === "approved" ? "Approve this change" : "Reject this change"}
          summary={<>{target.p.code} to {sevWord(target.p.severity)}. Your signature is recorded in the audit trail.</>}
          confirmLabel={target.outcome === "approved" ? "Approve and sign" : "Reject and sign"}
          meanings={[target.outcome === "approved" ? "Reviewed and approved a lower severity" : "Reviewed and rejected a lower severity"]}
          onSign={async (v) => {
            await decide.mutateAsync({ id: target.p.id, outcome: target.outcome, comment: v.comment });
            toast.ok(target.outcome === "approved" ? "Approved. The new version is in place." : "Rejected. Nothing changed.");
            setTarget(null);
          }} />
      )}
    </section>
  );
}

export function RulesPage() {
  const { me } = useAuth();
  const rules = useRules();
  const [open, setOpen] = useState<string | null>(null);
  const canEdit = !!me && EDITORS.includes(me.role);
  return (
    <div className="page">
      <div className="pagehead" data-folio="RULES">
        <div><h1>Rule base</h1><p className="sub">The rules every label is checked against. A change never edits a version: it adds a new one, and checks made earlier show as out of date.</p></div>
      </div>
      {me && <Proposals canDecide={canEdit} meId={me.id} />}
      {rules.isLoading && <Skeleton h={240} />}
      {rules.error && <ErrorNote error={rules.error} />}
      {rules.data && !rules.data.length && <EmptyState title="No rules yet">Run the rule sync to add the hard checks.</EmptyState>}
      {!!rules.data?.length && (
        <div className="panel tablewrap">
          <table className="table">
            <thead><tr><th>Rule</th><th>Kind</th><th>Severity now</th><th>Versions</th><th /></tr></thead>
            <tbody>
              {rules.data.map((r) => (
                <Fragment key={r.code}>
                  <tr>
                    <td><code>{r.code}</code><div className="sub">{r.title}</div></td>
                    <td>{r.kind === "hard" ? "Hard check" : "Wording check"}</td>
                    <td>{r.current ? sevWord(r.current.severity) : "none in force"}</td>
                    <td className="num">{r.versions}</td>
                    <td><Button small variant="ghost" aria-expanded={open === r.code} onClick={() => setOpen(open === r.code ? null : r.code)}>{open === r.code ? "Hide" : "Versions"}</Button></td>
                  </tr>
                  {open === r.code && <tr><td colSpan={5} style={{ padding: 0 }}><History code={r.code} canEdit={canEdit} /></td></tr>}
                </Fragment>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
