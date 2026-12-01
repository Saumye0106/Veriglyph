import { createContext, useCallback, useContext, useState, type ReactNode } from "react";
import { CheckCircle2, XOctagon } from "lucide-react";
import { ApiError } from "../api/client";

interface T { id: number; kind: "ok" | "err"; text: string; rid?: string }
const Ctx = createContext<{ ok: (t: string) => void; fail: (e: unknown) => void } | null>(null);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<T[]>([]);
  const push = useCallback((t: Omit<T, "id">) => {
    const id = Date.now() + Math.random();
    setItems((x) => [...x, { ...t, id }]);
    setTimeout(() => setItems((x) => x.filter((i) => i.id !== id)), t.kind === "err" ? 9000 : 4500);
  }, []);
  const ok = useCallback((text: string) => push({ kind: "ok", text }), [push]);
  const fail = useCallback((e: unknown) => {
    if (e instanceof ApiError) push({ kind: "err", text: e.message, rid: e.requestId });
    else push({ kind: "err", text: "Something went wrong. Try again." });
  }, [push]);
  return (
    <Ctx.Provider value={{ ok, fail }}>
      {children}
      <div className="toasts">
        {items.map((t) => (
          <div key={t.id} className={`toast ${t.kind}`} role={t.kind === "err" ? "alert" : "status"}>
            {t.kind === "ok" ? <CheckCircle2 size={18} color="var(--ok)" aria-hidden /> : <XOctagon size={18} color="var(--danger)" aria-hidden />}
            <div><div>{t.text}</div>{t.rid && <div className="rid">request {t.rid.slice(0, 12)}</div>}</div>
          </div>
        ))}
      </div>
    </Ctx.Provider>
  );
}
export function useToast() {
  const v = useContext(Ctx);
  if (!v) throw new Error("useToast outside ToastProvider");
  return v;
}
