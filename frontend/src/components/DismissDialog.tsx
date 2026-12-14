import { useEffect, useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { useQueryClient } from "@tanstack/react-query";
import { Ban } from "lucide-react";
import { ApiError } from "../api/client";
import { CHANGE_STATE_KEYS, post } from "../lib/queries";
import { Button } from "./ui";

export const MIN_REASON = 10;

interface Props { changeId: string; impactId: string | null; label: string; onClose: () => void }

/** Takes one label out of a change, with a written reason that goes into the audit trail. It can be undone until a review opens. */
export function DismissDialog({ changeId, impactId, label, onClose }: Props) {
  const qc = useQueryClient();
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { setReason(""); setError(null); }, [impactId]);
  const ok = reason.trim().length >= MIN_REASON;

  const refresh = () => Promise.all([...CHANGE_STATE_KEYS, ["dismissed"], ["chain-head"], ["audit"]].map((queryKey) => qc.invalidateQueries({ queryKey })));

  const confirm = async () => {
    if (!impactId || !ok) return;
    setBusy(true); setError(null);
    try {
      await post(`/changes/${changeId}/impact/${impactId}/dismiss`, { reason });
    } catch (e) {
      // 409: someone else already changed this label or opened a review, so what is on screen is out of date
      if (e instanceof ApiError && e.status === 409) void refresh();
      setError(e instanceof ApiError ? e.message : "Could not reach the server. Nothing was changed.");
      setBusy(false);
      return;
    }
    await refresh();   // saved: a failed refresh must not read as a failed save
    setBusy(false);
    onClose();
  };

  return (
    <Dialog.Root open={!!impactId} onOpenChange={(o) => { if (!o && !busy) onClose(); }}>
      <Dialog.Portal>
        <Dialog.Overlay className="overlay" />
        <Dialog.Content className="dialog" aria-describedby="dismiss-desc">
          <Dialog.Title asChild><h2 className="fixtitle"><Ban size={18} aria-hidden />Not affected: {label}</h2></Dialog.Title>
          <p id="dismiss-desc" className="sub" style={{ marginBottom: 14 }}>
            This takes the label out of this change. It will not be drafted, reviewed or released with it. Your name and
            reason go in the audit trail. You can put it back until a review opens.
          </p>
          <div className="field">
            <label htmlFor="dismiss-reason">Why is this label not affected?</label>
            <textarea id="dismiss-reason" className="textarea" rows={3} value={reason} onChange={(e) => setReason(e.target.value)}
              aria-describedby="dismiss-hint" />
            <span id="dismiss-hint" className="hint">At least {MIN_REASON} characters.</span>
          </div>
          {error && <p className="errtext" role="alert">{error}</p>}
          <div className="row" style={{ justifyContent: "flex-end", marginTop: 16 }}>
            <Button variant="ghost" onClick={onClose} disabled={busy}>Cancel</Button>
            <Button variant="primary" loading={busy} disabled={!ok} onClick={confirm}>Mark not affected</Button>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
