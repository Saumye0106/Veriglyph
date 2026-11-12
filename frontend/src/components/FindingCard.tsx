import { BookOpenCheck, CircleHelp } from "lucide-react";
import type { Finding } from "../api/types";
import { SeverityTag } from "./ui";

export const isUnverified = (f: Finding) => !f.citation_clause || f.citation_clause.includes("TODO(verify)") || !!f.citation_doc?.includes("TODO(verify)");

/** The citation is always on the card. A clause nobody has checked against the source says so. */
export function Citation({ f }: { f: Finding }) {
  if (isUnverified(f)) return (
    <p className="cite unverified"><CircleHelp size={14} aria-hidden />Source clause not yet verified{f.citation_doc && !f.citation_doc.includes("TODO") ? ` (${f.citation_doc})` : ""}</p>
  );
  return <p className="cite"><BookOpenCheck size={14} aria-hidden />{f.citation_doc}{f.citation_version ? ` ${f.citation_version}` : ""}, {f.citation_clause}</p>;
}

export function FindingCard({ f }: { f: Finding }) {
  return (
    <article className={`finding ${f.blocking ? "blocking" : ""}`}>
      <div className="row" style={{ justifyContent: "space-between" }}>
        <SeverityTag severity={f.severity} />
        <code className="rulecode">{f.rule_code} v{f.rule_version_no}</code>
      </div>
      <p className="fmsg">{f.message}</p>
      <dl className="fexp">
        <div><dt>Expected</dt><dd>{f.expected || "—"}</dd></div>
        <div><dt>Found</dt><dd>{f.found || "—"}</dd></div>
      </dl>
      {f.suggested_fix && <p className="fix"><strong>Fix:</strong> {f.suggested_fix}</p>}
      <Citation f={f} />
    </article>
  );
}
