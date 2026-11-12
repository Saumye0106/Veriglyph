import type { DiffChange } from "../api/types";
import { AI_NAMES, parseAIs, wordDiff } from "../lib/format";

const looksLikeUdi = (s: string | null) => !!s && /^\(\d{2,4}\)/.test(s);

function Words({ before, after }: { before: string; after: string }) {
  return (
    <p className="difftext">
      {wordDiff(before, after).map((p, i) => p.kind === "same" ? <span key={i}>{p.text}</span>
        : p.kind === "del" ? <del key={i}>{p.text}</del> : <ins key={i}>{p.text}</ins>)}
    </p>
  );
}

/** UDI strings are shown by application identifier, so the changed segment is obvious. */
function Udi({ before, after }: { before: string | null; after: string | null }) {
  const b = new Map(parseAIs(before ?? "").map((s) => [s.ai, s.value]));
  const a = parseAIs(after ?? "");
  return (
    <div className="udi" role="group" aria-label="UDI segments">
      {a.map((s) => {
        const was = b.get(s.ai);
        const changed = was !== s.value;
        return (
          <div key={s.ai} className={`udi-seg ${changed ? "changed" : ""}`}>
            <span className="udi-ai">({s.ai}) {AI_NAMES[s.ai] ?? ""}</span>
            <span className="udi-val">{changed && was !== undefined && <del>{was}</del>}<ins>{s.value}</ins></span>
            {changed ? <span className="udi-flag">changed</span> : null}
          </div>
        );
      })}
    </div>
  );
}

export function DiffView({ changes }: { changes: DiffChange[] }) {
  if (!changes.length) return <p className="sub">The label text is the same as the last approved version. Only the product data behind it changed, so check the label still matches it.</p>;
  return (
    <div className="stack" style={{ gap: 12 }}>
      {changes.map((c) => (
        <section key={c.element_key} className={`diffblock ${c.change}`} aria-label={`${c.change} ${c.element_key}`}>
          <header>
            <code>{c.element_key}</code>
            <span className="difftag">{c.change === "added" ? "New element" : c.change === "removed" ? "Removed" : "Edited"}</span>
          </header>
          {looksLikeUdi(c.after ?? c.before) ? <Udi before={c.before} after={c.after} />
            : c.change === "changed" ? <Words before={c.before ?? ""} after={c.after ?? ""} />
            : c.change === "added" ? <p className="difftext"><ins>{c.after}</ins></p>
            : <p className="difftext"><del>{c.before}</del></p>}
        </section>
      ))}
    </div>
  );
}
