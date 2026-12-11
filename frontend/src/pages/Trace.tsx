import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Download, FileJson } from "lucide-react";
import { saveFile } from "../api/client";
import { useTrace } from "../lib/queries";
import { useToast } from "../lib/toast";
import { Button, ErrorNote, Hash, SeverityTag, Skeleton, StatusBadge } from "../components/ui";
import { changeTitle, localTime } from "../lib/format";
import type { TraceSource } from "../api/types";

function Source({ s }: { s: TraceSource }) {
  const text = s.type === "product_field" ? `${s.name} = ${s.value}${s.system ? ` (${s.system} ${s.record})` : ""}`
    : s.type === "rule" ? `${s.name} v${s.version}${s.citation ? `, ${s.citation}` : ""}`
    : `${s.name} v${s.version}${s.status ? ` [${s.status}]` : ""}`;
  const kind = { product_field: "Product data", rule: "Rule", approved_text: "Approved text" }[s.type];
  return <div className="hint"><strong>{kind}</strong> {text}{s.type === "product_field" && s.current === false ? " (superseded)" : ""}</div>;
}

/** Everything behind one label version: where each element comes from, what the checks found, who approved it. */
export function TracePage() {
  const { id = "" } = useParams();
  const q = useTrace(id);
  const toast = useToast();
  const [busy, setBusy] = useState<string | null>(null);
  const save = (kind: "export" | "export.pdf", name: string) => {
    setBusy(kind);
    saveFile(`/label-versions/${id}/${kind}`, name).catch((e) => toast.fail(e)).finally(() => setBusy(null));
  };
  if (q.isLoading) return <div className="page"><Skeleton h={28} w={300} /><Skeleton h={300} /></div>;
  if (q.error || !q.data) return <div className="page"><ErrorNote error={q.error} /></div>;
  const t = q.data, v = t.version;
  const pct = Math.round(t.completeness.ratio * 100);
  return (
    <div className="stack" style={{ gap: 20 }}>
      <div className="pagehead" data-folio="TRACE" style={{ marginBottom: 0 }}>
        <div>
          <h1>Trace for version {v.version_no}</h1>
          <p className="sub">{v.market} · {v.language} · written by {v.author} on {localTime(v.created_at)} <StatusBadge tone="pending">{v.state}</StatusBadge></p>
        </div>
        <div className="row" style={{ gap: 8 }}>
          <Button small loading={busy === "export"} onClick={() => save("export", `label-version-${id.slice(0, 8)}.json`)}><FileJson size={14} aria-hidden />JSON</Button>
          <Button small loading={busy === "export.pdf"} onClick={() => save("export.pdf", `label-version-${id.slice(0, 8)}.pdf`)}><Download size={14} aria-hidden />PDF</Button>
        </div>
      </div>

      <section className="panel" aria-label="Where this version came from">
        <div className="body who">
          <div><div className="hint">Change</div>{t.change ? <Link to={`/changes/${t.change.id}`}>{changeTitle(t.change.type)} ({t.change.source_record_id})</Link> : "Not tied to a change"}</div>
          <div><div className="hint">Checked by the software</div>{t.check ? <>rule base <Hash value={t.check.rule_base_hash} n={10} /></> : "Not checked yet"}</div>
          <div><div className="hint">Elements with a source</div><strong className="num">{t.completeness.with_source}</strong> of {t.completeness.elements} ({pct}%)</div>
          <div><div className="hint">Decision</div>{t.review?.decisions.length ? t.review.decisions.map((d) => (
            <div key={d.id}>{d.outcome} by {d.reviewer}<div className="hint">{d.meaning}, {localTime(d.decided_at)}{d.comment ? `. “${d.comment}”` : ""}</div></div>)) : "No decision yet"}
            {t.review?.release && <div><Link to={`/releases/${t.review.release.id}`}>Release package</Link></div>}
          </div>
        </div>
      </section>

      <section className="panel" aria-labelledby="el-h">
        <header><h2 id="el-h">Elements and their sources</h2></header>
        <div className="body" style={{ overflowX: "auto" }}>
          <table className="table">
            <thead><tr><th>Element</th><th>Value</th><th>Comes from</th><th>Checks</th></tr></thead>
            <tbody>{t.elements.map((e) => (
              <tr key={`${e.element_key}${e.locale}`}>
                <td>{e.element_key}<div className="hint">{e.locale}</div></td>
                <td>{e.value}</td>
                <td>{e.sources.length ? e.sources.map((s, i) => <Source key={i} s={s} />) : <span className="hint">No source linked</span>}</td>
                <td>{e.findings.length ? e.findings.map((f, i) => <div key={i}><SeverityTag severity={f.severity} /> {f.message}</div>) : <span className="hint">Nothing found</span>}</td>
              </tr>))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
