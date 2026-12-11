import { useEffect, useRef, useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { ErrorBoundary } from "./ErrorBoundary";
import { Link2, LogOut, Moon, Sun, SunMoon } from "lucide-react";
import { useAuth } from "../lib/auth";
import { useChainHead } from "../lib/queries";
import { useTheme } from "../lib/theme";
import { ROLE_LABELS } from "../lib/format";
import { useResolved } from "../lib/scramble";
import { useSmoothScroll } from "../lib/smooth";
import { HashGlyph } from "./HashGlyph";

/** The mark is the product's own idea: a V drawn the way a hash is drawn (hash "9122" fills the cells of a V). */
export function Logo({ size = 22 }: { size?: number }) {
  return <HashGlyph hash="9122" size={size} />;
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
  const short = useResolved(data ? data.hash.slice(0, 8) : "");
  return (
    <Link to="/audit" className={`chainhead${fresh ? " fresh" : ""}`} aria-label="Audit chain, open the audit trail">
      {data ? <HashGlyph key={data.hash} hash={data.hash} size={16} stamp /> : <Link2 size={14} aria-hidden />}
      {data ? <>latest record <span className="hash">{short}</span> <span className="num">#{data.id}</span></> : "audit chain"}
    </Link>
  );
}

export function Shell() {
  const { pathname } = useLocation();
  const { me, logout } = useAuth();
  const { mode, next } = useTheme();
  const navigate = useNavigate();
  useSmoothScroll();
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
          <NavLink to="/welcome">How it works</NavLink>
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
      <main className="page"><ErrorBoundary key={pathname}><Outlet /></ErrorBoundary></main>
    </div>
  );
}
