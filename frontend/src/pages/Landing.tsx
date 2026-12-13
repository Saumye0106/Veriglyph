import { useEffect, useMemo, useRef, useState, type CSSProperties } from "react";
import { Link } from "react-router-dom";
import { Moon, Sparkles, Sun, SunMoon, UserCheck } from "lucide-react";
import { useAuth } from "../lib/auth";
import { useTheme } from "../lib/theme";
import { GLOSSARY } from "../lib/glossary";
import { ROLE_LABELS } from "../lib/format";
import { Logo } from "../components/Shell";
import { glyphCells } from "../components/HashGlyph";
import "./landing.css";

/* The welcome page is one proof sheet read top to bottom. Its colours carry the same meaning as inside the app
   (docs/DESIGN_SYSTEM.md): amber needs attention, cyan with a dashed outline is software, light blue with a solid
   outline is a person, rose is blocked, green is passed. Nothing is coloured just to decorate. */

type Who = "software" | "person";
const STEPS: { title: string; text: string; who: Who; owner: string }[] = [
  { title: "A change arrives", text: "A product detail or a rule is updated.", who: "software", owner: "Software" },
  { title: "Affected labels found", text: "Every label that shows it, with the reason.", who: "software", owner: "Software" },
  { title: "Drafts prepared", text: "A working copy of each label with the proven corrections applied.", who: "person", owner: "Labeling engineer" },
  { title: "Ten checks run", text: "Barcodes, dates, symbols, wording. Nothing skipped.", who: "software", owner: "Software" },
  { title: "A person signs", text: "A person approves the wording and signs with their password.", who: "person", owner: "QA reviewer" },
  { title: "Released and recorded", text: "One sealed package, every step logged.", who: "person", owner: "Regulatory" },
];

const CHECKS = [
  "The barcode number's check digit is correct",
  "The barcode number belongs to this product variant and pack size",
  "The barcode's coded fields are well formed",
  "The printed code matches the code inside the barcode",
  "Dates in the barcode are real calendar dates",
  "The expiry date fits within the product's shelf life",
  "Every required symbol is present",
  "The wording is the current approved text",
  "Claims on the label agree with the product record",
  "The storage range agrees with the product record",
];

const BASE_ENTRIES = ["Change received", "Affected labels found", "Checks completed", "Approved by a person"];
const EDITED_ENTRY = "Affected labels found, 12 removed";

/** A small, deterministic fingerprint for the demo only. The real record uses SHA-256 on the server. */
function fnv(s: string): number {
  let h = 0x811c9dc5;
  for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 0x01000193) >>> 0; }
  return h >>> 0;
}
const hex = (n: number) => n.toString(16).padStart(8, "0");
function chain(texts: string[]) {
  let prev = "start";
  return texts.map((t) => { const n = fnv(`${prev}|${t}`); prev = hex(n); return hex(n); });
}

// 8 x 5 wall of example labels; the marked ones are the ones this example change reaches
const WALL = Array.from({ length: 40 }, (_, i) => ({ c: i % 8, r: Math.floor(i / 8), hit: (i * 5 + 2) % 7 < 4 }));

const SECTIONS = [
  { id: "how", label: "How it works" },
  { id: "checks", label: "The checks" },
  { id: "people", label: "Who decides" },
  { id: "trust", label: "Why trust it" },
];
const DEMO_ROLES: { role: string; what: string }[] = [
  { role: "labeling_engineer", what: "Prepares corrected drafts" },
  { role: "qa_reviewer", what: "Approves or rejects" },
  { role: "regulatory", what: "Releases the package" },
  { role: "auditor", what: "Checks the record" },
];

const delay = (n: number): CSSProperties => ({ ["--d" as string]: `${n}ms` });

/** Marks sections and items as seen once they scroll into view, and tracks which chapter is current. The page
 *  is complete without it: where IntersectionObserver is missing, everything shows at once. */
function useChapters(root: React.RefObject<HTMLElement | null>) {
  const [active, setActive] = useState<string>("");
  const [ready, setReady] = useState(false);
  useEffect(() => {
    const el = root.current;
    if (!el) return;
    const targets = Array.from(el.querySelectorAll<HTMLElement>("[data-rv], [data-sec]"));
    if (typeof IntersectionObserver === "undefined") { targets.forEach((t) => t.setAttribute("data-in", "")); return; }
    setReady(true);
    const seen = new IntersectionObserver((entries) => {
      for (const e of entries) if (e.isIntersecting) { (e.target as HTMLElement).setAttribute("data-in", ""); seen.unobserve(e.target); }
    }, { threshold: 0.18, rootMargin: "0px 0px -6% 0px" });
    targets.forEach((t) => seen.observe(t));
    const where = new IntersectionObserver((entries) => {
      for (const e of entries) if (e.isIntersecting) setActive((e.target as HTMLElement).id);
    }, { rootMargin: "-45% 0px -50% 0px" });
    SECTIONS.forEach((s) => { const n = document.getElementById(s.id); if (n) where.observe(n); });
    return () => { seen.disconnect(); where.disconnect(); };
  }, [root]);
  return { active, ready };
}

function Origin({ who, children }: { who: Who; children: React.ReactNode }) {
  return (
    <span className={`chip ${who === "software" ? "c-sw" : "c-pp"}`}>
      {who === "software" ? <Sparkles size={13} aria-hidden /> : <UserCheck size={13} aria-hidden />}
      {children}
    </span>
  );
}

function Glyph({ hash, bad }: { hash: string; bad: boolean }) {
  const cells = useMemo(() => glyphCells(hash.repeat(8)), [hash]);
  return (
    <span className={`gl${bad ? " bad" : ""}`} aria-hidden>
      {cells.map((on, i) => <i key={i} className={on ? "on" : ""} />)}
    </span>
  );
}

function TamperDemo() {
  const [tampered, setTampered] = useState(false);
  const stored = useMemo(() => chain(BASE_ENTRIES), []);
  const current = useMemo(() => chain(tampered ? BASE_ENTRIES.map((t, i) => (i === 1 ? EDITED_ENTRY : t)) : BASE_ENTRIES), [tampered]);
  const rows = current.map((hash, i) => {
    const edited = tampered && i === 1;
    const broken = i > 0 && stored[i - 1] !== current[i - 1];
    const bad = edited || broken;
    const status = i === 0 && !bad ? "First entry" : edited ? "This entry was edited" : broken ? "Does not match the entry before it" : "Matches the entry before it";
    return { hash, bad, edited, status, what: edited ? EDITED_ENTRY : BASE_ENTRIES[i], holds: i === 0 ? "holds nothing yet" : `holds ${stored[i - 1]}`, first: i === 0 && !bad };
  });
  const breaks = rows.filter((r) => r.bad).length;
  return (
    <div>
      <div className="trust-bar">
        <button type="button" className="btn-lp line" onClick={() => setTampered((t) => !t)} aria-pressed={tampered}>
          {tampered ? "Undo the edit" : "Edit entry 2"}
        </button>
        <p className="mono live" role="status">{tampered ? `${breaks} entries no longer match. Everything after the edit breaks.` : "Every entry matches the one before it."}</p>
      </div>
      <ol className="blocks" aria-label="Sample record entries">
        {rows.map((r, i) => (
          <li key={i} className={`blk${r.bad ? " bad" : ""}`} data-rv style={delay(i * 90)}>
            <Glyph hash={r.hash} bad={r.bad} />
            <strong>{r.what}</strong>
            <code className="hashchip">{r.hash}</code>
            <span className="hint">{r.holds}</span>
            <span className={`state ${r.first ? "n" : r.bad ? "x" : "v"}`}><span aria-hidden>{r.first ? "" : r.bad ? "✕" : "✓"}</span> {r.status}</span>
          </li>
        ))}
      </ol>
    </div>
  );
}

export function Landing() {
  const { me } = useAuth();
  const { mode, next } = useTheme();
  const root = useRef<HTMLDivElement>(null);
  const { active, ready } = useChapters(root);
  const ThemeIcon = mode === "dark" ? Moon : mode === "light" ? Sun : SunMoon;
  const go = me ? { to: "/", label: "Open your work" } : { to: "/login", label: "Try the demo" };
  return (
    <div className={`lp${ready ? " js" : ""}`} ref={root}>
      <a href="#main" className="skip">Skip to the content</a>
      <span className="lp-progress" aria-hidden />
      <header className="lp-top">
        <div className="lp-wrap row">
          <Link to="/welcome" className="brand"><Logo />Veriglyph</Link>
          <nav aria-label="On this page" className="lp-nav">
            {SECTIONS.map((s) => <a key={s.id} href={`#${s.id}`} aria-current={active === s.id ? "location" : undefined}>{s.label}</a>)}
          </nav>
          <div className="grow" />
          <button className="btn ghost small iconbtn" onClick={next} aria-label={`Theme: ${mode}. Switch theme`} title={`Theme: ${mode}`}><ThemeIcon size={16} /></button>
          <Link to={go.to} className="btn-lp line small">{me ? go.label : "Sign in"}</Link>
        </div>
      </header>

      <main id="main">
        {/* ---------- hero: one change, the wall of labels, and the key to the colours ---------- */}
        <section className="lp-hero" aria-labelledby="hero-h" data-sec>
          <span className="dots" aria-hidden />
          <div className="lp-wrap">
            <div className="hero-grid">
              <div className="hero-text">
                <h1 id="hero-h" className="rise" style={delay(60)}>One detail changes. Every label follows.</h1>
                <p className="lede rise" style={delay(200)}>Veriglyph finds each label the change touches, checks the new version, and records the person who approved it.</p>
                <div className="row wrap rise" style={{ gap: 12, ...delay(320) }}>
                  <Link to={go.to} className="btn-lp primary">{go.label}</Link>
                  <a href="#how" className="btn-lp line">See how it works</a>
                </div>
                <p className="mono fine rise" style={delay(440)}>Made-up data. Nothing here is real product information.</p>
              </div>
              <figure className="stage rise" style={delay(260)} aria-label="One change moving through a wall of labels">
                <div className="change">
                  <strong>Storage range changed</strong>
                  <div className="d del"><span aria-hidden>−</span><span className="sr-only">Removed: </span>Store between 2 and 25 °C</div>
                  <div className="d add"><span aria-hidden>+</span><span className="sr-only">Added: </span>Store between 2 and 30 °C</div>
                </div>
                <div className="wall-frame">
                  <span className="crop" aria-hidden />
                  <div className="wall" aria-hidden>
                    {WALL.map((t, i) => (
                      <span key={i} className={`wt${t.hit ? " hit" : ""}`} style={{ ["--k" as string]: t.c + t.r }}>
                        {t.hit && <><em className="m a">▲</em><em className="m s">◆</em><em className="m p">✓</em><span className="dash" /></>}
                      </span>
                    ))}
                  </div>
                  <div className="cutout" aria-hidden>
                    <span className="lab l1" /><span className="lab l3" />
                    <span className="lab l2"><b className="tag">▲ Changed</b></span>
                  </div>
                </div>
                <figcaption className="mono">Each card is a label. Software corrects what it can prove. A person signs every label.</figcaption>
              </figure>
            </div>
            <ul className="key rise" style={delay(520)} aria-label="What the colors mean">
              <li><span className="sw"><i className="k-warn" />Amber</span>Needs attention. A label shows the changed detail.</li>
              <li><span className="sw"><i className="k-agent" />Cyan, dashed</span>Software did this, and a person can see how.</li>
              <li><span className="sw"><i className="k-human" />Light blue, solid</span>A person decided and signed.</li>
              <li><span className="sw"><i className="k-danger" />Rose</span>Blocked by a finding. Nothing goes out like this.</li>
              <li><span className="sw"><i className="k-ok" />Green</span>Check passed.</li>
            </ul>
          </div>
        </section>

        {/* ---------- how: six steps, an ink rail that fills, each step owned by software or a person ---------- */}
        <section id="how" className="lp-paper lp-how" aria-labelledby="how-h" data-sec>
          <div className="lp-wrap">
            <div className="sec-head">
              <h2 id="how-h" data-rv>Six steps, one signed release.</h2>
              <div className="legend" data-rv style={delay(100)}>
                <Origin who="software">Software does it</Origin>
                <Origin who="person">A person does it</Origin>
              </div>
            </div>
            <div className="rail" aria-hidden><i /></div>
            <ol className="lp-steps">
              {STEPS.map((s, i) => (
                <li key={s.title} className={`step ${s.who === "software" ? "sw" : "pp"}`} style={{ ["--i" as string]: i }} data-rv>
                  <span className="mono num">{i + 1}</span>
                  <h3>{s.title}</h3>
                  <p>{s.text}</p>
                  <Origin who={s.who}>{s.owner}</Origin>
                </li>
              ))}
            </ol>
          </div>
        </section>

        {/* ---------- checks: four small live demonstrations ---------- */}
        <section id="checks" className="lp-dark lp-checks" aria-labelledby="checks-h" data-sec>
          <span className="bracket" aria-hidden>[10]</span>
          <div className="lp-wrap">
            <div className="sec-head col">
              <h2 id="checks-h" data-rv>Ten checks. None skipped.</h2>
              <p className="lede" data-rv style={delay(100)}>Fixed rules, not guesses. Every finding names the rule behind it, and says when that rule's source has not been verified yet.</p>
            </div>
            <div className="cards">
              <article className="card" data-rv>
                <div className="demo" aria-hidden><span className="barcode" /><span className="scan" /></div>
                <h3>The barcode agrees with itself</h3>
                <p>The check digit is correct, the number belongs to this variant and pack size, the coded fields are well formed, and the printed code matches the barcode. Four checks.</p>
                <Origin who="software">Software check</Origin>
              </article>
              <article className="card" data-rv style={delay(90)}>
                <div className="demo mono big" aria-hidden><span>(17)</span><span>28</span><b className="bad13">13 ✕</b><span>13</span></div>
                <h3>Dates are real, and fit the shelf life</h3>
                <p>A month 13 is caught. So is an expiry past the product's validated shelf life. Two checks.</p>
                <Origin who="software">Software check</Origin>
              </article>
              <article className="card" data-rv style={delay(180)}>
                <div className="demo icons" aria-hidden><i /><i className="round" /><i className="gone" /><i className="dia" /><i /></div>
                <h3>Every required symbol is present</h3>
                <p>The missing one is named, and the rule it breaks. One check.</p>
                <Origin who="software">Software check</Origin>
              </article>
              <article className="card" data-rv style={delay(270)}>
                <div className="demo ranges" aria-hidden><span className="rng"><b className="ok" /></span><span className="rng"><b className="no" /></span></div>
                <h3>Storage range matches the record</h3>
                <p>What is printed has to agree with the product record. One check.</p>
                <Origin who="software">Software check</Origin>
              </article>
              <article className="card wide" data-rv style={delay(100)}>
                <h3>And two on wording</h3>
                <p>The text is the current approved text, and the claims on the label agree with the product record.</p>
                <Origin who="software">Software check</Origin>
              </article>
            </div>
            <details className="lp-more" data-rv>
              <summary>All ten, in plain words</summary>
              <ol>{CHECKS.map((c) => <li key={c}>{c}</li>)}</ol>
              <p className="hint">Every finding names the rule behind it. If a rule's source has not been verified yet, the screen says so.</p>
            </details>
          </div>
        </section>

        {/* ---------- people: software on the left (dashed), people on the right (solid), a stamp between ---------- */}
        <section id="people" className="lp-paper lp-people" aria-labelledby="people-h" data-sec>
          <div className="lp-wrap people-grid">
            <div className="people-text">
              <h2 id="people-h" data-rv>Software does the legwork. People decide.</h2>
              <div className="split">
                <div className="panel sw" data-rv style={delay(100)}>
                  <Origin who="software">The software</Origin>
                  <p>Finds the labels, corrects what it can prove, runs the ten checks. It never approves and never releases.</p>
                </div>
                <div className="panel pp" data-rv style={delay(220)}>
                  <Origin who="person">The people</Origin>
                  <p>Approve or reject each label, sign with their password, and never approve their own work.</p>
                </div>
              </div>
              <p className="rule" data-rv style={delay(300)}>Nothing is released without a signed human approval.</p>
            </div>
            <div className="sign" data-rv style={delay(160)}>
              <span className="crop" aria-hidden />
              <div className="stampbox" aria-hidden>
                <svg className="stamp" width="120" height="170" viewBox="0 0 140 190">
                  <defs>
                    <linearGradient id="lp-sg" x1="0" x2="1"><stop offset="0" stopColor="#8C95A6" /><stop offset=".5" stopColor="#F2F4F8" /><stop offset="1" stopColor="#7E8799" /></linearGradient>
                    <linearGradient id="lp-sb" x1="0" x2="1"><stop offset="0" stopColor="#2A3244" /><stop offset=".5" stopColor="#596378" /><stop offset="1" stopColor="#242B3B" /></linearGradient>
                  </defs>
                  <rect x="46" y="4" width="48" height="26" rx="13" fill="url(#lp-sg)" />
                  <rect x="54" y="24" width="32" height="86" rx="6" fill="url(#lp-sg)" />
                  <rect x="14" y="108" width="112" height="22" rx="5" fill="url(#lp-sb)" />
                  <rect x="22" y="128" width="96" height="30" rx="4" fill="#C8CEDA" />
                </svg>
                <span className="imprint">Approved</span>
              </div>
              <div className="pwbox" aria-hidden>
                <span>Sign with your password</span>
                <span className="pw">{Array.from({ length: 8 }, (_, i) => <i key={i} />)}</span>
              </div>
            </div>
          </div>
        </section>

        {/* ---------- trust: edit one entry and watch every later fingerprint break ---------- */}
        <section id="trust" className="lp-dark lp-trust" aria-labelledby="trust-h" data-sec>
          <div className="lp-wrap">
            <div className="sec-head col">
              <h2 id="trust-h" data-rv>A record that shows tampering.</h2>
              <p className="lede" data-rv style={delay(100)}>Each entry holds the <strong>fingerprint</strong> of the one before it. Change an old entry and every later fingerprint stops matching. Try it. Released packages are sealed the same way, and you can re-check one in your own browser.</p>
            </div>
            <TamperDemo />
          </div>
        </section>

        {/* ---------- try: the doorway to the sign-in page, with the role carried across ---------- */}
        <section className="lp-try" aria-labelledby="try-h" data-sec>
          <div className="lp-wrap">
            <h2 id="try-h" data-rv>See one change go through, in five minutes.</h2>
            <p className="lede" data-rv style={delay(100)}>{me ? "Pick up where you left off." : "Pick a role. The sign-in page opens with it chosen, and the demo password filled in."}</p>
            <ol className="roles" aria-label="Demo roles">
              {DEMO_ROLES.map((r, i) => (
                <li key={r.role} data-rv style={delay(120 + i * 70)}>
                  <Link to={go.to} state={me ? undefined : { role: r.role }} className="role">
                    <span className="mono num">{i + 1}</span>
                    <strong>{ROLE_LABELS[r.role] ?? r.role}</strong>
                    <span>{r.what}</span>
                  </Link>
                </li>
              ))}
            </ol>
            <div className="row wrap" style={{ gap: 16 }} data-rv>
              <Link to={go.to} className="btn-lp soft">{go.label}</Link>
              <p className="fine">A working demonstration with made-up data. It is not legal advice and not a qualified electronic signature.</p>
            </div>
          </div>
        </section>
      </main>

      <footer className="lp-foot">
        <div className="lp-wrap">
          <details className="lp-words">
            <summary>Words you may see</summary>
            <dl>{Object.values(GLOSSARY).map((g) => (<div key={g.term}><dt>{g.term}</dt><dd>{g.plain}</dd></div>))}</dl>
          </details>
          <p className="row" style={{ gap: 12 }}><Logo size={20} />Veriglyph. Vineet Sahoo, Pallem Venkata Panendar Reddy, Saumye Singh. Open source, MIT licensed.</p>
        </div>
      </footer>
    </div>
  );
}
