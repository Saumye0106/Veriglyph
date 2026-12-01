import { useEffect, useMemo, useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Wrench } from "lucide-react";
import type { Fix, FixResult } from "../api/types";
import { ApiError } from "../api/client";
import { post, useFixes } from "../lib/queries";
import { plural } from "../lib/format";
import { Button, ErrorNote, Skeleton } from "./ui";

const ACTION_WORD: Record<string, string> = { set: "Change", add: "Add", remove: "Remove" };

interface Props {
  versionId: string | null; label: string; onClose: () => void;
  /** Called with the new draft, so a rejected review item can be replaced by it. */
  onApplied?: (r: FixResult) => Promise<void> | void;
}

/** Shows what the system can correct on its own and what needs a person. Nothing is applied until it is confirmed. */
export function FixDialog({ versionId, label, onClose, onApplied }: Props) {
  const qc = useQueryClient();
  const [current, setCurrent] = useState<string | null>(versionId);
  const fixes = useFixes(current ?? undefined);
  const [skip, setSkip] = useState<Set<string>>(new Set());
  const [typed, setTyped] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<FixResult | null>(null);

  useEffect(() => { setCurrent(versionId); setResult(null); setSkip(new Set()); setTyped({}); setError(null); }, [versionId]);

  const list = fixes.data?.fixes ?? [];
  const auto = list.filter((f) => f.action !== "manual");
  const manual = list.filter((f) => f.action === "manual");
  const chosen = useMemo(() => [...new Set(auto.filter((f) => !skip.has(key(f))).map((f) => f.finding_id))], [auto, skip]);
  const edits = Object.entries(typed).filter(([k, v]) => v !== manual.find((m) => m.element_key === k)?.current)
    .map(([element_key, value]) => ({ element_key, value }));

  const apply = async () => {
    if (!current) return;
    setBusy(true); setError(null);
    try {
      const r = await post<FixResult>(`/label-versions/${current}/fix`, { finding_ids: chosen, edits });
      if (onApplied) await onApplied(r);
      setResult(r); setCurrent(r.version_id); setSkip(new Set()); setTyped({});
      await Promise.all(["impact", "impact-stages", "progress", "impact-ids", "fixes", "review", "item", "reviews-for", "activity", "change", "work"]
        .map((k) => qc.invalidateQueries({ queryKey: [k] })));
      await qc.invalidateQueries({ queryKey: ["chain-head"] });
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not apply the fix.");
    } finally { setBusy(false); }
  };

  return (
    <Dialog.Root open={!!versionId} onOpenChange={(o) => { if (!o && !busy) onClose(); }}>
      <Dialog.Portal>
        <Dialog.Overlay className="overlay" />
        <Dialog.Content className="dialog wide-dialog" aria-describedby="fix-desc">
          <Dialog.Title asChild><h2 className="fixtitle"><Wrench size={18} aria-hidden />Fix {label}</h2></Dialog.Title>
          <p id="fix-desc" className="sub" style={{ marginBottom: 14 }}>
            Corrections come from the product master, the approved wording and the barcode itself. Applying them makes a
            new draft and checks it again. The earlier draft stays in the history.
          </p>

          {result && (
            <div className={`fixresult ${result.check.blocking ? "left" : "clean"}`} role="status">
              <CheckCircle2 size={18} aria-hidden />
              <div>
                <strong>New draft v{result.version_no} checked.</strong>{" "}
                {result.check.blocking === 0 ? "No blocking findings." : `${plural(result.check.blocking, "blocking finding")} left.`}
                {result.check.blocking > 0 && <div className="hint">The list below shows what is left.</div>}
              </div>
            </div>
          )}

          {fixes.isLoading && <Skeleton h={120} />}
          {fixes.error && <ErrorNote error={fixes.error} />}
          {fixes.data && !list.length && <p className="sub">{result ? "Nothing left to fix on this draft." : "This draft has no findings to fix."}</p>}

          {auto.length > 0 && (
            <fieldset className="fixlist"><legend>The system can apply</legend>
              {auto.map((f) => (
                <label key={key(f)} className="fixrow">
                  <input type="checkbox" checked={!skip.has(key(f))} onChange={() => setSkip((s) => { const n = new Set(s); n.has(key(f)) ? n.delete(key(f)) : n.add(key(f)); return n; })} />
                  <div>
                    <div><strong>{ACTION_WORD[f.action]}</strong> <code>{f.element_key}</code></div>
                    <div className="sub">{f.summary}</div>
                    {f.action !== "remove" && (
                      <div className="fixdiff">
                        {f.current != null && <del>{f.current}</del>}<ins>{f.value}</ins>
                      </div>
                    )}
                    {f.action === "remove" && f.current != null && <div className="fixdiff"><del>{f.current}</del></div>}
                  </div>
                </label>
              ))}
            </fieldset>
          )}

          {manual.length > 0 && (
            <fieldset className="fixlist"><legend>Needs your decision</legend>
              {manual.map((f) => (
                <div key={key(f)} className="fixrow manual">
                  <div style={{ flex: 1 }}>
                    <div className="sub">{f.summary}</div>
                    {f.element_key && (
                      <div className="field" style={{ marginTop: 6 }}>
                        <label htmlFor={`m-${f.finding_id}`}><code>{f.element_key}</code></label>
                        <textarea id={`m-${f.finding_id}`} className="textarea mono" rows={2}
                          value={typed[f.element_key] ?? f.current ?? ""} onChange={(e) => setTyped((t) => ({ ...t, [f.element_key!]: e.target.value }))} />
                      </div>
                    )}
                  </div>
                </div>
              ))}
            </fieldset>
          )}

          {error && <p className="errtext" role="alert">{error}</p>}
          <div className="row" style={{ justifyContent: "flex-end", marginTop: 16 }}>
            <Button variant="ghost" onClick={onClose} disabled={busy}>{result ? "Done" : "Cancel"}</Button>
            <Button variant="primary" loading={busy} disabled={!chosen.length && !edits.length} onClick={apply}>
              <Wrench size={16} aria-hidden />Apply and check again
            </Button>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

const key = (f: Fix) => `${f.finding_id}:${f.element_key ?? ""}:${f.action}`;
