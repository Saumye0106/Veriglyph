import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Inbox as InboxIcon } from "lucide-react";
import { useChanges } from "../lib/queries";
import { Button, EmptyState, ErrorNote, Skeleton, StatusBadge, Time } from "../components/ui";
import { changeTitle, plural } from "../lib/format";
import type { Change } from "../api/types";

const STATUSES = [["", "All"], ["received", "New"], ["analyzed", "Analyzed"]] as const;

export function changeTone(status: string) { return status === "received" ? "pending" : "info"; }
export function changeWord(status: string) { return status === "received" ? "New" : status === "analyzed" ? "Analyzed" : status; }

export function Inbox() {
  const [status, setStatus] = useState("");
  const q = useChanges(status || undefined);
  const navigate = useNavigate();
  const rows: Change[] = q.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <>
      <div className="pagehead" data-folio="CHANGES">
        <div><h1>Changes</h1><p className="sub">Product data and rule changes waiting for a label decision.</p></div>
        <div className="row" role="group" aria-label="Filter by status">
          {STATUSES.map(([v, l]) => (
            <Button key={v} small variant={status === v ? "primary" : "secondary"} aria-pressed={status === v} onClick={() => setStatus(v)}>{l}</Button>
          ))}
        </div>
      </div>
      <div className="panel">
        {q.isLoading ? (
          <div className="body stack">{[0, 1, 2, 3, 4].map((i) => <Skeleton key={i} h={20} />)}</div>
        ) : q.isError ? (
          <div className="body"><ErrorNote error={q.error} /></div>
        ) : rows.length === 0 ? (
          <EmptyState title="Nothing here" action={status ? <Button onClick={() => setStatus("")}>Show all changes</Button> : undefined}>
            {status ? "No changes with this status." : "No changes have been received yet."}
          </EmptyState>
        ) : (
          <div className="tablewrap">
            <table className="table">
              <thead><tr><th>Change</th><th>Source</th><th>Fields changed</th><th>Labels affected</th><th>Status</th><th>Received</th></tr></thead>
              <tbody>
                {rows.map((c) => (
                  <tr key={c.id} className="clickable" onClick={() => navigate(`/changes/${c.id}`)}>
                    <td><a href={`/changes/${c.id}`} onClick={(e) => { e.preventDefault(); e.stopPropagation(); navigate(`/changes/${c.id}`); }} style={{ fontWeight: 500 }}>{changeTitle(c.type)}</a></td>
                    <td><span className="mono">{c.source_system}</span> <span className="hint mono">{c.source_record_id}</span></td>
                    <td className="num">{c.payload.changed.length}</td>
                    <td className="num">{c.impacted === null ? <span className="hint">Not analyzed</span> : plural(c.impacted, "label")}</td>
                    <td><StatusBadge tone={changeTone(c.status)}>{changeWord(c.status)}</StatusBadge></td>
                    <td><Time ts={c.received_at} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {q.hasNextPage && (
          <div className="body row" style={{ justifyContent: "center", borderTop: "1px solid var(--border)" }}>
            <Button loading={q.isFetchingNextPage} onClick={() => q.fetchNextPage()}><InboxIcon size={15} aria-hidden />Load older changes</Button>
          </div>
        )}
      </div>
    </>
  );
}
