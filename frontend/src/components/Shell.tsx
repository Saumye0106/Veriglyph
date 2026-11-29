import { useEffect, useRef, useState } from "react";
import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import { Link2, LogOut, Moon, Sun, SunMoon } from "lucide-react";
import { useAuth } from "../lib/auth";
import { useChainHead } from "../lib/queries";
import { useTheme } from "../lib/theme";
import { ROLE_LABELS } from "../lib/format";

export function Logo({ size = 22 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinejoin="round">
      <rect x="4" y="11" width="13" height="10" rx="3" /><rect x="15" y="11" width="13" height="10" rx="3" />
    </svg>
  );
}

function ChainHead() {
  const { data } = useChainHead();
  const last = useRef<string | null>(null);
  const [fresh, setFresh] = useState(false);
  useEffect(() => {
    if (data && last.current && last.current !== data.hash) { setFresh(true); const t = setTimeout(() => setFresh(false), 950); return () => clearTimeout(t); }
    last.current = data?.hash ?? null;
  }, [data]);
  useEffect(() => { if (data) last.current = data.hash; }, [data]);
  return (
    <Link to="/audit" className={`chainhead${fresh ? " fresh" : ""}`} aria-label="Audit chain, open the audit trail">
      <Link2 size={14} aria-hidden />
      {data ? <>chain head <span className="hash">{data.hash.slice(0, 8)}</span> <span className="num">#{data.id}</span></> : "audit chain"}
    </Link>
  );
}

export function Shell() {
  const { me, logout } = useAuth();
  const { mode, next } = useTheme();
  const navigate = useNavigate();
  const ThemeIcon = mode === "dark" ? Moon : mode === "light" ? Sun : SunMoon;
  return (
    <div className="shell">
      <header className="topbar">
        <Link to="/" className="brand"><Logo />Veriglyph</Link>
        <nav className="nav" aria-label="Main">
          <NavLink to="/" end>Your work</NavLink>
          <NavLink to="/changes">Changes</NavLink>
          <NavLink to="/rules">Rules</NavLink>
          <NavLink to="/audit">Audit trail</NavLink>
        </nav>
        <div className="grow" />
        <ChainHead />
        <button className="btn ghost small iconbtn" onClick={next} aria-label={`Theme: ${mode}. Switch theme`} title={`Theme: ${mode}`}><ThemeIcon size={16} /></button>
        {me && (
          <div className="row" style={{ gap: 10 }}>
            <div style={{ textAlign: "right", lineHeight: 1.25 }} className="hide-sm">
              <div style={{ fontWeight: 500 }}>{me.display_name}</div>
              <div className="hint" style={{ fontSize: 12 }}>{ROLE_LABELS[me.role] ?? me.role}</div>
            </div>
            <button className="btn ghost small iconbtn" aria-label="Sign out" title="Sign out" onClick={() => { logout(); navigate("/login"); }}><LogOut size={16} /></button>
          </div>
        )}
      </header>
      <main className="page"><Outlet /></main>
    </div>
  );
}
