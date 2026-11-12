import { useEffect, useState } from "react";

type Mode = "system" | "light" | "dark";
const KEY = "veriglyph.theme";

function read(): Mode {
  try { const v = localStorage.getItem(KEY); if (v === "light" || v === "dark") return v; } catch { /* ignore */ }
  return "system";
}
export function useTheme() {
  const [mode, setMode] = useState<Mode>(read);
  useEffect(() => {
    const el = document.documentElement;
    mode === "system" ? el.removeAttribute("data-theme") : el.setAttribute("data-theme", mode);
    try { mode === "system" ? localStorage.removeItem(KEY) : localStorage.setItem(KEY, mode); } catch { /* ignore */ }
  }, [mode]);
  const next = () => setMode((m) => (m === "system" ? "dark" : m === "dark" ? "light" : "system"));
  return { mode, next };
}
