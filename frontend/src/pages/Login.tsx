import { useState, type FormEvent } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { XOctagon } from "lucide-react";
import { useAuth } from "../lib/auth";
import { Button } from "../components/ui";
import { Logo } from "../components/Shell";
import { ROLE_LABELS } from "../lib/format";
import { HashGlyph } from "../components/HashGlyph";
import { useResolved } from "../lib/scramble";

const DEMO = import.meta.env.VITE_DEMO === "1";
const DEMO_PASSWORD = import.meta.env.VITE_DEMO_PASSWORD ?? "";
const DEMO_ROLES: { role: string; what: string }[] = [
  { role: "labeling_engineer", what: "prepares corrected drafts" },
  { role: "qa_reviewer", what: "approves or rejects" },
  { role: "regulatory", what: "releases the package" },
  { role: "auditor", what: "checks the record" },
];

// A sample of what the audit trail looks like, so the first screen shows the product's idea: each entry carries the hash of the one before.
const SAMPLE = [
  { n: 4818, what: "Change received", detail: "A product barcode number changed", hash: "9c1e07ab" },
  { n: 4819, what: "Affected labels found", detail: "10 labels need action", hash: "41b7d2e0" },
  { n: 4820, what: "Check completed", detail: "No findings from 10 checks", hash: "e8a3f510" },
  { n: 4821, what: "Decision made", detail: "Reviewed and approved", hash: "a3f9c1d4" },
];

const FULL = (h: string) => h.repeat(8);       // the sample hashes are short; the mark is drawn from a longer string

function Entry({ s, i, prev }: { s: (typeof SAMPLE)[number]; i: number; prev?: string }) {
  const hash = useResolved(s.hash, { delay: 500 + i * 420, ms: 700 });
  return (
    <li style={{ ["--step" as string]: i }}>
      <HashGlyph hash={FULL(s.hash)} size={34} stamp delay={300 + i * 420} />
      <div>
        <div className="row" style={{ justifyContent: "space-between", gap: 12 }}>
          <strong>{s.what}</strong><code className="hashchip">{hash}</code>
        </div>
        <div className="hint">{s.detail}</div>
        {prev && <div className="prev mono">holds {prev}</div>}
      </div>
    </li>
  );
}

export function Login() {
  const { me, login } = useAuth();
  const navigate = useNavigate();
  const loc = useLocation() as { state?: { from?: string; role?: string } };
  // the welcome page can hand over the role a visitor chose to try
  const start = DEMO_ROLES.find((r) => r.role === loc.state?.role)?.role ?? DEMO_ROLES[0].role;
  const [email, setEmail] = useState(DEMO ? `${start}@example.invalid` : "");
  const [password, setPassword] = useState(DEMO ? DEMO_PASSWORD : "");
  const [picked, setPicked] = useState(start);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  if (me) return <Navigate to={loc.state?.from ?? "/"} replace />;

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true); setError(null);
    try { await login(email, password); navigate(loc.state?.from ?? "/", { replace: true }); }
    catch (err) { setError(err instanceof Error ? err.message : "Could not sign in."); }
    finally { setBusy(false); }
  }

  return (
    <div className="login">
      <section className="login-story" aria-label="What Veriglyph does">
        <div className="brand"><Logo size={26} />Veriglyph</div>
        <div>
          <h1>Every label change, traced to the person who signed it.</h1>
          <p className="sub" style={{ maxWidth: "46ch", marginTop: 12 }}>
            A supplier changes a product detail. Veriglyph finds the labels it touches, checks the corrected drafts, and
            records each decision by a person in a record that shows if anyone edits it.
          </p>
        </div>
        <ol className="sample" aria-label="Sample audit entries">
          {SAMPLE.map((s, i) => <Entry key={s.n} s={s} i={i} prev={i > 0 ? SAMPLE[i - 1].hash : undefined} />)}
        </ol>
      </section>
      <section className="login-form">
        <form onSubmit={submit} className="stack" style={{ width: "min(360px, 100%)" }}>
          <div><h2 style={{ fontSize: 20 }}>Sign in</h2><p className="sub">Use the account your administrator gave you.</p></div>
          <div className="field"><label htmlFor="email">Email</label>
            <input id="email" className="input" type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} /></div>
          <div className="field"><label htmlFor="pw">Password</label>
            <input id="pw" className="input" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} /></div>
          {error && <div className="errtext" role="alert"><XOctagon size={16} aria-hidden />{error}</div>}
          <Button variant="primary" type="submit" loading={busy}>Sign in</Button>
          <p className="hint">New here? <Link to="/welcome">See what Veriglyph does and how it works</Link>.</p>
          {DEMO && (
            <fieldset className="demo">
              <legend>Try the demo as</legend>
              <div className="stack" style={{ gap: 8, marginTop: 8 }}>
                {DEMO_ROLES.map(({ role, what }) => (
                  <label key={role} className="row" style={{ gap: 8, alignItems: "baseline" }}>
                    <input type="radio" name="demo-role" checked={picked === role}
                      onChange={() => { setPicked(role); setEmail(`${role}@example.invalid`); setPassword(DEMO_PASSWORD); }} />
                    <span><strong>{ROLE_LABELS[role]}</strong>: {what}</span>
                  </label>
                ))}
              </div>
            </fieldset>
          )}
        </form>
      </section>
    </div>
  );
}
