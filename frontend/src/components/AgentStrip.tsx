import { useState } from "react";
import { Wand2 } from "lucide-react";
import { post, useAct, useActivity } from "../lib/queries";
import { useToast } from "../lib/toast";
import { Button, OriginChip, Skeleton, Time } from "./ui";
import { plural, shortHash } from "../lib/format";
import type { BulkFixResult } from "../api/types";

/** What each agent did for this change, in plain words, with the action that follows from it. */
export function AgentStrip({ changeId, canFix, refresh }: { changeId: string; canFix: boolean; refresh: string[][] }) {
  const q = useActivity(changeId);
  const toast = useToast();
  const [busy, setBusy] = useState<string | null>(null);
  const act = useAct(async () => {
    const total = { fixed: 0, still_blocking: 0, needs_person: 0, remaining: 0 };
    for (;;) {
      const r = await post<BulkFixResult>(`/changes/${changeId}/fixes/apply`, undefined, { limit: 50 });
      total.fixed += r.fixed; total.still_blocking += r.still_blocking; total.needs_person = r.needs_person; total.remaining = r.remaining;
      setBusy(`Corrected ${(total.fixed + total.still_blocking).toLocaleString()} drafts${r.remaining ? `, ${r.remaining.toLocaleString()} to go` : ""}`);
      if (r.remaining === 0 || r.fixed + r.still_blocking === 0) break;
    }
    return total;
  }, refresh);

  if (q.isLoading) return <Skeleton h={120} />;
  const a = q.data;
  if (!a) return null;
  const blocked = a.blocked_drafts;

  function fix() {
    act.mutate(undefined, {
      onSuccess: (t) => {
        setBusy(null);
        toast.ok(`Corrected ${plural(t.fixed, "draft")} automatically${t.still_blocking ? `; ${t.still_blocking.toLocaleString()} still blocked` : ""}${t.needs_person ? `; ${t.needs_person.toLocaleString()} left for a person` : ""}.`);
      },
      onError: (e) => { setBusy(null); toast.fail(e); },
    });
  }

  return (
    <section className="agents" aria-label="What the software did">
      <div className="agentcard">
        <header><OriginChip origin="agent" agent={1} /><span className="hint">finds the labels</span></header>
        {a.agent1 ? (
          <>
            <p><strong className="num">{a.agent1.labels.toLocaleString()}</strong> labels show the changed detail.</p>
            <p className="hint">Ran <Time ts={a.agent1.ran_at} />. It follows the links in the database, so the same change always gives the same list.</p>
          </>
        ) : <p className="hint">Has not run yet. It lists every label that shows the changed detail.</p>}
      </div>
      <div className="agentcard">
        <header><OriginChip origin="agent" agent={2} /><span className="hint">checks each draft</span></header>
        {a.agent2 ? (
          <>
            <p><strong className="num">{a.agent2.labels_checked.toLocaleString()}</strong> of {a.progress.impacted.toLocaleString()} drafts checked, <strong className="num">{a.agent2.blocking.toLocaleString()}</strong> blocked.</p>
            <p className="hint">Last run <Time ts={a.agent2.last_run_at} />, {plural(a.agent2.runs, "check run")}. Rule base <span className="mono">{a.agent2.rule_base_hash ? shortHash(a.agent2.rule_base_hash) : "none"}</span>. Ten fixed checks. Checks on the meaning of wording are not built yet.</p>
          </>
        ) : <p className="hint">Waiting for a labeling engineer to prepare drafts. It runs ten fixed checks on each one against the product record and approved wording.</p>}
        {canFix && a.fixable_drafts > 0 && (
          <Button small variant="primary" loading={act.isPending} onClick={fix}>
            <Wand2 size={14} aria-hidden />{busy ?? `Fix what can be fixed automatically (${plural(a.fixable_drafts, "draft")})`}
          </Button>
        )}
        {canFix && blocked > 0 && a.fixable_drafts === 0 && <p className="hint">{plural(blocked, "blocked draft")} need your edit, for example a date. Use Fix on the row.</p>}
        {!canFix && blocked > 0 && <p className="hint">{plural(blocked, "draft")} blocked. A labeling engineer can apply the proposed fixes.</p>}
      </div>
    </section>
  );
}
