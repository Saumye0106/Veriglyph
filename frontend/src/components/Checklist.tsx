import { CheckCircle2, CircleSlash, XOctagon } from "lucide-react";
import { useChecklist } from "../lib/queries";
import { Skeleton } from "./ui";
import type { CheckItem } from "../api/types";

const ICON = { passed: CheckCircle2, found: XOctagon, not_run: CircleSlash } as const;
const WORD = { passed: "Passed", found: "Found a problem", not_run: "Could not run" } as const;

function Row({ i }: { i: CheckItem }) {
  const Icon = ICON[i.status];
  return (
    <li className={`ck ${i.status}`}>
      <Icon size={15} aria-hidden /><span className="sr-only">{WORD[i.status]}: </span>
      <div>
        <div>{i.title}</div>
        {i.detail && i.status !== "passed" && <div className="hint">{i.detail}</div>}
        {i.citation_doc && <div className="hint">{i.citation_doc}{i.citation_clause ? `, ${i.citation_clause}` : ""}</div>}
      </div>
    </li>
  );
}

/** Every rule Agent 2 applied to this label, so a pass is visible and not just the absence of a finding. */
export function Checklist({ versionId }: { versionId: string }) {
  const q = useChecklist(versionId);
  if (q.isLoading) return <Skeleton h={80} />;
  const c = q.data;
  if (!c || c.items.length === 0) return null;
  return (
    <details className="checklist">
      <summary>
        All {c.items.length} checks Agent 2 ran: {c.passed} passed{c.found ? `, ${c.found} found a problem` : ""}{c.not_run ? `, ${c.not_run} could not run` : ""}
      </summary>
      {c.current === false && <p className="hint">The rules changed after this check ran, so these results may be out of date. Run the check again.</p>}
      <ul>{c.items.map((i) => <Row key={i.rule_id} i={i} />)}</ul>
    </details>
  );
}
