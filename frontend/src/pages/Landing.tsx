import { Link } from "react-router-dom";
import { Moon, Sun, SunMoon } from "lucide-react";
import { useAuth } from "../lib/auth";
import { useTheme } from "../lib/theme";
import { GLOSSARY } from "../lib/glossary";
import { Logo } from "../components/Shell";
import { HashGlyph } from "../components/HashGlyph";

const STEPS = [
  { title: "A change arrives", text: "A product detail or a rule is updated." },
  { title: "Affected labels found", text: "Every label that shows it, with the reason." },
  { title: "Drafts prepared", text: "A working copy of each label with the proven corrections applied." },
  { title: "Ten checks run", text: "Barcodes, dates, symbols, wording. Nothing skipped." },
  { title: "A person signs", text: "A person approves the wording and signs with their password." },
  { title: "Released and recorded", text: "One sealed package, every step logged." },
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

const CHAIN = [
  { what: "Change received", hash: "9c1e07ab" },
  { what: "Affected labels found", hash: "41b7d2e0" },
  { what: "Checks completed", hash: "e8a3f510" },
  { what: "Approved by a person", hash: "a3f9c1d4" },
];

// 32 example labels; the lit ones are the ones this example change reaches
const TILES = Array.from({ length: 32 }, (_, i) => (i * 5 + 2) % 7 < 4);

export function Landing() {
  const { me } = useAuth();
  const { mode, next } = useTheme();
  const ThemeIcon = mode === "dark" ? Moon : mode === "light" ? Sun : SunMoon;
  const go = me ? { to: "/", label: "Open your work" } : { to: "/login", label: "Try the demo" };
  return (
    <div className="lp">
      <a href="#main" className="skip">Skip to the content</a>
      <header className="lp-top">
        <div className="lp-in row">
          <Link to="/welcome" className="brand"><Logo />Veriglyph</Link>
          <nav aria-label="On this page" className="lp-nav">
            <a href="#how">How it works</a>
            <a href="#trust">Why trust it</a>
          </nav>
          <div className="grow" />
          <button className="btn ghost small iconbtn" onClick={next} aria-label={`Theme: ${mode}. Switch theme`} title={`Theme: ${mode}`}><ThemeIcon size={16} /></button>
          <Link to={go.to} className="lp-btn line small">{me ? go.label : "Sign in"}</Link>
        </div>
      </header>

      <main id="main">
        <section className="lp-hero" aria-labelledby="hero-h">
          <div className="lp-in lp-herogrid">
            <div className="lp-herotext">
              <h1 id="hero-h">When one product detail changes, every label that shows it has to change.</h1>
              <p className="lede">Veriglyph finds those labels, checks the new versions, and records who approved each one.</p>
              <div className="row wrap" style={{ gap: 12 }}>
                <Link to={go.to} className="lp-btn solid">{go.label}</Link>
                <a href="#how" className="lp-btn line">How it works</a>
              </div>
            </div>
            <figure className="fan" aria-label="One change reaching many labels">
              <div className="change">
                <strong>Storage range changed</strong>
                <div className="d del"><span aria-hidden>−</span><span className="sr-only">Removed: </span>Store between 2 and 25 °C</div>
                <div className="d add"><span aria-hidden>+</span><span className="sr-only">Added: </span>Store between 2 and 30 °C</div>
              </div>
              <span className="fan-line" aria-hidden />
              <div className="tiles" aria-hidden>
                {TILES.map((lit, i) => <span key={i} className={`tile${lit ? " lit" : ""}`} style={{ ["--i" as string]: i }} />)}
              </div>
              <figcaption>Each square is a label. The lit ones need a corrected version.</figcaption>
            </figure>
          </div>
        </section>

        <section className="lp-band white" aria-labelledby="problem-h">
          <div className="lp-in lp-problem">
            <h2 id="problem-h">One change can reach more than 30 labels in more than 20 languages.</h2>
            <ul className="lp-lines">
              <li>Teams check barcodes, symbols and warnings by eye.</li>
              <li>Labeling errors are a known cause of device recalls.</li>
              <li>Afterwards, it is hard to show who approved what.</li>
            </ul>
          </div>
        </section>

        <section id="how" className="lp-band ice" aria-labelledby="how-h">
          <div className="lp-in">
            <h2 id="how-h">Six steps, one signed release.</h2>
            <ol className="lp-steps">
              {STEPS.map((s) => (
                <li key={s.title}><h3>{s.title}</h3><p>{s.text}</p></li>
              ))}
            </ol>
            <details className="lp-more">
              <summary>What the ten checks look at</summary>
              <ol>{CHECKS.map((c) => <li key={c}>{c}</li>)}</ol>
              <p className="hint">Every finding names the rule behind it. If a rule's source has not been verified yet, the screen says so.</p>
            </details>
          </div>
        </section>

        <section id="people" aria-labelledby="people-h">
          <div className="lp-band white tight"><div className="lp-in"><h2 id="people-h">Software does the legwork. People decide.</h2></div></div>
          <div className="lp-people">
            <div className="half sw">
              <h3>The software</h3>
              <ul><li>Finds the labels</li><li>Runs the ten checks</li><li>Proposes fixes it can prove</li></ul>
            </div>
            <div className="half pp">
              <h3>The people</h3>
              <ul><li>Approve or reject</li><li>Sign with their password</li><li>Never approve their own work</li></ul>
            </div>
          </div>
          <p className="lp-rule">Nothing is released without a signed human approval.</p>
        </section>

        <section id="trust" className="lp-band soft" aria-labelledby="trust-h">
          <div className="lp-in lp-trust">
            <div>
              <h2 id="trust-h">A record that shows tampering.</h2>
              <p className="lede">Each entry holds the <strong>fingerprint</strong> of the one before it. Change an old entry and every later fingerprint breaks. Released packages are sealed the same way, and you can re-check one in your own browser.</p>
            </div>
            <ol className="chain" aria-label="Sample record entries">
              {CHAIN.map((e, i) => (
                <li key={e.hash}>
                  <HashGlyph hash={e.hash.repeat(8)} size={56} />
                  <div>
                    <strong>{e.what}</strong>
                    <div className="row" style={{ gap: 8 }}>
                      <code className="hashchip">{e.hash}</code>
                      {i > 0 && <span className="hint">holds {CHAIN[i - 1].hash}</span>}
                    </div>
                  </div>
                </li>
              ))}
            </ol>
          </div>
        </section>

        <section className="lp-try" aria-labelledby="try-h">
          <div className="lp-in">
            <h2 id="try-h">See one change go through, in five minutes.</h2>
            <ol className="lp-trysteps">
              <li>Sign in as a demo role.</li>
              <li>Find the labels and prepare the drafts.</li>
              <li>Switch to a reviewer, approve, then release.</li>
            </ol>
            <Link to={go.to} className="lp-btn solid">{go.label}</Link>
            <p className="fine">A working demonstration with made-up data. It is not legal advice and not a qualified electronic signature.</p>
          </div>
        </section>
      </main>

      <footer className="lp-foot">
        <div className="lp-in">
          <details className="lp-words">
            <summary>Words you may see</summary>
            <dl>{Object.values(GLOSSARY).map((g) => (<div key={g.term}><dt>{g.term}</dt><dd>{g.plain}</dd></div>))}</dl>
          </details>
          <p>Veriglyph. Vineet Sahoo, Pallem Venkata Panendar Reddy, Saumye Singh.</p>
        </div>
      </footer>
    </div>
  );
}
