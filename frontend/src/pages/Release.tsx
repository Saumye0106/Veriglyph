import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Download, FlaskConical, ShieldCheck, ShieldAlert, Check, X, RotateCcw } from "lucide-react";
import { useRelease, useReleaseVerify } from "../lib/queries";
import { canonicalJson, localTime, plural, sha256Hex } from "../lib/format";
import { Button, ErrorNote, Hash, Skeleton } from "../components/ui";
import { Term } from "../components/Term";

export function ReleasePage() {
  const { id = "" } = useParams();
  const rel = useRelease(id);
  const ver = useReleaseVerify(id);
  const [local, setLocal] = useState<string | null>(null);   // hash computed in this browser
  const [tampered, setTampered] = useState(false);

  const body = useMemo(() => {
    if (!rel.data) return null;
    const { signature: _sig, ...rest } = rel.data.manifest as Record<string, unknown>;
    return rest;
  }, [rel.data]);

  useEffect(() => {
    if (!body) return;
    let current = true;
    const text = canonicalJson(body);
    // Changing one character stands in for someone editing the package after release.
    sha256Hex(tampered ? text.replace(/[0-9a-f]/, (c) => (c === "0" ? "1" : "0")) : text).then((h) => { if (current) setLocal(h); });
    return () => { current = false; };
  }, [body, tampered]);

  if (rel.isLoading) return <div className="page"><Skeleton h={28} w={300} /><Skeleton h={300} /></div>;
  if (rel.error || !rel.data) return <div className="page"><ErrorNote error={rel.error} /></div>;
  const m = rel.data.manifest;
  const match = local !== null && local === rel.data.content_hash;
  const v = ver.data;
  const download = () => {
    const url = URL.createObjectURL(new Blob([JSON.stringify(m, null, 2)], { type: "application/json" }));
    const a = Object.assign(document.createElement("a"), { href: url, download: `release-${id.slice(0, 8)}.json` });
    a.click(); URL.revokeObjectURL(url);
  };
  const checks: [string, boolean | undefined, string][] = [
    ["Package hash", v?.hash_ok, "The server recomputed the manifest hash and it matches the one stored."],
    ["Signature", v?.signature_ok, "The demo signature matches the hash."],
    ["Decisions", v?.decisions_ok, "Every item points to a signed approval."],
    ["Label versions", v?.versions_ok, "Every label version is released and unchanged."],
  ];

  return (
    <div className="page">
      <div className="pagehead" data-folio="RELEASE">
        <div>
          <h1>Release package</h1>
          <p className="sub">{plural(m.items.length, "label")} released {localTime(String(m.released_at))} · <Link to={`/reviews/${String(m.review_request_id)}`}>Review</Link> · <Link to={`/changes/${String(m.change_event_id)}`}>Change</Link></p>
        </div>
        <Button onClick={download}><Download size={16} aria-hidden />Download manifest</Button>
      </div>

      <section className={`panel verdict ${v ? (v.valid && match ? "ok" : "bad") : ""}`}>
        <div className="verdict-head">
          {v?.valid && match ? <ShieldCheck size={28} aria-hidden /> : <ShieldAlert size={28} aria-hidden />}
          <div>
            <h2>{!v ? (ver.error ? "The server could not check this package" : "Checking…") : v.valid && match ? "This package is intact" : "This package does not verify"}</h2>
            <p className="sub">Two independent checks: your browser works out the package's <Term id="hash">fingerprint</Term> itself, and the server verifies the fingerprint, signature, decisions and versions.</p>
          </div>
        </div>
        <div className="verdict-grid">
          <div>
            <h3>In your browser</h3>
            <dl className="hashrows">
              <div><dt>Stored hash</dt><dd><Hash value={rel.data.content_hash} n={64} /></dd></div>
              <div><dt>Hashed here</dt><dd>{local ? <Hash value={local} n={64} /> : "…"}</dd></div>
            </dl>
            <p className={match ? "okline" : "badline"} role="status">{match ? <><Check size={15} aria-hidden /> The two hashes are identical.</> : <><X size={15} aria-hidden /> The hashes differ.</>}</p>
            <Button small variant="ghost" onClick={() => setTampered((t) => !t)}>
              {tampered ? <><RotateCcw size={14} aria-hidden />Restore the manifest</> : <><FlaskConical size={14} aria-hidden />Change one character</>}
            </Button>
            {tampered && <p className="hint">This edits a copy in your browser only. Nothing is saved.</p>}
          </div>
          <div>
            <h3>On the server</h3>
            <ul className="vlist">
              {checks.map(([name, ok, text]) => (
                <li key={name}>{ok === undefined ? <span className="dotspin" /> : ok ? <Check size={16} color="var(--ok)" aria-label="Passed" /> : <X size={16} color="var(--danger)" aria-label="Failed" />}
                  <div><strong>{name}</strong><span>{text}</span></div></li>
              ))}
            </ul>
            {ver.error && <ErrorNote error={ver.error} />}
          </div>
        </div>
      </section>

      <section className="panel" style={{ marginTop: 20 }}>
        <header><h3>Released labels</h3><span className="sub">{plural(m.items.length, "label")}</span></header>
        <div className="tablewrap">
          <table className="table">
            <thead><tr><th>Label</th><th>Version</th><th>Content hash</th><th>Signed</th><th>Meaning</th></tr></thead>
            <tbody>
              {m.items.slice(0, 200).map((it) => (
                <tr key={String(it.label_version_id)}>
                  <td><code>{String(it.label_id).slice(0, 8)}</code></td>
                  <td className="num">v{String(it.version_no)}</td>
                  <td><Hash value={String(it.content_hash ?? "")} n={12} /></td>
                  <td>{localTime(String(it.signed_at))}</td>
                  <td>{String(it.signature_meaning)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {m.items.length > 200 && <p className="hint">Showing 200 of {m.items.length.toLocaleString()} labels. The signed manifest lists all of them.</p>}
        </div>
      </section>
    </div>
  );
}
