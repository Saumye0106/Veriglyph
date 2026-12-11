import { Link } from "react-router-dom";
import { ArrowRight, Eye, FilePlus2, Inbox, Moon, PackageCheck, Search, ShieldCheck, Sparkles, Sun, SunMoon, UserCheck } from "lucide-react";
import { useAuth } from "../lib/auth";
import { useTheme } from "../lib/theme";
import { GLOSSARY, ROLE_PLAIN } from "../lib/glossary";
import { ROLE_LABELS } from "../lib/format";
import { Logo } from "../components/Shell";
import { HashGlyph } from "../components/HashGlyph";

const STEPS = [
  { icon: Inbox, title: "A change arrives", text: "A supplier changes a product detail, or a labelling rule is revised." },
  { icon: Search, title: "Every affected label is found", text: "The software follows the links from the changed detail to each label that shows it, and says why each label is on the list." },
  { icon: FilePlus2, title: "New drafts are prepared", text: "The labeling engineer prepares corrected versions, many at a time." },
  { icon: ShieldCheck, title: "Ten checks run on each draft", text: "Barcodes, dates, symbols, wording and more. A check that cannot run is reported, never skipped." },
  { icon: UserCheck, title: "A person reviews and signs", text: "The reviewer sees exactly what changed and why, then approves or rejects. Signing needs their password again." },
  { icon: PackageCheck, title: "Released and recorded", text: "Approved labels are sealed into one package. Every step is written to the record." },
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
  { what: "Change received", detail: "A storage range was changed", hash: "9c1e07ab" },
  { what: "Affected labels found", detail: "10 labels need action", hash: "41b7d2e0" },
  { what: "Checks completed", detail: "No findings from 10 checks", hash: "e8a3f510" },
  { what: "Decision made", detail: "Reviewed and approved", hash: "a3f9c1d4" },
];

const ROLES = ["regulatory", "labeling_engineer", "qa_reviewer", "auditor", "admin"];

export function Landing() {
  const { me } = useAuth();
  const { mode, next } = useTheme();
  const ThemeIcon = mode === "dark" ? Moon : mode === "light" ? Sun : SunMoon;
  const go = me ? { to: "/", label: "Open your work" } : { to: "/login", label: "Try the demo" };
  return (
    <div className="lp">
      <a href="#main" className="skip">Skip to the content</a>
      <header className="lp-top">
        <Link to="/welcome" className="brand"><Logo />Veriglyph</Link>
        <nav aria-label="On this page" className="lp-nav">
          <a href="#problem">The problem</a>
          <a href="#how">How it works</a>
          <a href="#people">Who does what</a>
          <a href="#trust">Why trust it</a>
        </nav>
        <div className="grow" />
        <button className="btn ghost small iconbtn" onClick={next} aria-label={`Theme: ${mode}. Switch theme`} title={`Theme: ${mode}`}><ThemeIcon size={16} /></button>
        <Link to={go.to} className="btn primary small">{me ? go.label : "Sign in"}</Link>
      </header>

      <main id="main">
        <section className="lp-hero" aria-labelledby="hero-h">
          <p className="folio">[ Medical device labels ]</p>
          <h1 id="hero-h">When a product detail changes, every label that shows it has to change too.</h1>
          <p className="lede">Veriglyph finds those labels, checks the new versions against the rules, and keeps a tamper-evident record of the person who approved each one.</p>
          <div className="row wrap" style={{ gap: 12 }}>
            <Link to={go.to} className="btn primary">{go.label}<ArrowRight size={16} aria-hidden /></Link>
            <a href="#how" className="btn">See how it works</a>
          </div>
          <figure className="lp-example" aria-label="Example of a change">
            <figcaption className="hint">Example of one change</figcaption>
            <div className="ex-head"><strong>Storage range changed</strong><span className="hint">arrives from the product records</span></div>
            <div className="ex-diff">
              <div className="del"><span aria-hidden>−</span><span className="sr-only">Removed: </span>Store between 2 and 25 °C</div>
              <div className="add"><span aria-hidden>+</span><span className="sr-only">Added: </span>Store between 2 and 30 °C</div>
            </div>
            <p className="hint">Every box, leaflet and carton label that prints this range, in every country and language, now needs a corrected version. Finding them all by hand is the slow part.</p>
          </figure>
        </section>

        <section id="problem" className="lp-sec" aria-labelledby="problem-h">
          <p className="folio">[ The problem ]</p>
          <h2 id="problem-h">Labels are easy to get wrong and hard to keep right.</h2>
          <div className="lp-cards">
            <article><h3>One change reaches many labels</h3><p>In the project brief, a single change can reach more than 30 labels in more than 20 languages, across several packaging levels. Someone has to find every one.</p></article>
            <article><h3>Checking by eye is slow</h3><p>Teams copy the same data between systems and spreadsheets, then check symbols, barcodes and warnings by eye. Tired eyes miss things.</p></article>
            <article><h3>Mistakes are costly</h3><p>Labeling errors are a known cause of medical device recalls. Afterwards it is also hard to show why each part of a label is the way it is.</p></article>
          </div>
        </section>

        <section id="how" className="lp-sec" aria-labelledby="how-h">
          <p className="folio">[ How it works ]</p>
          <h2 id="how-h">From a change to a signed release, in six steps.</h2>
          <ol className="lp-steps">
            {STEPS.map((s, i) => (
              <li key={s.title}>
                <span className="n" aria-hidden>{i + 1}</span>
                <s.icon size={20} aria-hidden />
                <h3>{s.title}</h3>
                <p>{s.text}</p>
              </li>
            ))}
          </ol>
        </section>

        <section id="people" className="lp-sec" aria-labelledby="people-h">
          <p className="folio">[ Who does what ]</p>
          <h2 id="people-h">The software does the legwork. People make the decisions.</h2>
          <div className="lp-two">
            <div className="lp-tile agent">
              <h3><Sparkles size={16} aria-hidden /> The software</h3>
              <ul>
                <li>Finds every label that shows the changed detail</li>
                <li>Runs ten fixed checks on each draft</li>
                <li>Proposes corrections it can prove, such as a fixed check digit</li>
                <li>Writes every step to the record</li>
              </ul>
            </div>
            <div className="lp-tile human">
              <h3><UserCheck size={16} aria-hidden /> The people</h3>
              <ul>
                <li>Review what changed and decide to approve or reject</li>
                <li>Type their password again to sign</li>
                <li>Cannot approve their own work</li>
                <li>Nothing is released without a signed human approval</li>
              </ul>
            </div>
          </div>
          <h3 className="lp-sub">The five roles in the demo</h3>
          <dl className="lp-roles">
            {ROLES.map((r) => (<div key={r}><dt>{ROLE_LABELS[r]}</dt><dd>{ROLE_PLAIN[r]}</dd></div>))}
          </dl>
        </section>

        <section className="lp-sec" aria-labelledby="checks-h">
          <p className="folio">[ The ten checks ]</p>
          <h2 id="checks-h">What each draft is checked for.</h2>
          <ol className="lp-checks">{CHECKS.map((c) => <li key={c}>{c}</li>)}</ol>
          <p className="hint">Every finding names the rule behind it. Where a rule's source clause has not yet been verified against the standard, the screen says so instead of guessing.</p>
        </section>

        <section id="trust" className="lp-sec" aria-labelledby="trust-h">
          <p className="folio">[ Why trust it ]</p>
          <h2 id="trust-h">A record that shows if anyone tampers with it.</h2>
          <div className="lp-trust">
            <div>
              <p>Every action becomes an entry in the record. Each entry carries the <strong>fingerprint</strong> of the one before it. Change an old entry and every later fingerprint stops matching, so the change shows.</p>
              <p>When labels are released, the package is sealed in the same way, and the release page lets you re-check it in your own browser.</p>
              <p className="hint">The small pattern beside each fingerprint is drawn from it: the same fingerprint always gives the same pattern, and a one-character change gives a different one.</p>
            </div>
            <ol className="chain" aria-label="Sample record entries">
              {CHAIN.map((e, i) => (
                <li key={e.hash}>
                  <HashGlyph hash={e.hash.repeat(8)} size={34} />
                  <div>
                    <div className="row" style={{ justifyContent: "space-between", gap: 12 }}><strong>{e.what}</strong><code className="hashchip">{e.hash}</code></div>
                    <div className="hint">{e.detail}</div>
                    {i > 0 && <div className="hint mono">holds {CHAIN[i - 1].hash}</div>}
                  </div>
                </li>
              ))}
            </ol>
          </div>
        </section>

        <section className="lp-sec" aria-labelledby="limits-h">
          <p className="folio">[ Honest limits ]</p>
          <h2 id="limits-h">What this is today, and what it is not.</h2>
          <div className="lp-two">
            <div className="lp-tile"><h3><Eye size={16} aria-hidden /> What it is</h3><p>A working demonstration. Every label, product and event in it is made up. Release packages are signed so tampering shows.</p></div>
            <div className="lp-tile"><h3>What it is not yet</h3><p>Legal advice, or a qualified electronic signature. It does not yet read labels from PDF files, judge the meaning of wording, or run on real company data.</p></div>
          </div>
        </section>

        <section className="lp-sec lp-try" aria-labelledby="try-h">
          <p className="folio">[ Try it ]</p>
          <h2 id="try-h">Walk one change through, in five minutes.</h2>
          <ol>
            <li>Sign in as one of the demo roles. The sign-in page lists them.</li>
            <li>Open a change, find the affected labels, and prepare the drafts.</li>
            <li>Switch to a reviewer, approve, then release and check the record.</li>
          </ol>
          <Link to={go.to} className="btn primary">{go.label}<ArrowRight size={16} aria-hidden /></Link>
        </section>

        <section className="lp-sec" aria-labelledby="words-h">
          <p className="folio">[ Words you will see ]</p>
          <h2 id="words-h">Plain meanings.</h2>
          <dl className="lp-words">
            {Object.values(GLOSSARY).map((g) => (<div key={g.term}><dt>{g.term}</dt><dd>{g.plain}</dd></div>))}
          </dl>
        </section>
      </main>

      <footer className="lp-foot">
        <span>Veriglyph. All data in this demonstration is synthetic.</span>
        <span>Vineet Sahoo, Pallem Venkata Panendar Reddy, Saumye Singh</span>
      </footer>
    </div>
  );
}
