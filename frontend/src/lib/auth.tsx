import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { api, getToken, onAuthLost, setToken, ApiError } from "../api/client";
import type { Me } from "../api/types";

interface AuthState {
  me: Me | null; loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: () => void;
  /** Password re-entry for a signature. Swaps in a token that carries the re-authentication time. */
  reauth: (password: string) => Promise<void>;
}
const Ctx = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const [loading, setLoading] = useState(!!getToken());
  const qc = useQueryClient();

  const logout = useCallback(() => { setToken(null); setMe(null); qc.clear(); }, [qc]);

  useEffect(() => {
    const off = onAuthLost(() => { setMe(null); qc.clear(); });
    return () => { off(); };
  }, [qc]);
  useEffect(() => {
    if (!getToken()) return;
    api<Me>("/auth/me").then(setMe).catch(() => setToken(null)).finally(() => setLoading(false));
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const t = await api<{ access_token: string }>("/auth/login", { method: "POST", body: { email, password } });
    setToken(t.access_token);
    setMe(await api<Me>("/auth/me"));
  }, []);

  const reauth = useCallback(async (password: string) => {
    const t = await api<{ access_token: string }>("/auth/reauth", { method: "POST", body: { password } });
    setToken(t.access_token);
  }, []);

  const value = useMemo(() => ({ me, loading, login, logout, reauth }), [me, loading, login, logout, reauth]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useAuth() {
  const v = useContext(Ctx);
  if (!v) throw new Error("useAuth outside AuthProvider");
  return v;
}
export { ApiError };
