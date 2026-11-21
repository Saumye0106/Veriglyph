const BASE = "/api/v1";
const KEY = "veriglyph.token";

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string, public requestId: string) {
    super(message);
  }
}

let token: string | null = null;
try { token = sessionStorage.getItem(KEY); } catch { /* storage can be blocked; the session just won't survive a reload */ }

const listeners = new Set<() => void>();
export const onAuthLost = (fn: () => void) => { listeners.add(fn); return () => listeners.delete(fn); };

export function setToken(next: string | null) {
  token = next;
  try { next ? sessionStorage.setItem(KEY, next) : sessionStorage.removeItem(KEY); } catch { /* ignore */ }
}
export const getToken = () => token;

export async function api<T>(path: string, init: { method?: string; body?: unknown; params?: Record<string, string | number | undefined | null>; token?: string } = {}): Promise<T> {
  const url = new URL(BASE + path, window.location.origin);
  for (const [k, v] of Object.entries(init.params ?? {})) if (v !== undefined && v !== null && v !== "") url.searchParams.set(k, String(v));
  const auth = init.token ?? token;
  const res = await fetch(url, {
    method: init.method ?? "GET",
    headers: { ...(init.body !== undefined ? { "Content-Type": "application/json" } : {}), ...(auth ? { Authorization: `Bearer ${auth}` } : {}) },
    body: init.body !== undefined ? JSON.stringify(init.body) : undefined,
  });
  if (res.ok) return (await res.json()) as T;
  let code = "http_error", message = res.statusText, requestId = res.headers.get("X-Request-ID") ?? "";
  try {
    const data = await res.json();
    code = data.error?.code ?? code; message = data.error?.message ?? message; requestId = data.error?.request_id ?? requestId;
  } catch { /* body was not JSON */ }
  if (res.status === 401 && path !== "/auth/login" && path !== "/auth/reauth") { setToken(null); listeners.forEach((f) => f()); }
  throw new ApiError(res.status, code, message, requestId);
}

/** Fetch a file with the session token (a plain link cannot send the Authorization header) and save it. */
export async function saveFile(path: string, filename: string): Promise<void> {
  const res = await fetch(new URL(BASE + path, window.location.origin), { headers: token ? { Authorization: `Bearer ${token}` } : {} });
  if (!res.ok) throw new ApiError(res.status, "http_error", res.statusText, res.headers.get("X-Request-ID") ?? "");
  const url = URL.createObjectURL(await res.blob());
  Object.assign(document.createElement("a"), { href: url, download: filename }).click();
  URL.revokeObjectURL(url);
}
