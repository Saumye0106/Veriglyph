import { useState, type ReactNode } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { PenLine } from "lucide-react";
import { ApiError, useAuth } from "../lib/auth";
import { Button } from "./ui";
import { ROLE_LABELS } from "../lib/format";

export interface SignInput { password: string; meaning: string; comment: string }
interface Props {
  open: boolean; onOpenChange: (o: boolean) => void;
  title: string; summary: ReactNode; confirmLabel: string; danger?: boolean;
  meanings: string[]; commentRequired?: boolean; withComment?: boolean;
  onSign: (i: SignInput) => Promise<void>;
}

/** Password re-entry plus the meaning of the signature. The record that results names the signer, the time and the meaning. */
export function SignDialog({ open, onOpenChange, title, summary, confirmLabel, danger, meanings, commentRequired, withComment = true, onSign }: Props) {
  const { me, reauth } = useAuth();
  const [password, setPassword] = useState("");
  const [meaning, setMeaning] = useState(meanings[0]);
  const [comment, setComment] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault(); setBusy(true); setError(null);
    try {
      await reauth(password);
      await onSign({ password, meaning, comment: comment.trim() });
      setPassword(""); setComment("");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not sign. Try again.");
    } finally { setBusy(false); }
  };

  return (
    <Dialog.Root open={open} onOpenChange={(o) => { if (!busy) { onOpenChange(o); if (!o) { setPassword(""); setError(null); } } }}>
      <Dialog.Portal>
        <Dialog.Overlay className="overlay" />
        <Dialog.Content className="dialog" aria-describedby="sign-desc">
          <Dialog.Title asChild><h2>{title}</h2></Dialog.Title>
          <div id="sign-desc" className="sub" style={{ marginBottom: 16 }}>{summary}</div>
          <form onSubmit={submit} className="stack" style={{ gap: 14 }}>
            <div className="sigblock">
              <PenLine size={16} aria-hidden />
              <div>
                <div className="sig-name">{me?.display_name}</div>
                <div className="sig-role">{me ? ROLE_LABELS[me.role] ?? me.role : ""}</div>
              </div>
              <div className="sig-meaning">
                <label htmlFor="meaning" className="sr-only">Meaning of signature</label>
                <select id="meaning" className="input" value={meaning} onChange={(e) => setMeaning(e.target.value)}>
                  {meanings.map((m) => <option key={m}>{m}</option>)}
                </select>
              </div>
            </div>
            {withComment && (
              <div className="field">
                <label htmlFor="comment">{commentRequired ? "Reason (required)" : "Comment (optional)"}</label>
                <textarea id="comment" className="textarea" rows={3} value={comment} onChange={(e) => setComment(e.target.value)} />
              </div>
            )}
            <div className="field">
              <label htmlFor="pw">Confirm with your password</label>
              <input id="pw" type="password" autoComplete="current-password" className="input" value={password} onChange={(e) => setPassword(e.target.value)} autoFocus />
              <span className="hint">Signing needs a fresh password check, valid for five minutes.</span>
              {error && <span className="errtext" role="alert">{error}</span>}
            </div>
            <div className="row" style={{ justifyContent: "flex-end" }}>
              <Button type="button" variant="ghost" onClick={() => onOpenChange(false)} disabled={busy}>Cancel</Button>
              <Button type="submit" variant={danger ? "danger" : "primary"} loading={busy} disabled={!password || (commentRequired && !comment.trim())}>{confirmLabel}</Button>
            </div>
          </form>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
