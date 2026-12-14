import { useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, Ban, FilePlus2, ListChecks, PackageCheck, Search, Undo2, Wrench } from "lucide-react";
import { api } from "../api/client";
import type { DraftSummary, ImpactPage, ImpactRow, Stage } from "../api/types";
import { useAuth } from "../lib/auth";
import { useToast } from "../lib/toast";
import { CHANGE_STATE_KEYS, fetchDraftVersionIds, post, useAct, useChange, useDismissed, useImpact, useImpactIds, useLabelField, useProgress, useReviewsFor } from "../lib/queries";
import { Button, EmptyState, ErrorNote, OriginChip, Skeleton, StatusBadge, Time, stageTone, stageWord } from "../components/ui";
import { FieldLegend, LabelFieldView } from "../components/LabelField";
import { PipelineRail } from "../components/PipelineRail";
import { FixDialog } from "../components/FixDialog";
import { DismissDialog } from "../components/DismissDialog";
import { AgentStrip } from "../components/AgentStrip";
import { can, changeTitle, packagingLabel, plural } from "../lib/format";
import { changeTone, changeWord } from "./Inbox";

const STAGES: Stage[] = ["not_drafted", "drafted", "blocking", "in_review", "approved", "released", "rejected"];

export function ChangeDetail() {
  const { id = "" } = useParams();
  const navigate = useNavigate();
  const { me } = useAuth();
  const toast = useToast();
  const qc = useQueryClient();
  const change = useChange(id);
  const analyzed = !!change.data && change.data.status !== "received";
  const progress = useProgress(id, analyzed);
  const ids = useImpactIds(id, analyzed);
  const field = useLabelField();
  const reviews = useReviewsFor(id);
  const [filters, setFilters] = useState<{ market?: string; language?: string; stage?: string }>({});
  const impact = useImpact(id, filters, analyzed);
  const [prep, setPrep] = useState<string | null>(null);
  const [fixing, setFixing] = useState<ImpactRow | null>(null);
  const [dismissing, setDismissing] = useState<ImpactRow | null>(null);
  const dismissed = useDismissed(id, analyzed);

  // Colour the field by stage when the change is small enough to fetch every row at once.
  const small = (progress.data?.impacted ?? 0) > 0 && (progress.data?.impacted ?? 0) <= 1000;
  const stageRows = useQuery({
    queryKey: ["impact-stages", id, progress.data],
    enabled: analyzed && small,
    queryFn: () => api<ImpactPage>(`/changes/${id}/impact`, { params: { limit: 1000 } }),
  });
  const stages = useMemo(() => new Map<string, Stage>((stageRows.data?.items ?? []).map((r) => [r.label_id, r.stage])), [stageRows.data]);

  const refresh = CHANGE_STATE_KEYS;
  const analyze = useAct(() => post(`/changes/${id}/impact`), refresh);
  const restore = useAct((impactId: string) => post(`/changes/${id}/impact/${impactId}/restore`), [...refresh, ["dismissed"]]);
  const open = useAct(async () => post<{ id: string }>("/reviews", { change_event_id: id, label_version_ids: await fetchDraftVersionIds(id) }), refresh);

  async function prepare() {
    if (prep !== null) return;      // a second click before the first reply would start a second loop
    setPrep("Preparing corrected drafts…");
    try {
      let made = 0, corrected = 0, needsPerson = 0;
      for (;;) {
        const r = await post<DraftSummary>(`/changes/${id}/drafts`, undefined, { limit: 50 });
        made += r.created;
        corrected += r.corrected;
        needsPerson += r.needs_person;
        setPrep(`Prepared ${made.toLocaleString()} ${made === 1 ? "draft" : "drafts"}${r.remaining ? `, ${r.remaining.toLocaleString()} to go` : ""}`);
        if (r.remaining === 0 || r.created === 0) break;
      }
      toast.ok(made === 0 ? "Every impacted label already has a draft." : `${corrected} corrected automatically, ${needsPerson} ${needsPerson === 1 ? "needs" : "need"} your edit.`);
    } catch (e) { toast.fail(e); }
    finally {
      setPrep(null);
      await Promise.all([...refresh, ["chain-head"], ["audit"]].map((k) => qc.invalidateQueries({ queryKey: k })));
    }
  }

  if (change.isLoading) return <div className="stack"><Skeleton h={32} w={320} /><Skeleton h={80} /><Skeleton h={300} /></div>;
  if (change.isError || !change.data) return <ErrorNote error={change.error} />;
  const c = change.data;
  const p = progress.data;
  const review = reviews.data?.[0];
  const notDrafted = (p?.impacted ?? 0) - (p?.drafted ?? 0);
  const readyForReview = !!p && p.impacted > 0 && p.drafted === p.impacted && p.blocking === 0 && p.in_review + p.approved + p.released + p.rejected === 0;
  // taking a label out of a change is for regulatory and admin, and only until a review exists
  const canDismiss = can(me?.role, "admin", "regulatory") && reviews.isSuccess && !review;
  const rows = impact.data?.pages.flatMap((pg) => pg.items) ?? [];
  const total = impact.data?.pages[0]?.total ?? 0;

  return (
    <div className="stack" style={{ gap: 20 }}>
      <div className="pagehead" data-folio="CHANGE" style={{ marginBottom: 0 }}>
        <div>
          <div className="row wrap"><h1>{changeTitle(c.type)}</h1><StatusBadge tone={changeTone(c.status)}>{changeWord(c.status)}</StatusBadge></div>
          <p className="sub"><span className="mono">{c.source_system}</span> <span className="mono">{analyzed && p ? `${c.source_record_id} · ${plural(p.impacted, "label")}` : c.source_record_id}</span> · received <Time ts={c.received_at} /></p>
        </div>
        <div className="row wrap">
          {!analyzed && can(me?.role, "admin", "regulatory", "labeling_engineer", "qa_reviewer") && (
            <Button variant="primary" loading={analyze.isPending} onClick={() => analyze.mutate(undefined, { onSuccess: () => toast.ok("Affected labels found."), onError: toast.fail })}><Search size={16} aria-hidden />Find affected labels</Button>
          )}
          {analyzed && notDrafted > 0 && can(me?.role, "labeling_engineer") && (
            <Button variant="primary" loading={!!prep} onClick={prepare}><FilePlus2 size={16} aria-hidden />{prep ?? `Prepare ${plural(notDrafted, "corrected draft")}`}</Button>
          )}
          {readyForReview && !review && can(me?.role, "admin", "regulatory", "labeling_engineer") && (
            <Button variant="primary" loading={open.isPending} onClick={() => open.mutate(undefined, { onSuccess: (r) => { toast.ok("Review opened."); navigate(`/reviews/${r.id}`); }, onError: toast.fail })}><ListChecks size={16} aria-hidden />Open review</Button>
          )}
          {review && <Button variant={review.release_id ? "secondary" : "primary"} onClick={() => navigate(`/reviews/${review.id}`)}><ListChecks size={16} aria-hidden />Go to review<ArrowRight size={15} aria-hidden /></Button>}
          {review?.release_id && <Button variant="primary" onClick={() => navigate(`/releases/${review.release_id}`)}><PackageCheck size={16} aria-hidden />View release</Button>}
        </div>
      </div>

      <PipelineRail change={c} progress={p} role={me?.role} />
      {analyzed && p && p.blocking > 0 && p.drafted === p.impacted && !review && (
        <p className="notice" role="status">
          {plural(p.blocking, "draft")} can{p.blocking === 1 ? "" : "not"} go to review yet: the software found {p.blocking === 1 ? "a problem" : "problems"} only a person can settle, such as a date or a barcode number.{" "}
          {can(me?.role, "labeling_engineer")
            ? "Edit each blocked label in the table below. Review opens when none are blocked."
            : "A labeling engineer edits them first. There is nothing for you to review until then."}
          {canDismiss && " If a label does not belong in this change, mark it not affected in the table below."}
        </p>
      )}
      {analyzed && <AgentStrip changeId={id} canFix={can(me?.role, "labeling_engineer")} refresh={refresh} />}

      <section className="panel proof" aria-labelledby="field-h">
        <header><h2 id="field-h">Labels this change affects</h2><span className="hint">All {field.data ? field.data.ids.length.toLocaleString() : "…"} labels, grouped by market</span></header>
        <div className="body">
          {analyzed && p && (
            <div className="bignum" aria-live="polite">
              <span className="n num">{p.impacted.toLocaleString()}</span>
              <span>of {field.data ? field.data.ids.length.toLocaleString() : "…"} labels need action
                {field.data && field.data.ids.length > 0 && <span className="hint"> ({((p.impacted / field.data.ids.length) * 100).toFixed(p.impacted / field.data.ids.length < 0.01 ? 2 : 1)}%). The rest are untouched and need no review.</span>}
              </span>
            </div>
          )}
          {analyzed && p && <p className="hint" style={{ marginTop: -4, marginBottom: 12 }}>Labels whose approved version links to the changed item.</p>}
          {!analyzed && <p className="hint" style={{ marginBottom: 12 }}>Find the affected labels to light up every label this change reaches.</p>}
          {field.isLoading ? <Skeleton h={260} /> : field.data ? (
            <>
              <LabelFieldView field={field.data} impacted={ids.data?.label_ids ?? []} stages={small ? stages : undefined} market={filters.market} onPickMarket={(m) => setFilters((f) => ({ ...f, market: m }))} />
              <FieldLegend withStages={small} />
            </>
          ) : <ErrorNote error={field.error} />}
        </div>
      </section>

      <section className="panel" aria-labelledby="what-h">
        <header><h2 id="what-h">What changed in the source</h2><span className="hint">{plural(c.payload.changed.length, "field")}</span></header>
        <div className="tablewrap">
          <table className="table">
            <thead><tr><th>Object</th><th>Key</th><th>Before</th><th>After</th></tr></thead>
            <tbody>
              {c.payload.changed.map((o) => (
                <tr key={o.id}>
                  <td>{o.object_type.replaceAll("_", " ")}</td><td className="mono">{o.key}</td>
                  <td><span className="diffval del"><span aria-hidden>−</span><span className="sr-only">removed </span>{String(JSON.stringify(o.old) ?? "")}</span></td>
                  <td><span className="diffval add"><span aria-hidden>+</span><span className="sr-only">added </span>{String(JSON.stringify(o.new) ?? "")}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {analyzed && (
        <section className="panel" aria-labelledby="imp-h">
          <header>
            <h2 id="imp-h">Labels to update</h2>
            <div className="row wrap">
              <select className="select" style={{ width: "auto", minHeight: 32 }} aria-label="Filter by market" value={filters.market ?? ""} onChange={(e) => setFilters((f) => ({ ...f, market: e.target.value || undefined }))}>
                <option value="">All markets</option>{field.data?.markets.map((m) => <option key={m}>{m}</option>)}
              </select>
              <select className="select" style={{ width: "auto", minHeight: 32 }} aria-label="Filter by language" value={filters.language ?? ""} onChange={(e) => setFilters((f) => ({ ...f, language: e.target.value || undefined }))}>
                <option value="">All languages</option>{field.data?.languages.map((m) => <option key={m}>{m}</option>)}
              </select>
              <select className="select" style={{ width: "auto", minHeight: 32 }} aria-label="Filter by stage" value={filters.stage ?? ""} onChange={(e) => setFilters((f) => ({ ...f, stage: e.target.value || undefined }))}>
                <option value="">Any stage</option>{STAGES.map((s) => <option key={s} value={s}>{stageWord(s)}</option>)}
              </select>
            </div>
          </header>
          {impact.isLoading ? <div className="body stack">{[0, 1, 2].map((i) => <Skeleton key={i} h={20} />)}</div> : impact.error ? <ErrorNote error={impact.error} /> : rows.length === 0 ? (
            <EmptyState title="No labels match">{Object.values(filters).some(Boolean) ? "Change the filters to see more."
              : (dismissed.data?.length ?? 0) > 0 ? `All ${dismissed.data!.length} affected labels were marked not affected, so there is nothing to review. Put one back below to continue.`
              : "This change reaches no labels."}</EmptyState>
          ) : <ImpactTable rows={rows} onFix={can(me?.role, "labeling_engineer") ? setFixing : undefined} onDismiss={canDismiss ? setDismissing : undefined} />}
          <div className="body row" style={{ justifyContent: "space-between", borderTop: "1px solid var(--border)" }}>
            <span className="hint num">Showing {rows.length.toLocaleString()} of {total.toLocaleString()}</span>
            {impact.hasNextPage && <Button small loading={impact.isFetchingNextPage} onClick={() => impact.fetchNextPage()}>Load more</Button>}
          </div>
        </section>
      )}
      {dismissed.isError && <ErrorNote error={dismissed.error} />}
      {(dismissed.data?.length ?? 0) > 0 && (
        <section className="panel" aria-labelledby="dis-h">
          <header><h2 id="dis-h">Marked not affected</h2><span className="hint">{plural(dismissed.data!.length, "label")} left out of this change</span></header>
          <div className="tablewrap">
            <table className="table">
              <thead><tr><th>Market</th><th>Language</th><th>Level</th><th>Reason</th><th>By</th><th>When</th><th><span className="sr-only">Actions</span></th></tr></thead>
              <tbody>
                {dismissed.data!.map((d) => (
                  <tr key={d.id}>
                    <td><strong>{d.market}</strong></td><td className="mono">{d.language}</td><td>{packagingLabel(d.packaging_level)}</td>
                    <td style={{ maxWidth: 420 }}>{d.reason ?? <span className="hint">No reason recorded</span>}</td>
                    <td>{d.by ?? "—"}</td><td>{d.occurred_at ? <Time ts={d.occurred_at} /> : "—"}</td>
                    <td>{canDismiss && <Button small loading={restore.isPending && restore.variables === d.id} onClick={() => restore.mutate(d.id, { onError: toast.fail })}><Undo2 size={14} aria-hidden />Put back</Button>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
      <DismissDialog changeId={id} impactId={dismissing?.id ?? null} onClose={() => setDismissing(null)}
        label={dismissing ? `${dismissing.market} · ${dismissing.language} · ${packagingLabel(dismissing.packaging_level)}` : ""} />
      <FixDialog versionId={fixing?.work?.version_id ?? null} onClose={() => setFixing(null)}
        label={fixing ? `${fixing.market} · ${fixing.language} · ${packagingLabel(fixing.packaging_level)}` : ""} />
      <p className="hint"><Link to="/changes">Back to all changes</Link></p>
    </div>
  );
}

function ImpactTable({ rows, onFix, onDismiss }: { rows: ImpactRow[]; onFix?: (r: ImpactRow) => void; onDismiss?: (r: ImpactRow) => void }) {
  return (
    <div className="tablewrap">
      <table className="table">
        <thead><tr><th>Market</th><th>Language</th><th>Level</th><th>Action and reason</th><th>Found by</th><th>Stage</th><th>Draft</th><th><span className="sr-only">Actions</span></th></tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id}>
              <td><strong>{r.market}</strong></td><td className="mono">{r.language}</td><td>{packagingLabel(r.packaging_level)}</td>
              <td style={{ maxWidth: 420 }}><div>{r.required_action}</div><div className="hint">{r.reason}</div></td>
              <td><OriginChip origin="agent" agent={1} /></td>
              <td><StatusBadge tone={stageTone(r.stage)}>{stageWord(r.stage)}</StatusBadge></td>
              <td className="num">{r.work ? <>v{r.work.version_no}{r.work.findings !== null && <span className="hint"> · {r.work.findings === 0 ? "no findings" : plural(r.work.findings, "finding")}</span>}</> : <span className="hint">None</span>}</td>
              <td><div className="row">{onFix && r.work && r.stage === "blocking" && <Button small onClick={() => onFix(r)}><Wrench size={14} aria-hidden />Fix</Button>}
                {onDismiss && <Button small variant="ghost" onClick={() => onDismiss(r)}><Ban size={14} aria-hidden />Not affected</Button>}</div></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
